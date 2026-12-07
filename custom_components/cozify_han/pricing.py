"""What the electricity really costs: the HAN's price plus margin, transfer and tax.

The HAN reports the energy price (the spot price, or the fixed price set on the
device), VAT included. The customer's bill also has the seller's margin on the
spot price, the grid company's transfer price (flat, day/night or seasonal), the
electricity tax and monthly fees. They are entered once under Configure → Price
and tariffs, VAT included, and everything here is plain arithmetic on them.

No Home Assistant imports: the times passed in are local, timezone-aware datetimes.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

FLAT, DAY_NIGHT, SEASON = "flat", "day_night", "season"
TRANSFER_TYPES = [FLAT, DAY_NIGHT, SEASON]
# sensor states of "Current Tariff"
T_FLAT, T_DAY, T_NIGHT, T_WINTER_DAY, T_OTHER = "flat", "day", "night", "winter_day", "other_time"
TARIFF_STATES = [T_FLAT, T_DAY, T_NIGHT, T_WINTER_DAY, T_OTHER]

DEFAULTS: dict = {
    "price_margin": 0.0,            # c/kWh on top of the spot price
    "transfer_type": FLAT,
    "transfer_price": 0.0,          # c/kWh: flat, day, or winter day
    "transfer_price_other": 0.0,    # c/kWh: night, or other time
    "transfer_day_start": 7,        # hour, local time
    "transfer_day_end": 22,
    "transfer_winter_start": "1.11",   # day.month, inclusive
    "transfer_winter_end": "31.3",
    "electricity_tax": 0.0,         # c/kWh
    "fee_energy_month": 0.0,        # currency per month
    "fee_transfer_month": 0.0,
    "cheap_hours": 6,               # the N cheapest hours of the day count as cheap
    "price_low": 10.0,              # c/kWh: green below
    "price_high": 20.0,             # c/kWh: red from here
}
PRICING_KEYS = tuple(DEFAULTS)


def parse_day_month(text: str) -> tuple[int, int]:
    """'1.11' or '1.11.' -> (11, 1) as (month, day). Raises ValueError when it is not a date."""
    parts = [p for p in str(text).strip().split(".") if p.strip()]
    if len(parts) != 2:
        raise ValueError(text)
    day, month = int(parts[0]), int(parts[1])
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(2024, month)[1]:
        raise ValueError(text)
    return month, day


@dataclass(frozen=True)
class Pricing:
    margin: float = 0.0
    transfer_type: str = FLAT
    transfer_price: float = 0.0
    transfer_price_other: float = 0.0
    day_start: int = 7
    day_end: int = 22
    winter_start: tuple[int, int] = (11, 1)
    winter_end: tuple[int, int] = (3, 31)
    tax: float = 0.0
    fee_energy_month: float = 0.0
    fee_transfer_month: float = 0.0
    cheap_hours: int = 6
    price_low: float = 10.0
    price_high: float = 20.0

    @classmethod
    def from_options(cls, options) -> "Pricing":
        o = {**DEFAULTS, **{k: v for k, v in (options or {}).items() if k in DEFAULTS and v is not None}}

        def date(key):
            try:
                return parse_day_month(o[key])
            except (ValueError, TypeError):
                return parse_day_month(DEFAULTS[key])

        kind = o["transfer_type"] if o["transfer_type"] in TRANSFER_TYPES else FLAT
        return cls(
            margin=float(o["price_margin"]), transfer_type=kind,
            transfer_price=float(o["transfer_price"]), transfer_price_other=float(o["transfer_price_other"]),
            day_start=int(o["transfer_day_start"]), day_end=int(o["transfer_day_end"]),
            winter_start=date("transfer_winter_start"), winter_end=date("transfer_winter_end"),
            tax=float(o["electricity_tax"]),
            fee_energy_month=float(o["fee_energy_month"]), fee_transfer_month=float(o["fee_transfer_month"]),
            cheap_hours=max(1, min(23, int(o["cheap_hours"]))),
            price_low=float(o["price_low"]), price_high=float(o["price_high"]))

    @property
    def configured(self) -> bool:
        """Has anything beyond the HAN's own price been entered?"""
        return any((self.margin, self.transfer_price, self.transfer_price_other, self.tax,
                    self.fee_energy_month, self.fee_transfer_month))

    @property
    def fees_month(self) -> float:
        return self.fee_energy_month + self.fee_transfer_month

    # --- transfer tariff ---------------------------------------------------
    def _daytime(self, when: datetime) -> bool:
        s, e = self.day_start, self.day_end
        return s <= when.hour < e if s <= e else (when.hour >= s or when.hour < e)

    def _winter(self, when: datetime) -> bool:
        day = (when.month, when.day)
        s, e = self.winter_start, self.winter_end
        return s <= day <= e if s <= e else (day >= s or day <= e)

    def tariff(self, when: datetime) -> str:
        """Which transfer price applies at this local time."""
        if self.transfer_type == DAY_NIGHT:
            return T_DAY if self._daytime(when) else T_NIGHT
        if self.transfer_type == SEASON:
            # winter day: in the winter season, Monday to Saturday, in the daytime hours
            return T_WINTER_DAY if (self._winter(when) and when.weekday() < 6 and self._daytime(when)) else T_OTHER
        return T_FLAT

    def transfer(self, when: datetime) -> float:
        return self.transfer_price if self.tariff(when) in (T_FLAT, T_DAY, T_WINTER_DAY) else self.transfer_price_other

    # --- total price -------------------------------------------------------
    def parts(self, energy_price: float, when: datetime, spot: bool) -> dict:
        """The price per kWh at this time, in the HAN's minor unit (c/kWh), and what it is made of."""
        margin = self.margin if spot else 0.0     # the margin is on the spot price only
        transfer = self.transfer(when)
        return {"energy": round(energy_price, 4), "margin": round(margin, 4), "transfer": round(transfer, 4),
                "tax": round(self.tax, 4), "total": round(energy_price + margin + transfer + self.tax, 4)}

    def total(self, energy_price: float, when: datetime, spot: bool) -> float:
        return self.parts(energy_price, when, spot)["total"]

    def total_slots(self, slots, tz: tzinfo, spot: bool) -> list[list]:
        """[[start_ms, energy price], ...] -> the same with the total price."""
        out = []
        for item in slots or []:
            try:
                ms, price = int(item[0]), float(item[1])
            except (TypeError, ValueError, IndexError):
                continue
            out.append([ms, self.total(price, datetime.fromtimestamp(ms / 1000, tz), spot)])
        return out

    def fees_so_far(self, when: datetime) -> float:
        """The monthly fees, spread evenly over the days of the month up to and including today."""
        days = calendar.monthrange(when.year, when.month)[1]
        return round(self.fees_month * when.day / days, 4)


