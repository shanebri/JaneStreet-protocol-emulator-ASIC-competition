# Arty low-speed USB bench runbook

Start with the SETUP/ACK image to check the TUSB1106 fixture and measure the
first reply at the connector. Use the HID image next to exercise enumeration,
input reports, and recovery with a real host.

## Images and fixture

| Test | Local image from repo root | Expected SHA-256 |
| --- | --- | --- |
| Connector SETUP/ACK | `.bringup/usb-ls-setup-ack/route-04/arty_bringup_top.bit` | `04c964fe9377fef36a0f44797bc1ce6228d8ffedd6a727165004e91386f7ee77` |
| PIO firmware with HID companion and recovery | `test/sim_build/usb_ls_recovery_arty/usb-ls-hid-opt-in.bit` | `f0f671058921f8f1051410d78917b1eb9a92cac7c4be23328d9363d2db653fa8` |

Check the chosen file with `Get-FileHash <image>` and load it over JTAG using
Vivado Hardware Manager. The November 10 digital SETUP/ACK run measured 2.500 µs
to reply and 0.667 µs from the final J to OE rising on the FPGA-side signals.
Use a fresh capture directory for each physical run. The local
digital bench report is in `.bringup/usb-ls-setup-ack/hardware-20261110-01/report.md`.

This wiring assumes an Arty A7-100T Rev D/E and a TI **TUSB1106PWR**, the
16-pin PW package. With the Adafruit #1207 adapter, use the 0.65 mm-pitch
TSSOP side. Align the pin-1 marks and verify continuity from each named chip
pin to its header pad before wiring the Arty. [TI package drawing](https://www.ti.com/lit/pdf/MPDS361B) · [Adafruit #1207](https://www.adafruit.com/product/1207)

## Wiring

Use TI's 3.3 V regulator-bypass circuit for the PHY. Tie pins 9, 15, and 16
to the same Arty 3.3 V rail. Put 100 nF ceramic bypass capacitors close to
pin 9 and to the joined pins 15–16. Tie SPEED and SUSPND low. The TUSB1106
accepts VPO and VMO directly. Use short D+/D− wiring and place the series
resistors by the PHY. [TI TUSB1106 datasheet, Table 1 and Figure 9](https://www.ti.com/lit/ds/symlink/tusb1105.pdf) · [Arty JD mapping](https://raw.githubusercontent.com/Digilent/digilent-xdc/master/Arty-A7-100-Master.xdc)

~~~text
Arty A7 Pmod JD                TUSB1106PWR                 USB device connector
JD1  <-----------------------  5 VP
JD2  <-----------------------  6 VM
JD3  -----------------------> 13 VPO
JD4  -----------------------> 14 VMO
JD7  ----------------------->  3 OE_N [TP3]
JD8  <-----------------------  4 RCV
JD5 or JD11 GND -------------  8 GND -------------------- GND
JD6 or JD12 3.3 V -----------  9 VCC(IO), 15 Vreg, 16 VCC(5.0)
GND -------------------------  7 SUSPND, 10 SPEED
                               12 D+ ----- 33 Ω --------- D+ [TP1]
                               11 D− ----- 33 Ω ----+---- D− [TP2]
                                1 VPU ---- 1.5 kΩ --+
                                2 SOFTCON <-------------- attach control below
~~~

- Add 10 kΩ from PHY pin 3 (OE_N) to 3.3 V so the driver stays released
  during FPGA configuration. Add 100 kΩ from pin 2 (SOFTCON) to ground so
  the D− pull-up stays disconnected before attach control is driven.
- Use a level-safe VBUS-present output. For this powered-Arty bench setup,
  connect USB VBUS through 2.2 kΩ to the sense node and 2.7 kΩ from that
  node to common ground. Use 1% resistors. Expect about 2.7 V at 5 V VBUS
  and near 0 V with the cable removed. Verify these levels with the
  selected attach wiring connected. Raw USB VBUS goes only to the divider
  in this wiring. Power the Arty before plugging in the device cable and
  unplug the device cable before powering the Arty down.
- **SETUP/ACK image** uses the sense node to drive PHY pin 2 (SOFTCON). Leave
  JD9 and JD10 disconnected for this image.
- **HID image** uses the sense node at JD9 and routes JD10 to PHY pin 2.
  Disconnect the alternate sense-to-SOFTCON wire first. JD10 controls the
  low-speed pull-up through PHY pin 1.

## Power and capture checklist

- [ ] With power off, check for bridged leads and verify the D+ and D− routing,
  both series resistors, common ground, and the two supply nodes.
- [ ] With only the Arty powered, verify the 3.3 V rail, OE_N high during
  configuration, and SOFTCON low with no host cable. Fit the correct attach
  wiring, load the matching image, and attach the probes before inserting
  the device cable.
- [ ] Scope CH1 goes to connector D+ (TP1), CH2 to connector D− (TP2), and
  CH3 to PHY OE_N (TP3). Use high-impedance probes and short grounds to USB
  ground. An optional fourth channel can capture SOFTCON. Record instrument,
  sample rate, thresholds and probe mapping with the trace.
- [ ] Arm a falling-edge trigger on OE_N, with at least 150 µs of
  pretrigger and 30 µs after the trigger to retain the host transaction and
  reply. Capture at 100 MS/s or higher on the scope if available. Keep a
  separate long packet capture for attach and enumeration.
- [ ] For SETUP/ACK, check low-speed idle J (D− high) and identify the host
  SETUP to address 0, endpoint 0, followed by a valid eight-byte DATA0.
  Save the first device ACK (`0xD2`). A host may retry or report enumeration
  failure after this transaction because this image only handles the
  SETUP handshake.
- [ ] Measure turnaround on the connector traces from the host DATA0
  SE0→J to the device ACK SYNC J→K. The bench target is **1.33–4.33 µs**.
  Check the ACK EOP for two SE0 bit cells and a final J bit cell. Measure
  from that final SE0→J to OE_N rising and record it alongside the RTL's
  660 ns final-J interval. Check that idle J persists and the next host
  packet has normal swing with OE_N high. [USB 2.0, §§7.1.4.1 and 7.1.18.1](https://www.usb.org/document-library/usb-20-specification)
- [ ] With the HID image, save the host enumeration evidence for
  `1209:0001`, configured LED3, and endpoint 1 reports `01` on BTN1 press
  and `00` on release. Repeat after BTN0 reset and after unplug/replug.
  Repeat through a hub after a direct port passes. Capture the connector
  timing again on this image.
- [ ] Save native traces and CSV exports, the decoded packets or host log,
  the measured intervals, a wiring photo, and the programmed image hash.
  If using the 24 MS/s logic analyzer, record its 41.67 ns sample interval
  and report threshold timing. Use scope traces for voltage swing and
  electrical handoff.

On Windows, record the enumerated device after each run with
`Get-PnpDevice -PresentOnly | Where-Object InstanceId -like '*VID_1209&PID_0001*'`.
Use the packet capture to verify the endpoint 1 report bytes.

If the host never sends a token, check VBUS sense, SOFTCON, and D− idle
first. If the host sends a valid pair and OE_N stays high, capture VP, VM,
and RCV at the PHY output. If OE_N falls but no ACK appears at the connector,
check VPO/VMO, the series paths, and the PHY supply.
