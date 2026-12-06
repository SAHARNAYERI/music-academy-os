import base64
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from academy_os.assistant import ActionEngine
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.data_tools import Backups, StudentImport
from academy_os.data_ui import daily_backup
from academy_os.local_ai import endpoint_url, plan
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.phase7_locale import MESSAGES
from academy_os.scheduling import Scheduling
from academy_os.storage import Database, Repository


@pytest.fixture
def workspace(tmp_path):
    db = Database(tmp_path / "current.db")
    repo = Repository(db)
    repo.save(Academy(name="Harmony"), Theme(), "en")
    ops = Operations(db)
    student = ops.save_entity("students", dict(name="Emma Lee"))
    teacher = ops.save_entity("teachers", dict(name="Sarah Kim"))
    room = ops.save_entity("rooms", dict(name="Studio"))
    yield repo, ops, student, teacher, room
    db.close()


def command(tool, **args):
    return dict(tool=tool, args=args)


def test_preview_apply_atomic_and_replay(workspace):
    repo, ops, *_ = workspace
    engine = ActionEngine(repo)
    revision = engine.revision()
    preview = engine.preview(
        [
            command("create_student", name="Alice", instrument="Piano"),
            command("create_room", name="New room", capacity=3),
        ]
    )
    assert engine.revision() == revision
    assert not ops.entities("students", "Alice")
    assert len(preview.changes) == 2
    # The review copy cannot alter the stored action plan.
    preview.actions[0]["args"]["name"] = "Tampered"
    engine.apply(preview.token)
    assert ops.entities("students", "Alice")
    assert not ops.entities("students", "Tampered")
    assert repo.db.connection.execute("SELECT COUNT(*) FROM assistant_runs").fetchone()[0] == 1
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(preview.token)


def test_invalid_plan_rolls_back_every_action(workspace):
    repo, ops, student, teacher, room = workspace
    engine = ActionEngine(repo)
    revision = engine.revision()
    existing = dict(
        student_id=student,
        teacher_id=teacher,
        room_id=room,
        starts="2027-01-04T10:00:00",
        ends="2027-01-04T10:45:00",
    )
    ops.save_lesson(existing)
    revision = engine.revision()
    with pytest.raises(ValueError):
        engine.preview(
            [command("create_student", name="Never saved"), command("add_lesson", **existing)]
        )
    assert not ops.entities("students", "Never saved")
    assert engine.revision() == revision


def test_apply_rollback_on_late_failure(workspace, monkeypatch):
    repo, ops, *_ = workspace
    engine = ActionEngine(repo)
    preview = engine.preview([command("create_student", name="Rollback")])
    original = engine.execute

    def fail(repository, actions):
        original(repository, actions)
        raise RuntimeError("Injected failure")

    monkeypatch.setattr(engine, "execute", fail)
    with pytest.raises(RuntimeError):
        engine.apply(preview.token)
    assert not ops.entities("students", "Rollback")
    assert repo.db.connection.execute("SELECT COUNT(*) FROM assistant_runs").fetchone()[0] == 0


def test_stale_plan_and_unknown_tools(workspace):
    repo, ops, *_ = workspace
    engine = ActionEngine(repo)
    preview = engine.preview([command("create_student", name="Alice")])
    ops.save_entity("rooms", dict(name="Changed"))
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(preview.token)
    for request in (
        [command("execute_sql", sql="DELETE FROM students")],
        [command("create_student", name="Alice", unknown="bad")],
        [command("theme", values={"background_image": "C:/secret.png"})],
        [command("theme", values={"font": 'X"; background:url(secret)'})],
    ):
        with pytest.raises(ValueError):
            engine.preview(request)


