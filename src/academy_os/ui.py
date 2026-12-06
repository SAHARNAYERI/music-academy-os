"""Qt presentation layer. Page registry is the extension point for later modules."""

import copy
import logging
import sqlite3
from zoneinfo import available_timezones

import pycountry
from PySide6.QtCore import QElapsedTimer, QEvent, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from academy_os.accounts import Accounts
from academy_os.accounts_ui import AccountsPage, LoginDialog
from academy_os.assistant_ui import AssistantPage
from academy_os.business import Operations
from academy_os.data_ui import DataHub, backup_tick
from academy_os.icons import navigation_icon
from academy_os.locale import Translator, countries, country_defaults, weekdays
from academy_os.models import Theme
from academy_os.onboarding import SetupWizard as SetupWizard
from academy_os.operations_ui import (
    DirectoryPage,
    EntityDialog,
    FinancePage,
    GlobalSearch,
    LessonDialog,
    SchedulePage,
    TransactionDialog,
)
from academy_os.personalization import BrandPreview
from academy_os.phase4_ui import BillingPage, LicensePage
from academy_os.phase56_ui import EquipmentPage, PracticePage, ReportsPage
from academy_os.pulse_ui import PulseDashboard
from academy_os.style import stylesheet
from academy_os.visuals import Wallpaper
from academy_os.welcome import EMERALD_GOLD

PAGES = (
    "conductor",
    "manager_desk",
    "dashboard",
    "assistant_page",
    "data_hub",
    "students",
    "teachers",
    "rooms",
    "schedule",
    "attendance_page",
    "finance",
    "billing",
    "practice",
    "equipment_page",
    "reports_page",
    "license",
    "brand",
    "settings",
    "accounts",
)
PRESETS = {
    "Nocturne Gold": Theme(
        name="Nocturne Gold",
        primary="#d6b77b",
        secondary="#0b151b",
        accent="#79d6c3",
        font_color="#edf4f2",
        surface_color="#15262d",
        border_color="#587776",
        background="Orbit",
        radius=20,
        density="compact",
        transparency=6,
        background_dim=90,
        shadow=8,
        chart_color="#79d6c3",
        button_style="solid",
    ),
    "Porcelain Ledger": Theme(
        name="Porcelain Ledger",
        mode="light",
        primary="#245c55",
        secondary="#f4f2ec",
        accent="#8c6325",
        font_color="#1a3431",
        surface_color="#fffefb",
        border_color="#9caaa3",
        background="Orbit",
        radius=20,
        density="compact",
        transparency=2,
        background_dim=94,
        shadow=6,
        chart_color="#245c55",
        button_style="solid",
    ),
    "Focus Frost": Theme(
        name="Focus Frost",
        mode="light",
        primary="#335ce3",
        secondary="#f4f7fd",
        accent="#286f68",
        font_color="#192449",
        surface_color="#ffffff",
        border_color="#bcc9dc",
        background="Orbit",
        radius=18,
        density="compact",
        transparency=4,
        background_dim=90,
        shadow=8,
        chart_color="#335ce3",
        button_style="solid",
    ),
    "Midnight Studio": Theme(
        name="Midnight Studio",
        primary="#738cff",
        secondary="#101424",
        accent="#7fe6d0",
        font_color="#f2f5ff",
        surface_color="#1b2239",
        border_color="#788cb2",
        background="Orbit",
        radius=18,
        density="compact",
        transparency=8,
        background_dim=80,
        shadow=8,
        chart_color="#7fe6d0",
        button_style="solid",
    ),
    "Quantum Tide": Theme(
        name="Quantum Tide",
        primary="#61dfdc",
        secondary="#090f1d",
        accent="#b3a0ff",
        font_color="#e6f1ff",
        surface_color="#131f31",
        border_color="#749ebc",
        background="Orbit",
        radius=20,
        transparency=12,
        chart_color="#63bfff",
        shadow=12,
    ),
    "Porcelain Mint": Theme(
        name="Porcelain Mint",
        mode="light",
        primary="#23796f",
        secondary="#e9f3f0",
        accent="#996823",
        font_color="#183b36",
        surface_color="#ffffff",
        border_color="#759a93",
        background="Orbit",
        chart_color="#23796f",
        transparency=8,
        radius=24,
        background_dim=85,
        shadow=12,
    ),
    "Linen Rose": Theme(
        name="Linen Rose",
        mode="light",
        primary="#925474",
        secondary="#f5edf2",
        accent="#916125",
        font_color="#382b38",
        surface_color="#ffffff",
        border_color="#b291a5",
        background="Pearl",
        chart_color="#925474",
        transparency=6,
        radius=26,
        shadow=10,
    ),
    "Obsidian Gold": Theme(
        name="Obsidian Gold",
        primary="#dbb66f",
        secondary="#10141c",
        accent="#e9cfa0",
        font_color="#f5efe4",
        surface_color="#1b222c",
        border_color="#b5a384",
        background="Orbit",
        chart_color="#dbb66f",
        transparency=14,
        radius=26,
        glass=92,
    ),
    "Orbit Atelier": Theme(
        name="Orbit Atelier",
        primary="#54cfbc",
        secondary="#061b24",
        accent="#ecc783",
        font_color="#eaf7f3",
        surface_color="#10262d",
        border_color="#87bbbc",
        transparency=24,
        glass=85,
        radius=24,
        chart_color="#62decb",
        background_dim=64,
        density="comfortable",
    ),
    "Emerald Gold": EMERALD_GOLD,
    "Harmony Glass": Theme(
        name="Harmony Glass",
        primary="#467dd9",
        secondary="#092737",
        accent="#62d6d1",
        surface_color="#101d29",
        border_color="#bed6e2",
        transparency=45,
        glass=88,
        radius=18,
        background_dim=37,
        background_blur=1,
        chart_color="#54b6ff",
    ),
    "Velvet Copper": Theme(
        name="Velvet Copper",
        primary="#b98155",
        secondary="#241b24",
        accent="#e8bf82",
        surface_color="#201e2c",
        border_color="#ceb79e",
        transparency=32,
        glass=90,
        radius=22,
    ),
    "Nocturne Blue": Theme(
        name="Nocturne Blue",
        primary="#5489de",
        secondary="#122534",
        accent="#74dfd2",
        surface_color="#142238",
        transparency=35,
        glass=80,
        radius=18,
    ),
    "Emerald Conservatory": Theme(
        name="Emerald Conservatory",
        primary="#338f80",
        secondary="#152b29",
        accent="#a5e4bc",
        surface_color="#152a27",
        border_color="#a5d2bf",
        transparency=28,
    ),
    "Midnight Sonata": Theme(),
    "Ocean Glass": Theme(
        name="Ocean Glass", primary="#158ca4", secondary="#12333f", accent="#80efd3"
    ),
    "Ivory Atelier": Theme(
        name="Ivory Atelier",
        primary="#7160b5",
        secondary="#dce3f4",
        accent="#554a94",
        font_color="#1a2440",
        mode="light",
        background="Pearl",
    ),
}


