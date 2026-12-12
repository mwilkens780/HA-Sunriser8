"""Polling coordinator for the SunRiser 8."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import math
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    DEFAULT_PWM_MAX,
    DEFAULT_SERVICE_VALUE,
    EFFECTS,
    SunriserApi,
    SunriserError,
    config_keys,
    effect_key,
    parse_sensor_info,
    parse_weather_profiles,
)
from .const import CONF_CHANNELS, CONFIG_REFRESH, DOMAIN, RETRY_DELAY, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass
class Channel:
    number: int
    name: str | None
    color: str | None
    pwm_max: int
    weather_profile: int
    pwm: int = 0

    @property
    def percent(self) -> int:
        return max(0, min(100, round(self.pwm / self.pwm_max * 100)))

    @property
    def rgb(self) -> tuple[int, int, int] | None:
        return color_to_rgb(self.color)


@dataclass
class Temperature:
    rom: str
    name: str
    sorting: int
    value: float | None = None


@dataclass
class SunriserData:
    """Everything the entities need."""

    hostname: str | None = None
    channels: dict[int, Channel] = field(default_factory=dict)
    profiles: dict[int, str] = field(default_factory=dict)
    sensor_info: dict[str, dict[str, Any]] = field(default_factory=dict)
    temperatures: dict[str, Temperature] = field(default_factory=dict)
    effects: dict[str, bool] = field(default_factory=dict)
    service_mode: bool = False
    service_value: int = DEFAULT_SERVICE_VALUE
    state: dict[str, Any] = field(default_factory=dict)

    @property
    def effect_profile(self) -> int:
        """The weather profile the effect switches act on: the first channel that has one."""
        for ch in self.channels.values():
            if ch.weather_profile > 0:
                return ch.weather_profile
        return 0


type SunriserConfigEntry = ConfigEntry[SunriserCoordinator]


class SunriserCoordinator(DataUpdateCoordinator[SunriserData]):
    """Reads /state every poll and the config every CONFIG_REFRESH."""

    config_entry: SunriserConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SunriserConfigEntry, api: SunriserApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.api = api
        self.channel_count: int = entry.data[CONF_CHANNELS]
        self._data = SunriserData()
        self._config_ts = None

    def request_config_refresh(self) -> None:
        """Read the config again on the next poll (after own changes)."""
        self._config_ts = None

    async def _async_update_data(self) -> SunriserData:
        try:
            try:
                state = await self.api.get_state()
            except SunriserError as err:
                # A single lost request (Wi-Fi hiccup, slow DNS) should not make
                # every entity unavailable: try once more before giving up.
                _LOGGER.debug("Retrying /state after error: %s", err)
                await asyncio.sleep(RETRY_DELAY)
                state = await self.api.get_state()
            now = dt_util.utcnow()
            if self._config_ts is None or now - self._config_ts >= CONFIG_REFRESH:
                await self._read_config()
                self._config_ts = now
        except SunriserError as err:
            raise UpdateFailed(str(err)) from err

        self._apply_state(state)
        return self._data

    async def _read_config(self) -> None:
        cfg = await self.api.get_config(config_keys(self.channel_count))
        data = self._data
        data.hostname = cfg.get("hostname") or data.hostname
        data.profiles = parse_weather_profiles(cfg.get("weather#web"))
        data.sensor_info = parse_sensor_info(cfg.get("sensors#web"))
        data.service_value = int(cfg.get("service_value") or 0) or DEFAULT_SERVICE_VALUE
        for i in range(1, self.channel_count + 1):
            old = data.channels.get(i)
            data.channels[i] = Channel(
                number=i,
                name=cfg.get(f"pwm#{i}#name") or None,
                color=cfg.get(f"pwm#{i}#color") or None,
                pwm_max=int(cfg.get(f"pwm#{i}#max") or 0) or DEFAULT_PWM_MAX,
                weather_profile=int(cfg.get(f"pwm#{i}#weather") or 0),
                pwm=old.pwm if old else 0,
            )
        profile = data.effect_profile
        if profile > 0:
            raw = await self.api.get_config([effect_key(profile, e) for e in EFFECTS])
            data.effects = {e: bool(raw.get(effect_key(profile, e))) for e in EFFECTS}
        else:
            data.effects = {e: False for e in EFFECTS}

    def _apply_state(self, state: dict[str, Any]) -> None:
        data = self._data
        data.state = state
        pwms = state.get("pwms") or {}
        for i, ch in data.channels.items():
            ch.pwm = int(pwms.get(str(i), pwms.get(i, 0)) or 0)
        if "service_mode" in state:
            data.service_mode = int(state.get("service_mode") or 0) != 0

        # sensors = {rom: [device, raw]}; device 1 = DS1820 temperature.
        for rom, desc in (state.get("sensors") or {}).items():
            if not isinstance(desc, (list, tuple)) or len(desc) < 2 or not isinstance(desc[1], (int, float)):
                continue
            rom = str(rom)
            info = data.sensor_info.get(rom, {})
            device = int(desc[0])
            if device != 1 and int(info.get("unit") or 0) != 1:
                continue
            comma = int(info.get("unitcomma", 1 if device == 1 else 0) or 0)
            temp = data.temperatures.get(rom)
            if temp is None:
                temp = data.temperatures[rom] = Temperature(
                    rom=rom,
                    name=str(info.get("name") or rom),
                    sorting=int(info.get("sorting") or 0),
                )
            temp.value = round(desc[1] / (10**comma), 2)


# ─── Colours: the device reports "5500k" or "465nm" ──────────────────────────


def color_to_rgb(color: str | None) -> tuple[int, int, int] | None:
    if not color:
        return None
    color = color.strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{6})", color):
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    if m := re.fullmatch(r"(\d+)\s*k", color):
        return _kelvin_to_rgb(int(m.group(1)))
    if m := re.fullmatch(r"(\d+)\s*nm", color):
        return _wavelength_to_rgb(int(m.group(1)))
    return None


def _kelvin_to_rgb(kelvin: int) -> tuple[int, int, int]:
    t = max(1000, min(40000, kelvin)) / 100
    red = 255 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    green = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    if t >= 66:
        blue = 255.0
    elif t <= 19:
        blue = 0.0
    else:
        blue = 138.5177312231 * math.log(t - 10) - 305.0447927307
    return tuple(int(max(0, min(255, round(c)))) for c in (red, green, blue))  # type: ignore[return-value]


def _wavelength_to_rgb(nm: int) -> tuple[int, int, int]:
    wl = max(380, min(780, nm))
    r = g = b = 0.0
    if wl < 440:
        r, b = -(wl - 440) / 60, 1.0
    elif wl < 490:
        g, b = (wl - 440) / 50, 1.0
    elif wl < 510:
        g, b = 1.0, -(wl - 510) / 20
    elif wl < 580:
        r, g = (wl - 510) / 70, 1.0
    elif wl < 645:
        r, g = 1.0, -(wl - 645) / 65
    else:
        r = 1.0
    if wl < 420:
        f = 0.3 + 0.7 * (wl - 380) / 40
    elif wl < 701:
        f = 1.0
    else:
        f = 0.3 + 0.7 * (780 - wl) / 79
    return tuple(int(round(255 * ((c * f) ** 0.8))) if c > 0 else 0 for c in (r, g, b))  # type: ignore[return-value]
