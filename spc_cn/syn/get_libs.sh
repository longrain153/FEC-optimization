#!/bin/bash
# Fetch the open standard-cell libraries (Nangate45 FreePDK45, ASAP7 7nm predictive)
# from OpenROAD-flow-scripts and build the merged ASAP7 RVT TT liberty.
# Result: syn/libs/ng45.lib, syn/libs/asap7_rvt_tt.lib
set -e
cd "$(dirname "$0")"
mkdir -p libs
if [ ! -d libs/orfs ]; then
  git clone -q --depth 1 --filter=blob:none --sparse https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts.git libs/orfs
  git -C libs/orfs sparse-checkout set flow/platforms/nangate45/lib flow/platforms/asap7/lib/NLDM
fi
cp libs/orfs/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib libs/ng45.lib
D=libs/orfs/flow/platforms/asap7/lib/NLDM
# ORFS ASAP7 don't-use list: fractional-drive (xp*/x1p*), scan FFs, clock gates
python3 merge_liberty.py --exclude 'x1p|xp|^SDF|^ICG' libs/asap7_rvt_tt.lib \
  $D/asap7sc7p5t_SIMPLE_RVT_TT_nldm_211120.lib.gz $D/asap7sc7p5t_INVBUF_RVT_TT_nldm_220122.lib.gz \
  $D/asap7sc7p5t_AO_RVT_TT_nldm_211120.lib.gz $D/asap7sc7p5t_OA_RVT_TT_nldm_211120.lib.gz \
  $D/asap7sc7p5t_SEQ_RVT_TT_nldm_220123.lib
