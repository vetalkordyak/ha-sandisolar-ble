"""Aohai Modbus map (v2.14) as used by SANDISOLAR / Aohai inverters.

Based on the catalogue in github.com/PiotrAuguscik/sandisolar-esp32 (docs/experimental-parameters.md).
Most rows are model-dependent: a sensor marked optional is only created once the device reports a
meaningful value for it, so different models / batteries / BMS expose different sensor sets.
"""
from __future__ import annotations

from dataclasses import dataclass

# Input register blocks to poll (start, count). Every block is <=125 registers.
INPUT_BLOCKS = [(0, 125), (125, 75), (250, 125), (375, 60), (450, 50)]
# Holding registers read once per connection for identity (read-only, function 0x03).
HOLDING_BLOCKS = [(0, 70)]

# Value reported by BMS for "not available" temperatures (S16 -2730 = -273.0 C).
INVALID_TEMPS = {-2730, -32768}


@dataclass(frozen=True)
class Reg:
    key: str
    addr: int
    enc: str          # u16 / s16 / u32 / s32
    scale: float
    unit: str | None  # %, V, A, W, VA, Hz, C, kWh, Ah, h, rpm, None
    optional: bool = True       # create only after a non-zero/valid value is seen
    diagnostic: bool = False
    total: bool = False         # energy counter (total_increasing)


def _pv(n: int) -> list[Reg]:
    return [
        Reg(f"pv{n}_voltage", 62 + 2 * n, "u16", 0.1, "V"),
        Reg(f"pv{n}_current", 63 + 2 * n, "u16", 0.1, "A"),
        Reg(f"pv{n}_power", 250 + 2 * n, "u32", 0.1, "W"),
    ]


