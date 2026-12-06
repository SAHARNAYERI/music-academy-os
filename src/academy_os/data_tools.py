"""Reviewed CSV migration and verified, portable SQLite/branding backup packages."""

import csv
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from academy_os.assistant import ActionEngine
from academy_os.business import Operations
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository


class StudentImport:
    def __init__(self, repository):
        self.repo = repository
        self.engine = ActionEngine(repository)

    def preview(self, path):
        path = Path(path)
        if path.stat().st_size > 8_000_000:
            raise ValueError("import_invalid")
        content = path.read_text(encoding="utf-8-sig")
        reader = csv.DictReader(io.StringIO(content, newline=""))
        allowed = {
            "name",
            "instrument",
            "level",
            "phone",
            "email",
            "guardian",
            "birthday",
            "address",
            "notes",
            "teacher_id",
        }
        if (
            not reader.fieldnames
            or len(set(reader.fieldnames)) != len(reader.fieldnames)
            or "name" not in reader.fieldnames
            or not set(reader.fieldnames) <= allowed
        ):
            raise ValueError("import_invalid")
        existing = {
            r["name"].strip().casefold()
            for r in Operations(self.repo.db).entities("students", include_archived=True)
        }
        names = set()
        actions = []
        for row in reader:
            if len(actions) >= 500 or None in row or any(v is None for v in row.values()):
                raise ValueError("import_invalid")
            values = {k: v.strip() for k, v in row.items()}
            name = values.get("name", "").casefold()
            if not name or name in existing or name in names:
                raise ValueError("import_duplicate")
            names.add(name)
            if "teacher_id" in values:
                try:
                    values["teacher_id"] = (
                        int(values["teacher_id"]) if values["teacher_id"] else None
                    )
                except ValueError as exc:
                    raise ValueError("import_invalid") from exc
            actions.append(dict(tool="create_student", args=values))
        return self.engine.preview(actions, max_actions=500)

    def apply(self, token):
        return self.engine.apply(token)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Backups:
    def __init__(self, repository):
        self.repo = repository

    def create(self, path):
        from academy_os.accounts import Accounts

        Accounts(self.repo.db).require_owner()
        target = Path(path)
        if (
            target.resolve()
            == Path(self.repo.db.connection.execute("PRAGMA database_list").fetchone()[2]).resolve()
        ):
            raise ValueError("backup_invalid")
        # A temp file in the target directory allows atomic replacement of the final ZIP.
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.repo.db.directory) as folder:
            directory = Path(folder)
            database = directory / "database.sqlite3"
            destination = sqlite3.connect(database)
            self.repo.db.connection.backup(destination)
            destination.close()
            files = {"database.sqlite3": database.read_bytes()}
            for asset in (self.repo.db.directory / "assets").glob("*"):
                if asset.is_file() and re.fullmatch(
                    r"[a-f0-9]{64}\.(png|jpg|jpeg|webp|bmp|gif)", asset.name
                ):
                    files["assets/" + asset.name] = asset.read_bytes()
            manifest = dict(
                format="academy-os-backup",
                version=1,
                schema=13,
                academy=self.repo.academy().name,
                files={name: digest(content) for name, content in files.items()},
            )
            fd, temporary = tempfile.mkstemp(
                prefix=".academy-backup-", suffix=".tmp", dir=target.parent
            )
            os.close(fd)
            try:
                with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
                    for name, content in files.items():
                        archive.writestr(name, content)
                    archive.writestr(
                        "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
                    )
                os.replace(temporary, target)
            finally:
                if Path(temporary).exists():
                    Path(temporary).unlink()
        return manifest

    def inspect(self, path):
        with ZipFile(path) as archive:
            infos = archive.infolist()
            if (
                len(infos) > 2000
                or len({r.filename for r in infos}) != len(infos)
                or sum(r.file_size for r in infos) > 512_000_000
                or any(r.file_size > 128_000_000 for r in infos)
            ):
                raise ValueError("backup_invalid")
            names = {r.filename for r in infos}
            if "manifest.json" not in names or "database.sqlite3" not in names:
                raise ValueError("backup_invalid")
            if archive.getinfo("manifest.json").file_size > 1_000_000:
                raise ValueError("backup_invalid")
            manifest = json.loads(archive.read("manifest.json"))
            if (
                manifest.get("format") != "academy-os-backup"
                or manifest.get("version") != 1
                or not isinstance(manifest.get("files"), dict)
                or set(manifest["files"]) != names - {"manifest.json"}
            ):
                raise ValueError("backup_invalid")
            for name, expected in manifest["files"].items():
                if name != "database.sqlite3" and not re.fullmatch(
                    r"assets/[a-f0-9]{64}\.(png|jpg|jpeg|webp|bmp|gif)", name
                ):
                    raise ValueError("backup_invalid")
                if digest(archive.read(name)) != expected:
                    raise ValueError("backup_invalid")
            with tempfile.TemporaryDirectory(dir=self.repo.db.directory) as folder:
                database = Path(folder) / "database.sqlite3"
                database.write_bytes(archive.read("database.sqlite3"))
                connection = sqlite3.connect(database)
                try:
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                    if (
                        not 1 <= version <= 14
                        or connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                        or connection.execute("PRAGMA foreign_key_check").fetchall()
                    ):
                        raise ValueError("backup_invalid")
                    academy = Academy(
                        **json.loads(
                            connection.execute("SELECT payload FROM academy WHERE id=1").fetchone()[
                                0
                            ]
                        )
                    )
                    academy.validate()
                    manifest["academy"] = academy.name
                    manifest["students"] = (
                        connection.execute("SELECT COUNT(*) FROM students").fetchone()[0]
                        if version >= 2
                        else 0
                    )
                    manifest["schema"] = version
                finally:
                    connection.close()
            return manifest

    def restore(self, path):
        if self.repo.db.security_enabled and (
            not self.repo.db.user or self.repo.db.user["role"] != "owner"
        ):
            raise ValueError("owner_required")
        manifest = self.inspect(path)
        directory = self.repo.db.directory
        current_path = Path(self.repo.db.connection.execute("PRAGMA database_list").fetchone()[2])
        safety = directory / (
            "before-restore-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".zip"
        )
        self.create(safety)
        with tempfile.TemporaryDirectory(dir=directory) as folder:
            staged = Path(folder)
            with ZipFile(path) as archive:
                for name in manifest["files"]:
                    destination = staged / name
                    destination.parent.mkdir(exist_ok=True)
                    destination.write_bytes(archive.read(name))
            db = Database(staged / "database.sqlite3")
            db.system_depth = 1  # The authenticated owner restores into an isolated staging DB.
            db.install_authorizer()
            repo = Repository(db)

            def relocate(theme):
                model = Theme(**theme)
                for key in ("logo", "banner", "background_image"):
                    value = getattr(model, key)
                    if value:
                        name = Path(value).name
                        if not (staged / "assets" / name).is_file():
                            raise ValueError("backup_missing_asset")
                        setattr(model, key, str((directory / "assets" / name).resolve()))
                model.validate()
                return asdict(model)

            try:
                with db.connection:
                    theme = relocate(repo.theme().dictionary())
                    db.connection.execute(
                        "UPDATE theme SET payload=? WHERE id=1", (json.dumps(theme),)
                    )
                    repo.set_setting("daily_backup", False)
                    repo.set_setting("backup_interval", 0)
                    library = repo.setting("theme_library", {})
                    if library:
                        library = {name: relocate(value) for name, value in library.items()}
                        db.connection.execute(
                            "UPDATE settings SET value=? WHERE key='theme_library'",
                            (json.dumps(library),),
                        )
                    db.connection.execute(
                        "INSERT INTO audit_events(entity,record_id,operation,after_json) "
                        "VALUES('system','0','RESTORE',?)",
                        (json.dumps({"safety_backup": safety.name}),),
                    )
                db.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                db.close()
            # Managed assets are additive: current assets and the safety backup are preserved.
            assets = directory / "assets"
            assets.mkdir(exist_ok=True)
            for asset in (staged / "assets").glob("*"):
                shutil.copy2(asset, assets / asset.name)
            self.repo.db.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.repo.db.close()
            try:
                os.replace(staged / "database.sqlite3", current_path)
            finally:
                reopened = Database(current_path)
                self.repo.db.adopt(reopened)
        return safety
