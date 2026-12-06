import json
import sqlite3
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from openpyxl import Workbook

from academy_os.assistant import ActionEngine
from academy_os.assistant_ui import AssistantPage
from academy_os.business import Operations
from academy_os.checkout import quote
from academy_os.copilot_intelligence import quick_chat, student_insight
from academy_os.future_locale import MESSAGES
from academy_os.gifts import Gifts, expires_after, request
from academy_os.intake_ui import IntakeDialog
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository
from academy_os.transfer import SmartImport, guess_columns, read_paste, read_rows


@pytest.fixture
def repo(tmp_path):
    db = Database(tmp_path / "academy.sqlite3")
    repository = Repository(db)
    repository.save(Academy(name="Future School", currency="EUR"), Theme(), "en")
    yield repository
    db.close()


@pytest.mark.parametrize(
    ("prompt", "name", "instrument"),
    [
        ("Add student Emma Lee for Piano", "Emma Lee", "Piano"),
        ("Register a student named Noah Kim", "Noah Kim", ""),
        ("Ajouter un élève Clara Dupont pour Violon", "Clara Dupont", "Violon"),
        ("یه شاگرد به اسم علی احمدی با ساز پیانو اضافه کن", "علی احمدی", "پیانو"),
    ],
)
def test_chat_registration_keeps_exact_identity(repo, prompt, name, instrument):
    actions = quick_chat(repo, prompt)
    engine = ActionEngine(repo)
    plan = engine.preview(actions)
    assert Operations(repo.db).entities("students") == []
    engine.apply(plan.token)
    row = Operations(repo.db).entities("students")[0]
    assert row["name"] == name and row["instrument"] == instrument


def test_group_registration_over_eight_is_one_atomic_review(repo):
    engine = ActionEngine(repo)
    actions = quick_chat(repo, "Add students: " + "; ".join("Student " + str(i) for i in range(30)))
    plan = engine.preview(actions)
    assert len(plan.changes) == 30 and Operations(repo.db).entities("students") == []
    engine.apply(plan.token)
    assert len(Operations(repo.db).entities("students")) == 30
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(plan.token)


def test_bulk_invalid_or_duplicate_rolls_back_every_student(repo):
    engine = ActionEngine(repo)
    for rows, error in (
        ([{"name": "Same"}, {"name": "same"}], "batch_duplicate"),
        ([{"name": "Valid"}, {"name": "Bad", "birthday": "nonsense"}], "date_invalid"),
    ):
        with pytest.raises(ValueError, match=error):
            engine.preview([{"tool": "register_students", "args": {"students": rows}}])
        assert Operations(repo.db).entities("students") == []


def test_facts_are_actual_void_aware_and_currency_separated(repo):
    ops = Operations(repo.db)
    student = ops.save_entity("students", {"name": "علی احمدی", "purchased_sessions": 8})
    teacher = ops.save_entity("teachers", {"name": "Teacher"})
    for day, state in (
        ("2026-01-02", "present"),
        ("2026-01-03", "absent"),
        ("2026-01-04", "excused"),
    ):
        lesson = ops.save_lesson(
            dict(
                student_id=student,
                teacher_id=teacher,
                starts=day + "T10:00:00",
                ends=day + "T11:00:00",
            )
        )
        ops.mark_attendance(lesson, state)
    ops.add_transaction(student, "charge", 10000, "EUR", "2026-01-02")
    ops.add_transaction(student, "payment", 4000, "EUR", "2026-01-02")
    voided = ops.add_transaction(student, "payment", 9000, "EUR", "2026-01-03")
    ops.void_transaction(voided, "Duplicate")
    ops.add_transaction(student, "payment", 2000, "USD", "2026-01-04")
    result = student_insight(repo, student)
    assert (result["attended"], result["absent"], result["excused"]) == (1, 1, 1)
    assert result["purchased_sessions"] == 8
    assert result["finance"] == [
        dict(currency="EUR", paid_minor=4000, charged_minor=10000, balance_minor=6000),
        dict(currency="USD", paid_minor=2000, charged_minor=0, balance_minor=-2000),
    ]
    assert result["payments"][0]["currency"] == "USD" and len(result["payments"]) == 2
    for prompt in ("علی چند جلسه اومده و چقدر پرداخت کرده؟", "Show payments for علی احمدی"):
        assert quick_chat(repo, prompt)[0]["args"]["student_id"] == student
    assert quick_chat(repo, "اون چقدر پرداخت کرده؟", student)[0]["args"]["student_id"] == student


def test_partial_name_ambiguity_never_selects_arbitrary_person(repo):
    ops = Operations(repo.db)
    ops.save_entity("students", {"name": "Ali One"})
    ops.save_entity("students", {"name": "Ali Two"})
    with pytest.raises(ValueError, match="student_ambiguous"):
        quick_chat(repo, "How much has Ali paid?")


