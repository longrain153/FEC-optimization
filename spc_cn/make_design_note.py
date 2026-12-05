from reportlab.lib.pagesizes import letter
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Preformatted,
                                Table, TableStyle, KeepTogether)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch

import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SPC_CN_Hardware_Optimizations.pdf")
ss = getSampleStyleSheet()
body = ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica", fontSize=10.5, leading=14.5, spaceAfter=6)
h1 = ParagraphStyle("h1", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13.5, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#1f3a5f"), keepWithNext=1)
h2 = ParagraphStyle("h2", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=11, spaceBefore=8, spaceAfter=4)
title = ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=4)
sub = ParagraphStyle("s", parent=body, textColor=colors.HexColor("#555555"), fontSize=10)
code = ParagraphStyle("c", fontName="Courier", fontSize=8.8, leading=11.2, backColor=colors.HexColor("#f4f5f7"),
                      borderColor=colors.HexColor("#d9dce1"), borderWidth=0.5, borderPadding=6,
                      leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10)
bullet = ParagraphStyle("bl", parent=body, leftIndent=16, bulletIndent=4, spaceAfter=3)
cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=11.5, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)

P = lambda t: Paragraph(t, body)
B = lambda t: Paragraph(t, bullet, bulletText="•")
C = lambda t: KeepTogether([Preformatted(t.strip("\n"), code)])
def T(rows, widths):
    data = [[Paragraph(c, cellb if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1f3a5f")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f6f9")]),
        ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#c8ccd2")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    return KeepTogether([t])

s = []
s += [Paragraph("Hardware-Friendly Optimizations for the SPC Check-Node Decoder", title),
      Paragraph("Design note for <font face='Courier'>spc_soft_decode</font> in <font face='Courier'>spc_poc.py</font> "
                "(software mirror of <font face='Courier'>spc_dec.sv</font>) &middot; Yun Long &middot; 4 December 2026", sub),
      Spacer(1, 8)]

s += [Paragraph("1. Summary", h1),
      P("Five changes to <font face='Courier'>spc_soft_decode</font> shorten the critical path of the check-node (CN) "
        "update from 29 serial compare stages to 5 merge levels, and remove roughly 115 per-edge arithmetic units "
        "(comparators, subtractors, saturators). All five keep the outputs <b>bit-exact</b> to the original model."),
      P("The baseline is the offset-min-sum (OMS) CN kernel: N = 29 edges (check degree d<sub>c</sub> = 29), "
        "5-bit signed LLRs in [-16, 15], OFFSET = 1. The optimized model was compared against the original on "
        "300,000 random input vectors, including tie-heavy and saturated cases, with zero mismatches."),
      P("Two further options change numerical behaviour and need a full LDPC BER/FER evaluation before adoption: "
        "symmetric quantization to [-15, 15], and approximate 2-min search.")]

s += [Paragraph("2. Baseline algorithm", h1),
      P("For each edge j, the CN output approximates the tanh rule with the min-sum rule plus an offset correction:"),
      C("L_ext[j] = ( XOR_{i != j} s_i ) * max( min_{i != j} |L_i| - OFFSET, 0 )"),
      P("The baseline computes this in four steps:"),
      B("Split each LLR into sign and magnitude."),
      B("XOR all signs into <font face='Courier'>total_sign</font>."),
      B("Scan the 29 magnitudes sequentially to find <font face='Courier'>min1</font>, <font face='Courier'>min2</font> "
        "and <font face='Courier'>min1_idx</font> (first occurrence wins ties)."),
      B("Per edge: compare <font face='Courier'>mag[j] &gt; min1</font>, check <font face='Courier'>j == min1_idx</font>, "
        "select min1 or min2, subtract the offset, negate if <font face='Courier'>total_sign ^ sgn[j]</font>, then saturate."),
      P("Mapped literally to hardware, step 3 becomes a 29-stage serial comparator chain, and step 4 instantiates, "
        "per edge, one magnitude comparator, one equality check, one subtractor with clamp, one negator and one saturator.")]

s += [Paragraph("3. Optimization 1: tree-based 2-min search", h1),
      P("The sequential scan is replaced by a binary compare-merge tree. Each node merges two partial results "
        "<font face='Courier'>(m1, m2, idx)</font> into one. For 29 inputs the tree has "
        "ceil(log<sub>2</sub> 29) = 5 levels (29 &rarr; 15 &rarr; 8 &rarr; 4 &rarr; 2 &rarr; 1)."),
      C('''
def merge(a, b):
    a1, a2, ai = a
    b1, b2, bi = b
    if a1 <= b1:                       # left (lower index) wins ties
        return (a1, min(a2, b1), ai)
    else:
        return (b1, min(b2, a1), bi)
'''),
      P("<b>Tie-break.</b> The comparison must be <font face='Courier'>&lt;=</font>, so that the left operand "
        "(the lower edge index) wins on equal magnitudes. This reproduces the baseline's first-occurrence rule exactly. "
        "Using <font face='Courier'>&lt;</font> would select the later index on ties and break bit-exactness of "
        "<font face='Courier'>min1_idx</font>; the min1 and min2 values themselves are unaffected."),
      P("<b>Merge-node RTL sketch:</b>"),
      C('''
always_comb begin
  if (a_m1 <= b_m1) begin
    o_m1  = a_m1;  o_idx = a_idx;
    o_m2  = (a_m2 <= b_m1) ? a_m2 : b_m1;
  end else begin
    o_m1  = b_m1;  o_idx = b_idx;
    o_m2  = (b_m2 <= a_m1) ? b_m2 : a_m1;
  end
end
'''),
      P("<b>Cost.</b> Leaf nodes have m2 = infinity, so they need a single comparator (m1 = min, m2 = max). "
        "Inner nodes need 2 comparators if the m2 comparison follows the m1 mux, or 3 if both m2 candidates are "
        "compared in parallel to save one comparator delay. Padding to 32 inputs with the maximum magnitude gives a "
        "regular tree that is easy to pipeline at level boundaries."),
      P("<b>Sign path.</b> <font face='Courier'>total_sign</font> uses a 5-level XOR tree that runs in parallel with the 2-min tree.")]

