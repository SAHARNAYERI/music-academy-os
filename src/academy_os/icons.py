"""Vector navigation icons independent of installed symbol fonts."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def navigation_icon(key, color):
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2, 2)
    painter.setPen(QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if key == "conductor":
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.drawLine(12, 6, 12, 12)
        painter.drawLine(12, 12, 17, 15)
    elif key == "dashboard":
        for x, y in ((4, 4), (14, 4), (4, 14), (14, 14)):
            painter.drawRoundedRect(QRectF(x, y, 6, 6), 1.5, 1.5)
    elif key in ("students", "teachers"):
        painter.drawEllipse(QRectF(8, 3, 8, 8))
        painter.drawArc(QRectF(4, 12, 16, 14), 0, 180 * 16)
        if key == "teachers":
            painter.drawLine(18, 5, 21, 5)
            painter.drawLine(20, 3, 20, 7)
    elif key == "schedule":
        painter.drawRoundedRect(QRectF(3, 5, 18, 16), 2, 2)
        painter.drawLine(3, 10, 21, 10)
        painter.drawLine(7, 3, 7, 7)
        painter.drawLine(17, 3, 17, 7)
        for x in (7, 12, 17):
            painter.drawPoint(x, 15)
    elif key == "finance":
        painter.drawRoundedRect(QRectF(3, 5, 18, 15), 2, 2)
        painter.drawRoundedRect(QRectF(14, 10, 8, 6), 1, 1)
        painter.drawPoint(17, 13)
    elif key == "practice":
        painter.drawLine(10, 5, 10, 17)
        painter.drawLine(10, 5, 19, 3)
        painter.drawLine(19, 3, 19, 15)
        painter.drawEllipse(QRectF(5, 15, 5, 4))
        painter.drawEllipse(QRectF(14, 13, 5, 4))
    elif key == "equipment_page":
        painter.drawRoundedRect(QRectF(3, 10, 18, 11), 2, 2)
        painter.drawArc(QRectF(8, 3, 8, 10), 0, 180 * 16)
        painter.drawLine(3, 14, 21, 14)
        painter.drawLine(12, 13, 12, 17)
    elif key == "reports_page":
        painter.drawLine(3, 21, 21, 21)
        for x, height in ((5, 7), (10, 11), (15, 16)):
            painter.drawRoundedRect(QRectF(x, 20 - height, 3, height), 1, 1)
    elif key == "assistant_page":
        painter.drawRoundedRect(QRectF(3, 6, 18, 14), 5, 5)
        painter.drawEllipse(QRectF(7, 10, 2, 2))
        painter.drawEllipse(QRectF(15, 10, 2, 2))
        painter.drawArc(QRectF(8, 12, 8, 5), 180 * 16, 180 * 16)
        painter.drawLine(12, 2, 12, 6)
        painter.drawEllipse(QRectF(11, 1, 2, 2))
    elif key == "data_hub":
        painter.drawRoundedRect(QRectF(3, 5, 18, 16), 2, 2)
        painter.drawLine(12, 8, 12, 17)
        painter.drawLine(8, 13, 12, 17)
        painter.drawLine(16, 13, 12, 17)
    elif key == "brand":
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        for x, y in ((8, 8), (14, 7), (17, 12), (7, 14)):
            painter.drawEllipse(QRectF(x, y, 1.5, 1.5))
    else:
        for y, x in ((6, 8), (12, 16), (18, 10)):
            painter.drawLine(3, y, 21, y)
            painter.drawEllipse(QRectF(x - 2, y - 2, 4, 4))
    painter.end()
    return QIcon(pixmap)
