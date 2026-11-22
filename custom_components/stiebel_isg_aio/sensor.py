"""Sensoren: Modbus (pystiebeleltron-Felder) + WebUI (alle 39 val-IDs) + Version."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import IsgConfigEntry, IsgRuntime
from .entity import IsgModbusEntity, IsgWebUiEntity
from .webui_params import PARAMS

TEMP = UnitOfTemperature.CELSIUS

PARALLEL_UPDATES = 0


@dataclass(frozen=True)
class ModbusSensorDef:
    key: str  # = Modbus-Feldname (stabile unique_id)
    accessor: Callable[[Any], Any]
    unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = SensorStateClass.MEASUREMENT
    precision: int | None = None


def _t(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    return ModbusSensorDef(key, acc, TEMP, SensorDeviceClass.TEMPERATURE, precision=1)


def _kwh(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    return ModbusSensorDef(
        key, acc, UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY,
        SensorStateClass.TOTAL_INCREASING,
    )


def _h(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    # state_class MEASUREMENT wie stiebel_eltron_isg, damit die Langzeitstatistik durchläuft
    return ModbusSensorDef(
        key, acc, UnitOfTime.HOURS, SensorDeviceClass.DURATION,
        SensorStateClass.MEASUREMENT,
    )


def _kwh_day(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    # Tagesregister ohne state_class (wie stiebel_eltron_isg): Restwert wird erst um Mitternacht übernommen
    return ModbusSensorDef(key, acc, UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY, None)


def _hz(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    return ModbusSensorDef(key, acc, UnitOfFrequency.HERTZ, SensorDeviceClass.FREQUENCY)


def _m3h(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    return ModbusSensorDef(
        key, acc, UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR, SensorDeviceClass.VOLUME_FLOW_RATE
    )


def _pct(key: str, acc: Callable[[Any], Any]) -> ModbusSensorDef:
    return ModbusSensorDef(key, acc, PERCENTAGE, SensorDeviceClass.HUMIDITY)


# Felder 1:1 aus pystiebeleltron.lwz (0.8.0); fehlend/UNAVAILABLE => None => unavailable.
MODBUS_SENSORS: tuple[ModbusSensorDef, ...] = (
    _t("actual_room_t_hc1", lambda a: a.system_values.actual_room_t_hc1),
    _t("set_room_temperature_hc1", lambda a: a.system_values.set_room_temperature_hc1),
    _t("outside_temperature", lambda a: a.system_values.outside_temperature),
    _t("actual_value_hc1", lambda a: a.system_values.actual_value_hc1),
    _t("set_value_hc1", lambda a: a.system_values.set_value_hc1),
    _t("flow_temperature", lambda a: a.system_values.flow_temperature),
    _t("return_temperature", lambda a: a.system_values.return_temperature),
    _t("actual_dhw_t", lambda a: a.system_values.actual_dhw_t),
    _t("dhw_set_temperature", lambda a: a.system_values.dhw_set_temperature),
    _t("hot_gas_temperature", lambda a: a.system_values.hot_gas_temperature),
    ModbusSensorDef("pressure_htg_circ", lambda a: a.system_values.pressure_htg_circ,
                    UnitOfPressure.BAR, SensorDeviceClass.PRESSURE, precision=1),
    ModbusSensorDef("high_pressure", lambda a: a.system_values.high_pressure,
                    UnitOfPressure.BAR, SensorDeviceClass.PRESSURE, precision=2),
    ModbusSensorDef("low_pressure", lambda a: a.system_values.low_pressure,
                    UnitOfPressure.BAR, SensorDeviceClass.PRESSURE, precision=2),
    ModbusSensorDef(
        "flow_rate", lambda a: a.system_values.flow_rate,
        UnitOfVolumeFlowRate.LITERS_PER_MINUTE, SensorDeviceClass.VOLUME_FLOW_RATE,
    ),
    _hz("compressor_speed", lambda a: a.system_values.compressor_speed),
    # keine state_class (wie stiebel_eltron_isg), damit die Statistik-Klasse beim Umstieg identisch bleibt
    ModbusSensorDef("compressor_starts", lambda a: a.system_values.compressor_starts,
                    None, None, None),
    ModbusSensorDef("operating_status", lambda a: a.system_state.operating_status,
                    None, None, None),
    _kwh("heat_meter_htg_day_and_total", lambda a: a.energy_data.heat_meter_htg_day_and_total),
    _kwh("heat_meter_dhw_day_and_total", lambda a: a.energy_data.heat_meter_dhw_day_and_total),
    _kwh("pwr_con_htg_day_and_total", lambda a: a.energy_data.pwr_con_htg_day_and_total),
    _kwh("pwr_con_dhw_day_and_total", lambda a: a.energy_data.pwr_con_dhw_day_and_total),
    # --- Ergänzung für den Umstieg von stiebel_eltron_isg (Felder aus pystiebeleltron.lwz) ---
    _t("actual_room_t_hc2", lambda a: a.system_values.actual_room_t_hc2),
    _t("set_room_temperature_hc2", lambda a: a.system_values.set_room_temperature_hc2),
    _t("actual_value_hc2", lambda a: a.system_values.actual_value_hc2),
    _t("set_value_hc2", lambda a: a.system_values.set_value_hc2),
    _t("dew_point_temp_hc1", lambda a: a.system_values.dew_point_temp_hc1),
    _t("dew_point_temp_hc2", lambda a: a.system_values.dew_point_temp_hc2),
    _pct("relative_humidity_hc1", lambda a: a.system_values.relative_humidity_hc1),
    _pct("relative_humidity_hc2", lambda a: a.system_values.relative_humidity_hc2),
    _hz("ventilation_air_actual_fan_speed", lambda a: a.system_values.ventilation_air_actual_fan_speed),
    _m3h("ventilation_air_set_flow_rate", lambda a: a.system_values.ventilation_air_set_flow_rate),
    _hz("extract_air_actual_fan_speed", lambda a: a.system_values.extract_air_actual_fan_speed),
    _m3h("extract_air_set_flow_rate", lambda a: a.system_values.extract_air_set_flow_rate),
    _pct("extract_air_humidity", lambda a: a.system_values.extract_air_humidity),
    _t("extract_air_temp", lambda a: a.system_values.extract_air_temp),
    _t("extract_air_dew_point", lambda a: a.system_values.extract_air_dew_point),
    ModbusSensorDef(
        "sg_ready_operating_state", lambda a: a.energy_system_information.sg_ready_operating_state,
        None, None, None,
    ),
    _kwh("heat_meter_htg_ttl", lambda a: a.energy_data.heat_meter_htg_ttl),
    _kwh("heat_meter_dhw_ttl", lambda a: a.energy_data.heat_meter_dhw_ttl),
    _kwh("pwr_con_htg_ttl", lambda a: a.energy_data.pwr_con_htg_ttl),
    _kwh("pwr_con_dhw_ttl", lambda a: a.energy_data.pwr_con_dhw_ttl),
    _kwh("heat_m_boost_htg_ttl", lambda a: a.energy_data.heat_m_boost_htg_ttl),
    _kwh("heat_m_boost_dhw_ttl", lambda a: a.energy_data.heat_m_boost_dhw_ttl),
    _kwh("heat_m_recovery_day_and_total", lambda a: a.energy_data.heat_m_recovery_day_and_total),
    _kwh("heat_m_recovery_ttl", lambda a: a.energy_data.heat_m_recovery_ttl),
    _kwh_day("heat_meter_htg_day", lambda a: a.energy_data.heat_meter_htg_day),
    _kwh_day("heat_meter_dhw_day", lambda a: a.energy_data.heat_meter_dhw_day),
    _kwh_day("pwr_con_htg_day", lambda a: a.energy_data.pwr_con_htg_day),
    _kwh_day("pwr_con_dhw_day", lambda a: a.energy_data.pwr_con_dhw_day),
    _kwh_day("heat_m_recovery_day", lambda a: a.energy_data.heat_m_recovery_day),
    _h("compressor_heating", lambda a: a.energy_data.compressor_heating),
    _h("compressor_dhw", lambda a: a.energy_data.compressor_dhw),
    _h("elec_booster_heating", lambda a: a.energy_data.elec_booster_heating),
    _h("elec_booster_dhw", lambda a: a.energy_data.elec_booster_dhw),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: IsgConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [
        IsgModbusSensor(runtime, d) for d in MODBUS_SENSORS
    ]
    if runtime.webui is not None:
        entities += [IsgWebUiSensor(runtime, p) for p in PARAMS]
        entities.append(IsgWebVersionSensor(runtime))
    async_add_entities(entities)


class IsgModbusSensor(IsgModbusEntity, SensorEntity):
    def __init__(self, runtime: IsgRuntime, d: ModbusSensorDef) -> None:
        super().__init__(runtime, d.key, d.accessor)
        self._attr_translation_key = d.key
        self._attr_native_unit_of_measurement = d.unit
        self._attr_device_class = d.device_class
        self._attr_state_class = d.state_class
        if d.precision is not None:
            self._attr_suggested_display_precision = d.precision

    @property
    def native_value(self) -> float | int | None:
        return self._raw


class IsgWebUiSensor(IsgWebUiEntity, SensorEntity):
    """Jeder WebUI-Parameter (auch schreibbare) bleibt zusätzlich ein Sensor."""

    def __init__(self, runtime: IsgRuntime, p) -> None:
        super().__init__(runtime, p.vid, f"webui_{p.vid}")
        self._attr_translation_key = p.object_id
        self._attr_native_unit_of_measurement = p.unit
        self._attr_icon = p.icon
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        return self._float


class IsgWebVersionSensor(CoordinatorEntity, SensorEntity):
    """sensor.*_isg_web_version — primärer Drift-Indikator."""

    _attr_has_entity_name = True
    _attr_translation_key = "isg_web_version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime: IsgRuntime) -> None:
        super().__init__(runtime.webui)
        self._attr_unique_id = f"{runtime.entry.entry_id}_isg_web_version"
        self._attr_device_info = runtime.device_info

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        return data.version if data else None

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.native_value is not None
