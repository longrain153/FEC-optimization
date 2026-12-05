#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Standalone proof-of-concept: soft single-parity-check (SPC) encode + decode
that mimics ONE LDPC check node (the CN pass), i.e. the same kernel as
spc_dec.sv in this folder.

  * SPC length N = 29  (= the zip-LDPC check degree dc = 29).
  * Codeword: 28 data bits + 1 parity bit, satisfying x0 ^ ... ^ x28 = 0.
  * Channel: BPSK + AWGN, parametrized by Eb/N0 (dB). No platform scaling —
    this is a toy PoC, LLR = 2*rx/sigma^2.
  * Soft values are quantized to 5-bit signed, alphabet [-16, 15].
  * Soft decoder = offset-min-sum with the 2-min trick (find the two smallest
    |LLR|, min1 + min1_idx + min2), exactly the math in spc_dec.sv:
        L_ext,j = (XOR of all signs except j) ? -Ofs(min_except_j) : Ofs(min_except_j)
        Ofs(x)  = max(x - OFFSET, 0),  OFFSET = 1
  * Final decision: APP_j = chan_j + L_ext,j (saturating), hard = 1 if APP < 0.

Run:
    python spc_poc.py                 # BER sweep over a few Eb/N0 points
    python spc_poc.py --snr 4.0       # show one frame in detail at 4 dB
    python spc_poc.py --plot          # also draw the BER curve
