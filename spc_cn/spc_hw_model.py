#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hardware-friendly, bit-exact reference model of the SPC / LDPC check-node (CN)
update in spc_poc.py (spc_soft_decode), structured the way the RTL should be:

  1. Tree-based 2-min search (compare-merge tree, '<=' so the lower index wins
     ties -> same min1_idx as the baseline's first-occurrence rule).
  2. Per-edge select is just  (j == min1_idx) ? min2 : min1  (no |L_j| > min1
     compare); in RTL decode min1_idx to one-hot once.
  3. Offset applied once, to min1 and min2, before the per-edge mux.
  4. Output can be kept as (sign, magnitude) so the VN adder absorbs the sign.
  5. No saturation on the extrinsic output (|out| <= 15 always fits).

Constants (N, OFFSET, ...) are imported from spc_poc.py so the two models can
never drift apart. spc_poc.py is the golden model and must stay unchanged.

Run:
    python spc_hw_model.py            # decode one random vector, compare with golden
"""
import random

from spc_poc import N, OFFSET, QMAX, spc_soft_decode

BIG = 1 << 30   # "infinity" for the m2 slot of a leaf


# ---------------- 2-min merge node (one tree node in RTL) ---------------------
def merge(a, b):
    """
    Merge two partial results (m1, m2, idx). 'a' must be the LEFT operand
    (lower edge indices). '<=' makes the left operand win ties, which matches
    the baseline's first-occurrence rule for min1_idx.
    """
    a1, a2, ai = a
    b1, b2, bi = b
    if a1 <= b1:
        return (a1, min(a2, b1), ai)
    return (b1, min(b2, a1), bi)


def tree_2min(mag):
    """Binary compare-merge tree; depth ceil(log2(len(mag))) = 5 for N = 29.
    An odd node at any level passes through unchanged (in RTL: pad to 32 with
    the maximum magnitude instead)."""
    nodes = [(m, BIG, i) for i, m in enumerate(mag)]
    while len(nodes) > 1:
        nxt = [merge(nodes[k], nodes[k + 1]) for k in range(0, len(nodes) - 1, 2)]
        if len(nodes) % 2:
            nxt.append(nodes[-1])
        nodes = nxt
    return nodes[0]   # (min1, min2, min1_idx)


def merge2(a, b):
    """Same result as merge() with 2 comparators instead of 3: pick the winner
    first, then  m2 = min(winner.m2, loser.m1)  (rtl/spc_cn_opt2.v MERGE=1)."""
    a1, a2, ai = a
    b1, b2, bi = b
    le = a1 <= b1
    w1, w2, wi, l1 = (a1, a2, ai, b1) if le else (b1, b2, bi, a1)
    return (w1, w2 if w2 < l1 else l1, wi)


def tournament_2min(mag):
    """1-min tree, then min2 = min of the elements that lost DIRECTLY to the
    winner along its path (one per level, 5 for N = 29 padded to 32).
    Tournament property: the second-smallest value (a duplicate of min1
    included) always loses directly to the winner. rtl/spc_cn_opt2.v TOURN=1."""
    L = 1
    while L < len(mag):
        L *= 2
    level = list(mag) + [BIG] * (L - len(mag))
    levels = [level]
    while len(level) > 1:
        level = [level[k] if level[k] <= level[k + 1] else level[k + 1] for k in range(0, len(level), 2)]
        levels.append(level)
    # winner index: descend from the root, left wins ties
    idx = 0
    for lv in reversed(levels[:-1]):
        idx *= 2
        if not lv[idx] <= lv[idx + 1]:
            idx += 1
    losers = [levels[d][(idx >> d) ^ 1] for d in range(len(levels) - 1)]
    return levels[-1][0], min(losers), idx


def xor_tree(bits):
    """Total sign; a 5-level XOR tree in RTL (order does not matter)."""
    t = 0
    for b in bits:
        t ^= b
    return t


# ---------------- compressed CN state (what the RTL would store) --------------
def cn_compress(llr):
    """
    Return the compressed CN state:
      o1, o2     : offset-corrected min1 / min2  (offset already applied)
      idx        : min1_idx (5-bit binary for storage)
      total_sign : XOR of all input signs
      sgn        : per-edge input signs (N bits)
    For N = 29 this is 4+4+5+1+29 = 43 bits (45 if magnitudes stay 5-bit, see
    HANDOVER.md 'bit-width caveat'), versus 29*5 = 145 bits uncompressed.
    """
    mag = [abs(x) for x in llr]
    sgn = [1 if x < 0 else 0 for x in llr]
    m1, m2, idx = tree_2min(mag)
    o1 = max(m1 - OFFSET, 0)
    o2 = max(m2 - OFFSET, 0)
    return o1, o2, idx, xor_tree(sgn), sgn


def cn_expand_signmag(state):
    """Per-edge (sign, magnitude) output: 1 mux + 1 XOR per edge."""
    o1, o2, idx, ts, sgn = state
    return [(ts ^ sgn[j], o2 if j == idx else o1) for j in range(len(sgn))]


def hw_soft_decode(llr):
    """Two's-complement output, directly comparable with spc_soft_decode()."""
    return [-m if s else m for s, m in cn_expand_signmag(cn_compress(llr))]


def hw_hard_decision(llr):
    """APP sign only: sign of the 6-bit sum chan + extr, no saturator needed."""
    return [1 if (c + e) < 0 else 0 for c, e in zip(llr, hw_soft_decode(llr))]


if __name__ == "__main__":
    rng = random.Random(1)
    llr = [rng.randint(-QMAX, QMAX - 1) for _ in range(N)]
    golden = spc_soft_decode(llr)
    hw = hw_soft_decode(llr)
    print("llr   :", llr)
    print("golden:", golden)
    print("hw    :", hw)
    print("match :", golden == hw)
