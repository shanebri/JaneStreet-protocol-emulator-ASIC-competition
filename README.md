# Programmable Protocol Emulator — dual PIO revision 0x22

A PIO-inspired protocol engine for the Jane Street ASIC competition, targeting
**8×4 Tiny Tapeout tiles on IHP CMOS5L**. Protocol timing and framing are firmware.
The old accumulator and dedicated UART transmitter have been replaced.

- Two independent state machines, each with 64 words of 16-bit writable
  instruction memory, programmable entry point and zero-overhead wrap.
- 32-bit OSR, ISR, X and Y; shifts of 1–32 bits in either direction.
- Per-engine independent four-word, 32-bit TX/RX FIFOs with blocking/nonblocking operations,
  automatic pull/push, atomic host access and visible error flags.
- JMP, WAIT, IN, OUT, PUSH/PULL, MOV, SET, IRQ, EXEC, delay and optional side-set.
- Eight dedicated outputs, four general bidirectional pads, six synchronized inputs,
  per-pad open drain and optional input qualification.
- One instruction per clock at divider 1, including taken branches and shifts.
  Delays, input/IRQ waits and FIFO backpressure are explicit exceptions.
- Synchronous four-bit host transport with byte registers, plus a small label-aware Python assembler.

Revision register `0xF` reads `0x22`: revision 0x21 with each engine's
instruction memory doubled to 64 words (paged JMP, six-bit PC, three new
EXECCTRL bits). Revision 0x21 programs run unchanged in words 0–31. Relative
to the earlier accumulator V0 this is a **breaking ISA/host-map update**.
Old accumulator firmware must be replaced. It is PIO-inspired, not a binary
compatible RP2040 implementation. The host transport is low-nibble-first; existing PIO UART/SPI binaries retain
their meaning. The [dual-PIO extension](docs/dual_pio.md) adds engine selection, exclusive GPIO
ownership and group control. FIFO joining, fractional
clock division and external DMA are not implemented.

