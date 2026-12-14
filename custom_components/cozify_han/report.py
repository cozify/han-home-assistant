"""A problem report the user sends from their own mail app.

Home Assistant cannot send mail. The integration prepares a finished mail instead: the user's
own words on top, and last a block with the data needed to find the fault. Nothing is sent by
the integration, and the user sees everything that is sent.

The format is shared with the Cozify HUB integration (docs/PROBLEM_REPORT_STANDARD.md), so that
support finds both kinds of report the same way and one tool decodes them.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import secrets
import zlib
from collections import deque
from datetime import timedelta
from urllib.parse import quote

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util

from .coordinator import nilm_for
from .const import DOMAIN

# One switch turns the whole feature off for a build that must not offer it.
PROBLEM_REPORT = True

SCHEMA = 1
PRODUCT = "han"
PRODUCT_NAME = "Cozify HAN"
SUPPORT = "support@cozify.fi"
SUBJECT_WORD = "HomeAssistant"          # in every subject: how support finds these reports
BEGIN = "-----BEGIN COZIFY HOMEASSISTANT REPORT-----"
END = "-----END COZIFY HOMEASSISTANT REPORT-----"
MAILTO_MAX = 6000                        # longer links are cut by some mail apps
LINK_VALID = timedelta(minutes=30)
AREAS = ("appliances", "values", "price", "connection", "dashboard", "other")
AREA_EN = {"appliances": "appliance recognition", "values": "wrong values", "price": "price and cost",
           "connection": "connection", "dashboard": "dashboard", "other": "other"}
WHENS = {"hour": 3600, "today": None, "day": 86400, "week": 7 * 86400}
WHEN_EN = {"hour": "within the last hour", "today": "today", "day": "within the last 24 hours",
           "week": "within the last week"}
EVENTS_FILE = 2000                       # events in the file ...
EVENTS_MAIL = ((40, True), (25, True), (15, True), (8, True), (8, False), (0, False))   # (latest events, the other lists)            # ... and in the mail: as many as fit
LOG_LINES = 40

# Sensors and options that say who or where the user is are never read.
_PRIVATE = ("mac", "serial", "uuid", "ip_address", "ssid", "wifi", "host", "name", "token", "email", "area", "entit")
_SCRUB_TEXT = (                           # in free text only: a firmware version looks like an address
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
)
_SCRUB = (
    (re.compile(r"\b[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}\b"), "<uuid>"),
    (re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "<mac>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<mail>"),
    (re.compile(r"\b(?:SN-)?[A-Z]\d{2}-\d{4}\b"), "<serial>"),
    (re.compile(r"\b(?:sensor|switch|binary_sensor|climate|select|text|button|update|light|fan|water_heater)"
                r"\.[a-z0-9_]+\b"), "<entity>"),
    (re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b"), "<id>"),
    (re.compile(r"\b[0-9a-f]{32}\b"), "<id>"),
)


def scrub(text: str, free: bool = False) -> str:
    for pattern, word in (*(_SCRUB_TEXT if free else ()), *_SCRUB):
        text = pattern.sub(word, text)
    return text


class _Log(logging.Handler):
    """The integration's own warnings and errors since start."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.lines: deque = deque(maxlen=LOG_LINES)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            when = dt_util.utc_from_timestamp(record.created).strftime("%m-%d %H:%M:%S")
            self.lines.append(f"{when} {record.levelname} {record.name.rsplit('.', 1)[-1]}: {record.getMessage()[:300]}")
        except Exception:  # noqa: BLE001 - a log line must never break anything
            pass


def async_setup_report(hass: HomeAssistant) -> None:
    """Once per Home Assistant: keep the warnings, and serve the report file."""
    data = hass.data.setdefault(DOMAIN, {})
    if not PROBLEM_REPORT or "report_log" in data:
        return
    data["report_log"] = handler = _Log()
    logging.getLogger(__package__).addHandler(handler)
    data["reports"] = {}
    _serve(hass)


