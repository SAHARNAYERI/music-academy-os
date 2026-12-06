"""Publisher-authoritative, one-redemption gift ledger for offline licenses.

One live ledger is required. Customer requests do not activate a gift until the
publisher returns its signed, academy-bound license. Never ship the ledger.
"""

import base64
import calendar
import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import date, timedelta
from pathlib import Path

from academy_os.licensing import canonical

PERIODS = (1, 3, 6, 12)


def code_hash(code):
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


def expires_after(start, months):
    if months not in PERIODS:
        raise ValueError("gift_invalid")
    start = date.fromisoformat(start)
    index = start.year * 12 + start.month - 1 + months
    year, month = index // 12, index % 12 + 1
    anniversary = date(year, month, min(start.day, calendar.monthrange(year, month)[1]))
    return (anniversary - timedelta(days=1)).isoformat()


def request(code, academy_id, catalog):
    fingerprint = code_hash(code)
    months = catalog.get(fingerprint)
    if months not in PERIODS:
        raise ValueError("gift_invalid")
    return dict(
        format="academy-gift-request",
        version=1,
        code=code.strip().upper(),
        academy_id=str(uuid.UUID(academy_id)),
        months=months,
        discount_percent=100,
        amount_minor=0,
    )


class Gifts:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS gifts(code_hash TEXT PRIMARY KEY, "
            "months INTEGER NOT NULL CHECK(months IN (1,3,6,12)), "
            "academy_id TEXT, document TEXT)"
        )
        self.db.commit()
        sql = self.db.execute("SELECT sql FROM sqlite_master WHERE name='gifts'").fetchone()[0]
        if "IN (3,6)" in sql:
            # Preserve the publisher's authoritative redemption history across upgrade.
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                self.db.execute("ALTER TABLE gifts RENAME TO gifts_legacy")
                self.db.execute(
                    "CREATE TABLE gifts(code_hash TEXT PRIMARY KEY, "
                    "months INTEGER NOT NULL CHECK(months IN (1,3,6,12)), "
                    "academy_id TEXT, document TEXT)"
                )
                self.db.execute("INSERT INTO gifts SELECT * FROM gifts_legacy")
                self.db.execute("DROP TABLE gifts_legacy")

    def close(self):
        self.db.close()

    def create(self, months):
        if months not in PERIODS:
            raise ValueError("gift_invalid")
        value = secrets.token_hex(16).upper()
        code = f"HARMONY-{months}M-" + "-".join(value[i : i + 8] for i in range(0, 32, 8))
        with self.db:
            self.db.execute(
                "INSERT INTO gifts(code_hash,months) VALUES(?,?)", (code_hash(code), months)
            )
        return code

    def catalog(self):
        return dict(self.db.execute("SELECT code_hash,months FROM gifts").fetchall())

    def redeem(self, document, key, today):
        if document.get("format") != "academy-gift-request" or document.get("version") != 1:
            raise ValueError("gift_invalid")
        academy = str(uuid.UUID(document["academy_id"]))
        fingerprint = code_hash(document["code"])
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT months,academy_id,document FROM gifts WHERE code_hash=?", (fingerprint,)
            ).fetchone()
            if not row or document.get("months") != row[0]:
                raise ValueError("gift_invalid")
            if row[1]:
                if row[1] != academy:
                    raise ValueError("gift_used")
                return json.loads(row[2])  # Re-export original license; never add more time.
            payload = dict(
                academy_id=academy,
                plan="Signature",
                starts=today,
                expires=expires_after(today, row[0]),
                license_id=str(uuid.uuid4()),
                months=row[0],
                discount_percent=100,
                amount_minor=0,
                gift_id=fingerprint,
            )
            signed = dict(
                payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode()
            )
            self.db.execute(
                "UPDATE gifts SET academy_id=?,document=? WHERE code_hash=?",
                (academy, json.dumps(signed), fingerprint),
            )
        return signed
