"""Offline academy operations. Money is stored as integer minor currency units."""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from babel.numbers import get_currency_precision

SCHEMA = (
    """CREATE TABLE teachers(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        instrument TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
        email TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)))""",
    """CREATE TABLE rooms(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        capacity INTEGER NOT NULL DEFAULT 1 CHECK(capacity > 0),
        notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)))""",
    """CREATE TABLE students(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        instrument TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT '',
        teacher_id INTEGER REFERENCES teachers(id), phone TEXT NOT NULL DEFAULT '',
        email TEXT NOT NULL DEFAULT '', guardian TEXT NOT NULL DEFAULT '',
        birthday TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)))""",
    """CREATE TABLE lessons(id INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id),
        teacher_id INTEGER NOT NULL REFERENCES teachers(id), room_id INTEGER REFERENCES rooms(id),
        starts TEXT NOT NULL, ends TEXT NOT NULL, instrument TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN('scheduled','cancelled')),
        notes TEXT NOT NULL DEFAULT '', CHECK(ends > starts))""",
    """CREATE TABLE attendance(lesson_id INTEGER PRIMARY KEY REFERENCES lessons(id),
        state TEXT NOT NULL CHECK(state IN('pending','present','absent','excused')),
        note TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE ledger(id INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id),
        kind TEXT NOT NULL CHECK(kind IN('charge','payment')),
        amount INTEGER NOT NULL CHECK(amount>0),
        currency TEXT NOT NULL, occurred TEXT NOT NULL, method TEXT NOT NULL DEFAULT '',
        reference TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
        voided INTEGER NOT NULL DEFAULT 0 CHECK(voided IN(0,1)),
        void_reason TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX lessons_time ON lessons(starts,ends)",
    "CREATE INDEX lessons_student ON lessons(student_id,starts)",
    "CREATE INDEX ledger_student ON ledger(student_id,occurred)",
)

FIELDS = {
    "students": (
        "name",
        "instrument",
        "level",
        "teacher_id",
        "phone",
        "email",
        "guardian",
        "birthday",
        "address",
        "notes",
        "duration_minutes",
        "lesson_fee",
        "fee_currency",
        "purchased_sessions",
        "active",
    ),
    "teachers": ("name", "instrument", "phone", "email", "notes", "active"),
    "rooms": ("name", "capacity", "notes", "active"),
}


CONFLICT_TRIGGERS = tuple(
    f"""CREATE TRIGGER IF NOT EXISTS lessons_conflict_{operation.lower()}
    BEFORE {operation} ON lessons WHEN NEW.status='scheduled'
    BEGIN
        SELECT RAISE(ABORT,'lesson_conflict') WHERE EXISTS(
            SELECT 1 FROM lessons l WHERE l.status='scheduled' AND l.id != NEW.id
            AND l.starts < NEW.ends AND l.ends > NEW.starts
            AND NOT EXISTS(SELECT 1 FROM trash_items x WHERE
                (x.kind='lessons' AND x.record_id=l.id) OR
                (x.kind='students' AND x.record_id=l.student_id) OR
                (x.kind='teachers' AND x.record_id=l.teacher_id) OR
                (x.kind='rooms' AND x.record_id=l.room_id))
            AND (l.student_id=NEW.student_id OR l.teacher_id=NEW.teacher_id
                 OR (NEW.room_id IS NOT NULL AND l.room_id=NEW.room_id))
        );
    END"""
    for operation in ("INSERT", "UPDATE")
)


def minor_amount(text: str, currency: str) -> int:
    try:
        value = Decimal(text.strip().replace(",", "."))
        scale = 10 ** get_currency_precision(currency)
        scaled = value * scale
        if not value.is_finite() or value <= 0 or scaled != scaled.to_integral_value():
            raise ValueError("amount_invalid")
        if scaled > 10**13:
            raise ValueError("amount_invalid")
        return int(scaled)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("amount_invalid") from exc


class Operations:
    def __init__(self, database):
        self.db = database

    def rows(self, sql, params=()):
        cursor = self.db.connection.execute(sql, params)
        names = [col[0] for col in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    def entities(self, table, query="", include_archived=False):
        if table not in FIELDS:
            raise ValueError("entity_invalid")
        rows = self.rows(
            f"SELECT * FROM {table} WHERE id NOT IN "
            "(SELECT record_id FROM trash_items WHERE kind=?) "
            "ORDER BY name COLLATE NOCASE,id",
            (table,),
        )
        return [
            row
            for row in rows
            if (include_archived or row["active"])
            and query.casefold() in (row["name"] + " " + row.get("instrument", "")).casefold()
        ]

    def entity(self, table, entity_id):
        if table not in FIELDS:
            raise ValueError("entity_invalid")
        rows = self.rows(f"SELECT * FROM {table} WHERE id=?", (entity_id,))
        if not rows:
            raise ValueError("record_missing")
        return rows[0]

    def save_entity(self, table, values, entity_id=None):
        if table not in FIELDS or not set(values) <= set(FIELDS[table]):
            raise ValueError("entity_invalid")
        values = {k: v.strip() if isinstance(v, str) else v for k, v in values.items()}
        if not values.get("name"):
            raise ValueError("person_name_required")
        if values.get("email") and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", values["email"]):
            raise ValueError("email_invalid")
        if values.get("birthday"):
            try:
                date.fromisoformat(values["birthday"])
            except ValueError as exc:
                raise ValueError("date_invalid") from exc
        if table == "students":
            import pycountry

            if values.get("fee_currency") and not pycountry.currencies.get(
                alpha_3=values["fee_currency"]
            ):
                raise ValueError("currency_invalid")
            for key, minimum, maximum in (
                ("duration_minutes", 5, 480),
                ("lesson_fee", 0, 10**13),
                ("purchased_sessions", 0, 10000),
            ):
                if key in values and (
                    type(values[key]) is not int or not minimum <= values[key] <= maximum
                ):
                    raise ValueError("terms_invalid")
        if table == "rooms" and int(values.get("capacity", 1)) < 1:
            raise ValueError("capacity_invalid")
        teacher_id = values.get("teacher_id")
        unchanged_teacher = (
            entity_id is not None
            and table == "students"
            and self.entity(table, entity_id)["teacher_id"] == teacher_id
        )
        if (
            teacher_id
            and not unchanged_teacher
            and not self.entity("teachers", teacher_id)["active"]
        ):
            raise ValueError("archived_record")
        keys = list(values)
        with self.db.connection:
            if entity_id is None:
                cursor = self.db.connection.execute(
                    f"INSERT INTO {table}({','.join(keys)}) VALUES({','.join('?' for _ in keys)})",
                    tuple(values.values()),
                )
                return cursor.lastrowid
            self.entity(table, entity_id)
            self.db.connection.execute(
                f"UPDATE {table} SET {','.join(k + '=?' for k in keys)} WHERE id=?",
                (*values.values(), entity_id),
            )
        return entity_id

    def set_active(self, table, entity_id, active):
        self.entity(table, entity_id)
        with self.db.connection:
            self.db.connection.execute(
                f"UPDATE {table} SET active=? WHERE id=?", (int(active), entity_id)
            )
        return entity_id

    def delete_entity(self, table, entity_id):
        import sqlite3

        self.entity(table, entity_id)
        try:
            with self.db.connection:
                self.db.connection.execute(f"DELETE FROM {table} WHERE id=?", (entity_id,))
        except sqlite3.IntegrityError as exc:
            raise ValueError("linked_record") from exc

    def save_lesson(self, values, lesson_id=None):
        starts = datetime.fromisoformat(values["starts"])
        ends = datetime.fromisoformat(values["ends"])
        if starts.tzinfo or ends.tzinfo or ends <= starts or starts.date() != ends.date():
            raise ValueError("lesson_time_invalid")
        from academy_os.storage import Repository

        academy = Repository(self.db).academy()
        if (
            academy
            and (academy.daily_hours or academy.date_hours)
            and not academy.contains(starts, ends)
        ):
            raise ValueError("outside_hours")
        values = dict(
            values,
            starts=starts.isoformat(timespec="seconds"),
            ends=ends.isoformat(timespec="seconds"),
        )
        for key, table in (
            ("student_id", "students"),
            ("teacher_id", "teachers"),
            ("room_id", "rooms"),
        ):
            value = values.get(key)
            if value is not None and not self.entity(table, value)["active"]:
                raise ValueError("archived_record")
        if not values.get("student_id") or not values.get("teacher_id"):
            raise ValueError("lesson_people_required")
        conflicts = self.rows(
            "SELECT id FROM lessons WHERE status='scheduled' AND id != ? "
            "AND starts < ? AND ends > ? "
            "AND NOT EXISTS(SELECT 1 FROM trash_items x WHERE "
            "(x.kind='lessons' AND x.record_id=lessons.id) OR "
            "(x.kind='students' AND x.record_id=lessons.student_id) OR "
            "(x.kind='teachers' AND x.record_id=lessons.teacher_id) OR "
            "(x.kind='rooms' AND x.record_id=lessons.room_id)) "
            "AND (student_id=? OR teacher_id=? OR (room_id IS NOT NULL AND room_id=?))",
            (
                lesson_id or -1,
                values["ends"],
                values["starts"],
                values["student_id"],
                values["teacher_id"],
                values.get("room_id"),
            ),
        )
        if conflicts:
            raise ValueError("lesson_conflict")
        allowed = ("student_id", "teacher_id", "room_id", "starts", "ends", "instrument", "notes")
        data = {
            key: values.get(key, "" if key in ("instrument", "notes") else None) for key in allowed
        }
        with self.db.connection:
            if lesson_id is None:
                cursor = self.db.connection.execute(
                    f"INSERT INTO lessons({','.join(allowed)}) "
                    f"VALUES({','.join('?' for _ in allowed)})",
                    tuple(data.values()),
                )
                return cursor.lastrowid
            if not self.rows(
                "SELECT id FROM lessons WHERE id=? AND status='scheduled'", (lesson_id,)
            ):
                raise ValueError("record_missing")
            self.db.connection.execute(
                f"UPDATE lessons SET {','.join(k + '=?' for k in allowed)} WHERE id=?",
                (*data.values(), lesson_id),
            )
            self.db.connection.execute(
                "UPDATE lessons SET kind='manual' WHERE id=? AND kind='weekly'", (lesson_id,)
            )
        return lesson_id

    def lessons(self, day=None, student_id=None):
        rows = self.rows("""SELECT l.*, s.name AS student, t.name AS teacher,
            COALESCE(r.name,'') AS room, COALESCE(a.state,'pending') AS attendance,
            c.state AS manager_state
            FROM lessons l JOIN students s ON s.id=l.student_id
            JOIN teachers t ON t.id=l.teacher_id LEFT JOIN rooms r ON r.id=l.room_id
            LEFT JOIN attendance a ON a.lesson_id=l.id
            LEFT JOIN class_state c ON c.lesson_id=l.id
            WHERE NOT EXISTS(SELECT 1 FROM trash_items x WHERE
                (x.kind='lessons' AND x.record_id=l.id) OR
                (x.kind='students' AND x.record_id=l.student_id) OR
                (x.kind='teachers' AND x.record_id=l.teacher_id) OR
                (x.kind='rooms' AND x.record_id=l.room_id)) ORDER BY l.starts,l.id""")
        return [
            row
            for row in rows
            if (day is None or row["starts"][:10] == day)
            and (student_id is None or row["student_id"] == student_id)
        ]

    def cancel_lesson(self, lesson_id):
        if not self.rows("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
            raise ValueError("record_missing")
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE lessons SET status='cancelled' WHERE id=?", (lesson_id,)
            )

    def mark_attendance(self, lesson_id, state, note=""):
        if state not in ("pending", "present", "absent", "excused"):
            raise ValueError("attendance_invalid")
        if not self.rows("SELECT id FROM lessons WHERE id=? AND status='scheduled'", (lesson_id,)):
            raise ValueError("record_missing")
        with self.db.connection:
            self.db.connection.execute(
                "INSERT INTO attendance VALUES(?,?,?) ON CONFLICT(lesson_id) "
                "DO UPDATE SET state=excluded.state,note=excluded.note",
                (lesson_id, state, note),
            )

    def add_transaction(
        self, student_id, kind, amount, currency, occurred, method="", reference="", note=""
    ):
        import pycountry

        self.entity("students", student_id)
        date.fromisoformat(occurred)
        if (
            kind not in ("charge", "payment")
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount <= 0
        ):
            raise ValueError("amount_invalid")
        if not pycountry.currencies.get(alpha_3=currency):
            raise ValueError("currency_invalid")
        with self.db.connection:
            cursor = self.db.connection.execute(
                "INSERT INTO ledger(student_id,kind,amount,currency,occurred,"
                "method,reference,note) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (student_id, kind, amount, currency, occurred, method, reference, note),
            )
        return cursor.lastrowid

    def ledger(self, student_id=None):
        rows = self.rows(
            "SELECT l.*,s.name AS student FROM ledger l JOIN students s ON s.id=l.student_id "
            "ORDER BY occurred DESC,l.id DESC"
        )
        return [row for row in rows if student_id is None or row["student_id"] == student_id]

    def purchase_sessions(self, student_id, count, fee, currency, occurred, paid=0, method=""):
        from academy_os.transactions import JoinedDatabase

        if (
            type(count) is not int
            or not 1 <= count <= 1000
            or type(fee) is not int
            or not 1 <= fee <= 10**10
            or type(paid) is not int
            or not 0 <= paid <= count * fee
        ):
            raise ValueError("terms_invalid")
        student = self.entity("students", student_id)
        student.pop("id")
        student["lesson_fee"] = fee
        student["fee_currency"] = currency
        student["purchased_sessions"] += count
        with self.db.connection:
            joined = Operations(JoinedDatabase(self.db))
            joined.save_entity("students", student, student_id)
            note = str(count) + " sessions × " + str(fee) + " minor units"
            charge = joined.add_transaction(
                student_id, "charge", count * fee, currency, occurred, note=note
            )
            payment = (
                joined.add_transaction(
                    student_id, "payment", paid, currency, occurred, method, note=note
                )
                if paid
                else None
            )
        return dict(charge_id=charge, payment_id=payment)

    def correct_transaction(
        self,
        transaction_id,
        reason,
        student_id,
        kind,
        amount,
        currency,
        occurred,
        method="",
        reference="",
        note="",
    ):
        from academy_os.transactions import JoinedDatabase

        old = self.rows("SELECT * FROM ledger WHERE id=?", (transaction_id,))
        if not old or old[0]["voided"]:
            raise ValueError("record_missing")
        with self.db.connection:
            joined = Operations(JoinedDatabase(self.db))
            joined.void_transaction(transaction_id, reason)
            return joined.add_transaction(
                student_id, kind, amount, currency, occurred, method, reference, note
            )

    def void_transaction(self, transaction_id, reason):
        if not reason.strip():
            raise ValueError("reason_required")
        if not self.rows("SELECT id FROM ledger WHERE id=?", (transaction_id,)):
            raise ValueError("record_missing")
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE ledger SET voided=1,void_reason=? WHERE id=?",
                (reason.strip(), transaction_id),
            )

    def profile(self, student_id, currency, today, now=None):
        student = self.entity("students", student_id)
        lessons = self.lessons(student_id=student_id)
        month = today[:7]
        monthly = [r for r in lessons if r["starts"][:7] == month and r["status"] == "scheduled"]
        recorded = [r for r in monthly if r["attendance"] in ("present", "absent")]
        transactions = self.ledger(student_id)
        valid = [r for r in transactions if not r["voided"] and r["currency"] == currency]
        paid = sum(r["amount"] for r in valid if r["kind"] == "payment")
        charges = sum(r["amount"] for r in valid if r["kind"] == "charge")
        upcoming = [
            r for r in lessons if r["starts"] >= (now or today) and r["status"] == "scheduled"
        ]
        return dict(
            student=student,
            lessons=lessons,
            transactions=transactions,
            monthly_lessons=len(monthly),
            absent=sum(r["attendance"] == "absent" for r in monthly),
            present=sum(r["attendance"] == "present" for r in monthly),
            attendance=round(
                100 * sum(r["attendance"] == "present" for r in recorded) / len(recorded)
            )
            if recorded
            else None,
            paid=paid,
            balance=charges - paid,
            next_lesson=upcoming[0] if upcoming else None,
            month_paid=sum(
                r["amount"] for r in valid if r["kind"] == "payment" and r["occurred"][:7] == month
            ),
        )

    def metrics(self, currency, today):
        valid = [r for r in self.ledger() if not r["voided"] and r["currency"] == currency]
        monthly = [r for r in valid if r["occurred"][:7] == today[:7]]
        recorded = [
            r
            for r in self.lessons()
            if r["status"] == "scheduled"
            and r["starts"][:7] == today[:7]
            and r["attendance"] in ("present", "absent")
        ]
        balances = {}
        for row in valid:
            balances[row["student_id"]] = balances.get(row["student_id"], 0) + row["amount"] * (
                1 if row["kind"] == "charge" else -1
            )
        trend = []
        anchor = date.fromisoformat(today).replace(day=1)
        for _ in range(6):
            key = anchor.strftime("%Y-%m")
            trend.append(
                (
                    key,
                    sum(
                        r["amount"]
                        for r in valid
                        if r["kind"] == "payment" and r["occurred"][:7] == key
                    ),
                )
            )
            anchor = (anchor - timedelta(days=1)).replace(day=1)
        return dict(
            students=len(self.entities("students")),
            teachers=len(self.entities("teachers")),
            revenue=sum(r["amount"] for r in monthly if r["kind"] == "payment"),
            outstanding=sum(max(0, value) for value in balances.values()),
            lessons=sum(
                r["status"] == "scheduled" and r["starts"][:7] == today[:7] for r in self.lessons()
            ),
            attendance=round(
                100 * sum(r["attendance"] == "present" for r in recorded) / len(recorded)
            )
            if recorded
            else None,
            trend=list(reversed(trend)),
        )
