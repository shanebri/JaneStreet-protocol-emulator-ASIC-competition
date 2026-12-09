# Dual-PIO verification

The qualified ASIC baseline passes all 39 functional gate tests and strict
three-corner extracted timing/electrical checks. See [project status](../docs/project_status.md)
for the exact run and physical scope. Functional simulation alone is not timing
signoff. The added bring-up bridge is separately simulation-tested; board use
still requires FPGA implementation and physical peer tests.

Timing investigation guardrails now include `frontend_timing_tb.sv`, run by the
normal runner: all-address branch/fetch and host reads, restart priority, freeze,
wrap, write collisions and program retention. `test_timing_tools.py` also checks
replay orchestration with a fake STA process; those tests do not measure timing.
See [the test-only diagnosis and hypotheses](../docs/timing_hypotheses_85506c6.md).

The [bounded headroom campaign](../docs/timing_headroom_20261104.md) adds
`test_headroom_campaign.py` to the normal runner. Its eleven checks reject
undeclared delay-cell functions, rewiring and clock changes, and ensure that
numerical comparison tolerance cannot waive negative slack or electrical errors.
Release evidence additionally requires nine distinct precheck cases with no
failures, errors or skips.

Install Python 3.11+, Icarus Verilog and `test/requirements.txt`, then run:

```sh
python test/run.py
```

On Windows, `./test/run.ps1` locates optional `.tools` binaries. The portable runner
uses the submission source list in `info.yaml`. It first runs `pio_fifo_tb.sv`,
then exhaustive host/pad units, exact-edge dual-subsystem FIFO tests and the
pin-only core, PIO21, I2C and dual-PIO suite. The runner also runs host-wrapper
contention/cancellation tests. `make -C test` runs the same cocotb suite; the
standalone FIFO/host/pad/subsystem units and host-wrapper tests are included by
the Python runner only.

Coverage includes all shift widths 1–32 in both directions, count saturation,
scratch comparisons/decrement loops, MOV/OUT EXEC and PC writes, atomic 32-bit
host access, input synchronization/WAIT, IRQ handshakes, FIFO order/overflow/
underflow, simultaneous full/empty traffic, wraparound, conditional and nonblocking
transfers, automatic transfers at thresholds 8 and 32, exact delay/divider timing,
side-set during stalls, zero-cost program wrap, enable/stop/resume, reset, write
protection, and invalid instructions. FIFO scoreboard tests exercise 1,000 further
deterministic traffic combinations after exhaustively checking boundary states.

TX tests compare every clock of start/data/stop for bytes 55/00/FF/A6 at dividers
1,2,31. The checked-in example is assembled and compared with its hex file, loaded
and read back through host pins, then checked at exactly 434 clocks per bit with
the completion marker after the full stop bit. RX firmware is driven with the
same four byte patterns at 16 clocks per bit and checked through the RX FIFO.

