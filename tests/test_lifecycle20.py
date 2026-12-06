from datetime import datetime

import pytest
import test_agenda
from PySide6.QtWidgets import QMessageBox
from test_agenda import values

from academy_os.activation_code import decode, encode
from academy_os.agenda import live_state
from academy_os.class_lifecycle import ClassLifecycle, Trash
from academy_os.class_ui import ClassStatusDialog, TrashDialog
from academy_os.lesson_followup import LessonFollowup
from academy_os.locale import Translator

repo = test_agenda.repo


def test_fixed_snapshot_and_explicit_outcome_idempotence(repo):
    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    service.save_entity("students", dict(name="Clara", lesson_fee=5000), 1)
    assert service.details(lid)["fixed_fee"] == 2500
    assert not service.ledger()
    service.change(lid, "started", 60, 2500, now=datetime(2026, 1, 5, 9))
    assert live_state(service.lessons()[0], datetime(2026, 1, 5, 11)) == "in_progress"
    assert service.change(lid, "completed", 75, 3125, agreed_fee=2500) == 3125
    service.change(lid, "completed", 75, 3125, agreed_fee=2500)
    assert len(service.ledger()) == 1
    assert service.details(lid)["fixed_fee"] == 2500
    assert service.lessons()[0]["attendance"] == "present"


def test_paid_cancel_reopen_correction_keeps_cash_as_credit(repo):
    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    service.change(lid, "completed", 60, 2500)
    LessonFollowup(repo.db).pay_lesson(lid, 2500, "cash", repo.academy(), "2026-01-05")
    with pytest.raises(ValueError, match="correction_reason"):
        service.change(lid, "cancelled", 60, 2500)
    service.change(lid, "cancelled", 60, 2500, "Corrected mistaken completion")
    assert service.lessons()[0]["status"] == "cancelled"
    assert (
        sum(r["amount"] for r in service.ledger() if r["kind"] == "payment" and not r["voided"])
        == 2500
    )
    assert not LessonFollowup(repo.db).reviews()[0]["paid"]
    service.change(lid, "scheduled", 60, 2500, "Reopen")
    service.change(lid, "completed", 60, 2500)
    assert (
        sum(r["amount"] for r in service.ledger() if r["kind"] == "charge" and not r["voided"])
        == 2500
    )
    assert not repo.db.connection.execute("PRAGMA foreign_key_check").fetchall()


def test_cancel_reopen_conflict_rolls_back(repo):
    service = ClassLifecycle(repo.db)
    first = service.save_lesson(values(hour=9))
    service.change(first, "cancelled", 60, 2500)
    service.save_lesson(values(student=2, hour=9))
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError, match="lesson_conflict"):
        service.change(first, "scheduled", 60, 2500)
    assert service.details(first)["state"] == "cancelled"


@pytest.mark.parametrize("kind", ["students", "lessons"])
def test_trash_restore_preserves_history_and_purge_has_backup(repo, kind):
    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    service.change(lid, "completed", 60, 2500)
    LessonFollowup(repo.db).pay_lesson(lid, 1000, "cash", repo.academy(), "2026-01-05")
    trash = Trash(repo.db)
    identifier = 1 if kind == "students" else lid
    trash.put(kind, identifier)
    assert not service.lessons()
    assert len(service.ledger()) == 2
    entry = trash.items()[0]["id"]
    trash.restore(entry)
    assert len(service.lessons()) == 1
    trash.put(kind, identifier)
    backup = trash.purge(trash.items()[0]["id"], "DELETE")
    assert backup.is_file()
    assert not trash.items()
    assert not repo.db.connection.execute("PRAGMA foreign_key_check").fetchall()
    if kind == "lessons":
        assert next(r for r in service.ledger() if r["kind"] == "charge")["voided"]
        assert not next(r for r in service.ledger() if r["kind"] == "payment")["voided"]
    else:
        assert not service.ledger()


