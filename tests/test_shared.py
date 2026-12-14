"""What is shared about appliances is brand, model and type: never the user's own words."""
import json

from custom_components.cozify_han.shared import shared_appliances

OPTIONS = {
    "household_models": {"sauna": "My sauna, Harvia Kivi PI70", "oven": "my oven", "ev": ""},
    "described": [
        {"name": "Kitchen Jura", "model": "", "text": "Jura E8. Mostly used in the morning, in the kitchen of Anna."},
        {"name": "The dryer", "model": "Miele TWE720 WP", "text": "runs for an hour"},
        {"name": "Secret appliance", "model": "Unknown X1", "text": "only mine"},
    ],
}


def test_only_brand_model_and_type_are_shared():
    got = shared_appliances(OPTIONS)
    assert got["appliances"] == [
        {"brand": "Harvia", "model": "Kivi PI70", "type": "electric sauna heater"},
        {"brand": "Jura", "model": "E8", "type": "coffee machine"},
        {"brand": "Miele", "model": "TWE720 WP", "type": "tumble dryer"},
    ]
    text = json.dumps(got, ensure_ascii=False)
    for private in ("Anna", "My sauna", "Kitchen Jura", "morning", "kitchen of", "Secret", "Unknown", "only mine", "my oven"):
        assert private not in text, private
    assert got["not_in_catalogue"] == 2          # "my oven" and "Unknown X1" are only counted


def test_nothing_known_gives_an_empty_list():
    assert shared_appliances({}) == {"appliances": [], "not_in_catalogue": 0}
