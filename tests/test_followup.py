from datetime import datetime

import pytest
import test_agenda
from PySide6.QtCore import Qt
from test_agenda import values

from academy_os.agenda import WeeklyTimetable, daily_brief
from academy_os.assistant import ActionEngine
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.experience import finance_view
from academy_os.followup_ui import LessonReviewDialog, StudentWeekDialog
from academy_os.lesson_followup import LessonFollowup, configure_monthly, save_student_week
from academy_os.locale import Translator
from academy_os.operations_ui import FinancePage, SchedulePage
from academy_os.student_workspace import StudentWorkspace

repo = test_agenda.repo


def test_multiple_student_weekdays_edit_and_rollback(repo):
    now = datetime(2026, 1, 5, 8)
    slots = [dict(weekday=0, time="17:00", minutes=60), dict(weekday=2, time="18:00", minutes=45)]
    save_student_week(repo.db, repo.academy(), 1, slots, 1, now=now)
    service = WeeklyTimetable(repo.db, repo.academy())
    assert len(service.rules()) == 2 and len(service.lessons()) == 17
    assert sum(datetime.fromisoformat(r["starts"]).weekday() == 0 for r in service.lessons()) == 9
    first = service.lessons()[0]
    service.mark_attendance(first["id"], "present")
    save_student_week(
        repo.db,
        repo.academy(),
        1,
        [dict(weekday=0, time="19:00", minutes=60)],
        1,
        now=datetime(2026, 1, 8, 8),
    )
    assert next(r for r in service.lessons() if r["id"] == first["id"])["attendance"] == "present"
    assert [r["time"] for r in service.rules() if r["active"]] == ["19:00"]
    assert all(
        r["status"] == "cancelled"
        for r in service.lessons()
        if r["starts"] > "2026-01-08" and datetime.fromisoformat(r["starts"]).weekday() == 2
    )
    service.save_lesson(values(student=2, hour=16, day="2026-01-09"))
    before = service.rules()
    with pytest.raises(ValueError, match="lesson_conflict"):
        save_student_week(
            repo.db,
            repo.academy(),
            1,
            [dict(weekday=4, time="16:00", minutes=60)],
            1,
            now=datetime(2026, 1, 8, 8),
        )
    assert service.rules() == before


def test_review_is_explicit_idempotent_and_tracks_actual_hours(repo):
    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9))
    now = datetime(2026, 1, 5, 11)
    assert service.review(lid, 75, "present", "none", repo.academy(), now) == 0
    assert service.ledger() == []
    assert service.review(lid, 75, "present", "extra", repo.academy(), now) == 625
    service.review(lid, 75, "present", "extra", repo.academy(), now)
    assert len(service.ledger()) == 1
    assert finance_view(repo.db, "EUR", "2026-01-05")["hours"] == 1.25
    service.review(lid, 90, "present", "extra", repo.academy(), now)
    assert (
        len(service.ledger()) == 2
        and sum(r["amount"] for r in service.ledger() if not r["voided"]) == 1250
    )
    assert service.reviews()[0]["actual_minutes"] == 90
    assert service.rows("SELECT * FROM audit_events WHERE entity='lesson_reviews'")


def test_overtime_is_relative_to_this_class_not_standard_fee_duration(repo):
    service = LessonFollowup(repo.db)
    lesson = values(hour=9)
    lesson["ends"] = "2026-01-05T09:45:00"
    lid = service.save_lesson(lesson)
    assert service.quote(lid, 45, "extra")["amount"] == 0
    assert service.quote(lid, 60, "extra")["amount"] == 625


def test_session_payment_partial_exact_and_correction_guard(repo):
    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9))
    now = datetime(2026, 1, 5, 11)
    service.review(lid, 60, "present", "full", repo.academy(), now)
    payment = service.pay_lesson(lid, 1000, "cash", repo.academy(), "2026-01-05")
    assert service.reviews()[0]["remaining"] == 1500
    with pytest.raises(ValueError, match="review_paid_change"):
        service.review(lid, 15, "present", "full", repo.academy(), now)
    with pytest.raises(ValueError):
        service.pay_lesson(lid, 2000, "cash", repo.academy(), "2026-01-05")
    assert len(service.ledger()) == 2
    service.pay_lesson(lid, 1500, "card", repo.academy(), "2026-01-05")
    assert service.reviews()[0]["remaining"] == 0
    service.void_transaction(payment, "Correct payment")
    assert service.reviews()[0]["remaining"] == 1000


def test_review_rejects_unfinished_or_cancelled(repo):
    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9))
    with pytest.raises(ValueError, match="review_not_finished"):
        service.review(lid, 60, "present", "full", repo.academy(), datetime(2026, 1, 5, 9, 30))
    service.cancel_lesson(lid)
    with pytest.raises(ValueError):
        service.review(lid, 60, "present", "none", repo.academy(), datetime(2026, 1, 5, 11))
    assert service.reviews() == [] and service.ledger() == []


def test_monthly_reminder_is_named_and_can_be_completed(repo):
    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9, day="2026-01-26"))
    now = datetime(2026, 1, 26, 11)
    items = daily_brief(repo.db, repo.academy(), now)
    reminder = next(r for r in items if r["key"] == "month_close")
    assert reminder["name"] == "Clara" and reminder["lesson_id"] == lid
    service.review(lid, 60, "present", "none", repo.academy(), now)
    assert not any(
        r["key"] == "lesson_review_needed" for r in daily_brief(repo.db, repo.academy(), now)
    )
    service.confirm_month(lid)
    assert not any(r["key"] == "month_close" for r in daily_brief(repo.db, repo.academy(), now))


