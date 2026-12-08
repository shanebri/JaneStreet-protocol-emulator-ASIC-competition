---
name: "pio-protocol-port"
description: "Port a new protocol to the PIO ASIC as firmware, verify it against the reference model and RTL, and record evidence."
---

# Port a protocol to the PIO engine (no ASIC change)

Goal: prove the frozen, qualified chip runs a protocol it wasn't designed for.

1. Branch: `claude/proto-<name>` from main (or `codex/...` if Codex writes it). Never work in the root checkout.
2. Spec first: write `docs/protocols/<name>.md` with the timing (bit period, framing, idle levels, edges), the pins, the divider at 50 MHz, the role (controller/target/TX/RX), and the pass criteria. Commit it before writing firmware, so the protocol is visibly picked before the work.
3. Firmware: `examples/<name>.asm`. Must fit 32 instructions per engine. Use side-set, autopull/autopush and packing where it helps. Note the instruction count and any limits.
4. Assemble with `tools/pioasm.py`. Check it against `tools/pio_reference.py` (independent model) with a host-level test.
5. RTL package-pin cocotb test under `test/` with exact waveform checks (bit timing, framing, idle, error cases). Run `test/run.py` with a fresh results path. Run all existing suites to confirm nothing regressed.
6. If possible, a concurrency case: the new protocol on one engine plus an existing protocol on the other.
7. Gate-level: hand off to the ASIC environment (Codex or the Linux env) to run the same test against the frozen gate netlist (`make -C test GATES=yes ENGINE_LINK=yes`).
8. Record: one row in the evidence table (protocol, firmware words, rate, role, RTL/gate/board status, commit, test names). Open a PR. Don't merge it yourself.

Report: instruction count, pass/fail totals per level, any feature the protocol needed and the chip lacks.