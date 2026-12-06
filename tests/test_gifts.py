import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from academy_os.gifts import Gifts, expires_after, request
from academy_os.licensing import verify


def test_gift_zero_exact_calendar_and_one_redemption(tmp_path):
    key = Ed25519PrivateKey.generate()
    ledger = Gifts(tmp_path / "publisher.db")
    code = ledger.create(3)
    academy = str(uuid.uuid4())
    data = request(code.lower(), academy, ledger.catalog())
    result = ledger.redeem(data, key, "2026-10-06")
    payload = verify(result, key.public_key(), academy, "2027-01-05")
    assert payload["amount_minor"] == 0 and payload["discount_percent"] == 100
    assert payload["expires"] == "2027-01-05" and payload["months"] == 3
    assert ledger.redeem(data, key, "2026-11-01") == result
    data["academy_id"] = str(uuid.uuid4())
    with pytest.raises(ValueError, match="gift_used"):
        ledger.redeem(data, key, "2026-10-06")
    with pytest.raises(ValueError, match="license_invalid"):
        verify(result, key.public_key(), data["academy_id"], "2026-10-06")
    ledger.close()


def test_six_months_and_calendar_boundaries():
    assert expires_after("2026-10-06", 6) == "2027-04-05"
    assert expires_after("2026-01-31", 3) == "2026-04-29"
    assert expires_after("2023-08-31", 6) == "2024-02-28"
    with pytest.raises(ValueError):
        expires_after("2026-10-06", 2)


def test_invalid_code_cannot_consume_or_upgrade(tmp_path):
    ledger = Gifts(tmp_path / "publisher.db")
    key = Ed25519PrivateKey.generate()
    code = ledger.create(3)
    with pytest.raises(ValueError, match="gift_invalid"):
        request("HARMONY-3M-FAKE", str(uuid.uuid4()), ledger.catalog())
    data = request(code, str(uuid.uuid4()), ledger.catalog())
    data["months"] = 6
    with pytest.raises(ValueError, match="gift_invalid"):
        ledger.redeem(data, key, "2026-10-06")
    data["months"] = 3
    assert ledger.redeem(data, key, "2026-10-06")["payload"]["months"] == 3
    ledger.close()


def test_two_concurrent_academies_cannot_use_same_code(tmp_path):
    path = tmp_path / "publisher.db"
    ledger = Gifts(path)
    code = ledger.create(6)
    catalog = ledger.catalog()
    ledger.close()
    key = Ed25519PrivateKey.generate()

    def redeem(_):
        worker = Gifts(path)
        try:
            worker.redeem(request(code, str(uuid.uuid4()), catalog), key, "2026-10-06")
            return "issued"
        except ValueError as exc:
            return str(exc)
        finally:
            worker.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(redeem, range(2))) == ["gift_used", "issued"]
