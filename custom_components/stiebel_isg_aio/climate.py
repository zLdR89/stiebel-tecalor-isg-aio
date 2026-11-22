"""Climate HK1 (Modbus). Schreiben nur bei entsperrtem Schreibschutz (Lock)."""

from __future__ import annotations

from typing import Any

from pystiebeleltron.lwz import OperatingMode

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity
from .errors import isg_error

PARALLEL_UPDATES = 1

# lwz.OperatingMode: AUTOMATIC=11, STANDBY=1, DAY_MODE=3
_HVAC_TO_MODE = {
    HVACMode.AUTO: OperatingMode.AUTOMATIC,
    HVACMode.OFF: OperatingMode.STANDBY,
    HVACMode.HEAT: OperatingMode.DAY_MODE,
}
_MODE_TO_HVAC = {m.value: h for h, m in _HVAC_TO_MODE.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data
    async_add_entities([IsgClimate(runtime, 1), IsgClimate(runtime, 2)])


class IsgClimate(IsgModbusEntity, ClimateEntity):
    """Heizkreis 1/2. Die Betriebsart (operating_mode) ist an der LWZ für beide Kreise dieselbe."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )
    _attr_target_temperature_step = 0.1
    _attr_min_temp = 10  # lwz room_temperature_day_hk1 in_range(10, 30)
    _attr_max_temp = 30

    def __init__(self, runtime: IsgRuntime, circuit: int) -> None:
        self._target_field = f"room_temperature_day_hk{circuit}"
        self._actual_field = f"actual_room_t_hc{circuit}"
        super().__init__(
            runtime,
            f"climate_hk{circuit}",
            lambda a: getattr(a.system_parameters, self._target_field),
        )
        self._attr_translation_key = f"heating_circuit_{circuit}"

    @property
    def current_temperature(self) -> float | None:
        return self.coordinator.get_value(lambda a: getattr(a.system_values, self._actual_field))

    @property
    def target_temperature(self) -> float | None:
        return self._raw

    @property
    def hvac_mode(self) -> HVACMode | None:
        mode = self.coordinator.get_value(lambda a: a.system_parameters.operating_mode)
        if mode is None:
            return None
        return _MODE_TO_HVAC.get(int(mode), HVACMode.HEAT)

    @property
    def hvac_action(self) -> HVACAction | None:
        status = self.coordinator.get_value(lambda a: a.system_state.operating_status)
        if status is None:
            return None
        return HVACAction.HEATING if int(status) & (1 << 2) else HVACAction.IDLE

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is None:
            raise isg_error(ServiceValidationError, "no_target_temperature")
        await self.runtime.async_modbus_write(
            entity=self.entity_id,
            component="system_parameters",
            field_name=self._target_field,
            old=self.target_temperature,
            value=temp,
            user=self._user(),
        )
        await self.coordinator.async_request_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        mode = _HVAC_TO_MODE.get(hvac_mode)
        if mode is None:
            raise isg_error(ServiceValidationError, "hvac_mode_unsupported", mode=hvac_mode)
        await self.runtime.async_modbus_write(
            entity=self.entity_id,
            component="system_parameters",
            field_name="operating_mode",
            old=self.coordinator.get_value(lambda a: a.system_parameters.operating_mode),
            value=mode.value,
            user=self._user(),
        )
        await self.coordinator.async_request_refresh()

    def _user(self) -> str | None:
        ctx = self._context
        return ctx.user_id if ctx else None
