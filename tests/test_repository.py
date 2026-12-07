"""The repository's own hygiene: the same checks the pull request workflow runs on the tree."""

import importlib.util
import json
from pathlib import Path

from awesomeversion import AwesomeVersion

_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("pr_check", _ROOT / "tools" / "pr_check.py")
pr_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr_check)


def test_tree_is_clean():
    assert pr_check.check_tree() == []


def test_manifest_version_is_valid():
    """The Marketplace offers an update only to a newer version, compared with AwesomeVersion
    (an rc comes before its final release: 1.1.0 < 1.1.1-rc1 < 1.1.1)."""
    version = AwesomeVersion(json.loads((_ROOT / pr_check.COMPONENT / "manifest.json").read_text())["version"])
    assert version.valid
    assert AwesomeVersion("1.1.0") < AwesomeVersion("1.1.1-rc1") < AwesomeVersion("1.1.1")


def test_the_checks_catch_what_they_should():
    assert pr_check.NO_NOTES_FILES.search("CHANGELOG.md") and pr_check.NO_NOTES_FILES.search("docs/History.rst")
    assert not pr_check.NO_NOTES_FILES.search("custom_components/cozify_hub/changes.py")
    assert pr_check.TOOL_TRAILERS.search("Fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n")
    assert pr_check.TOOL_TRAILERS.search("Fix\n\nClaude-Session: https://example.com\n")
    assert not pr_check.TOOL_TRAILERS.search("Fix\n\nCo-Authored-By: A Person <a@example.com>\n")


def test_the_marketplace_installs_the_release_zip():
    """hacs.json names the ZIP, and the Release workflow builds exactly that file from the integration folder."""
    hacs = json.loads((_ROOT / "hacs.json").read_text())
    domain = pr_check.COMPONENT.rsplit("/", 1)[1]
    assert hacs["zip_release"] is True and hacs["filename"] == f"{domain}.zip"
    workflow = (_ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert f'"$RUNNER_TEMP/{domain}.zip"' in workflow and f"cd custom_components/{domain}" in workflow
