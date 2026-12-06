# Engine-link demo on the Arty A7-100T

Engine 0 sends twelve bytes on JA1 and samples them back from JA4. Its RX
FIFO feeds Engine 1's TX FIFO through the enabled hardware link. Engine 1 sends
the same bytes on JB1, and JA7 provides physical input readback. Each byte
uses eight rising clock edges, least significant bit first. JA2 carries the
ingress clock and JB2 carries the egress clock.

1. Power the Arty off and disconnect any existing Pmod wiring. Connect two
   passive jumpers, JA1 to JA4 and JB1 to JA7. Power the board using its normal
   USB programming cable. An external logic analyzer is optional.
2. Program the link-enabled `arty_bringup_top.bit` in Vivado Hardware
   Manager. The build's `build.json` records the bitstream SHA-256.
3. From this checkout, run the demo with the Arty's serial port and a new
   output directory. Install the Python dependencies in
   `tools/bringup/requirements.txt` if needed.

   ```powershell
   python tools/bringup/engine_link_demo.py --port COM3 --out .bringup/engine-link-board-01
   ```

The run records three captures. The first checks that both pins carry the
ordered sequence `F4 F5 F6 F7 F8 F9 FA FB FC FD FE FF`. The second holds
Engine 1 stopped until both four-word link queues fill and Engine 0 blocks.
The third starts Engine 1 and checks that Engine 0 resumes and all twelve
bytes come out in order. The FPGA observer checks for zero host read and
write strobes in each capture window. The runner also checks that both
engines halt, both queues drain, and reset disables the link mode.

Each capture contains binary samples, CSV, VCD and decoded JSON. `in0`
and `in1` are the sampled JA4 and JA7 inputs. `out1` and `out4` are
the matching clock signals. Samples are taken at 50 MHz. Open the VCD
to view both buses and the host strobes on one time axis.

To rebuild or run the same scenario through simulated UART and modeled jumpers:

```powershell
python tools/bringup/build.py --engine-link
python tools/bringup/simulate.py --engine-link
```

## December 5, 2026 board result

**PASS** on the Arty A7-100T with the two jumpers above. Vivado 2026.1
programmed the XC7A100T over JTAG and reported DONE high and zero
configuration CRC errors. The runner used COM3 at 115200 baud, confirmed
bridge protocol 2 and PIO revision `0x21`, and read back the link enable.

| Check | Observed result |
| --- | --- |
| Both engines started together | JA4 and JA7 each carried all twelve bytes, `F4` through `FF`, in order. |
| Engine 1 held stopped | JA4 carried the first nine bytes and JA7 had no frames. Engine 0 RX and Engine 1 TX each held four words, and Engine 0 reported a stall. |
| Engine 1 started after the stall | JA4 carried the final three bytes, `FD FE FF`. JA7 carried all twelve bytes in their original order. |
| Host idle during forwarding | Zero host read or write strobes in each of the three 1,024-sample captures. |
| End state and reset | Both engines halted without faults, FIFO levels and debug flags were zero, and reset returned the link mode to disabled. |

The first egress clock edge followed the first ingress clock edge by 70
samples (1.40 µs) in the simultaneous-start capture. This is the measured
frame-to-frame delay for this firmware and loopback wiring. The three
captures use the Arty's 50 MHz digital pin observer. The saved
[forwarding waveform](../../docs/board_evidence/engine_link_forwarding_20261205.vcd)
shows both sampled inputs and the host strobes.

The run used demo source `c7be8416c4b8223c8a866caced2bbd49c0bf22c4` and
bitstream SHA-256
`f00114895cfe9952f4775182b7af40620c4e8ba38c7f448283bc408d8f61113e`.
The project workspace stores the run in
`.bringup/engine-link-demo-20261205/board-20261205-01/`.
Its `board-receipt.json` records programming and runner results, an
independent decode of all three binary traces, and hashes for the retained
JTAG log and binary, CSV, VCD, and JSON capture files.
