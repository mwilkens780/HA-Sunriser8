"""Select: weather profile per channel."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import SunriserError
from .coordinator import SunriserConfigEntry, SunriserCoordinator
from .entity import SunriserEntity, channel_label

NO_PROFILE = "Kein Wetterprofil"


async def async_setup_entry(
    hass: HomeAssistant, entry: SunriserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        ChannelProfileSelect(coordinator, n) for n in range(1, coordinator.channel_count + 1)
    )


class ChannelProfileSelect(SunriserEntity, SelectEntity):
    _attr_translation_key = "channel_profile"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:weather-partly-cloudy"

    def __init__(self, coordinator: SunriserCoordinator, number: int) -> None:
        super().__init__(coordinator, f"ch{number}_weather_profile")
        self._number = number
        self._attr_translation_placeholders = {"channel": channel_label(coordinator, number)}

    @property
    def options(self) -> list[str]:
        return [NO_PROFILE, *self.coordinator.data.profiles.values()]

    @property
    def current_option(self) -> str | None:
        ch = self.coordinator.data.channels.get(self._number)
        if ch is None:
            return None
        if ch.weather_profile <= 0:
            return NO_PROFILE
        return self.coordinator.data.profiles.get(ch.weather_profile, NO_PROFILE)

    async def async_select_option(self, option: str) -> None:
        if option == NO_PROFILE:
            pid = 0
        else:
            ids = [pid for pid, name in self.coordinator.data.profiles.items() if name == option]
            if not ids:
                raise HomeAssistantError(f"SunRiser: Unbekanntes Wetterprofil {option}")
            pid = ids[0]
        try:
            await self.coordinator.api.set_config({f"pwm#{self._number}#weather": pid})
        except SunriserError as err:
            raise HomeAssistantError(f"SunRiser: {err}") from err
        self.coordinator.data.channels[self._number].weather_profile = pid
        # The effect switches may now refer to another profile.
        self.coordinator.request_config_refresh()
        await self.coordinator.async_request_refresh()
