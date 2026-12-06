"""Focused native controls for group closeout, rules, moves and action history."""

import json
from datetime import datetime

from PySide6.QtCore import QDate, QDateTime, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDialog,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from academy_os.agenda import clock
from academy_os.agenda_ui import writable
from academy_os.assistant import ActionEngine
from academy_os.business import Operations
from academy_os.followup_ui import bind_student_table
from academy_os.lesson_followup import LessonFollowup
from academy_os.operations_ui import action, fill_table, money, safe, table, text, today
from academy_os.scheduling import Scheduling
from academy_os.storage import Repository
from academy_os.workflow import (
    cancel_quote,
    close_mode,
    insights,
    reversible_run,
    rules,
    save_rules,
    undo_run,
)


class RulesDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("rules_title"))
        self.resize(620, 470)
        self.repo, self.tr, self.changed = repo, tr, changed
        form = QFormLayout(self)
        form.addRow(text(tr("rules_title"), "title"))
        form.addRow(text(tr("rules_help"), "", True))
        values = rules(repo)
        self.fields = {}
        for key, label, options in (
            ("billing", "billing_rule", ("included", "per_class")),
            ("absence", "absence_rule", ("included", "charge")),
            ("late_cancel", "late_rule", ("included", "charge")),
        ):
            field = QComboBox()
            for option in options:
                field.addItem(tr(option), option)
            field.setCurrentIndex(field.findData(values[key]))
            self.fields[key] = field
            form.addRow(tr(label), field)
        self.hours = QSpinBox()
        self.hours.setRange(0, 168)
        self.hours.setValue(values["notice_hours"])
        form.addRow(tr("notice_hours"), self.hours)
        self.overtime = QCheckBox(tr("overtime_rule"))
        self.holiday = QCheckBox(tr("holiday_makeup"))
        self.overtime.setChecked(values["overtime"])
        self.holiday.setChecked(values["holiday_makeup"])
        form.addRow(self.overtime)
        form.addRow(self.holiday)
        button = action(tr("save"), self.save, True)
        button.setEnabled(
            writable(repo.db) and (not repo.db.security_enabled or repo.db.user["role"] == "owner")
        )
        form.addRow(button)

    def save(self):
        values = {k: field.currentData() for k, field in self.fields.items()}
        values.update(
            notice_hours=self.hours.value(),
            overtime=self.overtime.isChecked(),
            holiday_makeup=self.holiday.isChecked(),
        )
        if safe(self, self.tr, lambda: save_rules(self.repo, values)):
            self.changed()
            self.accept()


class CloseoutDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.engine = ActionEngine(repo)
        self.setWindowTitle(tr("closeout"))
        self.resize(1140, 690)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("closeout"), "title"))
        layout.addWidget(text(tr("closeout_help"), "", True))
        self.date = QDateEdit(QDate.fromString(today(repo.academy()), "yyyy-MM-dd"))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        layout.addWidget(self.date)
        self.grid = table(
            [
                "✓",
                tr("student_id"),
                tr("start"),
                tr("attendance"),
                tr("actual_minutes"),
                tr("review_charge"),
                tr("amount"),
            ]
        )
        layout.addWidget(self.grid, 1)
        self.summary = text("", "section", True)
        layout.addWidget(self.summary)
        self.save_button = action(tr("closeout"), self.save, True)
        layout.addWidget(self.save_button)
        self.date.dateChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        service = LessonFollowup(self.repo.db)
        reviewed = {r["lesson_id"] for r in service.reviews()}
        now = clock(self.repo.academy())
        self.rows = [
            r
            for r in service.lessons(self.date.date().toString("yyyy-MM-dd"))
            if r["status"] == "scheduled"
            and datetime.fromisoformat(r["ends"]) <= now
            and r["id"] not in reviewed
        ]
        fill_table(
            self.grid, [["", r["student"], r["starts"][11:16], "", "", "", ""] for r in self.rows]
        )
        self.fields = []
        for i, row in enumerate(self.rows):
            selected = QCheckBox()
            selected.setChecked(True)
            state = QComboBox()
            for key in ("present", "absent", "excused"):
                state.addItem(self.tr(key), key)
            state.setCurrentIndex(max(0, state.findData(row["attendance"])))
            minutes = QSpinBox()
            minutes.setRange(5, 480)
            minutes.setValue(
                int(
                    (
                        datetime.fromisoformat(row["ends"]) - datetime.fromisoformat(row["starts"])
                    ).total_seconds()
                    // 60
                )
            )
            mode = QComboBox()
            mode.addItem(self.tr("policy"), "policy")
            for key in ("none", "extra", "full"):
                mode.addItem(self.tr("review_charge_" + key), key)
            for column, field in ((0, selected), (3, state), (4, minutes), (5, mode)):
                self.grid.setCellWidget(i, column, field)
            self.fields.append((selected, state, minutes, mode))
            for signal in (
                selected.toggled,
                state.currentIndexChanged,
                minutes.valueChanged,
                mode.currentIndexChanged,
            ):
                signal.connect(self.quote)
        bind_student_table(
            self.grid, self.rows, 1, service, self.repo.academy(), self.tr, self.changed
        )
        self.grid.setColumnWidth(0, 40)
        self.quote()

    def reviews(self):
        return [
            dict(
                lesson_id=row["id"],
                state=state.currentData(),
                actual_minutes=minutes.value(),
                charge_mode=close_mode(self.repo, state.currentData())
                if mode.currentData() == "policy"
                else mode.currentData(),
            )
            for row, (selected, state, minutes, mode) in zip(self.rows, self.fields, strict=True)
            if selected.isChecked()
        ]

    def quote(self, *_):
        service = LessonFollowup(self.repo.db)
        total = 0
        for i, (row, fields) in enumerate(zip(self.rows, self.fields, strict=True)):
            selected, state, minutes, mode = fields
            chosen = (
                close_mode(self.repo, state.currentData())
                if mode.currentData() == "policy"
                else mode.currentData()
            )
            amount = service.quote(row["id"], minutes.value(), chosen)["amount"]
            self.grid.item(i, 6).setText(money(amount, self.repo.academy().currency, self.tr))
            total += amount if selected.isChecked() else 0
        self.summary.setText(
            str(len(self.reviews())) + " · " + money(total, self.repo.academy().currency, self.tr)
            if self.rows
            else self.tr("closeout_none")
        )
        self.save_button.setEnabled(writable(self.repo.db) and bool(self.reviews()))

    def save(self):
        def prepare():
            plan = self.engine.preview(
                [dict(tool="close_classes", args=dict(reviews=self.reviews()))]
            )
            if (
                QMessageBox.question(
                    self,
                    self.tr("closeout"),
                    self.tr("closeout_confirm") + "\n" + self.summary.text(),
                )
                == QMessageBox.Yes
            ):
                self.engine.apply(plan.token)
                self.changed()
                self.refresh()
            else:
                self.engine.pending.pop(plan.token, None)

        safe(self, self.tr, prepare)


