#!/bin/bash
# usage: run_synth_approx.sh <liberty> <tag> <period_ps> "<name> <DELTA> <IN_SM> <OUT_SM>" ...
LIB=$1; TAG=$2; PER=$3; shift 3
mkdir -p out
for C in "$@"; do
  set -- $C; NM=${TAG}_ap_$1
  cat > out/$NM.ys <<EOT
read_verilog ../rtl/spc_cn_approx.v
chparam -set DELTA $2 -set IN_SM $3 -set OUT_SM $4 spc_cn_approx
synth -flatten -top spc_cn_approx
dfflibmap -liberty $LIB
abc -liberty $LIB -D $PER -script +strash;&get,-n;&fraig,-x;&put;scorr;dc2;strash;&get,-n;&dch,-f;&nf,-D,$PER;&put;buffer,-p;upsize,-D,$PER;dnsize,-D,$PER;topo;stime,-p
opt_clean -purge
stat -liberty $LIB
write_json out/$NM.json
EOT
  yosys -l out/$NM.log out/$NM.ys > /dev/null 2>&1
  echo "$NM area=$(grep 'Chip area' out/$NM.log | tail -1 | awk '{print $NF}')"
done
