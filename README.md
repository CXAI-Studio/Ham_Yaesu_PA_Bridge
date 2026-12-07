# Yaesu CAT Bridge

**English** | [简体中文](README.zh-CN.md)

[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/) ![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey) [![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A GUI bridge that lets a device speaking the **FTDX9000 CAT dialect** talk to a **modern Yaesu transceiver** over RS-232C.

Old amplifiers, antenna tuners, band decoders and logging software still speak the FTDX9000 command set: 8-digit frequencies, 27-byte status frames. Current Yaesu radios use 9-digit frequencies and 28- or 30-byte status frames. Plug them together directly and you get garbage — most infamously a **10× frequency error**, because `14250000` and `014250000` differ by exactly one leading zero.

This program sits between the two serial ports and translates in both directions, in real time.

![](docs/screenshot.png)

Screenshot

## Features

-   **Five radio dialects** — FTDX101MP, FTDX101D, FT-710, FTDX10, FTX-1 — all presented to the amplifier as FTDX9000.
-   **Bidirectional and stateful** — frequency, mode, filter width, IF shift, power, meter readings, memory channels, TX state.
-   **Dark UI throughout** — deep grays rather than pure black, elevation by lightness, desaturated accents, and every label/background pair checked against WCAG AA.
-   **A comparison panel, not a log viewer** — both ends of the link shown side by side, with a live mismatch indicator.
-   **Runs in the tray** — closing the window keeps the bridge running. Right-click the tray icon to start/stop, switch model, toggle autostart.
-   **No configuration files to write** — settings persist automatically to `%APPDATA%\YaesuCAT\config.json`.

## Supported radios

| Radio | Frequency digits | `IF` status frame | CAT `ID` | Notes |
| --- | --- | --- | --- | --- |
| FTDX101MP | 9 | 28 bytes | `0682` | power scale to 200 W |
| FTDX101D | 9 | 28 bytes | `0681` | power scale to 100 W |
| FT-710 | 9 | 28 bytes | `0800` | no `FR` command |
| FTDX10 | 9 | 28 bytes | `0761` | no `FR` command |
| FTX-1 | 9 | **30 bytes** | `0840` | 5-char memory field, C4FM mode codes |

The amplifier side is always **FTDX9000**: 8-digit frequency, 27-byte status frame.

## Usage

1.  Connect the amplifier-side device to one serial port, the radio to another.
2.  In the **A 功放** row pick the amplifier’s port, baud rate and frame format (FTDX9000 is usually 4800 8N2).
3.  In the **B 电台** row pick the radio’s port (modern Yaesu rigs are usually 38400 8N1).
4.  Select the radio model and the `ID` code to report to the amplifier (`0101` is the safe default).
5.  Press **启动**. The 两侧状态 panel shows each side’s frequency, mode and TX state side by side; the log shows every command and its translation.

## Wiring notes

-   The two sides are **independent**: set each port’s baud rate to match its own device, not the other end’s.
-   On FTDX101 the baud rate menu is called **232C RATE**, not `CAT RATE`.
-   FTDX101 series disables RS-232C entirely when `TUNER SELECT` is `EXT1/2/3`. Set it back to `INT` first.
-   USB-to-serial adapters: check the port number in Device Manager, then press 刷新 in the app.

## How it works

Every dialect is described by a small frozen dataclass in [`yaesu_bridge/dialects.py`](yaesu_bridge/dialects.py); the conversion logic exists once and reads those fields. Adding a radio means adding one table row.

The status frame length follows a single formula, which is also the clearest evidence that these command sets share one ancestor:

```
len = 2 + mem + freq + 1(sign) + 4(clarifier) + 5(P4..P8) + 2(P9) + 1(P10) + 1(';')
FTDX9000      2+3+8+1+4+5+2+1+1 = 27
101/710/10    2+3+9+1+4+5+2+1+1 = 28
FTX-1         2+5+9+1+4+5+2+1+1 = 30
```

### The 10× trap

Between 8 and 9 digit frequencies the only difference is a leading zero:

| Approach | Result | Symptom |
| --- | --- | --- |
| Drop the last digit: `014250000` → `01425000` | 1,425,000 Hz | 10× too low |
| Pad on the right: `14250000` → `142500000` | 142,500,000 Hz | 10× too high |
| Fixed slice `s9[1:9]` | correct | **hides the bug on every HF band** |

The third one is the dangerous one: it works across the entire HF range and only fails above 100 MHz or on a different rig. All frequency conversion therefore goes through a single `check_freq()` entry point, guarded by a negative-control test that deliberately breaks the width and asserts the suite catches it.

### Behaviour worth knowing

-   Read requests are passed through; only answers are rewritten (the difference lives in the reply, not the request).
-   `SQ`/`MG`\-style level scales are converted linearly between 0–255 and 0–100, which is lossy by about ±2 counts — the scales are genuinely different.
-   Mode codes are mapped by canonical name with fallbacks (`CW-U` → `CW`, `AM-N` → `AM`, `C4FM` → `FM`); the log records every approximation.
-   Commands the radio does not have (e.g. `FR` on FTDX10) return `?;` rather than a fabricated success.
-   Read request *shapes* differ between generations (`SQ0;` carries a selector, `MG;` does not); the bridge probes and remembers which form each radio accepts.

## Limitations

-   Level scale conversion is lossy (≈ ±2 counts).
-   Mode mapping picks the closest available mode; it cannot invent one.
-   FTX-1’s `FR` is Dual/Single, which is not the same concept as FTDX9000’s main/sub selection — the mapping is approximate.
-   No level conversion or power is provided; use the correct RS-232C cabling for each end.
-   The tray integration is Windows-only. The GUI and the bridge itself are cross-platform.

## License

[MIT](LICENSE). Not affiliated with or endorsed by Yaesu Musen Co., Ltd. “Yaesu”, “FTDX9000”, “FTDX101” and other model names are trademarks of their respective owners.