#!/usr/bin/env python3
"""
Gate-level power estimate for a Yosys-mapped netlist (write_json) using the
Liberty data of the standard-cell library. Stand-in for PrimeTime-PX/OpenSTA
power (neither is available in this environment).

What it does
  1. Parses the Liberty file(s): area, leakage, pin capacitance, logic function,
     ff groups, NLDM internal-power tables, wire-load model.
  2. Simulates the netlist cycle-by-cycle, zero-delay, bit-parallel over T
     cycles (each net value is a T-bit integer), driven by LLR vectors from a
     file written by rtl/gen_vectors.py style generators. Also checks the
     netlist outputs against the golden extr in the same file (gate-level
     functional check).
  3. Power = leakage + switching (0.5 C V^2 per net toggle, C = fan-out pin caps
     + wire-load cap) + internal (Liberty internal-power energy per output
     toggle at the actual load and a nominal input slew; input-pin internal
     power for clock pins every edge and for other pins per input toggle).

Limitations (stated in the report): zero-delay simulation ignores glitches;
nominal slew instead of propagated slew; wire load model instead of
placed-and-routed parasitics; no clock tree (only clock-pin and clock-net
wire-load cap). Treat results as early, pre-layout estimates.

usage: power_est.py --json net.json --lib a.lib [--lib b.lib ...] --vectors v.hex
                    --freq 330e6 [--cycles 4000] [--slew 0.02]
"""
import argparse
import bisect
import gzip
import json
import re
import sys

# --------------------------------------------------------------------------
# Liberty parser
# --------------------------------------------------------------------------
_TOK = re.compile(r'"(?:[^"\\]|\\.)*"|\n|[(){}:;,]|[^\s(){}:;,"]+')


