"""Responsive Copilot UI: guided actions and an optional local language-model planner."""

import json
import logging
import re
import sqlite3
import time
from html import escape

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from academy_os import bundled_ai, local_ai
from academy_os.assistant import ActionEngine
from academy_os.business import Operations
from academy_os.copilot_intelligence import quick_chat
from academy_os.copilot_visuals import IntelligenceMark
from academy_os.operations_ui import (
    action,
    card,
    clear_layout,
    fill_table,
    safe,
    table,
    text,
    today,
    wrap_scroll,
)

WORKERS = set()


class PlannerWorker(QThread):
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, arguments):
        super().__init__()
        self.arguments = arguments

    def run(self):
        try:
            arguments = dict(self.arguments)
            provider = arguments.pop("provider", "local")
            planner = bundled_ai.plan if provider == "bundled" else local_ai.plan
            self.result.emit(planner(**arguments))
        except ValueError as exc:
            self.failed.emit(str(exc))
        except Exception:
            logging.exception("Copilot planner failed")
            self.failed.emit("ai_unavailable")


def label_for(tr, key):
    try:
        return tr("arg_" + key)
    except KeyError:
        try:
            return tr(key)
        except KeyError:
            return key.replace("_", " ").capitalize()


def tool_label(tr, key):
    try:
        return tr("tool_" + key)
    except KeyError:
        return tr(key)


def describe_change(record, ops, tr):
    def flatten(payload):
        value = json.loads(payload) if payload else {}
        if "payload" in value:
            value = json.loads(value["payload"])
        return value

    before, after = flatten(record["before_json"]), flatten(record["after_json"])
    keys = [
        k for k in dict.fromkeys([*before, *after]) if k != "id" and before.get(k) != after.get(k)
    ]
    if not before:
        keys = [k for k in keys if after.get(k) not in ("", None, 0) or k == "active"]
        if not after.get("lesson_fee") and "fee_currency" in keys:
            keys.remove("fee_currency")
    anchor = []
    original = after or before
    if original.get("name") and "name" not in keys:
        anchor.append(str(original["name"]))
    if original.get("student_id"):
        try:
            anchor.append(ops.entity("students", original["student_id"])["name"])
        except ValueError:
            pass

    def describe(value):
        if not value:
            return "—"
        parts = list(anchor)
        for key in keys:
            current = value.get(key, "—")
            if key in ("student_id", "teacher_id") and type(current) is int:
                try:
                    current = ops.entity(
                        "students" if key == "student_id" else "teachers", current
                    )["name"]
                except ValueError:
                    pass
            elif key == "active":
                current = tr("active_status" if current else "archived_status")
            elif key in {"amount", "fixed_fee", "fee_minor", "lesson_fee"} and type(current) is int:
                from academy_os.operations_ui import money
                from academy_os.storage import Repository

                unit = (
                    value.get("currency")
                    or value.get("fee_currency")
                    or Repository(ops.db).academy().currency
                )
                current = money(current, unit, tr)
            elif key in ("status", "state", "kind"):
                try:
                    current = tr("active_status" if current == "active" else current)
                except KeyError:
                    pass
            if current in ("", None):
                current = "—"
            parts.append(
                (tr("arg_state") if key == "active" else label_for(tr, key)) + ": " + str(current)
            )
        return " · ".join(parts) if parts else "—"

    return describe(before), describe(after)


