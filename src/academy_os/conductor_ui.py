"""A quiet native daily workspace with live evidence and one next action."""

from babel.dates import format_date
from PySide6.QtCore import QDate, QLocale, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from academy_os.agenda import clock
from academy_os.agenda_ui import writable
from academy_os.conductor import Conductor
from academy_os.operations_ui import action, card, fill_table, money, safe, table, text, wrap_scroll


class DayRhythm(QWidget):
    activated = Signal(int)

    def __init__(self, theme, tr):
        super().__init__()
        self.theme, self.tr, self.lessons, self.now = theme, tr, [], None
        self.setMinimumHeight(100)
        self.setAccessibleName(tr("conduct_rhythm"))
        self.setToolTip(tr("conduct_rhythm"))

    def load(self, lessons, now):
        self.lessons, self.now = lessons, now
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width = max(1, (self.width() - 16) / 24)
        counts = [
            sum(
                r["status"] != "cancelled" and int(r["starts"][11:13]) == hour for r in self.lessons
            )
            for hour in range(24)
        ]
        maximum = max(counts, default=1) or 1
        quiet = QColor(self.theme.font_color)
        quiet.setAlpha(25)
        for hour, count in enumerate(counts):
            height = 6 + count / maximum * 48
            gradient = QLinearGradient(0, 20, 0, 78)
            gradient.setColorAt(0, QColor(self.theme.accent))
            gradient.setColorAt(1, QColor(self.theme.primary))
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient if count else quiet)
            painter.drawRoundedRect(
                QRectF(8 + hour * width, 78 - height, max(2, width - 4), height), 3, 3
            )
            if hour % 4 == 0:
                painter.setPen(QColor(self.theme.font_color))
                painter.drawText(
                    QRectF(6 + hour * width, 81, max(48, width * 2), 18), f"{hour:02}:00"
                )
        if (
            self.now
            and self.lessons
            and self.lessons[0]["starts"][:10] == self.now.date().isoformat()
        ):
            x = 8 + (self.now.hour + self.now.minute / 60) * width
            painter.setPen(QPen(QColor(self.theme.accent), 2))
            painter.drawLine(int(x), 10, int(x), 78)

    def mousePressEvent(self, event):
        self.activated.emit(
            max(0, min(23, int((event.position().x() - 8) / max(1, (self.width() - 16) / 24))))
        )


