from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass as D, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfElectricCurrent as A, UnitOfElectricPotential as V, UnitOfFrequency as F, UnitOfPower as W, UnitOfTemperature as T
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

SENSORS = [
    ("battery_soc", "Battery SOC", PERCENTAGE, D.BATTERY),
    ("battery_voltage", "Battery voltage", V.VOLT, D.VOLTAGE),
    ("battery_current", "Battery current", A.AMPERE, D.CURRENT),
    ("battery_temperature", "Battery temperature", T.CELSIUS, D.TEMPERATURE),
    ("battery_soh", "Battery SOH", PERCENTAGE, None),
    ("battery_charge_power", "Battery charge power", W.WATT, D.POWER),
    ("battery_discharge_power", "Battery discharge power", W.WATT, D.POWER),
    ("bms_max_charge_current", "BMS max charge current", A.AMPERE, D.CURRENT),
    ("bms_max_discharge_current", "BMS max discharge current", A.AMPERE, D.CURRENT),
    ("grid_voltage", "Grid voltage", V.VOLT, D.VOLTAGE),
    ("grid_current", "Grid current", A.AMPERE, D.CURRENT),
    ("grid_frequency", "Grid frequency", F.HERTZ, D.FREQUENCY),
    ("power_from_grid", "Power from grid", W.WATT, D.POWER),
    ("eps_voltage", "Output voltage", V.VOLT, D.VOLTAGE),
    ("eps_frequency", "Output frequency", F.HERTZ, D.FREQUENCY),
    ("eps_power", "Output power", W.WATT, D.POWER),
    ("load_power", "Load power", W.WATT, D.POWER),
    ("status", "Inverter status", None, None),
    ("fault", "Fault code", None, None),
    ("warning", "Warning code", None, None),
]


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities(Sensor(c, entry, *s) for s in SENSORS)


class Sensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key, name, unit, dclass):
        super().__init__(coordinator)
        self._key = key
        self._attr_name = name
        self._attr_unique_id = f"{entry.data['logger']}_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = dclass
        if unit:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_info = DeviceInfo(
            identifiers={("sandisolar_ble", entry.data["logger"])},
            name="SANDISOLAR inverter",
            manufacturer="SANDISOLAR / Aohai",
            model="AO-6KSL-G3 (SD-PRO-4865WP-EU)",
        )

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self._key)
