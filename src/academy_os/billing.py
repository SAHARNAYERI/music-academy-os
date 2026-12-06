"""Recurring tuition with idempotent invoice creation and atomic payment allocation."""

import calendar
from datetime import date

from academy_os.business import Operations

SCHEMA = (
    """CREATE TABLE tuition_plans(id INTEGER PRIMARY KEY,name TEXT NOT NULL,
        amount INTEGER NOT NULL CHECK(amount>0),currency TEXT NOT NULL,
        interval_months INTEGER NOT NULL CHECK(interval_months IN(1,3,12)),
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)))""",
    """CREATE TABLE enrollments(id INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id),
        plan_id INTEGER NOT NULL REFERENCES tuition_plans(id),starts TEXT NOT NULL,
        cycle INTEGER NOT NULL DEFAULT 0,next_due TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN('active','cancelled')))""",
    "CREATE UNIQUE INDEX active_enrollment ON enrollments(student_id,plan_id) "
    "WHERE status='active'",
    """CREATE TABLE invoices(id INTEGER PRIMARY KEY,
        enrollment_id INTEGER NOT NULL REFERENCES enrollments(id),
        student_id INTEGER NOT NULL REFERENCES students(id),period TEXT NOT NULL,
        due TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),currency TEXT NOT NULL,
        charge_id INTEGER NOT NULL UNIQUE REFERENCES ledger(id),UNIQUE(enrollment_id,period))""",
    """CREATE TABLE allocations(invoice_id INTEGER NOT NULL REFERENCES invoices(id),
        payment_id INTEGER NOT NULL UNIQUE REFERENCES ledger(id),
        amount INTEGER NOT NULL CHECK(amount>0),
        PRIMARY KEY(invoice_id,payment_id))""",
)


def add_months(anchor: date, months: int) -> date:
    absolute = anchor.year * 12 + anchor.month - 1 + months
    year, month = divmod(absolute, 12)
    month += 1
    return date(year, month, min(anchor.day, calendar.monthrange(year, month)[1]))


