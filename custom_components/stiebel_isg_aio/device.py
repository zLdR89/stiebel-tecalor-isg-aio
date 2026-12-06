"""Gemeinsame DeviceInfo — genau EIN HA-Gerät pro Config-Entry."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo

from .const import ATTR_MANUFACTURER, DEVICE_NAME, DOMAIN


def build_device_info(
    entry_id: str,
    host: str,
    model: str | None,
    model_id: str | None,
    sw_version: str | None,
    webui_host: str | None,
) -> DeviceInfo:
    """Immer dieselbe Identifier => nie ein zweites Device (auch ohne WebUI)."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        manufacturer=ATTR_MANUFACTURER,
        name=DEVICE_NAME,
        model=model,
        model_id=model_id,
        sw_version=sw_version,
        configuration_url=f"http://{webui_host or host}",
    )
