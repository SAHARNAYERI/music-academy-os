import sqlite3
import time
from datetime import datetime, timedelta

import pytest

from academy_os.assistant import ActionEngine
from academy_os.assistant_ui import ActionDialog, AssistantPage
from academy_os.bundled_ai import (
    constrain_names,
    constrain_student,
    grounded_proposal,
    planning_schema,
    request_catalog,
)
from academy_os.class_lifecycle import ClassLifecycle
from academy_os.copilot_context import retrieve_context
from academy_os.copilot_intelligence import mentions_student
from academy_os.copilot_workflows import manager_query
from academy_os.locale import Translator
from academy_os.manager_finance import ManagerFinance
from academy_os.models import Academy, Theme
from academy_os.routine_chat import routine_chat
from academy_os.storage import Database, Repository

NOW = datetime(2026, 10, 19, 15)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    db = Database(tmp_path / "assistant.db")
    repo = Repository(db)
    repo.save(
        Academy(
            name="North Academy",
            currency="EUR",
            working_days=list(range(7)),
            opens="08:00",
            closes="22:00",
        ),
        Theme(),
        "en",
    )
    ops = ClassLifecycle(db)
    ops.save_entity("students", dict(name="Élodie Martin", lesson_fee=4000, fee_currency="EUR"))
    ops.save_entity("teachers", dict(name="Sarah Chen"))
    monkeypatch.setattr("academy_os.agenda.clock", lambda _: NOW)
    monkeypatch.setattr("academy_os.copilot_context.clock", lambda _: NOW)
    monkeypatch.setattr("academy_os.copilot_workflows.clock", lambda _: NOW)
    yield repo
    db.close()


def command(tool, **args):
    return dict(tool=tool, args=args)


def test_dependent_registration_schedule_and_fee_snapshot_are_one_review(repo):
    engine = ActionEngine(repo)
    actions = [
        command("create_student", name="Maya Ellis", lesson_fee="35", instrument="Piano"),
        command(
            "schedule_class",
            student_id={"from_action": 0},
            teacher_id=1,
            starts="2026-10-20T10:00:00",
            minutes=50,
        ),
    ]
    plan = engine.preview(actions)
    ops = ClassLifecycle(repo.db)
    assert len(ops.entities("students")) == 1 and not ops.lessons()
    engine.apply(plan.token)
    lesson = ops.lessons()[0]
    assert lesson["student"] == "Maya Ellis" and lesson["starts"][11:16] == "10:00"
    assert ops.details(lesson["id"])["fixed_fee"] == 2917
    assert not ops.ledger()
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(plan.token)


@pytest.mark.parametrize(
    "reference",
    [
        {"from_action": 1},
        {"from_action": -1},
        {"from_action": True},
        {"from_action": 0, "other": 1},
    ],
)
def test_invalid_or_forward_references_never_write(repo, reference):
    engine = ActionEngine(repo)
    with pytest.raises(ValueError, match="copilot_reference_invalid"):
        engine.preview(
            [
                command("create_student", name="Maya"),
                command(
                    "schedule_class",
                    student_id=reference,
                    teacher_id=1,
                    starts="2026-10-20T10:00:00",
                    minutes=60,
                ),
            ]
        )
    assert len(ClassLifecycle(repo.db).entities("students")) == 1


def test_reference_cannot_use_teacher_identity_as_student(repo):
    with pytest.raises(ValueError, match="copilot_reference_invalid"):
        ActionEngine(repo).preview(
            [
                command("create_teacher", name="Teacher Two"),
                command("student_insight", student_id={"from_action": 0}),
            ]
        )


def test_dependent_plan_conflict_rolls_back_registration(repo):
    ops = ClassLifecycle(repo.db)
    ops.save_lesson(
        dict(student_id=1, teacher_id=1, starts="2026-10-20T10:00:00", ends="2026-10-20T11:00:00")
    )
    with pytest.raises(ValueError, match="lesson_conflict"):
        ActionEngine(repo).preview(
            [
                command("create_student", name="Conflict Student"),
                command(
                    "schedule_class",
                    student_id={"from_action": 0},
                    teacher_id=1,
                    starts="2026-10-20T10:00:00",
                    minutes=60,
                ),
            ]
        )
    assert not ops.entities("students", "Conflict Student")


