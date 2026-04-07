<p align="center">
  <img src="docs/images/board_cover.png" alt="MCB32 Board Simulator — ET-STM32F ARM KIT" width="640"/>
</p>

<h1 align="center">MCB32 Board Simulator</h1>

<p align="center">
  <strong>A cycle-accurate desktop emulator for the ET-STM32F ARM KIT development board</strong><br/>
  STM32F107VC · ARM Cortex-M3 @ 72 MHz · ILI9341 TFT · ADS7846 Touch · Full Peripheral I/O
</p>

<p align="center">
  <img src="https://img.shields.io/badge/MCU-STM32F107VC-00599C?style=flat-square&logo=stmicroelectronics&logoColor=white" alt="MCU"/>
  <img src="https://img.shields.io/badge/Core-ARM_Cortex--M3-0091BD?style=flat-square&logo=arm&logoColor=white" alt="Core"/>
  <img src="https://img.shields.io/badge/GUI-PyQt5-41CD52?style=flat-square&logo=qt&logoColor=white" alt="GUI"/>
  <img src="https://img.shields.io/badge/Emulation-Unicorn_Engine-8B5CF6?style=flat-square" alt="Emulation"/>
  <img src="https://img.shields.io/badge/Compiler-Keil_ARMCC_5-FF6F00?style=flat-square" alt="Compiler"/>
  <img src="https://img.shields.io/badge/License-Apache_2.0-D22128?style=flat-square" alt="License"/>
</p>

---

##  Quick Links

| Resource | Description |
|:---|:---|
| [Benutzerhandbuch (User Manual)](docs/handbuch/Benutzerhandbuch.pdf) | Complete user manual — installation, usage, and troubleshooting guide |
| [Board Schematic](datasheets/ET-STM32F_ARM_KIT_Schematic.pdf) | Electrical schematic of the ET-STM32F ARM KIT board |
| [Windows Setup (Prebuilt)](prebuilt/Programm/MCB32Simulator_Setup.exe) | Installer wizard build (license, install directory, Keil path, desktop shortcut option) |
| [Windows Single-File EXE (Prebuilt)](prebuilt/Programm/dist/MCB32Simulator/MCB32Simulator.exe) | Portable self-contained executable build |

---

## Overview

The **MCB32 Board Simulator** is a full-system desktop emulator purpose-built for the **ET-STM32F ARM KIT** — a Connectivity-Line teaching platform widely used in embedded systems education. It enables students and educators to develop, compile, and interactively test ARM Cortex-M3 firmware entirely in software, eliminating the dependency on physical hardware and enabling learning from anywhere.

Rather than interpreting source code or providing a simplified model, the simulator executes **real compiled firmware binaries** (ELF/AXF) on a cycle-accurate ARM Cortex-M3 emulator. Every memory-mapped I/O access is intercepted and routed through high-fidelity peripheral models implemented in native C, ensuring that firmware behaves identically to how it would on the real microcontroller. The result is a pixel-perfect interactive replica of the physical board — complete with a live TFT display, responsive LEDs, clickable buttons, a 5-way joystick, resistive touch screen, 8-bit digital I/O ports, and an analog potentiometer.

### Why This Simulator?

- **No hardware required** — Students can complete coursework, lab exercises, and exam preparation at home without owning the physical board
- **Identical toolchain** — Uses the same Keil MDK-ARM / ARMCC 5 compiler as the real lab environment, ensuring binary compatibility
- **Instant feedback** — The interactive GUI shows peripheral state in real time: LED patterns, display output, port values, and touch coordinates
- **Automated testing** — A built-in TCP Agent API allows scripted verification of firmware behavior for grading or CI/CD pipelines
- **Full transparency** — Debug console with filterable log output exposes every MMIO access, interrupt delivery, and peripheral state change

### Key Capabilities

