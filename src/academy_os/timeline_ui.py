"""Native hour/day canvas. Dragging proposes a move; changes require review."""

from datetime import datetime, timedelta

from babel.dates import format_date
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from academy_os.agenda import live_state


class LessonTimeline(QWidget):
    moveRequested = Signal(int, str)
    lessonActivated = Signal(int)
    lessonSelected = Signal(int)

    def __init__(self, academy, theme, tr):
        super().__init__()
        self.academy, self.theme, self.tr = academy, theme, tr
        self.rows, self.days, self.hitboxes = [], [], []
        self.drag = None
        self.dragpoint = None
        self.now = datetime.now()
        self.setMinimumWidth(640)
        self.setMouseTracking(True)

    def set_data(self, rows, day, week, now):
        first = datetime.fromisoformat(day)
        if week:
            first -= timedelta(days=first.weekday())
        self.days = [(first + timedelta(days=i)).date() for i in range(7 if week else 1)]
        self.rows, self.now = rows, now
        self.lanes = {}
        for current in self.days:
            lanes = []
            current_rows = sorted(
                [r for r in rows if r["starts"][:10] == current.isoformat()],
                key=lambda r: r["starts"],
            )
            for row in current_rows:
                lane = next((i for i, end in enumerate(lanes) if end <= row["starts"]), len(lanes))
                if lane == len(lanes):
                    lanes.append(row["ends"])
                else:
                    lanes[lane] = row["ends"]
                self.lanes[row["id"]] = (lane, 0)
            for row in current_rows:
                self.lanes[row["id"]] = (self.lanes[row["id"]][0], len(lanes))
        self.start = int(self.academy.opens[:2]) * 60 + int(self.academy.opens[3:])
        self.finish = int(self.academy.closes[:2]) * 60 + int(self.academy.closes[3:])
        self.setMinimumHeight(int(56 + max(480, (self.finish - self.start) * 0.9)))
        self.update()

    def geometry_for(self, row):
        first, last = datetime.fromisoformat(row["starts"]), datetime.fromisoformat(row["ends"])
        if first.date() not in self.days:
            return None
        width = (self.width() - 64) / len(self.days)
        lane, count = self.lanes.get(row["id"], (0, 1))
        lane_width = width / max(1, count)
        minute = first.hour * 60 + first.minute
        duration = (last - first).total_seconds() / 60
        scale = (self.height() - 56) / (self.finish - self.start)
        return QRectF(
            64 + self.days.index(first.date()) * width + lane * lane_width + 4,
            48 + (minute - self.start) * scale,
            lane_width - 8,
            max(24, duration * scale - 3),
        )

    def paintEvent(self, event):
        if not self.days:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        theme = self.theme
        light = theme.mode == "light"
        painter.fillRect(self.rect(), QColor("#f8fbff" if light else theme.surface_color))
        width = (self.width() - 64) / len(self.days)
        scale = (self.height() - 56) / (self.finish - self.start)
        for index, day in enumerate(self.days):
            x = 64 + index * width
            if day.weekday() not in self.academy.working_days:
                painter.fillRect(QRectF(x, 0, width, self.height()), QColor(130, 140, 160, 20))
            painter.setPen(QColor(theme.font_color))
            painter.drawText(
                QRectF(x, 4, width, 36),
                Qt.AlignCenter,
                format_date(day, "EEE d", locale=self.tr.language),
            )
            painter.setPen(QPen(QColor(130, 150, 180, 35)))
            painter.drawLine(int(x), 44, int(x), self.height())
        for minute in range((self.start // 60 + 1) * 60, self.finish, 60):
            y = 48 + (minute - self.start) * scale
            painter.setPen(QColor(theme.font_color))
            painter.drawText(QRectF(0, y - 10, 58, 22), Qt.AlignCenter, f"{minute // 60:02d}:00")
            painter.setPen(QPen(QColor(130, 150, 180, 35)))
            painter.drawLine(64, int(y), self.width(), int(y))
        self.hitboxes = []
        for row in self.rows:
            rect = self.geometry_for(row)
            if rect is None:
                continue
            state = live_state(row, self.now)
            color = QColor(theme.primary if state == "in_progress" else theme.chart_color)
            color.setAlpha(50 if light else 65)
            painter.setBrush(color)
            painter.setPen(QPen(QColor(theme.primary), 1))
            painter.drawRoundedRect(rect, 8, 8)
            painter.setPen(QColor(theme.font_color))
            font = painter.font()
            font.setPixelSize(12)
            painter.setFont(font)
            label = row["student"] + "\n" + row["starts"][11:16] + " · " + self.tr(state)
            painter.drawText(rect.adjusted(7, 3, -4, -2), Qt.AlignLeft | Qt.AlignTop, label)
            self.hitboxes.append((rect, row))
        if self.drag and self.dragpoint is not None:
            row, origin = self.drag
            rect = self.geometry_for(row)
            if rect:
                delta = self.dragpoint - origin
                rect.translate(delta.x(), delta.y())
                painter.setPen(QPen(QColor(theme.accent), 2, Qt.DashLine))
                painter.setBrush(QColor(100, 170, 220, 35))
                painter.drawRoundedRect(rect, 8, 8)
        if self.now.date() in self.days:
            minute = self.now.hour * 60 + self.now.minute
            if self.start <= minute <= self.finish:
                y = 48 + (minute - self.start) * scale
                x = 64 + self.days.index(self.now.date()) * width
                painter.setPen(QPen(QColor(theme.accent), 2))
                painter.drawLine(int(x), int(y), int(x + width), int(y))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        for rect, row in reversed(self.hitboxes):
            if rect.contains(event.position()):
                self.lessonSelected.emit(row["id"])
                self.drag = (row, event.position())
                self.dragpoint = event.position()
                self.setToolTip(row["student"] + " · " + row["teacher"])
                break

    def mouseMoveEvent(self, event):
        self.dragpoint = event.position()
        self.setCursor(Qt.ClosedHandCursor if self.drag else Qt.OpenHandCursor)
        if self.drag:
            self.update()

    def mouseReleaseEvent(self, event):
        drag, self.drag = self.drag, None
        self.dragpoint = None
        self.update()
        self.setCursor(Qt.OpenHandCursor)
        if not drag:
            return
        row, origin = drag
        point = event.position()
        if (point - origin).manhattanLength() < 8:
            self.lessonActivated.emit(row["id"])
            return
        if row["status"] != "scheduled" or row["attendance"] != "pending":
            return
        index = min(
            len(self.days) - 1,
            max(0, int((point.x() - 64) / ((self.width() - 64) / len(self.days)))),
        )
        original = datetime.fromisoformat(row["starts"])
        minute = (
            original.hour * 60
            + original.minute
            + (point.y() - origin.y()) * (self.finish - self.start) / (self.height() - 56)
        )
        minute = max(self.start, min(self.finish - 5, round(minute / 15) * 15))
        first = datetime.combine(self.days[index], datetime.min.time()) + timedelta(minutes=minute)
        self.moveRequested.emit(row["id"], first.isoformat())