INPUT: list[Reg] = [
    # status
    Reg("status", 0, "u16", 1, None, optional=False),
    Reg("fault", 32, "u16", 1, None, optional=False),
    Reg("warning", 33, "u16", 1, None, optional=False),
    Reg("fault_subcode", 34, "u16", 1, None, diagnostic=True),
    Reg("warning_subcode", 35, "u16", 1, None, diagnostic=True),
    Reg("derating_mode", 38, "u16", 1, None, diagnostic=True),
    # inverter
    Reg("inverter_voltage", 2, "u16", 0.1, "V", diagnostic=True),
    Reg("inverter_current", 5, "s16", 0.1, "A", diagnostic=True),
    Reg("bus_voltage", 8, "u16", 0.1, "V", diagnostic=True),
    Reg("inverter_temperature", 10, "s16", 0.1, "C", diagnostic=True),
    Reg("boost_ipm_temperature", 11, "s16", 0.1, "C", diagnostic=True),
    Reg("llc_temperature", 12, "s16", 0.1, "C", diagnostic=True),
    Reg("battery_ntc_temperature", 13, "s16", 0.1, "C", diagnostic=True),
    Reg("ambient_temperature", 14, "s16", 0.1, "C", diagnostic=True),
    Reg("fan_speed", 106, "u16", 1, "rpm", diagnostic=True),
    Reg("operating_time", 107, "u32", 1 / 120, "h", diagnostic=True),  # raw x 30 s
    # grid
    Reg("grid_voltage", 42, "u16", 0.1, "V", optional=False),
    Reg("grid_current", 43, "s16", 0.1, "A", optional=False),
    Reg("grid_frequency", 51, "u16", 0.01, "Hz", optional=False),
    Reg("power_factor", 52, "s16", 0.0001, None, diagnostic=True),
    Reg("power_from_grid", 320, "u32", 0.1, "W", optional=False),
    Reg("grid_export_power", 328, "u32", 0.1, "W"),
    # output / load
    Reg("eps_voltage", 55, "u16", 0.1, "V", optional=False),
    Reg("eps_frequency", 54, "u16", 0.01, "Hz", optional=False),
    Reg("eps_current", 56, "u16", 0.1, "A"),
    Reg("eps_power", 334, "u32", 0.1, "W", optional=False),
    Reg("eps_apparent_power", 332, "u32", 0.1, "VA"),
    Reg("load_power", 330, "u32", 0.1, "W", optional=False),
    Reg("self_consumption_power", 347, "u32", 0.1, "W"),
    # PV
    Reg("pv_total_power", 250, "u32", 0.1, "W"),
    *[r for n in range(1, 17) for r in _pv(n)],
    # generator
    Reg("generator_voltage", 96, "u16", 0.1, "V"),
    Reg("generator_current", 97, "u16", 0.1, "A"),
    Reg("generator_frequency", 102, "u16", 0.01, "Hz"),
    Reg("generator_power", 363, "u32", 0.1, "W"),
    # battery (core)
    Reg("battery_voltage", 127, "u16", 0.1, "V", optional=False),
    Reg("battery_soc", 128, "u16", 1, "%", optional=False),
    Reg("battery_current", 141, "s16", 0.01, "A", optional=False),
    Reg("battery_temperature", 142, "s16", 0.1, "C", optional=False),
    Reg("battery_soh", 152, "u16", 1, "%", optional=False),
    Reg("battery_charge_power", 351, "u32", 0.1, "W", optional=False),
    Reg("battery_discharge_power", 349, "u32", 0.1, "W", optional=False),
    Reg("bms_max_charge_current", 143, "u16", 0.1, "A", optional=False),
    Reg("bms_max_discharge_current", 144, "u16", 0.1, "A", optional=False),
    # battery / BMS (depends on what the BMS sends)
    Reg("battery_type", 126, "u16", 1, None, diagnostic=True),
    Reg("bms_status", 130, "u16", 1, None, diagnostic=True),
    Reg("bms_error_1", 131, "u16", 1, None, diagnostic=True),
    Reg("bms_error_2", 132, "u16", 1, None, diagnostic=True),
    Reg("bms_error_3", 133, "u16", 1, None, diagnostic=True),
    Reg("bms_error_4", 134, "u16", 1, None, diagnostic=True),
    Reg("bms_warning_1", 135, "u16", 1, None, diagnostic=True),
    Reg("bms_warning_2", 136, "u16", 1, None, diagnostic=True),
    Reg("bms_warning_3", 137, "u16", 1, None, diagnostic=True),
    Reg("bms_warning_4", 138, "u16", 1, None, diagnostic=True),
    Reg("battery_rated_capacity", 145, "u16", 0.1, "Ah"),
    Reg("battery_remaining_capacity", 146, "u16", 0.1, "Ah"),
    Reg("bms_software_major", 147, "u16", 1, None, diagnostic=True),
    Reg("bms_software_minor", 148, "u16", 1, None, diagnostic=True),
    Reg("bms_hardware_version", 149, "u16", 1, None, diagnostic=True),
    Reg("battery_cell_voltage_delta", 150, "u16", 0.001, "V"),
    Reg("battery_cycle_count", 151, "u16", 1, None),
    Reg("battery_charge_voltage", 153, "u16", 0.1, "V", diagnostic=True),
    Reg("battery_max_cell_voltage", 157, "u16", 0.001, "V"),
    Reg("battery_min_cell_voltage", 158, "u16", 0.001, "V"),
    Reg("battery_module_count", 159, "u16", 1, None, diagnostic=True),
    Reg("battery_cell_count", 160, "u16", 1, None, diagnostic=True),
    Reg("battery_max_voltage_cell", 161, "u16", 1, None, diagnostic=True),
    Reg("battery_min_voltage_cell", 162, "u16", 1, None, diagnostic=True),
    Reg("battery_max_cell_temperature", 163, "s16", 0.1, "C"),
    Reg("battery_min_cell_temperature", 164, "s16", 0.1, "C"),
    Reg("battery_max_temperature_cell", 165, "u16", 1, None, diagnostic=True),
    Reg("battery_min_temperature_cell", 166, "u16", 1, None, diagnostic=True),
    Reg("bms_company_code", 170, "u16", 1, None, diagnostic=True),
    # energy counters (kWh)
    Reg("output_energy_today", 375, "u32", 0.1, "kWh"),
    Reg("output_energy_total", 377, "u32", 0.1, "kWh", total=True),
    Reg("pv_energy_today", 379, "u32", 0.1, "kWh"),
    Reg("pv_energy_total", 381, "u32", 0.1, "kWh", total=True),
    Reg("battery_charge_energy_today", 383, "u32", 0.1, "kWh"),
    Reg("battery_charge_energy_total", 385, "u32", 0.1, "kWh", total=True),
    Reg("battery_discharge_energy_today", 387, "u32", 0.1, "kWh"),
    Reg("battery_discharge_energy_total", 389, "u32", 0.1, "kWh", total=True),
    Reg("ac_charge_energy_today", 391, "u32", 0.1, "kWh"),
    Reg("ac_charge_energy_total", 393, "u32", 0.1, "kWh", total=True),
    Reg("load_energy_today", 407, "u32", 0.1, "kWh"),
    Reg("load_energy_total", 409, "u32", 0.1, "kWh", total=True),
    Reg("grid_export_energy_today", 411, "u32", 0.1, "kWh"),
    Reg("grid_export_energy_total", 413, "u32", 0.1, "kWh", total=True),
    Reg("grid_import_energy_today", 415, "u32", 0.1, "kWh"),
    Reg("grid_import_energy_total", 417, "u32", 0.1, "kWh", total=True),
    # parallel systems (only appear on units in a parallel group)
    Reg("parallel_role", 450, "u16", 1, None, diagnostic=True),
    Reg("parallel_pv_power", 456, "u32", 0.1, "W"),
    Reg("parallel_grid_power", 458, "s32", 0.1, "W"),
    Reg("parallel_load_power", 460, "u32", 0.1, "W"),
    Reg("parallel_battery_power", 462, "s32", 0.1, "W"),
]

