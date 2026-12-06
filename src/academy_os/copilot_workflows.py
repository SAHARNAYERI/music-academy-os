"""Manager-level read views and reviewed lifecycle/receipt commands."""

from datetime import date, datetime, timedelta

from academy_os.agenda import clock
from academy_os.business import Operations, minor_amount
from academy_os.class_lifecycle import ClassLifecycle
from academy_os.manager_finance import ManagerFinance


def manager_query(repo, kind, student_id=None, from_date="", through="", minimum="0", limit=50):
    if kind not in {"debtors", "credits", "receipts", "absences", "unreviewed", "students"}:
        raise ValueError("action_invalid")
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("action_invalid")
    ops = Operations(repo.db)
    academy = repo.academy()
    now = clock(academy)
    through = through or now.date().isoformat()
    from_date = from_date or (
        "0001-01-01" if kind in {"receipts", "unreviewed"} else through[:8] + "01"
    )
    if date.fromisoformat(from_date) > date.fromisoformat(through):
        raise ValueError("date_invalid")
    if student_id is not None:
        ops.entity("students", student_id)
    currency = academy.currency
    floor = 0 if str(minimum).strip() in {"0", "0.0", ""} else minor_amount(str(minimum), currency)
    service = ManagerFinance(repo.db)
    rows = []
    if kind in {"debtors", "credits"}:
        sign = 1 if kind == "debtors" else -1
        for row in service.accounts(currency, as_of=through):
            if sign * row["balance"] > 0 and sign * row["balance"] >= floor:
                rows.append(
                    dict(
                        student_id=row["id"],
                        student=row["name"],
                        amount=sign * row["balance"],
                        currency=currency,
                    )
                )
        rows.sort(key=lambda r: (-r["amount"], r["student_id"]))
    elif kind == "receipts":
        trashed = {
            r["record_id"]
            for r in ops.rows("SELECT record_id FROM trash_items WHERE kind='students'")
        }
        rows = [
            {
                k: r[k]
                for k in (
                    "id",
                    "student_id",
                    "student",
                    "amount",
                    "currency",
                    "occurred",
                    "method",
                    "reference",
                    "status",
                )
            }
            for r in service.reports(student_id)
            if r["status"] == "pending"
            and r["student_id"] not in trashed
            and from_date <= r["occurred"] <= through
        ]
    elif kind in {"absences", "unreviewed"}:
        for row in ops.lessons(student_id=student_id):
            if not from_date <= row["starts"][:10] <= through:
                continue
            match = (
                (row["status"] == "cancelled" or row["attendance"] in {"absent", "excused"})
                if kind == "absences"
                else (
                    row["status"] == "scheduled"
                    and row["manager_state"] != "completed"
                    and row["ends"] <= now.isoformat()
                )
            )
            if match:
                rows.append(
                    {
                        k: row[k]
                        for k in (
                            "id",
                            "student_id",
                            "student",
                            "teacher",
                            "starts",
                            "ends",
                            "attendance",
                            "status",
                        )
                    }
                )
    else:
        rows = [
            dict(
                student_id=r["id"],
                student=r["name"],
                instrument=r["instrument"],
                active=r["active"],
            )
            for r in ops.entities("students")
        ]
    if student_id is not None:
        rows = [r for r in rows if r["student_id"] == student_id]
    totals = {}
    for row in rows:
        if "amount" in row:
            totals[row["currency"]] = totals.get(row["currency"], 0) + row["amount"]
    return dict(
        kind=kind,
        from_date=from_date,
        through=through,
        count=len(rows),
        totals=totals,
        rows=rows[:limit],
        truncated=len(rows) > limit,
        as_of=now.date().isoformat(),
    )


def report_receipt(
    repo, student_id, amount, occurred, method="bank_transfer", reference="", note=""
):
    academy = repo.academy()
    return ManagerFinance(repo.db).report(
        student_id,
        minor_amount(str(amount), academy.currency),
        academy.currency,
        occurred,
        method,
        reference,
        note,
    )


def finish_class(
    repo,
    lesson_id,
    actual_minutes,
    attendance_state="present",
    bill=None,
    overtime=True,
    reason="",
    effective_at=None,
):
    if type(overtime) is not bool or bill is not None and type(bill) is not bool:
        raise ValueError("action_invalid")
    academy = repo.academy()
    service = ClassLifecycle(repo.db)
    row = next((r for r in service.lessons() if r["id"] == lesson_id), None)
    if row is None:
        raise ValueError("record_missing")
    if type(actual_minutes) is not int or not 5 <= actual_minutes <= 480:
        raise ValueError("duration_invalid")
    now = effective_at or clock(academy)
    if datetime.fromisoformat(row["starts"]) > now:
        raise ValueError("lesson_future")
    details = service.details(lesson_id)
    if bill is None:
        from academy_os.workflow import rules

        monthly = service.rows(
            "SELECT id FROM enrollments WHERE student_id=? AND status='active'",
            (row["student_id"],),
        )
        bill = (
            (not monthly)
            if attendance_state == "present"
            else attendance_state == "absent" and rules(repo)["absence"] == "charge"
        )
    base = details["fixed_fee"]
    extra = (
        (
            base * max(0, actual_minutes - details["planned_minutes"])
            + details["planned_minutes"] // 2
        )
        // max(5, details["planned_minutes"])
        if overtime
        else 0
    )
    return service.change(
        lesson_id,
        "completed",
        actual_minutes,
        base + extra,
        reason,
        bill,
        agreed_fee=base,
        started_at=details["started_at"] or row["starts"],
        attendance_state=attendance_state,
        now=now,
    )


def schedule_duration(
    repo, student_id, teacher_id, starts, minutes, room_id=None, instrument="", notes=""
):
    if type(minutes) is not int or not 5 <= minutes <= 480:
        raise ValueError("duration_invalid")
    start = datetime.fromisoformat(starts)
    return ClassLifecycle(repo.db).save_lesson(
        dict(
            student_id=student_id,
            teacher_id=teacher_id,
            starts=start.isoformat(),
            ends=(start + timedelta(minutes=minutes)).isoformat(),
            room_id=room_id,
            instrument=instrument,
            notes=notes,
        )
    )
