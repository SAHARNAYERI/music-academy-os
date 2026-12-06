"""Manager-reviewed receipts and exact, capacity-checked allocation of real money."""

from datetime import date

from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.lesson_followup import LessonFollowup
from academy_os.transactions import JoinedDatabase

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS receipt_reports(id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    amount INTEGER NOT NULL CHECK(amount>0),currency TEXT NOT NULL,occurred TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT '',reference TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN('pending','confirmed','rejected')),
    payment_id INTEGER UNIQUE REFERENCES ledger(id) ON DELETE CASCADE,
    reviewer TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    reviewed TEXT NOT NULL DEFAULT '',
    CHECK((status='confirmed' AND payment_id IS NOT NULL) OR
    (status!='confirmed' AND payment_id IS NULL)))""",
    "CREATE INDEX IF NOT EXISTS receipt_reports_status ON receipt_reports(status,student_id)",
)


def install_allocations(connection):
    """A single receipt can cover several invoices/classes, with shared capacity guards."""
    for table in ("allocations", "lesson_payments"):
        for operation in ("insert", "update"):
            connection.execute(f"DROP TRIGGER IF EXISTS {table}_guard_{operation}")
    for table, parent in (("allocations", "invoice_id"), ("lesson_payments", "lesson_id")):
        connection.execute(f"ALTER TABLE {table} RENAME TO {table}_v12")
        referenced = "invoices" if table == "allocations" else "lessons"
        connection.execute(
            f"CREATE TABLE {table}({parent} INTEGER NOT NULL REFERENCES {referenced}(id),"
            "payment_id INTEGER NOT NULL REFERENCES ledger(id),"
            f"amount INTEGER NOT NULL CHECK(amount>0),PRIMARY KEY({parent},payment_id))"
        )
        connection.execute(f"INSERT INTO {table} SELECT * FROM {table}_v12")
        connection.execute(f"DROP TABLE {table}_v12")
        connection.execute(f"CREATE INDEX {table}_payment ON {table}(payment_id)")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS invoices_student_due ON invoices(student_id,due,id)"
    )
    for table, parent in (("allocations", "invoice_id"), ("lesson_payments", "lesson_id")):
        target = (
            "SELECT charge_id FROM invoices WHERE id=NEW.invoice_id"
            if table == "allocations"
            else "SELECT charge_id FROM lesson_reviews WHERE lesson_id=NEW.lesson_id"
        )
        for operation in ("INSERT", "UPDATE"):
            exclusions = {
                t: (
                    f" AND NOT(a.{p}=OLD.{p} AND a.payment_id=OLD.payment_id)"
                    if operation == "UPDATE" and t == table
                    else ""
                )
                for t, p in (("allocations", "invoice_id"), ("lesson_payments", "lesson_id"))
            }
            capacity = "+".join(
                f"COALESCE((SELECT SUM(a.amount) FROM {t} a WHERE "
                f"a.payment_id=NEW.payment_id{exclusions[t]}),0)"
                for t in exclusions
            )
            own = (
                f"COALESCE((SELECT SUM(a.amount) FROM {table} a JOIN ledger p "
                f"ON p.id=a.payment_id WHERE a.{parent}=NEW.{parent} AND p.voided=0"
                f"{exclusions[table]}),0)"
            )
            connection.execute(f"""CREATE TRIGGER {table}_guard_{operation.lower()}
                BEFORE {operation} ON {table} BEGIN
                SELECT RAISE(ABORT,'allocation_invalid') WHERE NOT EXISTS(
                    SELECT 1 FROM ledger p,ledger c WHERE p.id=NEW.payment_id
                    AND c.id=({target}) AND p.kind='payment' AND c.kind='charge'
                    AND p.voided=0 AND c.voided=0 AND p.student_id=c.student_id
                    AND p.currency=c.currency AND NEW.amount>0
                    AND {capacity}+NEW.amount<=p.amount AND {own}+NEW.amount<=c.amount);
                END""")


class ManagerFinance(Operations):
    def reports(self, student_id=None):
        return self.rows(
            "SELECT r.*,s.name AS student,l.voided FROM receipt_reports r "
            "JOIN students s ON s.id=r.student_id LEFT JOIN ledger l ON l.id=r.payment_id "
            + ("WHERE r.student_id=? " if student_id is not None else "")
            + "ORDER BY r.status='pending' DESC,r.id DESC",
            (student_id,) if student_id is not None else (),
        )

    def report(
        self,
        student_id,
        amount,
        currency,
        occurred,
        method="",
        reference="",
        note="",
        report_id=None,
    ):
        import pycountry

        self.entity("students", student_id)
        date.fromisoformat(occurred)
        if type(amount) is not int or not 0 < amount <= 10**13:
            raise ValueError("amount_invalid")
        if not pycountry.currencies.get(alpha_3=currency):
            raise ValueError("currency_invalid")
        values = (student_id, amount, currency, occurred, method, reference.strip(), note)
        with self.db.connection:
            if report_id is None:
                return self.db.connection.execute(
                    "INSERT INTO receipt_reports(student_id,amount,currency,occurred,method,"
                    "reference,note) VALUES(?,?,?,?,?,?,?)",
                    values,
                ).lastrowid
            cursor = self.db.connection.execute(
                "UPDATE receipt_reports SET student_id=?,amount=?,currency=?,occurred=?,method=?,"
                "reference=?,note=? WHERE id=? AND status='pending'",
                (*values, report_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("mgr_receipt_reviewed")
        return report_id

    def reject(self, report_id, reason):
        if not reason.strip():
            raise ValueError("reason_required")
        with self.db.connection:
            cursor = self.db.connection.execute(
                "UPDATE receipt_reports SET status='rejected',reviewer=?,reason=?,"
                "reviewed=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=? AND status='pending'",
                (self.db.actor, reason.strip(), report_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("mgr_receipt_reviewed")

    def remaining_payment(self, payment_id):
        payment = self.rows("SELECT * FROM ledger WHERE id=?", (payment_id,))
        if not payment or payment[0]["kind"] != "payment" or payment[0]["voided"]:
            raise ValueError("record_missing")
        used = sum(
            self.db.connection.execute(
                f"SELECT COALESCE(SUM(amount),0) FROM {table} WHERE payment_id=?",
                (payment_id,),
            ).fetchone()[0]
            for table in ("allocations", "lesson_payments")
        )
        return payment[0], payment[0]["amount"] - used

    def allocation_plan(self, student_id, currency, amount, occurred):
        date.fromisoformat(occurred)
        targets = []
        for row in Billing(self.db).invoices(occurred, student_id):
            if row["student_id"] == student_id and row["currency"] == currency and row["remaining"]:
                targets.append(
                    dict(
                        kind="invoice",
                        id=row["id"],
                        day=row["due"],
                        charge_id=row["charge_id"],
                        remaining=row["remaining"],
                    )
                )
        invoice_charges = {r["charge_id"] for r in targets}
        for row in LessonFollowup(self.db).reviews(student_id):
            if (
                row["currency"] == currency
                and row["remaining"] > 0
                and row["charge_id"] not in invoice_charges
            ):
                targets.append(
                    dict(
                        kind="lesson",
                        id=row["lesson_id"],
                        day=row["starts"][:10],
                        charge_id=row["charge_id"],
                        remaining=row["remaining"],
                    )
                )
        plan, left = [], amount
        for target in sorted(targets, key=lambda r: (r["day"], r["charge_id"])):
            if left <= 0:
                break
            paid = min(left, target["remaining"])
            plan.append(dict(target, amount=paid))
            left -= paid
        return dict(items=plan, credit=left)

    def allocate(self, payment_id, expected=None):
        """Allocate already received money, not a new receipt or a guessed cash payment."""
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            payment, available = self.remaining_payment(payment_id)
            plan = self.allocation_plan(
                payment["student_id"], payment["currency"], available, payment["occurred"]
            )
            if expected is not None and plan != expected:
                raise ValueError("plan_stale")
            self._allocate(payment_id, plan)
        return plan

    def _allocate(self, payment_id, plan):
        for item in plan["items"]:
            table = "allocations" if item["kind"] == "invoice" else "lesson_payments"
            parent = "invoice_id" if item["kind"] == "invoice" else "lesson_id"
            self.db.connection.execute(
                f"INSERT INTO {table} VALUES(?,?,?) ON CONFLICT({parent},payment_id) "
                "DO UPDATE SET amount=amount+excluded.amount",
                (item["id"], payment_id, item["amount"]),
            )

    def confirm(self, report_id, allocate=True, expected=None, expected_report=None):
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            row = next((r for r in self.reports() if r["id"] == report_id), None)
            if not row:
                raise ValueError("record_missing")
            if expected_report is not None and any(
                row[key] != expected_report[key]
                for key in (
                    "student_id",
                    "amount",
                    "currency",
                    "occurred",
                    "method",
                    "reference",
                    "note",
                )
            ):
                raise ValueError("plan_stale")
            if row["status"] == "confirmed":
                if row["voided"]:
                    raise ValueError("mgr_receipt_reviewed")
                return row["payment_id"]
            if row["status"] != "pending":
                raise ValueError("mgr_receipt_reviewed")
            plan = self.allocation_plan(
                row["student_id"], row["currency"], row["amount"], row["occurred"]
            )
            if expected is not None and plan != expected:
                raise ValueError("plan_stale")
            if row["reference"] and self.rows(
                "SELECT id FROM ledger WHERE kind='payment' AND voided=0 AND "
                "student_id=? AND amount=? AND currency=? AND occurred=? AND reference=?",
                (
                    row["student_id"],
                    row["amount"],
                    row["currency"],
                    row["occurred"],
                    row["reference"],
                ),
            ):
                raise ValueError("import_payment_duplicate")
            payment = Operations(JoinedDatabase(self.db)).add_transaction(
                row["student_id"],
                "payment",
                row["amount"],
                row["currency"],
                row["occurred"],
                row["method"],
                row["reference"],
                row["note"],
            )
            if allocate:
                self._allocate(payment, plan)
            self.db.connection.execute(
                "UPDATE receipt_reports SET status='confirmed',payment_id=?,reviewer=?,"
                "reviewed=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                (payment, self.db.actor, report_id),
            )
        return payment

    def accounts(self, currency, as_of=None):
        if as_of is not None:
            date.fromisoformat(as_of)
        return self.rows(
            "SELECT s.id,s.name,s.instrument,"
            "COALESCE((SELECT SUM(CASE WHEN l.kind='charge' THEN l.amount ELSE -l.amount END) "
            "FROM ledger l WHERE l.student_id=s.id AND l.currency=? AND l.voided=0 "
            "AND (? IS NULL OR l.occurred<=?)),0) AS balance,"
            "COALESCE((SELECT SUM(r.amount) FROM receipt_reports r WHERE r.student_id=s.id "
            "AND r.currency=? AND r.status='pending'),0) AS pending "
            "FROM students s WHERE s.active=1 AND s.id NOT IN "
            "(SELECT record_id FROM trash_items WHERE kind='students') ORDER BY s.name,s.id",
            (currency, as_of, as_of, currency),
        )