def test_paste_import_contacts_money_and_sessions(repo):
    headers, rows = read_paste(
        "نام و نام خانوادگی\tتعداد جلسات\tمبلغ\tتاریخ\n"
        "علی احمدی\t۸\t۱٬۲۰۰٫۵۰\t2026-10-07\nEmma Lee\t4\t150\t2026-10-07"
    )
    importer = SmartImport(repo)
    token, result = importer.preview(headers, rows, guess_columns(headers))
    assert result[0]["amount"] == 120050
    assert len(result) == 2 and not Operations(repo.db).entities("students")
    importer.apply(token)
    assert len(Operations(repo.db).ledger()) == 2


def test_title_rows_parenthesized_headers_and_multi_sheet(tmp_path):
    path = tmp_path / "roster.xlsx"
    book = Workbook()
    book.active.append(["My school export"])
    book.active.append(["Student full name", "Amount (EUR)", "Date"])
    book.active.append(["Emma Lee", 35, "2026-10-07"])
    second = book.create_sheet("French")
    second.append(["Prénom", "Nom", "Nb séances"])
    second.append(["Clara", "Dupont", 8])
    book.save(path)
    headers, rows = read_rows(path)
    assert (
        guess_columns(headers) == {0: "name", 1: "amount", 2: "date"} and rows[0][0] == "Emma Lee"
    )
    headers, rows = read_rows(path, "French")
    assert guess_columns(headers) == {0: "first_name", 1: "last_name", 2: "purchased_sessions"}


def test_unknown_numeric_columns_require_mapping():
    headers, rows = read_paste("Emma Lee\t120\nNoah Kim\t35")
    assert guess_columns(headers) == {0: "name"} and len(rows) == 2


def test_intake_cell_edits_are_reviewed_before_atomic_commit(app, repo):
    changed = []
    dialog = IntakeDialog(None, repo, Translator(), lambda: changed.append(True))
    dialog.paste.setPlainText("Emma Lee\nNoah Kim")
    dialog.read_list()
    dialog.grid.item(1, 0).setText("Clara Dupont")
    dialog.review()
    assert dialog.stack.currentIndex() == 2
    assert Operations(repo.db).entities("students") == []
    dialog.commit()
    assert [r["name"] for r in Operations(repo.db).entities("students")] == [
        "Clara Dupont",
        "Emma Lee",
    ]
    assert changed == [True]


def test_chat_missing_name_followup_and_review(app, repo):
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    page.prompt.setPlainText("add student")
    page.request()
    assert page.clarifying
    page.prompt.setPlainText("Emma Lee")
    page.request()
    assert page.current.writing and not Operations(repo.db).entities("students")
    page.engine.apply(page.current.token)
    page.current = None
    page.prompt.setPlainText("How much has Emma Lee paid?")
    page.request()
    assert not page.current.writing and "$" not in page.history.toPlainText()


@pytest.mark.parametrize("months", [1, 3, 6, 12])
def test_checkout_exact_quotes_and_single_use_periods(tmp_path, months):
    key = Ed25519PrivateKey.generate()
    ledger = Gifts(tmp_path / "gifts.sqlite3")
    code = ledger.create(months)
    document = request(code, str(uuid.uuid4()), ledger.catalog())
    assert quote(months).total_minor == 3500 * months
    assert quote(months, document).total_minor == 0
    signed = ledger.redeem(document, key, "2026-10-07")
    assert signed["payload"]["expires"] == expires_after("2026-10-07", months)
    document["academy_id"] = str(uuid.uuid4())
    with pytest.raises(ValueError, match="gift_used"):
        ledger.redeem(document, key, "2026-10-07")
    ledger.close()


