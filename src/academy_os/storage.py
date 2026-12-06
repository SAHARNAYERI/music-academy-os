"""Versioned SQLite persistence; one transactional boundary for setup and settings."""

import copy
import hashlib
import json
import shutil
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from academy_os.accounts import SCHEMA as ACCOUNTS_SCHEMA
from academy_os.audit import install as install_audit
from academy_os.audit import install_triggers
from academy_os.billing import SCHEMA as BILLING_SCHEMA
from academy_os.business import CONFLICT_TRIGGERS, SCHEMA
from academy_os.equipment import SCHEMA as EQUIPMENT_SCHEMA
from academy_os.journey import SCHEMA as JOURNEY_SCHEMA
from academy_os.models import Academy, Theme


class Database:
    def __init__(self, path: Path):
        self.user = None
        self.security_enabled = False
        self.system_depth = 0
        self.write_enabled = True
        self.directory = path.parent
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.create_function("current_actor", 0, lambda: self.actor)
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA busy_timeout=5000")
        version = self.connection.execute("PRAGMA user_version").fetchone()[0]
        if version > 14:
            self.connection.close()
            raise RuntimeError("Database belongs to a newer application version")
        if version and version < 14:
            snapshot = path.with_name(
                path.name + datetime.now().strftime(".pre-v14-%Y%m%d%H%M%S%f")
            )
            backup = sqlite3.connect(snapshot)
            self.connection.backup(backup)
            backup.close()
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            if version < 1:
                for statement in (
                    "CREATE TABLE academy(id INTEGER PRIMARY KEY CHECK(id=1),"
                    "payload TEXT NOT NULL)",
                    "CREATE TABLE theme(id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL)",
                    "CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)",
                ):
                    self.connection.execute(statement)
            if version < 2:
                for statement in SCHEMA[:3]:
                    self.connection.execute(statement)
            if version < 3:
                for statement in SCHEMA[3:]:
                    self.connection.execute(statement)
            if version < 4:
                for statement in CONFLICT_TRIGGERS:
                    self.connection.execute(statement)
            if version < 5:
                for statement in BILLING_SCHEMA:
                    self.connection.execute(statement)
            if version < 6:
                for statement in (*JOURNEY_SCHEMA, *EQUIPMENT_SCHEMA):
                    self.connection.execute(statement)
                install_audit(self.connection)
            if version < 7:
                self.connection.execute("""CREATE TABLE assistant_runs(id TEXT PRIMARY KEY,
                    created TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    plan_json TEXT NOT NULL,event_start INTEGER NOT NULL,
                    event_end INTEGER NOT NULL)""")
            if version < 8:
                for statement in ACCOUNTS_SCHEMA:
                    self.connection.execute(statement)
                if "actor" not in [
                    r[1] for r in self.connection.execute("PRAGMA table_info(audit_events)")
                ]:
                    self.connection.execute(
                        "ALTER TABLE audit_events ADD COLUMN actor TEXT NOT NULL DEFAULT ''"
                    )
                install_triggers(self.connection)
            if version < 9:
                existing_columns = {
                    r[1] for r in self.connection.execute("PRAGMA table_info(students)")
                }
                for definition in (
                    "duration_minutes INTEGER NOT NULL DEFAULT 60 "
                    "CHECK(duration_minutes BETWEEN 5 AND 480)",
                    "lesson_fee INTEGER NOT NULL DEFAULT 0 CHECK(lesson_fee>=0)",
                    "fee_currency TEXT NOT NULL DEFAULT ''",
                    "purchased_sessions INTEGER NOT NULL DEFAULT 0 CHECK(purchased_sessions>=0)",
                ):
                    if definition.split()[0] not in existing_columns:
                        self.connection.execute("ALTER TABLE students ADD COLUMN " + definition)
                install_triggers(self.connection)
            if version < 10:
                from academy_os.agenda import SCHEMA as AGENDA_SCHEMA

                for statement in AGENDA_SCHEMA:
                    if statement.startswith("ALTER TABLE") and statement.split()[5] in {
                        r[1] for r in self.connection.execute("PRAGMA table_info(lessons)")
                    }:
                        continue
                    self.connection.execute(statement)
                install_triggers(self.connection)
            if version < 11:
                from academy_os.lesson_followup import SCHEMA as FOLLOWUP_SCHEMA

                for statement in FOLLOWUP_SCHEMA:
                    self.connection.execute(statement)
                install_triggers(self.connection)
            if version < 12:
                from academy_os.class_lifecycle import SCHEMA as CLASS_SCHEMA

                for statement in CLASS_SCHEMA:
                    self.connection.execute(statement)
                for operation in ("insert", "update"):
                    self.connection.execute(f"DROP TRIGGER lessons_conflict_{operation}")
                for statement in CONFLICT_TRIGGERS:
                    self.connection.execute(statement)
                install_triggers(self.connection)
            if version < 13:
                from academy_os.manager_finance import SCHEMA as MANAGER_SCHEMA
                from academy_os.manager_finance import install_allocations

                install_allocations(self.connection)
                for statement in MANAGER_SCHEMA:
                    self.connection.execute(statement)
                install_triggers(self.connection)
            if version < 14:
                from academy_os.conductor import SCHEMA as CONDUCTOR_SCHEMA

                for statement in CONDUCTOR_SCHEMA:
                    self.connection.execute(statement)
                install_triggers(self.connection)
            self.connection.execute("PRAGMA user_version=14")
        self.security_enabled = bool(
            self.connection.execute("SELECT COUNT(*) FROM user_accounts").fetchone()[0]
        )
        self.install_authorizer()

    @property
    def actor(self):
        return self.user["username"] if self.user else "system"

    def install_authorizer(self):
        import sqlite3

        writes = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}

        def authorize(action, table, column, database, trigger):
            if self.system_depth or not self.security_enabled:
                return sqlite3.SQLITE_OK
            if action in {
                sqlite3.SQLITE_ATTACH,
                sqlite3.SQLITE_DETACH,
                sqlite3.SQLITE_CREATE_TABLE,
                sqlite3.SQLITE_DROP_TABLE,
                sqlite3.SQLITE_ALTER_TABLE,
                sqlite3.SQLITE_CREATE_TRIGGER,
                sqlite3.SQLITE_DROP_TRIGGER,
            }:
                return sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_PRAGMA and column is not None and table != "wal_checkpoint":
                return sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_READ and (
                table == "user_accounts"
                or (not self.user and table not in {"academy", "theme", "settings"})
            ):
                return sqlite3.SQLITE_DENY
            if action in writes:
                role = self.user["role"] if self.user else "locked"
                if table in {"user_accounts", "security_events"}:
                    return sqlite3.SQLITE_DENY
                if role in {"locked", "viewer"}:
                    return sqlite3.SQLITE_DENY
                if role != "owner" and table in {"academy", "theme", "settings"}:
                    return sqlite3.SQLITE_DENY
                if not self.write_enabled and table not in {"settings", "security_events"}:
                    return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        self.connection.set_authorizer(authorize)

    def adopt(self, reopened):
        self.connection = reopened.connection
        self.user = None
        self.security_enabled = reopened.security_enabled
        self.connection.create_function("current_actor", 0, lambda: self.actor)
        self.install_authorizer()

    def close(self):
        self.connection.close()


