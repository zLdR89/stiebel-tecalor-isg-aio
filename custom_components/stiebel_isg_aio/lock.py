"""lock.stiebel_isg_aio_schreibschutz — das Safety-Gate."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import IsgConfigEntry, IsgRuntime
from .const import DOMAIN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    # Ein Lock für ALLE Schreibwege (Modbus + WebUI), auch ohne WebUI-Host.
    async_add_entities([IsgWriteLock(entry.runtime_data)])


class IsgWriteLock(LockEntity):
    """Default LOCKED; Zustand nur im Speicher (nach Neustart immer LOCKED)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "schreibschutz"

    def __init__(self, runtime: IsgRuntime) -> None:
        self.runtime = runtime
        # feste Entity-ID lock.stiebel_isg_aio_schreibschutz
        self.internal_integration_suggested_object_id = "stiebel_isg_aio_schreibschutz"
        self._attr_unique_id = f"{runtime.entry.entry_id}_schreibschutz"
        self._attr_device_info = runtime.device_info

    @property
    def is_locked(self) -> bool:
        return not self.runtime.unlocked

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.runtime.add_lock_listener(self._changed))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    async def async_lock(self, **kwargs: Any) -> None:
        self.runtime.async_lock()

    async def async_unlock(self, **kwargs: Any) -> None:
        self.runtime.async_unlock()