def test_shortcuts_languages_and_ambiguity(workspace):
    repo, ops, student, *_ = workspace
    engine = ActionEngine(repo)
    for text in ("add student Alice | Piano", "ajouter élève Alice | Piano", "شاگرد آلیس اضافه کن"):
        request = engine.shortcut(text, "2026-10-06")
        assert request[0]["tool"] == "create_student"
    assert (
        engine.shortcut("show lessons for Emma Lee", "2026-10-06")[0]["args"]["student_id"]
        == student
    )
    assert engine.shortcut("جلسات Emma Lee", "2026-10-06")[0]["tool"] == "student_lessons"
    assert engine.shortcut("Do anything imaginable", "2026-10-06") is None
    ops.save_entity("students", dict(name="Emma Lee"))
    with pytest.raises(ValueError, match="student_ambiguous"):
        engine.resolve_student("Emma Lee")


def test_cancel_sessions_exact_count_and_recorded_protection(workspace):
    repo, ops, student, teacher, room = workspace
    engine = ActionEngine(repo)
    ids = Scheduling(repo.db, repo.academy()).repeat(
        student, teacher, "2027-01-04T10:00:00", 45, 3, room
    )
    preview = engine.preview(
        [
            command(
                "cancel_sessions",
                student_id=student,
                count=2,
                from_date="2027-01-01",
                reason="Student request",
            )
        ]
    )
    assert (
        len(
            [
                r
                for r in preview.changes
                if r["entity"] == "lessons" and json.loads(r["after_json"])["status"] == "cancelled"
            ]
        )
        == 4
    )
    assert all(r["status"] == "scheduled" for r in ops.lessons())
    engine.apply(preview.token)
    assert [r["status"] for r in ops.lessons()] == ["cancelled", "cancelled", "scheduled"]
    ops.mark_attendance(ids[-1], "present")
    with pytest.raises(ValueError, match="recorded_lesson"):
        engine.preview([command("cancel_lesson", lesson_id=ids[-1], reason="Cannot")])


def test_recursive_invoice_actions_share_one_transaction(workspace):
    repo, ops, student, *_ = workspace
    billing = Billing(repo.db)
    plan_id = billing.add_plan("Piano", 10000, "EUR", 1)
    billing.enroll(student, plan_id, "2026-10-01")
    engine = ActionEngine(repo)
    with pytest.raises(ValueError):
        engine.preview(
            [command("generate_invoices", through="2026-10-06"), command("create_student", name="")]
        )
    assert not billing.invoices("2026-10-06")
    preview = engine.preview([command("generate_invoices", through="2026-10-06")])
    engine.apply(preview.token)
    assert len(billing.invoices("2026-10-06")) == 1


def test_recurring_conflict_rollback_and_slot_suggestions(workspace):
    repo, ops, student, teacher, room = workspace
    scheduling = Scheduling(repo.db, repo.academy())
    ops.save_lesson(
        dict(
            student_id=student,
            teacher_id=teacher,
            room_id=room,
            starts="2027-01-11T10:00:00",
            ends="2027-01-11T10:45:00",
        )
    )
    with pytest.raises(ValueError):
        scheduling.repeat(student, teacher, "2027-01-04T10:00:00", 45, 3, room)
    assert len(ops.lessons()) == 1
    with pytest.raises(ValueError, match="outside_hours"):
        scheduling.repeat(student, teacher, "2027-01-03T10:00:00", 45, 2, room)
    slots = scheduling.slots(student, teacher, "2027-01-11", 45, room)
    assert len(slots) == 10
    assert not any(
        r["starts"] < "2027-01-11T10:45:00" and r["ends"] > "2027-01-11T10:00:00" for r in slots
    )


def test_csv_preview_commit_and_error_rollback(workspace, tmp_path):
    repo, ops, *_ = workspace
    importer = StudentImport(repo)
    path = tmp_path / "students.csv"
    path.write_text(
        "name,instrument,email\nAlice,Piano,alice@example.com\nBob,Guitar,bob@example.com\n",
        encoding="utf-8-sig",
    )
    preview = importer.preview(path)
    assert not ops.entities("students", "Alice")
    importer.apply(preview.token)
    assert len(ops.entities("students")) == 3
    with pytest.raises(ValueError, match="import_duplicate"):
        importer.preview(path)
    path.write_text("name,email\nCarol,ok@example.com\nDave,bad\n", encoding="utf-8")
    with pytest.raises(ValueError):
        importer.preview(path)
    assert not ops.entities("students", "Carol")