| Capability | Description |
|:---|:---|
| **ARM Cortex-M3 CPU Emulation** | Full Thumb-2 ISA via Unicorn Engine, 72 MHz clock model with accurate SysTick timing |
| **Native C Peripheral Engine** | `stm32_periph.dll` — GPIO, SPI, ADC, Timers, USART, SysTick/NVIC modeled in C for maximum performance |
| **ILI9341 TFT Display** | 320×240 pixel framebuffer with real-time rendering at 25–30 FPS, supporting the full ILI9341 command set |
| **ADS7846 Touch Controller** | Bit-bang SPI protocol on GPIOE with calibration matrix injection for pixel-accurate touch mapping |
| **Keil µVision 5 Integration** | Parses `.uvprojx` projects, compiles with the original ARMCC 5 toolchain, and links precompiled `.lib` libraries |
| **Interactive Board Visualization** | PyQt5 PCB rendering with clickable buttons, joystick, potentiometer slider, and touch-enabled display |
| **Agent API** | TCP JSON interface on `localhost:19341` for automated testing, scripted interaction, and CI/CD integration |
| **Dual Architecture** | Single-process (QThread) or dedicated worker process mode with shared-memory framebuffer for heavy workloads |

---

## Getting Started

### Prerequisites

- **Python 3.7+** with pip
- **Keil MDK-ARM v5** with ARMCC 5 compiler (for building firmware from source)
- **GCC / MinGW** (only if rebuilding the C peripheral engine DLL)

### Installation

```bash
# 1. Clone or download the repository
git clone https://github.com/nacherman/MCB32-Board-Simulator.git
cd MCB32-Board-Simulator

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Run the simulator
python main.py
```

The simulator ships with a prebuilt `stm32_periph.dll` in the `prebuilt/` directory — no C compilation is needed for normal use. On first launch the GUI will open with an interactive board view. Load a Keil project (`.uvprojx`) or a pre-compiled ELF firmware to begin simulation.

### Quick Workflow

1. **Open a project** — Use *File → Open Project* to load a Keil `.uvprojx` file
2. **Build** — Click the build button to compile with ARMCC 5
3. **Run** — Press Start to begin simulation; the TFT display, LEDs, and ports update in real time
4. **Interact** — Click buttons, move the joystick, drag the potentiometer, or touch the display
5. **Debug** — Open the debug console to inspect MMIO traffic and interrupt delivery

---

## System Architecture

The simulator is organized into five distinct layers, each with a clear responsibility boundary. Control flows downward from the GUI through the orchestration layer into the emulator and peripherals; data flows upward as firmware updates register state, framebuffer contents, and LED outputs.

<p align="center">
  <img src="docs/images/architecture_layers.png" alt="System Architecture — 5-Layer Stack" width="800"/>
</p>

### Layer Responsibilities

| Layer | Technology | Purpose |
|:---|:---|:---|
| **PyQt5 GUI Layer** | PyQt5, QPainter | Board visualization, user input, display rendering, color schemes |
| **Python Orchestration** | Python + Unicorn | CPU emulation loop, interrupt delivery, ELF loading, frame updates |
| **Unicorn ARM Emulator** | Unicorn Engine | Thumb-2 instruction execution, register file, RAM/Flash image, MMIO hooks |
| **C Peripheral Engine** | C (DLL via ctypes) | High-performance MMIO register models, framebuffer, SPI protocol |
| **Firmware Layer** | Keil ARMCC 5 | Compiled `.axf` / `.elf` binaries, CMSIS, `TouchP0P1.lib` |

---

## Simulation Loop — The Nine-Stage Cycle

The heart of the simulator is the **SimulationEngine** (`sim_engine.py`), a `QThread` that runs a continuous emulation loop. Each iteration emulates **72,000 CPU cycles** (= 1 ms of simulated real-time at 72 MHz), then performs peripheral synchronization and frame rendering.

<p align="center">
  <img src="docs/images/simulation_cycle.png" alt="Simulation Cycle — 9-Stage Loop" width="800"/>
</p>

### Stage Details

| # | Stage | What Happens |
|:--:|:---|:---|
| 1 | **Emulation** | Unicorn emulates 72,000 Thumb-2 instructions; every MMIO access fires a Python hook → C engine |
| 2 | **SysTick Check** | Checks C engine's `systick_pending` flag; if set, pushes a Cortex-M3 exception frame and jumps to handler |
| 3 | **Input Sync** | Reads GUI hardware state (buttons, joystick, P0 switches, touch, potentiometer) → writes to C engine GPIO/ADC |
| 4 | **ADC / Touch Sync** | Injects potentiometer ADC value and touch screen raw coordinates into the C engine |
| 5 | **P0 Readback** | Reads `TouchP0[]` from firmware RAM (symbol extracted from ELF) to detect P0 display values |
| 6 | **LED Check** | Reads GPIOE ODR bits 8–15 (LEDs); emits Qt signals on changes |
| 7 | **GPIOC IDR Sync** | Writes back RCC CR/CFGR and GPIOC IDR to Unicorn memory for firmware polling loops |
| 8 | **Frame Render** | Copies RGB888 framebuffer from C engine, rotates 90° (portrait→landscape), emits `tft_updated` signal |
| 9 | **Signal Emit** | Calculates FPS, emits `led_changed` / `p0_changed` / `tft_updated` Qt signals to GUI |

