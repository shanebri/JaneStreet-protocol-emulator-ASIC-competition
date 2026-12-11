# 10BASE-T RMII TX board evidence, 2026-12-08

This is the first board-level pass of `examples/ethernet_rmii_tx.asm`. The PIO RTL runs on an Arty A7-100T and drives a LAN8720 RMII PHY. A wired PC NIC received one correct Ethernet frame. The procedure is in [the bench guide](../../ethernet_rmii_bench.md).

## Scope and caveats

- **RTL revision 0x21, not the 0x22 release.** The image was built from commit `e07369ed15ee76da9d114851d5b5dcde7bb181a3`, where `src/pio_host_bank.sv` reports revision `0x21`. This is not evidence for the 64-word IMEM release (0x22). That release needs its own port and rerun.
- **The FCS was precomputed in Python.** `tools/rmii_fixture.py` computes the CRC with `zlib.crc32` and stores the whole wire frame (preamble, SFD, MAC frame and FCS) in an FPGA ROM. The PIO serializes fixed words, so neither the PIO nor the host computes a CRC at run time.
- **Frame source:** a fixed ROM pattern, refilled by the FPGA host into the 4-word TX FIFO. No frames came from an external host, and only one frame length (64 bytes) was tested.
- **Physical evidence:** no scope or logic-analyzer capture was taken. The evidence is the Wireshark capture plus JTAG configuration status. No LED photos were kept.
- **Repeat count:** one frame was transmitted and captured. No soak or repeat run has been done.
- **Not covered:** RX, Manchester or PHY-less operation, and other frame sizes.

## Source state

- **Commit:** `e07369e` on branch `codex/ethernet-10m`.
- **Uncommitted files at build time:** the 10 files below. They were untracked at e07369e and are committed unchanged alongside this record.
- **Build time:** Vivado v2026.1 started the build at 2026-12-06 18:27:26 local. Every source file below was last modified before that time, except `docs/ethernet_rmii_bench.md`, which was edited 2026-12-08 21:00 (docs only).

| File | SHA-256 |
| --- | --- |
| docs/ethernet_rmii_bench.md | 350F5D7741C8D256792F162CFFFF34D3BB2272228ED93E1AB92BC4C10072B058 |
| examples/ethernet_rmii_tx.asm | EFA06F738AEB3AA763A6E600DD57CE539437A4FE1E4C2D722AB465D30C8CA449 |
| fpga/arty_rmii_tx.xdc | 28ABB327FB43D6F35BE2812A3E9101B1F34876DD89E0F210C0274000ED4B6BFB |
| fpga/arty_rmii_tx_top.sv | D09779CD57C903291553343D574FDC7EC8B7DE7BF98CE84132C614217D36F700 |
| fpga/build_arty_rmii.tcl | 85DEBE146E1228DB08CFB2950C5E3388AF9BCADB912AB5DD8519A8883217C060 |
| fpga/rmii_lan8720_link.sv | 9D870B00F73EC82D057E17512B199D20F55A4AF0E14B6B201BEB24BCB7683539 |
| fpga/rmii_pio_tx.sv | 193A4588F5649EB37E0550FC28DF8EB7B7BC4AD31E177CC1503DEC92CD0023F1 |
| fpga/test_rmii.ps1 | 2018ADBDF1A59DD5353572D4573CF066A1BFF8B844BA3503FAD99E4EBC724D3A |
| test/rmii_tx_tb.sv | BAFF779D6A9D1439123DF6153A0974042D6841CD891E8B9A649D12B37AA86FB5 |
| tools/rmii_fixture.py | 69F5B2F1B55CB58790AEA3833DD20E3E1A10B8B93D2459BD62014445EE3191A8 |

## Artifacts

| Artifact | SHA-256 | Notes |
| --- | --- | --- |
| `arty_rmii_tx_top.bit` | 76F484819D801EE54D76C00ECDAB5C8B03BD93B1D8E3D351CEF3B82A6AAE98ED | Routed image from run `route-02`. 3,825,996 bytes. |
| Fixture ROM `rmii_fixture.sv` | D19B61B574084DAD377D78578F2606B78D2991A4BFA3E1AB6EAF04BB7515F4C8 | Not copied here. Regenerated on 2026-12-10 with `python tools/rmii_fixture.py`, it gives the same hash. |
| `lan8720-verified-frame.pcapng` | 89ACA67109FAE74ECBBED0D1C46CE80AA523ED6D785CB745CF4E108F4064786F | Packet 258 exported from the original capture (original SHA-256 18724D69461B039C2A18FD50C2B23EB92768E76A72B40A79F59E215CE834B4F9). |

Other files copied unchanged from `.bringup/rmii-10m-20261206/`:

- `inputs.json`, `program_arty.tcl` and `jtag.log` are the programming run `jtag-20261208-211400-917`.
- `capture.json` is the capture-export record.
- `simulation.log` is the TX re-check `tx-recheck-20261208-212039-424`.
- `timing_summary.rpt`, `drc.rpt`, `route_status.rpt` and `utilization.rpt` come from `route-02`.

## Fixture

- **FPGA board:** Digilent Arty A7-100T (XC7A100T), JTAG target `Digilent/210319C08ABCA`. Volatile JTAG configuration: `DONE=1`, `CRC_ERROR=0`.
- **PHY:** a LAN8720 module, vendor to be confirmed by Shane. The bench guide was written for the Waveshare LAN8720 ETH Board, and the purchase notes mention a DWEII LAN8720 two-pack. The module's 50 MHz REF_CLK clocks the PHY, the PIO and the FPGA host.
- **Link:** the FPGA advertises only 10BASE-T full duplex. The link partner was a wired PC NIC captured with Wireshark. The NIC model is not recorded.

## Routed FPGA results (route-02)

- **Setup:** WNS +0.401 ns, TNS 0.000 ns.
- **Hold:** WHS +0.017 ns, THS 0.000 ns.
- **Pulse width:** WPWS +8.750 ns.
- **Failing endpoints:** 0 of 3,602.
- **Routing:** 5,336 of 5,336 routable nets fully routed, 0 routing errors.
- **DRC:** `drc.rpt` lists no violations.

## Observed frame

Wireshark recorded exactly one matching frame. Decoding the exported pcapng gives:

- **Captured length:** 60 bytes. The FCS was stripped by the NIC.
- **Destination:** `ff:ff:ff:ff:ff:ff`.
- **Source:** `02:00:00:00:00:01`.
- **EtherType:** `0x88b5`.
- **Payload:** `PIO RMII 10BASE-T` followed by 29 zero bytes, 46 bytes in all.
- **FCS:** not present in the capture. The NIC accepted the frame, which implies a valid FCS. The expected on-wire FCS is `da 0b 93 b5`.

## Simulation re-check (2026-12-08 21:21)

```
PASS word: E4 E4 E4 E4, exact 160-cycle TX_EN
PASS PHY management: probe, advertise, restart, speed gate
PASS frame: exact 2880-cycle TX_EN, 64-byte MAC frame, FCS b5930bda
PASS frame: exact 2880-cycle TX_EN, 64-byte MAC frame, FCS b5930bda
PASS link loss clears frame-ready
```
