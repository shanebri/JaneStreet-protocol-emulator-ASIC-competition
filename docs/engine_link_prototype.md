# Engine 0 RX to Engine 1 TX prototype

## Qualification reference

The fixed budget reference is `bb7c5ef3c54a7ae2733bbfae82aa940016375007`, qualified
by CI run `40938542430` (post-route state SHA-256
`af8ced2439790ea47598651acacfbb0eb9d9848a858972a1124358e074ec0ae5`). The immediate
physical parent is the November 4 qualified release (post-route state SHA-256
`aecf268e7bda1242683b19d238f0f99ea469bf9b00b6df963e042b2d71802062`). Its
historical parent is the October 31 qualified state
`8cda1271b19e0395f15568ac628639ba6d55d0930d80f31e93b502bd3ea26074`.
[Project status](project_status.md), [November 4 activation](timing/20261104-headroom/activation.json),
[October 31 activation](timing/20261030-control-refactor/activation.json).

The archived November 4 qualification validated against its receipt. The
initial working tree already differed from its frozen inputs, with a manifest
comment edit and two RTL fixes for live RESUME and legacy side-set. Both
matched variants retain those edits atop working-tree HEAD `7ee821a`. They
use the same pinned PDK, 20 ns clock, I/O budgets, uncertainty, derates,
loads, corners, and exceptions. Their only design setting difference is the
top-level `ENABLE_ENGINE_LINK` parameter. The matched flow uses native
placement/routing, audited clock repair and serialized route finalization.
Physical ECO contracts generated for the qualified parent's netlist are
excluded from both fresh routes. Differences against the qualified parent
include the recipe change. The matched control helps isolate the feature's
impact under the fresh routing recipe.

No architecture or endpoint slack floors have been approved. The proposal is
to retain the original CI release's reserves independently in each corner and
check. An absolute difference at or below `0.000001 ns` classifies a parent
delta as a numerical tie only. Strict signoff and floors use raw values.

## Cycle and host contract

- A build with top-level parameter `ENABLE_ENGINE_LINK=1` exposes the common
  data selector `0x1F` in either bank. Bit 31 reads one to advertise the link and
  bit 0 reads the current mode. Other bits read zero. Writing bit 0 requests
  the mode on the accepted DATA_3 high-nibble edge. Other write bits are ignored.
  Both engines must already be stopped and Engine 0 RX and Engine 1 TX must
  both be empty. A rejected write is ignored. Read back to confirm.
- The default build keeps `0x1F` reserved. A link-capable build resets to mode
  zero, with the existing host and ISA behavior, version and FIFO depths.
- In mode one, the link exclusively consumes Engine 0 RX and supplies Engine 1
  TX. Engine 0 RXDATA reads snapshot zero without popping or setting underflow.
  Engine 1 TXDATA writes have no FIFO effect and do not set overflow. The
  other two host FIFOs operate normally. FIFO levels, STATUS, and the firmware
  STATUS source still report the physical queues. Previously captured host
  read bytes retain their ordinary snapshot semantics.
- On each enabled core-clock edge, move the old Engine 0 RX head to the tail
  of Engine 1 TX if RX is nonempty and TX has space before the edge. Both
  operations commit together. The oldest word in a previously empty RX queue
  can transfer one core clock after it was produced, and a previously empty
  TX queue can supply it on the next eligible Engine 1 instruction tick,
  two core clocks from production with both dividers at one. There is no
  empty bypass. The link moves at most one 32-bit word per core clock.
- Engine 0 may refill a full RX queue on the same edge the link removes its old
  head. Engine 1 may pull its old TX head on the same edge the link appends
  another word when TX is below full. A full TX queue that is popped makes
  room for the link on the next edge. This keeps Engine 1 retirement out of
  Engine 0's RX room decision. When both queues fill, Engine 0's blocking PUSH
  and autopush stall on their normal ticks. Nonblocking operations retain
  their existing full/empty definitions, debug flags and fallback behavior.
