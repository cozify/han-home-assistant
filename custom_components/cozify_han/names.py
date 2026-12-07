"""Entity names in the language of Home Assistant: English by default, Swedish and Finnish from a data file."""
from __future__ import annotations

import functools
import json
from pathlib import Path

PREFIX = "Cozify HAN "


@functools.lru_cache(maxsize=1)
def load() -> dict:
    try:
        return json.loads((Path(__file__).parent / "entity_names.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def local(english: str | None, language: str | None) -> str | None:
    """The name in the given language ("sv", "fi", "sv-FI"); the English one when there is no translation."""
    if not english:
        return english
    lang = (language or "en").lower()[:2]
    if lang not in ("sv", "fi"):
        return english
    prefix = PREFIX if english.startswith(PREFIX) else ""
    got = load().get(lang, {}).get(english[len(prefix):])
    return f"{prefix}{got}" if got else english
