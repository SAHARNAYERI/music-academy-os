"""Retrieve relevant local records before the small model sees its bounded context."""

import re
import unicodedata
from datetime import datetime, timedelta

from academy_os.agenda import clock
from academy_os.business import Operations


def normalized_name(value):
    value = str(value).casefold().replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    return " ".join(
        "".join(
            c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)
        ).split()
    )


def word_key(value):
    return " " + " ".join(re.findall(r"\w+", normalized_name(value))) + " "


def ranked_people(rows, prompt, last_student_id=None):
    source = normalized_name(prompt)
    source_key = word_key(source)
    source_tokens = set(source_key.split())
    explicit_ids = {
        int(value) for value in re.findall(r"(?:student|eleve|شاگرد|هنرجو)\s*#?(\d+)\b", source)
    }
    ranked = []
    for row in rows:
        name = normalized_name(row["name"])
        name_tokens = re.findall(r"\w+", name)
        exact = bool(name_tokens and " " + " ".join(name_tokens) + " " in source_key)
        score = (
            100
            if exact
            else 8 * len({part for part in name_tokens if len(part) >= 2} & source_tokens)
        )
        for field in ("phone", "email"):
            value = normalized_name(row.get(field, ""))
            if value and value in source:
                score += 100
        if row["id"] in explicit_ids:
            score += 100
        if row["id"] == last_student_id and any(
            p in source
            for p in (
                "their",
                "his",
                "her",
                "he ",
                "she ",
                "same student",
                "this student",
                "اون",
                "همین شاگرد",
                "همین هنرجو",
                "این شاگرد",
                "cet eleve",
                "son ",
                "ses ",
            )
        ):
            score += 90
        if score:
            ranked.append((score, row))
    return [row for _, row in sorted(ranked, key=lambda r: (-r[0], r[1]["id"]))]


def retrieve_context(repo, prompt, pages=(), last_student_id=None, conversation=()):
    ops = Operations(repo.db)
    academy = repo.academy()
    now = clock(academy)
    students = ops.entities("students", include_archived=True)
    matches = ranked_people(students, prompt, last_student_id)
    selected = matches[:16] if matches else students[:16]
    ids = {r["id"] for r in selected}
    result = dict(
        academy=academy.name,
        currency=academy.currency,
        timezone=academy.timezone,
        now=now.isoformat(timespec="seconds"),
        today=now.date().isoformat(),
        pages=pages,
        opening_periods=academy.intervals(now.date().isoformat()),
        academy_rules=repo.setting("academy_rules", {}),
        lookup_incomplete=len(students) > len(selected),
        student_count=len(students),
        matched_student_ids=[r["id"] for r in matches[:16]],
        conversation=list(conversation)[-4:],
    )
    weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    result["date_shortcuts"] = {
        "today": now.date().isoformat(),
        "tomorrow": (now.date() + timedelta(days=1)).isoformat(),
    }
    for index, label in enumerate(weekdays):
        delta = (index - now.weekday()) % 7 or 7
        result["date_shortcuts"]["next_" + label] = (now.date() + timedelta(days=delta)).isoformat()
    days = {now.date() + timedelta(days=i) for i in range(8)}
    for value in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", prompt)[:8]:
        try:
            days.add(datetime.fromisoformat(value).date())
        except ValueError:
            pass
    from academy_os.closures import Closures

    closures = Closures(repo.db).rows()
    result["date_availability"] = [
        dict(
            day=day.isoformat(),
            weekday=weekdays[day.weekday()],
            periods=[]
            if any(c["first"] <= day.isoformat() <= c["last"] for c in closures)
            else academy.intervals(day.isoformat()),
        )
        for day in sorted(days)
    ]
    result["teacher_absences"] = [
        {k: row[k] for k in ("teacher_id", "first", "last")}
        for row in repo.setting("teacher_absences", [])
        if row["last"] >= now.date().isoformat()
    ][:20]
    fields = (
        "id",
        "name",
        "active",
        "instrument",
        "teacher_id",
        "duration_minutes",
        "lesson_fee",
        "fee_currency",
    )
    result["students"] = [{k: r[k] for k in fields} for r in selected]
    for kind in ("teachers", "rooms"):
        people = ops.entities(kind, include_archived=True)
        ranked = ranked_people(people, prompt)
        preferred = {r["teacher_id"] for r in selected} if kind == "teachers" else set()
        ordered = ranked + [r for r in people if r not in ranked and r["id"] in preferred]
        ordered += [r for r in people if r not in ordered]
        result[kind] = [{k: r[k] for k in ("id", "name", "active")} for r in ordered[:16]]
        result["lookup_incomplete"] |= len(people) > 16
    lessons = ops.lessons()
    lower = (now.date() - timedelta(days=35)).isoformat()
    relevant = [r for r in lessons if r["student_id"] in ids and r["starts"][:10] >= lower]
    if not matches:
        relevant = [r for r in lessons if r["starts"][:10] == now.date().isoformat()] + relevant
    unique = {r["id"]: r for r in relevant}
    recent = sorted(
        unique.values(),
        key=lambda r: (
            r["starts"][:10] != now.date().isoformat(),
            abs((datetime.fromisoformat(r["starts"]) - now).total_seconds()),
        ),
    )[:30]
    result["lessons"] = [
        {
            k: r[k]
            for k in (
                "id",
                "student_id",
                "teacher_id",
                "room_id",
                "starts",
                "ends",
                "status",
                "attendance",
            )
        }
        for r in recent
    ]
    result["lookup_incomplete"] |= len(unique) > len(recent)
    for table, columns in {
        "tuition_plans": ["id", "name"],
        "weekly_rules": ["id", "student_id", "teacher_id", "weekday", "time", "active"],
        "invoices": ["id", "student_id", "due"],
        "enrollments": ["id", "student_id", "plan_id"],
        "receipt_reports": [
            "id",
            "student_id",
            "amount",
            "currency",
            "occurred",
            "status",
            "reference",
        ],
    }.items():
        columns_sql = ",".join(columns)
        if "student_id" in columns and ids:
            placeholders = ",".join("?" for _ in ids)
            rows = ops.rows(
                f"SELECT {columns_sql} FROM {table} WHERE student_id IN ({placeholders}) "
                "ORDER BY id DESC LIMIT 31",
                tuple(ids),
            )
        else:
            rows = ops.rows(f"SELECT {columns_sql} FROM {table} ORDER BY id DESC LIMIT 31")
        result[table] = rows[:30]
        result["lookup_incomplete"] |= len(rows) > 30
    return result
