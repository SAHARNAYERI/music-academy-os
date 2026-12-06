"""Practice Atlas, Instrument Atelier and Academy Observatory."""

from datetime import date, timedelta

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from academy_os.equipment import Equipment
from academy_os.journey import SKILLS, Journey
from academy_os.journey_visuals import SignatureRadar
from academy_os.operations_ui import (
    action,
    card,
    clear_layout,
    fill_table,
    money,
    safe,
    table,
    text,
    today,
    wrap_scroll,
)
from academy_os.reports import Reports
from academy_os.visuals import Chart


class EntryDialog(QDialog):
    """Small, predictable forms; optional fields remain empty by default."""

    def __init__(self, title, fields, tr, commit, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(540, 420)
        self.tr, self.commit, self.fields = tr, commit, {}
        form = QFormLayout(self)
        for key, kind, value in fields:
            if kind == "date":
                widget = QDateEdit(QDate.fromString(value, "yyyy-MM-dd"))
                widget.setDisplayFormat("yyyy-MM-dd")
                widget.setCalendarPopup(True)
            elif kind == "notes":
                widget = QTextEdit(value)
                widget.setMaximumHeight(90)
            elif kind == "int":
                widget = QSpinBox()
                widget.setRange(1, 10000)
                widget.setValue(value)
            elif kind == "score":
                widget = QSpinBox()
                widget.setRange(0, 5)
                widget.setValue(value)
            elif kind == "choice":
                widget = QComboBox()
                for label, data in value:
                    widget.addItem(label, data)
            else:
                widget = QLineEdit(str(value))
            self.fields[key] = widget
            form.addRow(tr("deadline") if key == "due" else tr(key), widget)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        values = {}
        for key, w in self.fields.items():
            if isinstance(w, QComboBox):
                values[key] = w.currentData()
            elif isinstance(w, QDateEdit):
                values[key] = w.date().toString("yyyy-MM-dd")
            elif isinstance(w, QSpinBox):
                values[key] = w.value()
            elif isinstance(w, QTextEdit):
                values[key] = w.toPlainText()
            else:
                values[key] = w.text()
        return values

    def save(self):
        if safe(self, self.tr, lambda: self.commit(self.values())):
            self.accept()


def state_text(tr, value):
    return tr(
        {"ready": "stage_ready", "active": "active_status", "archived": "archived_status"}.get(
            value, value
        )
    )


def kpis(layout, values):
    for title, value in values:
        box, body = card(title)
        box.setFixedHeight(126)
        body.addWidget(text(value, "value"))
        layout.addWidget(box, 1)


class PracticePage(QWidget):
    def __init__(self, repo, academy, theme, tr, changed):
        super().__init__()
        self.repo, self.academy, self.theme, self.tr, self.changed = (
            repo,
            academy,
            theme,
            tr,
            changed,
        )
        self.service = Journey(repo.db)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("practice_help"), "", True))
        toolbar = QHBoxLayout()
        self.student = QComboBox()
        self.student.setMinimumWidth(190)
        toolbar.addWidget(self.student)
        for key in ("log_practice", "add_goal", "add_assessment", "add_piece"):
            toolbar.addWidget(
                action(tr(key), lambda checked=False, k=key: self.add(k), key == "log_practice")
            )
        layout.addLayout(toolbar)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        layout.addWidget(wrap_scroll(self.body), 1)
        self.student.currentIndexChanged.connect(self.render)
        self.refresh()

    def refresh(self):
        selected = self.student.currentData()
        self.student.blockSignals(True)
        self.student.clear()
        for row in self.service.entities("students", include_archived=True):
            self.student.addItem(
                row["name"] + (" · " + self.tr("archived_status") if not row["active"] else ""),
                row["id"],
            )
        index = self.student.findData(selected)
        if index >= 0:
            self.student.setCurrentIndex(index)
        self.student.blockSignals(False)
        self.render()

    def render(self):
        clear_layout(self.body_layout)
        student_id = self.student.currentData()
        if student_id is None:
            self.body_layout.addWidget(text(self.tr("no_student")))
            return
        self.data = self.service.atlas(student_id, today(self.academy))
        row = QHBoxLayout()
        kpis(
            row,
            [
                (self.tr("practice_28"), str(self.data["minutes"])),
                (self.tr("practice_days"), str(self.data["days"])),
                (self.tr("streak"), str(self.data["streak"])),
                (
                    self.tr("pieces_ready"),
                    str(sum(r["state"] == "ready" for r in self.data["pieces"])),
                ),
            ],
        )
        self.body_layout.addLayout(row)
        charts = QHBoxLayout()
        radar, body = card(self.tr("music_dna"))
        body.addWidget(SignatureRadar(self.data["assessments"], self.theme, self.tr))
        body.addWidget(text(self.tr("assessment_help"), "", True))
        charts.addWidget(radar, 1)
        weekly, body = card(self.tr("weekly_practice"))
        body.addWidget(
            Chart(
                self.data["weekly"],
                [self.tr("week") + " " + str(i) for i in range(1, 5)],
                self.theme.primary,
                self.theme.font_color,
            )
        )
        body.addWidget(
            text(
                self.tr("practice_28")
                + " · "
                + str(self.data["minutes"])
                + " "
                + self.tr("minutes")
            )
        )
        charts.addWidget(weekly, 1)
        self.body_layout.addLayout(charts)
        self.tabs = QTabWidget()
        self.tables = {}
        specifications = {
            "goals": (
                ["person_name", "deadline", "target_minutes", "logged", "status", "progress"],
                [
                    [
                        r["title"],
                        r["due"],
                        r["target_minutes"],
                        r["logged"],
                        state_text(self.tr, r["state"]),
                        str(r["percent"]) + "%",
                    ]
                    for r in self.data["goals"]
                ],
            ),
            "sessions": (
                ["date", "minutes", "focus", "notes"],
                [
                    [r["occurred"], r["minutes"], r["focus"], r["notes"]]
                    for r in self.data["sessions"]
                ],
            ),
            "assessments": (
                ["date", "teacher_id", *SKILLS],
                [
                    [r["occurred"], r["teacher"], *[r[k] for k in SKILLS]]
                    for r in self.data["assessments"]
                ],
            ),
            "repertoire": (
                ["person_name", "composer", "status", "notes"],
                [
                    [r["title"], r["composer"], state_text(self.tr, r["state"]), r["notes"]]
                    for r in self.data["pieces"]
                ],
            ),
        }
        for key, (headers, rows) in specifications.items():
            view = table([self.tr(k) for k in headers])
            view.setMinimumHeight(240)
            fill_table(view, rows)
            self.tables[key] = view
            self.tabs.addTab(view, self.tr(key))
        for i, goal in enumerate(self.data["goals"]):
            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(goal["percent"])
            self.tables["goals"].setCellWidget(i, 5, progress)
        self.body_layout.addWidget(self.tabs)
        buttons = QHBoxLayout()
        for key, callback in [
            ("complete_goal", self.complete),
            ("cancel_goal", self.cancel_goal),
            ("change_piece", self.piece_state),
            ("void_record", self.void),
        ]:
            buttons.addWidget(action(self.tr(key), callback))
        buttons.addStretch()
        self.body_layout.addLayout(buttons)

    def dialog(self, key, fields, commit):
        if EntryDialog(self.tr(key), fields, self.tr, commit, self).exec() == QDialog.Accepted:
            self.changed()

    def add(self, key):
        sid = self.student.currentData()
        if sid is None:
            return
        day = today(self.academy)
        if key == "add_goal":
            fields = [
                ("person_name", "text", ""),
                ("target_minutes", "int", 150),
                ("start", "date", day),
                ("due", "date", (date.fromisoformat(day) + timedelta(days=6)).isoformat()),
                ("notes", "notes", ""),
            ]
            self.dialog(
                key,
                fields,
                lambda v: self.service.add_goal(
                    sid, v["person_name"], v["target_minutes"], v["start"], v["due"], v["notes"]
                ),
            )
        elif key == "log_practice":
            goals = [(self.tr("none"), None)] + [
                (r["title"], r["id"]) for r in self.data["goals"] if r["state"] == "active"
            ]
            fields = [
                ("date", "date", day),
                ("minutes", "int", 30),
                ("goal", "choice", goals),
                ("focus", "text", ""),
                ("notes", "notes", ""),
            ]
            self.dialog(
                key,
                fields,
                lambda v: self.service.log(
                    sid, v["date"], v["minutes"], v["focus"], v["notes"], v["goal"]
                ),
            )
        elif key == "add_assessment":
            teachers = [(r["name"], r["id"]) for r in self.service.entities("teachers")]
            fields = [
                ("teacher_id", "choice", teachers),
                ("date", "date", day),
                *[(k, "score", 0) for k in SKILLS],
                ("notes", "notes", ""),
            ]
            self.dialog(
                key,
                fields,
                lambda v: self.service.assess(
                    sid, v["teacher_id"], v["date"], {k: v[k] for k in SKILLS}, v["notes"]
                ),
            )
        else:
            self.dialog(
                key,
                [("person_name", "text", ""), ("composer", "text", ""), ("notes", "notes", "")],
                lambda v: self.service.add_piece(sid, v["person_name"], v["composer"], v["notes"]),
            )

    def selected(self, key):
        row = self.tables[key].currentRow()
        data = self.data["pieces" if key == "repertoire" else key]
        return data[row] if 0 <= row < len(data) else None

    def complete(self):
        row = self.selected("goals")
        if row and safe(
            self,
            self.tr,
            lambda: self.service.change_state("practice_goals", row["id"], "completed"),
        ):
            self.changed()

    def cancel_goal(self):
        row = self.selected("goals")
        if row and safe(
            self,
            self.tr,
            lambda: self.service.change_state("practice_goals", row["id"], "cancelled"),
        ):
            self.changed()

    def piece_state(self):
        row = self.selected("repertoire")
        if not row:
            return
        stages = ("learning", "ready", "performed", "archived")
        chosen, ok = QInputDialog.getItem(
            self,
            self.tr("change_piece"),
            self.tr("status"),
            [state_text(self.tr, s) for s in stages],
            editable=False,
        )
        if ok and safe(
            self,
            self.tr,
            lambda: self.service.change_state(
                "repertoire",
                row["id"],
                stages[[state_text(self.tr, s) for s in stages].index(chosen)],
            ),
        ):
            self.changed()

    def void(self):
        key = ("goals", "sessions", "assessments", "repertoire")[self.tabs.currentIndex()]
        if key not in ("sessions", "assessments"):
            return
        row = self.selected(key)
        if not row:
            return
        reason, ok = QInputDialog.getText(self, self.tr("void_record"), self.tr("reason"))
        if ok and safe(
            self,
            self.tr,
            lambda: self.service.void(
                "practice_sessions" if key == "sessions" else "assessments", row["id"], reason
            ),
        ):
            self.changed()


