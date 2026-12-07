# Release notes

Each version starts with a short summary and the answer to "Do I need to do anything?". Technical details follow for those who want them.

## 1.1.1-rc4 – 2026-12-07

Everything in 1.1.1-rc3, with new brand images: the Cozify power mark with a meter badge, in light and dark versions, and the Cozify logo. They show in **Settings → Devices & services** and in the Marketplace.

**Do I need to do anything?** No.

<details>
<summary>Technical details</summary>

- `brand/`: `icon`, `dark_icon`, `logo` and `dark_logo`, each with an `@2x`, built from Cozify's own vector icons.
- Tests: the refused-unload test stops the coordinator, so older Home Assistant releases find no lingering timer.

</details>

## 1.1.1-rc3 – 2026-12-07

Everything in 1.1.1-rc2, plus the Silver level of the Home Assistant integration quality scale: quieter and clearer when the HAN cannot be reached, clear errors from actions, and every setting described in the README.

**Do I need to do anything?** No. Entity ids, names, history, automations and the dashboard stay as they are.

<details>
<summary>Technical details</summary>

- When the HAN stops answering, one line is logged, and one when it is back (also when the live stream brings it back), instead of an error on every failed poll.
- `label_cycle` and `ignore_cycle` with an unknown event id fail with an error instead of doing nothing.
- The *Data Source* sensor is unavailable while the HAN is, like the other entities.
- The device page shows the hardware version (meter maker, type and fuse).
- Unloading the integration unloads its entities before it stops appliance learning.
- Fixed: the timer that closes an appliance picked for a change ran outside Home Assistant's event loop.
- README: every setup field and every option.

</details>

## 1.1.1-rc2 – 2026-12-07

Everything in 1.1.1-rc1, plus groundwork for the Home Assistant integration quality scale (Bronze): the integration now names its entities the way Home Assistant recommends, keeps its state where Home Assistant expects it and has its actions registered once. Nothing changes in how it works.

**Do I need to do anything?** No. Entity ids, history, automations and the dashboard stay as they are. Two names can look different: if you have renamed the Cozify HAN device, its entities' names now start with your device name; and appliance entities (appliance learning) are named "Cozify HAN Sauna" instead of "Sauna". Names you have given entities yourself are kept.

<details>
<summary>Technical details</summary>

- Entities set `has_entity_name`; the name is the device name plus the entity's own name.
- Per-entry state lives in `entry.runtime_data`; the actions are registered in `async_setup`.
- `quality_scale.yaml` lists every rule of the quality scale and its state.
- The full tests run on Home Assistant 2026.7–2026.12.

</details>

## 1.1.1-rc1 – 2026-12-07

You choose the language of the entity names: **English** or **Home Assistant's language**. Finnish, Swedish and English are supported; with any other language the names are in English. In 1.1.0 the names always followed the language of Home Assistant, although the release notes said that names stay as they are.

**Do I need to do anything?** No. Update and restart Home Assistant: if you added the HAN before this version, the names are English again, as before 1.1.0. To change the choice, open **Configure → General → Entity names**; no reinstall is needed. A HAN added from this version on follows Home Assistant's language. Entity ids, history, automations and the dashboard stay as they are either way, and names you have given entities yourself are kept.

<details>
<summary>Technical details</summary>

- New option `entity_names` (`english` or `language`) under *Configure → General*.
- The config entry moves to minor version 2; an entry made before it gets `entity_names: english` (an option already set is kept).

</details>

## 1.1.0 – 2026-12-07

The biggest update since the first release. Readings now arrive as a live stream the moment the Cozify HAN sends them, Home Assistant finds the HAN on the network by itself, and a new sensor shows the electricity price the HAN is using. The integration asks much less of the device. New, experimental and off by default: the integration can learn to recognise your appliances from the meter readings alone, entirely locally. A ready-made dashboard shows all of this in a few clicks. And a new guided setting, *Price and tariffs*, turns the HAN's energy price into the price you really pay (margin, transfer tariff, tax, monthly fees) and the cost of today and this month.

