<!-- ha-marketplace:exclude-start -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/cozify_han/brand/dark_logo@2x.png">
    <img src="custom_components/cozify_han/brand/logo@2x.png" alt="Cozify" width="280">
  </picture>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=cozify&repository=han-home-assistant&category=integration"><img src="https://my.home-assistant.io/badges/marketplace_repository.svg" alt="Open your Home Assistant instance and open this repository in the Marketplace."></a>
</p>

<p align="center">
  <a href="https://github.com/cozify/han-home-assistant/releases/latest"><img src="https://img.shields.io/github/v/release/cozify/han-home-assistant?label=release" alt="Latest release"></a>
  <a href="https://github.com/cozify/han-home-assistant/releases"><img src="https://img.shields.io/github/v/release/cozify/han-home-assistant?include_prereleases&label=pre-release" alt="Latest pre-release"></a>
  <a href="https://github.com/cozify/han-home-assistant/releases"><img src="https://img.shields.io/github/downloads/cozify/han-home-assistant/total?label=downloads" alt="Downloads, all releases"></a>
  <a href="https://github.com/cozify/han-home-assistant/releases/latest"><img src="https://img.shields.io/github/downloads/cozify/han-home-assistant/latest/total?label=downloads%40latest" alt="Downloads, latest release"></a>
  <a href="https://github.com/cozify/han-home-assistant/actions/workflows/validate.yml"><img src="https://github.com/cozify/han-home-assistant/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/cozify/han-home-assistant/actions/workflows/tests.yml"><img src="https://github.com/cozify/han-home-assistant/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/cozify/han-home-assistant/blob/main/LICENSE"><img src="https://img.shields.io/github/license/cozify/han-home-assistant" alt="License"></a>
</p>
<!-- ha-marketplace:exclude-end -->

# Cozify HAN for Home Assistant

Custom integration for Home Assistant that reads real-time energy data from the Cozify HAN (HAN/P1 meter reader) on your local network. The full Cozify HAN API is documented at <https://cozify.github.io/han-firmware/han-1.0.html>; with it you can build other integrations and solutions, also without Home Assistant. The HAN also has its own local user interface at `http://<HAN address>/ui`.

The Cozify HAN is available at <https://www.cozify.fi/products/cozify-han>.

If you find this integration useful, we would be grateful if you could add a star ⭐ at <https://github.com/cozify/han-home-assistant>.

> **Support.** Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development. Problems can be reported as an issue on GitHub; pull requests are welcome. What changed in each version is in the [releases](https://github.com/cozify/han-home-assistant/releases).

**Languages.** English is the default. With Home Assistant set to Swedish or Finnish, the setup and option pages, the repair notices, the entity names and the dashboard are in that language (the dashboard follows the language of the user who looks at it). Entity ids are the same in every language.

## Features

- **Real-time Power:** Total and phase-specific (L1, L2, L3) power consumption.
- **Voltage & Current:** Per-phase monitoring.
- **Reactive Power:** Support for reactive power monitoring (VAr).
- **Energy Statistics:** Total imported and exported energy for Home Assistant Energy Dashboard.
- **Live readings:** Readings arrive as a live stream (Server-Sent Events) the moment the HAN sends them, with polling as an automatic fallback.
- **Automatic discovery:** Home Assistant finds the Cozify HAN on your network and follows it if its IP address changes. The HAN is recognised by its own unique identifier (the `uuid` it reports at `http://<address>/han`), however it was found or added.
- **Electricity Price:** The price currently in use by the HAN (the spot price when spot pricing is enabled on the device), including the known price slots.
- **Price and cost:** The price you really pay (spot margin, transfer tariff, tax, monthly fees), the cost of today and this month, and a *Cheap Electricity Now* sensor. Set up under **Configure → Price and tariffs**.
- **Ready-made dashboard:** Power, price, phases, consumption and recognised appliances in a few clicks.
- **Appliance learning (experimental):** Recognises appliances such as the sauna, washing machine or EV charging from the meter readings, locally. Off by default.

## Requirements

- Home Assistant 2026.7 or later; the two latest releases are supported.
- A Cozify HAN on the same network as Home Assistant. No Cozify account is needed: the integration talks to the HAN directly.

## Installation

### Step 1: Install from the Marketplace

Cozify HAN is in the Home Assistant Marketplace (Home Assistant 2026.11 or later). On older versions, install it from HACS.

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=cozify&repository=han-home-assistant&category=integration)

