# 64-word IMEM feasibility and promotion

Status: **promoted** on 2026-12-09. Shane approved the ABI 0x22 contract and
the `repair_06` layout is packaged as the active release
`releases/imem64-20261209`. The engine-link release
`releases/engine-link-20261202` and its evidence are unchanged and remain the
rollback. This study follows the budget-based regression policy given for the task.

## 1. Reference

| Role | Identity |
| --- | --- |
| Fixed budget reference | CI release `bb7c5ef3c54a7ae2733bbfae82aa940016375007`, run 40938542430 |
| Qualified active release (immediate parent) | Engine-link GDS `b40bc93fa854a494ec476a22446fbb0c2cebb9d3331ccaf01df9ac01fd24130d`, approved 2026-12-02 |
| Route parent for matched trials | November 4 production state `aecf268e7bda1242683b19d238f0f99ea469bf9b00b6df963e042b2d71802062` (`test/sim_build/timing_headroom_20261104_01/production`, read-only) |
| Source base | `main` at `a000486` |

Approved floors (ns), from `docs/engine_link_physical_repair.md`:

| Check | Floor | Active release | Remaining budget |
| --- | ---: | ---: | ---: |
| Slow setup | 0.303433731 | 1.319946856 | 1.016513125 |
| Slow hold | 0.373120101 | 0.601356426 | 0.228236325 |
| Typical setup | 6.120986558 | 6.749809791 | 0.628823234 |
| Typical hold | 0.145750305 | 0.281103038 | 0.135352733 |
| Fast setup | 9.516461666 | 9.932991599 | 0.416529933 |
| Fast hold | 0.012811419 | 0.099147859 | 0.086336440 |

No endpoint or path-group floors beyond these exist. Fast hold is the
smallest absolute margin.

## 2. Earlier SRAM work (archaeology)

No IMEM-in-SRAM attempt was ever implemented. The documented macro work is the
October 30 **packet SRAM** (host-only 64x16 behind a portal), which was rejected
three times:

1. `docs/packet_sram/failed_production_20261030.md`: PDN-0233, macro
   `VDDARRAY!` unconnected. No timing produced.
2. `docs/packet_sram/supply_repair_20261030.md`: supply fixed; slow setup
   -0.756 ns plus slew/cap/fanout violations at the macro pins.
3. `docs/packet_sram/buffered_portal_20261030.md`: registered portal, clean
   production slow setup +0.110 ns, rejected by the then no-regression gate.

Independent of those, the pinned PDK (`2bbec755`) ships SRAM fast Liberty only
at **-55 C**; the required fast corner is -40 C. A macro build cannot meet the
exact three-corner requirement without either a new characterized model or a
change to corner coverage, which the policy forbids as a way to pass.
`docs/architecture_area_budget.md` also notes the macro samples its address on
the clock edge, so a direct IMEM swap breaks one-instruction-per-tick fetch
unless next-PC is computed a cycle early, which puts branch/condition logic in
front of the macro address setup.

## 3. Candidates

* **A. Flop IMEM, 64 words per engine (primary).** Same inferred
  asynchronous-read register file, `IMEM_ADDR_W=6`. Adds 2 x 1024 flops and a
  sixth mux level on fetch and host read.
* **B. SRAM macro `RM_IHPSG13_1P_64x16_c2`, one per engine.** Desk-evaluated;
  built only if A fails and the -40 C model blocker is resolved.
* **C. Latch IMEM, 64 words.** Fallback for area only; adds latch timing
  checks to STA and gate simulation. Not built unless A fails on area.

## 4. Contract for candidate A (ABI 0x22)

All existing behavior is preserved for programs that stay in words 0-31 with
the upper EXECCTRL bits zero. Differences are listed explicitly.

* **Depth and PC.** Each engine has 64 x 16 IMEM and a six-bit PC. Sequential
  retirement increments modulo 64; wrap at top still has no tick penalty.
* **EXECCTRL (`0x11`).** Bits [15:0] unchanged. New bit 16 = wrap bottom[5],
  bit 17 = wrap top[5], bit 18 = ENTRY[5]. Reset `0x000003E0` (bottom 0, top 31,
  entry 0), so reset behavior is identical. Bits [31:19] read zero and are
  ignored on write, as bits [31:16] are today.
