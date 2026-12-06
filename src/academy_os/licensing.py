"""Signed, academy-bound offline entitlements; no payment-provider simulation."""

import base64
import json
import uuid
from datetime import date, timedelta
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PLANS = ("Starter", "Studio", "Signature")


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def verify(document, public_key, academy_id, today):
    try:
        payload = document["payload"]
        public_key.verify(
            base64.b64decode(document["signature"], validate=True), canonical(payload)
        )
        if payload["academy_id"] != academy_id or payload["plan"] not in PLANS:
            raise ValueError("license_invalid")
        issued = date.fromisoformat(payload["starts"])
        expires = date.fromisoformat(payload["expires"])
        current = date.fromisoformat(today)
        if not payload["license_id"] or not issued <= current <= expires:
            raise ValueError("license_expired")
        return payload
    except (KeyError, TypeError, InvalidSignature, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc) == "license_expired":
            raise
        raise ValueError("license_invalid") from exc


class LicenseManager:
    def __init__(self, repository, public_key=None, release=None):
        self.repo = repository
        self.release = (
            bool(getattr(__import__("sys"), "frozen", False)) if release is None else release
        )
        self.key = public_key
        if self.key is None:
            path = Path(__file__).parent / "assets/license-public.key"
            if path.exists():
                self.key = Ed25519PublicKey.from_public_bytes(path.read_bytes())

    def academy_id(self):
        value = self.repo.setting("academy_id")
        if not value:
            value = str(uuid.uuid4())
            from academy_os.accounts import system_access

            with system_access(self.repo.db):
                self.repo.set_setting("academy_id", value)
        return value

    def status(self, today):
        document = self.repo.setting("license", None)
        if not document:
            return self.trial(today) if self.release else {"state": "development"}
        try:
            if self.key is None:
                raise ValueError("license_invalid")
            payload = verify(document, self.key, self.academy_id(), today)
            days = (date.fromisoformat(payload["expires"]) - date.fromisoformat(today)).days + 1
            return dict(payload, state="licensed", days=days)
        except ValueError as exc:
            return {"state": str(exc)}

    def trial(self, today):
        from academy_os.windows_protection import protect

        path = self.repo.db.directory / "trial.state"
        current = date.fromisoformat(today)
        try:
            if path.exists():
                state = json.loads(protect(path.read_bytes(), decrypt=True))
                start = date.fromisoformat(state["start"])
                latest = date.fromisoformat(state["latest"])
                if current < latest:
                    return {"state": "license_clock"}
            else:
                start = current
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(protect(canonical(dict(start=start.isoformat(), latest=today))))
            temporary.replace(path)
            remaining = 30 - (current - start).days
            return dict(
                state="trial" if remaining > 0 else "license_required",
                days=max(0, remaining),
                expires=(start + timedelta(days=29)).isoformat(),
            )
        except (OSError, ValueError, KeyError, TypeError):
            return {"state": "license_clock"}

    def activate(self, document, today):
        from academy_os.accounts import Accounts, system_access

        Accounts(self.repo.db).require_owner()
        if self.key is None:
            raise ValueError("license_unconfigured")
        payload = verify(document, self.key, self.academy_id(), today)
        with system_access(self.repo.db):
            self.repo.set_setting("license", document)
        self.repo.db.write_enabled = True
        self.repo.db.install_authorizer()
        return payload
