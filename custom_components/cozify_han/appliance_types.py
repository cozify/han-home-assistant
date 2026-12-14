"""The fixed list of common household appliance types and how they map to the catalogue kinds. Pure data, no
Home Assistant imports, so that the tools in tools/ read the same list."""
from __future__ import annotations

# What kind of appliance it is: the most common household appliances (type -> the group that decides the icon).
TYPES = {
    "washing_machine": "laundry", "tumble_dryer": "laundry", "dishwasher": "kitchen", "oven": "kitchen",
    "hob": "kitchen", "microwave_oven": "kitchen", "refrigerator": "cooling", "freezer": "cooling",
    "coffee_machine": "kitchen", "kettle": "kitchen", "toaster": "kitchen", "sauna_heater": "sauna",
    "ev_charger": "ev", "air_heat_pump": "heating", "water_heater": "water", "floor_heating": "heating",
    "electric_heater": "heating", "tv": "other", "computer": "other", "vacuum_cleaner": "other", "other": "other",
}
TYPE_KEYS = list(TYPES)
KIND_TYPE = {       # the catalogue's kind -> type
    "sauna": "sauna_heater", "ev": "ev_charger", "air_heat_pump": "air_heat_pump", "coffee_machine": "coffee_machine",
    "dishwasher": "dishwasher", "dryer": "tumble_dryer", "fridge": "refrigerator", "freezer": "freezer",
    "hob": "hob", "microwave": "microwave_oven", "oven": "oven", "washer": "washing_machine",
}
TYPE_KIND = {t: k for k, t in KIND_TYPE.items()}
