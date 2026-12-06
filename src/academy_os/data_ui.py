"""Reviewed student import, portable backups and explicit restore."""

import hashlib
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from academy_os.data_tools import Backups
from academy_os.operations_ui import action, card, fill_table, safe, table, text


def daily_backup(repository):
    from academy_os.maintenance import scheduled_backup

    return scheduled_backup(repository)


class DataHub(QWidget):
    def __init__(self, repo, academy, tr, changed, rebuild):
        super().__init__()
        self.repo, self.academy, self.tr, self.changed, self.rebuild = (
            repo,
            academy,
            tr,
            changed,
            rebuild,
        )
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        sections = []
        for key in ("data_import_tab", "data_backup_tab", "data_finance_tab", "data_reset_tab"):
            page = QWidget()
            sections.append(QVBoxLayout(page))
            tabs.addTab(page, tr(key))
        layout = sections[0]
        import_card, body = card(tr("import_students"))
        body.addWidget(text(tr("smart_import_help"), "", True))
        body.addWidget(action(tr("import_students"), self.import_students, True))
        layout.addWidget(import_card)
        layout.addStretch()
        layout = sections[1]
        backup, body = card(tr("create_backup"))
        body.addWidget(text(tr("backup_help"), "", True))
        buttons = QHBoxLayout()
        buttons.addWidget(action(tr("create_backup"), self.backup, True))
        buttons.addWidget(action(tr("inspect_restore"), self.restore))
        body.addLayout(buttons)
        self.folder = text(academy.backup_folder or "—", "", True)
        body.addWidget(self.folder)
        body.addWidget(action(tr("backup_folder_choose"), self.choose_folder))
        self.daily = QCheckBox(tr("daily_backup"))
        self.daily.setChecked(repo.setting("daily_backup", False))
        body.addWidget(self.daily)
        self.daily.toggled.connect(self.enable_daily)
        self.daily.hide()
        self.interval = QComboBox()
        from academy_os.maintenance import INTERVALS

        for days in INTERVALS:
            self.interval.addItem(tr("backup_every_" + str(days)), days)
        self.interval.setCurrentIndex(
            max(
                0,
                self.interval.findData(
                    repo.setting("backup_interval", 1 if repo.setting("daily_backup", False) else 0)
                ),
            )
        )
        self.interval.currentIndexChanged.connect(self.save_schedule)
        body.addWidget(text(tr("backup_schedule"), "eyebrow"))
        body.addWidget(self.interval)
        body.addWidget(text(tr("backup_schedule_help"), "", True))
        body.addWidget(action(tr("backup_history"), self.history))
        self.last = text("", "", True)
        body.addWidget(self.last)
        layout.addWidget(backup)
        layout.addStretch()
        layout = sections[2]
        finance, body = card(tr("finance_exchange"))
        body.addWidget(text(tr("finance_exchange_help"), "", True))
        body.addWidget(action(tr("finance_exchange"), self.export_finance))
        body.addWidget(action(tr("bank_review"), self.bank_review))
        layout.addWidget(finance)
        layout.addStretch()
        layout = sections[3]

        def open_trash():
            from academy_os.business import Operations
            from academy_os.class_ui import TrashDialog

            TrashDialog(Operations(repo.db), tr, changed, self).exec()

        layout.addWidget(action(tr("trash_title"), open_trash, True))
        layout.addWidget(action(tr("factory_reset"), self.reset))
        layout.addStretch()
        self.refresh()

    def refresh(self):
        self.last.setText(
            self.tr("backup_status") + " · " + self.repo.setting("last_backup_file", "—")
        )

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, self.tr("backup_folder_choose"))
        if folder:
            academy = self.repo.academy()
            academy.backup_folder = folder
            if safe(
                self,
                self.tr,
                lambda: self.repo.save(academy, self.repo.theme(), self.repo.language()),
            ):
                self.academy = academy
                self.folder.setText(folder)

    def enable_daily(self, value):
        if value and (
            not self.repo.academy().backup_folder
            or not Path(self.repo.academy().backup_folder).is_dir()
        ):
            self.daily.blockSignals(True)
            self.daily.setChecked(False)
            self.daily.blockSignals(False)
            QMessageBox.warning(self, self.tr("error"), self.tr("backup_folder_required"))
            return
        self.repo.set_setting("daily_backup", value)
        if value:
            safe(self, self.tr, lambda: daily_backup(self.repo))
        self.refresh()

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("create_backup"), "academy-backup.zip", "ZIP (*.zip)"
        )
        if path and safe(self, self.tr, lambda: Backups(self.repo).create(path)):
            from academy_os.maintenance import record_backup

            record_backup(self.repo, path, "manual")
            self.refresh()
            QMessageBox.information(self, self.tr("create_backup"), self.tr("backup_saved"))

    def import_students(self):
        from academy_os.transfer_ui import import_file

        import_file(self, self.repo, self.tr, self.changed)

    def save_schedule(self):
        def commit():
            self.repo.set_setting("backup_interval", self.interval.currentData())
            daily_backup(self.repo)

        safe(self, self.tr, commit)
        self.refresh()

    def history(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("backup_history"))
        dialog.resize(1050, 600)
        layout = QVBoxLayout(dialog)
        view = table([self.tr("created"), self.tr("destination")])
        fill_table(
            view,
            [[r["created"], r["path"]] for r in reversed(self.repo.setting("backup_history", []))],
        )
        layout.addWidget(view)
        dialog.exec()

    def export_finance(self):
        from academy_os.transfer import export_finance

        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("finance_exchange"), "academy-finance.zip", "ZIP (*.zip)"
        )
        if path:
            safe(self, self.tr, lambda: export_finance(self.repo, path))

    def bank_review(self):
        from academy_os.transfer_ui import bank_file

        bank_file(self, self.repo, self.tr)

    def reset(self):
        from PySide6.QtWidgets import QApplication

        from academy_os.maintenance import factory_reset

        confirmation, accepted = QInputDialog.getText(
            self, self.tr("factory_reset"), self.tr("reset_help")
        )
        if not accepted:
            return

        def commit():
            safety = factory_reset(self.repo, confirmation)
            QMessageBox.information(
                self, self.tr("factory_reset"), self.tr("reset_done") + "\n" + str(safety)
            )
            QApplication.instance().quit()

        safe(self, self.tr, commit)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, self.tr("inspect_restore"), "", "ZIP (*.zip)")
        if not path:
            return
        service = Backups(self.repo)

        def prepare():
            manifest = service.inspect(path)
            fingerprint = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            dialog = QDialog(self)
            dialog.setWindowTitle(self.tr("restore_preview"))
            dialog.resize(640, 320)
            layout = QVBoxLayout(dialog)
            layout.addWidget(text(manifest["academy"], "title"))
            layout.addWidget(text(self.tr("students") + " · " + str(manifest["students"])))
            layout.addWidget(text(self.tr("restore_confirm"), "", True))

            def apply():
                def commit():
                    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != fingerprint:
                        raise ValueError("plan_stale")
                    safety = service.restore(path)
                    QMessageBox.information(
                        dialog,
                        self.tr("restore_backup"),
                        self.tr("restore_done") + " " + str(safety),
                    )

                if safe(dialog, self.tr, commit):
                    dialog.accept()

            layout.addWidget(action(self.tr("restore_backup"), apply, True))
            if dialog.exec() == QDialog.Accepted:
                self.rebuild("data_hub")

        safe(self, self.tr, prepare)


def backup_tick(repository):
    try:
        return daily_backup(repository)
    except Exception:
        logging.exception("Automatic backup failed")
