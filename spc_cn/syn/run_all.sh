#!/bin/bash
# Full flow for the baseline CN: RTL sim -> synthesis sweep -> power estimate.
# Needs: yosys (>=0.33), iverilog, python3. Run ./get_libs.sh once first.
set -e
cd "$(dirname "$0")"
PER=3030                     # 330 MHz
mkdir -p stim rpt
# 1. RTL functional check vs golden (spc_poc.spc_soft_decode)
( cd ../rtl && python3 gen_vectors.py vectors.hex >/dev/null &&
  for S in 29 15 8; do iverilog -g2005 -o /tmp/tb_spc_$S -P tb_spc_cn.SEG=$S tb_spc_cn.v spc_cn_baseline.v &&
  vvp -n /tmp/tb_spc_$S | grep -E "PASS|FAIL"; done )
# 2. power stimuli
for st in uniform awgn:2.0 awgn:4.0 awgn:6.0; do
  python3 ../rtl/gen_vectors.py stim/${st/:/_}.hex --stim $st --per-set 4000 --seed 11 >/dev/null
done
# 3. synthesis sweep (SEG = scan steps between pipeline cuts)
./run_synth.sh libs/ng45.lib        ng45  $PER 29 15 10 8 7
./run_synth.sh libs/asap7_rvt_tt.lib asap7 $PER 29 15 10
# 4. power at the chosen cut (first SEG meeting 330 MHz with margin)
for cfg in "ng45 8 5 ng45.lib 0.02" "asap7 15 3 asap7_rvt_tt.lib 20"; do
  set -- $cfg
  for st in uniform awgn_2.0 awgn_4.0 awgn_6.0; do
    echo "== $1 SEG=$2 $st"
    python3 power_est.py --json out/$1_seg$2.json --lib libs/$4 --vectors stim/$st.hex \
      --latency $3 --slew $5 --report-json rpt/$1_seg$2_$st.json | tail -3
  done
done