def test_monthly_same_amount_and_change_preserves_existing_invoices(repo):
    billing = Billing(repo.db)
    configure_monthly(repo.db, repo.academy(), 1, 3000, "2026-01-01")
    billing.generate("2026-01-01")
    configure_monthly(repo.db, repo.academy(), 1, 4000, "2026-02-01")
    billing.generate("2026-03-01")
    assert [r["amount"] for r in billing.invoices("2026-03-01")] == [3000, 4000, 4000]
    assert len([e for e in billing.enrollments() if e["status"] == "active"]) == 1


def test_student_profile_weekly_and_explicit_session_finance_ui(app, repo):
    ops = Operations(repo.db)
    lid = ops.save_lesson(values(hour=9))
    service = LessonFollowup(repo.db)
    service.review(lid, 60, "present", "full", repo.academy(), datetime(2026, 1, 5, 11))
    dialog = StudentWorkspace(ops, repo.academy(), repo.theme(), Translator("en"), lambda: None, 1)
    from PySide6.QtCore import QDate

    dialog.month.setDate(QDate(2026, 1, 1))
    assert len(dialog.review_rows) == 1 and "1 unpaid" in dialog.session_summary.text()
    week = StudentWeekDialog(ops, repo.academy(), Translator("fr"), lambda: None, 1)
    assert len(week.fields) == 7
    review = LessonReviewDialog(ops, repo.academy(), Translator("en"), lambda: None, lid)
    assert review.minutes.value() == 60
    assert review.state.currentData() == "completed" and review.bill.isChecked()
    for widget in (review, week, dialog):
        widget.close()


def test_name_links_carry_identity_not_name_guessing(app, repo):
    ops = Operations(repo.db)
    ops.save_lesson(values())
    ops.add_transaction(1, "payment", 2500, "EUR", "2026-01-05")
    schedule = SchedulePage(ops, repo.academy(), Translator("en"), lambda: None)
    from PySide6.QtCore import QDate

    schedule.date.setDate(QDate(2026, 1, 5))
    assert schedule.table.item(0, 1).data(Qt.UserRole + 1) == 1
    finance = FinancePage(ops, repo.academy(), Translator("en"), lambda: None)
    finance.month.setDate(QDate(2026, 1, 5))
    assert finance.table.item(0, 1).data(Qt.UserRole + 1) == 1
    schedule.live_timer.stop()
    schedule.close()
    finance.close()


def test_copilot_review_plan_does_not_charge_before_apply(repo):
    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9))
    engine = ActionEngine(repo, ["dashboard"])
    plan = engine.preview(
        [
            dict(
                tool="review_class",
                args=dict(lesson_id=lid, actual_minutes=75, charge_mode="extra"),
            )
        ]
    )
    assert service.ledger() == []
    engine.apply(plan.token)
    assert service.reviews()[0]["charged"] == 625


def test_copilot_session_payment_and_counts_are_exact(repo):
    from academy_os.routine_chat import routine_chat

    service = LessonFollowup(repo.db)
    lid = service.save_lesson(values(hour=9))
    service.review(lid, 60, "present", "full", repo.academy(), datetime(2026, 1, 5, 11))
    engine = ActionEngine(repo, ["dashboard"])
    plan = engine.preview(
        [dict(tool="session_payment", args=dict(lesson_id=lid, amount="25", occurred="2026-01-05"))]
    )
    assert service.reviews()[0]["paid"] == 0
    engine.apply(plan.token)
    assert service.reviews()[0]["remaining"] == 0
    actions = routine_chat(repo, "Show paid sessions for Clara")
    assert actions == [dict(tool="session_payment_summary", args=dict(student_id=1))]
    result = engine.preview(actions).results[0]["result"]
    assert result["paid_sessions"] == 1 and result["unpaid_sessions"] == 0


def test_v10_migration_preserves_student_schedule_and_money(repo, tmp_path):
    import sqlite3

    from academy_os.storage import Database

    ops = Operations(repo.db)
    lid = ops.save_lesson(values(hour=9))
    ops.add_transaction(1, "payment", 2500, "EUR", "2026-01-05")
    path = tmp_path / "old-v10.sqlite3"
    old = sqlite3.connect(path)
    repo.db.connection.backup(old)
    for name in ("lesson_payments", "lesson_reviews", "month_checklists"):
        old.execute("DROP TABLE " + name)
    old.execute("PRAGMA user_version=10")
    old.commit()
    old.close()
    migrated = Database(path)
    assert migrated.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    service = LessonFollowup(migrated)
    assert service.lessons()[0]["id"] == lid and service.ledger()[0]["amount"] == 2500
    assert service.entity("students", 1)["name"] == "Clara"
    assert service.reviews() == [] and list(tmp_path.glob("old-v10.sqlite3.pre-v14-*"))
    service.review(lid, 75, "present", "extra", repo.academy(), datetime(2026, 1, 5, 11))
    assert service.rows("SELECT * FROM audit_events WHERE entity='lesson_reviews'")
    migrated.close()


def test_todays_suggestions_precede_old_review_backlog(repo):
    service = LessonFollowup(repo.db)
    old = service.save_lesson(values(hour=9, day="2026-01-04"))
    service.mark_attendance(old, "present")
    current = service.save_lesson(values(hour=9))
    items = daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 11))
    current_index = next(i for i, r in enumerate(items) if r.get("lesson_id") == current)
    old_index = next(i for i, r in enumerate(items) if r.get("lesson_id") == old)
    assert current_index < old_index
