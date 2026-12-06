from datetime import date, datetime, timedelta

import pytest

from academy_os.agenda import WeeklyTimetable, daily_brief, live_state
from academy_os.agenda_ui import DailyDesk, WeeklyManager
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.operations_ui import LessonDialog, SchedulePage
from academy_os.storage import Database, Repository


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "academy.sqlite3")
    repo = Repository(db)
    repo.save(
        Academy(name="Agenda", working_days=list(range(7)), opens="08:00", closes="22:00"),
        Theme(),
        "en",
    )
    ops = Operations(db)
    teacher = ops.save_entity("teachers", dict(name="Sarah"))
    ops.save_entity(
        "students", dict(name="Clara", teacher_id=teacher, lesson_fee=2500, fee_currency="EUR")
    )
    ops.save_entity(
        "students", dict(name="Oliver", teacher_id=teacher, lesson_fee=2500, fee_currency="EUR")
    )
    yield repo
    db.close()


def values(student=1, hour=17, day="2026-01-05"):
    start = datetime.fromisoformat(day).replace(hour=hour)
    return dict(
        student_id=student,
        teacher_id=1,
        starts=start.isoformat(),
        ends=(start + timedelta(hours=1)).isoformat(),
    )


def test_weekly_rules_extend_idempotently_and_cancel_is_exception(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    rule = service.save_rule(values(), now=datetime(2026, 1, 5, 8))
    rows = service.lessons()
    assert len(rows) == 9 and all(r["kind"] == "weekly" for r in rows)
    service.cancel_lesson(rows[1]["id"])
    service.generate(date(2026, 1, 5), date(2026, 3, 30))
    count = len(service.lessons())
    service.generate(date(2026, 1, 5), date(2026, 3, 30))
    assert len(service.lessons()) == count == 13
    assert service.lessons()[1]["status"] == "cancelled"
    assert service.rules()[0]["id"] == rule
    assert all(datetime.fromisoformat(r["starts"]).weekday() == 0 for r in service.lessons())


def test_future_rule_edit_preserves_past_attendance_and_exceptions(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    rule = service.save_rule(values(), now=datetime(2026, 1, 5, 8))
    rows = service.lessons()
    service.mark_attendance(rows[0]["id"], "present")
    service.cancel_lesson(rows[1]["id"])
    service.save_lesson(
        dict(rows[2], starts="2026-01-20T16:00:00", ends="2026-01-20T17:00:00"), rows[2]["id"]
    )
    service.save_rule(values(hour=18, day="2026-01-12"), now=datetime(2026, 1, 6, 8), rule_id=rule)
    result = {r["id"]: r for r in service.lessons()}
    assert result[rows[0]["id"]]["attendance"] == "present"
    assert result[rows[1]["id"]]["status"] == "cancelled"
    assert result[rows[2]["id"]]["starts"] == "2026-01-20T16:00:00"
    assert (
        sum(
            r["status"] == "scheduled" and r["starts"] == "2026-01-19T18:00:00"
            for r in result.values()
        )
        == 0
    )
    assert any(
        r["status"] == "scheduled" and r["starts"] == "2026-01-26T18:00:00" for r in result.values()
    )


def test_rule_conflict_rolls_back_all_changes_and_journal(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    rule = service.save_rule(values(), now=datetime(2026, 1, 5, 8))
    service.save_rule(values(student=2, hour=18), now=datetime(2026, 1, 5, 8))
    before = service.lessons()
    revision = repo.db.connection.execute("SELECT MAX(id) FROM audit_events").fetchone()[0]
    with pytest.raises(ValueError, match="lesson_conflict"):
        service.save_rule(
            values(hour=18, day="2026-01-12"), now=datetime(2026, 1, 6, 8), rule_id=rule
        )
    assert service.lessons() == before
    assert repo.db.connection.execute("SELECT MAX(id) FROM audit_events").fetchone()[0] == revision


def test_pause_keeps_past_and_never_recreates_future(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    rule = service.save_rule(values(), now=datetime(2026, 1, 5, 8))
    service.pause(rule, datetime(2026, 1, 6))
    service.generate(date(2026, 1, 6), date(2026, 5, 1))
    assert sum(r["status"] == "scheduled" for r in service.lessons()) == 1
    assert not service.rules()[0]["active"]


def test_makeup_link_is_unique_and_has_no_automatic_charge(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    original = service.save_lesson(values())
    with pytest.raises(ValueError, match="makeup_invalid"):
        service.makeup(original, values(day="2026-01-06"))
    service.cancel_lesson(original)
    replacement = service.makeup(original, values(day="2026-01-06"))
    row = next(r for r in service.lessons() if r["id"] == replacement)
    assert row["kind"] == "makeup" and row["replaces_id"] == original
    with pytest.raises(ValueError, match="makeup_exists"):
        service.makeup(original, values(day="2026-01-07"))
    assert not service.ledger()
    service.cancel_lesson(replacement)
    assert service.makeup(original, values(day="2026-01-07"))


@pytest.mark.parametrize(
    "now,state",
    [
        (datetime(2026, 1, 5, 16, 59), "not_started"),
        (datetime(2026, 1, 5, 17), "in_progress"),
        (datetime(2026, 1, 5, 17, 59), "in_progress"),
        (datetime(2026, 1, 5, 18), "awaiting_confirmation"),
    ],
)
def test_clock_boundaries_do_not_invent_attendance(repo, now, state):
    ops = Operations(repo.db)
    ops.save_lesson(values())
    lesson = ops.lessons()[0]
    assert live_state(lesson, now) == state
    suggestions = daily_brief(repo.db, repo.academy(), now)
    assert any(r["key"] == "attendance_needed" for r in suggestions) == (
        state in ("finished", "awaiting_confirmation")
    )
    assert ops.lessons()[0]["attendance"] == "pending"


def test_suggestions_use_remaining_invoices_and_resolve_after_actions(repo):
    billing = Billing(repo.db)
    plan = billing.add_plan("Monthly", 20000, "EUR", 1)
    billing.enroll(1, plan, "2026-01-01")
    billing.generate("2026-01-05")
    invoice = billing.invoices("2026-01-05")[0]
    billing.pay(invoice["id"], 5000, "2026-01-02")
    now = datetime(2026, 1, 5, 19)
    ops = Operations(repo.db)
    lid = ops.save_lesson(values())
    items = daily_brief(repo.db, repo.academy(), now)
    due = [r for r in items if r["key"] == "collect_invoice"]
    assert len(due) == 1 and due[0]["amount"] == 15000
    assert not any(r["key"] == "collect_balance" and r["student_id"] == 1 for r in items)
    ops.mark_attendance(lid, "present")
    billing.pay(invoice["id"], 15000, "2026-01-05")
    items = daily_brief(repo.db, repo.academy(), now)
    assert not any(
        r["key"] in ("attendance_needed", "collect_invoice", "collect_balance") for r in items
    )


def test_manual_future_and_cancelled_classes_not_due_for_attendance(repo):
    ops = Operations(repo.db)
    lid = ops.save_lesson(values())
    ops.cancel_lesson(lid)
    ops.save_lesson(values(day="2026-01-06"))
    items = daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 19))
    assert not any(r["key"] == "attendance_needed" for r in items)
    assert any(r["key"] == "makeup_needed" for r in items)


def test_long_duration_review_and_future_end_date(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    vals = values()
    vals["ends"] = "2026-01-05T18:30:00"
    vals["until_date"] = "2026-01-19"
    service.save_rule(vals, now=datetime(2026, 1, 5, 8))
    assert len(service.lessons()) == 3
    items = daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 19))
    long = [r for r in items if r["key"] == "longer_lesson"]
    assert long[0]["minutes"] == 90 and long[0]["usual"] == 60
    assert not service.ledger()


def test_ui_weekly_manual_live_status_and_suggestions(app, repo, monkeypatch):
    from academy_os import agenda

    now = datetime(2026, 1, 5, 19)
    monkeypatch.setattr(agenda, "clock", lambda academy: now)
    ops = Operations(repo.db)
    dialog = LessonDialog(
        ops, repo.academy(), Translator(), student_id=1, day="2026-01-05", weekly=True
    )
    dialog.save()
    assert WeeklyTimetable(repo.db, repo.academy()).rules()
    page = SchedulePage(ops, repo.academy(), Translator(), lambda: None)
    page.date.setDate(__import__("PySide6.QtCore", fromlist=["QDate"]).QDate(2026, 1, 5))
    page.refresh()
    assert page.table.item(0, 4).text() == Translator()("awaiting_confirmation")
    assert page.rows[0]["attendance"] == "pending"
    manager = WeeklyManager(ops, repo.academy(), Translator(), lambda: None)
    assert manager.table.rowCount() == 1
    desk = DailyDesk(ops, repo.academy(), repo.theme(), Translator(), lambda: None, lambda _: None)
    assert any(r["key"] == "attendance_needed" for r in daily_brief(repo.db, repo.academy(), now))
    desk.attendance(dict(lesson_id=page.rows[0]["id"]), "present")
    assert ops.lessons()[0]["attendance"] == "present"
    page.live_timer.stop()
    desk.close()
    manager.close()
    dialog.close()


def test_viewer_cannot_generate_weekly_occurrences(repo):
    from academy_os.accounts import Accounts

    service = WeeklyTimetable(repo.db, repo.academy())
    service.save_rule(values(), now=datetime(2026, 1, 5, 8))
    accounts = Accounts(repo.db)
    accounts.create("owner", "123456", "owner")
    accounts.login("owner", "123456")
    accounts.create("viewer", "654321", "viewer")
    accounts.login("viewer", "654321")
    import sqlite3

    with pytest.raises(sqlite3.DatabaseError):
        service.generate(date(2026, 3, 1), date(2026, 4, 1))


def test_copilot_weekly_rule_is_reviewed_before_any_commit(repo):
    from academy_os.agenda import clock
    from academy_os.assistant import ActionEngine

    now = clock(repo.academy())
    first = now.date() + timedelta(days=7)
    engine = ActionEngine(repo)
    plan = engine.preview(
        [
            dict(
                tool="create_weekly_rule",
                args=dict(
                    student_id=1, teacher_id=1, starts=first.isoformat() + "T17:00:00", minutes=60
                ),
            )
        ]
    )
    assert plan.writing and any(r["entity"] == "weekly_rules" for r in plan.changes)
    assert not WeeklyTimetable(repo.db, repo.academy()).rules()
    engine.apply(plan.token)
    assert len(WeeklyTimetable(repo.db, repo.academy()).rules()) == 1


def test_v9_upgrade_preserves_identity_lessons_and_safety_snapshot(repo):
    path = repo.db.directory / "old.sqlite3"
    import sqlite3

    connection = sqlite3.connect(path)
    repo.db.connection.backup(connection)
    connection.execute("DROP TABLE weekly_occurrences")
    connection.execute("DROP TABLE weekly_rules")
    for op in ("insert", "update", "delete"):
        connection.execute("DROP TRIGGER audit_lessons_" + op)
    connection.execute("DROP INDEX lesson_makeup_once")
    connection.execute("ALTER TABLE lessons DROP COLUMN replaces_id")
    connection.execute("ALTER TABLE lessons DROP COLUMN kind")
    connection.execute("PRAGMA user_version=9")
    connection.commit()
    connection.close()
    upgraded = Database(path)
    assert Repository(upgraded).academy().name == "Agenda"
    assert Operations(upgraded).entities("students")[0]["name"] == "Clara"
    assert upgraded.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    assert list(repo.db.directory.glob("old.sqlite3.pre-v14-*"))
    assert upgraded.connection.execute("PRAGMA foreign_key_check").fetchall() == []
    upgraded.close()


def test_explicit_model_registration_fee_is_constrained_to_user_value(repo):
    from academy_os.assistant import ActionEngine
    from academy_os.bundled_ai import constrain_names, planning_schema, request_catalog

    prompt = "Register a new student named Clara Dupont for Piano with a lesson fee of 25 EUR"
    schema = planning_schema(request_catalog(prompt, ActionEngine(repo).catalog()))
    constrain_names(schema, prompt)
    properties = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"][0]["properties"][
        "args"
    ]["properties"]
    assert properties["name"] == dict(const="Clara Dupont")
    assert properties["lesson_fee"] == dict(const="25")
    assert properties["fee_currency"] == dict(const="EUR")
