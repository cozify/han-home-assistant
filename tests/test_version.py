"""The manifest version must have release notes, so every release explains itself."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "tools" / "release_notes.py"
_spec = importlib.util.spec_from_file_location("release_notes", _PATH)
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)


def test_manifest_version_is_latest_changelog_entry():
    text = release_notes.CHANGELOG.read_text(encoding="utf-8")
    assert release_notes.latest_version(text) == release_notes.manifest_version()


def test_release_notes_have_summary_and_action():
    notes = release_notes.notes_for(release_notes.manifest_version())
    assert "**Do I need to do anything?**" in notes
    assert "<details>" in notes


def test_every_changelog_heading_is_plain_semver():
    text = release_notes.CHANGELOG.read_text(encoding="utf-8")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings
    for line in headings:
        assert release_notes.HEADING.match(line), line
