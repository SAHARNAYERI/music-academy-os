from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from PySide6.QtCore import QDate

from academy_os.assistant import ActionEngine
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.experience import finance_view, student_month
from academy_os.intake_ui import IntakeDialog
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.operations_ui import LessonDialog
from academy_os.routine_chat import routine_chat
from academy_os.storage import Database, Repository
from academy_os.student_workspace import StudentWorkspace
from academy_os.transfer import read_rows
from academy_os.ui import MainWindow


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Experience", working_days=list(range(7))), Theme(), "en")
    ops = Operations(db)
    tid = ops.save_entity("teachers", dict(name="Sarah Kim"))
    sid = ops.save_entity(
        "students",
        dict(
            name="Oliver Bennett",
            teacher_id=tid,
            lesson_fee=2500,
            fee_currency="EUR",
            duration_minutes=45,
            purchased_sessions=8,
        ),
    )
    for day, state in (
        ("2026-09-30", "present"),
        ("2026-10-01", "present"),
        ("2026-10-02", "absent"),
        ("2026-10-03", "excused"),
        ("2026-10-04", "pending"),
    ):
        lid = ops.save_lesson(
            dict(student_id=sid, teacher_id=tid, starts=day + "T10:00:00", ends=day + "T10:45:00")
        )
        ops.mark_attendance(lid, state)
    lid = ops.save_lesson(
        dict(
            student_id=sid, teacher_id=tid, starts="2026-10-05T10:00:00", ends="2026-10-05T10:45:00"
        )
    )
    ops.cancel_lesson(lid)
    yield repo
    db.close()


def test_month_preserves_invoice_allocation_and_voids(repo):
    billing = Billing(repo.db)
    plan = billing.add_plan("Monthly", 20000, "EUR", 1)
    billing.enroll(1, plan, "2026-10-01")
    billing.generate("2026-10-07")
    invoice = billing.invoices("2026-10-07")[0]
    billing.pay(invoice["id"], 5000, "2026-10-02", "card")
    ops = Operations(repo.db)
    other = ops.add_transaction(1, "payment", 1000, "EUR", "2026-10-03")
    ops.void_transaction(other, "Correction")
    ops.add_transaction(1, "payment", 9000, "USD", "2026-10-03")
    snapshot = student_month(repo.db, 1, "EUR", "2026-10-07")
    assert snapshot["invoice_due"] == 15000 and snapshot["balance"] == 15000
    assert snapshot["paid"] == 5000 and snapshot["charged"] == 20000
    assert (
        snapshot["present"],
        snapshot["absent"],
        snapshot["excused"],
        snapshot["cancelled"],
        snapshot["pending"],
    ) == (1, 1, 1, 1, 1)
    billing.pay(invoice["id"], 15000, "2026-10-04")
    assert student_month(repo.db, 1, "EUR", "2026-10-07")["invoice_due"] == 0


def test_finance_hours_debt_currency_and_query(repo):
    ops = Operations(repo.db)
    ops.add_transaction(1, "charge", 10000, "EUR", "2026-09-30")
    ops.add_transaction(1, "payment", 2500, "EUR", "2026-10-01", "card", "Receipt A")
    ops.add_transaction(1, "payment", 10000, "USD", "2026-10-01")
    result = finance_view(repo.db, "EUR", "2026-10-07", kind="payment", query="receipt a")
    assert len(result["rows"]) == 1 and result["paid"] == 2500
    assert result["hours"] == 0.75 and result["debts"][0]["amount"] == 7500
    assert result["methods"] == {"card": 2500}
    assert finance_view(repo.db, "EUR", "2026-11-01")["collected_per_hour"] is None


@pytest.mark.parametrize(
    "prompt,tool",
    [
        ("Show today's classes", "schedule_query"),
        ("کلاس های امروز چیه", "schedule_query"),
        ("چه روزایی با چه شاگردایی کلاس دارم؟", "schedule_query"),
        ("Montre les cours de cette semaine", "schedule_query"),
        ("Show payments and debt this month", "finance_snapshot"),
        ("چه روزهایی با Oliver Bennett کلاس دارم", "student_lessons"),
        ("Oliver Bennett چند جلسه اومده و چقدر پرداخت کرده؟", "student_insight"),
    ],
)
def test_routines_are_grounded_reads(repo, prompt, tool):
    actions = routine_chat(repo, prompt)
    assert actions[0]["tool"] == tool
    plan = ActionEngine(repo).preview(actions)
    assert not plan.writing and plan.results


@pytest.mark.parametrize(
    "prompt",
    [
        "Cancel Oliver Bennett lessons tomorrow",
        "کلاس Oliver Bennett رو لغو کن",
        "Record payment for Oliver Bennett",
        "Move Oliver Bennett class to tomorrow",
    ],
)
def test_routines_never_turn_writes_into_queries(repo, prompt):
    assert routine_chat(repo, prompt) is None


def test_ui_routines_return_in_chat_without_model(app, repo, monkeypatch):
    from academy_os.assistant_ui import PlannerWorker

    monkeypatch.setattr(
        PlannerWorker, "start", lambda self: pytest.fail("Routine must not use model")
    )
    window = MainWindow(repo)
    page = window.operation_pages["assistant_page"]
    page.prompt.setPlainText("Show classes on 2026-10-01")
    page.request()
    assert "Oliver Bennett" in page.history.toPlainText()
    assert "2026-10-01" in page.history.toPlainText() and not page.busy
    window.navigate("finance:payment")
    assert window.operation_pages["finance"].view.currentData() == "payment"
    window.navigate("finance:debt")
    assert window.operation_pages["finance"].view.currentData() == "debt"
    window.close()


