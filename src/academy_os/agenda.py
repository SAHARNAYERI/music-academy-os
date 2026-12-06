"""Persistent weekly timetables, device-clock statuses and evidence-based daily brief."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.journey import integer
from academy_os.scheduling import Scheduling
from academy_os.transactions import JoinedDatabase

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS weekly_rules(id INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id),
        teacher_id INTEGER NOT NULL REFERENCES teachers(id), room_id INTEGER REFERENCES rooms(id),
        weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
        time TEXT NOT NULL, minutes INTEGER NOT NULL CHECK(minutes BETWEEN 5 AND 480),
        begins TEXT NOT NULL, until_date TEXT NOT NULL DEFAULT '',
        instrument TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN(0,1)))""",
    """CREATE TABLE IF NOT EXISTS weekly_occurrences(id INTEGER PRIMARY KEY,
        rule_id INTEGER NOT NULL REFERENCES weekly_rules(id), day TEXT NOT NULL,
        lesson_id INTEGER NOT NULL UNIQUE REFERENCES lessons(id), UNIQUE(rule_id,day))""",
    "ALTER TABLE lessons ADD COLUMN kind TEXT NOT NULL DEFAULT 'manual' "
    "CHECK(kind IN('manual','weekly','makeup'))",
    "ALTER TABLE lessons ADD COLUMN replaces_id INTEGER REFERENCES lessons(id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS lesson_makeup_once ON lessons(replaces_id) "
    "WHERE replaces_id IS NOT NULL AND status='scheduled'",
)


def clock(academy):
    """The OS clock is authoritative; stored wall times use the academy time zone."""
    return datetime.now(ZoneInfo(academy.timezone)).replace(tzinfo=None)


def live_state(lesson, now):
    if lesson["status"] == "cancelled":
        return "cancelled"
    if lesson.get("manager_state") == "completed":
        return "finished"
    if lesson.get("manager_state") == "started":
        return "in_progress"
    start, end = (datetime.fromisoformat(lesson[key]) for key in ("starts", "ends"))
    if now < start:
        return "not_started"
    if now < end:
        return "in_progress"
    if lesson.get("manager_state") == "scheduled":
        return "awaiting_confirmation"
    return "finished"


