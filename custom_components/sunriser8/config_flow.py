"""Config flow for the SunRiser 8."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SunriserApi, SunriserError
from .const import CONF_CHANNELS, DEFAULT_CHANNELS, DEFAULT_PORT, DOMAIN


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                int, vol.Range(min=1, max=65535)
            ),
            vol.Required(CONF_CHANNELS, default=defaults.get(CONF_CHANNELS, DEFAULT_CHANNELS)): vol.All(
                int, vol.Range(min=1, max=8)
            ),
        }
    )


class SunriserConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _probe(self, host: str, port: int) -> tuple[str | None, str | None]:
        """Return (unique_id, error)."""
        api = SunriserApi(async_get_clientsession(self.hass), host, port)
        try:
            state = await api.get_state()
            cfg = await api.get_config(["hostname"])
        except SunriserError:
            return None, "cannot_connect"
        if "pwms" not in state:
            return None, "not_sunriser"
        return str(cfg.get("hostname") or state.get("lan_ip") or host), None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            unique_id, error = await self._probe(host, user_input[CONF_PORT])
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]})
                return self.async_create_entry(title="SunRiser 8", data={**user_input, CONF_HOST: host})

        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change address, port or channel count of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            unique_id, error = await self._probe(host, user_input[CONF_PORT])
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates={**user_input, CONF_HOST: host})

        return self.async_show_form(
            step_id="reconfigure", data_schema=_schema(user_input or dict(entry.data)), errors=errors
        )