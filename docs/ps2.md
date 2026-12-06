# PS/2 receive on revision 0x21

The [32-word PIO program](../examples/ps2_rx.asm) receives device-to-host PS/2
frames through the existing revision `0x21` pin interface. It samples on falling
clock edges, checks the start bit, odd parity, and stop bit, and pushes valid
bytes as zero-extended 32-bit RX words. For an invalid frame it latches the
first detected error and consumes the rest of that frame. The error is reported
on IRQ bit 0 (parity), bit 1 (stop), or bit 2 (start) and can be cleared by the
host through the IRQ byte register. A full RX FIFO drops the incoming byte and
sets DEBUG bit 2 while the program continues receiving.

The demo exercises complete 11-clock frames. A truncated frame can leave the
receiver waiting for more clock edges. The host can issue START to re-arm it
once both lines are idle. The program implements the receive direction of the
device-to-host link. See the [PS/2 frame reference](https://digilent.com/reference/_media/pmod:pmod:pmodPS2_rm.pdf).

## Arty A7 and Nano 33 IoT wiring

Use the existing `20261101-v2-18` Arty bridge image. Its JC1 and JC2 pins are
protocol pads 0 and 1 and serve as input GPIO2 and GPIO3 in the demo.
Disconnect other wiring from JC1 and JC2 before connecting the Nano.

| Signal | Arty A7 Pmod JC | Nano 33 IoT | Pull-up |
| --- | --- | --- | --- |
| DATA | JC pin 1 | D4 | 4.7 kΩ from DATA to Arty JC pin 6 (3.3 V) |
| CLK | JC pin 2 | D5 | 4.7 kΩ from CLK to Arty JC pin 6 (3.3 V) |
| Ground | JC pin 5 (GND) | GND | |

Use a separate USB cable to the PC for each board. Keep the board power rails
separate and use only the Arty's 3.3 V for the two signal pull-ups. The Nano
drives each line low or releases it. The Arty leaves both pads released. The
3.3 V fixture is for the Nano peer. A legacy 5 V keyboard needs a suitable
interface. [Arty pin mapping](../fpga/arty_bringup.xdc) · [Nano pinout](https://docs.arduino.cc/resources/pinouts/ABX00027-full-pinout.pdf)

## Run the demo

1. In Arduino IDE, select **Arduino Nano 33 IoT** under **Arduino SAMD Boards**
   and upload [nano33iot_ps2_peer.ino](../tools/bringup/nano33iot_ps2_peer/nano33iot_ps2_peer.ino).
   Close Serial Monitor after uploading.
2. Program the Arty with the bridge image in Vivado Hardware Manager. Confirm
   LD7 is lit. Use `--list-ports` to find the Arty bridge and Nano USB serial
   ports after upload, then substitute them for `COM3` and `COM4` below.

```powershell
py -m pip install -r tools/bringup/requirements.txt
py tools/bringup/prepare.py --list-ports
py tools/bringup/prepare.py --ps2-only --image .bringup/candidates/20261101-v2-18/arty_bringup_top.bit --bridge-port COM3 --nano-port COM4 --out .bringup/campaigns/ps2-001
py tools/bringup/run.py --fixture .bringup/campaigns/ps2-001/ps2.json --suite ps2 --out .bringup/runs/ps2-001
```

The runner loads and reads back all 32 instructions, then tests each engine
in turn. It expects 24 passing frame checks. Each engine receives eight valid
bytes and rejects two bad-parity frames, one bad-stop frame, and one bad-start
frame. A valid frame follows each rejection and verifies recovery. The run
records expected and observed FIFO words, IRQs, pad levels and output enables,
along with the raw USB command traffic. Check `manifest.json` for the
functional result. The board run uses digital FIFO and pin readback, so it can
run without a scope.

## December 1, 2026 board results

**PASS, 24 of 24 frame checks** on the Arty A7-100T with a Nano 33 IoT. The
runner read back all 32 instructions on each engine before testing.

| Engine | Valid RX words (including recovery) | Bad parity rejected | Bad stop rejected | Bad start rejected | Recovery after rejection |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 8/8 | 2/2 | 1/1 | 1/1 | 4/4 |
| 1 | 8/8 | 2/2 | 1/1 | 1/1 | 4/4 |

Both engines received `00 FF 55 AA 1C F0 01 80` in order as zero-extended
32-bit words. For each malformed frame the RX FIFO stayed empty and the IRQ
byte reported `0x01` for parity, `0x02` for stop, or `0x04` for start.
The next valid frame arrived with the IRQ clear. DATA and CLK read high with
the Arty outputs released after every frame.

Windows identified the Arty on `COM3` (FTDI `0403:6010`) and the Nano on
`COM4` (Arduino `2341:8057`). During initial preflight, the Arty reply failed
bridge packet validation and the Nano identified itself as the SPI peer.
Vivado loaded the preserved `20261101-v2-18` bitstream over JTAG and the Arduino
uploader verified the PS/2 firmware after writing it to the Nano. Before sending
any frames, the Arty reported bridge protocol 2 and PIO revision `0x21`,
JC1 and JC2 both read high with their drivers released, and the Nano returned
`PIO_PS2_NANO_V1`.

The Arty image SHA-256 was
`624e969ab52f0a32527cfea3c4c325e51bf328d14dce2d9d64d0fa7bdac271e9`.
Offline analysis verified the run bundle and all 782 Arty command/reply pairs.
The Nano log matched all 24 frame commands and acknowledgments. This run
scored digital readback. FIFO overflow and truncated-frame recovery are
covered by the simulation cases below.
[Per-frame results](board_evidence/ps2_frames_20261201.jsonl).

## Simulation checks

Run the pre-board simulation with cocotb installed and Icarus on PATH. It
replays the functional cases and checks two additional cases on each engine.
Five valid frames with no host reads retain the first four bytes in order,
latch the nonblocking PUSH drop flag, and resume receiving after the FIFO is
drained. A frame cut short after four falling edges leaves the receiver waiting.
Once both lines are idle, START re-arms it to receive the next complete frame.

```powershell
py tools/bringup/simulate.py --ps2
```
