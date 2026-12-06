"""Student-first weekly planning and short post-class reviews."""

from datetime import datetime

from babel.dates import get_day_names
from PySide6.QtCore import QDate, Qt, QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from academy_os.agenda import WeeklyTimetable, clock
from academy_os.agenda_ui import writable
from academy_os.lesson_followup import LessonFollowup, save_student_week
from academy_os.operations_ui import action, money, safe, text, wrap_scroll


def student_dialog(ops, academy, tr, changed, student_id, parent, finance=False):
    from academy_os.storage import Repository
    from academy_os.student_workspace import StudentWorkspace

    dialog = StudentWorkspace(
        ops, academy, Repository(ops.db).theme(), tr, changed, student_id, parent
    )
    if finance:
        dialog.tabs.setCurrentIndex(2)
    dialog.exec()


def bind_student_table(widget, rows, column, ops, academy, tr, changed, finance=False):
    from PySide6.QtCore import Qt

    for index, row in enumerate(rows):
        item = widget.item(index, column)
        if item:
            item.setData(Qt.UserRole + 1, row["student_id"])
            item.setToolTip(tr("workspace_open"))
    if not getattr(widget, "student_bound", False):

        def clicked(item):
            identity = item.data(Qt.UserRole + 1)
            if identity is not None:
                safe(
                    widget,
                    tr,
                    lambda: student_dialog(ops, academy, tr, changed, identity, widget, finance),
                )

        widget.itemClicked.connect(clicked)
        widget.student_bound = True


