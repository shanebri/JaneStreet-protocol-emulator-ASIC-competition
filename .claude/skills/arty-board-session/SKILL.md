---
name: "arty-board-session"
description: "Run a hardware session on the Arty (program, capture, save evidence) safely and reproducibly for the PIO ASIC project."
---

# Arty board session

Runs on Shane's Windows PC (Remote Control). Root: `C:\Users\shane\Projects\JaneStreet-protocol-emulator-ASIC-competition`.

Rules
- Never git clean, reset, switch branches or blanket-stage in the root checkout. Work from a worktree.
- Take the hardware lock: write owner + time in `docs/agents/STATUS.md` (Arty/JTAG/COM/Nano/analyzer). Release it at the end.
- Use the explicit tools: `.tools\venv\Scripts\python.exe`, Vivado `C:\AMDDesignTools\2026.1\Vivado\bin\vivado.bat`. Plain `python` is broken.

Steps
1. Make a fresh evidence folder: `.bringup/<feature>-<yyyymmdd>-<nn>/`.
2. Record the source: repo, branch, `git rev-parse HEAD`, `git status --short`, plus hashes of any untracked source used.
3. Bitstream: record SHA-256 *before* programming. Two images can answer the same version query, so the hash is the identity.
4. Discover serial ports (don't assume COM3/COM4) and record them.
5. Ask Shane to confirm the wiring before power-on whenever it changes. List it pin by pin.
6. Run the test. Save raw logs, captures (VCD/pcap/analyzer), and any warnings.
7. Write `board-receipt.json`: image hash, source revision, wiring, ports, peers/modules, commands, pass/fail per check, warnings.
8. Report back in the agent update format. Commit no binaries. Note only the paths and hashes.