# --- cheap hours ---------------------------------------------------------------
def slot_minutes(slots: list[list]) -> int:
    """Length of a price slot (15 or 60 minutes), from the spacing of the starts."""
    gaps = sorted(b[0] - a[0] for a, b in zip(slots, slots[1:]) if b[0] > a[0])
    # the shortest gap, at most an hour (prices come in 15- or 60-minute slots): missing slots
    # must not stretch the slot length
    return min(60, max(1, round(gaps[0] / 60000))) if gaps else 60


def price_at(slots: list[list], ms: float) -> float | None:
    """Price of the slot that contains this time (slots sorted by start)."""
    found = None
    for start, price in slots:
        if start <= ms:
            found = (start, price)
        else:
            break
    if found is None:
        return None
    # only inside that slot: a slot missing from the list (no price) is not covered by the one before
    return found[1] if ms < found[0] + slot_minutes(slots) * 60000 else None


def cheap_now(slots: list[list], now: datetime, hours: int) -> bool | None:
    """Is the current slot among the cheapest `hours` hours of the local day? None without prices."""
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    lo, hi = start.timestamp() * 1000, (start + timedelta(days=1)).timestamp() * 1000
    today = [s for s in slots if lo <= s[0] < hi]
    if not today:
        return None
    minutes = slot_minutes(slots)
    now_ms = now.timestamp() * 1000
    current = [s for s in today if s[0] <= now_ms < s[0] + minutes * 60000]
    if not current:
        return None
    count = max(1, round(hours * 60 / minutes))
    # ties go to the earlier slot, so exactly `count` slots are cheap
    cheapest = sorted(today, key=lambda s: (s[1], s[0]))[:count]
    return current[0] in cheapest


