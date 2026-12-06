import json
import sqlite3
from datetime import datetime

import pytest
from PySide6.QtWidgets import QDialog

from academy_os.accounts import Accounts
from academy_os.billing import Billing
from academy_os.class_lifecycle import ClassLifecycle, Trash
from academy_os.locale import Translator
from academy_os.manager_finance import ManagerFinance
from academy_os.manager_ui import AllocationReview, DayHoursDialog, ManagerDesk
from academy_os.models import Academy, Theme
from academy_os.scheduling import Scheduling
from academy_os.storage import Database, Repository


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "academy.sqlite3")
    repo = Repository(db)
    repo.save(Academy(name="Manager Test", currency="EUR"), Theme(), "en")
    ops = ClassLifecycle(db)
    student = ops.save_entity(
        "students", dict(name="Clara", lesson_fee=2500, duration_minutes=60, fee_currency="EUR")
    )
    ops.save_entity("students", dict(name="Noah"))
    teacher = ops.save_entity("teachers", dict(name="Sarah"))
    for day in ("2026-10-02", "2026-10-03"):
        lesson = ops.save_lesson(
            dict(
                student_id=student,
                teacher_id=teacher,
                starts=day + "T10:00:00",
                ends=day + "T11:00:00",
            )
        )
        ops.change(lesson, "completed", 60, 2500)
    bill = Billing(db)
    plan = bill.add_plan("Monthly", 10000, "EUR", 1)
    bill.enroll(student, plan, "2026-10-01")
    bill.generate("2026-10-01")
    yield repo
    repo.db.close()


def test_pending_money_never_settles_account(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 12000, "EUR", "2026-10-12", "bank_transfer", "BANK-001")
    assert service.accounts("EUR")[0]["balance"] == 15000
    assert service.accounts("EUR")[0]["pending"] == 12000
    service.report(1, 11000, "EUR", "2026-10-12", report_id=report)
    assert service.reports()[0]["amount"] == 11000
    with pytest.raises(ValueError, match="reason_required"):
        service.reject(report, "")
    service.reject(report, "No bank receipt yet")
    assert service.accounts("EUR")[0]["pending"] == 0
    assert service.accounts("EUR")[0]["balance"] == 15000
    with pytest.raises(ValueError, match="mgr_receipt_reviewed"):
        service.confirm(report)


def test_one_bank_receipt_settles_several_targets_with_partial_and_credit(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 12000, "EUR", "2026-10-12", reference="BANK-001")
    plan = service.allocation_plan(1, "EUR", 12000, "2026-10-12")
    assert [r["amount"] for r in plan["items"]] == [10000, 2000]
    payment = service.confirm(report, expected=plan)
    assert service.confirm(report) == payment
    assert sum(r["kind"] == "payment" for r in service.ledger()) == 1
    assert Billing(repo.db).invoices("2026-10-12")[0]["state"] == "paid"
    assert repo.db.connection.execute("SELECT amount FROM lesson_payments").fetchone()[0] == 2000
    assert service.accounts("EUR")[0]["balance"] == 3000
    more = service.report(1, 5000, "EUR", "2026-10-12", reference="BANK-002")
    payment2 = service.confirm(more)
    assert service.remaining_payment(payment2)[1] == 2000
    assert service.accounts("EUR")[0]["balance"] == -2000
    assert sum(r["amount"] for r in service.ledger() if r["kind"] == "payment") == 17000
    assert not repo.db.connection.execute("PRAGMA foreign_key_check").fetchall()


def test_confirmation_without_allocation_and_later_apply_existing_money(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 20000, "EUR", "2026-10-12")
    payment = service.confirm(report, allocate=False)
    assert service.remaining_payment(payment)[1] == 20000
    assert Billing(repo.db).invoices("2026-10-12")[0]["remaining"] == 10000
    plan = service.allocate(payment)
    assert [r["amount"] for r in plan["items"]] == [10000, 2500, 2500]
    assert service.remaining_payment(payment)[1] == plan["credit"] == 5000
    assert service.allocate(payment)["items"] == []
    assert sum(r["kind"] == "payment" for r in service.ledger()) == 1


