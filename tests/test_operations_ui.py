from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog

from academy_os.business import Operations
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.operations_ui import EntityDialog, GlobalSearch, LessonDialog, TransactionDialog
from academy_os.storage import Database, Repository
from academy_os.ui import PAGES, MainWindow


def test_ui_creates_people_lesson_attendance_and_payment(app, tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Live Academy"), Theme(), "en")
    ops = Operations(db)
    for kind, name in (("teachers", "Sarah"), ("students", "Emma"), ("rooms", "Studio A")):
        dialog = EntityDialog(ops, kind, Translator())
        dialog.fields["name"].setText(name)
        dialog.save()
        assert dialog.result() == QDialog.Accepted
    lesson = LessonDialog(ops, repo.academy(), Translator())
    for key in ("student_id", "teacher_id", "room_id"):
        lesson.fields[key].setCurrentIndex(1)
    lesson.save()
    assert len(ops.lessons()) == 1
    window = MainWindow(repo)
    window.show()
    app.processEvents()
    page = window.operation_pages["attendance_page"]
    page.table.selectRow(0)
    page.mark("present")
    assert ops.lessons()[0]["attendance"] == "present"
    payment = TransactionDialog(ops, repo.academy(), Translator())
    payment.amount.setText("125.50")
    payment.date.setDate(QDate(2026, 10, 6))
    payment.save()
    assert ops.ledger()[0]["amount"] == 12550
    window.refresh_operations()
    window.open_record("students", 1)
    assert window.operation_pages["students"].profile.student_id == 1
    palette = GlobalSearch(
        ops, Translator(), PAGES, window.navigate, window.open_record, window.quick, window
    )
    palette.filter("Emma")
    palette.results.setCurrentRow(
        next(i for i, match in enumerate(palette.matches) if match[0] == "students")
    )
    palette.activate()
    assert window.stack.currentIndex() == window.page_indexes["students"]
    window.change_language("fr")
    assert window.tr("add_payment") == "Enregistrer un paiement"
    window.close()
    db.close()


def test_navigation_refresh_retains_brand_draft(app, tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Academy"), Theme(), "en")
    window = MainWindow(repo)
    window.editor.set_value("radius", 31)
    window.ops.save_entity("students", {"name": "Emma"})
    window.refresh_operations()
    assert window.editor.theme.radius == 31
    window.confirm_discard = lambda: True
    window.close()
    db.close()
