"""Compact, live branding preview matching the real signature dashboard."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from academy_os.operations_ui import action, card, text
from academy_os.visuals import Chart


class BrandPreview(QWidget):
    def __init__(self, academy, theme, tr):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("sample"), "eyebrow", True))
        hero, body = card()
        hero.setObjectName("heroGlass")
        row = QHBoxLayout()
        if theme.logo:
            logo = QLabel()
            logo.setPixmap(
                QPixmap(theme.logo).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            row.addWidget(logo)
        words = QVBoxLayout()
        words.addWidget(text(academy.name or "Music Academy", "section", True))
        words.addWidget(text(academy.tagline or tr("subtitle"), "", True))
        row.addLayout(words)
        body.addLayout(row)
        layout.addWidget(hero)
        row = QHBoxLayout()
        for title, value in [
            (tr("active"), "128"),
            (tr("attendance"), "92%"),
            (tr("revenue"), "€12,480"),
        ]:
            tile, body = card(title)
            body.addWidget(text(value, "metric"))
            row.addWidget(tile)
        layout.addLayout(row)
        row = QHBoxLayout()
        chart, body = card(tr("trend"))
        body.addWidget(
            Chart(
                [4, 7, 8, 11, 14, 18],
                ["1", "2", "3", "4", "5", "6"],
                theme.chart_color,
                theme.font_color,
            )
        )
        row.addWidget(chart, 2)
        if theme.show_profile:
            profile, body = card("Student 360°")
            body.addWidget(text("Emma Lee", "section"))
            body.addWidget(text(tr("practice_28") + " · 210", "", True))
            row.addWidget(profile, 1)
        layout.addLayout(row)
        copilot, body = card(tr("assistant_page"))
        body.addWidget(text(tr("copilot_help"), "", True))
        body.addWidget(action(tr("open_copilot"), lambda: None, True))
        layout.addWidget(copilot)
        layout.addStretch()