1. Go to **Settings → Marketplace** and search for **Cozify HAN**.
2. Open the result and select **Install**, check the version and select **Install** again.
<!-- ha-marketplace:exclude-end -->
3. Restart Home Assistant if Settings → Repairs asks for it.

To try a release candidate before it is released, enable the **Pre-release** switch of the repository under **Settings → Devices & services → Marketplace** (the entity is disabled by default).

### Step 2: Add the integration

1. Go to **Settings → Devices & services**.
2. Under *Discovered*, click **Add** on "Cozify HAN" and confirm.
3. If it does not show up, select **Add integration**, search for **Cozify HAN**, enter the IP address of the HAN (e.g. 192.0.2.10) and select **Submit**.

What setup asks:

| Field | What it is |
|---|---|
| **IP address** | Only when the HAN was not discovered: the address of the HAN on your network. Your router's list of connected devices shows it (the HAN's name starts with `cozify-han-`). |
| **Name of this place (optional)** | A name such as Home or Cottage. Empty: `Cozify HAN (<address>)`. |
| **Learn which appliances use the electricity (local, experimental)** | Switches on appliance learning (see below). Off by default. |
| **How the home is heated** | District heating, direct electric heating, heat pump, or other (wood, oil, gas). Optional; it keeps the learning from suggesting what the home cannot have. |
| **What the home has** | The big appliances: electric car, sauna, air source heat pump, water heater, floor heating, engine heater, dishwasher, washing machine, tumble dryer. Optional. |
| **Brand and model (optional)** | Asked only for the appliances ticked above, for example "Harvia Kivi PI70". A model the integration knows gets an exact starting point. |

