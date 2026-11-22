"""Binary-Sensoren (Modbus-Statusflags; Bit-Logik wie pystiebeleltron.lwz)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity

PARALLEL_UPDATES = 0


def _bit(bit: int, register: str = "operating_status") -> Callable[[Any], bool | None]:
    def acc(api: Any) -> bool | None:
        value = getattr(api.system_state, register)
        return None if value is None else bool(int(value) & (1 << bit))

    return acc


@dataclass(frozen=True)
class BinaryDef:
    key: str
    accessor: Callable[[Any], bool | None]
    device_class: BinarySensorDeviceClass | None = None


BINARY_SENSORS: tuple[BinaryDef, ...] = (
    BinaryDef("fault_status", lambda a: a.system_state.fault_status, BinarySensorDeviceClass.PROBLEM),
    BinaryDef("defrost_initiated", lambda a: a.system_state.defrost_initiated),
    BinaryDef("heating_active", _bit(2), BinarySensorDeviceClass.RUNNING),  # lwz.get_heating_status
    BinaryDef("cooling_active", _bit(3), BinarySensorDeviceClass.RUNNING),  # lwz.get_cooling_status
    # Bit-Zuordnung operating_status wie LWZ_BINARY_SENSOR_TYPES in stiebel_eltron_isg (pail23)
    BinaryDef("switching_program_enabled", _bit(0)),
    BinaryDef("compressor_on", _bit(1)),
    BinaryDef("heating_water_active", _bit(4)),
    BinaryDef("electric_reheating", _bit(5)),
    BinaryDef("service", _bit(6)),
    BinaryDef("power_off", _bit(7)),
    BinaryDef("filter", _bit(8)),
    BinaryDef("ventilation", _bit(9)),
    BinaryDef("pump_hk1", _bit(10)),
    BinaryDef("evaporator_defrost", _bit(11)),
    BinaryDef("filter_extract_air", _bit(12)),
    BinaryDef("filter_ventilation_air", _bit(13)),
    BinaryDef("heat_up_program", _bit(14)),
    BinaryDef("summer_mode", _bit(0, "operating_status_2")),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data
    async_add_entities(IsgBinarySensor(runtime, d) for d in BINARY_SENSORS)


class IsgBinarySensor(IsgModbusEntity, BinarySensorEntity):
    def __init__(self, runtime: IsgRuntime, d: BinaryDef) -> None:
        super().__init__(runtime, d.key, d.accessor)
        self._attr_translation_key = d.key
        self._attr_device_class = d.device_class

    @property
    def is_on(self) -> bool | None:
        raw = self._raw
        return None if raw is None else bool(raw)
