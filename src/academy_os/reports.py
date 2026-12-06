"""Date-bounded financial/learning reports and a documented neutral interchange export."""

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from zipfile import ZIP_DEFLATED, ZipFile

from babel.numbers import get_currency_precision

from academy_os.business import Operations
from academy_os.journey import valid_date


def csv_text(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(
            [
                "'" + value
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                else value
                for value in row
            ]
        )
    return stream.getvalue()


class Reports(Operations):
    def snapshot(self, starts, ends):
        if valid_date(ends) < valid_date(starts):
            raise ValueError("date_invalid")
        # One SQLite read transaction keeps report/export components consistent.
        with self.db.connection:
            self.db.connection.execute("BEGIN")
            return self._snapshot(starts, ends)

    def _snapshot(self, starts, ends):
        ledger = self.rows(
            "SELECT l.*,s.name AS student FROM ledger l JOIN students s "
            "ON s.id=l.student_id WHERE occurred<=? ORDER BY occurred,l.id",
            (ends,),
        )
        period = [r for r in ledger if r["occurred"] >= starts]
        currencies = sorted({r["currency"] for r in ledger})
        financial = []
        for currency in currencies:
            selected = [r for r in period if r["currency"] == currency and not r["voided"]]
            cumulative = [r for r in ledger if r["currency"] == currency and not r["voided"]]
            balances = {}
            for row in cumulative:
                balances[row["student_id"]] = balances.get(row["student_id"], 0) + (
                    row["amount"] if row["kind"] == "charge" else -row["amount"]
                )
            financial.append(
                dict(
                    currency=currency,
                    charged=sum(r["amount"] for r in selected if r["kind"] == "charge"),
                    received=sum(r["amount"] for r in selected if r["kind"] == "payment"),
                    outstanding=sum(max(0, v) for v in balances.values()),
                    credit=sum(max(0, -v) for v in balances.values()),
                )
            )
        lessons = self.rows(
            "SELECT l.*,s.name AS student,t.name AS teacher,COALESCE(a.state,'pending') "
            "AS attendance FROM lessons l JOIN students s ON s.id=l.student_id JOIN "
            "teachers t ON t.id=l.teacher_id LEFT JOIN attendance a ON a.lesson_id=l.id "
            "WHERE substr(l.starts,1,10) BETWEEN ? AND ? ORDER BY l.starts,l.id",
            (starts, ends),
        )
        sessions = self.rows(
            "SELECT p.*,s.name AS student FROM practice_sessions p JOIN students s "
            "ON s.id=p.student_id WHERE p.occurred BETWEEN ? AND ? AND p.voided=0 "
            "ORDER BY p.occurred,p.id",
            (starts, ends),
        )
        invoices = self.rows(
            "SELECT i.*,s.name AS student,p.name AS plan,c.voided AS voided "
            "FROM invoices i JOIN students s "
            "ON s.id=i.student_id JOIN enrollments e ON e.id=i.enrollment_id JOIN tuition_plans "
            "p ON p.id=e.plan_id JOIN ledger c ON c.id=i.charge_id WHERE 1=1 "
            "AND c.occurred<=? ORDER BY i.due,i.id",
            (ends,),
        )
        allocations = self.rows(
            "SELECT a.*,l.occurred,l.voided FROM allocations a JOIN ledger l "
            "ON l.id=a.payment_id WHERE l.occurred<=?",
            (ends,),
        )
        invoice_ids = {r["id"] for r in invoices}
        allocations = [r for r in allocations if r["invoice_id"] in invoice_ids]
        for invoice in invoices:
            invoice["paid"] = sum(
                a["amount"]
                for a in allocations
                if a["invoice_id"] == invoice["id"] and not a["voided"]
            )
            invoice["remaining"] = (
                0 if invoice["voided"] else max(0, invoice["amount"] - invoice["paid"])
            )
        findings = []
        invoice_ids = {r["id"] for r in invoices}
        allocations = [r for r in allocations if r["invoice_id"] in invoice_ids]
        for invoice in invoices:
            if invoice["due"] < ends and invoice["remaining"]:
                findings.append(
                    dict(
                        rule="overdue_invoice",
                        record=f"INV-{invoice['id']:05}",
                        detail=invoice["student"],
                        amount=invoice["remaining"],
                        currency=invoice["currency"],
                    )
                )
        allocated = {a["payment_id"] for a in allocations}
        for row in period:
            rule = (
                "voided_entry"
                if row["voided"]
                else "unallocated_payment"
                if row["kind"] == "payment" and row["id"] not in allocated
                else None
            )
            if rule:
                findings.append(
                    dict(
                        rule=rule,
                        record=f"TX-{row['id']:05}",
                        detail=row["void_reason"] or row["student"],
                        amount=row["amount"],
                        currency=row["currency"],
                    )
                )
        attendance = [r["attendance"] for r in lessons if r["status"] != "cancelled"]
        present, absent = attendance.count("present"), attendance.count("absent")
        return dict(
            starts=starts,
            ends=ends,
            financial=financial,
            ledger=period,
            ledger_through_end=ledger,
            lessons=lessons,
            sessions=sessions,
            invoices=invoices,
            allocations=allocations,
            findings=findings,
            lesson_count=len(attendance),
            present=present,
            absent=absent,
            attendance_rate=round(100 * present / (present + absent)) if present + absent else None,
            practice_minutes=sum(r["minutes"] for r in sessions),
            practice_students=len({r["student_id"] for r in sessions}),
        )

    def journal(self, limit=500):
        return self.rows("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,))

    def export_bundle(self, repository, starts, ends, path):
        data = self.snapshot(starts, ends)
        academy = repository.academy()
        payload = dict(
            format="academy-os-finance",
            version=1,
            generated_at=datetime.now(UTC).isoformat(),
            academy=dict(name=academy.name, country=academy.country, timezone=academy.timezone),
            period=dict(starts=starts, ends=ends),
            amount_encoding="integer_minor_units",
            currencies={
                r["currency"]: get_currency_precision(r["currency"]) for r in data["financial"]
            },
            transaction_scope="all entries through period end; summary flows use period start/end",
            transactions=data["ledger_through_end"],
            invoices=data["invoices"],
            allocations=data["allocations"],
            summary=data["financial"],
            findings=data["findings"],
        )
        files = {"finance.json": json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")}
        keys = (
            "id",
            "student_id",
            "student",
            "kind",
            "amount",
            "currency",
            "occurred",
            "method",
            "reference",
            "note",
            "voided",
            "void_reason",
        )
        files["transactions.csv"] = csv_text(
            keys, [[r[k] for k in keys] for r in data["ledger_through_end"]]
        ).encode("utf-8-sig")
        keys = ("currency", "charged", "received", "outstanding", "credit")
        files["summary.csv"] = csv_text(
            keys, [[r[k] for k in keys] for r in data["financial"]]
        ).encode("utf-8-sig")
        manifest = dict(
            format="academy-os-finance",
            version=1,
            files={name: hashlib.sha256(content).hexdigest() for name, content in files.items()},
        )
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
            archive.writestr("manifest.json", json.dumps(manifest, indent=2))
        return payload