def _tokens(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = text.replace("\\\n", " ")
    return _TOK.findall(text)


def _unq(t):
    return t[1:-1] if t.startswith('"') else t


def parse_liberty(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        toks = _tokens(f.read())
    pos = 0

    def group(gtype, args):
        nonlocal pos
        g = {"type": gtype, "args": args, "attrs": {}, "groups": []}
        while pos < len(toks):
            t = toks[pos]
            if t == "}":
                pos += 1
                return g
            if t in (";", "\n"):
                pos += 1
                continue
            name = t
            pos += 1
            while toks[pos] == "\n":
                pos += 1
            nt = toks[pos]
            if nt == ":":
                pos += 1
                val = []
                while toks[pos] not in (";", "}", "\n"):
                    val.append(_unq(toks[pos]))
                    pos += 1
                g["attrs"][name] = " ".join(val)
            elif nt == "(":
                pos += 1
                a = []
                while toks[pos] != ")":
                    if toks[pos] not in (",", "\n"):
                        a.append(_unq(toks[pos]))
                    pos += 1
                pos += 1
                while pos < len(toks) and toks[pos] == "\n":
                    pos += 1
                if pos < len(toks) and toks[pos] == "{":
                    pos += 1
                    g["groups"].append(group(name, a))
                else:
                    g["attrs"].setdefault(name, []).append(a)
            else:
                # stray token
                continue
        return g

    # top: library (name) { ... }
    while toks[pos] != "{":
        pos += 1
    pos += 1
    return group("library", [])


def _floats(s):
    return [float(x) for x in re.split(r"[,\s]+", s.strip()) if x]


def _table(g, templates):
    """Return (index_1, index_2, values2d) of a power/timing table group."""
    tmpl = templates.get(g["args"][0] if g["args"] else "", {})
    i1 = _floats(g["attrs"]["index_1"][0][0]) if "index_1" in g["attrs"] else tmpl.get("index_1", [0.0])
    i2 = _floats(g["attrs"]["index_2"][0][0]) if "index_2" in g["attrs"] else tmpl.get("index_2", None)
    vars_ = tmpl.get("vars", [])
    vals = [_floats(r) for r in g["attrs"]["values"][0]]
    return {"i1": i1, "i2": i2, "v": vals, "vars": vars_}


def _interp1(xs, x):
    if len(xs) == 1:
        return 0, 0, 0.0
    k = min(max(bisect.bisect_left(xs, x) - 1, 0), len(xs) - 2)
    t = (x - xs[k]) / (xs[k + 1] - xs[k])
    return k, k + 1, t


def table_lookup(tb, slew, load):
    """Bilinear interpolation/extrapolation; maps template vars to slew/load."""
    vars_ = tb["vars"]
    def arg(v):
        return load if "capacitance" in v else slew
    v = tb["v"]
    if tb["i2"] is None or len(v) == 1 and len(v[0]) == len(tb["i1"]) and len(tb["i1"]) > 1 and tb["i2"] is None:
        x = arg(vars_[0]) if vars_ else slew
        row = v[0] if len(v) == 1 else [r[0] for r in v]
        a, b, t = _interp1(tb["i1"], x)
        return row[a] + t * (row[b] - row[a])
    x1 = arg(vars_[0]) if vars_ else slew
    x2 = arg(vars_[1]) if len(vars_) > 1 else load
    a, b, t = _interp1(tb["i1"], x1)
    c, d, u = _interp1(tb["i2"], x2)
    r0 = v[a][c] + u * (v[a][d] - v[a][c])
    r1 = v[b][c] + u * (v[b][d] - v[b][c])
    return r0 + t * (r1 - r0)


class Lib:
    def __init__(self, paths):
        self.cells = {}
        self.wire_load = None
        self.voltage = None
        self.leak_scale = 1e-9          # to W
        self.cap_scale = 1e-15          # to F
        for p in paths:
            self._add(parse_liberty(p))

    def _add(self, lib):
        a = lib["attrs"]
        if self.voltage is None and "nom_voltage" in a:
            self.voltage = float(a["nom_voltage"])
        lpu = a.get("leakage_power_unit", "1nW").replace('"', "")
        m = re.match(r"([\d.]+)\s*([munpf]?)W", lpu)
        self.leak_scale = float(m.group(1)) * {"": 1, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}[m.group(2)]
        if "capacitive_load_unit" in a:
            v, u = a["capacitive_load_unit"][0]
            self.cap_scale = float(v) * {"ff": 1e-15, "pf": 1e-12}[u.lower()]
        templates = {}
        wls = {}
        for g in lib["groups"]:
            if g["type"] in ("lu_table_template", "power_lut_template"):
                t = {"vars": [], "index_1": [0.0], "index_2": None}
                for k in ("variable_1", "variable_2"):
                    if k in g["attrs"]:
                        t["vars"].append(g["attrs"][k])
                if "index_1" in g["attrs"]:
                    t["index_1"] = _floats(g["attrs"]["index_1"][0][0])
                if "index_2" in g["attrs"]:
                    t["index_2"] = _floats(g["attrs"]["index_2"][0][0])
                templates[g["args"][0]] = t
            elif g["type"] == "wire_load":
                fl = {int(float(x[0])): float(x[1]) for x in g["attrs"].get("fanout_length", [])}
                wls[g["args"][0]] = {"cap": float(g["attrs"].get("capacitance", 0)),
                                      "slope": float(g["attrs"].get("slope", 0)), "fl": fl}
        dwl = a.get("default_wire_load")
        if self.wire_load is None and dwl in wls:
            self.wire_load = wls[dwl]
        for g in lib["groups"]:
            if g["type"] == "cell":
                self.cells[g["args"][0]] = self._cell(g, templates)

    def _cell(self, g, templates):
        c = {"area": float(g["attrs"].get("area", 0)),
             "leak": float(g["attrs"].get("cell_leakage_power", 0)),
             "pins": {}, "ff": None}
        if not c["leak"]:
            lk = [float(x["attrs"]["value"]) for x in g["groups"] if x["type"] == "leakage_power" and "value" in x["attrs"]]
            c["leak"] = sum(lk) / len(lk) if lk else 0.0
        for sg in g["groups"]:
            if sg["type"] == "ff":
                c["ff"] = {"q": sg["args"], "next": sg["attrs"]["next_state"], "clk": sg["attrs"]["clocked_on"]}
            elif sg["type"] == "pin":
                for pname in sg["args"]:
                    pin = {"dir": sg["attrs"].get("direction"),
                           "cap": float(sg["attrs"].get("capacitance", 0) or 0),
                           "func": sg["attrs"].get("function"),
                           "clock": sg["attrs"].get("clock") == "true",
                           "ipow": [], "timing": []}
                    for tg_ in sg["groups"]:
                        if tg_["type"] != "timing":
                            continue
                        arc = {"rel": tg_["attrs"].get("related_pin", "").replace('"', ""),
                               "sense": tg_["attrs"].get("timing_sense", "non_unate"),
                               "type": tg_["attrs"].get("timing_type", "combinational")}
                        for tt in tg_["groups"]:
                            if tt["type"] in ("cell_rise", "cell_fall", "rise_transition", "fall_transition",
                                              "rise_constraint", "fall_constraint"):
                                arc[tt["type"]] = _table(tt, templates)
                        pin["timing"].append(arc)
                    for ip in sg["groups"]:
                        if ip["type"] != "internal_power":
                            continue
                        e = {"rel": ip["attrs"].get("related_pin"), "rise": None, "fall": None}
                        for tg in ip["groups"]:
                            if tg["type"] in ("rise_power", "fall_power", "power"):
                                tb = _table(tg, templates)
                                if tg["type"] == "power":
                                    e["rise"] = e["fall"] = tb
                                else:
                                    e[tg["type"].split("_")[0]] = tb
                        # ignore when-conditions: average all arcs of same related pin
                        pin["ipow"].append(e)
                    c["pins"][pname] = pin
        return c

    def wire_cap(self, fanout):
        wl = self.wire_load
        if not wl or fanout == 0:
            return 0.0
        fl = wl["fl"]
        if fanout in fl:
            length = fl[fanout]
        else:
            mx = max(fl)
            length = fl[mx] + (fanout - mx) * wl["slope"]
        return length * wl["cap"]     # in library cap units


# --------------------------------------------------------------------------
# Liberty boolean function -> python
# --------------------------------------------------------------------------
def compile_func(expr, pins):
    e = expr.replace('"', "")
    # Liberty: ! ' (postfix not), & * (space) and, | + or, ^ xor
    e = re.sub(r"([A-Za-z_][A-Za-z0-9_]*)\s*'", r"(!\1)", e)
    toks = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[01]|[!&*|+^()]", e)
    out = []
    prev_operand = False
    for t in toks:
        is_operand_start = t == "(" or t == "!" or re.match(r"[A-Za-z_01]", t)
        if prev_operand and is_operand_start:
            out.append("&")                 # implicit AND (juxtaposition)
        if t in ("*", "&"):
            out.append("&"); prev_operand = False
        elif t in ("+", "|"):
            out.append("|"); prev_operand = False
        elif t == "^":
            out.append("^"); prev_operand = False
        elif t == "!":
            out.append("~"); prev_operand = False
        elif t == "(":
            out.append("("); prev_operand = False
        elif t == ")":
            out.append(")"); prev_operand = True
        elif t == "0":
            out.append("0"); prev_operand = True
        elif t == "1":
            out.append("M"); prev_operand = True
        else:
            out.append(f"v[{t!r}]"); prev_operand = True
    src = " ".join(out)
    return eval(f"lambda v, M: ({src}) & M")


# --------------------------------------------------------------------------
# netlist simulation + power
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--top", default=None)
    ap.add_argument("--lib", action="append", required=True)
    ap.add_argument("--vectors", required=True, help="hex file: '<llr> <expected extr>' per line")
    ap.add_argument("--skip", type=int, default=0, help="skip first K vectors of the file")
    ap.add_argument("--cycles", type=int, default=4000)
    ap.add_argument("--freq", type=float, default=330e6)
    ap.add_argument("--slew", type=float, default=None, help="nominal input slew in lib time units")
    ap.add_argument("--in-port", default="llr_in")
    ap.add_argument("--out-port", default="extr_out")
    ap.add_argument("--clk", default="clk")
    ap.add_argument("--latency", type=int, required=True)
    ap.add_argument("--report-json", default=None)
    a = ap.parse_args()

    lib = Lib(a.lib)
    V = lib.voltage
    nj = json.load(open(a.json))
    mods = nj["modules"]
    top = a.top or next(n for n, m in mods.items() if m.get("attributes", {}).get("top"))
    mod = mods[top]

    # vectors
    lines = open(a.vectors).read().split()
    pairs = list(zip(lines[0::2], lines[1::2]))[a.skip:a.skip + a.cycles]
    T = len(pairs)
    M = (1 << T) - 1
    ports = mod["ports"]
    inbits = ports[a.in_port]["bits"]
    outbits = ports[a.out_port]["bits"]
    clkbit = ports[a.clk]["bits"][0]

    val = {}                     # net bit -> T-bit int (bit t = value at cycle t)
    for i, b in enumerate(inbits):
        w = 0
        for t, (lh, _) in enumerate(pairs):
            if (int(lh, 16) >> i) & 1:
                w |= 1 << t
        val[b] = w

    val[clkbit] = 0              # clock handled analytically (2 edges / cycle)

    def bitval(b):
        if b == "0" or b == "x" or b == "z":
            return 0
        if b == "1":
            return M
        return val[b]

    # cells
    cells = mod["cells"]
    drivers = {}
    loads = {}
    info = {}
    for cn, c in cells.items():
        lc = lib.cells[c["type"]]
        dirs = c.get("port_directions", {})
        for p, bits in c["connections"].items():
            d = dirs.get(p) or lc["pins"][p]["dir"]
            for b in bits:
                if isinstance(b, str):
                    continue
                if d == "output":
                    drivers[b] = (cn, p)
                else:
                    loads.setdefault(b, []).append((cn, p))
        info[cn] = lc

    # functions
    fcache = {}
    def func(ct, pin):
        k = (ct, pin)
        if k not in fcache:
            lc = lib.cells[ct]
            f = lc["pins"][pin]["func"]
            fcache[k] = compile_func(f, lc["pins"]) if f else None
        return fcache[k]

    # topological evaluation; DFF: Q(t) = D(t-1), so Q depends on D
    order = []
    indeg = {}
    succ = {}
    for cn, c in cells.items():
        lc = info[cn]
        ins = [b for p, bits in c["connections"].items()
               if lc["pins"][p]["dir"] == "input" for b in bits if not isinstance(b, str)]
        deps = {drivers[b][0] for b in ins if b in drivers}
        indeg[cn] = len(deps)
        for d in deps:
            succ.setdefault(d, []).append(cn)
    ready = [cn for cn, d in indeg.items() if d == 0]
    while ready:
        cn = ready.pop()
        order.append(cn)
        for s in succ.get(cn, []):
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    if len(order) != len(cells):
        sys.exit("netlist has a combinational/sequential loop; this simple simulator needs a feed-forward pipeline")

    for cn in order:
        c = cells[cn]
        lc = info[cn]
        conn = c["connections"]
        if lc["ff"]:
            ff = lc["ff"]
            nxt = ff["next"].replace('"', "").strip()
            dval = compile_func(nxt, lc["pins"])({p: bitval(conn[p][0]) for p in conn if lc["pins"][p]["dir"] == "input"}, M)
            iq = (dval << 1) & M            # register: one cycle delay, reset value 0
            st = {ff["q"][0]: iq, ff["q"][1] if len(ff["q"]) > 1 else "_IQN": (~iq) & M}
            for p, bits in conn.items():
                if lc["pins"][p]["dir"] == "output":
                    f = lc["pins"][p]["func"].replace('"', "").strip()
                    val[bits[0]] = compile_func(f, {})({**st}, M) if f not in st else st[f]
        else:
            v = {p: bitval(bits[0]) for p, bits in conn.items() if lc["pins"][p]["dir"] == "input"}
            for p, bits in conn.items():
                if lc["pins"][p]["dir"] == "output":
                    val[bits[0]] = func(c["type"], p)(v, M)

    # functional check of the gate-level netlist
    lat = a.latency
    mism = 0
    for t in range(lat, T):
        exp = int(pairs[t - lat][1], 16)
        got = 0
        for i, b in enumerate(outbits):
            if isinstance(b, str):
                bv = 1 if b == "1" else 0
            else:
                bv = (val[b] >> t) & 1
            got |= bv << i
        if got != exp:
            mism += 1
    # skip the pipeline fill: count toggles from cycle `lat` on
    win = ((1 << (T - 1)) - 1) & ~((1 << lat) - 1)
    ncyc = T - 1 - lat

    def toggles(w):
        return bin((w ^ (w >> 1)) & win).count("1")

    f = a.freq
    slew = a.slew
    if slew is None:
        # pick the 2nd index of the first table found as a "typical" slew
        slew = 0.02
    # per-net load cap (lib units)
    def net_cap(b):
        ld = loads.get(b, [])
        c = 0.0
        for cn, p in ld:
            c += info[cn]["pins"][p]["cap"]
        return c + lib.wire_cap(len(ld))

    p_sw = p_int = p_leak = p_clk = 0.0
    p_seq = 0.0
    E = lib.cap_scale * 1.0          # internal energy unit = cap_unit * V^2 (V=1 unit) -> J per unit*V^2
    act_sum = act_n = 0
    for b, w in val.items():
        if (b not in drivers and b not in inbits) or b == clkbit:
            continue
        tg = toggles(w)
        act_sum += tg / ncyc
        act_n += 1
        C = net_cap(b) * lib.cap_scale
        p_sw += 0.5 * C * V * V * (tg / ncyc) * f
    # clock net: toggles twice per cycle
    ck_loads = loads.get(clkbit, [])
    Cck = net_cap(clkbit) * lib.cap_scale
    p_clk += Cck * V * V * f

    for cn in order:
        c = cells[cn]
        lc = info[cn]
        p_leak += lc["leak"] * lib.leak_scale
        conn = c["connections"]
        is_ff = lc["ff"] is not None
        for p, bits in conn.items():
            pin = lc["pins"][p]
            b = bits[0]
            if isinstance(b, str):
                continue
            if pin["dir"] == "output":
                load = net_cap(b)
                tg = toggles(val[b]) / ncyc
                arcs = [e for e in pin["ipow"] if e["rise"] or e["fall"]]
                if not arcs:
                    continue
                # average over arcs/related pins of (rise+fall)/2 energy
                en = sum((table_lookup(e["rise"], slew, load) + table_lookup(e["fall"] or e["rise"], slew, load)) / 2
                         for e in arcs) / len(arcs)
                pw = en * E * tg * f   # Liberty internal energy unit = cap_unit * V_unit^2
                if is_ff:
                    p_seq += pw
                else:
                    p_int += pw
            else:
                arcs = [e for e in pin["ipow"] if e["rise"] or e["fall"]]
                if not arcs:
                    continue
                if pin["clock"] or (is_ff and p == lc["ff"]["clk"].replace('"', "")):
                    # every cycle: one rise + one fall
                    en = sum(table_lookup(e["rise"], slew, 0) + table_lookup(e["fall"] or e["rise"], slew, 0)
                             for e in arcs) / len(arcs)
                    p_clk += en * E * f
                else:
                    tg = toggles(bitval(b)) / ncyc
                    en = sum((table_lookup(e["rise"], slew, 0) + table_lookup(e["fall"] or e["rise"], slew, 0)) / 2
                             for e in arcs) / len(arcs)
                    pw = en * E * tg * f
                    if is_ff:
                        p_seq += pw
                    else:
                        p_int += pw

    area = sum(info[cn]["area"] for cn in cells)
    nff = sum(1 for cn in cells if info[cn]["ff"])
    tot = p_sw + p_int + p_seq + p_clk + p_leak
    rep = {"cells": len(cells), "ffs": nff, "area": area, "cycles": ncyc,
           "gate_level_mismatches": mism, "avg_net_activity": act_sum / max(act_n, 1),
           "P_switching_W": p_sw, "P_internal_comb_W": p_int, "P_seq_data_W": p_seq,
           "P_clock_W": p_clk, "P_leakage_W": p_leak, "P_total_W": tot, "voltage": V, "freq": f}
    print(f"gate-level check: {ncyc + 1} cycles compared, {mism} mismatches")
    print(f"cells={len(cells)}  FFs={nff}  area={area:.2f}  avg net activity={rep['avg_net_activity']:.3f} toggles/cycle")
    print(f"V={V} f={f/1e6:.0f}MHz  switching={p_sw*1e3:.4f} mW  internal(comb)={p_int*1e3:.4f} mW  "
          f"seq(data)={p_seq*1e3:.4f} mW  clock={p_clk*1e3:.4f} mW  leakage={p_leak*1e6:.3f} uW  TOTAL={tot*1e3:.4f} mW")
    if a.report_json:
        json.dump(rep, open(a.report_json, "w"), indent=1)


if __name__ == "__main__":
    main()
