"""Switches: maintenance mode and the weather effects of the active profile."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import EFFECTS, SunriserError, effect_key
from .coordinator import SunriserConfigEntry, SunriserCoordinator
from .entity import SunriserEntity

EFFECT_ICONS = {
    "thunder": "mdi:weather-lightning",
    "moon": "mdi:weather-night",
    "clouds": "mdi:weather-cloudy",
    "rain": "mdi:weather-pouring",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: SunriserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [MaintenanceSwitch(coordinator)] + [EffectSwitch(coordinator, effect) for effect in EFFECTS]
    )


class MaintenanceSwitch(SunriserEntity, SwitchEntity):
    """Service mode: all LEDs go to the service value until switched off."""

    _attr_translation_key = "maintenance"
    _attr_icon = "mdi:wrench"

    def __init__(self, coordinator: SunriserCoordinator) -> None:
        super().__init__(coordinator, "maintenance")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.service_mode

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.api.set_service_mode(on, self.coordinator.data.service_value)
        except SunriserError as err:
            raise HomeAssistantError(f"SunRiser: {err}") from err
        self.coordinator.data.service_mode = on
        self.coordinator.async_update_listeners()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class EffectSwitch(SunriserEntity, SwitchEntity):
    """Effect of the weather profile used by the first channel that has one."""

    def __init__(self, coordinator: SunriserCoordinator, effect: str) -> None:
        super().__init__(coordinator, f"effect_{effect}")
        self._effect = effect
        self._attr_translation_key = f"effect_{effect}"
        self._attr_icon = EFFECT_ICONS[effect]

    @property
    def available(self) -> bool:
        # Effects belong to a weather profile; without one, writing has no effect.
        return super().available and self.coordinator.data.effect_profile > 0

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.effects.get(self._effect, False)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        pid = data.effect_profile
        return {"weather_profile": data.profiles.get(pid) if pid else None}

    async def _set(self, on: bool) -> None:
        profile = self.coordinator.data.effect_profile
        if profile <= 0:
            raise HomeAssistantError("SunRiser: Keinem Kanal ist ein Wetterprofil zugewiesen")
        try:
            await self.coordinator.api.set_config({effect_key(profile, self._effect): on})
        except SunriserError as err:
            raise HomeAssistantError(f"SunRiser: {err}") from err
        self.coordinator.data.effects[self._effect] = on
        self.coordinator.async_update_listeners()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
