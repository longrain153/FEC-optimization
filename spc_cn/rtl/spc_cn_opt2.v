// -----------------------------------------------------------------------------
// spc_cn_opt2.v  -  further bit-exact variants of spc_cn_opt.v (same outputs)
//
//   MERGE = 0 : merge node with 3 comparators (as spc_cn_opt.v)
//   MERGE = 1 : 2 comparators: le = a1 <= b1; m2 = min(winner.m2, loser.m1)
//               (spc_hw_model.merge2)
//   TOURN = 1 : 1-min tree only (1 comparator per node); afterwards
//               min2 = min of the 5 elements that lost directly to the winner,
//               selected with the winner index (spc_hw_model.tournament_2min).
//               MERGE is ignored.
//   IN_SM = 1 : input per edge is {sign, mag[4:0]} (6 bit; magnitude 0..16)
//               from the VN, so the 29 |LLR| units disappear. Interface change.
//   OUT_SM    : as spc_cn_opt.v
//   SYM   = 1 : symmetric input range [-15, 15] (golden: spc_sym_model.py);
//               magnitudes are 4 bit everywhere; with IN_SM the input is
//               {sign, mag[3:0]} = 5 bit per edge (no width increase).
// Input and output registered, latency 2.
// -----------------------------------------------------------------------------
module spc_cn_opt2 #(
    parameter N      = 29,
    parameter QW     = 5,
    parameter OFFSET = 1,
    parameter OUT_SM = 0,
    parameter MERGE  = 1,
    parameter TOURN  = 0,
    parameter IN_SM  = 0,
    parameter SYM    = 0,                        // 1: inputs in [-15, 15] -> 4-bit magnitudes
    parameter MW     = SYM ? QW - 1 : QW,        // magnitude width (|-16| = 16 needs 5)
    parameter QI     = IN_SM ? MW + 1 : QW       // input width per edge
) (
    input  wire              clk,
    input  wire [N*QI-1:0]   llr_in,
    output reg  [N*QW-1:0]   extr_out
);
    localparam IW = 5;
    localparam L  = 32;
    localparam [MW-1:0] MAXV = {MW{1'b1}};

    reg [N*QI-1:0] llr_r;
    always @(posedge clk) llr_r <= llr_in;

    // ---------------- leaves (heap: node n -> children 2n, 2n+1) -------------
    wire [MW-1:0] m1 [1:2*L-1];
    wire [MW-1:0] m2 [1:2*L-1];
    wire [IW-1:0] ix [1:2*L-1];
    wire [N-1:0]  sgn;
    wire [L*MW-1:0] leafv;               // flattened leaf magnitudes (for TOURN)

    genvar i;
    generate
        for (i = 0; i < L; i = i + 1) begin : g_leaf
            localparam [IW-1:0] II = i;
            if (i < N) begin : g_real
                wire [QI-1:0] l = llr_r[i*QI +: QI];
                assign sgn[i] = l[QI-1];
                if (IN_SM) begin : g_sm
                    assign m1[L+i] = l[MW-1:0];
                end else begin : g_2c
                    wire [QW-1:0] ab = l[QW-1] ? (~l + 1'b1) : l;   // SYM: <= 15, fits MW
                    assign m1[L+i] = ab[MW-1:0];
                end
            end else begin : g_pad
                assign m1[L+i] = MAXV;
            end
            assign m2[L+i] = MAXV;
            assign ix[L+i] = II;
            assign leafv[i*MW +: MW] = m1[L+i];
        end

        // ---------------- tree ----------------------------------------------
        for (i = L - 1; i >= 1; i = i - 1) begin : g_node
            wire [MW-1:0] a1 = m1[2*i],   a2 = m2[2*i];
            wire [MW-1:0] b1 = m1[2*i+1], b2 = m2[2*i+1];
            wire          le = (a1 <= b1);
            assign m1[i] = le ? a1 : b1;
            assign ix[i] = le ? ix[2*i] : ix[2*i+1];
            if (TOURN) begin : g_t
                assign m2[i] = MAXV;                       // unused
            end else if (MERGE) begin : g_m2
                wire [MW-1:0] w2 = le ? a2 : b2;
                wire [MW-1:0] l1 = le ? b1 : a1;
                assign m2[i] = (w2 < l1) ? w2 : l1;
            end else begin : g_m3
                assign m2[i] = le ? ((a2 < b1) ? a2 : b1) : ((b2 < a1) ? b2 : a1);
            end
        end
    endgenerate

    wire [MW-1:0] min1 = m1[1];
    wire [IW-1:0] idx  = ix[1];
    wire [MW-1:0] min2;

    generate
        if (TOURN) begin : g_tourn
            // flattened tree levels: level d holds nodes [2^d, 2^(d+1))
            wire [MW-1:0] lose [0:IW-1];
            genvar d, k;
            for (d = 1; d <= IW; d = d + 1) begin : g_lv
                wire [(1<<d)*MW-1:0] lv;
                for (k = 0; k < (1 << d); k = k + 1) begin : g_n
                    assign lv[k*MW +: MW] = m1[(1 << d) + k];
                end
                // sibling of the winner's ancestor at level d
                wire [d-1:0] sel = idx[IW-1 -: d] ^ 1'b1;
                assign lose[d-1] = lv[sel*MW +: MW];
            end
            wire [MW-1:0] t0 = (lose[0] < lose[1]) ? lose[0] : lose[1];
            wire [MW-1:0] t1 = (lose[2] < lose[3]) ? lose[2] : lose[3];
            wire [MW-1:0] t2 = (t0 < t1) ? t0 : t1;
            assign min2 = (t2 < lose[4]) ? t2 : lose[4];
        end else begin : g_tree
            assign min2 = m2[1];
        end
    endgenerate

    // ---------------- offset once, total sign, expand ------------------------
    wire [QW-2:0] o1 = (min1 <= OFFSET) ? {(QW-1){1'b0}} : (min1 - OFFSET);
    wire [QW-2:0] o2 = (min2 <= OFFSET) ? {(QW-1){1'b0}} : (min2 - OFFSET);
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
