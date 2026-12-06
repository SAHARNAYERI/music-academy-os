import hashlib
import json
import sqlite3
from zipfile import ZipFile

import pytest

from academy_os.billing import Billing
from academy_os.equipment import Equipment
from academy_os.journey import SKILLS, Journey
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.phase56_locale import MESSAGES
from academy_os.reports import Reports, csv_text
from academy_os.storage import Database, Repository


@pytest.fixture
def workspace(tmp_path):
    db = Database(tmp_path / "academy.db")
    repo = Repository(db)
    repo.save(Academy(name="Harmonie", tagline="Music for life"), Theme(), "en")
    service = Journey(db)
    student = service.save_entity("students", {"name": "Emma"})
    other = service.save_entity("students", {"name": "Noah"})
    teacher = service.save_entity("teachers", {"name": "Sarah"})
    yield repo, service, student, other, teacher
    db.close()


def test_goal_ownership_dates_completion_and_void(workspace):
    repo, journey, student, other, _ = workspace
    goal = journey.add_goal(student, "Expression", 60, "2026-10-01", "2026-10-07")
    with pytest.raises(ValueError):
        journey.log(other, "2026-10-02", 30, goal_id=goal)
    with pytest.raises(ValueError):
        journey.log(student, "2026-10-08", 30, goal_id=goal)
    session = journey.log(student, "2026-10-02", 30, goal_id=goal)
    assert journey.atlas(student, "2026-10-06")["goals"][0]["percent"] == 50
    journey.void("practice_sessions", session, "Duplicate")
    assert journey.atlas(student, "2026-10-06")["goals"][0]["percent"] == 0
    journey.change_state("practice_goals", goal, "completed")
    with pytest.raises(ValueError):
        journey.log(student, "2026-10-03", 30, goal_id=goal)
    assert repo.db.connection.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0] == 1


def test_atlas_period_streak_assessment_and_archive(workspace):
    _, journey, student, _, teacher = workspace
    for day in ("2026-10-04", "2026-10-05", "2026-10-06"):
        journey.log(student, day, 20)
    journey.log(student, "2026-11-01", 90)
    journey.log(student, "2026-08-01", 90)
    atlas = journey.atlas(student, "2026-10-06")
    assert (atlas["minutes"], atlas["days"], atlas["streak"]) == (60, 3, 3)
    assert sum(atlas["weekly"]) == 60
    assert atlas["assessments"] == []
    journey.assess(student, teacher, "2026-10-06", dict.fromkeys(SKILLS, 3))
    with pytest.raises(ValueError):
        journey.assess(student, teacher, "2026-10-06", dict.fromkeys(SKILLS, 6))
    assert journey.atlas(student, "2026-10-06")["assessments"][0]["rhythm"] == 3
    journey.save_entity("students", {"name": "Emma", "active": 0}, student)
    with pytest.raises(ValueError):
        journey.log(student, "2026-10-06", 20)
    assert journey.atlas(student, "2026-10-06")["minutes"] == 60


@pytest.mark.parametrize("minutes", [0, 1441, True, 2.5])
def test_practice_duration_validation(workspace, minutes):
    _, journey, student, _, _ = workspace
    with pytest.raises(ValueError):
        journey.log(student, "2026-10-06", minutes)


def test_equipment_exclusive_loan_return_and_maintenance(workspace):
    repo, _, student, other, _ = workspace
    service = Equipment(repo.db)
    instrument = service.save_equipment("Violin", "Strings")
    loan = service.lend(instrument, student, "2026-10-01", "2026-10-07")
    with pytest.raises(ValueError):
        service.lend(instrument, other, "2026-10-02", "2026-10-08")
    with pytest.raises(ValueError):
        service.service(instrument, "2026-10-03", "Repair")
    with pytest.raises(ValueError):
        service.save_equipment("Violin", condition="retired", record_id=instrument)
    with pytest.raises(ValueError):
        service.return_loan(loan, "2026-09-30")
    service.return_loan(loan, "2026-10-06")
    service.save_equipment("Violin", condition="maintenance", record_id=instrument)
    with pytest.raises(ValueError):
        service.lend(instrument, other, "2026-10-06", "2026-10-08")
    service.service(instrument, "2026-10-06", "Bridge repair", "Atelier", "2027-01-01")
    assert service.inventory()[0]["condition"] == "ready"
    assert service.services()[0]["details"] == "Bridge repair"
    service.lend(instrument, other, "2026-10-06", "2026-10-08")
    assert len(service.loans()) == 2


def test_reports_cutoff_currency_and_partial_invoice(workspace):
    repo, journey, student, other, _ = workspace
    billing = Billing(repo.db)
    plan = billing.add_plan("Piano", 10000, "EUR", 1)
    billing.enroll(student, plan, "2026-09-01")
    billing.generate("2026-09-01")
    invoice = billing.invoices("2026-10-06")[0]
    billing.pay(invoice["id"], 3000, "2026-10-02")
    billing.pay(invoice["id"], 7000, "2026-11-01")
    journey.add_transaction(other, "charge", 5000, "USD", "2026-10-03")
    journey.add_transaction(other, "payment", 8000, "USD", "2026-10-04")
    data = Reports(repo.db).snapshot("2026-10-01", "2026-10-06")
    currencies = {r["currency"]: r for r in data["financial"]}
    assert currencies["EUR"] == dict(
        currency="EUR", charged=0, received=3000, outstanding=7000, credit=0
    )
    assert currencies["USD"]["credit"] == 3000
    assert data["invoices"][0]["remaining"] == 7000
    assert any(r["rule"] == "overdue_invoice" for r in data["findings"])
    assert any(r["rule"] == "unallocated_payment" for r in data["findings"])
    with pytest.raises(ValueError):
        Reports(repo.db).snapshot("2026-11-01", "2026-10-01")


