"""Inverter settings that the integration can change over Bluetooth (holding registers).

Only these registers are ever written, one at a time with Modbus 0x06, and only after the user has
turned on "Allow changing inverter settings" in the integration options. Each write is read back and
compared before the new value is shown.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Inverter device types (holding register 2) on which these registers were checked. On other models the
# controls are created disabled (see entity.py).
VERIFIED_DEVICE_TYPES = {3006}  # AO-6KSL-G3 / SANDISOLAR SD-PRO-4865WP-EU

# Holding registers 139..209 cover every setting below; read as one block.
SETTINGS_BLOCK = (139, 71)


@dataclass(frozen=True)
class Setting:
    key: str
    addr: int
    kind: str                     # "select", "number" or "switch"
    options: dict[int, str] = field(default_factory=dict)   # select: raw value -> option key
    minimum: float = 0
    maximum: float = 0
    step: float = 1
    scale: float = 1              # physical = raw * scale
    unit: str | None = None

    def to_raw(self, value: float) -> int:
        return round(value / self.scale)

    def from_raw(self, raw: int) -> float:
        return raw * self.scale

    def valid(self, raw: int | None) -> bool:
        """A value this integration knows how to show and may write.

        Also used on the value read from the inverter: on a model where the register means something
        else or uses other values, the entity is not created (or shows as unavailable), so it can
        never display or send a value it does not understand.
        """
        if raw is None:
            return False
        if self.kind == "switch":
            return raw in (0, 1)
        if self.kind == "select":
            return raw in self.options
        lo, hi, step = self.to_raw(self.minimum), self.to_raw(self.maximum), self.to_raw(self.step)
        return lo <= raw <= hi and (raw - lo) % step == 0


SETTINGS: list[Setting] = [
    # Priorities
    Setting("output_source_priority", 182, "select", {0: "sol", 1: "uti", 2: "sbu"}),
    Setting("charger_source_priority", 181, "select", {0: "cso", 1: "snu", 2: "oso"}),
    # Charging from the grid
    Setting("grid_charging", 145, "switch"),
    Setting("grid_charge_current", 189, "number", minimum=1, maximum=100, step=1, scale=0.1, unit="A"),
    Setting("generator_charging", 144, "switch"),
    # Battery SOC limits
    Setting("charge_stop_soc", 139, "number", minimum=10, maximum=100, unit="%"),
    Setting("on_grid_discharge_stop_soc", 140, "number", minimum=10, maximum=90, unit="%"),
    Setting("off_grid_discharge_stop_soc", 141, "number", minimum=5, maximum=90, unit="%"),
    Setting("on_grid_discharge_resume_soc", 185, "number", minimum=20, maximum=100, unit="%"),
    Setting("off_grid_discharge_resume_soc", 187, "number", minimum=0, maximum=100, unit="%"),
    # Other
    Setting("buzzer", 207, "switch"),
    Setting("overload_to_bypass", 208, "switch"),
    Setting("ac_input_range", 209, "select", {0: "apl", 1: "ups"}),
]

if not all(SETTINGS_BLOCK[0] <= s.addr < SETTINGS_BLOCK[0] + SETTINGS_BLOCK[1] for s in SETTINGS):
    raise RuntimeError("SETTINGS_BLOCK does not cover every setting")


def allowed(addr: int, raw: int) -> bool:
    """Final guard before anything is sent: only listed registers and values within their limits."""
    return any(s.addr == addr and s.valid(raw) for s in SETTINGS)
