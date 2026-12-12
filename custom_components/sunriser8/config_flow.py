"""Config flow for the SunRiser 8."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SunriserApi, SunriserError
from .const import CONF_CHANNELS, DEFAULT_CHANNELS, DEFAULT_PORT, DOMAIN


class SunriserConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            api = SunriserApi(async_get_clientsession(self.hass), host, user_input[CONF_PORT])
            try:
                state = await api.get_state()
                cfg = await api.get_config(["hostname"])
            except SunriserError:
                errors["base"] = "cannot_connect"
            else:
                if "pwms" not in state:
                    errors["base"] = "not_sunriser"
                else:
                    await self.async_set_unique_id(str(cfg.get("hostname") or state.get("lan_ip") or host))
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]})
                    return self.async_create_entry(
                        title="SunRiser 8",
                        data={**user_input, CONF_HOST: host},
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(int, vol.Range(min=1, max=65535)),
                vol.Required(CONF_CHANNELS, default=DEFAULT_CHANNELS): vol.All(int, vol.Range(min=1, max=8)),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