class EquipmentPage(QWidget):
    def __init__(self, repo, academy, tr, changed):
        super().__init__()
        self.service, self.academy, self.tr, self.changed = Equipment(repo.db), academy, tr, changed
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("equipment_help"), "", True))
        buttons = QHBoxLayout()
        for key, callback in [
            ("add_equipment", lambda: self.edit(False)),
            ("edit", lambda: self.edit(True)),
            ("lend", self.lend),
            ("return_loan", self.return_loan),
            ("add_service", self.service_record),
        ]:
            buttons.addWidget(action(tr(key), callback, key == "add_equipment"))
        layout.addLayout(buttons)
        self.metrics = QHBoxLayout()
        layout.addLayout(self.metrics)
        self.tabs = QTabWidget()
        self.tables = {}
        for key, headers in [
            (
                "inventory",
                [
                    "person_name",
                    "category",
                    "room_id",
                    "condition",
                    "borrower",
                    "deadline",
                    "next_service",
                ],
            ),
            ("loans", ["person_name", "student_id", "start", "deadline", "returned"]),
            ("services", ["person_name", "date", "provider", "details", "next_service"]),
        ]:
            view = table([tr(k) for k in headers])
            self.tables[key] = view
            self.tabs.addTab(view, tr(key))
        layout.addWidget(self.tabs, 1)
        self.refresh()

    def refresh(self):
        day = today(self.academy)
        self.rows = {
            "inventory": self.service.inventory(),
            "loans": self.service.loans(),
            "services": self.service.services(),
        }
        clear_layout(self.metrics)
        kpis(
            self.metrics,
            [
                (self.tr("inventory"), str(len(self.rows["inventory"]))),
                (
                    self.tr("available"),
                    str(
                        sum(
                            r["condition"] == "ready" and not r["borrower"]
                            for r in self.rows["inventory"]
                        )
                    ),
                ),
                (
                    self.tr("service_overdue"),
                    str(
                        sum(
                            bool(r["service_due"])
                            and r["service_due"] < day
                            and r["condition"] != "retired"
                            for r in self.rows["inventory"]
                        )
                    ),
                ),
                (
                    self.tr("loans_overdue"),
                    str(sum(not r["returned"] and r["due"] < day for r in self.rows["loans"])),
                ),
            ],
        )
        fill_table(
            self.tables["inventory"],
            [
                [
                    r["name"],
                    r["category"],
                    r["room"] or "—",
                    state_text(self.tr, r["condition"]),
                    r["borrower"] or "—",
                    r["loan_due"] or "—",
                    r["service_due"] or "—",
                ]
                for r in self.rows["inventory"]
            ],
        )
        fill_table(
            self.tables["loans"],
            [
                [r["equipment"], r["student"], r["starts"], r["due"], r["returned"] or "—"]
                for r in self.rows["loans"]
            ],
        )
        fill_table(
            self.tables["services"],
            [
                [r["equipment"], r["occurred"], r["provider"], r["details"], r["next_due"] or "—"]
                for r in self.rows["services"]
            ],
        )

    def selected(self, key):
        index = self.tables[key].currentRow()
        return self.rows[key][index] if 0 <= index < len(self.rows[key]) else None

    def dialog(self, key, fields, commit):
        if EntryDialog(self.tr(key), fields, self.tr, commit, self).exec() == QDialog.Accepted:
            self.changed()

    def edit(self, existing):
        row = self.selected("inventory") if existing else None
        if existing and not row:
            return
        row = row or {}
        rooms = [(self.tr("none"), None)] + [
            (r["name"], r["id"]) for r in self.service.entities("rooms")
        ]
        conditions = ["ready", "maintenance", "retired"]
        conditions.sort(key=lambda k: k != row.get("condition", "ready"))
        fields = [
            ("person_name", "text", row.get("name", "")),
            ("category", "text", row.get("category", "")),
            ("serial", "text", row.get("serial", "")),
            ("room_id", "choice", rooms),
            ("condition", "choice", [(state_text(self.tr, k), k) for k in conditions]),
            ("service_due", "text", row.get("service_due", "")),
            ("notes", "notes", row.get("notes", "")),
        ]
        rooms.sort(key=lambda item: item[1] != row.get("room_id"))
        self.dialog(
            "edit" if existing else "add_equipment",
            fields,
            lambda v: self.service.save_equipment(
                v["person_name"],
                v["category"],
                v["serial"],
                v["room_id"],
                v["condition"],
                v["service_due"],
                v["notes"],
                row.get("id"),
            ),
        )

    def lend(self):
        row = self.selected("inventory")
        if not row:
            return
        students = [(r["name"], r["id"]) for r in self.service.entities("students")]
        day = today(self.academy)
        self.dialog(
            "lend",
            [
                ("student_id", "choice", students),
                ("start", "date", day),
                ("due", "date", (date.fromisoformat(day) + timedelta(days=14)).isoformat()),
                ("notes", "notes", ""),
            ],
            lambda v: self.service.lend(
                row["id"], v["student_id"], v["start"], v["due"], v["notes"]
            ),
        )

    def return_loan(self):
        if self.tabs.currentIndex() == 0:
            row = self.selected("inventory")
            loan_id = row.get("loan_id") if row else None
        else:
            row = self.selected("loans")
            loan_id = row["id"] if row else None
        if loan_id:
            self.dialog(
                "return_loan",
                [("date", "date", today(self.academy))],
                lambda v: self.service.return_loan(loan_id, v["date"]),
            )

    def service_record(self):
        row = self.selected("inventory")
        if not row:
            return
        self.dialog(
            "add_service",
            [
                ("date", "date", today(self.academy)),
                ("provider", "text", ""),
                ("details", "notes", ""),
                ("service_due", "text", ""),
            ],
            lambda v: self.service.service(
                row["id"], v["date"], v["details"], v["provider"], v["service_due"]
            ),
        )


