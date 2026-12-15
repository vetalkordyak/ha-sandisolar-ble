from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass as D, SensorEntity, SensorStateClass as S
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import Coordinator
from .entity import device_info
from .registers import GATES, INPUT, Reg

if TYPE_CHECKING:
    from . import SandisolarConfigEntry

PARALLEL_UPDATES = 0

UNITS = {
    "%": (PERCENTAGE, None),
    "V": (UnitOfElectricPotential.VOLT, D.VOLTAGE),
    "A": (UnitOfElectricCurrent.AMPERE, D.CURRENT),
    "W": (UnitOfPower.WATT, D.POWER),
    "VA": (UnitOfApparentPower.VOLT_AMPERE, D.APPARENT_POWER),
    "Hz": (UnitOfFrequency.HERTZ, D.FREQUENCY),
    "C": (UnitOfTemperature.CELSIUS, D.TEMPERATURE),
    "kWh": (UnitOfEnergy.KILO_WATT_HOUR, D.ENERGY),
    "Ah": ("Ah", None),
    "h": (UnitOfTime.HOURS, D.DURATION),
    "rpm": ("rpm", None),
}


# Display names that differ from the key (keys are kept stable: they form the unique_id).
NAMES = {
    "status": "Inverter status", "fault": "Fault code", "warning": "Warning code",
    "eps_voltage": "Output voltage", "eps_frequency": "Output frequency", "eps_current": "Output current",
    "eps_power": "Output power", "eps_apparent_power": "Output apparent power",
}


ACRONYMS = {"soc": "SOC", "soh": "SOH", "bms": "BMS", "ac": "AC", "ntc": "NTC", "ipm": "IPM", "llc": "LLC", "pv": "PV"}


def _title(key: str) -> str:
    words = [ACRONYMS.get(w, w) for w in key.split("_")]
    words = [("PV" + w[2:]) if w.startswith("pv") and w[2:].isdigit() else w for w in words]
    return " ".join(words)[:1].upper() + " ".join(words)[1:]


def _present(reg: Reg, data: dict) -> bool:
    if not reg.optional:
        return True
    value = data.get(reg.key)
    if not value:
        return False
    gate = GATES.get(reg.key)
    return not gate or bool(data.get(gate))


async def async_setup_entry(hass: HomeAssistant, entry: SandisolarConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    coordinator = entry.runtime_data
    added: set[str] = set()
    # Optional sensors that were created before (and not deleted by the user) are
    # always restored, even if the inverter reports 0 right now (e.g. a daily
    # counter after midnight). Otherwise they would show as unavailable.
    prefix = f"{entry.data['logger']}_"
    known = {
        e.unique_id.removeprefix(prefix)
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "sensor" and e.unique_id.startswith(prefix)
    }

    @callback
    def _add_new() -> None:
        data = coordinator.data or {}
        new = [
            Sensor(coordinator, entry, r)
            for r in INPUT
            if r.key not in added and (r.key in known or _present(r, data))
        ]
        if new:
            added.update(s.reg.key for s in new)
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class Sensor(CoordinatorEntity[Coordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: Coordinator, entry: SandisolarConfigEntry, reg: Reg) -> None:
        super().__init__(coordinator)
        self.reg = reg
        logger = entry.data["logger"]
        self._attr_name = NAMES.get(reg.key) or _title(reg.key)
        self._attr_unique_id = f"{logger}_{reg.key}"
        unit, dclass = UNITS.get(reg.unit, (None, None))
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = D.BATTERY if reg.key == "battery_soc" else dclass
        if reg.unit == "kWh":  # daily counters reset at midnight: total_increasing handles that
            self._attr_state_class = S.TOTAL_INCREASING
        elif unit:
            self._attr_state_class = S.MEASUREMENT
        if reg.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = device_info(coordinator)

    @property
    def native_value(self) -> float | int | None:
        return (self.coordinator.data or {}).get(self.reg.key)