"""
import argparse
import math
import random

# ---------------- SPC / decoder parameters (match spc_dec.sv) ----------------
N       = 29          # SPC length = LDPC check degree dc
QW      = 5           # LLR bit-width (signed)
QMAX    = 1 << (QW-1) # 16  -> magnitude alphabet 0..15, signed alphabet [-16, 15]
OFFSET  = 1           # offset-min-sum offset


# ---------------- 5-bit saturating quantizer (QuantModeId-51 style) ----------
def qu(x, thresh=QMAX):
    """Saturate to [-thresh, thresh-1] = [-16, 15]."""
    if x < -thresh:
        return -thresh
    if x > thresh - 1:
        return thresh - 1
    return int(x)


def ofs(x):
    """Offset-min-sum magnitude shrink: Ofs(x) = max(x - OFFSET, 0)."""
    return 0 if x <= OFFSET else x - OFFSET


# ---------------- SPC encoder -------------------------------------------------
def spc_encode(data28, rng):
    """28 data bits -> 29-bit SPC codeword (xor of all bits == 0)."""
    assert len(data28) == N - 1
    parity = 0
    for b in data28:
        parity ^= b
    return list(data28) + [parity]


# ---------------- AWGN channel + 5-bit LLR ------------------------------------
def channel(codeword, snr_db, rng):
    """BPSK (+1/-1) over AWGN. Returns 5-bit quantized channel LLR list."""
    ebno = 10.0 ** (snr_db / 10.0)
    sigma = 1.0 / math.sqrt(2.0 * ebno)          # Eb = 1 for BPSK; sigma^2 = N0/2
    llr_q = []
    for b in codeword:
        tx = 1.0 - 2.0 * b                        # bit 0 -> +1, bit 1 -> -1
        rx = tx + rng.gauss(0.0, sigma)
        llr = 2.0 * rx / (sigma * sigma)          # exact AWGN LLR
        llr_q.append(qu(round(llr)))
    return llr_q


# ---------------- soft SPC decoder (the LDPC CN, 2-min OMS) -------------------
def spc_soft_decode(llr):
    """
    Given N 5-bit channel LLRs, return N extrinsic LLRs — the check-node
    update of a length-N SPC code. Bit-exact in spirit to spc_dec.sv:
      total_sign = XOR of all signs
      min1, min2 = two smallest |LLR|; min1_idx = edge holding min1
      for each edge j:
          min_except_j = |L_j| > min1 ? min1 : (j == min1_idx ? min2 : min1)
          sign_except_j = total_sign ^ sign_j
          L_ext,j = sign_except_j ? -Ofs(min_except_j) : Ofs(min_except_j)
    """
    mag = [abs(x) for x in llr]
    sgn = [1 if x < 0 else 0 for x in llr]        # 1 = negative

    total_sign = 0
    for s in sgn:
        total_sign ^= s

    # two smallest magnitudes, first occurrence wins the min1 index (ties)
    min1, min2, min1_idx = 1 << 30, 1 << 30, 0
    for i, a in enumerate(mag):
        if a < min1:
            min2 = min1
            min1 = a
            min1_idx = i
        elif a < min2:
            min2 = a

    extr = []
    for j in range(len(llr)):
        if mag[j] > min1:
            me = min1
        elif j == min1_idx:
            me = min2
        else:
            me = min1
        se = total_sign ^ sgn[j]
        val = -ofs(me) if se else ofs(me)
        extr.append(qu(val))
    return extr


# ---------------- full decode (channel + extrinsic -> hard decision) ----------
def spc_decode(llr):
    """APP = chan + extrinsic (saturating), hard decision 1 if APP < 0."""
    extr = spc_soft_decode(llr)
    dec = []
    for c, e in zip(llr, extr):
        app = qu(c + e)
        dec.append(1 if app < 0 else 0)
    return dec, extr


# ---------------- Monte-Carlo BER simulation ----------------------------------
def simulate(snr_db, n_frames, rng, verbose=False):
    bit_err = 0
    frame_err = 0
    n_bits = 0
    for _ in range(n_frames):
        data = [rng.randint(0, 1) for _ in range(N - 1)]
        cw = spc_encode(data, rng)
        llr = channel(cw, snr_db, rng)
        dec, extr = spc_decode(llr)

        if verbose:
            print(f"  tx  : {cw}")
            print(f"  llr : {llr}")
            print(f"  extr: {extr}")
            print(f"  dec : {dec}")
            print(f"  err : {[d != b for d, b in zip(dec, cw)]}")
            verbose = False  # only one frame in detail

        fe = any(d != b for d, b in zip(dec, cw))
        if fe:
            frame_err += 1
        bit_err += sum(d != b for d, b in zip(dec, cw))
        n_bits += N

    return bit_err / n_bits, frame_err / n_frames


def main():
    ap = argparse.ArgumentParser(description="Standalone soft-SPC PoC (LDPC CN mimic).")
    ap.add_argument("--snr", type=float, default=None,
                    help="single Eb/N0 [dB] point; print one decoded frame in detail")
    ap.add_argument("--frames", type=int, default=20000,
                    help="frames per SNR point for the BER sweep (default 20000)")
    ap.add_argument("--plot", action="store_true", help="draw the BER curve")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    rng = random.Random(args.seed)

    if args.snr is not None:
        print(f"=== one frame at Eb/N0 = {args.snr:.1f} dB (N={N}, {QW}-bit, OMS offset={OFFSET}) ===")
        ber, fer = simulate(args.snr, 1, rng, verbose=True)
        print(f"  (this single frame: BER={ber:.3f}, FER={fer:.3f})")
        return

    snr_points = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    print(f"=== soft-SPC BER sweep (N={N}, {QW}-bit, OMS offset={OFFSET}, "
          f"{args.frames} frames/point) ===")
    print(f"  {'Eb/N0 [dB]':>10} {'BER':>12} {'FER':>12}")
    rows = []
    for snr_db in snr_points:
        ber, fer = simulate(snr_db, args.frames, rng)
        print(f"  {snr_db:>10.1f} {ber:>12.3e} {fer:>12.3e}")
        rows.append((snr_db, ber, fer))

    if args.plot:
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            print("matplotlib not available; skipping plot.")
            return
        xs = [r[0] for r in rows]
        plt.figure(figsize=(6, 4))
        plt.semilogy(xs, [r[1] for r in rows], "o-", label="SPC soft decode BER")
        plt.semilogy(xs, [r[2] for r in rows], "s--", label="FER")
        plt.xlabel("Eb/N0 [dB]")
        plt.ylabel("BER / FER")
        plt.title(f"Soft SPC (N={N}, {QW}-bit, 2-min OMS) — LDPC CN mimic")
        plt.grid(True, which="both", ls=":")
        plt.legend()
        plt.tight_layout()
        plt.show()


if __name__ == "__main__":
    main()
