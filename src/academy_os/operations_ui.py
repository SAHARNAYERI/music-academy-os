"""Working directory, schedule, attendance, ledger and Student 360 pages."""

import logging
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from babel.dates import format_date, format_datetime
from babel.numbers import format_currency, get_currency_precision
from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from academy_os.business import FIELDS, minor_amount
from academy_os.icons import navigation_icon
from academy_os.visuals import Avatar, Chart, CopilotOrb


def today(academy):
    return datetime.now(ZoneInfo(academy.timezone)).date().isoformat()


def money(value, currency, tr):
    return format_currency(
        value / 10 ** get_currency_precision(currency), currency, locale=tr.language
    )


def text(value, role="", wrap=False):
    w = QLabel(str(value))
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


def action(title, callback, primary=False):
    w = QPushButton(title.replace("&", "&&"))
    w.setObjectName("primary" if primary else "")
    w.clicked.connect(callback)
    w.setMinimumHeight(42 if "\n" not in title else 52)
    return w


def card(title=None):
    w = QFrame()
    w.setObjectName("card")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(10)
    if title:
        layout.addWidget(text(title, "section"))
    return w, layout


def wrap_scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    widget.setAutoFillBackground(False)
    area.viewport().setAutoFillBackground(False)
    return area


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def safe(parent, tr, function):
    try:
        function()
        return True
    except ValueError as exc:
        try:
            message = tr(str(exc))
        except KeyError:
            message = tr("date_invalid")
        QMessageBox.warning(parent, tr("error"), message)
    except sqlite3.IntegrityError as exc:
        message = tr("lesson_conflict") if "lesson_conflict" in str(exc) else tr("error")
        QMessageBox.warning(parent, tr("error"), message)
    except sqlite3.DatabaseError:
        QMessageBox.warning(parent, tr("error"), tr("read_only"))
    except Exception:
        logging.exception("Operation failed")
        QMessageBox.warning(parent, tr("error"), tr("error"))
    return False


