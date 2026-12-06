from datetime import datetime, timedelta

import pytest
import test_agenda
from test_agenda import values

from academy_os import bundled_ai
from academy_os.agenda import daily_brief, move_from_calendar
from academy_os.assistant import ActionEngine
from academy_os.business import Operations
from academy_os.intake_ui import IntakeDialog
from academy_os.lesson_followup import LessonFollowup
from academy_os.locale import Translator
from academy_os.routine_chat import routine_chat
from academy_os.scheduling import Scheduling
from academy_os.transfer import SmartImport
from academy_os.ui import PRESETS, MainWindow
from academy_os.workflow import (
    DEFAULT_RULES,
    cancel_quote,
    close_mode,
    insights,
    policy_cancel,
    reversible_run,
    save_rules,
    save_teacher_absence,
    undo_run,
)
from academy_os.workflow_ui import (
    CloseoutDialog,
    HistoryDialog,
    InsightsDialog,
    MoveDialog,
    PreferencesDialog,
    RulesDialog,
    TeacherAvailabilityDialog,
)

repo = test_agenda.repo


def test_rules_explicit_defaults_and_validation(repo):
    assert close_mode(repo, "present") == "extra"
    assert close_mode(repo, "absent") == "none"
    save_rules(repo, DEFAULT_RULES | dict(billing="per_class", absence="charge"))
    assert close_mode(repo, "present") == "full" and close_mode(repo, "absent") == "full"
    assert close_mode(repo, "excused") == "none"
    with pytest.raises(ValueError):
        save_rules(repo, DEFAULT_RULES | dict(notice_hours=-1))


def test_closeout_atomic_review_then_apply_and_no_duplicate(repo):
    ops = LessonFollowup(repo.db)
    first, second = ops.save_lesson(values(hour=9)), ops.save_lesson(values(student=2, hour=10))
    engine = ActionEngine(repo)
    requests = [
        dict(lesson_id=first, actual_minutes=75, state="present"),
        dict(lesson_id=second, actual_minutes=60, state="present"),
    ]
    plan = engine.preview([dict(tool="close_classes", args=dict(reviews=requests))])
    assert ops.reviews() == []
    assert [r["amount"] for r in plan.results[0]["result"]] == [625, 0]
    engine.apply(plan.token)
    assert len(ops.reviews()) == 2 and len(ops.ledger()) == 1
    again = engine.preview([dict(tool="close_classes", args=dict(reviews=requests))])
    engine.apply(again.token)
    assert len(ops.ledger()) == 1
    with pytest.raises(ValueError):
        engine.preview([dict(tool="close_classes", args=dict(reviews=requests + [requests[0]]))])


def test_closeout_failure_rolls_back_every_row(repo):
    ops = LessonFollowup(repo.db)
    lid = ops.save_lesson(values(hour=9))
    with pytest.raises(ValueError):
        ActionEngine(repo).preview(
            [
                dict(
                    tool="close_classes",
                    args=dict(
                        reviews=[
                            dict(lesson_id=lid, actual_minutes=75, state="present"),
                            dict(lesson_id=99999, actual_minutes=60, state="present"),
                        ]
                    ),
                )
            ]
        )
    assert not ops.reviews() and not ops.ledger()


def test_cancel_notice_boundary_and_preview_one_charge(repo):
    now = datetime(2026, 1, 5, 8)
    ops = Operations(repo.db)
    lid = ops.save_lesson(values(hour=9))
    save_rules(repo, DEFAULT_RULES | dict(late_cancel="charge"))
    assert cancel_quote(repo, lid, now)["amount"] == 2500
    assert not cancel_quote(repo, lid, now - timedelta(hours=23))["late"]
    with pytest.raises(ValueError):
        policy_cancel(repo, lid, "")


def test_history_undo_reversible_action_and_stale_guard(repo):
    engine = ActionEngine(repo)
    plan = engine.preview([dict(tool="create_student", args=dict(name="New student"))])
    engine.apply(plan.token)
    assert reversible_run(repo, plan.token)
    undo_run(repo, plan.token)
    assert not Operations(repo.db).entities("students", "New student")
    assert Operations(repo.db).rows("SELECT * FROM audit_events WHERE operation='DELETE'")
    with pytest.raises(ValueError):
        undo_run(repo, plan.token)
    plan = engine.preview([dict(tool="create_student", args=dict(name="Keep student"))])
    engine.apply(plan.token)
    Operations(repo.db).save_entity("rooms", dict(name="New room"))
    with pytest.raises(ValueError):
        undo_run(repo, plan.token)
    assert Operations(repo.db).entities("students", "Keep student")


