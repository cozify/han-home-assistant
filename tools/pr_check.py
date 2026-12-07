"""Sanity checks for a pull request: things that must never reach this public repository.

Usage: python3 tools/pr_check.py [--base REF] [--base-ref BRANCH]

Without --base it checks the files in the tree. With --base (the pull request's base commit) it also
checks the commits since then and that the manifest version did not go backwards. With --base-ref (the
branch the pull request targets) it checks that the pull request goes to main.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPONENT = "custom_components/cozify_han"
MAX_BYTES = 1024 * 1024

# Release notes are written in the GitHub release, not in a file (see AGENTS.md, Making a release).
NO_NOTES_FILES = re.compile(r"(^|/)(CHANGELOG|CHANGES|HISTORY|NEWS|RELEASE_NOTES)(\.(md|markdown|rst|txt|adoc))?$", re.IGNORECASE)
# Build output, local state and secrets.
FORBIDDEN = [
    "*.pyc", "*/__pycache__/*", ".pytest_cache/*", ".coverage", ".coverage.*", "htmlcov/*",
    "tests/testing_config/.storage/*", ".venv/*", "venv/*", "*.egg-info/*", ".DS_Store", "*/.DS_Store",
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "id_rsa*", "id_ed25519*", "secrets.yaml",
]
# Commit messages name the change, not the tools used to write it (AGENTS.md, Rules).
TOOL_TRAILERS = re.compile(
    r"^(Co-Authored-By:.*(claude|anthropic|copilot|codex|openai|gemini|cursor)|Claude-Session:|.*Generated with \[?Claude)",
    re.IGNORECASE | re.MULTILINE,
)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def tracked_files() -> list[str]:
    return [f for f in git("ls-files", "-z").split("\0") if f]


def check_tree() -> list[str]:
    problems = []
    for name in tracked_files():
        if NO_NOTES_FILES.search(name):
            problems.append(f"{name}: release notes belong in the GitHub release, not in a file")
        if any(fnmatch.fnmatch(name, pattern) for pattern in FORBIDDEN):
            problems.append(f"{name}: build output, local state or a secret; never committed")
        path = ROOT / name
        if path.is_file() and path.stat().st_size > MAX_BYTES:
            problems.append(f"{name}: {path.stat().st_size} bytes, over {MAX_BYTES}")
    return problems + check_translations()


def _keys(data: object, prefix: str = "") -> set[str]:
    if not isinstance(data, dict):
        return {prefix}
    return set().union(*(_keys(value, f"{prefix}.{key}" if prefix else key) for key, value in data.items())) or {prefix}


def check_translations() -> list[str]:
    """Every translation has exactly the keys of strings.json."""
    base = ROOT / COMPONENT / "strings.json"
    if not base.exists():
        return []
    wanted = _keys(json.loads(base.read_text(encoding="utf-8")))
    problems = []
    for path in sorted((ROOT / COMPONENT / "translations").glob("*.json")):
        have = _keys(json.loads(path.read_text(encoding="utf-8")))
        for key in sorted(wanted - have):
            problems.append(f"{path.relative_to(ROOT)}: missing {key}")
        for key in sorted(have - wanted):
            problems.append(f"{path.relative_to(ROOT)}: {key} is not in strings.json")
    return problems


def manifest_version(text: str) -> str:
    return json.loads(text)["version"]


def check_since(base: str) -> list[str]:
    problems = []
    for sha in git("rev-list", "--no-merges", f"{base}..HEAD").split():
        message = git("log", "-1", "--format=%B", sha)
        if TOOL_TRAILERS.search(message):
            problems.append(f"commit {sha[:7]}: its message names a tool or an assistant")
    from awesomeversion import AwesomeVersion

    head = AwesomeVersion(manifest_version((ROOT / COMPONENT / "manifest.json").read_text(encoding="utf-8")))
    if not head.valid:
        problems.append(f"manifest.json: version {head} is not a valid version")
    try:
        before = AwesomeVersion(manifest_version(git("show", f"{base}:{COMPONENT}/manifest.json")))
    except subprocess.CalledProcessError:
        before = None
    if before is not None and head.valid and head < before:
        problems.append(f"manifest.json: version {head} is older than {before} on the base branch")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", help="the pull request's base commit")
    parser.add_argument("--base-ref", help="the branch the pull request targets")
    args = parser.parse_args()
    problems = check_tree() + (check_since(args.base) if args.base else [])
    if args.base_ref and args.base_ref != "main":
        problems.append(f"the pull request targets {args.base_ref}: pull requests go to main (no stacked or release branches)")
    for problem in problems:
        print(f"::error::{problem}")
    print("pull request checks: " + (f"{len(problems)} problem(s)" if problems else "ok"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
