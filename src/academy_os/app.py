import argparse
import json
import logging
import sys
import time

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from academy_os.config import configure_logging, data_directory
from academy_os.storage import Database, Repository
from academy_os.ui import MainWindow, SetupWizard


def main():
    parser = argparse.ArgumentParser(description="Music Academy OS")
    parser.add_argument(
        "--demo", action="store_true", help="Open a separate fictional demo workspace"
    )
    parser.add_argument(
        "--check-install",
        action="store_true",
        help="Verify bundled AI; save install-check.json in the data directory",
    )
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--check-entry", action="store_true", help=argparse.SUPPRESS)
    options, qt_args = parser.parse_known_args()
    if options.check_install:
        from academy_os import bundled_ai
        from academy_os.assistant import ActionEngine

        directory = data_directory()
        directory.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        database = Database(directory / "install-check.sqlite3")
        try:
            result = bundled_ai.plan(
                prompt="Register a piano student called Install Test.",
                context={},
                catalog=ActionEngine(Repository(database)).catalog(),
                language="en",
            )
            valid = result["actions"][0]["tool"] == "create_student"
            report = dict(ok=valid, seconds=round(time.monotonic() - start, 2), result=result)
        except Exception as exc:
            report = dict(ok=False, error=str(exc))
        finally:
            bundled_ai.runtime.close()
            database.close()
        (directory / "install-check.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        return 0 if report["ok"] else 1
    app = QApplication([sys.argv[0], *qt_args])
    app.setFont(QFont("Segoe UI", 10))
    app.setQuitOnLastWindowClosed(False)
    if options.check_entry:
        from academy_os.diagnostics import check_entry

        return check_entry(data_directory())
    app.setApplicationName("Music Academy OS")
    app.setOrganizationName("AcademyOS")
    directory = data_directory()
    if options.demo:
        directory = directory / "demo"
    configure_logging(directory)
    database = None
    from PySide6.QtCore import QLockFile

    lock = QLockFile(str(directory / "workspace.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(
            None,
            "Music Academy OS",
            "This workspace is already open. / Cet espace est déjà ouvert.",
        )
        return 0
    try:
        database = Database(directory / "academy.sqlite3")
        repo = Repository(database)
        if options.demo:
            from academy_os.demo import seed_demo

            seed_demo(repo)
        if repo.academy() is None:
            if SetupWizard(repo).exec() != QDialog.Accepted:
                return 0
        if not options.demo and not database.user:
            from academy_os.accounts import Accounts
            from academy_os.accounts_ui import LoginDialog
            from academy_os.licensing import LicenseManager
            from academy_os.locale import Translator

            LicenseManager(repo).academy_id()
            accounts = Accounts(database)
            if (
                LoginDialog(repo, Translator(repo.language()), create=accounts.count() == 0).exec()
                != QDialog.Accepted
            ):
                return 0
        window = MainWindow(repo, demo=options.demo)
        window.show()
        app.setQuitOnLastWindowClosed(True)
        if options.smoke_test:
            from PySide6.QtCore import QTimer

            def finish_smoke():
                window.grab().save(str(directory / "install-preview.png"))
                logging.info("Portable startup verified: %s", window.windowTitle())
                app.quit()

            QTimer.singleShot(1500, finish_smoke)
        return app.exec()
    except Exception:
        logging.exception("Application startup failed")
        QMessageBox.critical(
            None,
            "Music Academy OS",
            "Unable to open the workspace. / Impossible d’ouvrir l’espace.\n"
            + str(directory / "academy.log"),
        )
        return 1
    finally:
        if database:
            database.close()
        lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())