- Reset empties the queues and disables the link. An accepted FIFO_CLEAR on
  either engine inhibits the transfer for that edge and clears only that
  engine's queues. To discard both sides, stop and clear both via GROUP_CONTROL.
  STOP, HALT, fault and ABORT do not own the transfer clock: queued words may
  move with either engine stopped. `ena=0` freezes the link along with both
  engines. START and RESUME keep their existing phase behavior.

In steady state a firmware relay can forward words without host traffic. An
equivalent host relay needs an RX read and TX write, at least 32 core clocks
per word even before selector changes, bank switches or status polling.

## Try the prototype

Run `python test/run.py --engine-link` with Icarus 13 and cocotb. The package-pin
tests assert latency, FIFO ordering, full and empty edges, reset, host ownership,
and clear priority. `make -C test ENGINE_LINK=yes GATES=yes` runs the same suite
against a link-enabled netlist staged as `test/gate_level_netlist.v`.

With both engines stopped, load the producer and consumer programs. Write
`1` to selector `0x1F` and verify `0x80000001`. Then start both engines using
`GROUP_CONTROL=3`. A producer can use ordinary `PUSH BLOCK` or autopush and
the consumer can use `PULL BLOCK` or autopull. To return to host service, let
the consumer drain the link before stopping both engines, or stop and clear
both engines. Then write `0` and verify `0x80000000`.

## Functional evidence

The link-enabled build passed all 42 package-pin RTL tests, including the 39
existing cases with the link in its reset-disabled mode. The default build
passed the 39 pin tests, the six RTL unit benches, the 72 Python unit checks,
and the nine ISA differential tests. Yosys proved all 6,376 equivalence points
between the default build and the starting working-tree RTL. The three
pre-edit RTL files were reproduced and checked against hashes taken before
the feature edits. The exact post-route netlist also passed all 42 functional
gate tests with zero failures or skips. The gate run used the same netlist
hash as the extracted timing run.

## Extracted timing and budget

All values below are in ns. Parent delta is candidate minus the November 4
parent. Cumulative consumption is fixed CI slack minus candidate slack, so
negative consumption represents added margin. The approved floor and approved
remaining budget are unassigned for all six checks. The fixed CI values double
as proposed floors for review. They are historical reserves, with no new
silicon margin claim. Raw values are in the machine-readable trial evidence.

| Corner / check | Fixed CI and proposed floor | November 4 parent | Matched control | Linked candidate | Parent delta | Cumulative consumption | Remaining vs. proposal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow setup | 0.303433731 | 0.532949699 | -0.027306158 | -1.648745187 | -2.181694887 | +1.952178918 | -1.952178918 |
| Slow hold | 0.373120101 | 0.561024798 | 0.650833295 | 0.642336424 | +0.081311626 | -0.269216324 | +0.269216324 |
| Typical setup | 6.120986558 | 6.249411832 | 5.950760941 | 4.916392765 | -1.333019066 | +1.204593792 | -1.204593792 |
| Typical hold | 0.145750305 | 0.264246299 | 0.317937907 | 0.302657130 | +0.038410831 | -0.156906825 | +0.156906825 |
| Fast setup | 9.516461666 | 9.689972654 | 9.428960990 | 8.796511324 | -0.893461330 | +0.719950342 | -0.719950342 |
| Fast hold | 0.012811419 | 0.089365851 | 0.124263270 | 0.111155532 | +0.021789682 | -0.098344113 | +0.098344113 |

The matched comparison loses 1.621439 ns of slow setup and 0.013108 ns of
fast hold. Both routes use the parent's byte-identical signal SDC. The linked
route has one additional sequential cell and 375,488 µm² of standard-cell
area, compared with 378,248 µm² in the matched route and 380,951 µm² in the
qualified parent. Area reduction here is a routed observation that includes
placement and optimization effects. The architectural benefit is removing at
least 32 host transport clocks per forwarded word without new FIFO storage.

### Limiting paths

- The linked candidate's 117 slow setup violations all start at host write
  strobe `ui_in[4]`. The worst endpoint in each corner is Engine 0 `pins[10]`
  (`_31888_/D`). Engine 0 direction bit 2 and pin bit 0 are close competitors.
  The qualified parent's slow setup was `ui_in[0]` to Engine 1 `pins[8]`,
  and the control's worst slow setup starts at `ui_in[3]`.
