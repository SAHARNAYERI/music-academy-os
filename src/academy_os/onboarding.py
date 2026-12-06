"""Five small first-run steps; full personalization stays in Brand Studio."""

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from academy_os.accounts import Accounts, password_record
from academy_os.accounts_ui import show_recovery
from academy_os.locale import Translator, countries, country_defaults, weekdays
from academy_os.models import Academy
from academy_os.welcome import EMERALD_GOLD, EntryDialog


class QuickBrand(QWidget):
    def __init__(self, academy, tr, initial):
        super().__init__()
        from academy_os.ui import PRESETS, AssetPicker

        self.academy, self.tr = academy, tr
        self.theme = copy.deepcopy(initial)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setMinimumHeight(90)
        layout.addWidget(self.preview)
        self.logo = AssetPicker(self.theme.logo, tr)
        self.logo.changed.connect(self.set_logo)
        form = QFormLayout()
        form.addRow(tr("logo"), self.logo)
        self.logo_label = form.labelForField(self.logo)
        self.presets = QComboBox()
        self.presets.addItems(["Emerald Gold", "Harmony Glass", "Ivory Atelier", "Velvet Copper"])
        self.presets.setCurrentText(self.theme.name)
        self.presets.currentTextChanged.connect(self.preset)
        form.addRow(tr("entry_theme"), self.presets)
        self.theme_label = form.labelForField(self.presets)
        self.palette = PRESETS
        self.color_buttons = []
        colors = QHBoxLayout()
        for key in ("primary", "accent"):
            button = QPushButton(tr(key))
            button.clicked.connect(lambda checked=False, k=key: self.color(k))
            self.color_buttons.append((button, key))
            colors.addWidget(button)
        layout.addLayout(form)
        layout.addLayout(colors)
        self.refresh()

    def retranslate(self, tr):
        self.tr = tr
        self.logo_label.setText(tr("logo"))
        self.theme_label.setText(tr("entry_theme"))
        for widget, key in self.color_buttons:
            widget.setText(tr(key))
        self.logo.tr = tr
        for widget, key in zip(
            self.logo.findChildren(QPushButton), ("choose", "clear"), strict=True
        ):
            widget.setText(tr(key))

    def color(self, key):
        from PySide6.QtGui import QColor

        result = QColorDialog.getColor(QColor(getattr(self.theme, key)), self)
        if result.isValid():
            setattr(self.theme, key, result.name())
            self.refresh()

    def preset(self, name):
        logo = self.theme.logo
        self.theme = copy.deepcopy(self.palette[name])
        self.theme.logo = logo
        self.refresh()

    def set_logo(self):
        self.theme.logo = self.logo.edit.text()
        self.refresh()

    def refresh(self):
        name = self.academy.name or "Music Academy OS"
        self.preview.setText(name)
        self.preview.setStyleSheet(
            f"background:{self.theme.surface_color};color:{self.theme.font_color};"
            f"border:1px solid {self.theme.primary};border-radius:18px;padding:18px;"
            "font-size:22px;font-weight:600;"
        )


