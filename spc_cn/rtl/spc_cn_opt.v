// -----------------------------------------------------------------------------
// spc_cn_opt.v
// Hardware-optimized check node, RTL of spc_hw_model.py (bit-exact to the
// golden spc_poc.spc_soft_decode()). N = 29, 5-bit LLRs, OMS, OFFSET = 1.
//
//   1. 2-min search as a compare-merge TREE (29 padded to 32 leaves, 5 levels),
//      '<=' so the left / lower-index operand wins ties (= first occurrence).
//   2. Per-edge select is (j == min1_idx) ? o2 : o1; min1_idx is decoded to
//      one-hot once. No |L_j| > min1 comparators.
//   3. Offset applied once to min1/min2 (o1, o2) before the per-edge mux.
//   4. OUT_SM = 1: output (sign, 4-bit magnitude), the VN adder absorbs the
//      sign. OUT_SM = 0: 5-bit two's complement (drop-in for the baseline).
//   5. No output saturation: |out| <= 15 always.
//
// Pipeline: input and output registered (latency 2). CUT = 1 adds a register
// after tree level 3 (latency 3), for slower corners if needed.
// -----------------------------------------------------------------------------
module spc_cn_opt #(
    parameter N      = 29,
    parameter QW     = 5,
    parameter OFFSET = 1,
    parameter OUT_SM = 0,
    parameter CUT    = 0
) (
    input  wire              clk,
    input  wire [N*QW-1:0]   llr_in,
    output reg  [N*QW-1:0]   extr_out    // OUT_SM: edge j = {sign, mag[3:0]}
);
    localparam IW = 5;          // ceil(log2(29))
    localparam L  = 32;         // leaves (2^IW)

    reg [N*QW-1:0] llr_r;
    always @(posedge clk) llr_r <= llr_in;

    // ---------------- leaves: |LLR| (0..16), sign ----------------------------
    // heap indexing: node n has children 2n (left, lower edges) and 2n+1;
    // leaves are nodes L .. 2L-1, root is node 1.
    wire [QW-1:0] m1 [1:2*L-1];
    wire [QW-1:0] m2 [1:2*L-1];
    wire [IW-1:0] ix [1:2*L-1];
    wire [N-1:0]  sgn;

    genvar i;
    generate
        for (i = 0; i < L; i = i + 1) begin : g_leaf
            localparam [IW-1:0] II = i;
            if (i < N) begin : g_real
                wire [QW-1:0] l = llr_r[i*QW +: QW];
                assign sgn[i]  = l[QW-1];
                assign m1[L+i] = l[QW-1] ? (~l + 1'b1) : l;
            end else begin : g_pad
                assign m1[L+i] = {QW{1'b1}};          // max: never wins (mags <= 16)
            end
            assign m2[L+i] = {QW{1'b1}};
            assign ix[L+i] = II;
        end
    endgenerate

    // ---------------- compare-merge tree -------------------------------------
    // Nodes [2^k, 2^(k+1)) sit k levels below the root; leaves 32..63 merge into
    // 16..31 (level 1), 8..15 (level 2), 4..7 (level 3), 2..3, 1. CUT registers
    // the level-3 outputs (nodes 4..7) and the signs.
    wire [N-1:0] sgn_d;
    generate
        for (i = L - 1; i >= 1; i = i - 1) begin : g_node
            wire [QW-1:0] a1 = m1[2*i],   a2 = m2[2*i];
            wire [QW-1:0] b1 = m1[2*i+1], b2 = m2[2*i+1];
            wire [IW-1:0] ai = ix[2*i],   bi = ix[2*i+1];
            wire          le = (a1 <= b1);
            wire [QW-1:0] c1 = le ? a1 : b1;
            wire [QW-1:0] c2 = le ? ((a2 < b1) ? a2 : b1) : ((b2 < a1) ? b2 : a1);
            wire [IW-1:0] ci = le ? ai : bi;
            if (CUT && i >= 4 && i < 8) begin : g_cut      // after 3 merge levels
                reg [QW-1:0] r1, r2;
                reg [IW-1:0] ri;
                always @(posedge clk) begin r1 <= c1; r2 <= c2; ri <= ci; end
                assign m1[i] = r1; assign m2[i] = r2; assign ix[i] = ri;
            end else begin : g_comb
                assign m1[i] = c1; assign m2[i] = c2; assign ix[i] = ci;
            end
        end
        if (CUT) begin : g_sgn_cut
            reg [N-1:0] q;
            always @(posedge clk) q <= sgn;
            assign sgn_d = q;
        end else begin : g_sgn_pass
            assign sgn_d = sgn;
        end
    endgenerate

    wire [QW-1:0] min1 = m1[1];
    wire [QW-1:0] min2 = m2[1];
    wire [IW-1:0] idx  = ix[1];

    // ---------------- offset once, total sign --------------------------------
    wire [QW-2:0] o1 = (min1 <= OFFSET) ? {(QW-1){1'b0}} : (min1 - OFFSET);   // <= 15
    wire [QW-2:0] o2 = (min2 <= OFFSET) ? {(QW-1){1'b0}} : (min2 - OFFSET);
    wire          ts = ^sgn_d;

    // ---------------- per-edge expand: one-hot select ------------------------
    wire [N*QW-1:0] extr_c;
    genvar j;
    generate
        for (j = 0; j < N; j = j + 1) begin : g_out
            localparam [IW-1:0] JI = j;
            wire          hot = (idx == JI);          // one-hot decode of idx
            wire [QW-2:0] mg  = hot ? o2 : o1;
            wire          s   = ts ^ sgn_d[j];
            if (OUT_SM) begin : g_sm
                assign extr_c[j*QW +: QW] = {s, mg};
            end else begin : g_2c
                assign extr_c[j*QW +: QW] = s ? (~{1'b0, mg} + 1'b1) : {1'b0, mg};
            end
        end
    endgenerate

    always @(posedge clk) extr_out <= extr_c;
endmodule
