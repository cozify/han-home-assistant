"""What may be shared between users about the appliances: make, model and type, nothing else.

"Harvia, Kivi PI70, electric sauna heater". Never the user's own name for an appliance, the free
text, rooms, times or readings: those are written for the user's own home. Only a brand and model
that the shipped catalogue knows are listed in the catalogue's own spelling; what the user typed in the
make, model and type fields is shared as typed (the name is never part of it). Free text is only counted.
"""
from __future__ import annotations

from typing import Any

from .nilm.signatures import find_model, load_models

TYPE_NAMES = {          # the catalogue's kind -> a plain English type
    "sauna": "electric sauna heater", "ev": "EV charger", "air_heat_pump": "air heat pump",
    "coffee_machine": "coffee machine", "dishwasher": "dishwasher", "dryer": "tumble dryer",
    "fridge": "refrigerator", "freezer": "freezer", "hob": "hob", "microwave": "microwave oven",
    "oven": "oven", "washer": "washing machine",
}


TYPE_ENGLISH = {
    "washing_machine": "washing machine", "tumble_dryer": "tumble dryer", "dishwasher": "dishwasher", "oven": "oven",
    "hob": "hob", "microwave_oven": "microwave oven", "refrigerator": "refrigerator", "freezer": "freezer",
    "coffee_machine": "coffee machine", "kettle": "kettle", "toaster": "toaster", "sauna_heater": "electric sauna heater",
    "ev_charger": "EV charger", "air_heat_pump": "air heat pump", "water_heater": "water heater",
    "floor_heating": "floor heating", "electric_heater": "electric heater", "tv": "TV", "computer": "computer",
    "vacuum_cleaner": "vacuum cleaner",
}


def shared_appliances(options: dict[str, Any], with_names: bool = False) -> dict:
    """{"appliances": [{"brand", "model", "type"}], "not_in_catalogue": n}: from the household answers and
    from the appliances described in the user's own words."""
    from .describe import DESCRIBED, _all, understand
    from .household import MODELS

    from .library_sync import clean_text
    found: dict[tuple, dict] = {}
    unknown = 0
    current = [None]            # the user's own name of the appliance being read (only used to find its usage)

    def add(entry: dict) -> None:
        found[(entry["brand"], entry["model"], "")] = {
            "brand": entry["brand"], "model": entry["model"], "type": TYPE_NAMES.get(entry.get("kind"), "appliance"),
            "_name": current[0]}

    for kind, typed in (options.get(MODELS) or {}).items():
        if not typed:
            continue
        entry = find_model(kind, typed)
        add(entry) if entry else None
        unknown += entry is None
    for item in options.get(DESCRIBED) or []:
        current[0] = item.get("name")
        brand = (item.get("brand") or "").strip()
        if brand or (item.get("type") or "").strip():
            # typed in the make, model and type fields: shared as typed (never the name)
            model = (item.get("model") or "").strip()
            if brand and model.lower().startswith(brand.lower()):
                model = model[len(brand):].strip()
            kind = (item.get("type") or "").strip()
            found[(brand, model, kind)] = {"brand": brand, "model": model,
                                           "type": TYPE_ENGLISH.get(kind, kind.replace("_", " ")) or "appliance",
                                           "_name": current[0]}
            continue
        entry = understand(item.get("name") or "", _all(item), item.get("ai"))["model"]
        if entry:
            add(entry)
        elif (item.get("model") or "").strip():
            unknown += 1
    rows = []
    for a in sorted(found.values(), key=lambda a: (a["brand"], a["model"], a["type"])):
        brand, model = clean_text(a["brand"]), clean_text(a["model"])
        typ = clean_text(a["type"], 30)
        if not (brand and model and typ):         # anything that does not look like a brand and model stays at home
            unknown += 1
            continue
        row = {"brand": brand, "model": model, "type": typ}
        if with_names:
            row["_name"] = a.get("_name")
        rows.append(row)
    return {"appliances": rows, "not_in_catalogue": unknown}


async def async_register_service(hass) -> None:
    """cozify_han.export_shared: the list above for one Cozify HAN, to copy or to send on."""
    import voluptuous as vol
    from homeassistant.core import SupportsResponse

    from .const import DOMAIN

    async def _export(call):
        entries = hass.config_entries.async_entries(DOMAIN)
        wanted = call.data.get("entry_id")
        entry = next((e for e in entries if wanted in (None, e.entry_id)), None)
        return shared_appliances(dict(entry.options)) if entry else {"appliances": [], "not_in_catalogue": 0}

    if not hass.services.has_service(DOMAIN, "export_shared"):
        hass.services.async_register(DOMAIN, "export_shared", _export,
                                     vol.Schema({vol.Optional("entry_id"): str}), supports_response=SupportsResponse.ONLY)
