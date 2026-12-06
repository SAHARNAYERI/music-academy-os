"""A full student workspace with month controls and direct class/payment actions."""

from babel.dates import get_day_names
from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from academy_os.billing import Billing
from academy_os.business import minor_amount
from academy_os.experience import student_month
from academy_os.operations_ui import (
    LessonDialog,
    StudentProfile,
    TransactionDialog,
    action,
    card,
    clear_layout,
    fill_table,
    money,
    safe,
    table,
    text,
    today,
    wrap_scroll,
)


class StudentWorkspace(QDialog):
    def __init__(self, ops, academy, theme, tr, changed, student_id, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.theme, self.tr, self.changed, self.student_id = (
            ops,
            academy,
            theme,
            tr,
            changed,
            student_id,
        )
        self.setWindowTitle(
            ops.entity("students", student_id)["name"] + " · " + tr("workspace_open")
        )
        self.resize(1120, 710)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(text(ops.entity("students", student_id)["name"], "title"), 1)
        self.month = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.month.setDisplayFormat("MMMM yyyy")
        self.month.setCalendarPopup(True)
        top.addWidget(self.month)
        top.addWidget(action(tr("add_lesson"), self.add_lesson, True))
        top.addWidget(action(tr("add_payment"), self.payment, True))
        from academy_os.manager_ui import open_manager_desk

        top.addWidget(
            action(
                tr("mgr_payments"),
                lambda: open_manager_desk(self, ops, academy, tr, changed, student_id),
            )
        )
        layout.addLayout(top)
        quick = QHBoxLayout()
        quick.addWidget(action(tr("student_week"), self.weekly, True))
        quick.addWidget(action(tr("monthly_tuition"), self.monthly))
        layout.addLayout(quick)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.overview = QWidget()
        self.summary = QVBoxLayout(self.overview)
        self.tabs.addTab(wrap_scroll(self.overview), tr("monthly_stats"))
        schedule = QWidget()
        sl = QVBoxLayout(schedule)
        self.classes = table(
            [tr(k) for k in ("start", "end", "teacher_id", "room_id", "status", "attendance_page")]
        )
        sl.addWidget(self.classes)
        row = QHBoxLayout()
        row.addWidget(action(tr("edit"), self.edit_lesson))
        row.addWidget(action(tr("cancel_lesson"), self.cancel))
        row.addWidget(action(tr("lesson_review"), self.review_lesson))
        for state in ("present", "absent", "excused", "pending"):
            row.addWidget(action(tr(state), lambda checked=False, s=state: self.mark(s)))
        sl.addLayout(row)
        self.classes.itemDoubleClicked.connect(lambda *_: self.edit_lesson())
        self.tabs.addTab(schedule, tr("schedule"))
        finance = QWidget()
        finance_layout = QVBoxLayout(finance)
        self.finance_sections = QTabWidget()
        finance_layout.addWidget(self.finance_sections)
        monthly = QWidget()
        fl = QVBoxLayout(monthly)
        self.finance_sections.addTab(monthly, tr("monthly_stats"))
        fl.addWidget(text(tr("month_due"), "section"))
        self.invoices = table([tr("date"), tr("amount"), tr("balance"), tr("status")])
        self.invoices.setMaximumHeight(200)
        fl.addWidget(self.invoices)
        fl.addWidget(action(tr("add_payment"), self.pay_invoice))
        fl.addWidget(text(tr("history"), "section"))
        self.transactions = table(
            [tr(k) for k in ("date", "payment", "amount", "method", "reference", "status")]
        )
        fl.addWidget(self.transactions)
        fl.addWidget(text(tr("debt_basis"), "", True))
        sessions = QWidget()
        session_layout = QVBoxLayout(sessions)
        self.session_summary = text("", "section", True)
        session_layout.addWidget(self.session_summary)
        session_layout.addWidget(text(tr("lesson_finance_basis"), "", True))
        self.session_finance = table(
            [tr(k) for k in ("start", "actual_minutes", "charged", "payment", "balance")]
        )
        session_layout.addWidget(self.session_finance, 1)
        session_layout.addWidget(action(tr("pay_this_lesson"), self.pay_session, True))
        self.finance_sections.addTab(sessions, tr("lesson_accounts"))
        self.tabs.addTab(finance, tr("finance"))
        self.profile = StudentProfile(ops, academy, theme, tr, self.updated, student_id)
        self.tabs.addTab(self.profile, tr("profile_terms"))
        self.month.dateChanged.connect(self.refresh)
        self.refresh()
        if ops.db.security_enabled and (
            not ops.db.write_enabled or not ops.db.user or ops.db.user["role"] == "viewer"
        ):
            from PySide6.QtWidgets import QPushButton

            for button in self.findChildren(QPushButton):
                button.setEnabled(False)

    def weekly(self):
        from academy_os.followup_ui import StudentWeekDialog

        StudentWeekDialog(
            self.ops, self.academy, self.tr, self.updated, self.student_id, self
        ).exec()

    def monthly(self):
        from academy_os.followup_ui import MonthlyTuitionDialog

        MonthlyTuitionDialog(
            self.ops, self.academy, self.tr, self.updated, self.student_id, self
        ).exec()

    def review_lesson(self):
        from academy_os.followup_ui import LessonReviewDialog

        index = self.classes.currentRow()
        if 0 <= index < len(self.lesson_rows):
            row = self.lesson_rows[index]
            if row:
                LessonReviewDialog(
                    self.ops, self.academy, self.tr, self.updated, row["id"], self
                ).exec()

    def pay_session(self):
        from academy_os.followup_ui import LessonPaymentDialog
        from academy_os.lesson_followup import LessonFollowup

        index = self.session_finance.currentRow()
        if 0 <= index < len(self.review_rows):
            row = self.review_rows[index]
            if row["remaining"]:
                LessonPaymentDialog(
                    LessonFollowup(self.ops.db), self.academy, self.tr, self.updated, row, self
                ).exec()

    def refresh(self, *_):
        current = self.month.date().toString("yyyy-MM-dd")
        result = student_month(self.ops.db, self.student_id, self.academy.currency, current)
        clear_layout(self.summary)
        student = result["student"]
        terms, tl = card(self.tr("profile_terms"))
        tl.addWidget(text(student["instrument"] + " · " + student["level"], "section"))
        tl.addWidget(
            text(
                self.tr("lesson_fee")
                + " · "
                + money(
                    student["lesson_fee"], student["fee_currency"] or self.academy.currency, self.tr
                )
                + " · "
                + str(student["duration_minutes"])
                + " "
                + self.tr("minutes")
            )
        )
        tl.addWidget(text(self.tr("pattern_help"), "eyebrow", True))
        if not student["lesson_fee"]:
            tl.addWidget(text(self.tr("missing_fee"), "", True))
        billing = Billing(self.ops.db)
        plans = {r["id"]: r for r in billing.plans()}
        for enrollment in billing.enrollments():
            if enrollment["student_id"] == self.student_id and enrollment["status"] == "active":
                plan = plans[enrollment["plan_id"]]
                tl.addWidget(
                    text(
                        plan["name"]
                        + " · "
                        + money(plan["amount"], plan["currency"], self.tr)
                        + " · "
                        + str(plan["interval_months"])
                        + " "
                        + self.tr("checkout_months"),
                        "",
                        True,
                    )
                )
        names = get_day_names(locale=self.tr.language)
        tl.addWidget(
            text(
                self.tr("attendance_pattern")
                + " · "
                + (
                    " / ".join(names[d] + " " + time for d, time in result["patterns"])
                    or self.tr("no_next")
                ),
                "",
                True,
            )
        )
        self.summary.addWidget(terms)
        row = QHBoxLayout()
        for key in ("present", "absent", "cancelled", "pending"):
            tile, body = card(self.tr(key))
            body.addWidget(text(result[key], "metric"))
            row.addWidget(tile)
        self.summary.addLayout(row)
        for key, label in (
            ("invoice_due", "month_due"),
            ("paid", "month_paid"),
            ("charged", "month_charged"),
            ("balance", "account_balance"),
        ):
            tile, body = card(self.tr(label))
            body.addWidget(text(money(result[key], self.academy.currency, self.tr), "metric"))
            self.summary.addWidget(tile)
        self.summary.addWidget(text(self.tr("debt_basis"), "", True))
        self.summary.addStretch()
        self.lesson_rows = result["lessons"]
        from academy_os.lesson_followup import LessonFollowup

        self.review_rows = [
            r
            for r in LessonFollowup(self.ops.db).reviews(self.student_id)
            if r["starts"][:7] == current[:7]
        ]
        charged = [r for r in self.review_rows if r["charged"] and not r["voided"]]
        paid = sum(r["remaining"] == 0 for r in charged)
        self.session_summary.setText(
            self.tr("lesson_payment_counts").format(paid=paid, unpaid=len(charged) - paid)
        )
        fill_table(
            self.session_finance,
            [
                (
                    r["starts"][:16].replace("T", " "),
                    r["actual_minutes"],
                    money(0 if r["voided"] else r["charged"], r["currency"], self.tr),
                    money(r["paid"], r["currency"], self.tr),
                    money(r["remaining"], r["currency"], self.tr),
                )
                for r in self.review_rows
            ],
        )
        fill_table(
            self.classes,
            [
                (
                    r["starts"][:16].replace("T", " "),
                    r["ends"][11:16],
                    r["teacher"],
                    r["room"],
                    self.tr(r["status"]),
                    self.tr(r["attendance"]) if r["status"] != "cancelled" else "—",
                )
                for r in self.lesson_rows
            ],
        )
        self.invoice_rows = result["invoices"]
        fill_table(
            self.invoices,
            [
                (
                    r["due"],
                    money(r["amount"], r["currency"], self.tr),
                    money(r["remaining"], r["currency"], self.tr),
                    self.tr(r["state"]),
                )
                for r in self.invoice_rows
            ],
        )
        fill_table(
            self.transactions,
            [
                (
                    r["occurred"],
                    self.tr(r["kind"]),
                    money(r["amount"], r["currency"], self.tr),
                    r["method"],
                    r["reference"],
                    self.tr("voided") if r["voided"] else "—",
                )
                for r in self.ops.ledger(self.student_id)
            ],
        )

    def updated(self):
        self.changed()
        self.refresh()
        self.profile.refresh()

    def add_lesson(self):
        dialog = LessonDialog(
            self.ops,
            self.academy,
            self.tr,
            parent=self,
            student_id=self.student_id,
            day=self.month.date().toString("yyyy-MM-dd"),
        )
        if dialog.exec() == QDialog.Accepted:
            self.updated()
            self.tabs.setCurrentIndex(1)

    def payment(self):
        if (
            TransactionDialog(
                self.ops, self.academy, self.tr, student_id=self.student_id, parent=self
            ).exec()
            == QDialog.Accepted
        ):
            self.updated()

    def selected(self):
        index = self.classes.currentRow()
        return self.lesson_rows[index] if 0 <= index < len(self.lesson_rows) else None

    def edit_lesson(self):
        row = self.selected()
        if (
            row
            and row["status"] == "scheduled"
            and LessonDialog(self.ops, self.academy, self.tr, row, self).exec() == QDialog.Accepted
        ):
            self.updated()

    def mark(self, state):
        row = self.selected()
        if row and safe(self, self.tr, lambda: self.ops.mark_attendance(row["id"], state)):
            self.updated()

    def cancel(self):
        row = self.selected()
        if row:
            from academy_os.class_ui import ClassStatusDialog

            ClassStatusDialog(
                self.ops, self.academy, self.tr, self.updated, row["id"], self, "cancelled"
            ).exec()

    def pay_invoice(self):
        index = self.invoices.currentRow()
        if not 0 <= index < len(self.invoice_rows):
            return
        invoice = self.invoice_rows[index]
        if invoice["remaining"] <= 0:
            return
        amount, ok = QInputDialog.getText(
            self, self.tr("add_payment"), self.tr("amount") + " · " + invoice["currency"]
        )
        if ok and safe(
            self,
            self.tr,
            lambda: Billing(self.ops.db).pay(
                invoice["id"], minor_amount(amount, invoice["currency"]), today(self.academy)
            ),
        ):
            self.updated()
