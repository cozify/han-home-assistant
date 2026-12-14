"""Live data from the HAN over Server-Sent Events (GET /sse), with polling as fallback.

Experimental and opt-in. Newer HAN firmware pushes HAN_METER_MESSAGE (and state and
configuration changes) over SSE. While the stream delivers, the coordinator gets each
message through async_set_updated_data, which also postpones the next poll. If the
stream stops, the normal poll runs again after one update interval, so polling is the
automatic fallback. The stream is always tried again: after a network error or a
stall within seconds to a few minutes, and on firmware that answers 404 every
15 minutes, while polling carries on in between.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

RETRY_MIN_S = 5
RETRY_MAX_S = 300
UNSUPPORTED_RETRY_S = 900
READ_TIMEOUT_S = 30       # no data for this long (3 missed meter messages): reconnect
EXTRAS_TIMEOUT_S = 10     # prices/status refresh per message; a stalled one must not hold the stream
MAX_EVENT_LINES = 200     # an event that never ends is dropped instead of growing without bound
# The HAN sends its last cached reading on every connect, so one meter message does not prove a
# working stream: the backoff restarts only after a fresh one (the second on the connection).
WORKING_AFTER_METERS = 2

METER = "HAN_METER_MESSAGE"
STATE = "HAN_STATE_MESSAGE"
CONFIGURATION = "HAN_CONFIGURATION_MESSAGE"


class SseParser:
    """Minimal text/event-stream parser: feed lines, get (event, data) per message."""

    def __init__(self) -> None:
        self._event: str | None = None
        self._data: list[str] = []
        self._skip = False        # an oversized event is dropped up to its terminating blank line

    def feed(self, line: str) -> tuple[str, str] | None:
        line = line.rstrip("\r\n")
        if line == "":
            if self._skip:
                self._skip = False
                return None
            if not self._data and self._event is None:
                return None
            msg = (self._event or "message", "\n".join(self._data))
            self._event, self._data = None, []
            return msg
        if line.startswith(":") or self._skip:
            return None                      # comment / keep-alive, or the rest of a dropped event
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "event":
            self._event = value
        elif field == "data":
            if len(self._data) >= MAX_EVENT_LINES:
                self._event, self._data, self._skip = None, [], True
                return None
            self._data.append(value)
        return None


def message_type(event: str, payload: dict[str, Any]) -> str:
    """The HAN puts the type both in the event name and in the payload's "type"."""
    return payload.get("type") or event


class HanStream:
    """Keeps one SSE connection to the HAN open and feeds the coordinator."""

    def __init__(self, session: aiohttp.ClientSession, host: str, coordinator,
                 extras: Callable[[dict], Awaitable[dict]]) -> None:
        self._session = session
        self._url = f"http://{host}/sse"
        self._coordinator = coordinator
        self._extras = extras            # refreshes prices etc. (throttled by the caller)
        self.status = "starting"         # connected / unsupported / error / stopped
        self.last_message: float | None = None
        self.messages = 0
        self.last_error: str | None = None
        self.reconnects = 0              # times a working stream was lost (then retried)
        self._session_data = False       # fresh meter data arrived on the current connection
        self._session_meters = 0         # meter messages on the current connection
        self._stop = False

    @property
    def active(self) -> bool:
        """True while meter data arrives over the stream."""
        return (self.status == "connected" and self.last_message is not None
                and time.time() - self.last_message < READ_TIMEOUT_S)

    def stop(self) -> None:
        self._stop = True
        self.status = "stopped"

    async def run(self) -> None:
        """Keep the stream open; whatever goes wrong, try again later."""
        delay = RETRY_MIN_S
        while not self._stop:
            self._session_data = False
            self._session_meters = 0
            try:
                await self._connect_once()
            except asyncio.CancelledError:
                self.status = "stopped"
                raise
            except Exception as err:  # network errors, stalls, bad payloads
                self.status, self.last_error = "error", str(err) or type(err).__name__
                _LOGGER.debug("HAN stream lost: %s", self.last_error)
            if self._stop:
                break
            if self.status == "unsupported":
                await asyncio.sleep(UNSUPPORTED_RETRY_S)
                delay = RETRY_MIN_S
                continue
            if self._session_data:
                # the stream worked until now: count the drop and come back quickly
                self.reconnects += 1
                delay = RETRY_MIN_S
            else:
                delay = min(delay * 2, RETRY_MAX_S)
            await asyncio.sleep(delay)

    async def _connect_once(self) -> bool:
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=5, sock_read=READ_TIMEOUT_S)
        resp = await self._session.get(self._url, timeout=timeout,
                                       headers={"Accept": "text/event-stream"})
        try:
            if resp.status in (404, 405, 501):
                if self.status != "unsupported":
                    _LOGGER.info("This HAN has no /sse right now, using polling (checked again in 15 min)")
                self.status = "unsupported"
                return False
            if resp.status != 200:
                self.status, self.last_error = "error", f"HTTP {resp.status}"
                return False
            self.status, self.last_error = "connected", None
            _LOGGER.info("Connected to the HAN live stream")
            parser = SseParser()
            got = False
            async for raw in resp.content:
                if self._stop:
                    break
                msg = parser.feed(raw.decode("utf-8", errors="replace"))
                if msg is not None and await self._handle(*msg):
                    got = True
            if not self._stop:
                self.status = "error"
                self.last_error = "stream closed"
            return got
        finally:
            resp.release()

    async def _handle(self, event: str, data: str) -> bool:
        try:
            payload = json.loads(data)
        except ValueError:
            return False
        if not isinstance(payload, dict):
            return False
        kind = message_type(event, payload)
        new = dict(self._coordinator.data or {})
        pushed: dict[str, Any] = {}
        if kind == METER:
            pushed["realtime"] = payload
        elif kind == STATE:
            pushed["status"] = {**(new.get("status") or {}), **payload}
        elif kind == CONFIGURATION:
            pushed["config"] = {**(new.get("config") or {}), **payload}
        else:
            return False
        new.update(pushed)
        try:
            async with asyncio.timeout(EXTRAS_TIMEOUT_S):
                new.update(await self._extras(new, pushed if kind != METER else None))
        except TimeoutError:
            _LOGGER.debug("Prices/status refresh timed out; the stream message is used without it")
        new.update(pushed)      # what the HAN just pushed wins over the cached status/config
        self.messages += 1
        if kind == METER:
            self.last_message = time.time()
            self._session_meters += 1
            if self._session_meters >= WORKING_AFTER_METERS:
                self._session_data = True
        if not self._coordinator.last_update_success:
            # the coordinator logs a recovery only for its own poll; a stream message is the other way back
            _LOGGER.info("The HAN answers again (live stream)")
        self._coordinator.async_set_updated_data(new)
        return kind == METER
