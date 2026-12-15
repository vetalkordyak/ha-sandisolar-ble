# SANDISOLAR BLE for Home Assistant

<img src="custom_components/sandisolar_ble/brand/icon.png" alt="icon" width="96" align="right">

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Validate](https://github.com/vetalkordyak/ha-sandisolar-ble/actions/workflows/validate.yml/badge.svg)](https://github.com/vetalkordyak/ha-sandisolar-ble/actions/workflows/validate.yml)

> [!IMPORTANT]
> **Works with a completely stock inverter — no extra hardware, no soldering, no wiring.**
> No ESP32 inside the inverter, no RS-485/USB cable, no firmware flashing, no cloud account needed.
> The integration talks to the Wi-Fi/BLE data logger that ships with the inverter, over Bluetooth.
> All you need is Home Assistant with Bluetooth (the host adapter or any ESPHome Bluetooth proxy).

Reads (and, if you allow it, configures) a **SANDISOLAR / Aohai** hybrid inverter (tested: SD-PRO-4865WP-EU = Aohai AO-6KSL-G3)
through the **stock Wi-Fi/BLE data logger** (`WFxxxxxxxx`) over Bluetooth.
Works with the host Bluetooth adapter or any **ESPHome Bluetooth proxy** with `active: true`.

🇺🇦 [Українською нижче](#українською)

> [!WARNING]
> **Security: the stock logger's Bluetooth has no protection.** Every logger uses the same built-in
> encryption key and there is no pairing or PIN. While the logger's Bluetooth is enabled, **anyone within
> radio range (typically 10-50 m) can read the inverter and change its settings - even switch it off or
> start a firmware update - without any password or account.** This is a flaw of the vendor's logger, not
> something this project adds; but this project works through it, and keeping Bluetooth enabled for it
> keeps the door open.
> Reduce the risk: this integration keeps the logger's Bluetooth active while it polls (the logger switches
> it off only after ~30 minutes without traffic), so disable the integration when you do not need it, and
> avoid using it where strangers can get close to the inverter (apartment blocks, street-side
> installations). The optional cloud wake-up turns Bluetooth back on whenever the logger switches it off,
> so with it Bluetooth stays on permanently. The vendor was notified in December 2026.

<p align="center"><img src="https://raw.githubusercontent.com/vetalkordyak/ha-sandisolar-ble/main/docs/inverter.svg" alt="SANDISOLAR SD-PRO-4865WP-EU inverter (illustration)" width="360"></p>

## Screenshots

<p align="center">
  <img src="docs/device.png" alt="Device page in Home Assistant" width="860"><br>
  <sub>The inverter in Home Assistant: model, firmware and serial number are read from the inverter itself (serial hidden here).</sub>
</p>

<p align="center">
  <img src="docs/history.png" alt="Battery SOC, power and grid voltage history" width="640"><br>
  <sub>A day with two grid outages: battery SOC, load / battery charge / battery discharge power and grid voltage (example data).</sub>
</p>

<p align="center">
  <img src="docs/options.png" alt="Poll interval option" width="480"><br>
  <sub>The integration's <b>Configure</b> dialog: poll interval (default 120 s); newer versions also have the <i>Allow changing inverter settings</i> switch.</sub>
</p>

## Tested devices

| Inverter | Logger firmware | Battery / BMS | Status |
|---|---|---|---|
| SANDISOLAR SD-PRO-4865WP-EU (SANDISOLAR 6500W Off-Grid Solar Hybrid Inverter 48V) = Aohai AO-6KSL-G3, device type 3006 | V1.0.1.2 | Deye SE-G5.1 Pro over CAN (PYLON) | ✅ works |

Other SANDISOLAR / Aohai inverters with the same `WFxxxxxxxx` BLE logger use the same Aohai Modbus map
and should work too. If you try another model, please open an issue with the
[diagnostics file](#adding-another-model-or-battery) — the serial number is removed from it automatically.

## Features

- Auto-discovery of the logger over Bluetooth (manufacturer id 14945, service `00ff`).
- Polls every 2 minutes by default (adjustable from 30 s to 1 h in the integration's **Configure** dialog): connects, reads the Modbus input registers (~435 registers in 5 blocks), disconnects.
  Request size adapts to the negotiated Bluetooth MTU (works through ESPHome proxies).
- A single failed Bluetooth poll does not blank the sensors: the last values are kept for up to 3 missed polls (~6 min at the default interval), then the sensors become unavailable.
- **Read-only by default**: only Modbus functions 0x03/0x04 are sent until you allow changes.
- **Optional: change basic settings over Bluetooth** (off by default; turn on *Allow changing inverter settings* in **Configure**).
  Then these appear as configuration entities of the device: output source priority (SOL / UTI / SBU), charger
  source priority (CSO / SNU / OSO), grid charging on/off and current (1–100 A; the real maximum depends on the model, and the inverter refuses higher values), generator charging on/off,
  charge stop SOC, discharge stop and resume SOC on grid / off grid, buzzer, overload to bypass, AC input range
  (APL / UPS). Only these registers can be written, one at a time (Modbus 0x06), within the limits shown;
  every change is read back from the inverter and an error is shown if it did not take. Turning the option off
  removes the entities again.
  Other models: a control only appears when the inverter reports a value the integration understands for that
  register, and goes unavailable if the value ever changes to something unknown. On models other than the tested
  one the controls are created **disabled**, because a register may mean something else there (an unused register
  also reads 0): enable the ones whose values match the inverter's own display. Values above a model's own limits
  are refused by the inverter and shown as an error; nothing is changed then.
- **Optional: wake Bluetooth through the cloud.** The logger switches its Bluetooth off after ~30 minutes
  without traffic and after a restart (e.g. a power cut). If you enter your HaiPower account under
  **⋮ → Reconfigure**,
  the integration asks the vendor cloud in the background when the logger has not been reachable for two polls
  in a row (at most every 10 minutes; the pause doubles up to 1 hour while the checks do not help). With an
  account, the integration also starts when the logger is unreachable, so it can wake it; the sensors appear with
  the first successful poll. If the cloud reports Bluetooth off, it switches it on (inverter register 231 = 1),
  exactly like *Bluetooth Enabled → Set* in the app. If the flag already reads *on* (it can stay set after the
  logger stopped Bluetooth by itself), Bluetooth is restarted: 231 = 0, a 15 s pause, then 231 = 1. Only the account's device list and that register are read and nothing else is sent. The password is stored as
  the MD5 hash the cloud expects, which works like the password for this cloud. If the cloud rejects the
  password three times in a row, cloud checks stop and Home Assistant asks you to re-enter it.
  *Phone number login:* enter the number exactly as in the HaiPower app, usually **without the country code**
  (e.g. `631234567`, not `+380631234567`). Leave the account empty to never use the cloud.
- Device model, nominal power, serial number and firmware are read from the inverter itself.
- **Adaptive sensor set**: core sensors are always created; ~100 optional sensors appear automatically
  as soon as your hardware reports a value for them. So a battery whose BMS sends cell data gets cell
  sensors, an inverter with panels gets PV sensors, a parallel system gets parallel sensors, and so on.

| Group | Sensors |
|---|---|
| Core (always) | battery SOC / SOH / voltage / current / temperature / charge & discharge power, BMS charge & discharge current limits, grid voltage / current / frequency / power from grid, output voltage / frequency / power, load power, inverter status, fault code, warning code |
| Battery / BMS (if reported) | rated & remaining capacity, cycle count, min / max cell voltage + cell index, cell voltage delta, min / max cell temperature + index, cell & module count, BMS status / error / warning words, BMS software & hardware version, BMS company code |
| PV (if panels) | PV1…PV16 voltage / current / power, total PV power |
| Generator (if running) | voltage, current, frequency, power |
| Energy (kWh) | today / total for output, PV, battery charge & discharge, AC charge, load, grid import & export |
| Diagnostic | inverter / boost / LLC / ambient / NTC temperatures, bus voltage, power factor, fan speed, operating time, derating mode, parallel role |
| Parallel (if in a group) | parallel PV / grid / load / battery power |

## Installation

### Home Assistant with the built-in Marketplace (HACS is part of Home Assistant)

1. **Settings → Marketplace → Add from link** → `https://github.com/vetalkordyak/ha-sandisolar-ble` → **Add**.
2. Open **SANDISOLAR BLE** → **Install**, then restart Home Assistant.

### Older Home Assistant with HACS

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/vetalkordyak/ha-sandisolar-ble`, category **Integration**.
2. Install **SANDISOLAR BLE** and restart Home Assistant.

### Manual

Copy `custom_components/sandisolar_ble` into your `config/custom_components/` and restart Home Assistant.

### Add the device

1. The logger shows up under **Settings → Devices & services → Discovered**. Click **Add**.
   Or add it manually and enter the logger name printed on the stick (e.g. `WF12345678`).
2. Optional: **Settings → Devices & services → SANDISOLAR BLE → Configure** sets the poll interval
   (default 120 s) and allows changing inverter settings; **⋮ → Reconfigure** takes the optional HaiPower
   account for the Bluetooth wake-up. Each poll briefly occupies a Bluetooth proxy; if other Bluetooth sensors on the same
   proxy (e.g. Xiaomi thermometers) miss updates, use a longer interval or a dedicated proxy near the inverter.

### First connection: enable Bluetooth on the inverter

On the tested inverter, Bluetooth discovery must first be enabled in the
[HaiPower app](https://play.google.com/store/apps/details?id=com.aohai.power), in the inverter's
**Setting → General Setting** screen:

1. Set **Bluetooth Enabled → Enable**.
2. Press **Set** — selecting *Enable* alone is not sufficient.
3. The logger (`WFxxxxxxxx`) now advertises over Bluetooth and Home Assistant discovers it within a minute.

If the logger later stops being discovered (for example after a power cut), repeat **Enable → Set**,
or enter your HaiPower account under **⋮ → Reconfigure** and the integration will do it for you.
The app may still display *Enabled* even when Bluetooth is off.

### Requirements

- A connectable Bluetooth adapter or ESPHome proxy within range of the logger.
- While Home Assistant is connected (a few seconds per poll, every 2 minutes by default), the HaiPower app *Local Tool*
  may not be able to connect at the same moment.

## Adding another model or battery

1. Install the integration and let it run for a few minutes.
2. **Settings → Devices & services → SANDISOLAR BLE → ⋮ → Download diagnostics.**
   The file contains the decoded values and the raw non-zero registers (serial number removed).
3. Open an issue with the file, your inverter model and battery/BMS. That is enough to add sensors or a model name.

## Notes

- Some BMS do not send everything over CAN/RS-485. For example a Deye SE-G5.1 Pro over CAN (PYLON)
  does not report cell voltages, so those sensors simply never appear.
- Register map and BLE framing (AES-128-CBC wrapped Modbus RTU) are based on the excellent
  reverse-engineering work in [PiotrAuguscik/sandisolar-esp32](https://github.com/PiotrAuguscik/sandisolar-esp32).
- **Companion tool:** [vetalkordyak/aohai-ble-tool](https://github.com/vetalkordyak/aohai-ble-tool) - a command line
  tool (Linux, macOS, Windows) for the same logger: change inverter settings, back them up, read firmware
  versions and update the logger / inverter firmware over Bluetooth.
- Not affiliated with SANDISOLAR or Aohai. Use at your own risk, especially when changing settings.
- The SANDISOLAR name and logo are trademarks of their owner and are used here only to identify compatible devices.
  The inverter illustration is an original drawing for this project.

---

## Українською

> [!IMPORTANT]
> **Працює із заводським інвертором як є: без паяння, без проводів і без додаткових плат.**
> Не треба ставити ESP32 в інвертор, тягнути кабель RS-485/USB, перепрошувати логер чи реєструватися в хмарі.
> Інтеграція підключається по Bluetooth до штатного Wi-Fi/BLE логера, який іде в комплекті з інвертором.
> Потрібен лише Home Assistant з Bluetooth (адаптер сервера або будь-який ESPHome Bluetooth proxy).

> [!WARNING]
> **Безпека: Bluetooth штатного логера нічим не захищений.** У всіх логерах однаковий вшитий ключ
> шифрування, а сполучення (pairing) чи PIN-коду немає. Поки Bluetooth логера увімкнений, **будь-хто в
> радіусі дії радіо (зазвичай 10–50 м) може читати дані інвертора і змінювати його налаштування — навіть
> вимкнути його чи запустити оновлення прошивки — без пароля чи акаунта.** Це вада логера виробника, а не
> цього проєкту, але проєкт працює саме через неї, і ввімкнений для нього Bluetooth тримає ці двері відчиненими.
> Як зменшити ризик: ця інтеграція тримає Bluetooth логера активним, поки опитує його (сам логер вимикає
> Bluetooth лише через ~30 хвилин без обміну), тож вимикайте інтеграцію, коли вона не потрібна, і не
> користуйтеся нею там, де до інвертора можуть підійти сторонні (багатоквартирні будинки, установки біля
> вулиці). Необов'язкове ввімкнення через хмару знову вмикає Bluetooth щоразу, коли логер його вимикає,
> тож із ним Bluetooth увімкнений постійно. Виробника про проблему повідомлено в грудні 2026 року.

Інтеграція читає дані з гібридного інвертора **SANDISOLAR / Aohai** (перевірено на SD-PRO-4865WP-EU / AO-6KSL-G3)
через **штатний Wi-Fi/BLE логер** по Bluetooth: без хмари (вона необов'язкова), без проводів RS-485 і без паяння.
Працює з Bluetooth-адаптером сервера або з будь-яким **ESPHome Bluetooth proxy** (`active: true`).

- Сама знаходить логер, раз на 2 хв підключається, читає регістри й відключається. Інтервал можна змінити від 30 с до 1 год: «Налаштування → Пристрої та служби → SANDISOLAR BLE → Налаштувати». Поодинокі збої Bluetooth не роблять датчики недоступними: останні значення тримаються до 3 пропущених опитувань (~6 хв).
- **За замовчуванням лише читання.** Якщо в «Налаштувати» ввімкнути *Дозволити зміну налаштувань інвертора*, у пристрої з'являться
  елементи керування: пріоритет джерела живлення (SOL / UTI / SBU) і заряду (CSO / SNU / OSO), заряд від мережі (увімк./вимк.
  і струм 1–100 А), заряд від генератора, SOC зупинки заряду, SOC зупинки й відновлення розряду з мережею і без, пищалка,
  байпас при перевантаженні, тип AC-входу (APL / UPS). Записуються лише ці регістри, по одному, у вказаних межах; кожна
  зміна перечитується з інвертора, і якщо вона не прийнялась, буде помилка. Для інших моделей елемент з'являється, лише
  якщо інвертор повертає для цього регістра зрозуміле значення, а на неперевірених моделях елементи створюються
  **вимкненими**: увімкніть ті, значення яких збігаються з екраном інвертора. Значення поза межами конкретної моделі
  інвертор відхиляє, і ви побачите помилку без жодних змін.
- **Необов'язково: ввімкнення Bluetooth через хмару.** Логер вимикає Bluetooth через ~30 хв без обміну і після
  перезапуску (наприклад, після вимкнення світла). Якщо вказати обліковий запис HaiPower у «⋮ → Переналаштувати», інтеграція після
  двох невдалих опитувань поспіль (не частіше ніж раз на 10 хв; якщо не допомагає — пауза подвоюється до 1 год) питає хмару; якщо Bluetooth вимкнено — вмикає його
  (регістр 231 = 1), як *Bluetooth Enabled → Set* у застосунку. Якщо прапорець уже «увімкнено» (він може лишатися після того, як логер сам вимкнув Bluetooth) — перезапускає Bluetooth: 231 = 0, пауза 15 с, 231 = 1.
  Читається лише список пристроїв і цей регістр, більше нічого не надсилається. Пароль зберігається як MD5-хеш, якого вимагає хмара; для неї він рівносильний паролю. З обліковим записом інтеграція запускається й тоді, коли логер недоступний, щоб мати змогу його розбудити. Якщо хмара тричі поспіль не прийме пароль, перевірки зупиняться, і Home Assistant попросить ввести його знову. *Вхід за номером телефону:* вводьте номер так, як у застосунку HaiPower, зазвичай **без коду країни** (напр. `631234567`, а не `+380631234567`). Порожнє поле — хмара не використовується.
- Перевірено на SANDISOLAR SD-PRO-4865WP-EU (SANDISOLAR 6500W Off-Grid Solar Hybrid Inverter 48V) з батареєю Deye SE-G5.1 Pro.
- Основні датчики є завжди. Додаткові (комірки, цикли, ємність, PV, генератор, паралель, лічильники енергії)
  з'являються самі, якщо ваш інвертор або BMS їх передає.
- Інша модель або батарея: «⋮ → Завантажити діагностику» і відкрийте issue з цим файлом (серійний номер з нього вирізано).

**Встановлення:**
- Home Assistant із вбудованим Marketplace: *Налаштування → Marketplace → Додати з посилання* → `https://github.com/vetalkordyak/ha-sandisolar-ble` → *Встановити* → перезапустити Home Assistant.
- Старіші версії з HACS: HACS → ⋮ → *Custom repositories* → те саме посилання, категорія *Integration* → встановити → перезапустити.
- Потім: «Налаштування → Пристрої та служби → Виявлено» → «Додати».

**Перше підключення:** у застосунку HaiPower відкрийте інвертор → *Setting → General Setting*:
1. *Bluetooth Enabled* → **Enable**;
2. натисніть **Set** (лише вибрати *Enable* недостатньо).

Якщо логер згодом перестане знаходитися (наприклад, після вимкнення світла), повторіть *Enable → Set*:
застосунок може показувати *Enabled*, навіть коли Bluetooth вимкнений. Або вкажіть обліковий запис HaiPower у «⋮ → Переналаштувати», і інтеграція зробить це сама.
Проксі або адаптер мають бути в зоні дії логера.

Протокол — за матеріалами проєкту [PiotrAuguscik/sandisolar-esp32](https://github.com/PiotrAuguscik/sandisolar-esp32).
Щоб змінювати налаштування інвертора, робити їх резервну копію або оновлювати прошивку по Bluetooth, є
окрема утиліта для командного рядка: [vetalkordyak/aohai-ble-tool](https://github.com/vetalkordyak/aohai-ble-tool).
Проєкт не пов'язаний із SANDISOLAR чи Aohai. Назва й логотип SANDISOLAR належать їхньому власнику і використані лише для позначення сумісних пристроїв; малюнок інвертора створено для цього проєкту.

## License

MIT