def test_report_and_confirm_survive_elapsed_generated_timestamps(repo):
    engine = ActionEngine(repo)
    plan = engine.preview(
        [
            command(
                "report_receipt",
                student_id=1,
                amount="35.50",
                occurred="2026-10-19",
                reference="BANK-23",
            )
        ]
    )
    assert not ManagerFinance(repo.db).reports() and not ClassLifecycle(repo.db).ledger()
    time.sleep(0.02)
    engine.apply(plan.token)
    row = ManagerFinance(repo.db).reports()[0]
    assert (
        row["status"] == "pending"
        and row["amount"] == 3550
        and not ClassLifecycle(repo.db).ledger()
    )
    plan = engine.preview([command("confirm_receipt", report_id=row["id"])])
    assert not ClassLifecycle(repo.db).ledger()
    time.sleep(0.02)
    engine.apply(plan.token)
    assert len(ClassLifecycle(repo.db).ledger()) == 1
    assert ManagerFinance(repo.db).reports()[0]["status"] == "confirmed"


def test_delayed_class_completion_uses_reviewed_time_and_fee(repo, monkeypatch):
    ops = ClassLifecycle(repo.db)
    lid = ops.save_lesson(
        dict(student_id=1, teacher_id=1, starts="2026-10-19T10:00:00", ends="2026-10-19T11:00:00")
    )
    engine = ActionEngine(repo)
    plan = engine.preview([command("finish_class", lesson_id=lid, actual_minutes=75)])
    monkeypatch.setattr("academy_os.agenda.clock", lambda _: NOW + timedelta(minutes=15))
    engine.apply(plan.token)
    assert ops.lessons()[0]["attendance"] == "present"
    assert ops.ledger()[0]["amount"] == 5000
    assert ops.details(lid)["changed_at"] == NOW.isoformat()


def test_future_class_cannot_be_closed_by_chat(repo):
    lid = ClassLifecycle(repo.db).save_lesson(
        dict(student_id=1, teacher_id=1, starts="2026-10-20T10:00:00", ends="2026-10-20T11:00:00")
    )
    with pytest.raises(ValueError, match="lesson_future"):
        ActionEngine(repo).preview([command("finish_class", lesson_id=lid, actual_minutes=60)])


def test_retrieval_finds_profiles_beyond_first_hundred_and_past_class(repo):
    with repo.db.connection:
        repo.db.connection.executemany(
            "INSERT INTO students(name) VALUES(?)", [(f"Learner {i}",) for i in range(150)]
        )
    sid = ClassLifecycle(repo.db).save_entity(
        "students", dict(name="Anaïs Delacroix", email="anais@example.test")
    )
    lid = ClassLifecycle(repo.db).save_lesson(
        dict(student_id=sid, teacher_id=1, starts="2026-10-17T10:00:00", ends="2026-10-17T11:00:00")
    )
    context = retrieve_context(repo, "Review the last class for Anais Delacroix")
    assert context["students"][0]["id"] == sid
    assert context["lessons"][0]["id"] == lid and context["lookup_incomplete"]
    assert mentions_student(repo, "How much has Anais Delacroix paid?") == sid
    assert retrieve_context(repo, "Find anais@example.test")["matched_student_ids"] == [sid]


def test_ambiguous_name_requires_choice_not_two_guessed_commands(repo):
    ops = ClassLifecycle(repo.db)
    for name in ["Noah Kim", "Noah Lee"]:
        ops.save_entity("students", dict(name=name))
    context = retrieve_context(repo, "Show Noah attendance")
    result = grounded_proposal(
        "Show Noah attendance",
        dict(actions=[command("student_insight", student_id=2)], clarification=""),
        "en",
        context,
    )
    assert (
        not result["actions"]
        and "Noah Kim" in result["clarification"]
        and "Noah Lee" in result["clarification"]
    )
    with pytest.raises(ValueError, match="student_ambiguous"):
        mentions_student(repo, "Show Noah attendance")


def test_missing_context_id_cannot_be_invented(repo):
    result = grounded_proposal(
        "Show Emma history",
        dict(actions=[command("student_insight", student_id=999)], clarification=""),
        "en",
        retrieve_context(repo, "Show Emma history"),
    )
    assert not result["actions"] and result["clarification"]


