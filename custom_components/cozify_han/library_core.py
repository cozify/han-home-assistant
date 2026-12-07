"""The pure part of the shared library: checks and signatures. No Home Assistant imports, so that the tools
in tools/ (build_community.py, sign_community.py) use exactly the same rules as the integration."""
from __future__ import annotations

import base64
import json
import re
from typing import Any

try:                                    # inside the integration
    from .appliance_types import KIND_TYPE, TYPE_KEYS
except ImportError:                     # run from tools/
    from appliance_types import KIND_TYPE, TYPE_KEYS

# Where the library comes from: the repository of this build (production builds are renamed to Cozify's).
LIBRARY_REPO = "cozify/han-home-assistant"
LIBRARY_BRANCH = "main"
# The public half of the signing key (64 hex characters). Dev key; production gets Cozify's own.
PUBLIC_KEY_HEX = ""
SCHEMA = 1
MAX_BYTES = 1_000_000
MAX_ENTRIES = 20_000
EARLY_BELOW = 10             # homes: below this an entry is only a hint

_TEXT = re.compile(r"^[A-Za-z0-9ÅÄÖåäöÉéÜü][A-Za-z0-9ÅÄÖåäöÉéÜü \-_./+]*$")
KINDS = set(KIND_TYPE) | {""}


def clean_text(value: Any, limit: int = 40) -> str | None:
    """A brand, model or custom type that is safe to keep and to send: short, plain, never a name or a link."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > limit or "://" in text or "@" in text or not _TEXT.match(text):
        return None
    if text.replace(" ", "").isdigit():
        return None
    return text


def clean_type(value: Any) -> str | None:
    """One of the fixed types, or a short custom type."""
    if isinstance(value, str) and value in TYPE_KEYS:
        return value
    return clean_text(value, 30)


def validate(data: Any) -> tuple[list[dict], list[tuple[str, str]]] | None:
    """The entries and the blocked list of a library file, or None when the file is not acceptable."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return None
    models, blocked = data.get("models"), data.get("blocked", [])
    if not isinstance(models, list) or not isinstance(blocked, list) or len(models) > MAX_ENTRIES:
        return None
    out: list[dict] = []
    for item in models:
        if not isinstance(item, dict):
            return None
        brand, model, kind = clean_text(item.get("brand")), clean_text(item.get("model")), item.get("kind", "")
        typ = clean_type(item.get("type"))
        if not (brand and model and typ) or kind not in KINDS:
            return None
        entry = {"brand": brand, "model": model, "type": typ, "kind": kind, "community": True,
                 "confidence": "normal" if item.get("confidence") == "normal" else "early"}
        prof = item.get("profile")
        if prof is not None:
            watts = prof.get("power_w") if isinstance(prof, dict) else None
            if not isinstance(watts, (int, float)) or isinstance(watts, bool) or not 1 <= watts <= 30000:
                return None
            entry["profile"] = {"power_w": float(watts)}
        out.append(entry)
    drop: list[tuple[str, str]] = []
    for item in blocked:
        if not isinstance(item, dict) or not isinstance(item.get("brand"), str) or not isinstance(item.get("model"), str):
            return None
        drop.append((_key(item["brand"]), _key(item["model"])))
    return [e for e in out if (_key(e["brand"]), _key(e["model"])) not in drop], drop


def _key(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def verify(public_key_hex: str, body: bytes, signature: str) -> bool:
    """Is the signature (hex or base64 text) an ed25519 signature of exactly these bytes by this key?"""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        text = signature.strip()
        try:
            raw = bytes.fromhex(text)
        except ValueError:
            raw = base64.b64decode(text, validate=True)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex)).verify(raw, body)
        return True
    except Exception:  # noqa: BLE001  anything wrong means "not verified"
        return False


def decode(body: bytes, signature: str | None, public_key_hex: str) -> tuple[list[dict], list] | None:
    """Entries of a downloaded library, or None. An empty, unsigned file means "no library yet"."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    checked = validate(data)
    if checked is None:
        return None
    if not checked[0] and not data.get("blocked") and not (signature or "").strip():
        return checked
    if not public_key_hex or not signature or not verify(public_key_hex, body, signature):
        return None
    return checked


