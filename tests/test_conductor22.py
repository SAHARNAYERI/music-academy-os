import sqlite3
from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QDialog

from academy_os.billing import Billing
from academy_os.class_lifecycle import ClassLifecycle, Trash
from academy_os.conductor import Conductor, timeline_phase
from academy_os.conductor_locale import MESSAGES
from academy_os.conductor_ui import ConductorPage
from academy_os.locale import Translator
from academy_os.manager_finance import ManagerFinance
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository

NOW = datetime(2026, 10, 19, 14)


@pytest.mark.parametrize(
    "prompt", ["What needs attention?", "Quels points sont à traiter ?", "چه کارهایی مانده؟"]
)
def test_copilot_attention_is_immediate_readonly_and_uses_real_reports(
    app, repo, prompt, monkeypatch
):
    from academy_os.assistant import ActionEngine
    from academy_os.assistant_ui import AssistantPage
    from academy_os.routine_chat import routine_chat

    ManagerFinance(repo.db).report(1, 3000, "EUR", "2026-10-19", reference="TRANSFER-22")
    before = repo.db.connection.total_changes
    actions = routine_chat(repo, prompt)
    assert actions == [dict(tool="daily_decisions", args={})]
    plan = ActionEngine(repo).preview(actions)
    assert not plan.writing and not plan.changes
    result = plan.results[0]["result"]
    assert result["pending"] == 1
    assert any(row["name"] == "Clara" and row["amount"] == 3000 for row in result["items"])
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    messages = []
    monkeypatch.setattr(page, "say", lambda value, **kwargs: messages.append(value))
    page.show_plan(plan)
    assert any("Clara" in message and "30" in message for message in messages)
    assert repo.db.connection.total_changes == before
    page.close()


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "conductor.db")
    repo = Repository(db)
    repo.save(Academy(name="North Studio", currency="EUR"), Theme(), "en")
    ops = ClassLifecycle(db)
    ops.save_entity("students", dict(name="Clara", lesson_fee=3000, fee_currency="EUR"))
    ops.save_entity("students", dict(name="Noah", lesson_fee=2000, fee_currency="EUR"))
    ops.save_entity("teachers", dict(name="Sarah"))
    yield repo
    db.close()


def lesson(repo, student=1, hour=10):
    return ClassLifecycle(repo.db).save_lesson(
        dict(
            student_id=student,
            teacher_id=1,
            starts=f"2026-10-19T{hour:02}:00:00",
            ends=f"2026-10-19T{hour + 1:02}:00:00",
        )
    )


def task(repo, key):
    return next(r for r in Conductor(repo).snapshot(NOW)["items"] if r["key"] == key)


def test_clock_never_records_attendance_or_charges(repo):
    lid = lesson(repo)
    before = repo.db.connection.total_changes
    snap = Conductor(repo).snapshot(NOW)
    assert snap["lessons"][0]["phase"] == "awaiting_confirmation"
    assert snap["review"] == 1
    assert repo.db.connection.total_changes == before
    assert not ClassLifecycle(repo.db).ledger()
    assert not repo.db.connection.execute("SELECT * FROM attendance").fetchall()
    assert task(repo, "conduct_review_class")["lesson_id"] == lid


def test_overrunning_started_class_requires_result(repo):
    lid = lesson(repo)
    ClassLifecycle(repo.db).change(lid, "started", 60, 3000, now=NOW - timedelta(hours=4))
    snap = Conductor(repo).snapshot(NOW)
    assert snap["review"] == 1
    assert snap["lessons"][0]["phase"] == "conduct_overrun"
    ClassLifecycle(repo.db).change(lid, "completed", 70, 3500, now=NOW)
    assert Conductor(repo).snapshot(NOW)["review"] == 0
    assert not any(
        r["key"] == "conduct_review_class" for r in Conductor(repo).snapshot(NOW)["items"]
    )


