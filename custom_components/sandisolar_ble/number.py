from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import Coordinator
from .entity import SettingEntity, setup_settings
from .settings import Setting

if TYPE_CHECKING:
    from . import SandisolarConfigEntry

PARALLEL_UPDATES = 1
UNITS = {"%": PERCENTAGE, "A": UnitOfElectricCurrent.AMPERE}


async def async_setup_entry(hass: HomeAssistant, entry: SandisolarConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    setup_settings(hass, entry, async_add_entities, "number", SettingNumber)


class SettingNumber(SettingEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: Coordinator, setting: Setting) -> None:
        super().__init__(coordinator, setting)
        self._attr_native_min_value = setting.minimum
        self._attr_native_max_value = setting.maximum
        self._attr_native_step = setting.step
        self._attr_native_unit_of_measurement = UNITS.get(setting.unit)
        if setting.unit == "A":
            self._attr_device_class = NumberDeviceClass.CURRENT

    @property
    def native_value(self) -> float | None:
        raw = self.raw
        return None if raw is None else round(self.setting.from_raw(raw), 2)

    async def async_set_native_value(self, value: float) -> None:
        raw = self.setting.to_raw(value)
        if abs(self.setting.from_raw(raw) - value) > 1e-6 or not self.setting.valid(raw):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="out_of_range",
                                         translation_placeholders={"setting": self.setting.key, "value": str(value)})
        await self._write(raw)
