"""A compact academy command deck using live records, not decorative sample metrics."""

from datetime import datetime
from math import ceil, sin

from babel.dates import format_date
from babel.numbers import get_currency_precision
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from academy_os.agenda import clock, live_state
from academy_os.conductor import Conductor
from academy_os.operations_ui import (
    Avatar,
    Chart,
    action,
    card,
    clear_layout,
    money,
    text,
    wrap_scroll,
)


class SignalRibbon(QWidget):
    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.phase = 0
        self.setFixedHeight(22)
        self.setToolTip("Decorative music waveform")
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.advance)
        self.timer.start()

    def advance(self):
        if self.isVisible():
            self.phase += 0.08
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(QPointF(0, 11))
        for x in range(0, self.width(), 2):
            y = 11 + sin(x / 15 + self.phase) * sin(x / 83) * 8
            path.lineTo(x, y)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0, QColor(self.theme.primary))
        gradient.setColorAt(1, QColor(self.theme.accent))
        painter.setPen(QPen(QBrush(gradient), 1.6))
        painter.drawPath(path)


class PulseDashboard(QWidget):
    def __init__(self, ops, academy, theme, tr, changed, quick, navigate, demo=False):
        super().__init__()
        from academy_os.storage import Repository

        self.ops, self.academy, self.theme, self.tr = ops, academy, theme, tr
        self.changed, self.quick, self.navigate, self.demo = changed, quick, navigate, demo
        self.repo = Repository(ops.db)
        self.selected_id, self.signature, self.daily = None, None, []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        center = QWidget()
        layout = QVBoxLayout(center)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        hero, body = card()
        hero.setObjectName("focusHero")
        body.setContentsMargins(16, 12, 16, 12)
        body.setSpacing(6)
        head = QHBoxLayout()
        if theme.logo:
            logo = QLabel()
            logo.setPixmap(
                QPixmap(theme.logo).scaled(54, 54, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            head.addWidget(logo)
        else:
            head.addWidget(Avatar(academy.name, 48))
        words = QVBoxLayout()
        words.addWidget(text(academy.name.upper(), "eyebrow"))
        words.addWidget(text(tr("finance_console"), "focusTitle"))
        words.addWidget(text(tr("focus_intro"), "", True))
        head.addLayout(words, 1)
        self.stamp = text("", "eyebrow", True)
        head.addWidget(self.stamp)
        body.addLayout(head)
        self.wave = SignalRibbon(theme, self)
        self.wave.hide()
        shortcuts = QHBoxLayout()
        shortcuts.addWidget(action(tr("add_lesson"), lambda: self.quick("add_lesson"), True))
        shortcuts.addWidget(action(tr("closeout"), lambda: self.open_tool("closeout")))
        shortcuts.addWidget(action(tr("add_payment"), lambda: self.quick("add_payment")))
        workspace = action(tr("workspace_tools"), lambda: None)
        menu = QMenu(workspace)
        for key, tool in (
            ("rules_title", "rules"),
            ("teacher_availability", "availability"),
            ("insights_title", "insights"),
            ("history_title", "history"),
            ("preferences_title", "preferences"),
            ("brand", "brand"),
        ):
            menu.addAction(tr(key), lambda checked=False, name=tool: self.open_tool(name))
        workspace.setMenu(menu)
        shortcuts.addWidget(workspace)
        body.addLayout(shortcuts)
        layout.addWidget(hero)
        metric_layout = QGridLayout()
        self.kpi_tiles, self.values = [], []
        for i, (key, route) in enumerate(
            (
                ("revenue", "finance:payment"),
                ("outstanding", "finance:debt"),
                ("count_lessons", "schedule"),
                ("attendance", "attendance_page"),
            )
        ):
            tile, box = card()
            tile.setObjectName("focusMetric")
            box.setContentsMargins(16, 10, 16, 10)
            box.addWidget(text(tr(key).upper(), "eyebrow"))
            value = text("—", "focusValue")
            box.addWidget(value)
            tile.setCursor(Qt.PointingHandCursor)
            tile.mousePressEvent = lambda event, target=route: self.navigate(target)
            metric_layout.addWidget(tile, 0, i)
            self.kpi_tiles.append(tile)
            self.values.append(value)
        layout.addLayout(metric_layout)
        from academy_os.analytics_ui import AnalyticsPlot

        charts = QGridLayout()
        charts.setSpacing(12)
        self.analytics = []
        for column, (kind, caption, route) in enumerate(
            (
                ("flow", "cash_flow", "finance"),
                ("ring", "month_attendance", "attendance_page"),
                ("volume", "week_load", "schedule"),
            )
        ):
            tile, chart_box = card(tr(caption))
            tile.setObjectName("analyticsCard")
            if kind == "flow":
                legend = QHBoxLayout()
                for title, color in (("receipts", theme.primary), ("charges_view", theme.accent)):
                    label = text("● " + tr(title) + " · " + academy.currency, "eyebrow")
                    label.setStyleSheet("color:" + color)
                    legend.addWidget(label)
                chart_box.addLayout(legend)
            plot = AnalyticsPlot(theme, tr, kind)
            plot.activated.connect(lambda target=route: self.navigate(target))
            chart_box.addWidget(plot)
            self.analytics.append(plot)
            charts.addWidget(tile, 0, column)
            charts.setColumnStretch(column, 5 if kind == "flow" else 3)
        layout.addLayout(charts)
        main = QGridLayout()
        main.setSpacing(14)
        agenda, self.agenda_box = card()
        tasks, self.task_box = card()
        main.addWidget(agenda, 0, 0)
        main.addWidget(tasks, 0, 1)
        main.setColumnStretch(0, 3)
        main.setColumnStretch(1, 2)
        layout.addLayout(main)
        bottom = QHBoxLayout()
        self.command = QLineEdit()
        self.command.setPlaceholderText(tr("focus_command"))
        self.command.returnPressed.connect(self.ask)
        bottom.addWidget(self.command, 1)
        bottom.addWidget(action(tr("open_copilot") + " · Ctrl+J", self.ask, True))
        layout.addLayout(bottom)
        self.trend, self.trend_box = card(tr("trend"))
        layout.addWidget(self.trend)
        self.trend.hide()
        footer = QHBoxLayout()
        footer.addWidget(text(tr("demo_data" if demo else "real_data"), "eyebrow"), 1)
        self.favorite = action(tr("favorite_route"), self.go_favorite)
        footer.addWidget(self.favorite)
        footer.addWidget(
            action(tr("trend"), lambda: self.trend.setVisible(not self.trend.isVisible()))
        )
        footer.addWidget(action(tr("insights_title"), lambda: self.open_tool("insights")))
        layout.addLayout(footer)
        layout.addStretch()
        outer.addWidget(wrap_scroll(center))
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.refresh()

    def tick(self):
        if not self.isVisible():
            return
        now = clock(self.academy)
        signature = (
            self.ops.rows("SELECT COALESCE(MAX(id),0) AS id FROM audit_events")[0]["id"],
            now.strftime("%Y-%m-%d %H:%M"),
            tuple(live_state(r, now) for r in self.daily),
        )
        if signature != self.signature:
            self.refresh()

    def refresh(self):
        now = clock(self.academy)
        self.daily = self.ops.lessons(now.date().isoformat())
        self.signature = (
            self.ops.rows("SELECT COALESCE(MAX(id),0) AS id FROM audit_events")[0]["id"],
            now.strftime("%Y-%m-%d %H:%M"),
            tuple(live_state(r, now) for r in self.daily),
        )
        tr = self.tr
        self.stamp.setText(
            format_date(now, "EEE, d MMM", locale=tr.language)
            + "\n"
            + now.strftime("%H:%M")
            + " · "
            + self.academy.timezone
        )
        metrics = self.ops.metrics(self.academy.currency, now.date().isoformat())
        from academy_os.analytics_ui import dashboard_series

        series = dashboard_series(self.ops, self.academy, now)
        for plot in self.analytics:
            plot.set_data(series)
        values = [
            money(metrics["revenue"], self.academy.currency, tr),
            money(metrics["outstanding"], self.academy.currency, tr),
            str(metrics["lessons"]),
            str(metrics["attendance"]) + "%" if metrics["attendance"] is not None else "—",
        ]
        for label, value in zip(self.values, values, strict=True):
            label.setText(value)
        clear_layout(self.agenda_box)
        header = QHBoxLayout()
        header.addWidget(text(tr("today_agenda") + " · " + str(len(self.daily)), "section"), 1)
        header.addWidget(action(tr("see_all"), lambda: self.navigate("schedule")))
        self.agenda_box.addLayout(header)
        upcoming = [
            r
            for r in self.daily
            if r["status"] == "scheduled" and datetime.fromisoformat(r["starts"]) > now
        ]
        if upcoming:
            row = upcoming[0]
            self.agenda_box.addWidget(
                text(
                    tr("next_countdown").format(
                        name=row["student"],
                        when=row["starts"][11:16],
                        minutes=ceil(
                            (datetime.fromisoformat(row["starts"]) - now).total_seconds() / 60
                        ),
                    ),
                    "eyebrow",
                    True,
                )
            )
        relevant = sorted(
            self.daily, key=lambda r: (live_state(r, now) in ("finished", "cancelled"), r["starts"])
        )
        for row in relevant[:3]:
            item = QHBoxLayout()
            item.addWidget(text(row["starts"][11:16], "eyebrow"))
            button = action(
                row["student"] + " · " + (row["instrument"] or tr("none")),
                lambda checked=False, sid=row["student_id"]: self.select_student(sid),
            )
            button.setObjectName("focusRow")
            button.setMinimumHeight(42)
            item.addWidget(button, 1)
            item.addWidget(text(tr(live_state(row, now)), "eyebrow", True))
            self.agenda_box.addLayout(item)
        if not relevant:
            self.agenda_box.addWidget(text(tr("no_next"), "", True))
        self.agenda_box.addStretch()
        clear_layout(self.task_box)
        header = QHBoxLayout()
        header.addWidget(text(tr("next_decisions"), "section"), 1)
        header.addWidget(action(tr("see_all"), self.open_desk))
        self.task_box.addLayout(header)
        decisions = Conductor(self.repo).snapshot(now)["items"]
        for item in [r for r in decisions if not r["deferred"]][:2]:
            button = action(
                tr(item["key"]) + "\n" + item["name"] + " · " + item.get("when", ""),
                lambda checked=False, value=item: self.decide(value),
            )
            button.setObjectName("focusDecision")
            button.setMinimumHeight(58)
            self.task_box.addWidget(button)
        self.task_box.addStretch()
        clear_layout(self.trend_box)
        self.trend_box.addWidget(
            Chart(
                [
                    v / 10 ** get_currency_precision(self.academy.currency)
                    for _, v in metrics["trend"]
                ],
                [
                    format_date(datetime.fromisoformat(m + "-01"), "MMM", locale=tr.language)
                    for m, _ in metrics["trend"]
                ],
                self.theme.chart_color,
                self.theme.font_color,
            )
        )
        prefs = self.repo.setting("work_preferences", {})
        favorite = prefs.get("favorite", "schedule")
        if favorite not in ("schedule", "students", "finance:payment", "finance:debt"):
            favorite = "schedule"
        self.favorite.setText(tr("favorite_route") + " · " + tr(favorite.split(":")[0]))
        if prefs.get("quiet_motion", False):
            self.wave.timer.stop()
        elif not self.wave.timer.isActive():
            self.wave.timer.start()

    def decide(self, item):
        self.navigate("conductor")
        page = getattr(self.window(), "operation_pages", {}).get("conductor")
        if page:
            page.focus_decision(item["task_key"])

    def open_tool(self, name):
        from academy_os.workflow_ui import (
            CloseoutDialog,
            HistoryDialog,
            InsightsDialog,
            PreferencesDialog,
            RulesDialog,
            TeacherAvailabilityDialog,
        )

        dialogs = dict(
            closeout=CloseoutDialog,
            history=HistoryDialog,
            insights=InsightsDialog,
            preferences=PreferencesDialog,
            rules=RulesDialog,
            availability=TeacherAvailabilityDialog,
        )
        if name == "brand":
            self.navigate("brand")
        else:
            dialogs[name](self.repo, self.tr, self.changed, self).exec()

    def ask(self):
        self.navigate("assistant_page")
        if self.command.text().strip():
            page = self.window().operation_pages["assistant_page"]
            page.prompt.setPlainText(self.command.text())
            self.command.clear()
            page.request()

    def go_favorite(self):
        route = self.repo.setting("work_preferences", {}).get("favorite", "schedule")
        self.navigate(
            route
            if route in ("schedule", "students", "finance:payment", "finance:debt")
            else "schedule"
        )

    def shortcut(self, command):
        self.navigate(command) if command.startswith(
            "finance"
        ) or command == "schedule" else self.quick(command)

    def open_desk(self):
        self.navigate("conductor")

    def select_student(self, student_id):
        from academy_os.followup_ui import student_dialog

        self.selected_id = student_id
        student_dialog(self.ops, self.academy, self.tr, self.changed, student_id, self)