* **JMP.** The encoding is unchanged (target[4:0]). The destination is
  `{PC[5], target[4:0]}`: JMP is paged to the 32-word half that holds the JMP.
  For an EXEC-injected JMP, PC is the current program-memory address (already
  documented as the advanced address). Cross-half transfers use sequential
  fall-through, wrap, ENTRY, `OUT PC` or `MOV PC`.
* **OUT PC / MOV PC.** Use the low six bits of the source value (today: five).
* **Host IMEM_ADDR (byte `2`).** R/W low six bits; IMEM_HI commit increments
  modulo 64. PC readback (byte `8`) returns the six-bit PC.
* **Identification.** Version byte `F` reads `0x22`. Capabilities `0x1A` is
  unchanged in this study (open item: whether to encode depth there).
* **Cycles, reset, FIFOs, backpressure, simultaneous operation.** Unchanged.
  IMEM still has no reset and asynchronous read; host writes still only while
  the engine is stopped; both engines still fetch independently each cycle.

Observable differences versus 0x21 (all need doc and host-tool updates):

1. IMEM_ADDR values 32-63 address new words instead of aliasing modulo 32;
   auto-increment from 31 reaches 32, not 0.
2. A program that falls through address 31 with wrap top above 31 continues to
   32 instead of 0 (only possible after setting EXECCTRL bit 17).
3. `OUT PC`/`MOV PC` with source bit 5 set jumps to the upper half.
4. Version reads 0x22.

## 5. Evaluation plan

| Step | Owner | Output |
| --- | --- | --- |
| RTL with `IMEM_ADDR_W` parameter (5 = exact 0x21 behavior) | Codex | branch diff, RTL tests |
| 64-word cocotb tests, assembler/reference model update | Codex | test results |
| Equivalence: `IMEM_ADDR_W=5` vs qualified RTL | Codex, checked by Claude | yosys equivalence log |
| Matched routes: link+32 control vs link+64 candidate, same parent config | Codex | strict results, state hashes |
| Independent STA replay and path review of both routes | Claude | per-corner table |
| Repair campaign on the candidate netlist if needed | Codex, reviewed by Claude | repaired route |
| Full qualification of a candidate that meets floors | Codex, checked by Claude | DRC/LVS/antenna/precheck/gate sims |
| Decision per policy section 7 | Claude | this document |

Results are recorded below as they arrive.

## 6. Results

### RTL (commit `d15b81b`, Codex; reviewed by Claude)

`IMEM_ADDR_W` threads from `tt_um_shanebri_top` to the PC, fetch, host bank and
core. Yosys proves `IMEM_ADDR_W=5` + link equivalent to `a000486` + link
(6,527 of 6,527 points). Windows Icarus 13 / cocotb 2.0.1:

| Suite | Pass | Fail |
| --- | ---: | ---: |
| default (`test/run.py`) | 39 cocotb + 6 RTL benches + 72 Python | 0 |
| `--engine-link` | 42 | 0 |
| `--isa-reference` | 9 | 0 |
| `--imem64 --engine-link` | 49 | 0 |
| assembler/model unit tests | 7 | 0 |

### Matched diagnostic routes (2026-12-08)

Same parent configuration and flow (`tools/timing/imem_trial.py`), link enabled,
fresh synthesis and route; no ECO repair. These are diagnostic screens, not
qualified layouts. Runs retained in WSL at
`/home/shane/imem_runs/pio-imem64-20261208-125047/`.

The candidate's final DRT pass inserted three antenna diodes on
`engines[0].core.tx_fifo.words[1][10]`, which the strict finalization audit
rejects. `candidate_diag02` was rerun with the opt-in diagnostic allowance
(`PIO_ALLOW_FINAL_ANTENNA_DIODES=1`) that accepts only diodes on existing nets.

| Corner / check | Control (32 words) | Candidate (64 words) | Floor |
| --- | ---: | ---: | ---: |
| Slow setup | -1.595105 | -0.345343 | 0.303434 |
| Slow hold | 0.644590 | 0.645935 | 0.373120 |
| Typical setup | 4.902923 | 5.717080 | 6.120987 |
| Typical hold | 0.304243 | 0.314363 | 0.145750 |
| Fast setup | 8.803429 | 9.340563 | 9.516462 |
| Fast hold | 0.112267 | 0.120830 | 0.012811 |
| Slow reg-to-reg setup | 1.541805 | 0.820529 | (inside slow setup) |
| Slew / cap / fanout violations (slow) | 22 / 0 / 10 | 24 / 1 / 16 | 0 |
| Std-cell area um2 / utilization | 375,510 / 31.1% | 507,823 / 42.0% | |
| Sequential cells | 2,422 | 3,448 | |

