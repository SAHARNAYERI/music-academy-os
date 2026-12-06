"""One manager desk for amounts due, pending receipts and explicit settlement."""

import copy

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QTabWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from academy_os.business import minor_amount
from academy_os.locale import weekdays
from academy_os.manager_finance import ManagerFinance
from academy_os.operations_ui import (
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
from academy_os.storage import Repository


class HoursRow(QWidget):
    def __init__(self, intervals, tr):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.open = QCheckBox(tr("mgr_open"))
        self.open.setChecked(bool(intervals))
        row.addWidget(self.open)
        self.times = []
        for value in intervals[0] if intervals else ["09:00", "14:00"]:
            widget = QTimeEdit(QTime.fromString(value, "HH:mm"))
            widget.setDisplayFormat("HH:mm")
            self.times.append(widget)
            row.addWidget(widget)
        self.second = QCheckBox(tr("mgr_second"))
        self.second.setChecked(len(intervals) > 1)
        row.addWidget(self.second)
        for value in intervals[1] if len(intervals) > 1 else ["15:00", "20:00"]:
            widget = QTimeEdit(QTime.fromString(value, "HH:mm"))
            widget.setDisplayFormat("HH:mm")
            self.times.append(widget)
            row.addWidget(widget)
        self.open.toggled.connect(self.update_enabled)
        self.second.toggled.connect(self.update_enabled)
        self.update_enabled()

    def update_enabled(self, *_):
        self.second.setEnabled(self.open.isChecked())
        for i, widget in enumerate(self.times):
            widget.setEnabled(self.open.isChecked() and (i < 2 or self.second.isChecked()))

    def values(self):
        if not self.open.isChecked():
            return []
        values = [w.time().toString("HH:mm") for w in self.times]
        return [values[:2], values[2:]] if self.second.isChecked() else [values[:2]]

    def load(self, intervals):
        self.open.setChecked(bool(intervals))
        self.second.setChecked(len(intervals) > 1)
        values = (intervals[0] if intervals else ["09:00", "14:00"]) + (
            intervals[1] if len(intervals) > 1 else ["15:00", "20:00"]
        )
        for widget, value in zip(self.times, values, strict=True):
            widget.setTime(QTime.fromString(value, "HH:mm"))


class DayHoursDialog(QDialog):
    def __init__(self, academy, tr, parent=None):
        super().__init__(parent)
        self.academy, self.tr = copy.deepcopy(academy), tr
        self.setWindowTitle(tr("mgr_hours"))
        self.resize(880, 650)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("mgr_hours_help"), "", True))
        tabs = QTabWidget()
        week = QWidget()
        grid = QGridLayout(week)
        self.days = []
        for i, name in enumerate(weekdays(tr.language)):
            intervals = academy.daily_hours.get(
                str(i), [[academy.opens, academy.closes]] if i in academy.working_days else []
            )
            row = HoursRow(intervals, tr)
            self.days.append(row)
            grid.addWidget(text(name), i, 0)
            grid.addWidget(row, i, 1)
        tabs.addTab(wrap_scroll(week), tr("days"))
        dates = QWidget()
        body = QVBoxLayout(dates)
        self.exceptions = copy.deepcopy(academy.date_hours)
        self.list = table([tr("date"), tr("mgr_hours")])
        body.addWidget(self.list)
        self.day = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        body.addWidget(self.day)
        self.exception = HoursRow([["09:00", "14:00"]], tr)
        body.addWidget(self.exception)
        buttons = QHBoxLayout()
        buttons.addWidget(action(tr("save"), self.set_exception))
        buttons.addWidget(action(tr("mgr_remove_date"), self.remove_exception))
        body.addLayout(buttons)
        self.list.itemSelectionChanged.connect(self.select_exception)
        tabs.addTab(dates, tr("mgr_date_hours"))
        layout.addWidget(tabs, 1)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        reset = buttons.addButton(tr("mgr_general_hours"), QDialogButtonBox.ResetRole)
        reset.clicked.connect(self.general_hours)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh_dates()

    def general_hours(self):
        self.academy.daily_hours = {}
        self.academy.date_hours = self.exceptions
        if safe(self, self.tr, self.academy.validate):
            self.accept()

    def refresh_dates(self):
        self.date_rows = sorted(self.exceptions)
        fill_table(
            self.list,
            [
                (
                    day,
                    " / ".join(" - ".join(p) for p in self.exceptions[day])
                    or self.tr("mgr_closed"),
                )
                for day in self.date_rows
            ],
        )

    def set_exception(self):
        self.exceptions[self.day.date().toString("yyyy-MM-dd")] = self.exception.values()
        self.refresh_dates()

    def remove_exception(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.date_rows):
            self.exceptions.pop(self.date_rows[row])
            self.refresh_dates()

    def select_exception(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.date_rows):
            self.day.setDate(QDate.fromString(self.date_rows[row], "yyyy-MM-dd"))
            self.exception.load(self.exceptions[self.date_rows[row]])

    def save(self):
        def commit():
            self.academy.daily_hours = {str(i): row.values() for i, row in enumerate(self.days)}
            self.academy.date_hours = self.exceptions
            self.academy.working_days = [
                i for i, row in enumerate(self.days) if row.open.isChecked()
            ]
            self.academy.validate()

        if safe(self, self.tr, commit):
            self.accept()


