"""A daily action desk and a clear editor for the academy's permanent weekly timetable."""

from datetime import timedelta

from babel.dates import get_day_names
from PySide6.QtCore import QDate, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from academy_os.agenda import WeeklyTimetable, clock, daily_brief
from academy_os.operations_ui import (
    LessonDialog,
    action,
    card,
    clear_layout,
    fill_table,
    money,
    safe,
    table,
    text,
    wrap_scroll,
)


def writable(db):
    return db.write_enabled and (
        not db.security_enabled or bool(db.user and db.user["role"] != "viewer")
    )


class ClosureManager(QDialog):
    def __init__(self, ops, academy, tr, changed, parent=None):
        super().__init__(parent)
        from academy_os.closures import Closures

        self.service = Closures(ops.db)
        self.ops, self.academy, self.tr, self.changed = ops, academy, tr, changed
        self.setWindowTitle(tr("closures"))
        self.resize(980, 720)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("closures"), "title"))
        layout.addWidget(text(tr("closure_help"), "", True))
        form = QFormLayout()
        self.title = QLineEdit()
        self.first, self.last = QDateEdit(QDate.currentDate()), QDateEdit(QDate.currentDate())
        for field in (self.first, self.last):
            field.setCalendarPopup(True)
            field.setDisplayFormat("yyyy-MM-dd")
        form.addRow(tr("closure_title"), self.title)
        dates = QHBoxLayout()
        dates.addWidget(self.first)
        dates.addWidget(text("→"))
        dates.addWidget(self.last)
        form.addRow(tr("closure_first") + " / " + tr("closure_last"), dates)
        layout.addLayout(form)
        layout.addWidget(action(tr("closure_add"), self.save, True))
        self.table = table([tr("closure_title"), tr("closure_first"), tr("closure_last")])
        layout.addWidget(self.table, 1)
        self.preview = table([tr("student_id"), tr("start"), tr("attendance")])
        layout.addWidget(self.preview, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(action(tr("closure_edit"), self.edit))
        buttons.addWidget(action(tr("closure_cancel"), self.cancel))
        buttons.addWidget(action(tr("closure_remove"), self.remove))
        buttons.addWidget(action(tr("close"), self.accept))
        layout.addLayout(buttons)
        self.table.itemSelectionChanged.connect(self.select)
        self.refresh()

    def refresh(self):
        self.rows = self.service.rows()
        fill_table(self.table, [(r["title"], r["first"], r["last"]) for r in self.rows])
        if self.rows:
            self.table.selectRow(0)
        self.select()

    def selected(self):
        i = self.table.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def select(self):
        row = self.selected()
        affected = self.service.affected(row["id"]) if row else []
        fill_table(
            self.preview,
            [
                (r["student"], r["starts"][:16].replace("T", " "), self.tr(r["attendance"]))
                for r in affected
            ],
        )

    def save(self):
        if writable(self.ops.db) and safe(
            self,
            self.tr,
            lambda: self.service.save(
                self.first.date().toString("yyyy-MM-dd"),
                self.last.date().toString("yyyy-MM-dd"),
                self.title.text(),
            ),
        ):
            self.title.clear()
            self.changed()
            self.refresh()

    def remove(self):
        row = self.selected()
        if (
            row
            and writable(self.ops.db)
            and QMessageBox.question(self, self.tr("closure_remove"), row["title"] + "?")
            == QMessageBox.Yes
        ):
            if safe(self, self.tr, lambda: self.service.remove(row["id"])):
                self.changed()
                self.refresh()

    def edit(self):
        row = self.selected()
        if not row or not writable(self.ops.db):
            return
        editor = QDialog(self)
        editor.setWindowTitle(self.tr("closure_edit"))
        form = QFormLayout(editor)
        title = QLineEdit(row["title"])
        first = QDateEdit(QDate.fromString(row["first"], "yyyy-MM-dd"))
        last = QDateEdit(QDate.fromString(row["last"], "yyyy-MM-dd"))
        for field in (first, last):
            field.setCalendarPopup(True)
            field.setDisplayFormat("yyyy-MM-dd")
        form.addRow(self.tr("closure_title"), title)
        form.addRow(self.tr("closure_first"), first)
        form.addRow(self.tr("closure_last"), last)

        def commit():
            if safe(
                editor,
                self.tr,
                lambda: self.service.save(
                    first.date().toString("yyyy-MM-dd"),
                    last.date().toString("yyyy-MM-dd"),
                    title.text(),
                    row["id"],
                ),
            ):
                editor.accept()
                self.changed()
                self.refresh()

        form.addRow(action(self.tr("closure_add"), commit, True))
        editor.exec()

    def cancel(self):
        from datetime import datetime

        row = self.selected()
        if not row or not writable(self.ops.db):
            return
        now = clock(self.academy)
        count = sum(
            r["attendance"] == "pending" and datetime.fromisoformat(r["starts"]) > now
            for r in self.service.affected(row["id"])
        )
        if (
            count
            and QMessageBox.question(
                self, self.tr("closure_cancel"), self.tr("closure_confirm").format(count=count)
            )
            == QMessageBox.Yes
        ):
            if safe(self, self.tr, lambda: self.service.cancel_pending(row["id"], now)):
                self.changed()
                self.select()


class BatchAttendance(QDialog):
    def __init__(self, ops, academy, tr, changed, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed = ops, academy, tr, changed
        self.setWindowTitle(tr("batch_attendance"))
        self.resize(760, 650)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("batch_attendance"), "title"))
        layout.addWidget(text(tr("batch_attendance_help"), "", True))
        now = clock(academy)
        rows = [
            r
            for r in ops.lessons(now.date().isoformat())
            if r["status"] == "scheduled"
            and r["attendance"] == "pending"
            and r["ends"] <= now.isoformat()
        ]
        area = QWidget()
        body = QVBoxLayout(area)
        self.checks = []
        for row in rows:
            check = QCheckBox(
                row["starts"][11:16] + " · " + row["student"] + " · " + row["teacher"]
            )
            check.setChecked(True)
            body.addWidget(check)
            self.checks.append((row["id"], check))
        if not rows:
            body.addWidget(text(tr("brief_empty"), "", True))
        body.addStretch()
        layout.addWidget(wrap_scroll(area), 1)
        self.state = QComboBox()
        for state in ("present", "absent", "excused"):
            self.state.addItem(tr(state), state)
        layout.addWidget(self.state)
        layout.addWidget(action(tr("batch_apply"), self.apply, True))

    def apply(self):
        from academy_os.closures import mark_pending_batch

        ids = [lid for lid, check in self.checks if check.isChecked()]
        state = self.state.currentData()
        if (
            ids
            and writable(self.ops.db)
            and QMessageBox.question(
                self,
                self.tr("batch_attendance"),
                self.tr("batch_confirm").format(count=len(ids), state=self.tr(state)),
            )
            == QMessageBox.Yes
        ):
            if safe(
                self,
                self.tr,
                lambda: mark_pending_batch(self.ops.db, ids, state, clock(self.academy)),
            ):
                self.changed()
                self.accept()


