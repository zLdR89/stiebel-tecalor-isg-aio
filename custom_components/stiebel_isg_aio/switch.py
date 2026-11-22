"""SG-Ready-Schalter (Modbus, energy_management_settings). Schreiben nur bei entsperrtem Lock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True)
class SwitchDef:
    key: str  # = Modbus-Feldname in energy_management_settings
    accessor: Callable[[Any], Any]


SWITCHES: tuple[SwitchDef, ...] = (
    SwitchDef("switch_sg_ready_on_and_off", lambda a: a.energy_management_settings.switch_sg_ready_on_and_off),
    SwitchDef("sg_ready_input_1", lambda a: a.energy_management_settings.sg_ready_input_1),
    SwitchDef("sg_ready_input_2", lambda a: a.energy_management_settings.sg_ready_input_2),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data
    async_add_entities(IsgSwitch(runtime, d) for d in SWITCHES)


class IsgSwitch(IsgModbusEntity, SwitchEntity):
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, runtime: IsgRuntime, d: SwitchDef) -> None:
        super().__init__(runtime, d.key, d.accessor)
        self._d = d
        self._attr_translation_key = d.key

    @property
    def is_on(self) -> bool | None:
        raw = self._raw
        return None if raw is None else bool(raw)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(0)

    async def _set(self, value: int) -> None:
        ctx = self._context
        await self.runtime.async_modbus_write(
            entity=self.entity_id,
            component="energy_management_settings",
            field_name=self._d.key,
            old=self.is_on,
            value=value,
            user=ctx.user_id if ctx else None,
        )
        await self.coordinator.async_request_refresh()
