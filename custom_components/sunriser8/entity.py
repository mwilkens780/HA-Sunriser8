"""Base entity for the SunRiser 8."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SunriserCoordinator


class SunriserEntity(CoordinatorEntity[SunriserCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SunriserCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        host = entry.data[CONF_HOST]
        port = entry.data[CONF_PORT]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="SunRiser 8",
            manufacturer="LEDaquaristik",
            model="SunRiser 8",
            configuration_url=f"http://{host}" + ("" if port == 80 else f":{port}"),
        )


def channel_label(coordinator: SunriserCoordinator, number: int) -> str:
    """'1 (5500K)' or the name given in the device's web UI."""
    ch = coordinator.data.channels.get(number)
    if ch and ch.name:
        return ch.name
    if ch and ch.color:
        return f"{number} ({format_color(ch.color)})"
    return str(number)


def format_color(color: str) -> str:
    """'5500k' -> '5500 K', '465nm' -> '465 nm'."""
    c = color.strip().lower()
    if c.endswith("nm"):
        return f"{c[:-2].strip()} nm"
    if c.endswith("k"):
        return f"{c[:-1].strip()} K"
    return color
