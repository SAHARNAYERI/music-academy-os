import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from academy_os.accounts import Accounts, system_access
from academy_os.assistant import ActionEngine
from academy_os.business import Operations
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository


@pytest.fixture
def workspace(tmp_path):
    db = Database(tmp_path / "academy.db")
    repo = Repository(db)
    repo.save(Academy(name="Test Academy"), Theme(), "en")
    accounts = Accounts(db)
    recovery = accounts.create("owner", "long-password", "owner")
    accounts.login("owner", "long-password")
    yield repo, accounts, recovery
    db.close()


def test_roles_authoritative_and_statement_cache_invalidated(workspace):
    repo, accounts, _ = workspace
    ops = Operations(repo.db)
    accounts.create("manager", "manager-password", "manager")
    accounts.create("viewer", "viewer-password", "viewer")
    ops.save_entity("students", dict(name="Owner student"))
    accounts.login("manager", "manager-password")
    ops.save_entity("students", dict(name="Manager student"))
    with pytest.raises(sqlite3.DatabaseError):
        repo.save(Academy(name="Hijack"), Theme(), "en")
    with pytest.raises(ValueError, match="owner_required"):
        accounts.create("intruder", "long-password", "owner")
    accounts.login("viewer", "viewer-password")
    assert len(ops.entities("students")) == 2
    with pytest.raises(sqlite3.DatabaseError):
        ops.save_entity("students", dict(name="Viewer student"))
    with pytest.raises(sqlite3.DatabaseError):
        repo.db.connection.execute("SELECT password_hash FROM user_accounts")
    accounts.logout()
    with pytest.raises(sqlite3.DatabaseError):
        ops.entities("students")
    accounts.login("owner", "long-password")
    ops.save_entity("students", dict(name="Owner again"))
    assert len(ops.entities("students")) == 3


def test_recovery_rotates_and_password_not_journalled(workspace):
    repo, accounts, recovery = workspace
    replacement = accounts.recover("owner", recovery, "replacement-password")
    with pytest.raises(ValueError, match="login_invalid"):
        accounts.recover("owner", recovery, "another-password")
    with pytest.raises(ValueError, match="login_invalid"):
        accounts.login("owner", "long-password")
    accounts.login("owner", "replacement-password")
    assert replacement != recovery
    with system_access(repo.db):
        journal = str(repo.db.connection.execute("SELECT * FROM security_events").fetchall())
    assert "replacement-password" not in journal and recovery not in journal


def test_lockout_persisted_and_last_owner_guard(workspace):
    _, accounts, _ = workspace
    now = datetime.now(UTC)
    for _ in range(5):
        with pytest.raises(ValueError, match="login_invalid"):
            accounts.login("owner", "wrong", now)
    with pytest.raises(ValueError, match="login_locked"):
        accounts.login("owner", "long-password", now)
    accounts.login("owner", "long-password", now + timedelta(seconds=61))
    with pytest.raises(ValueError, match="last_owner"):
        accounts.set_active("owner", False)


def test_actor_and_ai_review_bound_to_account(workspace):
    repo, accounts, _ = workspace
    engine = ActionEngine(repo)
    preview = engine.preview([dict(tool="create_student", args=dict(name="Alice"))])
    accounts.create("manager", "manager-password", "manager")
    accounts.login("manager", "manager-password")
    with pytest.raises(ValueError, match="plan_stale"):
        engine.apply(preview.token)
    Operations(repo.db).save_entity("students", dict(name="Manager student"))
    actor = repo.db.connection.execute(
        "SELECT actor FROM audit_events WHERE entity='students' ORDER BY id DESC LIMIT 1"
    ).fetchone()[0]
    assert actor == "manager"