def cheapest_period(slots: list[list], now: datetime, hours: int) -> tuple[datetime, float] | None:
    """Start and average price of the cheapest run of `hours` hours that has not ended yet.

    Only whole runs within the known prices count; None when fewer than that are left.
    """
    if not slots:
        return None
    minutes = slot_minutes(slots)
    count = max(1, round(hours * 60 / minutes))
    now_ms = now.timestamp() * 1000
    future = [s for s in slots if s[0] + minutes * 60000 > now_ms]
    best = None
    for i in range(len(future) - count + 1):
        run = future[i:i + count]
        if run[-1][0] - run[0][0] != (count - 1) * minutes * 60000:
            continue    # a gap in the prices
        avg = sum(s[1] for s in run) / count
        if best is None or avg < best[1] - 1e-9:
            best = (run[0][0], avg)
    if best is None:
        return None
    return datetime.fromtimestamp(best[0] / 1000, now.tzinfo), round(best[1], 4)


# --- cost ----------------------------------------------------------------------
class CostMeter:
    """Adds up cost from the meter's import counter: each new kWh at the price of that moment.

    period is "day", "month" or "year"; the sum starts over when the local day, month or year changes.
    since is the day the adding up began in this period ("2026-12-07"): a year that began in December
    is not a whole year.
    """

    MAX_STEP_KWH = 100.0    # a larger jump is a meter change or a long outage, not consumption

    def __init__(self, period: str) -> None:
        self.period = period
        self.key: str | None = None
        self.cost = 0.0
        self.energy = 0.0
        self.last_kwh: float | None = None
        self.since: str | None = None

    def _key(self, now: datetime) -> str:
        return now.strftime({"day": "%Y-%m-%d", "month": "%Y-%m"}.get(self.period, "%Y"))

    def start(self, now: datetime) -> datetime:
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return day if self.period == "day" else day.replace(day=1) if self.period == "month" else day.replace(month=1, day=1)

    def update(self, now: datetime, meter_kwh: float | None, price: float | None) -> None:
        """price in minor units per kWh (c/kWh); the cost is kept in the main unit (EUR)."""
        key = self._key(now)
        if key != self.key:
            # a period that starts while we are counting is whole; one we came into is not
            self.since = self.start(now).date().isoformat() if self.key is not None else now.date().isoformat()
            self.key, self.cost, self.energy = key, 0.0, 0.0
        if meter_kwh is None:
            return
        if self.last_kwh is not None:
            step = meter_kwh - self.last_kwh
            if 0 < step <= self.MAX_STEP_KWH:
                # the energy is counted whether or not a price is known; the cost only with one
                self.energy += step
                if price is not None:
                    self.cost += step * price / 100.0
        # A reading below the last one is a glitch and is ignored; far below, it is a new meter.
        if self.last_kwh is None or meter_kwh >= self.last_kwh or self.last_kwh - meter_kwh > self.MAX_STEP_KWH:
            self.last_kwh = meter_kwh

    def restore(self, key: str | None, cost, energy, last_kwh, since: str | None = None) -> None:
        try:
            self.since = since or self.since
            self.key, self.cost, self.energy = key, float(cost or 0), float(energy or 0)
            self.last_kwh = float(last_kwh) if last_kwh is not None else None
        except (TypeError, ValueError):
            self.key, self.cost, self.energy, self.last_kwh = None, 0.0, 0.0, None


