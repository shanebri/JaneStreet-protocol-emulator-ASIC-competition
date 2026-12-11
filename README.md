# Dioscuri — twin-engine programmable protocol emulator (revision 0x22)

Dioscuri is named for the mythical twins Castor and Pollux: two independent
firmware-programmable I/O engines that can also be chained through a hardware
engine link. It is a PIO-inspired protocol engine for the Jane Street ASIC competition, targeting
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

The submission layout is [release `imem64-20261209`](releases/imem64-20261209/README.md)
(revision `0x22`, engine link enabled, 50 MHz, GDS SHA-256 `11f440b1…`). It passes
three-corner extracted timing and electrical checks, routing and Magic DRC, antenna,
actual-GDS LVS, all nine Tiny Tapeout prechecks and **49 functional gate-level tests**
on the exact netlist. It is held to the six setup/hold floors of the original CI
release ([run 40938542430](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/40938542430)):
worst slow-corner setup margin is **0.864 ns** against a **0.303 ns** floor.

See [project status](docs/project_status.md) for the full per-corner table, the
[64-word IMEM decision record](docs/imem64_feasibility.md) for the budget and repair
history, and the [documentation guide](docs/README.md), which separates current
contracts from historical experiments. No 0x22 FPGA board run has been recorded yet;
the Arty results above were taken on revision 0x21, whose programs run unchanged on 0x22.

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

The submitted layout is the December 9, 2026 64-word IMEM release:
[exact archive and verification](releases/imem64-20261209/README.md). The
December 2 engine-link release (revision 0x21) remains archived for rollback in
[releases/engine-link-20261202](releases/engine-link-20261202/README.md).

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
