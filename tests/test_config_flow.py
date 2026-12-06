"""Config-/Options-Flow (Modbus + HTTP gemockt)."""

from __future__ import annotations

from unittest.mock import patch

from modbus_connection import ModbusError
from pystiebeleltron import StiebelEltronModbusError, UnknownControllerModelError

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from custom_components.stiebel_isg_aio.const import DOMAIN

from .conftest import MODBUS_HOST, WEBUI_HOST, make_entry, setup_entry

BASE = {
    "host": MODBUS_HOST,
    "port": 502,
    "modbus_scan_interval": 30,
    "webui_scan_interval": 600,
    "webui_write_autolock_minutes": 15,
}


async def _start(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    return result


async def test_flow_with_webui_creates_entry_and_one_device(hass, mock_modbus, mock_webui):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BASE, "webui_host": WEBUI_HOST})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data["webui_host"] == WEBUI_HOST
    await hass.async_block_till_done()
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1
    assert entry.runtime_data.webui is not None


async def test_flow_without_webui_host_modbus_only_one_device(hass, mock_modbus, mock_webui):
    """Ohne WebUI-Host: kein WebUI-GET, ein Gerät, kein WebUiCoordinator."""
    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.check_webui") as probe:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
        probe.assert_not_called()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.data["webui_host"] == ""
    assert entry.runtime_data.webui is None
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1


async def test_flow_modbus_connection_error(hass, mock_modbus):
    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=StiebelEltronModbusError()):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "cannot_connect"}


async def test_flow_modbus_lib_error_cannot_connect(hass, mock_modbus):
    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=ModbusError("x")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["errors"] == {"base": "cannot_connect"}


async def test_flow_unknown_controller(hass, mock_modbus):
    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=UnknownControllerModelError(1)):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["errors"] == {"base": "unsupported_controller"}


async def test_flow_non_lwz_model_rejected(hass, mock_modbus):
    mock_modbus.input[5001] = 391  # WPM 3i
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["errors"] == {"base": "unsupported_controller"}


async def test_flow_webui_unreachable(hass, mock_modbus, mock_webui):
    mock_webui.fail_get = True
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BASE, "webui_host": WEBUI_HOST})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "webui_cannot_connect"}


async def test_flow_webui_without_version(hass, mock_modbus, mock_webui):
    mock_webui.version = None
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BASE, "webui_host": WEBUI_HOST})
    assert result["errors"] == {"base": "webui_no_version"}


async def test_flow_duplicate_aborts(hass, mock_modbus, mock_webui):
    make_entry(webui=False).add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_dhcp_discovery_creates_modbus_only_entry(hass, mock_modbus, mock_webui):
    info = DhcpServiceInfo(ip="192.0.2.50", hostname="servicewelt", macaddress="aabbccddeeff")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=info)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "discovery_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["host"] == "192.0.2.50" and result["data"]["webui_host"] == ""


async def test_options_flow_changes_autolock_and_reloads(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=True))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "modbus_scan_interval": 30,
            "webui_host": WEBUI_HOST,
            "webui_scan_interval": 600,
            "webui_write_autolock_minutes": 5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    rt = entry.runtime_data
    assert rt.autolock_minutes == 5
    assert rt.unlocked is False


async def test_options_flow_can_drop_webui_host(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=True))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "modbus_scan_interval": 30,
            "webui_host": "",
            "webui_scan_interval": 600,
            "webui_write_autolock_minutes": 15,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    rt = entry.runtime_data
    assert rt.webui is None
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1


# ---- unique_id (MAC) / DHCP-IP-Wechsel / Reconfigure ----------------------

MAC = "aa:bb:cc:dd:ee:ff"


def _dhcp(ip: str) -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname="servicewelt", macaddress="aabbccddeeff")


async def test_dhcp_sets_unique_id_on_new_entry(hass, mock_modbus, mock_webui):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp("192.0.2.50"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["result"].unique_id == MAC


async def test_dhcp_adopts_manual_entry_by_host(hass, mock_modbus, mock_webui):
    """Manuell angelegter Eintrag ohne unique_id bekommt per DHCP die MAC."""
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp(MODBUS_HOST))
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.unique_id == MAC
    assert entry.data["host"] == MODBUS_HOST


async def test_dhcp_updates_host_after_ip_change(hass, mock_modbus, mock_webui):
    """Bekannte MAC mit neuer IP: Modbus-Host (und gleicher WebUI-Host) werden nachgeführt."""
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, unique_id=MAC, data={**entry.data, "webui_host": MODBUS_HOST}
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp("192.0.2.99"))
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data["host"] == "192.0.2.99"
    assert entry.data["webui_host"] == "192.0.2.99"


