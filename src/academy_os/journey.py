"""Practice Atlas: explicit teacher assessments, goals and student practice journals."""

from datetime import date, timedelta

from academy_os.business import Operations

SKILLS = ("technique", "rhythm", "expression", "theory", "sight_reading", "listening")
SCHEMA = (
    """CREATE TABLE practice_goals(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL
    REFERENCES students(id), title TEXT NOT NULL, target_minutes INTEGER NOT NULL
    CHECK(target_minutes BETWEEN 1 AND 10000), starts TEXT NOT NULL, due TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'active' CHECK(state IN('active','completed','cancelled')),
    notes TEXT NOT NULL DEFAULT '', CHECK(due>=starts))""",
    """CREATE TABLE practice_sessions(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL
    REFERENCES students(id), goal_id INTEGER REFERENCES practice_goals(id), occurred TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 1440), focus TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', voided INTEGER NOT NULL DEFAULT 0 CHECK(voided IN(0,1)),
    void_reason TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE assessments(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL
    REFERENCES students(id), teacher_id INTEGER NOT NULL REFERENCES teachers(id), occurred TEXT
    NOT NULL, technique INTEGER NOT NULL CHECK(technique BETWEEN 0 AND 5), rhythm INTEGER NOT NULL
    CHECK(rhythm BETWEEN 0 AND 5), expression INTEGER NOT NULL CHECK(expression BETWEEN 0 AND 5),
    theory INTEGER NOT NULL CHECK(theory BETWEEN 0 AND 5), sight_reading INTEGER NOT NULL
    CHECK(sight_reading BETWEEN 0 AND 5), listening INTEGER NOT NULL CHECK(listening BETWEEN 0
        AND 5),
    notes TEXT NOT NULL DEFAULT '', voided INTEGER NOT NULL DEFAULT 0 CHECK(voided IN(0,1)),
    void_reason TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE repertoire(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL
    REFERENCES students(id), title TEXT NOT NULL, composer TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'learning' CHECK(state
        IN('learning','ready','performed','archived')),
    notes TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX practice_student_date ON practice_sessions(student_id,occurred)",
    "CREATE INDEX assessment_student_date ON assessments(student_id,occurred)",
)


def valid_date(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return parsed
    except (ValueError, TypeError) as exc:
        raise ValueError("date_invalid") from exc


def integer(value, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError("value_invalid")
    return value


class Journey(Operations):
    def active(self, kind, record_id):
        if not self.entity(kind, record_id)["active"]:
            raise ValueError("archived_record")

    def add_goal(self, student_id, title, target_minutes, starts, due, notes=""):
        self.active("students", student_id)
        if not title.strip():
            raise ValueError("person_name_required")
        integer(target_minutes, 1, 10000)
        if valid_date(due) < valid_date(starts):
            raise ValueError("date_invalid")
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO practice_goals(student_id,title,target_minutes,starts,due,notes) "
                "VALUES(?,?,?,?,?,?)",
                (student_id, title.strip(), target_minutes, starts, due, notes),
            ).lastrowid

    def log(self, student_id, occurred, minutes, focus="", notes="", goal_id=None):
        self.active("students", student_id)
        valid_date(occurred)
        integer(minutes, 1, 1440)
        if goal_id is not None:
            goals = self.rows("SELECT * FROM practice_goals WHERE id=?", (goal_id,))
            if not goals or goals[0]["student_id"] != student_id:
                raise ValueError("record_missing")
            goal = goals[0]
            if goal["state"] != "active" or not goal["starts"] <= occurred <= goal["due"]:
                raise ValueError("goal_inactive")
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO practice_sessions(student_id,goal_id,occurred,minutes,focus,notes) "
                "VALUES(?,?,?,?,?,?)",
                (student_id, goal_id, occurred, minutes, focus.strip(), notes),
            ).lastrowid

    def assess(self, student_id, teacher_id, occurred, scores, notes=""):
        self.active("students", student_id)
        self.active("teachers", teacher_id)
        valid_date(occurred)
        if set(scores) != set(SKILLS):
            raise ValueError("value_invalid")
        values = [integer(scores[key], 0, 5) for key in SKILLS]
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO assessments(student_id,teacher_id,occurred,"
                + ",".join(SKILLS)
                + ",notes) VALUES("
                + ",".join("?" for _ in range(10))
                + ")",
                (student_id, teacher_id, occurred, *values, notes),
            ).lastrowid

    def add_piece(self, student_id, title, composer="", notes=""):
        self.active("students", student_id)
        if not title.strip():
            raise ValueError("person_name_required")
        with self.db.connection:
            return self.db.connection.execute(
                "INSERT INTO repertoire(student_id,title,composer,notes) VALUES(?,?,?,?)",
                (student_id, title.strip(), composer.strip(), notes),
            ).lastrowid

    def change_state(self, kind, record_id, state):
        allowed = {
            "practice_goals": ("active", "completed", "cancelled"),
            "repertoire": ("learning", "ready", "performed", "archived"),
        }
        if kind not in allowed or state not in allowed[kind]:
            raise ValueError("value_invalid")
        with self.db.connection:
            cursor = self.db.connection.execute(
                f"UPDATE {kind} SET state=? WHERE id=?", (state, record_id)
            )
            if not cursor.rowcount:
                raise ValueError("record_missing")

    def void(self, kind, record_id, reason):
        if kind not in ("practice_sessions", "assessments") or not reason.strip():
            raise ValueError("reason_required")
        with self.db.connection:
            cursor = self.db.connection.execute(
                f"UPDATE {kind} SET voided=1,void_reason=? WHERE id=? AND voided=0",
                (reason.strip(), record_id),
            )
            if not cursor.rowcount:
                raise ValueError("record_missing")

    def atlas(self, student_id, through):
        end = valid_date(through)
        start = (end - timedelta(days=27)).isoformat()
        self.entity("students", student_id)
        sessions = self.rows(
            "SELECT * FROM practice_sessions WHERE student_id=? AND voided=0 "
            "AND occurred<=? ORDER BY occurred DESC,id DESC",
            (student_id, through),
        )
        recent = [r for r in sessions if r["occurred"] >= start]
        days = {r["occurred"] for r in sessions}
        cursor = end if through in days else end - timedelta(days=1)
        streak = 0
        while cursor.isoformat() in days:
            streak += 1
            cursor -= timedelta(days=1)
        goals = self.rows(
            "SELECT * FROM practice_goals WHERE student_id=? ORDER BY due,id", (student_id,)
        )
        for goal in goals:
            goal["logged"] = sum(r["minutes"] for r in sessions if r["goal_id"] == goal["id"])
            goal["percent"] = min(100, round(goal["logged"] * 100 / goal["target_minutes"]))
        assessments = self.rows(
            "SELECT a.*,t.name AS teacher FROM assessments a JOIN teachers t "
            "ON t.id=a.teacher_id WHERE student_id=? AND voided=0 AND occurred<=? "
            "ORDER BY occurred DESC,a.id DESC",
            (student_id, through),
        )
        pieces = self.rows(
            "SELECT * FROM repertoire WHERE student_id=? ORDER BY id DESC", (student_id,)
        )
        weekly = [
            sum(
                r["minutes"]
                for r in recent
                if (end - timedelta(days=27 - 7 * i)).isoformat()
                <= r["occurred"]
                <= (end - timedelta(days=21 - 7 * i)).isoformat()
            )
            for i in range(4)
        ]
        return dict(
            minutes=sum(r["minutes"] for r in recent),
            days=len({r["occurred"] for r in recent}),
            streak=streak,
            sessions=sessions,
            goals=goals,
            assessments=assessments,
            pieces=pieces,
            weekly=weekly,
        )
