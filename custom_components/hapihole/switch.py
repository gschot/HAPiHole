"""Switch platform for Pi-hole Client Groups."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_CLIENT_OVERRIDES,
    CONF_DISABLED_GROUP,
    CONF_ENABLED_GROUP,
    CONF_GLOBAL,
    DOMAIN,
)
from .coordinator import PiHoleCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Pi-hole client switches."""
    _LOGGER.debug("Setting up Pi-hole switches")
    coordinator: PiHoleCoordinator = entry.runtime_data
    options = entry.options
    global_pair = options.get(CONF_GLOBAL, {})
    overrides = options.get(CONF_CLIENT_OVERRIDES, {})

    known_clients: set[str] = set()

    def _async_add_new_entities() -> None:
        """Add switches for clients created in Pi-hole."""
        new_clients = set(coordinator.data["clients"]) - known_clients
        if not new_clients:
            return
        _LOGGER.debug("Adding switches for new clients: %s", new_clients)
        known_clients.update(new_clients)
        async_add_entities(
            [
                PiHoleClientSwitch(
                    coordinator,
                    entry,
                    client,
                    overrides.get(client, global_pair),
                )
                for client in new_clients
            ]
        )

    _async_add_new_entities()
    entry.async_on_unload(
        coordinator.async_add_listener(_async_add_new_entities)
    )


class PiHoleClientSwitch(
    CoordinatorEntity[PiHoleCoordinator], SwitchEntity
):
    """Switch that toggles a client between two Pi-hole groups."""

    _attr_should_poll = False

    def __init__(
        self,
        coordinator: PiHoleCoordinator,
        entry: ConfigEntry,
        client: str,
        pair: dict[str, int],
    ) -> None:
        super().__init__(coordinator)
        self._client = client
        self._enabled_group = int(pair[CONF_ENABLED_GROUP])
        self._disabled_group = int(pair[CONF_DISABLED_GROUP])
        client_data = coordinator.data["clients"][client]
        name = client_data.get("name")
        self._attr_name = str(name) if name else client
        self._attr_unique_id = f"{entry.entry_id}_{client}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{client}")},
            name=self._attr_name,
            manufacturer="Pi-hole",
            model="Client group",
        )

    @property
    def available(self) -> bool:
        """Return whether the client still exists."""
        return (
            super().available
            and self._client in self.coordinator.data["clients"]
        )

    @property
    def is_on(self) -> bool | None:
        """Return whether the client is in the enabled group."""
        client = self.coordinator.data["clients"].get(self._client)
        if not client:
            return None
        groups = client.get("groups")
        if not isinstance(groups, list):
            return None
        if self._enabled_group in groups:
            return True
        if self._disabled_group in groups:
            return False
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose current and configured groups."""
        client = self.coordinator.data["clients"].get(self._client, {})
        current_ids = client.get("groups", [])
        group_names = self.coordinator.data["groups"]
        return {
            "client": self._client,
            "current_groups": current_ids,
            "current_group_names": [
                group_names[group_id].get("name")
                for group_id in current_ids
                if group_id in group_names
            ],
            "enabled_group": self._enabled_group,
            "enabled_group_name": group_names.get(
                self._enabled_group, {}
            ).get("name"),
            "disabled_group": self._disabled_group,
            "disabled_group_name": group_names.get(
                self._disabled_group, {}
            ).get("name"),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Move the client to the enabled group."""
        await self._async_set_groups([self._enabled_group])

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Move the client to the disabled group."""
        await self._async_set_groups([self._disabled_group])

    async def _async_set_groups(self, groups: list[int]) -> None:
        """Update the client's group membership."""
        _LOGGER.debug(
            "Switching client %s to group(s) %s",
            self._client,
            groups,
        )
        client = self.coordinator.data["clients"][self._client]
        await self.coordinator.async_set_client_groups(
            self._client,
            groups,
            client.get("comment"),
        )