def test_received_but_unallocated_money_is_not_collected_twice(repo):
    bill = Billing(repo.db)
    plan = bill.add_plan("October", 10000, "EUR", 1)
    bill.enroll(1, plan, "2026-10-01")
    bill.generate("2026-10-01")
    service = ManagerFinance(repo.db)
    rid = service.report(1, 10000, "EUR", "2026-10-19")
    service.confirm(rid, allocate=False)
    snap = Conductor(repo).snapshot(NOW)
    assert snap["collect"] == 0
    assert not any(r["key"] == "conduct_collect" for r in snap["items"])
    assert task(repo, "conduct_allocate")["amount"] == 10000
    payment = next(r for r in service.ledger() if r["kind"] == "payment")
    service.allocate(payment["id"])
    assert not any(r["key"] == "conduct_allocate" for r in Conductor(repo).snapshot(NOW)["items"])


def test_future_dated_money_and_currency_do_not_pollute_today(repo):
    ops = ClassLifecycle(repo.db)
    ops.add_transaction(1, "charge", 5000, "EUR", "2026-10-19")
    ops.add_transaction(1, "payment", 5000, "EUR", "2026-10-20")
    ops.add_transaction(1, "charge", 99000, "USD", "2026-10-19")
    assert Conductor(repo).snapshot(NOW)["collect"] == 5000
    assert ManagerFinance(repo.db).accounts("EUR")[0]["balance"] == 0
    assert task(repo, "conduct_collect")["currency"] == "EUR"


def test_pending_receipt_never_settles_and_retains_own_currency(repo):
    service = ManagerFinance(repo.db)
    service.add_transaction(1, "charge", 5000, "EUR", "2026-10-19")
    rid = service.report(1, 10000, "JPY", "2026-10-19", reference="J-100")
    snap = Conductor(repo).snapshot(NOW)
    assert snap["collect"] == 5000 and snap["pending"] == 1
    item = task(repo, "conduct_receipt")
    assert (item["receipt_id"], item["currency"], item["reference"]) == (rid, "JPY", "J-100")


def test_deferral_is_personal_persistent_and_never_changes_business_data(repo):
    lesson(repo)
    service = Conductor(repo)
    item = task(repo, "conduct_review_class")
    before = ClassLifecycle(repo.db).lessons()
    service.attention(item, "snooze", NOW, minutes=60)
    assert next(r for r in service.snapshot(NOW)["items"] if r["task_key"] == item["task_key"])[
        "deferred"
    ]
    assert not next(
        r
        for r in service.snapshot(NOW + timedelta(minutes=61))["items"]
        if r["task_key"] == item["task_key"]
    )["deferred"]
    assert ClassLifecycle(repo.db).lessons() == before
    assert not ClassLifecycle(repo.db).ledger()
    repo.db.user = dict(username="another-manager", role="manager")
    assert not next(r for r in service.snapshot(NOW)["items"] if r["task_key"] == item["task_key"])[
        "deferred"
    ]
    repo.db.user = None
    reopened = Database(repo.db.directory / "conductor.db")
    try:
        assert next(
            r
            for r in Conductor(Repository(reopened)).snapshot(NOW)["items"]
            if r["task_key"] == item["task_key"]
        )["deferred"]
    finally:
        reopened.close()


def test_new_evidence_resurfaces_and_stale_cards_cannot_be_muted(repo):
    service = ManagerFinance(repo.db)
    rid = service.report(1, 4000, "EUR", "2026-10-19")
    conductor = Conductor(repo)
    old = task(repo, "conduct_receipt")
    conductor.attention(old, "dismiss", NOW, reason="Waiting for a bank statement")
    assert next(r for r in conductor.snapshot(NOW)["items"] if r["task_key"] == old["task_key"])[
        "deferred"
    ]
    service.report(1, 4500, "EUR", "2026-10-19", report_id=rid)
    assert not task(repo, "conduct_receipt")["deferred"]
    with pytest.raises(ValueError, match="plan_stale"):
        conductor.attention(old, "snooze", NOW)
    with pytest.raises(ValueError, match="reason_required"):
        conductor.attention(task(repo, "conduct_receipt"), "dismiss", NOW)