class StudentWeekDialog(QDialog):
    def __init__(self, ops, academy, tr, changed, student_id, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed, self.student_id = (
            ops,
            academy,
            tr,
            changed,
            student_id,
        )
        student = ops.entity("students", student_id)
        self.setWindowTitle(student["name"] + " · " + tr("student_week"))
        self.resize(930, 660)
        layout = QVBoxLayout(self)
        layout.addWidget(text(student["name"], "title"))
        layout.addWidget(text(tr("student_week_help"), "", True))
        area = QWidget()
        grid = QGridLayout(area)
        grid.setAlignment(Qt.AlignTop)
        grid.setRowStretch(8, 1)
        for col, key in enumerate(("day_view", "start", "minutes", "teacher_id")):
            grid.addWidget(text(tr(key), "eyebrow"), 0, col)
        rules = [
            r
            for r in WeeklyTimetable(ops.db, academy).rules()
            if r["student_id"] == student_id and r["active"]
        ]
        names = get_day_names(locale=tr.language)
        teachers = ops.entities("teachers")
        self.fields = []
        for weekday in range(7):
            rule = next((r for r in rules if r["weekday"] == weekday), None)
            selected = QCheckBox(names[weekday])
            selected.setChecked(rule is not None)
            time = QTimeEdit(QTime.fromString(rule["time"] if rule else "17:00", "HH:mm"))
            time.setDisplayFormat("HH:mm")
            minutes = QSpinBox()
            minutes.setRange(5, 480)
            minutes.setValue(rule["minutes"] if rule else student["duration_minutes"])
            teacher = QComboBox()
            for entry in teachers:
                teacher.addItem(entry["name"], entry["id"])
            teacher.setCurrentIndex(
                max(0, teacher.findData(rule["teacher_id"] if rule else student["teacher_id"]))
            )
            for field in (time, minutes, teacher):
                field.setEnabled(selected.isChecked())
                selected.toggled.connect(field.setEnabled)
            for col, widget in enumerate((selected, time, minutes, teacher)):
                grid.addWidget(widget, weekday + 1, col)
            self.fields.append((weekday, selected, time, minutes, teacher))
        layout.addWidget(wrap_scroll(area), 1)
        buttons = QHBoxLayout()
        save = action(tr("save"), self.save, True)
        save.setEnabled(writable(ops.db))
        buttons.addWidget(save)
        buttons.addWidget(action(tr("weekly_timetable"), self.advanced))
        buttons.addWidget(action(tr("close"), self.reject))
        layout.addLayout(buttons)
        if len({r["weekday"] for r in rules}) != len(rules):
            save.setEnabled(False)
            layout.addWidget(text(tr("weekly_multiple_slots"), "", True))

    def advanced(self):
        from academy_os.agenda_ui import WeeklyManager

        WeeklyManager(
            self.ops, self.academy, self.tr, self.changed, self, student_id=self.student_id
        ).exec()
        self.accept()

    def save(self):
        slots = [
            dict(
                weekday=day,
                time=time.time().toString("HH:mm"),
                minutes=minutes.value(),
                teacher_id=teacher.currentData(),
            )
            for day, check, time, minutes, teacher in self.fields
            if check.isChecked()
        ]
        if (
            writable(self.ops.db)
            and QMessageBox.question(
                self, self.tr("student_week"), self.tr("weekly_change_confirm")
            )
            == QMessageBox.Yes
        ):
            if safe(
                self,
                self.tr,
                lambda: save_student_week(self.ops.db, self.academy, self.student_id, slots, None),
            ):
                self.changed()
                self.accept()


class LegacyLessonReviewDialog(QDialog):
    def __init__(self, ops, academy, tr, changed, lesson_id, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed, self.lesson_id = (
            ops,
            academy,
            tr,
            changed,
            lesson_id,
        )
        self.service = LessonFollowup(ops.db)
        row = next(r for r in ops.lessons() if r["id"] == lesson_id)
        prior = next((r for r in self.service.reviews() if r["lesson_id"] == lesson_id), None)
        self.setWindowTitle(row["student"] + " · " + tr("lesson_review"))
        self.resize(630, 530)
        form = QFormLayout(self)
        form.addRow(text(row["student"], "title"))
        form.addRow(text(row["starts"][:16].replace("T", " "), "eyebrow"))
        form.addRow(text(tr("review_help"), "", True))
        self.state = QComboBox()
        for key in ("present", "absent", "excused"):
            self.state.addItem(tr(key), key)
        self.state.setCurrentIndex(max(0, self.state.findData(row["attendance"])))
        self.minutes = QSpinBox()
        self.minutes.setRange(5, 480)
        planned = int(
            (
                datetime.fromisoformat(row["ends"]) - datetime.fromisoformat(row["starts"])
            ).total_seconds()
            / 60
        )
        self.minutes.setValue(prior["actual_minutes"] if prior else planned)
        self.mode = QComboBox()
        for key in ("none", "extra", "full"):
            self.mode.addItem(tr("review_charge_" + key), key)
        self.mode.setCurrentIndex(
            max(0, self.mode.findData(prior["charge_mode"] if prior else "none"))
        )
        form.addRow(tr("attendance_page"), self.state)
        form.addRow(tr("actual_minutes"), self.minutes)
        form.addRow(tr("review_charge"), self.mode)
        self.amount = text("", "section")
        form.addRow(self.amount)
        self.minutes.valueChanged.connect(self.quote)
        self.mode.currentIndexChanged.connect(self.quote)
        self.quote()
        form.addRow(action(tr("save"), self.save, True))
        form.addRow(action(tr("close"), self.reject))

    def quote(self):
        result = self.service.quote(self.lesson_id, self.minutes.value(), self.mode.currentData())
        self.amount.setText(
            tr_text := self.tr("review_total")
            + " · "
            + money(result["amount"], self.academy.currency, self.tr)
        )
        self.amount.setToolTip(tr_text)

    def save(self):
        if writable(self.ops.db) and safe(
            self,
            self.tr,
            lambda: self.service.review(
                self.lesson_id,
                self.minutes.value(),
                self.state.currentData(),
                self.mode.currentData(),
                self.academy,
            ),
        ):
            self.changed()
            self.accept()


from academy_os.class_ui import ClassStatusDialog as LessonReviewDialog  # noqa: E402, F401


class MonthlyTuitionDialog(QDialog):
    def __init__(self, ops, academy, tr, changed, student_id, parent=None):
        super().__init__(parent)
        from academy_os.billing import Billing
        from academy_os.experience import month_window

        self.ops, self.academy, self.tr, self.changed, self.student_id = (
            ops,
            academy,
            tr,
            changed,
            student_id,
        )
        self.setWindowTitle(tr("monthly_tuition"))
        form = QFormLayout(self)
        form.addRow(text(ops.entity("students", student_id)["name"], "title"))
        form.addRow(text(tr("monthly_help"), "", True))
        active = [
            e
            for e in Billing(ops.db).enrollments()
            if e["student_id"] == student_id and e["status"] == "active"
        ]
        plans = {r["id"]: r for r in Billing(ops.db).plans()}
        amount = plans[active[0]["plan_id"]]["amount"] if active else 0
        from babel.numbers import get_currency_precision

        self.amount = QLineEdit(str(amount / 10 ** get_currency_precision(academy.currency)))
        self.date = QDateEdit(
            QDate.fromString(month_window(clock(academy).date().isoformat())[1], "yyyy-MM-dd")
        )
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        form.addRow(tr("amount") + " · " + academy.currency, self.amount)
        form.addRow(tr("monthly_from"), self.date)
        form.addRow(action(tr("save"), self.save, True))

    def save(self):
        from academy_os.business import minor_amount
        from academy_os.lesson_followup import configure_monthly

        if writable(self.ops.db) and safe(
            self,
            self.tr,
            lambda: configure_monthly(
                self.ops.db,
                self.academy,
                self.student_id,
                minor_amount(self.amount.text(), self.academy.currency),
                self.date.date().toString("yyyy-MM-dd"),
            ),
        ):
            self.changed()
            self.accept()


class LessonPaymentDialog(QDialog):
    def __init__(self, service, academy, tr, changed, row, parent=None):
        super().__init__(parent)
        self.service, self.academy, self.tr, self.changed, self.row = (
            service,
            academy,
            tr,
            changed,
            row,
        )
        self.setWindowTitle(tr("pay_this_lesson"))
        form = QFormLayout(self)
        form.addRow(text(row["student"], "title"))
        form.addRow(text(row["starts"][:16].replace("T", " ")))
        from babel.numbers import get_currency_precision

        self.amount = QLineEdit(
            str(row["remaining"] / 10 ** get_currency_precision(row["currency"]))
        )
        self.method = QComboBox()
        for method in (
            "cash",
            "card",
            "bank_transfer",
            "cheque",
            "direct_debit",
            "online",
            "other",
        ):
            self.method.addItem(tr("pay_" + method), method)
        form.addRow(tr("amount") + " · " + row["currency"], self.amount)
        form.addRow(tr("method"), self.method)
        form.addRow(action(tr("save"), self.save, True))

    def save(self):
        from academy_os.business import minor_amount

        if writable(self.service.db) and safe(
            self,
            self.tr,
            lambda: self.service.pay_lesson(
                self.row["lesson_id"],
                minor_amount(self.amount.text(), self.row["currency"]),
                self.method.currentData(),
                self.academy,
                clock(self.academy).date().isoformat(),
            ),
        ):
            self.changed()
            self.accept()
