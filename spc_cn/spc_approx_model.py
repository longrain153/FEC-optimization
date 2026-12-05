#!/usr/bin/env python3
"""
NON-bit-exact variant: approximate 2-min check node (single-min tracking).

    min2 is not computed;  min2_hat = min1 + DELTA
    o1 = ofs(min1),  o2 = min(ofs(min1 + DELTA), 15)     (keeps 4-bit magnitudes)
    out_j = (total_sign ^ sgn_j) * (j == min1_idx ? o2 : o1)

Everything else (min1, min1_idx with first-occurrence ties, signs, offset) is
identical to the golden spc_poc.spc_soft_decode(). This file is its own golden
for rtl/spc_cn_approx.v; test_approx.py checks it.

    python spc_approx_model.py            # single-SPC BER/FER: golden vs DELTA = 1, 2, 3
    python spc_approx_model.py --frames 50000

NOTE: a single SPC only exercises ONE CN update. The approximation changes
only the message sent to the least-reliable edge; its real cost shows up in the
iterative zip-LDPC decoder (over/under-confident messages accumulate), which
this PoC does not model.
"""
import argparse
import random

from spc_poc import N, OFFSET, QMAX, channel, ofs, qu, spc_encode, spc_soft_decode

OMAX = QMAX - 1      # 15


def approx_soft_decode(llr, delta):
    mag = [abs(x) for x in llr]
    sgn = [1 if x < 0 else 0 for x in llr]
    ts = 0
    for s in sgn:
        ts ^= s
    min1, idx = mag[0], 0
    for i in range(1, len(mag)):
        if mag[i] < min1:          # strict: first occurrence wins
            min1, idx = mag[i], i
    o1 = ofs(min1)
    o2 = min(ofs(min1 + delta), OMAX)
    return [(-1 if ts ^ sgn[j] else 1) * (o2 if j == idx else o1) for j in range(len(llr))]


def approx_signmag(llr, delta):
    """(sign, magnitude) per edge, as rtl/spc_cn_approx.v OUT_SM=1."""
    mag = [abs(x) for x in llr]
    sgn = [1 if x < 0 else 0 for x in llr]
    ts = 0
    for s in sgn:
        ts ^= s
    min1 = min(mag)
    idx = mag.index(min1)
    o1 = ofs(min1)
    o2 = min(ofs(min1 + delta), OMAX)
    return [(ts ^ sgn[j], o2 if j == idx else o1) for j in range(len(llr))]


def decide(llr, extr):
    return [1 if qu(c + e) < 0 else 0 for c, e in zip(llr, extr)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--deltas", default="1,2,3")
    ap.add_argument("--snrs", default="1,2,3,4,5,6,7,8", help="Eb/N0 points in dB")
    a = ap.parse_args()
    deltas = [int(d) for d in a.deltas.split(",")]
    print(f"single-SPC sweep, N={N}, OFFSET={OFFSET}, {a.frames} frames/point (same channel samples for all decoders)")
    hdr = "  Eb/N0 |  golden BER   FER  | " + " | ".join(f"d={d}: BER     FER   msg-diff" for d in deltas)
    print(hdr)
    rng = random.Random(a.seed)
    for snr in [float(x) for x in a.snrs.split(",")]:
        be = {k: 0 for k in ["g"] + deltas}
        fe = dict(be)
        diff = {d: 0 for d in deltas}
        for _ in range(a.frames):
            cw = spc_encode([rng.randint(0, 1) for _ in range(N - 1)], rng)
            llr = channel(cw, snr, rng)
            g = spc_soft_decode(llr)
            outs = {"g": g}
            for d in deltas:
                outs[d] = approx_soft_decode(llr, d)
                diff[d] += outs[d] != g
            for k, e in outs.items():
                dec = decide(llr, e)
                ne = sum(x != y for x, y in zip(dec, cw))
                be[k] += ne
                fe[k] += ne > 0
        nb = a.frames * N
        row = f"  {snr:5.1f} | {be['g']/nb:9.3e} {fe['g']/a.frames:9.3e} | " + " | ".join(
            f"{be[d]/nb:9.3e} {fe[d]/a.frames:9.3e} {diff[d]/a.frames:6.1%}" for d in deltas)
        print(row)


if __name__ == "__main__":
    main()
