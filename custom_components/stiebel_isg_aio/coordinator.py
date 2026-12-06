"""Coordinatoren: Modbus (pystiebeleltron, 30 s) + WebUI (GET-Scrape 600 s, POST save.php gated)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
import json
import logging
import re
from typing import Any

import aiohttp
from modbus_connection import ModbusError, ModbusUnit
from pystiebeleltron import ControllerModel, StiebelEltronModbusError
from pystiebeleltron.lwz import LwzStiebelEltronAPI

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, WEBUI_TIMEOUT
from .errors import isg_error
from .webui_params import PAGES, PARAMS, TESTED_ISG_WEB_VERSIONS

_LOGGER = logging.getLogger(__name__)

SUPPORTED_MODELS = (ControllerModel.LWZ, ControllerModel.LWZ_x04_SOL)


class ModbusCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Pollt die LWZ-Register; Entities lesen per Accessor aus der Lib."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry,
        unit: ModbusUnit,
        model: ControllerModel,
        interval_s: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_modbus",
            config_entry=entry,
            update_interval=timedelta(seconds=interval_s),
            always_update=True,
        )
        self.model = model
        self.api = LwzStiebelEltronAPI(unit)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            await self.api.async_update()
        except (ModbusError, StiebelEltronModbusError) as err:
            raise UpdateFailed(err) from err
        return {}

    def get_value(self, accessor: Callable[[LwzStiebelEltronAPI], Any]) -> Any:
        """Wert per Accessor; fehlend/UNAVAILABLE/Fehler => None (Entity unavailable)."""
        try:
            return accessor(self.api)
        except (StiebelEltronModbusError, AttributeError, ValueError, KeyError):
            return None

    def has_value(self, accessor: Callable[[LwzStiebelEltronAPI], Any]) -> bool:
        return self.get_value(accessor) is not None

    async def write_component_value(
        self, component: str, field: str, value: int | float
    ) -> None:
        """Muster pail23: getattr(api, component).write(field, value)."""
        component_obj = getattr(self.api, component, None)
        if component_obj is None or not hasattr(component_obj, field):
            raise isg_error(
                HomeAssistantError, "write_target_unsupported", target=f"{component}.{field}"
            )
        try:
            await component_obj.write(field, value)
        except ValueError as err:
            raise isg_error(
                ServiceValidationError, "invalid_modbus_value", value=value, field=field, error=err
            ) from err
        except (ModbusError, StiebelEltronModbusError) as err:
            raise isg_error(HomeAssistantError, "modbus_write_failed", field=field) from err


# ---- WebUI ----------------------------------------------------------------


def extract_value(html: str, vid: str) -> str | None:
    """Liefert den Wert (KOMMA -> PUNKT) oder None bei leer/'?'/fehlend."""
    m = re.search(r"jsvalues\['" + re.escape(vid) + r"'\]\['val'\]='([^']*)'", html)
    if not m:
        return None
    raw = m.group(1).strip()
    if raw in ("", "?"):
        return None
    return raw.replace(",", ".")


def extract_isg_web_version(html: str) -> str | None:
    """ISG-Web-Version aus dem Footer, z.B. 'v12.2.2' (Versions-Gate)."""
    m = re.search(r'versionsNummer["\']?\s*>?\s*(v[\d.]+)', html)
    return m.group(1) if m else None


def ha_float_to_webui(value: float, vtype: str = "float") -> str:
    """HA-Wert (Punkt) -> WebUI-String (Komma), typ-bewusst (getValidcode)."""
    if vtype == "int":
        return str(int(round(value)))
    if vtype == "double":
        return f"{value:.2f}".replace(".", ",")
    return f"{value:.1f}".replace(".", ",")


def build_save_body(vid: str, value_with_comma: str) -> dict[str, str]:
    """Form-Body für save.php: data=[{"name":<vid>,"value":<wert>}]."""
    return {
        "data": json.dumps([{"name": vid, "value": value_with_comma}], ensure_ascii=False)
    }


def is_version_tested(version: str | None) -> bool:
    """Versions-Gate: nur Versionen aus der Allowlist sind schreibfähig."""
    return version is not None and version in TESTED_ISG_WEB_VERSIONS


@dataclass
class WebUiData:
    """Ergebnis eines Update-Zyklus."""

    values: dict[str, str | None] = field(default_factory=dict)  # vid -> Wert|None
    version: str | None = None


class WebUiWriteError(Exception):
    """save.php hat den Wert abgelehnt oder war nicht erreichbar."""


class WebUiCoordinator(DataUpdateCoordinator[WebUiData]):
    """Pollt die ISG-WebUI; jede Seite je Zyklus genau einmal."""

    def __init__(
        self, hass: HomeAssistant, entry, host: str, interval_s: int
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_webui",
            config_entry=entry,
            update_interval=timedelta(seconds=interval_s),
        )
        self.host = host
        self._save_lock = asyncio.Lock()  # saveChangeRunning: kein paralleles Schreiben

    @property
    def isg_web_version(self) -> str | None:
        return self.data.version if self.data else None

    @property
    def version_ok(self) -> bool:
        return is_version_tested(self.isg_web_version)

    async def _fetch_page(self, page: str) -> str:
        session = async_get_clientsession(self.hass)
        async with asyncio.timeout(WEBUI_TIMEOUT):
            resp = await session.get(f"http://{self.host}/?s={page}")
            resp.raise_for_status()
            return await resp.text(errors="ignore")

    async def async_probe(self) -> str | None:
        """Einmaliger GET (Config-Flow-Probe); liefert die ISG-Web-Version."""
        html = await self._fetch_page(PAGES[0])
        return extract_isg_web_version(html)

    async def _async_update_data(self) -> WebUiData:
        data = WebUiData()
        pages: dict[str, str] = {}
        for page in PAGES:
            try:
                pages[page] = await self._fetch_page(page)
            except (aiohttp.ClientError, TimeoutError) as err:
                raise UpdateFailed(f"WebUI-Seite {page} nicht lesbar: {err}") from err
        for html in pages.values():
            data.version = data.version or extract_isg_web_version(html)
        for p in PARAMS:
            data.values[p.vid] = extract_value(pages[p.page], p.vid)
        return data

    async def async_write(self, vid: str, value_with_comma: str) -> dict:
        """POST save.php. Aufrufer hat Lock/Gate/Range bereits geprüft."""
        async with self._save_lock:
            session = async_get_clientsession(self.hass)
            try:
                async with asyncio.timeout(WEBUI_TIMEOUT):
                    resp = await session.post(
                        f"http://{self.host}/save.php",
                        data=build_save_body(vid, value_with_comma),
                    )
                    resp.raise_for_status()
                    text = await resp.text(errors="ignore")
                result = json.loads(text)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise WebUiWriteError(str(err)) from err
        if not isinstance(result, dict) or result.get("errors"):
            msg = result.get("message") if isinstance(result, dict) else text
            raise WebUiWriteError(str(msg or result))
        return result