class WeeklyTimetable(Scheduling):
    def rules(self):
        return self.rows("""SELECT w.*,s.name AS student,t.name AS teacher,
            COALESCE(r.name,'') AS room FROM weekly_rules w
            JOIN students s ON s.id=w.student_id JOIN teachers t ON t.id=w.teacher_id
            LEFT JOIN rooms r ON r.id=w.room_id ORDER BY active DESC,weekday,time,id""")

    def save_rule(self, values, now=None, rule_id=None):
        now = now or clock(self.academy)
        if not values.get("student_id") or not values.get("teacher_id"):
            raise ValueError("lesson_people_required")
        for key, kind in (
            ("student_id", "students"),
            ("teacher_id", "teachers"),
            ("room_id", "rooms"),
        ):
            if values.get(key) and not self.entity(kind, values[key])["active"]:
                raise ValueError("archived_record")
        start = datetime.fromisoformat(values["starts"])
        end = datetime.fromisoformat(values["ends"])
        minutes = int((end - start).total_seconds() / 60)
        integer(minutes, 5, 480)
        if start.tzinfo or end.tzinfo or end - start != timedelta(minutes=minutes):
            raise ValueError("lesson_time_invalid")
        self.check_hours(start, end)
        until = values.get("until_date", "")
        if until and date.fromisoformat(until) < start.date():
            raise ValueError("date_invalid")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            data = (
                values["student_id"],
                values["teacher_id"],
                values.get("room_id"),
                start.weekday(),
                start.strftime("%H:%M"),
                minutes,
                start.date().isoformat(),
                until,
                values.get("instrument", ""),
                values.get("notes", ""),
            )
            columns = (
                "student_id,teacher_id,room_id,weekday,time,minutes,begins,"
                "until_date,instrument,notes"
            )
            if rule_id is None:
                cursor = self.db.connection.execute(
                    f"INSERT INTO weekly_rules({columns}) VALUES({','.join('?' for _ in data)})",
                    data,
                )
                rule_id = cursor.lastrowid
            else:
                if not any(r["id"] == rule_id and r["active"] for r in self.rules()):
                    raise ValueError("record_missing")
                self._retire_future(rule_id, now, editing=True)
                self.db.connection.execute(
                    "UPDATE weekly_rules SET "
                    + ",".join(k + "=?" for k in columns.split(","))
                    + " WHERE id=?",
                    (*data, rule_id),
                )
            joined = WeeklyTimetable(JoinedDatabase(self.db), self.academy)
            errors = joined.generate(now.date(), now.date() + timedelta(weeks=8), strict=True)
            assert not errors
        return rule_id

    def _retire_future(self, rule_id, now, editing=False):
        rows = self.rows(
            """SELECT o.id,l.id AS lesson_id FROM weekly_occurrences o
            JOIN lessons l ON l.id=o.lesson_id LEFT JOIN attendance a ON a.lesson_id=l.id
            WHERE o.rule_id=? AND l.starts>=? AND l.status='scheduled' AND l.kind='weekly'
            AND COALESCE(a.state,'pending')='pending'""",
            (rule_id, now.isoformat()),
        )
        for row in rows:
            self.db.connection.execute(
                "UPDATE lessons SET status='cancelled' WHERE id=?", (row["lesson_id"],)
            )
            if editing:
                self.db.connection.execute(
                    "DELETE FROM weekly_occurrences WHERE id=?", (row["id"],)
                )

    def pause(self, rule_id, now=None):
        if not any(r["id"] == rule_id for r in self.rules()):
            raise ValueError("record_missing")
        with self.db.connection:
            self._retire_future(rule_id, now or clock(self.academy))
            self.db.connection.execute("UPDATE weekly_rules SET active=0 WHERE id=?", (rule_id,))

    def generate(self, first, through, strict=False):
        if through < first or (through - first).days > 366:
            raise ValueError("date_invalid")
        errors = []
        joined = Operations(JoinedDatabase(self.db))
        with self.db.connection:
            for rule in self.rules():
                if not rule["active"]:
                    continue
                if any(
                    not self.entity(kind, rule[key])["active"]
                    for kind, key in (("students", "student_id"), ("teachers", "teacher_id"))
                ):
                    continue
                day = max(first, date.fromisoformat(rule["begins"]))
                day += timedelta(days=(rule["weekday"] - day.weekday()) % 7)
                last = (
                    min(through, date.fromisoformat(rule["until_date"]))
                    if rule["until_date"]
                    else through
                )
                while day <= last:
                    if not self.rows(
                        "SELECT id FROM weekly_occurrences WHERE rule_id=? AND day=? "
                        "UNION ALL SELECT id FROM recurring_exclusions WHERE rule_id=? AND day=?",
                        (rule["id"], day.isoformat(), rule["id"], day.isoformat()),
                    ):
                        start = datetime.fromisoformat(day.isoformat() + "T" + rule["time"])
                        end = start + timedelta(minutes=rule["minutes"])
                        try:
                            self.check_hours(start, end)
                            lid = joined.save_lesson(
                                dict(
                                    student_id=rule["student_id"],
                                    teacher_id=rule["teacher_id"],
                                    room_id=rule["room_id"],
                                    starts=start.isoformat(),
                                    ends=end.isoformat(),
                                    instrument=rule["instrument"],
                                    notes=rule["notes"],
                                )
                            )
                            self.db.connection.execute(
                                "UPDATE lessons SET kind='weekly' WHERE id=?", (lid,)
                            )
                            self.db.connection.execute(
                                "INSERT INTO weekly_occurrences(rule_id,day,lesson_id) "
                                "VALUES(?,?,?)",
                                (rule["id"], day.isoformat(), lid),
                            )
                        except ValueError as exc:
                            if strict:
                                raise
                            errors.append(
                                dict(
                                    rule_id=rule["id"],
                                    student=rule["student"],
                                    starts=start.isoformat(),
                                    reason=str(exc),
                                )
                            )
                    day += timedelta(weeks=1)
        return errors

    def makeup(self, original_id, values):
        original = next((r for r in self.lessons() if r["id"] == original_id), None)
        if not original or not (
            original["status"] == "cancelled" or original["attendance"] in ("absent", "excused")
        ):
            raise ValueError("makeup_invalid")
        if values["student_id"] != original["student_id"]:
            raise ValueError("makeup_invalid")
        if self.rows(
            "SELECT id FROM lessons WHERE replaces_id=? AND status='scheduled'", (original_id,)
        ):
            raise ValueError("makeup_exists")
        with self.db.connection:
            lid = Operations(JoinedDatabase(self.db)).save_lesson(values)
            self.db.connection.execute(
                "UPDATE lessons SET kind='makeup',replaces_id=? WHERE id=?", (original_id, lid)
            )
        return lid


