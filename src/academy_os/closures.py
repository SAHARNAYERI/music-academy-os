"""Explicit academy closures; preview affected lessons before changing any attendance."""

from datetime import date, datetime
from uuid import uuid4

from academy_os.business import Operations
from academy_os.storage import Repository
from academy_os.transactions import JoinedDatabase


class Closures:
    def __init__(self, db):
        self.db = db
        self.repo = Repository(db)

    def rows(self):
        return sorted(self.repo.setting("academy_closures", []), key=lambda r: r["first"])

    def save(self, first, last, title, record_id=None):
        date.fromisoformat(first)
        date.fromisoformat(last)
        if first > last or not title.strip():
            raise ValueError("closure_invalid")
        rows = self.rows()
        if record_id and not any(r["id"] == record_id for r in rows):
            raise ValueError("record_missing")
        record_id = record_id or uuid4().hex
        rows = [r for r in rows if r["id"] != record_id]
        rows.append(dict(id=record_id, first=first, last=last, title=title.strip()[:150]))
        self.repo.set_setting("academy_closures", rows)
        return record_id

    def remove(self, record_id):
        self.repo.set_setting("academy_closures", [r for r in self.rows() if r["id"] != record_id])

    def on(self, day):
        return [r for r in self.rows() if r["first"] <= day <= r["last"]]

    def affected(self, record_id):
        closure = next((r for r in self.rows() if r["id"] == record_id), None)
        if not closure:
            raise ValueError("record_missing")
        return [
            r
            for r in Operations(self.db).lessons()
            if r["status"] == "scheduled"
            and closure["first"] <= r["starts"][:10] <= closure["last"]
        ]

    def cancel_pending(self, record_id, now):
        """Never cancel completed, running or attendance-confirmed lessons."""
        eligible = [
            r
            for r in self.affected(record_id)
            if r["attendance"] == "pending" and datetime.fromisoformat(r["starts"]) > now
        ]
        with self.db.connection:
            joined = Operations(JoinedDatabase(self.db))
            for row in eligible:
                joined.cancel_lesson(row["id"])
        return len(eligible)


def mark_pending_batch(db, lesson_ids, state, now):
    """A reviewed batch only marks finished, scheduled, still-pending lessons."""
    if state not in ("present", "absent", "excused"):
        raise ValueError("attendance_invalid")
    ids = set(lesson_ids)
    rows = [r for r in Operations(db).lessons() if r["id"] in ids]
    if len(rows) != len(ids) or any(
        r["status"] != "scheduled"
        or r["attendance"] != "pending"
        or datetime.fromisoformat(r["ends"]) > now
        for r in rows
    ):
        raise ValueError("batch_attendance_invalid")
    with db.connection:
        joined = Operations(JoinedDatabase(db))
        for row in rows:
            joined.mark_attendance(row["id"], state)
    return len(rows)
