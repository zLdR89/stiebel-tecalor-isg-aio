"""Modbus-Coordinator (30 s) auf Basis von pystiebeleltron (LWZ)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any

from modbus_connection import ModbusError, ModbusUnit
from pystiebeleltron import ControllerModel, StiebelEltronModbusError
from pystiebeleltron.lwz import LwzStiebelEltronAPI

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .errors import isg_error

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
