"""Working-hour-aware recurring lessons and conflict-free slot suggestions."""

from datetime import datetime, timedelta

from academy_os.business import Operations
from academy_os.journey import integer, valid_date
from academy_os.transactions import JoinedDatabase


class Scheduling(Operations):
    def __init__(self, database, academy):
        super().__init__(database)
        self.academy = academy

    def check_hours(self, start, end):
        if not self.academy.contains(start, end):
            raise ValueError("outside_hours")

    def repeat(
        self, student_id, teacher_id, starts, minutes, weeks, room_id=None, instrument="", notes=""
    ):
        integer(minutes, 5, 480)
        integer(weeks, 1, 52)
        start = datetime.fromisoformat(starts)
        if start.tzinfo:
            raise ValueError("lesson_time_invalid")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            joined = Operations(JoinedDatabase(self.db))
            ids = []
            for week in range(weeks):
                first = start + timedelta(weeks=week)
                last = first + timedelta(minutes=minutes)
                self.check_hours(first, last)
                ids.append(
                    joined.save_lesson(
                        dict(
                            student_id=student_id,
                            teacher_id=teacher_id,
                            room_id=room_id,
                            starts=first.isoformat(),
                            ends=last.isoformat(),
                            instrument=instrument,
                            notes=notes,
                        )
                    )
                )
            return ids

    def slots(
        self,
        student_id,
        teacher_id,
        day,
        minutes,
        room_id=None,
        exclude_lesson_id=None,
        not_before=None,
    ):
        integer(minutes, 5, 480)
        first = valid_date(day)
        floor = datetime.fromisoformat(not_before) if not_before else None
        for kind, entity_id in [
            ("students", student_id),
            ("teachers", teacher_id),
            ("rooms", room_id),
        ]:
            if entity_id is not None and not self.entity(kind, entity_id)["active"]:
                raise ValueError("archived_record")
        lessons = self.lessons()
        from academy_os.closures import Closures

        closures = Closures(self.db)
        from academy_os.storage import Repository
        from academy_os.workflow import teacher_away

        result = []
        for offset in range(14):
            current = first + timedelta(days=offset)
            if (
                not self.academy.intervals(current)
                or closures.on(current.isoformat())
                or teacher_away(Repository(self.db), teacher_id, current.isoformat())
            ):
                continue
            for opens, closes in self.academy.intervals(current):
                start = datetime.fromisoformat(current.isoformat() + "T" + opens)
                close = datetime.fromisoformat(current.isoformat() + "T" + closes)
                while start + timedelta(minutes=minutes) <= close:
                    end = start + timedelta(minutes=minutes)
                    if (floor is None or start > floor) and not any(
                        r["status"] == "scheduled"
                        and r["id"] != exclude_lesson_id
                        and r["starts"] < end.isoformat()
                        and r["ends"] > start.isoformat()
                        and (
                            r["student_id"] == student_id
                            or r["teacher_id"] == teacher_id
                            or room_id is not None
                            and r["room_id"] == room_id
                        )
                        for r in lessons
                    ):
                        result.append(dict(starts=start.isoformat(), ends=end.isoformat()))
                        if len(result) == 10:
                            return result
                    start += timedelta(minutes=15)
        return result