# Sensors that only make sense when another value proves the hardware is in use
# (e.g. a floating PV input can show a few volts with no panels connected).
GATES: dict[str, str] = {
    **{f"pv{n}_{q}": f"pv{n}_power" for n in range(1, 17) for q in ("voltage", "current")},
    "generator_voltage": "generator_frequency",
    "generator_current": "generator_frequency",
    "generator_power": "generator_frequency",
}

# Known device type codes (holding 2 / input 36). Unknown codes are shown as "type NNNN".
DEVICE_TYPES = {3006: "AO-6KSL-G3"}


def _word(regs: dict[int, int], addr: int, enc: str) -> int | None:
    if addr not in regs or (enc in ("u32", "s32") and addr + 1 not in regs):
        return None
    if enc == "u16":
        return regs[addr]
    if enc == "s16":
        v = regs[addr]
        return v - 65536 if v > 32767 else v
    v = (regs[addr] << 16) | regs[addr + 1]
    if enc == "s32" and v > 0x7FFFFFFF:
        v -= 1 << 32
    return v


def decode(regs: dict[int, int]) -> dict[str, float | int | None]:
    out: dict[str, float | int | None] = {}
    for r in INPUT:
        raw = _word(regs, r.addr, r.enc)
        if raw is None or (r.unit == "C" and raw in INVALID_TEMPS):
            out[r.key] = None
            continue
        v = raw * r.scale
        out[r.key] = round(v, 4) if isinstance(v, float) else v
    return out


def _ascii(regs: dict[int, int], start: int, count: int) -> str:
    b = b"".join(regs.get(a, 0).to_bytes(2, "big") for a in range(start, start + count))
    return b.replace(b"\0", b"").decode("ascii", "ignore").strip()


def identity(holding: dict[int, int]) -> dict[str, str | None]:
    dtype = holding.get(2)
    power = _word(holding, 63, "u32")
    model = DEVICE_TYPES.get(dtype, f"type {dtype}" if dtype else None)
    if power:
        model = f"{model} ({power / 10000:.1f} kW)" if model else f"{power / 10000:.1f} kW"
    fw = " / ".join(x for x in (_ascii(holding, 28, 3), _ascii(holding, 31, 2) + f"{holding.get(33, 0):02d}",
                                 _ascii(holding, 34, 2) + f"{holding.get(36, 0):02d}") if x)
    return {
        "model": model,
        "serial": _ascii(holding, 5, 8) or None,
        "manufacturer": _ascii(holding, 50, 8) or None,
        "firmware": fw or None,
    }
