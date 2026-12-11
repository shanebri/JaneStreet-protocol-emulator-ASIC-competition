# Arty A7-100T Rev D/E. The Waveshare module supplies the shared reference.
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property -dict {PACKAGE_PIN D15 IOSTANDARD LVCMOS33} [get_ports ref_clk]; # JB3, MRCC
create_clock -name rmii_ref -period 20.000 [get_ports ref_clk]
set_clock_uncertainty 0.25 [get_clocks rmii_ref]

set_property -dict {PACKAGE_PIN J17 IOSTANDARD LVCMOS33 DRIVE 8 SLEW SLOW} [get_ports {txd[0]}]; # JB7
set_property -dict {PACKAGE_PIN J18 IOSTANDARD LVCMOS33 DRIVE 8 SLEW SLOW} [get_ports {txd[1]}]; # JB8
set_property -dict {PACKAGE_PIN K15 IOSTANDARD LVCMOS33 DRIVE 8 SLEW SLOW} [get_ports tx_en];    # JB9
# LAN8720A Table 5-11 specifies 4.0 ns setup and 1.5 ns hold to REF_CLK.
# Include 2 ns additional setup budget for clock/data flight and skew on the bench.
set_output_delay -clock rmii_ref -max 6.0 [get_ports {txd[*] tx_en}]
set_output_delay -clock rmii_ref -min -1.5 [get_ports {txd[*] tx_en}]

set_property -dict {PACKAGE_PIN E15 IOSTANDARD LVCMOS33 DRIVE 8 SLEW SLOW} [get_ports mdc]; # JB1
set_property -dict {PACKAGE_PIN E16 IOSTANDARD LVCMOS33 DRIVE 8 SLEW SLOW} [get_ports mdio]; # JB2
# MDIO is held for an MDC half-period before the active edge, and read data is
# sampled one full MDC period after the PHY launches it. The model below bounds
# the FPGA pin paths separately to a single 50 MHz clock period.
set_input_delay -clock rmii_ref -max 5.0 [get_ports mdio]
set_input_delay -clock rmii_ref -min 0.0 [get_ports mdio]
set_output_delay -clock rmii_ref -max 5.0 [get_ports {mdc mdio}]
set_output_delay -clock rmii_ref -min 0.0 [get_ports {mdc mdio}]

set_property -dict {PACKAGE_PIN D9 IOSTANDARD LVCMOS33} [get_ports btn_reset]; # BTN0
set_property -dict {PACKAGE_PIN C9 IOSTANDARD LVCMOS33} [get_ports btn_send];  # BTN1
set_property -dict {PACKAGE_PIN A8 IOSTANDARD LVCMOS33} [get_ports word_mode]; # SW0
set_false_path -from [get_ports btn_reset] -to [get_pins {reset_pipe_reg[0]/D}]
set_false_path -from [get_ports btn_send] -to [get_pins {send_sync_reg[0]/D}]
set_false_path -from [get_ports word_mode] -to [get_pins {mode_sync_reg[0]/D}]
set_property -dict {PACKAGE_PIN H5 IOSTANDARD LVCMOS33} [get_ports {led[0]}]
set_property -dict {PACKAGE_PIN J5 IOSTANDARD LVCMOS33} [get_ports {led[1]}]
set_property -dict {PACKAGE_PIN T9 IOSTANDARD LVCMOS33} [get_ports {led[2]}]
set_property -dict {PACKAGE_PIN T10 IOSTANDARD LVCMOS33} [get_ports {led[3]}]
set_false_path -to [get_ports {led[*]}]