[Qualified ASIC release](releases/imem64-20261209/README.md) ·
[Arty engine-link results](tools/bringup/ENGINE_LINK_DEMO.md#december-5-2026-board-result) ·
[PS/2 board results](docs/ps2.md#december-1-2026-board-results)

## Run the firmware UART demo

Load [uart_v0.hex](examples/uart_v0.hex), configure `DIVIDER=31`,
`PINCTRL=0x1008` and `SHIFTCTRL=3`, enqueue `0x55` in the TX FIFO, and issue START. The
[eight-instruction program](examples/uart_v0.asm) drives an 8N1 `U` frame on
`uo[0]`, raises `uo[1]` after the stop bit, and halts. Each bit lasts exactly
434 clocks: approximately 115200 baud at 50 MHz. Replay requires enqueuing another
byte. There is no UART peripheral or UART divider register in the RTL.

[uart_rx.asm](examples/uart_rx.asm) demonstrates firmware receive on `ui[6]`
at 16 clocks/bit, delivering the byte in bits [31:24] of an RX FIFO word.
It is a minimal receive example without framing-error/break handling.

The [datasheet](docs/info.md) defines timing, logical pin assignments and every
host transaction. The [ISA reference](docs/isa.md) defines the current instructions
and assembler syntax. The [historical optimization report](docs/pio_v0_optimization_report.md)
records the original revision-0x20 work; use [project status](docs/project_status.md)
for current results and next qualification steps.

## SPI mode-0 firmware

[spi_mode0.asm](examples/spi_mode0.asm) performs one eight-bit, MSB-first,
full-duplex SPI transfer using the existing ISA. OUT drives MOSI, side-set drives
SCLK, and IN samples synchronized MISO; SET controls active-low chip select.
The [SPI guide](docs/spi_mode0.md) defines configuration, byte packing, pin
mapping, clock timing and the cocotb slave model. The FPGA SPI host is also migrated to the reusable nibble adapter; see its
[hardware test guide](tools/spi_hardware/README.md).

## I2C firmware

The [I2C guide](docs/i2c.md) covers a 24-word controller program, Python transaction
driver, repeated START, ACK/NACK status, stretching and bounded bus recovery.
Nominal 100/400 kHz configurations target 50 MHz. Host and protocol pads operate
concurrently. See the [architecture contract](docs/pio21_contract.md),
[decision record](docs/adr_four_bit_host.md), and [verification matrix](docs/pio21_verification.md).

## Build and test

The [repeatable bring-up suite](tools/bringup/README.md) provides Python-driven
host-interface smoke tests, an FPGA serial bridge, saved run bundles and optional
UART/SPI/I2C peer profiles. The bridge has a
[revision 0x21 Arty functional baseline](docs/fpga_baseline_0x21_20261108.md)
covering UART, SPI, 100 kHz I2C and dual-engine operation.

The opt-in [autonomous FPGA packet feeder](docs/fpga_packet_feeder.md) uploads
complete USB logical-line scripts and feeds both PIO engines without PC service
after launch. The validated Arty image sent two overlapping streams while the
PC stayed idle. The [USB SETUP/ACK bench](docs/usb_ls_setup_ack.md) has a separate
opt-in build.

```sh
python tools/pioasm.py examples/uart_v0.asm
python -m pip install -r test/requirements.txt
python test/run.py
```

Icarus Verilog must be on PATH. On Windows, `./test/run.ps1` also finds the optional
project-local tools. The runner checks FIFO boundaries, exhaustive adapter/pad unit cases and pin-level
core/ISA/I2C regressions. See [test/README.md](test/README.md) for synthesis and gate-level
checks. The [Arty A7 guide](fpga/README.md) covers the updated FPGA loader and
button-triggered firmware UART demo; `./fpga/test.ps1` verifies its behavior.

## Qualified implementation and current work

The 50 MHz dual-engine ASIC baseline at `bb7c5ef` passes extracted three-corner
timing/electrical checks, routing/Magic DRC, antenna, LVS, Tiny Tapeout precheck
and all **39 functional gate-level tests** in
[Actions run 40938542430](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/40938542430).
At that CI baseline, core utilization excluding filler is **31.52%**, worst
overall setup margin is **0.303 ns**, and worst hold margin is **0.0128 ns**.

The November 4 predecessor incorporated the
[November 4 timing-headroom repair](docs/timing_headroom_20261104.md), following
the [qualified control/hold increments](docs/control_refactor_20261030.md).
The fresh production build passes all required checks, all nine prechecks and
all 39 gate tests. Worst setup/hold margins improve from **0.393477 / 0.048140 ns**
to **0.532950 / 0.089366 ns**; all six corner minima improve. Local endpoint
costs are itemized in the report. ASIC RTL and architectural cycles are unchanged.
No new GitHub CI result is claimed. Native KLayout DRC remains disabled; the
full SG13 KLayout deck passes through precheck. Implementation changes require
comparison against the current passing parent, explicit margin budgets and
complete requalification.

See [project status](docs/project_status.md) for exact evidence, physical-check
scope and timing margins; the [coverage audit](docs/timing_coverage_audit_20261029.md)
explains the misleading native register-setup `Infinity` metric. The
[documentation guide](docs/README.md) separates current contracts and commands
from historical experiments and architecture proposals.

The [extended FPGA campaign](tools/bringup/EXTENDED.md) provides the test and
capture procedures for dual-engine stress, FIFO boundaries, recovery, pad
ownership and concurrent SPI/UART. See the [v2 implementation report](docs/fpga_bringup_v2_20261101.md)
for the FPGA build and timing results.

## Competition submission

Entries are due January 18, 2027. See the [competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/#faq).

- [Architecture and host interface](docs/dual_pio.md), [pinout and board setup](docs/info.md),
  and [instruction set](docs/isa.md).
- [Python assembler](tools/pioasm.py) and [UART](examples/uart_v0.asm),
  [SPI](examples/spi_mode0.asm), and [I2C](examples/i2c.asm) firmware.

Unit tests exercise FIFO and pad behavior. Pin-level tests drive the host bus
and protocol pins against both RTL and the generated gate netlist. FPGA bring-up
exercises the host and firmware with physical protocol peers.
[Verification instructions](test/README.md) · [Qualification results](docs/project_status.md)

The active December 2, 2026 engine-link layout passed its six approved timing
floors, 42 exact-netlist gate tests, and Tiny Tapeout precheck for the March
shuttle. [Exact release archive and verification](releases/engine-link-20261202/README.md).

The prior submission candidate `7dd05b6f512b63e2fd21dde00664d5fe303819ca` passed the
CMOS5L GDS build, all-corner timing and electrical checks, the pinned Tiny
Tapeout precheck, and all 39 functional gate-level tests.
[GDS build](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/42890453050/job/130089886221) ·
[GDS artifact](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/42890453050/artifacts/13812074130) ·
[Precheck](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/42890453050/job/130207200977) ·
[Gate tests](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/42890453050/job/130207200862)

The [release workflow](.github/workflows/gds.yaml) packages the archived views
with the March shuttle action and checks their hashes after precheck. See the
[release runs](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/workflows/gds.yaml) for the submission artifact.

Codex assisted with comparing the shuttle configuration and drafting the
submission documentation. The timing-closure work plan records how AI was
asked to diagnose and repair timing failures, and which measured checks were
required to accept a repair. [Archived Astra brief](docs/astra_timing_closure_prompt_20261027.md)

## Origin and licensing

The project started from
[TinyTapeout/ttihp-verilog-template, branch cmos5l](https://github.com/TinyTapeout/ttihp-verilog-template/tree/b86a2a781484bcab7ba522dc5de540086695a430).
The original MIT license remains in [LICENSE](LICENSE); imported Tiny Tapeout files
retain their Apache-2.0 license in [LICENSE-TinyTapeout](LICENSE-TinyTapeout).
