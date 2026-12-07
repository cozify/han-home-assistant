[![Current release](https://img.shields.io/github/v/release/cozify/han-home-assistant?style=plastic&label=Current%20release&include_prereleases)](https://github.com/cozify/han-home-assistant)
[![Stars](https://img.shields.io/github/stars/cozify/han-home-assistant?style=plastic)](https://github.com/cozify/han-home-assistant/stargazers)
[![Last Commit](https://img.shields.io/github/last-commit/cozify/han-home-assistant?style=plastic)](https://github.com/cozify/han-home-assistant/commits/main)
[![License](https://img.shields.io/github/license/cozify/han-home-assistant?style=plastic)](https://github.com/cozify/han-home-assistant/blob/main/LICENSE)
<br />

If you find this integration useful, we would be grateful if you could add a star ⭐. You can do it here: <https://github.com/cozify/han-home-assistant>

## New in version 1.1.0

> **Support.** Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development. Problems can be reported from the integration itself (*Configure → Report a problem* prepares a mail to Cozify support) or as an issue on GitHub; pull requests are welcome.

**Languages.** English is the default. With Home Assistant set to Swedish or Finnish, the setup and option pages, the repair notices, the entity names and the dashboard are in that language (the dashboard follows the language of the user who looks at it). Entity ids are the same in every language.

Live readings over Server-Sent Events, automatic discovery, an electricity price sensor, a ready-made dashboard and experimental appliance learning. Existing sensors, names and history are unchanged. See [CHANGELOG.md](CHANGELOG.md).

## NOTE! - Change in version 1.0.14

Sensor "Cozify HAN Power MAX" will be deprecated in future versions and replaced by "Cozify HAN Power Import MAX" and "Cozify HAN Power Export MAX". Also "Cozify HAN Power Total" and "Cozify HAN Power L1-L3" will be deprecated and removed in future versions and replaced similarily with "Cozify HAN Power Import" & "Cozify HAN Power Import L1-L3" and "Cozify HAN Power Export" and "Cozify HAN Power Export L1-L3"

# Cozify HAN for Home Assistant

Custom integration for Home Assistant to fetch real-time energy data from the Cozify HAN (HAN/P1 meter). The full Cozify HAN API is available at <https://cozify.github.io/han-firmware/han-1.0.html> Using it, you can create additional integrations or other solutions even without Home Assistant. Please note that starting from FW version 1.0.1.7, the Cozify HAN device also includes a local user interface at <http://HAN-IP/ui>

## Features

- **Real-time Power:** Total and phase-specific (L1, L2, L3) power consumption.
- **Voltage & Current:** Per-phase monitoring.
- **Reactive Power:** Support for reactive power monitoring (VAr).
- **Energy Statistics:** Total imported and exported energy for Home Assistant Energy Dashboard.
- **Live readings:** Readings arrive as a live stream (Server-Sent Events) the moment the HAN sends them, with polling as an automatic fallback.
- **Automatic discovery:** Home Assistant finds the Cozify HAN on your network and follows it if its IP address changes.
- **Electricity Price:** The price currently in use by the HAN (the spot price when spot pricing is enabled on the device), including the known price slots.
- **Price and cost:** The price you really pay (spot margin, transfer tariff, tax, monthly fees), the cost of today and this month, and a *Cheap Electricity Now* sensor. Set up under **Configure → Price and tariffs**.
- **Ready-made dashboard:** Power, price, phases, consumption and recognised appliances in a few clicks.
- **Appliance learning (experimental):** Recognises appliances such as the sauna, washing machine or EV charging from the meter readings, locally. Off by default.

## Installation

### Step 1: Install from the Marketplace

Cozify HAN is in the Home Assistant Marketplace (Home Assistant 2026.11 or later). On older versions, install it from HACS.

Supported: the two latest Home Assistant releases. Works back to 2026.7.

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=cozify&repository=han-home-assistant&category=integration)

1. Go to **Settings → Marketplace** and search for **Cozify HAN**.
2. Open the result and select **Install**, check the version and select **Install** again.
<!-- ha-marketplace:exclude-end -->
3. Restart Home Assistant if Settings → Repairs asks for it.

To try a release candidate before it is released, enable the **Pre-release** switch of the repository under **Settings → Devices & services → Marketplace** (the entity is disabled by default).

### Step 2: Enable integration

1. Go to Settings -> Devices and services.
2. Under *Discovered*, click **Add** on "Cozify HAN" and confirm.
3. If it does not show up, click Add integration, search for "Cozify HAN", enter the IP address of your device (e.g. 192.168.1.10) and click Submit.

Options (**Configure** on the integration): update interval, live stream (on by default) and appliance learning.

### Removing

Settings → Devices & services → **Cozify HAN** → ⋮ → **Delete**. Then remove it from the Marketplace
(Settings → Marketplace → Cozify HAN → ⋮ → **Remove**) and restart Home Assistant. Nothing is changed on
the device. Appliance learning keeps its database in Home Assistant's configuration folder
(`.storage/cozify_han_appliances_*.db`); delete that file too if you do not want to keep what it learned.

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

## Cozify HAN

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

### Development and Support

This is a community-driven integration. If you find any bugs or want to improve it further, please create an "Issue" on GitHub.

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

**Releases.** For a release, a `release/X.Y.Z` branch is made from `main` and a release candidate is
published from it as a GitHub pre-release; only users who turn on the Pre-release switch in the
Marketplace are offered it. Fixes found in testing go into that branch. When the candidate has been
tested on a real Cozify HAN and a maintainer has approved the release, the branch is merged into `main` and `X.Y.Z` is published as a regular
GitHub release. The Marketplace offers it to everyone within about 10 hours.

**Supported Home Assistant versions:** the two latest releases are supported, and the integration
works back to the version in `hacs.json`.

---
*Note: Cozify Oy develops and tests this integration. Support is given on a best-effort basis.*