class MoveDialog(QDialog):
    def __init__(self, ops, academy, tr, changed, row, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed, self.row = ops, academy, tr, changed, row
        self.engine = ActionEngine(Repository(ops.db))
        self.setWindowTitle(tr("move_smart"))
        self.resize(720, 590)
        form = QVBoxLayout(self)
        form.addWidget(text(row["student"], "title"))
        form.addWidget(text(tr("move_smart_help"), "", True))
        self.first = QDateTimeEdit(QDateTime.fromString(row["starts"], Qt.ISODate))
        self.first.setCalendarPopup(True)
        self.first.setDisplayFormat("yyyy-MM-dd HH:mm")
        form.addWidget(self.first)
        self.scope = QComboBox()
        self.scope.addItem(tr("move_single"), False)
        if row["kind"] == "weekly":
            self.scope.addItem(tr("move_series"), True)
        form.addWidget(self.scope)
        form.addWidget(action(tr("suggest_slots"), self.find_slots))
        self.grid = table([tr("start"), tr("end")])
        form.addWidget(self.grid, 1)
        self.grid.itemSelectionChanged.connect(self.select)
        form.addWidget(action(tr("move_smart"), self.save, True))
        form.addWidget(action(tr("class_details"), self.details))
        self.find_slots()

    def details(self):
        from academy_os.operations_ui import LessonDialog

        if LessonDialog(self.ops, self.academy, self.tr, self.row, self).exec() == QDialog.Accepted:
            self.changed()
            self.accept()

    def find_slots(self):
        duration = int(
            (
                datetime.fromisoformat(self.row["ends"])
                - datetime.fromisoformat(self.row["starts"])
            ).total_seconds()
            // 60
        )
        self.slots = Scheduling(self.ops.db, self.academy).slots(
            self.row["student_id"],
            self.row["teacher_id"],
            self.first.date().toString("yyyy-MM-dd"),
            duration,
            self.row["room_id"],
            self.row["id"],
            not_before=clock(self.academy).isoformat(),
        )
        now = clock(self.academy).isoformat()
        self.slots = [
            r for r in self.slots if r["starts"] > now and r["starts"] != self.row["starts"]
        ][:3]
        fill_table(
            self.grid, [[r["starts"].replace("T", " ")[:16], r["ends"][11:16]] for r in self.slots]
        )

    def select(self):
        index = self.grid.currentRow()
        if 0 <= index < len(self.slots):
            self.first.setDateTime(QDateTime.fromString(self.slots[index]["starts"], Qt.ISODate))

    def save(self):
        def commit():
            starts = self.first.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
            plan = self.engine.preview(
                [
                    dict(
                        tool="calendar_move",
                        args=dict(
                            lesson_id=self.row["id"], starts=starts, series=self.scope.currentData()
                        ),
                    )
                ]
            )
            if (
                QMessageBox.question(
                    self,
                    self.tr("move_smart"),
                    self.tr("move_confirm")
                    + "\n"
                    + self.row["starts"][:16]
                    + " → "
                    + starts[:16]
                    + "\n"
                    + self.scope.currentText(),
                )
                == QMessageBox.Yes
            ):
                self.engine.apply(plan.token)
                self.changed()
                self.accept()
            else:
                self.engine.pending.pop(plan.token, None)

        safe(self, self.tr, commit)


class CancelDialog(QDialog):
    def __init__(self, ops, tr, changed, row, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed, self.row = Repository(ops.db), tr, changed, row
        self.engine = ActionEngine(self.repo)
        self.setWindowTitle(tr("cancel_lesson"))
        form = QFormLayout(self)
        form.addRow(text(row["student"], "title"))
        quote = cancel_quote(self.repo, row["id"])
        form.addRow(text(tr("late_rule") if quote["late"] else tr("cancel_lesson"), "section"))
        form.addRow(text(money(quote["amount"], quote["currency"], tr), "section"))
        self.reason = QLineEdit()
        form.addRow(tr("reason"), self.reason)
        form.addRow(action(tr("cancel_lesson"), self.save, True))

    def save(self):
        def commit():
            plan = self.engine.preview(
                [
                    dict(
                        tool="policy_cancel",
                        args=dict(lesson_id=self.row["id"], reason=self.reason.text()),
                    )
                ]
            )
            if (
                QMessageBox.question(self, self.tr("cancel_lesson"), self.tr("confirm_cancel"))
                == QMessageBox.Yes
            ):
                self.engine.apply(plan.token)
                self.changed()
                self.accept()

        safe(self, self.tr, commit)


class HistoryDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.setWindowTitle(tr("history_title"))
        self.resize(820, 560)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("history_title"), "title"))
        layout.addWidget(text(tr("history_help"), "", True))
        self.grid = table([tr("date"), tr("action"), tr("status")])
        layout.addWidget(self.grid, 1)
        layout.addWidget(action(tr("undo_action"), self.undo))
        self.refresh()

    def refresh(self):
        self.rows = Operations(self.repo.db).rows(
            "SELECT * FROM assistant_runs ORDER BY rowid DESC LIMIT 100"
        )
        from academy_os.assistant_ui import tool_label

        def label(row):
            document = json.loads(row["plan_json"])
            if isinstance(document, dict) and "undo" in document:
                return self.tr("undo_action")
            return " · ".join(
                tool_label(self.tr, action["tool"])
                if "tool" in action
                else self.tr("import_students")
                for action in document
            )

        def state(row):
            try:
                reversible_run(self.repo, row["id"])
            except ValueError:
                return self.tr("correction_required")
            return self.tr("undo_ready")

        fill_table(
            self.grid,
            [
                [
                    r["created"],
                    label(r),
                    state(r),
                ]
                for r in self.rows
            ],
        )

    def undo(self):
        index = self.grid.currentRow()
        if not 0 <= index < len(self.rows) or not writable(self.repo.db):
            return

        def commit():
            token = self.rows[index]["id"]
            events = reversible_run(self.repo, token)
            details = "\n".join(
                r["entity"] + " #" + r["record_id"] + " · " + r["operation"] for r in events
            )
            if QMessageBox.question(self, self.tr("undo_action"), details) == QMessageBox.Yes:
                undo_run(self.repo, token)
                self.changed()
                self.refresh()

        safe(self, self.tr, commit)


class InsightsDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.setWindowTitle(tr("insights_title"))
        self.resize(900, 600)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("insights_title"), "title"))
        layout.addWidget(text(tr("insights_help"), "", True))
        self.rows = insights(repo)
        self.grid = table([tr("student_id"), tr("status"), tr("amount")])
        fill_table(
            self.grid,
            [
                [
                    r["name"],
                    tr(r["key"]) + (" · " + str(r["count"]) if r["count"] else ""),
                    money(r["amount"], r["currency"], tr) if "amount" in r else "—",
                ]
                for r in self.rows
            ],
        )
        bind_student_table(
            self.grid, self.rows, 0, Operations(repo.db), repo.academy(), tr, changed
        )
        layout.addWidget(self.grid, 1)


class PreferencesDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.setWindowTitle(tr("preferences_title"))
        form = QFormLayout(self)
        form.addRow(text(tr("preferences_help"), "", True))
        values = repo.setting("work_preferences", {})
        self.favorite = QComboBox()
        for key, route in (
            ("schedule", "schedule"),
            ("students", "students"),
            ("receipts", "finance:payment"),
            ("debtors", "finance:debt"),
        ):
            self.favorite.addItem(tr(key), route)
        self.favorite.setCurrentIndex(
            max(0, self.favorite.findData(values.get("favorite", "schedule")))
        )
        self.motion = QCheckBox(tr("quiet_motion"))
        self.motion.setChecked(values.get("quiet_motion", False))
        form.addRow(tr("favorite_route"), self.favorite)
        form.addRow(self.motion)
        button = action(tr("save"), self.save, True)
        button.setEnabled(
            writable(repo.db) and (not repo.db.security_enabled or repo.db.user["role"] == "owner")
        )
        form.addRow(button)

    def save(self):
        if safe(
            self,
            self.tr,
            lambda: self.repo.set_setting(
                "work_preferences",
                dict(favorite=self.favorite.currentData(), quiet_motion=self.motion.isChecked()),
            ),
        ):
            self.changed()
            self.accept()


class TeacherAvailabilityDialog(QDialog):
    def __init__(self, repo, tr, changed, parent=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.setWindowTitle(tr("teacher_availability"))
        self.resize(850, 570)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("teacher_availability"), "title"))
        layout.addWidget(text(tr("teacher_away_help"), "", True))
        form = QFormLayout()
        self.teacher = QComboBox()
        teachers = Operations(repo.db).entities("teachers")
        self.names = {r["id"]: r["name"] for r in teachers}
        for row in teachers:
            self.teacher.addItem(row["name"], row["id"])
        self.first = QDateEdit(QDate.currentDate())
        self.last = QDateEdit(QDate.currentDate())
        for field in (self.first, self.last):
            field.setCalendarPopup(True)
            field.setDisplayFormat("yyyy-MM-dd")
        self.reason = QLineEdit()
        form.addRow(tr("teacher_id"), self.teacher)
        form.addRow(tr("start"), self.first)
        form.addRow(tr("end"), self.last)
        form.addRow(tr("reason"), self.reason)
        layout.addLayout(form)
        save = action(tr("save"), self.save, True)
        owner = writable(repo.db) and (
            not repo.db.security_enabled or repo.db.user["role"] == "owner"
        )
        save.setEnabled(owner and bool(teachers))
        layout.addWidget(save)
        self.grid = table([tr("teacher_id"), tr("start"), tr("end"), tr("reason")])
        layout.addWidget(self.grid, 1)
        remove = action(tr("delete_profile"), self.remove)
        remove.setEnabled(owner)
        layout.addWidget(remove)
        self.refresh()

    def refresh(self):
        self.rows = self.repo.setting("teacher_absences", [])
        fill_table(
            self.grid,
            [
                [
                    self.names.get(r["teacher_id"], str(r["teacher_id"])),
                    r["first"],
                    r["last"],
                    r["reason"],
                ]
                for r in self.rows
            ],
        )

    def save(self):
        from academy_os.workflow import save_teacher_absence

        if safe(
            self,
            self.tr,
            lambda: save_teacher_absence(
                self.repo,
                self.teacher.currentData(),
                self.first.date().toString("yyyy-MM-dd"),
                self.last.date().toString("yyyy-MM-dd"),
                self.reason.text(),
            ),
        ):
            self.changed()
            self.refresh()

    def remove(self):
        index = self.grid.currentRow()
        if (
            0 <= index < len(self.rows)
            and QMessageBox.question(self, self.tr("confirm"), self.rows[index]["reason"])
            == QMessageBox.Yes
        ):
            if safe(
                self,
                self.tr,
                lambda: self.repo.set_setting(
                    "teacher_absences", [r for i, r in enumerate(self.rows) if i != index]
                ),
            ):
                self.changed()
                self.refresh()