---

## MMIO Data Flow — How Peripheral Access Works

When firmware executes a memory-mapped I/O instruction (e.g., writing to `GPIOE_ODR` at `0x4001180C`), Unicorn triggers a **hook callback** that routes the access through the C peripheral engine. This architecture avoids the performance penalty of Python-based peripheral models while maintaining full register-level fidelity.

<p align="center">
  <img src="docs/images/mmio_dataflow.png" alt="MMIO Write/Read Data Flow" width="800"/>
</p>

### Hook Architecture

The system installs **selective read hooks** to minimize Python overhead — only registers that need computed values get read hooks:

| Register Type | Hook Type | Reason |
|:---|:---|:---|
| GPIO IDR/ODR | Read | Depends on external input + bit-band writes |
| SPI SR/DR | Read | TXE/BSY flags depend on timing |
| ADC SR/DR | Read | EOC flag depends on conversion state |
| Timer SR/CNT | Read | UIF and counter depend on elapsed ticks |
| USART SR | Read | TXE must always read as 1 |
| All peripheral registers | Write | Every write updates C engine state |
| Bit-band aliases | Read + Write | Atomic bit manipulation through C engine |
| System (SysTick, NVIC, SCB) | Read + Write | Interrupt and timer control |

---

## Build Pipeline

The build system integrates tightly with **Keil MDK-ARM v5** to compile firmware using the same toolchain as the real hardware. The pipeline parses Keil project files, invokes the ARMCC 5 toolchain, and loads the resulting ELF binary directly into the emulator's memory.

<p align="center">
  <img src="docs/images/build_pipeline.png" alt="Build Pipeline — Parse → Compile → Link → Load" width="800"/>
</p>

### ELF Loading Process

1. **Segment mapping** — `PT_LOAD` segments are written to Unicorn memory at their physical addresses
2. **Fallback** — If no PT_LOAD segments exist, `SHF_ALLOC` sections are loaded instead
3. **Vector table** — First 256 bytes at `0x08000000` are parsed as 64 exception vectors
4. **CPU init** — SP ← `vector_table[0]`, PC ← `vector_table[1]`, XPSR ← Thumb state
5. **Symbol extraction** — Scans the ELF symbol table for `TouchAllP0`, `TouchP0`, `TSC_TouchHandle`, calibration matrix addresses, and `ShowP0P1Pits`

---

## Memory Architecture

The simulator replicates the STM32F107VC physical memory layout exactly. The Unicorn engine maps each region at its real ARM Cortex-M3 address, ensuring firmware runs with identical addressing as on the physical MCU.

<p align="center">
  <img src="docs/images/memory_map.png" alt="STM32F107VC Address Space" width="480"/>
</p>

### Peripheral Register Map

