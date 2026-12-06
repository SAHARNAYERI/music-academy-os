"""Opt-in isolated installation checks; never open or modify the live academy database."""

import json
import uuid
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication, QDialog

from academy_os.accounts import Accounts
from academy_os.accounts_ui import LoginDialog
from academy_os.business import Operations
from academy_os.locale import Translator
from academy_os.onboarding import SetupWizard
from academy_os.storage import Database, Repository
from academy_os.transfer import SmartImport, guess_columns, read_rows
from academy_os.ui import MainWindow


def check_entry(directory):
    directory = Path(directory)
    workspace = directory / "diagnostics" / str(uuid.uuid4())
    workspace.mkdir(parents=True)
    db = Database(workspace / "academy.sqlite3")
    repo = Repository(db)
    wizard = SetupWizard(repo)
    wizard.forms[0].fields["name"].setText("Installation Test Academy")
    wizard.forms[0].fields["manager"].setText("Test Owner")
    wizard.forms[0].fields["email"].setText("owner@example.com")
    wizard.pin.setText("654321")
    wizard.confirm_pin.setText("654321")

    def recovery_continue():
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, QDialog) and widget is not wizard and widget.isVisible():
                widget.accept()

    QTimer.singleShot(100, recovery_continue)
    wizard.accept()
    assert wizard.result() == QDialog.Accepted and db.user
    accounts = Accounts(db)
    accounts.logout()
    login = LoginDialog(repo, Translator())
    login.show()
    login.password.setText("000000")
    login.submit()
    assert login.error.text() and login.result() != QDialog.Accepted
    login.password.setText("654321")
    login.submit()
    assert login.result() == QDialog.Accepted and db.user["role"] == "owner"
    image = QPixmap(200, 150)
    image.fill(QColor("#a52075"))
    asset = workspace / "custom.png"
    image.save(str(asset))
    theme = repo.theme()
    theme.background_image = str(asset)
    theme.logo = str(asset)
    repo.save(repo.academy(), theme, "en")
    imported = workspace / "students.csv"
    imported.write_text(
        "first name,last name,amount,date,sessions\nEmma,Lee,125,2026-10-06,4\n", encoding="utf-8"
    )
    headers, rows = read_rows(imported)
    importer = SmartImport(repo)
    token, _ = importer.preview(headers, rows, guess_columns(headers))
    importer.apply(token)
    from academy_os.data_tools import Backups
    from academy_os.maintenance import record_backup

    db.write_enabled = False
    db.install_authorizer()
    expired_backup = workspace / "expired-backup.zip"
    Backups(repo).create(expired_backup)
    record_backup(repo, expired_backup, "manual")
    assert not db.write_enabled and repo.setting("backup_history")
    db.write_enabled = True
    db.install_authorizer()
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Prénom", "Nom de famille", "Montant", "Date", "Séances"])
    book.active.append(["XLSX", "Test", 50, "2026-10-06", 2])
    workbook_path = workspace / "students.xlsx"
    book.save(workbook_path)
    headers, rows = read_rows(workbook_path)
    token, _ = importer.preview(headers, rows, guess_columns(headers))
    importer.apply(token)
    window = MainWindow(repo)
    window.resize(1366, 768)
    window.show()
    QApplication.processEvents()
    assert window.windowTitle() == "Installation Test Academy"
    assert window.theme.logo and window.theme.background_image
    window.grab().save(str(workspace / "dashboard.png"))
    for key in ("settings", "license", "brand", "data_hub", "students", "assistant_page"):
        window.navigate(key)
        QApplication.processEvents()
        window.grab().save(str(workspace / (key + ".png")))
    assert Operations(db).entities("students")[0]["purchased_sessions"] == 4
    assert {row["amount"] for row in Operations(db).ledger()} == {12500, 5000}
    copilot = window.operation_pages["assistant_page"]
    copilot.prompt.setPlainText("Add students: Chat One; Chat Two; Chat Three")
    copilot.request()
    assert copilot.current.writing
    assert not Operations(db).entities("students", "Chat One")
    copilot.apply()
    assert (
        len([row for row in Operations(db).entities("students") if row["name"].startswith("Chat ")])
        == 3
    )
    copilot.prompt.setPlainText("How much has Emma Lee paid?")
    copilot.request()
    assert copilot.current.results[0]["result"]["finance"][0]["paid_minor"] == 12500
    assert not copilot.current.writing
    membership = window.operation_pages["license"]
    membership.select_period(12)
    assert membership.total.text() == "$420"
    window.close()
    login.close()
    wizard.close()
    db.close()
    report = dict(
        ok=True,
        wizard=True,
        pin_login=True,
        invalid_pin_feedback=True,
        imports=True,
        xlsx=True,
        readonly_backup=True,
        branding=True,
        core_pages=True,
        chat_group_registration=True,
        grounded_student_facts=True,
        membership_quote=True,
        workspace=str(workspace),
    )
    (directory / "install-entry-check.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return 0
