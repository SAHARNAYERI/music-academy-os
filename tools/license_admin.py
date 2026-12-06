"""Publisher-only issuer. Private keys are encrypted and never part of client packages."""

import argparse
import base64
import getpass
import json
import uuid
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from academy_os.licensing import PLANS, canonical


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("keygen")
    generate.add_argument("--private", type=Path, required=True)
    generate.add_argument("--public", type=Path, required=True)
    issue = commands.add_parser("issue")
    issue.add_argument("--private", type=Path, required=True)
    issue.add_argument("--academy-id", required=True)
    issue.add_argument("--plan", choices=PLANS, required=True)
    issue.add_argument("--starts", required=True)
    issue.add_argument("--expires", required=True)
    issue.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    password = getpass.getpass("Publisher key password: ").encode()
    if not password:
        parser.error("An encryption password is required")
    if args.command == "keygen":
        if args.private.exists() or args.public.exists():
            parser.error("Refusing to overwrite existing keys")
        key = Ed25519PrivateKey.generate()
        args.private.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(password),
            )
        )
        args.public.write_bytes(key.public_key().public_bytes_raw())
    else:
        if args.output.exists():
            parser.error("Refusing to overwrite a license")
        start, end = date.fromisoformat(args.starts), date.fromisoformat(args.expires)
        if end < start:
            parser.error("Expiry must follow start")
        key = serialization.load_pem_private_key(args.private.read_bytes(), password)
        if not isinstance(key, Ed25519PrivateKey):
            parser.error("An Ed25519 key is required")
        payload = dict(
            academy_id=str(uuid.UUID(args.academy_id)),
            plan=args.plan,
            starts=start.isoformat(),
            expires=end.isoformat(),
            license_id=str(uuid.uuid4()),
        )
        document = dict(
            payload=payload, signature=base64.b64encode(key.sign(canonical(payload))).decode()
        )
        args.output.write_text(json.dumps(document, indent=2), encoding="utf-8")
    print("Publisher artifact created")


if __name__ == "__main__":
    main()