| Peripheral | Base Address | Size | Description |
|:---|:---|:---|:---|
| TIM2 | `0x40000000` | 0x400 | General-purpose timer 2 |
| TIM3 | `0x40000400` | 0x400 | General-purpose timer 3 |
| TIM4 | `0x40000800` | 0x400 | General-purpose timer 4 |
| USART2 | `0x40004400` | 0x400 | Serial port 2 (RS-232) |
| USART3 | `0x40004800` | 0x400 | Serial port 3 |
| I2C1 | `0x40005400` | 0x400 | I²C bus 1 |
| I2C2 | `0x40005800` | 0x400 | I²C bus 2 |
| SPI3 | `0x40003C00` | 0x400 | **LCD display data (ILI9341)** |
| GPIOA | `0x40010800` | 0x400 | Port A — BTN0 (PA0) |
| GPIOB | `0x40010C00` | 0x400 | Port B — I²C, UART |
| GPIOC | `0x40011000` | 0x400 | Port C — **P0 inputs (PC0–PC7)**, BTN1 (PC13) |
| GPIOD | `0x40011400` | 0x400 | Port D — **Joystick (PD11–PD15)** |
| GPIOE | `0x40011800` | 0x400 | Port E — **P1 LEDs (PE8–PE15)**, Touch SPI (PE3–PE7) |
| ADC1 | `0x40012400` | 0x400 | ADC — **Potentiometer (Ch14, PC4)** |
| USART1 | `0x40013800` | 0x400 | Serial port 1 |
| RCC | `0x40021000` | 0x400 | Reset & Clock Control (PLL, HSE, peripheral clocks) |
| SysTick | `0xE000E010` | 0x10 | System timer (1 ms interrupt) |
| NVIC | `0xE000E100` | 0x400 | Nested Vectored Interrupt Controller |
| SCB | `0xE000ED00` | 0x40 | System Control Block |

---

## Peripheral Models — The C Engine

All peripheral registers are modeled in a **native C library** (`stm32_periph.dll`) for maximum performance. The C engine maintains a complete `STM32_State` struct containing all GPIO ports, SPI state machines, the ILI9341 framebuffer, ADC channels, timers, and the interrupt controller.

### ILI9341 LCD State Machine

The display controller implements the actual ILI9341 command protocol. SPI bytes arriving at `SPI3_DR` are classified by a 9th-bit D/C indicator: commands (`0x2A` CASET, `0x2B` RASET, `0x2C` RAMWR) configure a pixel window, then data bytes stream in as RGB565 pixel pairs that are decoded to RGB888 and written to the 320×240 framebuffer.

### SPI 9-Bit DC Detection

The ET-STM32F ARM KIT uses a **3-wire 9-bit SPI** protocol for the LCD, where the 9th bit (D/C̅) distinguishes commands from data:

1. Firmware sets MOSI (PC12) to the DC value
2. Manually clocks **one SCK pulse** on PC10 — this is the 9th bit
3. Reconnects SPI3 hardware peripheral
4. Sends the 8-bit payload via `SPI3_DR`

The C engine intercepts the manual GPIOC SCK pulse, captures the MOSI value as the DC indicator, and applies it to the next `SPI3_DR` write.

---

## Touch System — ADS7846 Bit-Bang Protocol

The touch controller uses a **software-driven SPI** on GPIOE (not the hardware SPI peripheral):

```
PE3 = PEN#   (input — LOW when screen is touched)
PE4 = MISO   (data from ADS7846 → CPU)
PE5 = MOSI   (commands from CPU → ADS7846)
PE6 = CS#    (chip select — active LOW)
PE7 = SCK    (clock — data latched on edges)
```

The firmware sends an 8-bit command (e.g., `0xD0` = read X, `0x90` = read Y) by bit-banging MOSI/SCK, then clocks out a 12-bit response from the touch model. The simulator injects raw coordinates calculated from GUI click positions, and overwrites the firmware's calibration matrix with an identity transform to ensure pixel-accurate touch mapping.

---

## Interrupt Handling — SysTick Delivery

The Cortex-M3 SysTick interrupt is the primary timing mechanism. Since Unicorn Engine has no native ARM interrupt API, the simulator delivers interrupts **inline** by manually constructing exception frames on the emulated stack:

1. C engine ticks down SysTick counter by 72,000 each iteration
2. When counter reaches zero and SysTick is enabled: `systick_pending = 1`
3. Python checks for pending interrupt after each emulation batch
4. **Guard checks**: skip if PC is in EXC_RETURN range (`≥ 0xFFFFFFF0`), already in ISR, or handler is Keil's default `B .` (`0xE7FE`)
5. Save LCD SPI DC state (prevents ISR from corrupting display commands)
6. Push 8-register Cortex-M3 exception frame: `R0–R3, R12, LR, PC, xPSR`
7. Set `LR ← 0xFFFFFFF9` (EXC_RETURN: Thread mode, MSP)
8. Set `PC ← vector_table[15]` (SysTick handler address)
9. On return (`BX LR` with EXC_RETURN), pop frame and restore LCD state

---

## Agent API — Automated Testing Interface

The TCP JSON API on `localhost:19341` enables headless control of the simulator for automated testing, CI/CD pipelines, and remote operation.

