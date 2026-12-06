"""Brand-colored radar of explicit teacher scores; missing data is never inferred."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget

from academy_os.journey import SKILLS


class SignatureRadar(QWidget):
    def __init__(self, assessments, theme, tr):
        super().__init__()
        self.assessments, self.theme, self.tr = assessments, theme, tr
        self.setMinimumSize(350, 300)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        radius = min(self.width() * 0.31, self.height() * 0.33)

        def point(index, fraction):
            angle = math.pi * index / 3 - math.pi / 2
            return QPointF(
                cx + math.cos(angle) * radius * fraction, cy + math.sin(angle) * radius * fraction
            )

        glow = QRadialGradient(cx, cy, radius * 1.4)
        color = QColor(self.theme.primary)
        color.setAlpha(45)
        glow.setColorAt(0, color)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), glow)
        border = QColor(self.theme.border_color)
        border.setAlpha(80)
        for ring in range(1, 6):
            painter.setPen(QPen(border, 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawPolygon(QPolygonF([point(i, ring / 5) for i in range(6)]))
        painter.setPen(QPen(border, 1))
        for i in range(6):
            painter.drawLine(QPointF(cx, cy), point(i, 1))
        for j, assessment in reversed(list(enumerate(self.assessments[:2]))):
            c = QColor(self.theme.primary if j else self.theme.accent)
            painter.setPen(QPen(c, 2, Qt.DashLine if j else Qt.SolidLine))
            fill = QColor(c)
            fill.setAlpha(20 if j else 70)
            painter.setBrush(fill)
            painter.drawPolygon(
                QPolygonF([point(i, assessment[key] / 5) for i, key in enumerate(SKILLS)])
            )
        painter.setPen(QColor(self.theme.font_color))
        for i, key in enumerate(SKILLS):
            pos = point(i, 1.3)
            value = str(self.assessments[0][key]) if self.assessments else "—"
            painter.drawText(
                QRectF(pos.x() - 72, pos.y() - 20, 144, 40),
                Qt.AlignCenter,
                self.tr(key) + "\n" + value,
            )
