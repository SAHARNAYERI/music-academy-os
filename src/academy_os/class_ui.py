"""One manager-facing outcome form for scheduled, active and cancelled classes."""

import json
import weakref
from datetime import datetime
from decimal import Decimal

from babel.numbers import get_currency_precision
from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from academy_os.agenda import clock
from academy_os.agenda_ui import writable
from academy_os.business import minor_amount
from academy_os.class_lifecycle import ClassLifecycle, Trash
from academy_os.lesson_followup import LessonFollowup
from academy_os.operations_ui import action, fill_table, money, safe, table, text, wrap_scroll


class ClassStatusDialog(QDialog):
    def __init__(self, ops, academy, tr, changed, lesson_id, parent=None, target=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed, self.lesson_id = (
            ops,
            academy,
            tr,
            changed,
            lesson_id,
        )
        self.service = ClassLifecycle(ops.db)
        self.row = next(r for r in ops.lessons() if r["id"] == lesson_id)
        self.prior = self.service.details(lesson_id)
        review = next(
            (r for r in LessonFollowup(ops.db).reviews() if r["lesson_id"] == lesson_id), None
        )
        self.setWindowTitle(self.row["student"] + " · " + tr("class_outcome"))
        self.resize(660, 660)
        outer = QVBoxLayout(self)
        content = QWidget()
        form = QFormLayout(content)
        outer.addWidget(wrap_scroll(content))
        form.setSpacing(14)
        form.addRow(text(self.row["student"], "title"))
        form.addRow(
            text(self.row["starts"][:16].replace("T", " ") + " · " + self.row["teacher"], "eyebrow")
        )
        form.addRow(text(tr("class_help"), "", True))
        self.state = QComboBox()
        for state in ("scheduled", "started", "completed", "cancelled"):
            self.state.addItem(tr("class_" + state), state)
        self.state.setCurrentIndex(
            self.state.findData(
                target
                or (
                    (
                        "completed"
                        if datetime.fromisoformat(self.row["ends"]) <= clock(academy)
                        else self.prior["state"]
                    )
                    if self.prior["state"] in ("scheduled", "started")
                    else self.prior["state"]
                )
            )
        )
        form.addRow(tr("status"), self.state)
        self.attendance = QComboBox()
        for outcome in ("present", "absent", "excused"):
            self.attendance.addItem(tr(outcome), outcome)
        self.attendance.setCurrentIndex(max(0, self.attendance.findData(self.row["attendance"])))
        form.addRow(tr("attendance"), self.attendance)
        self.happened = QCheckBox(tr("class_happened"))
        self.happened.setChecked(self.prior["state"] in ("started", "completed"))
        form.addRow(self.happened)
        self.actual_start = QDateTimeEdit(
            QDateTime.fromString(
                (self.prior["started_at"] or self.row["starts"])[:19], "yyyy-MM-ddTHH:mm:ss"
            )
        )
        self.actual_start.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.actual_start.setCalendarPopup(True)
        form.addRow(tr("class_actual_start"), self.actual_start)
        self.minutes = QSpinBox()
        self.minutes.setRange(5, 480)
        self.minutes.setSuffix(" min")
        self.minutes.setValue(review["actual_minutes"] if review else self.prior["planned_minutes"])
        form.addRow(tr("actual_minutes"), self.minutes)
        self.fee = QLineEdit(
            str(self.prior["fixed_fee"] / 10 ** get_currency_precision(academy.currency))
        )
        form.addRow(tr("class_fixed") + " · " + academy.currency, self.fee)
        self.bill = QCheckBox(tr("class_bill"))
        monthly = ops.rows(
            "SELECT id FROM enrollments WHERE student_id=? AND status='active'",
            (self.row["student_id"],),
        )
        self.bill.setChecked(bool(review["charged"]) if review else not monthly)
        self.monthly = bool(monthly)
        self.overtime = QCheckBox(tr("class_overtime"))
        self.overtime.setChecked(True)
        form.addRow(self.bill)
        form.addRow(self.overtime)
        self.reason = QLineEdit(self.prior["reason"])
        form.addRow(tr("class_reason"), self.reason)
        self.amount = text("", "section", True)
        form.addRow(self.amount)
        form.addRow(text(tr("class_credit"), "", True))
        for signal in (
            self.minutes.valueChanged,
            self.fee.textChanged,
            self.state.currentIndexChanged,
            self.bill.toggled,
            self.overtime.toggled,
        ):
            signal.connect(self.quote)
        footer = QHBoxLayout()
        self.save_button = action(tr("save"), self.save, True)
        footer.addWidget(self.save_button, 1)
        footer.addWidget(action(tr("close"), self.reject))
        outer.addLayout(footer)
        self.attendance.currentIndexChanged.connect(self.attendance_changed)
        self.quote()

    def attendance_changed(self, *_):
        from academy_os.storage import Repository
        from academy_os.workflow import rules

        state = self.attendance.currentData()
        policy = rules(Repository(self.ops.db))
        self.bill.setChecked(
            not self.monthly
            if state == "present"
            else state == "absent" and policy["absence"] == "charge"
        )
        self.quote()

    def total(self):
        fee = self.base_fee()
        if self.overtime.isChecked():
            planned = max(5, self.prior["planned_minutes"])
            fee += (fee * max(0, self.minutes.value() - planned) + planned // 2) // planned
        return fee

    def base_fee(self):
        try:
            if Decimal(self.fee.text().strip().replace(",", ".")) == 0:
                return 0
        except ArithmeticError:
            pass
        return minor_amount(self.fee.text(), self.academy.currency)

    def quote(self, *_):
        try:
            fee = (
                self.total()
                if self.bill.isChecked() and self.state.currentData() == "completed"
                else 0
            )
            self.amount.setText(
                self.tr("review_total") + " · " + money(fee, self.academy.currency, self.tr)
            )
        except ValueError:
            self.amount.setText(self.tr("amount_invalid"))

    def save(self):
        def commit():
            if (
                self.state.currentData() == "completed"
                and self.attendance.currentData() == "present"
                and not self.happened.isChecked()
            ):
                raise ValueError("class_required")
            base = self.base_fee()
            total = self.total() if self.bill.isChecked() else 0
            if (
                QMessageBox.question(
                    self,
                    self.tr("class_outcome"),
                    self.tr("class_confirm") + "\n" + self.amount.text(),
                )
                != QMessageBox.Yes
            ):
                return
            self.service.change(
                self.lesson_id,
                self.state.currentData(),
                self.minutes.value(),
                total if self.state.currentData() == "completed" else base,
                self.reason.text(),
                self.bill.isChecked(),
                agreed_fee=base,
                started_at=self.actual_start.dateTime().toString("yyyy-MM-ddTHH:mm:ss"),
                attendance_state=self.attendance.currentData(),
            )
            self.changed()
            self.accept()

        if writable(self.ops.db):
            safe(self, self.tr, commit)


class TrashDialog(QDialog):
    def __init__(self, ops, tr, changed, parent=None):
        super().__init__(parent)
        self.ops, self.tr, self.changed = ops, tr, changed
        self.service = Trash(ops.db)
        self.setWindowTitle(tr("trash_title"))
        self.resize(850, 540)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("trash_title"), "title"))
        layout.addWidget(text(tr("trash_help"), "", True))
        self.table = table([tr("person_name"), tr("trash_kind"), tr("date")])
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(action(tr("restore"), self.restore, True))
        buttons.addWidget(action(tr("trash_purge"), self.purge))
        buttons.addWidget(action(tr("close"), self.reject))
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self):
        self.rows = self.service.items()
        fill_table(
            self.table,
            [
                (
                    json.loads(r["snapshot"]).get("name", "Class #" + str(r["record_id"])),
                    self.tr(r["kind"]),
                    r["deleted_at"][:16].replace("T", " "),
                )
                for r in self.rows
            ],
        )

    def selected(self):
        index = self.table.currentRow()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def restore(self):
        row = self.selected()
        if (
            row
            and writable(self.ops.db)
            and safe(self, self.tr, lambda: self.service.restore(row["id"]))
        ):
            self.changed()
            self.refresh()

    def purge(self):
        row = self.selected()
        if not row:
            return
        value, ok = QInputDialog.getText(self, self.tr("trash_purge"), self.tr("trash_purge_help"))
        if ok and safe(self, self.tr, lambda: self.service.purge(row["id"], value)):
            self.changed()
            self.refresh()