class ConductorPage(QWidget):
    def __init__(self, repo, academy, theme, tr, changed, quick, navigate, demo=False):
        super().__init__()
        self.repo, self.academy, self.theme, self.tr = repo, academy, theme, tr
        self.changed, self.quick, self.navigate, self.demo = changed, quick, navigate, demo
        self.service = Conductor(repo)
        self.snapshot, self.visible_items, self.revision = {}, [], None
        self.item_limit = 80
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        outer = QVBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        hero, head = card()
        hero.setObjectName("conductorHero")
        line = QHBoxLayout()
        words = QVBoxLayout()
        words.addWidget(text(academy.name.upper(), "eyebrow"))
        words.addWidget(text(tr("conduct_title"), "conductorTitle", True))
        words.addWidget(text(tr("conduct_intro"), "", True))
        line.addLayout(words, 1)
        self.stamp = text("", "eyebrow", True)
        line.addWidget(self.stamp)
        head.addLayout(line)
        shortcuts = QHBoxLayout()
        self.add_class = action(tr("add_lesson"), lambda: quick("add_lesson"), True)
        self.add_report = action(tr("mgr_new_report"), self.record_receipt)
        self.finish_group = action(tr("closeout"), self.closeout)
        for widget in (self.add_class, self.add_report, self.finish_group):
            shortcuts.addWidget(widget)
        shortcuts.addWidget(action(tr("conduct_copy"), self.copy_brief))
        head.addLayout(shortcuts)
        outer.addWidget(hero)
        metrics = QHBoxLayout()
        self.metrics = []
        for caption, callback in (
            ("conduct_actions", lambda: self.choose_category("all")),
            ("conduct_pending", lambda: self.choose_category("receipts")),
            ("conduct_balance", lambda: self.choose_category("money")),
        ):
            tile, layout = card()
            tile.setObjectName("conductorMetric")
            title = action(tr(caption), callback)
            title.setObjectName("conductorMetricLink")
            title.setMinimumHeight(20)
            layout.setContentsMargins(16, 12, 16, 12)
            layout.setSpacing(6)
            layout.addWidget(title)
            value = text("—", "focusValue")
            layout.addWidget(value)
            metrics.addWidget(tile)
            self.metrics.append(value)
        outer.addLayout(metrics)
        split = QSplitter(Qt.Horizontal)
        split.setMinimumHeight(480)
        left, left_box = card()
        heading = QHBoxLayout()
        heading.addWidget(text(tr("conduct_agenda"), "section"), 1)
        self.day = QDateEdit(QDate.fromString(clock(academy).date().isoformat(), "yyyy-MM-dd"))
        self.day.setLocale(QLocale(tr.language))
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("ddd, dd MMM")
        heading.addWidget(self.day)
        heading.addWidget(action(tr("conduct_today"), self.go_today))
        left_box.addLayout(heading)
        self.hours = text("", "eyebrow", True)
        left_box.addWidget(self.hours)
        self.rhythm = DayRhythm(theme, tr)
        self.rhythm.activated.connect(self.select_hour)
        left_box.addWidget(self.rhythm)
        self.agenda = table([tr("start"), tr("student_id"), tr("teacher_id"), tr("conduct_clock")])
        self.agenda.horizontalHeader().setMinimumSectionSize(65)
        self.agenda.setMinimumHeight(140)
        self.agenda.cellDoubleClicked.connect(self.agenda_open)
        self.agenda.itemSelectionChanged.connect(self.enable_actions)
        left_box.addWidget(self.agenda, 1)
        self.day_empty = text(tr("conduct_day_empty"), "", True)
        left_box.addWidget(self.day_empty)
        lesson_actions = QHBoxLayout()
        self.outcome = action(tr("conduct_outcome"), self.open_outcome, True)
        self.profile = action(tr("workspace_open"), self.agenda_profile)
        lesson_actions.addWidget(self.outcome)
        lesson_actions.addWidget(self.profile)
        left_box.addLayout(lesson_actions)
        right, right_box = card()
        right_box.addWidget(text(tr("conduct_queue"), "section"))
        filters = QHBoxLayout()
        self.category = QComboBox()
        for key in ("all", "classes", "money", "receipts", "setup", "deferred"):
            self.category.addItem(
                tr("conduct_pending" if key == "receipts" else "conduct_" + key), key
            )
        filters.addWidget(self.category)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("conduct_search"))
        filters.addWidget(self.search, 1)
        right_box.addLayout(filters)
        self.queue = QListWidget()
        self.queue.setUniformItemSizes(True)
        self.queue.setMinimumHeight(120)
        self.queue.currentRowChanged.connect(self.select_decision)
        self.queue.itemDoubleClicked.connect(lambda *_: self.act())
        right_box.addWidget(self.queue, 1)
        self.count = text("", "eyebrow")
        right_box.addWidget(self.count)
        self.more_rows = action(tr("conduct_more_rows"), self.load_more)
        right_box.addWidget(self.more_rows)
        self.detail_title = text(tr("conduct_choose"), "section", True)
        self.detail_title.setTextFormat(Qt.PlainText)
        right_box.addWidget(self.detail_title)
        self.explanation = text("", "", True)
        self.explanation.setTextFormat(Qt.PlainText)
        right_box.addWidget(self.explanation)
        choices = QHBoxLayout()
        self.next_action = action(tr("conduct_open"), self.act, True)
        self.manage = action(tr("conduct_more"), lambda: None)
        self.manage_menu = QMenu(self.manage)
        self.manage_menu.aboutToShow.connect(self.attention_menu)
        self.manage.setMenu(self.manage_menu)
        choices.addWidget(self.next_action, 1)
        choices.addWidget(self.manage)
        right_box.addLayout(choices)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([570, 500])
        split.setChildrenCollapsible(False)
        outer.addWidget(split, 1)
        self.foot = text(tr("conduct_current_date"), "eyebrow", True)
        outer.addWidget(self.foot)
        if demo:
            outer.addWidget(text(tr("demo_data"), "eyebrow"))
        root.addWidget(wrap_scroll(content))
        self.day.dateChanged.connect(self.refresh)
        self.category.currentIndexChanged.connect(self.reset_filter)
        self.search.textChanged.connect(self.reset_filter)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.refresh()

    def tick(self):
        if not self.isVisible() or self.repo.db.security_enabled and not self.repo.db.user:
            return
        now = clock(self.academy)
        self.stamp.setText(
            format_date(now, "EEE, d MMM", locale=self.tr.language)
            + "\n"
            + now.strftime("%H:%M:%S")
            + " · "
            + self.academy.timezone
        )
        self.rhythm.now = now
        self.rhythm.update()
        # One lightweight journal query per ten seconds; expensive views rebuild
        # only after a real change or a minute transition.
        if now.second % 10 == 0:
            revision = (
                self.service.ops.rows("SELECT MAX(id) AS id FROM audit_events")[0]["id"],
                now.strftime("%Y-%m-%d %H:%M"),
            )
            if revision != self.revision:
                self.refresh()

    def refresh(self, *_):
        now = clock(self.academy)
        selected = self.selected_lesson()
        selected_id = selected["id"] if selected else None
        self.snapshot = self.service.snapshot(now, self.day.date().toString("yyyy-MM-dd"))
        self.revision = (
            self.service.ops.rows("SELECT MAX(id) AS id FROM audit_events")[0]["id"],
            now.strftime("%Y-%m-%d %H:%M"),
        )
        for label, value in zip(
            self.metrics,
            [
                str(self.snapshot["actionable"]),
                str(self.snapshot["pending"]),
                money(self.snapshot["collect"], self.academy.currency, self.tr),
            ],
            strict=True,
        ):
            label.setText(value)
        self.metrics[2].setToolTip(
            self.tr("conduct_finance_note").format(currency=self.academy.currency)
        )
        self.agenda_rows = self.snapshot["lessons"]
        fill_table(
            self.agenda,
            [
                (r["starts"][11:16], r["student"], r["teacher"], self.tr(r["phase"]))
                for r in self.agenda_rows
            ],
        )
        for i, row in enumerate(self.agenda_rows):
            self.agenda.setRowHeight(i, 60)
            self.agenda.item(i, 3).setToolTip(
                self.tr(row["phase"]) + " · " + self.tr(row["attendance"])
            )
        for i, row in enumerate(self.agenda_rows):
            if row["id"] == selected_id:
                self.agenda.selectRow(i)
                break
        else:
            if self.agenda_rows:
                self.agenda.selectRow(0)
        intervals = self.academy.intervals(self.snapshot["day"])
        self.hours.setText(
            self.tr("conduct_hours")
            + " · "
            + (" / ".join(" – ".join(p) for p in intervals) or self.tr("mgr_closed"))
        )
        self.day_empty.setVisible(not self.agenda_rows)
        self.rhythm.load(self.agenda_rows, now)
        self.filter_items()
        self.tick_stamp(now)
        self.enable_actions()

    def tick_stamp(self, now):
        self.stamp.setText(
            format_date(now, "EEE, d MMM", locale=self.tr.language)
            + "\n"
            + now.strftime("%H:%M:%S")
            + " · "
            + self.academy.timezone
        )

    def selected_lesson(self):
        i = self.agenda.currentRow() if hasattr(self, "agenda") else -1
        rows = getattr(self, "agenda_rows", [])
        return rows[i] if 0 <= i < len(rows) else None

    def selected_item(self):
        i = self.queue.currentRow()
        return self.visible_items[i] if 0 <= i < len(self.visible_items) else None

    def choose_category(self, key):
        self.category.setCurrentIndex(self.category.findData(key))

    def filter_items(self, *_):
        prior = self.selected_item()
        prior_key = prior["task_key"] if prior else None
        category = self.category.currentData()
        query = self.search.text().strip().casefold()

        def matches(item):
            if item["deferred"] != (category == "deferred"):
                return False
            if category == "receipts":
                if item["key"] != "conduct_receipt":
                    return False
            elif category not in {"all", "deferred"} and item["category"] != category:
                return False
            words = " ".join(str(item.get(k, "")) for k in ("name", "when", "reference", "reason"))
            return not query or query in (words + " " + self.tr(item["key"])).casefold()

        matching = [r for r in self.snapshot.get("items", []) if matches(r)]
        self.visible_items = matching[: self.item_limit]
        self.more_rows.setVisible(len(matching) > self.item_limit)
        self.queue.blockSignals(True)
        self.queue.clear()
        for item in self.visible_items:
            label = ("◆ " if item["pinned"] else "") + self.tr(item["key"])
            sub = item["name"] or self.academy.name
            if "amount" in item:
                sub += " · " + money(
                    item["amount"], item.get("currency", self.academy.currency), self.tr
                )
            entry = QListWidgetItem(label + "\n" + sub)
            entry.setSizeHint(QSize(0, 64))
            self.queue.addItem(entry)
        self.queue.blockSignals(False)
        index = next((i for i, r in enumerate(self.visible_items) if r["task_key"] == prior_key), 0)
        self.queue.setCurrentRow(index if self.visible_items else -1)
        self.count.setText(
            self.tr("conduct_visible").format(shown=len(self.visible_items), total=len(matching))
        )
        self.select_decision()

    def reset_filter(self, *_):
        self.item_limit = 80
        self.filter_items()

    def load_more(self):
        self.item_limit += 80
        self.filter_items()

    def focus_decision(self, task_key):
        self.search.clear()
        self.choose_category("all")
        self.refresh()
        index = next(
            (i for i, row in enumerate(self.visible_items) if row["task_key"] == task_key), None
        )
        if index is not None:
            self.queue.setCurrentRow(index)
            self.queue.scrollToItem(self.queue.item(index))

    def select_decision(self, *_):
        item = self.selected_item()
        self.detail_title.setText(
            self.tr(item["key"]) + " · " + item["name"] if item else self.tr("conduct_empty")
        )
        if item:
            why = (
                self.tr("conduct_class_evidence")
                if item["key"] == "conduct_review_class"
                else "\n".join(self.tr(k) for k in item["evidence"])
            )
            details = "\n".join(
                str(item[k]) for k in ("when", "reason", "reference") if item.get(k)
            )
            deferred = "\n".join(
                str(item.get(k, "")) for k in ("deferred_until", "reason_note") if item.get(k)
            )
            self.explanation.setText(
                self.tr("conduct_why") + "\n" + why + "\n" + details + deferred
            )
        else:
            self.explanation.setText(self.tr("conduct_no_effect"))
        self.enable_actions()

    def enable_actions(self, *_):
        row = self.selected_lesson()
        self.profile.setEnabled(bool(row))
        self.outcome.setEnabled(bool(row and writable(self.repo.db)))
        self.next_action.setEnabled(bool(self.selected_item()))
        self.manage.setEnabled(bool(self.selected_item() and writable(self.repo.db)))
        for widget in (self.add_class, self.add_report, self.finish_group):
            widget.setEnabled(writable(self.repo.db))

    def attention_menu(self):
        self.manage_menu.clear()
        item = self.selected_item()
        if not item:
            return
        options = (
            [("conduct_restore", "reset", 0)]
            if item["deferred"]
            else [
                (
                    "conduct_unpin" if item["pinned"] else "conduct_pin",
                    "reset" if item["pinned"] else "pin",
                    0,
                ),
                ("conduct_hour", "snooze", 60),
                ("conduct_tomorrow", "snooze", 1440),
                ("conduct_week", "snooze", 10080),
                ("conduct_dismiss", "dismiss", 0),
            ]
        )
        for label, mode, minutes in options:
            self.manage_menu.addAction(
                self.tr(label), lambda checked=False, m=mode, n=minutes: self.attention(m, n)
            )

    def attention(self, mode, minutes):
        item = self.selected_item()
        if not item or not writable(self.repo.db):
            return
        reason = ""
        if mode == "dismiss":
            reason, ok = QInputDialog.getText(self, self.tr("conduct_dismiss"), self.tr("reason"))
            if not ok:
                return
        if safe(
            self,
            self.tr,
            lambda: self.service.attention(item, mode, minutes=minutes, reason=reason),
        ):
            self.refresh()

    def go_today(self):
        self.day.setDate(QDate.fromString(clock(self.academy).date().isoformat(), "yyyy-MM-dd"))

    def select_hour(self, hour):
        i = next(
            (i for i, r in enumerate(self.agenda_rows) if int(r["starts"][11:13]) == hour), None
        )
        if i is not None:
            self.agenda.selectRow(i)
            self.agenda.scrollToItem(self.agenda.item(i, 0))

    def agenda_open(self, row, column):
        self.agenda_profile() if column == 1 else self.open_outcome()

    def agenda_profile(self):
        row = self.selected_lesson()
        if row:
            self.open_student(row["student_id"])

    def open_student(self, sid, finance=False):
        from academy_os.followup_ui import student_dialog

        student_dialog(self.service.ops, self.academy, self.tr, self.updated, sid, self, finance)
        self.refresh()

    def open_outcome(self, lesson_id=None):
        from academy_os.class_ui import ClassStatusDialog

        row = self.selected_lesson()
        identity = lesson_id if type(lesson_id) is int else row["id"] if row else None
        if identity is not None and writable(self.repo.db):
            if not any(r["id"] == identity for r in self.service.ops.lessons()):
                self.refresh()
                return
            ClassStatusDialog(
                self.service.ops, self.academy, self.tr, self.updated, identity, self
            ).exec()
            self.refresh()

    def record_receipt(self):
        from academy_os.manager_ui import ReceiptReportDialog

        if writable(self.repo.db):
            dialog = ReceiptReportDialog(self.service.finance, self.academy, self.tr, parent=self)
            if dialog.exec() == dialog.Accepted:
                self.updated()

    def closeout(self):
        from academy_os.workflow_ui import CloseoutDialog

        if writable(self.repo.db):
            CloseoutDialog(self.repo, self.tr, self.updated, self).exec()

    def act(self):
        item = self.selected_item()
        if not item:
            return
        if not writable(self.repo.db) and "student_id" in item:
            self.open_student(item["student_id"], finance=item["category"] == "money")
            return
        if item["key"] == "conduct_review_class":
            self.open_outcome(item["lesson_id"])
        elif item["key"] == "conduct_receipt":
            from academy_os.manager_ui import review_receipt_report

            review_receipt_report(
                self, self.service.ops, self.academy, self.tr, self.updated, item["receipt_id"]
            )
        elif item["key"] in {"conduct_collect", "conduct_allocate"}:
            from academy_os.manager_ui import open_manager_desk

            open_manager_desk(
                self,
                self.service.ops,
                self.academy,
                self.tr,
                self.updated,
                item["student_id"],
                item.get("receipt_id"),
                allocate=item["key"] == "conduct_allocate",
            )
        elif item["key"] == "generate_due":
            self.navigate("billing")
        elif "lesson_id" in item:
            from academy_os.agenda_ui import DailyDesk

            desk = DailyDesk(
                self.service.ops,
                self.academy,
                self.theme,
                self.tr,
                self.updated,
                self.navigate,
                self,
            )
            try:
                if item["key"] in {"closure_conflict", "teacher_away"}:
                    desk.edit(item)
                elif item["key"] == "makeup_needed":
                    desk.makeup(item)
                elif item["key"] == "month_close":
                    desk.review(item)
            finally:
                desk.timer.stop()
                desk.deleteLater()
            self.refresh()
        elif "student_id" in item:
            self.open_student(item["student_id"], finance=item["category"] == "money")

    def updated(self):
        self.refresh()
        self.changed()

    def copy_brief(self):
        now = clock(self.academy)
        lines = [
            self.academy.name,
            self.snapshot["day"] + " · " + self.academy.timezone,
            self.tr("conduct_actions") + " · " + now.date().isoformat(),
        ]
        for row in self.snapshot["lessons"]:
            lines.append(
                row["starts"][11:16] + " · " + row["student"] + " · " + self.tr(row["phase"])
            )
        for item in self.snapshot["items"]:
            if not item["deferred"]:
                lines.append(self.tr(item["key"]) + " · " + item["name"])
        QGuiApplication.clipboard().setText("\n".join(lines))
        QMessageBox.information(self, self.tr("conduct_copy"), self.tr("conduct_copied"))
