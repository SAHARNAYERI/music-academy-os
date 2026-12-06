"""An editable import workspace shared by student lists, files and Copilot."""

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from academy_os.operations_ui import action, fill_table, money, safe, table, text, wrap_scroll
from academy_os.transfer import (
    ALIASES,
    SmartImport,
    guess_columns,
    read_paste,
    read_rows,
    workbook_sheets,
)

READERS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="academy-intake")


def parse_file(path, sheet=None):
    names = workbook_sheets(path) if sheet is None else []
    headers, rows = read_rows(path, sheet or (names[0] if names else None))
    return headers, rows, names


class IntakeDialog(QDialog):
    def __init__(self, parent, repo, tr, changed, path=None):
        super().__init__(parent)
        self.repo, self.tr, self.changed = repo, tr, changed
        self.importer = SmartImport(repo)
        self.token = None
        self.path = None
        self.reader = None
        self.has_issues = False
        self.reader_is_sheet = False
        self.read_timer = QTimer(self)
        self.read_timer.setInterval(40)
        self.read_timer.timeout.connect(self.read_finished)
        self.setWindowTitle(tr("intake_title"))
        self.resize(1100, 760)
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("intake_title"), "title"))
        layout.addWidget(text(tr("intake_subtitle"), "section"))
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        paste_page = QWidget()
        paste = QVBoxLayout(paste_page)
        paste.addWidget(text(tr("intake_paste_help"), "", True))
        self.paste = QPlainTextEdit()
        self.paste.setPlaceholderText(
            "Alice Martin\nNoah Kim\nSofia Lee\n\nname\tinstrument\tsessions\nEmma Lee\tPiano\t8"
        )
        paste.addWidget(self.paste, 1)
        row = QHBoxLayout()
        row.addWidget(action(tr("copilot_attach"), self.open_file))
        row.addWidget(action(tr("intake_read"), self.read_list, True))
        paste.addLayout(row)
        self.stack.addWidget(paste_page)
        edit_page = QWidget()
        editor = QVBoxLayout(edit_page)
        self.sheet = QComboBox()
        self.sheet.hide()
        self.sheet.currentTextChanged.connect(self.change_sheet)
        editor.addWidget(self.sheet)
        self.mapping_body = QWidget()
        self.mapping_form = QFormLayout(self.mapping_body)
        self.mapping_area = wrap_scroll(self.mapping_body)
        self.mapping_area.setMaximumHeight(165)
        self.mapping_toggle = action(tr("import_mapping_toggle"), self.toggle_mapping)
        editor.addWidget(self.mapping_toggle)
        editor.addWidget(self.mapping_area)
        self.mapping_area.hide()
        self.profiles_only = QCheckBox(tr("profiles_only"))
        editor.addWidget(self.profiles_only)
        self.currency_hint = text(
            tr("import_currency_help").format(currency=repo.academy().currency), "", True
        )
        editor.addWidget(self.currency_hint)
        self.profiles_only.toggled.connect(
            lambda checked: self.currency_hint.setText(
                tr("import_profiles_help")
                if checked
                else tr("import_currency_help").format(currency=repo.academy().currency)
            )
        )
        self.grid = table([])
        self.grid.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.SelectedClicked
        )
        editor.addWidget(self.grid, 1)
        row = QHBoxLayout()
        row.addWidget(action(tr("intake_edit"), lambda: self.stack.setCurrentIndex(0)))
        row.addWidget(action(tr("intake_review"), self.review, True))
        editor.addLayout(row)
        self.stack.addWidget(edit_page)
        review_page = QWidget()
        review = QVBoxLayout(review_page)
        review.addWidget(text(tr("copilot_nothing_written"), "", True))
        self.preview = table(
            [
                tr(k)
                for k in ("person_name", "status", "amount", "date", "method", "purchased_sessions")
            ]
        )
        self.review_tabs = QTabWidget()
        self.review_tabs.addTab(self.preview, tr("intake_valid"))
        self.issues = table([tr("row"), tr("person_name"), tr("status")])
        self.review_tabs.addTab(self.issues, tr("intake_issues"))
        review.addWidget(self.review_tabs, 1)
        self.partial = QCheckBox(tr("intake_partial"))
        self.partial.hide()
        self.partial.toggled.connect(
            lambda checked: self.confirm_button.setEnabled(bool(self.token) and checked)
        )
        review.addWidget(self.partial)
        row = QHBoxLayout()
        row.addWidget(action(tr("intake_edit"), self.edit_again))
        self.confirm_button = action(tr("intake_confirm"), self.commit, True)
        row.addWidget(self.confirm_button)
        review.addLayout(row)
        self.stack.addWidget(review_page)
        self.message = text("", "", True)
        layout.addWidget(self.message)
        if path:
            self.load_file(path)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("import_students"), "", "Tables (*.xlsx *.csv *.tsv *.txt *.json)"
        )
        if path:
            safe(self, self.tr, lambda: self.load_file(path))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            safe(self, self.tr, lambda: self.load_file(urls[0].toLocalFile()))
            event.acceptProposedAction()

    def load_file(self, path):
        if self.reader and not self.reader.done():
            return
        self.path = path
        self.reader_is_sheet = False
        self.stack.setEnabled(False)
        self.message.setText(self.tr("intake_loading"))
        self.reader = READERS.submit(parse_file, path)
        self.read_timer.start()

    def read_finished(self):
        if not self.reader or not self.reader.done():
            return
        self.read_timer.stop()
        self.stack.setEnabled(True)
        future, self.reader = self.reader, None

        def receive():
            headers, rows, names = future.result()
            if not self.reader_is_sheet:
                self.sheet.blockSignals(True)
                self.sheet.clear()
                self.sheet.addItems(names)
                self.sheet.blockSignals(False)
                self.sheet.setVisible(len(names) > 1)
            self.set_rows(headers, rows)

        safe(self, self.tr, receive)

    def change_sheet(self, name):
        if self.path and name:
            self.reader_is_sheet = True
            self.stack.setEnabled(False)
            self.reader = READERS.submit(parse_file, self.path, name)
            self.read_timer.start()

    def read_list(self):
        self.path = None
        self.sheet.hide()
        safe(self, self.tr, lambda: self.set_rows(*read_paste(self.paste.toPlainText())))

    def set_rows(self, headers, rows):
        if not 1 <= len(rows) <= 5000 or len(headers) > 60:
            raise ValueError("import_invalid")
        self.headers = headers
        self.token = None
        while self.mapping_form.rowCount():
            self.mapping_form.removeRow(0)
        mapping = guess_columns(headers)
        self.combos = {}
        for index, header in enumerate(headers):
            combo = QComboBox()
            combo.addItem(self.tr("ignore_column"), None)
            for key in ALIASES:
                combo.addItem(self.tr("person_name" if key == "name" else key), key)
            combo.setCurrentIndex(max(0, combo.findData(mapping.get(index))))
            self.mapping_form.addRow(str(header), combo)
            self.combos[index] = combo
        self.grid.setColumnCount(len(headers))
        self.grid.setHorizontalHeaderLabels(headers)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.grid.horizontalHeader().setMinimumSectionSize(140)
        for index, header in enumerate(headers):
            self.grid.setColumnWidth(index, 220 if len(str(header)) > 16 else 160)
        fill_table(self.grid, rows)
        self.message.setText(
            str(len(rows)) + " · " + self.tr("students") + " · " + self.tr("intake_detection")
        )
        self.stack.setCurrentIndex(1)

    def toggle_mapping(self):
        self.mapping_area.setVisible(not self.mapping_area.isVisible())

    def review(self):
        def preview():
            mapping = {
                i: combo.currentData() for i, combo in self.combos.items() if combo.currentData()
            }
            if self.profiles_only.isChecked():
                mapping = {
                    i: k
                    for i, k in mapping.items()
                    if k not in {"amount", "date", "method", "reference", "currency", "lesson_fee"}
                }
            if len(mapping.values()) != len(set(mapping.values())) or not (
                {"name", "first_name"} & set(mapping.values())
            ):
                raise ValueError("import_invalid")
            rows = [
                [
                    self.grid.item(r, c).text().strip() if self.grid.item(r, c) else ""
                    for c in range(self.grid.columnCount())
                ]
                for r in range(self.grid.rowCount())
            ]
            rows = [r for r in rows if any(r)]
            try:
                self.token, results, issues = self.importer.inspect(self.headers, rows, mapping)
            except ValueError as exc:
                row = getattr(self.importer, "problem_row", None)
                if row:
                    self.grid.selectRow(row - 2)
                    self.grid.scrollToItem(self.grid.item(row - 2, 0))
                    self.message.setText(str(row - 1) + " · " + self.tr(str(exc)))
                raise
            fill_table(
                self.preview,
                [
                    [
                        r["name"],
                        self.tr(r["action"]),
                        money(r["amount"], r["currency"], self.tr) if r["amount"] else "—",
                        r["date"],
                        r["method"],
                        r["sessions"],
                    ]
                    for r in results
                ],
            )
            fill_table(self.issues, [[r["row"], r["name"], self.tr(r["code"])] for r in issues])
            self.partial.blockSignals(True)
            self.partial.setChecked(False)
            self.partial.blockSignals(False)
            self.has_issues = bool(issues)
            self.partial.setVisible(self.has_issues)
            self.confirm_button.setEnabled(bool(self.token) and not issues)
            self.review_tabs.setCurrentIndex(1 if issues else 0)
            self.message.setText(
                self.tr("intake_summary").format(valid=len(results), issues=len(issues))
            )
            self.stack.setCurrentIndex(2)

        safe(self, self.tr, preview)

    def edit_again(self):
        if self.token:
            self.importer.pending.pop(self.token, None)
        self.token = None
        self.stack.setCurrentIndex(1)

    def commit(self):
        if not self.token or (self.has_issues and not self.partial.isChecked()):
            return
        if safe(self, self.tr, lambda: self.importer.apply(self.token)):
            self.token = None
            self.changed()
            self.accept()

    def closeEvent(self, event):
        self.read_timer.stop()
        if self.reader:
            self.reader.cancel()
        super().closeEvent(event)
