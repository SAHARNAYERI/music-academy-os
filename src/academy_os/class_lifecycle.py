"""Manager-confirmed class outcomes, financial corrections and recoverable deletion."""

import json
from datetime import datetime

from academy_os.business import Operations
from academy_os.lesson_followup import LessonFollowup
from academy_os.storage import Repository
from academy_os.transactions import JoinedDatabase

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS class_state(lesson_id INTEGER PRIMARY KEY REFERENCES lessons(id),
       state TEXT NOT NULL DEFAULT 'scheduled'
       CHECK(state IN('scheduled','started','completed','cancelled')),
       fixed_fee INTEGER NOT NULL CHECK(fixed_fee>=0), currency TEXT NOT NULL,
       planned_minutes INTEGER NOT NULL, started_at TEXT NOT NULL DEFAULT '',
       changed_at TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS trash_items(id INTEGER PRIMARY KEY, kind TEXT NOT NULL,
       record_id INTEGER NOT NULL, snapshot TEXT NOT NULL, deleted_at TEXT NOT NULL,
       UNIQUE(kind,record_id))""",
    """CREATE TABLE IF NOT EXISTS recurring_exclusions(id INTEGER PRIMARY KEY,
       rule_id INTEGER NOT NULL REFERENCES weekly_rules(id),day TEXT NOT NULL,
       UNIQUE(rule_id,day))""",
    """INSERT OR IGNORE INTO class_state(lesson_id,state,fixed_fee,currency,planned_minutes)
       SELECT l.id, CASE WHEN l.status='cancelled' THEN 'cancelled'
       WHEN r.lesson_id IS NOT NULL THEN 'completed' ELSE 'scheduled' END,
       COALESCE(r.fee_minor,CAST(ROUND(s.lesson_fee *
       (julianday(l.ends)-julianday(l.starts))*1440/s.duration_minutes) AS INTEGER)),s.fee_currency,
       CAST(ROUND((julianday(l.ends)-julianday(l.starts))*1440) AS INTEGER)
       FROM lessons l JOIN students s ON s.id=l.student_id
       LEFT JOIN lesson_reviews r ON r.lesson_id=l.id""",
    """CREATE TRIGGER IF NOT EXISTS class_snapshot AFTER INSERT ON lessons BEGIN
       INSERT INTO class_state(lesson_id,fixed_fee,currency,planned_minutes)
       SELECT NEW.id,CAST(ROUND(s.lesson_fee *
       (julianday(NEW.ends)-julianday(NEW.starts))*1440/s.duration_minutes) AS INTEGER),
       s.fee_currency,CAST(ROUND((julianday(NEW.ends)-julianday(NEW.starts))*1440) AS INTEGER)
       FROM students s WHERE s.id=NEW.student_id; END""",
)


class ClassLifecycle(Operations):
    def details(self, lesson_id):
        rows = self.rows("SELECT * FROM class_state WHERE lesson_id=?", (lesson_id,))
        if not rows:
            raise ValueError("record_missing")
        return rows[0]

    def change(
        self,
        lesson_id,
        state,
        minutes,
        fee,
        reason="",
        bill=True,
        now=None,
        agreed_fee=None,
        started_at=None,
        attendance_state="present",
    ):
        """A correction replaces a charge; receipts remain real student credit."""
        if state not in ("scheduled", "started", "completed", "cancelled"):
            raise ValueError("attendance_invalid")
        if attendance_state not in ("present", "absent", "excused"):
            raise ValueError("attendance_invalid")
        if type(minutes) is not int or not 5 <= minutes <= 480:
            raise ValueError("terms_invalid")
        if type(fee) is not int or not 0 <= fee <= 10**13:
            raise ValueError("amount_invalid")
        agreed_fee = fee if agreed_fee is None else agreed_fee
        if type(agreed_fee) is not int or not 0 <= agreed_fee <= 10**13:
            raise ValueError("amount_invalid")
        academy = Repository(self.db).academy()
        from academy_os.agenda import clock

        now = now or clock(academy)
        if started_at is not None:
            try:
                parsed = datetime.fromisoformat(started_at)
                if parsed.tzinfo:
                    raise ValueError("date_invalid")
            except (ValueError, TypeError) as exc:
                raise ValueError("date_invalid") from exc
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            lesson = next((r for r in self.lessons() if r["id"] == lesson_id), None)
            if not lesson:
                raise ValueError("record_missing")
            prior = self.details(lesson_id)
            old = next(
                (r for r in LessonFollowup(self.db).reviews() if r["lesson_id"] == lesson_id), None
            )
            amount = fee if state == "completed" and bill else 0
            if (
                prior["state"] == "completed"
                and (
                    state != "completed"
                    or (old and old["charged"] != amount)
                    or lesson["attendance"] != attendance_state
                )
                and not reason.strip()
            ):
                raise ValueError("correction_reason")
            if state != "cancelled":
                # Reopening cancelled classes checks the same overlap constraints as creation.
                self.db.connection.execute(
                    "UPDATE lessons SET status='scheduled' WHERE id=?", (lesson_id,)
                )
            joined = Operations(JoinedDatabase(self.db))
            charge_id = old["charge_id"] if old else None
            if old and old["paid"] > amount:
                self.db.connection.execute(
                    "DELETE FROM lesson_payments WHERE lesson_id=?", (lesson_id,)
                )
            if not old or old["voided"] or old["charged"] != amount:
                if charge_id and not old["voided"]:
                    joined.void_transaction(charge_id, reason or "Class outcome corrected")
                charge_id = (
                    joined.add_transaction(
                        lesson["student_id"],
                        "charge",
                        amount,
                        academy.currency,
                        lesson["starts"][:10],
                        note=f"Class #{lesson_id} · {minutes} min",
                    )
                    if amount
                    else None
                )
            if amount and prior["currency"] not in ("", academy.currency):
                raise ValueError("terms_invalid")
            attendance = attendance_state if state == "completed" else "pending"
            self.db.connection.execute(
                "INSERT INTO attendance VALUES(?,?,?) ON CONFLICT(lesson_id) "
                "DO UPDATE SET state=excluded.state,note=excluded.note",
                (lesson_id, attendance, reason),
            )
            if state == "completed" or old:
                self.db.connection.execute(
                    "INSERT INTO lesson_reviews VALUES(?,?,?,?,?,?) ON CONFLICT(lesson_id) "
                    "DO UPDATE SET actual_minutes=excluded.actual_minutes,"
                    "fee_minor=excluded.fee_minor,charge_mode=excluded.charge_mode,"
                    "charge_id=excluded.charge_id",
                    (
                        lesson_id,
                        minutes,
                        prior["planned_minutes"],
                        fee,
                        "full" if amount else "none",
                        charge_id,
                    ),
                )
            self.db.connection.execute(
                "UPDATE class_state SET state=?,fixed_fee=?,started_at=?,changed_at=?,reason=? "
                "WHERE lesson_id=?",
                (
                    state,
                    agreed_fee,
                    (started_at or prior["started_at"] or now.isoformat())
                    if state in ("started", "completed")
                    else "",
                    now.isoformat(),
                    reason,
                    lesson_id,
                ),
            )
            if state == "cancelled":
                joined.cancel_lesson(lesson_id)
        return amount


class Trash(Operations):
    def items(self):
        return self.rows("SELECT * FROM trash_items ORDER BY deleted_at DESC,id DESC")

    def put(self, kind, record_id):
        if kind not in ("students", "teachers", "rooms", "lessons"):
            raise ValueError("entity_invalid")
        rows = self.rows(f"SELECT * FROM {kind} WHERE id=?", (record_id,))
        if not rows:
            raise ValueError("record_missing")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            if self.rows(
                "SELECT id FROM trash_items WHERE kind=? AND record_id=?", (kind, record_id)
            ):
                return
            snapshot = rows[0]
            if kind == "students":
                snapshot["_enrollments"] = self.rows(
                    "SELECT id,status FROM enrollments WHERE student_id=? AND status='active'",
                    (record_id,),
                )
                self.db.connection.execute(
                    "UPDATE enrollments SET status='cancelled' WHERE student_id=?",
                    (record_id,),
                )
            self.db.connection.execute(
                "INSERT INTO trash_items(kind,record_id,snapshot,deleted_at) VALUES(?,?,?,?)",
                (kind, record_id, json.dumps(snapshot), datetime.now().isoformat()),
            )
            if kind != "lessons":
                self.db.connection.execute(f"UPDATE {kind} SET active=0 WHERE id=?", (record_id,))
            else:
                self.db.connection.execute(
                    "UPDATE lessons SET status='cancelled' WHERE id=?", (record_id,)
                )
            # No receipt or charge is erased by moving a profile/class to Trash.

    def restore(self, trash_id):
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            entry = next((r for r in self.items() if r["id"] == trash_id), None)
            if not entry:
                raise ValueError("record_missing")
            data = json.loads(entry["snapshot"])
            for enrollment in data.get("_enrollments", []):
                self.db.connection.execute(
                    "UPDATE enrollments SET status=? WHERE id=?",
                    (enrollment["status"], enrollment["id"]),
                )
            if entry["kind"] != "lessons":
                self.db.connection.execute(
                    f"UPDATE {entry['kind']} SET active=? WHERE id=?",
                    (data["active"], entry["record_id"]),
                )
            else:
                self.db.connection.execute(
                    "UPDATE lessons SET status=? WHERE id=?", (data["status"], entry["record_id"])
                )
            self.db.connection.execute("DELETE FROM trash_items WHERE id=?", (trash_id,))
            # Force overlap validation after revealing a profile again.
            key = {"students": "student_id", "teachers": "teacher_id", "rooms": "room_id"}.get(
                entry["kind"]
            )
            if key:
                self.db.connection.execute(
                    f"UPDATE lessons SET status=status WHERE {key}=?", (entry["record_id"],)
                )

    def purge(self, trash_id, confirmation):
        """Owner-only, backed-up, explicit deletion of the complete dependent record graph."""
        from academy_os.accounts import Accounts
        from academy_os.data_tools import Backups

        Accounts(self.db).require_owner()
        if confirmation != "DELETE":
            raise ValueError("trash_confirmation")
        entry = next((r for r in self.items() if r["id"] == trash_id), None)
        if not entry:
            raise ValueError("record_missing")
        if entry["kind"] in ("teachers", "rooms"):
            key = "teacher_id" if entry["kind"] == "teachers" else "room_id"
            if self.rows(f"SELECT id FROM lessons WHERE {key}=?", (entry["record_id"],)) or (
                entry["kind"] == "teachers"
                and self.rows("SELECT id FROM students WHERE teacher_id=?", (entry["record_id"],))
            ):
                raise ValueError("linked_record")
        backup = self.db.directory / (
            "before-delete-" + datetime.now().strftime("%Y%m%d%H%M%S%f") + ".zip"
        )
        Backups(Repository(self.db)).create(backup)
        tables = [
            r[0]
            for r in self.db.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        references = {}
        for table in tables:
            for fk in self.db.connection.execute(f'PRAGMA foreign_key_list("{table}")'):
                references.setdefault(fk[2], []).append((table, fk[3], fk[4]))
        visited = set()

        def remove(table, rowid):
            key = (table, rowid)
            if key in visited:
                return
            visited.add(key)
            columns = [r[1] for r in self.db.connection.execute(f'PRAGMA table_info("{table}")')]
            row = self.db.connection.execute(
                f'SELECT * FROM "{table}" WHERE rowid=?', (rowid,)
            ).fetchone()
            if row is None:
                return
            values = dict(zip(columns, row, strict=True))
            for child, column, target in references.get(table, []):
                if table == "lessons" and child == "lessons" and column == "replaces_id":
                    # A real make-up class survives removal of its old source class.
                    self.db.connection.execute(
                        "UPDATE lessons SET replaces_id=NULL WHERE replaces_id=?", (values[target],)
                    )
                    continue
                for result in self.db.connection.execute(
                    f'SELECT rowid FROM "{child}" WHERE "{column}"=?', (values[target],)
                ).fetchall():
                    remove(child, result[0])
            self.db.connection.execute(f'DELETE FROM "{table}" WHERE rowid=?', (rowid,))

        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            if entry["kind"] == "lessons":
                for occurrence in self.rows(
                    "SELECT rule_id,day FROM weekly_occurrences WHERE lesson_id=?",
                    (entry["record_id"],),
                ):
                    self.db.connection.execute(
                        "INSERT OR IGNORE INTO recurring_exclusions(rule_id,day) VALUES(?,?)",
                        (occurrence["rule_id"], occurrence["day"]),
                    )
                review = self.rows(
                    "SELECT charge_id FROM lesson_reviews WHERE lesson_id=?", (entry["record_id"],)
                )
                if review and review[0]["charge_id"]:
                    Operations(JoinedDatabase(self.db)).void_transaction(
                        review[0]["charge_id"],
                        "Class permanently deleted; receipts retained as credit",
                    )
            remove(entry["kind"], entry["record_id"])
            self.db.connection.execute("DELETE FROM trash_items WHERE id=?", (trash_id,))
            for kind in ("students", "teachers", "rooms", "lessons"):
                self.db.connection.execute(
                    f"DELETE FROM trash_items WHERE kind=? AND "
                    f"record_id NOT IN(SELECT id FROM {kind})",
                    (kind,),
                )
        return backup
