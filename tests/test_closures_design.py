from datetime import datetime

import pytest
import test_agenda
from PySide6.QtWidgets import QLabel
from test_agenda import values

from academy_os.agenda import daily_brief
from academy_os.agenda_ui import BatchAttendance, ClosureManager
from academy_os.business import Operations
from academy_os.closures import Closures, mark_pending_batch
from academy_os.locale import Translator
from academy_os.models import Theme
from academy_os.scheduling import Scheduling
from academy_os.style import stylesheet
from academy_os.ui import PRESETS, BrandEditor
from academy_os.visuals import Wallpaper

repo = test_agenda.repo


def test_closure_suggestions_include_each_student_and_resolve_on_cancel(repo):
    ops = Operations(repo.db)
    one = ops.save_lesson(values())
    two = ops.save_lesson(values(student=2, hour=18))
    closures = Closures(repo.db)
    cid = closures.save("2026-01-05", "2026-01-06", "Winter closure")
    items = daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 8))
    conflicts = [r for r in items if r["key"] == "closure_conflict"]
    assert {r["lesson_id"] for r in conflicts} == {one, two}
    assert all(r["reason"] == "Winter closure" for r in conflicts)
    assert closures.cancel_pending(cid, datetime(2026, 1, 5, 8)) == 2
    assert not any(
        r["key"] == "closure_conflict"
        for r in daily_brief(repo.db, repo.academy(), datetime(2026, 1, 5, 8))
    )
    assert not ops.rows("SELECT * FROM ledger")


def test_closure_preserves_running_and_recorded_lessons_and_edits(repo):
    ops = Operations(repo.db)
    ops.save_lesson(values(hour=9))
    recorded = ops.save_lesson(values(student=2, hour=18))
    ops.mark_attendance(recorded, "present")
    closures = Closures(repo.db)
    cid = closures.save("2026-01-05", "2026-01-05", "Closed")
    assert closures.cancel_pending(cid, datetime(2026, 1, 5, 9, 30)) == 0
    assert all(r["status"] == "scheduled" for r in ops.lessons())
    closures.save("2026-01-06", "2026-01-07", "Moved closure", cid)
    assert len(closures.rows()) == 1 and closures.on("2026-01-05") == []
    closures.remove(cid)
    assert closures.rows() == []


def test_closure_date_validation_and_slots(repo):
    service = Closures(repo.db)
    with pytest.raises(ValueError):
        service.save("2026-01-09", "2026-01-05", "Invalid")
    with pytest.raises(ValueError):
        service.save("2026-01-05", "2026-01-05", " ")
    service.save("2026-01-05", "2026-01-06", "Closed")
    slots = Scheduling(repo.db, repo.academy()).slots(1, 1, "2026-01-05", 60)
    assert slots and all(r["starts"][:10] > "2026-01-06" for r in slots)


def test_batch_attendance_is_atomic_and_only_finished(repo):
    ops = Operations(repo.db)
    one = ops.save_lesson(values(hour=9))
    two = ops.save_lesson(values(student=2, hour=11))
    now = datetime(2026, 1, 5, 10)
    with pytest.raises(ValueError, match="batch_attendance_invalid"):
        mark_pending_batch(repo.db, [one, two], "present", now)
    assert all(r["attendance"] == "pending" for r in ops.lessons())
    assert mark_pending_batch(repo.db, [one], "present", now) == 1
    with pytest.raises(ValueError):
        mark_pending_batch(repo.db, [one], "absent", now)
    assert ops.lessons()[0]["attendance"] == "present"


def test_nonworking_day_and_low_package_are_evidence_based(repo):
    ops = Operations(repo.db)
    student = ops.entity("students", 1)
    student.pop("id")
    ops.save_entity("students", dict(student, purchased_sessions=3), 1)
    first = ops.save_lesson(values(hour=9))
    ops.mark_attendance(first, "present")
    ops.save_lesson(values(hour=11))
    academy = repo.academy()
    academy.working_days = [1, 2, 3, 4]
    items = daily_brief(repo.db, academy, datetime(2026, 1, 5, 10))
    assert any(r["key"] == "closure_conflict" for r in items)
    low = next(r for r in items if r["key"] == "package_low")
    assert low["remaining"] == 2


def test_light_mode_switch_updates_text_palette_and_font_color(app, repo):
    editor = BrandEditor(Theme(), repo.academy(), Translator("en"), repo)
    editor.set_value("mode", "light")
    assert editor.theme.mode == "light" and editor.theme.font_color == "#203348"
    assert editor.theme.secondary == "#e9eef6"
    editor.set_value("font_color", "#654321")
    assert "QLabel" in stylesheet(editor.theme) and "color:#654321" in stylesheet(editor.theme)
    editor.set_value("mode", "dark")
    assert editor.theme.font_color == "#eef3fa"
    for theme in PRESETS.values():
        theme.validate()
    editor.close()


def test_light_wallpaper_is_actually_light(app):
    light = Wallpaper(PRESETS["Porcelain Mint"])
    dark = Wallpaper(PRESETS["Obsidian Gold"])
    for widget in (light, dark):
        widget.resize(640, 400)
        widget.show()
    app.processEvents()
    assert light.grab().toImage().pixelColor(20, 20).lightnessF() > 0.75
    assert dark.grab().toImage().pixelColor(20, 20).lightnessF() < 0.25
    light.close()
    dark.close()


def test_native_closure_and_batch_dialogs(app, repo):
    closures = ClosureManager(Operations(repo.db), repo.academy(), Translator("fr"), lambda: None)
    closures.title.setText("Congés")
    closures.save()
    assert len(closures.rows) == 1
    batch = BatchAttendance(Operations(repo.db), repo.academy(), Translator("en"), lambda: None)
    assert batch.checks == []
    assert any("finished" in w.text() for w in batch.findChildren(QLabel))
    closures.close()
    batch.close()
