#!/usr/bin/env python3
"""Figures for the phase-1 report (block diagrams + charts). Output: report/fig/*.png
Numbers come from syn/rpt/*.json (written by syn/run_all.sh)."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                      # noqa: E402
from matplotlib.patches import FancyBboxPatch        # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RPT = os.path.join(HERE, "..", "syn", "rpt")
FIG = os.path.join(HERE, "fig")
os.makedirs(FIG, exist_ok=True)

# palette (dataviz reference instance, light mode)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BASE_GRAY = "#9a9a9a"
FILL = {"reg": "#dde9f8", "logic": "#f2f2f2", "new": "#d9f3ec", "gone": "#fde4e4", "vn": "#fff1d6"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#b0b0b0",
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False})

GE = 0.05832      # ASAP7 NAND2xp33 area, um^2
STIM = ["uniform", "awgn_2.0", "awgn_4.0", "awgn_6.0"]


def rpt(name, stim="awgn_4.0"):
    return json.load(open(os.path.join(RPT, f"{name}_{stim}.json")))


def sta(name):
    return json.load(open(os.path.join(RPT, f"sta_{name}_asap7_rvt_ss_u0.303.json")))


def summary(name):
    r = rpt(name)
    ps = [rpt(name, s)["P_total_W"] * 1e3 for s in STIM]
    return {"area": r["area"], "ge": r["area"] / GE, "ff": r["ffs"], "p4": r["P_total_W"] * 1e3,
            "pmin": min(ps), "pmax": max(ps), "clk": r["P_clock_W"] * 1e3, "seq": r["P_seq_data_W"] * 1e3,
            "comb": (r["P_switching_W"] + r["P_internal_comb_W"]) * 1e3, "wns": sta(name)["wns_ns"],
            "fmax": sta(name)["fmax_mhz"]}


# --------------------------------------------------------------------------- drawing helpers
def box(ax, x, y, w, h, text, kind="logic", fs=8.5, bold=False, ec="#8a8a8a", ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=FILL[kind], ec=ec, lw=1.0, ls=ls))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def arrow(ax, x0, y0, x1, y1, text=None, color=INK2, fs=7.5, toff=(0, 0.12)):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2, shrinkA=0, shrinkB=0))
    if text:
        ax.text((x0 + x1) / 2 + toff[0], (y0 + y1) / 2 + toff[1], text, ha="center", va="bottom",
                fontsize=fs, color=INK2)


def canvas(w, h, xmax, ymax):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(os.path.join(FIG, name), dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def legend_keys(ax, x, y, items, gap=2.55):
    for i, (kind, label) in enumerate(items):
        ax.add_patch(FancyBboxPatch((x + i * gap, y), 0.35, 0.22, boxstyle="round,pad=0.01",
                                    fc=FILL[kind], ec="#8a8a8a", lw=0.8))
        ax.text(x + i * gap + 0.45, y + 0.11, label, va="center", fontsize=7.5, color=INK2)


# --------------------------------------------------------------------------- Fig 1: system view
def fig_system():
    fig, ax = canvas(7.2, 1.9, 14, 3.6)
    box(ax, 0.1, 1.2, 2.3, 1.2, "Channel LLRs\n1024 per clock\n(5-bit each)", "vn")
    arrow(ax, 2.4, 1.8, 3.3, 1.8)
    for k in range(4):
        y = 2.65 - k * 0.62
        lbl = "CN 36" if k == 3 else f"CN {k+1}"
        box(ax, 3.3, y, 2.0, 0.48, f"{lbl}: 29 LLRs", "new", fs=8)
    ax.text(4.3, 0.55, "36 check nodes (36 x 29 = 1044 slots)", ha="center", fontsize=7.5, color=INK2)
    ax.text(4.3, 1.08, "...", ha="center", fontsize=11, color=INK2)
    arrow(ax, 5.3, 1.8, 6.2, 1.8)
    box(ax, 6.2, 1.2, 2.6, 1.2, "29 extrinsic LLRs\nper check node\n(back to the VN)", "vn")
    ax.text(10.9, 2.55, "Clock: 330 MHz", fontsize=9, color=INK, fontweight="bold")
    ax.text(10.9, 2.05, "Rate: 1024 x 330 MHz", fontsize=8.5, color=INK2)
    ax.text(10.9, 1.65, "= 337.9 GBd (BPSK: 1 bit / symbol)", fontsize=8.5, color=INK2)
    ax.text(10.9, 1.10, "Library: ASAP7 7 nm, 0.7 V", fontsize=8.5, color=INK2)
    ax.text(10.9, 0.70, "Timing: SS corner, 10% clock margin", fontsize=8.5, color=INK2)
    save(fig, "fig1_system.png")


# --------------------------------------------------------------------------- Fig 2: baseline
def fig_baseline():
    fig, ax = canvas(8.0, 3.6, 19, 8.0)
    box(ax, 0.1, 3.0, 1.6, 1.5, "Input\nregister\n29 x 5 bit", "reg", fs=8)
    arrow(ax, 1.7, 3.75, 2.1, 3.75)
    box(ax, 2.1, 3.0, 1.6, 1.5, "|LLR|\nand sign\nx 29", fs=8)
    arrow(ax, 3.7, 3.75, 4.1, 3.75)
    xs = 4.1
    labels = ["S0", "S1", "...", "S9", "REG", "S10", "...", "S19", "REG", "S20", "...", "S28"]
    for lab in labels:
        if lab == "REG":
            ax.add_patch(FancyBboxPatch((xs, 2.7), 0.3, 2.1, boxstyle="square,pad=0", fc=FILL["reg"],
                                        ec=BLUE, lw=1.4))
            xs += 0.55
            continue
        w = 0.72 if lab != "..." else 0.4
        if lab == "...":
            ax.text(xs + w / 2, 3.75, "...", ha="center", va="center", fontsize=10, color=INK2)
        else:
            box(ax, xs, 3.45, w, 0.6, lab, fs=7.2)
            if lab != "S28":
                arrow(ax, xs + w, 3.75, xs + w + 0.15, 3.75)
        xs += w + 0.15
    mid = (4.1 + xs) / 2
    ax.text(mid, 5.15, "Serial 2-min scan: 29 compare-and-update steps", ha="center", fontsize=8.2, color=INK)
    ax.text(mid, 2.15, "Each blue cut registers min1, min2, idx  AND  all 29 LLRs (145 bit)",
            ha="center", fontsize=7.8, color=BLUE)
    ax.text(mid, 1.7, "(the output stage still needs every |LLR| for the  |L_j| > min1  test)",
            ha="center", fontsize=7.5, color=INK2)
    arrow(ax, xs, 3.75, xs + 0.35, 3.75)
    ex = xs + 0.35
    box(ax, ex, 2.2, 3.0, 3.1,
        "Per edge j (x 29):\n|L_j| > min1 ?\nj == idx ?\npick min1 or min2\noffset: max(m-1, 0)\nsign XOR, negate\nsaturate to 5 bit",
        fs=7.4)
    arrow(ax, ex + 3.0, 3.75, ex + 3.4, 3.75)
    box(ax, ex + 3.4, 3.0, 1.6, 1.5, "Output\nregister\n29 x 5 bit", "reg", fs=8)
    box(ax, ex - 0.2, 6.2, 3.4, 0.75, "Total sign = XOR of 29 signs", fs=7.2)
    arrow(ax, ex + 1.5, 6.2, ex + 1.5, 5.3)
    ax.text(0.1, 0.85, "Latency 4 clocks. Two cuts are needed: without them the 29-step chain takes 4.4 ns, "
            "but one clock is 3.03 ns.", fontsize=7.8, color=INK2)
    legend_keys(ax, 0.1, 0.15, [("reg", "register"), ("logic", "logic")])
    save(fig, "fig2_baseline.png")


# --------------------------------------------------------------------------- Fig 3: tournament
def fig_tournament():
    fig, ax = canvas(8.0, 3.9, 19, 8.6)
    box(ax, 0.1, 3.2, 1.6, 1.5, "Input\nregister\n29 x 5 bit", "reg", fs=8)
    arrow(ax, 1.7, 3.95, 2.1, 3.95)
    box(ax, 2.1, 3.2, 1.6, 1.5, "|LLR|\nand sign\nx 29", fs=8)
    arrow(ax, 3.7, 3.95, 4.1, 3.95)
    lv = [(4.2, 8), (5.0, 4), (5.8, 2), (6.6, 1)]
    for li, (x, n) in enumerate(lv):
        for k in range(n):
            y = 2.6 + (k + 0.5) * (2.7 / n)
            ax.add_patch(FancyBboxPatch((x, y - 0.1), 0.38, 0.2, boxstyle="round,pad=0.01",
                                        fc=FILL["new"], ec="#6aa", lw=0.8))
            if li > 0:
                for d in (0, 1):
                    yy = 2.6 + (2 * k + d + 0.5) * (2.7 / (2 * n))
                    ax.plot([lv[li - 1][0] + 0.38, x], [yy, y], color="#9bb", lw=0.7)
    ax.text(5.5, 1.95, "1-min tree, 5 levels\n1 comparator per node", ha="center", fontsize=7.6, color=INK)
    arrow(ax, 7.0, 3.95, 7.9, 3.95, "min1, idx", toff=(0, 0.1))
    box(ax, 7.9, 4.55, 3.1, 1.4, "Pick the 5 nodes\nthat lost directly\nto the winner (by idx)", "new", fs=7.2)
    box(ax, 7.9, 2.0, 3.1, 1.4, "Min of these 5\n(4 comparators)\n= min2", "new", fs=7.4)
    arrow(ax, 9.45, 4.55, 9.45, 3.4)
    arrow(ax, 11.0, 2.7, 11.5, 3.5)
    arrow(ax, 11.0, 5.25, 11.5, 4.4)
    box(ax, 11.5, 3.2, 1.8, 1.5, "Offset\n(2 units)\no1, o2", "new", fs=7.6)
    arrow(ax, 13.3, 3.95, 13.7, 3.95)
    box(ax, 13.7, 2.4, 2.9, 3.1, "Per edge j (x 29):\none-hot(idx)[j]\n? o2 : o1\nsign XOR, negate\n(no saturation\nneeded)",
        "new", fs=7.4)
    arrow(ax, 16.6, 3.95, 17.0, 3.95)
    box(ax, 17.0, 3.2, 1.6, 1.5, "Output\nregister\n29 x 5 bit", "reg", fs=8)
    box(ax, 13.6, 6.6, 3.1, 0.75, "Total sign = XOR tree", fs=7.4)
    arrow(ax, 15.15, 6.6, 15.15, 5.5)
    ax.text(0.1, 1.15, "No internal pipeline: latency 2 clocks. Same input and output format as the baseline "
            "(5-bit two's complement).", fontsize=7.8, color=INK2)
    ax.text(0.1, 0.7, "Every output is bit-exact to the original model (spc_poc.spc_soft_decode).",
            fontsize=7.8, color=INK2)
    legend_keys(ax, 0.1, 0.05, [("reg", "register"), ("logic", "logic"), ("new", "changed vs. baseline")])
    save(fig, "fig3_tournament.png")


# --------------------------------------------------------------------------- Fig 4: tournament example
def fig_tourn_example():
    vals = [7, 3, 9, 5, 2, 8, 6, 4]
    fig, ax = canvas(7.0, 2.6, 16, 6.0)
    levels = [vals]
    while len(levels[-1]) > 1:
        lv = levels[-1]
        levels.append([min(lv[k], lv[k + 1]) for k in range(0, len(lv), 2)])
    # winner path
    idx = vals.index(min(vals))
    path = {(0, idx)}
    for d in range(1, 4):
        path.add((d, idx >> d))
    losers = {(d, (idx >> d) ^ 1) for d in range(3)}
    ys = [0.7, 2.1, 3.5, 4.9]
    for d, lv in enumerate(levels):
        n = len(lv)
        for k, v in enumerate(lv):
            x = 1.0 + (k + 0.5) * (12.0 / n)
            kind = "logic"
            ec = "#8a8a8a"
            if (d, k) in path:
                kind, ec = "new", GREEN
            if (d, k) in losers:
                kind, ec = "vn", ORANGE
            box(ax, x - 0.45, ys[d] - 0.3, 0.9, 0.6, str(v), kind, fs=9, bold=(d, k) in path or (d, k) in losers, ec=ec)
            if d > 0:
                for c in (2 * k, 2 * k + 1):
                    cx = 1.0 + (c + 0.5) * (12.0 / (2 * n))
                    ax.plot([cx, x], [ys[d - 1] + 0.3, ys[d] - 0.3], color="#b5b5b5", lw=0.8, zorder=0)
    ax.text(13.6, 4.9, "winner = min1 = 2", fontsize=8.5, color=GREEN, va="center")
    ax.text(13.6, 3.6, "orange = lost directly\nto the winner: 8, 4, 3", fontsize=8, color=ORANGE, va="center")
    ax.text(13.6, 2.0, "min2 = min(8, 4, 3) = 3\n(correct: 2nd smallest)", fontsize=8, color=INK, va="center")
    save(fig, "fig4_tourn_example.png")


# --------------------------------------------------------------------------- Fig 5: baseline vs tournament bars
def fig_bars_main(b, t, m3):
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.5))
    names = ["Baseline", "Tree 2-min\n(first step)", "Tournament"]
    data = [b, m3, t]
    cols = [BASE_GRAY, "#84b9f3", BLUE]
    # area split: registers vs logic
    ax = axs[0]
    ff_area = [d["ff"] * 0.2916 for d in data]          # DFFHQNx1 area
    logic = [d["area"] - f for d, f in zip(data, ff_area)]
    x = range(3)
    ax.bar(x, [f / GE / 1000 for f in ff_area], color=[c for c in cols], width=0.55, alpha=0.55, edgecolor="white")
    ax.bar(x, [l / GE / 1000 for l in logic], bottom=[f / GE / 1000 for f in ff_area], color=cols, width=0.55,
           edgecolor="white", linewidth=2)
    for i, d in enumerate(data):
        ax.text(i, d["ge"] / 1000 + 0.2, f"{d['ge']/1000:.1f}k", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(list(x), names)
    ax.set_ylabel("Gates per CN (k GE)")
    ax.set_ylim(0, 11.5)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.set_title("Gate count (light part = registers)", fontsize=9, color=INK)
    ax = axs[1]
    for i, d in enumerate(data):
        ax.bar(i, d["clk"] + d["seq"], color=cols[i], alpha=0.55, width=0.55, edgecolor="white")
        ax.bar(i, d["comb"], bottom=d["clk"] + d["seq"], color=cols[i], width=0.55, edgecolor="white", linewidth=2)
        ax.text(i, d["p4"] + 0.012, f"{d['p4']:.2f}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(list(x), names)
    ax.set_ylabel("Power per CN (mW, 4 dB input)")
    ax.set_ylim(0, 0.56)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.set_title("Power (light part = clock + registers)", fontsize=9, color=INK)
    fig.tight_layout()
    save(fig, "fig5_bars_main.png")


# --------------------------------------------------------------------------- Fig 6: interface change
def fig_interface():
    fig, ax = canvas(7.4, 3.4, 16, 7.0)
    ax.text(0.1, 6.6, "Today (two's complement messages)", fontsize=9, fontweight="bold", color=INK)
    box(ax, 0.1, 4.6, 2.4, 1.5, "VN\nmakes a signed\n5-bit value", "vn", fs=8)
    arrow(ax, 2.5, 5.35, 3.4, 5.35, "5 bit")
    box(ax, 3.3, 4.6, 2.4, 1.5, "|x| unit x 29\n(negate if < 0)", "gone", fs=7.6)
    arrow(ax, 5.6, 5.35, 6.2, 5.35)
    box(ax, 6.2, 4.6, 2.6, 1.5, "2-min tree\n+ select", fs=8)
    arrow(ax, 8.8, 5.35, 9.4, 5.35)
    box(ax, 9.4, 4.6, 2.4, 1.5, "negate x 29\n(if sign = 1)", "gone", fs=8)
    arrow(ax, 11.8, 5.35, 12.7, 5.35, "5 bit")
    box(ax, 12.7, 4.6, 3.1, 1.5, "VN adder:\nAPP = chan + extr", "vn", fs=8)
    ax.text(0.1, 3.7, "Proposed (sign-magnitude messages)", fontsize=9, fontweight="bold", color=INK)
    box(ax, 0.1, 1.7, 2.4, 1.5, "VN\nsends sign and\nmagnitude", "vn", fs=8)
    arrow(ax, 2.5, 2.45, 6.2, 2.45, "6 bit: sign + 5-bit mag.", toff=(0, -0.45))
    box(ax, 6.2, 1.7, 2.6, 1.5, "2-min tree\n+ select", fs=8)
    arrow(ax, 8.8, 2.45, 12.7, 2.45, "5 bit: sign + 4-bit mag.", toff=(0, -0.45))
    box(ax, 12.7, 1.7, 3.1, 1.5, "VN add/subtract:\nsign picks + or -", "new", fs=8)
    ax.text(0.1, 0.9, "The CN loses 29 |x| units and 29 negators. The VN adder becomes an add/subtract unit "
            "(a small cost on the VN side).", fontsize=7.8, color=INK2)
    ax.text(0.1, 0.45, "Input width grows from 5 to 6 bits because |-16| = 16 (see 4.3: symmetric "
            "quantization brings it back to 5).", fontsize=7.8, color=INK2)
    legend_keys(ax, 0.1, 0.0, [("gone", "removed from CN"), ("new", "changed"), ("vn", "VN side")], gap=3.6)
    save(fig, "fig6_interface.png")


# --------------------------------------------------------------------------- Fig 7: delta scheme
def fig_delta():
    fig, ax = canvas(7.6, 2.7, 19, 6.2)
    box(ax, 0.1, 2.4, 1.6, 1.4, "|LLR|\nx 29", fs=8)
    arrow(ax, 1.7, 3.1, 2.2, 3.1)
    box(ax, 2.2, 2.4, 2.8, 1.4, "1-min tree\n(gives min1, idx)", "new", fs=7.8)
    arrow(ax, 5.0, 3.4, 5.8, 4.4)
    arrow(ax, 5.0, 2.8, 5.8, 1.8)
    box(ax, 5.6, 3.9, 5.2, 1.5, "min2 is replaced by min1 + delta\no2 = min(max(min1+delta-1,0),15)\n(one small adder)", "new", fs=6.2)
    box(ax, 5.8, 0.9, 4.8, 1.4, "o1 = max(min1 - 1, 0)\n(same as exact)", fs=7.4)
    arrow(ax, 10.6, 4.6, 11.1, 3.6)
    arrow(ax, 10.6, 1.6, 11.1, 2.6)
    box(ax, 11.1, 2.1, 3.3, 2.0, "Per edge j (x 29):\n(j == idx) ? o2 : o1\nsign XOR, negate", fs=7.4)
    box(ax, 14.8, 2.1, 4.1, 2.0, "Removed:\nloser select (5 muxes)\nmin of 5 (4 comparators)", "gone", fs=7.0, ls="--")
    ax.text(0.1, 0.2, "Only the edge that holds min1 (1 of 29 edges) can get a different value from the exact decoder.",
            fontsize=7.8, color=INK2)
    save(fig, "fig7_delta.png")


# --------------------------------------------------------------------------- Fig 8: delta BER (single SPC)
def fig_delta_ber():
    snr = [1, 2, 3, 4, 5, 6, 7, 8]
    g_ber = [5.807e-2, 3.816e-2, 2.221e-2, 1.005e-2, 3.429e-3, 7.626e-4, 1.066e-4, 6.638e-6]
    d2_ber = [5.954e-2, 3.921e-2, 2.250e-2, 9.966e-3, 3.286e-3, 7.095e-4, 1.002e-4, 6.207e-6]
    d1_ber = [5.908e-2, 3.953e-2, 2.398e-2, 1.226e-2, 5.357e-3, 1.903e-3, 5.638e-4, 1.155e-4]
    g_fer = [8.104e-1, 6.379e-1, 4.153e-1, 2.046e-1, 7.090e-2, 1.613e-2, 2.205e-3, 1.500e-4]
    d2_fer = [7.155e-1, 5.231e-1, 3.165e-1, 1.437e-1, 4.745e-2, 1.029e-2, 1.453e-3, 9.0e-5]
    d1_fer = [8.102e-1, 6.495e-1, 4.536e-1, 2.627e-1, 1.259e-1, 4.905e-2, 1.555e-2, 3.350e-3]
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.6))
    for ax, (ys, title) in zip(axs, [((g_ber, d2_ber, d1_ber), "BER"), ((g_fer, d2_fer, d1_fer), "FER")]):
        ax.semilogy(snr, ys[0], "-o", color=INK, lw=2, ms=5, label="Exact (original)")
        ax.semilogy(snr, ys[1], "-s", color=BLUE, lw=2, ms=5, label="delta = 2")
        ax.semilogy(snr, ys[2], "--^", color=ORANGE, lw=2, ms=5, label="delta = 1")
        ax.set_xlabel("Eb/N0 (dB)")
        ax.set_title(f"Single SPC {title}", fontsize=9, color=INK)
        ax.grid(True, which="major", color=GRID)
        ax.set_axisbelow(True)
    axs[0].legend(fontsize=7.5, frameon=False)
    fig.tight_layout()
    save(fig, "fig8_delta_ber.png")


# --------------------------------------------------------------------------- Fig 9: symmetric quantization
def fig_sym():
    fig, ax = canvas(7.4, 2.6, 16, 5.6)
    for row, (lo, title, y) in enumerate([(-16, "Today: [-16, 15] (32 levels)", 4.3),
                                           (-15, "Symmetric: [-15, 15] (31 levels)", 2.4)]):
        ax.text(0.1, y + 0.55, title, fontsize=8.5, fontweight="bold", color=INK)
        for v in range(-16, 16):
            x = 0.4 + (v + 16) * 0.3
            used = v >= lo
            kind = "logic" if used else "gone"
            ax.add_patch(FancyBboxPatch((x, y - 0.18), 0.24, 0.36, boxstyle="square,pad=0",
                                        fc=FILL["new"] if (used and v == -15 and lo == -15) else FILL[kind],
                                        ec="#9a9a9a", lw=0.5, ls="-" if used else "--"))
            if v in (lo, 0, 15):
                ax.text(x + 0.12, y - 0.42, str(v), ha="center", fontsize=6.8, color=INK2)
            if v == -16 and lo == -15:
                ax.text(x + 0.12, y - 0.42, "x", ha="center", fontsize=6.8, color=RED)
    ax.text(10.4, 4.55, "|x| can be 16  ->  5-bit magnitude", fontsize=8, color=INK)
    ax.text(10.4, 4.10, "sign-magnitude message: 1 + 5 = 6 bit", fontsize=8, color=INK2)
    ax.text(10.4, 2.65, "|x| <= 15  ->  4-bit magnitude", fontsize=8, color=INK)
    ax.text(10.4, 2.20, "sign-magnitude message: 1 + 4 = 5 bit", fontsize=8, color=INK2)
    ax.text(0.1, 1.15, "Only the quantizer changes (-16 becomes -15). The check-node algorithm is unchanged.",
            fontsize=7.8, color=INK2)
    ax.text(0.1, 0.65, "Inside the CN, every magnitude (tree, min1, min2) is now 4 bits instead of 5.",
            fontsize=7.8, color=INK2)
    save(fig, "fig9_sym.png")


# --------------------------------------------------------------------------- Fig 10: summary
def fig_summary(rows, base):
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
    labels = [r[0] for r in rows]
    a = [(r[1]["area"] - base["area"]) / base["area"] * 100 for r in rows]
    p = [(r[1]["p4"] - base["p4"]) / base["p4"] * 100 for r in rows]
    cols = [r[2] for r in rows]
    y = list(range(len(rows)))[::-1]
    for ax, vals, title in [(axs[0], a, "Area vs. baseline"), (axs[1], p, "Power vs. baseline (4 dB)")]:
        ax.barh(y, vals, color=cols, height=0.55, edgecolor="white", linewidth=2)
        for yy, v in zip(y, vals):
            ax.text(v - 1.5, yy, f"{v:.0f}%", va="center", ha="right", fontsize=8, color=INK)
        ax.set_xlim(-75, 0)
        ax.xaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=9, color=INK)
        ax.axvline(0, color="#b0b0b0", lw=1)
    axs[0].set_yticks(y, labels, fontsize=8)
    fig.tight_layout()
    save(fig, "fig10_summary.png")


def main():
    b = summary("asap7_seg10")
    m3 = summary("asap7_o2_m3")
    t = summary("asap7_o2_tn")
    fig_system()
    fig_baseline()
    fig_tournament()
    fig_tourn_example()
    fig_bars_main(b, t, m3)
    fig_interface()
    fig_delta()
    fig_delta_ber()
    fig_sym()
    rows = [("Tournament (Section 3)", t, BLUE),
            ("+ sign-magnitude I/O (4.1)", summary("asap7_o2_tn_insm_osm"), AQUA),
            ("delta = 2, same interface (4.2)", summary("asap7_ap_d2"), ORANGE),
            ("Symmetric quant. (4.3)", summary("asap7_o2_tn_sym"), VIOLET),
            ("Sym. quant. + SM I/O (4.1+4.3)", summary("asap7_o2_tn_sym_io"), MAGENTA)]
    fig_summary(rows, b)
    print("figures written to", FIG)


if __name__ == "__main__":
    main()
