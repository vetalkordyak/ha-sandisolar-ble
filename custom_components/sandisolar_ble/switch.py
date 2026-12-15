from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SettingEntity, setup_settings

if TYPE_CHECKING:
    from . import SandisolarConfigEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: SandisolarConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    setup_settings(hass, entry, async_add_entities, "switch", SettingSwitch)


class SettingSwitch(SettingEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        raw = self.raw
        return None if raw is None else raw == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(0)