def test_french_explicit_fee_instrument_and_email_are_required(repo):
    prompt = (
        "Inscris une élève nommée Léa Moreau au violon, tarif de 40 EUR, email lea@example.test."
    )
    schema = planning_schema(request_catalog(prompt, ActionEngine(repo).catalog()))
    constrain_names(schema, prompt)
    spec = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"][0]["properties"]["args"]
    for key, value in [
        ("name", "Léa Moreau"),
        ("instrument", "violon"),
        ("lesson_fee", "40"),
        ("fee_currency", "EUR"),
        ("email", "lea@example.test"),
    ]:
        assert key in spec["required"] and spec["properties"][key] == {"const": value}


def test_dependent_schema_preserves_time_and_binds_new_student(repo):
    prompt = (
        "Register a new student named Maya Ellis, then book a 50 minute class "
        "with Sarah Chen tomorrow at 10:00."
    )
    schema = planning_schema(request_catalog(prompt, ActionEngine(repo).catalog()))
    constrain_student(schema, retrieve_context(repo, prompt), prompt)
    variants = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"]
    spec = next(v for v in variants if v["properties"]["tool"]["const"] == "schedule_class")[
        "properties"
    ]["args"]["properties"]
    assert spec["student_id"] == {"const": {"from_action": 0}}
    assert "T" in spec["starts"]["pattern"]


def test_manager_balances_and_pending_reports_are_separate_with_full_totals(repo):
    ops = ClassLifecycle(repo.db)
    for i in range(3):
        sid = 1 if i == 0 else ops.save_entity("students", dict(name=f"Other {i}"))
        ops.add_transaction(sid, "charge", 5000, "EUR", "2026-10-19")
    ManagerFinance(repo.db).report(1, 5000, "EUR", "2026-10-19")
    result = manager_query(repo, "debtors", limit=2)
    assert result["count"] == 3 and len(result["rows"]) == 2 and result["truncated"]
    assert result["totals"] == {"EUR": 15000}
    assert manager_query(repo, "receipts")["count"] == 1
    assert not manager_query(repo, "debtors", minimum="100")["rows"]


@pytest.mark.parametrize("language", ["en", "fr"])
def test_ui_shortcuts_grounded_views_and_session_reset(app, repo, language, monkeypatch):
    ClassLifecycle(repo.db).add_transaction(1, "charge", 5000, "EUR", "2026-10-19")
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(language), (), lambda: None, lambda _: None
    )
    page.run_shortcut("debtors")
    assert not page.busy and page.current and not page.current.writing
    assert "Élodie Martin" in page.history.toPlainText()
    assert "50" in page.history.toPlainText()
    assert (
        routine_chat(repo, Translator(language)("shortcut_debtors_prompt"))[0]["tool"]
        == "manager_query"
    )
    page.last_student_id = 1
    page.clear_chat()
    assert not page.turns and page.last_student_id is None and page.current is None
    assert not page.history.toPlainText()
    form = ActionDialog(page.engine, repo.academy(), Translator(language), "finish_class", page)
    assert form.fields["actual_minutes"].value() == 60 and form.fields["bill"].currentData() is None
    form.close()
    page.close()


def test_viewer_cannot_apply_new_receipt_or_lifecycle_tools(repo):
    from academy_os.accounts import Accounts

    accounts = Accounts(repo.db)
    accounts.create("owner", "long-owner-password", "owner")
    accounts.login("owner", "long-owner-password")
    accounts.create("read", "long-viewer-password", "viewer")
    accounts.logout()
    accounts.login("read", "long-viewer-password")
    with pytest.raises(sqlite3.DatabaseError):
        ActionEngine(repo).preview(
            [command("report_receipt", student_id=1, amount="20", occurred="2026-10-19")]
        )
    assert not ManagerFinance(repo.db).reports()


def test_model_cannot_copy_unsupplied_fee_or_duration_from_an_example():
    from academy_os.copilot_grounding import grounded_literals

    assert not grounded_literals(
        "Register Ada Lovelace for piano.",
        [command("create_student", name="Ada Lovelace", lesson_fee="35")],
    )
    assert not grounded_literals(
        "Class #7 finished.", [command("finish_class", lesson_id=7, actual_minutes=60)]
    )
    assert grounded_literals(
        "Class #7 finished after one hour.",
        [command("finish_class", lesson_id=7, actual_minutes=60)],
    )
    assert grounded_literals(
        "Register Léa, tarif de 40 EUR.",
        [command("create_student", name="Léa", lesson_fee="40", fee_currency="EUR")],
    )