class ReceiptReportDialog(QDialog):
    def __init__(self, service, academy, tr, student_id=None, record=None, parent=None):
        super().__init__(parent)
        self.service, self.academy, self.tr, self.record = service, academy, tr, record
        self.currency = record["currency"] if record else academy.currency
        self.setWindowTitle(tr("mgr_new_report"))
        self.resize(580, 480)
        form = QFormLayout(self)
        form.addRow(text(tr("mgr_receipt_help"), "", True))
        self.student = QComboBox()
        for s in service.entities("students", include_archived=True):
            self.student.addItem(s["name"], s["id"])
        target = record["student_id"] if record else student_id
        if target:
            self.student.setCurrentIndex(self.student.findData(target))
        self.amount = QLineEdit()
        self.day = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        self.method = QComboBox()
        from academy_os.transfer import PAYMENT_METHODS

        for m in PAYMENT_METHODS:
            self.method.addItem(tr("pay_" + m), m)
        self.reference, self.note = QLineEdit(), QLineEdit()
        for label, widget in (
            ("student_id", self.student),
            ("amount", self.amount),
            ("date", self.day),
            ("method", self.method),
            ("reference", self.reference),
            ("notes", self.note),
        ):
            form.addRow(tr(label) + (" · " + self.currency if label == "amount" else ""), widget)
        if record:
            from decimal import Decimal

            from babel.numbers import get_currency_precision

            self.amount.setText(
                str(Decimal(record["amount"]).scaleb(-get_currency_precision(record["currency"])))
            )
            self.day.setDate(QDate.fromString(record["occurred"], "yyyy-MM-dd"))
            self.method.setCurrentIndex(max(0, self.method.findData(record["method"])))
            self.reference.setText(record["reference"])
            self.note.setText(record["note"])
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def save(self):
        def commit():
            if self.student.currentData() is None:
                raise ValueError("person_name_required")
            self.identity = self.service.report(
                self.student.currentData(),
                minor_amount(self.amount.text(), self.currency),
                self.currency,
                self.day.date().toString("yyyy-MM-dd"),
                self.method.currentData(),
                self.reference.text(),
                self.note.text(),
                self.record["id"] if self.record else None,
            )

        if safe(self, self.tr, commit):
            self.accept()


