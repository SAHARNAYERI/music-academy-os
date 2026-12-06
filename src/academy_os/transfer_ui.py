"""Column review before imports; financial rows never pass through language-model guesses."""

import json
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QFormLayout, QVBoxLayout, QWidget

from academy_os.operations_ui import action, fill_table, money, safe, table, text, wrap_scroll
from academy_os.transfer import ALIASES, guess_columns, read_rows, reconcile


def mapped_file(parent, tr, path, bank=False):
    headers, rows = read_rows(path)
    mapping = guess_columns(headers)
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("column_mapping"))
    dialog.resize(900, 650)
    layout = QVBoxLayout(dialog)
    layout.addWidget(text(tr("bank_help" if bank else "smart_import_help"), "", True))
    body = QWidget()
    form = QFormLayout(body)
    combos = {}
    options = ("date", "amount", "currency", "reference") if bank else tuple(ALIASES)
    for index, header in enumerate(headers):
        combo = QComboBox()
        combo.addItem(tr("ignore_column"), None)
        for key in options:
            combo.addItem(tr("person_name" if key == "name" else key), key)
        combo.setCurrentIndex(max(0, combo.findData(mapping.get(index))))
        form.addRow(header + " · " + str(rows[0][index])[:45], combo)
        combos[index] = combo
    layout.addWidget(wrap_scroll(body))
    layout.addWidget(action(tr("preview_import"), dialog.accept, True))
    if dialog.exec() != QDialog.Accepted:
        return None
    mapping = {index: combo.currentData() for index, combo in combos.items() if combo.currentData()}
    if len(set(mapping.values())) != len(mapping) or (
        bank and not {"date", "amount"} <= set(mapping.values())
    ):
        raise ValueError("import_invalid")
    return headers, rows, mapping


def import_file(parent, repo, tr, changed):
    from academy_os.intake_ui import IntakeDialog

    dialog = IntakeDialog(parent, repo, tr, changed)
    dialog.exec()


def bank_file(parent, repo, tr):
    path, _ = QFileDialog.getOpenFileName(
        parent, tr("bank_review"), "", "Tables (*.xlsx *.csv *.tsv *.txt *.json)"
    )
    if not path:
        return

    def prepare():
        mapped = mapped_file(parent, tr, path, bank=True)
        if not mapped:
            return
        _, rows, mapping = mapped
        report = reconcile(
            repo, [{key: str(row[index]).strip() for index, key in mapping.items()} for row in rows]
        )
        dialog = QDialog(parent)
        dialog.setWindowTitle(tr("bank_review"))
        dialog.resize(1050, 640)
        layout = QVBoxLayout(dialog)
        view = table([tr(k) for k in ("date", "amount", "reference", "status")])
        fill_table(
            view,
            [
                [
                    r["date"],
                    money(r["amount_minor"], r["currency"], tr),
                    r["reference"],
                    tr(r["state"]),
                ]
                for r in report["bank_rows"]
            ],
        )
        layout.addWidget(view)
        layout.addWidget(
            text(
                tr("missing_from_bank") + " · " + ", ".join(map(str, report["missing_from_bank"])),
                "",
                True,
            )
        )

        def save():
            destination, _ = QFileDialog.getSaveFileName(
                dialog, tr("save"), "bank-review.json", "JSON (*.json)"
            )
            if destination:
                safe(
                    dialog,
                    tr,
                    lambda: Path(destination).write_text(
                        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                    ),
                )

        layout.addWidget(action(tr("save"), save))
        dialog.exec()

    safe(parent, tr, prepare)
