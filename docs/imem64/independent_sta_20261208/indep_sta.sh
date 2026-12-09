S=/mnt/c/Users/shane/AppData/Local/Temp/claude/s/318326797055/scratchpad
M=/home/shane/eda/pdk-2bbec755/ihp-sg13cmos5l/libs.ref
for v in control candidate_diag02; do
 R=/tmp/pio-imem64-20261208-125047/$v/run
 NL=$(ls $R/*-openroad-fillinsertion/tt_um_shanebri_top.nl.v | tail -n 1)
 SP=$(ls $R/*-openroad-rcx/nom/tt_um_shanebri_top.nom.spef | tail -n 1)
 SDC=$(ls $R/*-openroad-stapostpnr/tt_um_shanebri_top.sdc 2>/dev/null | tail -n 1); [ -z "$SDC" ] && SDC=$(ls $R/*-openroad-fillinsertion/tt_um_shanebri_top.sdc | tail -n 1)
 for c in "slow_1p08V_125C slow_1p08V_3p0V_125C" "typ_1p20V_25C typ_1p2V_3p3V_25C" "fast_1p32V_m40C fast_1p32V_3p6V_m40C"; do
  set -- $c
  NL=$NL SPEF=$SP SDC=$SDC STD=$M/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_$1.lib IO=$M/sg13cmos5l_io/lib/sg13cmos5l_io_$2.lib OUT=$S/sta_${v}_$1.txt sta -exit $S/indep_sta.tcl > $S/sta_${v}_$1.log 2>&1 &
 done
done
wait
for f in $S/sta_*.txt; do echo "== $f"; cat $f; done