def test_generic_new_student_is_not_a_real_supplied_name():
    result = grounded_proposal(
        "Register a new student.",
        dict(actions=[command("create_student", name="New Student")], clarification=""),
        "en",
    )
    assert not result["actions"] and result["clarification"]


def test_generated_time_tolerance_does_not_hide_an_altered_amount(repo, monkeypatch):
    engine = ActionEngine(repo)
    plan = engine.preview(
        [command("report_receipt", student_id=1, amount="35", occurred="2026-10-19")]
    )
    original = engine.execute
    monkeypatch.setattr(
        engine,
        "execute",
        lambda repository, actions: original(
            repository,
            [command("report_receipt", student_id=1, amount="50", occurred="2026-10-19")],
        ),
    )
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(plan.token)
    assert not ManagerFinance(repo.db).reports()


def test_registration_details_cannot_be_silently_omitted():
    from academy_os.copilot_grounding import grounded_literals

    assert not grounded_literals(
        "Register a student named Léa Moreau for piano with a lesson fee of 40 EUR.",
        [command("create_student", name="Léa Moreau", instrument="piano")],
    )
    assert not grounded_literals(
        "Student #12 says she paid today.",
        [command("report_receipt", student_id=12, amount="12", occurred="2026-10-19")],
    )
    assert grounded_literals(
        "Student #12 says she paid 35EUR today.",
        [command("report_receipt", student_id=12, amount="35", occurred="2026-10-19")],
    )


def test_followup_pronoun_keeps_student_scope_for_fast_queries(repo):
    assert routine_chat(repo, "Show payments for her", 1) == [
        command("student_insight", student_id=1)
    ]
    assert routine_chat(repo, "Show absences for her", 1) == [
        command("manager_query", kind="absences", student_id=1)
    ]
    assert routine_chat(repo, "Show her classes this week", 1)[0]["args"]["student_id"] == 1


def test_query_help_uses_actual_routes_without_a_model(app, repo):
    from academy_os.copilot_help import GUIDES
    from academy_os.ui import PAGES

    assert all(guide[0] in PAGES for guide in GUIDES.values())
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), PAGES, lambda: None, lambda _: None
    )
    page.prompt.setPlainText("How do I import an Excel file?")
    page.request()
    assert not page.busy and page.current.results[0]["tool"] == "app_help"
    assert "Excel" in page.history.toPlainText()
    page.close()


def test_daily_hours_and_relative_dates_are_retrieved_as_facts(repo):
    academy = repo.academy()
    academy.daily_hours = {str(i): [["09:00", "18:00"]] for i in range(7)}
    academy.daily_hours["5"] = [["09:00", "13:00"]]
    academy.daily_hours["6"] = []
    repo.save(academy, repo.theme(), "en")
    context = retrieve_context(repo, "Book next Saturday or Sunday")
    assert context["date_shortcuts"]["next_saturday"] == "2026-10-24"
    days = {r["day"]: r["periods"] for r in context["date_availability"]}
    assert days["2026-10-24"] == [["09:00", "13:00"]] and days["2026-10-25"] == []


def test_student_snapshot_does_not_treat_future_money_as_received(repo):
    from academy_os.copilot_intelligence import student_insight

    ops = ClassLifecycle(repo.db)
    ops.add_transaction(1, "charge", 5000, "EUR", "2026-10-19")
    ops.add_transaction(1, "payment", 5000, "EUR", "2026-11-01")
    result = student_insight(repo, 1)
    assert result["finance"][0]["balance_minor"] == 5000 and result["month_paid_minor"] == 0


def test_review_shows_major_money_and_keeps_record_details_available(app, repo):
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    page.show_plan(
        page.engine.preview(
            [
                command("create_student", name="Maya Ellis", lesson_fee="35"),
                command(
                    "schedule_class",
                    student_id={"from_action": 0},
                    teacher_id=1,
                    starts="2026-10-20T10:00:00",
                    minutes=50,
                ),
            ]
        )
    )
    assert "€35.00" in page.plan_steps.text() and "€29.17" in page.plan_steps.text()
    assert page.audit_toggle.isHidden() is False
    assert page.changes.isHidden()
    page.audit_toggle.setChecked(True)
    assert not page.changes.isHidden()
    page.apply()
    assert page.last_student_id == 2
    page.close()
