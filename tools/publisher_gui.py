"""Publisher-only GUI. Never distribute this program or its key with customer installers."""

import base64
import json
import sys
import uuid
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from academy_os.gifts import Gifts
from academy_os.licensing import PLANS, canonical
from academy_os.windows_protection import protect


class Publisher(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Music Academy OS 1.2.0 · Publisher license desk")
        self.resize(620, 310)
        self.directory = (
            Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
        )
        self.path = self.directory / "publisher-key.dpapi"
        form = QFormLayout(self)
        self.academy = QLineEdit()
        self.plan = QComboBox()
        self.plan.addItems(PLANS)
        self.start = QLineEdit(date.today().isoformat())
        self.end = QLineEdit(date(date.today().year + 1, 12, 31).isoformat())
        for label, widget in [
            ("Academy UUID / Identifiant", self.academy),
            ("Plan", self.plan),
            ("Starts / Début (YYYY-MM-DD)", self.start),
            ("Expires / Fin (YYYY-MM-DD)", self.end),
        ]:
            form.addRow(label, widget)
        for label, callback in [
            ("Issue license / Créer la licence", self.issue),
            ("Redeem gift request / Valider un cadeau", self.redeem_gift),
            ("Create discount code / Créer un code", self.create_code),
            ("Export encrypted key backup / Sauvegarder la clé", self.backup),
            ("Import encrypted key backup / Restaurer la clé", self.restore),
        ]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, fn=callback: self.safe(fn))
            form.addRow(button)

    def safe(self, fn):
        try:
            fn()
        except Exception as exc:
            QMessageBox.warning(self, "Publisher desk", str(exc))

    def key(self):
        return Ed25519PrivateKey.from_private_bytes(protect(self.path.read_bytes(), decrypt=True))

    def issue(self):
        start, end = date.fromisoformat(self.start.text()), date.fromisoformat(self.end.text())
        if end < start:
            raise ValueError("Expiry must follow start / Dates invalides")
        payload = dict(
            academy_id=str(uuid.UUID(self.academy.text().strip())),
            plan=self.plan.currentText(),
            starts=start.isoformat(),
            expires=end.isoformat(),
            license_id=str(uuid.uuid4()),
        )
        signature = base64.b64encode(self.key().sign(canonical(payload))).decode()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save license", "", "License (*.academylicense)"
        )
        if path:
            Path(path).write_text(
                json.dumps(dict(payload=payload, signature=signature), indent=2), encoding="utf-8"
            )
            QMessageBox.information(self, "Publisher desk", "License created / Licence créée")

    def redeem_gift(self):
        source, _ = QFileDialog.getOpenFileName(
            self, "Gift request", "", "Gift request (*.academyrequest)"
        )
        if not source:
            return
        if Path(source).stat().st_size > 4096:
            raise ValueError("Invalid request / Demande invalide")
        document = json.loads(Path(source).read_text(encoding="utf-8"))
        target, _ = QFileDialog.getSaveFileName(
            self, "Free license", "gift.academylicense", "License (*.academylicense)"
        )
        if not target:
            return
        ledger = Gifts(self.directory / "gift-ledger.sqlite3")
        try:
            signed = ledger.redeem(document, self.key(), date.today().isoformat())
        finally:
            ledger.close()
        Path(target).write_text(json.dumps(signed, indent=2), encoding="utf-8")
        payload = signed["payload"]
        QMessageBox.information(
            self,
            "100% gift / Cadeau 100%",
            "0 · Signature · "
            + str(payload["months"])
            + " months / mois"
            + " · "
            + payload["expires"],
        )

    def create_code(self):
        months, ok = QInputDialog.getItem(
            self, "Discount duration", "Months / Mois", ["1", "3", "6", "12"], 0, False
        )
        if not ok:
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Private discount code", "discount-code-PRIVATE.txt", "Text (*.txt)"
        )
        if not target:
            return
        ledger = Gifts(self.directory / "gift-ledger.sqlite3")
        try:
            code = ledger.create(int(months))
            catalog = ledger.catalog()
        finally:
            ledger.close()
        Path(target).write_text(
            code + "\n" + months + " months; USD 0; one academy only.\n", encoding="utf-8"
        )
        (self.directory / "gift-codes.json").write_text(
            json.dumps(catalog, indent=2), encoding="utf-8"
        )
        QMessageBox.information(
            self,
            "Code created",
            "Private code saved. New code catalogs must be included in a customer update.\n"
            "Code privé enregistré. Incluez le nouveau catalogue dans une mise à jour client.",
        )

    def password(self):
        password, ok = QInputDialog.getText(
            self, "Key backup", "Backup password (minimum 12 characters)", QLineEdit.Password
        )
        if not ok:
            return None
        if len(password) < 12:
            raise ValueError("Use at least 12 characters")
        return password.encode()

    def backup(self):
        password = self.password()
        if password is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Encrypted key backup", "", "Encrypted key (*.pem)"
        )
        if path:
            data = self.key().private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(password),
            )
            Path(path).write_bytes(data)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Encrypted key backup", "", "Encrypted key (*.pem)"
        )
        if not path:
            return
        password = self.password()
        if password is None:
            return
        key = serialization.load_pem_private_key(Path(path).read_bytes(), password)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("An Ed25519 key is required")
        expected = self.directory / "license-public.key"
        if expected.exists() and expected.read_bytes() != key.public_key().public_bytes_raw():
            raise ValueError("Key does not match the customer release")
        self.path.write_bytes(protect(key.private_bytes_raw()))
        QMessageBox.information(self, "Publisher desk", "Key restored / Clé restaurée")


if __name__ == "__main__":
    if "--check-publisher" in sys.argv:
        import tempfile

        from academy_os.gifts import request
        from academy_os.licensing import verify

        with tempfile.TemporaryDirectory() as folder:
            key = Ed25519PrivateKey.generate()
            ledger = Gifts(Path(folder) / "check.sqlite3")
            for months in (1, 3, 6, 12):
                code = ledger.create(months)
                academy = str(uuid.uuid4())
                document = request(code, academy, ledger.catalog())
                signed = ledger.redeem(document, key, date.today().isoformat())
                assert (
                    verify(signed, key.public_key(), academy, date.today().isoformat())["months"]
                    == months
                )
                document["academy_id"] = str(uuid.uuid4())
                try:
                    ledger.redeem(document, key, date.today().isoformat())
                except ValueError as exc:
                    assert str(exc) == "gift_used"
                else:
                    raise AssertionError("A code activated two academies")
            ledger.close()
        raise SystemExit(0)
    app = QApplication(sys.argv)
    app.setStyleSheet(
        "QWidget{background:#142035;color:#edf5ff;font:11pt Segoe UI;} "
        "QLineEdit,QComboBox,QPushButton{padding:10px;border:1px solid #536d99;"
        "border-radius:8px;} QPushButton{background:#234976;}"
    )
    window = Publisher()
    window.show()
    raise SystemExit(app.exec())