def prompt_due_classes(window, now):
    """One unobtrusive review prompt per due class per app session; never infer attendance."""
    seen = getattr(window, "class_prompt_seen", set())
    due = [
        r
        for r in window.ops.lessons(day=now.date().isoformat())
        if r["status"] == "scheduled"
        and r["manager_state"] != "completed"
        and datetime.fromisoformat(r["ends"]) <= now
        and r["id"] not in seen
    ]
    if not due or getattr(window, "class_prompt", None):
        return
    window.class_prompt_seen = seen | {r["id"] for r in due}
    dialog = QMessageBox(window)
    dialog.setWindowTitle(window.tr("class_due"))
    dialog.setText(window.tr("class_due_help"))
    dialog.setInformativeText("\n".join(r["student"] + " · " + r["starts"][11:16] for r in due[:8]))
    dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    dialog.button(QMessageBox.Yes).setText(window.tr("class_outcome"))
    dialog.button(QMessageBox.No).setText(window.tr("class_later"))
    dialog.setAttribute(Qt.WA_DeleteOnClose)

    owner = weakref.ref(window)

    def closed(result):
        current = owner()
        if current is not None:
            current.class_prompt = None
            if result == QMessageBox.Yes and not getattr(current, "closing", False):

                def review():
                    current.navigate("schedule")
                    page = current.operation_pages["schedule"]
                    page.filter.clear()
                    page.go_today()
                    if any(r["id"] == due[0]["id"] for r in page.rows):
                        page.select_visual(due[0]["id"])
                        page.outcome()

                if writable(current.ops.db):
                    safe(current, current.tr, review)

    dialog.finished.connect(closed)
    window.class_prompt = dialog
    dialog.show()
