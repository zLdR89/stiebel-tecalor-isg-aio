"""Konstanten der Stiebel/Tecalor ISG All-in-One Integration."""

from __future__ import annotations

DOMAIN = "stiebel_isg_aio"

ATTR_MANUFACTURER = "Tecalor / Stiebel Eltron"
DEVICE_NAME = "ISG"  # markenneutral -> Entity-IDs z.B. sensor.isg_outside_temperature
ENTRY_TITLE = "Stiebel Eltron / Tecalor ISG"

CONF_MODBUS_PORT = "port"
CONF_MODBUS_INTERVAL = "modbus_scan_interval"
CONF_WEBUI_HOST = "webui_host"
CONF_WEBUI_INTERVAL = "webui_scan_interval"
CONF_AUTOLOCK_MINUTES = "webui_write_autolock_minutes"

DEFAULT_PORT = 502
DEFAULT_MODBUS_INTERVAL = 30
DEFAULT_WEBUI_INTERVAL = 600
DEFAULT_AUTOLOCK_MINUTES = 15
# 1 = Standard von modbus_connection, am echten ISG (2026-11-06) bestätigt.
UNIT_ID = 1

WEBUI_TIMEOUT = 15

EVENT_WRITE = "stiebel_isg_aio_write"

SOURCE_MODBUS = "modbus"
SOURCE_WEBUI = "webui"

RESULT_OK = "ok"
RESULT_WARNING = "ok_warning"
RESULT_REJECTED = "rejected"
RESULT_ERROR = "error"

ISSUE_VERSION_NOT_TESTED = "isg_web_version_not_tested"

PLATFORMS = ["sensor", "binary_sensor", "climate", "number", "select", "switch", "lock"]
