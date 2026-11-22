"""Erweiterung für den Umstieg von stiebel_eltron_isg: Binary-Bits, Switch, Select, HK2, Übersetzungen."""

from __future__ import annotations

import json
import pathlib

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.stiebel_isg_aio.binary_sensor import BINARY_SENSORS
from custom_components.stiebel_isg_aio.const import EVENT_WRITE
from custom_components.stiebel_isg_aio.number import MODBUS_NUMBERS
from custom_components.stiebel_isg_aio.select import OPTIONS
from custom_components.stiebel_isg_aio.sensor import MODBUS_SENSORS
from custom_components.stiebel_isg_aio.switch import SWITCHES

from .conftest import make_entry, setup_entry, setup_entry_with_writes

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _eid(hass, entry, suffix):
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.unique_id.endswith(suffix):
            return e.entity_id
    raise AssertionError(f"keine Entity mit {suffix}")


async def _unlock(hass, entry):
    await hass.services.async_call("lock", "unlock", {"entity_id": _eid(hass, entry, "_schreibschutz")}, blocking=True)


# Bit-Zuordnung operating_status wie LWZ_BINARY_SENSOR_TYPES in stiebel_eltron_isg
BITS = {
    "switching_program_enabled": 0, "compressor_on": 1, "heating_active": 2, "cooling_active": 3,
    "heating_water_active": 4, "electric_reheating": 5, "service": 6, "power_off": 7, "filter": 8,
    "ventilation": 9, "pump_hk1": 10, "evaporator_defrost": 11, "filter_extract_air": 12,
    "filter_ventilation_air": 13, "heat_up_program": 14,
}


@pytest.mark.parametrize("key,bit", BITS.items())
async def test_binary_bit_mapping(hass, mock_modbus, mock_webui, key, bit):
    mock_modbus.input[2000] = 1 << bit
    entry = await setup_entry(hass, make_entry())
    assert hass.states.get(_eid(hass, entry, f"_{key}")).state == "on"
    others = [k for k in BITS if k != key]
    for k in others:
        assert hass.states.get(_eid(hass, entry, f"_{k}")).state == "off", k


async def test_summer_mode_uses_operating_status_2(hass, mock_modbus, mock_webui):
    mock_modbus.input[2004] = 1
    entry = await setup_entry(hass, make_entry())
    assert hass.states.get(_eid(hass, entry, "_summer_mode")).state == "on"
    assert hass.states.get(_eid(hass, entry, "_service")).state == "off"


def test_keys_unique():
    for group in (BINARY_SENSORS, MODBUS_SENSORS, MODBUS_NUMBERS, SWITCHES):
        ks = [d.key for d in group]
        assert len(ks) == len(set(ks))


def test_flow_rate_and_runtime_match_old_integration():
    from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

    by = {d.key: d for d in MODBUS_SENSORS}
    assert by["flow_rate"].unit == "L/min" and by["flow_rate"].device_class is SensorDeviceClass.VOLUME_FLOW_RATE
    for k in ("compressor_heating", "compressor_dhw", "elec_booster_heating", "elec_booster_dhw"):
        assert by[k].state_class is SensorStateClass.MEASUREMENT
    for k in ("heat_meter_htg_day", "pwr_con_dhw_day", "heat_m_recovery_day", "compressor_starts"):
        assert by[k].state_class is None


# ---------------- Switch (SG Ready) ----------------

