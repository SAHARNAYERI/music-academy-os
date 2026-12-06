import json
from datetime import datetime
from zipfile import ZipFile

import pytest
from openpyxl import Workbook

from academy_os.accounts import Accounts
from academy_os.assistant import ActionEngine
from academy_os.assistant_ui import ActionDialog
from academy_os.bundled_ai import compact_context
from academy_os.business import Operations
from academy_os.completion_locale import MESSAGES
from academy_os.locale import Translator
from academy_os.maintenance import factory_reset, scheduled_backup
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository
from academy_os.transfer import SmartImport, export_finance, guess_columns, read_rows, reconcile


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "academy.db")
    repository = Repository(db)
    repository.save(Academy(name="Test School", currency="EUR"), Theme(), "en")
    yield repository
    db.close()


def test_tabular_import_names_payments_sessions_and_replay(repo, tmp_path):
    path = tmp_path / "students.csv"
    path.write_text(
        "نام,نام خانوادگی,تاریخ,مبلغ,نوع واریزی,تعداد جلسه\n"
        "علی,احمدی,2026-10-06,120.50,bank_transfer,4\n",
        encoding="utf-8-sig",
    )
    headers, rows = read_rows(path)
    importer = SmartImport(repo)
    token, preview = importer.preview(headers, rows, guess_columns(headers))
    assert preview[0]["name"] == "علی احمدی"
    assert preview[0]["amount"] == 12050
    assert Operations(repo.db).entities("students") == []
    importer.apply(token)
    assert Operations(repo.db).entities("students")[0]["purchased_sessions"] == 4
    with pytest.raises(ValueError, match="plan_stale"):
        importer.apply(token)
    with pytest.raises(ValueError, match="import_payment_duplicate"):
        importer.preview(headers, rows, guess_columns(headers))
    assert len(Operations(repo.db).ledger()) == 1


def test_xlsx_formula_rejected_and_french_headers(repo, tmp_path):
    book = Workbook()
    book.active.append(["Prénom", "Nom de famille", "Montant", "Date"])
    book.active.append(["Emma", "Lee", 65, datetime(2026, 10, 6)])
    path = tmp_path / "students.xlsx"
    book.save(path)
    headers, rows = read_rows(path)
    importer = SmartImport(repo)
    token, _ = importer.preview(headers, rows, guess_columns(headers))
    importer.apply(token)
    assert Operations(repo.db).entities("students")[0]["name"] == "Emma Lee"
    book.active.cell(2, 3).value = "=10*6"
    book.save(path)
    with pytest.raises(ValueError, match="import_formula"):
        read_rows(path)


def test_import_rollback_stale_and_calendar(repo):
    importer = SmartImport(repo)
    headers = ["name", "amount", "date"]
    rows = [["Emma", "10", "2026-10-06"], ["No date", "25", ""]]
    with pytest.raises(ValueError, match="import_date_invalid"):
        importer.preview(headers, rows, guess_columns(headers))
    assert Operations(repo.db).entities("students") == []
    token, _ = importer.preview(headers, rows[:1], guess_columns(headers))
    Operations(repo.db).save_entity("students", {"name": "Another student"})
    with pytest.raises(ValueError, match="plan_stale"):
        importer.apply(token)
    with pytest.raises(ValueError, match="import_date_invalid"):
        importer.preview(headers, [["Jalali", "10", "1405/07/14"]], guess_columns(headers))


def test_package_atomic_and_reference_reconciliation(repo, tmp_path):
    ops = Operations(repo.db)
    student = ops.save_entity("students", {"name": "Emma"})
    with pytest.raises(ValueError):
        ops.purchase_sessions(student, 4, 1500, "EUR", "invalid", 1000, "card")
    assert not ops.ledger()
    assert ops.entity("students", student)["purchased_sessions"] == 0
    ops.purchase_sessions(student, 4, 1500, "EUR", "2026-10-06", 2500, "card")
    assert ops.entity("students", student)["purchased_sessions"] == 4
    report = reconcile(repo, [{"amount": "25", "date": "2026-10-06", "currency": "EUR"}] * 2)
    assert [r["state"] for r in report["bank_rows"]] == ["matched", "ambiguous"]
    path = tmp_path / "exchange.zip"
    export_finance(repo, path)
    with ZipFile(path) as archive:
        payload = json.loads(archive.read("finance.json"))
        assert payload["transactions"][0]["amount_minor"] in (2500, 6000)
        assert payload["currencies"] == {"EUR": 2}


def test_payment_correction_atomic_and_historical_record(repo):
    ops = Operations(repo.db)
    student = ops.save_entity("students", {"name": "Emma"})
    original = ops.add_transaction(student, "payment", 2500, "EUR", "2026-10-06", "card")
    with pytest.raises(ValueError):
        ops.correct_transaction(original, "Mistake", student, "payment", -1, "EUR", "2026-10-06")
    assert not ops.ledger()[0]["voided"]
    new = ops.correct_transaction(original, "Typo", student, "payment", 3500, "EUR", "2026-10-06")
    assert new != original
    assert len(ops.ledger()) == 2
    assert sum(r["amount"] for r in ops.ledger() if not r["voided"]) == 3500


