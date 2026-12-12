"""Constants for the SunRiser 8 integration."""

from datetime import timedelta

DOMAIN = "sunriser8"

CONF_CHANNELS = "channels"
DEFAULT_PORT = 80
DEFAULT_CHANNELS = 4

# /state is cheap (~30 ms); the device's own web UI polls about every 15 s.
SCAN_INTERVAL = timedelta(seconds=30)
# Config (POST /) is ~10x slower and practically never changes.
CONFIG_REFRESH = timedelta(minutes=15)
# Pause before the one retry of a failed poll.
RETRY_DELAY = 3