- On the same extracted candidate, a slow-corner diagnostic holding the
  mode flop low reports −0.695229 ns to Engine 0 `pins[10]`. Holding the flop
  high selects a longer branch of the host-write cone and reproduces
  −1.648745 ns. The signoff results keep the mode dynamic.
- The linked route's smallest positive overall margin is fast hold at
  +0.111156 ns, from the input synchronizer `pins_meta[4]` to `pins_sync[4]`.
  That pair limits hold in all three linked corners.
- In the routed link, all 128 RX storage and 128 TX storage bits were
  resolved from the actual netlist. The worst data path by slow setup is
  RX0 word 2 bit 8 to TX1 word 3 bit 8, with +16.225056 ns. The smallest link
  data hold margin is +0.179171 ns in the fast corner. The worst slow setup
  from TX1 occupancy back to RX0 occupancy is +12.365809 ns. The timing
  priority is the host-write/control cone that reaches Engine 0 state.

### Qualification and decision

Hold TNS and violations are zero in all corners. Slow setup TNS is
−55.010199 ns with 117 violations, and typical and fast setup TNS and
violations are zero. The linked route has 22 slow slew violations and seven
fanout violations in each corner. Capacitance and filtered annotation errors
are zero in every corner. Independent replay reproduced both routes' slow
setup failures and reported zero constraint coverage issues in all 18
sessions. Native route DRC and antenna counts are zero. The serialized route
audit, independent wire-contact audit, and physical signal-pin and die
geometry comparisons passed. The exact netlist/ODB clock sinks match and
are reachable from `clk` (2,422 for linked and 2,421 for control). The maximum clock
buffer fanout is eight in both routes. Neither contains a macro.

**Retain the prototype for further evaluation.** Strict route acceptance
failed, so final GDS, Magic DRC, actual-GDS LVS and Tiny Tapeout precheck are
unavailable. The November 4 qualified implementation remains available for
production. Future evaluation should isolate the host-write/control load in
the actual candidate, then rerun matched routes with the same signoff limits.

### Exact artifacts

The retained evidence is under `test/sim_build/engine_link_20261202_01/`.
Both variants use the same frozen RTL and differ only in `SYNTH_PARAMETERS`
after normalizing the run directory. The hash-verified post-route copies,
timing reports, and exact-netlist gate results are in the workspace. WSL's
temporary full run directories expired after the checks finished.
The promoted archive preserves the original trial record as
`evidence/initial_link.json`. [Qualified release](../releases/engine-link-20261202/README.md).

| Artifact | SHA-256 |
| --- | --- |
| Matched control post-route state | `810e0952fa5939d53d086834638cf5cc56d39592a84409b5eb825a6fab2b3729` |
| Linked post-route state | `33cf140299afd2bdf884556c7cbac12e26a27391db3946b740a64d593ea87b5f` |
| Linked functional gate netlist | `c0bd75dfca2928c6a664f5b1fffa18e9e43b8b8cb514889bf23d3224f51a4aff` |
| Linked routed database | `c3571d603468b0e75203f61022872f3982793d7bbae4e03f565635e91e5ec5b6` |
| Linked nominal SPEF | `42601b3be25d2dd796c59cc002fe41b405863095a7897e4a5ce34d11f69a189e` |
| Shared signal SDC | `7088ce29adb0f7213b0f3ed4b76177f104819061b87b32bf4f166ff50e055d59` |
| Exact-netlist gate test results | `ecfc7170c8c1b05e945faf85de9c71ac58f8501d778895e641f2035ffd9c4ee3` |

Run `python3 tools/timing/engine_link_trial.py --out <new-dir> --link`
in the pinned LibreLane shell. Omit `--link` and use a second output directory
for the matched control. Run `engine_link_paths.py --run <linked-dir>/run
--out <new-report-dir>` in the same shell to re-resolve the link's timing
endpoints and report its data and control paths.
