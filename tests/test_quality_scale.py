"""quality_scale.yaml lists every rule of Home Assistant's quality scale, and every Bronze rule is met.

hassfest checks this file only for integrations in Home Assistant itself, so this test does it here.
"""
from pathlib import Path

import yaml

DOMAIN = "cozify_han"
FILE = Path(__file__).resolve().parent.parent / "custom_components" / DOMAIN / "quality_scale.yaml"

BRONZE = {
    "action-setup", "appropriate-polling", "brands", "common-modules", "config-flow",
    "config-flow-test-coverage", "dependency-transparency", "docs-actions", "docs-conditions",
    "docs-high-level-description", "docs-installation-instructions", "docs-removal-instructions",
    "docs-triggers", "entity-event-setup", "entity-unique-id", "has-entity-name", "runtime-data",
    "test-before-configure", "test-before-setup", "unique-config-entry",
}
SILVER = {
    "action-exceptions", "config-entry-unloading", "docs-configuration-parameters",
    "docs-installation-parameters", "entity-unavailable", "integration-owner", "log-when-unavailable",
    "parallel-updates", "reauthentication-flow", "test-coverage",
}
GOLD = {
    "devices", "diagnostics", "discovery", "discovery-update-info", "docs-data-update", "docs-examples",
    "docs-known-limitations", "docs-supported-devices", "docs-supported-functions", "docs-troubleshooting",
    "docs-use-cases", "dynamic-devices", "entity-category", "entity-device-class",
    "entity-disabled-by-default", "entity-translations", "exception-translations", "icon-translations",
    "reconfiguration-flow", "repair-issues", "stale-devices",
}
PLATINUM = {"async-dependency", "inject-websession", "strict-typing"}


def _status(value):
    return value if isinstance(value, str) else value["status"]


def test_every_rule_is_listed_with_a_known_status():
    rules = yaml.safe_load(FILE.read_text(encoding="utf-8"))["rules"]
    assert set(rules) == BRONZE | SILVER | GOLD | PLATINUM
    for name, value in rules.items():
        assert _status(value) in ("done", "todo", "exempt"), name
        if _status(value) == "exempt":
            assert value.get("comment"), f"{name}: an exemption needs a comment"


def test_bronze_is_met():
    rules = yaml.safe_load(FILE.read_text(encoding="utf-8"))["rules"]
    assert [r for r in BRONZE if _status(rules[r]) == "todo"] == []
