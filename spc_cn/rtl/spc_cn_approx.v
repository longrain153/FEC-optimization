// -----------------------------------------------------------------------------
// spc_cn_approx.v  -  NON-bit-exact check node: single-min tracking.
// Golden: spc_approx_model.approx_soft_decode(llr, DELTA)  (NOT spc_poc).
//
//   min1/idx : 1-min compare tree (1 comparator per node, '<=' left wins)
//   min2_hat : min1 + DELTA            (no min2 hardware at all)
//   o1 = ofs(min1), o2 = min(ofs(min1 + DELTA), 15)
//   IN_SM / OUT_SM as in spc_cn_opt2.v.   Latency 2 (in/out registers).
// -----------------------------------------------------------------------------
module spc_cn_approx #(
    parameter N      = 29,
    parameter QW     = 5,
    parameter OFFSET = 1,
    parameter DELTA  = 2,
    parameter OUT_SM = 0,
    parameter IN_SM  = 0,
    parameter QI     = IN_SM ? QW + 1 : QW
) (
    input  wire              clk,
    input  wire [N*QI-1:0]   llr_in,
    output reg  [N*QW-1:0]   extr_out
);
    localparam IW = 5;
    localparam L  = 32;
    localparam [QW-1:0] MAXV = {QW{1'b1}};

    reg [N*QI-1:0] llr_r;
    always @(posedge clk) llr_r <= llr_in;

    wire [QW-1:0] m1 [1:2*L-1];
    wire [IW-1:0] ix [1:2*L-1];
    wire [N-1:0]  sgn;

    genvar i;
    generate
        for (i = 0; i < L; i = i + 1) begin : g_leaf
            localparam [IW-1:0] II = i;
            if (i < N) begin : g_real
                wire [QI-1:0] l = llr_r[i*QI +: QI];
                assign sgn[i] = l[QI-1];
                if (IN_SM) begin : g_sm
                    assign m1[L+i] = l[QW-1:0];
                end else begin : g_2c
                    assign m1[L+i] = l[QW-1] ? (~l + 1'b1) : l;
                end
            end else begin : g_pad
                assign m1[L+i] = MAXV;
            end
            assign ix[L+i] = II;
        end
        for (i = L - 1; i >= 1; i = i - 1) begin : g_node
            wire le = (m1[2*i] <= m1[2*i+1]);
            assign m1[i] = le ? m1[2*i] : m1[2*i+1];
            assign ix[i] = le ? ix[2*i] : ix[2*i+1];
        end
    endgenerate

    wire [QW-1:0] min1 = m1[1];
    wire [IW-1:0] idx  = ix[1];
    wire [QW:0]   m2h  = min1 + DELTA;                         // up to 16 + DELTA
    wire [QW-2:0] o1 = (min1 <= OFFSET) ? {(QW-1){1'b0}} : (min1 - OFFSET);
    wire [QW:0]   o2w = (m2h <= OFFSET) ? {(QW+1){1'b0}} : (m2h - OFFSET);
    wire [QW-2:0] o2 = (o2w > {(QW-1){1'b1}}) ? {(QW-1){1'b1}} : o2w[QW-2:0];
    wire          ts = ^sgn;

    wire [N*QW-1:0] extr_c;
    genvar j;
    generate
        for (j = 0; j < N; j = j + 1) begin : g_out
            localparam [IW-1:0] JI = j;
            wire [QW-2:0] mg = (idx == JI) ? o2 : o1;
            wire          s  = ts ^ sgn[j];
            if (OUT_SM) begin : g_sm
                assign extr_c[j*QW +: QW] = {s, mg};
            end else begin : g_2c
                assign extr_c[j*QW +: QW] = s ? (~{1'b0, mg} + 1'b1) : {1'b0, mg};
            end
        end
    endgenerate

    always @(posedge clk) extr_out <= extr_c;
endmodule
