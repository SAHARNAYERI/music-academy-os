"""Deterministic read shortcuts. Ambiguous writes are never interpreted here."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from academy_os.copilot_intelligence import mentions_student


def routine_chat(repo, prompt, last_student_id=None):
    from academy_os.copilot_help import help_request

    help_topic = help_request(prompt)
    if help_topic:
        return [dict(tool="app_help", args=dict(topic=help_topic))]
    source = " ".join(prompt.casefold().replace("ي", "ی").replace("ك", "ک").split()).strip("?؟.!")

    def resolve_student():
        identity = mentions_student(repo, prompt)
        if (
            identity is None
            and last_student_id is not None
            and re.search(
                r"\b(?:her|his|their|he|she)\b|همین شاگرد|همین هنرجو|این شاگرد|"
                r"اون|برای او|cet élève",
                source,
            )
        ):
            identity = last_student_id
        return identity

    if any(
        w in source
        for w in (
            "add ",
            "create ",
            "register ",
            "record ",
            "cancel ",
            "delete ",
            "move ",
            "ajout",
            "inscri",
            "annul",
            "supprim",
            "اضافه",
            "ثبت",
            "لغو",
            "کنسل",
            "پاک",
            "حذف",
            "کم کن",
            "جابه",
            "تغییر",
        )
    ):
        return None
    now = datetime.now(ZoneInfo(repo.academy().timezone)).date()
    views = (
        (
            "debtors",
            (
                "debtors",
                "who owes",
                "outstanding balances",
                "débiteurs",
                "qui doit",
                "بدهکار",
                "کی بدهی",
            ),
        ),
        (
            "credits",
            (
                "student credits",
                "available credits",
                "crédits disponibles",
                "بستانکار",
                "اعتبار شاگرد",
            ),
        ),
        (
            "receipts",
            (
                "pending receipts",
                "payment reports",
                "virements à vérifier",
                "واریزی های منتظر",
                "واریزی‌های منتظر",
            ),
        ),
        (
            "absences",
            ("show absences", "list absences", "absences ce mois", "غیبت ها", "غیبت‌ها", "غایب"),
        ),
        (
            "unreviewed",
            (
                "unreviewed classes",
                "classes awaiting",
                "cours à clôturer",
                "کلاس های تایید نشده",
                "کلاس‌های تأیید نشده",
            ),
        ),
    )
    for kind, phrases in views:
        if any(p in source for p in phrases):
            args = dict(kind=kind)
            minimum = re.search(r"(?:at least|minimum|حداقل)\s*(\d+(?:[.,]\d+)?)", source)
            if minimum and kind in {"debtors", "credits"}:
                args["minimum"] = minimum[1].replace(",", ".")
            identity = resolve_student()
            if identity is not None:
                args["student_id"] = identity
            return [dict(tool="manager_query", args=args)]
    if any(
        w in source
        for w in (
            "needs attention",
            "pending transfers",
            "points sont à traiter",
            "virements à vérifier",
            "چه کارهایی مونده",
            "چه کارهایی مانده",
            "واریزی های منتظر",
            "واریزی‌های منتظر",
            "کارهای امروز",
            "کارهای باقی",
        )
    ):
        return [dict(tool="daily_decisions", args={})]
    if any(
        w in source for w in ("academy signals", "suggestions", "پیشنهاد", "points à surveiller")
    ):
        return [dict(tool="academy_signals", args={})]
    if any(w in source for w in ("academy rules", "قوانین آموزشگاه", "règles de l’école")):
        return [dict(tool="academy_rules", args={})]
    query = any(
        w in source
        for w in (
            "show",
            "what",
            "when",
            "which",
            "how",
            "schedule",
            "today",
            "tomorrow",
            "this week",
            "montre",
            "quand",
            "planning",
            "aujourd",
            "demain",
            "semaine",
            "بگو",
            "چه",
            "کی",
            "چند",
            "چقدر",
            "چطور",
            "برنامه",
            "امروز",
            "فردا",
            "هفته",
        )
    )
    weekdays = (
        ("monday", "lundi", "دوشنبه"),
        ("tuesday", "mardi", "سه شنبه", "سه‌شنبه"),
        ("wednesday", "mercredi", "چهارشنبه"),
        ("thursday", "jeudi", "پنجشنبه"),
        ("friday", "vendredi", "جمعه"),
        ("saturday", "samedi", "شنبه"),
        ("sunday", "dimanche", "یکشنبه"),
    )
    weekday = next(
        (
            i
            for i, words in enumerate(weekdays)
            if any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", source) for w in words)
        ),
        None,
    )
    if not query and weekday is None:
        return None
    if any(
        w in source
        for w in (
            "paid sessions",
            "unpaid sessions",
            "paid lessons",
            "unpaid lessons",
            "séances payées",
            "جلسه پرداخت",
            "جلسات پرداخت",
        )
    ):
        identity = resolve_student()
        if identity:
            return [dict(tool="session_payment_summary", args=dict(student_id=identity))]
    if any(
        w in source
        for w in (
            "paid",
            "payment",
            "balance",
            "debt",
            "attend",
            "absent",
            "profile",
            "payé",
            "paiement",
            "dette",
            "présence",
            "پرداخت",
            "بده",
            "حضور",
            "غیبت",
            "پروفایل",
            "اومده",
        )
    ):
        identity = resolve_student()
        if identity:
            return [dict(tool="student_insight", args=dict(student_id=identity))]
    schedule = any(
        w in source
        for w in (
            "class",
            "lesson",
            "schedule",
            "agenda",
            "cours",
            "planning",
            "کلاس",
            "جلس",
            "برنامه",
            "teach",
            "تدریس",
        )
    )
    if schedule:
        identity = resolve_student()
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", source)
        if len(dates) > 1:
            return None
        start = end = now
        bounded = True
        if dates:
            from datetime import date

            start = end = date.fromisoformat(dates[0])
        elif any(w in source for w in ("tomorrow", "demain", "فردا")):
            start = end = now + timedelta(days=1)
        elif any(w in source for w in ("week", "semaine", "هفته")):
            start = now - timedelta(days=now.weekday())
            if any(
                w in source for w in ("next week", "semaine prochaine", "هفته بعد", "هفته آینده")
            ):
                start += timedelta(days=7)
            end = start + timedelta(days=6)
        elif any(w in source for w in ("month", "mois", "ماه")):
            from datetime import date

            from academy_os.experience import month_window

            a, b = month_window(now.isoformat())
            start, end = date.fromisoformat(a), date.fromisoformat(b) - timedelta(days=1)
        elif not any(w in source for w in ("today", "aujourd", "امروز")):
            bounded = False
        if weekday is not None:
            if any(w in source for w in ("week", "semaine", "هفته")):
                start = end = start + timedelta(days=weekday)
            else:
                start = end = now + timedelta(days=(weekday - now.weekday()) % 7)
            bounded = True
        if identity:
            return [
                dict(
                    tool="student_lessons",
                    args=dict(
                        student_id=identity,
                        from_date=start.isoformat() if bounded else "",
                        through=end.isoformat() if bounded else "",
                    ),
                )
            ]
        if bounded:
            return [
                dict(
                    tool="schedule_query",
                    args=dict(from_date=start.isoformat(), through=end.isoformat()),
                )
            ]
        return [
            dict(
                tool="schedule_query",
                args=dict(
                    from_date=now.isoformat(), through=(now + timedelta(days=30)).isoformat()
                ),
            )
        ]
    if any(
        w in source
        for w in (
            "paid",
            "payment",
            "balance",
            "debt",
            "finance",
            "revenue",
            "paiement",
            "dette",
            "recette",
            "پرداخت",
            "بده",
            "دریافتی",
            "درآمد",
            "مالی",
        )
    ):
        identity = resolve_student()
        if identity:
            return [dict(tool="student_insight", args=dict(student_id=identity))]
        return [dict(tool="finance_snapshot", args=dict(day=now.isoformat()))]
    if any(
        w in source
        for w in ("list students", "show students", "liste des élèves", "لیست شاگرد", "لیست هنرجو")
    ):
        return [dict(tool="list_students", args={})]
    return None