def move_from_calendar(db, academy, lesson_id, starts, series=False, now=None):
    """Reviewable drag move, checked against closures, working hours and resource conflicts."""
    from academy_os.closures import Closures

    now = now or clock(academy)
    service = WeeklyTimetable(db, academy)
    original = next((r for r in service.lessons() if r["id"] == lesson_id), None)
    start = datetime.fromisoformat(starts)
    if not original or original["status"] != "scheduled" or original["attendance"] != "pending":
        raise ValueError("lesson_time_invalid")
    if start.tzinfo or start <= now or datetime.fromisoformat(original["starts"]) <= now:
        raise ValueError("lesson_time_invalid")
    if Closures(db).on(start.date().isoformat()):
        raise ValueError("closure_move_blocked")
    from academy_os.storage import Repository
    from academy_os.workflow import teacher_away

    if teacher_away(Repository(db), original["teacher_id"], start.date().isoformat()):
        raise ValueError("teacher_move_blocked")
    duration = datetime.fromisoformat(original["ends"]) - datetime.fromisoformat(original["starts"])
    end = start + duration
    service.check_hours(start, end)
    values = dict(original, starts=start.isoformat(), ends=end.isoformat())
    if series:
        links = service.rows(
            "SELECT rule_id FROM weekly_occurrences WHERE lesson_id=?", (lesson_id,)
        )
        if original["kind"] != "weekly" or not links:
            raise ValueError("record_missing")
        rule = next(r for r in service.rules() if r["id"] == links[0]["rule_id"])
        values["until_date"] = rule["until_date"]
        return service.save_rule(values, now=now, rule_id=rule["id"])
    return service.save_lesson(values, lesson_id)


