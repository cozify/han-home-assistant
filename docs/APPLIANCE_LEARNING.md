# Appliance learning (experimental)

Learns which appliances run in the home from the Cozify HAN readings alone
(non-intrusive load monitoring). **Off by default, local only.**

## Turn it on

Settings -> Devices & services -> Cozify HAN -> Configure:

- **Appliance learning**: on/off.
- **Known loads to mask** (optional): entities that are "on"/"charging" while a known big load runs, for example the EV charger status. Events during that time are ignored so they do not pollute the learning.
- **Devices that give hints** (optional): switches, plugs, lights or sensors. If one changes state when an event starts, the event gets that device as a suggestion. Power sensors count as on (10 W or more) or off, so their small changes are not hints.

## What you get

- `sensor.cozify_han_unknown_appliance_events`: number of events nobody has named (attribute `events` lists the latest).
- `sensor.cozify_han_last_appliance_event`: the last completed event and how sure the guess is.
- `sensor.cozify_han_active_appliances`: what seems to be running right now (guess from the start step only).
- Bus events `cozify_han_unknown_appliance` and `cozify_han_appliance_detected` for automations (for example a phone notification with "what was this?").
- Services `cozify_han.label_cycle` (teach the name) and `cozify_han.ignore_cycle`.
- Service `cozify_han.learn_from_history` (see below).

## Devices around the house (1.6.0)

With *Use devices around the house automatically* on (default), appliance learning follows other devices in Home Assistant by itself. Nothing leaves Home Assistant.

- **Power sensors** (smart plugs, EV chargers, anything with device class `power`): when a HAN cycle starts as a device's own power rises by about the same amount (within 45 s and 20 %), the cycle gets that device's name directly. After about three on/off changes the integration also knows which phases the device uses (learned from minute averages, so slow cloud sensors work). From then on its power is **subtracted** from the HAN readings, so the rest of the house stays visible, for example while the cars charge. Cycles that start while such a device changes power are masked with its name.
- **Switches, fans, water heaters and heat pumps** (`hvac_action`): their changes are hints. A hint is counted per kind of cycle (power and phases). It is suggested from the second time it matches, and it names cycles automatically after five matches if it accounts for at least 80 % of them. Hint devices you list yourself are suggested at once, as before. A hint must be possible: a device whose name means a fridge or freezer, a sauna or a charger is counted only for consumption such an appliance can have (the range comes from the starter signatures), so a fridge thermometer that cools during a sauna evening is not a hint for 6 kW on three phases.
- **One load, counted once**: two devices whose power moves in the same minute to the same value, or whose energy counters move together to the same value, measure the same load (indoor units of one multi-split heat pump, a car and its charger). The pair is stored and one appliance is shown.
- **Estimates are corrected**: a device that belongs to a climate device works its power out instead of measuring it. The slope between its changes and the meter's gives the real level (between 0.4 and 2.5 times the reported one, after 12 observations), used for its power, energy and what is subtracted.
- **Temperatures**: a rise of 2 °C or a fall of 1 °C within 15 minutes becomes a "heating" or "cooling" hint dated to when the trend began, for example a sauna warming up or a fridge cooling. It is matched to the cycles that started around then. A temperature hint is named after the sensor's area (a sensor in the area "Bastun" suggests "Bastun").
- **Left out automatically**: estimates and sums (powercalc, template, integration, utility meter, statistics and similar) and the Cozify HAN integrations themselves.
- **Areas NOT on this meter**: list other buildings in the same Home Assistant (another house, a summer cottage) so their devices are ignored. **Devices to leave out**: for example a second whole-house meter, which would otherwise hide everything.
- EV chargers that drop off the network for a moment (`unavailable`) keep their current state, so charging stays masked.

## Named appliances as entities

Every appliance you name gets its own entity, `binary_sensor.cozify_han_<name>` (for example `binary_sensor.cozify_han_bastun`). It is **on** while the appliance runs, and stays on for 5 minutes after its last detected cycle, so loads that pulse (a sauna or a heater switching every minute) do not flicker. Attributes: `category`, `last_power_w`, `last_start`, `last_end` and `energy_today_kwh` (a rough estimate from the detected cycles). New names get their entity right away, without a restart. Use them in dashboards and automations like any other sensor.

