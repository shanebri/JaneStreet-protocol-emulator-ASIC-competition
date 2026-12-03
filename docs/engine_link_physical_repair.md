# Engine 0 RX to Engine 1 TX physical repair

The repair campaign starts from the extracted one-way link prototype, state
SHA-256 `33cf140299afd2bdf884556c7cbac12e26a27391db3946b740a64d593ea87b5f`.
The qualified November 4 implementation remains the physical reference for
promotion and CI release `bb7c5ef3c54a7ae2733bbfae82aa940016375007` remains
the fixed budget reference. The December 2 approval adopts the CI release's
six worst setup and hold slacks as independent floors.
[Prototype contract and initial evidence](engine_link_prototype.md),
[November 4 activation receipt](timing/20261104-headroom/activation.json).

## Repairs

The first screen ranked drivers by their measured delay across the slow
setup paths approaching the proposed floor. Only equivalent strengths
available in each of the three pinned cell libraries were considered. The
screen uses the retained SPEF and serves to rank physical experiments before
rerouting and extracting the changed geometry.

| Fixed-parasitic screen | Slow setup (ns) | Typical setup (ns) | Fast setup (ns) |
| --- | ---: | ---: | ---: |
| Reread the prototype | −1.648745 | 4.916393 | 8.796512 |
| Eight shared-path drivers | −0.025866 | 5.875205 | 9.361255 |
| Thirty drivers | +0.260807 | 6.047006 | 9.462165 |
| Thirty drivers plus targets from the remaining paths | +1.460512 | 6.844335 | 9.999302 |

The initial fixed-wire control measures −1.635986 ns slow setup. The next
detailed-router pair uses the retained wires as initial geometry and lets the
router move them to resolve local conflicts. The
matched control measures −1.637885 ns slow setup. The repaired trial splits
the ten distinct driver outputs behind the extracted slew and fanout failures,
and upgrades the measured setup drivers. The structurally audited ECO
preserves all original signal connections after collapsing the added
non-inverting buffers. RTL and the link's cycle contract are identical to
the prototype. The extracted repair has +1.250763 ns slow setup and no setup,
hold, slew, or capacitance violations. A tail repair starts from that exact
route and splits the three outputs still driving nine loads. The tail uses
native detailed routing, detailed antenna repair, serialized wire audits and
all required extracted checks. It has a separate matched reroute control.

## Extracted closure and budget

The tail repair closes the three fanout violations using nine additional
buffers. The structurally audited edits keep all data connections and the
clock tree. The complete repair uses 46 stronger cells and 36 transparent
data buffers. The emitted SDC is byte-identical to the prototype and to the
qualified reference. Setup, hold, TNS, slew, capacitance, fanout and filtered
annotation all meet the strict three-corner gate.

All margins below are in ns. The original CI release is the approved floor
in each check. Consumption is
fixed-release slack minus repaired slack, so a negative value represents
margin gained. The machine-readable evidence retains raw values and applies
the `0.000001 ns` tolerance only to classifying parent deltas as ties.

| Corner / check | Nov. 4 qualified parent | Original linked route | Repaired route | Approved floor | Remaining budget | Cumulative consumption |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Slow setup | 0.532949699 | −1.648745187 | 1.319946856 | 0.303433731 | 1.016513125 | −1.016513125 |
| Slow hold | 0.561024798 | 0.642336424 | 0.601356426 | 0.373120101 | 0.228236325 | −0.228236325 |
| Typical setup | 6.249411832 | 4.916392765 | 6.749809791 | 6.120986558 | 0.628823234 | −0.628823234 |
| Typical hold | 0.264246299 | 0.302657130 | 0.281103038 | 0.145750305 | 0.135352733 | −0.135352733 |
| Fast setup | 9.689972654 | 8.796511324 | 9.932991599 | 9.516461666 | 0.416529933 | −0.416529933 |
| Fast hold | 0.089365851 | 0.111155532 | 0.099147859 | 0.012811419 | 0.086336440 | −0.086336440 |

The immediate tail parent had +1.250763 ns slow setup with three fanout
violations per corner. The tail matched control retains all three violations
and measures +1.250770 ns slow setup. The final repair recovers 2.968692 ns
of slow setup against the original linked route and consumes 0.012008 ns of
fast hold versus that same route. Each check improves relative to the
qualified November 4 parent. The area cost is 839 µm² in reported standard
cells against the original linked route, or 0.223%. The 2,422 sequential
cells are preserved. The link continues to remove at least 32 host transport
clocks per forwarded word.

