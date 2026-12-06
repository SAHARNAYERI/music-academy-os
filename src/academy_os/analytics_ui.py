"""Live finance and teaching analytics, with inspectable values and native rendering."""

from datetime import timedelta

from babel.dates import format_date
from babel.numbers import get_currency_precision
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


def dashboard_series(ops, academy, now):
    metrics = ops.metrics(academy.currency, now.date().isoformat())
    months = [month for month, value in metrics["trend"]]
    ledger = [r for r in ops.ledger() if not r["voided"] and r["currency"] == academy.currency]
    divisor = 10 ** get_currency_precision(academy.currency)
    receipts = [value / divisor for month, value in metrics["trend"]]
    charges = [
        sum(r["amount"] for r in ledger if r["kind"] == "charge" and r["occurred"][:7] == month)
        / divisor
        for month in months
    ]
    lessons = [r for r in ops.lessons() if r["status"] == "scheduled"]
    states = ("present", "absent", "excused", "pending")
    attendance = [
        sum(r["attendance"] == state and r["starts"][:7] == now.strftime("%Y-%m") for r in lessons)
        for state in states
    ]
    monday = now.date() - timedelta(days=now.weekday())
    days = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    volume = [sum(r["starts"][:10] == day for r in lessons) for day in days]
    return dict(
        months=months,
        receipts=receipts,
        charges=charges,
        states=states,
        attendance=attendance,
        days=days,
        volume=volume,
    )


class AnalyticsPlot(QWidget):
    activated = Signal()

    def __init__(self, theme, tr, kind="flow"):
        super().__init__()
        self.theme, self.tr, self.kind = theme, tr, kind
        self.data = {}
        self.setMinimumHeight(180)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.regions = []

    def set_data(self, data):
        self.data = data
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.activated.emit()

    def mouseMoveEvent(self, event):
        self.setToolTip(
            next((label for rect, label in self.regions if rect.contains(event.position())), "")
        )

    def paintEvent(self, event):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = p.font()
        font.setPixelSize(10)
        p.setFont(font)
        ink = QColor(self.theme.font_color)
        first, second = QColor(self.theme.primary), QColor(self.theme.accent)
        rect = QRectF(36, 12, self.width() - 48, self.height() - 50)
        self.regions = []
        if self.kind == "ring":
            values = self.data["attendance"]
            total = sum(values)
            diameter = min(112, self.width() * 0.44)
            ring = QRectF(8, 14, diameter, diameter)
            p.setPen(QPen(QColor(130, 155, 185, 35), 14))
            p.drawEllipse(ring)
            offset = 90 * 16
            colors = (first, QColor("#f18491"), second, QColor("#879bb8"))
            for i, value in enumerate(values):
                span = int(360 * 16 * value / total) if total else 0
                p.setPen(QPen(colors[i], 14))
                p.drawArc(ring, offset, -span)
                offset -= span
                y = 18 + i * 28
                p.fillRect(int(diameter + 26), y, 5, 5, colors[i])
                p.setPen(ink)
                label = self.tr(self.data["states"][i]) + " · " + str(value)
                label_rect = QRectF(diameter + 40, y - 7, self.width() - diameter - 44, 26)
                p.drawText(label_rect, Qt.AlignVCenter, label)
                self.regions.append((label_rect, label))
            p.setPen(ink)
            font.setPixelSize(26)
            p.setFont(font)
            p.drawText(ring, Qt.AlignCenter, str(total))
            return
        values = self.data["receipts"] if self.kind == "flow" else self.data["volume"]
        others = self.data["charges"] if self.kind == "flow" else []
        maximum = max([*values, *others], default=0) or 1
        for step in range(4):
            y = rect.bottom() - rect.height() * step / 3
            p.setPen(QPen(QColor(130, 155, 185, 30)))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(ink)
            p.drawText(QRectF(0, y - 8, 30, 16), Qt.AlignRight, f"{maximum * step / 3:.0f}")
        count = len(values)
        if self.kind == "flow":
            for series, color in ((values, first), (others, second)):
                points = [
                    QPointF(
                        rect.left() + i * rect.width() / max(1, count - 1),
                        rect.bottom() - value / maximum * rect.height() * 0.92,
                    )
                    for i, value in enumerate(series)
                ]
                path = QPainterPath(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                area = QPainterPath(path)
                area.lineTo(rect.bottomRight())
                area.lineTo(rect.bottomLeft())
                area.closeSubpath()
                gradient = QLinearGradient(0, rect.top(), 0, rect.bottom())
                tint = QColor(color)
                tint.setAlpha(60)
                gradient.setColorAt(0, tint)
                tint.setAlpha(2)
                gradient.setColorAt(1, tint)
                p.fillPath(area, gradient)
                p.setPen(QPen(color, 2))
                p.drawPath(path)
                p.setBrush(color)
                for point in points:
                    p.drawEllipse(point, 3, 3)
        for i, value in enumerate(values):
            fraction = i / max(1, count - 1) if self.kind == "flow" else (i + 0.5) / count
            x = rect.left() + fraction * rect.width()
            if self.kind == "flow":
                from datetime import date

                label = format_date(
                    date.fromisoformat(self.data["months"][i] + "-01"),
                    "MMM",
                    locale=self.tr.language,
                )
                detail = (
                    self.data["months"][i]
                    + f" · {self.tr('receipts')}: {value:,.2f}"
                    + f" · {self.tr('charges_view')}: {others[i]:,.2f}"
                )
            else:
                from datetime import date

                label = format_date(
                    date.fromisoformat(self.data["days"][i]), "EEE", locale=self.tr.language
                )
                bar = QRectF(
                    x - rect.width() / count * 0.28,
                    rect.bottom() - value / maximum * rect.height() * 0.9,
                    rect.width() / count * 0.56,
                    value / maximum * rect.height() * 0.9,
                )
                p.setPen(Qt.NoPen)
                p.setBrush(first)
                p.drawRoundedRect(bar, 4, 4)
                detail = self.data["days"][i] + " · " + str(value) + " " + self.tr("count_classes")
            p.setPen(ink)
            p.drawText(QRectF(x - 28, rect.bottom() + 8, 56, 20), Qt.AlignCenter, label)
            self.regions.append((QRectF(x - 25, rect.top(), 50, rect.height()), detail))
        if not any([*values, *others]):
            p.drawText(rect, Qt.AlignCenter, self.tr("analytics_empty"))
