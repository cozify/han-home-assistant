"""Config flow: the HAN is found automatically (mDNS / DHCP), or added by IP address."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import math

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .pricing import DEFAULTS as PRICE_DEFAULTS, parse_day_month
from .const import DEFAULT_PREFER_SSE, DOMAIN, ENTITY_NAMES, NAMES_ENGLISH, NAMES_LANGUAGE
from .identity import UUID_MINOR_VERSION, async_find_legacy_entry, unique_id_from_info

_LOGGER = logging.getLogger(__name__)

# Default
DEFAULT_INTERVAL = 5


DECIMAL_KEYS = ("price_margin", "fee_energy_month", "transfer_price", "transfer_price_other",
                "electricity_tax", "fee_transfer_month", "price_low", "price_high")


def parse_decimal(value):
    """Read a number typed with either a decimal comma or a decimal point."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
    else:
        try:
            number = float(str(value).strip().replace(" ", "").replace(",", "."))
        except ValueError:
            return None
    return number if math.isfinite(number) else None     # "nan", "inf" and "1e999" are not amounts


def format_decimal(value) -> str:
    """Show a number without a trailing .0 (7.0 -> 7, 2.5 -> 2.5)."""
    number = float(value)
    return str(int(number)) if number == int(number) else str(number)


class CannotConnect(Exception):
    """The HAN did not answer on /han."""


async def async_fetch_han_info(hass: HomeAssistant, host: str) -> dict[str, Any]:
    """Read /han, which also proves that the address is a Cozify HAN."""
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(5):
            resp = await session.get(f"http://{host}/han", ssl=False)
            if resp.status != 200:
                raise CannotConnect(f"HTTP {resp.status}")
            info = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err)) from err
    if not isinstance(info, dict):
        raise CannotConnect("unexpected answer")
    return info


def _household_fields(opts) -> dict:
    """How the home is heated and which big appliances it has (the same questions at setup and under Configure)."""
    from .household import HAVE, HEATING, HEATINGS, KINDS
    heating = {"suggested_value": opts[HEATING]} if opts.get(HEATING) else {}
    return {
        vol.Optional(HEATING, description=heating): selector.SelectSelector(selector.SelectSelectorConfig(
            options=HEATINGS, translation_key=HEATING, mode=selector.SelectSelectorMode.LIST)),
        vol.Optional(HAVE, default=list(opts.get(HAVE) or [])): selector.SelectSelector(
            selector.SelectSelectorConfig(options=KINDS, translation_key=HAVE, multiple=True,
                                          mode=selector.SelectSelectorMode.LIST)),
    }


def _model_fields(have: list[str], saved: dict) -> dict:
    text = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT, autocomplete="off"))
    return {vol.Optional(f"model_{k}", description={"suggested_value": saved.get(k, "")}): text for k in have}


def _models_from(have: list[str], user_input: dict) -> dict:
    models = {k: (user_input.get(f"model_{k}") or "").strip() for k in have}
    return {k: v for k, v in models.items() if v}


class CozifyHanConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Adding a Cozify HAN."""
    VERSION = 1
    # 2: entity names follow the entity_names option (1.1.1); 3: the unique id and the device are the uuid
    MINOR_VERSION = UUID_MINOR_VERSION

    def __init__(self) -> None:
        self._host: str | None = None
        self._name: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """The options flow."""
        return CozifyOptionsFlowHandler(config_entry)

    async def async_step_user(self, user_input=None):
        """Ask the user for the IP address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                info = await async_fetch_han_info(self.hass, host)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            else:
                if not (uid := unique_id_from_info(info)):
                    errors["base"] = "no_identity"      # as in discovery: never an entry without an identity
                else:
                    await self.async_set_unique_id(uid)
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                    if self._async_update_legacy_entry(info, host):
                        return self.async_abort(reason="already_configured")
                    name = (user_input.get("name") or "").strip()
                    self._title, self._data = name or f"Cozify HAN ({host})", {CONF_HOST: host}
                    return await self.async_step_home()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str, vol.Optional("name"): str}),
            errors=errors,
        )

    async def async_step_home(self, user_input=None):
        """The home, asked once when a HAN is added: learn appliances or not, the heating, the big appliances.

        Everything can be left empty (the HAN then works as a meter only) and changed later under Configure.
        """
        from .household import HAVE, HEATING, MODELS
        if user_input is not None:
            self._options = {}
            if user_input.get("appliance_learning"):
                self._options["appliance_learning"] = True
            if user_input.get(HEATING) or user_input.get(HAVE):
                self._options.update({HEATING: user_input.get(HEATING), HAVE: user_input.get(HAVE) or [], MODELS: {}})
            if user_input.get(HAVE):
                return await self.async_step_household_models()
            return await self.async_step_more()
        return self.async_show_form(step_id="home", data_schema=vol.Schema({
            vol.Optional("appliance_learning", default=False): selector.BooleanSelector(), **_household_fields({})}))

    async def async_step_household_models(self, user_input=None):
        from .household import HAVE, MODELS
        have = self._options[HAVE]
        if user_input is not None:
            self._options[MODELS] = _models_from(have, user_input)
            return await self.async_step_more()
        return self.async_show_form(step_id="household_models", data_schema=vol.Schema(_model_fields(have, {})))

    async def async_step_more(self, user_input=None):
        """The last page of the guide: what else there is, and where."""
        if user_input is not None:
            # the choice is stored, so that a later default can never rename anyone's entities
            return self.async_create_entry(title=self._title, data=self._data,
                                           options={ENTITY_NAMES: NAMES_LANGUAGE, **self._options, "setup_done": True})
        return self.async_show_form(step_id="more", data_schema=vol.Schema({}))

    async def async_step_zeroconf(self, discovery_info):
        """Found over mDNS (the HAN announces itself as Cozify-HAN-*)."""
        name = discovery_info.name.split(".")[0] or discovery_info.hostname.split(".")[0]
        return await self._async_discovered(discovery_info.host, name)

    async def async_step_dhcp(self, discovery_info):
        """Seen on the network by its DHCP host name (cozify-han-*)."""
        return await self._async_discovered(discovery_info.ip, discovery_info.hostname)

    async def _async_discovered(self, host: str, name: str):
        try:
            info = await async_fetch_han_info(self.hass, host)
        except CannotConnect:
            return self.async_abort(reason="cannot_connect")
        # The identity is the uuid in the HAN's own answer, never the mDNS or DHCP name
        if not (uid := unique_id_from_info(info)):
            return self.async_abort(reason="no_identity")
        await self.async_set_unique_id(uid)
        # Already added: follow a changed IP address instead of asking again.
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        if self._async_update_legacy_entry(info, host):
            return self.async_abort(reason="already_configured")
        self._host = host
        self._name = info.get("hostname") or name
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_discovery_confirm()

    @callback
    def _async_update_legacy_entry(self, info: dict[str, Any], host: str) -> bool:
        """An entry an earlier version made for this HAN (unique id = serial or MAC, or none before 1.4.0):
        give it the uuid and the current address instead of adding the HAN again. The device moves to the
        uuid when the entry is next set up."""
        # as _abort_if_unique_id_configured: an ignored HAN stays ignored when discovered, not when added by hand
        entry = async_find_legacy_entry(self.hass, info, host,
                                        include_ignore=self.source != config_entries.SOURCE_USER)
        if entry is None:
            return False
        updates: dict[str, Any] = {}
        uid = unique_id_from_info(info)
        # an entry in use gets the uuid with its device, at its next setup, so a refused move changes nothing;
        # an ignored one is never set up, so it takes the uuid now
        if uid and entry.unique_id != uid and entry.source == config_entries.SOURCE_IGNORE:
            updates["unique_id"] = uid
        if entry.source != config_entries.SOURCE_IGNORE and entry.data.get(CONF_HOST) != host:
            updates["data"] = {**entry.data, CONF_HOST: host}
        if updates:
            self.hass.config_entries.async_update_entry(entry, **updates)
        state = config_entries.ConfigEntryState
        if ("data" in updates and entry.state in (state.LOADED, state.SETUP_RETRY)) or (
                self.source != config_entries.SOURCE_USER and entry.state is state.SETUP_RETRY):
            self.hass.config_entries.async_schedule_reload(entry.entry_id)      # found, so it answers now
        return True

    async def async_step_discovery_confirm(self, user_input=None):
        """Ask once before adding a discovered HAN."""
        if user_input is not None:
            name = (user_input.get("name") or "").strip()
            self._title, self._data = name or f"Cozify HAN ({self._host})", {CONF_HOST: self._host}
            return await self.async_step_home()
        return self.async_show_form(
            step_id="discovery_confirm", data_schema=vol.Schema({vol.Optional("name"): str}),
            description_placeholders={"name": self._name, "host": self._host},
        )