class Billing(Operations):
    def plans(self):
        return self.rows("SELECT * FROM tuition_plans ORDER BY name,id")

    def add_plan(self, name, amount, currency, interval):
        import pycountry

        if not name.strip():
            raise ValueError("person_name_required")
        if not isinstance(amount, int) or not 0 < amount <= 10**13 or interval not in (1, 3, 12):
            raise ValueError("amount_invalid")
        if not pycountry.currencies.get(alpha_3=currency):
            raise ValueError("currency_invalid")
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO tuition_plans(name,amount,currency,interval_months) VALUES(?,?,?,?)",
                (name.strip(), amount, currency, interval),
            ).lastrowid

    def enroll(self, student_id, plan_id, starts):
        date.fromisoformat(starts)
        if not self.entity("students", student_id)["active"]:
            raise ValueError("archived_record")
        if not self.rows("SELECT id FROM tuition_plans WHERE id=? AND active=1", (plan_id,)):
            raise ValueError("record_missing")
        if self.rows(
            "SELECT id FROM enrollments WHERE student_id=? AND plan_id=? AND status='active'",
            (student_id, plan_id),
        ):
            raise ValueError("already_enrolled")
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO enrollments(student_id,plan_id,starts,next_due) VALUES(?,?,?,?)",
                (student_id, plan_id, starts, starts),
            ).lastrowid

    def enrollments(self):
        return self.rows("""SELECT e.*,s.name AS student,p.name AS plan FROM enrollments e
            JOIN students s ON s.id=e.student_id JOIN tuition_plans p ON p.id=e.plan_id
            ORDER BY next_due,id""")

    def cancel(self, enrollment_id):
        with self.db.connection:
            self.db.connection.execute(
                "UPDATE enrollments SET status='cancelled' WHERE id=?", (enrollment_id,)
            )

    def generate(self, through):
        cutoff = date.fromisoformat(through)
        created = 0
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            enrollments = self.rows("""SELECT e.*,p.amount,p.currency,p.interval_months
                FROM enrollments e JOIN tuition_plans p ON p.id=e.plan_id
                JOIN students s ON s.id=e.student_id WHERE e.status='active' AND s.active=1""")
            for enrollment in enrollments:
                anchor = date.fromisoformat(enrollment["starts"])
                cycle = enrollment["cycle"]
                due = date.fromisoformat(enrollment["next_due"])
                count = 0
                while due <= cutoff:
                    count += 1
                    if count > 120:
                        raise ValueError("billing_range_invalid")
                    period = due.isoformat()
                    if not self.rows(
                        "SELECT id FROM invoices WHERE enrollment_id=? AND period=?",
                        (enrollment["id"], period),
                    ):
                        charge = self.db.connection.execute(
                            "INSERT INTO ledger(student_id,kind,amount,currency,"
                            "occurred,reference) "
                            "VALUES(?,'charge',?,?,?,?)",
                            (
                                enrollment["student_id"],
                                enrollment["amount"],
                                enrollment["currency"],
                                period,
                                f"TUITION-{enrollment['id']}-{period}",
                            ),
                        ).lastrowid
                        self.db.connection.execute(
                            "INSERT INTO invoices(enrollment_id,student_id,period,"
                            "due,amount,currency,"
                            "charge_id) VALUES(?,?,?,?,?,?,?)",
                            (
                                enrollment["id"],
                                enrollment["student_id"],
                                period,
                                period,
                                enrollment["amount"],
                                enrollment["currency"],
                                charge,
                            ),
                        )
                        created += 1
                    cycle += 1
                    due = add_months(anchor, cycle * enrollment["interval_months"])
                self.db.connection.execute(
                    "UPDATE enrollments SET cycle=?,next_due=? WHERE id=?",
                    (cycle, due.isoformat(), enrollment["id"]),
                )
        return created

    def invoices(self, today, student_id=None):
        query = """SELECT i.*,s.name AS student,p.name AS plan,c.voided,
            COALESCE((SELECT SUM(a.amount) FROM allocations a JOIN ledger l ON l.id=a.payment_id
                WHERE a.invoice_id=i.id AND l.voided=0),0) AS paid
            FROM invoices i JOIN students s ON s.id=i.student_id
            JOIN enrollments e ON e.id=i.enrollment_id JOIN tuition_plans p ON p.id=e.plan_id
            JOIN ledger c ON c.id=i.charge_id"""
        rows = self.rows(
            query
            + (" WHERE i.student_id=?" if student_id is not None else "")
            + " ORDER BY i.due,i.id",
            (student_id,) if student_id is not None else (),
        )
        for row in rows:
            row["remaining"] = 0 if row["voided"] else row["amount"] - row["paid"]
            row["state"] = (
                "voided"
                if row["voided"]
                else (
                    "paid"
                    if not row["remaining"]
                    else "overdue"
                    if row["due"] < today
                    else "partial"
                    if row["paid"]
                    else "due"
                )
            )
        return rows

    def pay(self, invoice_id, amount, occurred, method=""):
        date.fromisoformat(occurred)
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            matches = [r for r in self.invoices(occurred) if r["id"] == invoice_id]
            if not matches:
                raise ValueError("record_missing")
            invoice = matches[0]
            if not isinstance(amount, int) or not 0 < amount <= invoice["remaining"]:
                raise ValueError("amount_invalid")
            payment = self.db.connection.execute(
                "INSERT INTO ledger(student_id,kind,amount,currency,occurred,method,reference) "
                "VALUES(?,'payment',?,?,?,?,?)",
                (
                    invoice["student_id"],
                    amount,
                    invoice["currency"],
                    occurred,
                    method,
                    f"INVOICE-{invoice_id}",
                ),
            ).lastrowid
            self.db.connection.execute(
                "INSERT INTO allocations VALUES(?,?,?)", (invoice_id, payment, amount)
            )
        return payment
