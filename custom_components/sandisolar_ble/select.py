from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import Coordinator
from .entity import SettingEntity, setup_settings
from .settings import Setting

if TYPE_CHECKING:
    from . import SandisolarConfigEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: SandisolarConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    setup_settings(hass, entry, async_add_entities, "select", SettingSelect)


class SettingSelect(SettingEntity, SelectEntity):
    def __init__(self, coordinator: Coordinator, setting: Setting) -> None:
        super().__init__(coordinator, setting)
        self._attr_options = list(setting.options.values())
        self._raw_of = {v: k for k, v in setting.options.items()}

    @property
    def current_option(self) -> str | None:
        raw = self.raw
        return None if raw is None else self.setting.options.get(raw)

    async def async_select_option(self, option: str) -> None:
        await self._write(self._raw_of[option])
