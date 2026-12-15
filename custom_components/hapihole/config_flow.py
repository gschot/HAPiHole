"""Config flow for Pi-hole Client Groups."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult

from .api import (
    PiHoleApi,
    PiHoleAuthError,
    PiHoleError,
    PiHolePermissionError,
    PiHoleRateLimitError,
    PiHoleUnsupportedError,
)
from .const import (
    CONF_CLIENT,
    CONF_CLIENT_OVERRIDES,
    CONF_DISABLED_GROUP,
    CONF_ENABLED_GROUP,
    CONF_GLOBAL,
    CONF_PASSWORD,
    CONF_URL,
    CONF_VERIFY_SSL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


def _group_choices(groups: list[dict[str, Any]]) -> dict[str, str]:
    """Create group choices for a selector."""
    return {
        str(group["id"]): str(group.get("name") or f"Group {group['id']}")
        for group in groups
        if (
            isinstance(group.get("id"), int)
            and not isinstance(group["id"], bool)
            and group.get("enabled") is True
        )
    }


def _client_choices(clients: list[dict[str, Any]]) -> dict[str, str]:
    """Create client choices for a selector."""
    choices = {}
    for client in clients:
        client_id = client.get("client")
        if not isinstance(client_id, str):
            continue
        name = client.get("name")
        label = str(name) if isinstance(name, str) and name else client_id
        choices[client_id] = f"{label} ({client_id})"
    return choices


def _default_choice(choices: dict[str, str], value: Any) -> str:
    """Return a valid default choice."""
    choice = str(value)
    if choice in choices:
        return choice
    return next(iter(choices), "")


async def _async_validate(
    hass: HomeAssistant,
    url: str,
    password: str,
    verify_ssl: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate credentials and fetch configuration."""
    api = PiHoleApi(
        hass,
        url,
        password,
        verify_ssl=verify_ssl,
    )
    await api.async_authenticate()
    groups = await api.async_get_groups()
    clients = await api.async_get_clients()
    return groups, clients


class PiHoleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Pi-hole Client Groups."""

    VERSION = 1

    def __init__(self) -> None:
        self._url = ""
        self._password = ""
        self._verify_ssl = True
        self._groups: list[dict[str, Any]] = []
        self._clients: list[dict[str, Any]] = []

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> PiHoleOptionsFlow:
        """Create the options flow."""
        return PiHoleOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial credentials step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._url = str(user_input[CONF_URL]).strip()
            self._password = str(user_input[CONF_PASSWORD])
            self._verify_ssl = bool(user_input.get(CONF_VERIFY_SSL, True))
            if self._url.lower().startswith("http://"):
                _LOGGER.warning(
                    "Pi-hole URL uses HTTP; the password is not encrypted"
                )
            if not self._verify_ssl:
                _LOGGER.warning(
                    "HTTPS certificate verification is disabled"
                )
            try:
                self._url = PiHoleApi.normalize_url(self._url)
            except PiHoleError as err:
                _LOGGER.warning(
                    "Pi-hole URL validation failed for %s: %s",
                    self._url,
                    err,
                )
                errors["base"] = "invalid_url"
            else:
                try:
                    self._groups, self._clients = await _async_validate(
                        self.hass,
                        self._url,
                        self._password,
                        self._verify_ssl,
                    )
                except PiHoleAuthError:
                    _LOGGER.warning("Pi-hole authentication failed")
                    errors["base"] = "invalid_auth"
                except PiHolePermissionError:
                    _LOGGER.error("Pi-hole API permission denied")
                    errors["base"] = "permission_denied"
                except PiHoleRateLimitError:
                    _LOGGER.error("Pi-hole API rate limit reached")
                    errors["base"] = "rate_limited"
                except PiHoleUnsupportedError:
                    _LOGGER.error("Pi-hole API v6 is not available")
                    errors["base"] = "unsupported_api"
                except PiHoleError:
                    _LOGGER.exception("Unable to connect to Pi-hole")
                    errors["base"] = "cannot_connect"
                else:
                    if not self._clients:
                        _LOGGER.warning(
                            "No configured Pi-hole clients were found"
                        )
                    await self.async_set_unique_id(self._url)
                    self._abort_if_unique_id_configured()
                    return await self.async_step_groups()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL): str,
                    vol.Required(CONF_PASSWORD): vol.All(
                        str,
                        vol.Length(min=1),
                    ),
                    vol.Optional(CONF_VERIFY_SSL, default=True): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_groups(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Configure the global enabled and disabled groups."""
        errors: dict[str, str] = {}
        choices = _group_choices(self._groups)

        if user_input is not None:
            enabled = int(user_input[CONF_ENABLED_GROUP])
            disabled = int(user_input[CONF_DISABLED_GROUP])
            if enabled == disabled:
                errors["base"] = "groups_must_differ"
            else:
                return self.async_create_entry(
                    title=self._url,
                    data={
                        CONF_URL: self._url,
                        CONF_PASSWORD: self._password,
                        CONF_VERIFY_SSL: self._verify_ssl,
                    },
                    options={
                        CONF_GLOBAL: {
                            CONF_ENABLED_GROUP: enabled,
                            CONF_DISABLED_GROUP: disabled,
                        },
                        CONF_CLIENT_OVERRIDES: {},
                    },
                )

        if len(choices) < 2:
            errors["base"] = "not_enough_groups"

        return self.async_show_form(
            step_id="groups",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ENABLED_GROUP): vol.In(choices),
                    vol.Required(CONF_DISABLED_GROUP): vol.In(choices),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> FlowResult:
        """Start reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Reconfigure the Pi-hole connection."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            url = str(user_input[CONF_URL]).strip()
            password = str(user_input[CONF_PASSWORD])
            verify_ssl = bool(user_input.get(CONF_VERIFY_SSL, True))

            try:
                normalized_url = PiHoleApi.normalize_url(url)
            except PiHoleError as err:
                _LOGGER.warning(
                    "Pi-hole URL validation failed for %s: %s",
                    url,
                    err,
                )
                errors["base"] = "invalid_url"
            else:
                try:
                    await _async_validate(
                        self.hass,
                        normalized_url,
                        password,
                        verify_ssl,
                    )
                except PiHoleAuthError:
                    _LOGGER.warning("Pi-hole reconfiguration failed")
                    errors["base"] = "invalid_auth"
                except PiHolePermissionError:
                    _LOGGER.error("Pi-hole API permission denied")
                    errors["base"] = "permission_denied"
                except PiHoleRateLimitError:
                    _LOGGER.error("Pi-hole API rate limit reached")
                    errors["base"] = "rate_limited"
                except PiHoleUnsupportedError:
                    _LOGGER.error("Pi-hole API v6 is not available")
                    errors["base"] = "unsupported_api"
                except PiHoleError:
                    _LOGGER.exception("Pi-hole reconfiguration failed")
                    errors["base"] = "cannot_connect"
                else:
                    existing_entry = await self.async_set_unique_id(
                        normalized_url,
                        raise_on_progress=False,
                    )
                    if (
                        existing_entry is not None
                        and existing_entry.entry_id != entry.entry_id
                    ):
                        errors["base"] = "already_configured"
                    else:
                        return self.async_update_reload_and_abort(
                            entry,
                            unique_id=normalized_url,
                            title=normalized_url,
                            data_updates={
                                CONF_URL: normalized_url,
                                CONF_PASSWORD: password,
                                CONF_VERIFY_SSL: verify_ssl,
                            },
                        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_URL,
                        default=entry.data[CONF_URL],
                    ): str,
                    vol.Required(CONF_PASSWORD): vol.All(
                        str,
                        vol.Length(min=1),
                    ),
                    vol.Optional(
                        CONF_VERIFY_SSL,
                        default=entry.data.get(CONF_VERIFY_SSL, True),
                    ): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm new Pi-hole credentials."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            try:
                await _async_validate(
                    self.hass,
                    entry.data[CONF_URL],
                    str(user_input[CONF_PASSWORD]),
                    bool(user_input.get(CONF_VERIFY_SSL, True)),
                )
            except PiHoleAuthError:
                _LOGGER.warning("Pi-hole reauthentication failed")
                errors["base"] = "invalid_auth"
            except PiHolePermissionError:
                _LOGGER.error("Pi-hole API permission denied")
                errors["base"] = "permission_denied"
            except PiHoleRateLimitError:
                _LOGGER.error("Pi-hole API rate limit reached")
                errors["base"] = "rate_limited"
            except PiHoleUnsupportedError:
                _LOGGER.error("Pi-hole API v6 is not available")
                errors["base"] = "unsupported_api"
            except PiHoleError:
                _LOGGER.exception("Pi-hole reauthentication failed")
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_PASSWORD: str(user_input[CONF_PASSWORD]),
                        CONF_VERIFY_SSL: bool(
                            user_input.get(CONF_VERIFY_SSL, True)
                        ),
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): vol.All(
                        str,
                        vol.Length(min=1),
                    ),
                    vol.Optional(
                        CONF_VERIFY_SSL,
                        default=entry.data.get(CONF_VERIFY_SSL, True),
                    ): bool,
                }
            ),
            errors=errors,
        )


class PiHoleOptionsFlow(config_entries.OptionsFlow):
    """Handle options for Pi-hole Client Groups."""

    def __init__(self) -> None:
        self._selected_client = ""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show the options menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["global", "client", "remove"],
        )

    async def async_step_global(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Configure the global group pair."""
        errors: dict[str, str] = {}
        api = self.config_entry.runtime_data.api
        connection_error = False
        try:
            groups = await api.async_get_groups()
        except PiHolePermissionError:
            _LOGGER.error("Pi-hole API permission denied")
            errors["base"] = "permission_denied"
            connection_error = True
            groups = []
        except PiHoleRateLimitError:
            _LOGGER.error("Pi-hole API rate limit reached")
            errors["base"] = "rate_limited"
            connection_error = True
            groups = []
        except PiHoleUnsupportedError:
            _LOGGER.error("Pi-hole API v6 is not available")
            errors["base"] = "unsupported_api"
            connection_error = True
            groups = []
        except PiHoleError as err:
            _LOGGER.exception("Unable to fetch Pi-hole groups")
            errors["base"] = "cannot_connect"
            connection_error = True
            groups = []
        choices = _group_choices(groups)
        current = self.config_entry.options.get(CONF_GLOBAL, {})

        if user_input is not None:
            enabled = int(user_input[CONF_ENABLED_GROUP])
            disabled = int(user_input[CONF_DISABLED_GROUP])
            if enabled == disabled:
                errors["base"] = "groups_must_differ"
            else:
                options = dict(self.config_entry.options)
                options[CONF_GLOBAL] = {
                    CONF_ENABLED_GROUP: enabled,
                    CONF_DISABLED_GROUP: disabled,
                }
                return self.async_create_entry(title="", data=options)

        if not connection_error and len(choices) < 2:
            errors["base"] = "not_enough_groups"

        return self.async_show_form(
            step_id="global",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ENABLED_GROUP,
                        default=_default_choice(
                            choices,
                            current.get(CONF_ENABLED_GROUP),
                        ),
                    ): vol.In(choices),
                    vol.Required(
                        CONF_DISABLED_GROUP,
                        default=_default_choice(
                            choices,
                            current.get(CONF_DISABLED_GROUP),
                        ),
                    ): vol.In(choices),
                }
            ),
            errors=errors,
        )

    async def async_step_client(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Select a client for a group override."""
        errors: dict[str, str] = {}
        api = self.config_entry.runtime_data.api
        connection_error = False
        try:
            clients = await api.async_get_clients()
        except PiHolePermissionError:
            _LOGGER.error("Pi-hole API permission denied")
            errors["base"] = "permission_denied"
            connection_error = True
            clients = []
        except PiHoleRateLimitError:
            _LOGGER.error("Pi-hole API rate limit reached")
            errors["base"] = "rate_limited"
            connection_error = True
            clients = []
        except PiHoleUnsupportedError:
            _LOGGER.error("Pi-hole API v6 is not available")
            errors["base"] = "unsupported_api"
            connection_error = True
            clients = []
        except PiHoleError as err:
            _LOGGER.exception("Unable to fetch Pi-hole clients")
            errors["base"] = "cannot_connect"
            connection_error = True
            clients = []
        choices = _client_choices(clients)

        if user_input is not None:
            self._selected_client = str(user_input[CONF_CLIENT])
            return await self.async_step_client_groups()

        if not connection_error and not choices:
            errors["base"] = "no_clients"

        return self.async_show_form(
            step_id="client",
            data_schema=vol.Schema({vol.Required(CONF_CLIENT): vol.In(choices)}),
            errors=errors,
        )

    async def async_step_client_groups(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Configure a per-client group pair."""
        errors: dict[str, str] = {}
        api = self.config_entry.runtime_data.api
        connection_error = False
        try:
            groups = await api.async_get_groups()
        except PiHolePermissionError:
            _LOGGER.error("Pi-hole API permission denied")
            errors["base"] = "permission_denied"
            connection_error = True
            groups = []
        except PiHoleRateLimitError:
            _LOGGER.error("Pi-hole API rate limit reached")
            errors["base"] = "rate_limited"
            connection_error = True
            groups = []
        except PiHoleUnsupportedError:
            _LOGGER.error("Pi-hole API v6 is not available")
            errors["base"] = "unsupported_api"
            connection_error = True
            groups = []
        except PiHoleError as err:
            _LOGGER.exception("Unable to fetch Pi-hole groups")
            errors["base"] = "cannot_connect"
            connection_error = True
            groups = []
        choices = _group_choices(groups)
        overrides = self.config_entry.options.get(CONF_CLIENT_OVERRIDES, {})
        current = overrides.get(
            self._selected_client,
            self.config_entry.options.get(CONF_GLOBAL, {}),
        )

        if user_input is not None:
            enabled = int(user_input[CONF_ENABLED_GROUP])
            disabled = int(user_input[CONF_DISABLED_GROUP])
            if enabled == disabled:
                errors["base"] = "groups_must_differ"
            else:
                options = dict(self.config_entry.options)
                updated = dict(overrides)
                updated[self._selected_client] = {
                    CONF_ENABLED_GROUP: enabled,
                    CONF_DISABLED_GROUP: disabled,
                }
                options[CONF_CLIENT_OVERRIDES] = updated
                return self.async_create_entry(title="", data=options)

        if not connection_error and len(choices) < 2:
            errors["base"] = "not_enough_groups"

        return self.async_show_form(
            step_id="client_groups",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ENABLED_GROUP,
                        default=_default_choice(
                            choices,
                            current.get(CONF_ENABLED_GROUP),
                        ),
                    ): vol.In(choices),
                    vol.Required(
                        CONF_DISABLED_GROUP,
                        default=_default_choice(
                            choices,
                            current.get(CONF_DISABLED_GROUP),
                        ),
                    ): vol.In(choices),
                }
            ),
            errors=errors,
        )

    async def async_step_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Remove a per-client override."""
        errors: dict[str, str] = {}
        overrides = self.config_entry.options.get(CONF_CLIENT_OVERRIDES, {})

        if user_input is not None:
            client = str(user_input[CONF_CLIENT])
            updated = dict(overrides)
            updated.pop(client, None)
            options = dict(self.config_entry.options)
            options[CONF_CLIENT_OVERRIDES] = updated
            return self.async_create_entry(title="", data=options)

        if not overrides:
            errors["base"] = "no_overrides"

        return self.async_show_form(
            step_id="remove",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_CLIENT): vol.In(
                        {client: client for client in overrides}
                    )
                }
            ),
            errors=errors,
        )
