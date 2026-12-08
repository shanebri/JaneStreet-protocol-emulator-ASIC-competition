# AGENTS.md

## Worktree and baseline

- Before editing, run `git status --short --branch` and `git worktree list`. Verify the intended branch, worktree, and base commit. Preserve existing edits and keep unrelated changes out of commits. Use the designated worktree for branch-specific work. Check registered worktrees before cleaning `test/sim_build/`, which has also been used for checkouts.
- Start at the [documentation index](docs/README.md) and [project status](docs/project_status.md). Read the runbook and CI definitions in the target checkout. Older branches and archived reports describe different builds.

## RTL, firmware, and regression tests

- For core or host changes, use the [PIO contract](docs/pio21_contract.md), [dual-engine contract](docs/dual_pio.md), [register map](docs/info.md), and [ISA](docs/isa.md). Preserve documented cycle timing, host acceptance and commit edges, reset and pad behavior, and FIFO ordering and backpressure unless the task changes the contract. Update affected tests, host tools, firmware, and reference docs when the contract changes.
- `info.yaml` lists the ASIC submission sources. When adding or moving ASIC RTL, update it, `PROJECT_SOURCES` in `test/Makefile`, and any affected FPGA source lists. Keep protocol framing in firmware and board-specific logic under `fpga/` unless the task changes that boundary. Regenerate checked-in firmware `.hex` files with `python tools/pioasm.py <source.asm>` when the assembly changes.
- Start core regressions with `./test/run.ps1` on Windows or `python test/run.py` with Icarus on PATH. Use `--isa-reference` for execution/ISA changes and `--engine-link` for link changes where those suites are available. For transport, FPGA, and protocol work, run the matching profile or bench from the [test guide](test/README.md), [bring-up runbook](tools/bringup/README.md), or [CI workflows](.github/workflows/). The core runner and the bridge/streaming workflows cover different paths.

## FPGA and bench evidence

- Use the [Arty image guide](fpga/README.md) to select the wrapper, Vivado profile, and constraints. The `fpga.yaml` CI workflow builds the Tiny Tapeout iCE40UP5K simulator image. Before driving a fixture, verify the actual board and peer, loaded image and firmware, wiring, voltage, and reference clock as applicable.
- Keep private fixture files and raw artifacts in ignored paths such as `.bringup/`. Use a fresh run directory and retain first-failure logs. Record commit and dirty state, profile, image/firmware hashes, fixture, and evidence paths. Report simulation, routed FPGA timing/DRC, and physical measurements with their actual scope. Label synthetic traces and captures explicitly.

## ASIC timing and release

- Use the production constraints, pinned PDK/tool versions, and approved per-corner timing floors. Compare timing experiments to a matched control and the qualified baseline. If a structural ECO target fails to match, diagnose the candidate netlist before reusing the recipe. Propose any new timing budget before promotion. See the [timing guide](docs/timing/README.md) and the active release record linked from [project status](docs/project_status.md).
- Before promoting a changed ASIC candidate, qualify its exact routed views with the applicable flow. Verify extracted setup/hold, electrical and coverage checks at all required corners, DRC/LVS and antenna, Tiny Tapeout precheck, and gate simulation of the exact netlist.
- Read [the GDS workflow](.github/workflows/gds.yaml) to see whether it hardens a candidate or packages an approved archive. For an archived release, use its documented verifier and match the submitted GDS, LEF, and netlist hashes to the manifest. In handoffs, identify the exact commit and artifact and say which checks ran, which came from archived evidence, and which remain open.