**Do I need to do anything?** No, if your Home Assistant is 2026.7 or newer (older versions keep 1.0.14). Update and restart Home Assistant: your sensors, their names, their history and the Energy dashboard stay as they are. To see the real price and cost, open **Configure → Price and tariffs** and fill in your contract (four short steps; until then the new price sensors show the HAN's own price). To try appliance learning, open the integration's **Configure** and switch on *Appliance learning*. To get the dashboard, go to **Settings → Dashboards → Add dashboard → Cozify HAN**.

### What's new

**Live readings (Server-Sent Events).** The HAN pushes each meter reading (about every 10 seconds) over one open connection (`GET /sse`) instead of Home Assistant asking for it again and again. Readings arrive as soon as the meter sends them. If the stream stops or the firmware does not have it, the integration falls back to polling within one update interval, and goes back to the stream as soon as it answers again. A new diagnostic sensor, *Data Source*, shows which one is in use. The stream can be switched off under **Configure**.

**Finds the HAN by itself.** The HAN appears under *Discovered* in **Settings → Devices & services** (mDNS and DHCP) and is added with one tap, without typing an IP address. If the HAN gets a new address, the integration follows it.

**Electricity price sensor.** `sensor.cozify_han_current_electricity_price` shows the price the HAN is currently using, the spot price when spot pricing is on, with all known 15-minute price slots as an attribute (for charts and automations).

**The price you really pay, and what it costs.** *Price and tariffs* in **Configure** is a four-step guide: the seller's margin on the spot price, contract and transfer monthly fees and electricity tax, then the kind of transfer tariff (flat, day and night, or seasonal with a winter day) with only the fields that kind needs, then how many cheap hours a day count and where the price colours change. Decimals can be written with a comma or a point. From that the integration provides *Total Electricity Price* (c/kWh with the parts as attributes), *Electricity Cost Today* and *This Month* (the import counter times the price at the moment of use, monthly fees spread over the days), the *Cheapest Period Start* and a *Cheap Electricity Now* sensor for automations. The margin is added to the spot price only; a fixed contract price is used as it is.

**Lighter on the device.** Device status and settings are read every 5 minutes instead of on every update, so each poll is one request instead of four.

**Appliance learning (experimental, off by default).** The integration watches the power steps on each phase and learns what turns on and off in the house: sauna, washing machine, dishwasher, heat pump, EV charging and so on.

- A built-in starter library, built from published Finnish and research sources, makes the first guesses; your own names are learned per power level and take over.
- Unknown events are named from a dashboard, one question at a time: when it happened, how many kW, how long it ran and, if a device changed at the same moment, what it probably was; then *Name it*, *Not now* or *Ignore*. Every named appliance gets its own on/off entity (for example `binary_sensor.cozify_han_sauna`) with today's energy.
- It uses what Home Assistant already knows: plugs and EV chargers that measure their own power are subtracted from the HAN readings once their phases are learned, and switches, heat pumps and temperatures (a sauna warming up) become hints that learn to name events.
- *Learn from history* finds events in the readings Home Assistant has already recorded, so there is something to name from the first day.
- Devices that measure their own power become appliances by themselves once the meter is seen to follow them: an EV charger or a smart plug shows its power, energy and cost today, read from the recorded history after a restart. When a car and its charger both report the charging, it is counted once, as the charger (the car's own sensor also shows charging elsewhere). Appliances recognised at least five times in 30 days get a card too.
- *Where the electricity went today* splits today's consumption into the appliances and the part not identified yet (a sankey chart when the `sankey-chart` card is installed, glowing bars otherwise).
- Only devices that the meter actually answers are used as hints: a device in another building, or one with no load behind it, is left out automatically; rooms of other buildings can also be excluded under *Configure*. Temperature sensors of fridges, freezers and the sauna suggest their own name.
- Appliances are told apart by the shape of their start (phase split, rise time, reactive power) and by their rhythm, not only by power; the steps of a wash or dish program count as one run.
- What is always on is shown as its own part, with a table of the last 7 days and this month per appliance. Recognised guesses are marked with "?" and can be confirmed, renamed, merged or removed from the dashboard. Unknown events are named with one tap on a suggested name.
- **Houses**: each HAN has a name and its own rooms (*Configure → House and rooms*); with several HANs the dashboard has one tab per house and a repair issue lists rooms that belong to no meter. Names of recognised appliances follow Home Assistant's language (sv, fi, en).
- A temperature that follows one kind of run names it: a fridge with a sensor inside is found from its compressor runs over the last days (no model needed).
- Everything stays in your Home Assistant. Nothing is sent anywhere.

**Ready-made dashboard.** A dashboard that finds the meter's entities itself and follows the integration's updates. At the very top, the appliances that are running and a warning if the meter or the live stream stops. The normal layout is for everyday use: power, price, the busiest phase against the main fuse, phase gauges, price and power today, consumption per day and the recognised appliances as compact tiles. Switch on *Advanced* for the Technology and Diagnostics tabs: glass panels with status dots, and a *Needs attention* panel that glows red or green. In English, Finnish and Swedish, with glowing cards when `button-card` is installed; built-in cards otherwise.

**English, Swedish and Finnish.** English is the default; with Home Assistant in Swedish or Finnish the pages, the entity names and the dashboard are in that language. Entity ids are the same in every language.

**Support.** Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development.

**A Cost tab on the dashboard.** One row of buttons picks the period (today, the last 24 hours, the last 7 days, this month, this year); the total cost, the electricity used and the charts follow it. New sensors give cost and electricity used for those periods.

**Report a problem.** *Configure → Report a problem* prepares a finished mail to support@cozify.fi: you choose what it is about and write what happened, and the data needed to find the fault is already in the mail. Home Assistant sends nothing. Your own mail app sends it, and you see everything in it first. Serial number, network addresses, Wi-Fi name, keys and the names of rooms are never included.

**In your language.** Setup and options in English, Finnish and Swedish.

### Upgrading from 1.0.14

- Same integration domain (`cozify_han`), device, entity unique ids and names: nothing is renamed and no history is lost. The deprecated power sensors announced in 1.0.14 are still there.
- New entities for everyone: *Current Electricity Price*, *Data Source* (diagnostic) and the price and cost sensors (*Total Electricity Price*, *Total Electricity Price Per kWh*, *Electricity Cost Today*, *Electricity Cost This Month*, *Cheapest Period Start*, *Cheap Electricity Now*, and *Current Tariff* for day/night and seasonal tariffs). The appliance entities only appear when appliance learning is switched on.
- Firmware without `/sse` keeps being polled as before; the integration checks for the stream again every 15 minutes.
- Existing entries get the HAN's serial number as their unique id at the first start, so discovery recognises them and does not offer them again.

### Known limitations of appliance learning (experimental)

- It runs for one Cozify HAN at a time: with several HANs, the one added first that has it on learns and the others keep it off (a warning in the log). Each HAN keeps its own database, so moving the learning to another HAN loses nothing.
- Its local database is not trimmed yet and is kept when the integration is removed (`.storage/cozify_han_appliances_<entry id>.db`; delete it by hand to start over).
- *Learn from history* and the first start of the day read a lot of recorded data on a busy installation; Home Assistant can be slow for a moment while it runs.

### Quality

- Automated tests (pytest-homeassistant-custom-component) run on every change on GitHub, together with hassfest and the Marketplace (HACS action) validation, including a check that every entity from 1.0.14 keeps its unique id, entity id and name.

<details>
<summary>Technical details</summary>

**Communication with the HAN** (all local HTTP, no cloud):

- `GET /sse` with `Accept: text/event-stream`: `HAN_METER_MESSAGE` (readings), `HAN_STATE_MESSAGE` and `HAN_CONFIG_MESSAGE`. Reconnects with backoff from 5 s to 5 min; the backoff restarts after a session that delivered data. A stream that stays open but stops sending is closed after 30 s (three missed messages). A 404 is checked again every 15 minutes.
- `GET /meter` on every poll (default every 5 s) while the stream is not delivering; postponed while it is.
- `GET /han`, `/configuration` and `/meter/id` at most every 5 minutes; `/prices` at most once a minute. If a refresh fails, the last good data is kept.
- Discovery: mDNS `_http._tcp.local.` with instance name `cozify-han-*`, and DHCP host name `cozify-han-*`. The serial number from `/han` (MAC address as fallback) is the config entry's unique id.

**New entities**

- `Current Electricity Price` (minor currency unit per kWh, from the HAN's currency). Attributes: `prices` (`[[start_ms, price], ...]`, not recorded), `currency`, `spot_pricing`.
- `Data Source` (diagnostic): `sse` or `polling`; attributes `stream_status`, `stream_messages`, `last_stream_message`, `last_error`, `reconnects`.
- With appliance learning on: `Unknown Appliance Events`, `Last Appliance Event`, `Active Appliances`, `Consumption Today` (kWh, with `known_kwh`, `unknown_kwh` and `appliances`), `Appliance Learning Status` (diagnostic), one `binary_sensor` (device class `running`) per appliance (named, measured or recognised; attributes `source`, `power_w`, `energy_today_kwh`, `cost_today`), and for naming from a dashboard `select` *Event To Name* (picked automatically, one event at a time), `text` *Appliance Name*, `select` *Appliance Category*, `button` *Name Event*, *Skip Event*, *Ignore Event* and *Suggested Name 1–3*; for corrections `select` *Appliance To Change*, `text` *New Appliance Name*, `button` *Rename*, *Confirm* and *Remove Appliance*; and the sensor `Always On Power`.

**Price and cost** (`pricing.py`, `price_entities.py`): options `price_margin`, `fee_energy_month`, `electricity_tax`, `fee_transfer_month` (all c/kWh or currency per month, VAT included), `transfer_type` (`flat`, `day_night`, `season`), `transfer_price`, `transfer_price_other`, `transfer_day_start`, `transfer_day_end`, `transfer_winter_start`, `transfer_winter_end` (day.month), `cheap_hours`, `price_low`, `price_high`. Winter day means the winter season, Monday to Saturday, in the daytime hours; Sunday and the rest of the time use the other price. The cost sensors integrate the import counter times the total price at that moment (steps above 100 kWh are discarded as glitches) and restore their value after a restart. The settings are collected over the steps `pricing` → `tariff` (menu) → `tariff_flat` / `tariff_day_night` / `tariff_season` → `limits` and saved at the end.

**Options** (**Configure**): `update_interval` (s), `prefer_sse` (default on), `appliance_learning` (default off), `appliance_mask_entities`, `appliance_context_entities`, `appliance_auto_hints` (default on), `appliance_areas` (the rooms of this meter), `appliance_exclude_entities`. Only an options change reloads the integration.

**Services**: `cozify_han.label_cycle`, `cozify_han.ignore_cycle`, `cozify_han.learn_from_history` (`days` 1–30).

**Events**: `cozify_han_unknown_appliance` (with a `suggestion` when a hint matched) and `cozify_han_appliance_detected`.

**Appliance learning, in short**: per-phase step detection (80 W threshold) pairs on and off steps into cycles (a pulse shorter than three readings is closed on its return to the level); cycles are matched to signatures (power and its split over the phases, rise time, duration, reactive power). Personal signatures are kept per name and power level. Followed devices: sensors of device class `power` and `temperature`, and `switch`, `fan`, `water_heater` and `climate` entities (at most 400), excluding estimate and sum platforms, other integrations showing a Cozify HAN, and the computer's own sensors. A power sensor that matches the HAN itself is recognised and never subtracted. A followed device with at least 30 changes in 30 days of which fewer than 8 % had a power event on the meter within 15 seconds is not used as a hint (checked every 10 minutes). Phase shares of metered devices are learned by regression of minute averages, only from minutes where one load changed (at least six observations). Measured devices get a role from their integration (`charger` or `vehicle`); of two devices that report the same load, the charger is subtracted and shown. Data is stored in `.storage/cozify_han_appliances_<entry id>.db` (SQLite, one per HAN). Evidence before score: a measured charger is never guessed from a step, a sauna is named only when its temperature shows it warm or warming, a user's signature wins over a starter match, and above 3 kW starter matches of different kinds leave the event unknown. *Configure → Household* asks for the heating and the big appliances; starter signatures of what the home does not have are skipped. The stored appliance events can be read out with the service `cozify_han.export_cycles` (answer only; it contains the names given to appliances). An optional trained model (`cozify_han_appliance_model.json` in the config folder) can be made with `tools/export_cycles.py` and `tools/train.py`. Limits: loads below about 80 W cannot be told apart; thermostat-controlled loads give many short cycles. See `docs/APPLIANCE_LEARNING.md`.

**Dashboard**: a dashboard strategy (`custom:cozify-han`) served by the integration from `/cozify_han/cozify-han-strategy.js`; Home Assistant 2026.5 and later list it under *Community dashboards*. Options: `advanced`, `luxury`, `language` (`sv`, `fi`, `en`), `entry_id`. It finds the entities with the websocket command `cozify_han/dashboard`, so renamed entities keep working.

**Starter library sources**: Sähköteho-opas 2019, Helen consumption figures, Kelly & Knottenbelt 2015 (arXiv:2010.16050), nilm_metadata (Apache 2.0). See `docs/SEED_SOURCES.md`.

</details>

## 1.0.14 – 2026-04-25

Power sensors split into import and export (see the note in the README). Earlier versions: see the [releases](https://github.com/cozify/han-home-assistant/releases).