def daily_brief(db, academy, now=None, include_finance=True):
    now = now or clock(academy)
    ops = Operations(db)
    day = now.date().isoformat()
    items = []
    lessons = ops.lessons()
    students = {s["id"]: s for s in ops.entities("students", include_archived=True)}
    recent = (now.date() - timedelta(days=30)).isoformat()
    from academy_os.closures import Closures

    closures = Closures(db)
    from academy_os.storage import Repository
    from academy_os.workflow import rules

    repo = Repository(db)
    policy = rules(repo)
    closures_data = closures.rows()
    absences = repo.setting("teacher_absences", [])
    future_students = {
        r["student_id"]
        for r in lessons
        if r["status"] == "scheduled" and r["ends"] > now.isoformat()
    }
    used_sessions = {}
    for row in lessons:
        if row["status"] == "scheduled" and row["attendance"] == "present":
            used_sessions[row["student_id"]] = used_sessions.get(row["student_id"], 0) + 1

    def closed_on(date):
        return [r for r in closures_data if r["first"] <= date <= r["last"]]

    def away(teacher_id, date):
        return any(
            r["teacher_id"] == teacher_id and r["first"] <= date <= r["last"] for r in absences
        )

    from academy_os.lesson_followup import LessonFollowup

    review_rows = LessonFollowup(db).reviews()
    reviewed = {r["lesson_id"] for r in review_rows}
    confirmed_months = {r["lesson_id"] for r in ops.rows("SELECT lesson_id FROM month_checklists")}
    final_monthly = {}
    for row in lessons:
        if row["status"] == "scheduled":
            key = (row["student_id"], row["starts"][:7])
            final_monthly[key] = max(final_monthly.get(key, ""), row["starts"])
    closure_end = (now.date() + timedelta(days=60)).isoformat()
    replaced = {
        row["replaces_id"] for row in lessons if row["status"] == "scheduled" and row["replaces_id"]
    }
    for lesson in lessons:
        state = live_state(lesson, now)
        details = dict(
            lesson_id=lesson["id"],
            student_id=lesson["student_id"],
            name=lesson["student"],
            when=lesson["starts"][:16].replace("T", " "),
        )
        if lesson["status"] == "scheduled" and day <= lesson["starts"][:10] <= closure_end:
            closed = closed_on(lesson["starts"][:10])
            if closed or not academy.contains(
                datetime.fromisoformat(lesson["starts"]),
                datetime.fromisoformat(lesson["ends"]),
            ):
                items.append(
                    dict(
                        key="closure_conflict",
                        rank=0,
                        reason=" · ".join(c["title"] for c in closed)
                        or " / ".join(
                            " - ".join(p) for p in academy.intervals(lesson["starts"][:10])
                        )
                        or "00:00 - 00:00",
                        **details,
                    )
                )
        if lesson["starts"][:10] == day and state in ("not_started", "in_progress"):
            items.append(dict(key=state, rank=1 if state == "in_progress" else 3, **details))
        if (
            lesson["status"] == "scheduled"
            and lesson["starts"][:10] >= day
            and away(lesson["teacher_id"], lesson["starts"][:10])
        ):
            items.append(dict(key="teacher_away", rank=0, **details))
        if (
            state in ("finished", "awaiting_confirmation")
            and lesson["attendance"] == "pending"
            and lesson["starts"][:10] >= recent
        ):
            items.append(
                dict(
                    key="attendance_needed",
                    rank=0 if lesson["starts"][:10] == day else 6,
                    **details,
                )
            )
        if (
            state in ("finished", "awaiting_confirmation")
            and lesson["attendance"] == "present"
            and lesson["id"] not in reviewed
            and lesson["starts"][:10] >= recent
        ):
            items.append(
                dict(
                    key="lesson_review_needed",
                    rank=0 if lesson["starts"][:10] == day else 6,
                    **details,
                )
            )
        if (
            state in ("finished", "awaiting_confirmation")
            and lesson["id"] not in confirmed_months
            and lesson["starts"][:7] == day[:7]
            and lesson["starts"] == final_monthly.get((lesson["student_id"], day[:7]))
        ):
            items.append(dict(key="month_close", rank=3, **details))
        student = students[lesson["student_id"]]
        if (
            recent <= lesson["starts"][:10] <= day
            and (state == "cancelled" or lesson["attendance"] in ("absent", "excused"))
            and lesson["id"] not in replaced
            and (policy["holiday_makeup"] or not closed_on(lesson["starts"][:10]))
        ):
            items.append(dict(key="makeup_needed", rank=5, **details))
        duration = int(
            (
                datetime.fromisoformat(lesson["ends"]) - datetime.fromisoformat(lesson["starts"])
            ).total_seconds()
            / 60
        )
        if (
            state in ("finished", "awaiting_confirmation")
            and duration > student["duration_minutes"]
            and lesson["id"] not in reviewed
            and lesson["starts"][:10] >= recent
        ):
            items.append(
                dict(
                    key="longer_lesson",
                    rank=7,
                    minutes=duration,
                    usual=student["duration_minutes"],
                    **details,
                )
            )
    invoiced = set()
    for invoice in Billing(db).invoices(day) if include_finance else ():
        if (
            invoice["remaining"] > 0
            and invoice["due"] <= day
            and invoice["currency"] == academy.currency
        ):
            invoiced.add(invoice["student_id"])
            student = ops.entity("students", invoice["student_id"])
            items.append(
                dict(
                    key="collect_invoice",
                    rank=2,
                    name=student["name"],
                    student_id=student["id"],
                    invoice_id=invoice["id"],
                    amount=invoice["remaining"],
                    when=invoice["due"],
                )
            )
    from academy_os.experience import finance_view

    for debt in finance_view(db, academy.currency, day)["debts"] if include_finance else ():
        if debt["student_id"] not in invoiced:
            items.append(
                dict(
                    key="collect_balance",
                    rank=4,
                    name=debt["student"],
                    student_id=debt["student_id"],
                    amount=debt["amount"],
                )
            )
    if any(e["status"] == "active" and e["next_due"] <= day for e in Billing(db).enrollments()):
        items.append(dict(key="generate_due", rank=2, name=""))
    for student in ops.entities("students"):
        if student["purchased_sessions"]:
            used = used_sessions.get(student["id"], 0)
            remaining = max(0, student["purchased_sessions"] - used)
            if remaining <= 2:
                items.append(
                    dict(
                        key="package_low",
                        rank=4,
                        name=student["name"],
                        student_id=student["id"],
                        remaining=remaining,
                    )
                )
        if not student["lesson_fee"]:
            items.append(
                dict(key="missing_fee", rank=8, name=student["name"], student_id=student["id"])
            )
        if student["id"] not in future_students:
            items.append(
                dict(key="no_upcoming", rank=6, name=student["name"], student_id=student["id"])
            )
    return sorted(items, key=lambda r: (r["rank"], r.get("when", ""), r.get("name", "")))
