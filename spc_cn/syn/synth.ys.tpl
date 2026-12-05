read_verilog ../rtl/spc_cn_baseline.v
chparam -set SEG @SEG@ spc_cn_baseline
synth -flatten -top spc_cn_baseline
dfflibmap -liberty @LIB@
abc -liberty @LIB@ -D @PERIOD@ -script +strash;&get,-n;&fraig,-x;&put;scorr;dc2;strash;&get,-n;&dch,-f;&nf,-D,@PERIOD@;&put;buffer,-p;upsize,-D,@PERIOD@;dnsize,-D,@PERIOD@;topo;stime,-p
opt_clean -purge
stat -liberty @LIB@
write_json out/@TAG@_seg@SEG@.json
