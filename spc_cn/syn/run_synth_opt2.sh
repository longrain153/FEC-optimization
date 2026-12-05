#!/bin/bash
# usage: run_synth_opt2.sh <liberty> <tag> <period_ps> "<name> <OUT_SM> <MERGE> <TOURN> <IN_SM> [SYM]" ...
LIB=$1; TAG=$2; PER=$3; shift 3
mkdir -p out
for C in "$@"; do
  set -- $C; NM=${TAG}_o2_$1
  cat > out/$NM.ys <<EOT
read_verilog ../rtl/spc_cn_opt2.v
chparam -set OUT_SM $2 -set MERGE $3 -set TOURN $4 -set IN_SM $5 -set SYM ${6:-0} spc_cn_opt2
synth -flatten -top spc_cn_opt2
dfflibmap -liberty $LIB
abc -liberty $LIB -D $PER -script +strash;&get,-n;&fraig,-x;&put;scorr;dc2;strash;&get,-n;&dch,-f;&nf,-D,$PER;&put;buffer,-p;upsize,-D,$PER;dnsize,-D,$PER;topo;stime,-p
opt_clean -purge
stat -liberty $LIB
write_json out/$NM.json
EOT
  yosys -l out/$NM.log out/$NM.ys > /dev/null 2>&1
  A=$(grep "Chip area" out/$NM.log | tail -1 | awk '{print $NF}')
  N=$(grep "Number of cells" out/$NM.log | tail -1 | awk '{print $NF}')
  echo "$NM cells=$N area=$A"
done
