"""
OPTIONALER Live-Integrationstest: komplettes Setup (Config-Entry, Coordinatoren, Entities)
im HA-Test-Harness gegen eine ECHTE ISG. Wird ohne ISG_HOST geskippt.

    ISG_HOST=<isg-ip-or-hostname> pytest -q tests/test_live_integration.py

NUR LESEND: Der Schreibschutz bleibt gesperrt, es wird kein Write ausgeführt.
"""

from __future__ import annotations

import os

import pytest
from modbus_connection import ModbusTcpParams
from modbus_connection.tmodbus import ModbusConnection
from unittest.mock import patch

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.stiebel_isg_aio.const import (
    CONF_AUTOLOCK_MINUTES,
    CONF_MODBUS_INTERVAL,
    CONF_WEBUI_HOST,
    CONF_WEBUI_INTERVAL,
    DOMAIN,
    UNIT_ID,
)

ISG_HOST = os.environ.get("ISG_HOST")

pytestmark = pytest.mark.skipif(not ISG_HOST, reason="ISG_HOST nicht gesetzt — Live-Tests übersprungen")


@pytest.fixture(autouse=True)
def _allow_isg_socket():
    import pytest_socket

    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts([ISG_HOST, "127.0.0.1"])
    yield


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def live_modbus():
    conn = ModbusConnection(ModbusTcpParams(host=ISG_HOST, port=502), timeout=10)
    await conn.connect()
    try:
        with patch("custom_components.stiebel_isg_aio.async_get_unit", return_value=conn.for_unit(UNIT_ID)):
            yield
    finally:
        await conn.disconnect()


def _entry(*, webui: bool) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Live ISG",
        data={
            CONF_HOST: ISG_HOST,
            CONF_PORT: 502,
            CONF_MODBUS_INTERVAL: 30,
            CONF_WEBUI_HOST: ISG_HOST if webui else "",
            CONF_WEBUI_INTERVAL: 600,
            CONF_AUTOLOCK_MINUTES: 15,
        },
    )


async def test_live_full_setup_one_device(hass, live_modbus):
    entry = _entry(webui=True)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    assert devices[0].sw_version, "ISG-Web-Version nicht als sw_version gesetzt"

    reg = er.async_get(hass)
    ents = er.async_entries_for_config_entry(reg, entry.entry_id)
    states = {e.unique_id.removeprefix(f"{entry.entry_id}_"): hass.states.get(e.entity_id) for e in ents}

    outside = states["outside_temperature"]
    assert outside is not None and outside.state not in ("unavailable", "unknown")
    assert -40 < float(outside.state) < 50

    web = {k: v for k, v in states.items() if k.startswith("webui_")}
    assert len(web) >= 39
    unavailable = sorted(k for k, v in web.items() if v is None or v.state in ("unavailable", "unknown"))
    assert not unavailable, f"WebUI-Entities ohne Wert: {unavailable}"

    # number-Entities sind registriert, aber standardmäßig deaktiviert; Lock ist LOCKED
    numbers = [e for e in ents if e.domain == "number"]
    assert len(numbers) == 10 and all(e.disabled_by is not None for e in numbers)
    lock = [e for e in ents if e.domain == "lock"]
    assert len(lock) == 1 and hass.states.get(lock[0].entity_id).state == "locked"


async def test_live_modbus_only_one_device(hass, live_modbus):
    entry = _entry(webui=False)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert ents and not [e for e in ents if e.unique_id.split("_", 1)[-1].startswith("webui_")]
    assert len([e for e in ents if e.domain == "lock"]) == 1  # Lock schützt auch Modbus
    assert len([e for e in ents if e.domain == "number"]) == 2  # nur Heizkurve
