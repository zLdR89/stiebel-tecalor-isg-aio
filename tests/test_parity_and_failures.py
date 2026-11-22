"""WebUI-Parser/Format, Ausfälle (Modbus/WebUI), Climate, Lifecycle."""

from __future__ import annotations

import json
import pathlib

import pytest
from modbus_connection import ModbusError

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from datetime import timedelta
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.stiebel_isg_aio import coordinator_webui as cw
from custom_components.stiebel_isg_aio import webui_params as ip

from .conftest import make_entry, setup_entry

ROOT = pathlib.Path(__file__).resolve().parents[1]


HTML = """jsvalues['61']['val']='200'; jsvalues['162']['val']='4,0'; jsvalues['99']['val']='';
jsvalues['98']['val']='?'; <span class="versionsNummer">v12.2.2</span>"""


@pytest.mark.parametrize("vid,expected", [("61", "200"), ("162", "4.0"), ("99", None), ("98", None), ("404", None)])
def test_extract_value(vid, expected):
    assert cw.extract_value(HTML, vid) == expected


def test_version_extraction():
    assert cw.extract_isg_web_version(HTML) == "v12.2.2"
    assert cw.extract_isg_web_version("nix") is None


@pytest.mark.parametrize("val,vtype,expected", [(2.0, "float", "2,0"), (4.5, "float", "4,5"), (200, "int", "200"), (20.0, "int", "20"), (0.3, "double", "0,30")])
def test_write_format(val, vtype, expected):
    assert cw.ha_float_to_webui(val, vtype) == expected


def test_post_body_format():
    body = cw.build_save_body("61", "200")
    assert list(body) == ["data"]
    assert json.loads(body["data"]) == [{"name": "61", "value": "200"}]


def test_version_gate_function():
    assert cw.is_version_tested("v12.2.2")
    assert not cw.is_version_tested("v12.2.3")
    assert not cw.is_version_tested(None)


# ---- manifest/hacs ----

def test_manifest_and_hacs():
    m = json.loads((ROOT / "custom_components/stiebel_isg_aio/manifest.json").read_text())
    assert m["domain"] == "stiebel_isg_aio" and m["integration_type"] == "device" and m["iot_class"] == "local_polling"
    assert m["requirements"] == ["pystiebeleltron>=0.8.0,<0.12.0"]
    assert "mqtt" not in json.dumps(m).lower()
    assert (ROOT / "hacs.json").exists()


def test_translations_cover_all_entities():
    tr = json.loads((ROOT / "custom_components/stiebel_isg_aio/translations/de.json").read_text())
    for p in ip.PARAMS:
        assert p.object_id in tr["entity"]["sensor"]
        if p.writable:
            assert f"{p.object_id}_number" in tr["entity"]["number"]
    assert "schreibschutz" in tr["entity"]["lock"]
    assert "isg_web_version_not_tested" in tr["issues"]


def test_no_mqtt_usage_in_integration():
    for f in (ROOT / "custom_components/stiebel_isg_aio").rglob("*.py"):
        assert "mqtt" not in f.read_text().lower(), f


# ---- Ausfälle ----

async def test_modbus_unreachable_at_setup_is_not_ready(hass, mock_modbus, mock_webui):
    mock_modbus.fail_requests(ModbusError("down"))
    entry = make_entry()
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_modbus_failure_during_update_makes_entities_unavailable(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    eid = next(e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
               if e.unique_id.endswith("_outside_temperature"))
    assert hass.states.get(eid).state == "21.5"
    mock_modbus.fail_requests(ModbusError("down"))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "unavailable"
    mock_modbus.fail_requests(None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=90))
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "21.5"


async def test_webui_failure_during_update_only_webui_unavailable(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    reg = er.async_get(hass)
    ents = {e.unique_id.split("_", 1)[1]: e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    mock_webui.fail_get = True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=601))
    await hass.async_block_till_done()
    assert hass.states.get(ents["webui_61"]).state == "unavailable"
    assert hass.states.get(ents["outside_temperature"]).state == "21.5"


async def test_unload_and_lock_listener_cleanup(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    runtime = entry.runtime_data
    runtime.async_unlock()
    assert runtime._relock_cancel is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert runtime._relock_cancel is None  # Timer beim Unload gestoppt


async def test_webui_network_error_on_write_is_audited_error(hass, mock_modbus, mock_webui):
    from pytest_homeassistant_custom_component.common import async_capture_events
    import aiohttp

    entry = await setup_entry(hass, make_entry())
    entry.runtime_data.async_unlock()
    events = async_capture_events(hass, "stiebel_isg_aio_write")

    def boom(*a, **k):
        raise aiohttp.ClientConnectionError("x")

    import custom_components.stiebel_isg_aio.coordinator_webui as mod
    from unittest.mock import patch

    class S:
        post = staticmethod(boom)
        get = staticmethod(lambda *a, **k: None)

    with patch.object(mod, "async_get_clientsession", return_value=S()):
        with pytest.raises(HomeAssistantError):
            await entry.runtime_data.async_webui_write(
                entity="n", param=ip.PARAMS_BY_OBJECT_ID["integralanteil_heizen"], old=None, value=250, user=None
            )
    assert events and events[0].data["result"] == "error"


# ---- Climate / Binary ----

async def test_climate_and_binary_sensors(hass, mock_modbus, mock_webui):
    mock_modbus.input[2000] = 1 << 2  # Heizbetrieb
    entry = await setup_entry(hass, make_entry())
    entry.runtime_data.async_unlock()
    reg = er.async_get(hass)
    ents = {e.unique_id.split("_", 1)[1]: e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    st = hass.states.get(ents["climate_hk1"])
    assert st.state == "auto" and st.attributes["temperature"] == 21.0
    assert hass.states.get(ents["heating_active"]).state == "on"
    assert hass.states.get(ents["cooling_active"]).state == "off"
    await hass.services.async_call("climate", "set_temperature", {"entity_id": ents["climate_hk1"], "temperature": 22.5}, blocking=True)
    assert mock_modbus.holding[1001] == 225


async def test_climate_write_blocked_while_locked(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    reg = er.async_get(hass)
    eid = next(e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id) if e.domain == "climate")
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await hass.services.async_call("climate", "set_temperature", {"entity_id": eid, "temperature": 22.5}, blocking=True)
    assert mock_modbus.holding[1001] == 210