def test_portable_backup_restores_assets_and_keeps_safety_copy(workspace, tmp_path):
    repo, ops, *_ = workspace
    logo = tmp_path / "logo.png"
    logo.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aWQAAAABJRU5ErkJggg=="
        )
    )
    theme = repo.theme()
    theme.logo = str(logo)
    repo.save(repo.academy(), theme, "fr")
    repo.save_named_theme(repo.theme())
    package = tmp_path / "backup.zip"
    Backups(repo).create(package)
    destination = Database(tmp_path / "another" / "academy.sqlite3")
    other = Repository(destination)
    other.save(Academy(name="Other school"), Theme(), "en")
    safety = Backups(other).restore(package)
    assert safety.is_file()
    assert other.academy().name == "Harmony"
    assert other.language() == "fr"
    assert Path(other.theme().logo).parent == destination.directory / "assets"
    assert Path(other.theme().logo).read_bytes() == logo.read_bytes()
    assert other.named_theme(theme.name).logo == other.theme().logo
    assert len(Operations(destination).entities("students")) == 1
    destination.close()


def test_backup_rejects_checksums_and_traversal(workspace, tmp_path):
    repo, *_ = workspace
    good = tmp_path / "good.zip"
    Backups(repo).create(good)
    bad = tmp_path / "bad.zip"
    with ZipFile(good) as original, ZipFile(bad, "w", ZIP_DEFLATED) as changed:
        for name in original.namelist():
            changed.writestr(name, b"broken" if name == "database.sqlite3" else original.read(name))
    with pytest.raises(ValueError, match="backup_invalid"):
        Backups(repo).inspect(bad)
    with ZipFile(good) as original, ZipFile(bad, "w", ZIP_DEFLATED) as changed:
        for name in original.namelist():
            changed.writestr(name, original.read(name))
        changed.writestr("../outside.txt", "bad")
    with pytest.raises(ValueError):
        Backups(repo).inspect(bad)
    assert not (tmp_path.parent / "outside.txt").exists()
    with pytest.raises(ValueError):
        Backups(repo).create(repo.db.directory / "current.db")


def test_daily_backup_once_per_day(workspace, tmp_path):
    repo, *_ = workspace
    folder = tmp_path / "daily"
    folder.mkdir()
    academy = repo.academy()
    academy.backup_folder = str(folder)
    repo.save(academy, repo.theme(), "en")
    repo.set_setting("daily_backup", True)
    daily_backup(repo)
    daily_backup(repo)
    assert len(list(folder.glob("*.zip"))) == 1
    assert Path(repo.setting("last_backup_file")).is_file()


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost:11434",
        "http://example.com:11434",
        "http://127.0.0.1:80/other",
        "http://user:password@localhost:11434",
        "http://localhost:11434?x=1",
    ],
)
def test_ai_local_endpoint_only(url):
    with pytest.raises(ValueError):
        endpoint_url(url)


def test_local_model_structured_http_contract(workspace):
    repo, *_ = workspace
    captured = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            document = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            captured.append(document)
            body = json.dumps(
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "actions": [command("create_student", name="Model Student")],
                                "clarification": "",
                            }
                        )
                    }
                }
            ).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = plan(
            f"http://127.0.0.1:{server.server_port}",
            "test-model",
            "Add a student",
            {},
            ActionEngine(repo).catalog(),
            "en",
        )
        assert result["actions"][0]["args"]["name"] == "Model Student"
        assert captured[0]["format"]["type"] == "object" and captured[0]["stream"] is False
        assert not Operations(repo.db).entities("students", "Model Student")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_phase7_gui_end_to_end_and_catalog(app, workspace):
    from academy_os.assistant_ui import ActionDialog, tool_label
    from academy_os.ui import MainWindow

    repo, ops, *_ = workspace
    window = MainWindow(repo)
    page = window.operation_pages["assistant_page"]
    page.prompt.setPlainText("add student Clara | Piano")
    page.request()
    assert not ops.entities("students", "Clara")
    assert page.apply_button.isEnabled()
    page.apply()
    assert ops.entities("students", "Clara")
    window.navigate("assistant_page")
    assert window.heading.text() == Translator()("assistant_page")
    assert window.editor.fields["simple_navigation"].isChecked()
    for name in page.engine.catalog():
        assert tool_label(Translator(), name)
        dialog = ActionDialog(page.engine, repo.academy(), Translator(), name)
        dialog.close()
    for key in MESSAGES:
        assert Translator("en")(key) and Translator("fr")(key)
    window.close()


