# Run in an output directory containing the generated rmii_fixture.sv.
# This builds a volatile bitstream without opening Hardware Manager.
set root [file normalize [file join [file dirname [info script]] ..]]
set out [pwd]
read_verilog -sv [file join $out rmii_fixture.sv]
foreach source {project protocol_core pio_inputs pio_host_bank pio_subsystem
                pio_gpio_owner host_interface pio_pads execution_unit pio_fifo
                frontend/pc frontend/instruction_fetch frontend/decoder} {
    read_verilog -sv [file join $root src ${source}.sv]
}
foreach source {byte_nibble_host rmii_pio_tx rmii_lan8720_link arty_rmii_tx_top} {
    read_verilog -sv [file join $root fpga ${source}.sv]
}
read_xdc [file join $root fpga arty_rmii_tx.xdc]
synth_design -top arty_rmii_tx_top -part xc7a100tcsg324-1
opt_design
place_design
phys_opt_design
route_design
report_timing_summary -report_unconstrained -file [file join $out timing_summary.rpt]
report_timing -to [get_ports {txd[*] tx_en}] -delay_type min_max -max_paths 6 \
    -file [file join $out rmii_outputs.rpt]
report_drc -file [file join $out drc.rpt]
report_route_status -file [file join $out route_status.rpt]
report_utilization -file [file join $out utilization.rpt]
foreach kind {max min} {
    set worst [get_timing_paths -delay_type $kind -max_paths 1]
    if {[llength $worst] != 1 || [get_property SLACK $worst] < 0} { error "Failing $kind timing" }
    foreach port [get_ports {txd[*] tx_en}] {
        set paths [get_timing_paths -delay_type $kind -to $port -max_paths 1]
        if {[llength $paths] != 1} { error "No $kind timing path to $port" }
    }
}
set errors [get_drc_violations -filter {SEVERITY == "Error" || SEVERITY == "Critical Warning"}]
if {[llength $errors]} { error "DRC failed. Inspect drc.rpt." }
write_bitstream [file join $out arty_rmii_tx_top.bit]
