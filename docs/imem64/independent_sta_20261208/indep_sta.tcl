# Independent STA (Claude) - diagnostic, not signoff. Env: NL SPEF SDC STD IO OUT
read_liberty $::env(STD)
read_liberty $::env(IO)
read_verilog $::env(NL)
link_design tt_um_shanebri_top
read_spef $::env(SPEF)
read_sdc $::env(SDC)
set f [open $::env(OUT) w]
proc ws {label args} {
  global f
  set p [eval find_timing_paths $args -group_path_count 1]
  if {[llength $p]==0} { puts $f "$label none"; return }
  set p [lindex $p 0]
  puts $f [format "%s %.6f %s -> %s" $label [get_property $p slack] [get_full_name [get_property $p startpoint]] [get_full_name [get_property $p endpoint]]]
}
set regs [all_registers]
set pcq [get_pins -quiet -hierarchical *program_counter*]
ws setup_all -path_delay max
ws hold_all -path_delay min
ws setup_reg2reg -path_delay max -from [all_registers -clock_pins] -to [all_registers -data_pins]
ws hold_reg2reg -path_delay min -from [all_registers -clock_pins] -to [all_registers -data_pins]
ws setup_from_inputs -path_delay max -from [all_inputs]
ws setup_to_outputs -path_delay max -to [all_outputs]
ws hold_from_inputs -path_delay min -from [all_inputs]
ws hold_to_outputs -path_delay min -to [all_outputs]
close $f
