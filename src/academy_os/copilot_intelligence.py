"""Fast grounded chat intents and factual student insights; no generated financial facts."""

import inspect
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from academy_os.business import Operations
from academy_os.transfer import normalized, payment_number


def student_insight(repository, student_id):
    from academy_os.agenda import clock

    ops = Operations(repository.db)
    student = ops.entity("students", student_id)
    lessons = ops.lessons(student_id=student_id)
    now = clock(repository.academy()).isoformat(timespec="seconds")
    scheduled = [r for r in lessons if r["status"] == "scheduled"]
    upcoming = [r for r in scheduled if r["starts"] >= now]
    ledger = [r for r in ops.ledger(student_id) if not r["voided"] and r["occurred"] <= now[:10]]
    currencies = sorted({r["currency"] for r in ledger} | {repository.academy().currency})
    finance = []
    for currency in currencies:
        rows = [r for r in ledger if r["currency"] == currency]
        paid = sum(r["amount"] for r in rows if r["kind"] == "payment")
        charged = sum(r["amount"] for r in rows if r["kind"] == "charge")
        finance.append(
            dict(
                currency=currency,
                paid_minor=paid,
                charged_minor=charged,
                balance_minor=charged - paid,
            )
        )
    from academy_os.experience import student_month

    month = student_month(repository.db, student_id, repository.academy().currency, now[:10])
    return dict(
        student_id=student_id,
        student=student["name"],
        as_of=now[:10],
        instrument=student["instrument"],
        attended=sum(r["attendance"] == "present" for r in scheduled),
        absent=sum(r["attendance"] == "absent" for r in scheduled),
        excused=sum(r["attendance"] == "excused" for r in scheduled),
        upcoming=len(upcoming),
        purchased_sessions=student["purchased_sessions"],
        month=now[:7],
        month_attended=month["present"],
        month_absent=month["absent"],
        month_cancelled=month["cancelled"],
        month_paid_minor=sum(
            r["amount"]
            for r in ledger
            if r["kind"] == "payment"
            and r["occurred"][:7] == now[:7]
            and r["currency"] == repository.academy().currency
        ),
        month_invoice_due_minor=month["invoice_due"],
        lesson_fee_minor=student["lesson_fee"],
        fee_currency=student["fee_currency"] or repository.academy().currency,
        next_lesson=upcoming[0]["starts"] if upcoming else "",
        finance=finance,
        payments=[
            dict(
                date=r["occurred"],
                amount_minor=r["amount"],
                currency=r["currency"],
                method=r["method"],
                reference=r["reference"],
            )
            for r in ledger
            if r["kind"] == "payment"
        ][:5],
    )


def register_students(repository, create, students):
    if not isinstance(students, list) or not 1 <= len(students) <= 200:
        raise ValueError("action_invalid")
    allowed = set(inspect.signature(create).parameters)
    existing = {
        normalized(r["name"])
        for r in Operations(repository.db).entities("students", include_archived=True)
    }
    seen = set()
    for row in students:
        if (
            not isinstance(row, dict)
            or not set(row) <= allowed
            or not isinstance(row.get("name"), str)
        ):
            raise ValueError("action_invalid")
        name = normalized(row["name"])
        if name in existing or name in seen:
            raise ValueError("batch_duplicate")
        seen.add(name)
    return [dict(student_id=create(**row), name=row["name"]) for row in students]


def mentions_student(repository, prompt):
    from academy_os.copilot_context import ranked_people, word_key

    source = word_key(prompt)
    people = Operations(repository.db).entities("students", include_archived=True)
    full = [r for r in people if word_key(r["name"]) in source]
    if full:
        if len(full) != 1:
            raise ValueError("student_ambiguous")
        return full[0]["id"]
    partial = ranked_people(people, prompt)
    if len(partial) > 1:
        raise ValueError("student_ambiguous")
    return partial[0]["id"] if partial else None