def test_history_financial_actions_are_not_undone(repo):
    engine = ActionEngine(repo)
    plan = engine.preview(
        [dict(tool="payment", args=dict(student_id=1, amount="25", occurred="2026-01-05"))]
    )
    engine.apply(plan.token)
    with pytest.raises(ValueError, match="undo_unavailable"):
        undo_run(repo, plan.token)
    assert Operations(repo.db).ledger()[0]["amount"] == 2500


def test_import_issues_isolated_and_valid_rows_explicit(repo):
    importer = SmartImport(repo)
    headers = ["Name", "Lesson fee", "Currency"]
    data = [["Alice", "25", "EUR"], ["Bob", "20", "USD"], ["Carol", "30", "EUR"]]
    token, results, issues = importer.inspect(
        headers, data, {0: "name", 1: "lesson_fee", 2: "currency"}
    )
    assert [r["name"] for r in results] == ["Alice", "Carol"]
    assert issues[0]["row"] == 3 and issues[0]["code"] == "import_currency"
    assert not Operations(repo.db).entities("students", "Alice")
    importer.apply(token)
    assert Operations(repo.db).entities("students", "Alice")
    assert not Operations(repo.db).entities("students", "Bob")
    undo_run(repo, token)
    assert not Operations(repo.db).entities("students", "Carol")


def test_import_duplicate_payment_row_cannot_keep_profile_edits(repo):
    importer = SmartImport(repo)
    data = [
        ["Alice", "25", "2026-01-05"],
        ["Alice", "25", "2026-01-05"],
        ["Carol", "30", "2026-01-05"],
    ]
    token, results, issues = importer.inspect(
        ["Name", "Amount", "Date"], data, {0: "name", 1: "amount", 2: "date"}
    )
    assert len(results) == 2 and issues[0]["code"] == "import_payment_duplicate"
    importer.apply(token)
    assert len(Operations(repo.db).ledger()) == 2
    with pytest.raises(ValueError):
        undo_run(repo, token)


def test_teacher_absence_changes_suggestions_and_available_moves(repo):
    ops = Operations(repo.db)
    lid = ops.save_lesson(values(day="2026-01-07"))
    save_teacher_absence(repo, 1, "2026-01-07", "2026-01-07", "Travel")
    assert any(
        r["key"] == "teacher_away" and r["lesson_id"] == lid
        for r in daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 8))
    )
    slots = Scheduling(repo.db, repo.academy()).slots(1, 1, "2026-01-07", 60)
    assert slots and all(r["starts"][:10] != "2026-01-07" for r in slots)
    with pytest.raises(ValueError, match="teacher_move_blocked"):
        move_from_calendar(
            repo.db, repo.academy(), lid, "2026-01-07T19:00:00", now=datetime(2026, 1, 5, 8)
        )
    assert ops.lessons()[0]["status"] == "scheduled"


def test_insights_and_deterministic_shortcuts(repo):
    ops = Operations(repo.db)
    now = datetime(2026, 1, 20, 12)
    for day in ("2026-01-05", "2026-01-12"):
        lid = ops.save_lesson(values(day=day))
        ops.mark_attendance(lid, "absent")
    assert any(r["key"] == "insight_absent" and r["count"] == 2 for r in insights(repo, now))
    assert routine_chat(repo, "Show suggestions") == [dict(tool="academy_signals", args={})]
    schema = bundled_ai.planning_schema(ActionEngine(repo).catalog())
    assert schema


