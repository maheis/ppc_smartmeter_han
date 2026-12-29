from __future__ import annotations

import logging
from typing import Any

import requests
from requests.auth import HTTPDigestAuth
from requests.exceptions import RequestException
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_VERIFY_SSL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class PpcSmartmeterHanConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for PPC Smartmeter HAN."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> PpcSmartmeterHanOptionsFlow:
        """Create the options flow."""
        return PpcSmartmeterHanOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HOST].strip())
            self._abort_if_unique_id_configured()

            try:
                await self.hass.async_add_executor_job(self._test_connection, user_input)
            except RequestException as err:
                _LOGGER.warning("PPC Smartmeter HAN connection error: %s", err)
                errors["base"] = "cannot_connect"
            except Exception as err:
                _LOGGER.exception(
                    "PPC Smartmeter HAN unexpected error during setup: %s", err
                )
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=f"Smartmeter ({user_input[CONF_HOST].strip()})",
                    data=user_input,
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=user_input[CONF_HOST] if user_input else "192.168.1.200",
                ): str,
                vol.Required(
                    CONF_USERNAME,
                    default=user_input[CONF_USERNAME] if user_input else "",
                ): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(
                    CONF_VERIFY_SSL,
                    default=user_input.get(CONF_VERIFY_SSL, False)
                    if user_input
                    else False,
                ): bool,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    def _test_connection(data: dict[str, Any]) -> None:
        host = data[CONF_HOST].strip()
        username = data[CONF_USERNAME]
        password = data[CONF_PASSWORD]
        verify_ssl = data.get(CONF_VERIFY_SSL, False)

        url = f"https://{host}/cgi-bin/hanservice.cgi"
        auth = HTTPDigestAuth(username, password)

        with requests.Session() as session:
            session.verify = verify_ssl
            resp = session.get(url, auth=auth, timeout=DEFAULT_TIMEOUT)
            resp.raise_for_status()


class PpcSmartmeterHanOptionsFlow(config_entries.OptionsFlowWithReload):
    """Configure the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=self.config_entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                ): vol.All(int, vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL))
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
