# SANDISOLAR BLE (read-only) for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)

Reads a **SANDISOLAR / Aohai** hybrid inverter (tested: SD-PRO-4865WP-EU = Aohai AO-6KSL-G3)
through the **stock Wi-Fi/BLE data logger** (`WFxxxxxxxx`) over Bluetooth — no cloud, no RS-485 wiring,
no soldering. Works with the host Bluetooth adapter or any **ESPHome Bluetooth proxy** with `active: true`.

🇺🇦 [Українською нижче](#українською)

## Features

- Auto-discovery of the logger over Bluetooth (manufacturer id 14945, service `00ff`).
- Polls every 60 s: connects, reads Modbus input registers, disconnects.
- **Read-only**: only Modbus functions 0x03/0x04 are ever sent. The integration never changes inverter settings.
- 20 sensors:

| Sensor | Unit |
|---|---|
| Battery SOC / SOH | % |
| Battery voltage / current / temperature | V / A / °C |
| Battery charge / discharge power | W |
| BMS max charge / discharge current | A |
| Grid voltage / current / frequency, power from grid | V / A / Hz / W |
| Output (EPS) voltage / frequency / power, load power | V / Hz / W |
| Inverter status, fault code, warning code | — |

## Installation

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/vetalkordyak/ha-sandisolar-ble`, category **Integration**.
2. Install **SANDISOLAR BLE (read-only)** and restart Home Assistant.
3. The logger shows up under **Settings → Devices & services → Discovered**. Click **Add**.
   Or add it manually and enter the logger name printed on the stick (e.g. `WF12345678`).

### Requirements

- Bluetooth must be enabled on the inverter: in the HaiPower app, **Setting → General Setting →
  Bluetooth Enabled → Enable → Set**.
- A connectable Bluetooth adapter or ESPHome proxy within range of the logger.
- While Home Assistant is connected (a few seconds each minute), the HaiPower app *Local Tool*
  may not be able to connect at the same moment.

## Notes

- Cell voltages: the inverter exposes cell min/max registers, but many BMS (e.g. Deye over CAN/PYLON)
  do not send them, so they are not included.
- Register map and BLE framing (AES-128-CBC wrapped Modbus RTU) are based on the excellent
  reverse-engineering work in [PiotrAuguscik/sandisolar-esp32](https://github.com/PiotrAuguscik/sandisolar-esp32).
- Not affiliated with SANDISOLAR or Aohai. Use at your own risk.

---

## Українською

Інтеграція читає дані з гібридного інвертора **SANDISOLAR / Aohai** (перевірено на SD-PRO-4865WP-EU / AO-6KSL-G3)
через **штатний Wi-Fi/BLE логер** по Bluetooth: без хмари, без проводів RS-485 і без паяння.
Працює з Bluetooth-адаптером сервера або з будь-яким **ESPHome Bluetooth proxy** (`active: true`).

- Сама знаходить логер, раз на 60 с підключається, читає регістри й відключається.
- **Тільки читання**: налаштувань інвертора не змінює.
- 20 датчиків: SOC, SOH, напруга/струм/температура/потужність батареї, ліміти BMS, мережа, вихід, навантаження, статус і коди помилок.

**Встановлення:** HACS → ⋮ → *Custom repositories* → `https://github.com/vetalkordyak/ha-sandisolar-ble`
(категорія *Integration*) → встановити → перезапустити Home Assistant → «Налаштування → Пристрої та служби → Виявлено» → «Додати».

**Важливо:** у застосунку HaiPower має бути ввімкнений Bluetooth: *Setting → General Setting → Bluetooth Enabled → Enable → Set*.
Проксі або адаптер мають бути в зоні дії логера.

Протокол — за матеріалами проєкту [PiotrAuguscik/sandisolar-esp32](https://github.com/PiotrAuguscik/sandisolar-esp32).
Проєкт не пов'язаний із SANDISOLAR чи Aohai.

## License

MIT
