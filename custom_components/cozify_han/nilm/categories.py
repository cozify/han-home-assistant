"""The category of a named appliance decides its icon. Guessed from the name when not chosen."""
from __future__ import annotations

# Parts of words in Swedish, Finnish and English (compound words: "luftvärmepump", "astianpesukone").
_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("sauna", ("bastu", "sauna", "kiuas")),
    ("ev", ("elbil", "laddbox", "laddare", "laddning", "wallbox", "charger", "sähköauto", "lataus",
            "latausasema", "polestar", "tesla", "cupra")),
    ("laundry", ("tvätt", "tork", "pesukone", "kuivaus", "washing", "washer", "dryer", "laundry")),
    ("kitchen", ("disk", "ugn", "spis", "häll", "mikro", "vattenkokare", "kaffe", "astianpesu", "uuni", "liesi",
                 "mikro", "vedenkeitin", "kahvi", "dishwasher", "oven", "stove", "hob", "microwave", "kettle",
                 "coffee", "induk")),
    ("cooling", ("kyl", "frys", "jääkaappi", "pakastin", "fridge", "freezer")),
    ("water", ("varmvatten", "beredare", "lämminvesi", "varaaja", "boiler", "water heater")),
    ("heating", ("värme", "element", "golvvärme", "pump", "lämmitys", "patteri", "lattialämmitys", "heater",
                 "heating", "heat pump", "radiator", "maalämpö")),
]


def guess_category(name: str) -> str:
    text = name.lower()
    for category, words in _WORDS:
        if any(w in text for w in words):
            return category
    return "other"