class ReportsPage(QWidget):
    def __init__(self, repo, academy, theme, tr):
        super().__init__()
        self.repo, self.academy, self.theme, self.tr = repo, academy, theme, tr
        self.service = Reports(repo.db)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("reports_help"), "", True))
        toolbar = QHBoxLayout()
        day = QDate.fromString(today(academy), "yyyy-MM-dd")
        self.starts, self.ends = QDateEdit(day.addDays(1 - day.day())), QDateEdit(day)
        for widget in (self.starts, self.ends):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("yyyy-MM-dd")
        toolbar.addWidget(text(tr("start")))
        toolbar.addWidget(self.starts)
        toolbar.addWidget(text(tr("end")))
        toolbar.addWidget(self.ends)
        toolbar.addWidget(action(tr("refresh_report"), self.apply, True))
        toolbar.addStretch()
        toolbar.addWidget(action(tr("export_report"), self.export_pdf))
        toolbar.addWidget(action(tr("export_bundle"), self.export_bundle))
        layout.addLayout(toolbar)
        self.tabs = QTabWidget()
        pulse = QWidget()
        self.pulse = QVBoxLayout(pulse)
        self.tabs.addTab(wrap_scroll(pulse), tr("observatory"))
        self.review = table([tr(k) for k in ("rule", "record", "details", "amount", "currency")])
        self.tabs.addTab(self.review, tr("review"))
        journal = QWidget()
        jl = QVBoxLayout(journal)
        jl.addWidget(text(tr("audit_help"), "", True))
        self.journal = table([tr(k) for k in ("record", "date", "entity", "operation", "details")])
        jl.addWidget(self.journal)
        self.tabs.addTab(journal, tr("journal"))
        layout.addWidget(self.tabs, 1)
        layout.addWidget(text(tr("export_help"), "", True))
        self.applied_dates = self.dates()
        self.refresh()

    def dates(self):
        return self.starts.date().toString("yyyy-MM-dd"), self.ends.date().toString("yyyy-MM-dd")

    def apply(self):
        def commit():
            self.service.snapshot(*self.dates())
            self.applied_dates = self.dates()
            self.refresh()

        safe(self, self.tr, commit)

    def refresh(self):
        self.data = self.service.snapshot(*self.applied_dates)
        clear_layout(self.pulse)
        if not self.data["financial"]:
            self.pulse.addWidget(text(self.tr("empty")))
        for currency in self.data["financial"]:
            row = QHBoxLayout()
            kpis(
                row,
                [
                    (
                        self.tr(k) + " · " + currency["currency"],
                        money(currency[k], currency["currency"], self.tr),
                    )
                    for k in ("charged", "received", "outstanding", "credit")
                ],
            )
            self.pulse.addLayout(row)
        row = QHBoxLayout()
        kpis(
            row,
            [
                (self.tr("period_lessons"), str(self.data["lesson_count"])),
                (
                    self.tr("attendance_rate"),
                    str(self.data["attendance_rate"]) + "%"
                    if self.data["attendance_rate"] is not None
                    else "—",
                ),
                (self.tr("minutes"), str(self.data["practice_minutes"])),
                (self.tr("review"), str(len(self.data["findings"]))),
            ],
        )
        self.pulse.addLayout(row)
        row = QHBoxLayout()
        box, body = card(self.tr("learning_pulse"))
        names = {}
        for record in self.data["sessions"]:
            names[record["student"]] = names.get(record["student"], 0) + record["minutes"]
        top = sorted(names.items(), key=lambda pair: pair[1], reverse=True)[:6]
        if top:
            body.addWidget(
                Chart(
                    [r[1] for r in top],
                    [r[0].split()[0] for r in top],
                    self.theme.accent,
                    self.theme.font_color,
                )
            )
        else:
            body.addWidget(text(self.tr("empty")))
        row.addWidget(box, 1)
        box, body = card(self.tr("received"))
        entries = [
            r
            for r in self.data["ledger"]
            if r["kind"] == "payment" and not r["voided"] and r["currency"] == self.academy.currency
        ]
        monthly = {}
        for record in entries:
            monthly[record["occurred"][:7]] = (
                monthly.get(record["occurred"][:7], 0) + record["amount"]
            )
        if monthly:
            keys = sorted(monthly)
            from babel.numbers import get_currency_precision

            body.addWidget(
                Chart(
                    [
                        monthly[k] / 10 ** get_currency_precision(self.academy.currency)
                        for k in keys
                    ],
                    keys,
                    self.theme.primary,
                    self.theme.font_color,
                )
            )
        else:
            body.addWidget(text(self.tr("empty")))
        body.addWidget(text(self.academy.currency))
        row.addWidget(box, 1)
        self.pulse.addLayout(row)
        fill_table(
            self.review,
            [
                [
                    self.tr(r["rule"]),
                    r["record"],
                    r["detail"],
                    money(r["amount"], r["currency"], self.tr),
                    r["currency"],
                ]
                for r in self.data["findings"]
            ],
        )
        import json

        fill_table(
            self.journal,
            [
                [r["id"], r["occurred"], r["entity"], r["operation"], r["record_id"]]
                for r in self.service.journal()
            ],
        )
        for i, record in enumerate(self.service.journal()):
            details = json.dumps(
                {
                    "before": json.loads(record["before_json"]) if record["before_json"] else None,
                    "after": json.loads(record["after_json"]) if record["after_json"] else None,
                },
                ensure_ascii=False,
                indent=2,
            )
            self.journal.item(i, 4).setToolTip(details)
        self.journal.cellDoubleClicked.connect(self.show_change) if not getattr(
            self, "journal_connected", False
        ) else None
        self.journal_connected = True

    def show_change(self, row, column):
        if self.journal.item(row, 4):
            dialog = QDialog(self)
            dialog.setWindowTitle(self.tr("journal"))
            dialog.resize(720, 540)
            layout = QVBoxLayout(dialog)
            body = QTextEdit(self.journal.item(row, 4).toolTip())
            body.setReadOnly(True)
            layout.addWidget(body)
            dialog.exec()

    def export_bundle(self):
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("export_bundle"), "academy-finance.zip", "ZIP (*.zip)"
        )
        if path and safe(
            self, self.tr, lambda: self.service.export_bundle(self.repo, *self.applied_dates, path)
        ):
            QMessageBox.information(self, self.tr("export_bundle"), self.tr("report_saved"))

    def export_pdf(self):
        from academy_os.report_export import export_report

        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("export_report"), "academy-report.pdf", "PDF (*.pdf)"
        )
        if path and safe(
            self,
            self.tr,
            lambda: export_report(
                self.academy, self.theme, self.service.snapshot(*self.applied_dates), self.tr, path
            ),
        ):
            QMessageBox.information(self, self.tr("export_report"), self.tr("report_saved"))
