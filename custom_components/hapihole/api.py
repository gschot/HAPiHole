"""Pi-hole API client."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import quote, urlparse

from aiohttp import ClientError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)


class PiHoleError(Exception):
    """Base Pi-hole API error."""


class PiHoleAuthError(PiHoleError):
    """Pi-hole authentication error."""


class PiHoleApi:
    """Small client for the Pi-hole API v6."""

    def __init__(
        self,
        hass: HomeAssistant,
        url: str,
        password: str,
        totp: int | None = None,
        verify_ssl: bool = True,
    ) -> None:
        self._session = async_get_clientsession(hass, verify_ssl=verify_ssl)
        self._url = self.normalize_url(url)
        self._password = password
        self._totp = totp
        self._sid: str | None = None
        self._verify_ssl = verify_ssl
        _LOGGER.debug(
            "Initialized Pi-hole API client for %s (TLS verification: %s)",
            self._url,
            verify_ssl,
        )

    @staticmethod
    def normalize_url(url: str) -> str:
        """Validate and return the API base URL."""
        normalized = url.strip().rstrip("/")
        try:
            parsed = urlparse(normalized)
            port = parsed.port
        except ValueError as err:
            raise PiHoleError("Invalid Pi-hole URL") from err

        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise PiHoleError(
                "Pi-hole URL must be http(s)://host[:port][/path]"
            )

        if port is not None and not 1 <= port <= 65535:
            raise PiHoleError("Pi-hole URL has an invalid port")

        if parsed.path.rstrip("/").endswith("/api"):
            return normalized
        return f"{normalized}/api"

    async def async_authenticate(self) -> None:
        """Authenticate with Pi-hole."""
        _LOGGER.debug("Authenticating to Pi-hole at %s", self._url)
        payload: dict[str, Any] = {"password": self._password}
        if self._totp is not None:
            payload["totp"] = self._totp

        data = await self._async_request("POST", "/auth", payload)
        session = data.get("session")
        if not isinstance(session, Mapping) or session.get("valid") is not True:
            _LOGGER.warning("Pi-hole authentication was rejected")
            raise PiHoleAuthError("Invalid Pi-hole credentials")

        sid = session.get("sid")
        self._sid = sid if isinstance(sid, str) and sid else None
        _LOGGER.debug(
            "Pi-hole authentication succeeded (session token received: %s)",
            self._sid is not None,
        )

    async def async_get_groups(self) -> list[dict[str, Any]]:
        """Return Pi-hole groups."""
        _LOGGER.debug("Fetching Pi-hole groups")
        data = await self._async_request("GET", "/groups")
        groups = data.get("groups")
        if not isinstance(groups, list):
            raise PiHoleError("Invalid groups response")
        return [group for group in groups if isinstance(group, Mapping)]

    async def async_get_clients(self) -> list[dict[str, Any]]:
        """Return configured Pi-hole clients."""
        _LOGGER.debug("Fetching Pi-hole clients")
        data = await self._async_request("GET", "/clients")
        clients = data.get("clients")
        if not isinstance(clients, list):
            raise PiHoleError("Invalid clients response")
        return [client for client in clients if isinstance(client, Mapping)]

    async def async_set_client_groups(
        self,
        client: str,
        groups: list[int],
        comment: str | None,
    ) -> None:
        """Replace a client's group membership."""
        _LOGGER.debug(
            "Setting groups for Pi-hole client %s to %s",
            client,
            groups,
        )
        encoded_client = quote(client, safe="")
        await self._async_request(
            "PUT",
            f"/clients/{encoded_client}",
            {"comment": comment or "", "groups": groups},
        )

    async def _async_request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make an authenticated request."""
        headers = {}
        if self._sid:
            headers["X-FTL-SID"] = self._sid

        request_url = f"{self._url}{path}"
        _LOGGER.debug("Pi-hole request: %s %s", method, request_url)

        try:
            async with self._session.request(
                method,
                request_url,
                json=payload,
                headers=headers,
            ) as response:
                _LOGGER.debug(
                    "Pi-hole response: %s %s -> HTTP %s",
                    method,
                    request_url,
                    response.status,
                )
                if response.status == 401:
                    _LOGGER.warning(
                        "Pi-hole returned HTTP 401 for %s",
                        request_url,
                    )
                    raise PiHoleAuthError("Pi-hole session expired")
                if response.status >= 400:
                    _LOGGER.error(
                        "Pi-hole returned HTTP %s for %s",
                        response.status,
                        request_url,
                    )
                    raise PiHoleError(
                        f"Pi-hole returned HTTP {response.status}"
                    )
                if response.status == 204:
                    return {}
                data = await response.json()
        except (ClientError, TimeoutError, ValueError) as err:
            _LOGGER.exception(
                "Pi-hole request failed: %s %s",
                method,
                request_url,
            )
            raise PiHoleError("Unable to connect to Pi-hole") from err

        if not isinstance(data, Mapping):
            _LOGGER.error("Pi-hole returned an invalid JSON object")
            raise PiHoleError("Invalid Pi-hole response")
        return dict(data)