The critical setup startpoint moves from host write strobe `ui_in[4]` to
host address bit `ui_in[1]` with the same Engine 0 `pins[10]` endpoint. The
new limiting hold path is Engine 0 `isr[6]` feedback, with +0.099148 ns in the
fast corner. The worst cross-engine data path has +16.236792 ns slow setup,
and the smallest fast hold margin on the link's data bus is +0.181102 ns.
The repaired route's native DRC and antenna counts are zero. All 2,422 sinks
resolved from the repaired netlist match the ODB clock tree. The independent
nine-session STA and coverage audit passed.

All 42 functional tests passed on the repaired netlist, including the three
link-specific tests. An independent extraction of the streamed GDS and Netgen
LVS match passed with all seven LVS error and difference metrics at zero. The
native Magic DRC check reports zero errors, and native LVS of the final GDS
matches uniquely. The streamed GDS, netlist and LEF used by precheck match
the final files byte for byte. All nine distinct Tiny Tapeout precheck tests
passed, including the full CMOS5L KLayout deck. The combined local
qualification verified that post-route timing, final layout, GDS extraction,
precheck, and the gate tests bind to the same artifacts.

**Decision: promoted on `codex/engine-link-gds-release`.** All six approved
floors pass and the exact GDS has complete local qualification. The
November 4 implementation is the previous qualified release.
[Promoted archive and manifest](../releases/engine-link-20261202/README.md).

## Artifact identities

| Artifact | SHA-256 |
| --- | --- |
| Repaired extracted state | `0f7e4a7b5cfaa849700a928ef8638374df8ea4215b3f5d0eb44f48a6d5000542` |
| Repaired netlist | `3db48bea2219588e52d914c7eec2804dbb25a09555ddae52a5e92079a3273782` |
| Repaired route database | `27079b773a0c51130fd7328a48340b0c9d940f3d2c6198085e1615c114994ce4` |
| Repaired nominal SPEF | `c1c6e095e258a79f587c3358e23fb79e8c233b1bbb45509068de2a9d3c9e4446` |
| Byte-identical SDC | `7088ce29adb0f7213b0f3ed4b76177f104819061b87b32bf4f166ff50e055d59` |
| Final GDS | `b40bc93fa854a494ec476a22446fbb0c2cebb9d3331ccaf01df9ac01fd24130d` |
| Final abstract LEF | `7b355e9b5be05aa98bf339659a9441035f00107560246f6a43e2d3bac33998d7` |
| Functional gate result XML | `9b830c7d797ff642cba3943da2acc2c28df5b7da4ea05c02ed3108726cdb9694` |
| Tiny Tapeout precheck XML | `889f2d082fcee828fccf1f231bd6529b38a89227ca5821197da9d018c9622b74` |
| Combined qualification receipt | `8df92cf29116d1198bed425633b936a83f5a7fea898e98a3260b9970eab05a93` |

The archive contains `evidence/repair_measurements.json` and
`evidence/qualification.json`. [Qualified archive](../releases/engine-link-20261202/qualified-layout.zip).

## Reproducing the experiment

Use `tools/timing/engine_link_repair.py` in the pinned LibreLane environment.
Supply the archived November 4 `run/resolved.json` with `--config` and the
retained `linked_postroute` directory with `--source`. Use a new `--out`
directory on persistent storage for each run.

- The default mode runs the fixed-parasitic sizing screens and records their
  equivalent-strength recipes and source hashes.
- `--route --seed-only --sizes <residual/sizes.json> --electrical` runs the
  detailed ECO. `--route --seed-only` runs its matched control.
- Append `--tail-from <previous/run>` to base a new ECO on a previous exact
  extracted state. `--electrical` resolves current targets from that state's
  all-corner electrical reports.
- `--qualify <repaired/run> --out <new-dir>` runs the exact-GDS precheck and
  the 42 gate tests after the native physical and independent timing checks.
- `--finish-from <repaired/run> --config <qualified/resolved.json>` resumes
  the native GDS stages from an extracted passing route. The qualification
  view carries the qualified pin-template reference and reuses the exact
  extracted artifacts.
- `--gates-from <repaired/run>` and `--precheck-from <streamed/state_in.json>`
  support running these checks alongside native Magic DRC. The combined
  receipt accepts their reports only when the exact artifact hashes and all
  expected test cases match.
