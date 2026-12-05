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
# 4. STA (NLDM, clk->Q + setup + wire load, 10% clock uncertainty); ASAP7 also at SS
[ -f libs/asap7_rvt_ss.lib ] || { D=libs/orfs/flow/platforms/asap7/lib/NLDM;
  python3 merge_liberty.py --exclude 'x1p|xp|^SDF|^ICG' libs/asap7_rvt_ss.lib $D/asap7sc7p5t_{SIMPLE,INVBUF,AO,OA}_RVT_SS_*.lib.gz $D/asap7sc7p5t_SEQ_RVT_SS_*.lib; }
for c in "ng45 8 ng45" "ng45 7 ng45" "asap7 15 asap7_rvt_tt" "asap7 15 asap7_rvt_ss" "asap7 10 asap7_rvt_ss"; do
  set -- $c; echo "== STA $1 SEG=$2 $3"
  python3 sta.py --json out/$1_seg$2.json --lib libs/$3.lib --period 3.030 --uncert 0.303 \
    --report-json rpt/sta_$1_seg$2_$3_u0.303.json | sed -n 2,3p
done
# 5. power at the timing-clean cut
for cfg in "ng45 7 6 ng45.lib 0.02" "asap7 10 4 asap7_rvt_tt.lib 20"; do
  set -- $cfg
  for st in uniform awgn_2.0 awgn_4.0 awgn_6.0; do
    echo "== $1 SEG=$2 $st"
    python3 power_est.py --json out/$1_seg$2.json --lib libs/$4 --vectors stim/$st.hex \
      --latency $3 --slew $5 --report-json rpt/$1_seg$2_$st.json | tail -3
  done
done

# 6. optimized RTL (spc_hw_model.py) on ASAP7: sim, synth, STA TT/SS, power; see COMPARE_7nm.md
( cd ../rtl && python3 gen_vectors.py vectors_sm.hex --sm >/dev/null &&
  for c in "0 0 vectors.hex" "1 0 vectors_sm.hex"; do set -- $c
    iverilog -g2005 -o /tmp/tb_opt -P tb_spc_cn.OPT=1 -P tb_spc_cn.OUT_SM=$1 -P tb_spc_cn.CUT=$2 \
      -P "tb_spc_cn.VFILE=\"$3\"" tb_spc_cn.v spc_cn_baseline.v spc_cn_opt.v && vvp -n /tmp/tb_opt | grep -E "PASS|FAIL"
  done )
for st in uniform awgn:2.0 awgn:4.0 awgn:6.0; do
  python3 ../rtl/gen_vectors.py stim/sm_${st/:/_}.hex --stim $st --per-set 4000 --seed 11 --sm >/dev/null
done
./run_synth_opt.sh libs/asap7_rvt_tt.lib asap7 $PER "0 0" "1 0"
for sm in 0 1; do
  n=asap7_opt_sm${sm}_cut0
  for c in tt ss; do echo "== STA $n $c"
    python3 sta.py --json out/$n.json --lib libs/asap7_rvt_$c.lib --period 3.030 --uncert 0.303 \
      --report-json rpt/sta_${n}_asap7_rvt_${c}_u0.303.json | sed -n 2,3p
  done
  for st in uniform awgn_2.0 awgn_4.0 awgn_6.0; do
    V=stim/$st.hex; [ $sm = 1 ] && V=stim/sm_$st.hex
    echo "== power $n $st"
    python3 power_est.py --json out/$n.json --lib libs/asap7_rvt_tt.lib --vectors $V --latency 2 --slew 20 \
      --report-json rpt/${n}_$st.json | grep -E "mismatch|TOTAL"
  done
done
