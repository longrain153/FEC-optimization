read_verilog ../rtl/spc_cn_opt.v
chparam -set OUT_SM @SM@ -set CUT @CUT@ spc_cn_opt
synth -flatten -top spc_cn_opt
dfflibmap -liberty @LIB@
abc -liberty @LIB@ -D @PERIOD@ -script +strash;&get,-n;&fraig,-x;&put;scorr;dc2;strash;&get,-n;&dch,-f;&nf,-D,@PERIOD@;&put;buffer,-p;upsize,-D,@PERIOD@;dnsize,-D,@PERIOD@;topo;stime,-p
opt_clean -purge
stat -liberty @LIB@
write_json out/@TAG@_opt_sm@SM@_cut@CUT@.json