async def test_reconfigure_changes_host(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=True))
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.20", "port": 502, "webui_host": "192.0.2.21"}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "192.0.2.20"
    assert entry.data["webui_host"] == "192.0.2.21"


async def test_reconfigure_modbus_error_shows_form(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    result = await entry.start_reconfigure_flow(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=StiebelEltronModbusError()):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.20", "port": 502, "webui_host": ""}
        )
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "cannot_connect"}
    assert entry.data["host"] == MODBUS_HOST


async def test_diagnostics_redacts_hosts(hass, mock_modbus, mock_webui):
    from custom_components.stiebel_isg_aio.diagnostics import async_get_config_entry_diagnostics

    entry = await setup_entry(hass, make_entry(webui=True))
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"]["host"] == "**REDACTED**"
    assert diag["entry"]["data"]["webui_host"] == "**REDACTED**"
    assert diag["modbus"]["model"] == "LWZ"
    assert diag["webui"]["isg_web_version"] == "v12.2.2"
    assert diag["write_lock"]["unlocked"] is False


# ---- Fehlerpfade + Recovery (config-flow-test-coverage) -------------------


async def test_flow_link_conflict_then_recovers(hass, mock_modbus, mock_webui):
    """HA-Modbus meldet Konflikt (HomeAssistantError) → Fehler; danach erfolgreicher Retry."""
    from homeassistant.exceptions import HomeAssistantError

    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=HomeAssistantError()):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "link_conflict"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_flow_unexpected_error_unknown(hass, mock_modbus):
    result = await _start(hass)
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=RuntimeError("boom")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    assert result["errors"] == {"base": "unknown"}


async def test_flow_webui_error_then_recovers(hass, mock_modbus, mock_webui):
    mock_webui.fail_get = True
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BASE, "webui_host": WEBUI_HOST})
    assert result["errors"] == {"base": "webui_cannot_connect"}
    mock_webui.fail_get = False
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BASE, "webui_host": WEBUI_HOST})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_dhcp_unreachable_aborts(hass, mock_modbus):
    with patch("custom_components.stiebel_isg_aio.config_flow.get_controller_model", side_effect=StiebelEltronModbusError()):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp("192.0.2.50")
        )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "cannot_connect"


async def test_dhcp_ignored_entry_aborts(hass, mock_modbus):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    MockConfigEntry(domain=DOMAIN, unique_id=MAC, source=config_entries.SOURCE_IGNORE).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp("192.0.2.50")
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_dhcp_ip_change_updates_webui_host_in_options(hass, mock_modbus, mock_webui):
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, unique_id=MAC, options={"webui_host": MODBUS_HOST})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=_dhcp("192.0.2.99")
    )
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == "192.0.2.99"
    assert entry.options["webui_host"] == "192.0.2.99"


async def test_reconfigure_to_other_entries_host_aborts(hass, mock_modbus, mock_webui):
    other = make_entry(webui=False)
    other.add_to_hass(hass)
    hass.config_entries.async_update_entry(other, data={**other.data, "host": "192.0.2.30"})
    entry = await setup_entry(hass, make_entry(webui=False))
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.30", "port": 502, "webui_host": ""}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_reconfigure_updates_webui_host_in_options(hass, mock_modbus, mock_webui):
    entry = make_entry(webui=False)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"webui_host": ""})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": MODBUS_HOST, "port": 502, "webui_host": WEBUI_HOST}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.options["webui_host"] == WEBUI_HOST


async def test_options_flow_webui_error_then_recovers(hass, mock_modbus, mock_webui):
    entry = await setup_entry(hass, make_entry(webui=False))
    opts = {
        "modbus_scan_interval": 30,
        "webui_host": WEBUI_HOST,
        "webui_scan_interval": 600,
        "webui_write_autolock_minutes": 15,
    }
    result = await hass.config_entries.options.async_init(entry.entry_id)
    mock_webui.fail_get = True
    result = await hass.config_entries.options.async_configure(result["flow_id"], opts)
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "webui_cannot_connect"}
    mock_webui.fail_get = False
    result = await hass.config_entries.options.async_configure(result["flow_id"], opts)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_names_are_brand_neutral(hass, mock_modbus, mock_webui):
    """Gerät heißt 'ISG' (Entity-IDs isg_*), Eintrag trägt beide Marken."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(BASE))
    entry = result["result"]
    assert entry.title == "Stiebel Eltron / Tecalor ISG"
    await hass.async_block_till_done()
    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    assert device.name == "ISG"
