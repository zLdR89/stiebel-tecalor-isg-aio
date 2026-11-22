"""Config-/Options-Flow: Modbus Pflicht, WebUI-Host optional."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
from modbus_connection import ModbusError, ModbusTcpParams
from pystiebeleltron import (
    StiebelEltronModbusError,
    UnknownControllerModelError,
    get_controller_model,
)
import voluptuous as vol

from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .const import (
    CONF_AUTOLOCK_MINUTES,
    CONF_MODBUS_INTERVAL,
    CONF_WEBUI_HOST,
    CONF_WEBUI_INTERVAL,
    DEFAULT_AUTOLOCK_MINUTES,
    DEFAULT_MODBUS_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_WEBUI_INTERVAL,
    DOMAIN,
    UNIT_ID,
    WEBUI_TIMEOUT,
)
from .coordinator_modbus import SUPPORTED_MODELS
from .coordinator_webui import extract_isg_web_version
from .webui_params import PAGES

_LOGGER = logging.getLogger(__name__)


def _num(min_: int, max_: int) -> vol.All:
    return vol.All(
        NumberSelector(NumberSelectorConfig(min=min_, max=max_, mode=NumberSelectorMode.BOX)),
        vol.Coerce(int),
    )


def _flags_schema(defaults: dict[str, Any]) -> dict[Any, Any]:
    return {
        vol.Required(CONF_MODBUS_INTERVAL, default=defaults.get(CONF_MODBUS_INTERVAL, DEFAULT_MODBUS_INTERVAL)): _num(5, 3600),
        vol.Optional(CONF_WEBUI_HOST, description={"suggested_value": defaults.get(CONF_WEBUI_HOST, "")}): TextSelector(),
        vol.Required(CONF_WEBUI_INTERVAL, default=defaults.get(CONF_WEBUI_INTERVAL, DEFAULT_WEBUI_INTERVAL)): _num(60, 86400),
        vol.Required(CONF_AUTOLOCK_MINUTES, default=defaults.get(CONF_AUTOLOCK_MINUTES, DEFAULT_AUTOLOCK_MINUTES)): _num(0, 240),
    }



def user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, vol.UNDEFINED)): TextSelector(),
            vol.Required(CONF_PORT, default=d.get(CONF_PORT, DEFAULT_PORT)): _num(1, 65535),
            **_flags_schema(d),
        }
    )


async def check_modbus(hass: HomeAssistant, host: str, port: int) -> str | None:
    """Pflicht-Test. Liefert Fehlerschlüssel oder None."""
    try:
        async with async_get_temporary_unit(hass, ModbusTcpParams(host=host, port=port), UNIT_ID) as unit:
            model = await get_controller_model(unit)
    except UnknownControllerModelError:
        return "unsupported_controller"
    except HomeAssistantError:
        return "link_conflict"
    except (StiebelEltronModbusError, ModbusError):
        return "cannot_connect"
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unerwarteter Fehler beim Modbus-Test")
        return "unknown"
    if model not in SUPPORTED_MODELS:
        return "unsupported_controller"
    return None


async def check_webui(hass: HomeAssistant, host: str) -> str | None:
    """Ein GET nur, wenn WebUI-Host gesetzt ist. Liefert Fehlerschlüssel oder None."""
    try:
        session = async_get_clientsession(hass)
        async with session.get(
            f"http://{host}/?s={PAGES[0]}", timeout=aiohttp.ClientTimeout(total=WEBUI_TIMEOUT)
        ) as resp:
            resp.raise_for_status()
            html = await resp.text(errors="ignore")
    except (aiohttp.ClientError, TimeoutError):
        return "webui_cannot_connect"
    if extract_isg_web_version(html) is None:
        return "webui_no_version"
    return None


async def _validate(hass: HomeAssistant, data: dict[str, Any]) -> str | None:
    if err := await check_modbus(hass, data[CONF_HOST], data[CONF_PORT]):
        return err
    if (data.get(CONF_WEBUI_HOST) or "").strip():
        return await check_webui(hass, data[CONF_WEBUI_HOST].strip())
    return None


def reconfigure_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)): TextSelector(),
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): _num(1, 65535),
            vol.Optional(CONF_WEBUI_HOST, description={"suggested_value": defaults.get(CONF_WEBUI_HOST, "")}): TextSelector(),
        }
    )


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out[CONF_WEBUI_HOST] = (out.get(CONF_WEBUI_HOST) or "").strip()
    return out


class IsgConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _discovered_host: str

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _clean(user_input)
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST], CONF_PORT: user_input[CONF_PORT]})
            if error := await _validate(self.hass, user_input):
                errors["base"] = error
            else:
                return self.async_create_entry(title="Tecalor ISG", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(user_schema(), user_input),
            errors=errors,
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        mac = format_mac(discovery_info.macaddress)
        ip = discovery_info.ip
        await self.async_set_unique_id(mac)
        for entry in self._async_current_entries(include_ignore=False):
            if entry.unique_id == mac or (
                entry.unique_id is None and entry.data.get(CONF_HOST) == ip
            ):
                self._async_adopt_discovery(entry, mac, ip)
                return self.async_abort(reason="already_configured")
        self._abort_if_unique_id_configured()  # u.a. ignorierte Einträge
        self._async_abort_entries_match({CONF_HOST: ip})
        if error := await check_modbus(self.hass, discovery_info.ip, DEFAULT_PORT):
            return self.async_abort(reason=error)
        self._discovered_host = discovery_info.ip
        self.context["title_placeholders"] = {CONF_HOST: discovery_info.ip}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="Tecalor ISG",
                data={
                    CONF_HOST: self._discovered_host,
                    CONF_PORT: DEFAULT_PORT,
                    CONF_WEBUI_HOST: "",
                },
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={CONF_HOST: self._discovered_host},
        )

    @callback
    def _async_adopt_discovery(self, entry: ConfigEntry, mac: str, ip: str) -> None:
        """Bestehenden Eintrag an die MAC binden; neue IP übernehmen (auch WebUI, falls gleicher Host)."""
        old = entry.data.get(CONF_HOST)
        data = dict(entry.data)
        options = dict(entry.options)
        if old != ip:
            data[CONF_HOST] = ip
            if data.get(CONF_WEBUI_HOST) == old:
                data[CONF_WEBUI_HOST] = ip
            if options.get(CONF_WEBUI_HOST) == old:
                options[CONF_WEBUI_HOST] = ip
        changed = self.hass.config_entries.async_update_entry(
            entry, unique_id=mac, data=data, options=options
        )
        if old != ip and changed:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Host/Port (und WebUI-Host) ändern, ohne den Eintrag neu anzulegen."""
        entry = self._get_reconfigure_entry()
        current = {**entry.data, **entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _clean(user_input)
            for other in self._async_current_entries(include_ignore=False):
                if (
                    other.entry_id != entry.entry_id
                    and other.data.get(CONF_HOST) == user_input[CONF_HOST]
                    and other.data.get(CONF_PORT) == user_input[CONF_PORT]
                ):
                    return self.async_abort(reason="already_configured")
            if error := await _validate(self.hass, user_input):
                errors["base"] = error
            else:
                options = dict(entry.options)
                if CONF_WEBUI_HOST in options:
                    options[CONF_WEBUI_HOST] = user_input[CONF_WEBUI_HOST]
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input, options=options
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=reconfigure_schema(user_input or current),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> IsgOptionsFlow:
        return IsgOptionsFlow()


class IsgOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            user_input = _clean(user_input)
            host = user_input.get(CONF_WEBUI_HOST)
            if host and (error := await check_webui(self.hass, host)):
                errors["base"] = error
            else:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_flags_schema(user_input or current)),
            errors=errors,
        )
