#!/bin/bash
# usage: run_synth_opt.sh <liberty> <tag> <period_ps> "<SM> <CUT>" ...
LIB=$1; TAG=$2; PER=$3; shift 3
mkdir -p out
for C in "$@"; do
  set -- $C; SM=$1; CUT=$2; N=${TAG}_opt_sm${SM}_cut${CUT}
  sed -e "s#@SM@#$SM#g; s#@CUT@#$CUT#g; s#@LIB@#$LIB#g; s#@PERIOD@#$PER#g; s#@TAG@#$TAG#g" synth_opt.ys.tpl > out/$N.ys
  yosys -l out/$N.log out/$N.ys > /dev/null 2>&1
  D=$(grep -E "ABC: .*Delay =" out/$N.log | tail -1 | sed -E 's/.*Delay = *([0-9.]+) ps.*/\1/')
  A=$(grep "Chip area" out/$N.log | tail -1 | awk '{print $NF}')
  C2=$(grep "Number of cells" out/$N.log | tail -1 | awk '{print $NF}')
  echo "$N cells=$C2 area=$A abc_comb_delay_ps=$D"
done
