"""Print the CHANGELOG.md section for a version, after checking manifest.json agrees.

Usage: python3 tools/release_notes.py 1.1.0

Exits with an error if the version is missing from CHANGELOG.md or differs from
the version in manifest.json. Used by the tests.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
MANIFEST = ROOT / "custom_components" / "cozify_han" / "manifest.json"

# "## 1.1.0 – 2026-12-04" or "## 1.1.0-rc1 – 2026-12-04" (en dash or hyphen)
HEADING = re.compile(r"^## (\d+\.\d+\.\d+(?:-rc\d+)?) [–-] (\d{4}-\d{2}-\d{2})\s*$")


def manifest_version() -> str:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


def sections(text: str) -> dict[str, str]:
    """Map version -> section body (without the heading)."""
    out: dict[str, str] = {}
    current: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        match = HEADING.match(line)
        if match or line.startswith("## "):
            if current:
                out[current] = "\n".join(lines).strip() + "\n"
            current = match.group(1) if match else None
            lines = []
        elif current:
            lines.append(line)
    if current:
        out[current] = "\n".join(lines).strip() + "\n"
    return out


def latest_version(text: str) -> str | None:
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            return match.group(1)
    return None


def notes_for(version: str) -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    found = sections(text)
    if version not in found:
        raise SystemExit(f"CHANGELOG.md has no section '## {version} – YYYY-MM-DD'")
    if manifest_version() != version:
        raise SystemExit(
            f"manifest.json says {manifest_version()}, but the release is {version}"
        )
    return found[version]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.stdout.write(notes_for(sys.argv[1]))