def test_bank_reference_duplicate_and_preview_stale_roll_back(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 10000, "EUR", "2026-10-12", reference="BANK-001")
    plan = service.allocation_plan(1, "EUR", 10000, "2026-10-12")
    Billing(repo.db).pay(1, 1000, "2026-10-12")
    with pytest.raises(ValueError, match="plan_stale"):
        service.confirm(report, expected=plan)
    assert service.reports()[0]["status"] == "pending"
    service.confirm(report)
    duplicate = service.report(1, 10000, "EUR", "2026-10-12", reference="BANK-001")
    with pytest.raises(ValueError, match="import_payment_duplicate"):
        service.confirm(duplicate)
    assert service.reports()[0]["status"] == "pending"


def test_report_identity_and_bank_details_must_match_confirmation_preview(repo):
    service = ManagerFinance(repo.db)
    third = service.save_entity("students", dict(name="Third student"))
    report = service.report(2, 1000, "EUR", "2026-10-12", reference="FIRST-REFERENCE")
    original = service.reports()[0]
    plan = service.allocation_plan(2, "EUR", 1000, "2026-10-12")
    service.report(third, 1000, "EUR", "2026-10-12", reference="NEW-REFERENCE", report_id=report)
    assert service.allocation_plan(third, "EUR", 1000, "2026-10-12") == plan
    with pytest.raises(ValueError, match="plan_stale"):
        service.confirm(report, expected=plan, expected_report=original)
    assert service.reports()[0]["status"] == "pending"


def test_cross_currency_and_student_allocation_and_overpayment_blocked(repo):
    service = ManagerFinance(repo.db)
    with repo.db.connection:
        p = repo.db.connection.execute(
            "INSERT INTO ledger(student_id,kind,amount,currency,occurred) "
            "VALUES(1,'payment',5000,'EUR','2026-10-12')"
        ).lastrowid
    with pytest.raises(sqlite3.IntegrityError, match="allocation_invalid"):
        with repo.db.connection:
            repo.db.connection.execute("INSERT INTO allocations VALUES(1,?,6000)", (p,))
    with repo.db.connection:
        repo.db.connection.execute("INSERT INTO allocations VALUES(1,?,4000)", (p,))
    with pytest.raises(sqlite3.IntegrityError, match="allocation_invalid"):
        with repo.db.connection:
            repo.db.connection.execute("INSERT INTO lesson_payments VALUES(1,?,2000)", (p,))
    p2 = service.add_transaction(2, "payment", 5000, "EUR", "2026-10-12")
    with pytest.raises(sqlite3.IntegrityError, match="allocation_invalid"):
        with repo.db.connection:
            repo.db.connection.execute("INSERT INTO allocations VALUES(1,?,1000)", (p2,))
    p3 = service.add_transaction(1, "payment", 5000, "USD", "2026-10-12")
    with pytest.raises(sqlite3.IntegrityError, match="allocation_invalid"):
        with repo.db.connection:
            repo.db.connection.execute("INSERT INTO allocations VALUES(1,?,1000)", (p3,))


def test_confirmed_payment_void_reopens_balances_preserves_report(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 15000, "EUR", "2026-10-12")
    payment = service.confirm(report)
    service.void_transaction(payment, "Wrong receipt")
    assert service.accounts("EUR")[0]["balance"] == 15000
    assert Billing(repo.db).invoices("2026-10-12")[0]["remaining"] == 10000
    assert service.reports()[0]["voided"] == 1
    with pytest.raises(ValueError, match="mgr_receipt_reviewed"):
        service.confirm(report)


def test_trash_purge_student_with_pending_and_confirmed_reports(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 2500, "EUR", "2026-10-12")
    service.confirm(report)
    service.report(1, 1500, "EUR", "2026-10-12")
    trash = Trash(repo.db)
    trash.put("students", 1)
    trash.purge(trash.items()[0]["id"], "DELETE")
    assert not service.reports()
    assert not repo.db.connection.execute("PRAGMA foreign_key_check").fetchall()


def test_viewer_cannot_confirm_or_edit_money(repo):
    service = ManagerFinance(repo.db)
    report = service.report(1, 1000, "EUR", "2026-10-12")
    accounts = Accounts(repo.db)
    accounts.create("owner", "123456", "owner")
    accounts.login("owner", "123456")
    accounts.create("viewer", "987654", "viewer")
    accounts.login("viewer", "987654")
    with pytest.raises(sqlite3.DatabaseError):
        service.confirm(report)
    assert service.reports()[0]["status"] == "pending"


