"""What the home has: the kind of heating and the common big appliances.

A few answers from the user keep the learning from guessing things the home does not have
(a water heater in a home with district heating) and are sent along with the exported events.
Nothing is skipped until the user has answered.
"""
from __future__ import annotations

from .nilm.categories import guess_category

HEATING = "household_heating"
HAVE = "household_appliances"
HEATINGS = ["district", "electric", "heat_pump", "other"]
KINDS = ["ev", "sauna", "air_heat_pump", "water_heater", "floor_heating", "car_heater",
         "dishwasher", "washer", "dryer"]
# Which starter signature is which kind of appliance.
SEED_KIND = {
    "sauna_heater": "sauna", "water_heater_3ph": "water_heater", "water_heater_1ph": "water_heater",
    "ev_charger_3ph": "ev", "ev_charger_1ph": "ev", "heatpump_compressor": "air_heat_pump",
    "block_heater": "car_heater", "cabin_heater": "car_heater", "dishwasher_heat": "dishwasher",
    "washer_heat": "washer", "dryer": "dryer",
}


def answered(options) -> bool:
    return HAVE in options or HEATING in options


def absent_seeds(options) -> set[str]:
    """Starter signatures of appliances the user said the home does not have."""
    if HAVE not in options:
        return set()
    have = set(options.get(HAVE) or [])
    if options.get(HEATING) == "heat_pump":
        have.add("air_heat_pump")
    return {sid for sid, kind in SEED_KIND.items() if kind not in have}


def room_heating(options) -> bool:
    """Whether a room getting warmer can be an electric heater (not with district heating)."""
    return options.get(HEATING) != "district"


def kind_of(sig) -> str:
    """ev, sauna, water_heater ... for a starter signature; for a named one its category or its name."""
    if sig.source == "seed":
        return SEED_KIND.get(sig.id, sig.category)
    guess = guess_category(sig.name)
    return guess if guess in ("sauna", "ev") else sig.category


def summary(options) -> dict:
    return {"heating": options.get(HEATING), "appliances": sorted(options.get(HAVE) or []),
            "answered": answered(options)}