def test_append_only_journal_is_atomic(workspace):
    repo, journey, student, _, _ = workspace
    count = len(Reports(repo.db).journal())
    with pytest.raises(RuntimeError):
        with repo.db.connection:
            repo.db.connection.execute("UPDATE students SET name='Changed' WHERE id=?", (student,))
            raise RuntimeError("Rollback")
    assert len(Reports(repo.db).journal()) == count
    journey.save_entity("students", {"name": "New name"}, student)
    event = Reports(repo.db).journal()[0]
    assert json.loads(event["before_json"])["name"] == "Emma"
    assert json.loads(event["after_json"])["name"] == "New name"
    for sql in ("DELETE FROM audit_events", "UPDATE audit_events SET entity='modified'"):
        with pytest.raises(sqlite3.IntegrityError):
            with repo.db.connection:
                repo.db.connection.execute(sql)


def test_export_checksums_and_minor_unit_round_trip(workspace, tmp_path):
    repo, journey, student, _, _ = workspace
    journey.add_transaction(student, "payment", 12345, "EUR", "2026-10-06", reference="=unsafe()")
    path = tmp_path / "export.zip"
    payload = Reports(repo.db).export_bundle(repo, "2026-10-01", "2026-10-06", path)
    assert payload["transactions"][0]["amount"] == 12345
    assert payload["currencies"]["EUR"] == 2
    with ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for name, digest in manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        exported = json.loads(archive.read("finance.json"))
        assert exported["transactions"][0]["reference"] == "=unsafe()"
        assert "'=unsafe()" in archive.read("transactions.csv").decode("utf-8-sig")
    assert "'@command" in csv_text(["value"], [["@command"]])


def test_phase5_ui_forms_profile_link_and_localization(app, workspace):
    repo, journey, student, _, teacher = workspace
    from academy_os.phase56_ui import EntryDialog
    from academy_os.ui import MainWindow

    dialog = EntryDialog(
        "Practice",
        [("minutes", "int", 30)],
        Translator(),
        lambda v: journey.log(student, "2026-10-06", v["minutes"]),
    )
    dialog.fields["minutes"].setValue(45)
    dialog.save()
    window = MainWindow(repo)
    window.open_atlas(student)
    assert window.operation_pages["practice"].student.currentData() == student
    journey.assess(student, teacher, "2026-10-06", dict.fromkeys(SKILLS, 4))
    window.refresh_operations()
    assert window.operation_pages["practice"].data["assessments"]
    repo.save(repo.academy(), repo.theme(), "fr")
    window.build("practice")
    window.open_atlas(student)
    from academy_os.phase56_ui import state_text

    assert state_text(Translator(), "ready") == "Ready"
    assert state_text(Translator(), "active") == "Active"
    assert state_text(Translator(), "archived") == "Archived"
    for key, values in MESSAGES.items():
        assert len(values) == 2 and all(values)
        assert Translator("en")(key) and Translator("fr")(key)
    window.close()


def test_branded_report_pdf(app, workspace, tmp_path):
    from academy_os.report_export import export_report

    repo, _, _, _, _ = workspace
    data = Reports(repo.db).snapshot("2026-10-01", "2026-10-06")
    path = tmp_path / "report.pdf"
    export_report(repo.academy(), repo.theme(), data, Translator("fr"), path)
    assert path.read_bytes().startswith(b"%PDF")


def test_phase4_migration_preserves_data_and_baseline(workspace, tmp_path):
    repo, journey, student, _, _ = workspace
    # Build an authentic v5 schema by stripping new tables/triggers from a current DB backup.
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    repo.db.connection.backup(connection)
    for (name,) in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'audit_%'"
    ).fetchall():
        connection.execute(f"DROP TRIGGER {name}")
    for name in (
        "assistant_runs",
        "security_events",
        "user_accounts",
        "audit_events",
        "practice_sessions",
        "practice_goals",
        "assessments",
        "repertoire",
        "equipment_loans",
        "equipment_services",
        "equipment",
    ):
        connection.execute(f"DROP TABLE {name}")
    connection.execute("PRAGMA user_version=5")
    connection.commit()
    connection.close()
    upgraded = Database(path)
    assert Repository(upgraded).academy().name == "Harmonie"
    assert Journey(upgraded).entity("students", student)["name"] == "Emma"
    assert Reports(upgraded).journal()[0]["operation"] == "BASELINE"
    assert list(tmp_path.glob("old.db.pre-v14-*"))
    upgraded.close()


def test_voided_invoice_export_keeps_allocation_references(workspace, tmp_path):
    repo, _, student, _, _ = workspace
    billing = Billing(repo.db)
    plan = billing.add_plan("Piano", 10000, "EUR", 1)
    billing.enroll(student, plan, "2026-10-01")
    billing.generate("2026-10-01")
    invoice = billing.invoices("2026-10-06")[0]
    billing.pay(invoice["id"], 1000, "2026-10-02")
    billing.void_transaction(invoice["charge_id"], "Correction")
    payload = Reports(repo.db).export_bundle(
        repo, "2026-10-01", "2026-10-06", tmp_path / "bundle.zip"
    )
    assert payload["invoices"][0]["voided"] == 1
    assert payload["invoices"][0]["remaining"] == 0
    assert payload["allocations"][0]["invoice_id"] == payload["invoices"][0]["id"]
