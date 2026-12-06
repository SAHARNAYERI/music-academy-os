"""Theme-aware geometric Copilot identity drawn natively at every screen scale."""

import math

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class IntelligenceMark(QWidget):
    def __init__(self, theme, size=72):
        super().__init__()
        self.theme = theme
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.advance)
        self.setFixedSize(size, size)

    def set_busy(self, busy):
        if busy:
            self.timer.start()
        else:
            self.timer.stop()
            self.angle = 0
            self.update()

    def advance(self):
        self.angle = (self.angle + 2) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        radius = self.width() * 0.43
        gradient = QRadialGradient(center, radius)
        core = QColor(self.theme.primary)
        core.setAlpha(150)
        edge = QColor(self.theme.primary)
        edge.setAlpha(0)
        gradient.setColorAt(0, core)
        gradient.setColorAt(1, edge)
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(center, radius, radius)
        painter.translate(center)
        painter.rotate(self.angle)
        painter.setBrush(Qt.NoBrush)
        for rotation in (0, 60, 120):
            painter.save()
            painter.rotate(rotation)
            painter.setPen(QPen(QColor(self.theme.accent), 1.1))
            painter.drawEllipse(QPointF(0, 0), radius * 0.78, radius * 0.32)
            painter.restore()
        painter.setBrush(QColor(self.theme.font_color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(0, 0), 4, 4)
        for angle in (0, 120, 240):
            radians = math.radians(angle)
            painter.setBrush(QColor(self.theme.primary))
            painter.drawEllipse(
                QPointF(math.cos(radians) * radius * 0.78, math.sin(radians) * radius * 0.78), 3, 3
            )
