// Testbench: streams vectors (one per clock) through spc_cn_baseline and
// compares against golden outputs from gen_vectors.py. Prints PASS/FAIL.
`timescale 1ns/1ps
module tb_spc_cn;
    parameter N = 29, QW = 5, SEG = 29;
    parameter MAXV = 200000;
    parameter OPT = 0, OUT_SM = 0, CUT = 0;
    parameter MERGE = 1, TOURN = 0, IN_SM = 0, DELTA = 2, SYM = 0;
    localparam QI = IN_SM ? (SYM ? QW : QW + 1) : QW;
    parameter VFILE = "vectors.hex";
    localparam W = N*QW;
    localparam LAT = OPT >= 2 ? 2 : OPT ? 2 + CUT : 2 + (N + SEG - 1)/SEG - 1;

    reg clk = 0;
    always #1.515 clk = ~clk;            // 330 MHz

    reg  [N*QI-1:0] llr_mem  [0:MAXV-1];
    reg  [W-1:0] exp_mem  [0:MAXV-1];
    reg  [N*QI-1:0] llr_in;
    wire [W-1:0] extr_out;
    integer nv, i, err, fd, r;
    reg [N*QI-1:0] a;
    reg [W-1:0] b;

    generate
        if (OPT == 3) begin : g_approx
            spc_cn_approx #(.N(N), .QW(QW), .DELTA(DELTA), .OUT_SM(OUT_SM), .IN_SM(IN_SM))
                dut (.clk(clk), .llr_in(llr_in), .extr_out(extr_out));
        end else if (OPT == 2) begin : g_opt2
            spc_cn_opt2 #(.N(N), .QW(QW), .OUT_SM(OUT_SM), .MERGE(MERGE), .TOURN(TOURN), .IN_SM(IN_SM), .SYM(SYM))
                dut (.clk(clk), .llr_in(llr_in), .extr_out(extr_out));
        end else if (OPT) begin : g_opt
            spc_cn_opt #(.N(N), .QW(QW), .OUT_SM(OUT_SM), .CUT(CUT)) dut (.clk(clk), .llr_in(llr_in), .extr_out(extr_out));
        end else begin : g_base
            spc_cn_baseline #(.N(N), .QW(QW), .SEG(SEG)) dut (.clk(clk), .llr_in(llr_in), .extr_out(extr_out));
        end
    endgenerate

    initial begin
        fd = $fopen(VFILE, "r");
        nv = 0;
        while (!$feof(fd) && nv < MAXV) begin
            r = $fscanf(fd, "%h %h\n", a, b);
            if (r == 2) begin llr_mem[nv] = a; exp_mem[nv] = b; nv = nv + 1; end
        end
        $fclose(fd);
        err = 0;
        llr_in = 0;
        for (i = 0; i < nv + LAT; i = i + 1) begin
            @(negedge clk);
            if (i >= LAT && extr_out !== exp_mem[i-LAT]) begin
                if (err < 5) $display("MISMATCH vec %0d: llr=%h got=%h exp=%h",
                                      i-LAT, llr_mem[i-LAT], extr_out, exp_mem[i-LAT]);
                err = err + 1;
            end
            llr_in = (i < nv) ? llr_mem[i] : 0;
        end
        if (err == 0) $display("PASS: %0d vectors, OPT=%0d OUT_SM=%0d CUT=%0d SEG=%0d MERGE=%0d TOURN=%0d IN_SM=%0d, latency=%0d", nv, OPT, OUT_SM, CUT, SEG, MERGE, TOURN, IN_SM, LAT);
        else          $display("FAIL: %0d / %0d mismatches", err, nv);
        $finish;
    end
endmodule
