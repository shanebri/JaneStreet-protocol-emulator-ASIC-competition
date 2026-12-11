# Arty A7 10BASE-T transmit bench

The Arty A7-100T Rev D/E image runs `examples/ethernet_rmii_tx.asm` on the ASIC's PIO RTL. A small FPGA host loads the program through the normal nibble bus and refills the four-word TX FIFO. The 50 MHz reference from the Waveshare LAN8720 ETH Board (SKU 8583) clocks the PHY, PIO and FPGA host.

## Wiring

Turn off the Arty and module before wiring. Use short 3.3 V jumpers and a shared ground. The module's 2×7 header is P2. The first row is VCC on both pins, and the next row is ground on both. Verify the header orientation against the board labels and schematic before applying power.

| Signal | Arty Pmod JB | Waveshare P2 |
| --- | --- | --- |
| 3.3 V | JB6 | 1 or 2 (`VCC`) |
| Ground | JB5 | 3 (`GND`) |
| Second ground | JB11 | 4 (`GND`) |
| `REF_CLK`, module to Arty | JB3 | 8 (`R_RXCLK` or `CLK`) |
| `MDC`, Arty to module | JB1 | 5 (`MDC`) |
| `MDIO`, bidirectional | JB2 | 6 (`MDIO`) |
| `TXD0`, Arty to module | JB7 | 11 (`TXD0`) |
| `TXD1`, Arty to module | JB8 | 14 (`TXD1`) |
| `TX_EN`, Arty to module | JB9 | 12 (`TX_EN`) |

P2 pins 7, 9, 10 and 13 are unused for these tests. The module provides the MDIO pull-up and reference clock. The reference pin on the Arty is an input. Connect the module's RJ45 to a 10BASE-T-capable wired PC NIC or an isolated switch with the capture PC on the same switch. The Arty's USB port handles JTAG programming.

[Waveshare module schematic](https://cdn.robotshop.com/media/w/wav/rb-wav-265/pdf/waveshare-lan8720-eth-board-schematics.pdf) · [Digilent Arty A7-100 pin map](https://github.com/Digilent/digilent-xdc/blob/master/Arty-A7-100-Master.xdc) · [LAN8720A reference and management timing](https://ww1.microchip.com/downloads/aemDocuments/documents/UNG/ProductDocuments/DataSheets/LAN8720A-LAN8720Ai-Data-Sheet-DS00002165.pdf#page=61)

## One-word waveform

1. Load `arty_rmii_tx_top.bit` over JTAG. Press and release BTN0 to reset the test.
2. Set SW0 to 1. Press BTN1 once. The Ethernet cable can stay disconnected for this waveform test.
3. Probe JB7, JB8 and JB9, with the instrument ground on JB5 or JB11. Trigger on the JB9 rising edge. `TX_EN` is high for 3.20 µs. The two-bit value `(TXD1, TXD0)` cycles through `00`, `01`, `10`, `11` four times, with each value held for 200 ns. Both data pins return low at the end. The green LED labeled LD6 lights when the PIO program completes.

## One-frame capture

1. Set SW0 to 0. Press and release BTN0, then wait for the green LEDs labeled LD4 and LD5. LD4 means MDIO identified the LAN8720A. LD5 means the PHY reported an active 10 Mb/s full-duplex link. The FPGA advertises only that link mode. If LD4 lights but LD5 stays dark, check the cable and confirm the link partner advertises 10BASE-T full duplex.
2. Start Wireshark on the wired PC interface and use `eth.type == 0x88b5 && eth.src == 02:00:00:00:00:01` as the display filter. Press BTN1 once. LD6 lights when the PIO finishes transmitting. LD7 indicates a local PIO fault or transmit timeout. Releasing BTN0 after a reset restarts PHY setup.
3. A pass is one matching frame with destination `ff:ff:ff:ff:ff:ff`, source `02:00:00:00:00:01`, EtherType `0x88b5`, and the 46-byte payload `PIO RMII 10BASE-T` followed by 29 zero bytes. Expect 60 bytes in a capture that strips FCS or 64 when the FCS is retained. The FCS bytes on the wire are `da 0b 93 b5`. Ethernet adapters remove the preamble and start delimiter before passing the frame to the capture software.

## Reproduce simulation and build

From this checkout, with Python, Icarus Verilog and Vivado on `PATH` in PowerShell:

```powershell
& .\fpga\test_rmii.ps1
$output = Join-Path (Get-Location).Path 'fpga\build\rmii'
$buildScript = (Resolve-Path -LiteralPath '.\fpga\build_arty_rmii.tcl').Path
python .\tools\rmii_fixture.py (Join-Path $output 'rmii_fixture.sv')
if ($LASTEXITCODE -ne 0) { throw 'RMII fixture generation failed' }
Push-Location -LiteralPath $output
try {
    vivado -mode batch -source $buildScript -log vivado.log -journal vivado.jou
    if ($LASTEXITCODE -ne 0) { throw 'RMII bitstream build failed' }
} finally {
    Pop-Location
}
```

The testbench observes the FPGA top-level TX pins. It checks the word waveform, PHY management and link gating, two full transmissions with every 10-clock symbol boundary intact, frame contents, and an independent bitwise CRC calculation.
