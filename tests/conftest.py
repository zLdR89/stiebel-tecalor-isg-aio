"""Gemeinsame Fixtures: Modbus-Mock (echte pystiebeleltron-Lib) + gemockte WebUI-HTTP-Antworten."""

from __future__ import annotations

import json
import re
from collections.abc import Generator
from unittest.mock import patch

import pytest
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pystiebeleltron import ControllerModel
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.const import CONF_HOST, CONF_PORT

from custom_components.stiebel_isg_aio.const import (
    CONF_AUTOLOCK_MINUTES,
    CONF_MODBUS_INTERVAL,
    CONF_WEBUI_HOST,
    CONF_WEBUI_INTERVAL,
    DOMAIN,
)
from custom_components.stiebel_isg_aio.webui_params import PARAMS

MODBUS_HOST = "192.0.2.10"  # TEST-NET, nie eine echte Anlage
WEBUI_HOST = "192.0.2.11"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


class FakeIsg:
    """Gemockte WebUI: liefert pro Seite HTML mit jsvalues + Footer, zeichnet POSTs auf."""

    def __init__(self) -> None:
        self.version = "v12.2.2"
        self.values: dict[str, str | None] = {
            "61": "200", "162": "4,0", "152": "5", "167": "2",
        }
        self.omit: set[str] = set()
        self.posts: list[dict[str, str]] = []
        self.post_response: dict = {"success": True}
        self.fail_get = False

    def page_html(self, page: str) -> str:
        lines = []
        for p in PARAMS:
            if p.page != page or p.vid in self.omit:
                continue
            val = self.values.get(p.vid, "1,5" if p.vid not in self.values else self.values[p.vid])
            lines.append(f"jsvalues['{p.vid}'] = new Array();")
            lines.append(f"jsvalues['{p.vid}']['val']='{'' if val is None else val}';")
        footer = f'<span class="versionsNummer">{self.version}</span>' if self.version else ""
        return "\n".join(lines) + "\n" + footer


class _Resp:
    def __init__(self, text: str) -> None:
        self._text = text

    def raise_for_status(self) -> None:
        return None

    async def text(self, **_: object) -> str:
        return self._text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    def __init__(self, isg: FakeIsg) -> None:
        self.isg = isg

    def get(self, url: str, **_: object):
        import aiohttp

        if self.isg.fail_get:
            raise aiohttp.ClientConnectionError("down")
        m = re.search(r"\?s=([\d,]+)", url)
        return _AwaitableResp(_Resp(self.isg.page_html(m.group(1))))

    def post(self, url: str, data: dict | None = None, **_: object):
        assert url.endswith("/save.php")
        self.isg.posts.append(dict(data or {}))
        return _AwaitableResp(_Resp(json.dumps(self.isg.post_response)))


class _AwaitableResp:
    """Unterstützt `await session.get(...)` UND `async with session.get(...)`."""

    def __init__(self, resp: _Resp) -> None:
        self._resp = resp

    def __await__(self):
        async def _c():
            return self._resp

        return _c().__await__()

    async def __aenter__(self):
        return self._resp

    async def __aexit__(self, *a):
        return False


@pytest.fixture
def isg() -> FakeIsg:
    return FakeIsg()


@pytest.fixture
def mock_webui(isg: FakeIsg) -> Generator[FakeIsg]:
    session = _Session(isg)
    with (
        patch("custom_components.stiebel_isg_aio.coordinator.async_get_clientsession", return_value=session),
        patch("custom_components.stiebel_isg_aio.config_flow.async_get_clientsession", return_value=session),
    ):
        yield isg


@pytest.fixture
def modbus_unit() -> MockModbusUnit:
    unit = MockModbusConnection().for_unit(1)
    unit.input[5001] = ControllerModel.LWZ.value  # Controller-Identifikation
    unit.input[6] = 215  # Außentemperatur 21,5 °C
    unit.input[15] = 480  # WW-Ist 48,0 °C
    unit.input[11] = 0x8000  # UNAVAILABLE-Sentinel → Vorlauf unavailable
    unit.holding[1007] = 60  # Steigung 0,60
    unit.holding[1008] = 100  # Fußpunkt 10,0
    unit.holding[1001] = 210
    unit.holding[1000] = 11
    return unit


@pytest.fixture
def mock_modbus(modbus_unit: MockModbusUnit):
    """Ersetzt HA-Modbus-Unit-Beschaffung durch die In-Memory-Unit."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def temp_unit(*_a, **_k):
        yield modbus_unit

    with (
        patch("custom_components.stiebel_isg_aio.async_get_unit", return_value=modbus_unit),
        patch("custom_components.stiebel_isg_aio.config_flow.async_get_temporary_unit", temp_unit),
    ):
        yield modbus_unit


def make_entry(
    *,
    webui: bool = True,
    autolock: int = 15,
) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Stiebel Eltron / Tecalor ISG",
        data={
            CONF_HOST: MODBUS_HOST,
            CONF_PORT: 502,
            CONF_MODBUS_INTERVAL: 30,
            CONF_WEBUI_HOST: WEBUI_HOST if webui else "",
            CONF_WEBUI_INTERVAL: 600,
            CONF_AUTOLOCK_MINUTES: autolock,
        },
    )


async def setup_entry(hass, entry: MockConfigEntry) -> MockConfigEntry:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def setup_entry_with_writes(hass, entry: MockConfigEntry) -> MockConfigEntry:
    """Wie setup_entry, aber die standardmäßig deaktivierten number-Entities werden aktiviert."""
    from homeassistant.helpers import entity_registry as er

    await setup_entry(hass, entry)
    reg = er.async_get(hass)
    changed = False
    for e in er.async_entries_for_config_entry(reg, entry.entry_id):
        if e.domain == "number" and e.disabled_by is not None:
            reg.async_update_entity(e.entity_id, disabled_by=None)
            changed = True
    if changed:
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    return entry
