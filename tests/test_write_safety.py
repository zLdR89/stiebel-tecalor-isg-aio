"""Lock, Versions-Gate, Range-Erzwingung, Audit-Events, Modbus-Schreiben."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.stiebel_isg_aio.const import DOMAIN, EVENT_WRITE, ISSUE_VERSION_NOT_TESTED
from custom_components.stiebel_isg_aio.webui_params import PARAMS_BY_OBJECT_ID

from .conftest import make_entry, setup_entry, setup_entry_with_writes

LOCK = "lock.tecalor_isg_schreibschutz"


def _eid(hass, entry, suffix):
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.unique_id.endswith(suffix):
            return e.entity_id
    raise AssertionError(f"keine Entity mit {suffix}")


async def _set(hass, entity_id, value):
    await hass.services.async_call("number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True)


async def _unlock(hass, entry):
    await hass.services.async_call("lock", "unlock", {"entity_id": _eid(hass, entry, "_schreibschutz")}, blocking=True)


async def _write_setup(hass, **kw):
    return await setup_entry_with_writes(hass, make_entry(**kw))


# ---------------- Lock ----------------

async def test_lock_default_locked_and_entity_id(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    eid = _eid(hass, entry, "_schreibschutz")
    assert eid.endswith("stiebel_isg_aio_schreibschutz")
    assert hass.states.get(eid).state == "locked"
    assert entry.runtime_data.unlocked is False


async def test_lock_is_locked_again_after_restart(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    assert hass.states.get(_eid(hass, entry, "_schreibschutz")).state == "unlocked"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.unlocked is False
    assert hass.states.get(_eid(hass, entry, "_schreibschutz")).state == "locked"


async def test_auto_relock(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass, autolock=15)
    await _unlock(hass, entry)
    assert entry.runtime_data.unlocked is True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=16))
    await hass.async_block_till_done()
    assert entry.runtime_data.unlocked is False
    assert hass.states.get(_eid(hass, entry, "_schreibschutz")).state == "locked"


# ---------------- WebUI-Write: Pipeline ----------------

async def test_locked_write_rejected_no_post_and_audit(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    events = async_capture_events(hass, EVENT_WRITE)
    eid = _eid(hass, entry, "_webui_61_number")
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await _set(hass, eid, 250)
    await hass.async_block_till_done()
    assert mock_webui.posts == []
    assert len(events) == 1
    d = events[0].data
    assert d["result"] == "rejected" and d["source"] == "webui" and d["new"] == 250 and d["old"] == 200.0
    assert d["entity"] == eid and "user" in d


async def test_unlocked_write_posts_exact_body_and_audits_ok(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    events = async_capture_events(hass, EVENT_WRITE)
    await _set(hass, _eid(hass, entry, "_webui_162_number"), 4.5)  # float → "4,5"
    await hass.async_block_till_done()
    assert mock_webui.posts == [{"data": '[{"name": "162", "value": "4,5"}]'}]
    assert [e.data["result"] for e in events] == ["ok"]
    assert events[0].data["new"] == 4.5 and events[0].data["old"] == 4.0


async def test_int_param_posts_integer_without_decimal(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    await _set(hass, _eid(hass, entry, "_webui_61_number"), 300)
    assert mock_webui.posts[-1]["data"] == '[{"name": "61", "value": "300"}]'


async def test_server_error_audited_as_error(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    mock_webui.post_response = {"errors": {"61": "bad"}, "message": "nope"}
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(HomeAssistantError):
        await _set(hass, _eid(hass, entry, "_webui_61_number"), 250)
    await hass.async_block_till_done()
    assert events[0].data["result"] == "error"


async def test_warning_response_is_ok_with_hint(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    mock_webui.post_response = {"warning": True, "message": "hinweis"}
    events = async_capture_events(hass, EVENT_WRITE)
    await _set(hass, _eid(hass, entry, "_webui_61_number"), 250)
    await hass.async_block_till_done()
    assert events[0].data["result"] == "ok_warning" and events[0].data["reason"] == "hinweis"


# ---------------- Range (echte Grenzen aus webui_params.py) ----------------

@pytest.mark.parametrize(
    ("oid", "vid", "bad"),
    [
        ("integralanteil_heizen", "61", 1000),
        ("integralanteil_heizen", "61", 0),
        ("verdichter_taktung", "152", 21),
        ("verdichter_taktung", "152", -1),
        ("asymetrie_der_hysteresen", "167", 6),
        ("asymetrie_der_hysteresen", "167", 0),
        ("hysterese_3", "164", 5.1),
        ("hysterese_1", "162", 10.1),
    ],
)
async def test_out_of_range_rejected_even_unlocked(hass, mock_modbus, mock_webui, oid, vid, bad):
    """HA-Number validiert Bounds selbst; zusätzlich direkter Pipeline-Test (Defense in Depth)."""
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    runtime = entry.runtime_data
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(ServiceValidationError):
        await runtime.async_webui_write(
            entity="number.x", param=PARAMS_BY_OBJECT_ID[oid], old=None, value=bad, user=None
        )
    await hass.async_block_till_done()
    assert mock_webui.posts == []
    assert events[-1].data["result"] == "rejected"


async def test_number_entities_expose_real_bounds(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    expected = {
        "_webui_61_number": (1, 999, 1),
        "_webui_152_number": (0, 20, 1),
        "_webui_167_number": (1, 5, 1),
        "_webui_162_number": (0, 10, 0.1),
        "_webui_164_number": (0, 5, 0.1),
    }
    for suffix, (lo, hi, step) in expected.items():
        attrs = hass.states.get(_eid(hass, entry, suffix)).attributes
        assert (attrs["min"], attrs["max"], attrs["step"]) == (lo, hi, step), suffix
    with pytest.raises(ServiceValidationError):  # HA-seitig abgelehnt
        await _set(hass, _eid(hass, entry, "_webui_61_number"), 1000)


async def test_off_step_value_rejected(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.async_webui_write(
            entity="n", param=PARAMS_BY_OBJECT_ID["integralanteil_heizen"], old=None, value=200.5, user=None
        )
    assert mock_webui.posts == []


async def test_read_only_params_have_no_number_entity(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    numbers = {e.unique_id.split("_", 1)[1] for e in ents if e.domain == "number"}
    from custom_components.stiebel_isg_aio.number import MODBUS_NUMBERS

    assert numbers == {f"webui_{v}_number" for v in ("61", "162", "163", "164", "165", "166", "167", "152")} | {
        d.key for d in MODBUS_NUMBERS
    }


async def test_numbers_registered_but_disabled_by_default(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    numbers = [e for e in ents if e.domain == "number"]
    from custom_components.stiebel_isg_aio.number import MODBUS_NUMBERS

    assert len(numbers) == len(MODBUS_NUMBERS) + 8  # Modbus + 8 WebUI
    assert all(e.disabled_by is er.RegistryEntryDisabler.INTEGRATION for e in numbers)
    assert all(hass.states.get(e.entity_id) is None for e in numbers)
    assert entry.runtime_data.unlocked is False


# ---------------- Versions-Gate ----------------

async def test_untested_version_blocks_write_even_unlocked_read_continues(hass, mock_modbus, mock_webui):
    mock_webui.version = "v99.0.0"
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    assert hass.states.get(_eid(hass, entry, "_schreibschutz")).state == "unlocked"
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(HomeAssistantError, match="not tested"):
        await _set(hass, _eid(hass, entry, "_webui_61_number"), 250)
    await hass.async_block_till_done()
    assert mock_webui.posts == []
    assert events[0].data["result"] == "rejected"
    # Lesen läuft weiter
    assert float(hass.states.get(_eid(hass, entry, "_webui_61")).state) == 200.0
    assert hass.states.get(_eid(hass, entry, "_isg_web_version")).state == "v99.0.0"
    # Repairs-Issue
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"{ISSUE_VERSION_NOT_TESTED}_{entry.entry_id}")
    assert issue is not None and issue.translation_placeholders == {"version": "v99.0.0"}


async def test_missing_version_blocks_write(hass, mock_modbus, mock_webui):
    mock_webui.version = None
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    with pytest.raises(HomeAssistantError, match="not tested"):
        await _set(hass, _eid(hass, entry, "_webui_61_number"), 250)
    assert mock_webui.posts == []


# ---------------- Modbus (offiziell, Phase 2) — jetzt ebenfalls hinter dem Lock ----------------

async def test_modbus_numbers_registered_disabled_by_default(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry())
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    mods = [e for e in ents if e.unique_id.endswith(("_gradient_hk1", "_low_end_hk1"))]
    assert len(mods) == 2 and all(e.disabled_by is er.RegistryEntryDisabler.INTEGRATION for e in mods)


async def test_modbus_write_rejected_while_locked_and_audited(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    grad = _eid(hass, entry, "_gradient_hk1")
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await _set(hass, grad, 0.75)
    await hass.async_block_till_done()
    assert mock_modbus.holding[1007] == 60  # unverändert
    assert events[0].data["result"] == "rejected" and events[0].data["source"] == "modbus"


async def test_modbus_heating_curve_write_when_unlocked(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    grad = _eid(hass, entry, "_gradient_hk1")
    low = _eid(hass, entry, "_low_end_hk1")
    a = hass.states.get(grad).attributes
    assert (a["min"], a["max"], a["step"]) == (0, 5, 0.01)
    b = hass.states.get(low).attributes
    assert (b["min"], b["max"], b["step"]) == (0, 20, 0.1)
    assert float(hass.states.get(grad).state) == 0.6
    await _unlock(hass, entry)
    events = async_capture_events(hass, EVENT_WRITE)
    await _set(hass, grad, 0.75)
    await _set(hass, low, 12.5)
    await hass.async_block_till_done()
    assert mock_modbus.holding[1007] == 75  # Register 1007, Skala 0,01
    assert mock_modbus.holding[1008] == 125  # Register 1008, Skala 0,1
    assert [e.data["result"] for e in events] == ["ok", "ok"]
    assert all(e.data["source"] == "modbus" for e in events)
    assert mock_webui.posts == []  # kein WebUI-POST beim Modbus-Write


async def test_modbus_write_not_blocked_by_untested_webui_version(hass, mock_modbus, mock_webui):
    """Das Versions-Gate betrifft nur WebUI-Schreiben, nicht den offiziellen Modbus-Weg."""
    mock_webui.version = "v99.0.0"
    entry = await _write_setup(hass)
    await _unlock(hass, entry)
    await _set(hass, _eid(hass, entry, "_gradient_hk1"), 0.7)
    assert mock_modbus.holding[1007] == 70


async def test_lock_exists_and_protects_modbus_without_webui_host(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass, webui=False)
    lock = _eid(hass, entry, "_schreibschutz")
    assert hass.states.get(lock).state == "locked"
    with pytest.raises(HomeAssistantError, match="Write protection active"):
        await _set(hass, _eid(hass, entry, "_gradient_hk1"), 0.75)
    await _unlock(hass, entry)
    await _set(hass, _eid(hass, entry, "_gradient_hk1"), 0.75)
    assert mock_modbus.holding[1007] == 75
    ents = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not [e for e in ents if e.domain == "number" and "_webui_" in e.unique_id]


async def test_modbus_out_of_range_rejected_by_lib_and_audited(hass, mock_modbus, mock_webui):
    entry = await _write_setup(hass)
    entry.runtime_data.async_unlock()
    events = async_capture_events(hass, EVENT_WRITE)
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.modbus.write_component_value("system_parameters", "gradient_hk1", 9)
    assert mock_modbus.holding[1007] == 60
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_modbus_write(
            entity="n", component="system_parameters", field_name="gradient_hk1", old=0.6, value=9, user=None
        )
    await hass.async_block_till_done()
    assert events[-1].data["result"] == "rejected"
    assert mock_modbus.holding[1007] == 60