def makeup_dialog(ops, academy, tr, changed, row, parent):
    if not writable(ops.db):
        return
    if row["status"] != "cancelled" and row["attendance"] not in ("absent", "excused"):
        QMessageBox.information(parent, tr("makeup"), tr("makeup_invalid"))
        return
    dialog = LessonDialog(
        ops, academy, tr, parent=parent, student_id=row["student_id"], replaces_id=row["id"]
    )
    for key in ("teacher_id", "room_id"):
        dialog.fields[key].setCurrentIndex(max(0, dialog.fields[key].findData(row[key])))
    dialog.fields["notes"].setText(tr("makeup") + " · " + row["starts"][:16])
    if dialog.exec() == QDialog.Accepted:
        changed()


class WeeklyManager(QDialog):
    def __init__(self, ops, academy, tr, changed, parent=None, student_id=None):
        super().__init__(parent)
        self.ops, self.academy, self.tr, self.changed = ops, academy, tr, changed
        self.service = WeeklyTimetable(ops.db, academy)
        self.student_id = student_id
        self.setWindowTitle(tr("weekly_timetable"))
        self.resize(1060, 710)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("weekly_timetable"), "title"))
        layout.addWidget(text(tr("weekly_help"), "", True))
        self.table = table(
            [
                tr(k)
                for k in (
                    "student_id",
                    "teacher_id",
                    "day_view",
                    "start",
                    "minutes",
                    "weekly_status",
                )
            ]
        )
        layout.addWidget(self.table, 1)
        self.issues = text("", "", True)
        layout.addWidget(self.issues)
        buttons = QHBoxLayout()
        for key, callback in (
            ("add_lesson", self.add),
            ("weekly_edit", self.edit),
            ("weekly_pause", self.pause),
        ):
            button = action(tr(key), callback, key == "add_lesson")
            button.setEnabled(writable(ops.db))
            buttons.addWidget(button)
        buttons.addWidget(action(tr("close"), self.accept))
        layout.addLayout(buttons)
        self.table.itemDoubleClicked.connect(lambda *_: self.edit())
        self.refresh()

    def refresh(self):
        self.rows = self.service.rules()
        if self.student_id:
            self.rows = [r for r in self.rows if r["student_id"] == self.student_id]
        days = get_day_names(locale=self.tr.language)
        fill_table(
            self.table,
            [
                (
                    r["student"],
                    r["teacher"],
                    days[r["weekday"]],
                    r["time"],
                    r["minutes"],
                    self.tr("active" if r["active"] else "cancelled"),
                )
                for r in self.rows
            ],
        )
        from academy_os.followup_ui import bind_student_table

        bind_student_table(self.table, self.rows, 0, self.ops, self.academy, self.tr, self.changed)
        if writable(self.ops.db):
            now = clock(self.academy)
            errors = self.service.generate(now.date(), now.date() + timedelta(weeks=8))
            self.issues.setText(
                "\n".join(
                    e["student"]
                    + " · "
                    + e["starts"][:16].replace("T", " ")
                    + " · "
                    + self.tr(e["reason"])
                    for e in errors[:12]
                )
            )

    def selected(self):
        index = self.table.currentRow()
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def add(self):
        if (
            writable(self.ops.db)
            and LessonDialog(
                self.ops,
                self.academy,
                self.tr,
                parent=self,
                weekly=True,
                student_id=self.student_id,
            ).exec()
            == QDialog.Accepted
        ):
            self.changed()
            self.refresh()

    def edit(self):
        row = self.selected()
        if (
            writable(self.ops.db)
            and row
            and row["active"]
            and LessonDialog(self.ops, self.academy, self.tr, parent=self, weekly_rule=row).exec()
            == QDialog.Accepted
        ):
            self.changed()
            self.refresh()

    def pause(self):
        row = self.selected()
        if (
            writable(self.ops.db)
            and row
            and row["active"]
            and QMessageBox.question(self, self.tr("weekly_pause"), self.tr("weekly_confirm"))
            == QMessageBox.Yes
        ):
            if safe(self, self.tr, lambda: self.service.pause(row["id"])):
                self.changed()
                self.refresh()