def test_pin_reset_and_readonly_permissions(repo):
    ManagerFinance(repo.db).report(1, 4000, "EUR", "2026-10-19")
    item = (
        task(repo, "missing_fee")
        if any(r["key"] == "missing_fee" for r in Conductor(repo).snapshot(NOW)["items"])
        else task(repo, "no_upcoming")
    )
    service = Conductor(repo)
    service.attention(item, "pin", NOW)
    assert service.snapshot(NOW)["items"][0]["task_key"] == item["task_key"]
    service.attention(item, "reset", NOW)
    repo.db.user = dict(username="viewer", role="viewer")
    repo.db.security_enabled = True
    repo.db.install_authorizer()
    try:
        assert service.snapshot(NOW)["pending"] == 1
        with pytest.raises(sqlite3.DatabaseError):
            service.attention(item, "pin", NOW)
    finally:
        repo.db.security_enabled = False
        repo.db.user = None
        repo.db.install_authorizer()


def test_trash_and_archive_do_not_create_collection_requests(repo):
    service = ManagerFinance(repo.db)
    service.report(1, 4000, "EUR", "2026-10-19")
    Trash(repo.db).put("students", 1)
    assert Conductor(repo).snapshot(NOW)["pending"] == 0


@pytest.mark.parametrize("language", ["en", "fr"])
def test_daily_workspace_filters_routes_and_profiles(app, repo, monkeypatch, language):
    monkeypatch.setattr("academy_os.conductor_ui.clock", lambda _: NOW)
    lid = lesson(repo)
    ManagerFinance(repo.db).report(1, 4000, "EUR", "2026-10-19", reference="BANK-ABC")
    tr = Translator(language)
    assert all(tr(key) for key in MESSAGES)
    page = ConductorPage(
        repo, repo.academy(), Theme(), tr, lambda: None, lambda _: None, lambda _: None
    )
    try:
        page.show()
        app.processEvents()
        assert page.agenda_rows[0]["id"] == lid
        page.choose_category("receipts")
        assert len(page.visible_items) == 1
        page.search.setText("BANK-ABC")
        assert page.visible_items[0]["key"] == "conduct_receipt"
        page.search.setText("not-a-match")
        assert not page.visible_items and not page.next_action.isEnabled()
        report_task = next(r for r in page.snapshot["items"] if r["key"] == "conduct_receipt")
        page.focus_decision(report_task["task_key"])
        assert page.selected_item()["receipt_id"] == report_task["receipt_id"]
        assert page.category.currentData() == "all" and not page.search.text()
        page.search.clear()
        page.choose_category("classes")
        assert all(r["category"] == "classes" for r in page.visible_items)
        routed = []
        monkeypatch.setattr(
            "academy_os.conductor_ui.ConductorPage.open_outcome",
            lambda self, identity=None: routed.append(identity),
        )
        page.act()
        assert routed == [lid]
        page.choose_category("receipts")
        opened = []
        monkeypatch.setattr(
            "academy_os.manager_ui.review_receipt_report", lambda *a, **k: opened.append((a, k))
        )
        page.act()
        assert opened[0][0][5] == 1
        page.service.attention(page.selected_item(), "snooze", NOW)
        page.refresh()
        assert not page.visible_items
        page.choose_category("deferred")
        assert len(page.visible_items) == 1
    finally:
        page.timer.stop()
        page.close()
        page.deleteLater()


def test_manager_modal_refreshes_parent_and_selects_exact_report(app, repo, monkeypatch):
    from PySide6.QtWidgets import QWidget

    from academy_os.manager_ui import open_manager_desk

    rid = ManagerFinance(repo.db).report(2, 4000, "EUR", "2026-10-19")
    calls = []

    class Parent(QWidget):
        def refresh(self):
            calls.append("refresh")

    def inspect(dialog):
        from academy_os.manager_ui import ManagerDesk

        desk = dialog.findChild(ManagerDesk)
        assert desk.selected_report()["id"] == rid
        assert desk.selected_student() == 2
        return QDialog.Rejected

    monkeypatch.setattr(QDialog, "exec", inspect)
    parent = Parent()
    open_manager_desk(
        parent, ClassLifecycle(repo.db), repo.academy(), Translator(), lambda: None, 2, rid
    )
    assert calls == ["refresh"]
    parent.close()