def test_v6_upgrade_preserves_journal(workspace, tmp_path):
    repo, *_ = workspace
    path = tmp_path / "v6.db"
    connection = sqlite3.connect(path)
    repo.db.connection.backup(connection)
    connection.execute("DROP TABLE assistant_runs")
    connection.execute("DROP TABLE security_events")
    connection.execute("DROP TABLE user_accounts")
    connection.execute("PRAGMA user_version=6")
    connection.commit()
    connection.close()
    upgraded = Database(path)
    assert upgraded.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    assert Repository(upgraded).academy().name == "Harmony"
    assert upgraded.connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] > 0
    assert list(tmp_path.glob("v6.db.pre-v14-*"))
    upgraded.close()


def test_actual_effects_must_match_review(workspace, monkeypatch):
    repo, ops, *_ = workspace
    engine = ActionEngine(repo)
    preview = engine.preview([command("create_student", name="Reviewed")])
    original = engine.execute

    def changed(repository, actions):
        return original(repository, [command("create_student", name="Different")])

    monkeypatch.setattr(engine, "execute", changed)
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(preview.token)
    assert not ops.entities("students", "Different")


def test_model_ui_worker_plan_stays_reviewed(app, workspace, monkeypatch):
    import time

    from academy_os import local_ai
    from academy_os.assistant_ui import WORKERS
    from academy_os.ui import MainWindow

    repo, ops, *_ = workspace
    repo.set_setting("local_ai", {"endpoint": "http://localhost:11434", "model": "test"})
    monkeypatch.setattr(
        local_ai,
        "plan",
        lambda **args: {
            "actions": [command("create_student", name="From local model")],
            "clarification": "",
        },
    )
    window = MainWindow(repo)
    page = window.operation_pages["assistant_page"]
    page.mode.setCurrentIndex(page.mode.findData("local"))
    page.prompt.setPlainText("Add a student")
    page.request()
    deadline = time.monotonic() + 2
    while (page.busy or WORKERS) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert page.current and page.apply_button.isEnabled()
    assert not ops.entities("students", "From local model")
    page.apply()
    assert ops.entities("students", "From local model")
    window.close()


def test_remaining_summary_counts_only_future_scheduled(workspace):
    from datetime import date, timedelta

    repo, ops, student, teacher, room = workspace
    day = (date.today() + timedelta(days=10)).isoformat()
    a = ops.save_lesson(
        dict(
            student_id=student,
            teacher_id=teacher,
            room_id=room,
            starts=day + "T09:00:00",
            ends=day + "T10:00:00",
        )
    )
    b = ops.save_lesson(
        dict(
            student_id=student,
            teacher_id=teacher,
            room_id=room,
            starts=day + "T10:00:00",
            ends=day + "T11:00:00",
        )
    )
    ops.cancel_lesson(b)
    engine = ActionEngine(repo)
    actions = engine.shortcut("How many upcoming sessions does Emma Lee have?", day)
    preview = engine.preview(actions)
    assert not preview.writing
    assert preview.results[0]["result"]["remaining_sessions"] == 1
    assert (
        preview.results[0]["result"]["next_lesson"]
        == next(r for r in ops.lessons() if r["id"] == a)["starts"]
    )


