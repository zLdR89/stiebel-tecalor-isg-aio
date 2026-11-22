"""Diagnose-Download (Einstellungen → Gerät → Diagnose herunterladen)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import IsgConfigEntry
from .const import CONF_WEBUI_HOST

TO_REDACT = {CONF_HOST, CONF_WEBUI_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: IsgConfigEntry
) -> dict[str, Any]:
    runtime = entry.runtime_data
    webui = runtime.webui
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
            "unique_id_set": entry.unique_id is not None,
        },
        "modbus": {
            "model": runtime.modbus.model.name,
            "model_id": runtime.modbus.model.value,
            "last_update_success": runtime.modbus.last_update_success,
            "update_interval_s": runtime.modbus.update_interval.total_seconds()
            if runtime.modbus.update_interval
            else None,
        },
        "webui": None
        if webui is None
        else {
            "isg_web_version": webui.isg_web_version,
            "version_tested": webui.version_ok,
            "last_update_success": webui.last_update_success,
            "values": dict(webui.data.values) if webui.data else None,
        },
        "write_lock": {
            "unlocked": runtime.unlocked,
            "autolock_minutes": runtime.autolock_minutes,
        },
    }