s += [Paragraph("4. Optimization 2: remove per-edge magnitude comparators", h1),
      P("In the baseline, the per-edge select has three branches, and the first one "
        "(<font face='Courier'>mag[j] &gt; min1</font>) is redundant: if the magnitude of edge j exceeds min1, then j "
        "cannot be <font face='Courier'>min1_idx</font>, and the second test already covers that. The select reduces to:"),
      C("me = min2 if j == min1_idx else min1"),
      P("This removes 29 five-bit magnitude comparators. Each edge keeps only a 2:1 multiplexer."),
      P("<b>One-hot index.</b> Decoding <font face='Courier'>min1_idx</font> once into a 29-bit one-hot vector turns "
        "each edge's select into a single wire, replacing 29 five-bit equality comparators with one 5-to-29 decoder. "
        "For CN-state storage the binary 5-bit index stays the compact form; decode it on read.")]

s += [Paragraph("5. Optimization 3: apply the offset once", h1),
      P("The offset is applied only to min1 or min2, so it can be computed before the per-edge multiplexer instead of after it:"),
      C('''
o1 = max(min1 - OFFSET, 0)
o2 = max(min2 - OFFSET, 0)
# per edge: m = o2 if j == min1_idx else o1
'''),
      P("This cuts 29 subtract-and-clamp units to 2. It is exactly equivalent because a multiplexer commutes with "
        "any function applied to its inputs. As a further step, <font face='Courier'>o1</font> and "
        "<font face='Courier'>o2</font> can be stored directly in the compressed CN state, so the variable-node (VN) "
        "side never repeats the offset.")]

s += [Paragraph("6. Optimization 4: sign-magnitude output", h1),
      P("Negating in two's complement (<font face='Courier'>~x + 1</font>) costs one incrementer per edge. "
        "Instead, the CN can output (sign, magnitude) pairs and let the VN adder absorb the sign as an add/subtract: "
        "<font face='Courier'>APP = chan +/- mag</font>. This moves 29 negators out of the CN at no extra cost in the "
        "VN, where an adder already exists. The numbers stay bit-exact; only the interface changes."),
      P("A one's-complement shortcut (<font face='Courier'>~x</font> only) is cheaper still but has a 1-LSB error "
        "and is <b>not</b> bit-exact.")]

s += [Paragraph("7. Optimization 5: remove redundant saturation", h1),
      B("<b>Extrinsic saturation.</b> The output magnitude is ofs(.) &lt;= 15, which always fits in [-16, 15]. "
        "The final <font face='Courier'>qu(val)</font> never triggers and can be removed (29 saturators)."),
      B("<b>APP saturation for the hard decision.</b> Saturation never changes the sign, so "
        "<font face='Courier'>qu(c + e) &lt; 0</font> is equivalent to <font face='Courier'>c + e &lt; 0</font>. "
        "When only the hard decision is needed, take the MSB of the 6-bit sum and drop the saturator (29 more). "
        "Keep the saturator only where the APP is written back to memory for the next iteration.")]

s += [Paragraph("8. Bit-width caveat: |-16| = 16", h1),
      P("The input alphabet [-16, 15] is asymmetric, so <font face='Courier'>abs(-16) = 16</font> needs a 5-bit "
        "unsigned magnitude; 4 bits cannot hold it. The value can reach the output: with 28 inputs at -16 and one "
        "at 5, min2 = 16 and the min1 edge receives ofs(16) = 15."),
      T([["Option", "Benefit", "Cost"],
         ["Keep 5-bit internal magnitudes", "Bit-exact", "Every comparator and the stored min1/min2 are 1 bit wider"],
         ["Clamp inputs to symmetric [-15, 15]", "4-bit magnitudes through the whole data path",
          "Not bit-exact; impact is usually negligible but must be measured"]],
        [2.0*inch, 2.2*inch, 2.6*inch]),
      Spacer(1, 6),
      P("Symmetric quantization is the common choice in LDPC hardware. The golden model must follow whichever option "
        "<font face='Courier'>spc_dec.sv</font> implements.")]

