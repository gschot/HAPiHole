"""Button platform for Pi-hole Client Groups."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PiHoleCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Pi-hole sync button."""
    coordinator: PiHoleCoordinator = entry.runtime_data
    async_add_entities([PiHoleSyncButton(coordinator, entry)])


class PiHoleSyncButton(
    CoordinatorEntity[PiHoleCoordinator], ButtonEntity
):
    """Button that manually refreshes Pi-hole clients."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "sync_clients"

    def __init__(
        self,
        coordinator: PiHoleCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_sync_clients"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Pi-hole Client Groups",
            manufacturer="Pi-hole",
            model="Client group integration",
        )

    async def async_press(self) -> None:
        """Refresh clients and groups."""
        _LOGGER.debug("Manual Pi-hole client sync requested")
        await self.coordinator.async_refresh()