class ActionDialog(QDialog):
    def __init__(self, engine, academy, tr, tool=None, parent=None):
        super().__init__(parent)
        self.engine, self.academy, self.tr = engine, academy, tr
        self.setWindowTitle(tr("choose_action"))
        self.resize(580, 630)
        layout = QVBoxLayout(self)
        self.selector = QComboBox()
        for name in engine.catalog():
            self.selector.addItem(tool_label(tr, name), name)
        layout.addWidget(self.selector)
        layout.addWidget(text(tr("action_form_help"), "", True))
        self.body = QWidget()
        self.form = QFormLayout(self.body)
        layout.addWidget(wrap_scroll(self.body))
        buttons = QDialogButtonBox()
        buttons.addButton(tr("plan_request"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.selector.currentIndexChanged.connect(self.fields_for)
        if tool:
            self.selector.setCurrentIndex(self.selector.findData(tool))
        self.fields_for()

    def fields_for(self, *args):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.fields = {}
        self.parameters = self.engine.catalog()[self.selector.currentData()]["parameters"]
        ops = Operations(self.engine.repo.db)
        lookup = {
            "student_id": ("students", "name"),
            "teacher_id": ("teachers", "name"),
            "room_id": ("rooms", "name"),
            "equipment_id": ("equipment", "name"),
            "lesson_id": ("lessons", "starts"),
            "plan_id": ("tuition_plans", "name"),
            "goal_id": ("practice_goals", "title"),
            "invoice_id": ("invoices", "due"),
            "enrollment_id": ("enrollments", "starts"),
            "loan_id": ("equipment_loans", "due"),
            "report_id": ("receipt_reports", "reference"),
        }
        for key, default in self.parameters.items():
            choices = None
            current_tool = self.selector.currentData()
            if key == "page":
                choices = [(self.tr(k), k) for k in self.engine.pages]
            elif key == "kind" and current_tool == "manager_query":
                choices = [
                    (self.tr("copilot_query_" + k), k)
                    for k in (
                        "debtors",
                        "credits",
                        "receipts",
                        "absences",
                        "unreviewed",
                        "students",
                    )
                ]
            elif key == "attendance_state":
                choices = [(self.tr(k), k) for k in ("present", "absent", "excused")]
            elif key == "bill":
                choices = [
                    (self.tr("academy_rules"), None),
                    (self.tr("yes"), True),
                    (self.tr("no"), False),
                ]
            elif key == "kind" and current_tool in ("edit_entity", "archive_entity"):
                choices = [(self.tr(k), k) for k in ("students", "teachers", "rooms")]
            elif key == "table" and current_tool == "delete_entity":
                choices = [(self.tr(k), k) for k in ("students", "teachers", "rooms")]
            elif key == "kind" and current_tool == "change_stage":
                choices = [
                    (self.tr("goals"), "practice_goals"),
                    (self.tr("repertoire"), "repertoire"),
                ]
            elif key == "kind" and current_tool == "void_practice":
                choices = [
                    (self.tr("sessions"), "practice_sessions"),
                    (self.tr("assessments"), "assessments"),
                ]
            elif key == "state" and current_tool == "attendance":
                choices = [(self.tr(k), k) for k in ("present", "absent", "excused", "pending")]
            elif key == "state" and current_tool == "change_stage":
                from academy_os.phase56_ui import state_text

                choices = [
                    (state_text(self.tr, k), k)
                    for k in (
                        "active",
                        "completed",
                        "cancelled",
                        "learning",
                        "ready",
                        "performed",
                        "archived",
                    )
                ]
            elif key == "condition":
                from academy_os.phase56_ui import state_text

                choices = [(state_text(self.tr, k), k) for k in ("ready", "maintenance", "retired")]
            if choices is not None:
                widget = QComboBox()
                for title, value in choices:
                    widget.addItem(title, value)
            elif key in lookup:
                widget = QComboBox()
                entity, title = lookup[key]
                if default != "required":
                    widget.addItem(self.tr("none"), None)
                for row in ops.rows(f"SELECT * FROM {entity} ORDER BY id"):
                    if (
                        key == "report_id"
                        and current_tool in {"confirm_receipt", "reject_receipt"}
                        and row["status"] != "pending"
                    ):
                        continue
                    name = str(row[title]) + " · #" + str(row["id"])
                    if row.get("student_id"):
                        name = ops.entity("students", row["student_id"])["name"] + " · " + name
                    widget.addItem(name, row["id"])
            elif key in (
                "minutes",
                "actual_minutes",
                "weeks",
                "count",
                "capacity",
                "target_minutes",
                "interval",
                "record_id",
                "transaction_id",
            ):
                widget = QSpinBox()
                widget.setRange(1, 10000)
                widget.setValue(default if type(default) is int else 1)
                if key == "actual_minutes" or key == "minutes" and current_tool == "schedule_class":
                    widget.setRange(5, 480)
                    widget.setValue(60)
            elif type(default) is int:
                widget = QSpinBox()
                widget.setRange(0, 10000)
                if key == "duration_minutes":
                    widget.setRange(5, 480)
                if key == "limit":
                    widget.setRange(1, 200)
                widget.setValue(default)
            elif type(default) is bool:
                widget = QCheckBox()
                widget.setChecked(default)
            else:
                widget = QLineEdit()
                if default not in ("required", None):
                    widget.setText(str(default))
                if key in ("occurred", "from_date", "day", "through"):
                    widget.setText(today(self.academy))
                if key in ("starts", "ends"):
                    widget.setPlaceholderText(today(self.academy) + "T09:00:00")
                if key in ("values", "scores", "students"):
                    widget.setPlaceholderText("{…}")
            self.fields[key] = widget
            self.form.addRow(label_for(self.tr, key), widget)

    def requested(self):
        args = {}
        for key, widget in self.fields.items():
            if isinstance(widget, QComboBox):
                value = widget.currentData()
            elif isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, QSpinBox):
                value = widget.value()
            else:
                value = widget.text().strip()
                if not value and self.parameters[key] != "required":
                    continue
                if key in ("values", "scores", "students"):
                    value = json.loads(value)
            args[key] = value
        return [dict(tool=self.selector.currentData(), args=args)]


class Composer(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not (
            event.modifiers() & Qt.ShiftModifier
        ):
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class AssistantPage(QWidget):
    def __init__(self, repo, academy, theme, tr, pages, changed, navigate):
        super().__init__()
        self.repo, self.academy, self.theme, self.tr, self.changed, self.navigate = (
            repo,
            academy,
            theme,
            tr,
            changed,
            navigate,
        )
        self.engine = ActionEngine(repo, pages)
        self.current = None
        self.busy = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        layout = QVBoxLayout(self)
        self.clarifying = ""
        self.last_student_id = None
        self.turns = []
        hero, body = card()
        hero.setObjectName("pulseCopilot")
        heading = QHBoxLayout()
        orb = IntelligenceMark(theme, 70)
        self.orb = orb
        orb.setFixedSize(70, 70)
        heading.addWidget(orb)
        titles = QVBoxLayout()
        titles.addWidget(text(tr("copilot_local"), "eyebrow"))
        titles.addWidget(text(tr("copilot_title"), "title", True))
        titles.addWidget(text(tr("copilot_subtitle"), "", True))
        heading.addLayout(titles, 1)
        self.mode = QComboBox()
        self.mode.addItem(tr("bundled_ai_mode"), "bundled")
        self.mode.addItem(tr("shortcuts_mode"), "shortcuts")
        self.mode.addItem(tr("local_ai_mode"), "local")
        if not bundled_ai.available():
            self.mode.setCurrentIndex(1)
        self.mode.setMaximumWidth(210)
        self.mode.hide()
        heading.addWidget(action(tr("copilot_advanced"), self.tools))
        heading.addWidget(action(tr("history_title"), self.history_dialog))
        new_chat = action("↺", self.clear_chat)
        new_chat.setFixedWidth(42)
        new_chat.setStyleSheet("padding: 0px; font-size: 20px;")
        new_chat.setToolTip(tr("copilot_new_chat"))
        new_chat.setAccessibleName(tr("copilot_new_chat"))
        heading.addWidget(new_chat)
        body.addLayout(heading)
        layout.addWidget(hero)
        self.context_label = text(tr("copilot_direct"), "eyebrow", True)
        layout.addWidget(self.context_label)
        split = QSplitter()
        left, ll = card()
        self.history = QTextBrowser()
        self.history.setOpenLinks(False)
        self.history.setOpenExternalLinks(False)
        self.history.anchorClicked.connect(self.open_student_link)
        self.history.setObjectName("conversation")
        self.history.setReadOnly(True)
        self.history.setFrameStyle(0)
        self.history.document().setDefaultStyleSheet("p {line-height:150%;} h3 {font-size:20px;}")
        self.history.setHtml(
            "<h3>"
            + escape(tr("copilot_welcome"))
            + "</h3><p>"
            + escape(tr("copilot_welcome_body"))
            + "</p>"
        )
        ll.addWidget(self.history, 1)
        suggestions = QHBoxLayout()
        suggestions.addWidget(
            action(
                tr("copilot_registration_chip"),
                lambda: self.example(tr("copilot_register_example")),
            )
        )
        students = Operations(repo.db).entities("students")
        if students:
            suggestions.addWidget(
                action(
                    tr("copilot_summary_chip"),
                    lambda: self.example(tr("copilot_summary_example") + students[0]["name"]),
                )
            )
        ll.addLayout(suggestions)
        routines = QGridLayout()
        for index, key in enumerate(
            ("today", "week", "finance", "attention", "debtors", "receipts")
        ):
            routines.addWidget(
                action(tr("shortcut_" + key), lambda checked=False, k=key: self.run_shortcut(k)),
                index // 3,
                index % 3,
            )
        ll.addLayout(routines)
        writing = QGridLayout()
        for index, (key, tool) in enumerate(
            (
                ("add_student", "create_student"),
                ("add_lesson", "add_lesson"),
                ("mgr_new_report", "report_receipt"),
                ("class_outcome", "finish_class"),
            )
        ):
            writing.addWidget(
                action(tr(key), lambda checked=False, t=tool: self.choose(tool=t)),
                index // 2,
                index % 2,
            )
        ll.addLayout(writing)
        self.prompt = Composer()
        self.prompt.setObjectName("composer")
        self.prompt.submitted.connect(self.request)
        self.prompt.setPlaceholderText(tr("copilot_compose"))
        self.prompt.setMinimumHeight(82)
        self.prompt.setMaximumHeight(110)
        ll.addWidget(self.prompt)
        compose = QHBoxLayout()
        compose.addWidget(action(tr("copilot_attach"), self.attach))
        compose.addWidget(action(tr("copilot_bulk"), self.bulk))
        compose.addStretch()
        self.prepare = action(tr("copilot_send"), self.request, True)
        compose.addWidget(self.prepare)
        self.stop_button = action(tr("copilot_stop"), self.stop)
        self.stop_button.hide()
        compose.addWidget(self.stop_button)
        ll.addLayout(compose)
        self.wait_label = text("", "", True)
        self.wait_label.hide()
        ll.addWidget(self.wait_label)
        self.pulse = QTimer(self)
        self.pulse.setInterval(1000)
        self.pulse.timeout.connect(self.waiting)
        right, rr = card()
        self.review_title = text(tr("copilot_review"), "section")
        rr.addWidget(self.review_title)
        self.status = text(tr("no_pending_changes"), "", True)
        rr.addWidget(self.status)
        self.review_hint = text(tr("copilot_nothing_written"), "", True)
        rr.addWidget(self.review_hint)
        self.plan_steps = text("", "", True)
        self.plan_steps.setTextFormat(Qt.PlainText)
        self.plan_steps.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.plan_steps.hide()
        self.plan_scroll = wrap_scroll(self.plan_steps)
        self.plan_scroll.setMinimumHeight(130)
        self.plan_scroll.hide()
        rr.addWidget(self.plan_scroll, 1)
        self.audit_toggle = action(tr("copilot_exact_details"), lambda: None)
        self.audit_toggle.setCheckable(True)
        self.audit_toggle.toggled.connect(lambda checked: self.changes.setVisible(checked))
        self.audit_toggle.hide()
        rr.addWidget(self.audit_toggle)
        self.changes = table([tr("action"), tr("before"), tr("after")])
        self.changes.setMinimumHeight(100)
        self.changes.setMaximumHeight(380)
        self.changes.setWordWrap(True)
        self.changes.hide()
        rr.addWidget(self.changes, 1)
        self.result_area = QWidget()
        self.result_layout = QVBoxLayout(self.result_area)
        self.result_scroll = wrap_scroll(self.result_area)
        self.result_scroll.hide()
        rr.addWidget(self.result_scroll, 1)
        rr.addStretch()
        buttons = QHBoxLayout()
        self.apply_button = action(tr("copilot_confirm"), self.apply, True)
        self.apply_button.setEnabled(False)
        self.apply_button.hide()
        buttons.addWidget(self.apply_button)
        self.discard_button = action(tr("discard_plan"), self.discard)
        self.discard_button.hide()
        buttons.addWidget(self.discard_button)
        rr.addLayout(buttons)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        split.setSizes([760, 470])
        layout.addWidget(split, 1)
        self.refresh()

    def refresh(self):
        if self.current and self.current.fingerprint != self.engine.revision():
            self.discard()

    def history_dialog(self):
        from academy_os.workflow_ui import HistoryDialog

        HistoryDialog(self.repo, self.tr, self.changed, self).exec()

    def say(self, value, user=False):
        self.turns.append(dict(role="user" if user else "assistant", text=str(value)[:1200]))
        self.turns = self.turns[-6:]
        self.history.moveCursor(QTextCursor.End)
        name = self.tr("you") if user else self.tr("copilot_title")
        color = self.theme.accent if user else self.theme.primary
        content = escape(str(value))
        if not user:
            students = Operations(self.repo.db).entities("students", include_archived=True)
            identities = {}
            for student in students:
                identities.setdefault(escape(student["name"]), []).append(student["id"])
            names = [name for name, ids in identities.items() if len(ids) == 1]
            if names:
                pattern = (
                    r"(?<!\w)("
                    + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
                    + r")(?!\w)"
                )
                content = re.sub(
                    pattern,
                    lambda match: (
                        '<a href="student:'
                        + str(identities[match[0]][0])
                        + '" style="color:'
                        + self.theme.accent
                        + '">'
                        + match[0]
                        + "</a>"
                    ),
                    content,
                )
        self.history.append(
            "<p style='color:"
            + color
            + ";font-weight:600'>"
            + escape(name)
            + "</p><p>"
            + content.replace("\n", "<br>")
            + "</p>"
        )
        self.history.ensureCursorVisible()

    def clear_chat(self):
        if self.busy:
            self.stop()
        self.discard()
        self.clarifying = ""
        self.last_student_id = None
        self.turns = []
        self.history.clear()
        self.prompt.clear()
        self.context_label.setText(self.tr("copilot_direct"))

    def open_student_link(self, url):
        if url.scheme() != "student" or not url.path().isdigit():
            return
        from academy_os.followup_ui import student_dialog

        safe(
            self,
            self.tr,
            lambda: student_dialog(
                Operations(self.repo.db),
                self.academy,
                self.tr,
                self.changed,
                int(url.path()),
                self,
            ),
        )

    def example(self, value):
        self.prompt.setPlainText(value)
        self.prompt.setFocus()

    def tools(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("copilot_advanced"))
        layout = QVBoxLayout(dialog)
        layout.addWidget(action(self.tr("choose_action"), lambda: (dialog.accept(), self.choose())))
        layout.addWidget(
            action(self.tr("assistant_settings"), lambda: (dialog.accept(), self.configure()))
        )
        self.mode.setParent(dialog)
        self.mode.show()
        layout.addWidget(self.mode)
        dialog.exec()
        self.mode.hide()
        self.mode.setParent(self)

    def bulk(self):
        if self.busy:
            return
        from academy_os.intake_ui import IntakeDialog

        dialog = IntakeDialog(self, self.repo, self.tr, self.changed)
        dialog.paste.setPlainText(self.prompt.toPlainText())
        dialog.exec()

    def attach(self):
        if self.busy:
            return
        from academy_os.transfer_ui import import_file

        import_file(self, self.repo, self.tr, self.changed)

    def configure(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("assistant_settings"))
        dialog.resize(590, 340)
        form = QFormLayout(dialog)
        settings = self.repo.setting("local_ai", {})
        endpoint = QLineEdit(settings.get("endpoint", "http://localhost:11434"))
        model = QLineEdit(settings.get("model", ""))
        form.addRow(text(self.tr("bundled_ai_help"), "", True))
        form.addRow(self.tr("ai_endpoint"), endpoint)
        form.addRow(self.tr("ai_model"), model)
        form.addRow(text(self.tr("local_ai_help"), "", True))
        form.addRow(text(self.tr("AI_lookup_note"), "", True))
        buttons = QDialogButtonBox()
        buttons.addButton(self.tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(self.tr("cancel"), QDialogButtonBox.RejectRole)

        def save():
            if safe(dialog, self.tr, lambda: local_ai.endpoint_url(endpoint.text())):
                self.repo.set_setting(
                    "local_ai", dict(endpoint=endpoint.text(), model=model.text().strip())
                )
                self.discard()
                dialog.accept()

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        dialog.exec()

    def choose(self, checked=False, tool=None):
        if self.busy:
            return
        dialog = ActionDialog(self.engine, self.academy, self.tr, tool, self)
        if dialog.exec() == QDialog.Accepted:
            safe(self, self.tr, lambda: self.show_plan(self.engine.preview(dialog.requested())))

    def request(self):
        if self.busy:
            return
        prompt = self.prompt.toPlainText().strip()
        if not prompt:
            return
        self.discard()
        self.ignore_result = False
        self.say(prompt, user=True)
        self.prompt.clear()
        followup = bool(self.clarifying)
        if self.clarifying and re.match(
            r"^(?:show|what|how|who|when|list|register|add|record|montre|affiche|inscris|ajoute|بگو|چند|چه|شاگرد|هنرجو)\b",
            prompt,
            re.I,
        ):
            self.clarifying = ""
            followup = False
        if self.clarifying:
            prompt = self.clarifying + "\n" + prompt
            self.clarifying = ""
        if prompt.casefold().strip() in {
            "add student",
            "register a student",
            "register a new student",
            "add a new student",
            "register student",
            "ajouter élève",
            "شاگرد اضافه کن",
            "هنرجو اضافه کن",
        }:
            self.clarifying = "add student"
            self.say(self.tr("copilot_missing_name"))
            return
        if prompt.startswith("add student\n"):
            prompt = "add student " + prompt.split("\n", 1)[1]
        self.last_request = prompt
        try:
            from academy_os.routine_chat import routine_chat

            quick = routine_chat(self.repo, prompt, self.last_student_id)
            if quick is None:
                quick = quick_chat(self.repo, prompt, self.last_student_id)
            if quick is not None:
                self.context_label.setText(self.tr("copilot_direct"))
                self.preview_actions(quick)
                return
        except ValueError as exc:
            self.say(self.tr(str(exc)))
            return
        lines = [line for line in prompt.splitlines() if line.strip()]
        if (
            not followup
            and len(lines) > 1
            and ("\t" in prompt or all(len(line.split()) <= 4 for line in lines))
            and not any(
                lines[0].casefold().startswith(word)
                for word in ("add ", "register ", "please ", "show ", "tell ", "اضافه ", "ثبت ")
            )
        ):
            from academy_os.intake_ui import IntakeDialog

            dialog = IntakeDialog(self, self.repo, self.tr, self.changed)
            dialog.paste.setPlainText(prompt)
            dialog.read_list()
            if dialog.exec() == QDialog.Accepted:
                self.say(self.tr("intake_saved"))
            return
        if self.mode.currentData() == "shortcuts":

            def prepare():
                actions = self.engine.shortcut(prompt, today(self.academy))
                if actions is None:
                    raise ValueError("no_shortcut")
                self.show_plan(self.engine.preview(actions))

            safe(self, self.tr, prepare)
            return
        settings = self.repo.setting("local_ai", {})
        if len(prompt) > 4000:
            self.say(self.tr("copilot_large_request"))
            return
        if self.mode.currentData() == "local" and not settings.get("model"):
            self.say(self.tr("ai_model_required"))
            self.configure()
            return
        if self.mode.currentData() == "bundled":
            if not bundled_ai.available():
                self.say(self.tr("bundled_ai_missing"))
                return
            try:
                actions = self.engine.shortcut(prompt, today(self.academy))
                if actions is not None:
                    self.show_plan(self.engine.preview(actions))
                    return
            except ValueError:
                pass
        from academy_os.copilot_context import retrieve_context

        context = retrieve_context(
            self.repo, prompt, self.engine.pages, self.last_student_id, self.turns[:-1]
        )
        self.context_label.setText(
            self.tr("copilot_context_ready").format(
                students=context["student_count"], matches=len(context["matched_student_ids"])
            )
        )
        context = bundled_ai.compact_context(context, prompt)
        worker = PlannerWorker(
            dict(
                provider=self.mode.currentData(),
                endpoint=settings.get("endpoint", "http://localhost:11434"),
                model=settings.get("model", ""),
                prompt=prompt[:4000],
                context=context,
                catalog=self.engine.catalog(),
                language=self.tr.language,
            )
        )
        WORKERS.add(worker)
        worker.result.connect(self.model_result)
        worker.failed.connect(self.model_error)
        worker.finished.connect(lambda w=worker: WORKERS.discard(w))
        self.busy = True
        self.started = time.monotonic()
        self.pulse.start()
        self.orb.set_busy(True)
        self.stop_button.show()
        self.wait_label.show()
        self.say(self.tr("copilot_wait_chat"))
        self.waiting()
        self.prepare.setEnabled(False)
        self.status.setText(self.tr("planning"))
        if not getattr(QApplication.instance(), "copilot_shutdown_connected", False):

            def shutdown():
                bundled_ai.runtime.cancel()
                for running in list(WORKERS):
                    running.wait(26000)
                bundled_ai.runtime.close()

            QApplication.instance().aboutToQuit.connect(shutdown)
            QApplication.instance().copilot_shutdown_connected = True
        worker.start()

    def model_result(self, document):
        self.finish_wait()
        if getattr(self, "ignore_result", False):
            return
        if document["clarification"]:
            self.clarifying = getattr(self, "last_request", "")
            self.say(document["clarification"])
            self.status.setText(self.tr("no_pending_changes"))
            return
        if not document.get("actions"):
            self.say(self.tr("copilot_empty"))
            return
        self.preview_actions(document["actions"])

    def model_error(self, key):
        self.finish_wait()
        if getattr(self, "ignore_result", False):
            return
        self.status.setText(self.tr(key))
        self.say(self.tr(key))

    def preview_actions(self, actions):
        try:
            self.show_plan(self.engine.preview(actions))
        except (ValueError, sqlite3.DatabaseError) as exc:
            key = str(exc)
            if isinstance(exc, sqlite3.DatabaseError):
                key = (
                    "lesson_conflict"
                    if "lesson_conflict" in key
                    else "read_only"
                    if "not authorized" in key
                    else "error"
                )
            try:
                message = self.tr(key)
            except KeyError:
                message = self.tr("action_invalid")
            self.status.setText(message)
            self.status.show()
            self.say(message + "\n" + self.tr("copilot_fix_prompt"))
            self.clarifying = getattr(self, "last_request", "")

    def run_shortcut(self, key):
        if not self.busy:
            self.prompt.setPlainText(self.tr("shortcut_" + key + "_prompt"))
            self.request()

    def waiting(self):
        seconds = int(time.monotonic() - self.started)
        self.wait_label.setText(self.tr("copilot_wait").format(seconds=seconds))
        if seconds >= 120 and not getattr(self, "ignore_result", False):
            self.stop(timeout=True)

    def stop(self, checked=False, timeout=False):
        if not self.busy:
            return
        self.ignore_result = True
        bundled_ai.runtime.cancel()
        self.pulse.stop()
        self.orb.set_busy(False)
        self.stop_button.setEnabled(False)
        self.say(self.tr("copilot_timeout" if timeout else "copilot_stopped"))
        self.wait_label.setText(self.tr("copilot_stopped"))

    def finish_wait(self):
        self.busy = False
        self.prepare.setEnabled(True)
        self.pulse.stop()
        self.orb.set_busy(False)
        self.stop_button.hide()
        self.stop_button.setEnabled(True)
        self.wait_label.hide()

    def show_plan(self, plan):
        self.current = plan
        if plan.writing:
            self.context_label.setText(self.tr("copilot_prepared").format(count=len(plan.actions)))
        self.review_title.setText(self.tr("copilot_review" if plan.writing else "copilot_results"))
        self.apply_button.setVisible(plan.writing)
        self.status.setVisible(plan.writing)
        self.discard_button.setVisible(plan.writing)
        self.audit_toggle.setChecked(False)
        self.audit_toggle.setVisible(plan.writing)
        self.changes.hide()
        self.review_hint.setVisible(plan.writing)
        self.plan_steps.setVisible(plan.writing)
        self.plan_scroll.setVisible(plan.writing)
        ops = Operations(self.repo.db)
        if plan.writing:
            from academy_os.copilot_review import plan_summary

            self.plan_steps.setText(plan_summary(self.repo, plan, self.tr, tool_label))
        fill_table(
            self.changes,
            [
                [
                    label_for(self.tr, r["entity"]) + " · #" + r["record_id"],
                    *describe_change(r, ops, self.tr),
                ]
                for r in plan.changes
            ],
        )
        for row in range(self.changes.rowCount()):
            for column in range(3):
                self.changes.item(row, column).setToolTip(self.changes.item(row, column).text())
        self.changes.resizeRowsToContents()
        clear_layout(self.result_layout)
        self.result_scroll.setVisible(not plan.writing)
        for result in plan.results:
            if result["tool"] == "app_help":
                value = result["result"]
                self.say(value["title"] + "\n" + value["body"])
                panel, body = card(value["title"])
                body.addWidget(text(value["body"], "", True))
                body.addWidget(
                    action(
                        self.tr(value["page"]),
                        lambda checked=False, page=value["page"]: self.navigate(page),
                        True,
                    )
                )
                self.result_layout.addWidget(panel)
                continue
            if result["tool"] == "manager_query":
                self.show_manager_query(result["result"])
                continue
            if result["tool"] == "daily_decisions":
                from academy_os.operations_ui import money

                value = result["result"]
                lines = [
                    value["day"],
                    self.tr("conduct_actions") + ": " + str(value["count"]),
                    self.tr("conduct_pending") + ": " + str(value["pending"]),
                ]
                for item in value["items"]:
                    line = self.tr(item["key"]) + " · " + item["name"]
                    if "amount" in item:
                        line += " · " + money(
                            item["amount"], item.get("currency", self.academy.currency), self.tr
                        )
                    lines.append(line)
                self.say("\n".join(lines))
                self.result_layout.addWidget(
                    action(self.tr("conductor"), lambda: self.navigate("conductor"), True)
                )
                continue
            if result["tool"] == "student_insight":
                self.last_student_id = result["result"]["student_id"]
                self.insight(result["result"])
                continue
            if result["tool"] == "finance_snapshot":
                from academy_os.operations_ui import money

                value = result["result"]
                self.say(
                    "\n".join(
                        [
                            self.tr("this_month") + " · " + value["day"][:7],
                            self.tr("receipts")
                            + ": "
                            + money(value["paid"], value["currency"], self.tr),
                            self.tr("charges_view")
                            + ": "
                            + money(value["charged"], value["currency"], self.tr),
                            self.tr("debtors")
                            + ": "
                            + money(value["outstanding"], value["currency"], self.tr),
                            self.tr("hours_view") + ": " + str(round(value["hours"], 2)),
                        ]
                    )
                )
                continue
            if isinstance(result["result"], dict) and result["tool"] == "session_summary":
                summary, body = card(tool_label(self.tr, result["tool"]))
                for key, value in result["result"].items():
                    body.addWidget(
                        text(label_for(self.tr, key) + " · " + str(value), "section", True)
                    )
                self.result_layout.addWidget(summary)
                self.say(
                    "\n".join(
                        label_for(self.tr, k) + ": " + str(v) for k, v in result["result"].items()
                    )
                )
            if isinstance(result["result"], list) and not result["result"]:
                self.say(tool_label(self.tr, result["tool"]) + " · " + self.tr("no_results"))
                self.result_layout.addWidget(
                    text(tool_label(self.tr, result["tool"]) + " · 0", "section")
                )
            if (
                isinstance(result["result"], list)
                and result["result"]
                and isinstance(result["result"][0], dict)
            ):
                headers = list(result["result"][0])
                if not plan.writing:
                    self.say(
                        tool_label(self.tr, result["tool"])
                        + " · "
                        + str(len(result["result"]))
                        + "\n"
                        + "\n".join(
                            " · ".join(
                                str(r[k])
                                for k in (
                                    "student",
                                    "name",
                                    "starts",
                                    "teacher",
                                    "status",
                                    "live_state",
                                    "attendance",
                                )
                                if r.get(k) is not None
                            )
                            for r in result["result"][:12]
                        )
                    )
                view = table([label_for(self.tr, k) for k in headers])
                fill_table(view, [[r.get(k, "") for k in headers] for r in result["result"]])
                if "student" in headers and all("student_id" in r for r in result["result"]):
                    from academy_os.followup_ui import bind_student_table

                    bind_student_table(
                        view,
                        result["result"],
                        headers.index("student"),
                        Operations(self.repo.db),
                        self.academy,
                        self.tr,
                        self.changed,
                    )
                view.setMinimumHeight(240)
                self.result_layout.addWidget(
                    text(
                        tool_label(self.tr, result["tool"]) + " · " + str(len(result["result"])),
                        "section",
                    )
                )
                self.result_layout.addWidget(view)
        self.status.setText(self.tr("plan_ready" if plan.writing else "read_result"))
        if plan.writing:
            self.say(
                str(len(plan.changes))
                + " · "
                + self.tr("copilot_review")
                + "\n"
                + self.tr("copilot_nothing_written")
            )
        self.apply_button.setEnabled(plan.writing)
        if not plan.writing:
            for result in plan.results:
                if result["tool"] == "navigate":
                    self.navigate(result["result"]["page"])

    def insight(self, result):
        from academy_os.operations_ui import money

        summary, body = card(result["student"])
        body.addWidget(text(self.tr("copilot_fact_source"), "eyebrow", True))
        if result.get("as_of"):
            body.addWidget(text(result["as_of"], "eyebrow"))
        grid = QGridLayout()
        for i, (key, label) in enumerate(
            (
                ("attended", "copilot_attended"),
                ("absent", "absent"),
                ("upcoming", "copilot_upcoming"),
                ("purchased_sessions", "copilot_purchased"),
            )
        ):
            tile, content = card()
            content.addWidget(text(str(result[key]), "metric"))
            content.addWidget(text(self.tr(label), "", True))
            grid.addWidget(tile, i // 2, i % 2)
        body.addLayout(grid)
        lines = [
            result["student"] + " · " + str(result["attended"]) + " " + self.tr("copilot_attended")
        ]
        if result.get("month"):
            currency = self.academy.currency
            lines.extend(
                [
                    self.tr("this_month") + " · " + result["month"],
                    self.tr("present")
                    + ": "
                    + str(result["month_attended"])
                    + " · "
                    + self.tr("absent")
                    + ": "
                    + str(result["month_absent"])
                    + " · "
                    + self.tr("cancelled")
                    + ": "
                    + str(result["month_cancelled"]),
                    self.tr("month_paid")
                    + ": "
                    + money(result["month_paid_minor"], currency, self.tr),
                    self.tr("month_due")
                    + ": "
                    + money(result["month_invoice_due_minor"], currency, self.tr),
                    self.tr("lesson_fee")
                    + ": "
                    + money(result["lesson_fee_minor"], result["fee_currency"], self.tr),
                ]
            )
        for currency in result["finance"]:
            paid = money(currency["paid_minor"], currency["currency"], self.tr)
            balance = money(currency["balance_minor"], currency["currency"], self.tr)
            body.addWidget(text(self.tr("copilot_paid") + " · " + paid, "section"))
            body.addWidget(text(self.tr("copilot_balance") + " · " + balance, "", True))
            lines.append(
                self.tr("copilot_paid")
                + ": "
                + paid
                + " · "
                + self.tr("copilot_balance")
                + ": "
                + balance
            )
        if result["next_lesson"]:
            body.addWidget(text(self.tr("next_lesson") + " · " + result["next_lesson"], "", True))
        if result["payments"]:
            body.addWidget(text(self.tr("copilot_recent"), "section"))
            for payment in result["payments"]:
                body.addWidget(
                    text(
                        payment["date"]
                        + " · "
                        + money(payment["amount_minor"], payment["currency"], self.tr)
                        + " · "
                        + payment["method"],
                        "",
                        True,
                    )
                )
        self.result_layout.addWidget(summary)
        self.say("\n".join(lines))

    def show_manager_query(self, result):
        from academy_os.operations_ui import money

        panel, body = card(self.tr("copilot_query_" + result["kind"]))
        count = self.tr("copilot_query_count").format(
            count=result["count"], shown=len(result["rows"])
        )
        body.addWidget(text(count, "section"))
        lines = [self.tr("copilot_query_" + result["kind"]), count]
        for currency, amount in result["totals"].items():
            value = money(amount, currency, self.tr)
            body.addWidget(text(value, "kpi"))
            lines.append(value)
        rows = result["rows"]
        if rows:
            keys = [k for k in rows[0] if k not in {"student_id", "currency"}]
            grid = table([label_for(self.tr, key) for key in keys])
            grid.setMinimumHeight(220)
            fill_table(
                grid,
                [
                    [
                        money(row[key], row["currency"], self.tr)
                        if key == "amount"
                        else self.tr(row[key])
                        if key in {"status", "attendance"}
                        else str(row[key])
                        for key in keys
                    ]
                    for row in rows
                ],
            )
            grid.cellDoubleClicked.connect(
                lambda index, column, values=rows: self.open_student_link(
                    QUrl("student:" + str(values[index]["student_id"]))
                )
            )
            body.addWidget(grid)
            for row in rows[:10]:
                line = row["student"]
                if "amount" in row:
                    line += " · " + money(row["amount"], row["currency"], self.tr)
                elif "starts" in row:
                    line += " · " + row["starts"][:16].replace("T", " ")
                lines.append(line)
        basis_key = (
            "copilot_query_asof"
            if result["kind"] in {"debtors", "credits"}
            else "copilot_query_allthrough"
            if result["from_date"] == "0001-01-01"
            else "copilot_query_basis"
        )
        body.addWidget(
            text(
                self.tr(basis_key).format(first=result["from_date"], last=result["through"]),
                "",
                True,
            )
        )
        self.result_layout.addWidget(panel)
        self.say("\n".join(lines))

    def discard(self):
        if self.busy:
            self.ignore_result = True
            bundled_ai.runtime.cancel()
        if self.current:
            self.engine.pending.pop(self.current.token, None)
        self.current = None
        self.changes.hide()
        self.plan_steps.hide()
        self.plan_scroll.hide()
        self.audit_toggle.hide()
        self.apply_button.hide()
        self.discard_button.hide()
        self.apply_button.setEnabled(False)
        self.status.setText(self.tr("no_pending_changes"))

    def apply(self):
        if not self.current:
            return
        plan = self.current
        if (
            any(a["tool"] in ("theme", "identity") for a in plan.actions)
            and self.window().dirty()
            and not self.window().confirm_discard()
        ):
            return
        applied = []
        if safe(self, self.tr, lambda: applied.extend(self.engine.apply(plan.token))):
            from academy_os.copilot_contract import resolved_arguments

            identities = set()
            for index, result in enumerate(applied):
                if result["tool"] == "create_student":
                    identities.add(result["result"])
                else:
                    arguments = resolved_arguments(plan.actions[index]["args"], applied[:index])
                    if type(arguments.get("student_id")) is int:
                        identities.add(arguments["student_id"])
            self.last_student_id = next(iter(identities)) if len(identities) == 1 else None
            self.current = None
            self.context_label.setText(self.tr("plan_done"))
            self.review_title.setText(self.tr("plan_done"))
            self.apply_button.setEnabled(False)
            self.status.setText(self.tr("plan_done"))
            self.say(self.tr("plan_done"))
            self.changes.hide()
            self.apply_button.hide()
            self.discard_button.hide()
            if any(a["tool"] in ("identity", "theme") for a in plan.actions):
                self.window().build("assistant_page")
            else:
                self.changed()