def test_native_new_workflows_and_partial_confirmation(app, repo):
    tr = Translator("fr")
    ops = Operations(repo.db)
    lid = ops.save_lesson(values(hour=9))
    dialogs = [
        RulesDialog(repo, tr, lambda: None),
        CloseoutDialog(repo, tr, lambda: None),
        HistoryDialog(repo, tr, lambda: None),
        InsightsDialog(repo, tr, lambda: None),
        PreferencesDialog(repo, tr, lambda: None),
        TeacherAvailabilityDialog(repo, tr, lambda: None),
        MoveDialog(ops, repo.academy(), tr, lambda: None, ops.lessons()[0]),
    ]
    from PySide6.QtCore import QDate

    dialogs[1].date.setDate(QDate(2026, 1, 5))
    assert dialogs[1].rows[0]["id"] == lid
    intake = IntakeDialog(None, repo, tr, lambda: None)
    intake.set_rows(
        ["Name", "Lesson fee", "Currency"], [["Alice", "25", "EUR"], ["Bob", "20", "USD"]]
    )
    intake.review()
    assert intake.issues.rowCount() == 1 and not intake.confirm_button.isEnabled()
    intake.commit()
    assert not ops.entities("students", "Alice")
    intake.partial.setChecked(True)
    assert intake.confirm_button.isEnabled()
    for dialog in dialogs + [intake]:
        dialog.close()


def test_visible_refresh_and_lazy_hidden_refresh(app, repo):
    window = MainWindow(repo)
    student_page = window.operation_pages["students"]
    called = []
    original = student_page.refresh
    student_page.refresh = lambda: (called.append(True), original())
    window.refresh_operations()
    assert not called and student_page.needs_refresh
    window.navigate("students")
    assert called and not student_page.needs_refresh
    assert window.operation_pages["dashboard"].wave.parent() is not None
    for name in ("Focus Frost", "Midnight Studio"):
        PRESETS[name].validate()
    window.close()


def test_cancel_applied_once_and_preserves_financial_audit(repo):
    from academy_os.agenda import clock

    now = clock(repo.academy())
    day = (now + timedelta(days=2)).date().isoformat()
    lid = Operations(repo.db).save_lesson(values(day=day, hour=9))
    save_rules(repo, DEFAULT_RULES | dict(late_cancel="charge", notice_hours=168))
    engine = ActionEngine(repo)
    plan = engine.preview(
        [dict(tool="policy_cancel", args=dict(lesson_id=lid, reason="Late notice"))]
    )
    assert not Operations(repo.db).ledger()
    engine.apply(plan.token)
    assert Operations(repo.db).ledger()[0]["amount"] == 2500
    assert Operations(repo.db).lessons()[0]["status"] == "cancelled"
    with pytest.raises(ValueError):
        engine.preview([dict(tool="policy_cancel", args=dict(lesson_id=lid, reason="Again"))])
    assert len(Operations(repo.db).ledger()) == 1


def test_viewer_cannot_change_rules_or_undo_owner_actions(repo):
    import sqlite3

    from academy_os.accounts import Accounts

    accounts = Accounts(repo.db)
    accounts.create("owner", "owner-password", "owner")
    accounts.login("owner", "owner-password")
    accounts.create("viewer", "viewer-password", "viewer")
    engine = ActionEngine(repo)
    plan = engine.preview([dict(tool="create_student", args=dict(name="Owner student"))])
    engine.apply(plan.token)
    accounts.login("viewer", "viewer-password")
    with pytest.raises(sqlite3.DatabaseError):
        save_rules(repo, DEFAULT_RULES)
    with pytest.raises(ValueError):
        undo_run(repo, plan.token)
    assert Operations(repo.db).entities("students", "Owner student")


def test_background_file_read_returns_to_native_ui(app, repo, tmp_path):
    from PySide6.QtTest import QTest

    path = tmp_path / "students.csv"
    path.write_text("Name,Instrument\nAlice Martin,Piano\nNoah Kim,Guitar\n", encoding="utf-8")
    dialog = IntakeDialog(None, repo, Translator(), lambda: None)
    dialog.load_file(path)
    for _ in range(100):
        QTest.qWait(20)
        if dialog.reader is None:
            break
    assert dialog.reader is None and dialog.grid.rowCount() == 2
    assert dialog.stack.isEnabled() and not Operations(repo.db).entities("students", "Alice Martin")
    dialog.close()


def test_suggest_slots_skips_elapsed_times_before_limit(repo):
    academy = repo.academy()
    slots = Scheduling(repo.db, academy).slots(
        1, 1, "2026-01-05", 60, not_before="2026-01-05T18:00:00"
    )
    assert slots
    assert all(row["starts"] > "2026-01-05T18:00:00" for row in slots)
