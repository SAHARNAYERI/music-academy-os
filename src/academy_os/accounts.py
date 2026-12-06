"""Local application accounts. Passwords protect app access, not raw SQLite files."""

import base64
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

ITERATIONS = 600_000
ROLES = ("owner", "manager", "viewer")
SCHEMA = (
    """CREATE TABLE user_accounts(id INTEGER PRIMARY KEY,username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('owner','manager','viewer')),
    salt TEXT NOT NULL,password_hash TEXT NOT NULL, recovery_hash TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1, failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE security_events(id INTEGER PRIMARY KEY,occurred TEXT NOT NULL
    DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),username TEXT NOT NULL,event TEXT NOT NULL)""",
    """CREATE TRIGGER security_no_update BEFORE UPDATE ON security_events
    BEGIN SELECT RAISE(ABORT,'security_append_only'); END""",
    """CREATE TRIGGER security_no_delete BEFORE DELETE ON security_events
    BEGIN SELECT RAISE(ABORT,'security_append_only'); END""",
)


def password_record(password):
    pin = (
        isinstance(password, str)
        and password.isascii()
        and password.isdecimal()
        and 4 <= len(password) <= 8
    )
    if not isinstance(password, str) or (not pin and len(password) < 10) or len(password) > 256:
        raise ValueError("password_short")
    salt = secrets.token_bytes(32)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return base64.b64encode(salt).decode(), base64.b64encode(digest).decode()


def check_password(password, row):
    if len(password) > 256:
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), base64.b64decode(row["salt"]), ITERATIONS
    )
    return hmac.compare_digest(actual, base64.b64decode(row["password_hash"]))


@contextmanager
def system_access(database):
    database.system_depth += 1
    database.install_authorizer()
    try:
        yield
    finally:
        database.system_depth -= 1
        database.install_authorizer()