def test_schema13_upgrade_preserves_finance_and_adds_preferences(repo):
    lid = lesson(repo)
    ClassLifecycle(repo.db).change(lid, "completed", 60, 3000, now=NOW)
    dbpath = repo.db.directory / "conductor.db"
    repo.db.connection.execute("PRAGMA user_version=13")
    repo.db.connection.commit()
    upgraded = Database(dbpath)
    try:
        assert upgraded.connection.execute("PRAGMA user_version").fetchone()[0] == 14
        assert ClassLifecycle(upgraded).ledger()[0]["amount"] == 3000
        assert (
            upgraded.connection.execute("SELECT count(*) FROM decision_preferences").fetchone()[0]
            == 0
        )
        assert list(dbpath.parent.glob("*.pre-v14-*"))
        assert not upgraded.connection.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        upgraded.close()


def test_timeline_completion_requires_manager_state():
    row = dict(status="scheduled", starts="2026-10-19T10:00:00", ends="2026-10-19T11:00:00")
    assert timeline_phase(row, NOW) == "awaiting_confirmation"
    assert timeline_phase(dict(row, manager_state="completed"), NOW) == "finished"


def test_unallocated_receipt_for_class_is_not_a_new_collection(repo):
    lid = lesson(repo)
    service = ManagerFinance(repo.db)
    ClassLifecycle(repo.db).change(lid, "completed", 60, 3000, now=NOW)
    rid = service.report(1, 3000, "EUR", "2026-10-19")
    service.confirm(rid, allocate=False)
    assert Conductor(repo).snapshot(NOW)["collect"] == 0
    assert task(repo, "conduct_allocate")["student_id"] == 1


@pytest.mark.parametrize("state,bill", [("absent", True), ("excused", False)])
def test_absence_and_excused_outcomes_preserve_the_true_attendance(repo, state, bill):
    service = ClassLifecycle(repo.db)
    lid = lesson(repo)
    amount = service.change(lid, "completed", 60, 3000, bill=bill, now=NOW, attendance_state=state)
    assert amount == (3000 if bill else 0)
    assert service.lessons()[0]["attendance"] == state
    with pytest.raises(ValueError, match="correction_reason"):
        service.change(lid, "completed", 60, 3000, bill=bill, now=NOW, attendance_state="present")
    service.change(
        lid,
        "completed",
        60,
        3000,
        reason="Attendance corrected",
        bill=bill,
        now=NOW,
        attendance_state="present",
    )
    assert service.lessons()[0]["attendance"] == "present"


def test_old_class_fee_does_not_change_when_student_tariff_changes(repo):
    from academy_os.lesson_followup import LessonFollowup

    lid = lesson(repo)
    ops = ClassLifecycle(repo.db)
    ops.save_entity("students", dict(name="Clara", lesson_fee=9000, fee_currency="USD"), 1)
    service = LessonFollowup(repo.db)
    assert service.quote(lid, 60, "full")["amount"] == 3000
    assert service.quote(lid, 75, "extra")["amount"] == 750
    service.review(lid, 75, "present", "extra", repo.academy(), NOW)
    assert service.reviews()[0]["charged"] == 750


def test_compact_workspace_scrolls_without_overlapping_actions(app, repo, monkeypatch):
    monkeypatch.setattr("academy_os.conductor_ui.clock", lambda _: NOW)
    ManagerFinance(repo.db).report(1, 3000, "EUR", "2026-10-19")
    page = ConductorPage(
        repo, repo.academy(), Theme(), Translator(), lambda: None, lambda _: None, lambda _: None
    )
    try:
        page.resize(850, 620)
        page.show()
        app.processEvents()
        assert page.next_action.geometry().top() > page.explanation.geometry().bottom()
        assert page.count.geometry().bottom() < page.detail_title.geometry().top()
        repo.db.security_enabled = True
        repo.db.user = dict(username="read", role="viewer")
        page.enable_actions()
        assert not page.add_class.isEnabled() and not page.manage.isEnabled()
        assert page.next_action.isEnabled()
    finally:
        repo.db.security_enabled = False
        repo.db.user = None
        page.timer.stop()
        page.close()
        page.deleteLater()