def test_migration_and_access_survive_reopen(workspace):
    repo, accounts, _ = workspace
    path = repo.db.directory / "academy.db"
    second = Database(path)
    try:
        assert second.security_enabled and second.user is None
        with pytest.raises(sqlite3.DatabaseError):
            Operations(second).entities("students")
        Accounts(second).login("owner", "long-password")
        assert second.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    finally:
        second.close()


def test_trial_clock_and_expiry(workspace):
    from academy_os.licensing import LicenseManager

    repo, _, _ = workspace
    manager = LicenseManager(repo, release=True)
    assert manager.status("2026-10-01")["days"] == 30
    assert manager.status("2026-10-30")["days"] == 1
    assert manager.status("2026-10-31")["state"] == "license_required"
    assert manager.status("2026-10-29")["state"] == "license_clock"
    (repo.db.directory / "trial.state").write_bytes(b"corrupt")
    assert manager.status("2026-11-01")["state"] == "license_clock"


def test_secure_restore_requires_owner_and_relogin(workspace, tmp_path):
    from academy_os.data_tools import Backups

    repo, accounts, _ = workspace
    backups = Backups(repo)
    path = tmp_path / "snapshot.zip"
    backups.create(path)
    accounts.create("manager", "manager-password", "manager")
    accounts.login("manager", "manager-password")
    with pytest.raises(ValueError, match="owner_required"):
        backups.restore(path)
    accounts.login("owner", "long-password")
    backups.restore(path)
    assert repo.db.user is None and repo.db.security_enabled
    accounts.login("owner", "long-password")
    assert repo.academy().name == "Test Academy"


def test_license_expiry_blocks_backend_and_activation_recovers(workspace):
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from academy_os.licensing import LicenseManager, canonical

    repo, accounts, _ = workspace
    key = Ed25519PrivateKey.generate()
    manager = LicenseManager(repo, key.public_key(), release=True)
    manager.status("2026-10-01")
    assert manager.status("2026-10-31")["state"] == "license_required"
    repo.db.write_enabled = False
    repo.db.install_authorizer()
    with pytest.raises(sqlite3.DatabaseError):
        Operations(repo.db).save_entity("students", dict(name="Blocked"))
    payload = dict(
        academy_id=manager.academy_id(),
        plan="Signature",
        starts="2026-10-01",
        expires="2027-10-01",
        license_id="test-license",
    )
    document = dict(
        payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode()
    )
    manager.activate(document, "2026-10-31")
    Operations(repo.db).save_entity("students", dict(name="Licensed"))
    assert manager.status("2026-10-31")["state"] == "licensed"


def test_legacy_restore_ui_creates_owner(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from academy_os import ui

    db = Database(tmp_path / "legacy.db")
    repo = Repository(db)
    repo.save(Academy(name="Legacy"), Theme(), "en")
    window = ui.MainWindow(repo)
    calls = []

    class FakeLogin:
        def __init__(self, repository, translator, create=False, parent=None):
            calls.append(create)

        def exec(self):
            accounts = Accounts(db)
            accounts.create("restored-owner", "restoration-password", "owner")
            accounts.login("restored-owner", "restoration-password")
            return QDialog.Accepted

    monkeypatch.setattr(ui, "LoginDialog", FakeLogin)
    window.restored()
    assert calls == [True] and db.user["role"] == "owner"
    window.close()
    db.close()


def test_auto_lock_cannot_be_cancelled_by_dirty_form(app, workspace, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from academy_os import ui

    repo, _, _ = workspace
    window = ui.MainWindow(repo)
    window.show()
    app.processEvents()
    window.editor.set_value("radius", 30)
    monkeypatch.setattr(
        window, "confirm_discard", lambda: pytest.fail("Automatic lock must not ask to discard")
    )

    class RejectLogin:
        def __init__(self, *args, **kwargs):
            pass

        def exec(self):
            return QDialog.Rejected

    monkeypatch.setattr(ui, "LoginDialog", RejectLogin)
    window.lock_workspace(automatic=True)
    assert repo.db.user is None and not window.isVisible()
