"""Fehlerpfade (Silver: test-coverage >95 % je Modul)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from modbus_connection import ModbusError
from pystiebeleltron import StiebelEltronModbusError, UnknownControllerModelError
import pytest

from homeassistant.components.climate import HVACMode
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity_component import DATA_INSTANCES

from custom_components.stiebel_isg_aio import validate_webui_value
from custom_components.stiebel_isg_aio.const import DOMAIN
from custom_components.stiebel_isg_aio.webui_params import PARAMS_BY_OBJECT_ID

from .conftest import make_entry, setup_entry


def _eid(hass, entry, suffix):
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.unique_id.endswith(suffix):
            return e.entity_id
    raise AssertionError(f"keine Entity mit {suffix}")


def _entity(hass, entity_id):
    return hass.data[DATA_INSTANCES][entity_id.split(".")[0]].get_entity(entity_id)


async def _unlock(hass, entry):
    await hass.services.async_call("lock", "unlock", {"entity_id": _eid(hass, entry, "_schreibschutz")}, blocking=True)


# ---- __init__: Setup-Fehler ------------------------------------------------

async def test_setup_unknown_controller_is_config_entry_error(hass, mock_modbus):
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    with patch("custom_components.stiebel_isg_aio.get_controller_model", side_effect=UnknownControllerModelError(999)):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_unsupported_model_is_config_entry_error(hass, mock_modbus):
    mock_modbus.input[5001] = 391  # WPM 3i
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_modbus_unreachable_retries(hass, mock_modbus):
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    with patch("custom_components.stiebel_isg_aio.get_controller_model", side_effect=ModbusError("down")):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


# ---- __init__: Validierung / Lock / WebUI-Pfade ---------------------------

def test_validate_rejects_read_only_param():
    with pytest.raises(ServiceValidationError):
        validate_webui_value(PARAMS_BY_OBJECT_ID["hk1_steigung"], 1.0)


def test_validate_rejects_non_finite():
    with pytest.raises(ServiceValidationError):
        validate_webui_value(PARAMS_BY_OBJECT_ID["hysterese_1"], float("nan"))


async def test_manual_lock_cancels_auto_relock(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False, autolock=15))
    await _unlock(hass, entry)
    rt = entry.runtime_data
    assert rt._relock_cancel is not None
    await hass.services.async_call("lock", "lock", {"entity_id": _eid(hass, entry, "_schreibschutz")}, blocking=True)
    assert rt.unlocked is False and rt._relock_cancel is None


async def test_webui_write_without_webui_rejected(hass, mock_modbus):
    entry = await setup_entry(hass, make_entry(webui=False))
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_webui_write(
            entity="x", param=PARAMS_BY_OBJECT_ID["hysterese_1"], old=None, value=1.0, user=None
        )


async def test_device_sw_version_follows_webui_version(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=True))
    mock_webui.version = "v12.3.0"
    await entry.runtime_data.webui.async_refresh()
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    assert device.sw_version == "v12.3.0"


# ---- Coordinator -----------------------------------------------------------

async def test_modbus_get_value_swallows_lib_errors(hass, mock_modbus):
    entry = await setup_entry(hass, make_entry(webui=False))
    coord = entry.runtime_data.modbus

    def boom(_api):
        raise StiebelEltronModbusError()

    assert coord.get_value(boom) is None


async def test_modbus_write_unknown_target(hass, mock_modbus):
    entry = await setup_entry(hass, make_entry(webui=False))
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.modbus.write_component_value("nope", "field", 1)


async def test_modbus_write_value_error_and_link_error(hass, mock_modbus):
    entry = await setup_entry(hass, make_entry(webui=False))
    coord = entry.runtime_data.modbus
    comp = coord.api.system_parameters
    with patch.object(type(comp), "write", AsyncMock(side_effect=ValueError("range"))), pytest.raises(ServiceValidationError):
        await coord.write_component_value("system_parameters", "room_temperature_day_hk1", 99)
    with patch.object(type(comp), "write", AsyncMock(side_effect=ModbusError("down"))), pytest.raises(HomeAssistantError):
        await coord.write_component_value("system_parameters", "room_temperature_day_hk1", 22)


# ---- Entities --------------------------------------------------------------

async def test_climate_unavailable_values_and_invalid_calls(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    climate = _entity(hass, _eid(hass, entry, "_climate_hk1"))
    with patch.object(entry.runtime_data.modbus, "get_value", return_value=None):
        assert climate.hvac_mode is None
        assert climate.hvac_action is None
    with pytest.raises(ServiceValidationError):
        await climate.async_set_temperature()
    with pytest.raises(ServiceValidationError):
        await climate.async_set_hvac_mode(HVACMode.COOL)


async def test_climate_set_hvac_mode_writes_operating_mode(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    eid = _eid(hass, entry, "_climate_hk1")
    await _unlock(hass, entry)
    await hass.services.async_call("climate", "set_hvac_mode", {"entity_id": eid, "hvac_mode": "off"}, blocking=True)
    assert mock_modbus.holding[1000] == 1  # STANDBY
    await hass.services.async_call("climate", "set_hvac_mode", {"entity_id": eid, "hvac_mode": "heat"}, blocking=True)
    assert mock_modbus.holding[1000] == 3  # DAY_MODE


async def test_select_unknown_option_rejected(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    select = _entity(hass, _eid(hass, entry, "_operating_mode"))
    with pytest.raises(ServiceValidationError):
        await select.async_select_option("does_not_exist")


async def test_webui_entity_without_data_or_non_numeric(hass, mock_modbus, mock_webui):
    mock_webui.values["35"] = "abc"  # hk1_steigung nicht numerisch
    entry = await setup_entry(hass, make_entry(webui=True))
    eid = _eid(hass, entry, "_webui_35")
    assert hass.states.get(eid).state == "unavailable"
    ent = _entity(hass, eid)
    entry.runtime_data.webui.data = None
    assert ent._raw is None
