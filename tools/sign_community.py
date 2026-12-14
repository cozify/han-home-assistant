#!/usr/bin/env python3
"""Sign the shared library file with the maintainer's ed25519 key.

    python tools/sign_community.py PRIVATE_KEY.pem            # signs the file in the integration
    python tools/sign_community.py PRIVATE_KEY.pem --new-key  # makes a key pair: prints the public key

The private key never goes into the repository. The public key (64 hex characters) is the constant
PUBLIC_KEY_HEX in custom_components/<domain>/library_core.py. The file is checked with the same rules
as the integration uses before it is signed.
"""
from __future__ import annotations

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
COMP = next((ROOT / "custom_components").iterdir())
sys.path.insert(0, str(COMP))
import library_core  # noqa: E402

LIB = COMP / "nilm" / "library"


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    key_path = Path(argv[0])
    if "--new-key" in argv:
        key = Ed25519PrivateKey.generate()
        key_path.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        print(key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw).hex())
        return 0
    key = ser.load_pem_private_key(key_path.read_bytes(), password=None)
    body = (LIB / "community.json").read_bytes()
    if library_core.validate(__import__("json").loads(body)) is None:
        print("community.json does not pass the checks of the integration; not signed")
        return 1
    sig = key.sign(body).hex()
    pub = key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw).hex()
    if library_core.PUBLIC_KEY_HEX and pub != library_core.PUBLIC_KEY_HEX:
        print(f"warning: this key ({pub[:8]}...) is not the key built into the integration")
    (LIB / "community.json.sig").write_text(sig + "\n", encoding="utf-8")
    print("signed", len(body), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
