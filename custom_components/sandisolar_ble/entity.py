"""Shared base for the setting entities (number / select / switch)."""
from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import Coordinator
from .settings import SETTINGS, VERIFIED_DEVICE_TYPES, Setting

if TYPE_CHECKING:
    from . import SandisolarConfigEntry


def device_info(coordinator: Coordinator) -> DeviceInfo:
    ident = coordinator.identity
    # Before the first successful poll the identity is unknown: leave the stored values as they are.
    known: dict[str, str] = {}
    if ident:
        known["manufacturer"] = ident.get("manufacturer") or "SANDISOLAR / Aohai"
    for key, field in (("model", "model"), ("serial", "serial_number"), ("firmware", "sw_version")):
        if ident.get(key):
            known[field] = ident[key]
    return DeviceInfo(identifiers={(DOMAIN, coordinator.logger_name)}, name="SANDISOLAR inverter", **known)


def setup_settings(hass: HomeAssistant, entry: SandisolarConfigEntry, async_add_entities: AddEntitiesCallback,
                   kind: str, cls: type[SettingEntity]) -> None:
    """Add the setting entities of one kind, or remove them when changes are not allowed."""
    coordinator = entry.runtime_data
    settings = [s for s in SETTINGS if s.kind == kind]
    if coordinator.allow_writes:
        added: set[str] = set()

        @callback
        def _add_supported() -> None:
            # Only settings this inverter reports with a value we understand; others appear later
            # if they ever do.
            new = [s for s in settings
                   if s.key not in added and s.valid(coordinator.settings.get(s.addr))]
            if new:
                added.update(s.key for s in new)
                async_add_entities(cls(coordinator, s) for s in new)

        _add_supported()
        entry.async_on_unload(coordinator.async_add_listener(_add_supported))
        return
    registry = er.async_get(hass)
    ids = {f"{coordinator.logger_name}_setting_{s.key}" for s in settings}
    for e in er.async_entries_for_config_entry(registry, entry.entry_id):
        if e.unique_id in ids:
            registry.async_remove(e.entity_id)


class SettingEntity(CoordinatorEntity[Coordinator]):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: Coordinator, setting: Setting) -> None:
        super().__init__(coordinator)
        self.setting = setting
        self._attr_translation_key = setting.key
        self._attr_unique_id = f"{coordinator.logger_name}_setting_{setting.key}"
        self._attr_device_info = device_info(coordinator)
        # A register can mean something else on a model it was not checked on (an unused register
        # also reads 0, which looks valid). There the controls start disabled; the user enables
        # the ones whose values match the inverter's own display.
        self._attr_entity_registry_enabled_default = coordinator.raw_holding.get(2) in VERIFIED_DEVICE_TYPES

    @property
    def raw(self) -> int | None:
        return self.coordinator.settings.get(self.setting.addr)

    @property
    def available(self) -> bool:
        return super().available and self.setting.valid(self.raw)

    async def _write(self, raw: int) -> None:
        await self.coordinator.async_write_setting(self.setting, raw)
