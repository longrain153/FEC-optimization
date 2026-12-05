#!/usr/bin/env python3
"""
NON-bit-exact variant: symmetric 5-bit quantization, LLR alphabet [-15, 15].

Only the quantizer changes (qu_sym: saturate to +-15 instead of [-16, 15]);
the check-node algorithm is the golden spc_soft_decode() unchanged. Because
|LLR| <= 15, every magnitude in the CN fits in 4 bits, and a (sign, 4-bit
magnitude) message is 5 bits: this is what rtl/spc_cn_opt2.v SYM=1 exploits.
The CN outputs are then in [-14, 14].

    python spc_sym_model.py               # BER/FER: golden [-16,15] vs symmetric [-15,15]
"""
import argparse
import math
import random

from spc_poc import N, OFFSET, QMAX, qu, spc_encode, spc_soft_decode

SMAX = QMAX - 1      # 15


def qu_sym(x):
    """Saturate to [-15, 15]."""
    return max(-SMAX, min(SMAX, int(x)))


def to_sym(llr):
    """Map a golden-alphabet LLR vector onto the symmetric alphabet (-16 -> -15)."""
    return [qu_sym(x) for x in llr]


def channel_pair(codeword, snr_db, rng):
    """Same channel samples quantized both ways: (golden [-16,15], symmetric [-15,15])."""
    ebno = 10.0 ** (snr_db / 10.0)
    sigma = 1.0 / math.sqrt(2.0 * ebno)
    g, s = [], []
    for b in codeword:
        rx = (1.0 - 2.0 * b) + rng.gauss(0.0, sigma)
        llr = round(2.0 * rx / (sigma * sigma))
        g.append(qu(llr))
        s.append(qu_sym(llr))
    return g, s


def sym_decode(llr_s):
    """APP and hard decision with symmetric saturation."""
    extr = spc_soft_decode(llr_s)
    return [1 if qu_sym(c + e) < 0 else 0 for c, e in zip(llr_s, extr)], extr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    print(f"single-SPC sweep N={N} OFFSET={OFFSET}, {a.frames} frames/point, same channel samples")
    print("  Eb/N0 |  golden BER       FER   | symmetric BER    FER    | LLRs at -16 | frames with any CN output change")
    for snr in [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]:
        be = [0, 0]; fe = [0, 0]; n16 = 0; chg = 0
        for _ in range(a.frames):
            cw = spc_encode([rng.randint(0, 1) for _ in range(N - 1)], rng)
            g, s = channel_pair(cw, snr, rng)
            n16 += sum(x == -QMAX for x in g)
            eg = spc_soft_decode(g)
            dg = [1 if qu(c + e) < 0 else 0 for c, e in zip(g, eg)]
            ds, es = sym_decode(s)
            chg += eg != es
            for k, d in enumerate((dg, ds)):
                ne = sum(x != y for x, y in zip(d, cw))
                be[k] += ne; fe[k] += ne > 0
        nb = a.frames * N
        print(f"  {snr:5.1f} | {be[0]/nb:9.3e} {fe[0]/a.frames:9.3e} | {be[1]/nb:9.3e} {fe[1]/a.frames:9.3e} |"
              f" {n16/nb:9.2%} | {chg/a.frames:7.2%}")


if __name__ == "__main__":
    main()
