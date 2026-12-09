# Project status and qualification

## Active ASIC release

The December 9, 2026 **64-word IMEM** GDS (`releases/imem64-20261209`,
revision `0x22`, engine link enabled) is the qualified layout selected for
submission. Shane approved the ABI 0x22 change on December 9. Each engine's
instruction memory doubles from 32 to 64 words. The original CI release's six
setup and hold margins remain the approved floors, and the layout passes each
one at 50 MHz with complete local physical and functional qualification:
strict three-corner extracted timing and electrical checks, independent STA,
routing and Magic DRC, antenna, actual-GDS LVS, Tiny Tapeout precheck (9/9)
and 49 exact-netlist gate tests. GitHub Actions re-verifies the archive and runs
precheck and the gate-level regression on the packaged submission views.
[Decision record and budget](imem64_feasibility.md),
[release archive](../releases/imem64-20261209/README.md).

| Corner / check | Engine-link release | Active 64-word release | Approved floor |
| --- | ---: | ---: | ---: |
| Slow setup | 1.319946856 | 0.863952490 | 0.303433731 |
| Slow hold | 0.601356426 | 0.645604255 | 0.373120101 |
| Typical setup | 6.749809791 | 6.796804201 | 6.120986558 |
| Typical hold | 0.281103038 | 0.314146495 | 0.145750305 |
| Fast setup | 9.932991599 | 10.001016298 | 9.516461666 |
| Fast hold | 0.099147859 | 0.120610358 | 0.012811419 |

The December 2 engine-link release (revision `0x21`) is the previous qualified
release and remains available for rollback in `releases/engine-link-20261202`
([repair and budget](engine_link_physical_repair.md)). Its verifier checks its
archived sources against the checkout, so run it from a checkout of `main` at
`a000486` or earlier. No 0x22 FPGA image or board test has been run yet.

## Archived project status

The November 4 and October 31 sections below record the predecessor builds
and their original qualification decisions.

## Implemented design

The ASIC is a dual-engine programmable protocol emulator, ISA/host revision
`0x21`, dual capabilities `0x50490102`. Each engine has a 32x16 writable
instruction memory, 32-bit X/Y/OSR/ISR and independent four-word TX/RX FIFOs.
Host access uses the synchronous low-nibble-first four-bit bus; engine selection
is banked. Eight dedicated outputs and four bidirectional protocol pads have
exclusive ownership. Six inputs are synchronized; the pads support open drain
and optional filtering. Protocol framing is firmware.

The allocation is 8x4 Tiny Tapeout tiles in IHP SG13CMOS5L, with a 20 ns
(50 MHz) clock. No SRAM macro, DMA, fractional divider, FIFO joining, USB or
Ethernet implementation is present. See the [datasheet](info.md),
[per-engine contract](pio21_contract.md), [dual-engine contract](dual_pio.md),
[ISA](isa.md) and [storage architecture](memory_architecture.md).

## Qualified ASIC baseline

The completed [GitHub Actions run 40938542430](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/40938542430)
qualifies source commit `bb7c5ef3c54a7ae2733bbfae82aa940016375007`:

| Check | Evidence/result |
| --- | --- |
| GDS build and strict post-route signoff | Passed |
| Extracted setup/hold, slew/capacitance/fanout | Passed all three required corners |
| Parasitic coverage | Zero filtered annotation gaps in all corners |
| Routing DRC / Magic DRC / illegal overlaps | Zero final errors |
| Antenna | Zero violating nets/pins |
| Netgen LVS | Circuits match uniquely; all seven error/difference fields zero |
| Tiny Tapeout precheck | Completed successfully |
| Functional gate-level tests | 39 passed, zero failed/skipped |
| Layout viewer | Completed successfully |

The production workflow uses pinned Tiny Tapeout action/support-tools revisions,
LibreLane `3.1.0.dev3`, and the audited route finalization step. Configuration and
exact pins are defined by the repository manifest and flow, not by historical
experiment instructions.

| Corner | Overall setup slack (ns) | Overall hold slack (ns) | Restricted register setup slack (ns) |
| --- | ---: | ---: | ---: |
| Slow, 1.08 V, 125 C | 0.303434 | 0.373120 | 0.988909 |
| Typical, 1.20 V, 25 C | 6.120987 | 0.145750 | 8.026990 |
| Fast, 1.32 V, -40 C | 9.516462 | 0.012811 | 12.118178 |

At that CI baseline, setup/hold TNS and violation counts are zero. Fast hold
has **12.8 ps** margin; slow overall setup has **303 ps**. Any ASIC implementation change must
be compared against its passing parent and repeat the full required checks.
The optional native register-setup `Infinity` summary is a path-selection
artifact, not absent timing coverage; see the [coverage audit](timing_coverage_audit_20261029.md).

| Physical metric | Qualified build |
| --- | ---: |
| Block dimensions | 1724.16 x 710.64 um |
| Block area | Approximately 1.2253 mm2 |
| Standard-cell area excluding filler | 380835 um2 |
| Core utilization excluding filler | 31.5216% |
| Standard cells excluding filler | 25640 |
| Sequential cells | 2421 |
| Filler cells | 78983 |
| Routed signal nets | 25361 |
| Reported routed wire length / vias | Approximately 1.436 m / 171646 |