def test_lesson_form_defaults_and_atomic_repeat(app, repo):
    dialog = LessonDialog(
        Operations(repo.db), repo.academy(), Translator(), student_id=1, day="2026-10-07"
    )
    assert dialog.fields["teacher_id"].currentData() == 1
    assert (
        dialog.fields["ends"].dateTime().toSecsSinceEpoch()
        - dialog.fields["starts"].dateTime().toSecsSinceEpoch()
        == 2700
    )
    dialog.weeks.setValue(3)
    dialog.save()
    assert len([r for r in Operations(repo.db).lessons() if r["starts"] >= "2026-10-07"]) == 3
    dialog.close()


def test_workspace_month_and_profiles_only_cross_currency(app, repo):
    billing = Billing(repo.db)
    plan = billing.add_plan("Monthly plan", 20000, "EUR", 1)
    billing.enroll(1, plan, "2026-10-01")
    billing.generate("2026-10-07")
    workspace = StudentWorkspace(
        Operations(repo.db), repo.academy(), repo.theme(), Translator(), lambda: None, 1
    )
    workspace.month.setDate(QDate(2026, 10, 7))
    assert len(workspace.lesson_rows) == 5
    intake = IntakeDialog(None, repo, Translator(), lambda: None)
    intake.set_rows(
        ["name", "lesson fee", "currency", "amount", "date", "sessions"],
        [["New Person", "20", "USD", "100", "2026-10-07", "5"]],
    )
    intake.profiles_only.setChecked(True)
    intake.review()
    assert intake.stack.currentIndex() == 2
    intake.commit()
    student = Operations(repo.db).entities("students", "New Person")[0]
    assert student["lesson_fee"] == 0 and student["purchased_sessions"] == 5
    assert Operations(repo.db).ledger(student["id"]) == []
    workspace.close()


def test_background_choice_clears_custom_and_previews_root(app, repo, tmp_path):
    from PySide6.QtGui import QColor, QPixmap

    image = QPixmap(20, 20)
    image.fill(QColor("red"))
    image_path = tmp_path / "red.png"
    image.save(str(image_path))
    window = MainWindow(repo)
    window.editor.set_value("background_image", str(image_path))
    assert window.centralWidget().theme.background_image == str(image_path)
    window.editor.set_value("background", "Slate")
    window.editor.set_value("font", "Arial")
    window.editor.set_value("font_color", "#aabbcc")
    assert window.centralWidget().theme.background_image == ""
    assert "#aabbcc" in window.styleSheet() and "Arial" in window.styleSheet()
    assert repo.theme().font_color != "#aabbcc"
    window.confirm_discard = lambda: True
    window.close()


def test_dimensionless_xlsx_is_bounded_and_readable(tmp_path):
    import re

    from openpyxl import Workbook

    path = tmp_path / "table.xlsx"
    wb = Workbook()
    wb.active.append(["name", "sessions"])
    wb.active.append(["Student A", 4])
    wb.save(path)
    with ZipFile(path) as z:
        files = [(i, z.read(i.filename)) for i in z.infolist()]
    with ZipFile(path, "w", ZIP_DEFLATED) as z:
        for info, data in files:
            if info.filename == "xl/worksheets/sheet1.xml":
                data = re.sub(rb"<dimension[^>]*/>", b"", data)
            z.writestr(info, data)
    headers, rows = read_rows(path)
    assert headers == ["name", "sessions"] and rows == [["Student A", "4"]]


@pytest.mark.parametrize(
    "prompt", ["Thursday classes", "کلاس‌های پنجشنبه", "Show next week's classes"]
)
def test_weekday_and_next_week_ranges(repo, prompt):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    args = routine_chat(repo, prompt)[0]["args"]
    now = datetime.now(ZoneInfo(repo.academy().timezone)).date()
    if "week" in prompt:
        expected = now - timedelta(days=now.weekday()) + timedelta(days=7)
        assert args["from_date"] == expected.isoformat()
    else:
        expected = now + timedelta(days=(3 - now.weekday()) % 7)
        assert args["from_date"] == args["through"] == expected.isoformat()


def test_copilot_cancel_ignores_late_model_write(app, repo, monkeypatch):
    from academy_os import bundled_ai
    from academy_os.assistant_ui import AssistantPage

    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    page.busy = True
    page.orb.set_busy(True)
    monkeypatch.setattr(bundled_ai.runtime, "cancel", lambda: None)
    page.stop()
    page.model_result(
        dict(clarification="", actions=[dict(tool="create_student", args=dict(name="Late Result"))])
    )
    assert page.current is None and not page.busy
    assert not page.orb.timer.isActive()
    assert not Operations(repo.db).entities("students", "Late Result")


def test_model_catalog_preserves_cross_category_actions():
    from academy_os.bundled_ai import request_catalog

    catalog = {key: {} for key in ("add_lesson", "student_insight", "create_student", "payment")}
    selected = request_catalog("Schedule a lesson for student Oliver Bennett", catalog)
    assert "add_lesson" in selected and "student_insight" in selected
