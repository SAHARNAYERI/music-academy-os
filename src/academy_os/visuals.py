"""Painted wallpaper and real-data charts for the signature glass dashboard."""

import hashlib
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget


class Wallpaper(QWidget):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.set_theme(theme)

    def set_theme(self, theme):
        self.theme = theme
        self.pixmap = QPixmap(
            theme.background_image or str(Path(__file__).parent / "assets/conservatory.png")
        )
        if theme.background_blur and not self.pixmap.isNull():
            from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene

            scene = QGraphicsScene()
            item = QGraphicsPixmapItem(self.pixmap)
            effect = QGraphicsBlurEffect()
            effect.setBlurRadius(theme.background_blur * 2)
            item.setGraphicsEffect(effect)
            scene.addItem(item)
            result = QPixmap(self.pixmap.size())
            result.fill(Qt.transparent)
            painter = QPainter(result)
            scene.render(painter, QRectF(result.rect()), QRectF(self.pixmap.rect()))
            painter.end()
            self.pixmap = result
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        light = self.theme.mode == "light"
        painter.fillRect(self.rect(), QColor("#edf2f8" if light else self.theme.secondary))
        if not self.pixmap.isNull() and (
            self.theme.background_image or self.theme.background in ("Aurora", "Conservatory")
        ):
            scaled = self.pixmap.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            painter.drawPixmap(
                (self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled
            )
            overlay = QColor(248, 250, 255) if light else QColor(3, 9, 18)
            overlay.setAlpha(int(self.theme.background_dim * 2.55))
            painter.fillRect(self.rect(), overlay)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor(248, 250, 255, 45) if light else QColor(3, 10, 20, 20))
        gradient.setColorAt(1, QColor(237, 243, 250, 225) if light else QColor(3, 10, 20, 220))
        painter.fillRect(self.rect(), gradient)
        for x, y, color in (
            (self.width() * 0.72, self.height() * 0.4, self.theme.accent),
            (self.width() * 0.3, self.height() * 0.85, self.theme.primary),
        ):
            glow = QRadialGradient(x, y, self.width() * 0.4)
            c = QColor(color)
            c.setAlpha(35)
            glow.setColorAt(0, c)
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            painter.fillRect(self.rect(), glow)
        if self.theme.background == "Orbit" and not self.theme.background_image:
            painter.setRenderHint(QPainter.Antialiasing)
            rim = QColor(self.theme.accent)
            rim.setAlpha(24 if light else 28)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(rim, 1))
            for offset in (0, 32, 80):
                painter.drawEllipse(
                    QRectF(
                        self.width() * 0.55 - offset,
                        -self.height() * 0.45 - offset,
                        self.width() * 0.8 + offset * 2,
                        self.width() * 0.8 + offset * 2,
                    )
                )