Everything except the address can be left empty and changed later under **Configure** (see [Options](#options)).

## Removing

Settings → Devices & services → **Cozify HAN** → ⋮ → **Delete**. Then remove it from the Marketplace
(Settings → Marketplace → Cozify HAN → ⋮ → **Remove**) and restart Home Assistant. Nothing is changed on
the device. Appliance learning keeps its database in Home Assistant's configuration folder
(`.storage/cozify_han_appliances_*.db`); delete that file too if you do not want to keep what it learned.

## Options

**Settings → Devices & services → Cozify HAN → Configure** opens a menu. Each page changes only its own settings.

**Integration**

| Option | Default | What it does |
|---|---|---|
| **Update interval (s)** | 5 | How often the meter is read when there is no live stream, 5 to 60 seconds. |
| **Live stream (SSE) when the HAN supports it, polling as fallback (experimental)** | on | Readings pushed by the HAN over `GET /sse`. Without `/sse`, or when the stream stops, the integration polls. |
| **Entity names** | Home Assistant's language | *English* or *Home Assistant's language* for the names of the sensors and other entities. Entity ids stay the same. A HAN set up before this option existed keeps English until it is changed here. |
| **Appliance learning (experimental)** | off | Recognises appliances from the meter readings, locally. |
| **Known loads to mask (e.g. EV charger status)** | none | Entities that tell when a known load, such as an EV charger, is running (a charging state); power steps while it runs are left out of the learning. |
| **Devices that give hints (switches, plugs, sensors)** | none | Entities whose changes help to name the events that happen at the same time. |
| **Use devices around the house automatically (switches, plugs, chargers, heat pumps, temperatures)** | on | Power sensors are subtracted from the readings and name events directly; switches, heat pumps and temperatures become hints. |
| **Devices to leave out** | none | Entities the automatic hints must not use, for example a second whole-house meter. |
| **Your own AI service (optional)** | none | An AI Task entity that helps to understand the appliances you describe. Only the words you write about an appliance are sent to it. Empty: everything stays local. |

**Alarms** (also on the dashboard's Settings tab)

| Option | Default | What it does |
|---|---|---|
| **Warn at this share of the main fuse (%)** | 90 | Both alarms warn from this share of their limit (a phase current against the main fuse, the average power against the effect tariff limit) and alarm at the limit. |
| **Effect tariff alarm limit (kW, 0 = the highest value this month)** | 8 | The effect tariff alarm is on when the average power of the periods below, projected to the end of the running quarter hour, reaches this. |
| **Number of 15-minute periods in a row (4 = 60 minutes)** | 4 | How many adjacent 15-minute periods are averaged, 1 to 8. |

**Price and tariffs** (four short pages). Amounts include VAT; decimals can be written with a comma or a point; leave 0 for what does not apply.

| Option | Default | What it does |
|---|---|---|
| **Seller's margin on the spot price (c/kWh)** | 0 | Added to every spot price; not used with a fixed price. |
| **Monthly fee of the electricity contract** | 0 | Per month, in the HAN's currency. |
| **Electricity tax (c/kWh)** | 0 | Added to every kWh. |
| **Monthly fee of the transfer** | 0 | Per month, in the HAN's currency. |
| Transfer tariff | Flat | **Flat: one price all the time**, **Day and night: two prices by the hours** or **Seasonal: winter day and other time** (winter day is Monday to Saturday in the daytime hours of the winter season). The next page asks only what the choice needs. |
| **Transfer price** / **Day price** / **Winter day price (c/kWh)** | 0 | The transfer price, or the day or winter day price. |
| **Night price** / **Other time price (c/kWh)** | 0 | The price for the rest of the time (day and night, seasonal). |
| **Daytime starts (hour)** / **Daytime ends (hour)** | 7 / 22 | The daytime hours, local time (day and night, seasonal). |
| **Winter season starts (day.month)** / **Winter season ends (day.month)** | 1.11 / 31.3 | The winter season, inclusive (seasonal). |
| **Cheap hours per day** | 6 | *Cheap Electricity Now* is on during this many of the day's cheapest hours (1 to 23). |
| **Price is low below (c/kWh)** / **Price is high from (c/kWh)** | 10 / 20 | The price colours of the dashboard; low must be below high. |

**House and rooms**

| Option | What it does |
|---|---|
| **Name of this place** | The name of this HAN's entry (Home, Cottage). |
| **Rooms measured by this meter** | The Home Assistant areas whose devices this meter measures. Empty: all rooms. Matters with several HANs; a room belongs to one meter. |
| **Test device: do not show as a house** | For a HAN on a test bench. |

**Household**: **How the home is heated**, **What the home has** and **Brand and model**, the same questions as at setup.

**Setup guide**: the setup questions again, starting with **Learn which appliances use the electricity (local, experimental)**, then the household.

**Tell about an appliance**: **Name**, **Brand and model** and **Description** in your own words. The learning uses what it understands to name the appliance. Writing the same name again changes the description; only the name removes it.

**Report a problem**: **What is it about?**, **When did it happen?**, **What happened?** and **Include the names of my appliances**. The next page gives a finished mail to Cozify support and a report file; nothing is sent from Home Assistant.

## Ready-made dashboard

**Settings → Dashboards → Add dashboard → Cozify HAN** (under *Community dashboards*). Its options are in the dashboard's raw configuration:

```yaml
strategy:
  type: custom:cozify-han
  advanced: false   # true adds the Technology and Diagnostics tabs
  luxury: true      # glowing cards when button-card (Marketplace) is installed
  language: en      # en, fi or sv; leave out to follow Home Assistant
```

The dashboard finds the meter's entities itself and follows the integration's updates; choose *Take control* only if you want to edit it by hand.

## Electricity price sensor

`sensor.cozify_han_current_electricity_price` shows the currently active price from the HAN `/prices` endpoint in minor currency units per kWh (for example c/kWh for EUR, öre/kWh for SEK). If spot pricing is enabled on the HAN this is the current spot price, otherwise it is the fixed price. The attribute `prices` holds all known price slots as `[[start_timestamp_ms, price], ...]`.

## Live readings

With firmware that supports it (1.0.1.17 and later), the HAN pushes its readings over `GET /sse` and the integration keeps that connection open. If the stream stops, it polls `/meter` as before and returns to the stream automatically. The diagnostic sensor *Data Source* shows `sse` or `polling`. The stream can be switched off under **Configure**.

## Appliance learning (experimental)

Switch on *Appliance learning* under **Configure**. The integration detects power steps per phase, groups them into appliance events and names them from a built-in starter library and from the names you give. Each named appliance gets its own on/off entity. Plugs and chargers that measure their own power, switches, heat pumps and temperatures in Home Assistant are used automatically to name events. *Learn from history* (service `cozify_han.learn_from_history`) finds events in the readings Home Assistant has already recorded. Everything stays local. See [docs/APPLIANCE_LEARNING.md](docs/APPLIANCE_LEARNING.md).

### Actions

These work only while appliance learning is on; otherwise they say so.

| Action | What it does |
|---|---|
| `cozify_han.label_cycle` | Names an appliance event: `cycle_id`, `name`, `category`. |
| `cozify_han.ignore_cycle` | Leaves an event out of the learning: `cycle_id`. |
| `cozify_han.learn_from_history` | Finds events in the readings Home Assistant has already recorded: `days`, optional `phase_entities` and `entry_id`. |
| `cozify_han.export_cycles` | Returns the learned events as a response, for checking or for a problem report: optional `days`, `offset`, `limit`. |

## Price and tariffs

Open **Configure → Price and tariffs** for a four-step guide: your amounts (seller's margin on the spot price, electricity tax, monthly fees), the kind of transfer tariff (flat, day and night, or seasonal), the prices for that tariff and the cheap hours. Decimals can be written with a comma or a point. The integration then provides `Total Electricity Price`, `Electricity Cost Today`, `Electricity Cost This Month`, `Cheapest Period Start` and `Cheap Electricity Now`. Until the guide is filled in they show the HAN's own price.

## Electricity Price Tracking (Example)

You can use the `sensor.cozify_han_power_import_total` sensor created by the integration to calculate the electricity price in real time. We recommend using the **Riemann sum integral** sensor to convert the instantaneous price (c/h) into cumulative consumption (c), which you can track with **Utility Meter** on a daily, weekly, and monthly basis.

## Automation - Blueprints

- Download via Home Automation Settings - Automation & scenes - Blueprints - Import Blueprint - "Enter the following address"

- Blueprint base for automation that warns when any phase exceeds the specified current limit. <https://github.com/cozify/han-home-assistant/blob/main/blueprints/overcurrent_notification.yaml>
- Blueprint base for automation that warns when any phase exceeds the specified power limit. <https://github.com/cozify/han-home-assistant/blob/main/blueprints/total_power_notification.yaml>

## About the Cozify HAN

Cozify HAN is a Nordic, Finnish key-flag product that brings real-time data from the electricity meter's HAN/P1 interface to the local network, cloud and smart systems. It is designed specifically for northern conditions, easy self-installation and extensive integration (RestAPI, MQTT and Modbus) for energy optimization, load management and automation.

### Key features

- Real-time measurement data: instantaneous power (W/kW), voltage (V), current (A) and cumulative consumption figures (kWh) per phase, all data coming from the HAN/P1 bus

- Supports Ethernet (RJ45) and WiFi connection; possibility to replace the original antenna with an RP-SMA external antenna for better range
- Built-in HTTP OpenAPI server (/meter), MQTT broadcast and Modbus (TCP) interfaces for B2B integrations
- Works with Android and iOS applications, OTA firmware updates ensure further development and security
- Designed to operate in Nordic conditions –40 °C … +60 °C and with the same IP rating as the electricity meter

### What the device offers to the user

- Accurate real-time visibility into electricity consumption and production

- Phase-specific load views make it easy to identify overload risks and balance loads
- Better opportunity to utilize hourly and quarter-hourly prices and real-time control in smart charging and heating
- Integrates with existing home automation platforms (e.g. Home Assistant) and energy management systems (EVCC.io, etc.). Integration possibilities are limitless via Modbus (TCP), MQTT and RestAPI interfaces. More interfaces in the future.

### Technical data

- Connections: RJ12 (HAN/P1), RJ45 (Ethernet), WiFi , USB‑C (additional power), RP-SMA (additional WiFi antenna)

- Interfaces: OpenAPI (HTTP, /meter), MQTT (JSON‑payload), Modbus TCP (registers)
- Operating environment: −40 °C … +60 °C; housing and connections according to electricity meter class

### Installation and commissioning

- Self-installation; placed next to the electricity meter and attached with e.g. double-sided tape

- If the meter is in a metal cabinet, an Ethernet connection or an external RP-SMA antenna is recommended to ensure a reliable connection.

## Troubleshooting

- **The HAN is not discovered:** Home Assistant and the HAN must be on the same network, and mDNS must pass between them. Add it by its IP address instead (your router's list of connected devices shows it; its name starts with `cozify-han-`).
- **Nothing answers at the address:** check that `http://<HAN address>/han` opens in a browser on the same network as Home Assistant.
- **Readings stop or the sensors are unavailable:** the diagnostic sensor *Data Source* shows `sse` or `polling` and the last stream error. Give the HAN a fixed address (a DHCP reservation in the router); if its address changes, discovery or adding it again updates it.
- **Report a problem:** *Configure → Report a problem* prepares a mail to Cozify support with what the integration knows. Read the mail and the report file before you send them; appliance names can be left out on the same page.
- Debug logging in `configuration.yaml`:
  ```yaml
  logger:
    default: warning
    logs:
      custom_components.cozify_han: debug
  ```

## Development, versions and releases

**Contributing.** This repository is the source. Fork `cozify/han-home-assistant`, make your change on
a branch of your fork and open a pull request against `main`. Keep the pull request to one topic,
include tests, and leave the version number alone: it is set when a release is made. Code is always
English; text that users see goes in the translation files (`translations/en.json`, `fi.json`,
`sv.json` and `strings.json`). Never include anything from your own home (serial numbers, addresses,
Wi-Fi names, names of people, places or appliances, screenshots). Pull requests are merged after
review and green checks. More in [CONTRIBUTING](.github/CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

**Development happens on `main`.** Changes land there through pull requests; `main` is what the next
release is made from.

**Versions** follow semantic versioning: `X.Y.Z`, where Z is a fix, Y adds features, and X means users
must do something when they update. Release candidates are `X.Y.Z-rcN`. Tags have no `v` prefix.

**Releases** are made from `main`, release candidates included. A release candidate is published as a
GitHub pre-release; only users who turn on the Pre-release switch in the Marketplace are offered it.
Fixes found in testing go to `main` and into the next candidate. When a candidate has been tested on a
real Cozify HAN and a maintainer has approved the release, `X.Y.Z` is published from `main` as a regular
GitHub release. The Marketplace offers it to everyone within about 10 hours.

**Supported Home Assistant versions:** the two latest releases are supported, and the integration
works back to the version in `hacs.json`.

---
*Note: Cozify Oy develops and tests this integration. Support is given on a best-effort basis.*
