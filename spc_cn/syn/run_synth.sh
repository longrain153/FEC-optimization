#!/bin/bash
# usage: run_synth.sh <liberty> <tag> <period_ps> <SEG...>
LIB=$1; TAG=$2; PER=$3; shift 3
mkdir -p out
for S in "$@"; do
  sed -e "s#@SEG@#$S#g; s#@LIB@#$LIB#g; s#@PERIOD@#$PER#g; s#@TAG@#$TAG#g" synth.ys.tpl > out/${TAG}_seg$S.ys
  yosys -l out/${TAG}_seg$S.log out/${TAG}_seg$S.ys > /dev/null 2>&1
  D=$(grep -E "ABC: .*Delay =" out/${TAG}_seg$S.log | tail -1 | sed -E 's/.*Delay = *([0-9.]+) ps.*/\1/')
  A=$(grep "Chip area" out/${TAG}_seg$S.log | tail -1 | awk '{print $NF}')
  C=$(grep "Number of cells" out/${TAG}_seg$S.log | tail -1 | awk '{print $NF}')
  F=$(grep -cE "^ +DFF" out/${TAG}_seg$S.log)
  echo "$TAG SEG=$S cells=$C area=$A worst_comb_delay_ps=$D"
done
