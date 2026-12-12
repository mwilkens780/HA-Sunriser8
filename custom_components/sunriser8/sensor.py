"""Sensors: brightness per channel and water temperature."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import SunriserConfigEntry, SunriserCoordinator
from .entity import SunriserEntity, channel_label


async def async_setup_entry(
    hass: HomeAssistant, entry: SunriserConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    entities: list[SensorEntity] = [
        ChannelBrightnessSensor(coordinator, n) for n in range(1, coordinator.channel_count + 1)
    ]

    @callback
    def _add_temperatures() -> None:
        new = [TemperatureSensor(coordinator, rom) for rom in coordinator.data.temperatures if rom not in known]
        known.update(t.rom for t in new)  # TemperatureSensor.rom
        if new:
            async_add_entities(new)

    async_add_entities(entities)
    _add_temperatures()
    entry.async_on_unload(coordinator.async_add_listener(_add_temperatures))


class ChannelBrightnessSensor(SunriserEntity, SensorEntity):
    _attr_translation_key = "channel_brightness"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:led-strip-variant"

    def __init__(self, coordinator: SunriserCoordinator, number: int) -> None:
        super().__init__(coordinator, f"ch{number}_brightness")
        self._number = number
        self._attr_translation_placeholders = {"channel": channel_label(coordinator, number)}

    @property
    def native_value(self) -> int | None:
        ch = self.coordinator.data.channels.get(self._number)
        return ch.percent if ch else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ch = self.coordinator.data.channels.get(self._number)
        if not ch:
            return {}
        return {"pwm": ch.pwm, "pwm_max": ch.pwm_max, "color": ch.color, "rgb_color": ch.rgb}


class TemperatureSensor(SunriserEntity, SensorEntity):
    _attr_translation_key = "temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: SunriserCoordinator, rom: str) -> None:
        super().__init__(coordinator, f"temperature_{rom}")
        self.rom = rom
        temps = coordinator.data.temperatures
        # The first sensor (by the device's sorting) is "Wassertemperatur", others are numbered.
        first = min(temps.values(), key=lambda t: (t.sorting, t.rom)).rom if temps else rom
        if rom != first:
            self._attr_translation_key = "temperature_n"
            self._attr_translation_placeholders = {"name": temps[rom].name}

    @property
    def native_value(self) -> float | None:
        t = self.coordinator.data.temperatures.get(self.rom)
        return t.value if t else None