def test_legacy_gift_ledger_upgrade_keeps_redemption_history(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE gifts(code_hash TEXT PRIMARY KEY, "
        "months INTEGER NOT NULL CHECK(months IN (3,6)), academy_id TEXT, document TEXT)"
    )
    db.execute(
        "INSERT INTO gifts VALUES(?,?,?,?)",
        ("old", 3, "academy", json.dumps({"preserve": "signed"})),
    )
    db.commit()
    db.close()
    ledger = Gifts(path)
    assert ledger.db.execute("SELECT * FROM gifts WHERE code_hash=?", ("old",)).fetchone() == (
        "old",
        3,
        "academy",
        '{"preserve": "signed"}',
    )
    assert ledger.create(12) and ledger.create(1)
    ledger.close()


def test_future_catalog_and_checkout_pages_both_languages(app, repo):
    from academy_os.phase4_ui import LicensePage

    for language in ("en", "fr"):
        tr = Translator(language)
        assert all(tr(key) for key in MESSAGES)
        page = LicensePage(repo, repo.academy(), tr)
        page.select_period(12)
        assert page.total.text() == "$420"
        page.select_period(3)
        assert page.total.text() == "$105"


def test_payment_chat_stays_pending_and_uses_exact_major_units(repo):
    ops = Operations(repo.db)
    ops.save_entity("students", {"name": "Emma Lee"})
    engine = ActionEngine(repo)
    for prompt in (
        "Record payment of 35.50 for Emma Lee on 2026-10-07 via card",
        "پرداخت ۳۵٫۵۰ برای Emma Lee در 2026-10-07 ثبت کن",
    ):
        plan = engine.preview(quick_chat(repo, prompt))
        assert not ops.ledger()
        assert json.loads(plan.changes[0]["after_json"])["amount"] == 3550


def test_query_catalog_does_not_capture_payment_writes(repo):
    from academy_os.bundled_ai import request_catalog

    catalog = ActionEngine(repo).catalog()
    assert "payment" in request_catalog("Record payment of 35 for Emma Lee today", catalog)
    assert set(request_catalog("Give me payment history for Emma Lee", catalog)) == {
        "student_insight"
    }


def test_named_student_model_schema_is_grounded(repo):
    from academy_os.bundled_ai import constrain_student, planning_schema

    schema = planning_schema({"student_insight": ActionEngine(repo).catalog()["student_insight"]})
    constrain_student(
        schema, {"students": [dict(id=42, name="Emma Lee")]}, "Give me facts for Emma Lee"
    )
    field = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"][0]["properties"]["args"][
        "properties"
    ]["student_id"]
    assert field == {"const": 42}


def test_excel_separator_directive_and_nested_json(tmp_path):
    csv = tmp_path / "export.csv"
    csv.write_text("sep=;\nStudent name;Sessions\nEmma Lee;4\n", encoding="utf-8-sig")
    headers, rows = read_rows(csv)
    assert guess_columns(headers) == {0: "name", 1: "purchased_sessions"} and rows == [
        ["Emma Lee", "4"]
    ]
    js = tmp_path / "export.json"
    js.write_text(json.dumps({"students": [{"name": "Noah Kim", "sessions": 8}]}), encoding="utf-8")
    assert read_rows(js)[1] == [["Noah Kim", "8"]]


@pytest.mark.parametrize("readonly_mode", ["viewer", "expired"])
def test_quick_chat_permission_failure_is_a_handled_message(app, repo, monkeypatch, readonly_mode):
    from PySide6.QtWidgets import QMessageBox

    from academy_os.accounts import Accounts

    accounts = Accounts(repo.db)
    accounts.create("owner", "example-password", "owner")
    accounts.login("owner", "example-password")
    if readonly_mode == "viewer":
        accounts.create("viewer", "viewer-password", "viewer")
        accounts.logout()
        accounts.login("viewer", "viewer-password")
    else:
        repo.db.write_enabled = False
        repo.db.install_authorizer()
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args[2]))
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    page.prompt.setPlainText("Add student Restricted Student")
    page.request()
    assert page.current is None
    assert (
        messages == [Translator()("read_only")]
        or Translator()("read_only") in page.history.toPlainText()
    )
    assert Operations(repo.db).entities("students") == []


def test_long_model_request_is_not_silently_truncated(app, repo):
    page = AssistantPage(
        repo, repo.academy(), repo.theme(), Translator(), (), lambda: None, lambda _: None
    )
    page.mode.setCurrentIndex(page.mode.findData("bundled"))
    page.prompt.setPlainText("Please inspect this request " + "details " * 800)
    page.request()
    assert Translator()("copilot_large_request") in page.history.toPlainText()
    assert not page.busy and page.current is None


def test_import_fills_unset_session_terms_on_existing_profile(repo):
    ops = Operations(repo.db)
    student = ops.save_entity("students", {"name": "Emma Lee"})
    headers, rows = read_paste("name\tsessions\tlesson fee\nEmma Lee\t8\t35")
    importer = SmartImport(repo)
    token, preview = importer.preview(headers, rows, guess_columns(headers))
    assert preview[0]["action"] == "existing"
    assert ops.entity("students", student)["purchased_sessions"] == 0
    importer.apply(token)
    assert ops.entity("students", student)["purchased_sessions"] == 8
    assert ops.entity("students", student)["lesson_fee"] == 3500
    changed_rows = [["Emma Lee", "10", "40"]]
    with pytest.raises(ValueError, match="import_profile_conflict"):
        importer.preview(headers, changed_rows, guess_columns(headers))
    assert ops.entity("students", student)["lesson_fee"] == 3500