class DailyDesk(QDialog):
    def __init__(self, ops, academy, theme, tr, changed, navigate, parent=None):
        super().__init__(parent)
        self.ops, self.academy, self.theme, self.tr, self.changed, self.navigate = (
            ops,
            academy,
            theme,
            tr,
            changed,
            navigate,
        )
        self.setWindowTitle(tr("brief_title"))
        self.resize(1060, 760)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("brief_title"), "title"))
        layout.addWidget(text(tr("brief_intro"), "", True))
        shortcuts = QHBoxLayout()
        shortcuts.addWidget(
            action(
                tr("closures"), lambda: ClosureManager(ops, academy, tr, self.updated, self).exec()
            )
        )
        shortcuts.addWidget(
            action(
                tr("closeout"),
                self.closeout,
            )
        )
        layout.addLayout(shortcuts)
        self.filter = QComboBox()
        for key in ("all", "attendance", "money", "setup"):
            self.filter.addItem(tr("brief_" + key), key)
        layout.addWidget(self.filter)
        area = QWidget()
        self.cards = QVBoxLayout(area)
        layout.addWidget(wrap_scroll(area), 1)
        self.footer = text("", "eyebrow", True)
        layout.addWidget(self.footer)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.setInterval(15000)
        self.timer.timeout.connect(lambda: self.refresh() if self.isActiveWindow() else None)
        self.timer.start()
        self.refresh()

    def closeout(self):
        from academy_os.storage import Repository
        from academy_os.workflow_ui import CloseoutDialog

        CloseoutDialog(Repository(self.ops.db), self.tr, self.updated, self).exec()

    def refresh(self, *_):
        clear_layout(self.cards)
        groups = {
            "attendance": {
                "attendance_needed",
                "not_started",
                "in_progress",
                "makeup_needed",
                "longer_lesson",
                "closure_conflict",
                "teacher_away",
                "lesson_review_needed",
                "month_close",
            },
            "money": {"collect_invoice", "collect_balance", "generate_due", "package_low"},
            "setup": {"no_upcoming", "missing_fee"},
        }
        items = daily_brief(self.ops.db, self.academy)
        category = self.filter.currentData()
        if category != "all":
            items = [r for r in items if r["key"] in groups[category]]
        for item in items[:60]:
            tile, body = card(self.tr(item["key"]))
            name = text(item["name"], "section")
            if "student_id" in item:
                from PySide6.QtCore import Qt

                name.setCursor(Qt.PointingHandCursor)
                name.mousePressEvent = lambda event, r=item: self.profile(r)
            body.addWidget(name)
            details = item.get("when", "")
            if "amount" in item:
                details += " · " + money(item["amount"], self.academy.currency, self.tr)
            if item["key"] == "longer_lesson":
                details += " · " + self.tr("longer_help").format(**item)
            if item["key"] == "closure_conflict":
                details += " · " + item["reason"]
            if item["key"] == "package_low":
                details = self.tr("package_remaining").format(**item)
            body.addWidget(text(details, "", True))
            buttons = QHBoxLayout()
            if "student_id" in item:
                buttons.addWidget(
                    action(self.tr("workspace_open"), lambda checked=False, r=item: self.profile(r))
                )
            if writable(self.ops.db):
                if item["key"] == "attendance_needed":
                    buttons.addWidget(
                        action(
                            self.tr("lesson_review"),
                            lambda checked=False, r=item: self.review(r),
                            True,
                        )
                    )
                    for state in ("present", "absent", "excused"):
                        buttons.addWidget(
                            action(
                                self.tr(state),
                                lambda checked=False, s=state, r=item: self.attendance(r, s),
                                state == "present",
                            )
                        )
                elif item["key"] in ("lesson_review_needed", "month_close"):
                    buttons.addWidget(
                        action(
                            self.tr("lesson_review"),
                            lambda checked=False, r=item: self.review(r),
                            True,
                        )
                    )
                    if item["key"] == "month_close":
                        buttons.addWidget(
                            action(
                                self.tr("monthly_tuition"),
                                lambda checked=False, r=item: self.profile(r, finance=True),
                            )
                        )
                        buttons.addWidget(
                            action(
                                self.tr("confirm_next_month"),
                                lambda checked=False, r=item: self.confirm_month(r),
                            )
                        )
                elif item["key"] in (
                    "not_started",
                    "in_progress",
                    "longer_lesson",
                    "closure_conflict",
                    "teacher_away",
                ):
                    buttons.addWidget(
                        action(self.tr("move_quick"), lambda checked=False, r=item: self.edit(r))
                    )
                    buttons.addWidget(
                        action(
                            self.tr("cancel_lesson"), lambda checked=False, r=item: self.cancel(r)
                        )
                    )
                elif item["key"] == "makeup_needed":
                    buttons.addWidget(
                        action(
                            self.tr("makeup"), lambda checked=False, r=item: self.makeup(r), True
                        )
                    )
                elif item["key"] == "no_upcoming":
                    buttons.addWidget(
                        action(
                            self.tr("add_lesson"), lambda checked=False, r=item: self.add(r), True
                        )
                    )
                elif item["key"] in ("collect_invoice", "collect_balance"):
                    buttons.addWidget(
                        action(
                            self.tr("add_payment"),
                            lambda checked=False, r=item: self.profile(r, finance=True),
                            True,
                        )
                    )
                elif item["key"] == "generate_due":
                    buttons.addWidget(action(self.tr("billing"), lambda: self.open_billing(), True))
            body.addLayout(buttons)
            self.cards.addWidget(tile)
        if not items:
            self.cards.addWidget(text(self.tr("brief_empty"), "section", True))
        self.cards.addStretch()
        self.footer.setText(
            self.tr("brief_limit").format(shown=min(60, len(items)), total=len(items))
        )

    def updated(self):
        self.changed()
        self.refresh()

    def lesson(self, item):
        return next(r for r in self.ops.lessons() if r["id"] == item["lesson_id"])

    def attendance(self, item, state):
        if safe(self, self.tr, lambda: self.ops.mark_attendance(item["lesson_id"], state)):
            self.updated()

    def review(self, item):
        from academy_os.followup_ui import LessonReviewDialog

        LessonReviewDialog(
            self.ops, self.academy, self.tr, self.updated, item["lesson_id"], self
        ).exec()

    def confirm_month(self, item):
        from academy_os.lesson_followup import LessonFollowup

        if safe(
            self, self.tr, lambda: LessonFollowup(self.ops.db).confirm_month(item["lesson_id"])
        ):
            self.updated()

    def edit(self, item):
        if (
            LessonDialog(self.ops, self.academy, self.tr, self.lesson(item), self).exec()
            == QDialog.Accepted
        ):
            self.updated()

    def cancel(self, item):
        if (
            QMessageBox.question(self, self.tr("cancel_lesson"), self.tr("confirm_cancel"))
            == QMessageBox.Yes
        ):
            if safe(self, self.tr, lambda: self.ops.cancel_lesson(item["lesson_id"])):
                self.updated()

    def makeup(self, item):
        makeup_dialog(self.ops, self.academy, self.tr, self.updated, self.lesson(item), self)

    def add(self, item):
        if (
            LessonDialog(
                self.ops, self.academy, self.tr, parent=self, student_id=item["student_id"]
            ).exec()
            == QDialog.Accepted
        ):
            self.updated()

    def profile(self, item, finance=False):
        from academy_os.student_workspace import StudentWorkspace

        dialog = StudentWorkspace(
            self.ops, self.academy, self.theme, self.tr, self.updated, item["student_id"], self
        )
        if finance:
            if item.get("invoice_id"):
                dialog.month.setDate(QDate.fromString(item["when"], "yyyy-MM-dd"))
                for i, row in enumerate(dialog.invoice_rows):
                    if row["id"] == item["invoice_id"]:
                        dialog.invoices.selectRow(i)
            dialog.tabs.setCurrentIndex(2)
        dialog.exec()
        self.refresh()

    def open_billing(self):
        self.accept()
        self.navigate("billing")

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)