class Repository:
    def __init__(self, database: Database):
        self.db = database

    def setting(self, key, default=None):
        row = self.db.connection.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        with self.db.connection:
            self.db.connection.execute(
                "INSERT INTO settings VALUES(?,?) ON CONFLICT(key) "
                "DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )

    def academy(self):
        row = self.db.connection.execute("SELECT payload FROM academy WHERE id=1").fetchone()
        return Academy(**json.loads(row[0])) if row else None

    def theme(self):
        row = self.db.connection.execute("SELECT payload FROM theme WHERE id=1").fetchone()
        return Theme(**json.loads(row[0])) if row else Theme()

    def save(self, academy: Academy, theme: Theme, language: str):
        academy.validate()
        theme.validate()
        if language not in ("en", "fr"):
            raise ValueError("language_invalid")
        theme = copy.deepcopy(theme)
        for key in ("logo", "banner", "background_image"):
            value = getattr(theme, key)
            if value:
                source = Path(value)
                if not source.is_file():
                    raise ValueError("asset_invalid")
                folder = self.db.directory / "assets"
                folder.mkdir(exist_ok=True)
                digest = hashlib.sha256(source.read_bytes()).hexdigest()
                target = folder / (digest + source.suffix.lower())
                if source.resolve() != target.resolve() and not target.exists():
                    shutil.copy2(source, target)
                setattr(theme, key, str(target.resolve()))
        with self.db.connection:
            for table, model in (("academy", academy), ("theme", theme)):
                self.db.connection.execute(
                    f"INSERT INTO {table}(id,payload) VALUES(1,?) "
                    "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                    (json.dumps(asdict(model)),),
                )
            self.db.connection.execute(
                "INSERT INTO settings VALUES('language',?) ON CONFLICT(key) "
                "DO UPDATE SET value=excluded.value",
                (language,),
            )

    def language(self):
        row = self.db.connection.execute(
            "SELECT value FROM settings WHERE key='language'"
        ).fetchone()
        return row[0] if row else "en"

    def save_named_theme(self, theme):
        theme.validate()
        if not theme.name.strip():
            raise ValueError("person_name_required")
        library = self.setting("theme_library", {})
        owned = copy.deepcopy(theme)
        for key in ("logo", "banner", "background_image"):
            value = getattr(owned, key)
            if not value:
                continue
            source = Path(value)
            if not source.is_file():
                raise ValueError("asset_invalid")
            folder = self.db.directory / "assets"
            folder.mkdir(exist_ok=True)
            target = folder / (
                hashlib.sha256(source.read_bytes()).hexdigest() + source.suffix.lower()
            )
            if source.resolve() != target.resolve() and not target.exists():
                shutil.copy2(source, target)
            setattr(owned, key, str(target.resolve()))
        library[owned.name] = asdict(owned)
        self.set_setting("theme_library", library)

    def named_theme(self, name):
        return Theme(**self.setting("theme_library", {})[name])
