"""Portable signed activation envelopes; the customer app never contains an issuer key."""

import base64
import json

PREFIX = "ACADEMY1."


def encode(document):
    raw = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode(value):
    try:
        value = value.strip()
        if len(value) > 12000 or not value.startswith(PREFIX):
            raise ValueError("license_invalid")
        encoded = value[len(PREFIX) :]
        raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        document = json.loads(raw.decode("utf-8"))
        if not isinstance(document, dict):
            raise ValueError("license_invalid")
        return document
    except (ValueError, UnicodeError) as exc:
        raise ValueError("license_invalid") from exc
