from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from .const import ENTITY_NAMES, NAMES_ENGLISH
from .coordinator import HanConfigEntry, async_setup_han
from .dashboard import async_setup_dashboard
from .const import DOMAIN
from .nilm_runtime import async_register_services, async_setup_nilm, release_nilm

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Named appliances, and the entities for naming events from a dashboard
LATER_PLATFORMS = ["binary_sensor", "select", "text", "button"]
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
    await async_setup_nilm(hass, entry)
    from .houses import update_issue
    update_issue(hass)      # rooms that belong to no meter (only with several HANs)

    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
    # after the sensors: these share their coordinator
    await hass.config_entries.async_forward_entry_setups(entry, LATER_PLATFORMS)
    await async_setup_dashboard(hass)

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
    return True
