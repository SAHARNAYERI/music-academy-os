"""Branded sign-in, one-use owner recovery and account administration."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from academy_os.accounts import ROLES, Accounts
from academy_os.operations_ui import action, fill_table, safe, table, text
from academy_os.welcome import EntryDialog


def show_recovery(parent, tr, code):
    dialog = EntryDialog(tr("recovery_code"), tr("recovery_help"), parent)
    field = QLineEdit(code)
    field.setReadOnly(True)
    dialog.body.addWidget(field)
    dialog.body.addWidget(action(tr("copy_code"), lambda: QApplication.clipboard().setText(code)))
    done = action(tr("continue_workspace"), dialog.accept, True)
    done.setObjectName("entryPrimary")
    dialog.body.addWidget(done)
    dialog.exec()


def offer_short_pin(parent, accounts, current, tr):
    dialog = EntryDialog(tr("choose_quick_pin"), tr("quick_pin_hint"), parent)
    pin = QLineEdit()
    pin.setEchoMode(QLineEdit.Password)
    pin.setMaxLength(8)
    pin.setPlaceholderText(tr("quick_pin_digits"))
    confirm = QLineEdit()
    confirm.setEchoMode(QLineEdit.Password)
    confirm.setMaxLength(8)
    dialog.body.addWidget(text(tr("entry_secret")))
    dialog.body.addWidget(pin)
    dialog.body.addWidget(text(tr("confirm_pin")))
    dialog.body.addWidget(confirm)
    dialog.error = text("", "entryError", True)
    dialog.error.hide()
    dialog.body.addWidget(dialog.error)

    def apply():
        try:
            value = pin.text()
            if not (value.isascii() and value.isdecimal() and 4 <= len(value) <= 8):
                raise ValueError("quick_pin_invalid")
            if value != confirm.text():
                raise ValueError("password_mismatch")
            accounts.change_my_password(current, value)
            dialog.accept()
        except ValueError as exc:
            dialog.show_error(tr(str(exc)))

    save = action(tr("save_quick_pin"), apply, True)
    save.setObjectName("entryPrimary")
    dialog.body.addWidget(save)
    skip = action(tr("keep_current_secret"), dialog.reject)
    skip.setObjectName("entryLink")
    dialog.body.addWidget(skip)
    confirm.returnPressed.connect(apply)
    dialog.exec()


class LoginDialog(EntryDialog):
    def __init__(self, repo, tr, create=False, parent=None):
        academy = repo.academy()
        super().__init__(
            tr("set_entry_pin") if create else tr("welcome_back"),
            tr("entry_create_hint") if create else tr("entry_unlock_hint"),
            parent,
        )
        self.repo, self.tr, self.create = repo, tr, create
        self.accounts = Accounts(repo.db)
        self.setWindowTitle(academy.name if academy else "Music Academy OS")
        self.set_logo(repo.theme().logo)
        self.eyebrow.setText(tr("private_offline"))
        if academy:
            identity = text(academy.name, "", True)
            identity.setAlignment(Qt.AlignCenter)
            self.body.addWidget(identity)
        self.username = QLineEdit()
        self.username.setMaxLength(80)
        self.profiles = QComboBox()
        profiles = self.accounts.profiles()
        self.profiles.addItems(profiles)
        remembered = repo.setting("last_username", "")
        selected = remembered if remembered in profiles else (profiles[0] if profiles else "")
        self.username.setText(selected if not create else (academy.manager if academy else ""))
        if selected:
            self.profiles.setCurrentText(selected)
        self.profiles.currentTextChanged.connect(self.username.setText)
        self.account_box = QWidget()
        account_layout = QVBoxLayout(self.account_box)
        account_layout.setContentsMargins(0, 0, 0, 0)
        account_layout.addWidget(text(tr("your_name" if create else "username")))
        account_layout.addWidget(self.username if create or not profiles else self.profiles)
        self.body.addWidget(self.account_box)
        self.account_box.setVisible(create or not profiles)
        self.body.addWidget(text(tr("entry_secret")))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setMaxLength(256)
        self.password.setMinimumHeight(56)
        self.password.setPlaceholderText(tr("pin_placeholder" if create else "entry_placeholder"))
        self.body.addWidget(self.password)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.Password)
        self.confirm.setMaxLength(256)
        if create:
            self.body.addWidget(text(tr("confirm_pin")))
            self.body.addWidget(self.confirm)
        self.error = text("", "entryError", True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.unlock = action(tr("set_entry_pin" if create else "unlock_academy"), self.submit, True)
        self.unlock.setObjectName("entryPrimary")
        self.body.addWidget(self.unlock)
        footer = QHBoxLayout()
        if not create:
            if len(profiles) > 1:
                switch = action(tr("switch_account"), lambda: self.account_box.setVisible(True))
                switch.setObjectName("entryLink")
                footer.addWidget(switch)
            recovery = action(tr("recover_owner"), self.recover)
            recovery.setObjectName("entryLink")
            footer.addWidget(recovery)
        cancel = action(tr("cancel"), self.reject)
        cancel.setObjectName("entryLink")
        footer.addWidget(cancel)
        self.body.addLayout(footer)
        self.password.returnPressed.connect(self.submit)
        self.confirm.returnPressed.connect(self.submit)
        self.password.setFocus()

    def submit(self):
        import logging
        import sqlite3

        if self.result() == QDialog.Accepted:
            return
        self.show_error("")
        try:
            if self.create:
                if self.password.text() != self.confirm.text():
                    raise ValueError("password_mismatch")
                username = self.username.text().strip() or "owner"
                code = self.accounts.create(username, self.password.text(), "owner")
                self.accounts.login(username, self.password.text())
                show_recovery(self, self.tr, code)
            else:
                secret = self.password.text()
                self.accounts.login(self.username.text(), secret)
                short = secret.isascii() and secret.isdecimal() and 4 <= len(secret) <= 8
                if not short:
                    offer_short_pin(self, self.accounts, secret, self.tr)
            self.password.clear()
            self.confirm.clear()
            self.accept()
        except ValueError as exc:
            self.show_error(self.tr(str(exc)))
            self.password.selectAll()
            self.password.setFocus()
        except sqlite3.Error:
            logging.exception("Entry database failure")
            self.show_error(self.tr("entry_failed"))

    def recover(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("recover_owner"))
        form = QFormLayout(dialog)
        username = QLineEdit(self.username.text())
        code = QLineEdit()
        code.setEchoMode(QLineEdit.Password)
        password = QLineEdit()
        password.setEchoMode(QLineEdit.Password)
        confirm = QLineEdit()
        confirm.setEchoMode(QLineEdit.Password)
        for key, field in (
            ("username", username),
            ("recovery_code", code),
            ("password", password),
            ("confirm_password", confirm),
        ):
            form.addRow(self.tr(key), field)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form.addRow(buttons)

        def apply():
            if password.text() != confirm.text():
                QMessageBox.warning(dialog, self.tr("error"), self.tr("password_mismatch"))
                return
            result = []
            if safe(
                dialog,
                self.tr,
                lambda: result.append(
                    self.accounts.recover(username.text(), code.text(), password.text())
                ),
            ):
                dialog.accept()
                show_recovery(self, self.tr, result[0])

        buttons.accepted.connect(apply)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()


class AccountsPage(QWidget):
    def __init__(self, repo, tr):
        super().__init__()
        self.repo, self.tr = repo, tr
        self.accounts = Accounts(repo.db)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("accounts_help"), "", True))
        self.view = table([tr("username"), tr("role"), tr("active_status")])
        layout.addWidget(self.view)
        layout.addWidget(action(tr("change_my_pin"), self.change_my_pin, True))
        layout.addWidget(action(tr("new_account"), self.create_account, True))
        layout.addWidget(action(tr("toggle_account"), self.toggle))
        layout.addWidget(action(tr("reset_password"), self.reset))
        self.refresh()

    def refresh(self):
        if not self.repo.db.user or self.repo.db.user["role"] != "owner":
            self.rows = []
            fill_table(self.view, [])
            return
        self.rows = self.accounts.users()
        fill_table(
            self.view,
            [
                [
                    r["username"],
                    self.tr("role_" + r["role"]),
                    self.tr("active_status" if r["active"] else "archived_status"),
                ]
                for r in self.rows
            ],
        )

    def change_my_pin(self):
        if not self.repo.db.user:
            return
        old, ok = QInputDialog.getText(
            self, self.tr("change_my_pin"), self.tr("current_secret"), QLineEdit.Password
        )
        if not ok:
            return
        new, ok = QInputDialog.getText(
            self, self.tr("change_my_pin"), self.tr("pin_placeholder"), QLineEdit.Password
        )
        if not ok:
            return
        confirm, ok = QInputDialog.getText(
            self, self.tr("change_my_pin"), self.tr("confirm_pin"), QLineEdit.Password
        )
        if not ok:
            return

        def apply():
            if new != confirm:
                raise ValueError("password_mismatch")
            self.accounts.change_my_password(old, new)
            QMessageBox.information(self, self.tr("change_my_pin"), self.tr("saved"))

        safe(self, self.tr, apply)

    def selected(self):
        i = self.view.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def create_account(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("new_account"))
        form = QFormLayout(dialog)
        username = QLineEdit()
        password = QLineEdit()
        password.setEchoMode(QLineEdit.Password)
        role = QComboBox()
        for value in ROLES:
            role.addItem(self.tr("role_" + value), value)
        role.setCurrentIndex(1)
        for key, field in (("username", username), ("password", password), ("role", role)):
            form.addRow(self.tr(key), field)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form.addRow(buttons)

        def apply():
            result = []
            if safe(
                dialog,
                self.tr,
                lambda: result.append(
                    self.accounts.create(username.text(), password.text(), role.currentData())
                ),
            ):
                dialog.accept()
                self.refresh()
                if result[0]:
                    show_recovery(self, self.tr, result[0])

        buttons.accepted.connect(apply)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def toggle(self):
        row = self.selected()
        if row and safe(
            self, self.tr, lambda: self.accounts.set_active(row["username"], not row["active"])
        ):
            self.refresh()

    def reset(self):
        row = self.selected()
        if not row:
            return
        password, ok = QInputDialog.getText(
            self, self.tr("reset_password"), self.tr("password"), QLineEdit.Password
        )
        if ok:
            safe(self, self.tr, lambda: self.accounts.reset_password(row["username"], password))