class Avatar(QWidget):
    def __init__(self, name, size=64):
        super().__init__()
        self.name = name
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        colors = ("#418ea8", "#8774d6", "#be8752", "#40988a", "#b76887")
        color = colors[int(hashlib.sha256(self.name.encode()).hexdigest()[:4], 16) % len(colors)]
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(color).lighter(150))
        gradient.setColorAt(1, QColor(color).darker(180))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor("#bad8ee"), 1.5))
        painter.drawEllipse(QRectF(2, 2, self.width() - 4, self.height() - 4))
        font = painter.font()
        font.setPixelSize(self.width() // 3)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        initials = "".join(part[0] for part in self.name.split()[:2]).upper()
        painter.drawText(self.rect(), Qt.AlignCenter, initials)


class Chart(QWidget):
    def __init__(self, values, labels, color, text_color, donut=False):
        super().__init__()
        self.values, self.labels = values, labels
        self.color, self.text_color = color, text_color
        self.donut = donut
        self.setMinimumHeight(150)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(self.color)
        text = QColor(self.text_color)
        font = p.font()
        font.setPixelSize(11)
        p.setFont(font)
        if self.donut:
            total = sum(self.values)
            rect = QRectF(14, 18, 130, 130)
            offset = 90 * 16
            palette = (self.color, "#477df4", "#bb83eb", "#e28c69", "#40bfad", "#6d83a5")
            p.setPen(QPen(QColor(100, 120, 160, 50), 22))
            p.drawEllipse(rect.adjusted(12, 12, -12, -12))
            for i, (value, title) in enumerate(zip(self.values, self.labels, strict=True)):
                c = QColor(palette[i % len(palette)])
                span = int(360 * 16 * value / total) if total else 0
                p.setPen(QPen(c, 22))
                p.drawArc(rect.adjusted(12, 12, -12, -12), offset, -span)
                offset -= span
                p.fillRect(165, 25 + i * 22, 6, 6, c)
                p.setPen(text)
                p.drawText(
                    QRectF(180, 17 + i * 22, max(30, self.width() - 180), 22),
                    Qt.AlignVCenter,
                    f"{title}  {value}",
                )
            return
        rect = QRectF(42, 16, self.width() - 58, self.height() - 43)
        maximum = max(self.values, default=0) or 1
        for i in range(5):
            y = rect.bottom() - i * rect.height() / 4
            p.setPen(QPen(QColor(130, 160, 200, 32), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(text)
            value = maximum * i / 4
            caption = f"{value / 1000:.1f}k" if maximum >= 1000 else f"{value:.0f}"
            p.drawText(QRectF(0, y - 9, 36, 18), Qt.AlignRight, caption)
        count = max(1, len(self.values))
        points = []
        for i, value in enumerate(self.values):
            x = rect.left() + (i + 0.5) * rect.width() / count
            height = value / maximum * rect.height() * 0.9
            gradient = QLinearGradient(0, rect.bottom() - height, 0, rect.bottom())
            gradient.setColorAt(0, color.lighter(130))
            gradient.setColorAt(1, color.darker(200))
            p.setPen(Qt.NoPen)
            p.setBrush(gradient)
            p.drawRoundedRect(
                QRectF(
                    x - rect.width() / count * 0.3,
                    rect.bottom() - height,
                    rect.width() / count * 0.6,
                    height,
                ),
                3,
                3,
            )
            p.setPen(text)
            p.drawText(QRectF(x - 40, rect.bottom() + 8, 80, 18), Qt.AlignCenter, self.labels[i])
            points.append(QPointF(x, rect.bottom() - height))
        p.setPen(QPen(color.lighter(150), 2))
        for first, second in zip(points, points[1:], strict=False):
            p.drawLine(first, second)
        p.setBrush(QColor("#dcefff"))
        for point in points:
            p.drawEllipse(point, 3, 3)


class CopilotOrb(QWidget):
    def __init__(self, primary, accent, size=80):
        super().__init__()
        self.primary, self.accent = primary, accent
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = self.width() / 2
        glow = QRadialGradient(center, center, center)
        glow.setColorAt(0, QColor(self.accent))
        glow.setColorAt(0.55, QColor(self.primary))
        edge = QColor(self.primary)
        edge.setAlpha(0)
        glow.setColorAt(1, edge)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(self.rect())
        face = QRectF(center * 0.43, center * 0.43, center * 1.14, center * 1.14)
        p.setBrush(QColor("#0c2538"))
        p.setPen(QPen(QColor(self.accent), 2))
        p.drawEllipse(face)
        p.setBrush(QColor("#e4faff"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(center * 0.79, center * 0.95), center * 0.075, center * 0.09)
        p.drawEllipse(QPointF(center * 1.21, center * 0.95), center * 0.075, center * 0.09)
        p.setPen(QPen(QColor(self.accent), 2))
        p.drawArc(QRectF(center * 0.8, center, center * 0.4, center * 0.35), 180 * 16, 180 * 16)
