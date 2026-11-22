"""Select: Betriebsart (Modbus). Schreiben nur bei entsperrtem Lock.

# TODO: In webui_params.py ist KEIN Parameter als Enum/Select typisiert
# (vtype nur int/float/double). WebUI-Selects entstehen daher nicht.
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from pystiebeleltron.lwz import OperatingMode

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity
from .errors import isg_error

PARALLEL_UPDATES = 1

# Optionen = lwz.OperatingMode (Registerwerte), Schlüssel wie bei stiebel_eltron_isg
OPTIONS: dict[str, OperatingMode] = {
    "emergency": OperatingMode.EMERGENCY_OPERATION,
    "ready": OperatingMode.STANDBY,
    "comfort": OperatingMode.DAY_MODE,
    "eco": OperatingMode.SETBACK_MODE,
    "water_heating": OperatingMode.DHW,
    "automatic": OperatingMode.AUTOMATIC,
    "manual": OperatingMode.MANUAL_MODE,
}
_BY_VALUE = {m.value: k for k, m in OPTIONS.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([IsgOperationModeSelect(entry.runtime_data)])


class IsgOperationModeSelect(IsgModbusEntity, SelectEntity):
    _attr_translation_key = "operating_mode"
    _attr_options = list(OPTIONS)

    def __init__(self, runtime: IsgRuntime) -> None:
        super().__init__(runtime, "operating_mode", lambda a: a.system_parameters.operating_mode)

    @property
    def current_option(self) -> str | None:
        raw = self._raw
        return None if raw is None else _BY_VALUE.get(int(raw))

    async def async_select_option(self, option: str) -> None:
        mode = OPTIONS.get(option)
        if mode is None:
            raise isg_error(ServiceValidationError, "unknown_operating_mode", option=option)
        ctx = self._context
        await self.runtime.async_modbus_write(
            entity=self.entity_id,
            component="system_parameters",
            field_name="operating_mode",
            old=self.current_option,
            value=mode.value,
            user=ctx.user_id if ctx else None,
        )
        await self.coordinator.async_request_refresh()
