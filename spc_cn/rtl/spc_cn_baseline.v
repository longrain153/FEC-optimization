// -----------------------------------------------------------------------------
// spc_cn_baseline.v
// Literal RTL translation of the ORIGINAL golden model spc_poc.spc_soft_decode()
// (no hardware optimizations): one LDPC check node, dc = N = 29, 5-bit LLRs,
// offset-min-sum, OFFSET = 1.
//
//   mag/sgn      : |LLR| (5 bit unsigned, |-16| = 16), sign (LLR = 0 positive)
//   2-min search : SEQUENTIAL scan, strict '<', first occurrence wins min1_idx
//   per edge j   : me  = (mag[j] > min1) ? min1 : (j == min1_idx ? min2 : min1)
//                  val = (total_sign ^ sgn[j]) ? -ofs(me) : ofs(me)
//                  out = qu(val)           (saturate to [-16, 15])
//
// Pipelining: input and output are registered. The 29-step scan chain is cut
// every SEG steps (SEG >= N: no internal cut). At each cut the scan state
// (min1, min2, idx) AND the full LLR vector are registered, because the
// baseline output stage still needs every |LLR_j| for the "mag[j] > min1" test.
// Latency = 2 + ceil(N/SEG) - 1 cycles. Throughput: one check node per cycle.
// -----------------------------------------------------------------------------
module spc_cn_baseline #(
    parameter N      = 29,
    parameter QW     = 5,
    parameter OFFSET = 1,
    parameter SEG    = 29
) (
    input  wire              clk,
    input  wire [N*QW-1:0]   llr_in,     // edge j at [j*QW +: QW], two's complement
    output reg  [N*QW-1:0]   extr_out
);
    localparam IW   = 5;                    // ceil(log2(29))
    localparam NSEG = (N + SEG - 1) / SEG;
    localparam signed [QW:0] HI = (1 <<< (QW-1)) - 1;    //  15
    localparam signed [QW:0] LO = -(1 <<< (QW-1));       // -16

    // ---------------- input register + per-segment LLR copies ----------------
    reg  [N*QW-1:0] llr_r;
    always @(posedge clk) llr_r <= llr_in;

    wire [N*QW-1:0] llr_seg [0:NSEG-1];
    assign llr_seg[0] = llr_r;
    genvar s;
    generate
        for (s = 1; s < NSEG; s = s + 1) begin : g_llr_pipe
            reg [N*QW-1:0] q;
            always @(posedge clk) q <= llr_seg[s-1];
            assign llr_seg[s] = q;
        end
    endgenerate

    // ---------------- sequential 2-min scan chain ----------------------------
    // st_*[k] = state entering step k; nx_*[k] = state leaving step k-1
    wire [QW-1:0] st_m1 [0:N];
    wire [QW-1:0] st_m2 [0:N];
    wire [IW-1:0] st_ix [0:N];
    wire [QW-1:0] nx_m1 [1:N];
    wire [QW-1:0] nx_m2 [1:N];
    wire [IW-1:0] nx_ix [1:N];

    assign st_m1[0] = {QW{1'b1}};   // "infinity" (> any magnitude 0..16)
    assign st_m2[0] = {QW{1'b1}};
    assign st_ix[0] = {IW{1'b0}};

    genvar k;
    generate
        for (k = 0; k < N; k = k + 1) begin : g_scan
            localparam [IW-1:0] KI = k;
            wire [QW-1:0] l   = llr_seg[k / SEG][k*QW +: QW];
            wire [QW-1:0] a   = l[QW-1] ? (~l + 1'b1) : l;    // |l|, 0..16
            wire          lt1 = (a < st_m1[k]);
            wire          lt2 = (a < st_m2[k]);
            assign nx_m1[k+1] = lt1 ? a          : st_m1[k];
            assign nx_m2[k+1] = lt1 ? st_m1[k]   : (lt2 ? a : st_m2[k]);
            assign nx_ix[k+1] = lt1 ? KI         : st_ix[k];

            if (((k + 1) % SEG == 0) && (k + 1 < N)) begin : g_cut
                reg [QW-1:0] m1q, m2q;
                reg [IW-1:0] ixq;
                always @(posedge clk) begin
                    m1q <= nx_m1[k+1];
                    m2q <= nx_m2[k+1];
                    ixq <= nx_ix[k+1];
                end
                assign st_m1[k+1] = m1q;
                assign st_m2[k+1] = m2q;
                assign st_ix[k+1] = ixq;
            end else begin : g_pass
                assign st_m1[k+1] = nx_m1[k+1];
                assign st_m2[k+1] = nx_m2[k+1];
                assign st_ix[k+1] = nx_ix[k+1];
            end
        end
    endgenerate

    wire [QW-1:0] min1     = st_m1[N];
    wire [QW-1:0] min2     = st_m2[N];
    wire [IW-1:0] min1_idx = st_ix[N];
    wire [N*QW-1:0] llr_o  = llr_seg[NSEG-1];

    // ---------------- total sign ---------------------------------------------
    reg total_sign;
    integer t;
    always @(*) begin
        total_sign = 1'b0;
        for (t = 0; t < N; t = t + 1)
            total_sign = total_sign ^ llr_o[t*QW + QW-1];
    end

    // ---------------- per-edge output ----------------------------------------
    wire [N*QW-1:0] extr_c;
    genvar j;
    generate
        for (j = 0; j < N; j = j + 1) begin : g_out
            localparam [IW-1:0] JI = j;
            wire [QW-1:0] l   = llr_o[j*QW +: QW];
            wire          sg  = l[QW-1];
            wire [QW-1:0] a   = sg ? (~l + 1'b1) : l;
            wire [QW-1:0] me  = (a > min1)                 ? min1 :
                                (min1_idx == JI)           ? min2 : min1;
            wire [QW-1:0] of  = (me <= OFFSET) ? {QW{1'b0}} : (me - OFFSET);
            wire          se  = total_sign ^ sg;
            wire signed [QW:0] v = se ? -$signed({1'b0, of}) : $signed({1'b0, of});
            // qu(): saturate to [-2^(QW-1), 2^(QW-1)-1]
            assign extr_c[j*QW +: QW] = (v > HI) ? HI[QW-1:0] :
                                        (v < LO) ? LO[QW-1:0] : v[QW-1:0];
        end
    endgenerate

    always @(posedge clk) extr_out <= extr_c;
endmodule
