"""Reviewed actual lesson duration and explicitly linked session charges/payments."""

from datetime import datetime, timedelta

from academy_os.agenda import WeeklyTimetable, clock
from academy_os.business import Operations
from academy_os.transactions import JoinedDatabase

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS lesson_reviews(
        lesson_id INTEGER PRIMARY KEY REFERENCES lessons(id),
        actual_minutes INTEGER NOT NULL CHECK(actual_minutes BETWEEN 5 AND 480),
        base_minutes INTEGER NOT NULL, fee_minor INTEGER NOT NULL CHECK(fee_minor>=0),
        charge_mode TEXT NOT NULL CHECK(charge_mode IN('none','extra','full')),
        charge_id INTEGER REFERENCES ledger(id))""",
    """CREATE TABLE IF NOT EXISTS lesson_payments(lesson_id INTEGER NOT NULL REFERENCES lessons(id),
        payment_id INTEGER NOT NULL UNIQUE REFERENCES ledger(id),
        amount INTEGER NOT NULL CHECK(amount>0),
        PRIMARY KEY(lesson_id,payment_id))""",
    "CREATE TABLE IF NOT EXISTS month_checklists(lesson_id INTEGER PRIMARY KEY "
    "REFERENCES lessons(id),"
    "confirmed_at TEXT NOT NULL)",
)


def save_student_week(db, academy, student_id, slots, teacher_id, room_id=None, now=None):
    """Atomically edit one weekly slot per selected weekday, preserving historical exceptions."""
    now = now or clock(academy)
    if not slots or len({s["weekday"] for s in slots}) != len(slots):
        raise ValueError("weekly_days_required")
    service = WeeklyTimetable(db, academy)
    existing = [r for r in service.rules() if r["student_id"] == student_id and r["active"]]
    if len({r["weekday"] for r in existing}) != len(existing):
        raise ValueError("weekly_multiple_slots")
    existing_by_day = {r["weekday"]: r for r in existing}
    desired = {s["weekday"] for s in slots}
    with db.connection:
        db.connection.execute("BEGIN IMMEDIATE")
        joined = WeeklyTimetable(JoinedDatabase(db), academy)
        for rule in existing:
            if rule["weekday"] not in desired:
                joined.pause(rule["id"], now)
        for slot in slots:
            weekday = slot["weekday"]
            if weekday not in range(7):
                raise ValueError("date_invalid")
            day = now.date() + timedelta(days=(weekday - now.weekday()) % 7)
            start = datetime.fromisoformat(day.isoformat() + "T" + slot["time"])
            if start <= now:
                start += timedelta(weeks=1)
            rule = existing_by_day.get(weekday)
            selected_teacher = slot.get("teacher_id", teacher_id)
            selected_room = slot.get("room_id", rule["room_id"] if rule else room_id)
            values = dict(
                student_id=student_id,
                teacher_id=selected_teacher,
                room_id=selected_room,
                starts=start.isoformat(),
                ends=(start + timedelta(minutes=slot["minutes"])).isoformat(),
                instrument=service.entity("students", student_id)["instrument"],
                until_date=rule["until_date"] if rule else "",
                notes=rule["notes"] if rule else "",
            )
            if rule and all(
                rule[k] == v
                for k, v in (
                    ("time", slot["time"]),
                    ("minutes", slot["minutes"]),
                    ("teacher_id", selected_teacher),
                    ("room_id", selected_room),
                )
            ):
                continue
            joined.save_rule(values, now=now, rule_id=rule["id"] if rule else None)


class LessonFollowup(Operations):
    def reviews(self, student_id=None):
        query = """SELECT r.*,l.student_id,l.starts,l.ends,s.name AS student,
            COALESCE(c.amount,0) AS charged,COALESCE(c.voided,0) AS voided,
            COALESCE(c.currency,s.fee_currency) AS currency,
            COALESCE((SELECT SUM(p.amount) FROM lesson_payments p JOIN ledger e ON e.id=p.payment_id
                      WHERE p.lesson_id=r.lesson_id AND e.voided=0),0) AS paid
            FROM lesson_reviews r JOIN lessons l ON l.id=r.lesson_id
            JOIN students s ON s.id=l.student_id LEFT JOIN ledger c ON c.id=r.charge_id"""
        rows = self.rows(
            query + (" WHERE l.student_id=?" if student_id else "") + " ORDER BY l.starts",
            (student_id,) if student_id else (),
        )
        for row in rows:
            if not row["currency"]:
                from academy_os.storage import Repository

                row["currency"] = Repository(self.db).academy().currency
            row["remaining"] = max(0, (0 if row["voided"] else row["charged"]) - row["paid"])
        return rows

    def quote(self, lesson_id, actual_minutes, mode):
        if (
            type(actual_minutes) is not int
            or not 5 <= actual_minutes <= 480
            or mode not in ("none", "extra", "full")
        ):
            raise ValueError("terms_invalid")
        lesson = next((r for r in self.lessons() if r["id"] == lesson_id), None)
        if not lesson or lesson["status"] != "scheduled":
            raise ValueError("record_missing")
        student = self.entity("students", lesson["student_id"])
        snapshot = self.rows("SELECT * FROM class_state WHERE lesson_id=?", (lesson_id,))[0]
        base = snapshot["planned_minutes"]
        fee = snapshot["fixed_fee"]
        scheduled = int(
            (
                datetime.fromisoformat(lesson["ends"]) - datetime.fromisoformat(lesson["starts"])
            ).total_seconds()
            // 60
        )
        billable = (
            0
            if mode == "none"
            else (actual_minutes if mode == "full" else max(0, actual_minutes - scheduled))
        )
        amount = (fee * billable + base // 2) // base
        return dict(
            lesson=lesson,
            student=student,
            base=base,
            amount=amount,
            fee=fee,
            currency=snapshot["currency"],
        )

    def review(self, lesson_id, actual_minutes, state, mode, academy, now=None):
        now = now or clock(academy)
        quote = self.quote(lesson_id, actual_minutes, mode)
        row = quote["lesson"]
        if datetime.fromisoformat(row["ends"]) > now or state not in (
            "present",
            "absent",
            "excused",
        ):
            raise ValueError("review_not_finished")
        if quote["currency"] not in ("", academy.currency):
            raise ValueError("terms_invalid")
        old = next((r for r in self.reviews() if r["lesson_id"] == lesson_id), None)
        if old and old["paid"] > quote["amount"]:
            raise ValueError("review_paid_change")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            old = next((r for r in self.reviews() if r["lesson_id"] == lesson_id), None)
            if old and (
                old["paid"] > quote["amount"]
                or (old["charge_id"] and old["currency"] != academy.currency)
            ):
                raise ValueError("review_paid_change")
            joined = Operations(JoinedDatabase(self.db))
            charge_id = old["charge_id"] if old else None
            if old and old["charged"] == quote["amount"] and not old["voided"]:
                pass
            else:
                if charge_id and not old["voided"]:
                    joined.void_transaction(charge_id, "Lesson review corrected")
                charge_id = (
                    joined.add_transaction(
                        row["student_id"],
                        "charge",
                        quote["amount"],
                        academy.currency,
                        row["starts"][:10],
                        note=f"Lesson #{lesson_id} · {actual_minutes} min",
                    )
                    if quote["amount"]
                    else None
                )
            joined.mark_attendance(lesson_id, state)
            self.db.connection.execute(
                """INSERT INTO lesson_reviews
                (lesson_id,actual_minutes,base_minutes,fee_minor,charge_mode,charge_id)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(lesson_id) DO UPDATE SET actual_minutes=excluded.actual_minutes,
                base_minutes=excluded.base_minutes,fee_minor=excluded.fee_minor,
                charge_mode=excluded.charge_mode,charge_id=excluded.charge_id""",
                (
                    lesson_id,
                    actual_minutes,
                    quote["base"],
                    quote["fee"],
                    mode,
                    charge_id,
                ),
            )
            self.db.connection.execute(
                "UPDATE class_state SET state='completed',changed_at=? WHERE lesson_id=?",
                (row["ends"], lesson_id),
            )
        return quote["amount"]

    def confirm_month(self, lesson_id):
        with self.db.connection:
            self.db.connection.execute(
                "INSERT INTO month_checklists VALUES(?,?) ON CONFLICT(lesson_id) "
                "DO UPDATE SET confirmed_at=excluded.confirmed_at",
                (lesson_id, datetime.now().isoformat()),
            )

    def pay_lesson(self, lesson_id, amount, method, academy, day):
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            row = next((r for r in self.reviews() if r["lesson_id"] == lesson_id), None)
            if not row or type(amount) is not int or not 0 < amount <= row["remaining"]:
                raise ValueError("amount_invalid")
            payment_id = Operations(JoinedDatabase(self.db)).add_transaction(
                row["student_id"],
                "payment",
                amount,
                row["currency"],
                day,
                method,
                note=f"Lesson #{lesson_id} payment",
            )
            self.db.connection.execute(
                "INSERT INTO lesson_payments VALUES(?,?,?)", (lesson_id, payment_id, amount)
            )
        return payment_id


def configure_monthly(db, academy, student_id, amount, starts):
    from academy_os.billing import Billing

    billing = Billing(db)
    name = f"Monthly · #{student_id} · " + billing.entity("students", student_id)["name"]
    active = [
        e
        for e in billing.enrollments()
        if e["student_id"] == student_id and e["status"] == "active"
    ]
    if any(e["plan"] != name for e in active):
        raise ValueError("monthly_existing")
    with db.connection:
        db.connection.execute("BEGIN IMMEDIATE")
        joined = Billing(JoinedDatabase(db))
        for entry in active:
            if entry["next_due"] < starts:
                raise ValueError("monthly_due_first")
            joined.cancel(entry["id"])
        plan = joined.add_plan(name, amount, academy.currency, 1)
        return joined.enroll(student_id, plan, starts)
