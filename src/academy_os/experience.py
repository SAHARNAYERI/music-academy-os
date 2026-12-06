"""Read models for the student workspace and finance views. No inferred debt."""

from datetime import date, datetime, timedelta

from academy_os.billing import Billing
from academy_os.business import Operations


def month_window(day):
    current = date.fromisoformat(day)
    start = current.replace(day=1)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start.isoformat(), end.isoformat()


def student_month(db, student_id, currency, day):
    ops = Operations(db)
    start, end = month_window(day)
    student = ops.entity("students", student_id)
    lessons = [r for r in ops.lessons(student_id=student_id) if start <= r["starts"][:10] < end]
    scheduled = [r for r in lessons if r["status"] == "scheduled"]
    ledger = [r for r in ops.ledger(student_id) if not r["voided"] and r["currency"] == currency]
    monthly = [r for r in ledger if start <= r["occurred"] < end]
    invoices = [
        r
        for r in Billing(db).invoices(day)
        if r["student_id"] == student_id
        and r["currency"] == currency
        and start <= r["due"] < end
        and not r["voided"]
    ]
    paid = sum(r["amount"] for r in monthly if r["kind"] == "payment")
    charged = sum(r["amount"] for r in monthly if r["kind"] == "charge")
    patterns = sorted(
        {(datetime.fromisoformat(r["starts"]).weekday(), r["starts"][11:16]) for r in scheduled}
    )
    return dict(
        student=student,
        lessons=lessons,
        ledger=monthly,
        invoices=invoices,
        present=sum(r["attendance"] == "present" for r in scheduled),
        absent=sum(r["attendance"] == "absent" for r in scheduled),
        excused=sum(r["attendance"] == "excused" for r in scheduled),
        cancelled=sum(r["status"] == "cancelled" for r in lessons),
        pending=sum(r["attendance"] == "pending" for r in scheduled),
        paid=paid,
        charged=charged,
        month_movement=charged - paid,
        invoice_due=sum(r["remaining"] for r in invoices),
        balance=sum(r["amount"] * (1 if r["kind"] == "charge" else -1) for r in ledger),
        patterns=patterns,
    )


def finance_view(db, currency, day, scope="month", kind="all", query=""):
    ops = Operations(db)
    start, end = month_window(day)
    all_rows = [r for r in ops.ledger() if r["currency"] == currency]
    period = [r for r in all_rows if scope == "all" or start <= r["occurred"] < end]
    valid = [r for r in period if not r["voided"]]
    paid = sum(r["amount"] for r in valid if r["kind"] == "payment")
    charged = sum(r["amount"] for r in valid if r["kind"] == "charge")
    balances = {}
    for r in all_rows:
        if not r["voided"]:
            sid = r["student_id"]
            balances[sid] = balances.get(sid, 0) + r["amount"] * (
                1 if r["kind"] == "charge" else -1
            )
    debts = [
        dict(student_id=sid, student=ops.entity("students", sid)["name"], amount=value)
        for sid, value in balances.items()
        if value > 0
    ]
    debts.sort(key=lambda r: -r["amount"])
    query = query.casefold()
    rows = [
        r
        for r in period
        if (kind == "all" or r["kind"] == kind)
        and query in (r["student"] + " " + r["reference"] + " " + r["method"]).casefold()
    ]
    methods = {}
    for r in valid:
        if r["kind"] == "payment":
            key = r["method"] or "other"
            methods[key] = methods.get(key, 0) + r["amount"]
    lessons = [
        r
        for r in ops.lessons()
        if r["status"] == "scheduled" and (scope == "all" or start <= r["starts"][:10] < end)
    ]
    from academy_os.lesson_followup import LessonFollowup

    actual = {r["lesson_id"]: r["actual_minutes"] for r in LessonFollowup(db).reviews()}
    hours = (
        sum(
            actual.get(
                r["id"],
                (
                    datetime.fromisoformat(r["ends"]) - datetime.fromisoformat(r["starts"])
                ).total_seconds()
                / 60,
            )
            for r in lessons
            if r["attendance"] == "present"
        )
        / 60
    )
    return dict(
        rows=rows,
        paid=paid,
        charged=charged,
        debts=debts,
        methods=methods,
        hours=hours,
        collected_per_hour=paid / hours if hours else None,
    )