def test_daily_hours_short_saturday_breaks_and_override(repo):
    academy = repo.academy()
    academy.daily_hours = {
        "0": [["09:00", "12:00"], ["14:00", "20:00"]],
        "5": [["09:00", "14:00"]],
        "6": [],
    }
    academy.date_hours = {"2026-10-17": []}
    academy.validate()
    service = Scheduling(repo.db, academy)
    service.check_hours(datetime(2026, 10, 12, 11), datetime(2026, 10, 12, 12))
    for start, end in [
        (datetime(2026, 10, 12, 11, 30), datetime(2026, 10, 12, 12, 30)),
        (datetime(2026, 10, 17, 10), datetime(2026, 10, 17, 11)),
        (datetime(2026, 10, 24, 13, 30), datetime(2026, 10, 24, 14, 30)),
    ]:
        with pytest.raises(ValueError, match="outside_hours"):
            service.check_hours(start, end)
    slots = service.slots(1, 1, "2026-10-24", 60)
    assert all(
        academy.contains(datetime.fromisoformat(r["starts"]), datetime.fromisoformat(r["ends"]))
        for r in slots
    )
    assert not any(r["starts"][:10] == "2026-10-25" for r in slots)
    repo.save(academy, Theme(), "en")
    assert repo.academy().daily_hours == academy.daily_hours
    assert repo.academy().date_hours == academy.date_hours
    with pytest.raises(ValueError, match="outside_hours"):
        ClassLifecycle(repo.db).save_lesson(
            dict(
                student_id=1, teacher_id=1, starts="2026-10-24T14:00:00", ends="2026-10-24T15:00:00"
            )
        )


@pytest.mark.parametrize(
    "intervals",
    [[["14:00", "09:00"]], [["09:00", "14:00"], ["13:00", "20:00"]], [["25:00", "26:00"]]],
)
def test_invalid_daily_hours_rejected(intervals):
    with pytest.raises(ValueError, match="hours_invalid"):
        Academy(name="Test", daily_hours={"5": intervals}).validate()


def test_daily_hours_ui_and_receipt_review_localized(repo, app):
    for lang in ("en", "fr"):
        tr = Translator(lang)
        hours = DayHoursDialog(repo.academy(), tr)
        hours.days[5].open.setChecked(True)
        hours.save()
        assert hours.result() == QDialog.Accepted
        assert hours.academy.daily_hours["5"] == [["09:00", "14:00"]]
        hours.deleteLater()
        service = ManagerFinance(repo.db)
        report = service.report(1, 1500, "EUR", "2026-10-12")
        row = next(r for r in service.reports() if r["id"] == report)
        dialog = AllocationReview(row, service.allocation_plan(1, "EUR", 1500, "2026-10-12"), tr)
        assert not dialog.confirm.isEnabled()
        dialog.checked.setChecked(True)
        assert dialog.confirm.isEnabled()
        dialog.deleteLater()
        desk = ManagerDesk(repo, repo.academy(), tr, lambda: None)
        assert not desk.confirm.isEnabled()
        desk.tabs.setCurrentIndex(1)
        desk.receipts.selectRow(0)
        assert desk.confirm.isEnabled()
        desk.deleteLater()


def test_student_scoped_receipt_desk_keeps_target_without_selected_report(repo, app):
    desk = ManagerDesk(repo, repo.academy(), Translator("en"), lambda: None, student_id=2)
    assert [r["id"] for r in desk.account_rows] == [2]
    desk.tabs.setCurrentIndex(1)
    assert desk.selected_student() == 2
    assert desk.report_rows == []
    desk.deleteLater()


def test_schema12_migration_preserves_paid_allocations(repo, tmp_path):
    invoice_payment = Billing(repo.db).pay(1, 2500, "2026-10-12")
    db = repo.db
    db.connection.execute("DROP TABLE receipt_reports")
    db.connection.execute("PRAGMA user_version=12")
    db.connection.commit()
    path = tmp_path / "academy.sqlite3"
    db.close()
    upgraded = Database(path)
    repo.db = upgraded
    assert (
        upgraded.connection.execute("SELECT payment_id FROM allocations").fetchone()[0]
        == invoice_payment
    )
    assert upgraded.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    assert list(tmp_path.glob("*.pre-v14-*"))
    assert (
        json.loads(upgraded.connection.execute("SELECT payload FROM academy").fetchone()[0])["name"]
        == "Manager Test"
    )