State hashes: control `fa56d14fb1873a9545107c3d636d496932da80f187f5facb91deac9acb12d628`,
candidate `da9e9c088938c5cd1ced1341a41f2cdfc05807ec633b34a02eaba116dcf8974f`.
The control reproduces the December 2 unrepaired linked route (-1.648745 slow
setup) to within routing variation.

An independent OpenSTA session (Claude, `sta` from the pinned shell, nominal
SPEF, the run's SDC) reproduces every flow worst slack exactly and splits them
by path class:

* Both routes are limited by host-strobe input paths (`ui_in[4]`/`ui_in[5]` to
  engine `pins`/`dirs`), the cone the engine-link repair fixed. These are
  placement-sensitive, so the candidate's better input slack is routing
  variation, not an IMEM benefit.
* The IMEM cost shows up in register-to-register setup. The candidate's worst
  is `engines[0].core.current_pc[1] -> pins[8]` (PC, 64:1 fetch mux, decode,
  execute) at 0.821 ns slow, versus 1.542 ns for the control's worst. That
  is about 0.72 ns more, 0.517 ns above the slow floor before any repair.
* Hold is unaffected: fast hold 0.121 ns versus 0.112 ns, both on
  synchronizer/X-register paths far from IMEM.

### Repair campaign and qualification (Codex in WSL; checked by Claude)

Codex derived every ECO target from the candidate's own extracted reports and
netlist (`tools/timing/imem_repair.py`, `imem_route_audit.py`,
`imem_summary.py`), with a matched reroute control per iteration. Selected
chain `repair_02` -> `repair_05` -> `repair_06`: 33 function-equivalent resizes and
80 transparent buffers, +1,521 um2. Structural audits preserve all original
signal connections and the 3,448-sink clock tree. The SDC is byte-identical to
the qualified release (`7088ce29...`). The final DRT pass of `repair_06` added
no antenna diodes, and the strict finalization audit passes with the
diagnostic allowance unset.

Iterations (setup ns, slow / typ / fast; ECO vs matched control):

| Run | Recipe | ECO | Matched control |
| --- | --- | --- | --- |
| repair_02 | 30 resizes, 61 buffers | 0.884 / 6.817 / 10.017 | -0.406 / 5.676 / 9.314 |
| repair_04 (dropped) | 20 sink-centroid buffers | 0.802 / 6.786 / 9.994 | 0.886 / 6.818 / 10.018 |
| repair_05 | 2 resizes, 16 buffers (slew) | 0.866 / 6.798 / 10.002 | 0.886 / 6.818 / 10.018 |
| repair_06 | 1 resize, 3 buffers (last electrical roots) | 0.864 / 6.797 / 10.001 | 0.866 / 6.798 / 10.002 |

The later iterations trade a few ps of setup for closing the remaining
slew/cap/fanout violations. `repair_02` is where the timing was recovered.

## 7. Decision record (policy section 7)

**What changed and the benefit.** Each engine's IMEM goes from 32x16 to
64x16 (flops, asynchronous read), with a six-bit PC. That doubles program
space per state machine (128 instead of 64 instructions on chip), so protocols
whose firmware does not fit in 32 words become possible, and two
protocols can live in one engine's memory and be selected with ENTRY. Cost:
+1,026 flops and about 42% core utilization instead of 31%.

**Functional and cycle-contract differences.** Section 4. No cycle timing,
reset, FIFO, backpressure or simultaneous-operation change. ABI 0x21 to 0x22:
paged JMP, EXECCTRL bits 16-18, six-bit IMEM_ADDR/PC readback and OUT/MOV PC,
version byte 0x22. Programs confined to words 0-31 with EXECCTRL[31:16]=0
behave identically.

**Per-corner budget (ns).** Parent = active engine-link release; fixed
reference = CI release `bb7c5ef`; consumption = fixed-release slack (the floor)
minus candidate slack, negative meaning margin gained.

| Check | Parent (active release) | Candidate `repair_06` | Parent delta | Approved floor | Remaining budget | Cumulative consumption |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow setup | 1.319946856 | 0.863952490 | -0.455994366 | 0.303433731 | 0.560518759 | -0.560518759 |
| Slow hold | 0.601356426 | 0.645604255 | +0.044247829 | 0.373120101 | 0.272484154 | -0.272484154 |
| Typical setup | 6.749809791 | 6.796804201 | +0.046994410 | 6.120986558 | 0.675817643 | -0.675817643 |
| Typical hold | 0.281103038 | 0.314146495 | +0.033043457 | 0.145750305 | 0.168396190 | -0.168396190 |
| Fast setup | 9.932991599 | 10.001016298 | +0.068024699 | 9.516461666 | 0.484554632 | -0.484554632 |
| Fast hold | 0.099147859 | 0.120610358 | +0.021462499 | 0.012811419 | 0.107798939 | -0.107798939 |

All six floors pass. Only slow setup consumes margin against the parent:
0.456 ns of the 1.017 ns remaining release budget, leaving 0.561 ns. The
smallest absolute margin is still fast hold, at 0.108 ns above floor, which
improves.

**Affected and newly limiting paths.** Slow setup is now limited by a
register-to-register IMEM fetch path, `engines[1].core.current_pc[0]` through the
64:1 fetch mux and decode to `engines[1].core.pins[6]` at 0.864 ns. Host-input
paths (`ui_in[2]` to `pins[6]`) are next at 1.421 ns slow. Hold limiters are
unchanged synchronizer/X-register paths. Independent OpenSTA sessions reproduce
all six worst slacks to 1e-6 ns (`docs/imem64/repair_06/independent_sta/`).

**Qualification of the exact candidate.**

| Check | Result |
| --- | --- |
| Strict three-corner extracted setup/hold/TNS | 0 violations, 0 TNS |
| Slew / cap / fanout, filtered annotation | 0 / 0 / 0, 0 gaps, all corners |
| Independent STA and coverage (route acceptance) | 9 passed |
| Routing DRC, antenna, serialized finalization | 0 errors, 0 antenna, 0 inter-net contacts |
| Magic DRC on final GDS | 0 |
| Actual-GDS LVS (native and independent) | Circuits match uniquely, all difference/error fields 0 |
| Tiny Tapeout precheck incl. SG13CMOS5L deck | 9 passed, 0 failed, 0 skipped |
| Exact-netlist gate regression (`--imem64`, link) | 49 passed, 0 failed, 0 skipped |

Artifacts (`docs/imem64/repair_06/artifacts.sha256`; full run in WSL
`/home/shane/imem_runs/repair_06/`): state
`18952fdb446309e666094ca56c5468f6517a97bf11c926b7ee8d8b87ed1301a3`, netlist
`fe6faacc2a9298a7c56d61d688cfed68784533f5d7b913510808c9f354cef296`, ODB
`a62b478144bcc957c039d84304585e454913390a0cfdeffef7d05b88edd6fce4`, SPEF
`ebdda37a77be49044ff9ca3c0a42fd3012cfca6addb6d0b18935d832b2b131d7`, SDC
`7088ce29adb0f7213b0f3ed4b76177f104819061b87b32bf4f166ff50e055d59`, GDS
`11f440b10c2c8410b800d3f10d3bfef77af41248de167f2b544222c857571a56`, LEF
`750cc8000ace4446dc35d269b358d0ea5b57063cd73120d5d737205625d05b54`.

**Missing evidence before promotion.**

* No GitHub CI run and no release archive/manifest/verifier for this GDS yet
  (the `gds.yaml` packaging run, as for `releases/engine-link-20261202`).
* Gate simulation is functional without SDF, as for the active release.
* The run directories live only in WSL `/home/shane/imem_runs/`; they must be
  archived before promotion.
* Host-facing docs (`docs/info.md`, `docs/isa.md`, `docs/pio21_contract.md`,
  `docs/dual_pio.md`) and FPGA images have not been updated for 0x22. No board test of a
  0x22 image has been run.
* The SRAM macro route (candidate B) remains blocked by the missing -40 C fast
  Liberty. Candidate C (latch IMEM) was not needed.

**Recommendation: promote, once the 0x22 contract is approved.** The candidate
meets all six approved floors with complete local physical and functional
qualification, consuming 0.456 ns of slow setup for a doubled program store.
Until Shane approves the ABI change and the release is packaged, it is
retained for evaluation. The engine-link release remains the active, qualified
submission and is unchanged.
