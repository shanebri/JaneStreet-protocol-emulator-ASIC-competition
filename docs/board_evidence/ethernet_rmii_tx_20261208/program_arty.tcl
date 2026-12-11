if {$argc != 2} { error "Expected bitstream path and SHA-256" }
open_hw_manager
connect_hw_server
set targets [get_hw_targets -quiet *Digilent/210319C08ABCA]
if {[llength $targets] != 1} {
    error "Expected the known Arty JTAG target. Found: [get_hw_targets -quiet]"
}
open_hw_target [lindex $targets 0]
set devices [get_hw_devices -filter {PART == "xc7a100t"}]
if {[llength $devices] != 1} { error "Expected one XC7A100T on the selected target" }
set device [lindex $devices 0]
puts "JTAG_TARGET=$targets PART=[get_property PART $device]"
set_property PROGRAM.FILE [lindex $argv 0] $device
program_hw_devices $device
refresh_hw_device -update_hw_probes false $device
set done [get_property REGISTER.CONFIG_STATUS.BIT14_DONE_PIN $device]
set crc_error [get_property REGISTER.CONFIG_STATUS.BIT00_CRC_ERROR $device]
puts "DONE=$done CRC_ERROR=$crc_error"
if {$done ne "1" || $crc_error ne "0"} { error "FPGA configuration status failed" }
puts "RMII_PROGRAMMED SHA256=[lindex $argv 1]"
close_hw_target
disconnect_hw_server
close_hw_manager