def label(text, name="", wrap=False):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, primary=False):
    widget = QPushButton(text.replace("&", "&&"))
    if primary:
        widget.setObjectName("primary")
    widget.clicked.connect(callback)
    return widget


def scroll(widget):
    widget.setObjectName("formbody")
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    return area


def image_label(path, height):
    widget = QLabel()
    widget.setFixedHeight(height)
    pix = QPixmap(path)
    if not pix.isNull():
        widget.setPixmap(pix.scaled(700, height, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return widget


class Dashboard(QWidget):
    def __init__(self, academy, theme, tr, preview=False):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setSpacing(24)
        layout.addWidget(
            label(f"{tr('live')} · {tr('sample')}" if preview else tr("sample"), "eyebrow")
        )
        hero = QFrame()
        hero.setObjectName("hero")
        h = QVBoxLayout(hero)
        h.setContentsMargins(28, 28, 28, 28)
        if theme.logo:
            h.addWidget(image_label(theme.logo, 48))
        h.addWidget(label(academy.name or "Music Academy OS", "title", True))
        h.addWidget(label(tr("welcome"), "", True))
        h.addWidget(label(tr("subtitle"), "", True))
        if theme.banner:
            h.addWidget(image_label(theme.banner, 100))
        layout.addWidget(hero)
        cards = QHBoxLayout()
        for key, value in (
            ("active", "128"),
            ("lessons", "42"),
            ("revenue", "—"),
            ("attendance", "94%"),
        ):
            card = QFrame()
            card.setObjectName("card")
            c = QVBoxLayout(card)
            c.setContentsMargins(20, 20, 20, 20)
            c.addWidget(label(value, "value"))
            c.addWidget(label(tr(key), "", True))
            cards.addWidget(card)
        layout.addLayout(cards)
        card = QFrame()
        card.setObjectName("card")
        c = QVBoxLayout(card)
        c.setContentsMargins(28, 28, 28, 28)
        c.addWidget(label(tr("ready"), "title", True))
        c.addWidget(label(tr("empty"), "", True))
        layout.addWidget(card)
        layout.addStretch()


class AssetPicker(QWidget):
    changed = Signal()

    def __init__(self, value, tr, folder=False):
        super().__init__()
        self.folder = folder
        self.tr = tr
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(value)
        self.edit.setReadOnly(True)
        row.addWidget(self.edit)
        row.addWidget(button(tr("choose"), self.choose))
        row.addWidget(button(tr("clear"), self.edit.clear))
        self.edit.textChanged.connect(self.changed)

    def choose(self):
        if self.folder:
            value = QFileDialog.getExistingDirectory(self, self.tr("choose"))
        else:
            value, _ = QFileDialog.getOpenFileName(
                self, self.tr("choose"), "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
            )
            if value and QPixmap(value).isNull():
                return
        if value:
            self.edit.setText(value)


class AcademyForm(QWidget):
    def __init__(self, academy, tr, operations=False):
        super().__init__()
        self.fields = {}
        self.academy = academy
        self.daily_hours = copy.deepcopy(academy.daily_hours)
        self.date_hours = copy.deepcopy(academy.date_hours)
        form = QFormLayout(self)
        form.setSpacing(12)
        keys = (
            ("currency", "timezone")
            if operations
            else ("name", "country", "address", "phone", "email", "website", "manager", "tagline")
        )
        for key in keys:
            if key in ("country", "currency", "timezone"):
                w = QComboBox()
                values = (
                    countries(tr.language)
                    if key == "country"
                    else (
                        [
                            (c.alpha_3, c.alpha_3)
                            for c in sorted(pycountry.currencies, key=lambda c: c.alpha_3)
                        ]
                        if key == "currency"
                        else [(z, z) for z in sorted(available_timezones())]
                    )
                )
                for title, value in values:
                    w.addItem(title, value)
                w.setCurrentIndex(w.findData(getattr(academy, key)))
            else:
                w = QLineEdit(getattr(academy, key))
                w.setMaxLength(500)
            self.fields[key] = w
            form.addRow(tr(key), w)
        if operations:
            form.addRow(button(tr("mgr_hours"), lambda: self.edit_hours(tr), True))
            form.addRow(label(tr("mgr_hours_summary"), "", True))
            self.days = []
            days = QWidget()
            row = QHBoxLayout(days)
            for i, name in enumerate(weekdays(tr.language)):
                check = QCheckBox(name[:3])
                check.setToolTip(name)
                check.setChecked(i in academy.working_days)
                self.days.append(check)
                row.addWidget(check)
            form.addRow(tr("days"), days)
            for key in ("opens", "closes"):
                w = QTimeEdit(QTime.fromString(getattr(academy, key), "HH:mm"))
                w.setDisplayFormat("HH:mm")
                self.fields[key] = w
                form.addRow(tr(key), w)
            self.fields["backup_folder"] = AssetPicker(academy.backup_folder, tr, True)
            form.addRow(tr("backup_folder"), self.fields["backup_folder"])
            self.update_hour_controls()

    def update_hour_controls(self):
        for widget in (*self.days, self.fields["opens"], self.fields["closes"]):
            widget.setEnabled(not self.daily_hours)

    def apply(self, academy):
        for key, w in self.fields.items():
            value = (
                w.currentData()
                if isinstance(w, QComboBox)
                else (
                    w.time().toString("HH:mm")
                    if isinstance(w, QTimeEdit)
                    else (w.edit.text() if isinstance(w, AssetPicker) else w.text().strip())
                )
            )
            setattr(academy, key, value)
        if hasattr(self, "days"):
            academy.working_days = [i for i, w in enumerate(self.days) if w.isChecked()]
            academy.daily_hours = copy.deepcopy(self.daily_hours)
            academy.date_hours = copy.deepcopy(self.date_hours)

    def edit_hours(self, tr):
        from academy_os.manager_ui import DayHoursDialog

        candidate = copy.deepcopy(self.academy)
        self.apply(candidate)
        dialog = DayHoursDialog(candidate, tr, self)
        if dialog.exec() == QDialog.Accepted:
            self.daily_hours = dialog.academy.daily_hours
            self.date_hours = dialog.academy.date_hours
            for i, widget in enumerate(self.days):
                widget.setChecked(i in dialog.academy.working_days)
            self.update_hour_controls()


class BrandEditor(QWidget):
    changed = Signal(object)

    def __init__(self, theme, academy, tr, repository=None):
        super().__init__()
        self.theme = copy.deepcopy(theme)
        self.academy = academy
        self.tr = tr
        self.repository = repository
        self.presets = dict(PRESETS)
        if repository:
            self.presets.update(
                {
                    name: Theme(**data)
                    for name, data in repository.setting("theme_library", {}).items()
                }
            )
        self.fields = {}
        outer = QHBoxLayout(self)
        body = QWidget()
        form = QFormLayout(body)
        form.setSpacing(14)
        tabs = QTabWidget()
        forms = {}
        for key in ("brand_basics", "brand_images", "brand_type"):
            page = QWidget()
            forms[key] = QFormLayout(page)
            forms[key].setSpacing(14)
            tabs.addTab(scroll(page), tr(key))
        form = forms["brand_basics"]
        preset = QComboBox()
        self.preset_picker = preset
        preset.addItems(self.presets)
        preset.setCurrentText(theme.name)
        form.addRow(tr("preset"), preset)
        theme_name = QLineEdit(theme.name)
        theme_name.setMaxLength(100)
        self.fields["name"] = theme_name
        form.addRow(tr("theme_name"), theme_name)
        if repository:
            form.addRow(button(tr("save_theme"), self.save_named))
        theme_name.textChanged.connect(lambda value: self.set_value("name", value))
        for key in (
            "primary",
            "secondary",
            "accent",
            "font_color",
            "surface_color",
            "border_color",
            "chart_color",
        ):
            w = QPushButton(getattr(theme, key))
            w.clicked.connect(lambda checked=False, k=key: self.pick_color(k))
            self.fields[key] = w
            form.addRow(tr(key), w)
        for key, options in (
            (
                "mode",
                [("Dark", "dark"), ("Light", "light")]
                if tr.language == "en"
                else [("Sombre", "dark"), ("Clair", "light")],
            ),
            ("background", [(x, x) for x in ("Conservatory", "Aurora", "Orbit", "Slate", "Pearl")]),
            (
                "density",
                [("Comfortable", "comfortable"), ("Compact", "compact")]
                if tr.language == "en"
                else [("Confortable", "comfortable"), ("Compact", "compact")],
            ),
        ):
            w = QComboBox()
            for title, value in options:
                w.addItem(title, value)
            w.setCurrentIndex(w.findData(getattr(theme, key)))
            self.fields[key] = w
            (forms["brand_images"] if key == "background" else form).addRow(tr(key), w)
            w.currentIndexChanged.connect(
                lambda index, k=key: self.set_value(k, self.fields[k].currentData())
            )
        for key in ("simple_navigation", "show_profile"):
            w = QCheckBox()
            w.setChecked(getattr(theme, key))
            self.fields[key] = w
            form.addRow(tr(key), w)
            w.toggled.connect(lambda value, k=key: self.set_value(k, value))
        for key, options in (
            ("dashboard_style", ("signature", "focus")),
            ("button_style", ("glow", "solid")),
        ):
            w = QComboBox()
            for value in options:
                w.addItem(tr(value), value)
            w.setCurrentIndex(w.findData(getattr(theme, key)))
            self.fields[key] = w
            form.addRow(tr(key), w)
            w.currentIndexChanged.connect(
                lambda index, k=key: self.set_value(k, self.fields[k].currentData())
            )
        form = forms["brand_type"]
        font = QFontComboBox()
        font.setCurrentText(theme.font)
        self.fields["font"] = font
        form.addRow(tr("font"), font)
        font.currentFontChanged.connect(lambda f: self.set_value("font", f.family()))
        for key, minimum, maximum in (
            ("glass", 0, 100),
            ("transparency", 0, 70),
            ("radius", 0, 36),
            ("background_dim", 0, 95),
            ("background_blur", 0, 20),
            ("font_size", 11, 18),
            ("sidebar_width", 180, 300),
            ("shadow", 0, 40),
            ("icon_size", 16, 32),
        ):
            w = QSpinBox()
            w.setRange(minimum, maximum)
            w.setValue(getattr(theme, key))
            self.fields[key] = w
            form.addRow(tr(key), w)
            w.valueChanged.connect(lambda value, k=key: self.set_value(k, value))
        for key in ("background_image", "logo", "banner"):
            w = AssetPicker(getattr(theme, key), tr)
            self.fields[key] = w
            forms["brand_images"].addRow(tr(key), w)
            w.changed.connect(lambda k=key: self.set_value(k, self.fields[k].edit.text()))
        forms["brand_basics"].addRow(label(tr("brand_live"), "", True))
        outer.addWidget(tabs, 2)
        self.preview = Wallpaper(self.theme)
        self.preview_layout = QVBoxLayout(self.preview)
        outer.addWidget(self.preview, 3)
        preset.currentTextChanged.connect(self.preset)
        self.refresh()

    def pick_color(self, key):
        from PySide6.QtGui import QColor

        color = QColorDialog.getColor(QColor(getattr(self.theme, key)), self)
        if color.isValid():
            self.fields[key].setText(color.name())
            self.set_value(key, color.name())

    def set_value(self, key, value):
        if key == "mode" and value != self.theme.mode:
            colors = (
                dict(
                    font_color="#203348",
                    secondary="#e9eef6",
                    surface_color="#ffffff",
                    border_color="#8b9eb4",
                    accent="#476b91",
                    background_dim=85,
                )
                if value == "light"
                else dict(
                    font_color="#eef3fa",
                    secondary="#122034",
                    surface_color="#18263a",
                    border_color="#9bb4cc",
                    accent="#72d9cf",
                    background_dim=60,
                )
            )
            for field, color in colors.items():
                setattr(self.theme, field, color)
                widget = self.fields[field]
                widget.blockSignals(True)
                if isinstance(widget, QPushButton):
                    widget.setText(color)
                else:
                    widget.setValue(color)
                widget.blockSignals(False)
        if key == "background":
            self.theme.background_image = ""
            if "background_image" in self.fields:
                self.fields["background_image"].edit.blockSignals(True)
                self.fields["background_image"].edit.clear()
                self.fields["background_image"].edit.blockSignals(False)
        setattr(self.theme, key, value)
        self.refresh()
        self.changed.emit(copy.deepcopy(self.theme))

    def preset(self, name):
        assets = {key: getattr(self.theme, key) for key in ("logo", "banner", "background_image")}
        self.theme = copy.deepcopy(self.presets[name])
        if name in PRESETS:
            for key, value in assets.items():
                setattr(self.theme, key, value)
        for key, w in self.fields.items():
            w.blockSignals(True)
            value = getattr(self.theme, key)
            if isinstance(w, QCheckBox):
                w.setChecked(value)
            elif isinstance(w, QFontComboBox):
                w.setCurrentText(value)
            elif isinstance(w, QComboBox):
                w.setCurrentIndex(w.findData(value))
            elif isinstance(w, QSpinBox):
                w.setValue(value)
            elif isinstance(w, QPushButton):
                w.setText(value)
            elif isinstance(w, QLineEdit):
                w.setText(value)
            elif isinstance(w, AssetPicker):
                w.edit.setText(value)
            w.blockSignals(False)
        self.refresh()
        self.changed.emit(copy.deepcopy(self.theme))

    def refresh(self):
        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.preview.setStyleSheet(stylesheet(self.theme))
        self.preview.set_theme(self.theme)
        self.preview_layout.addWidget(BrandPreview(self.academy, self.theme, self.tr))

    def save_named(self):
        from academy_os.operations_ui import safe

        def commit():
            self.repository.save_named_theme(self.theme)
            self.presets[self.theme.name] = self.repository.named_theme(self.theme.name)
            if self.preset_picker.findText(self.theme.name) < 0:
                self.preset_picker.addItem(self.theme.name)

        safe(self, self.tr, commit)


class CommandPalette(QDialog):
    def __init__(self, tr, navigate, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("search"))
        self.resize(530, 390)
        self.tr = tr
        self.navigate = navigate
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("search"))
        self.results = QListWidget()
        layout.addWidget(self.query)
        layout.addWidget(self.results)
        self.query.textChanged.connect(self.filter)
        self.query.returnPressed.connect(self.activate)
        self.results.itemActivated.connect(self.activate)
        self.filter("")

    def filter(self, text):
        self.results.clear()
        self.matches = [key for key in PAGES if text.casefold() in self.tr(key).casefold()]
        self.results.addItems([self.tr(key) for key in self.matches])
        if not self.matches:
            self.results.addItem(self.tr("no_results"))
        self.results.setCurrentRow(0)

    def activate(self, *_):
        index = self.results.currentRow()
        if self.matches and index >= 0:
            self.navigate(self.matches[index])
            self.accept()


class MainWindow(QMainWindow):
    def __init__(self, repo, demo=False):
        super().__init__()
        self.repo = repo
        self.closing = False
        self.ops = Operations(repo.db)
        self.demo = demo
        self.setWindowTitle("Music Academy OS")
        self.resize(1680, 1020)
        self.setMinimumSize(1100, 760)
        self.build()
        self.shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut.activated.connect(self.search)
        self.copilot_shortcut = QShortcut(QKeySequence("Ctrl+J"), self)
        self.copilot_shortcut.activated.connect(lambda: self.navigate("assistant_page"))
        self.day_shortcut = QShortcut(QKeySequence("Ctrl+1"), self)
        self.day_shortcut.activated.connect(lambda: self.navigate("conductor"))
        self.schedule_shortcut = QShortcut(QKeySequence("Ctrl+2"), self)
        self.schedule_shortcut.activated.connect(lambda: self.navigate("schedule"))
        self.backup_timer = QTimer(self)
        self.backup_timer.timeout.connect(self.automatic_backup)
        self.backup_timer.start(3600000)
        QTimer.singleShot(0, self.automatic_backup)
        self.activity = QElapsedTimer()
        self.activity.start()
        from PySide6.QtWidgets import QApplication

        QApplication.instance().installEventFilter(self)
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self.check_idle)
        self.idle_timer.start(1000)
        self.license_timer = QTimer(self)
        self.license_timer.timeout.connect(self.apply_permissions)
        self.license_timer.start(60000)
        self.agenda_timer = QTimer(self)
        self.agenda_timer.timeout.connect(self.agenda_tick)
        self.agenda_timer.start(60000)
        self.agenda_day = ""
        QTimer.singleShot(0, self.agenda_tick)

    def agenda_tick(self):
        if self.closing or (self.repo.db.security_enabled and not self.repo.db.user):
            return
        from datetime import timedelta

        from academy_os.agenda import WeeklyTimetable, clock
        from academy_os.agenda_ui import writable

        now = clock(self.academy)
        self.apply_permissions()
        if (
            writable(self.repo.db)
            and not self.demo
            and self.stack.currentIndex() != self.page_indexes["conductor"]
        ):
            from academy_os.class_ui import prompt_due_classes

            prompt_due_classes(self, now)
        if writable(self.repo.db) and self.agenda_day != now.date().isoformat():
            try:
                errors = WeeklyTimetable(self.repo.db, self.academy).generate(
                    now.date(), now.date() + timedelta(weeks=8)
                )
                self.agenda_day = now.date().isoformat()
                if errors:
                    self.statusBar().showMessage(
                        self.tr("weekly_conflicts").format(count=len(errors)), 30000
                    )
                self.refresh_operations()
            except (ValueError, sqlite3.Error):
                logging.exception("Weekly timetable generation failed")
        elif self.stack.currentIndex() == self.page_indexes["dashboard"]:
            self.operation_pages["dashboard"].refresh()

    def open_trash(self):
        from academy_os.class_ui import TrashDialog

        TrashDialog(self.ops, self.tr, self.refresh_operations, self).exec()

    def dismiss_class_prompt(self):
        prompt = getattr(self, "class_prompt", None)
        if prompt is not None:
            prompt.reject()

    def automatic_backup(self):
        if self.closing:
            return
        path = backup_tick(self.repo)
        if path:
            self.statusBar().showMessage(self.tr("backup_saved") + " · " + str(path), 20000)

    def build(self, page="conductor"):
        self.dismiss_class_prompt()
        self.academy = self.repo.academy()
        self.theme = self.repo.theme()
        self.setWindowTitle(self.academy.name)
        self.setWindowIcon(
            QIcon(self.theme.logo)
            if self.theme.logo
            else navigation_icon("practice", self.theme.accent)
        )
        from PySide6.QtWidgets import QApplication

        QApplication.instance().setApplicationDisplayName(self.academy.name)
        QApplication.instance().setWindowIcon(self.windowIcon())
        self.tr = Translator(self.repo.language())
        self.setStyleSheet(stylesheet(self.theme))
        root = Wallpaper(self.theme)
        self.setCentralWidget(root)
        row = QHBoxLayout(root)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(16)
        sidebar = QFrame()
        sidebar.setObjectName("pulseNav")
        sidebar.setFixedWidth(self.theme.sidebar_width)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(12, 16, 12, 12)
        nav.setSpacing(6)
        if self.theme.logo:
            nav.addWidget(image_label(self.theme.logo, 64))
        nav.addWidget(label(self.academy.name.upper(), "eyebrow", True))
        if self.academy.tagline:
            nav.addWidget(label(self.academy.tagline, "", True))
        self.buttons = {}
        core = (
            "conductor",
            "manager_desk",
            "dashboard",
            "students",
            "schedule",
            "finance",
            "assistant_page",
            "brand",
            "settings",
            "license",
            "data_hub",
        )
        self.more_button = None
        navigation_order = (
            "conductor",
            "dashboard",
            "manager_desk",
            "assistant_page",
            "students",
            "schedule",
            "finance",
            "teachers",
            "rooms",
            "attendance_page",
            "billing",
            "practice",
            "equipment_page",
            "reports_page",
            "data_hub",
            "license",
            "brand",
            "settings",
            "accounts",
        )
        for key in navigation_order:
            if key in {"dashboard", "students", "data_hub"}:
                nav.addWidget(label(self.tr("nav_" + key), "eyebrow"))
            w = button(self.tr(key), lambda checked=False, k=key: self.navigate(k))
            w.setCheckable(True)
            w.setObjectName("navItem")
            w.setIcon(navigation_icon(key, self.theme.accent))
            from PySide6.QtCore import QSize

            w.setIconSize(QSize(self.theme.icon_size, self.theme.icon_size))
            if not self.theme.simple_navigation or key in core:
                nav.addWidget(w)
            else:
                w.setParent(sidebar)
                w.hide()
            self.buttons[key] = w
        if self.theme.simple_navigation:
            from PySide6.QtWidgets import QMenu

            self.more_button = button(self.tr("more_pages"), lambda: None)
            more = QMenu(self.more_button)
            for key in PAGES:
                if key not in core:
                    more.addAction(self.tr(key), lambda k=key: self.navigate(k))
            self.more_button.setMenu(more)
            nav.addWidget(self.more_button)
        if self.repo.db.security_enabled and self.repo.db.user:
            nav.addWidget(
                label(
                    self.repo.db.user["username"]
                    + " · "
                    + self.tr("role_" + self.repo.db.user["role"]),
                    "",
                    True,
                )
            )
            nav.addWidget(button(self.tr("lock_app"), self.lock_workspace))
        nav.addWidget(button(self.tr("trash_title"), self.open_trash))
        nav.addStretch()
        nav.addWidget(label(self.tr("look_shortcuts"), "eyebrow"))
        swatches = QHBoxLayout()
        for name in ("Quantum Tide", "Obsidian Gold", "Porcelain Mint", "Linen Rose"):
            swatch = button("", lambda checked=False, n=name: self.apply_look(n))
            swatch.setEnabled(
                not self.repo.db.security_enabled
                or bool(
                    self.repo.db.user
                    and self.repo.db.user["role"] == "owner"
                    and self.repo.db.write_enabled
                )
            )
            swatch.setFixedSize(30, 30)
            swatch.setToolTip(name)
            swatch.setStyleSheet(
                f"background:{PRESETS[name].primary};border:1px solid #9db6ce;"
                "border-radius:15px;padding:0;"
            )
            swatches.addWidget(swatch)
        nav.addLayout(swatches)
        lang = QComboBox()
        self.language_selector = lang
        lang.addItem("English", "en")
        lang.addItem("Français", "fr")
        lang.setCurrentIndex(lang.findData(self.tr.language))
        lang.setEnabled(
            not self.repo.db.security_enabled
            or bool(self.repo.db.user and self.repo.db.user["role"] == "owner")
        )
        lang.currentIndexChanged.connect(lambda: self.change_language(lang.currentData()))
        nav.addWidget(lang)
        nav.addWidget(
            label(
                self.tr("demo_data") if self.demo else self.tr("offline"),
                "eyebrow" if self.demo else "",
                True,
            )
        )
        sidebar_scroll = scroll(sidebar)
        sidebar.setObjectName("pulseNav")
        sidebar.setAutoFillBackground(False)
        sidebar_scroll.viewport().setAutoFillBackground(False)
        sidebar_scroll.setFixedWidth(self.theme.sidebar_width + 14)
        row.addWidget(sidebar_scroll)
        body = QVBoxLayout()
        top = QHBoxLayout()
        self.heading = label("", "title")
        top.addWidget(self.heading)
        top.addStretch()
        top.addWidget(button(self.tr("search"), self.search))
        top.addWidget(
            button(self.tr("assistant_page") + " · Ctrl+J", lambda: self.navigate("assistant_page"))
        )
        top.addWidget(button("+  " + self.tr("add"), self.quick_add, True))
        body.addLayout(top)
        self.stack = QStackedWidget()
        self.page_indexes = {}
        self.operation_pages = {}
        for key in PAGES:
            content = QWidget()
            layout = QVBoxLayout(content)
            if key == "conductor":
                from academy_os.conductor_ui import ConductorPage

                widget = ConductorPage(
                    self.repo,
                    self.academy,
                    self.theme,
                    self.tr,
                    self.refresh_operations,
                    self.quick,
                    self.navigate,
                    self.demo,
                )
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "manager_desk":
                from academy_os.manager_ui import ManagerDesk

                widget = ManagerDesk(self.repo, self.academy, self.tr, self.refresh_operations)
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "dashboard":
                widget = PulseDashboard(
                    self.ops,
                    self.academy,
                    self.theme,
                    self.tr,
                    self.refresh_operations,
                    self.quick,
                    self.navigate,
                    self.demo,
                )
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key in ("students", "teachers", "rooms"):
                widget = DirectoryPage(
                    self.ops, key, self.academy, self.theme, self.tr, self.refresh_operations
                )
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key in ("schedule", "attendance_page"):
                widget = SchedulePage(
                    self.ops,
                    self.academy,
                    self.tr,
                    self.refresh_operations,
                    key == "attendance_page",
                )
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "finance":
                widget = FinancePage(self.ops, self.academy, self.tr, self.refresh_operations)
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "brand":
                self.editor = BrandEditor(self.theme, self.academy, self.tr, self.repo)
                self.editor.changed.connect(self.preview_brand)
                layout.addWidget(self.editor)
                layout.addWidget(button(self.tr("save"), self.save_brand, True))
            elif key == "billing":
                widget = BillingPage(self.repo, self.academy, self.tr, self.refresh_operations)
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key in ("practice", "equipment_page", "reports_page"):
                if key == "practice":
                    widget = PracticePage(
                        self.repo, self.academy, self.theme, self.tr, self.refresh_operations
                    )
                elif key == "equipment_page":
                    widget = EquipmentPage(
                        self.repo, self.academy, self.tr, self.refresh_operations
                    )
                else:
                    widget = ReportsPage(self.repo, self.academy, self.theme, self.tr)
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "license":
                widget = LicensePage(
                    self.repo, self.academy, self.tr, lambda: self.build("license")
                )
                self.operation_pages[key] = widget
                layout.addWidget(scroll(widget))
            elif key == "assistant_page":
                widget = AssistantPage(
                    self.repo,
                    self.academy,
                    self.theme,
                    self.tr,
                    PAGES,
                    self.refresh_operations,
                    self.navigate,
                )
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "data_hub":
                widget = DataHub(
                    self.repo, self.academy, self.tr, self.refresh_operations, self.restored
                )
                self.operation_pages[key] = widget
                layout.addWidget(scroll(widget))
            elif key == "accounts":
                widget = AccountsPage(self.repo, self.tr)
                self.operation_pages[key] = widget
                layout.addWidget(widget)
            elif key == "settings":
                forms = QWidget()
                settings_layout = QVBoxLayout(forms)
                self.identity_form = AcademyForm(self.academy, self.tr)
                self.operations_form = AcademyForm(self.academy, self.tr, True)
                self.identity_form.fields["country"].currentIndexChanged.connect(
                    self.settings_country_changed
                )
                settings_tabs = QTabWidget()
                settings_tabs.addTab(scroll(self.identity_form), self.tr("settings_identity"))
                settings_tabs.addTab(scroll(self.operations_form), self.tr("settings_hours"))
                settings_layout.addWidget(settings_tabs)
                layout.addWidget(scroll(forms))
                layout.addWidget(button(self.tr("save"), self.save_academy, True))
            else:
                layout.addWidget(label(self.tr(key), "title"))
                layout.addWidget(label(self.tr("later"), "", True))
                layout.addStretch()
            self.page_indexes[key] = self.stack.addWidget(content)
        body.addWidget(self.stack)
        row.addLayout(body, 1)
        self.navigate(page)
        self.apply_shadows()
        self.apply_permissions()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.Wheel):
            if hasattr(self, "activity"):
                self.activity.restart()
        return super().eventFilter(watched, event)

    def check_idle(self):
        if self.repo.db.security_enabled and self.repo.db.user and self.activity.elapsed() > 900000:
            self.lock_workspace(automatic=True)

    def lock_workspace(self, automatic=False):
        if not self.repo.db.security_enabled or not self.repo.db.user:
            return
        if not automatic and self.dirty() and not self.confirm_discard():
            self.activity.restart()
            return
        from academy_os import bundled_ai

        page = self.operation_pages.get("assistant_page")
        if page:
            page.ignore_result = True
            page.engine.pending.clear()
            page.discard()
        bundled_ai.runtime.cancel()
        self.dismiss_class_prompt()
        Accounts(self.repo.db).logout()
        self.centralWidget().hide()
        if LoginDialog(self.repo, self.tr, parent=self).exec() != QDialog.Accepted:
            self.close()
            return
        self.build("dashboard")
        self.activity.restart()

    def restored(self, page="data_hub"):
        if not self.demo or self.repo.db.security_enabled:
            self.centralWidget().hide()
            create = Accounts(self.repo.db).count() == 0
            if (
                LoginDialog(self.repo, self.tr, create=create, parent=self).exec()
                != QDialog.Accepted
            ):
                self.close()
                return
        self.build(page)

    def apply_permissions(self):
        if not self.repo.db.security_enabled:
            return
        from academy_os.licensing import LicenseManager
        from academy_os.operations_ui import today

        state = LicenseManager(self.repo).status(today(self.academy))["state"]
        self.repo.db.write_enabled = state in {"development", "licensed", "trial"}
        self.repo.db.install_authorizer()
        role = self.repo.db.user["role"] if self.repo.db.user else "viewer"
        owner_pages = {"brand", "settings", "accounts"}
        for key in owner_pages:
            self.stack.widget(self.page_indexes[key]).setEnabled(role == "owner")
        if role != "owner":
            for key in owner_pages:
                self.buttons[key].setEnabled(False)
        data_page = self.operation_pages.get("data_hub")
        if data_page:
            owner_actions = {
                self.tr(k)
                for k in (
                    "create_backup",
                    "inspect_restore",
                    "backup_folder_choose",
                    "factory_reset",
                )
            }
            for widget in data_page.findChildren(QPushButton):
                if widget.text() in owner_actions:
                    widget.setEnabled(role == "owner")
                elif widget.text() == self.tr("import_students"):
                    widget.setEnabled(role != "viewer" and self.repo.db.write_enabled)
            data_page.daily.setEnabled(role == "owner" and self.repo.db.write_enabled)
            data_page.interval.setEnabled(role == "owner" and self.repo.db.write_enabled)
        if role == "viewer" or not self.repo.db.write_enabled:
            safe_buttons = {self.tr(k) for k in ("schedule", "reports_page", "practice")}
            for key, page in self.operation_pages.items():
                if key == "conductor":
                    page.enable_actions()
                    continue
                if key in {"reports_page", "data_hub", "assistant_page", "license"}:
                    continue
                for widget in page.findChildren(QPushButton):
                    if widget.text() not in safe_buttons:
                        widget.setEnabled(False)
            self.stack.widget(self.page_indexes["brand"]).setEnabled(False)
            self.stack.widget(self.page_indexes["settings"]).setEnabled(False)

    def navigate(self, key):
        key, _, detail = key.partition(":")
        page_widget = self.operation_pages.get(key)
        if getattr(page_widget, "needs_refresh", False):
            page_widget.needs_refresh = False
            page_widget.refresh()
        if detail and key == "finance":
            self.operation_pages["finance"].set_view(detail)
        self.stack.setCurrentIndex(self.page_indexes[key])
        self.heading.setText(self.tr("conduct_today") if key == "conductor" else self.tr(key))
        for page, w in self.buttons.items():
            w.setChecked(page == key)

    def apply_look(self, name):
        if self.dirty() and not self.confirm_discard():
            return
        theme = copy.deepcopy(PRESETS[name])
        for key in ("logo", "banner", "background_image"):
            setattr(theme, key, getattr(self.theme, key))
        self.persist(self.academy, theme, self.tr.language, "dashboard")

    def preview_brand(self, theme):
        self.setStyleSheet(stylesheet(theme))
        self.centralWidget().set_theme(theme)
        from academy_os.visuals import Chart

        for chart in self.centralWidget().findChildren(Chart):
            chart.text_color, chart.color = theme.font_color, theme.chart_color
            chart.update()
        self.setWindowIcon(
            QIcon(theme.logo) if theme.logo else navigation_icon("practice", theme.accent)
        )

    def search(self):
        GlobalSearch(
            self.ops, self.tr, PAGES, self.navigate, self.open_record, self.quick, self
        ).exec()

    def refresh_operations(self):
        for page in self.operation_pages.values():
            if page is self.stack.currentWidget() or self.stack.currentWidget().isAncestorOf(page):
                page.refresh()
                page.needs_refresh = False
            else:
                page.needs_refresh = True
        self.apply_shadows()
        self.apply_permissions()

    def open_atlas(self, student_id):
        self.navigate("practice")
        page = self.operation_pages["practice"]
        index = page.student.findData(student_id)
        if index >= 0:
            page.student.setCurrentIndex(index)

    def apply_shadows(self):
        from academy_os.operations_ui import StudentProfile

        for profile in self.centralWidget().findChildren(StudentProfile):
            if not getattr(profile, "atlas_connected", False):
                profile.atlas_requested.connect(self.open_atlas)
                profile.atlas_connected = True

        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QGraphicsDropShadowEffect

        for frame in self.stack.currentWidget().findChildren(QFrame):
            if frame.objectName() in ("card", "heroGlass"):
                if not self.theme.shadow:
                    frame.setGraphicsEffect(None)
                    continue
                effect = QGraphicsDropShadowEffect(frame)
                effect.setBlurRadius(self.theme.shadow)
                effect.setOffset(0, 2 if self.theme.mode == "light" else 4)
                effect.setColor(
                    QColor(25, 45, 65, 40) if self.theme.mode == "light" else QColor(0, 0, 0, 135)
                )
                frame.setGraphicsEffect(effect)

    def open_record(self, kind, record_id):
        self.navigate(kind)
        page = self.operation_pages[kind]
        if kind == "students":
            page.open_student(record_id)
        else:
            page.filter.clear()
            page.archived.setChecked(True)
            page.refresh()
            for i, record in enumerate(page.rows):
                if record["id"] == record_id:
                    page.table.selectRow(i)
                    break

    def quick(self, command):
        if command in PAGES:
            self.navigate(command)
            return
        if command in ("repeat_lessons", "find_slots"):
            self.navigate("assistant_page")
            self.operation_pages["assistant_page"].choose(tool=command)
            return
        if self.repo.db.security_enabled and (
            not self.repo.db.user
            or self.repo.db.user["role"] == "viewer"
            or not self.repo.db.write_enabled
        ):
            QMessageBox.information(self, self.tr("error"), self.tr("read_only"))
            return
        if command in ("add_student", "add_teacher", "add_room"):
            dialog = EntityDialog(
                self.ops, command.removeprefix("add_") + "s", self.tr, parent=self
            )
        elif command == "add_lesson":
            dialog = LessonDialog(self.ops, self.academy, self.tr, parent=self)
        else:
            dialog = TransactionDialog(
                self.ops,
                self.academy,
                self.tr,
                "charge" if command == "add_charge" else "payment",
                parent=self,
            )
        if dialog.exec() == QDialog.Accepted:
            self.refresh_operations()

    def quick_add(self):
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        for key in (
            "add_student",
            "add_teacher",
            "add_room",
            "add_lesson",
            "add_payment",
            "add_charge",
            "attendance_page",
            "repeat_lessons",
            "find_slots",
            "data_hub",
        ):
            menu.addAction(self.tr(key), lambda command=key: self.quick(command))
        menu.exec(self.cursor().pos())

    def persist(self, academy, theme, language, page):
        try:
            self.repo.save(academy, theme, language)
        except ValueError as exc:
            QMessageBox.warning(self, self.tr("error"), self.tr(str(exc)))
            return
        except Exception:
            logging.exception("Settings persistence failed")
            QMessageBox.warning(self, self.tr("error"), self.tr("error"))
            return
        self.build(page)
        self.statusBar().showMessage(self.tr("saved"), 4000)

    def save_brand(self):
        if self.academy_draft() != self.academy and not self.confirm_discard():
            return
        self.persist(self.academy, self.editor.theme, self.tr.language, "brand")

    def save_academy(self):
        if self.editor.theme != self.theme and not self.confirm_discard():
            return
        academy = copy.deepcopy(self.academy)
        self.identity_form.apply(academy)
        self.operations_form.apply(academy)
        self.persist(academy, self.theme, self.tr.language, "settings")

    def change_language(self, language):
        if self.dirty() and not self.confirm_discard():
            self.language_selector.blockSignals(True)
            self.language_selector.setCurrentIndex(
                self.language_selector.findData(self.tr.language)
            )
            self.language_selector.blockSignals(False)
            return
        self.persist(self.academy, self.theme, language, "dashboard")

    def settings_country_changed(self):
        currency, zone = country_defaults(self.identity_form.fields["country"].currentData())
        for key, value in (("currency", currency), ("timezone", zone)):
            field = self.operations_form.fields[key]
            field.setCurrentIndex(field.findData(value))

    def academy_draft(self):
        academy = copy.deepcopy(self.academy)
        self.identity_form.apply(academy)
        self.operations_form.apply(academy)
        return academy

    def dirty(self):
        return self.editor.theme != self.theme or self.academy_draft() != self.academy

    def confirm_discard(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(self.tr("settings"))
        dialog.setText(self.tr("unsaved"))
        discard = dialog.addButton(self.tr("discard"), QMessageBox.DestructiveRole)
        cancel = dialog.addButton(self.tr("cancel"), QMessageBox.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        return dialog.clickedButton() == discard

    def closeEvent(self, event):
        if self.repo.db.security_enabled and not self.repo.db.user:
            event.accept()
        elif self.dirty() and not self.confirm_discard():
            event.ignore()
        else:
            event.accept()
        if event.isAccepted():
            self.closing = True
            self.dismiss_class_prompt()
            for timer in self.findChildren(QTimer):
                timer.stop()
            from PySide6.QtWidgets import QApplication

            QApplication.instance().removeEventFilter(self)
