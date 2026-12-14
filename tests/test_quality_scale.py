"""quality_scale.yaml lists every rule of Home Assistant's quality scale, and every Bronze and Silver rule is met.

hassfest checks this file only for integrations in Home Assistant itself, so this test does it here.
"""
import importlib
import json
import re
from pathlib import Path

import yaml

DOMAIN = "cozify_han"
ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "custom_components" / DOMAIN / "quality_scale.yaml"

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


def test_silver_is_met():
    rules = yaml.safe_load(FILE.read_text(encoding="utf-8"))["rules"]
    assert [r for r in SILVER if _status(rules[r]) == "todo"] == []


def test_every_platform_sets_parallel_updates():
    """parallel-updates: 0 where entities only read the coordinator, 1 where they act."""
    from custom_components.cozify_han import LATER_PLATFORMS

    expected = {"sensor": 0, "binary_sensor": 0, "select": 1, "button": 1, "text": 1, "number": 1, "switch": 1}
    assert set(expected) == {"sensor", *LATER_PLATFORMS}
    for platform, value in expected.items():
        module = importlib.import_module(f"custom_components.{DOMAIN}.{platform}")
        assert getattr(module, "PARALLEL_UPDATES", None) == value, platform


def test_the_readme_describes_every_option_and_setup_field():
    """docs-configuration-parameters and docs-installation-parameters: every label of the options flow
    and of setup, as the user sees it in English, is in the README."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    en = json.loads((ROOT / "custom_components" / DOMAIN / "translations" / "en.json").read_text(encoding="utf-8"))
    # model_*: one "Brand and model" field per appliance ticked, described together in the README
    labels = {label for flow in ("options", "config") for step in en[flow]["step"].values()
              for key, label in (step.get("data") or {}).items() if not key.startswith("model_")}
    labels |= set(en["options"]["step"]["tariff"]["menu_options"].values())
    # a label like "Day price (c/kWh)" is listed with its siblings as "Day price" / ... "(c/kWh)"
    missing = [label for label in sorted(labels)
               if label not in readme and re.sub(r" \(.*\)$", "", label) not in readme]
    assert missing == []
