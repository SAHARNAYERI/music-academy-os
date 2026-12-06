from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository
from academy_os.ui import MainWindow


def test_canceled_language_change_retains_draft(app, tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Academy"), Theme(), "en")
    window = MainWindow(repo)
    window.editor.set_value("primary", "#123456")
    window.confirm_discard = lambda: False
    window.change_language("fr")
    assert window.tr.language == "en"
    assert window.editor.theme.primary == "#123456"
    assert repo.theme().primary != "#123456"
    window.confirm_discard = lambda: True
    window.close()
    db.close()
