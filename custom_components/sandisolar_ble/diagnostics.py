"""Diagnostics download: raw register dump to help add support for other models / batteries."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

if TYPE_CHECKING:
    from . import SandisolarConfigEntry

SERIAL_REGS = range(5, 13)  # holding 5..12 = ASCII serial number


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SandisolarConfigEntry) -> dict[str, Any]:
    c = entry.runtime_data
    holding = {a: (0 if a in SERIAL_REGS else v) for a, v in c.raw_holding.items()}
    return {
        "identity": async_redact_data(c.identity, {"serial"}),
        "decoded": c.data,
        "input_registers": {str(a): v for a, v in sorted(c.raw_input.items()) if v},
        "holding_registers": {str(a): v for a, v in sorted(holding.items()) if v},
        "settings_registers": {str(a): v for a, v in sorted(c.settings.items())},
        "allow_writes": c.allow_writes,
        "cloud_configured": c.cloud_configured,
        "settings_unsupported": c.settings_unsupported,
        "cloud_status": c.cloud_status,
    }