class CozifyOptionsFlowHandler(config_entries.OptionsFlow):
    """Changing the integration's options."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Start the options flow."""
        super().__init__()
        self._price: dict = {}

    async def async_step_init(self, user_input=None):
        """Choose what to change: the integration itself, or price and tariffs."""
        from .report import PROBLEM_REPORT
        return self.async_show_menu(step_id="init", menu_options=[
            "guide", "describe", "house", "household", "general", "pricing", "alarms", "dashboard",
            *(["report"] if PROBLEM_REPORT else [])])

    async def async_step_alarms(self, user_input=None):
        """The limits of the fuse and effect tariff alarms. They live in the alarms' own storage, so nothing reloads."""
        runtime = self.hass.data.get(DOMAIN, {}).get(f"alarms_{self.config_entry.entry_id}")
        if runtime is None:
            return self.async_abort(reason="alarms_not_ready")
        if user_input is not None:
            runtime.set_option("warn_pct", float(user_input["warn_pct"]))
            runtime.set_option("effect_limit_w", float(user_input["effect_limit"]) * 1000.0)
            runtime.set_option("periods", float(user_input["periods"]))
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        box = lambda low, high, step, unit: selector.NumberSelector(selector.NumberSelectorConfig(  # noqa: E731
            min=low, max=high, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.BOX))
        return self.async_show_form(step_id="alarms", data_schema=vol.Schema({
            vol.Optional("warn_pct", default=round(runtime.alarms.warn_pct)): box(50, 99, 1, "%"),
            vol.Optional("effect_limit", default=round(runtime.alarms.effect_limit_w / 1000.0, 1)): box(0, 50, 0.1, "kW"),
            vol.Optional("periods", default=round(runtime.alarms.periods)): box(1, 8, 1, "x 15 min"),
        }))

    async def async_step_dashboard(self, user_input=None):
        """Where to add the ready-made dashboard. Closing changes nothing and reloads nothing."""
        if user_input is not None:
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        return self.async_show_form(step_id="dashboard", data_schema=vol.Schema({}))

    async def async_step_report(self, user_input=None):
        """Report a problem: what it is about and what happened, in the user's own words."""
        from . import report

        if user_input is not None:
            self._report = await report.async_build(
                self.hass, self.config_entry, user_input["report_area"], user_input["report_when"],
                user_input.get("report_text") or "", bool(user_input.get("report_names", True)))
            return await self.async_step_report_send()
        pick = lambda key, values: selector.SelectSelector(selector.SelectSelectorConfig(  # noqa: E731
            options=list(values), translation_key=key, mode=selector.SelectSelectorMode.DROPDOWN))
        return self.async_show_form(step_id="report", data_schema=vol.Schema({
            vol.Required("report_area", default="appliances"): pick("report_area", report.AREAS),
            vol.Required("report_when", default="day"): pick("report_when", report.WHENS),
            vol.Optional("report_text"): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            vol.Optional("report_names", default=True): selector.BooleanSelector(),
        }), description_placeholders={"address": report.SUPPORT})

    async def async_step_report_send(self, user_input=None):
        """The finished mail and the file. Nothing is sent from here: the user's mail app does it."""
        from . import report

        if user_input is not None:      # nothing changed: closing must not reload the integration
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        made = self._report
        return self.async_show_form(step_id="report_fits", data_schema=vol.Schema({}),
                                    description_placeholders={"mailto": made["mailto"], "file": made["file_url"],
                                                              "address": report.SUPPORT, "subject": made["subject"]})

    async_step_report_fits = async_step_report_send

    async def async_step_house(self, user_input=None):
        """What this place is called, and which rooms its meter measures."""
        from .houses import AREAS, EXCLUDE, suggest_areas

        entry = self.config_entry
        if user_input is not None:
            name = (user_input.get("house_name") or "").strip()
            if name and name != entry.title:
                self.hass.config_entries.async_update_entry(entry, title=name)
            options = {k: v for k, v in entry.options.items() if k != EXCLUDE}   # replaced by the rooms chosen here
            return self.async_create_entry(title="", data={
                **options, AREAS: user_input.get(AREAS) or [], "test_device": bool(user_input.get("test_device"))})
        return self.async_show_form(step_id="house", data_schema=vol.Schema({
            vol.Optional("house_name", default=entry.title): self._text(),
            vol.Optional(AREAS, default=suggest_areas(self.hass, entry)):
                selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
            vol.Optional("test_device", default=bool(entry.options.get("test_device"))): selector.BooleanSelector(),
        }))

    async def async_step_describe(self, user_input=None):
        """Tell about an appliance in your own words: what it is, how and when it is used, brand and model."""
        from .describe import DESCRIBED

        saved = [dict(d) for d in self.config_entry.options.get(DESCRIBED) or []]
        if user_input is not None:
            name = (user_input.get("appliance_name") or "").strip()
            text = (user_input.get("appliance_text") or "").strip()
            model = (user_input.get("appliance_model") or "").strip()
            if name:
                saved = [d for d in saved if (d.get("name") or "").strip().lower() != name.lower()]
                if text or model:           # nothing but the name removes the appliance
                    item = {"name": name, "model": model, "text": text}
                    from .ai import AI_ENTITY, AI_TASK, async_understand
                    o = self.config_entry.options
                    got = await async_understand(self.hass, o.get(AI_ENTITY) if AI_TASK else None, name, model, text)
                    if got:
                        item["ai"] = got    # what the user's own AI Task made of the words (checked)
                    saved.append(item)
            return self._save({DESCRIBED: saved})
        listed = "\n".join(
            f"- **{d['name']}**" + (f" ({d['model']})" if d.get("model") else "") + (f": {d['text']}" if d.get("text") else "")
            for d in saved) or "–"
        return self.async_show_form(step_id="describe", description_placeholders={"list": listed},
                                    data_schema=vol.Schema({
            vol.Optional("appliance_name"): self._text(),
            vol.Optional("appliance_model"): self._text(),
            vol.Optional("appliance_text"): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        }))

    async def async_step_guide(self, user_input=None):
        """The setup guide for a HAN that was added before the guide existed: appliance learning,
        then the household, brand and model, and a last page about what else there is."""
        if user_input is not None:
            self._guide = {"appliance_learning": bool(user_input.get("appliance_learning"))}
            return await self.async_step_household()
        return self.async_show_form(step_id="guide", data_schema=vol.Schema({
            vol.Optional("appliance_learning", default=bool(self.config_entry.options.get("appliance_learning"))):
                selector.BooleanSelector()}))

    async def async_step_more(self, user_input=None):
        if user_input is not None:
            return self._save({**self._guide, "setup_done": True})
        return self.async_show_form(step_id="more", data_schema=vol.Schema({}))

    async def _household_done(self, answers: dict):
        guide = getattr(self, "_guide", None)
        if guide is None:
            return self._save(answers)
        self._guide = {**guide, **answers}
        return await self.async_step_more()

    async def async_step_household(self, user_input=None):
        """How the home is heated and which big appliances it has, so nothing else is guessed."""
        from .household import HAVE, HEATING, MODELS

        if user_input is not None:
            self._household = {HEATING: user_input.get(HEATING), HAVE: user_input.get(HAVE) or []}
            if self._household[HAVE]:
                return await self.async_step_household_models()
            return await self._household_done({**self._household, MODELS: {}})
        return self.async_show_form(step_id="household",
                                    data_schema=vol.Schema(_household_fields(self.config_entry.options)))

    async def async_step_household_models(self, user_input=None):
        """Brand and model of what the home has (optional): a known model gets an exact starting point,
        an unknown one can be added to the shared list from what is learned here."""
        from .household import HAVE, MODELS

        have = self._household[HAVE]
        if user_input is not None:
            return await self._household_done({**self._household, MODELS: _models_from(have, user_input)})
        return self.async_show_form(step_id="household_models", data_schema=vol.Schema(
            _model_fields(have, self.config_entry.options.get(MODELS) or {})))

    def _save(self, user_input):
        # each step changes its own settings and keeps the others
        return self.async_create_entry(title="", data={**self.config_entry.options, **user_input})

    # Price and tariffs run as a few short steps: the amounts, then the kind of transfer tariff
    # (a menu), then only the fields that kind needs, then the limits for the dashboard.

    def _text(self):
        return selector.TextSelector(selector.TextSelectorConfig(
            type=selector.TextSelectorType.TEXT, autocomplete="off"))

    def _hour(self):
        return selector.NumberSelector(selector.NumberSelectorConfig(
            min=0, max=24, step=1, mode=selector.NumberSelectorMode.BOX))

    def _current(self, key):
        """What the field shows: the value being edited, else the saved one, else the default."""
        value = self._price.get(key, self.config_entry.options.get(key, PRICE_DEFAULTS[key]))
        return value if isinstance(value, str) else format_decimal(value) if key in DECIMAL_KEYS else value

    def _read(self, user_input, extra_checks=None):
        """Decimals typed with comma or point; returns (values, errors)."""
        values, errors = dict(user_input), {}
        for key in DECIMAL_KEYS:
            if key in values:
                number = parse_decimal(values[key])
                if number is None or number < 0:
                    errors[key] = "invalid_number"
                else:
                    values[key] = number
        for key in ("transfer_winter_start", "transfer_winter_end"):
            if key in values:
                try:
                    parse_day_month(values[key])
                except (ValueError, TypeError):
                    errors[key] = "invalid_date"
        return values, errors

    async def async_step_pricing(self, user_input=None):
        """Margin, tax and monthly fees: what the HAN's price does not include."""
        if user_input is None:
            self._price = {}
        errors = {}
        if user_input is not None:
            values, errors = self._read(user_input)
            if not errors:
                self._price.update(values)
                return await self.async_step_tariff()
        return self.async_show_form(step_id="pricing", errors=errors, data_schema=vol.Schema({
            vol.Optional("price_margin", default=self._current("price_margin")): self._text(),
            vol.Optional("fee_energy_month", default=self._current("fee_energy_month")): self._text(),
            vol.Optional("electricity_tax", default=self._current("electricity_tax")): self._text(),
            vol.Optional("fee_transfer_month", default=self._current("fee_transfer_month")): self._text(),
        }))

    async def async_step_tariff(self, user_input=None):
        """Which kind of transfer tariff: each choice asks only for what it needs."""
        return self.async_show_menu(step_id="tariff", menu_options=["tariff_flat", "tariff_day_night", "tariff_season"])

    async def _tariff(self, step_id, kind, keys, user_input):
        errors = {}
        if user_input is not None:
            values, errors = self._read(user_input)
            if not errors:
                self._price.update(values, transfer_type=kind)
                if kind == "flat":
                    self._price["transfer_price_other"] = 0.0
                return await self.async_step_limits()
        fields = {}
        for key in keys:
            kind_of = self._hour() if key in ("transfer_day_start", "transfer_day_end") else self._text()
            fields[vol.Optional(key, default=self._current(key))] = kind_of
        return self.async_show_form(step_id=step_id, errors=errors, data_schema=vol.Schema(fields))

    async def async_step_tariff_flat(self, user_input=None):
        return await self._tariff("tariff_flat", "flat", ("transfer_price",), user_input)

    async def async_step_tariff_day_night(self, user_input=None):
        return await self._tariff("tariff_day_night", "day_night", (
            "transfer_price", "transfer_price_other", "transfer_day_start", "transfer_day_end"), user_input)

    async def async_step_tariff_season(self, user_input=None):
        return await self._tariff("tariff_season", "season", (
            "transfer_price", "transfer_price_other", "transfer_day_start", "transfer_day_end",
            "transfer_winter_start", "transfer_winter_end"), user_input)

    async def async_step_limits(self, user_input=None):
        """Cheap hours and the price colours of the dashboard."""
        errors = {}
        if user_input is not None:
            values, errors = self._read(user_input)
            if not errors and values["price_low"] >= values["price_high"]:
                errors["price_high"] = "low_not_below_high"
            if not errors:
                self._price.update(values)
                return self._save(self._price)
        return self.async_show_form(step_id="limits", errors=errors, data_schema=vol.Schema({
            vol.Optional("cheap_hours", default=self._current("cheap_hours")): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=23, step=1, mode=selector.NumberSelectorMode.BOX)),
            vol.Optional("price_low", default=self._current("price_low")): self._text(),
            vol.Optional("price_high", default=self._current("price_high")): self._text(),
        }))

    async def async_step_general(self, user_input=None):
        """Update interval, live stream and appliance learning."""
        if user_input is not None:
            from .ai import AI_TASK
            off = {"ai_task_entity": ""}
            return self._save({**(off if AI_TASK else {}), **user_input})   # emptied = off

        opts = self.config_entry.options
        current_interval = opts.get("update_interval", DEFAULT_INTERVAL)
        from .ai import AI_TASK

        return self.async_show_form(
            step_id="general",
            data_schema=vol.Schema({
                vol.Optional(
                    "update_interval",
                    default=current_interval
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=60)),
                vol.Optional(
                    "prefer_sse",
                    default=opts.get("prefer_sse", DEFAULT_PREFER_SSE)
                ): bool,
                vol.Optional(
                    ENTITY_NAMES,
                    default=opts.get(ENTITY_NAMES, NAMES_LANGUAGE)
                ): selector.SelectSelector(selector.SelectSelectorConfig(
                    options=[NAMES_ENGLISH, NAMES_LANGUAGE], translation_key=ENTITY_NAMES,
                    mode=selector.SelectSelectorMode.LIST)),
                vol.Optional(
                    "appliance_learning",
                    default=opts.get("appliance_learning", False)
                ): bool,
                vol.Optional(
                    "appliance_mask_entities",
                    default=opts.get("appliance_mask_entities", [])
                ): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True)),
                vol.Optional(
                    "appliance_context_entities",
                    default=opts.get("appliance_context_entities", [])
                ): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True)),
                vol.Optional(
                    "appliance_auto_hints",
                    default=opts.get("appliance_auto_hints", True)
                ): bool,
                vol.Optional(
                    "appliance_exclude_entities",
                    default=opts.get("appliance_exclude_entities", [])
                ): selector.EntitySelector(selector.EntitySelectorConfig(multiple=True)),
                **({vol.Optional(
                    "ai_task_entity",
                    description={"suggested_value": opts.get("ai_task_entity") or None}
                ): selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task")),
                } if AI_TASK else {}),
            })
        )
