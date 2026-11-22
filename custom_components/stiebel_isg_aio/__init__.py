"""Stiebel Eltron / Tecalor ISG All-in-One (Modbus + WebUI, ein Gerät)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import logging
import math
from typing import Any

from modbus_connection import ModbusError, ModbusTcpParams
from pystiebeleltron import (
    StiebelEltronModbusError,
    UnknownControllerModelError,
    get_controller_model,
)

from homeassistant.components.modbus import async_get_unit
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import (
    ConfigEntryError,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_AUTOLOCK_MINUTES,
    CONF_MODBUS_INTERVAL,
    CONF_WEBUI_HOST,
    CONF_WEBUI_INTERVAL,
    DEFAULT_AUTOLOCK_MINUTES,
    DEFAULT_MODBUS_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_WEBUI_INTERVAL,
    DOMAIN,
    EVENT_WRITE,
    ISSUE_VERSION_NOT_TESTED,
    PLATFORMS,
    RESULT_ERROR,
    RESULT_OK,
    RESULT_REJECTED,
    RESULT_WARNING,
    SOURCE_MODBUS,
    SOURCE_WEBUI,
    UNIT_ID,
)
from .coordinator_modbus import SUPPORTED_MODELS, ModbusCoordinator
from .coordinator_webui import (
    WebUiCoordinator,
    WebUiWriteError,
    ha_float_to_webui,
    is_version_tested,
)
from .device import build_device_info
from .errors import isg_error
from .webui_params import WebUiParam

_LOGGER = logging.getLogger(__name__)


def merged_config(entry: ConfigEntry) -> dict[str, Any]:
    """Entry-Data + Options (Options gewinnen)."""
    return {**entry.data, **entry.options}


def validate_webui_value(param: WebUiParam, value: float) -> float:
    """Harter Range-/Typ-Check aus webui_params.py. Wirft ServiceValidationError."""
    if not param.writable or param.vmin is None or param.vmax is None:
        raise isg_error(ServiceValidationError, "not_writable", entity=param.object_id)
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise isg_error(ServiceValidationError, "invalid_value", value=repr(value))
    if not param.vmin <= value <= param.vmax:
        raise isg_error(
            ServiceValidationError,
            "out_of_range",
            value=value,
            min=param.vmin,
            max=param.vmax,
            entity=param.object_id,
        )
    step = param.vstep or 1
    steps = (value - param.vmin) / step
    if not math.isclose(steps, round(steps), rel_tol=0, abs_tol=1e-6):
        raise isg_error(
            ServiceValidationError,
            "invalid_step",
            value=value,
            step=step,
            min=param.vmin,
            entity=param.object_id,
        )
    return param.vmin + round(steps) * step


@dataclass
class IsgRuntime:
    """Laufzeitzustand eines Config-Entries (nur im Speicher → Lock startet immer LOCKED)."""

    hass: HomeAssistant
    entry: ConfigEntry
    modbus: ModbusCoordinator
    webui: WebUiCoordinator | None
    device_info: DeviceInfo
    unlocked: bool = False
    _relock_cancel: Callable[[], None] | None = None
    _lock_listeners: list[Callable[[], None]] = field(default_factory=list)

    # ---- Konfiguration -------------------------------------------------
    @property
    def config(self) -> dict[str, Any]:
        return merged_config(self.entry)

    @property
    def autolock_minutes(self) -> int:
        return int(self.config.get(CONF_AUTOLOCK_MINUTES, DEFAULT_AUTOLOCK_MINUTES))

    # ---- Lock ----------------------------------------------------------
    @callback
    def add_lock_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._lock_listeners.append(listener)
        return lambda: self._lock_listeners.remove(listener)

    @callback
    def _notify_lock(self) -> None:
        for listener in list(self._lock_listeners):
            listener()

    @callback
    def async_unlock(self) -> None:
        self.unlocked = True
        self._cancel_relock()
        if self.autolock_minutes > 0:
            self._relock_cancel = async_call_later(
                self.hass, self.autolock_minutes * 60, self._auto_relock
            )
        self._notify_lock()

    @callback
    def async_lock(self) -> None:
        self._cancel_relock()
        self.unlocked = False
        self._notify_lock()

    @callback
    def _auto_relock(self, _now: Any) -> None:
        self._relock_cancel = None
        _LOGGER.info("Schreibschutz: Auto-Re-Lock nach %s min", self.autolock_minutes)
        self.async_lock()

    @callback
    def _cancel_relock(self) -> None:
        if self._relock_cancel is not None:
            self._relock_cancel()
            self._relock_cancel = None

    # ---- Audit ---------------------------------------------------------
    @callback
    def audit(
        self,
        *,
        entity: str,
        old: Any,
        new: Any,
        user: str | None,
        result: str,
        source: str,
        reason: str | None = None,
    ) -> None:
        self.hass.bus.async_fire(
            EVENT_WRITE,
            {
                "entity": entity,
                "old": old,
                "new": new,
                "user": user,
                "result": result,
                "source": source,
                "reason": reason,
            },
        )

    # ---- Schreib-Pipelines --------------------------------------------
    async def async_modbus_write(
        self,
        *,
        entity: str,
        component: str,
        field_name: str,
        old: Any,
        value: float,
        user: str | None,
    ) -> None:
        """Offizielles Modbus-Schreiben (Phase 2). Reihenfolge: Lock → Range (Lib) → Schreiben."""
        base = {"entity": entity, "old": old, "new": value, "user": user, "source": SOURCE_MODBUS}
        if not self.unlocked:
            err = isg_error(HomeAssistantError, "write_locked")
            self.audit(**base, result=RESULT_REJECTED, reason=str(err))
            raise err
        try:
            await self.modbus.write_component_value(component, field_name, value)
        except HomeAssistantError as err:
            self.audit(**base, result=RESULT_REJECTED, reason=str(err))
            raise
        self.audit(**base, result=RESULT_OK)

    async def async_webui_write(
        self,
        *,
        entity: str,
        param: WebUiParam,
        old: Any,
        value: float,
        user: str | None,
    ) -> None:
        """WebUI-Schreiben (Phase 3). Reihenfolge: Versions-Gate → Lock → Range → POST."""
        base = {"entity": entity, "old": old, "new": value, "user": user, "source": SOURCE_WEBUI}

        def reject(err: HomeAssistantError) -> Any:
            self.audit(**base, result=RESULT_REJECTED, reason=str(err))
            raise err

        if self.webui is None:
            reject(isg_error(HomeAssistantError, "webui_unavailable"))
        assert self.webui is not None
        version = self.webui.isg_web_version
        if not is_version_tested(version):
            reject(
                isg_error(HomeAssistantError, "version_not_tested", version=version or "unknown")
            )
        if not self.unlocked:
            reject(isg_error(HomeAssistantError, "write_locked"))
        try:
            checked = validate_webui_value(param, value)
        except ServiceValidationError as err:
            reject(err)
        text = ha_float_to_webui(checked, param.vtype or "float")
        try:
            result = await self.webui.async_write(param.vid, text)
        except WebUiWriteError as err:
            self.audit(**base, result=RESULT_ERROR, reason=str(err))
            raise isg_error(HomeAssistantError, "write_failed", error=err) from err
        self.audit(
            **base,
            result=RESULT_WARNING if result.get("warning") else RESULT_OK,
            reason=result.get("message"),
        )
        await self.webui.async_request_refresh()


type IsgConfigEntry = ConfigEntry[IsgRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: IsgConfigEntry) -> bool:
    """Modbus ist Pflicht; WebUI nur, wenn Host gesetzt und erreichbar."""
    cfg = merged_config(entry)
    host: str = cfg[CONF_HOST]
    port = int(cfg.get(CONF_PORT, DEFAULT_PORT))

    try:
        unit = async_get_unit(hass, entry, ModbusTcpParams(host=host, port=port), UNIT_ID)
        model = await get_controller_model(unit)
    except UnknownControllerModelError as err:
        raise isg_error(ConfigEntryError, "unknown_controller", model_id=err.model_id) from err
    except (StiebelEltronModbusError, ModbusError, HomeAssistantError) as err:
        raise isg_error(
            ConfigEntryNotReady, "modbus_unreachable", host=host, port=port, error=err
        ) from err
    if model not in SUPPORTED_MODELS:
        raise isg_error(ConfigEntryError, "unsupported_controller", model=model.name)

    modbus = ModbusCoordinator(
        hass, entry, unit, model, int(cfg.get(CONF_MODBUS_INTERVAL, DEFAULT_MODBUS_INTERVAL))
    )
    await modbus.async_config_entry_first_refresh()

    webui: WebUiCoordinator | None = None
    webui_host = (cfg.get(CONF_WEBUI_HOST) or "").strip()
    if webui_host:
        candidate = WebUiCoordinator(
            hass, entry, webui_host, int(cfg.get(CONF_WEBUI_INTERVAL, DEFAULT_WEBUI_INTERVAL))
        )
        await candidate.async_refresh()
        if candidate.last_update_success:
            webui = candidate
        else:
            _LOGGER.warning(
                "WebUI %s nicht erreichbar — starte nur mit Modbus (ein Gerät, keine WebUI-Entities)",
                webui_host,
            )

    device_info = build_device_info(
        entry.entry_id,
        host,
        model.name,
        str(model.value),
        webui.isg_web_version if webui else None,
        webui_host if webui else None,
    )
    runtime = IsgRuntime(hass, entry, modbus, webui, device_info)
    entry.runtime_data = runtime

    # Gerät sofort anlegen: genau EIN Device, auch ohne WebUI.
    dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **device_info)

    if webui is not None:
        _sync_version_state(hass, runtime)
        entry.async_on_unload(webui.async_add_listener(lambda: _sync_version_state(hass, runtime)))
    entry.async_on_unload(runtime._cancel_relock)
    entry.async_on_unload(lambda: ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_VERSION_NOT_TESTED}_{entry.entry_id}"))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


@callback
def _sync_version_state(hass: HomeAssistant, runtime: IsgRuntime) -> None:
    """Versions-Gate: Repairs-Issue + Geräte-sw_version nachführen."""
    assert runtime.webui is not None
    version = runtime.webui.isg_web_version
    issue_id = f"{ISSUE_VERSION_NOT_TESTED}_{runtime.entry.entry_id}"
    if is_version_tested(version):
        ir.async_delete_issue(hass, DOMAIN, issue_id)
    else:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_VERSION_NOT_TESTED,
            translation_placeholders={"version": version or "unknown"},
        )
    reg = dr.async_get(hass)
    device = reg.async_get_device_by_identifier(
        (DOMAIN, runtime.entry.entry_id), runtime.entry.entry_id
    )
    if device and version and device.sw_version != version:
        reg.async_update_device(device.id, sw_version=version)


async def async_unload_entry(hass: HomeAssistant, entry: IsgConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
