"""Setup + Coordinator-Updates (Modbus + WebUI), ein Gerät, defensives Verhalten."""

from __future__ import annotations

from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir

from custom_components.stiebel_isg_aio.const import DOMAIN, ISSUE_VERSION_NOT_TESTED

from .conftest import make_entry, setup_entry


def _devices(hass, entry):
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


def _states_by_unique_suffix(hass, entry, suffix):
    reg = er.async_get(hass)
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        if e.unique_id.endswith(suffix):
            return hass.states.get(e.entity_id)
    return None


async def test_hybrid_one_device_with_modbus_and_webui_entities(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    devices = _devices(hass, entry)
    assert len(devices) == 1
    assert devices[0].sw_version == "v12.2.2"

    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    uids = {e.unique_id for e in ents}
    assert any(u.endswith("_outside_temperature") for u in uids)  # Modbus
    assert any(u.endswith("_webui_61") for u in uids)  # WebUI
    assert all(e.device_id == devices[0].id for e in ents)  # alles am selben Gerät
    assert not ir.async_get(hass).async_get_issue(DOMAIN, f"{ISSUE_VERSION_NOT_TESTED}_{entry.entry_id}")


async def test_modbus_and_webui_values_with_comma_to_dot(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    assert float(_states_by_unique_suffix(hass, entry, "_outside_temperature").state) == 21.5
    assert float(_states_by_unique_suffix(hass, entry, "_webui_162").state) == 4.0
    assert float(_states_by_unique_suffix(hass, entry, "_webui_61").state) == 200.0
    assert _states_by_unique_suffix(hass, entry, "_isg_web_version").state == "v12.2.2"


async def test_missing_register_and_val_id_are_unavailable_no_crash(hass, mock_modbus, mock_webui):
    mock_webui.omit.add("61")  # val-ID fehlt im HTML
    mock_webui.values["162"] = "?"  # '?' => unavailable
    entry = await setup_entry(hass, make_entry())
    assert _states_by_unique_suffix(hass, entry, "_webui_61").state == "unavailable"
    assert _states_by_unique_suffix(hass, entry, "_webui_162").state == "unavailable"
    # Modbus UNAVAILABLE-Sentinel (0x8000) bei Vorlauf
    assert _states_by_unique_suffix(hass, entry, "_flow_temperature").state == "unavailable"
    # Übrige Entities leben weiter
    assert _states_by_unique_suffix(hass, entry, "_outside_temperature").state == "21.5"


async def test_without_webui_host_only_modbus_one_device(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    assert entry.runtime_data.webui is None
    assert len(_devices(hass, entry)) == 1
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert ents and not any("_webui_" in e.unique_id or e.unique_id.endswith("isg_web_version") for e in ents)
    assert len([e for e in ents if e.domain == "lock"]) == 1  # Lock schützt auch Modbus
    from custom_components.stiebel_isg_aio.number import MODBUS_NUMBERS

    assert len([e for e in ents if e.domain == "number"]) == len(MODBUS_NUMBERS)  # nur Modbus
    assert not ir.async_get(hass).async_get_issue(DOMAIN, f"{ISSUE_VERSION_NOT_TESTED}_{entry.entry_id}")
    assert mock_webui.posts == []


async def test_webui_unreachable_falls_back_to_modbus_only(hass, mock_modbus, mock_webui):
    mock_webui.fail_get = True
    entry = await setup_entry(hass, make_entry())
    assert entry.runtime_data.webui is None
    assert len(_devices(hass, entry)) == 1