### Command Reference

| Command | Parameters | Description |
|:---|:---|:---|
| `status` | — | Simulation state, cycle count, FPS, LED bitmask |
| `screenshot` | — | Base64-encoded PNG of the current display |
| `screenshot_raw` | — | Raw framebuffer data |
| `get_leds` | — | Array of 8 LED states `[0,1,1,0,...]` |
| `set_p0` | `value: 0–255` | Set all 8 P0 input bits at once |
| `touch` | `x, y` | Inject touch at pixel coordinates |
| `release` | — | Release touch |
| `press_button` | `id: 0\|1` | Press BTN0 or BTN1 |
| `release_button` | `id: 0\|1` | Release BTN0 or BTN1 |
| `joy` | `dir, pressed` | Joystick event (up/down/left/right/select) |
| `set_pot` | `value: 0–255` | Set potentiometer ADC value |
| `read_mem` | `addr, size` | Read 1/2/4 bytes from any memory address |
| `write_mem` | `addr, value, size` | Write 1/2/4 bytes to any memory address |
| `build` | `project` | Load, compile, and start a Keil project |
| `load_elf` | `path` | Load a pre-compiled ELF firmware |
| `start` / `stop` / `reset` | — | Simulation control |
| `debug_engine` | — | Internal engine diagnostics |
| `fb_analyze` | `x0,y0,x1,y1` | Count pixels by color in a region |

---

## Multiprocess Architecture

For heavy workloads, the simulator supports a **dedicated worker process** mode that runs the CPU emulation on a separate OS process, communicating with the GUI through shared memory and queues.

### Shared Memory Layout

| Offset | Size | Field | Description |
|:---|:---|:---|:---|
| `0x00` | 4 | `frame_counter` | Increments each rendered frame |
| `0x04` | 4 | `width` | Framebuffer width (240) |
| `0x08` | 4 | `height` | Framebuffer height (320) |
| `0x0C` | 4 | `cycles_low` | Total emulated cycles (low 32 bits) |
| `0x10` | 4 | `cycles_high` | Total emulated cycles (high 32 bits) |
| `0x14` | 4 | `fps × 100` | Current FPS × 100 (integer) |
| `0x18` | 4 | `led_state` | P1 LED bitmask (bits 0–7) |
| `0x1C` | 4 | reserved | — |
| `0x20` | 230,400 | RGB888 data | 240 × 320 × 3 bytes framebuffer |

---

## Performance Characteristics

| Metric | Typical Value |
|:---|:---|
| Simulation speed | 1:2 to 1:4 of real-time (code-dependent) |
| Frame rate | 25–30 FPS (normal operation) |
| LCD init phase | 5–6 FPS (heavy SPI traffic) |
| Batch size | 72,000 cycles / iteration (= 1 ms simulated) |
| Frame interval | 33 ms (≈ 30 Hz GUI refresh) |
| Loop frequency | ~1,000 iterations/second (at 1:1 real-time) |

### Known Limitations

| Feature | Status |
|:---|:---|
| DMA |  Not implemented |
| CAN-Bus |  Not implemented |
| Ethernet |  Not implemented |
| USB OTG |  Not implemented |
| Flash erase/program |  Flash is read-only |
| Debug breakpoints | Only via Agent API `read_mem`/`write_mem` |
| Full 72 MHz real-time | Achieves ~18–36 MHz equivalent |

---

## Technology Stack

| Component | Technology | Version |
|:---|:---|:---|
| CPU Emulation | [Unicorn Engine](https://www.unicorn-engine.org/) | 2.x |
| ELF Parsing | [pyelftools](https://github.com/eliben/pyelftools) | Latest |
| GUI Framework | [PyQt5](https://www.riverbankcomputing.com/software/pyqt/) | 5.x |
| C Engine | GCC (MinGW) → `.dll` / `.so` | — |
| Firmware Compiler | Keil ARMCC 5 (via MDK-ARM) | 5.06+ |
| Language | Python 3.7+ / C99 | — |

---

## License

This project is licensed under the **Apache License 2.0**. See [LICENSE](LICENSE) for details.

## Author

**Nils Achermann**

---

<p align="center">
  <sub>Built with ❤️ for embedded systems education</sub>
</p>


