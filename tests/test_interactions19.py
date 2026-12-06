from datetime import datetime

import pytest
import test_agenda
from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from academy_os import agenda
from academy_os.analytics_ui import dashboard_series
from academy_os.business import Operations
from academy_os.locale import Translator
from academy_os.operations_ui import LessonDialog, SchedulePage
from academy_os.student_workspace import StudentWorkspace

repo = test_agenda.repo


def test_minutes_controls_preserve_chosen_length_when_start_changes(app, repo):
    dialog = LessonDialog(Operations(repo.db), repo.academy(), Translator(), student_id=1)
    for minutes in (10, 50, 75):
        dialog.minutes.setValue(minutes)
        dialog.fields["starts"].setDateTime(dialog.fields["starts"].dateTime().addSecs(900))
        assert (
            dialog.fields["starts"].dateTime().secsTo(dialog.fields["ends"].dateTime())
            == minutes * 60
        )
    dialog.fields["ends"].setDateTime(dialog.fields["starts"].dateTime().addSecs(45 * 60))
    assert dialog.minutes.value() == 45
    row = dict(test_agenda.values(), id=8, room_id=None)
    edit = LessonDialog(Operations(repo.db), repo.academy(), Translator(), row)
    edit.minutes.setValue(50)
    edit.fields["starts"].setDateTime(edit.fields["starts"].dateTime().addSecs(900))
    assert edit.fields["starts"].dateTime().secsTo(edit.fields["ends"].dateTime()) == 3000
    dialog.close()
    edit.close()


def test_native_calendar_click_opens_exact_profile_and_keeps_actions(app, repo, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    import academy_os.followup_ui as links
    import academy_os.workflow as workflow

    monkeypatch.setattr(workflow, "clock", lambda academy: datetime(2026, 1, 5, 8))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: pytest.fail(str(args[-1])))

    monkeypatch.setattr(agenda, "clock", lambda academy: datetime(2026, 1, 5, 8))
    ops = Operations(repo.db)
    first = ops.save_lesson(test_agenda.values())
    second = ops.save_lesson(test_agenda.values(student=2, hour=18))
    page = SchedulePage(ops, repo.academy(), Translator(), lambda: page.refresh())
    page.date.setDate(QDate(2026, 1, 5))
    page.resize(1100, 850)
    page.show()
    app.processEvents()
    opened = []
    monkeypatch.setattr(
        links,
        "student_dialog",
        lambda ops, academy, tr, changed, sid, parent, *args: opened.append(sid),
    )
    rect = page.timeline.geometry_for(page.rows[1])
    QTest.mouseClick(page.timeline, Qt.LeftButton, pos=rect.center().toPoint())
    assert opened == [2]
    assert page.selected()["id"] == second
    page.refresh()
    assert page.selected()["id"] == second
    buttons = {b.property("lesson_action"): b for b in page.lesson_buttons}
    assert buttons["move_quick"].isEnabled() and buttons["cancel_lesson"].isEnabled()
    assert not buttons["makeup"].isEnabled()
    from academy_os.class_ui import ClassStatusDialog as CancelDialog
    from academy_os.workflow_ui import MoveDialog

    entered = []
    monkeypatch.setattr(
        MoveDialog,
        "exec",
        lambda self: entered.append(("move", self.row["id"])) or QDialog.Rejected,
    )
    monkeypatch.setattr(
        CancelDialog,
        "exec",
        lambda self: entered.append(("cancel", self.row["id"])) or QDialog.Rejected,
    )
    QTest.mouseClick(buttons["move_quick"], Qt.LeftButton)
    QTest.mouseClick(buttons["cancel_lesson"], Qt.LeftButton)
    assert entered == [("move", second), ("cancel", second)]
    from PySide6.QtWidgets import QInputDialog

    monkeypatch.setattr(QInputDialog, "getInt", lambda *args: (50, True))
    QTest.mouseClick(buttons["duration_quick"], Qt.LeftButton)
    assert ops.lessons()[1]["ends"] == "2026-01-05T18:50:00"
    for state in ("present", "absent", "excused", "pending"):
        QTest.mouseClick(buttons[state], Qt.LeftButton)
        assert ops.lessons()[1]["attendance"] == state
        if state == "absent":
            monkeypatch.setattr(
                LessonDialog,
                "exec",
                lambda self: entered.append(("makeup", self.replaces_id)) or QDialog.Rejected,
            )
            QTest.mouseClick(buttons["makeup"], Qt.LeftButton)
            assert entered[-1] == ("makeup", second)
    assert ops.lessons()[0]["id"] == first and ops.lessons()[0]["attendance"] == "pending"
    page.filter.setText("unknown")
    assert all(not b.isEnabled() for b in page.lesson_buttons)
    page.close()


@pytest.mark.parametrize("language", ["en", "fr"])
def test_real_student_workspace_constructs_with_class_finance_tabs(app, repo, language):
    ops = Operations(repo.db)
    ops.save_lesson(test_agenda.values())
    dialog = StudentWorkspace(
        ops, repo.academy(), repo.theme(), Translator(language), lambda: None, 1
    )
    assert dialog.student_id == 1 and dialog.tabs.count() == 4
    dialog.month.setDate(QDate(2026, 1, 5))
    assert len(dialog.lesson_rows) == 1
    dialog.close()


def test_dashboard_charts_use_actual_currency_and_exclude_voids(repo):
    ops = Operations(repo.db)
    ops.save_lesson(test_agenda.values())
    ops.mark_attendance(1, "present")
    ops.add_transaction(1, "payment", 10000, "EUR", "2026-01-05")
    ops.add_transaction(1, "charge", 15000, "EUR", "2026-01-05")
    wrong = ops.add_transaction(1, "payment", 99000, "USD", "2026-01-05")
    void = ops.add_transaction(1, "payment", 80000, "EUR", "2026-01-05")
    ops.void_transaction(void, "Test correction")
    series = dashboard_series(ops, repo.academy(), datetime(2026, 1, 5))
    assert series["receipts"][-1] == 100 and series["charges"][-1] == 150
    assert series["attendance"] == [1, 0, 0, 0] and series["volume"] == [1, 0, 0, 0, 0, 0, 0]
    assert wrong


def test_native_chart_clicks_route_to_specific_pages(app, repo):
    from academy_os.models import Theme
    from academy_os.pulse_ui import PulseDashboard

    targets = []
    view = PulseDashboard(
        Operations(repo.db),
        repo.academy(),
        Theme(),
        Translator(),
        lambda: None,
        lambda key: None,
        targets.append,
    )
    view.resize(1200, 1000)
    view.show()
    app.processEvents()
    for plot in view.analytics:
        QTest.mouseClick(plot, Qt.LeftButton)
    assert targets == ["finance", "attendance_page", "schedule"]
    view.close()


def test_installer_has_explicit_shortcut_and_finish_choices():
    from pathlib import Path

    value = (Path(__file__).parents[1] / "tools/installer.nsi").read_text(encoding="utf-8")
    assert "MUI_PAGE_COMPONENTS" in value
    assert 'Section "$(DesktopText)"' in value
    assert 'Section "$(StartText)"' in value
    assert 'MUI_FINISHPAGE_RUN "$INSTDIR\\MusicAcademyOS.exe"' in value
    assert "MUI_FINISHPAGE_SHOWREADME_FUNCTION TaskbarOptions" in value
    assert 'Delete "$DESKTOP\\${REGKEY}.lnk"' in value
