"""Run the price guide through Home Assistant's own REST flow API (what the app uses)."""
from homeassistant.setup import async_setup_component

from tests.test_price_entities import _setup


async def test_guide_over_rest(hass, mock_han, hass_client):
    mock_han()
    entry = await _setup(hass, {"prefer_sse": False})
    assert await async_setup_component(hass, "config", {})
    client = await hass_client()
    r = await (await client.post("/api/config/config_entries/options/flow", json={"handler": entry.entry_id})).json()
    r = await (await client.post(f"/api/config/config_entries/options/flow/{r['flow_id']}", json={"next_step_id": "pricing"})).json()
    r = await (await client.post(f"/api/config/config_entries/options/flow/{r['flow_id']}", json={
        "price_margin": "0,45", "fee_energy_month": "3,9", "electricity_tax": "2,79", "fee_transfer_month": "11"})).json()
    r = await (await client.post(f"/api/config/config_entries/options/flow/{r['flow_id']}", json={"next_step_id": "tariff_day_night"})).json()
    r = await (await client.post(f"/api/config/config_entries/options/flow/{r['flow_id']}", json={
        "transfer_price": "5,1", "transfer_price_other": "2,9", "transfer_day_start": 7, "transfer_day_end": 22})).json()
    r = await (await client.post(f"/api/config/config_entries/options/flow/{r['flow_id']}", json={
        "cheap_hours": 6, "price_low": "10", "price_high": "20"})).json()
    assert r["type"] == "create_entry"
