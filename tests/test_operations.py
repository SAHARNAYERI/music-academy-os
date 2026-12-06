import sqlite3
from datetime import datetime, timedelta

import pytest

from academy_os.business import Operations, minor_amount
from academy_os.business_locale import MESSAGES
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.storage import Database, Repository


@pytest.fixture
def academy_ops(tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="Academy"), Theme(), "en")
    ops = Operations(db)
    student = ops.save_entity("students", {"name": "Émma O'Lee"})
    teacher = ops.save_entity("teachers", {"name": "Sarah"})
    room = ops.save_entity("rooms", {"name": "Room A", "capacity": 2})
    yield ops, student, teacher, room
    db.close()


def lesson(student, teacher, room, starts="2026-10-06T17:00:00"):
    end = datetime.fromisoformat(starts) + timedelta(minutes=45)
    return dict(
        student_id=student, teacher_id=teacher, room_id=room, starts=starts, ends=end.isoformat()
    )


@pytest.mark.parametrize(
    "currency,input_value,expected",
    [
        ("EUR", "12.34", 1234),
        ("EUR", "12,34", 1234),
        ("JPY", "125", 125),
        ("KWD", "1.234", 1234),
    ],
)
def test_currency_minor_units(currency, input_value, expected):
    assert minor_amount(input_value, currency) == expected


@pytest.mark.parametrize("amount", ["0", "-1", "NaN", "Infinity", "1.001", "invalid", "1e30"])
def test_bad_money(amount):
    with pytest.raises(ValueError):
        minor_amount(amount, "EUR")


def test_entities_search_edit_archive_and_restore(academy_ops):
    ops, student, teacher, _ = academy_ops
    assert ops.entities("students", "ÉMMA")[0]["id"] == student
    ops.save_entity("students", {"name": "Emma", "teacher_id": teacher}, student)
    ops.set_active("teachers", teacher, False)
    ops.save_entity("students", {"name": "Emma Updated", "teacher_id": teacher}, student)
    ops.set_active("students", student, False)
    assert ops.entities("students") == []
    assert len(ops.entities("students", include_archived=True)) == 1
    ops.set_active("students", student, True)
    assert ops.entity("students", student)["active"]


@pytest.mark.parametrize("resource", ["student", "teacher", "room"])
def test_overlap_checks_each_resource(academy_ops, resource):
    ops, student, teacher, room = academy_ops
    ops.save_lesson(lesson(student, teacher, room))
    other_student = ops.save_entity("students", {"name": "Other"})
    other_teacher = ops.save_entity("teachers", {"name": "Other"})
    other_room = ops.save_entity("rooms", {"name": "Other", "capacity": 1})
    values = lesson(
        student if resource == "student" else other_student,
        teacher if resource == "teacher" else other_teacher,
        room if resource == "room" else other_room,
        "2026-10-06T17:30:00",
    )
    with pytest.raises(ValueError, match="lesson_conflict"):
        ops.save_lesson(values)


def test_adjacent_edit_cancel_and_attendance(academy_ops):
    ops, student, teacher, room = academy_ops
    first = ops.save_lesson(lesson(student, teacher, room))
    ops.save_lesson(lesson(student, teacher, room), first)
    second = ops.save_lesson(lesson(student, teacher, room, "2026-10-06T17:45:00"))
    ops.mark_attendance(first, "absent")
    ops.mark_attendance(first, "present")
    assert ops.lessons()[0]["attendance"] == "present"
    ops.cancel_lesson(second)
    with pytest.raises(ValueError):
        ops.mark_attendance(second, "present")
    ops.save_lesson(lesson(student, teacher, room, "2026-10-06T17:45:00"))


def test_archived_people_and_foreign_keys(academy_ops):
    ops, student, teacher, room = academy_ops
    ops.set_active("teachers", teacher, False)
    with pytest.raises(ValueError, match="archived_record"):
        ops.save_lesson(lesson(student, teacher, room))
    with pytest.raises(sqlite3.IntegrityError):
        ops.db.connection.execute(
            "INSERT INTO ledger(student_id,kind,amount,currency,occurred) "
            "VALUES(999,'payment',1,'EUR','2026-10-06')"
        )
    ops.db.connection.rollback()


def test_profile_real_totals_voids_and_currency_separation(academy_ops):
    ops, student, teacher, room = academy_ops
    ops.add_transaction(student, "charge", 36000, "EUR", "2026-10-01")
    paid = ops.add_transaction(student, "payment", 18000, "EUR", "2026-10-02")
    ops.add_transaction(student, "payment", 99900, "USD", "2026-10-02")
    one = ops.save_lesson(lesson(student, teacher, room))
    two = ops.save_lesson(lesson(student, teacher, room, "2026-10-08T17:00:00"))
    ops.mark_attendance(one, "present")
    ops.mark_attendance(two, "absent")
    profile = ops.profile(student, "EUR", "2026-10-06")
    assert (profile["paid"], profile["balance"], profile["attendance"]) == (18000, 18000, 50)
    assert ops.metrics("EUR", "2026-10-06")["revenue"] == 18000
    ops.void_transaction(paid, "Wrong entry")
    assert ops.profile(student, "EUR", "2026-10-06")["balance"] == 36000
    assert len(ops.ledger(student)) == 3
    assert ops.metrics("EUR", "2026-10-06")["revenue"] == 0


def test_v1_migration_preserves_theme_and_takes_snapshot(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE academy(id INTEGER PRIMARY KEY,payload TEXT); "
        "CREATE TABLE theme(id INTEGER PRIMARY KEY,payload TEXT); "
        "CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT); PRAGMA user_version=1;"
    )
    conn.execute("INSERT INTO settings VALUES('language','fr')")
    conn.commit()
    conn.close()
    db = Database(path)
    assert Repository(db).language() == "fr"
    assert db.connection.execute("PRAGMA user_version").fetchone()[0] == 14
    assert list(tmp_path.glob("old.db.pre-v14-*"))
    assert Operations(db).entities("students") == []
    db.close()


def test_business_catalog_parity():
    for key in MESSAGES:
        assert Translator("en")(key)
        assert Translator("fr")(key)


def test_overlap_protected_at_database_boundary(academy_ops):
    ops, student, teacher, room = academy_ops
    ops.save_lesson(lesson(student, teacher, room))
    with pytest.raises(sqlite3.IntegrityError, match="lesson_conflict"):
        with ops.db.connection:
            ops.db.connection.execute(
                "INSERT INTO lessons(student_id,teacher_id,room_id,starts,ends) VALUES(?,?,?,?,?)",
                (student, teacher, room, "2026-10-06T17:20:00", "2026-10-06T18:00:00"),
            )
    assert len(ops.lessons()) == 1