The [LVS closure record](timing_lvs_closure_20261029.md) explains the serialized
route-short repair. [GDS reports](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/40938542430/artifacts/12938512721)
and the [submission artifact](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/40938542430/artifacts/12937579269)
identify the qualified output. Artifact retention is finite; preserve release
copies and hashes. A source merge does not independently qualify a different
merge commit's output: inspect the workflow for the exact revision being released.

## Locally qualified active physical recipe — November 4

The [bounded timing-headroom campaign](timing_headroom_20261104.md) is fully
qualified locally and activated. It isolates a measured host-control load and
adds transparent minimum delay to the five leading hold endpoints. Relative
to the October 31 parent, the recipe adds four cells and replaces two existing
buffers with characterized delay cells. All 2,421 sequential cells, ASIC RTL,
architectural cycles and FPGA images are unchanged.

| Corner | Active setup ns | Active hold ns | Setup gained ps | Hold gained ps |
| --- | ---: | ---: | ---: | ---: |
| Slow, 1.08 V / 125 C | 0.532949699 | 0.561024798 | 139.472 | 86.385 |
| Typical, 1.20 V / 25 C | 6.249411832 | 0.264246299 | 111.219 | 58.544 |
| Fast, 1.32 V / -40 C | 9.689972654 | 0.089365851 | 65.159 | 41.226 |

Worst setup/hold are **532.950 / 89.366 ps**, improvements of about 35% / 86%.
Local setup costs remain explicit: ISR[7] consumes 217.709 ps of slow setup and
retains 1.504178 ns. Standard-cell area excluding filler grows by 58 um2, about
0.015%. The fresh normal production run passes strict three-corner timing and
electrical checks, nine independent STA sessions and coverage, clock/contact/pin
audits, final routing and Magic DRC, antenna, actual-GDS LVS, all nine distinct
prechecks without skips and all 39 exact-netlist functional gate tests. The
58 existing and 11 new timing-tool tests pass. No new GitHub CI result is claimed.

The [current activation receipt](timing/20261104-headroom/activation.json) binds
the exact qualified artifacts, source/configuration comparisons, pinned models,
the old-parent and fixed-CI-baseline comparisons, and the active recipe SHA256
`8ec22791eba9c3cf59f2aa815c5b4b3ca8ddfe7132919d9b6932c25a95ac383a`.
The previous receipt and active-file backups remain intact. Verify this current
state using `tools/timing/headroom_release.py --verify-active` with that receipt.

This timing-only campaign preserved all six immediate-parent reserves. Future
architecture additions need explicit setup/hold budgets and full qualification;
a local path loss or small WNS change alone is not a correctness failure. The
new passing production state is
`aecf268e7bda1242683b19d238f0f99ea469bf9b00b6df963e042b2d71802062`.
The campaign stops after three candidate hypotheses.

## October 31 locally qualified physical parent

The [control/hold increments](control_refactor_20261030.md) are both fully
qualified locally. Their exact tested recipe was active at the start of the
November 4 campaign and is now the historical parent. The first increment
adds ISR[6] minimum delay; the second retains it, isolates host-control load
groups with two local buffers, and adds ISR[3] minimum delay. There are four
new transparent buffers beyond the existing repair, with no added registers
or changed ISA, host acceptance/commit, stop/abort or retirement cycles. FPGA
sources and the preserved programmed image are untouched by this work.

Each increment passes a fresh normal production build, extracted timing and
electrical checks in all three required corners, nine independent STA sessions,
clock/contact/pin checks, final routing and Magic DRC, antenna, actual-GDS LVS,
all nine Tiny Tapeout prechecks and all 39 exact-netlist functional gate tests.
Each improves all six required worst-corner margins against its fully qualified
immediate parent. Final values and total consumption against the CI baseline are:

| Corner | Setup ns | Hold ns | Setup consumed ns | Hold consumed ns |
| --- | ---: | ---: | ---: | ---: |
| Slow, 1.08 V / 125 C | 0.393477262 | 0.474639452 | -0.090043531 | -0.101519351 |
| Typical, 1.20 V / 25 C | 6.138193239 | 0.205702239 | -0.017206681 | -0.059951934 |
| Fast, 1.32 V / -40 C | 9.624813219 | 0.048140215 | -0.108351553 | -0.035328796 |

Negative consumption means increased margin. Local path budgets can still be
used: ISR[6] slow setup consumes 177.634 ps across both increments and retains
2.845521 ns; the second increment consumes 2.664 ps of ISR[7] fast hold against
its immediate parent. The report itemizes all measured local costs and remaining
budgets. At that checkpoint, worst setup/hold were **393.477 / 48.140 ps**.