class SetupWizard(EntryDialog):
    steps = ("entry_identity", "entry_brand", "entry_location", "entry_schedule", "set_entry_pin")
    hints = (
        "entry_identity_hint",
        "entry_brand_hint",
        "entry_location_hint",
        "entry_schedule_hint",
        "entry_create_hint",
    )

    def __init__(self, repo, parent=None):
        from academy_os.ui import AcademyForm

        self.repo = repo
        self.tr = Translator(repo.language())
        self.academy = repo.academy() or Academy()
        super().__init__(self.tr(self.steps[0]), self.tr(self.hints[0]), parent, wide=True)
        self.setWindowTitle(self.tr("setup"))
        self.localized = []
        header = QHBoxLayout()
        self.progress = QLabel()
        header.addWidget(self.progress, 1)
        self.language_picker = QComboBox()
        self.language_picker.addItem("English", "en")
        self.language_picker.addItem("Français", "fr")
        self.language_picker.setCurrentIndex(self.language_picker.findData(self.tr.language))
        self.language_picker.currentIndexChanged.connect(self.language_changed)
        header.addWidget(self.language_picker)
        self.body.addLayout(header)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack)
        self.forms = [AcademyForm(self.academy, self.tr), AcademyForm(self.academy, self.tr, True)]
        for form in self.forms:
            form.setParent(self)
            form.hide()
        self.form_labels = []
        identity = self.form_page()
        for key in ("manager", "name", "email"):
            self.add_field(
                identity, self.forms[0].fields[key], "your_name" if key == "manager" else key
            )
        self.stack.addWidget(identity.parentWidget())
        self.brand = QuickBrand(
            self.academy, self.tr, repo.theme() if repo.academy() else EMERALD_GOLD
        )
        self.stack.addWidget(self.brand)
        location = self.form_page()
        self.add_field(location, self.forms[0].fields["country"], "country")
        for key in ("currency", "timezone"):
            self.add_field(location, self.forms[1].fields[key], key)
        self.stack.addWidget(location.parentWidget())
        self.forms[0].fields["country"].currentIndexChanged.connect(self.country_changed)
        schedule = self.form_page()
        for key in ("opens", "closes"):
            self.add_field(schedule, self.forms[1].fields[key], key)
        days = QWidget()
        days_layout = QHBoxLayout(days)
        days_layout.setContentsMargins(0, 0, 0, 0)
        for check in self.forms[1].days:
            days_layout.addWidget(check)
        self.add_field(schedule, days, "days")
        extras = QWidget()
        extras_layout = QFormLayout(extras)
        extras_layout.setContentsMargins(0, 0, 0, 0)
        for key in ("address", "phone", "website", "tagline"):
            self.add_field(extras_layout, self.forms[0].fields[key], key)
        self.add_field(extras_layout, self.forms[1].fields["backup_folder"], "backup_folder")
        extra_toggle = QCheckBox(self.tr("entry_more_optional"))
        self.localized.append((extra_toggle, "entry_more_optional"))
        schedule.addRow(extra_toggle)
        schedule.addRow(extras)
        extras.hide()
        extra_toggle.toggled.connect(extras.setVisible)
        self.stack.addWidget(schedule.parentWidget())
        security = self.form_page()
        self.pin = QLineEdit()
        self.pin.setEchoMode(QLineEdit.Password)
        self.pin.setMaxLength(256)
        self.confirm_pin = QLineEdit()
        self.confirm_pin.setEchoMode(QLineEdit.Password)
        self.confirm_pin.setMaxLength(256)
        self.add_field(security, self.pin, "entry_secret")
        self.add_field(security, self.confirm_pin, "confirm_pin")
        self.stack.addWidget(security.parentWidget())
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setObjectName("entryError")
        self.error.hide()
        self.body.addWidget(self.error)
        navigation = QHBoxLayout()
        self.back = QPushButton()
        self.back.clicked.connect(self.previous)
        self.next = QPushButton()
        self.next.setObjectName("entryPrimary")
        self.next.clicked.connect(self.advance)
        navigation.addWidget(self.back)
        navigation.addWidget(self.next, 1)
        self.body.addLayout(navigation)
        self.pin.returnPressed.connect(self.advance)
        self.confirm_pin.returnPressed.connect(self.advance)
        self.update_step()

    def form_page(self):
        page = QWidget(self.stack)
        form = QFormLayout(page)
        form.setContentsMargins(0, 6, 0, 6)
        form.setVerticalSpacing(15)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        return form

    def add_field(self, form, widget, key):
        title = QLabel(self.tr(key))
        self.form_labels.append((title, key))
        form.addRow(title, widget)

    def country_changed(self):
        currency, zone = country_defaults(self.forms[0].fields["country"].currentData())
        for key, value in (("currency", currency), ("timezone", zone)):
            widget = self.forms[1].fields[key]
            widget.setCurrentIndex(widget.findData(value))

    def language_changed(self):
        self.tr = Translator(self.language_picker.currentData())
        for widget, key in self.form_labels + self.localized:
            widget.setText(self.tr(key))
        for i, check in enumerate(self.forms[1].days):
            name = weekdays(self.tr.language)[i]
            check.setText(name[:3])
            check.setToolTip(name)
        self.brand.retranslate(self.tr)
        picker = self.forms[0].fields["country"]
        chosen = picker.currentData()
        picker.blockSignals(True)
        picker.clear()
        for title, code in countries(self.tr.language):
            picker.addItem(title, code)
        picker.setCurrentIndex(picker.findData(chosen))
        picker.blockSignals(False)
        self.update_step()

    def update_step(self):
        index = self.stack.currentIndex()
        self.title.setText(self.tr(self.steps[index]))
        self.hint.setText(self.tr(self.hints[index]))
        self.eyebrow.setText(self.tr("private_offline"))
        self.progress.setText(self.tr("entry_step") + f" {index + 1} / 5")
        self.back.setText(self.tr("back"))
        self.back.setVisible(index > 0)
        self.next.setText(self.tr("open_workspace" if index == 4 else "next"))
        self.pin.setPlaceholderText(self.tr("pin_placeholder"))
        self.set_logo(self.brand.theme.logo)
        self.show_error("")

    def validateCurrentPage(self):
        for form in self.forms:
            form.apply(self.academy)
        try:
            self.academy.validate()
        except ValueError as exc:
            self.show_error(self.tr(str(exc)))
            return False
        self.brand.refresh()
        return True

    def advance(self):
        if not self.validateCurrentPage():
            return
        if self.stack.currentIndex() == 4:
            self.accept()
        else:
            self.stack.setCurrentIndex(self.stack.currentIndex() + 1)
            self.update_step()

    def previous(self):
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self.update_step()

    def accept(self):
        import logging

        if not self.validateCurrentPage():
            return
        try:
            if self.pin.text() != self.confirm_pin.text():
                raise ValueError("password_mismatch")
            password_record(self.pin.text())
            self.repo.save(self.academy, self.brand.theme, self.tr.language)
            accounts = Accounts(self.repo.db)
            if not accounts.count():
                username = self.academy.manager or self.academy.email or "owner"
                code = accounts.create(username[:80], self.pin.text(), "owner")
                accounts.login(username[:80], self.pin.text())
                show_recovery(self, self.tr, code)
            self.pin.clear()
            self.confirm_pin.clear()
            super().accept()
        except ValueError as exc:
            self.show_error(self.tr(str(exc)))
        except Exception:
            logging.exception("First-run setup failed")
            self.show_error(self.tr("entry_failed"))
