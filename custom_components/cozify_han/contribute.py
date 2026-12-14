"""Sharing make, model and type, with a small anonymous usage summary, with the shared library.

Design: docs/LIBRARY_SHARING.md. Nothing leaves the home unless CONTRIBUTE_URL is set (it is empty
until a receiver exists) and the user has switched sharing on (it is off by default).
What would be sent is exactly `payload()`; the preview on the Settings tab shows the same list.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import secrets
import statistics
import time
from datetime import timedelta

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .shared import shared_appliances

_LOGGER = logging.getLogger(__name__)

CONTRIBUTE_URL = ""          # set when Cozify has a receiving endpoint; empty: nothing is ever sent
ID_DAYS = 90                 # the random id changes this often
MIN_RUNS = 5
WINDOW_DAYS = 30
PARTS = (("night", 0, 6), ("morning", 6, 12), ("afternoon", 12, 18), ("evening", 18, 24))


def usage_summary(runs: list[tuple[float, float, float]]) -> dict | None:
    """Typical power (10 W), run length (5 min) and share of runs per part of the day (25 % steps).
    `runs` are (start, end, watts). Medians; nothing at all with fewer than MIN_RUNS runs."""
    if len(runs) < MIN_RUNS:
        return None
    watts = statistics.median(w for _s, _e, w in runs)
    minutes = statistics.median((e - s) / 60.0 for s, e, _w in runs)
    counts = dict.fromkeys((p for p, _a, _b in PARTS), 0)
    for s, _e, _w in runs:
        hour = dt_util.as_local(dt_util.utc_from_timestamp(s)).hour
        for name, a, b in PARTS:
            if a <= hour < b:
                counts[name] += 1
    parts = {name: int(round(100.0 * n / len(runs) / 25.0)) * 25 for name, n in counts.items()}
    return {"power_w": max(10, int(round(watts / 10.0)) * 10), "minutes": max(5, int(round(minutes / 5.0)) * 5),
            "parts": parts}


def appliances(options: dict, rows: list[tuple[str, float, float, float]] | None = None) -> list[dict]:
    """The list that would be sent. `rows` are (name, start, end, watts) of the named cycles of the last 30 days."""
    by_name: dict[str, list[tuple[float, float, float]]] = {}
    for name, s, e, w in rows or []:
        by_name.setdefault(name, []).append((s, e, w))
    out = []
    for a in shared_appliances(options, with_names=True)["appliances"]:
        item = {"brand": a["brand"], "model": a["model"], "type": a["type"]}
        summary = usage_summary(by_name.get(a.get("_name") or "", []))
        if summary:
            item.update(summary)
        out.append(item)
    return out


def payload(install: str, items: list[dict]) -> bytes:
    return json.dumps({"schema": 1, "install": install, "appliances": items}, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def preview(items: list[dict]) -> str:
    lines = []
    for a in items:
        line = f"{a['brand']} {a['model']} ({a['type']})"
        if "power_w" in a:
            line += f", about {a['power_w']} W, {a['minutes']} min"
        lines.append(line)
    return "\n".join(lines)


def install_id(data: dict) -> str:
    """A random id, new every ID_DAYS days, never published."""
    now = time.time()
    if not data.get("install") or now - float(data.get("install_ts") or 0) > ID_DAYS * 86400:
        data["install"], data["install_ts"] = secrets.token_hex(16), now
    return data["install"]


def rows_of(rt) -> list[tuple[str, float, float, float]]:
    """(name, start, end, watts) of the named cycles of the last 30 days, from the learning store."""
    since = time.time() - WINDOW_DAYS * 86400
    return [(r["label"], r["start"], r["end"], abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]))
            for r in rt.store.named_cycles(since)]


def may_send(lib) -> bool:
    """Only when a receiver exists and the user has switched sharing on (it is off until they do)."""
    return bool(CONTRIBUTE_URL and lib.share)


async def async_contribute(hass, lib, entry_options: dict, rt, _now=None) -> str:
    """Send the list when something changed, at most once a day. Returns what happened."""
    if not may_send(lib):
        return "dormant"
    rows = await hass.async_add_executor_job(rows_of, rt) if rt is not None else []
    items = appliances(entry_options, rows)
    if not items:
        return "nothing"
    body = payload(install_id(lib.data), items)
    digest = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    if digest == lib.data.get("sent_hash") and time.time() - float(lib.data.get("sent_ts") or 0) < 7 * 86400:
        return "unchanged"
    try:
        async with async_get_clientsession(hass).post(
                CONTRIBUTE_URL, data=body, headers={"Content-Type": "application/json"}, timeout=10) as resp:
            if resp.status >= 300:
                return "refused"
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Shared list not sent: %s", err)
        return "offline"
    lib.data["sent_hash"], lib.data["sent_ts"] = digest, time.time()
    lib._save_later()
    return "sent"


def start(hass, lib, entry) -> None:
    """Once a day at a random offset, so that the time of an upload says nothing about the home."""
    async def _tick(_now=None):
        rt = getattr(entry.runtime_data, "nilm", None)
        await async_contribute(hass, lib, dict(entry.options), rt)
    lib._unsub.append(async_track_time_interval(hass, _tick, timedelta(hours=24, minutes=random.randint(0, 180))))