The [activation receipt](timing/20261030-control-refactor/activation.json)
binds both qualifications, active source/configuration comparisons, pinned timing
inputs and the recipe SHA256
`e6048d0c1a3a0c1944b444452ec645807f02c183895f9f343b99f2e41043ce2f`.
Failed attempts and original qualification jobs remain intact. This is local
qualification of the working implementation; no new GitHub CI result is claimed.
The qualified combined state
`8cda1271b19e0395f15568ac628639ba6d55d0930d80f31e93b502bd3ea26074`
was the passing parent for the November 4 repair. Current implementation changes
use the new active state and explicit margin budgets described above.

## Scope of qualification evidence

The native KLayout DRC step remains disabled as in the CI baseline. All three
locally qualified increments pass the full SG13CMOS5L KLayout deck through Tiny Tapeout
precheck, alongside native routing DRC and Magic DRC. Gate simulation uses
functional cell models,
without SDF annotation; timing evidence comes from extracted STA. I/O checks
assume the documented synchronous timing contract. They do not establish
arbitrary asynchronous reset release, synchronizer MTBF, board-level electrical
compliance, or successful silicon operation.

## Experimental packet SRAM

The [October 30 SRAM production trial](packet_sram/failed_production_20261030.md)
was rejected after power-grid generation failed. SRAM remains outside the active
production implementation. No extracted candidate timing or electrical result
was produced in that first attempt. The subsequent
[supply repair](packet_sram/supply_repair_20261030.md) passes native power
connectivity and initial routing DRC/antenna checks, but the production ECO
identity gate rejects the changed netlist. Extracted diagnostics of its routed
artifact also fail: slow setup slack -0.756343 ns, consuming 1.059776 ns versus
the qualified parent, with new slew/capacitance/fanout violations. The repaired
candidate was not promoted; the qualified production implementation is unchanged.

The subsequent [registered portal repair](packet_sram/buffered_portal_20261030.md)
preserves host/macro issue cycles and removes the extracted electrical errors,
but its clean normal production run is also **rejected**. Slow setup slack is
0.110301 ns, consuming 0.193133 ns versus the passing parent; typical setup
consumes 0.148349 ns and fast diagnostic setup consumes 0.067181 ns. Hold margins
improve, and native routing DRC/antenna counts are zero. The parent-margin gate
stops the flow before GDS signoff and final gate tests. No SRAM integration is
approved or active. All 30 available pinned-PDK SRAM fast libraries are -55 C,
so changing macros in that inventory would not supply the required -40 C model.

## FPGA and repeatable bring-up

The fixed UART demo, standalone UART diagnostic, fixed SPI/Nano tester and
I2C byte-requester wrapper remain available. Their simulation reports are not
proof of programmed-board interoperability.

The new [Python bring-up suite](../tools/bringup/README.md) adds a programmable
FPGA UART-to-host bridge, six shared smoke cases, explicit peer profiles and
saved run bundles. The smoke cases primarily repeat already-covered core
behavior through a deployable control path; they do not replace the deeper
39-test regression. New validation covers bridge framing, corruption/sequence
errors, timeouts, truncated packets and disabled-host rejection.

Local validation passed the six smoke cases through package pins and through
UART/adapter/core, hardware-divisor link checks, four transport tests, five
existing SPI-checker tests, three host-API tests and the original 39 RTL tests.
The Arty top has syntax/elaboration checks with clock primitives black-boxed.
The [October 30 physical FPGA baseline](fpga_baseline_20261030.md) now records a
successful Vivado 2026.1 build and Arty USB-host/core operation: six initial
smoke checks plus 600 checks across 100 endurance iterations passed. Setup/hold
slack is +4.618/+0.040 ns; routed DRC reports zero violations. The preserved
archive and checksum receipt identify the exact image, sources, reports and raw
host packets. These checks do not establish sustained dual-engine execution
during host traffic, complete FIFO boundaries or electrical pad ownership.
The [revision 0x21 FPGA functional baseline](fpga_baseline_0x21_20261108.md)
records ten passing hardware cases on the preserved v2 image. These cover
UART TX/RX, standalone SPI, concurrent SPI/UART, sustained dual-engine stress,
FIFO boundaries, recovery, both pad owners and functional I2C at 100 kHz.
The [campaign infrastructure](../tools/bringup/EXTENDED.md) retains raw host
and peer traffic, digital captures and indexed analysis for the relevant cases.
I2C physical waveform framing, rise time and 400 kHz board operation remain
separate qualifications. The
[v2 implementation report](fpga_bringup_v2_20261101.md) records qualification
attempts and timing headroom against the preserved FPGA parent.
A silicon fixture must still implement physical chip-pin
driving; the current FPGA bridge instantiates the emulated ASIC core.

Bring-up work changes no ASIC RTL, timing constraints or production GDS flow;
it introduces no ASIC timing-cone change or consumed timing headroom. This is
not a new extracted signoff measurement.

## Reproducing the baseline

The [revision 0x21 8x4 checklist](../tools/bringup/BASELINE.md) prepares the ten
board fixtures and checks their evidence against the pinned image and source
hashes. The [I2C waveform guide](i2c.md#verify-the-waveform-and-rise-time)
describes the additional measurements required to qualify the physical bus.

SRAM and further architecture changes remain separate proposals. Area headroom
alone is not timing closure or a justification to change cycle behavior.