class AllocationReview(QDialog):
    def __init__(self, record, plan, tr, confirm_receipt=True, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("mgr_review"))
        self.resize(660, 540)
        layout = QVBoxLayout(self)
        layout.addWidget(text(record["student"], "section"))
        layout.addWidget(text(money(record["amount"], record["currency"], tr), "metric"))
        layout.addWidget(text(record["occurred"] + " · " + record.get("reference", "")))
        layout.addWidget(text(tr("mgr_receipt_help"), "", True))
        self.allocate = QCheckBox(tr("mgr_allocate"))
        self.allocate.setChecked(True)
        self.allocate.setVisible(confirm_receipt)
        layout.addWidget(self.allocate)
        grid = table([tr("mgr_target"), tr("date"), tr("amount")])
        fill_table(
            grid,
            [
                (
                    tr("invoices" if r["kind"] == "invoice" else "lessons") + " #" + str(r["id"]),
                    r["day"],
                    money(r["amount"], record["currency"], tr),
                )
                for r in plan["items"]
            ],
        )
        layout.addWidget(grid, 1)
        self.credit = text("", "", True)
        layout.addWidget(self.credit)

        def allocation_changed(checked):
            grid.setVisible(checked)
            self.credit.setText(
                tr("mgr_credit")
                + ": "
                + money(plan["credit"] if checked else record["amount"], record["currency"], tr)
            )

        self.allocate.toggled.connect(allocation_changed)
        allocation_changed(True)
        self.checked = QCheckBox(tr("mgr_check") if confirm_receipt else tr("mgr_review"))
        layout.addWidget(self.checked)
        buttons = QDialogButtonBox()
        self.confirm = buttons.addButton(
            tr("mgr_confirm") if confirm_receipt else tr("save"), QDialogButtonBox.AcceptRole
        )
        self.confirm.setEnabled(False)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        self.checked.toggled.connect(self.confirm.setEnabled)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ManagerDesk(QWidget):
    def __init__(self, repo, academy, tr, changed, student_id=None):
        super().__init__()
        self.repo, self.academy, self.tr, self.changed = repo, academy, tr, changed
        self.service = ManagerFinance(repo.db)
        self.student_id = student_id
        layout = QVBoxLayout(self)
        self.stats = QHBoxLayout()
        layout.addLayout(self.stats)
        layout.addWidget(text(tr("mgr_debt_help"), "", True))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter"))
        layout.addWidget(self.filter)
        self.tabs = QTabWidget()
        self.accounts = table(
            [
                tr("student_id"),
                tr("mgr_net_due"),
                tr("mgr_account_credit"),
                tr("mgr_receipt_pending"),
            ]
        )
        self.tabs.addTab(self.accounts, tr("debtors"))
        self.receipts = table(
            [
                tr("student_id"),
                tr("date"),
                tr("amount"),
                tr("reference"),
                tr("status"),
                tr("reason"),
            ]
        )
        self.tabs.addTab(self.receipts, tr("mgr_payments"))
        layout.addWidget(self.tabs, 1)
        buttons = QHBoxLayout()
        self.new = action(tr("mgr_new_report"), self.new_report, True)
        self.edit = action(tr("edit"), self.edit_report)
        self.confirm = action(tr("mgr_confirm"), self.confirm_report, True)
        self.reject = action(tr("mgr_reject"), self.reject_report)
        self.credit = action(tr("mgr_existing_credit"), self.allocate_existing)
        for button in (self.new, self.edit, self.confirm, self.reject, self.credit):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        layout.addWidget(text(tr("mgr_receipt_help"), "", True))
        self.filter.textChanged.connect(self.refresh)
        self.receipts.itemSelectionChanged.connect(self.enable_actions)
        self.accounts.itemSelectionChanged.connect(self.enable_actions)
        self.tabs.currentChanged.connect(self.enable_actions)
        self.refresh()

    def refresh(self, *_):
        query = self.filter.text().casefold()
        self.account_rows = [
            r
            for r in self.service.accounts(self.academy.currency)
            if query in r["name"].casefold()
            and (self.student_id is None or r["id"] == self.student_id)
        ]
        self.report_rows = [
            r
            for r in self.service.reports(self.student_id)
            if query in (r["student"] + " " + r["reference"]).casefold()
        ]
        fill_table(
            self.accounts,
            [
                (
                    r["name"],
                    money(max(0, r["balance"]), self.academy.currency, self.tr),
                    money(max(0, -r["balance"]), self.academy.currency, self.tr),
                    money(r["pending"], self.academy.currency, self.tr),
                )
                for r in self.account_rows
            ],
        )
        fill_table(
            self.receipts,
            [
                (
                    r["student"],
                    r["occurred"],
                    money(r["amount"], r["currency"], self.tr),
                    r["reference"],
                    self.tr("voided") if r["voided"] else self.tr("mgr_receipt_" + r["status"]),
                    r["reason"],
                )
                for r in self.report_rows
            ],
        )
        from academy_os.followup_ui import bind_student_table

        for widget, rows in ((self.accounts, self.account_rows), (self.receipts, self.report_rows)):
            linked = [dict(r, student_id=r.get("student_id", r.get("id"))) for r in rows]
            bind_student_table(
                widget, linked, 0, self.service, self.academy, self.tr, self.changed, True
            )
        clear_layout(self.stats)
        for title, value in (
            ("mgr_net_due", sum(max(0, r["balance"]) for r in self.account_rows)),
            ("mgr_account_credit", sum(max(0, -r["balance"]) for r in self.account_rows)),
            ("mgr_receipt_pending", sum(r["pending"] for r in self.account_rows)),
        ):
            tile, body = card(self.tr(title))
            body.addWidget(text(money(value, self.academy.currency, self.tr), "metric"))
            self.stats.addWidget(tile)
        self.enable_actions()

    def selected_report(self):
        i = self.receipts.currentRow()
        return self.report_rows[i] if 0 <= i < len(self.report_rows) else None

    def selected_student(self):
        if self.tabs.currentIndex() == 1:
            r = self.selected_report()
            return r["student_id"] if r else self.student_id
        i = self.accounts.currentRow()
        return self.account_rows[i]["id"] if 0 <= i < len(self.account_rows) else self.student_id

    def enable_actions(self, *_):
        db = self.repo.db
        write = db.write_enabled and (
            not db.security_enabled or db.user and db.user["role"] in ("owner", "manager")
        )
        row = self.selected_report() if self.tabs.currentIndex() == 1 else None
        pending = bool(write and row and row["status"] == "pending")
        for button in (self.edit, self.confirm, self.reject):
            button.setEnabled(pending)
        self.new.setEnabled(bool(write))
        self.credit.setEnabled(bool(write and self.selected_student() is not None))

    def finished(self):
        self.refresh()
        self.changed()

    def new_report(self):
        dialog = ReceiptReportDialog(
            self.service, self.academy, self.tr, student_id=self.selected_student(), parent=self
        )
        if dialog.exec() == QDialog.Accepted:
            self.tabs.setCurrentIndex(1)
            self.finished()
            for i, row in enumerate(self.report_rows):
                if row["id"] == dialog.identity:
                    self.receipts.selectRow(i)

    def edit_report(self):
        row = self.selected_report()
        if (
            row
            and ReceiptReportDialog(
                self.service, self.academy, self.tr, record=row, parent=self
            ).exec()
            == QDialog.Accepted
        ):
            self.finished()

    def confirm_report(self):
        row = self.selected_report()
        if not row:
            return
        plan = self.service.allocation_plan(
            row["student_id"], row["currency"], row["amount"], row["occurred"]
        )
        dialog = AllocationReview(row, plan, self.tr, parent=self)
        if dialog.exec() == QDialog.Accepted and safe(
            self,
            self.tr,
            lambda: self.service.confirm(
                row["id"], dialog.allocate.isChecked(), expected=plan, expected_report=row
            ),
        ):
            self.finished()

    def reject_report(self):
        row = self.selected_report()
        if not row:
            return
        reason, ok = QInputDialog.getText(self, self.tr("mgr_reject"), self.tr("reason"))
        if ok and safe(self, self.tr, lambda: self.service.reject(row["id"], reason)):
            self.finished()

    def allocate_existing(self):
        student = self.selected_student()
        choices = []
        for row in self.service.ledger(student):
            if (
                row["kind"] == "payment"
                and not row["voided"]
                and row["currency"] == self.academy.currency
            ):
                _, available = self.service.remaining_payment(row["id"])
                if available:
                    choices.append((row, available))
        if not choices:
            QMessageBox.information(self, self.tr("mgr_existing_credit"), self.tr("mgr_no_targets"))
            return
        labels = [
            f"#{r['id']} · {r['occurred']} · " + money(n, r["currency"], self.tr)
            for r, n in choices
        ]
        label, ok = QInputDialog.getItem(
            self, self.tr("mgr_existing_credit"), self.tr("payment"), labels, 0, False
        )
        if not ok:
            return
        row, available = choices[labels.index(label)]
        plan = self.service.allocation_plan(student, row["currency"], available, row["occurred"])
        if not plan["items"]:
            QMessageBox.information(self, self.tr("mgr_existing_credit"), self.tr("mgr_no_targets"))
            return
        dialog = AllocationReview(dict(row, amount=available), plan, self.tr, False, self)
        if dialog.exec() == QDialog.Accepted and safe(
            self, self.tr, lambda: self.service.allocate(row["id"], expected=plan)
        ):
            self.finished()


