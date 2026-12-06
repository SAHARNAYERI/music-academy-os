import pytest
from PySide6.QtWidgets import QDialog

from academy_os.accounts import Accounts, password_record
from academy_os.accounts_ui import LoginDialog
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.onboarding import SetupWizard
from academy_os.storage import Database, Repository


@pytest.fixture
def repository(tmp_path):
    db = Database(tmp_path / "entry.db")
    repo = Repository(db)
    repo.save(Academy(name="Entry Test"), Theme(), "en")
    yield repo
    db.close()


def test_short_pin_and_old_password_compatibility(repository):
    accounts = Accounts(repository.db)
    accounts.create("owner", "4321", "owner")
    accounts.login("owner", "4321")
    accounts.change_my_password("4321", "long-private-password")
    with pytest.raises(ValueError, match="login_invalid"):
        accounts.login("owner", "4321")
    accounts.login("owner", "long-private-password")
    accounts.change_my_password("long-private-password", "654321")
    accounts.login("owner", "654321")
    assert repository.setting("last_username") == "owner"
    for invalid in ("123", "123456789", "abcd", "۱۲۳۴"):
        with pytest.raises(ValueError, match="password_short"):
            password_record(invalid)


def test_login_accepts_pin_and_remembers_profile(app, repository):
    accounts = Accounts(repository.db)
    accounts.create("owner", "123456", "owner")
    accounts.login("owner", "123456")
    accounts.create("manager", "345678", "manager")
    accounts.login("manager", "345678")
    accounts.logout()
    dialog = LoginDialog(repository, Translator("en"))
    assert dialog.username.text() == "manager"
    assert dialog.account_box.isHidden()
    dialog.password.setText("000000")
    dialog.submit()
    assert dialog.result() != QDialog.Accepted and dialog.error.text()
    dialog.password.setText("345678")
    dialog.submit()
    assert dialog.result() == QDialog.Accepted
    assert repository.db.user["role"] == "manager"


def test_five_small_steps_preserve_inputs_and_make_owner(app, tmp_path, monkeypatch):
    monkeypatch.setattr("academy_os.onboarding.show_recovery", lambda *args: None)
    db = Database(tmp_path / "first.db")
    repo = Repository(db)
    wizard = SetupWizard(repo)
    assert wizard.stack.count() == 5 and wizard.stack.currentIndex() == 0
    wizard.advance()
    assert wizard.stack.currentIndex() == 0 and wizard.error.text()
    wizard.forms[0].fields["name"].setText("New Academy")
    wizard.forms[0].fields["manager"].setText("Owner Name")
    wizard.forms[0].fields["email"].setText("owner@example.com")
    for expected in range(1, 5):
        wizard.advance()
        assert wizard.stack.currentIndex() == expected
    wizard.previous()
    wizard.advance()
    assert wizard.forms[0].fields["name"].text() == "New Academy"
    wizard.pin.setText("246810")
    wizard.confirm_pin.setText("246811")
    wizard.accept()
    assert repo.academy() is None and Accounts(db).count() == 0
    wizard.confirm_pin.setText("246810")
    wizard.accept()
    assert wizard.result() == QDialog.Accepted
    assert repo.theme().name == "Emerald Gold"
    assert db.user["username"] == "Owner Name"
    assert repo.academy().email == "owner@example.com"
    Accounts(db).logout()
    Accounts(db).login("Owner Name", "246810")
    db.close()


def test_entry_language_changes_country_labels_without_resetting_defaults(app, repository):
    wizard = SetupWizard(repository)
    currency = wizard.forms[1].fields["currency"]
    currency.setCurrentIndex(currency.findData("USD"))
    wizard.language_picker.setCurrentIndex(wizard.language_picker.findData("fr"))
    assert wizard.tr.language == "fr"
    assert wizard.title.text() == "Un espace à votre image"
    assert wizard.brand.theme_label.text() == "Style de l’école"
    assert currency.currentData() == "USD"
    wizard.close()
