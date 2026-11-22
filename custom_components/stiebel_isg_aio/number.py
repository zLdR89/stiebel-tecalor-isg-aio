"""Number-Entities: Modbus-Heizkurve (Phase 2) + WebUI-Fachmann-Parameter (Phase 3)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity, IsgWebUiEntity
from .webui_params import PARAMS, WebUiParam

PARALLEL_UPDATES = 1


@dataclass(frozen=True)
class ModbusNumberDef:
    key: str
    field: str  # Modbus-Feldname in system_parameters
    accessor: Callable[[Any], Any]
    unit: str | None
    vmin: float
    vmax: float
    step: float


# Grenzen/Scale aus pystiebeleltron (lwz.py in_range + gauge-scale)
def _p(key: str, unit: str | None, vmin: float, vmax: float, step: float) -> ModbusNumberDef:
    return ModbusNumberDef(
        key, key, lambda a, k=key: getattr(a.system_parameters, k), unit, vmin, vmax, step
    )


_C = UnitOfTemperature.CELSIUS

# Namen/Grenzen: Felder + in_range aus pystiebeleltron.lwz; Schrittweiten wie stiebel_eltron_isg
MODBUS_NUMBERS: tuple[ModbusNumberDef, ...] = (
    ModbusNumberDef(
        "gradient_hk1", "gradient_hk1",
        lambda a: a.system_parameters.gradient_hk1, None, 0, 5, 0.01,
    ),
    ModbusNumberDef(
        "low_end_hk1", "low_end_hk1",
        lambda a: a.system_parameters.low_end_hk1, UnitOfTemperature.CELSIUS, 0, 20, 0.1,
    ),
    _p("gradient_hk2", None, 0, 5, 0.01),
    _p("low_end_hk2", _C, 0, 20, 0.1),
    _p("room_temperature_day_hk1", _C, 10, 30, 0.1),
    _p("room_temperature_night_hk1", _C, 10, 30, 0.1),
    _p("room_temperature_day_hk2", _C, 10, 30, 0.1),
    _p("room_temperature_night_hk2", _C, 10, 30, 0.1),
    _p("dhw_set_day", _C, 10, 65, 0.1),
    _p("dhw_set_night", _C, 10, 65, 0.1),
    _p("dhw_set_manual", _C, 10, 65, 0.5),
    _p("manual_hc_set_hk1", _C, 10, 65, 0.5),
    _p("manual_hc_set_hk2", _C, 10, 65, 0.5),
    _p("day_stage", None, 0, 3, 1),
    _p("night_stage", None, 0, 3, 1),
    _p("party_stage", None, 0, 3, 1),
    _p("manual_stage", None, 0, 3, 1),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data
    # Immer anlegen, aber im Entity-Register standardmäßig DEAKTIVIERT (bewusst aktivieren).
    # Geschrieben wird trotzdem nur bei entsperrtem Lock.
    entities: list[NumberEntity] = [IsgModbusNumber(runtime, d) for d in MODBUS_NUMBERS]
    if runtime.webui is not None:
        entities += [IsgWebUiNumber(runtime, p) for p in PARAMS if p.writable]
    async_add_entities(entities)


def _user(entity: Any) -> str | None:
    ctx = entity._context
    return ctx.user_id if ctx else None


class IsgModbusNumber(IsgModbusEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_mode = NumberMode.BOX

    def __init__(self, runtime: IsgRuntime, d: ModbusNumberDef) -> None:
        super().__init__(runtime, d.key, d.accessor)
        self._d = d
        self._attr_translation_key = d.key
        self._attr_native_unit_of_measurement = d.unit
        self._attr_native_min_value = d.vmin
        self._attr_native_max_value = d.vmax
        self._attr_native_step = d.step

    @property
    def native_value(self) -> float | None:
        return self._raw

    async def async_set_native_value(self, value: float) -> None:
        await self.runtime.async_modbus_write(
            entity=self.entity_id,
            component="system_parameters",
            field_name=self._d.field,
            old=self.native_value,
            value=value,
            user=_user(self),
        )
        await self.coordinator.async_request_refresh()


class IsgWebUiNumber(IsgWebUiEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_mode = NumberMode.BOX

    def __init__(self, runtime: IsgRuntime, p: WebUiParam) -> None:
        super().__init__(runtime, p.vid, f"webui_{p.vid}_number")
        self._param = p
        self._attr_translation_key = f"{p.object_id}_number"
        self._attr_native_unit_of_measurement = p.unit
        self._attr_icon = p.icon
        # Echte Grenzen aus webui_params.py (aus valSettings der ISG ausgelesen)
        self._attr_native_min_value = p.vmin
        self._attr_native_max_value = p.vmax
        self._attr_native_step = p.vstep

    @property
    def native_value(self) -> float | None:
        return self._float

    async def async_set_native_value(self, value: float) -> None:
        await self.runtime.async_webui_write(
            entity=self.entity_id,
            param=self._param,
            old=self.native_value,
            value=value,
            user=_user(self),
        )
