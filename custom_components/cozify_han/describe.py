"""Appliances the user has described in their own words.

"Tumble dryer, a Bosch, usually an hour in the afternoon." Nothing technical is asked. What the
words mean is data (nilm/library/words.json): the kind of appliance, the time of day, how long.
The description gives the starter guess of that kind the user's own name and a better fit; what
is not understood is kept as written and follows the exported data, so the word list can grow.
"""
from __future__ import annotations

import functools

import json
import re

from .nilm.signatures import LIB_DIR, Signature, load_models, _norm

DESCRIBED = "described"         # option: [{"name": "Torktumlaren", "model": "Miele TWE720 WP", "text": "..."}]
NIGHT_BONUS = 0.12


@functools.lru_cache(maxsize=1)
def _words() -> dict:
    try:
        return json.loads((LIB_DIR / "words.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _has(text: str, word: str) -> bool:
    """The word (or phrase) starts a word of the text: "torktumlare" in "torktumlaren går"."""
    return re.search(r"(?<![a-zåäö0-9])" + re.escape(word.lower()), text) is not None


def _all(item: dict) -> str:
    """The brand and model field and the free text together (the model is looked for in both)."""
    return " ".join(x for x in ((item.get("model") or "").strip(), (item.get("text") or "").strip()) if x)


def understand(name: str, text: str, ai: dict | None = None) -> dict:
    """What a description says: {"base": starter id or None, "hours": {...}, "seconds": (lo, hi) or None,
    "model": catalogue entry or None}. Never raises; an empty answer means nothing was understood.
    `ai` is what the user's own AI Task made of the text (ai.py); it only fills what the words did not give."""
    data = _words()
    both = f"{name or ''}. {text or ''}".lower()
    base = None
    # the longest matching word decides ("torktumlare" before "tvätt"), the name before the text
    for source in ((name or "").lower(), both):
        hits = [(len(w), sid) for sid, ws in (data.get("kinds") or {}).items() for w in ws if _has(source, w)]
        if hits:
            base = max(hits)[1]
            break
    hours = {}
    night = any(_has(both, w) for w in (data.get("hours") or {}).get("night", []))
    day = any(_has(both, w) for w in (data.get("hours") or {}).get("day", []))
    if night and not day:
        hours = {"night": NIGHT_BONUS, "day": -NIGHT_BONUS / 2}
    elif day and not night:
        hours = {"night": -NIGHT_BONUS}
    found = [s for phrase, s in (data.get("durations") or {}).items() if _has(both, phrase)]
    units = data.get("units") or {}
    unit_re = "|".join(sorted((re.escape(u) for u in units), key=len, reverse=True))
    for a, b, unit in re.findall(rf"(\d+(?:[.,]\d+)?)\s*(?:-|–|till|to|tai)?\s*(\d+(?:[.,]\d+)?)?\s*({unit_re})\b", both):
        for value in (a, b):
            if value:
                found.append(float(value.replace(",", ".")) * units[unit])
    seconds = (min(found), max(found)) if found else None
    typed = _norm(both)
    model = next((m for m in load_models()
                  if any(len(_norm(n)) >= 4 and _norm(n) in typed
                         for n in (f"{m['brand']} {m['model']}", m["model"], *m.get("aliases", [])))), None)
    if model is not None and base is None:
        base = model.get("base")
    ai = ai or {}
    if base is None and ai.get("kind"):
        base = ai["kind"]
    if not hours and ai.get("when") == "night":
        hours = {"night": NIGHT_BONUS, "day": -NIGHT_BONUS / 2}
    elif not hours and ai.get("when") == "day":
        hours = {"night": -NIGHT_BONUS}
    if seconds is None and ai.get("minutes"):
        seconds = (ai["minutes"][0] * 60.0, ai["minutes"][1] * 60.0)
    return {"base": base, "hours": hours, "seconds": seconds, "model": model}


def signatures(library, described: list[dict] | None) -> list[Signature]:
    """A starting signature under the user's own name for every description that was understood."""
    out = []
    fields = set(Signature.__dataclass_fields__)
    for item in described or []:
        name = (item.get("name") or "").strip()
        got = understand(name, _all(item), item.get("ai"))
        base = next((s for s in library.sigs if s.id == got["base"]), None)
        if not name or base is None:
            continue
        sig = Signature(**{**base.__dict__, "id": "desc:" + (_norm(name) or "x"), "name": name, "source": "seed",
                           "confidence": max(base.confidence, 0.5)})
        if got["model"] and got["model"].get("skip_base"):
            continue                        # this model has no step of the generic kind (a heat-pump dryer)
        if got["model"] and got["model"].get("power_w"):
            sig = Signature(**{**sig.__dict__, **{k: v for k, v in got["model"].items() if k in fields and v is not None},
                               "id": sig.id, "name": name, "model": f"{got['model']['brand']} {got['model']['model']}"})
        if got["hours"]:
            sig.hours = got["hours"]
        if got["seconds"]:
            lo, hi = got["seconds"]
            sig.dur_min_s, sig.dur_max_s = min(sig.dur_min_s, lo * 0.5), max(hi * 2.0, lo * 3.0)
        out.append(sig)
    return out


def apply(library, described: list[dict] | None) -> None:
    """Add them, and stop the generic guess of the same kind (the user's name replaces it)."""
    for item in described or []:
        model = understand(item.get("name") or "", _all(item), item.get("ai"))["model"]
        if model and model.get("skip_base") and model.get("base"):
            library.skip = set(library.skip) | {model["base"]}
    for sig in signatures(library, described):
        mine = next((d for d in described or [] if (d.get("name") or "").strip() == sig.name), {})
        base = understand(sig.name, _all(mine) if mine else "", mine.get("ai"))["base"]
        library.add(sig)
        if base:
            library.skip = set(library.skip) | {base}


def summary(described: list[dict] | None) -> list[dict]:
    """For the export: what was written and what was made of it."""
    out = []
    for item in described or []:
        got = understand(item.get("name") or "", _all(item), item.get("ai"))
        out.append({"name": item.get("name"), "brand_model": item.get("model") or None, "text": item.get("text"),
                    "understood_as": got["base"], "by_ai": bool(item.get("ai")),
                    "model": f"{got['model']['brand']} {got['model']['model']}" if got["model"] else None,
                    "hours": sorted(k for k, v in got["hours"].items() if v > 0), "seconds": got["seconds"]})
    return out