def _serve(hass: HomeAssistant) -> bool:
    """Register the file view once the web server is there (it may start after this integration)."""
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get("report_view") and getattr(hass, "http", None) is not None:
        hass.http.register_view(ReportView())
        data["report_view"] = True
    return bool(data.get("report_view"))


class ReportView(HomeAssistantView):
    """The report as a file, behind a signed link that works for half an hour."""

    url = f"/api/{DOMAIN}/report/{{token}}"
    name = f"api:{DOMAIN}:report"
    requires_auth = True

    async def get(self, request: web.Request, token: str) -> web.Response:
        got = request.app["hass"].data.get(DOMAIN, {}).get("reports", {}).get(token)
        if got is None:
            return web.Response(status=404, text="This report is no longer kept. Make a new one.")
        filename, text = got
        return web.Response(text=text, content_type="text/plain", charset="utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{filename}"'})


# --- what goes into the report ---------------------------------------------------------------

def _sensors(hass: HomeAssistant, entry) -> dict:
    """Every sensor of this meter by what it is (never by its name), except the private ones."""
    prefix = f"{entry.entry_id}_"
    out: dict = {}
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.domain != "sensor" or not (e.unique_id or "").startswith(prefix):
            continue
        key = e.unique_id[len(prefix):]
        low = key.lower()                  # the meter's own keys mix cases: conf_ethIp
        if any(p in low for p in _PRIVATE) or low.endswith("ip") or key.startswith("nilm_"):
            continue
        state = hass.states.get(e.entity_id)
        if state is None:
            out[key] = None
            continue
        value = state.state[:60]
        unit = state.attributes.get("unit_of_measurement")
        out[key] = f"{value} {unit}" if unit and value not in ("unknown", "unavailable") else value
        if key == "data_source":
            out["stream"] = {k: state.attributes.get(k) for k in
                             ("stream_status", "stream_messages", "reconnects", "last_stream_message")}
            if state.attributes.get("last_error"):
                out["stream"]["last_error"] = scrub(str(state.attributes["last_error"])[:200], free=True)
    return out


def _serial(hass: HomeAssistant, entry) -> str | None:
    """The meter's serial number, which support needs to find the device (the one identifier sent on purpose)."""
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_serial_number")
    state = hass.states.get(entity_id) if entity_id else None
    return state.state[:40] if state is not None and state.state not in ("unknown", "unavailable", "") else None


def _options(options) -> dict:
    out: dict = {}
    for key, value in dict(options).items():
        if key in ("described", "household_models", "household_heating", "household_appliances"):
            continue                    # the household part has its own section
        if any(p in key for p in _PRIVATE):
            out[key] = len(value) if isinstance(value, (list, dict, str)) else bool(value)
        elif isinstance(value, (bool, int, float)) or value is None:
            out[key] = value
        elif isinstance(value, str):
            out[key] = value[:40]
        else:
            out[key] = len(value) if hasattr(value, "__len__") else str(type(value).__name__)
    return out


def _learning(hass: HomeAssistant, entry, since: float, limit: int, alias, names: bool = True) -> dict | None:
    """Executor: appliance learning as it stands, and the events since a time."""
    from . import describe, household

    rt = nilm_for(entry)
    if rt is None:
        return None
    total, rows = rt.store.export_cycles(since, 0, 100000)
    rows = rows[-limit:] if limit else []
    cols = list(rt.store.EXPORT_COLS)
    li, si = cols.index("label"), cols.index("label_src")
    own = set(rt.appliances())
    others: dict[str, str] = {}

    def device(name):
        """A device or room in Home Assistant that is not one of the appliances: never by its name."""
        if name is None or name in own:
            return alias(name)
        return others.setdefault(name, f"device {len(others) + 1}")

    gi = cols.index("sig_id")
    sigs: dict[str, str] = {}

    def signature(sig):
        """A personal signature's id is made from the appliance's name ("p_sauna", "desc:sauna")."""
        if names or not isinstance(sig, str) or not sig.startswith(("p_", "desc:")):
            return sig
        return sigs.setdefault(sig, f"signature {len(sigs) + 1}")

    events = [[(device(v) if r[si] == "context" else alias(v)) if i == li else signature(v) if i == gi else v
               for i, v in enumerate(r)] for r in rows]
    by = rt.store.counts_by_source()
    today = rt.today()
    house = household.summary(entry.options)
    out = {
        "appliances": [{"name": alias(n), "category": c, "source": rt.source(n), "kwh_today": rt.energy_kwh(n)}
                       for n, c in rt.appliances().items()],
        "today": {k: today.get(k) for k in ("total_kwh", "known_kwh", "base_kwh", "unknown_kwh", "base_w")},
        "cycles_by_source": by,
        "events_since": round(since), "events_total": total, "event_columns": cols, "events": events,
        "measured": [{"name": device(m.name), "role": m.role, "watts": round(m.watts), "scale": round(m.scale(), 2),
                      "observations": m.n, "pulsed": m.pulsed, "mirror": m.mirror,
                      "twins": sum(1 for o in rt.meters.meters if o != m.entity_id and rt.meters.is_twin(m.entity_id, o))}
                     for m in rt.meters.meters.values() if m.peak > 0 or m.wh > 0],
        "hints": [{**{k: v for k, v in h.items() if k != "entity"}, "name": device(h["name"])} for h in rt.hint_rows()],
        "household": {"heating": house.get("heating"), "appliances": house.get("appliances"),
                      "known_models": house.get("known_models")},
        "followed": len(rt._kind), "unreliable": len(rt.engine.unreliable),
        "notes": scrub(str(rt.thermal_note), free=True),
    }
    if alias("x") == "x":               # names are sent: the user's own words about the appliances too
        out["household"]["models"] = house.get("models")
        out["described"] = describe.summary(entry.options.get(describe.DESCRIBED))
    else:
        out["notes"] = None             # the notes name the appliances
    return out


async def async_build(hass: HomeAssistant, entry, area: str, when: str, text: str, names: bool) -> dict:
    """The mail and the file for one report: {subject, body, mailto, file_url, fits}."""
    from homeassistant.components.http.auth import async_sign_path
    from homeassistant.const import __version__ as ha_version
    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    version = str(integration.version)
    now = dt_util.utcnow().timestamp()
    span = WHENS.get(when, 86400)
    since = dt_util.start_of_local_day().timestamp() if span is None else now - span
    seen: dict[str, str] = {}

    def alias(name):
        if names or name is None:
            return name
        return seen.setdefault(name, f"appliance {len(seen) + 1}")

    base = {
        "schema": SCHEMA, "product": PRODUCT, "kind": "problem",
        "integration": {"domain": DOMAIN, "name": integration.name, "version": version},
        "ha": {"version": ha_version, "language": hass.config.language,
               "time_zone": hass.config.time_zone, "currency": hass.config.currency},
        "report": {"area": area, "when": when, "made": dt_util.utcnow().isoformat(timespec="seconds"),
                   "names": names, "text": text},
    }
    log = [scrub(line, free=True) for line in hass.data.get(DOMAIN, {}).get("report_log", _Log()).lines]
    issues = sorted({i.translation_key or i.issue_id.split("_")[0]
                     for (domain, _), i in ir.async_get(hass).issues.items() if domain == DOMAIN and i.active})
    common = {"meter": _sensors(hass, entry), "options": _options(entry.options), "issues": issues, "log": log,
              "meters_configured": len(hass.config_entries.async_entries(DOMAIN))}

    serial = _serial(hass, entry)

    async def data(limit: int) -> dict:
        learning = await hass.async_add_executor_job(_learning, hass, entry, since, limit, alias, names)
        made = json.loads(scrub(json.dumps({**base, "data": {**common, "learning": learning}}, ensure_ascii=False,
                                           default=str)))
        if serial:                      # sent on purpose, so added after the scrubbing that would hide it
            made["data"]["meter"]["serial"] = serial
        return made

    area_en = AREA_EN.get(area, area)
    subject = f"{PRODUCT_NAME} {SUBJECT_WORD}: {area_en} ({version})"
    head = (f"{integration.name} {version} · Home Assistant {base['ha']['version']} · {hass.config.language}\n"
            f"Problem: {area_en}\nWhen: {WHEN_EN.get(when, when)}\n\nWhat happened:\n{text.strip() or '-'}\n")
    # Everything in the mail is plain text the user can read. What does not fit in a mail link is left
    # out of the mail and is in the file, which is plain text too.
    full = await data(EVENTS_FILE)
    told = "\n" + summary(full)
    more = "\nMore is in the report file from the same page; attach it if you can.\n"
    file_text = (head + told + details(full, EVENTS_FILE, True)
                 + "\nAll the data once more, as JSON for the developer:\n\n" + encode(full) + "\n")
    body = head + told + more
    for events, extra in EVENTS_MAIL:
        candidate = head + told + details(full, events, extra) + more
        if len(mailto(subject, candidate)) <= MAILTO_MAX:
            body = candidate
            break
    fits = True                         # the mail is always complete in itself; the file only adds detail
    token = secrets.token_urlsafe(16)
    reports = hass.data.setdefault(DOMAIN, {}).setdefault("reports", {})
    while len(reports) >= 5:
        reports.pop(next(iter(reports)))
    stamp = dt_util.now().strftime("%Y%m%d-%H%M")
    reports[token] = (f"cozify-han-report-{stamp}.txt", f"Subject: {subject}\nTo: {SUPPORT}\n\n{file_text}")
    path = ReportView.url.format(token=token)
    file_url = async_sign_path(hass, path, LINK_VALID) if _serve(hass) else ""
    return {"subject": subject, "body": body, "mailto": mailto(subject, body), "fits": fits,
            "file_url": file_url, "report": full}


def summary(report: dict) -> str:
    """The main things in the report as text anyone can read: the user before sending, support in the ticket."""
    d = report.get("data") or {}
    meter, learning = d.get("meter") or {}, d.get("learning") or {}
    stream = meter.get("stream") or {}
    lines = ["Summary of the data:"]

    def add(label: str, *parts) -> None:
        got = [str(p) for p in parts if p not in (None, "", [], {})]
        if got:
            lines.append(f"{label}: {', '.join(got)}")

    add("Meter", meter.get("serial") and f"serial {meter['serial']}", meter.get("conf_v") and f"firmware {meter['conf_v']}", meter.get("conf_channel"),
        meter.get("conf_fuse") and f"fuse {meter['conf_fuse']}", meter.get("conf_online") and f"cloud {meter['conf_online']}")
    add("Readings", meter.get("data_source"), stream.get("stream_status"),
        stream.get("reconnects") is not None and f"{stream.get('reconnects')} reconnects",
        stream.get("last_error") and f"last error: {stream['last_error']}")
    add("Now", meter.get("pi_0"), meter.get("price_total"), meter.get("cost_today") and f"cost today {meter['cost_today']}")
    add("Meters set up", d.get("meters_configured"))
    if learning:
        today = learning.get("today") or {}
        add("Today", today.get("total_kwh") is not None and f"{today.get('total_kwh')} kWh",
            today.get("known_kwh") is not None and f"{today.get('known_kwh')} kWh identified",
            today.get("base_w") is not None and f"always on {today.get('base_w')} W")
        apps = learning.get("appliances") or []
        add(f"Appliances ({len(apps)})", *(f"{a.get('name')} [{a.get('source')}]" for a in apps[:12]),
            len(apps) > 12 and f"and {len(apps) - 12} more")
        house = learning.get("household") or {}
        add("Household", house.get("heating") and f"heating {house['heating']}", *(house.get("appliances") or []))
        add("Models", *(f"{k}: {v}" for k, v in (house.get("models") or {}).items()))
        by = learning.get("cycles_by_source") or {}
        count = lambda word: sum(v for k, v in by.items() if k.endswith("|" + word))  # noqa: E731
        add("Events", f"{len(learning.get('events') or [])} of {learning.get('events_total')} in the block",
            f"{count('labelled')} named by the user", f"{count('auto')} recognised", f"{count('new')} unknown")
    else:
        add("Appliance learning", "off")
    add("Open issues", *(d.get("issues") or []))
    log = d.get("log") or []
    if log:
        lines.append(f"Warnings and errors since start ({len(log)}), the latest:")
        lines.extend("  " + line[:120] for line in log[-2:])
    return "\n".join(lines) + "\n"


def details(report: dict, events: int, extra: bool) -> str:
    """More of the report as plain text: the lists behind the summary and the latest events, one per line."""
    d = report.get("data") or {}
    learning = d.get("learning") or {}
    out: list[str] = []
    if extra:
        opts = d.get("options") or {}
        if opts:
            out.append("Settings: " + ", ".join(f"{k}={v}" for k, v in sorted(opts.items())))
        measured = learning.get("measured") or []
        if measured:
            out.append("Measured devices: " + "; ".join(
                f"{m.get('name')} {m.get('role') or 'plug'} {m.get('watts')} W"
                + (f" x{m.get('scale')}" if m.get("scale") not in (None, 1, 1.0) else "")
                + (" same load as another" if m.get("twins") else "") for m in measured[:20]))
        hints = learning.get("hints") or []
        if hints:
            out.append("Hints: " + "; ".join(
                f"{h.get('name')} with {h.get('phases')}-phase {h.get('power_w')} W {h.get('count')} times" for h in hints[:10]))
        described = learning.get("described")
        if described:
            out.append("Described by the user: " + json.dumps(described, ensure_ascii=False)[:400])
    rows, cols = learning.get("events") or [], learning.get("event_columns") or []
    if events and rows and cols:
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo((report.get("ha") or {}).get("time_zone") or "UTC")
        except Exception:  # noqa: BLE001
            zone = None
        at = {name: cols.index(name) for name in cols}
        shown = rows[-events:]
        out.append(f"Latest events ({len(shown)} of {learning.get('events_total')}; start, length, phases, power, name, how it got the name):")
        for r in shown:
            try:
                from datetime import datetime, timezone
                start = datetime.fromtimestamp(float(r[at["start"]]), zone or timezone.utc)
                end = r[at["end"]]
                mins = f"{(float(end) - float(r[at['start']])) / 60:.1f} min" if end else "still on"
                p = [float(r[at[k]] or 0) for k in ("dp1", "dp2", "dp3")]
                top = max(abs(x) for x in p) or 1.0
                phases = "+".join(f"L{i + 1}" for i, x in enumerate(p) if abs(x) >= 0.25 * top)
                out.append(f"  {start:%m-%d %H:%M} {mins} {phases} {round(sum(p))} W "
                           f"{r[at['label']] or 'unknown'} ({r[at['label_src']] or '-'}, {r[at['status']]})")
            except (KeyError, TypeError, ValueError, IndexError):
                continue
    return ("\n" + "\n".join(out) + "\n") if out else ""


def encode(report: dict) -> str:
    """The whole report as JSON between two marker lines: readable, and a tool can find it."""
    return "\n".join([BEGIN, json.dumps(report, ensure_ascii=False, indent=1, default=str), END])


def decode(text: str) -> dict:
    """The report in a saved file or mail, also when the mail app quoted it ("> ") or used CRLF.

    The data between the markers is plain JSON. Older reports had it packed (base64 of zlib); those are still read.
    """
    lines = [re.sub(r"^(?:>\s?)+", "", ln) for ln in text.replace("\r", "").split("\n")]
    marks = [ln.strip() for ln in lines]
    start, end = marks.index(BEGIN), marks.index(END)
    inner = lines[start + 1:end]
    if "".join(inner).lstrip().startswith("{"):
        return json.loads("\n".join(inner))
    packed = "".join(ln.strip() for ln in inner).replace("-", "+").replace("_", "/")
    return json.loads(zlib.decompress(base64.b64decode(packed)).decode("utf-8"))


def mailto(subject: str, body: str) -> str:
    return f"mailto:{SUPPORT}?subject={quote(subject, safe='')}&body={quote(body, safe='')}"
