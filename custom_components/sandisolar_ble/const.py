from __future__ import annotations

DOMAIN = "sandisolar_ble"

CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 120
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 3600

# "Allow changing inverter settings" (off by default).
CONF_ALLOW_WRITES = "allow_writes"

# Optional cloud account, used only to switch the logger's Bluetooth back on.
CONF_CLOUD_SERVER = "cloud_server"
CONF_CLOUD_USER = "cloud_user"
CONF_CLOUD_PASSWORD = "cloud_password"        # form field only, never stored
CONF_CLOUD_PASSWORD_HASH = "cloud_password_hash"
DEFAULT_CLOUD_SERVER = "eu"