The [SPI mode-0 test](../docs/spi_mode0.md#verification) checks 42 full-duplex
eight-bit transfers across three dividers and two logical pin layouts. It models
a slave with delayed MISO updates after falling edges and checks exactly eight
clock pulses, MSB-first MOSI, synchronized MISO results, clock/CS timing, safe
waiting on empty TX, and preservation of unrelated output pins.

```powershell
$env:COCOTB_TEST_FILTER = 'firmware_uart_full_waveforms_and_example$'
./test/run.ps1
Remove-Item Env:COCOTB_TEST_FILTER
```

To run only SPI, use `firmware_spi_mode0_byte_transfer$` as the test filter.

Results are `test/results.xml` and `test/tb.fst`. Open the latter with GTKWave or
Surfer; `test/tb.gtkw` includes PC, shifters, scratch state and queue levels. Tests
do not depend on internal RTL names, so the cocotb suite can also run against a
hardened `tt_um_shanebri_top` netlist:

```sh
make -C test -B GATES=yes
```

That requires `test/gate_level_netlist.v` and the CMOS5L PDK at `PDK_ROOT`.
Use Icarus **13.0** for this PDK revision's gate models, matching the pinned
[Tiny Tapeout gate-test action](https://github.com/TinyTapeout/tt-gds-action/blob/3412659307918422f3f0727917cf9b499aaca588/gl_test/action.yml).
Ubuntu's Icarus 11 left the models' delayed flip-flop signals unknown during
local verification; the same routed netlist passed all 39 tests with version 13.
The qualified dual-engine physical and functional gate results for `bb7c5ef` are
recorded in [project status](../docs/project_status.md). The area assessment
retains older single-engine planning measurements. These
functional simulations do not prove setup/hold closure or CDC reliability.

### Gate-level CI result naming

The upstream `TinyTapeout/tt-gds-action/gl_test@ihp-cmos5l` action checks results
with `! grep failure results.xml`, including testcase metadata. In
[run 39379346181](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/39379346181/job/118519148257),
all 27 tests passed, but the name
`i2c_reset_mid_byte_and_permanent_scl_clear_failure` triggered that check. It is
now named `i2c_reset_mid_byte_and_permanent_scl_clear_rejected`; its assertions,
including the expected `bus_clear_failed` status, are unchanged. Avoid the literal
word `failure` in passing testcase names while using this upstream action.
Actual JUnit `<failure>` elements still cause the gate job to fail.

Generic synthesis/structural check:

```sh
python test/synth.py --yosys yosys
```

Use `./fpga/test.ps1` for the Arty loader/debounce/replay/reset simulation. Run the
Vivado implementation and ASIC physical flows separately to establish timing and
area. The optimization report records the generic synthesis comparison.

Host revision 0x21 transfers each byte low nibble then high nibble on uio[3:0].
See [the transport contract](../docs/pio21_contract.md) for framing, reset and resynchronization.

For baseline/final comparable generic synthesis from the actual manifest:

```sh
python test/synth.py --revision HEAD --name baseline
python test/synth.py
```

Use `--yosys path/to/yowasp-yosys.exe` on Windows where appropriate. Both runs use
`synth -noabc`, `check -assert`, and a no-latches assertion. Reports are below
`test/sim_build/synth_*`. This is not a CMOS5L area/timing estimate.

Run `./fpga/test_spi.ps1` and `./fpga/test_i2c.ps1` for the migrated SPI and I2C
wrappers. [The matrix](../docs/pio21_verification.md) records requirement coverage
for the historical per-engine coverage map; [project status](../docs/project_status.md)
records completed physical qualification.

## Repeatable bring-up versus design verification

The [bring-up suite](../tools/bringup/README.md) primarily makes a small subset
of existing core checks repeatable on a programmable host path. It is not a
replacement for the 39-test ISA/protocol/recovery regression. Its six cases
cover discovery, banked/partial word access, both instruction memories, FIFO
execution/isolation, reset/disable recovery and dedicated GPIO ownership.

```sh
python -m unittest discover -s tools/bringup -p test_transport.py -v
python tools/bringup/simulate.py
python tools/bringup/simulate.py --default-baud-link
make -C test COCOTB_TEST_MODULES=test_bringup
```

The serial simulation exercises actual UART RTL, the byte-to-nibble adapter and
the submission core. It also checks corrupt/unsupported commands, truncated
frames and disabled-host rejection. The accelerated full run and actual-baud
link-only run are separate checks. Python transport tests check split replies,
sequence wrap, stale/checksum/status rejection and deadlines. The test workflow
runs these in separate steps after `python test/run.py`; the latter alone does
not run the new bridge checks. Results are `test/bringup-serial.xml` and
`test/bringup-default-baud.xml`.

Hardware `smoke`, `uart`, `spi` and `i2c` profiles save their own result bundles.
They need the new FPGA image and the named fixtures; they have not been executed
on connected equipment here. GPIO sampling reads core output nets, not an
independent electrical measurement. Waveform capture, electrical compliance and
hardware equivalents of all simulation fault/concurrency cases remain separate.

## Dual-engine validation

See [the implemented contract](../docs/dual_pio.md) and
[validation record](../docs/dual_pio_verification.md). `test_dual_pio.py` adds twelve
pin-only tests, also included in the gate-level Makefile module list. Filter
with `COCOTB_TEST_FILTER=^test_dual_pio\.` for focused development. The subsystem
SV unit checks simultaneous operations at the byte interface; it intentionally
uses RTL hierarchy and is not part of the gate-netlist suite. Host-wrapper tests
can also run with `python -m unittest discover -s test -p test_pio_host.py -v`.

## Python ISA reference and RTL differential suite

The opt-in [64-word IMEM candidate](../docs/imem64_feasibility.md) adds
pin tests for both program banks, PC and address rollover, wrap, and JMP
paging. The combined suite also tests traffic between two upper-half
programs with the engine link active.

```sh
python test/run.py --imem64 --engine-link --build-dir test/sim_build/imem64_trial
make -C test IMEM64=yes ENGINE_LINK=yes
python -m unittest discover -s test -p test_imem_tools.py -v
```

`python tools/pioasm.py --imem64 --origin 0x20 program.asm` assembles a
contiguous image to load at address `0x20`. JMP labels must be in the
same half as the instruction. Numeric JMP operands are page offsets
`0` through `31`. The Python reference supports `Engine(imem_addr_w=6)`
and `Chip(imem_addr_w=6)`.

The reference model implements the documented 0x21 binary ISA using only the
Python standard library. `Engine` runs one machine
with optional accepted host operations. `Chip` adds the nibble bus, two banked
engines, input synchronization and qualification, GPIO ownership and digital
pad data/OE. Pass externally resolved input levels to `Chip.step` on each rising
edge. The program store survives reset. Load every reachable word before
execution, as required by the chip's power-up contract. [Python reference model](../tools/pio_reference.py)

This example runs `SET X,7` followed by `HALT` at divider one.

```python
from tools.pio_reference import Engine, START

engine = Engine()
engine.imem[:2] = [0xE027, 0xC080]
engine.step(control=START)
engine.step()
assert (engine.pc, engine.x) == (1, 7)
engine.step()
assert not engine.running
```

Run the separate RTL suite with `python test/run.py --isa-reference`, or
`./test/run.ps1 --isa-reference` with the local Windows tools. The runner uses
the submission manifest. The suite drives the top-level pins and compares pin
data and OEs, both engines' architectural state and timers, ordered FIFO words,
host staging/snapshots and input qualification on each edge. The RTL probe is
read-only. Results and the waveform go to `test/sim_build/isa_reference/`.
The 39 functional tests keep their separate `test/results.xml` report.

The differential workloads complement the functional and dual-engine tests.
[Functional coverage matrix](../docs/pio21_verification.md)

| Workload | Edge cases |
| --- | --- |
| Raw opcode sweep | All 2,048 opcode/argument pairs, including 996 reserved forms with enabled side-set that must be suppressed on a fault |
| EXEC and control flow | Nested OUT/MOV EXEC, injected waits and acknowledgment, taken and untaken injected branches, injected HALT/fault, delay freeze, PC writes overriding wrap |
| Shifts and timing | All 32 FIFO threshold settings, exact and overshooting shifts, independent shift directions, maximum divider rollover and maximum branch delay |
| Same-edge arbitration | Empty TX with no bypass, full TX replacement, full/empty RX snapshot with simultaneous autopush, IRQ set/clear priority, and a sticky error during clear |
| Cross-engine FIFO stalls | Service an empty blocking PULL while the peer remains blocked on a full RX FIFO. Read the oldest RX word on the edge that retires the peer's PUSH, then verify order and held-read behavior. |
| Random programs | Two independently generated 32-word images per seed, randomized mapping/ownership/filters, FIFO and IRQ traffic, lifecycle commands, host phase abandonment and IMEM retention |

The random run defaults to 16 consecutive seeds starting at `0x21c0ffee`.
Mismatches report the seed or directed case, the first divergent core edge,
the differing state and the preceding pin samples. The following PowerShell
commands replay one seed.

```powershell
$env:COCOTB_TEST_FILTER = 'reference_randomized_dual_programs$'
$env:PIO_REF_SEED = '0x21c0ffee'
$env:PIO_REF_SEEDS = '1'
./test/run.ps1 --isa-reference
```

The differential suite is always strict: every mismatch fails the run, with
no tolerated discrepancies or environment flag required. Directed regressions
cover the two previously observed ISA discrepancies:

- `reference_live_resume_atomicity` sends RESUME to an already running engine
  on a blocking PULL's retirement edge. PULL advances PC, consumes the TX word,
  and updates OSR and its count atomically. RESUME on a running engine is
  idempotent.
- `reference_legacy_route_side_set` leaves extended routing disabled but sets
  ROUTE bit 27. Side-set still writes the legacy PINCTRL output value;
  direction side-set applies only when extended routing is enabled.
