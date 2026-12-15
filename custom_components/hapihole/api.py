"""Pi-hole API client."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import quote, urlparse

from aiohttp import ClientError, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)


class PiHoleError(Exception):
    """Base Pi-hole API error."""


class PiHoleAuthError(PiHoleError):
    """Pi-hole authentication error."""


class PiHolePermissionError(PiHoleError):
    """Pi-hole permission error."""


class PiHoleRateLimitError(PiHoleError):
    """Pi-hole rate limit error."""


class PiHoleUnsupportedError(PiHoleError):
    """Unsupported Pi-hole API."""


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
        self._auth_lock = asyncio.Lock()
        self._verify_ssl = verify_ssl
        self._timeout = ClientTimeout(total=10)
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
        async with self._auth_lock:
            await self._async_authenticate()

    async def _async_authenticate(self) -> None:
        """Authenticate without acquiring the authentication lock."""
        _LOGGER.debug("Authenticating to Pi-hole at %s", self._url)
        self._sid = None
        payload: dict[str, Any] = {"password": self._password}
        if self._totp is not None:
            payload["totp"] = self._totp

        data = await self._async_request(
            "POST",
            "/auth",
            payload,
            allow_reauthenticate=False,
        )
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

    async def _async_reauthenticate(self, expired_sid: str | None) -> None:
        """Reauthenticate once when a session has expired."""
        async with self._auth_lock:
            if self._sid != expired_sid:
                return
            await self._async_authenticate()

    async def async_get_groups(self) -> list[dict[str, Any]]:
        """Return Pi-hole groups."""
        _LOGGER.debug("Fetching Pi-hole groups")
        data = await self._async_request("GET", "/groups")
        groups = data.get("groups")
        if not isinstance(groups, list):
            raise PiHoleError("Invalid groups response")
        valid_groups = []
        for group in groups:
            if not isinstance(group, Mapping):
                _LOGGER.warning("Ignoring malformed Pi-hole group")
                continue
            group_id = group.get("id")
            if (
                not isinstance(group_id, int)
                or isinstance(group_id, bool)
                or not isinstance(group.get("name"), str)
                or not isinstance(group.get("enabled"), bool)
            ):
                _LOGGER.warning(
                    "Ignoring malformed Pi-hole group: %s",
                    group_id,
                )
                continue
            valid_groups.append(dict(group))
        return valid_groups

    async def async_get_clients(self) -> list[dict[str, Any]]:
        """Return configured Pi-hole clients."""
        _LOGGER.debug("Fetching Pi-hole clients")
        data = await self._async_request("GET", "/clients")
        clients = data.get("clients")
        if not isinstance(clients, list):
            raise PiHoleError("Invalid clients response")
        valid_clients = []
        for client in clients:
            if not isinstance(client, Mapping):
                _LOGGER.warning("Ignoring malformed Pi-hole client")
                continue
            client_id = client.get("client")
            groups = client.get("groups")
            comment = client.get("comment")
            name = client.get("name")
            if (
                not isinstance(client_id, str)
                or not client_id
                or not isinstance(groups, list)
                or any(
                    not isinstance(group_id, int)
                    or isinstance(group_id, bool)
                    for group_id in groups
                )
                or (comment is not None and not isinstance(comment, str))
                or (name is not None and not isinstance(name, str))
            ):
                _LOGGER.warning(
                    "Ignoring malformed Pi-hole client: %s",
                    client_id,
                )
                continue
            valid_clients.append(dict(client))
        return valid_clients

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
        *,
        allow_reauthenticate: bool = True,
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
                timeout=self._timeout,
            ) as response:
                _LOGGER.debug(
                    "Pi-hole response: %s %s -> HTTP %s",
                    method,
                    request_url,
                    response.status,
                )
                response_data: Any = None
                if response.status != 204:
                    try:
                        response_data = await response.json()
                    except ValueError:
                        response_data = None

                if response.status == 401:
                    _LOGGER.warning(
                        "Pi-hole returned HTTP 401 for %s",
                        request_url,
                    )
                    expired_sid = self._sid
                    if allow_reauthenticate and expired_sid:
                        _LOGGER.info(
                            "Pi-hole session expired; reauthenticating"
                        )
                        await self._async_reauthenticate(expired_sid)
                        return await self._async_request(
                            method,
                            path,
                            payload,
                            allow_reauthenticate=False,
                        )
                    raise PiHoleAuthError("Pi-hole session expired")
                if response.status == 403:
                    _LOGGER.error(
                        "Pi-hole denied access for %s",
                        request_url,
                    )
                    raise PiHolePermissionError(
                        "Pi-hole API permission denied"
                    )
                if response.status == 429:
                    _LOGGER.error(
                        "Pi-hole rate limit reached for %s",
                        request_url,
                    )
                    raise PiHoleRateLimitError(
                        "Pi-hole API rate limit reached"
                    )
                if response.status >= 400:
                    detail = ""
                    if isinstance(response_data, Mapping):
                        error = response_data.get("error")
                        if isinstance(error, Mapping):
                            message = error.get("message")
                            if isinstance(message, str) and message:
                                detail = f": {message}"
                    _LOGGER.error(
                        "Pi-hole returned HTTP %s for %s",
                        response.status,
                        request_url,
                    )
                    if response.status == 404 and path == "/auth":
                        raise PiHoleUnsupportedError(
                            "Pi-hole API v6 is not available"
                        )
                    raise PiHoleError(
                        f"Pi-hole returned HTTP {response.status}{detail}"
                    )
                if response.status == 204:
                    return {}
                data = response_data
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
        if "error" in data:
            error = data["error"]
            if isinstance(error, Mapping):
                message = error.get("message")
                if isinstance(message, str) and message:
                    raise PiHoleError(message)
            raise PiHoleError("Pi-hole returned an API error")
        return dict(data)