@pytest.mark.parametrize("language", ["en", "fr"])
def test_native_completion_form_and_trash_restore(app, repo, monkeypatch, language):
    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    changed = []
    dialog = ClassStatusDialog(
        service, repo.academy(), Translator(language), lambda: changed.append(1), lid
    )
    assert dialog.bill.isChecked() and dialog.state.currentData() == "completed"
    dialog.minutes.setValue(75)
    assert dialog.total() == 3125
    dialog.happened.setChecked(True)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    dialog.save()
    assert changed == [1] and service.ledger()[0]["amount"] == 3125
    Trash(repo.db).put("lessons", lid)
    recovery = TrashDialog(service, Translator(language), lambda: None)
    recovery.table.selectRow(0)
    recovery.restore()
    assert len(service.lessons()) == 1
    recovery.close()
    dialog.close()


def test_activation_envelope_roundtrip_and_invalid_inputs():
    document = {"payload": {"academy_id": "example"}, "signature": "example"}
    assert decode(encode(document)) == document
    for value in ("HARMONY-1M-example", "ACADEMY1.!!", "ACADEMY1." + "a" * 12001):
        with pytest.raises(ValueError, match="license_invalid"):
            decode(value)


def test_signed_code_updates_membership_once_and_rejects_other_academy(app, repo, monkeypatch):
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from academy_os.licensing import LicenseManager, canonical
    from academy_os.phase4_ui import LicensePage

    key = Ed25519PrivateKey.generate()
    manager = LicenseManager(repo, key.public_key(), release=True)
    payload = dict(
        academy_id=manager.academy_id(),
        license_id="test-license",
        plan="Signature",
        starts="2026-01-05",
        expires="2026-02-03",
    )
    document = dict(
        payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode()
    )
    page = LicensePage(repo, repo.academy(), Translator())
    page.manager = manager
    monkeypatch.setattr("academy_os.phase4_ui.today", lambda academy: "2026-01-05")
    page.code.setText(encode(document))
    page.gift()
    assert manager.status("2026-01-05")["days"] == 30
    page.gift()
    assert manager.status("2026-01-05")["expires"] == "2026-02-03"
    payload["academy_id"] = "wrong-academy"
    bad = dict(payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode())
    with pytest.raises(ValueError, match="license_invalid"):
        manager.activate(decode(encode(bad)), "2026-01-05")
    page.close()


def test_student_restore_conflict_and_weekly_generation_are_safe(repo):
    import sqlite3
    from datetime import date

    from academy_os.agenda import WeeklyTimetable

    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    trash = Trash(repo.db)
    trash.put("students", 1)
    replacement = service.save_lesson(values(student=2, hour=9))
    with pytest.raises(sqlite3.IntegrityError, match="lesson_conflict"):
        trash.restore(trash.items()[0]["id"])
    assert len(trash.items()) == 1 and not service.entity("students", 1)["active"]
    service.cancel_lesson(replacement)
    trash.restore(trash.items()[0]["id"])
    assert any(r["id"] == lid for r in service.lessons())
    weekly = WeeklyTimetable(repo.db, repo.academy())
    weekly.save_rule(values(hour=17), now=datetime(2026, 1, 5, 8))
    before = service.rows("SELECT COUNT(*) AS n FROM lessons")[0]["n"]
    trash.put("students", 1)
    weekly.generate(date(2026, 1, 5), date(2026, 5, 1))
    assert service.rows("SELECT COUNT(*) AS n FROM lessons")[0]["n"] == before