def test_bundled_schema_names_types_and_lookup_budget(workspace):
    from academy_os.bundled_ai import (
        compact_context,
        constrain_names,
        planning_schema,
        request_catalog,
    )

    repo, *_ = workspace
    catalog = request_catalog("Register a student called Alice.", ActionEngine(repo).catalog())
    assert list(catalog) == ["create_student"]
    schema = planning_schema(catalog)
    constrain_names(schema, "Register a student called Alice.")
    args = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"][0]["properties"]["args"]
    assert args["properties"]["name"] == {"const": "Alice"}
    assert args["additionalProperties"] is False and args["required"] == ["name"]
    context = {"students": [{"id": i, "name": f"Person {i}"} for i in range(200)]}
    compact = compact_context(context, "Please archive Person 199")
    assert len(context["students"]) == 200
    assert compact["students"][0]["id"] == 199
    assert compact["lookup_incomplete"]


def test_bundled_contract_auth_and_owned_lifecycle(workspace):
    from academy_os.bundled_ai import Runtime

    repo, *_ = workspace
    runtime = Runtime()
    captured = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, size):
            return json.dumps(
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {
                                "content": json.dumps(
                                    {
                                        "actions": [command("create_student", name="Alice")],
                                        "clarification": "",
                                    }
                                )
                            },
                        }
                    ]
                }
            ).encode()

    class Opener:
        def open(self, request, timeout):
            captured.append(request)
            return Response()

    class OwnedProcess:
        terminated = False

        def terminate(self):
            self.terminated = True

        def wait(self, timeout):
            pass

    runtime.opener = Opener()
    runtime.start = lambda: None
    runtime.endpoint = "http://127.0.0.1:43210"
    runtime.key = "temporary-test-key"
    owned = OwnedProcess()
    runtime.process = owned
    try:
        result = runtime.plan("Register Alice", {}, ActionEngine(repo).catalog(), "en")
        assert result["actions"][0]["args"]["name"] == "Alice"
        assert captured[0].get_header("Authorization") == "Bearer temporary-test-key"
        assert captured[0].full_url.startswith("http://127.0.0.1:")
        assert not Operations(repo.db).entities("students", "Alice")
    finally:
        runtime.close()
    assert owned.terminated and runtime.process is None and runtime.timer is None


def test_bundled_ui_review_and_cancel(app, workspace, monkeypatch):
    import time

    from academy_os import bundled_ai
    from academy_os.assistant_ui import WORKERS
    from academy_os.ui import MainWindow

    repo, ops, *_ = workspace
    monkeypatch.setattr(bundled_ai, "available", lambda: True)
    monkeypatch.setattr(
        bundled_ai,
        "plan",
        lambda **kwargs: {
            "actions": [command("create_student", name="Bundled Student")],
            "clarification": "",
        },
    )
    window = MainWindow(repo)
    page = window.operation_pages["assistant_page"]
    assert page.mode.currentData() == "bundled"
    page.prompt.setPlainText("Please register a new student named Bundled Student.")
    page.request()
    deadline = time.monotonic() + 2
    while (page.busy or WORKERS) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert page.current and page.apply_button.isEnabled()
    assert not ops.entities("students", "Bundled Student")
    page.discard()
    page.busy = True
    page.discard()
    page.model_result(
        {"actions": [command("create_student", name="Late result")], "clarification": ""}
    )
    assert page.current is None and not ops.entities("students", "Late result")
    window.close()


def test_invented_person_name_requires_clarification():
    from academy_os.bundled_ai import grounded_proposal

    result = {"actions": [command("create_student", name="student_name")], "clarification": ""}
    guarded = grounded_proposal("Register a student", result, "en")
    assert not guarded["actions"] and guarded["clarification"]
    result = {"actions": [command("create_student", name="سارا احمدی")], "clarification": ""}
    assert grounded_proposal("سارا احمدی را ثبت کن", result, "en") == result