s += [Paragraph("9. Optional non-bit-exact approximations", h1),
      P("If area is still tight, two standard approximations reduce the 2-min logic further. Both change decoder "
        "behaviour, and a single-SPC simulation cannot show their effect; evaluate them on full LDPC BER/FER curves."),
      B("<b>Single-min approximation.</b> Track only min1 and replace min2 with min1 + delta (a fixed correction). "
        "This roughly halves the comparators but has a measurable performance loss."),
      B("<b>Approximate 2-min.</b> Propagate only m1 in the lower tree levels and track m2 only near the root. "
        "This saves some comparators, at the cost of occasionally overestimating min2.")]

s += [Paragraph("10. Verification", h1),
      P("The optimized decoder was written as a Python reference model (Appendix A) and compared element by element "
        "with the original <font face='Courier'>spc_soft_decode</font>, imported unchanged from "
        "<font face='Courier'>spc_poc.py</font>."),
      T([["Test set", "Vectors", "Purpose"],
         ["Uniform random in [-16, 15]", "100,000", "General coverage"],
         ["Values from {-16, -2, -1, 0, 1, 2, 15}", "100,000", "Dense ties, zeros and saturated inputs"],
         ["Uniform random in [-3, 3]", "100,000", "Small magnitudes where the offset clamps to 0"]],
        [2.6*inch, 1.0*inch, 3.2*inch]),
      Spacer(1, 6),
      P("Result: <b>0 mismatches in 300,000 vectors</b>. The same run also confirmed, on every vector and edge, that "
        "the hard decision with and without APP saturation is identical."),
      P("For RTL co-simulation, the two points most likely to cause mismatches are the tie-break rule "
        "(first versus last occurrence) and the sign convention for LLR = 0 (treated as positive here).")]

s += [Paragraph("11. Summary and recommendations", h1),
      T([["Optimization", "Saving (N = 29)", "Bit-exact"],
         ["Tree 2-min, <font face='Courier'>&lt;=</font> tie-break", "Critical path 29 serial stages &rarr; 5 merge levels", "Yes"],
         ["Drop <font face='Courier'>mag[j] &gt; min1</font> compare", "29 magnitude comparators", "Yes"],
         ["One-hot min1_idx", "29 equality comparators &rarr; 1 decoder", "Yes"],
         ["Offset before mux", "29 &rarr; 2 subtract-and-clamp units", "Yes"],
         ["Remove extrinsic / decision-path saturation", "29 + 29 saturators", "Yes"],
         ["Sign-magnitude CN output", "29 negators (moved into VN add/sub)", "Yes (interface change)"],
         ["Symmetric quantization [-15, 15]", "1 bit across the data path", "No: evaluate"],
         ["Single-min / approximate 2-min", "About half the 2-min comparators", "No: evaluate"]],
        [2.5*inch, 2.9*inch, 1.4*inch]),
      Spacer(1, 6),
      P("Recommendation: adopt the six bit-exact items directly. Decide the quantization option jointly with the RTL "
        "owner, and treat the approximate 2-min variants as a separate study driven by full LDPC simulations.")]

appendix = C('''
BIG = 1 << 30

def tree_2min(mag):
    nodes = [(m, BIG, i) for i, m in enumerate(mag)]
    while len(nodes) > 1:
        nxt = [merge(nodes[k], nodes[k + 1])
               for k in range(0, len(nodes) - 1, 2)]
        if len(nodes) % 2:
            nxt.append(nodes[-1])        # odd node passes through
        nodes = nxt
    return nodes[0]                      # (min1, min2, min1_idx)

def hw_decode(llr):
    mag = [abs(x) for x in llr]
    sgn = [1 if x < 0 else 0 for x in llr]
    ts = 0
    for s in sgn:
        ts ^= s                          # XOR tree in hardware
    m1, m2, idx = tree_2min(mag)
    o1 = max(m1 - OFFSET, 0)             # offset applied twice in total
    o2 = max(m2 - OFFSET, 0)
    out = []
    for j in range(len(llr)):
        m = o2 if j == idx else o1       # one 2:1 mux per edge
        out.append(-m if (ts ^ sgn[j]) else m)
    return out                           # no final saturation needed
''')
s += [KeepTogether([Paragraph("Appendix A. Optimized reference model", h1),
      P("Uses <font face='Courier'>merge()</font> from Section 3 and <font face='Courier'>OFFSET</font> from "
        "<font face='Courier'>spc_poc.py</font>."), appendix])]

def footer(cv, doc):
    cv.saveState(); cv.setFont("Helvetica", 8); cv.setFillColor(colors.grey)
    cv.drawString(0.9*inch, 0.55*inch, "SPC check-node decoder: hardware-friendly optimizations")
    cv.drawRightString(letter[0]-0.9*inch, 0.55*inch, f"Page {doc.page}")
    cv.restoreState()

doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=0.9*inch, rightMargin=0.9*inch,
                        topMargin=0.8*inch, bottomMargin=0.8*inch,
                        title="Hardware-Friendly Optimizations for the SPC Check-Node Decoder", author="Yun Long")
doc.build(s, onFirstPage=footer, onLaterPages=footer)
print(OUT)