## Learn from history

You do not have to wait for new events. `cozify_han.learn_from_history` looks through the HAN readings Home Assistant has already recorded and finds past appliance events:

```yaml
action: cozify_han.learn_from_history
data:
  days: 7
```

- Home Assistant keeps detailed history for about 10 days by default (`purge_keep_days` in the recorder), so that is how far back it can look. Long-term statistics (5-minute and hourly averages) are too coarse to see appliances switching.
- The readings are replayed through the same detection as live data, one day at a time, in the background. It sends **no** events or notifications for old cycles.
- EV charging is masked using the history of the masked entities, and hint devices are matched using their history, so a past event can get a suggestion such as "switch.garage_heater".
- Events that are already stored (from live detection or an earlier run) are not added twice, so it is safe to run it again.
- The service returns a summary (cycles found, unknown, with suggestion, recognised, masked, already known).
- Optional `phase_entities`: three power sensors (L1, L2, L3) to read instead of this integration's own, for example the official Cozify HAN integration's if it has longer history.
- Gaps where the HAN was unavailable are skipped. A cycle that spans a gap can be missed.

## How it works

1. Per phase, settled steps in active power are detected (default threshold 80 W). Steps on different phases within 4 s are one event.
2. An on-step is paired with the off-step that undoes it. A three-phase load that starts one phase at a time is recognised as one cycle.
3. The cycle (power per phase, reactive power if the meter has it, duration) is compared with the signature library. Personal signatures (learned from your labels) beat the generic seed.
4. A confident match is labelled automatically, otherwise the event goes to the unknown list.
5. Everything is stored in a local SQLite file in the Home Assistant `.storage` folder. Nothing leaves the machine.

The seed library (`nilm/library/seed.json`) is **generic starting points, not measured data**.

## Trained model (optional)

The rules above work from day one. When enough confirmed examples exist, a small model can be trained on a computer and copied to Home Assistant:

0. Without copying the database: the service `cozify_han.export_cycles` returns every stored event (with how it got its name), the household answers and the measured devices; `tools/fetch_cycles.py` writes them to a dated CSV over the REST API (`HA_URL` and `HA_TOKEN` from the environment). `tools/export_cycles.py --all <db>` writes the same columns from a copied database.
1. Copy `.storage/cozify_han_appliances_<entry id>.db` from Home Assistant (Samba or SSH add-on); each Cozify HAN has its own file.
2. `python3 tools/export_cycles.py appliances.db > cycles.csv` (only events **you** named are exported, never the automatic guesses; no entity names).
3. `pip install scikit-learn numpy`, then `python3 tools/train.py cycles.csv -o appliance_model.json` (prints a cross-validation report).
4. Copy the file to the Home Assistant config folder as `cozify_han_appliance_model.json` and reload the integration.

The model is a small random forest saved as JSON and evaluated in plain Python on the Home Assistant machine, so it needs no extra libraries and no cloud. It only overrides the rules when it is at least 60 % sure and never over a confident personal signature. A bad or missing file is ignored. The model can only name appliances that exist in the library (seed or personal signatures).

## Limits (be honest about them)

- Loads below roughly 80 W are not separable. Overlapping loads can be mistaken for one.
- A three-phase load whose phases switch off several seconds apart can be reported as separate single-phase cycles.
- Heaters that cycle under thermostat control look like many short events.

## Shared library (design, **not implemented**)

Goal: users who opt in help a common library of appliance profiles (for example "Harvia sauna heater, model X, 3-phase 2 x 3 kW") and receive the same in return.

What would be shared (per appliance, only after the user has named it and confirmed):

| Field | Example | Notes |
| --- | --- | --- |
| `category`, `brand`, `model` | sauna / Harvia / "M3" | chosen from a catalog or typed; the user confirms |
| `phases`, `voltage_class` | 3, 230/400 | no phase letters |
| `power_w`, `power_var` | 6000, 150 | rounded to 5 % steps |
| `duration` profile | 20-180 min | histogram buckets |
| `shape` | "3 steps" | coarse step shape only |
| `country` | FI | coarse region only |
| `n` | 14 | number of observations |

Never shared: timestamps, time of day, weekday, household or device ids, IP address, free text, the aggregate consumption, the list of other appliances, or anything about when the home is empty.

