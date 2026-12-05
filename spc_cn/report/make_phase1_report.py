#!/usr/bin/env python3
"""Phase-1 report (PDF, simple English): SPC check-node hardware optimization.
Run make_figures.py first.  Output: report/SPC_CN_Phase1_Report.pdf"""
import os
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_figures import summary  # noqa: E402

OUT = os.path.join(HERE, "SPC_CN_Phase1_Report.pdf")
FIG = os.path.join(HERE, "fig")
NAVY = colors.HexColor("#1f3a5f")

ss = getSampleStyleSheet()
body = ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica", fontSize=10.2, leading=14.2, spaceAfter=6)
small = ParagraphStyle("sm", parent=body, fontSize=8.6, leading=11.5, textColor=colors.HexColor("#555555"))
cap = ParagraphStyle("cap", parent=small, alignment=1, spaceBefore=2, spaceAfter=10)
h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, leading=19,
                    spaceBefore=6, spaceAfter=8, textColor=NAVY, keepWithNext=1)
h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15,
                    spaceBefore=10, spaceAfter=5, textColor=NAVY, keepWithNext=1)
title = ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, leading=25, textColor=NAVY)
bullet = ParagraphStyle("bl", parent=body, leftIndent=14, bulletIndent=3, spaceAfter=3)
cell = ParagraphStyle("cell", parent=body, fontSize=8.8, leading=11.2, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
keybox = ParagraphStyle("key", parent=body, backColor=colors.HexColor("#eef4fb"), borderColor=colors.HexColor("#c4d7ee"),
                        borderWidth=0.6, borderPadding=7, spaceBefore=6, spaceAfter=12, leftIndent=4, rightIndent=4)

P = lambda t: Paragraph(t, body)
B = lambda t: Paragraph(t, bullet, bulletText="•")
K = lambda t: Paragraph(t, keybox)
import matplotlib as _mpl
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
pdfmetrics.registerFont(TTFont("DejaVu", os.path.join(os.path.dirname(_mpl.__file__), "mpl-data/fonts/ttf/DejaVuSans.ttf")))
D = "<font face='DejaVu'>\u03b4</font>"          # delta glyph


def fig(name, width_mm, caption):
    from reportlab.lib.utils import ImageReader
    path = os.path.join(FIG, name)
    iw, ih = ImageReader(path).getSize()
    w = width_mm * mm
    return KeepTogether([Image(path, width=w, height=w * ih / iw), Paragraph(caption, cap)])


def table(rows, widths, hl_rows=()):
    data = [[Paragraph(str(c), cellb if i == 0 else cell) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f9")]),
          ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8ccd2")),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
    for r in hl_rows:
        st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#e3efe9")))
    t.setStyle(TableStyle(st))
    return KeepTogether([t, Spacer(1, 8)])


def pct(a, b):
    return f"{(b - a) / a * 100:+.0f}%".replace("+", "+").replace("-", "-")


def footer(canv, doc):
    canv.saveState()
    canv.setFont("Helvetica", 8)
    canv.setFillColor(colors.HexColor("#888888"))
    canv.drawString(18 * mm, 10 * mm, "SPC check-node decoder - phase 1 report")
    canv.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canv.restoreState()


def main():
    b = summary("asap7_seg10")
    m3 = summary("asap7_o2_m3")
    m2 = summary("asap7_o2_m2")
    t = summary("asap7_o2_tn")
    osm = summary("asap7_o2_tn_osm")
    ism = summary("asap7_o2_tn_insm")
    io = summary("asap7_o2_tn_insm_osm")
    d2 = summary("asap7_ap_d2")
    d3 = summary("asap7_ap_d3")
    d2io = summary("asap7_ap_d2_io")
    sy = summary("asap7_o2_tn_sym")
    syio = summary("asap7_o2_tn_sym_io")
    N = 36

    def tot_ge(s):
        return f"{s['ge'] * N / 1000:.0f} k"

    def tot_p(s):
        return f"{s['pmin'] * N:.1f} - {s['pmax'] * N:.1f}"

    s = []
    # ------------------------------------------------------------------ title
    s += [Spacer(1, 30 * mm),
          Paragraph("SPC Check-Node Decoder:<br/>Hardware Optimization, Phase 1 Report", title),
          Spacer(1, 6 * mm),
          Paragraph("Baseline RTL, an optimized RTL with the same interface, and three more options, "
                    "each with gate count, power and timing at 7 nm.", body),
          Spacer(1, 4 * mm),
          Paragraph("Date: 2026-12-05", small),
          Spacer(1, 10 * mm)]
    s.append(K(
        "<b>Key results (ASAP7 7 nm, 330 MHz, 1024 LLRs per clock = 36 check nodes)</b><br/>"
        f"• Baseline (original algorithm): <b>{tot_ge(b)} gates, {tot_p(b)} mW</b> for all 36 check nodes.<br/>"
        f"• Tournament version, same interface, bit-exact: <b>{tot_ge(t)} gates, {tot_p(t)} mW</b> "
        f"({pct(b['area'], t['area'])} area, {pct(b['p4'], t['p4'])} power). No pipeline needed.<br/>"
        f"• Change the message format to sign-magnitude: {pct(b['area'], io['area'])} area, "
        f"{pct(b['p4'], io['p4'])} power (bit-exact, but the VN must change too).<br/>"
        f"• Approximate min2 ({D} = 2): {pct(b['area'], d2['area'])} area, {pct(b['p4'], d2['p4'])} power, "
        "but <b>not</b> bit-exact; its cost in the full LDPC decoder is still unknown.<br/>"
        f"• Symmetric quantization [-15, 15]: only about 4% smaller by itself, but it keeps sign-magnitude "
        "messages at 5 bits."))
    s.append(Paragraph("All numbers are pre-layout estimates from open tools (Yosys, ASAP7 predictive library, "
                       "in-house timing and power scripts). Use them to compare options, not as sign-off values.",
                       small))
    s.append(PageBreak())

    # ------------------------------------------------------------------ 1 goal
    s.append(Paragraph("1. Goal of this work", h1))
    s.append(P("The LDPC decoder spends much of its area and power in the <b>check node (CN)</b>. "
               "Each CN takes 29 soft inputs (LLRs, 5 bits each) and sends back 29 soft outputs. "
               "We want the cheapest CN hardware that still gives the right answer."))
    s.append(P("The starting point is the Python model <font face='Courier'>spc_poc.py</font>. "
               "It simulates one CN as a length-29 single parity check (SPC) code with an offset min-sum "
               "decoder (offset = 1). In this phase we:"))
    for x in ["wrote RTL for the original algorithm (the <b>baseline</b>) and measured its gates, power and timing;",
              "wrote an <b>optimized RTL</b> with the same inputs and outputs, and the same results bit for bit;",
              "measured three more options that need a decision from the system or RTL team."]:
        s.append(B(x))
    s.append(fig("fig1_system.png", 165, "Figure 1. System view: 1024 LLRs per clock feed 36 check nodes."))
    s.append(Paragraph("Target and method", h2))
    s.append(table([
        ["Item", "Value"],
        ["Throughput", "1024 LLRs per clock at 330 MHz = 337.9 GBd. With BPSK, 1 symbol = 1 bit = 1 LLR."],
        ["Number of CNs", "1024 / 29 = 35.3, so 36 CN instances (1044 input slots)."],
        ["Library", "ASAP7 7 nm predictive library, RVT cells, 0.7 V."],
        ["Timing check", "Slow (SS) corner, 3.03 ns clock, 10% clock margin (0.303 ns)."],
        ["Power check", "Typical (TT) corner, gate-level simulation with real LLR inputs "
                        "(AWGN channel at 2, 4, 6 dB, plus uniform random)."],
        ["Correctness", "Every RTL: 120,008 test vectors vs. the Python model, 0 errors. "
                        "Every netlist after synthesis: about 4,000 vectors, 0 errors."],
        ["Gate count", "1 GE = area of the smallest 2-input NAND (0.0583 um<super>2</super>)."],
    ], [32, 140]))
    s.append(PageBreak())

    # ------------------------------------------------------------------ 2 baseline
    s.append(Paragraph("2. Baseline: the original algorithm in RTL", h1))
    s.append(P("The baseline RTL (<font face='Courier'>rtl/spc_cn_baseline.v</font>) follows "
               "<font face='Courier'>spc_soft_decode()</font> line by line:"))
    for x in ["Take |LLR| and the sign of each of the 29 inputs.",
              "Find the two smallest magnitudes (min1, min2) and the position of min1 (idx) with a "
              "<b>serial scan</b>: 29 compare-and-update steps, one after another.",
              "For each output j: if |L<sub>j</sub>| &gt; min1 use min1, else if j = idx use min2, else use min1. "
              "Subtract the offset (not below 0), set the sign (XOR of all other signs), negate if needed, "
              "and saturate to 5 bits."]:
        s.append(B(x))
    s.append(fig("fig2_baseline.png", 172, "Figure 2. Baseline block diagram. Blue bars are pipeline registers."))
    s.append(P("<b>The serial scan is too slow.</b> The 29 steps take 4.4 ns, but one clock is only 3.03 ns. "
               "So the chain must be cut by registers. With two cuts (3 segments) it just meets timing at the slow "
               "corner. Each cut must also store a copy of <b>all 29 inputs (145 bits)</b>, because the output stage "
               "still needs every |LLR<sub>j</sub>|. This more than doubles the number of flip-flops."))
    s.append(table([
        ["Baseline, 7 nm, 330 MHz", "Per CN", "All 36 CNs"],
        ["Gates", f"{b['ge']:,.0f} GE ({b['area']:.0f} um<super>2</super>)", f"{tot_ge(b)} GE"],
        ["Flip-flops", f"{b['ff']} (input 145 + output 145 + pipeline 319)", f"{b['ff'] * N:,}"],
        ["Power (uniform ... AWGN 6 dB)", f"{b['pmin']:.3f} - {b['pmax']:.3f} mW", f"{tot_p(b)} mW"],
        ["Timing, SS corner", f"slack {b['wns']:+.3f} ns (just passes)", ""],
        ["Latency", "4 clocks", ""],
    ], [52, 70, 50]))
    s.append(P(f"In the baseline, flip-flops are {b['ff'] * 0.2916 / b['area'] * 100:.0f}% of the area, and clock plus "
               f"flip-flop power is {(b['clk'] + b['seq']) / b['p4'] * 100:.0f}% of the total (4 dB input)."))
    s.append(PageBreak())

    # ------------------------------------------------------------------ 3 tournament
    s.append(Paragraph("3. Optimized design: tournament check node (same interface)", h1))
    s.append(P("The optimized RTL (<font face='Courier'>rtl/spc_cn_opt2.v</font>, MERGE=1, TOURN=1) has the "
               "<b>same inputs and outputs</b> as the baseline (5-bit two's complement) and gives the "
               "<b>same result bit for bit</b>. It can replace the baseline directly."))
    s.append(fig("fig3_tournament.png", 172, "Figure 3. Tournament check node. Green blocks changed from the baseline."))
    s.append(Paragraph("What changed, and why it is still exact", h2))
    s.append(table([
        ["#", "Change", "Why the result does not change", "Saving"],
        ["1", "Serial scan -> <b>tree</b> of compare nodes (5 levels). On a tie the left (lower index) wins.",
         "Same min1 and min2 values. Left-wins gives the same idx as 'first index wins'.",
         "29 serial steps -> 5 levels. No pipeline cuts, so 319 flip-flops are gone."],
        ["2", "The tree only finds <b>min1</b> (1 comparator per node). min2 = smallest of the 5 values that "
              "lost <b>directly</b> to the winner.",
         "Tournament rule: the 2nd smallest value always loses directly to the winner (Figure 4). This includes "
         "a tie with min1.",
         "About 52 -> 32 comparators."],
        ["3", "Output select is just (j == idx) ? min2 : min1. idx is decoded to one-hot once.",
         "If j is not idx, then |L<sub>j</sub>| &gt;= min1 and min-except-j = min1. The |L<sub>j</sub>| &gt; min1 "
         "test is not needed.",
         "29 magnitude comparators removed."],
        ["4", "Offset applied once to min1 and once to min2, before the select.",
         "The offset does not depend on j.", "29 offset units -> 2."],
        ["5", "No output saturation.", "|output| is at most 15, so it always fits in 5 bits.", "29 saturators removed."],
    ], [7, 52, 64, 49]))
    s.append(fig("fig4_tourn_example.png", 150,
                 "Figure 4. Tournament example with 8 inputs. The winner is 2. The values that lost directly to it "
                 "are 8, 4 and 3. Their minimum, 3, is the true second-smallest value."))
    s.append(Paragraph("Gains", h2))
    s.append(fig("fig5_bars_main.png", 165,
                 "Figure 5. Gates and power per CN. 'Tree 2-min' is the first step (change 1 only, 3 comparators "
                 "per node); the tournament adds change 2."))
    s.append(table([
        ["7 nm, 330 MHz", "Baseline", "Tournament", "Change"],
        ["Gates per CN", f"{b['ge']:,.0f} GE", f"{t['ge']:,.0f} GE", pct(b['area'], t['area'])],
        ["Gates, 36 CNs", tot_ge(b), tot_ge(t), ""],
        ["Flip-flops per CN", str(b['ff']), str(t['ff']), pct(b['ff'], t['ff'])],
        ["Power per CN, 4 dB input", f"{b['p4']:.3f} mW", f"{t['p4']:.3f} mW", pct(b['p4'], t['p4'])],
        ["Power, 36 CNs (all inputs)", f"{tot_p(b)} mW", f"{tot_p(t)} mW", ""],
        ["Timing slack, SS corner", f"{b['wns']:+.3f} ns", f"{t['wns']:+.3f} ns", "no pipeline needed"],
        ["Latency", "4 clocks", "2 clocks", "-2"],
    ], [52, 40, 40, 40], hl_rows=(1, 4)))
    ffs = (b['ff'] - t['ff']) * 0.2916
    s.append(P(f"Of the area saved, {ffs / (b['area'] - t['area']) * 100:.0f}% comes from removing the pipeline "
               f"flip-flops and {100 - ffs / (b['area'] - t['area']) * 100:.0f}% from simpler logic. A middle option is the tree with 2 comparators per node ({pct(b['area'], m2['area'])} area, "
               f"slack {m2['wns']:+.2f} ns), if more timing margin is wanted after layout. "
               f"The first tree step alone gives {pct(b['area'], m3['area'])} area with slack {m3['wns']:+.2f} ns."))
    s.append(PageBreak())

    # ------------------------------------------------------------------ 4 other options
    s.append(Paragraph("4. Other optimization options", h1))
    s.append(P("The options below save more, but each needs a decision outside the CN: a new message format, "
               "a small loss of accuracy, or a new quantizer. Figure 10 compares all of them."))
    s.append(fig("fig10_summary.png", 165, "Figure 10. All options vs. the baseline (area and power per CN, 4 dB input)."))

    # 4.1
    s.append(Paragraph("4.1 Change the interface: sign-magnitude messages (bit-exact)", h2))
    s.append(P("<b>Idea.</b> The CN works on magnitudes and signs. Today the VN sends a two's complement value, so "
               "the CN first turns it into a magnitude (29 |x| units). At the end, the CN turns its output back into "
               "two's complement (29 negators). If the messages are <b>sign + magnitude</b>, both steps disappear "
               "from the CN. The VN then uses an add/subtract unit instead of an adder: the sign picks add or "
               "subtract."))
    s.append(fig("fig6_interface.png", 165, "Figure 6. Today vs. sign-magnitude messages."))
    s.append(table([
        ["Tournament CN, 7 nm", "Input width", "Gates per CN", "Area vs. tournament", "Power 4 dB", "Slack SS"],
        ["Two's complement in/out (Section 3)", "5 bit", f"{t['ge']:,.0f}", "-", f"{t['p4']:.3f} mW", f"{t['wns']:+.2f} ns"],
        ["Sign-magnitude output only", "5 bit", f"{osm['ge']:,.0f}", pct(t['area'], osm['area']), f"{osm['p4']:.3f} mW", f"{osm['wns']:+.2f} ns"],
        ["Sign-magnitude input only", "6 bit", f"{ism['ge']:,.0f}", pct(t['area'], ism['area']), f"{ism['p4']:.3f} mW", f"{ism['wns']:+.2f} ns"],
        ["Sign-magnitude in and out", "6 bit", f"{io['ge']:,.0f}", pct(t['area'], io['area']), f"{io['p4']:.3f} mW", f"{io['wns']:+.2f} ns"],
    ], [52, 20, 24, 28, 24, 24], hl_rows=(4,)))
    s.append(P(f"<b>Gain.</b> With sign-magnitude in and out: {pct(t['area'], io['area'])} area and "
               f"{pct(t['p4'], io['p4'])} power vs. the tournament CN; {pct(b['area'], io['area'])} and "
               f"{pct(b['p4'], io['p4'])} vs. the baseline. For 36 CNs: {tot_ge(io)} gates, {tot_p(io)} mW."))
    s.append(P("<b>Cost.</b> (1) The negation is not gone, it moves to the VN adder, so the real net gain must be "
               "checked with the VN. (2) Because |-16| = 16, the input magnitude needs 5 bits, so each message grows "
               "from 5 to 6 bits (also in memory). Section 4.3 removes this cost."))

    # 4.2
    s.append(Paragraph(f"4.2 Approximate min2: min2 = min1 + {D} (not bit-exact)", h2))
    s.append(P(f"<b>Idea.</b> Do not compute min2 at all. Use min2 = min1 + {D}. Only the tree for min1 and one small "
               f"adder remain; the loser select and the min-of-5 are removed. Only one output of the 29 (the edge "
               f"that holds min1) can differ from the exact decoder."))
    s.append(fig("fig7_delta.png", 168, f"Figure 7. Approximate min2 (min1 + {D})."))
    s.append(table([
        ["7 nm, same interface", "Gates per CN", "Area", "Power 4 dB", "Slack SS", "36 CNs"],
        ["Tournament (exact)", f"{t['ge']:,.0f}", "-", f"{t['p4']:.3f} mW", f"{t['wns']:+.2f} ns", f"{tot_ge(t)}, {tot_p(t)} mW"],
        [f"Approximate, {D} = 2", f"{d2['ge']:,.0f}", pct(t['area'], d2['area']), f"{d2['p4']:.3f} mW", f"{d2['wns']:+.2f} ns", f"{tot_ge(d2)}, {tot_p(d2)} mW"],
        [f"Approximate, {D} = 3", f"{d3['ge']:,.0f}", pct(t['area'], d3['area']), f"{d3['p4']:.3f} mW", f"{d3['wns']:+.2f} ns", "-"],
        [f"{D} = 2 + sign-magnitude in/out", f"{d2io['ge']:,.0f}", pct(t['area'], d2io['area']), f"{d2io['p4']:.3f} mW", f"{d2io['wns']:+.2f} ns", f"{tot_ge(d2io)}, {tot_p(d2io)} mW"],
    ], [44, 22, 18, 24, 22, 42], hl_rows=(2,)))
    s.append(P(f"<b>Gain.</b> {pct(t['area'], d2['area'])} area and {pct(t['p4'], d2['p4'])} power vs. the tournament CN "
               f"({pct(b['area'], d2['area'])} and {pct(b['p4'], d2['p4'])} vs. the baseline), and much more timing "
               f"margin. The value of {D} does not change the area, so {D} can be chosen only for accuracy."))
    s.append(fig("fig8_delta_ber.png", 160,
                 f"Figure 8. Single SPC error rates (same channel samples for all decoders; 20,000 frames per point "
                 f"up to 5 dB, 400,000 frames at 6-8 dB)."))
    s.append(P(f"<b>Accuracy: the single SPC test cannot judge this option.</b> With {D} = 1 the decoder never flips the "
               f"weakest bit, so it is clearly worse. With {D} = 2 the frame error rate is even <i>lower</i> than "
               "exact, because the weakest bit is always flipped when parity fails (this is the best rule for one "
               "SPC). But in 80-96% of frames the message sent back to the weakest edge is different. In a real "
               "LDPC decoder this message goes back into the VN and to other CNs over many iterations. At low SNR "
               f"min2 - min1 is usually 0 or 1, so {D} = 2 makes this message too confident. <b>The real cost must be "
               f"measured with the full zip-LDPC decoder, with a sweep of {D}.</b>"))

    # 4.3
    s.append(Paragraph("4.3 Symmetric quantization [-15, 15] (not bit-exact at the quantizer)", h2))
    s.append(P("<b>Idea.</b> Today the 5-bit LLR range is [-16, 15]. Because |-16| = 16, every magnitude needs "
               "5 bits. If the quantizer uses [-15, 15] (so -16 becomes -15), every magnitude fits in 4 bits. "
               "The CN algorithm itself does not change."))
    s.append(fig("fig9_sym.png", 165, "Figure 9. Symmetric quantization removes the level -16."))
    s.append(table([
        ["Tournament CN, 7 nm", "Gates per CN: today -> symmetric", "Area", "Power 4 dB / 6 dB", "36 CNs (symmetric)"],
        ["Two's complement in/out", f"{t['ge']:,.0f} -> {sy['ge']:,.0f}", pct(t['area'], sy['area']),
         f"{pct(t['p4'], sy['p4'])} / {pct(summary('asap7_o2_tn')['pmax'], sy['pmax'])}", f"{tot_ge(sy)}, {tot_p(sy)} mW"],
        ["Sign-magnitude in/out", f"{io['ge']:,.0f} -> {syio['ge']:,.0f}", pct(io['area'], syio['area']),
         f"{pct(io['p4'], syio['p4'])} / {pct(io['pmax'], syio['pmax'])}", f"{tot_ge(syio)}, {tot_p(syio)} mW"],
    ], [42, 44, 16, 32, 38]))
    s.append(P(f"<b>Gain.</b> In the CN logic alone the gain is small: about {pct(t['area'], sy['area'])} area. "
               "The synthesis tool already uses the fact that the top magnitude bit is 1 only for the value 16. "
               "The real value is at the interface: a sign-magnitude message stays at <b>5 bits</b> instead of 6. "
               f"Together with 4.1 this gives {pct(b['area'], syio['area'])} area and {pct(b['p4'], syio['p4'])} power "
               f"vs. the baseline ({tot_ge(syio)} gates, {tot_p(syio)} mW for 36 CNs)."))
    s.append(P("<b>Accuracy.</b> In the single SPC test the error rates are exactly the same as today at every SNR, and "
               "no CN output changes. The value 16 is the largest magnitude, so it can only become min1 or min2 if at "
               "least 28 of the 29 inputs are -16, which does not happen. In the full LDPC decoder the VN loses one "
               "step of negative range; this is usually negligible but should be checked once."))

    # ------------------------------------------------------------------ summary + next
    s.append(KeepTogether([Paragraph("5. Summary and next steps", h1), table([
        ["Option", "Bit-exact?", "Needs", "Gates, 36 CNs", "Power, 36 CNs", "vs. baseline (area / power)"],
        ["Baseline", "yes", "-", tot_ge(b), f"{tot_p(b)} mW", "-"],
        ["Tournament (Section 3)", "yes", "nothing (drop-in)", tot_ge(t), f"{tot_p(t)} mW",
         f"{pct(b['area'], t['area'])} / {pct(b['p4'], t['p4'])}"],
        ["+ sign-magnitude I/O (4.1)", "yes", "VN change; 6-bit messages", tot_ge(io), f"{tot_p(io)} mW",
         f"{pct(b['area'], io['area'])} / {pct(b['p4'], io['p4'])}"],
        [f"Approximate min2, {D} = 2 (4.2)", "no", "full LDPC BER check", tot_ge(d2), f"{tot_p(d2)} mW",
         f"{pct(b['area'], d2['area'])} / {pct(b['p4'], d2['p4'])}"],
        ["Symmetric quant. + SM I/O (4.1 + 4.3)", "quantizer only", "VN change; RTL owner OK", tot_ge(syio), f"{tot_p(syio)} mW",
         f"{pct(b['area'], syio['area'])} / {pct(b['p4'], syio['p4'])}"],
    ], [44, 18, 34, 22, 26, 28], hl_rows=(2,))]))
    s.append(P("<b>Recommendation.</b> Adopt the tournament CN now: it is bit-exact, it keeps the interface, and it "
               "removes the pipeline. Decide on sign-magnitude messages together with symmetric quantization, with "
               "the VN team. Keep the approximate min2 as a candidate until it is tested in the full decoder."))
    s.append(Paragraph("Next steps", h2))
    for x in ["Ask the RTL owner the open questions (tie rule, LLR range, sign of 0, output format).",
              "Add the VN and test the full zip-LDPC decoder: needed for 4.1 (net gain), 4.2 (accuracy) and 4.3.",
              "Run sign-off tools (real PDK, place and route, PrimeTime power) on the chosen design.",
              "Check timing again after layout, mainly for the tournament version (slack +0.26 ns before layout)."]:
        s.append(B(x))
    s.append(Paragraph("Limits of these numbers", h2))
    s.append(P("Synthesis with Yosys + ABC; timing and power with in-house scripts that read the library tables. "
               "No wires after layout, no clock tree, no glitch power (zero-delay simulation). The baseline has a long "
               "serial chain with more glitches, so the real gap is likely larger than shown. ASAP7 is a predictive "
               "library: compare the options with each other, do not read the absolute values as final."))
    s.append(Spacer(1, 4))
    s.append(Paragraph("Files: rtl/spc_cn_baseline.v, rtl/spc_cn_opt2.v, rtl/spc_cn_approx.v; models spc_hw_model.py, "
                       "spc_approx_model.py, spc_sym_model.py; flow syn/run_all.sh; detailed notes syn/*.md.", small))

    doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title="SPC Check-Node Decoder - Phase 1 Report",
                            author="FEC optimization")
    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
