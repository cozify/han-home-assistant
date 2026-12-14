from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from .const import DOMAIN, ENTITY_NAMES, NAMES_ENGLISH, NAMES_LANGUAGE
from .coordinator import HanConfigEntry, async_setup_han
from .dashboard import async_setup_dashboard
from .nilm_runtime import async_register_services, async_setup_nilm, release_nilm

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Named appliances, and the entities for naming events from a dashboard
LATER_PLATFORMS = ["binary_sensor", "select", "text", "button", "switch", "number"]
# Imported here so that sensor.py is loaded at once
from . import sensor 

async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions once, whatever entries there are."""
    async_register_services(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.1 -> 1.2: an entry made before 1.1.1 keeps English entity names, as it had in 1.0.14.

    1.2 -> 1.3 (the unique id and the device become the HAN's uuid) needs the HAN's answer, so it is done
    at setup (identity.async_reconcile), which sets minor version 3 once the HAN has told its uuid.
    """
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        options = dict(entry.options)
        options.setdefault(ENTITY_NAMES, NAMES_ENGLISH)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HanConfigEntry) -> bool:
    """Set up the integration."""
    if ENTITY_NAMES not in entry.options:
        # an entry made from 1.1.1 on before the choice was stored follows Home Assistant's language, as it did
        # in 1.1.1; stored now, so that a later default can never rename its entities
        hass.config_entries.async_update_entry(entry, options={**entry.options, ENTITY_NAMES: NAMES_LANGUAGE})
    # Read the HAN first: if it does not answer, Home Assistant retries the setup later
    entry.runtime_data = await async_setup_han(hass, entry)
    # Reloads only when the options change (compared with the options the entry was loaded with)
    entry.async_on_unload(entry.add_update_listener(update_listener))

    # sensor is imported at the top, so forwarding to it below does not block the event loop
    # Appliance learning (opt-in, local only; off unless enabled in the options)
    from . import describe
    from .nilm.signatures import load_models
    await hass.async_add_executor_job(load_models)      # the catalogues are read once, outside the event loop
    await hass.async_add_executor_job(describe._words)
    from . import names
    await hass.async_add_executor_job(names.load)
    from .report import async_setup_report
    async_setup_report(hass)    # report a problem: the mail and file are prepared here, sent by the user
    from .shared import async_register_service as register_shared
    await register_shared(hass)        # export_shared: brand, model and type only
    from .library_sync import async_setup_library
    lib = await async_setup_library(hass)    # the shared library: pulled, signed, read-only
    from . import contribute
    from .library_sync import first_run_notice
    first_run_notice(hass, lib)
    contribute.start(hass, lib, entry)       # dormant until a receiver is configured
    await async_setup_nilm(hass, entry)
    from .houses import update_issue
    update_issue(hass)      # rooms that belong to no meter (only with several HANs)

    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    # after the sensors: these share their coordinator
    await hass.config_entries.async_forward_entry_setups(entry, LATER_PLATFORMS)
    await async_setup_dashboard(hass)
    _hide_settings_entities(hass, entry)

    return True

async def update_listener(hass: HomeAssistant, entry: ConfigEntry):
    """Apply changed options.

    Only an options change reloads the integration. Other entry updates, such as
    setting the unique id at the first start of 1.4.0, must not restart it.
    """
    han = getattr(entry, "runtime_data", None)
    if han is not None and han.options == dict(entry.options):
        return
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the integration."""
    if not await hass.config_entries.async_unload_platforms(entry, ["sensor", *LATER_PLATFORMS]):
        return False
    han = entry.runtime_data
    if han.nilm is not None:
        await han.nilm.async_stop()
        han.nilm = None
    release_nilm(hass, entry.entry_id)
    if len(hass.config_entries.async_loaded_entries(DOMAIN)) <= 1:
        lib = hass.data.get(DOMAIN, {}).pop("library", None)
        if lib is not None:
            lib.stop()
    hass.data.get(DOMAIN, {}).pop(f"alarms_{entry.entry_id}", None)
    return True


def _hide_settings_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The settings are edited on the dashboard's Settings tab; the same entities are not also listed in the
    device view (they stay available to automations). Done once per entity: one the user shows again stays shown."""
    from homeassistant.helpers import entity_registry as er
    reg = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(reg, entry.entry_id):
        if "_setting_" in (ent.unique_id or "") and ent.disabled_by is None \
                and not (ent.options.get(DOMAIN) or {}).get("hidden_once"):
            # once: a person who shows one again keeps it shown
            reg.async_update_entity_options(ent.entity_id, DOMAIN, {"hidden_once": True})
            if ent.hidden_by is None:
                reg.async_update_entity(ent.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)