def quick_chat(repository, prompt, last_student_id=None):
    """Only recognize explicit, bounded common requests; leave complex intents to the model."""
    source = prompt.strip().strip("?؟.").replace("ي", "ی").replace("ك", "ک")
    lower = source.casefold()
    query = any(
        k in lower
        for k in (
            "how many",
            "how much",
            "show ",
            "tell me",
            "give me",
            "summary",
            "profile",
            "combien",
            "montre",
            "bilan",
            "چند",
            "چقدر",
            "چه قدر",
            "بگو",
            "وضعیت",
            "پروفایل",
        )
    )
    facts = any(
        k in lower
        for k in (
            "paid",
            "pay",
            "attend",
            "session",
            "lesson",
            "balance",
            "summary",
            "profile",
            "cours",
            "séance",
            "payé",
            "paiement",
            "bilan",
            "جلس",
            "پرداخت",
            "حضور",
            "بده",
            "وضعیت",
            "پروفایل",
        )
    )
    if (
        query
        and facts
        and not any(
            k in lower
            for k in ("add ", "register ", "cancel ", "record ", "اضافه", "ثبت کن", "کم کن", "لغو")
        )
    ):
        student_id = mentions_student(repository, source)
        if (
            student_id is None
            and last_student_id is not None
            and any(
                word in lower
                for word in (
                    "he ",
                    "she ",
                    "their ",
                    "his ",
                    "her ",
                    "اون",
                    "او ",
                    "این هنرجو",
                    "cet élève",
                )
            )
        ):
            student_id = last_student_id
        if student_id is not None:
            return [dict(tool="student_insight", args=dict(student_id=student_id))]
    paid = re.fullmatch(
        r"(?:record|add)\s+(?:a\s+)?payment\s+(?:of\s+)?(\d+(?:[.,]\d{1,2})?)"
        r"\s+for\s+(.+?)\s+(today|on\s+\d{4}-\d{2}-\d{2})"
        r"(?:\s+via\s+([a-z_]+))?",
        source,
        re.I,
    )
    if not paid:
        paid = re.fullmatch(
            r"پرداخت\s+([۰-۹0-9]+(?:[.٫][۰-۹0-9]{1,2})?)\s+برای\s+(.+?)"
            r"\s+(امروز|در\s+\d{4}-\d{2}-\d{2})\s+ثبت کن",
            source,
        )
    if paid:
        amount, name, occurred = paid[1], paid[2], paid[3]
        identity = mentions_student(repository, name)
        if identity is None:
            raise ValueError("student_ambiguous")
        day = datetime.now(ZoneInfo(repository.academy().timezone)).date().isoformat()
        occurred = day if occurred.casefold() in ("today", "امروز") else occurred.split()[-1]
        method = paid[4] if len(paid.groups()) == 4 else ""
        return [
            dict(
                tool="payment",
                args=dict(
                    student_id=identity,
                    amount=payment_number(amount),
                    occurred=occurred,
                    method=method or "",
                ),
            )
        ]
    bulk = re.fullmatch(
        r"(?:add|register|ajouter|inscrire)\s+(?:these\s+)?(?:students|élèves|eleves)\s*[:：]\s*(.+)",
        source,
        re.I | re.S,
    )
    if not bulk:
        bulk = re.fullmatch(
            r"(?:این\s+)?(?:شاگردها|هنرجوها|دانش آموزان|دانش‌آموزان)\s*[:：]\s*(.+?)"
            r"\s*(?:را |رو )?(?:اضافه کن|ثبت کن)",
            source,
            re.S,
        )
    if bulk:
        names = [
            re.sub(r"^\s*(?:[-•]|\d+[.)])\s*", "", n).strip()
            for n in re.split(r"[\n;،,]+", bulk[1])
            if n.strip()
        ]
        if any("|" in n or ":" in n or "=" in n for n in names):
            return None
        return [dict(tool="register_students", args=dict(students=[dict(name=n) for n in names]))]
    patterns = (
        r"(?:add|register|create)\s+(?:a\s+|new\s+)?student\s+"
        r"(?:called\s+|named\s+)?(.+?)(?:\s+(?:for|with)\s+(.+?))?",
        r"(?:ajoute|ajouter|inscris|inscrire)\s+(?:un |une )?(?:élève|eleve)\s+"
        r"(.+?)(?:\s+(?:pour|en)\s+(.+?))?",
        r"(?:یه |یک )?(?:شاگرد|هنرجو|دانش آموز|دانش‌آموز)\s+(?:جدید\s+)?"
        r"(?:به اسم |به نام )?(.+?)(?:\s+(?:با ساز|برای)\s+(.+?))?"
        r"\s+(?:را |رو )?(?:اضافه کن|ثبت کن)",
        r"(.+?)\s+(?:را |رو )?(?:برای\s+(.+?)\s+)?(?:به شاگردها |به هنرجوها )اضافه کن",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, source, re.I)
        if match:
            name, instrument = match.groups()
            if any(c in name for c in "\n;،,|:="):
                return None
            name = re.sub(r"\s+(?:را|رو)$", "", name).strip()
            extra = (name + " " + (instrument or "")).casefold()
            if any(
                word in extra
                for word in (
                    "phone",
                    "email",
                    "fee",
                    "paid",
                    "payment",
                    "sessions",
                    "téléphone",
                    "courriel",
                    "tarif",
                    "شماره",
                    "ایمیل",
                    "مبلغ",
                    "شهریه",
                    "پرداخت",
                    "@",
                    "=",
                )
            ):
                return None
            if len(name) > 120 or not name:
                return None
            return [
                dict(
                    tool="create_student",
                    args=dict(name=name, **({"instrument": instrument} if instrument else {})),
                )
            ]
    return None