class RollingMeter:
    """Cost and energy over the last hours, whatever the clock says: the last 24 hours, the last 7 days.

    Kept as one sum per hour. A window ends now and begins in the middle of an hour, so that first
    hour counts by the part of it that is inside the window.
    """

    KEEP_H = 7 * 24 + 1
    MAX_STEP_KWH = CostMeter.MAX_STEP_KWH

    def __init__(self) -> None:
        self.hours: dict[int, list] = {}            # start of the hour (s) -> [kWh, cost or None if unknown]
        self.last_kwh: float | None = None
        self.began: float | None = None             # when the adding up began

    def update(self, now: datetime, meter_kwh: float | None, price: float | None) -> None:
        ts = now.timestamp()
        if self.began is None:
            self.began = ts
        if meter_kwh is None:
            return
        if self.last_kwh is not None:
            step = meter_kwh - self.last_kwh
            if 0 < step <= self.MAX_STEP_KWH:
                hour = int(ts // 3600) * 3600
                got = self.hours.setdefault(hour, [0.0, 0.0])
                got[0] += step                                  # energy, with or without a price
                if price is None:
                    got[1] = None                               # cost unknown for this hour: shown as partial
                elif got[1] is not None:
                    got[1] += step * price / 100.0
                for old in [h for h in self.hours if h < hour - self.KEEP_H * 3600]:
                    del self.hours[old]
        if self.last_kwh is None or meter_kwh >= self.last_kwh or self.last_kwh - meter_kwh > self.MAX_STEP_KWH:
            self.last_kwh = meter_kwh

    def window(self, now: datetime, hours: int) -> tuple[float, float, bool]:
        """(kWh, cost, partial) for the last `hours` hours; partial while there is less history than that."""
        ts = now.timestamp()
        start = ts - hours * 3600
        kwh = cost = 0.0
        for hour, (k, c) in self.hours.items():
            inside = min(hour + 3600, ts) - max(hour, start)
            if inside <= 0:
                continue
            part = min(1.0, inside / max(1.0, min(hour + 3600, ts) - hour)) if hour < start else 1.0
            kwh += k * part
            cost += (c or 0.0) * part
        return kwh, cost, self.began is None or self.began > start

    def cost_known(self, now: datetime, hours: int) -> bool:
        """False while the window holds recorded hours whose price was not recorded."""
        start = now.timestamp() - hours * 3600
        return all(c is not None for hour, (_k, c) in self.hours.items() if hour + 3600 > start)

    def seed(self, rows: list[tuple[float, float, float]]) -> int:
        """Hours from before the adding up began: (start of the hour in s, kWh, price in minor units per kWh or None).

        Read from what Home Assistant has recorded, so that the last 24 hours and 7 days are there
        from the first day. Only hours we have nothing for are filled. Returns how many were added.
        """
        added = 0
        for start, kwh, price in rows:
            hour = int(start // 3600) * 3600
            if hour in self.hours or kwh is None or not 0 <= kwh <= self.MAX_STEP_KWH:
                continue
            if self.began is not None and hour + 3600 > self.began:
                continue                # we were counting ourselves by then
            # the energy counts even without a price for that hour (as when counting live)
            self.hours[hour] = [float(kwh), float(kwh) * float(price) / 100.0 if price is not None else None]
            added += 1
        if added:
            first = min(self.hours)
            self.began = first if self.began is None else min(self.began, first)
        return added

    def dump(self) -> list[list]:
        return [[h, round(k, 4), None if c is None else round(c, 5)] for h, (k, c) in sorted(self.hours.items())]

    def restore(self, rows, last_kwh, began) -> None:
        try:
            self.hours = {int(h): [float(k), None if c is None else float(c)] for h, k, c in (rows or [])}
            self.last_kwh = float(last_kwh) if last_kwh is not None else None
            self.began = float(began) if began is not None else None
        except (TypeError, ValueError):
            self.hours, self.last_kwh, self.began = {}, None, None
