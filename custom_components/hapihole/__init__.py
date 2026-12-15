"""The Pi-hole Client Groups integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .api import PiHoleApi, PiHoleAuthError, PiHoleError
from .const import CONF_PASSWORD, CONF_URL, CONF_VERIFY_SSL, DOMAIN
from .coordinator import PiHoleCoordinator

PLATFORMS = [Platform.BUTTON, Platform.SWITCH]
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Pi-hole Client Groups from a config entry."""
    _LOGGER.debug("Setting up Pi-hole integration for %s", entry.data[CONF_URL])
    api = PiHoleApi(
        hass,
        entry.data[CONF_URL],
        entry.data[CONF_PASSWORD],
        verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
    )

    try:
        await api.async_authenticate()
    except PiHoleAuthError as err:
        _LOGGER.warning("Pi-hole authentication failed during setup")
        raise ConfigEntryAuthFailed from err
    except PiHoleError as err:
        _LOGGER.exception("Pi-hole setup failed")
        raise ConfigEntryNotReady from err

    coordinator = PiHoleCoordinator(hass, api)
    await coordinator.async_config_entry_first_refresh()
    _LOGGER.debug("Pi-hole setup completed")

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Pi-hole Client Groups config entry."""
    _LOGGER.debug("Unloading Pi-hole integration")
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the integration when options change."""
    _LOGGER.debug("Reloading Pi-hole integration")
    await hass.config_entries.async_reload(entry.entry_id)
