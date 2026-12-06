"""Owner-only backup schedules, history and recoverable factory reset."""

import calendar
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from academy_os.accounts import Accounts, system_access
from academy_os.data_tools import Backups
from academy_os.storage import Database, Repository

INTERVALS = (0, 1, 7, 15, 30)


def record_backup(repository, path, kind):
    Accounts(repository.db).require_owner()
    history = repository.setting("backup_history", [])
    history.append(
        dict(
            path=str(Path(path).resolve()),
            created=datetime.now(ZoneInfo(repository.academy().timezone)).isoformat(
                timespec="seconds"
            ),
            kind=kind,
        )
    )
    # Backup remains available after licence expiry. Only trusted backup metadata is
    # written here, without enabling any business writes in the expired workspace.
    with system_access(repository.db):
        repository.set_setting("backup_history", history[-200:])
        repository.set_setting("last_backup_file", str(Path(path).resolve()))


def scheduled_backup(repository, now=None):
    db = repository.db
    if db.security_enabled and (not db.user or db.user["role"] != "owner" or not db.write_enabled):
        return None
    interval = repository.setting(
        "backup_interval", 1 if repository.setting("daily_backup", False) else 0
    )
    if interval not in INTERVALS:
        raise ValueError("backup_invalid")
    if not interval:
        return None
    academy = repository.academy()
    now = now or datetime.now(ZoneInfo(academy.timezone))
    latest = repository.setting("last_backup_day", "")
    if latest:
        previous = date.fromisoformat(latest)
        if interval == 30:
            month = previous.month % 12 + 1
            year = previous.year + (previous.month == 12)
            due = date(year, month, min(previous.day, calendar.monthrange(year, month)[1]))
            if now.date() < due:
                return None
        elif (now.date() - previous).days < interval:
            return None
    folder = Path(academy.backup_folder) if academy.backup_folder else db.directory / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("academy-" + now.strftime("%Y%m%d-%H%M%S-%f") + ".zip")
    Backups(repository).create(target)
    repository.set_setting("last_backup_day", now.date().isoformat())
    record_backup(repository, target, "automatic")
    return target


def factory_reset(repository, confirmation):
    Accounts(repository.db).require_owner()
    if confirmation != "RESET":
        raise ValueError("reset_confirmation")
    db = repository.db
    live = Path(db.connection.execute("PRAGMA database_list").fetchone()[2])
    safety = db.directory / ("before-reset-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".zip")
    Backups(repository).create(safety)
    Backups(repository).inspect(safety)
    # Keep installation entitlement identity and trial state: reset is not trial renewal.
    preserved = {
        key: repository.setting(key)
        for key in ("academy_id", "license")
        if repository.setting(key) is not None
    }
    with tempfile.TemporaryDirectory(dir=db.directory) as directory:
        staged = Path(directory) / "factory.sqlite3"
        fresh = Database(staged)
        try:
            new_repo = Repository(fresh)
            for key, value in preserved.items():
                new_repo.set_setting(key, value)
            fresh.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            fresh.close()
        with system_access(db):
            db.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.close()
        try:
            os.replace(staged, live)
        finally:
            db.adopt(Database(live))
    return safety
