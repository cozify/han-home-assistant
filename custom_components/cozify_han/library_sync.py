"""The shared appliance library: pulled from the repository, checked, and kept next to the shipped catalogue.

Design: docs/LIBRARY_SHARING.md. The pull only reads. The file `community.json` is signed with an
ed25519 key whose public half is built in here; a file that does not verify is never used. The shipped
catalogue always comes first, and community entries are matched exactly and labelled "community".
"""
from __future__ import annotations

import json
import logging
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .library_core import (EARLY_BELOW, KINDS, LIBRARY_BRANCH, LIBRARY_REPO, MAX_BYTES, MAX_ENTRIES, PUBLIC_KEY_HEX,  # noqa: F401
                           SCHEMA, clean_text, clean_type, decode, validate, verify)

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1


class Library:
    """Preferences and the pulled copy. One per Home Assistant; everything is saved with the Store helper."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = Store(hass, STORE_VERSION, f"{DOMAIN}_library")
        self.repo, self.branch, self.public_key = LIBRARY_REPO, LIBRARY_BRANCH, PUBLIC_KEY_HEX
        self.base_url = "https://raw.githubusercontent.com"
        self.data: dict[str, Any] = {}
        self.models: list[dict] = []
        self._unsub: list = []
        self._listeners: list = []

    # --- preferences and state --------------------------------------------------
    async def async_load(self) -> None:
        self.data = await self._store.async_load() or {}
        self.data.setdefault("share", False)       # sharing is the user's own choice: off until switched on
        self.models = [m for m in (self.data.get("models") or []) if isinstance(m, dict)]
        self._apply()

    def _save_later(self) -> None:
        self._store.async_delay_save(lambda: self.data, 1)

    def add_listener(self, cb) -> None:
        self._listeners.append(cb)

    def _changed(self) -> None:
        for cb in list(self._listeners):
            cb()

    @property
    def use_library(self) -> bool:
        """One choice: whoever shares also gets what the others share, and the other way round."""
        return self.share

    @property
    def share(self) -> bool:
        return bool(self.data.get("share", False))

    def set_pref(self, key: str, value: bool) -> None:
        self.data[key] = bool(value)
        if key == "share":
            self._apply()
        self._save_later()
        self._changed()

    def status(self) -> dict:
        return {"entries": len(self.models) if self.use_library else 0, "updated": self.data.get("version"),
                "checked": self.data.get("checked"), "state": self.data.get("state", "waiting"),
                "early": sum(1 for m in self.models if m.get("confidence") != "normal")}

    def remove_local(self) -> None:
        self.models = []
        for key in ("models", "version", "etag", "checked"):
            self.data.pop(key, None)
        self._apply()
        self._save_later()
        self._changed()

    def _apply(self) -> None:
        from .nilm.signatures import set_community
        set_community(self.models if self.use_library else [])

    # --- the pull ----------------------------------------------------------------
    def url(self, name: str = "community.json") -> str:
        return (f"{self.base_url}/{self.repo}/{self.branch}/custom_components/{DOMAIN}/nilm/library/{name}")

    async def _get(self, name: str, etag: str | None = None) -> tuple[int, bytes, str | None]:
        session = async_get_clientsession(self.hass)
        headers = {"If-None-Match": etag} if etag else {}
        async with session.get(self.url(name), headers=headers, timeout=10) as resp:
            if resp.status != 200:
                return resp.status, b"", None
            body = bytearray()
            async for chunk in resp.content.iter_chunked(16384):
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    return 413, b"", None
            return 200, bytes(body), resp.headers.get("ETag")

    async def async_pull(self, _now=None) -> str:
        """Fetch, check and keep the library. Returns the new state; a failure leaves the old copy in place."""
        if not self.use_library:
            return "off"
        state = "offline"
        try:
            code, body, etag = await self._get("community.json", self.data.get("etag"))
            if code == 304:
                state = "current"
            elif code == 404:
                state = "not_published"
            elif code == 200:
                code2, sig, _ = await self._get("community.json.sig")
                signature = sig.decode("utf-8", "ignore") if code2 == 200 else None
                got = decode(body, signature, self.public_key)
                if got is None:
                    state = "rejected"
                else:
                    self.models = got[0]
                    self.data.update(models=self.models, etag=etag, version=json.loads(body).get("version"))
                    self._apply()
                    state = "updated"
        except Exception as err:  # noqa: BLE001  offline, DNS, timeouts: quiet, no repair issue
            _LOGGER.debug("Shared library not pulled: %s", err)
            state = "offline"
        self.data["state"] = state
        self.data["checked"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
        self._save_later()
        self._changed()
        return state

    def start(self, first_delay_s: float | None = None) -> None:
        """A random delay after start, then about once a day, so that homes do not all ask at the same time."""
        delay = random.uniform(120, 1800) if first_delay_s is None else first_delay_s
        self._unsub.append(async_call_later(self.hass, delay, self.async_pull))
        self._unsub.append(async_track_time_interval(
            self.hass, self.async_pull, timedelta(hours=24, minutes=random.randint(0, 90))))

    def stop(self) -> None:
        for off in self._unsub:
            off()
        self._unsub = []
        self._store.async_delay_save(lambda: self.data, 0)


async def async_setup_library(hass: HomeAssistant) -> Library:
    lib = hass.data.get(DOMAIN, {}).get("library")
    if lib is None:
        lib = Library(hass)
        await lib.async_load()
        hass.data.setdefault(DOMAIN, {})["library"] = lib
        lib.start()
    return lib


NOTICE = {
    "en": ("Help the appliance library grow",
           "Cozify HAN now recognises more appliances with a library that other users have helped to build. "
           "You can join with one tap, and you also get what others share: switch on Shared library on the Settings tab of the Cozify HAN "
           "dashboard. Only the make, model and type of your appliances and a small anonymous summary of how they are "
           "used are shared, never your own names, times, rooms or readings. You see exactly what would be shared first. "
           "It stays off until you switch it on."),
    "sv": ("Hjälp apparatbiblioteket att växa",
           "Cozify HAN känner nu igen fler apparater med ett bibliotek som andra användare har hjälpt till att bygga. "
           "Du kan vara med med ett tryck och får också det andra delar: slå på Delat bibliotek på fliken Inställningar i Cozify HAN-panelen. "
           "Bara fabrikat, modell och typ för dina apparater och en liten anonym sammanfattning av hur de används delas, "
           "aldrig dina egna namn, tider, rum eller värden. Du ser först exakt vad som skulle delas. "
           "Det är av tills du slår på det."),
    "fi": ("Auta laitekirjastoa kasvamaan",
           "Cozify HAN tunnistaa nyt useampia laitteita kirjastolla, jota muut käyttäjät ovat auttaneet rakentamaan. "
           "Voit liittyä yhdellä napautuksella ja saat myös sen, mitä muut jakavat: kytke päälle Jaettu kirjasto Cozify HAN -paneelin Asetukset-välilehdellä. "
           "Jaetaan vain laitteidesi merkki, malli ja tyyppi sekä pieni nimetön yhteenveto käytöstä, ei koskaan omia "
           "nimiäsi, aikoja, huoneita tai lukemia. Näet ensin tarkasti, mitä jaettaisiin. "
           "Se on pois päältä, kunnes kytket sen päälle."),
}


def first_run_notice(hass: HomeAssistant, lib: Library) -> None:
    """Said once, in the user's language. Nothing is sent before a day has passed (see contribute.GRACE_S).

    Not before a library can exist: without the signing key nothing can be pulled, and the invitation would
    promise a library that is not there."""
    if lib.data.get("notice_ts") or not lib.public_key:
        return
    import time

    from homeassistant.components import persistent_notification
    title, message = NOTICE.get((hass.config.language or "en")[:2], NOTICE["en"])
    persistent_notification.async_create(hass, message, title=title, notification_id=f"{DOMAIN}_library")
    lib.data["notice_ts"] = time.time()
    lib._save_later()
