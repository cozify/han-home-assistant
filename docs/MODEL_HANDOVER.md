# Handover: training a model for Cozify HAN appliance learning

Written 2026-12-06 for a new chat that starts creating and training the model. It describes what
the integration does today without a model, what data exists, where a model plugs in, and what
is still open. Repository: https://github.com/cozify/han-home-assistant (dev, version 1.16.1).
Production copy: pull request #12 on cozify/han-home-assistant (built with `tools/make_production.py`).

## Working rules

- Talk to the user in Swedish; code, comments and release notes in English. Write "Cozify HAN".
- Push to GitHub only when the user says so. Never restart Home Assistant or reload integrations
  without asking, unless the request itself asks for that flow.
- The model is trained on the user's Mac. Only a small trained model runs on the Home Assistant
  Raspberry Pi 4 (8 GB). No external AI token costs at run time, nothing leaves the home.
- Every version: `manifest.json` version, an entry in `CHANGELOG.md` (short summary, "Do I need
  to do anything?", technical details), tests green (`python -m pytest tests`, 123 tests).

## What exists today (no model needed)

Code: `custom_components/cozify_han/`, the learning part in `nilm/` and `nilm_runtime.py`.

| Step | Where | What it does |
|---|---|---|
| Step detection | `nilm/detector.py` | On and off steps per phase from the HAN readings (about every 10 s, threshold 80 W) |
| Cycles | `nilm/engine.py` | Pairs an on-step with its off-step into a cycle: start, end, power per phase, reactive power per phase, rise time |
| Matching | `nilm/signatures.py` | Score against signatures: phases, total power, duration, and for the user's own appliances the phase split, rise time and reactive/active ratio |
| Starter library | `nilm/library/seed.json` | 16 typical appliances (names in sv, fi, en), from published sources (`docs/SEED_SOURCES.md`) |
| Personal signatures | `nilm/store.py` (`personal`) | One per appliance and power level, learned from the cycles the user named |
| Measured devices | `nilm/meters.py` | Devices with their own power sensor: phase shares by regression, subtraction from the readings, car and charger counted once, standby versus running |
| Hints | `nilm/engine.py`, `nilm/meters.py` | A switch, climate device or temperature trend close to a cycle; only devices the meter actually answers |
| Temperature series | `nilm/series.py` | A temperature that follows one kind of run names it; fridges and freezers are found from their own temperature and the house's power |
| Rhythm and programs | `nilm_runtime.py` | A run longer than the appliance ever runs is not it; steps of a wash or dish program are one run |

Storage: SQLite at `/config/.storage/cozify_han_appliances.db`. Tables: `cycles` (every
cycle with `label`, `label_src`, `status`), `personal`, `context`, `assoc`, `meters`, `daily`,
`usage`, `rejected`, `peaks`, `series`.

`label_src` tells how a cycle got its name: `user` (confirmed by the user: the only ground
truth), `auto:personal`, `auto:seed`, `auto:model`, `auto:hint`, `auto:series`, `metered`,
`context` (a suggestion only), `mask`.

## Where a model plugs in today

- Since 1.17.0 the service `cozify_han.export_cycles` returns every stored cycle (all label
  sources) as its answer, so no file has to be copied from the Pi.
- `tools/export_cycles.py <db> > cycles.csv` exports the cycles; `tools/train.py cycles.csv -o
  model.json` trains a scikit-learn random forest and writes a small JSON file.
- `nilm/model.py` runs that file in pure Python on the Pi. Put it in the Home Assistant config
  folder as `cozify_han_appliance_model.json`; it is loaded at start (`model_loaded` in the
  learning status sensor).
- Features (`nilm/features.py`): `total_w`, `log_total_w`, `n_phases`, `top_share`, `q_ratio`,
  `rise_s`, `log_dur_s`. Training uses only rows with a human-confirmed label.
- No model has been trained yet. On the user's installation there were 4 user-labelled cycles
  on 2026-12-06 (sauna, wallbox), about 280 automatically named and about 200 unknown.

## What a model could add (ideas, not decided)

1. **Classifying a cycle from its shape.** The current random forest does this. It needs many
   confirmed labels per appliance; today there are far too few. Open datasets could help
   (SmartNIALMeter, DARCK and others: check the licence and cite), but they are single-phase
   or sampled differently, so conversion to the cycle format is needed.
2. **Sequences instead of single cycles.** A wash program, a heat pump's defrost or a
   thermostat's rhythm is a sequence of steps. A small sequence model over the last N cycles
   (power, phases, gap, duration) could name programs and tell a sauna from a charger by its
   rhythm. Today this is done with fixed rules.
3. **Disaggregation without steps.** Small loads (a fridge at 100 W) drown among the steps.
   A model over the 5-minute series could estimate them; today only fridges and freezers with
   a temperature sensor are found, from the temperature.
4. **A small language model** is not needed for the signal work. It could help at the edges:
   proposing an appliance name from device names and rooms, explaining a guess in plain words,
   or answering "what used the most yesterday?" from the stored usage table.

The user called it "den lilla optimerade språkmodellen". Clarify early with the user whether
the goal is 1–3 (a signal model), 4 (a language model), or both.

## The user's installation (for testing)

- Home Assistant OS on a Raspberry Pi 4, at https://ha.absolutely.fi. One HAN added: Laxvägen,
  serial A01-0638, three phases, 35 A fuse. Two more HANs are discovered but not added.
- Loads: two Wallbox chargers (Left: Polestar, Right: Cupra) that share 3x16 A, a three-phase
  sauna heater ("Bastun", same thing as "Bastuaggregat"), four Panasonic heat pumps, a fridge
  with a Ruuvi tag inside (`sensor.kitchen_fridge_ruuvi_temperature`), Shelly plugs.
- Rosebo and Grönbo are other buildings in the same Home Assistant and are excluded by area.
- Dashboards for testing: `/han-standard` (the integration's own dashboard strategy).
- History: the HAN phase powers are recorded, so `learn_from_history` (service) and the
  5-minute statistics give training material going back days to weeks.

## Open items in the integration (2026-12-06)

- The shared, anonymised appliance library is only designed, not built (no solution yet that
  costs Cozify nothing).
- Appliance buttons on the dashboard (name, rename, confirm, remove) are tested automatically
  but were not pressed on the real installation.
- Several houses on one dashboard are tested in a harness only.
- Heating appliances seen in a temperature (water heater, floor heating) use the series
  matching in `nilm/series.py`; on the real installation it found nothing yet.
- Hours before the price sensor existed have no cost in the week and month views.
