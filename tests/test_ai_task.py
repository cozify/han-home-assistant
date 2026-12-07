"""The optional AI Task help: checked answers, fills gaps only, never breaks anything."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.cozify_han import ai, describe


def test_clean_keeps_only_valid_values():
    assert ai.clean({"kind": "dryer", "when": "night", "minutes_min": 60, "minutes_max": 120}) == {
        "kind": "dryer", "when": "night", "minutes": [60.0, 120.0]}
    assert ai.clean({"kind": "spaceship", "when": "noon", "minutes_min": 0, "minutes_max": 99999}) == {}
    assert ai.clean({"minutes_min": 45}) == {"minutes": [45.0, 45.0]}
    assert ai.clean({"minutes_min": 90, "minutes_max": 30}) == {}
    assert ai.clean("nonsense") == {} and ai.clean(None) == {}


def test_the_words_win_and_the_ai_fills_the_gaps():
    # the word list understands "torktumlare"; the AI says oven. The words win.
    got = describe.understand("Torktumlaren", "", {"kind": "oven"})
    assert got["base"] == "dryer"
    # nothing in the words, so the AI gives the kind, the time of day and the length
    got = describe.understand("Xyzzy", "qwerty", {"kind": "kettle", "when": "day", "minutes": [2.0, 5.0]})
    assert got["base"] == "kettle" and got["hours"] and got["seconds"] == (120.0, 300.0)
    # without any AI answer the result is as before
    assert describe.understand("Xyzzy", "qwerty")["base"] is None


def test_the_ai_answer_makes_a_signature_and_shows_in_the_export():
    item = {"name": "Xyzzy", "model": "", "text": "qwerty", "ai": {"kind": "kettle"}}
    assert describe.summary([item])[0]["understood_as"] == "kettle"
    assert describe.summary([item])[0]["by_ai"] is True
    assert describe.summary([{"name": "Xyzzy", "text": "qwerty"}])[0]["by_ai"] is False


@pytest.mark.asyncio
async def test_off_means_no_call():
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    assert await ai.async_understand(hass, None, "Torktumlare", "", "går en timme") == {}
    assert await ai.async_understand(hass, "", "Torktumlare", "", "går en timme") == {}
    hass.services.async_call.assert_not_called()


@pytest.mark.asyncio
async def test_only_the_users_words_are_sent_and_the_answer_is_checked():
    hass = MagicMock()
    hass.services.async_call = AsyncMock(return_value={"data": {"kind": "dryer", "when": "night", "extra": "x"}})
    got = await ai.async_understand(hass, "ai_task.claude_ai_task", "Torktumlaren", "Bosch", "går på natten")
    assert got == {"kind": "dryer", "when": "night"}
    args = hass.services.async_call.call_args
    assert args.args[:2] == ("ai_task", "generate_data")
    data = args.args[2]
    assert data["entity_id"] == "ai_task.claude_ai_task"
    assert "Torktumlaren" in data["instructions"] and "Bosch" in data["instructions"]
    assert set(data) == {"entity_id", "task_name", "instructions", "structure"}
    assert args.kwargs == {"blocking": True, "return_response": True}


@pytest.mark.asyncio
async def test_a_failing_service_changes_nothing():
    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=RuntimeError("down"))
    assert await ai.async_understand(hass, "ai_task.x", "A", "", "text") == {}
    hass.services.async_call = AsyncMock(return_value=None)
    assert await ai.async_understand(hass, "ai_task.x", "A", "", "text") == {}