def test_due_prompt_and_zero_fee_completion(app, repo, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from academy_os.class_ui import prompt_due_classes

    service = ClassLifecycle(repo.db)
    lid = service.save_lesson(values(hour=9))
    service.change(lid, "scheduled", 60, 0)
    parent = QDialog()
    parent.ops, parent.academy, parent.tr = service, repo.academy(), Translator()
    parent.refresh_operations = lambda: None
    prompt_due_classes(parent, datetime(2026, 1, 5, 11))
    assert parent.class_prompt is not None and lid in parent.class_prompt_seen
    parent.class_prompt.accept()
    prompt_due_classes(parent, datetime(2026, 1, 5, 11))
    assert parent.class_prompt is None
    dialog = ClassStatusDialog(service, repo.academy(), Translator(), lambda: None, lid)
    dialog.fee.setText("0")
    dialog.happened.setChecked(True)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    dialog.save()
    assert service.details(lid)["state"] == "completed" and not service.ledger()
    dialog.close()
    parent.close()


def test_permanent_weekly_deletion_never_regenerates_and_preserves_makeup(repo):
    from datetime import date

    from academy_os.agenda import WeeklyTimetable

    weekly = WeeklyTimetable(repo.db, repo.academy())
    weekly.save_rule(values(hour=17), now=datetime(2026, 1, 5, 8))
    original = weekly.lessons()[0]["id"]
    weekly.cancel_lesson(original)
    makeup = weekly.makeup(original, values(hour=17, day="2026-01-06"))
    ClassLifecycle(repo.db).change(makeup, "completed", 60, 2500)
    trash = Trash(repo.db)
    trash.put("lessons", original)
    trash.purge(trash.items()[0]["id"], "DELETE")
    weekly.generate(date(2026, 1, 5), date(2026, 1, 5))
    assert not weekly.lessons(day="2026-01-05")
    assert weekly.lessons(day="2026-01-06")[0]["id"] == makeup
    assert weekly.lessons(day="2026-01-06")[0]["replaces_id"] is None
    assert next(r for r in weekly.ledger() if r["kind"] == "charge")["amount"] == 2500


def test_trash_pauses_monthly_billing_and_restore_keeps_invoices(repo):
    from academy_os.billing import Billing

    billing = Billing(repo.db)
    plan = billing.add_plan("Monthly", 2500, "EUR", 1)
    billing.enroll(1, plan, "2026-01-01")
    billing.generate("2026-01-01")
    trash = Trash(repo.db)
    trash.put("students", 1)
    billing.generate("2026-02-01")
    assert len(billing.invoices("2026-02-01")) == 1
    trash.restore(trash.items()[0]["id"])
    billing.generate("2026-02-01")
    assert len(billing.invoices("2026-02-01")) == 2


def test_v11_records_upgrade_to_class_snapshots_without_money_changes(repo, tmp_path):
    import sqlite3

    from academy_os.storage import Database

    service = ClassLifecycle(repo.db)
    service.save_lesson(values(hour=9))
    service.add_transaction(1, "payment", 1000, "EUR", "2026-01-05")
    path = tmp_path / "old11.sqlite3"
    old = sqlite3.connect(path)
    repo.db.connection.backup(old)
    old.execute("DROP TRIGGER class_snapshot")
    for name in ("class_state", "trash_items", "recurring_exclusions"):
        old.execute("DROP TABLE " + name)
    old.execute("PRAGMA user_version=11")
    old.commit()
    old.close()
    migrated = Database(path)
    current = ClassLifecycle(migrated)
    assert current.details(1)["fixed_fee"] == 2500
    assert current.details(1)["state"] == "scheduled"
    assert current.ledger()[0]["amount"] == 1000
    assert list(tmp_path.glob("old11.sqlite3.pre-v14-*"))
    assert not migrated.connection.execute("PRAGMA foreign_key_check").fetchall()
    migrated.close()


def test_permanent_delete_wrong_confirmation_cannot_change_data(repo):
    trash = Trash(repo.db)
    trash.put("students", 1)
    with pytest.raises(ValueError, match="trash_confirmation"):
        trash.purge(trash.items()[0]["id"], "RESET")
    assert len(trash.items()) == 1
    assert trash.entity("students", 1)["name"] == "Clara"
    assert not list(repo.db.directory.glob("before-delete-*"))
    assert "DELETE" in Translator()("trash_confirmation")
    assert "DELETE" in Translator("fr")("trash_confirmation")
