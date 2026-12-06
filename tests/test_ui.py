from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository
from academy_os.ui import BrandEditor, CommandPalette, MainWindow, SetupWizard


def test_shell_brand_save_language_and_search(app, tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Harmonie"), Theme(), "en")
    window = MainWindow(repo)
    window.show()
    app.processEvents()
    window.navigate("brand")
    window.editor.set_value("radius", 30)
    window.save_brand()
    assert repo.theme().radius == 30
    window.change_language("fr")
    assert window.heading.text() == Translator("fr")("dashboard")
    palette = CommandPalette(window.tr, window.navigate, window)
    palette.query.setText("marque")
    palette.activate()
    assert window.stack.currentIndex() == window.page_indexes["brand"]
    palette.query.setText("not-a-page")
    assert not palette.matches
    window.close()
    db.close()


def test_setup_country_defaults_and_persistence(app, tmp_path, monkeypatch):
    monkeypatch.setattr("academy_os.onboarding.show_recovery", lambda *args: None)
    db = Database(tmp_path / "db")
    repo = Repository(db)
    wizard = SetupWizard(repo)
    wizard.forms[0].fields["name"].setText("New Academy")
    country = wizard.forms[0].fields["country"]
    country.setCurrentIndex(country.findData("US"))
    assert wizard.forms[1].fields["currency"].currentData() == "USD"
    wizard.pin.setText("654321")
    wizard.confirm_pin.setText("654321")
    wizard.accept()
    assert repo.academy().name == "New Academy"
    assert repo.academy().country == "US"
    db.close()


def test_preset_and_live_preview(app):
    editor = BrandEditor(Theme(), Academy(name="Preview"), Translator())
    editor.preset("Ivory Atelier")
    assert editor.theme.mode == "light"
    assert editor.fields["font_color"].text() == "#1a2440"
    editor.set_value("transparency", 40)
    assert "153" in editor.preview.styleSheet()
