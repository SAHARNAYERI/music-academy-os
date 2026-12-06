"""Explicit academy policies, grouped closeout and journal-backed reversible actions."""

import json
from datetime import datetime, timedelta

from academy_os.agenda import clock
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.lesson_followup import LessonFollowup
from academy_os.storage import Repository
from academy_os.transactions import JoinedDatabase

DEFAULT_RULES = dict(
    billing="included",
    overtime=True,
    absence="included",
    late_cancel="included",
    notice_hours=24,
    holiday_makeup=True,
)


def rules(repo):
    return DEFAULT_RULES | repo.setting("academy_rules", {})


def save_rules(repo, values):
    if (
        set(values) != set(DEFAULT_RULES)
        or values["billing"] not in ("included", "per_class")
        or any(values[k] not in ("included", "charge") for k in ("absence", "late_cancel"))
        or type(values["notice_hours"]) is not int
        or not 0 <= values["notice_hours"] <= 168
        or any(type(values[k]) is not bool for k in ("overtime", "holiday_makeup"))
    ):
        raise ValueError("terms_invalid")
    repo.set_setting("academy_rules", values)


def close_mode(repo, state):
    policy = rules(repo)
    if state in ("absent", "excused"):
        return "full" if state == "absent" and policy["absence"] == "charge" else "none"
    return "full" if policy["billing"] == "per_class" else "extra" if policy["overtime"] else "none"


def closeout(repo, reviews):
    if not isinstance(reviews, list) or not 1 <= len(reviews) <= 200:
        raise ValueError("action_invalid")
    ids = [r["lesson_id"] for r in reviews]
    if len(ids) != len(set(ids)):
        raise ValueError("action_invalid")
    academy = repo.academy()
    results = []
    with repo.db.connection:
        repo.db.connection.execute("BEGIN IMMEDIATE")
        joined = Repository(JoinedDatabase(repo.db))
        service = LessonFollowup(joined.db)
        for row in reviews:
            mode = row.get("charge_mode", close_mode(joined, row["state"]))
            amount = service.review(
                row["lesson_id"], row["actual_minutes"], row["state"], mode, academy
            )
            results.append(dict(lesson_id=row["lesson_id"], amount=amount, charge_mode=mode))
    return results


