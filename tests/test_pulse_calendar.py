from datetime import datetime

import pytest
import test_agenda
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from test_agenda import values

from academy_os.agenda import WeeklyTimetable, move_from_calendar
from academy_os.business import Operations
from academy_os.closures import Closures
from academy_os.locale import Translator
from academy_os.pulse_ui import PulseDashboard
from academy_os.timeline_ui import LessonTimeline

repo = test_agenda.repo


def test_drag_move_checks_closures_and_conflicts_without_partial_write(repo):
    ops = Operations(repo.db)
    lid = ops.save_lesson(values())
    ops.save_lesson(values(student=2, hour=18))
    now = datetime(2026, 1, 5, 8)
    Closures(repo.db).save("2026-01-06", "2026-01-06", "Closed")
    with pytest.raises(ValueError, match="closure_move_blocked"):
        move_from_calendar(repo.db, repo.academy(), lid, "2026-01-06T17:00:00", now=now)
    with pytest.raises(ValueError, match="lesson_conflict"):
        move_from_calendar(repo.db, repo.academy(), lid, "2026-01-05T18:00:00", now=now)
    assert ops.lessons()[0]["starts"] == "2026-01-05T17:00:00"
    move_from_calendar(repo.db, repo.academy(), lid, "2026-01-05T19:00:00", now=now)
    assert next(r for r in ops.lessons() if r["id"] == lid)["starts"] == "2026-01-05T19:00:00"


def test_drag_weekly_series_and_single_exception(repo):
    service = WeeklyTimetable(repo.db, repo.academy())
    now = datetime(2026, 1, 5, 8)
    service.save_rule(values(), now=now)
    rows = service.lessons()
    move_from_calendar(repo.db, repo.academy(), rows[1]["id"], "2026-01-13T16:00:00", now=now)
    move_from_calendar(
        repo.db, repo.academy(), rows[0]["id"], "2026-01-05T18:00:00", series=True, now=now
    )
    assert service.rules()[0]["time"] == "18:00"
    exception = next(r for r in service.lessons() if r["id"] == rows[1]["id"])
    assert exception["starts"] == "2026-01-13T16:00:00" and exception["status"] == "scheduled"


def test_visual_canvas_drag_proposes_without_writing(app, repo):
    ops = Operations(repo.db)
    lid = ops.save_lesson(values())
    canvas = LessonTimeline(repo.academy(), repo.theme(), Translator("en"))
    canvas.resize(900, 680)
    canvas.set_data(ops.lessons(), "2026-01-05", True, datetime(2026, 1, 5, 8))
    canvas.show()
    app.processEvents()
    proposed = []
    canvas.moveRequested.connect(lambda *args: proposed.append(args))
    rect = canvas.geometry_for(ops.lessons()[0])
    point = rect.center().toPoint()
    QTest.mousePress(canvas, Qt.LeftButton, pos=point)
    QTest.mouseRelease(canvas, Qt.LeftButton, pos=point + QPoint(120, 0))
    assert proposed and proposed[0][0] == lid and proposed[0][1][:10] == "2026-01-06"
    assert ops.lessons()[0]["starts"] == "2026-01-05T17:00:00"
    canvas.close()


def test_new_dashboard_reads_real_values_and_navigates(app, repo):
    routes = []
    dashboard = PulseDashboard(
        Operations(repo.db),
        repo.academy(),
        repo.theme(),
        Translator("fr"),
        lambda: None,
        lambda *_: None,
        routes.append,
    )
    dashboard.resize(1060, 680)
    dashboard.show()
    app.processEvents()
    assert len(dashboard.kpi_tiles) == 4
    dashboard.shortcut("finance:debt")
    assert routes == ["finance:debt"]
    assert not dashboard.grab().isNull()
    dashboard.timer.stop()
    dashboard.close()
