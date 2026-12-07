"""Which rooms belong to which Cozify HAN.

One Home Assistant can hold several buildings (home, a summer cottage), each with its own
HAN. Every HAN has a name (the title of its entry) and the areas it measures. An area belongs
to one HAN only; devices in the other HANs' areas are not followed.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

AREAS = "appliance_areas"
EXCLUDE = "appliance_exclude_areas"
FOLLOWED = {"switch", "climate", "water_heater", "fan"}


def all_areas(hass: HomeAssistant) -> dict[str, str]:
    return {a.id: a.name for a in ar.async_get(hass).async_list_areas()}


def _others(hass: HomeAssistant, entry) -> list:
    return [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]


def claimed_by_others(hass: HomeAssistant, entry) -> set[str]:
    out: set[str] = set()
    for other in _others(hass, entry):
        out |= set(other.options.get(AREAS) or [])
    return out


def excluded_areas(hass: HomeAssistant, entry) -> set[str]:
    """Areas whose devices this HAN does not follow."""
    out = set(entry.options.get(EXCLUDE) or []) | claimed_by_others(hass, entry)
    mine = entry.options.get(AREAS)
    if mine:
        out |= set(all_areas(hass)) - set(mine)
    return out


def suggest_areas(hass: HomeAssistant, entry, name: str | None = None) -> list[str]:
    """The rooms to tick by default: the saved ones, else those named after the house, else all free ones."""
    saved = entry.options.get(AREAS)
    if saved:
        return [a for a in saved if a in all_areas(hass)]
    free = {i: n for i, n in all_areas(hass).items()
            if i not in claimed_by_others(hass, entry) and i not in set(entry.options.get(EXCLUDE) or [])}
    prefix = (name or entry.title or "").strip().lower()
    named = [i for i, n in free.items() if prefix and n.lower().startswith(prefix)]
    if named:
        return named
    # rooms named after another house ("Stugan, köket") are left for that house
    other_names = [o.title.strip().lower() for o in _others(hass, entry) if o.title]
    return [i for i, n in free.items() if not any(p and n.lower().startswith(p) for p in other_names)]


def unassigned_areas(hass: HomeAssistant) -> list[str]:
    """With several HANs: areas with devices worth following that no HAN has taken."""
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.options.get("appliance_learning")]
    if len(entries) < 2 or not all(e.options.get(AREAS) for e in entries):
        return []
    taken: set[str] = set()
    for e in entries:
        taken |= set(e.options.get(AREAS) or []) | set(e.options.get(EXCLUDE) or [])
    ents, devs = er.async_get(hass), dr.async_get(hass)
    busy: set[str] = set()
    for e in ents.entities.values():
        if e.disabled_by or e.platform == DOMAIN:
            continue
        if e.domain in FOLLOWED or (e.domain == "sensor" and (e.device_class or e.original_device_class) == "power"):
            dev = devs.async_get(e.device_id) if e.device_id else None
            area = e.area_id or (dev.area_id if dev else None)
            if area:
                busy.add(area)
    names = all_areas(hass)
    return sorted(names[a] for a in busy - taken if a in names)


def update_issue(hass: HomeAssistant) -> None:
    rooms = unassigned_areas(hass)
    if rooms:
        ir.async_create_issue(hass, DOMAIN, "unassigned_areas", is_fixable=False, severity=ir.IssueSeverity.WARNING,
                              translation_key="unassigned_areas",
                              translation_placeholders={"rooms": ", ".join(rooms[:12])})
    else:
        ir.async_delete_issue(hass, DOMAIN, "unassigned_areas")
    # A HAN with appliance learning on whose setup guide has not been run: say so once. Without
    # learning the guide is only offered on the dashboard, so an upgrade asks nothing of anyone.
    from .household import answered
    for entry in hass.config_entries.async_entries(DOMAIN):
        key = f"household_{entry.entry_id}"
        if entry.options.get("appliance_learning") and not (
                entry.options.get("setup_done") or entry.options.get("test_device") or answered(entry.options)):
            ir.async_create_issue(hass, DOMAIN, key, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                                  translation_key="household_unanswered",
                                  translation_placeholders={"house": entry.title})
        else:
            ir.async_delete_issue(hass, DOMAIN, key)
