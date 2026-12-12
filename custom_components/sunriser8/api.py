"""Client for the SunRiser 8 LED controller (LEDaquaristik).

All traffic is MessagePack over HTTP/1.1, see
https://github.com/LEDaquaristik/sunriser (SUNRISER8_API_DE.md,
SunRiser8_Config_keys.md).

The embedded web server is weak: requests are serialised through a lock,
kept small, and config reads (POST /) are done rarely. Every config write
(PUT /) makes the device save to SD and reload, so only write on real changes.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import aiohttp
import msgpack

DEFAULT_PWM_MAX = 1000
DEFAULT_SERVICE_VALUE = 1000
EFFECTS = ("thunder", "moon", "clouds", "rain")

_HEADERS = {
    "Content-Type": "application/x-msgpack",
    "Accept": "application/x-msgpack",
    "Connection": "close",
}


class SunriserError(Exception):
    """The device could not be reached or answered with an error."""


def effect_key(profile_id: int, effect: str) -> str:
    return f"weather#setup#{profile_id}#{effect}#activated"


def config_keys(channels: int) -> list[str]:
    """Config keys the integration needs, read in one request."""
    keys = ["weather#web", "sensors#web", "service_value", "hostname"]
    for i in range(1, channels + 1):
        keys += [
            f"pwm#{i}#name",
            f"pwm#{i}#color",
            f"pwm#{i}#max",
            f"pwm#{i}#weather",
        ]
    return keys


def parse_weather_profiles(raw: Any) -> dict[int, str]:
    """weather#web is a JSON string: [{"id": 1, "name": "..."}]."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    profiles: dict[int, str] = {}
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and int(item.get("id") or 0) > 0:
            pid = int(item["id"])
            profiles[pid] = str(item.get("name") or f"#{pid}")
    return dict(sorted(profiles.items()))


def parse_sensor_info(raw: Any) -> dict[str, dict[str, Any]]:
    """sensors#web is a JSON string: {rom: {unit, unitcomma, sorting, name}}."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


class SunriserApi:
    """Minimal async client; one request at a time."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int = 80, timeout: float = 8) -> None:
        self._session = session
        self._base = f"http://{host}:{port}"
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._lock = asyncio.Lock()

    async def _request(self, method: str, path: str, body: Any = None) -> Any:
        data = msgpack.packb(body, use_bin_type=False) if body is not None else None
        async with self._lock:
            try:
                async with self._session.request(
                    method, self._base + path, data=data, headers=_HEADERS, timeout=self._timeout
                ) as resp:
                    if resp.status >= 400:
                        raise SunriserError(f"HTTP {resp.status} on {method} {path}")
                    raw = await resp.read()
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise SunriserError(f"{method} {path}: {err!r}") from err
        if not raw:
            return {}
        try:
            return msgpack.unpackb(raw, raw=False, strict_map_key=False)
        except Exception as err:  # noqa: BLE001 - any decode error means a bad answer
            raise SunriserError(f"Invalid MessagePack from {path}") from err

    async def get_state(self) -> dict[str, Any]:
        """GET /state: pwms, service_mode (0 or start time), sensors {rom: [device, raw]}."""
        data = await self._request("GET", "/state")
        return data if isinstance(data, dict) else {}

    async def get_config(self, keys: list[str]) -> dict[str, Any]:
        """POST / with a key list; unset keys come back as None."""
        data = await self._request("POST", "/", list(keys))
        return data if isinstance(data, dict) else {}

    async def set_config(self, values: dict[str, Any]) -> None:
        """PUT / key => value. The device saves to SD and reloads its config."""
        await self._request("PUT", "/", values)

    async def set_service_mode(self, active: bool, service_value: int) -> None:
        body = {"service_mode": 1, "service_value": service_value} if active else {"service_mode": 0}
        await self._request("PUT", "/state", body)

    async def set_pwms(self, pwms: dict[int, int]) -> None:
        """Function test: hold these values for one minute, then the planner takes over."""
        await self._request("PUT", "/state", {"pwms": {str(k): int(v) for k, v in pwms.items()}})