Safeguards: explicit opt-in per household with a preview of exactly what would be sent; upload with a random install id that rotates; the server only publishes a profile when several independent households contributed (k-anonymity, for example k >= 5) and uses medians so single homes cannot be recognised; the library is downloaded as a whole file and matched locally, so the server never learns what a given home has; the user can withdraw and ask for deletion.

Starting data, all openly licensed, to bootstrap generic profiles before any community data exists (check each licence and cite it before use):

- SmartNIALMeter (Switzerland, 20 homes, three-phase, heat pumps, EV chargers, stoves; CC BY).
- DARCK (Germany, one apartment, 1 Hz, kitchen appliances; CC BY 4.0).
- REFIT and UK-DALE (UK, long-term appliance-level data), Plegma (Greece, 13 homes).
- Manufacturer data sheets for rated power (for example sauna heaters).

## Naming events from a dashboard (1.8.0)

Pick the event in *Event To Name*, check or write the name in *Appliance Name*, choose a *Category* and press *Name Event* (or *Ignore Event*). The ready-made dashboard shows these on the *Appliances* tab. Give the same name to the same appliance even if the power differs.


## Knowledge is data, not code

What the learning knows about appliances in general lives in two data files that ship with the
integration. Adding knowledge means adding a row there; the code only has general rules that read them.
Your own appliances (the names you give) stay in your own database and are never part of these files.

**`nilm/library/seed.json`: kinds of appliances.** One row per kind (kettle, sauna heater, dishwasher
heating step ...) with its power, phases and duration range from published sources, and:

| Field | Meaning |
|---|---|
| `kind` | Which household appliance it is (`sauna`, `ev`, `dishwasher` ...). A kind the household says it does not have is never guessed. |
| `elements` | `true`: equal heating elements, one per phase, that a thermostat may switch one at a time. While the appliance is running, a pulse of one element's power on one or two phases is the same appliance. |
| `hours` | Added to the score by the time of day the event started, e.g. `{"night": 0.12}` (night is 22-06). A dishwasher on a timer runs at night; an oven does not. |

**`nilm/library/models.json`: known models.** One row per brand and model, with the facts from the
manufacturer's documentation (`power_w`, `phases`, `element_w`, `elements`), where they come from
(`src`). When a user writes that
model under *Configure → Household → Brand and model*, the model gets its own narrow starting signature
(8 % tolerance instead of the kind's 35 %).

**`nilm/library/words.json`: how a free description is understood.** Words for kinds of appliances, the time of day and durations in Swedish, Finnish and English. A description the user wrote under *Configure → Tell about an appliance* that names a kind becomes a starting signature under the user's own name. Descriptions come back in `export_cycles` (`described`, with `understood_as`): a description that was not understood shows which words are missing here.

**Adding a model.**

1. The brand and model a user typed, and whether the catalogue knew it, are in the answer of
   `export_cycles` (`household.models`, `household.known_models`), together with the runs learned in
   that home.
2. Look the model up in the manufacturer's own documentation (manual, data sheet, spare parts list).
   Every row needs a `src`. Do not add a row from a measurement alone, and do not copy figures from
   a shop page when the manual says otherwise.
3. Compare with the measurement when there is one (power, phases, pulses). If the two disagree, keep
   the manual's figures. Measurements stay out of the catalogue: it is public, and a measurement
   describes one home.
4. Add the row to `models.json` and a test line in `tests/test_evidence_and_household.py`. No other
   code changes.

## What can be shared between users

Only the brand, the model and the type of an appliance, for example *Harvia, Kivi PI70, electric sauna heater*. Never the user's own name for an appliance, the free text, rooms, times or readings. The action `cozify_han.export_shared` returns exactly that list for a Cozify HAN. Only brands and models that the shipped catalogue (`nilm/library/models.json`) knows are listed, in the catalogue's own spelling, so typed text can not carry anything private along; typed models the catalogue does not know are only counted (`not_in_catalogue`). A model that is missing from the catalogue is added to the catalogue from the manufacturer's documentation, not from a user's text.


The full design for the shared library (pull, contribute, aggregation, legal point, build steps) is in [LIBRARY_SHARING.md](LIBRARY_SHARING.md).