@pytest.mark.parametrize(
    "interval,next_date",
    [(1, "2026-02-01"), (7, "2026-02-07"), (15, "2026-02-15"), (30, "2026-02-28")],
)
def test_backup_cadence_history_and_default_destination(repo, interval, next_date):
    repo.set_setting("backup_interval", interval)
    first = scheduled_backup(repo, datetime.fromisoformat("2026-01-31T10:00:00"))
    assert first.is_file()
    assert scheduled_backup(repo, datetime.fromisoformat("2026-01-31T11:00:00")) is None
    assert scheduled_backup(repo, datetime.fromisoformat(next_date + "T10:00:00")).is_file()
    assert len(repo.setting("backup_history")) == 2


def test_reset_owner_confirmation_safety_and_license_identity(repo):
    accounts = Accounts(repo.db)
    accounts.create("Owner", "654321", "owner")
    accounts.login("Owner", "654321")
    repo.set_setting("academy_id", "stable-id")
    repo.set_setting("license", {"fixture": "preserved"})
    Operations(repo.db).save_entity("students", {"name": "Before reset"})
    with pytest.raises(ValueError, match="reset_confirmation"):
        factory_reset(repo, "no")
    safety = factory_reset(repo, "RESET")
    assert safety.is_file()
    assert repo.academy() is None
    assert repo.setting("academy_id") == "stable-id"
    assert not repo.db.security_enabled
    assert not Operations(repo.db).entities("students")


def test_completion_catalog_parity():
    for key in MESSAGES:
        assert Translator("en")(key) and Translator("fr")(key)


def test_guided_and_ai_fee_units_and_delete_protection(app, repo):
    engine = ActionEngine(repo)
    form = ActionDialog(engine, repo.academy(), Translator(), "create_student")
    form.fields["name"].setText("Emma")
    form.fields["lesson_fee"].setText("25")
    plan = engine.preview(form.requested())
    engine.apply(plan.token)
    ops = Operations(repo.db)
    student = ops.entities("students")[0]
    assert student["lesson_fee"] == 2500 and student["duration_minutes"] == 60
    plan = engine.preview(
        [
            dict(
                tool="edit_entity",
                args=dict(kind="students", record_id=student["id"], values={"lesson_fee": "35"}),
            )
        ]
    )
    engine.apply(plan.token)
    assert ops.entity("students", student["id"])["lesson_fee"] == 3500
    with pytest.raises(ValueError, match="action_invalid"):
        engine.preview(
            [
                dict(
                    tool="edit_entity",
                    args=dict(kind="students", record_id=student["id"], values={"lesson_fee": 35}),
                )
            ]
        )
    empty = ops.save_entity("students", {"name": "Unused"})
    ops.delete_entity("students", empty)
    ops.add_transaction(student["id"], "payment", 1000, "EUR", "2026-10-06")
    with pytest.raises(ValueError, match="linked_record"):
        ops.delete_entity("students", student["id"])


def test_context_finds_a_student_beyond_initial_page():
    data = {"students": [{"id": i, "name": "Student " + str(i)} for i in range(500)]}
    result = compact_context(data, "Cancel two lessons for Student 499")
    assert result["students"][0]["id"] == 499
    assert result["lookup_incomplete"]
    assert compact_context(result, "Student 499")["lookup_incomplete"]


def test_custom_background_slate_and_light_mode(app, tmp_path):
    from PySide6.QtGui import QColor, QPixmap

    from academy_os.visuals import Wallpaper

    image = QPixmap(100, 100)
    image.fill(QColor("#ff0000"))
    path = tmp_path / "red.png"
    image.save(str(path))
    theme = Theme(background="Slate", background_dim=0, background_image=str(path))
    background = Wallpaper(theme)
    background.resize(300, 200)
    background.show()
    app.processEvents()
    pixel = background.grab().toImage().pixelColor(20, 20)
    assert pixel.red() > pixel.blue() * 2
    theme.mode = "light"
    background.set_theme(theme)
    app.processEvents()
    pixel = background.grab().toImage().pixelColor(20, 20)
    assert pixel.red() > pixel.blue() * 2
    background.close()


def test_model_duplicate_creations_are_deduplicated_and_engine_rejects_repeats(repo):
    from academy_os.bundled_ai import grounded_proposal

    action = dict(tool="create_student", args=dict(name="Clara Dupont"))
    result = grounded_proposal(
        "Register Clara Dupont", dict(actions=[action] * 3, clarification=""), "en"
    )
    assert result["actions"] == [action]
    engine = ActionEngine(repo)
    with pytest.raises(ValueError, match="action_duplicate"):
        engine.preview([action, action])


def test_deleting_selected_empty_profile_refreshes_all_pages(app, repo):
    from academy_os.ui import MainWindow

    ops = Operations(repo.db)
    student = ops.save_entity("students", {"name": "Unused profile"})
    window = MainWindow(repo)
    window.open_record("students", student)
    ops.delete_entity("students", student)
    window.refresh_operations()
    assert window.operation_pages["students"].profile.student_id is None
    window.close()


def test_manual_backup_history_still_works_after_license_expiry(repo, tmp_path):
    from academy_os.data_tools import Backups
    from academy_os.maintenance import record_backup

    accounts = Accounts(repo.db)
    accounts.create("Owner", "654321", "owner")
    accounts.login("Owner", "654321")
    repo.db.write_enabled = False
    repo.db.install_authorizer()
    target = tmp_path / "expired-backup.zip"
    Backups(repo).create(target)
    record_backup(repo, target, "manual")
    assert repo.setting("backup_history")[0]["path"] == str(target.resolve())
    assert not repo.db.write_enabled