def brief_card(ops, academy, theme, tr, changed, navigate, parent):
    from datetime import datetime
    from math import ceil

    now = clock(academy)
    items = daily_brief(ops.db, academy, now)
    counts = dict(
        classes=sum(row["status"] == "scheduled" for row in ops.lessons(now.date().isoformat())),
        attendance=sum(r["key"] == "attendance_needed" for r in items),
        money=sum(r["key"] in ("collect_invoice", "collect_balance") for r in items),
    )
    tile, body = card(tr("brief_title"))
    body.addWidget(text(tr("brief_counts").format(**counts), "", True))
    affected = sum(r["key"] == "closure_conflict" for r in items)
    if affected:
        body.addWidget(text(tr("closure_count").format(count=affected), "eyebrow", True))
    upcoming = [
        r
        for r in ops.lessons(now.date().isoformat())
        if r["status"] == "scheduled" and datetime.fromisoformat(r["starts"]) > now
    ]
    if upcoming:
        next_class = min(upcoming, key=lambda r: r["starts"])
        minutes = ceil((datetime.fromisoformat(next_class["starts"]) - now).total_seconds() / 60)
        body.addWidget(
            text(
                tr("next_countdown").format(
                    name=next_class["student"],
                    when=next_class["starts"][11:16],
                    minutes=minutes,
                ),
                "section",
                True,
            )
        )
    body.addWidget(
        action(
            tr("brief_open"),
            lambda: DailyDesk(ops, academy, theme, tr, changed, navigate, parent).exec(),
            True,
        )
    )
    return tile