def table(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setSelectionMode(QAbstractItemView.SingleSelection)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.verticalHeader().hide()
    w.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    w.horizontalHeader().setMinimumSectionSize(120)
    w.setShowGrid(False)
    w.setAlternatingRowColors(False)
    return w


def fill_table(widget, rows):
    widget.setRowCount(len(rows))
    for i, values in enumerate(rows):
        widget.setRowHeight(i, 48)
        for j, value in enumerate(values):
            widget.setItem(i, j, QTableWidgetItem(str(value)))


class EntityDialog(QDialog):
    def __init__(self, ops, kind, tr, record=None, parent=None):
        super().__init__(parent)
        self.ops, self.kind, self.tr, self.record = ops, kind, tr, record
        self.setWindowTitle(tr("edit") if record else tr("add_" + kind[:-1]))
        self.resize(560, 600)
        layout = QVBoxLayout(self)
        body = QWidget()
        body.setObjectName("formbody")
        form = QFormLayout(body)
        groups = None
        if kind == "students":
            groups = QTabWidget()
            forms = {}
            for name in ("form_identity", "form_contact", "form_terms"):
                page = QWidget()
                forms[name] = QFormLayout(page)
                groups.addTab(wrap_scroll(page), tr(name))
        self.fields = {}
        for key in FIELDS[kind]:
            if key == "active":
                continue
            value = record.get(key, "") if record else ""
            if key == "teacher_id":
                w = QComboBox()
                w.addItem(tr("none"), None)
                for teacher in ops.entities("teachers", include_archived=True):
                    if teacher["active"] or teacher["id"] == value:
                        w.addItem(teacher["name"], teacher["id"])
                w.setCurrentIndex(max(0, w.findData(value or None)))
            elif key in ("capacity", "duration_minutes", "purchased_sessions"):
                w = QSpinBox()
                w.setRange(
                    5 if key == "duration_minutes" else 0 if key == "purchased_sessions" else 1,
                    480 if key == "duration_minutes" else 10000,
                )
                w.setValue(
                    value
                    or (
                        60 if key == "duration_minutes" else 0 if key == "purchased_sessions" else 1
                    )
                )
            elif key == "fee_currency":
                from academy_os.storage import Repository

                w = QLineEdit(value or Repository(ops.db).academy().currency)
                w.setMaxLength(3)
            elif key == "lesson_fee":
                from academy_os.storage import Repository

                currency = record.get("fee_currency") if record else ""
                currency = currency or Repository(ops.db).academy().currency
                from babel.numbers import get_currency_precision

                w = QLineEdit(str((value or 0) / 10 ** get_currency_precision(currency)))
            elif key == "notes":
                w = QTextEdit(str(value))
                w.setMaximumHeight(100)
            else:
                w = QLineEdit(str(value))
                w.setMaxLength(500)
            self.fields[key] = w
            target = form
            if groups is not None:
                section = (
                    "form_identity"
                    if key in ("name", "instrument", "level", "teacher_id")
                    else "form_terms"
                    if key
                    in ("duration_minutes", "lesson_fee", "fee_currency", "purchased_sessions")
                    else "form_contact"
                )
                target = forms[section]
            target.addRow(tr("person_name" if key == "name" else key), w)
        layout.addWidget(groups if groups is not None else wrap_scroll(body))
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        data = {}
        for key, w in self.fields.items():
            data[key] = (
                w.currentData()
                if isinstance(w, QComboBox)
                else (
                    w.value()
                    if isinstance(w, QSpinBox)
                    else (w.toPlainText() if isinstance(w, QTextEdit) else w.text())
                )
            )
            if key == "lesson_fee":
                from academy_os.storage import Repository

                currency = self.fields["fee_currency"].text().strip().upper()
                currency = currency or Repository(self.ops.db).academy().currency
                try:
                    data[key] = (
                        0
                        if w.text().strip() in ("", "0", "0.0")
                        else minor_amount(w.text(), currency)
                    )
                except ValueError:
                    QMessageBox.warning(self, self.tr("error"), self.tr("amount_invalid"))
                    return
            if key == "fee_currency":
                data[key] = data[key].upper()
        if safe(
            self,
            self.tr,
            lambda: self.ops.save_entity(
                self.kind, data, self.record["id"] if self.record else None
            ),
        ):
            self.accept()


class LessonDialog(QDialog):
    def __init__(
        self,
        ops,
        academy,
        tr,
        record=None,
        parent=None,
        student_id=None,
        day=None,
        weekly=False,
        weekly_rule=None,
        replaces_id=None,
    ):
        super().__init__(parent)
        self.ops, self.tr, self.record, self.academy = ops, tr, record, academy
        self.weekly_rule, self.replaces_id = weekly_rule, replaces_id
        self.setWindowTitle(tr("add_lesson"))
        self.resize(660, 700)
        self.lesson_outer = QVBoxLayout(self)
        form_body = QWidget()
        form = QFormLayout(form_body)
        self.lesson_form = form
        self.lesson_outer.addWidget(wrap_scroll(form_body), 1)
        form.addRow(text(tr("local_clock") + " · " + academy.timezone))
        self.lesson_mode = QComboBox()
        self.lesson_mode.addItem(tr("manual_once"), "manual")
        self.lesson_mode.addItem(tr("weekly_auto"), "weekly")
        self.lesson_mode.setCurrentIndex(1 if weekly or weekly_rule else 0)
        if record is None and replaces_id is None:
            form.addRow(tr("lesson_type"), self.lesson_mode)
        if record and record.get("kind") == "weekly":
            form.addRow(text(tr("weekly_exception"), "", True))
        self.fields = {}
        for key, kind in (
            ("student_id", "students"),
            ("teacher_id", "teachers"),
            ("room_id", "rooms"),
        ):
            w = QComboBox()
            w.addItem(tr("none"), None)
            for item in ops.entities(kind):
                w.addItem(item["name"], item["id"])
            if record:
                w.setCurrentIndex(max(0, w.findData(record[key])))
            elif key == "student_id" and student_id:
                w.setCurrentIndex(max(0, w.findData(student_id)))
            self.fields[key] = w
            form.addRow(tr(key), w)
        for key, caption, hour in (("starts", "start", 17), ("ends", "end", 18)):
            w = QDateTimeEdit()
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd HH:mm")
            value = (
                datetime.fromisoformat(record[key])
                if record
                else datetime.fromisoformat(day or today(academy)).replace(hour=hour)
            )
            w.setDateTime(value)
            self.fields[key] = w
            if key == "starts":
                form.addRow(tr(caption), w)
            else:
                w.setParent(self)
                w.hide()
        self.minutes = QSpinBox()
        self.minutes.setRange(5, 480)
        self.minutes.setSingleStep(5)
        self.minutes.setSuffix(" · " + tr("minutes"))
        self.minutes.setValue(
            int(self.fields["starts"].dateTime().secsTo(self.fields["ends"].dateTime()) / 60)
        )
        form.addRow(tr("duration_quick"), self.minutes)
        self.end_hint = text("", "eyebrow")
        form.addRow(self.end_hint)
        self.minutes.valueChanged.connect(self.duration)
        self.fields["starts"].dateTimeChanged.connect(self.duration)
        self.fields["ends"].dateTimeChanged.connect(self.sync_minutes)
        self.sync_minutes()
        for key in ("instrument", "notes"):
            w = QLineEdit(record.get(key, "") if record else "")
            self.fields[key] = w
            form.addRow(tr(key), w)
        self.weeks = QSpinBox()
        self.weeks.setRange(1, 52)
        self.weeks.setValue(1)
        self.until_check = QCheckBox(tr("weekly_until"))
        self.until_date = QDateEdit(QDate.currentDate().addMonths(6))
        self.until_date.setCalendarPopup(True)
        self.until_date.setDisplayFormat("yyyy-MM-dd")
        if record is None:
            form.addRow(tr("repeat_weeks"), self.weeks)
            form.addRow(action(tr("suggest_slot"), self.suggest))
            people = QHBoxLayout()
            for kind in ("students", "teachers"):
                people.addWidget(
                    action(
                        tr("add_" + kind[:-1]), lambda checked=False, k=kind: self.create_person(k)
                    )
                )
            form.addRow(people)
            self.fields["student_id"].currentIndexChanged.connect(self.defaults)
            self.defaults()
            self.weekly_hint = text(tr("weekly_help"), "", True)
            form.addRow(self.weekly_hint)
            form.addRow(self.until_check, self.until_date)
            self.lesson_mode.currentIndexChanged.connect(self.mode_changed)
            self.mode_changed()
            if weekly_rule:
                from academy_os.agenda import clock

                now = clock(academy)
                start = now.date() + timedelta(days=(weekly_rule["weekday"] - now.weekday()) % 7)
                first = datetime.fromisoformat(start.isoformat() + "T" + weekly_rule["time"])
                for key in ("student_id", "teacher_id", "room_id"):
                    self.fields[key].setCurrentIndex(
                        max(0, self.fields[key].findData(weekly_rule[key]))
                    )
                self.fields["starts"].setDateTime(first)
                self.fields["ends"].setDateTime(first + timedelta(minutes=weekly_rule["minutes"]))
                for key in ("instrument", "notes"):
                    self.fields[key].setText(weekly_rule[key])
                if weekly_rule["until_date"]:
                    self.until_check.setChecked(True)
                    self.until_date.setDate(
                        QDate.fromString(weekly_rule["until_date"], "yyyy-MM-dd")
                    )
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        self.lesson_outer.addWidget(buttons)

    def save(self):
        values = {}
        for key, w in self.fields.items():
            values[key] = (
                w.currentData()
                if isinstance(w, QComboBox)
                else (
                    w.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
                    if isinstance(w, QDateTimeEdit)
                    else w.text()
                )
            )
        if safe(
            self,
            self.tr,
            lambda: self.save_values(values),
        ):
            self.accept()

    def defaults(self, *_):
        identity = self.fields["student_id"].currentData()
        if identity:
            student = self.ops.entity("students", identity)
            self.fields["teacher_id"].setCurrentIndex(
                max(0, self.fields["teacher_id"].findData(student["teacher_id"]))
            )
            self.fields["instrument"].setText(student["instrument"])
            self.minutes.setValue(student["duration_minutes"])
            self.duration()

    def sync_minutes(self, *_):
        value = int(self.fields["starts"].dateTime().secsTo(self.fields["ends"].dateTime()) / 60)
        self.minutes.blockSignals(True)
        self.minutes.setValue(value)
        self.minutes.blockSignals(False)
        self.end_hint.setText(
            self.tr("end") + " · " + self.fields["ends"].dateTime().toString("yyyy-MM-dd HH:mm")
        )

    def duration(self, *_):
        self.fields["ends"].setDateTime(
            self.fields["starts"].dateTime().addSecs(self.minutes.value() * 60)
        )

    def save_values(self, values):
        from academy_os.agenda import WeeklyTimetable

        timetable = WeeklyTimetable(self.ops.db, self.academy)
        if self.replaces_id is not None:
            return timetable.makeup(self.replaces_id, values)
        if self.record is None and self.lesson_mode.currentData() == "weekly":
            if (
                self.weekly_rule
                and QMessageBox.question(
                    self, self.tr("weekly_edit"), self.tr("weekly_change_confirm")
                )
                != QMessageBox.Yes
            ):
                raise ValueError("no_pending_changes")
            values["until_date"] = (
                self.until_date.date().toString("yyyy-MM-dd")
                if self.until_check.isChecked()
                else ""
            )
            return timetable.save_rule(
                values, rule_id=self.weekly_rule["id"] if self.weekly_rule else None
            )
        if self.record or self.weeks.value() == 1:
            return self.ops.save_lesson(values, self.record["id"] if self.record else None)
        from academy_os.scheduling import Scheduling

        minutes = int(
            (
                datetime.fromisoformat(values["ends"]) - datetime.fromisoformat(values["starts"])
            ).total_seconds()
            / 60
        )
        return Scheduling(self.ops.db, self.academy).repeat(
            values["student_id"],
            values["teacher_id"],
            values["starts"],
            minutes,
            self.weeks.value(),
            values["room_id"],
            values["instrument"],
            values["notes"],
        )

    def mode_changed(self, *_):
        weekly = self.lesson_mode.currentData() == "weekly"
        self.weeks.setEnabled(not weekly)
        self.weeks.setVisible(not weekly and self.replaces_id is None)
        label = self.lesson_form.labelForField(self.weeks)
        if label:
            label.setVisible(not weekly and self.replaces_id is None)
        self.weekly_hint.setVisible(weekly)
        self.until_check.setVisible(weekly)
        self.until_date.setVisible(weekly)

    def suggest(self):
        from academy_os.scheduling import Scheduling

        def find():
            student, teacher = (self.fields[k].currentData() for k in ("student_id", "teacher_id"))
            if not student or not teacher:
                QMessageBox.information(self, self.tr("schedule"), self.tr("choose_student_first"))
                return
            minutes = self.minutes.value()
            slots = Scheduling(self.ops.db, self.academy).slots(
                student,
                teacher,
                self.fields["starts"].date().toString("yyyy-MM-dd"),
                minutes,
                self.fields["room_id"].currentData(),
            )
            if not slots:
                QMessageBox.information(self, self.tr("schedule"), self.tr("no_results"))
                return
            labels = [r["starts"][:16].replace("T", " ") for r in slots]
            choice, ok = QInputDialog.getItem(
                self, self.tr("suggest_slot"), self.tr("start"), labels, 0, False
            )
            if ok:
                self.fields["starts"].setDateTime(
                    datetime.fromisoformat(slots[labels.index(choice)]["starts"])
                )

        safe(self, self.tr, find)

    def create_person(self, kind):
        if EntityDialog(self.ops, kind, self.tr, parent=self).exec() != QDialog.Accepted:
            return
        field = self.fields["student_id" if kind == "students" else "teacher_id"]
        rows = self.ops.entities(kind)
        field.blockSignals(True)
        field.clear()
        field.addItem(self.tr("none"), None)
        for row in rows:
            field.addItem(row["name"], row["id"])
        field.setCurrentIndex(field.findData(max(r["id"] for r in rows)))
        field.blockSignals(False)
        if kind == "students":
            self.defaults()


class TransactionDialog(QDialog):
    def __init__(self, ops, academy, tr, kind="payment", student_id=None, parent=None, record=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.kind = ops, academy, tr, kind
        self.record = record
        self.setWindowTitle(tr("add_" + kind))
        self.resize(500, 400)
        form = QFormLayout(self)
        self.student = QComboBox()
        for student in ops.entities("students", include_archived=True):
            self.student.addItem(student["name"], student["id"])
        if student_id:
            self.student.setCurrentIndex(self.student.findData(student_id))
        form.addRow(tr("student_id"), self.student)
        self.amount = QLineEdit()
        form.addRow(tr("amount") + " · " + academy.currency, self.amount)
        self.date = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        form.addRow(tr("date"), self.date)
        self.fields = {}
        for key in ("method", "reference", "notes"):
            if key == "method":
                self.fields[key] = QComboBox()
                self.fields[key].setEditable(True)
                from academy_os.transfer import PAYMENT_METHODS

                for method in PAYMENT_METHODS:
                    self.fields[key].addItem(tr("pay_" + method), method)
            else:
                self.fields[key] = QLineEdit()
            form.addRow(tr(key), self.fields[key])
        if record:
            from decimal import Decimal

            from babel.numbers import get_currency_precision

            self.student.setCurrentIndex(self.student.findData(record["student_id"]))
            self.amount.setText(
                str(Decimal(record["amount"]).scaleb(-get_currency_precision(record["currency"])))
            )
            self.date.setDate(QDate.fromString(record["occurred"], "yyyy-MM-dd"))
            self.fields["method"].setCurrentText(record["method"])
            self.fields["reference"].setText(record["reference"])
            self.fields["notes"].setText(record["note"])
            self.reason = QLineEdit()
            form.addRow(tr("reason"), self.reason)
            form.addRow(text(tr("correct_help"), "", True))
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def save(self):
        def commit():
            if self.student.currentData() is None:
                raise ValueError("lesson_people_required")
            args = (
                self.student.currentData(),
                self.kind,
                minor_amount(self.amount.text(), self.academy.currency),
                self.academy.currency,
                self.date.date().toString("yyyy-MM-dd"),
                (self.fields["method"].currentData() or self.fields["method"].currentText()),
                self.fields["reference"].text(),
                self.fields["notes"].text(),
            )
            if self.record:
                self.ops.correct_transaction(self.record["id"], self.reason.text(), *args)
            else:
                self.ops.add_transaction(*args)

        if safe(self, self.tr, commit):
            self.accept()


class StudentProfile(QWidget):
    atlas_requested = Signal(int)

    def __init__(self, ops, academy, theme, tr, changed, student_id=None):
        super().__init__()
        self.ops, self.academy, self.theme, self.tr = ops, academy, theme, tr
        self.changed, self.student_id = changed, student_id
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.refresh()

    def refresh(self, student_id=None):
        if student_id is not None:
            self.student_id = student_id
        clear_layout(self.layout)
        if self.student_id is not None:
            try:
                self.ops.entity("students", self.student_id)
            except ValueError as exc:
                if str(exc) != "record_missing":
                    raise
                self.student_id = None
        if self.student_id is None:
            self.layout.addWidget(text(self.tr("select_student"), "section", True))
            self.layout.addStretch()
            return
        tr = self.tr
        profile = self.ops.profile(
            self.student_id,
            self.academy.currency,
            today(self.academy),
            datetime.now(ZoneInfo(self.academy.timezone))
            .replace(tzinfo=None)
            .isoformat(timespec="seconds"),
        )
        student = profile["student"]
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        header, h = card()
        identity = QHBoxLayout()
        identity.addWidget(Avatar(student["name"], 76))
        name = QVBoxLayout()
        name.addWidget(text(student["name"], "section"))
        name.addWidget(text(" · ".join(filter(None, (student["instrument"], student["level"])))))
        teacher = (
            self.ops.entity("teachers", student["teacher_id"])["name"]
            if student["teacher_id"]
            else tr("none")
        )
        name.addWidget(text(tr("teacher_id") + " · " + teacher))
        identity.addLayout(name, 1)
        h.addLayout(identity)
        h.addWidget(
            text(tr("active_status" if student["active"] else "archived_status"), "eyebrow")
        )
        layout.addWidget(header)
        preferences, p = card(tr("profile_terms"))
        p.addWidget(text(str(student["duration_minutes"]) + " · " + tr("minutes")))
        p.addWidget(
            text(
                tr("lesson_fee")
                + " · "
                + money(student["lesson_fee"], student["fee_currency"] or self.academy.currency, tr)
            )
        )
        p.addWidget(text(tr("purchased_sessions") + " · " + str(student["purchased_sessions"])))
        p.addWidget(action(tr("edit"), self.edit_profile))
        p.addWidget(action(tr("add_lesson"), self.quick_lesson, True))
        p.addWidget(action(tr("quick_package"), self.package))
        if not student["lesson_fee"] or not student["teacher_id"]:
            p.addWidget(text(tr("suggestions"), "eyebrow"))
            if not student["lesson_fee"]:
                p.addWidget(text(tr("missing_fee"), "", True))
            if not student["teacher_id"]:
                p.addWidget(text(tr("missing_teacher"), "", True))
        layout.addWidget(preferences)
        stats, s = card(tr("monthly_stats"))
        grid = QGridLayout()
        for i, (key, value) in enumerate(
            (
                ("count_lessons", profile["monthly_lessons"]),
                ("absent", profile["absent"]),
                ("present", profile["present"]),
                (
                    "attendance",
                    f"{profile['attendance']}%" if profile["attendance"] is not None else "—",
                ),
            )
        ):
            grid.addWidget(text(value, "metric"), 0, i)
            grid.addWidget(text(tr(key), "", True), 1, i)
        s.addLayout(grid)
        layout.addWidget(stats)
        finances, f = card(tr("profile_finance"))
        for key, value in (
            ("total_paid", profile["paid"]),
            ("month_paid", profile["month_paid"]),
            ("balance", profile["balance"]),
        ):
            row = QHBoxLayout()
            row.addWidget(text(tr(key)))
            row.addStretch()
            row.addWidget(text(money(value, self.academy.currency, tr), "section"))
            f.addLayout(row)
        f.addWidget(action(tr("add_payment"), self.payment, True))
        layout.addWidget(finances)
        tabs = QTabWidget()
        lesson_body = QWidget()
        ll = QVBoxLayout(lesson_body)
        next_lesson = profile["next_lesson"]
        if next_lesson:
            remaining = datetime.fromisoformat(next_lesson["starts"]) - datetime.now(
                ZoneInfo(self.academy.timezone)
            ).replace(tzinfo=None)
            minutes = max(0, int(remaining.total_seconds() // 60))
            ll.addWidget(
                text(tr("starts_in") + " · " + str(minutes) + " " + tr("minutes"), "section")
            )
        ll.addWidget(text(tr("next_lesson"), "eyebrow"))
        ll.addWidget(
            text(
                format_datetime(datetime.fromisoformat(next_lesson["starts"]), locale=tr.language)
                if next_lesson
                else tr("no_next"),
                "",
                True,
            )
        )
        ll.addWidget(text(tr("attendance_pattern"), "section"))
        ll.addWidget(text(tr("pattern_help"), "eyebrow"))
        patterns = sorted(
            {
                format_datetime(
                    datetime.fromisoformat(row["starts"]), "EEEE HH:mm", locale=tr.language
                )
                for row in profile["lessons"]
                if row["status"] == "scheduled"
            }
        )
        ll.addWidget(text("\n".join(patterns[:7]) or tr("none"), "", True))
        for row in profile["lessons"][-8:]:
            ll.addWidget(
                text(
                    row["starts"][:16].replace("T", " ")
                    + " · "
                    + tr(row["attendance"])
                    + " · "
                    + tr(row["status"]),
                    "",
                    True,
                )
            )
        ll.addStretch()
        tabs.addTab(lesson_body, tr("schedule"))
        history = table([tr("date"), tr("payment"), tr("amount")])
        fill_table(
            history,
            [
                (
                    row["occurred"],
                    tr("voided") if row["voided"] else tr(row["kind"]),
                    money(row["amount"], row["currency"], tr),
                )
                for row in profile["transactions"]
            ],
        )
        tabs.addTab(history, tr("history"))
        notes = QWidget()
        nl = QVBoxLayout(notes)
        for key in ("phone", "email", "guardian", "birthday", "address", "notes"):
            if student[key]:
                nl.addWidget(text(tr(key) + " · " + student[key], "", True))
        if student["birthday"]:
            birthday = datetime.fromisoformat(student["birthday"]).date()
            current = datetime.fromisoformat(today(self.academy)).date()
            age = (
                current.year
                - birthday.year
                - ((current.month, current.day) < (birthday.month, birthday.day))
            )
            nl.addWidget(text(tr("age") + " · " + str(age)))
        from academy_os.journey import Journey

        atlas = Journey(self.ops.db).atlas(self.student_id, today(self.academy))
        progress_body = QWidget()
        progress_layout = QVBoxLayout(progress_body)
        progress_layout.addWidget(text(tr("practice_28"), "eyebrow"))
        progress_layout.addWidget(text(str(atlas["minutes"]) + " · " + tr("minutes"), "metric"))
        for goal in atlas["goals"]:
            if goal["state"] == "active":
                progress_layout.addWidget(
                    text(goal["title"] + " · " + str(goal["percent"]) + "%", "", True)
                )
        progress_layout.addWidget(
            action(tr("practice"), lambda: self.atlas_requested.emit(self.student_id), True)
        )
        progress_layout.addStretch()
        tabs.addTab(progress_body, tr("progress"))
        nl.addStretch()
        tabs.addTab(notes, tr("notes"))
        tabs.setMinimumHeight(230)
        layout.addWidget(tabs)
        layout.addStretch()
        self.layout.addWidget(wrap_scroll(body))

    def payment(self):
        if (
            TransactionDialog(
                self.ops, self.academy, self.tr, student_id=self.student_id, parent=self
            ).exec()
            == QDialog.Accepted
        ):
            self.changed()

    def edit_profile(self):
        record = self.ops.entity("students", self.student_id)
        if EntityDialog(self.ops, "students", self.tr, record, self).exec() == QDialog.Accepted:
            self.changed()

    def quick_lesson(self):
        student = self.ops.entity("students", self.student_id)
        dialog = LessonDialog(self.ops, self.academy, self.tr, parent=self)
        dialog.fields["student_id"].setCurrentIndex(
            dialog.fields["student_id"].findData(self.student_id)
        )
        if student["teacher_id"]:
            dialog.fields["teacher_id"].setCurrentIndex(
                dialog.fields["teacher_id"].findData(student["teacher_id"])
            )
        dialog.fields["ends"].setDateTime(
            dialog.fields["starts"].dateTime().addSecs(student["duration_minutes"] * 60)
        )
        dialog.fields["instrument"].setText(student["instrument"])
        if dialog.exec() == QDialog.Accepted:
            self.changed()

    def package(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("quick_package"))
        form = QFormLayout(dialog)
        student = self.ops.entity("students", self.student_id)
        form.addRow(text(student["name"], "section"))
        count = QSpinBox()
        count.setRange(1, 1000)
        count.setValue(4)
        fee = QLineEdit()
        from babel.numbers import get_currency_precision

        fee.setText(
            str(
                (
                    student["lesson_fee"]
                    if student["fee_currency"] in ("", self.academy.currency)
                    else 0
                )
                / 10 ** get_currency_precision(self.academy.currency)
            )
        )
        paid = QLineEdit()
        method = QComboBox()
        from academy_os.transfer import PAYMENT_METHODS

        for value in PAYMENT_METHODS:
            method.addItem(self.tr("pay_" + value), value)
        form.addRow(self.tr("purchased_sessions"), count)
        form.addRow(self.tr("lesson_fee") + " · " + self.academy.currency, fee)
        form.addRow(self.tr("paid_today"), paid)
        form.addRow(self.tr("method"), method)
        form.addRow(text(self.tr("package_help"), "", True))

        def commit():
            if safe(
                dialog,
                self.tr,
                lambda: self.ops.purchase_sessions(
                    self.student_id,
                    count.value(),
                    minor_amount(fee.text(), self.academy.currency),
                    self.academy.currency,
                    today(self.academy),
                    minor_amount(paid.text(), self.academy.currency) if paid.text().strip() else 0,
                    method.currentData(),
                ),
            ):
                dialog.accept()
                self.changed()

        form.addRow(action(self.tr("save"), commit, True))
        dialog.exec()


class DirectoryPage(QWidget):
    def __init__(self, ops, kind, academy, theme, tr, changed):
        super().__init__()
        self.ops, self.kind, self.academy, self.theme, self.tr, self.changed = (
            ops,
            kind,
            academy,
            theme,
            tr,
            changed,
        )
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter"))
        controls.addWidget(self.filter)
        self.archived = QCheckBox(tr("show_archived"))
        controls.addWidget(self.archived)
        controls.addWidget(action(tr("add_" + kind[:-1]), self.add, True))
        if kind == "students":
            controls.addWidget(action(tr("copilot_bulk"), self.import_group))
        layout.addLayout(controls)
        columns = [
            tr("person_name"),
            tr("instrument") if kind != "rooms" else tr("capacity"),
            tr("status"),
        ]
        self.table = table(columns)
        self.table.itemSelectionChanged.connect(self.select)
        if kind == "students":
            self.table.itemClicked.connect(lambda *_: self.full_profile())
        else:
            self.table.itemDoubleClicked.connect(lambda *_: self.edit())
        self.empty = text(tr("empty_list"), "", True)
        self.filter.textChanged.connect(self.refresh)
        self.archived.toggled.connect(self.refresh)
        if kind == "students":
            split = QSplitter()
            left = QWidget()
            left_layout = QVBoxLayout(left)
            left_layout.addWidget(self.empty)
            left_layout.addWidget(self.table)
            split.addWidget(left)
            self.profile = StudentProfile(ops, academy, theme, tr, changed)
            split.addWidget(self.profile)
            split.setSizes([600, 430])
            layout.addWidget(split)
        else:
            layout.addWidget(self.empty)
            layout.addWidget(self.table)
        buttons = QHBoxLayout()
        buttons.addWidget(action(tr("edit"), self.edit))
        if kind == "students":
            buttons.addWidget(action(tr("workspace_open"), self.full_profile, True))
        buttons.addWidget(action(tr("archive") + " / " + tr("restore"), self.toggle))
        buttons.addWidget(action(tr("trash_put"), self.delete))
        buttons.addWidget(action(tr("trash_title"), self.trash))
        buttons.addStretch()
        layout.addLayout(buttons)
        self.refresh()

    def import_group(self):
        from academy_os.intake_ui import IntakeDialog
        from academy_os.storage import Repository

        IntakeDialog(self, Repository(self.ops.db), self.tr, self.changed).exec()

    def full_profile(self):
        from academy_os.student_workspace import StudentWorkspace

        record = self.selected()
        if record:
            StudentWorkspace(
                self.ops, self.academy, self.theme, self.tr, self.changed, record["id"], self
            ).exec()

    def refresh(self, *_):
        self.rows = self.ops.entities(self.kind, self.filter.text(), self.archived.isChecked())
        self.table.blockSignals(True)
        fill_table(
            self.table,
            [
                (
                    r["name"],
                    r.get("instrument", r.get("capacity", "")),
                    self.tr("active_status" if r["active"] else "archived_status"),
                )
                for r in self.rows
            ],
        )
        self.table.blockSignals(False)
        self.empty.setVisible(not self.rows)
        if hasattr(self, "profile"):
            self.profile.refresh()

    def selected(self):
        index = self.table.currentRow()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def delete(self):
        record = self.selected()
        if (
            record
            and QMessageBox.question(
                self, self.tr("trash_put"), record["name"] + "\n" + self.tr("trash_help")
            )
            == QMessageBox.Yes
        ):
            from academy_os.class_lifecycle import Trash

            if safe(self, self.tr, lambda: Trash(self.ops.db).put(self.kind, record["id"])):
                if hasattr(self, "profile"):
                    self.profile.student_id = None
                self.changed()

    def trash(self):
        from academy_os.class_ui import TrashDialog

        TrashDialog(self.ops, self.tr, self.changed, self).exec()

    def select(self):
        record = self.selected()
        if record and hasattr(self, "profile"):
            self.profile.refresh(record["id"])

    def open_student(self, student_id):
        self.filter.clear()
        self.archived.setChecked(True)
        self.refresh()
        for i, record in enumerate(self.rows):
            if record["id"] == student_id:
                self.table.selectRow(i)
                break

    def add(self):
        if EntityDialog(self.ops, self.kind, self.tr, parent=self).exec() == QDialog.Accepted:
            self.changed()

    def edit(self):
        record = self.selected()
        if (
            record
            and EntityDialog(self.ops, self.kind, self.tr, record, self).exec() == QDialog.Accepted
        ):
            self.changed()

    def toggle(self):
        record = self.selected()
        if not record:
            return
        if (
            record["active"]
            and QMessageBox.question(self, self.tr("archive"), self.tr("confirm_archive"))
            != QMessageBox.Yes
        ):
            return
        if safe(
            self,
            self.tr,
            lambda: self.ops.set_active(self.kind, record["id"], not record["active"]),
        ):
            self.changed()


class SchedulePage(QWidget):
    def __init__(self, ops, academy, tr, changed, attendance=False):
        super().__init__()
        self.ops, self.academy, self.tr, self.changed, self.attendance_mode = (
            ops,
            academy,
            tr,
            changed,
            attendance,
        )
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.date = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        controls.addWidget(self.date)
        self.scope = QComboBox()
        for key in ("day", "week", "month"):
            self.scope.addItem(tr(key + "_view"), key)
        controls.addWidget(self.scope)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter"))
        controls.addWidget(self.filter)
        controls.addWidget(text(academy.timezone))
        controls.addStretch()
        layout.addLayout(controls)
        quick_actions = QGridLayout()
        quick_actions.addWidget(action(tr("add_lesson"), self.add, True), 0, 0)
        quick_actions.addWidget(action(tr("weekly_timetable"), self.weekly), 0, 1)
        quick_actions.addWidget(action(tr("today_lessons"), self.go_today), 0, 2)
        quick_actions.addWidget(action(tr("closures"), self.closures), 1, 0)
        quick_actions.addWidget(action(tr("batch_attendance"), self.batch_attendance), 1, 1, 1, 2)
        layout.addLayout(quick_actions)
        layout.addWidget(text(tr("schedule_help"), "", True))
        self.count = text("", "section")
        layout.addWidget(self.count)
        self.live_clock = text("", "eyebrow")
        layout.addWidget(self.live_clock)
        self.table = table(
            [
                tr("start"),
                tr("student_id"),
                tr("teacher_id"),
                tr("room_id"),
                tr("status"),
                tr("attendance_page"),
                tr("lesson_type"),
            ]
        )
        from academy_os.storage import Repository
        from academy_os.timeline_ui import LessonTimeline

        self.timeline = LessonTimeline(academy, Repository(ops.db).theme(), tr)
        self.timeline.moveRequested.connect(self.move_visual)
        self.timeline.lessonActivated.connect(self.open_visual)
        self.timeline.lessonSelected.connect(self.select_visual)
        self.views = QTabWidget()
        self.views.addTab(wrap_scroll(self.timeline), tr("visual_calendar"))
        self.views.addTab(self.table, tr("records_view"))
        layout.addWidget(text(tr("timeline_help"), "", True))
        layout.addWidget(self.views, 1)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.table.setColumnWidth(0, 245)
        self.empty = text(tr("empty_list"))
        layout.addWidget(self.empty)
        actions = QGridLayout()
        self.lesson_buttons = []

        def lesson_action(key, callback):
            button = action(tr(key), callback)
            button.setProperty("lesson_action", key)
            self.lesson_buttons.append(button)
            return button

        actions.addWidget(lesson_action("class_outcome", self.outcome), 2, 0, 1, 2)
        actions.addWidget(lesson_action("trash_put", self.delete_class), 2, 2)
        actions.addWidget(action(tr("trash_title"), self.trash), 2, 3)
        actions.addWidget(lesson_action("move_quick", self.edit), 0, 0)
        actions.addWidget(lesson_action("cancel_lesson", self.cancel), 0, 1)
        actions.addWidget(lesson_action("makeup", self.makeup), 0, 2)
        actions.addWidget(lesson_action("duration_quick", self.adjust_duration), 0, 3)
        for column, state in enumerate(("present", "absent", "excused", "pending")):
            actions.addWidget(
                lesson_action(state, lambda checked=False, s=state: self.mark(s)), 1, column
            )
        layout.insertLayout(layout.indexOf(self.views) - 1, actions)
        self.selection_hint = text(tr("choose_class"), "eyebrow", True)
        layout.insertWidget(layout.indexOf(self.views), self.selection_hint)
        self.selected_lesson_id = None
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.date.dateChanged.connect(self.refresh)
        self.scope.currentIndexChanged.connect(self.refresh)
        self.filter.textChanged.connect(self.refresh)
        self.table.itemDoubleClicked.connect(lambda *_: self.edit())
        self.refresh()
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(1000)
        self.live_timer.timeout.connect(self.tick)
        self.live_timer.start()

    def tick(self, force=False):
        if not force and not self.isVisible():
            return
        from academy_os.agenda import clock, live_state

        now = clock(self.academy)
        self.live_clock.setText(
            self.tr("device_clock")
            + " · "
            + now.strftime("%H:%M:%S")
            + " · "
            + self.academy.timezone
        )
        for i, row in enumerate(self.rows):
            item = self.table.item(i, 4)
            if item:
                item.setText(self.tr(live_state(row, now)))
        self.timeline.now = now
        self.timeline.update()

    def select_visual(self, lesson_id):
        self.selected_lesson_id = lesson_id
        for index, row in enumerate(self.rows):
            if row["id"] == lesson_id:
                self.table.selectRow(index)
                break
        self.selection_changed()

    def selection_changed(self):
        row = self.selected()
        if row:
            self.selected_lesson_id = row["id"]
        from academy_os.agenda import clock
        from academy_os.agenda_ui import writable

        for button in self.lesson_buttons:
            key = button.property("lesson_action")
            allowed = bool(row and writable(self.ops.db))
            if row:
                allowed = allowed and (
                    row["status"] == "scheduled"
                    if key != "makeup"
                    else row["status"] == "cancelled" or row["attendance"] in ("absent", "excused")
                )
            if key in ("class_outcome", "trash_put", "cancel_lesson"):
                allowed = bool(row and writable(self.ops.db))
            if key == "legacy_cancel_lesson" and row:
                allowed = (
                    allowed
                    and row["attendance"] == "pending"
                    and row["starts"] > clock(self.academy).isoformat()
                )
            button.setEnabled(allowed)
        self.selection_hint.setText(
            row["student"] + " · " + row["starts"][:16].replace("T", " ")
            if row
            else self.tr("choose_class")
        )

    def open_visual(self, lesson_id):
        for index, row in enumerate(self.rows):
            if row["id"] == lesson_id:
                self.table.selectRow(index)
                from academy_os.followup_ui import student_dialog

                safe(
                    self,
                    self.tr,
                    lambda selected=row: student_dialog(
                        self.ops, self.academy, self.tr, self.changed, selected["student_id"], self
                    ),
                )
                break

    def move_visual(self, lesson_id, starts):
        from academy_os.agenda import move_from_calendar
        from academy_os.agenda_ui import writable

        if not writable(self.ops.db):
            return
        row = next((r for r in self.rows if r["id"] == lesson_id), None)
        if not row:
            return
        prompt = QMessageBox(self)
        prompt.setWindowTitle(self.tr("move_quick"))
        prompt.setText(self.tr("timeline_move").format(when=starts[:16].replace("T", " ")))
        once = prompt.addButton(self.tr("move_one"), QMessageBox.AcceptRole)
        series = (
            prompt.addButton(self.tr("move_series"), QMessageBox.ActionRole)
            if row["kind"] == "weekly"
            else None
        )
        prompt.addButton(QMessageBox.Cancel)
        prompt.exec()
        chosen = prompt.clickedButton()
        if chosen == once or (series is not None and chosen == series):
            if safe(
                self,
                self.tr,
                lambda: move_from_calendar(
                    self.ops.db, self.academy, lesson_id, starts, series=chosen == series
                ),
            ):
                self.changed()

    def go_today(self):
        self.scope.setCurrentIndex(0)
        self.date.setDate(QDate.fromString(today(self.academy), "yyyy-MM-dd"))
        self.refresh()

    def weekly(self):
        from academy_os.agenda_ui import WeeklyManager

        WeeklyManager(self.ops, self.academy, self.tr, self.changed, self).exec()

    def closures(self):
        from academy_os.agenda_ui import ClosureManager

        ClosureManager(self.ops, self.academy, self.tr, self.changed, self).exec()

    def batch_attendance(self):
        from academy_os.storage import Repository
        from academy_os.workflow_ui import CloseoutDialog

        CloseoutDialog(Repository(self.ops.db), self.tr, self.changed, self).exec()

    def makeup(self):
        from academy_os.agenda_ui import makeup_dialog

        row = self.selected()
        if row:
            makeup_dialog(self.ops, self.academy, self.tr, self.changed, row, self)

    def adjust_duration(self):
        row = self.selected()
        if not row or row["status"] != "scheduled":
            return
        first = datetime.fromisoformat(row["starts"])
        minutes = int((datetime.fromisoformat(row["ends"]) - first).total_seconds() / 60)
        value, ok = QInputDialog.getInt(
            self, self.tr("duration_quick"), self.tr("minutes"), minutes, 5, 480
        )
        if ok and safe(
            self,
            self.tr,
            lambda: self.ops.save_lesson(
                dict(row, ends=(first + timedelta(minutes=value)).isoformat()), row["id"]
            ),
        ):
            self.changed()

    def refresh(self, *_):
        selected_id = self.selected_lesson_id
        day = self.date.date().toString("yyyy-MM-dd")
        date_value = datetime.fromisoformat(day)
        first = last = day
        if self.scope.currentData() == "week":
            beginning = date_value - timedelta(days=date_value.weekday())
            first, last = (
                beginning.date().isoformat(),
                (beginning + timedelta(days=6)).date().isoformat(),
            )
        elif self.scope.currentData() == "month":
            from academy_os.experience import month_window

            first, end = month_window(day)
            last = (datetime.fromisoformat(end) - timedelta(days=1)).date().isoformat()
        query = self.filter.text().casefold()
        self.rows = [
            r
            for r in self.ops.lessons()
            if first <= r["starts"][:10] <= last
            and query
            in (
                r["student"] + " " + r["teacher"] + " " + r["room"] + " " + r["instrument"]
            ).casefold()
        ]
        self.count.setText(
            first + " — " + last + " · " + str(len(self.rows)) + " " + self.tr("count_classes")
        )
        fill_table(
            self.table,
            [
                (
                    r["starts"][:16].replace("T", " ") + "–" + r["ends"][11:16],
                    r["student"],
                    r["teacher"],
                    r["room"],
                    self.tr(r["status"]),
                    self.tr(r["attendance"]) if r["status"] != "cancelled" else "—",
                    self.tr("lesson_kind_" + r["kind"]),
                )
                for r in self.rows
            ],
        )
        self.empty.setVisible(not self.rows)
        from academy_os.followup_ui import bind_student_table

        bind_student_table(self.table, self.rows, 1, self.ops, self.academy, self.tr, self.changed)
        from academy_os.agenda import clock

        self.timeline.set_data(
            self.rows, day, self.scope.currentData() == "week", clock(self.academy)
        )
        if self.scope.currentData() == "month":
            self.views.setCurrentIndex(1)
            self.views.setTabEnabled(0, False)
        else:
            self.views.setTabEnabled(0, True)
        self.tick(force=True)
        if selected_id and any(row["id"] == selected_id for row in self.rows):
            self.select_visual(selected_id)
        else:
            self.selected_lesson_id = None
            self.selection_changed()

    def selected(self):
        index = self.table.currentRow()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def add(self):
        if (
            LessonDialog(
                self.ops,
                self.academy,
                self.tr,
                parent=self,
                day=self.date.date().toString("yyyy-MM-dd"),
            ).exec()
            == QDialog.Accepted
        ):
            self.changed()

    def edit(self):
        row = self.selected()
        if row and row["status"] == "scheduled":
            from academy_os.workflow_ui import MoveDialog

            if row["attendance"] == "pending":
                MoveDialog(self.ops, self.academy, self.tr, self.changed, row, self).exec()
            elif (
                LessonDialog(self.ops, self.academy, self.tr, row, self).exec() == QDialog.Accepted
            ):
                self.changed()

    def outcome(self, cancelled=False):
        row = self.selected()
        if row:
            from academy_os.class_ui import ClassStatusDialog

            ClassStatusDialog(
                self.ops,
                self.academy,
                self.tr,
                self.changed,
                row["id"],
                self,
                "cancelled" if cancelled else None,
            ).exec()

    def trash(self):
        from academy_os.class_ui import TrashDialog

        TrashDialog(self.ops, self.tr, self.changed, self).exec()

    def delete_class(self):
        from academy_os.class_lifecycle import Trash

        row = self.selected()
        if (
            row
            and QMessageBox.question(self, self.tr("trash_put"), self.tr("trash_help"))
            == QMessageBox.Yes
        ):
            if safe(self, self.tr, lambda: Trash(self.ops.db).put("lessons", row["id"])):
                self.changed()

    def cancel(self):
        self.outcome(True)

    def legacy_cancel(self):
        row = self.selected()
        if row:
            from academy_os.workflow_ui import CancelDialog

            safe(
                self,
                self.tr,
                lambda: CancelDialog(self.ops, self.tr, self.changed, row, self).exec(),
            )

    def mark(self, state):
        row = self.selected()
        if row and safe(self, self.tr, lambda: self.ops.mark_attendance(row["id"], state)):
            self.changed()


class FinancePage(QWidget):
    def __init__(self, ops, academy, tr, changed):
        super().__init__()
        self.ops, self.academy, self.tr, self.changed = ops, academy, tr, changed
        layout = QVBoxLayout(self)
        self.theme = (
            self.parent().theme if self.parent() and hasattr(self.parent(), "theme") else None
        )
        from academy_os.models import Theme
        from academy_os.storage import Repository

        self.theme = Repository(ops.db).theme() or Theme()
        filters = QHBoxLayout()
        self.view = QComboBox()
        for key, value in (
            ("finance", "all"),
            ("receipts", "payment"),
            ("charges_view", "charge"),
            ("debtors", "debt"),
            ("hours_view", "hours"),
        ):
            self.view.addItem(tr(key), value)
        filters.addWidget(self.view)
        self.month = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
        self.month.setDisplayFormat("MMMM yyyy")
        self.month.setCalendarPopup(True)
        filters.addWidget(self.month)
        self.scope = QComboBox()
        self.scope.addItem(tr("this_month"), "month")
        self.scope.addItem(tr("all_records"), "all")
        filters.addWidget(self.scope)
        self.currency = QComboBox()
        self.currency.addItems(sorted({academy.currency} | {r["currency"] for r in ops.ledger()}))
        self.currency.setCurrentText(academy.currency)
        filters.addWidget(self.currency)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter"))
        filters.addWidget(self.filter)
        layout.addLayout(filters)
        self.stats = QHBoxLayout()
        layout.addLayout(self.stats)
        self.charts = QHBoxLayout()
        layout.addLayout(self.charts)
        layout.addWidget(text(tr("finance_help"), "", True))
        row = QHBoxLayout()
        for kind in ("payment", "charge"):
            row.addWidget(
                action(tr("add_" + kind), lambda checked=False, k=kind: self.add(k), True)
            )
        from academy_os.manager_ui import open_manager_desk

        row.addWidget(
            action(
                tr("mgr_payments"),
                lambda: open_manager_desk(self, self.ops, self.academy, self.tr, self.changed),
            )
        )
        self.void_button = action(tr("void"), self.void)
        self.correct_button = action(tr("edit"), self.correct)
        row.addWidget(self.void_button)
        row.addWidget(self.correct_button)
        layout.addLayout(row)
        self.table = table(
            [
                tr("date"),
                tr("student_id"),
                tr("payment"),
                tr("amount"),
                tr("reference"),
                tr("status"),
            ]
        )
        layout.addWidget(self.table)
        self.note = text("", "", True)
        layout.addWidget(self.note)
        for selector in (self.view, self.scope, self.currency):
            selector.currentIndexChanged.connect(self.refresh)
        self.month.dateChanged.connect(self.refresh)
        self.filter.textChanged.connect(self.refresh)
        self.refresh()

    def set_view(self, value):
        self.view.setCurrentIndex(max(0, self.view.findData(value)))
        self.refresh()

    def refresh(self, *_):
        from academy_os.experience import finance_view, month_window

        currency = self.currency.currentText()
        for code in sorted({r["currency"] for r in self.ops.ledger()}):
            if self.currency.findText(code) < 0:
                self.currency.addItem(code)
        selected = self.view.currentData()
        day = self.month.date().toString("yyyy-MM-dd")
        view = finance_view(
            self.ops.db,
            currency,
            day,
            self.scope.currentData(),
            selected if selected in ("payment", "charge") else "all",
            self.filter.text(),
        )
        clear_layout(self.stats)
        clear_layout(self.charts)
        for key, value in (
            ("receipts", money(view["paid"], currency, self.tr)),
            ("charges_view", money(view["charged"], currency, self.tr)),
            ("debtors", money(sum(r["amount"] for r in view["debts"]), currency, self.tr)),
            ("hours_view", f"{view['hours']:.1f}"),
        ):
            tile, content = card(self.tr(key))
            content.addWidget(text(value, "metric"))
            self.stats.addWidget(tile)
        trend, content = card(self.tr("trend"))
        metrics = self.ops.metrics(currency, day)
        scale = 10 ** get_currency_precision(currency)
        content.addWidget(
            Chart(
                [v / scale for _, v in metrics["trend"]],
                [m[-2:] for m, _ in metrics["trend"]],
                self.theme.chart_color,
                self.theme.font_color,
            )
        )
        self.charts.addWidget(trend, 1)
        methods, content = card(self.tr("method"))
        groups = sorted(view["methods"].items(), key=lambda p: -p[1])
        content.addWidget(
            Chart(
                [v / scale for _, v in groups[:6]],
                [k for k, _ in groups[:6]],
                self.theme.primary,
                self.theme.font_color,
                True,
            )
        )
        self.charts.addWidget(methods, 1)
        writable = selected not in ("debt", "hours")
        self.void_button.setEnabled(writable)
        self.correct_button.setEnabled(writable)
        self.note.setText(self.tr("debt_basis"))
        if selected == "debt":
            self.rows = [
                r for r in view["debts"] if self.filter.text().casefold() in r["student"].casefold()
            ]
            self.table.setColumnCount(2)
            self.table.setHorizontalHeaderLabels(
                [self.tr("student_id"), self.tr("account_balance")]
            )
            fill_table(
                self.table,
                [(r["student"], money(r["amount"], currency, self.tr)) for r in self.rows],
            )
            from academy_os.followup_ui import bind_student_table

            bind_student_table(
                self.table, self.rows, 0, self.ops, self.academy, self.tr, self.changed, True
            )
            return
        if selected == "hours":
            from academy_os.lesson_followup import LessonFollowup

            actual_minutes = {
                r["lesson_id"]: r["actual_minutes"] for r in LessonFollowup(self.ops.db).reviews()
            }
            first, end = month_window(day)
            self.rows = [
                r
                for r in self.ops.lessons()
                if r["status"] == "scheduled"
                and r["attendance"] == "present"
                and (self.scope.currentData() == "all" or first <= r["starts"][:10] < end)
                and self.filter.text().casefold() in (r["student"] + " " + r["teacher"]).casefold()
            ]
            self.table.setColumnCount(4)
            self.table.setHorizontalHeaderLabels(
                [self.tr("date"), self.tr("student_id"), self.tr("teacher_id"), self.tr("minutes")]
            )
            fill_table(
                self.table,
                [
                    (
                        r["starts"][:16].replace("T", " "),
                        r["student"],
                        r["teacher"],
                        actual_minutes.get(
                            r["id"],
                            int(
                                (
                                    datetime.fromisoformat(r["ends"])
                                    - datetime.fromisoformat(r["starts"])
                                ).total_seconds()
                                / 60
                            ),
                        ),
                    )
                    for r in self.rows
                ],
            )
            rate = (
                money(round(view["collected_per_hour"]), currency, self.tr)
                if view["collected_per_hour"] is not None
                else "—"
            )
            self.note.setText(
                self.tr("hours_collected") + ": " + rate + "\n" + self.tr("hours_basis")
            )
            from academy_os.followup_ui import bind_student_table

            bind_student_table(
                self.table, self.rows, 1, self.ops, self.academy, self.tr, self.changed, True
            )
            return
        self.rows = view["rows"]
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(
            [self.tr(k) for k in ("date", "student_id", "payment", "amount", "reference", "status")]
        )
        fill_table(
            self.table,
            [
                (
                    r["occurred"],
                    r["student"],
                    self.tr(r["kind"]),
                    money(r["amount"], r["currency"], self.tr),
                    r["reference"],
                    self.tr("voided") if r["voided"] else "—",
                )
                for r in self.rows
            ],
        )

        from academy_os.followup_ui import bind_student_table

        bind_student_table(
            self.table, self.rows, 1, self.ops, self.academy, self.tr, self.changed, True
        )

    def add(self, kind):
        if (
            TransactionDialog(self.ops, self.academy, self.tr, kind, parent=self).exec()
            == QDialog.Accepted
        ):
            self.changed()

    def void(self):
        if self.view.currentData() in ("debt", "hours"):
            return
        index = self.table.currentRow()
        if not 0 <= index < len(self.rows):
            return
        reason, ok = QInputDialog.getText(self, self.tr("void"), self.tr("reason"))
        if ok and safe(
            self, self.tr, lambda: self.ops.void_transaction(self.rows[index]["id"], reason)
        ):
            self.changed()

    def correct(self):
        if self.view.currentData() in ("debt", "hours"):
            return
        index = self.table.currentRow()
        if not 0 <= index < len(self.rows) or self.rows[index]["voided"]:
            return
        from dataclasses import replace

        record = self.rows[index]
        academy = replace(self.academy, currency=record["currency"])
        dialog = TransactionDialog(
            self.ops, academy, self.tr, record["kind"], parent=self, record=record
        )
        if dialog.exec() == QDialog.Accepted:
            self.changed()


class SignatureDashboard(QWidget):
    def __init__(self, ops, academy, theme, tr, changed, quick, navigate, demo=False):
        super().__init__()
        self.ops, self.academy, self.theme, self.tr = ops, academy, theme, tr
        self.changed, self.quick, self.navigate, self.demo = changed, quick, navigate, demo
        self.selected_id = None
        self.outer = QHBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(16)
        self.refresh()

    def refresh(self):
        clear_layout(self.outer)
        tr, academy, theme = self.tr, self.academy, self.theme
        now = today(academy)
        metrics = self.ops.metrics(academy.currency, now)
        center = QWidget()
        c = QVBoxLayout(center)
        c.setSpacing(14)
        c.setContentsMargins(0, 0, 0, 0)
        hero, h = card()
        hero.setObjectName("heroGlass")
        head = QHBoxLayout()
        if theme.logo:
            logo = QLabel()
            from PySide6.QtGui import QPixmap

            logo.setPixmap(
                QPixmap(theme.logo).scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            head.addWidget(logo)
        else:
            head.addWidget(Avatar(academy.name, 64))
        identity_button = action(tr("brand"), lambda: self.navigate("brand"))
        identity_button.setToolTip(tr("logo"))
        words = QVBoxLayout()
        words.addWidget(text(academy.name, "title"))
        words.addWidget(text(academy.tagline or tr("subtitle")))
        words.addWidget(text(tr("demo_data" if self.demo else "real_data"), "eyebrow"))
        head.addLayout(words, 1)
        date_box = QVBoxLayout()
        date_box.addWidget(
            text(format_date(datetime.fromisoformat(now), "EEEE", locale=tr.language), "section")
        )
        date_box.addWidget(
            text(format_date(datetime.fromisoformat(now), "long", locale=tr.language))
        )
        date_box.addWidget(text(academy.timezone, "eyebrow"))
        head.addLayout(date_box)
        head.addWidget(identity_button)
        h.addLayout(head)
        if theme.banner:
            from PySide6.QtGui import QPixmap

            banner = QLabel()
            banner.setPixmap(
                QPixmap(theme.banner).scaled(900, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            h.addWidget(banner)
        c.addWidget(hero)
        from academy_os.agenda_ui import brief_card

        c.addWidget(brief_card(self.ops, academy, theme, tr, self.changed, self.navigate, self))
        kpis = QGridLayout()
        self.kpi_grid = kpis
        self.kpi_tiles = []
        items = (
            (
                "revenue",
                money(metrics["revenue"], academy.currency, tr),
                "finance:payment",
                "#51d5ac",
            ),
            (
                "outstanding",
                money(metrics["outstanding"], academy.currency, tr),
                "finance:debt",
                "#f3939c",
            ),
            ("active", str(metrics["students"]), "students", "#56d9c4"),
            ("teachers", str(metrics["teachers"]), "teachers", "#e1bc76"),
            ("count_lessons", str(metrics["lessons"]), "schedule", "#b593f0"),
            (
                "attendance",
                f"{metrics['attendance']}%" if metrics["attendance"] is not None else "—",
                "attendance_page",
                "#60bfff",
            ),
        )
        for key, value, target, color in items:
            tile, t = card()
            icon = QLabel()
            icon.setPixmap(
                navigation_icon(
                    target.split(":")[0] if target != "attendance_page" else "schedule", color
                ).pixmap(32, 32)
            )
            t.addWidget(icon)
            icon.setFixedSize(42, 42)
            icon.setAlignment(Qt.AlignCenter)
            icon.setStyleSheet(
                f"background:qradialgradient(cx:0.35,cy:0.25,radius:0.9,fx:0.35,fy:0.25,"
                f"stop:0 {color}55,stop:1 #142132);border:1px solid {color};border-radius:12px;"
            )
            t.addWidget(text(value, "metric"))
            t.addWidget(text(tr(key), "", True))
            tile.setCursor(Qt.PointingHandCursor)
            tile.mousePressEvent = lambda event, page=target: self.navigate(page)
            self.kpi_tiles.append(tile)
            kpis.addWidget(tile, 0, len(self.kpi_tiles) - 1)
        c.addLayout(kpis)
        middle = QHBoxLayout()
        agenda, a = card(tr("today_lessons"))
        daily = [r for r in self.ops.lessons(now) if r["status"] == "scheduled"]
        for lesson in daily[:6]:
            row = QHBoxLayout()
            row.addWidget(text(lesson["starts"][11:16], "eyebrow"))
            row.addWidget(Avatar(lesson["student"], 36))
            lesson_button = action(
                lesson["student"] + "\n" + lesson["instrument"],
                lambda checked=False, sid=lesson["student_id"]: self.select_student(sid),
            )
            lesson_button.setFixedHeight(52)
            lesson_button.setStyleSheet("padding:6px 14px;")
            row.addWidget(lesson_button, 1)
            row.addWidget(text(lesson["room"], "", True))
            a.addLayout(row)
        if not daily:
            a.addWidget(text(tr("no_next"), "", True))
        a.addStretch()
        a.addWidget(action(tr("schedule"), lambda: self.navigate("schedule")))
        middle.addWidget(agenda, 1)
        right = QVBoxLayout()
        trend, t = card(tr("trend"))
        scale = 10 ** get_currency_precision(academy.currency)
        months = [
            format_date(datetime.fromisoformat(month + "-01"), "MMM", locale=tr.language)
            for month, _ in metrics["trend"]
        ]
        t.addWidget(
            Chart(
                [value / scale for _, value in metrics["trend"]],
                months,
                theme.chart_color,
                theme.font_color,
            )
        )
        right.addWidget(trend)
        distribution, d = card(tr("instruments"))
        counts = {}
        for student in self.ops.entities("students"):
            instrument = student["instrument"] or tr("none")
            counts[instrument] = counts.get(instrument, 0) + 1
        top = sorted(counts.items(), key=lambda pair: -pair[1])
        d.addWidget(
            Chart(
                [v for _, v in top[:6]],
                [k for k, _ in top[:6]],
                theme.primary,
                theme.font_color,
                True,
            )
        )
        right.addWidget(distribution)
        middle.addLayout(right, 1)
        c.addLayout(middle, 1)
        bottom = QHBoxLayout()
        pulse, p = card(tr("assistant_page"))
        p.addWidget(CopilotOrb(theme.primary, theme.accent))
        p.addWidget(text(tr("copilot_help"), "", True))
        p.addStretch()
        p.addWidget(action(tr("open_copilot"), lambda: self.navigate("assistant_page"), True))
        bottom.addWidget(pulse, 1)
        quick, q = card(tr("quick_access"))
        grid = QGridLayout()
        for i, (key, icon_key) in enumerate(
            (
                ("add_student", "students"),
                ("add_payment", "finance"),
                ("add_lesson", "schedule"),
                ("attendance_page", "schedule"),
            )
        ):
            btn = action(tr(key), lambda checked=False, command=key: self.quick(command), True)
            btn.setIcon(navigation_icon(icon_key, theme.accent))
            grid.addWidget(btn, i // 2, i % 2)
        q.addLayout(grid)
        bottom.addWidget(quick, 1)
        c.addLayout(bottom)
        c.addStretch()
        self.outer.addWidget(wrap_scroll(center), 3)
        students = self.ops.entities("students")
        if self.selected_id is None and students:
            self.selected_id = students[0]["id"]
        self.profile = StudentProfile(self.ops, academy, theme, tr, self.changed, self.selected_id)
        self.profile.setMinimumWidth(330)
        self.profile.setMaximumWidth(430)
        self.outer.addWidget(self.profile, 1)
        self.arrange_dashboard()
        if theme.dashboard_style == "focus":
            distribution.setVisible(False)
            pulse.setVisible(False)

    def arrange_dashboard(self):
        if not hasattr(self, "profile"):
            return
        compact = self.width() < 1200
        self.profile.setVisible(self.theme.show_profile and not compact)
        columns = 3 if compact else 6
        for i, tile in enumerate(self.kpi_tiles):
            self.kpi_grid.addWidget(tile, i // columns, i % columns)
        for i in range(6):
            self.kpi_grid.setColumnStretch(i, 1 if i < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_dashboard()

    def select_student(self, student_id):
        self.selected_id = student_id
        self.profile.refresh(student_id)
        if self.width() < 1200:
            dialog = QDialog(self)
            dialog.setWindowTitle(self.tr("students"))
            dialog.resize(520, 720)
            layout = QVBoxLayout(dialog)
            layout.addWidget(
                StudentProfile(
                    self.ops, self.academy, self.theme, self.tr, self.changed, student_id
                )
            )
            dialog.exec()


class GlobalSearch(QDialog):
    def __init__(self, ops, tr, pages, navigate, open_record, quick, parent=None):
        super().__init__(parent)
        self.ops, self.tr, self.pages = ops, tr, pages
        self.navigate, self.open_record, self.quick = navigate, open_record, quick
        self.setWindowTitle(tr("search"))
        self.resize(620, 480)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("search"))
        self.results = QListWidget()
        layout.addWidget(self.query)
        layout.addWidget(self.results)
        self.query.textChanged.connect(self.filter)
        self.query.returnPressed.connect(self.activate)
        self.results.itemActivated.connect(self.activate)
        self.filter("")

    def filter(self, query):
        self.results.clear()
        q = query.casefold()
        self.matches = [
            ("page", key, self.tr(key)) for key in self.pages if q in self.tr(key).casefold()
        ]
        self.matches += [
            ("action", key, "+  " + self.tr(key))
            for key in (
                "add_student",
                "add_teacher",
                "add_room",
                "add_lesson",
                "add_payment",
                "add_charge",
            )
            if q in self.tr(key).casefold()
        ]
        if query.strip():
            for kind in ("students", "teachers", "rooms"):
                self.matches += [
                    (kind, record["id"], record["name"] + " · " + self.tr(kind))
                    for record in self.ops.entities(kind, query, True)
                ][:30]
            self.matches += [
                (
                    "payment_record",
                    row["id"],
                    row["student"] + " · " + row["reference"] + " · " + self.tr(row["kind"]),
                )
                for row in self.ops.ledger()
                if q in (row["reference"] + " " + row["student"]).casefold()
            ][:30]
        self.results.addItems([entry[2] for entry in self.matches] or [self.tr("no_results")])
        self.results.setCurrentRow(0)

    def activate(self, *_):
        index = self.results.currentRow()
        if not self.matches or index < 0:
            return
        kind, value, _ = self.matches[index]
        self.accept()
        if kind == "page":
            self.navigate(value)
        elif kind == "action":
            self.quick(value)
        elif kind == "payment_record":
            self.navigate("finance")
            window = self.parent()
            page = window.operation_pages["finance"]
            for i, row in enumerate(page.rows):
                if row["id"] == value:
                    page.table.selectRow(i)
                    break
        else:
            self.open_record(kind, value)