async def test_switch_rejected_while_locked(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    sw = _eid(hass, entry, "_sg_ready_input_1")
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await hass.services.async_call("switch", "turn_on", {"entity_id": sw}, blocking=True)
    await hass.async_block_till_done()
    assert 4001 not in mock_modbus.holding or mock_modbus.holding[4001] == 0
    assert events[0].data["result"] == "rejected" and events[0].data["source"] == "modbus"


async def test_switch_writes_when_unlocked(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    await _unlock(hass, entry)
    sw = _eid(hass, entry, "_sg_ready_input_2")
    events = async_capture_events(hass, EVENT_WRITE)
    await hass.services.async_call("switch", "turn_on", {"entity_id": sw}, blocking=True)
    await hass.async_block_till_done()
    assert mock_modbus.holding[4002] == 1
    assert hass.states.get(sw).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": sw}, blocking=True)
    assert mock_modbus.holding[4002] == 0
    assert [e.data["result"] for e in events] == ["ok", "ok"]


# ---------------- Select (Betriebsart) ----------------

async def test_select_shows_mode_and_is_locked(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())  # holding[1000] = 11
    sel = _eid(hass, entry, "_operating_mode")
    assert hass.states.get(sel).state == "automatic"
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "comfort"}, blocking=True)
    await hass.async_block_till_done()
    assert mock_modbus.holding[1000] == 11
    assert events[0].data["result"] == "rejected"


async def test_select_writes_when_unlocked(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    await _unlock(hass, entry)
    sel = _eid(hass, entry, "_operating_mode")
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "comfort"}, blocking=True)
    assert mock_modbus.holding[1000] == 3
    assert hass.states.get(sel).state == "comfort"


def test_select_options_cover_old_integration():
    assert set(OPTIONS) == {"emergency", "ready", "comfort", "eco", "water_heating", "automatic", "manual"}
    assert {m.value for m in OPTIONS.values()} == {0, 1, 3, 4, 5, 11, 14}


# ---------------- Climate HK2 ----------------

async def test_climate_hk2_reads_and_writes_hk2_registers(hass, mock_modbus, mock_webui):
    mock_modbus.input[3] = 210  # actual_room_t_hc2 21,0
    mock_modbus.holding[1004] = 223  # room_temperature_day_hk2 22,3
    entry = await setup_entry(hass, make_entry())
    c2 = _eid(hass, entry, "_climate_hk2")
    c1 = _eid(hass, entry, "_climate_hk1")
    assert c1 != c2
    a = hass.states.get(c2).attributes
    assert a["current_temperature"] == 21.0 and a["temperature"] == 22.3
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await hass.services.async_call("climate", "set_temperature", {"entity_id": c2, "temperature": 22.5}, blocking=True)
    assert mock_modbus.holding[1004] == 223
    await _unlock(hass, entry)
    await hass.services.async_call("climate", "set_temperature", {"entity_id": c2, "temperature": 22.5}, blocking=True)
    assert mock_modbus.holding[1004] == 225
    assert mock_modbus.holding[1001] == 210  # HK1 unberührt


# ---------------- neue Modbus-Numbers ----------------

async def test_new_numbers_disabled_by_default_and_write_correct_register(hass, mock_modbus, mock_webui):
    entry = await setup_entry_with_writes(hass, make_entry(webui=False))
    await _unlock(hass, entry)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": _eid(hass, entry, "_dhw_set_day"), "value": 48.5}, blocking=True
    )
    assert mock_modbus.holding[1011] == 485
    await hass.services.async_call(
        "number", "set_value", {"entity_id": _eid(hass, entry, "_day_stage"), "value": 2}, blocking=True
    )
    assert mock_modbus.holding[1017] == 2
    with pytest.raises(Exception):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": _eid(hass, entry, "_day_stage"), "value": 4}, blocking=True
        )
    assert mock_modbus.holding[1017] == 2


# ---------------- Übersetzungen ----------------

@pytest.mark.parametrize("lang", ["de", "en"])
def test_translations_cover_modbus_entities(lang):
    tr = json.loads((ROOT / f"custom_components/stiebel_isg_aio/translations/{lang}.json").read_text())["entity"]
    for d in MODBUS_SENSORS:
        assert d.key in tr["sensor"], d.key
    for d in BINARY_SENSORS:
        assert d.key in tr["binary_sensor"], d.key
    for d in MODBUS_NUMBERS:
        assert d.key in tr["number"], d.key
    for d in SWITCHES:
        assert d.key in tr["switch"], d.key
    assert set(tr["select"]["operating_mode"]["state"]) == set(OPTIONS)
    assert {"heating_circuit_1", "heating_circuit_2"} <= set(tr["climate"])
