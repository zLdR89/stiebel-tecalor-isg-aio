"""Basis-Entities: alles hängt an EINEM Gerät."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import IsgRuntime
from .coordinator_modbus import ModbusCoordinator
from .coordinator_webui import WebUiCoordinator


class IsgModbusEntity(CoordinatorEntity[ModbusCoordinator]):
    """Entity, deren Wert per Accessor aus der pystiebeleltron-API kommt."""

    _attr_has_entity_name = True
    _accessor: Callable[[Any], Any]

    def __init__(self, runtime: IsgRuntime, key: str, accessor: Callable[[Any], Any]) -> None:
        super().__init__(runtime.modbus)
        self.runtime = runtime
        self._accessor = accessor
        self._attr_unique_id = f"{runtime.entry.entry_id}_{key}"
        self._attr_device_info = runtime.device_info

    @property
    def _raw(self) -> Any:
        return self.coordinator.get_value(self._accessor)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self._raw is not None


class IsgWebUiEntity(CoordinatorEntity[WebUiCoordinator]):
    """Entity, deren Wert aus dem WebUI-Scrape (val-ID) stammt."""

    _attr_has_entity_name = True

    def __init__(self, runtime: IsgRuntime, vid: str, key: str) -> None:
        assert runtime.webui is not None
        super().__init__(runtime.webui)
        self.runtime = runtime
        self._vid = vid
        self._attr_unique_id = f"{runtime.entry.entry_id}_{key}"
        self._attr_device_info = runtime.device_info

    @property
    def _raw(self) -> str | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.values.get(self._vid)

    @property
    def _float(self) -> float | None:
        raw = self._raw
        if raw is None:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self._float is not None