def review_receipt_report(parent, ops, academy, tr, changed, report_id):
    service = ManagerFinance(ops.db)
    row = next((r for r in service.reports() if r["id"] == report_id), None)
    if not row or row["status"] != "pending":
        if hasattr(parent, "refresh"):
            parent.refresh()
        return
    plan = service.allocation_plan(
        row["student_id"], row["currency"], row["amount"], row["occurred"]
    )
    review = AllocationReview(row, plan, tr, parent=parent)
    if review.exec() == QDialog.Accepted and safe(
        parent,
        tr,
        lambda: service.confirm(
            row["id"], review.allocate.isChecked(), expected=plan, expected_report=row
        ),
    ):
        changed()
    if hasattr(parent, "refresh"):
        parent.refresh()


def open_manager_desk(
    parent, ops, academy, tr, changed, student_id=None, report_id=None, allocate=False
):
    from PySide6.QtCore import QTimer

    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("manager_desk"))
    dialog.resize(1100, 720)
    layout = QVBoxLayout(dialog)
    desk = ManagerDesk(Repository(ops.db), academy, tr, changed, student_id)
    layout.addWidget(desk)
    if report_id is not None:
        desk.tabs.setCurrentIndex(1)
        for i, row in enumerate(desk.report_rows):
            if row["id"] == report_id:
                desk.receipts.selectRow(i)
                break
    if allocate:
        QTimer.singleShot(0, desk.allocate_existing)
    dialog.exec()
    if hasattr(parent, "refresh"):
        parent.refresh()