class Accounts:
    def __init__(self, database):
        self.db = database

    def count(self):
        with system_access(self.db):
            return self.db.connection.execute("SELECT COUNT(*) FROM user_accounts").fetchone()[0]

    def require_owner(self):
        if self.count() and (not self.db.user or self.db.user["role"] != "owner"):
            raise ValueError("owner_required")

    def event(self, username, event):
        self.db.connection.execute(
            "INSERT INTO security_events(username,event) VALUES(?,?)", (username, event)
        )

    def create(self, username, password, role="manager"):
        self.require_owner()
        username = username.strip()
        if not username or len(username) > 80 or role not in ROLES:
            raise ValueError("account_invalid")
        if self.count() == 0 and role != "owner":
            raise ValueError("owner_required")
        salt, digest = password_record(password)
        recovery = secrets.token_hex(16) if role == "owner" else ""
        recovery_hash = hashlib.sha256(recovery.encode()).hexdigest() if recovery else ""
        with system_access(self.db), self.db.connection:
            try:
                self.db.connection.execute(
                    "INSERT INTO user_accounts(username,role,salt,password_hash,recovery_hash) "
                    "VALUES(?,?,?,?,?)",
                    (username, role, salt, digest, recovery_hash),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("account_invalid") from exc
            self.event(username, "ACCOUNT_CREATED")
        self.db.security_enabled = True
        self.db.install_authorizer()
        return recovery

    def login(self, username, password, now=None):
        now = now or datetime.now(UTC)
        username = username.strip()
        with system_access(self.db), self.db.connection:
            self.db.connection.row_factory = sqlite3.Row
            row = self.db.connection.execute(
                "SELECT * FROM user_accounts WHERE username=?", (username,)
            ).fetchone()
            self.db.connection.row_factory = None
            if row and row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now:
                raise ValueError("login_locked")
            if not row:
                # Similar work for unknown usernames, so failures do not disclose accounts.
                hashlib.pbkdf2_hmac("sha256", password[:256].encode(), b"0" * 32, ITERATIONS)
            valid = row and row["active"] and check_password(password, row)
            if not valid:
                if row:
                    failures = row["failures"] + 1
                    until = (now + timedelta(seconds=60)).isoformat() if failures >= 5 else ""
                    self.db.connection.execute(
                        "UPDATE user_accounts SET failures=?,locked_until=? WHERE id=?",
                        (failures, until, row["id"]),
                    )
                self.event(username[:80], "LOGIN_FAILED")
            else:
                self.db.connection.execute(
                    "UPDATE user_accounts SET failures=0,locked_until='' WHERE id=?", (row["id"],)
                )
                self.event(username, "LOGIN_OK")
        if not valid:
            raise ValueError("login_invalid")
        self.db.user = dict(username=username, role=row["role"])
        self.db.install_authorizer()
        with system_access(self.db), self.db.connection:
            import json

            self.db.connection.execute(
                "INSERT INTO settings(key,value) VALUES('last_username',?) ON CONFLICT(key) "
                "DO UPDATE SET value=excluded.value",
                (json.dumps(username),),
            )
        return self.db.user

    def profiles(self):
        with system_access(self.db):
            return [
                row[0]
                for row in self.db.connection.execute(
                    "SELECT username FROM user_accounts WHERE active=1 "
                    "ORDER BY role='owner' DESC,username"
                )
            ]

    def logout(self):
        self.db.user = None
        self.db.install_authorizer()

    def users(self):
        self.require_owner()
        with system_access(self.db):
            return [
                dict(username=r[0], role=r[1], active=bool(r[2]))
                for r in self.db.connection.execute(
                    "SELECT username,role,active FROM user_accounts ORDER BY username"
                )
            ]

    def set_active(self, username, active):
        self.require_owner()
        with system_access(self.db), self.db.connection:
            row = self.db.connection.execute(
                "SELECT role,active FROM user_accounts WHERE username=?", (username,)
            ).fetchone()
            if not row:
                raise ValueError("account_invalid")
            owners = self.db.connection.execute(
                "SELECT COUNT(*) FROM user_accounts WHERE role='owner' AND active=1"
            ).fetchone()[0]
            if not active and row[0] == "owner" and row[1] and owners <= 1:
                raise ValueError("last_owner")
            if self.db.user["username"] == username and not active:
                raise ValueError("last_owner")
            self.db.connection.execute(
                "UPDATE user_accounts SET active=? WHERE username=?", (int(active), username)
            )
            self.event(username, "ACCOUNT_ENABLED" if active else "ACCOUNT_DISABLED")

    def change_my_password(self, current, replacement):
        if not self.db.user:
            raise ValueError("login_invalid")
        username = self.db.user["username"]
        salt, digest = password_record(replacement)
        self.login(username, current)
        with system_access(self.db), self.db.connection:
            self.db.connection.execute(
                "UPDATE user_accounts SET salt=?,password_hash=? WHERE username=?",
                (salt, digest, username),
            )
            self.event(username, "PASSWORD_CHANGED")

    def reset_password(self, username, password):
        self.require_owner()
        salt, digest = password_record(password)
        with system_access(self.db), self.db.connection:
            cursor = self.db.connection.execute(
                "UPDATE user_accounts SET salt=?,password_hash=?,failures=0,locked_until='' "
                "WHERE username=?",
                (salt, digest, username),
            )
            if not cursor.rowcount:
                raise ValueError("account_invalid")
            self.event(username, "PASSWORD_RESET")

    def recover(self, username, recovery, password):
        salt, digest = password_record(password)
        with system_access(self.db), self.db.connection:
            row = self.db.connection.execute(
                "SELECT recovery_hash FROM user_accounts WHERE username=? AND role='owner' AND "
                "active=1",
                (username,),
            ).fetchone()
            if (
                not row
                or not row[0]
                or not hmac.compare_digest(
                    row[0], hashlib.sha256(recovery.strip().encode()).hexdigest()
                )
            ):
                raise ValueError("login_invalid")
            replacement = secrets.token_hex(16)
            self.db.connection.execute(
                "UPDATE user_accounts SET "
                "salt=?,password_hash=?,recovery_hash=?,failures=0,locked_until='' WHERE "
                "username=?",
                (salt, digest, hashlib.sha256(replacement.encode()).hexdigest(), username),
            )
            self.event(username, "OWNER_RECOVERED")
        return replacement