def cancel_quote(repo, lesson_id, now=None):
    academy = repo.academy()
    now = now or clock(academy)
    lesson = next((r for r in Operations(repo.db).lessons() if r["id"] == lesson_id), None)
    if not lesson or lesson["status"] != "scheduled" or lesson["attendance"] != "pending":
        raise ValueError("recorded_lesson")
    starts = datetime.fromisoformat(lesson["starts"])
    if starts <= now:
        raise ValueError("weekly_past")
    policy = rules(repo)
    late = starts - now < timedelta(hours=policy["notice_hours"])
    minutes = int((datetime.fromisoformat(lesson["ends"]) - starts).total_seconds() // 60)
    amount = (
        LessonFollowup(repo.db).quote(lesson_id, minutes, "full")["amount"]
        if late and policy["late_cancel"] == "charge"
        else 0
    )
    return dict(lesson=lesson, late=late, amount=amount, currency=academy.currency)


def policy_cancel(repo, lesson_id, reason):
    if not str(reason).strip():
        raise ValueError("reason_required")
    with repo.db.connection:
        repo.db.connection.execute("BEGIN IMMEDIATE")
        joined = Repository(JoinedDatabase(repo.db))
        quote = cancel_quote(joined, lesson_id)
        ops = Operations(joined.db)
        if quote["amount"]:
            student = ops.entity("students", quote["lesson"]["student_id"])
            if student["fee_currency"] not in ("", quote["currency"]):
                raise ValueError("import_currency")
            ops.add_transaction(
                student["id"],
                "charge",
                quote["amount"],
                quote["currency"],
                quote["lesson"]["starts"][:10],
                note=f"Cancellation #{lesson_id}: {reason}",
            )
        ops.cancel_lesson(lesson_id)
        repo.db.connection.execute(
            "UPDATE lessons SET notes=? WHERE id=?",
            ((quote["lesson"]["notes"] + "\nCancellation: " + str(reason)).strip(), lesson_id),
        )
    return dict(lesson_id=lesson_id, amount=quote["amount"])


def reversible_run(repo, token):
    ops = Operations(repo.db)
    run = next((r for r in ops.rows("SELECT * FROM assistant_runs WHERE id=?", (token,))), None)
    if not run or token.startswith("undo:"):
        raise ValueError("undo_unavailable")
    events = ops.rows(
        "SELECT * FROM audit_events WHERE id BETWEEN ? AND ? ORDER BY id DESC",
        (run["event_start"], run["event_end"]),
    )
    revision = ops.rows("SELECT MAX(id) AS id FROM audit_events")[0]["id"]
    if (
        not events
        or revision != run["event_end"]
        or any(
            r["entity"] not in {"students", "teachers", "rooms", "lessons", "attendance"}
            or r["operation"] not in {"INSERT", "UPDATE"}
            or r["actor"] != repo.db.actor
            for r in events
        )
        or ops.rows("SELECT id FROM assistant_runs WHERE id=?", ("undo:" + token,))
    ):
        raise ValueError("undo_unavailable")
    return events


def undo_run(repo, token):
    with repo.db.connection:
        repo.db.connection.execute("BEGIN IMMEDIATE")
        events = reversible_run(repo, token)
        first = events[0]["id"] + 1
        for event in events:
            entity = event["entity"]
            pk = "lesson_id" if entity == "attendance" else "id"
            if event["operation"] == "INSERT":
                repo.db.connection.execute(
                    f"DELETE FROM {entity} WHERE {pk}=?", (event["record_id"],)
                )
            else:
                previous = json.loads(event["before_json"])
                columns = {r[1] for r in repo.db.connection.execute(f"PRAGMA table_info({entity})")}
                if not set(previous) <= columns or str(previous[pk]) != event["record_id"]:
                    raise ValueError("undo_unavailable")
                fields = [k for k in previous if k != pk]
                repo.db.connection.execute(
                    f"UPDATE {entity} SET " + ",".join(k + "=?" for k in fields) + f" WHERE {pk}=?",
                    (*[previous[k] for k in fields], event["record_id"]),
                )
        last = repo.db.connection.execute("SELECT MAX(id) FROM audit_events").fetchone()[0]
        repo.db.connection.execute(
            "INSERT INTO assistant_runs(id,plan_json,event_start,event_end) VALUES(?,?,?,?)",
            ("undo:" + token, json.dumps(dict(undo=token)), first, last),
        )


def insights(repo, now=None):
    """Bounded actionable signals; no inferred diagnoses or collection success claims."""
    ops = Operations(repo.db)
    now = now or clock(repo.academy())
    since = (now - timedelta(days=30)).date().isoformat()
    lessons = ops.lessons()
    by_student = {}
    for lesson in lessons:
        by_student.setdefault(lesson["student_id"], []).append(lesson)
    result = []
    for student in ops.entities("students"):
        own = by_student.get(student["id"], [])
        absent = sum(
            r["status"] == "scheduled" and r["attendance"] == "absent" and r["starts"][:10] >= since
            for r in own
        )
        if absent >= 2:
            result.append(
                dict(
                    key="insight_absent",
                    student_id=student["id"],
                    name=student["name"],
                    count=absent,
                )
            )
        if not any(r["status"] == "scheduled" and r["ends"] > now.isoformat() for r in own):
            result.append(
                dict(key="no_upcoming", student_id=student["id"], name=student["name"], count=0)
            )
    overdue = [
        r
        for r in Billing(repo.db).invoices(now.date().isoformat())
        if r["remaining"] > 0 and not r["voided"] and r["due"] < since
    ]
    for row in overdue:
        result.append(
            dict(
                key="insight_overdue",
                student_id=row["student_id"],
                name=row["student"],
                count=0,
                amount=row["remaining"],
                currency=row["currency"],
            )
        )
    return result


def save_teacher_absence(repo, teacher_id, first, last, reason):
    from academy_os.journey import valid_date

    if valid_date(last) < valid_date(first) or not str(reason).strip():
        raise ValueError("date_invalid")
    Operations(repo.db).entity("teachers", teacher_id)
    values = repo.setting("teacher_absences", [])
    entry = dict(teacher_id=teacher_id, first=first, last=last, reason=str(reason).strip())
    if entry not in values:
        repo.set_setting("teacher_absences", values + [entry])


def teacher_away(repo, teacher_id, day):
    return [
        r
        for r in repo.setting("teacher_absences", [])
        if r["teacher_id"] == teacher_id and r["first"] <= day <= r["last"]
    ]
