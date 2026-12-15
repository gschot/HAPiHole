"""Data coordinator for Pi-hole Client Groups."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PiHoleApi, PiHoleAuthError, PiHoleError
_LOGGER = logging.getLogger(__name__)


class PiHoleCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinate Pi-hole client and group updates."""

    def __init__(self, hass: HomeAssistant, api: PiHoleApi) -> None:
        super().__init__(
            hass,
            logger=logging.getLogger(__name__),
            name="Pi-hole Client Groups",
            update_interval=None,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch clients and groups."""
        _LOGGER.debug("Refreshing Pi-hole client and group data")
        try:
            clients = await self.api.async_get_clients()
            groups = await self.api.async_get_groups()
        except PiHoleAuthError as err:
            _LOGGER.warning("Pi-hole session is no longer valid")
            raise ConfigEntryAuthFailed from err
        except PiHoleError as err:
            _LOGGER.exception("Unable to refresh Pi-hole data")
            raise UpdateFailed(str(err)) from err

        return {
            "clients": {
                client["client"]: client
                for client in clients
                if isinstance(client.get("client"), str)
            },
            "groups": {
                group["id"]: group
                for group in groups
                if isinstance(group.get("id"), int)
            },
        }

    async def async_set_client_groups(
        self,
        client: str,
        groups: list[int],
        comment: str | None,
    ) -> None:
        """Set group membership and update the coordinator immediately."""
        _LOGGER.debug("Updating Pi-hole client %s", client)
        if client not in self.data["clients"]:
            raise UpdateFailed("Pi-hole client no longer exists")
        if (
            len(groups) != 1
            or not isinstance(groups[0], int)
            or isinstance(groups[0], bool)
        ):
            raise UpdateFailed("A single Pi-hole group is required")
        group = self.data["groups"].get(groups[0])
        if not isinstance(group, dict) or group.get("enabled") is not True:
            raise UpdateFailed("Configured Pi-hole group is unavailable")
        try:
            await self.api.async_set_client_groups(client, groups, comment)
        except PiHoleAuthError as err:
            _LOGGER.warning("Pi-hole authentication failed during update")
            raise ConfigEntryAuthFailed from err
        except PiHoleError as err:
            _LOGGER.exception("Unable to update Pi-hole client %s", client)
            raise UpdateFailed(str(err)) from err

        updated_data = dict(self.data)
        updated_clients = dict(updated_data["clients"])
        updated_client = dict(updated_clients[client])
        updated_client["groups"] = groups
        updated_clients[client] = updated_client
        updated_data["clients"] = updated_clients

        self.async_set_updated_data(updated_data)
