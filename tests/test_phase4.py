import base64
from datetime import date

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from academy_os.billing import Billing, add_months
from academy_os.licensing import LicenseManager, canonical, verify
from academy_os.locale import Translator
from academy_os.models import Academy, Theme
from academy_os.phase4_locale import MESSAGES
from academy_os.storage import Database, Repository


@pytest.fixture
def billing(tmp_path):
    db = Database(tmp_path / "db")
    repo = Repository(db)
    repo.save(Academy(name="School"), Theme(), "en")
    service = Billing(db)
    student = service.save_entity("students", dict(name="Emma"))
    plan = service.add_plan("Piano monthly", 36000, "EUR", 1)
    enrollment = service.enroll(student, plan, "2026-01-31")
    yield service, student, enrollment, repo
    db.close()


def test_anchor_and_idempotent_generation(billing):
    service, _, _, _ = billing
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert service.generate("2026-03-31") == 3
    assert service.generate("2026-03-31") == 0
    assert [r["due"] for r in service.invoices("2026-03-31")] == [
        "2026-01-31",
        "2026-02-28",
        "2026-03-31",
    ]
    assert len(service.ledger()) == 3


def test_partial_payment_void_and_overpay(billing):
    service, student, _, _ = billing
    service.generate("2026-01-31")
    invoice = service.invoices("2026-02-01")[0]
    payment = service.pay(invoice["id"], 10000, "2026-02-01")
    assert service.invoices("2026-02-01")[0]["remaining"] == 26000
    with pytest.raises(ValueError):
        service.pay(invoice["id"], 26001, "2026-02-01")
    service.void_transaction(payment, "Correction")
    assert service.invoices("2026-02-01")[0]["remaining"] == 36000
    service.pay(invoice["id"], 36000, "2026-02-01")
    assert service.invoices("2026-02-01")[0]["state"] == "paid"
    assert service.profile(student, "EUR", "2026-02-01")["balance"] == 0


def test_cancel_and_transaction_rollback(billing):
    service, _, enrollment, _ = billing
    with pytest.raises(ValueError):
        service.generate("2040-01-31")
    assert service.ledger() == []
    service.cancel(enrollment)
    assert service.generate("2026-02-28") == 0


def signed(key, academy_id, expires="2026-12-31"):
    payload = dict(
        academy_id=academy_id,
        plan="Signature",
        starts="2026-01-01",
        expires=expires,
        license_id="test",
    )
    return dict(payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode())


def test_signed_activation_binding_expiry_and_tampering(billing):
    *_, repo = billing
    key = Ed25519PrivateKey.generate()
    manager = LicenseManager(repo, key.public_key())
    identity = manager.academy_id()
    document = signed(key, identity)
    manager.activate(document, "2026-10-06")
    assert manager.status("2026-10-06")["plan"] == "Signature"
    with pytest.raises(ValueError, match="license_invalid"):
        verify(document, key.public_key(), "another-academy", "2026-10-06")
    document["payload"]["plan"] = "Starter"
    with pytest.raises(ValueError):
        manager.activate(document, "2026-10-06")
    with pytest.raises(ValueError, match="license_expired"):
        manager.activate(signed(key, identity, "2026-02-01"), "2026-10-06")
    assert manager.status("2026-10-06")["plan"] == "Signature"


def test_named_theme_and_new_fields_survive_restart(billing):
    *_, repo = billing
    theme = Theme(name="My academy", background_blur=12, font_size=17, sidebar_width=270)
    repo.save_named_theme(theme)
    assert repo.named_theme("My academy") == theme
    assert repo.theme().name != theme.name
    for key in MESSAGES:
        assert Translator("en")(key) and Translator("fr")(key)


def test_branded_pdf(app, billing, tmp_path):
    from academy_os.invoice_export import export_invoice

    service, _, _, repo = billing
    service.generate("2026-01-31")
    invoice = service.invoices("2026-01-31")[0]
    path = tmp_path / "invoice.pdf"
    export_invoice(repo.academy(), repo.theme(), invoice, Translator("fr"), path)
    assert path.read_bytes().startswith(b"%PDF")


def test_billing_dialog_and_brand_controls(app, billing):
    from academy_os.phase4_ui import BillingDialog
    from academy_os.ui import MainWindow

    service, _, _, repo = billing
    dialog = BillingDialog(service, repo.academy(), Translator())
    dialog.name.setText("Annual piano")
    dialog.amount.setText("500")
    dialog.interval.setCurrentIndex(2)
    dialog.save()
    assert any(plan["interval_months"] == 12 for plan in service.plans())
    window = MainWindow(repo)
    window.editor.fields["font_size"].setValue(16)
    window.editor.fields["sidebar_width"].setValue(250)
    window.editor.theme.name = "School custom"
    window.editor.save_named()
    window.save_brand()
    assert repo.theme().sidebar_width == 250
    assert window.windowTitle().startswith("School")
    assert repo.named_theme("School custom").font_size == 16
    window.close()
