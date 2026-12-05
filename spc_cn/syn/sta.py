#!/usr/bin/env python3
"""
Static timing analysis of a Yosys-mapped netlist (write_json) with Liberty NLDM
tables. Stand-in for OpenSTA/PrimeTime (not available in this environment).

Model
  * Ideal clock (no skew, no clock tree) plus a user clock uncertainty.
  * Launch: DFF clk->Q arc (clock slew --clk-slew) at the actual Q load.
    Primary inputs: arrival 0 with slew --in-slew (here they only feed DFFs).
  * Propagation: per arc delay/transition tables, rise/fall separately,
    honouring timing_sense; load = fan-out pin caps + wire-load model cap.
    Worst (latest) arrival and its slew per net and edge.
  * Capture: DFF D setup_rising constraint at (D slew, clock slew).
    Required = period - uncertainty - setup.
  * No wire RC delay (only wire cap), no OCV/derates, no hold check.

usage: sta.py --json net.json --lib lib.lib --period 3.030 [--uncert 0.0]
       (times in ns on the command line; converted to library time units)
"""
import argparse
import json
import sys

from power_est import Lib, _interp1


def lookup(tb, x_slew, x_load, rel_slew=None):
    """NLDM lookup. Maps template variables: *capacitance* -> load,
    related_pin_transition -> rel_slew, other transitions -> x_slew."""
    v = tb["v"]
    vars_ = tb["vars"]

    def arg(name):
        if "capacitance" in name:
            return x_load
        if "related" in name and rel_slew is not None:
            return rel_slew
        return x_slew
    if len(v) == 1 and len(v[0]) == 1:
        return v[0][0]
    if tb["i2"] is None:
        row = v[0] if len(v) == 1 else [r[0] for r in v]
        a, b, t = _interp1(tb["i1"], arg(vars_[0]) if vars_ else x_slew)
        return row[a] + t * (row[b] - row[a])
    x1 = arg(vars_[0]) if vars_ else x_slew
    x2 = arg(vars_[1]) if len(vars_) > 1 else x_load
    a, b, t = _interp1(tb["i1"], x1)
    c, d, u = _interp1(tb["i2"], x2)
    r0 = v[a][c] + u * (v[a][d] - v[a][c])
    r1 = v[b][c] + u * (v[b][d] - v[b][c])
    return r0 + t * (r1 - r0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--lib", action="append", required=True)
    ap.add_argument("--period", type=float, required=True, help="ns")
    ap.add_argument("--uncert", type=float, default=0.0, help="clock uncertainty, ns")
    ap.add_argument("--clk-slew", type=float, default=0.05, help="ns")
    ap.add_argument("--in-slew", type=float, default=0.05, help="ns")
    ap.add_argument("--clk", default="clk")
    ap.add_argument("--paths", type=int, default=1)
    ap.add_argument("--report-json", default=None)
    a = ap.parse_args()

    lib = Lib(a.lib)
    # library time unit: Nangate 1ns, ASAP7 1ps
    import re
    with open(a.lib[0]) as f:
        head = f.read(20000)
    tu = 1000.0 if re.search(r'time_unit\s*:\s*"?1ps', head) else 1.0
    period, unc = a.period * tu, a.uncert * tu
    cslew, islew = a.clk_slew * tu, a.in_slew * tu

    nj = json.load(open(a.json))
    mod = next(m for m in nj["modules"].values() if m.get("attributes", {}).get("top"))
    cells = mod["cells"]
    clkbit = mod["ports"][a.clk]["bits"][0]

    drivers, loads = {}, {}
    for cn, c in cells.items():
        lc = lib.cells[c["type"]]
        for p, bits in c["connections"].items():
            for b in bits:
                if isinstance(b, str):
                    continue
                if lc["pins"][p]["dir"] == "output":
                    drivers[b] = (cn, p)
                else:
                    loads.setdefault(b, []).append((cn, p))

    def load_cap(b):
        ld = loads.get(b, [])
        return sum(lib.cells[cells[cn]["type"]]["pins"][p]["cap"] for cn, p in ld) + lib.wire_cap(len(ld))

    # arrival[(net, edge)] = (time, slew, (from_net, from_edge, cell))
    arr = {}
    for pname, pd in mod["ports"].items():
        if pd["direction"] == "input" and pname != a.clk:
            for b in pd["bits"]:
                if not isinstance(b, str):
                    arr[(b, "r")] = (0.0, islew, None)
                    arr[(b, "f")] = (0.0, islew, None)

    # topo order of combinational cells; DFF outputs are start points
    is_ff = {cn: lib.cells[c["type"]]["ff"] is not None for cn, c in cells.items()}
    for cn, c in cells.items():
        if not is_ff[cn]:
            continue
        lc = lib.cells[c["type"]]
        for p, bits in c["connections"].items():
            pin = lc["pins"][p]
            if pin["dir"] != "output":
                continue
            b = bits[0]
            L = load_cap(b)
            for arc in pin["timing"]:
                if arc["type"] != "rising_edge":
                    continue
                for e, dt, st in (("r", "cell_rise", "rise_transition"), ("f", "cell_fall", "fall_transition")):
                    if dt in arc:
                        t = lookup(arc[dt], cslew, L)
                        s = lookup(arc[st], cslew, L)
                        if (b, e) not in arr or arr[(b, e)][0] < t:
                            arr[(b, e)] = (t, s, (None, "clk", cn))

    indeg, succ = {}, {}
    for cn, c in cells.items():
        if is_ff[cn]:
            continue
        lc = lib.cells[c["type"]]
        deps = set()
        for p, bits in c["connections"].items():
            if lc["pins"][p]["dir"] == "input":
                for b in bits:
                    if b in drivers and not is_ff[drivers[b][0]]:
                        deps.add(drivers[b][0])
        indeg[cn] = len(deps)
        for d in deps:
            succ.setdefault(d, []).append(cn)
    ready = [cn for cn, d in indeg.items() if d == 0]
    order = []
    while ready:
        cn = ready.pop()
        order.append(cn)
        for s_ in succ.get(cn, []):
            indeg[s_] -= 1
            if indeg[s_] == 0:
                ready.append(s_)
    if len(order) != len(indeg):
        sys.exit("combinational loop")

    for cn in order:
        c = cells[cn]
        lc = lib.cells[c["type"]]
        conn = c["connections"]
        for p, bits in conn.items():
            pin = lc["pins"][p]
            if pin["dir"] != "output":
                continue
            ob = bits[0]
            L = load_cap(ob)
            for arc in pin["timing"]:
                if arc["type"] not in ("combinational", "combinational_rise", "combinational_fall"):
                    continue
                ib = conn[arc["rel"]][0]
                if isinstance(ib, str):
                    continue
                sense = arc["sense"]
                for oe, dt, st in (("r", "cell_rise", "rise_transition"), ("f", "cell_fall", "fall_transition")):
                    if dt not in arc:
                        continue
                    ies = {"positive_unate": [oe], "negative_unate": ["f" if oe == "r" else "r"]}.get(sense, ["r", "f"])
                    for ie in ies:
                        if (ib, ie) not in arr:
                            continue
                        t0, s0, _ = arr[(ib, ie)]
                        t = t0 + lookup(arc[dt], s0, L)
                        s = lookup(arc[st], s0, L)
                        if (ob, oe) not in arr or arr[(ob, oe)][0] < t:
                            arr[(ob, oe)] = (t, s, (ib, ie, cn))

    # endpoints: DFF D pins
    ends = []
    for cn, c in cells.items():
        if not is_ff[cn]:
            continue
        lc = lib.cells[c["type"]]
        for p, bits in c["connections"].items():
            pin = lc["pins"][p]
            if pin["dir"] != "input" or pin["clock"] or p == lc["ff"]["clk"].replace('"', ""):
                continue
            b = bits[0]
            for arc in pin["timing"]:
                if arc["type"] != "setup_rising":
                    continue
                for e, ct in (("r", "rise_constraint"), ("f", "fall_constraint")):
                    if (b, e) not in arr or ct not in arc:
                        continue
                    t, s, _ = arr[(b, e)]
                    setup = lookup(arc[ct], s, 0.0, rel_slew=cslew)
                    req = period - unc - setup
                    ends.append((req - t, t, setup, b, e, cn))
    ends.sort()
    ws = ends[0]
    print(f"period={period/tu:.3f} ns  uncertainty={unc/tu:.3f} ns  endpoints={len(set(x[5] for x in ends))} DFF D pins")
    print(f"WORST SLACK = {ws[0]/tu:+.3f} ns   (data arrival {ws[1]/tu:.3f} ns, setup {ws[2]/tu:.3f} ns, endpoint {ws[5]})")
    nviol = len({x[5] for x in ends if x[0] < 0})
    fmax = 1e3 / ((ws[1] + ws[2] + unc) / tu)
    print(f"violating endpoints: {nviol}   fmax ~ {fmax:.0f} MHz")
    # trace the worst path
    path = []
    key = (ws[3], ws[4])
    while key and key in arr:
        t, s, frm = arr[key]
        if frm is None:
            path.append(("input", key, t))
            break
        ib, ie, cn = frm
        path.append((cells[cn]["type"], key, t))
        if ib is None:
            break
        key = (ib, ie)
    path.reverse()
    print(f"critical path: {len(path)} stages")
    for typ, (b, e), t in path:
        print(f"   {t/tu:7.3f} ns  {e}  {typ}")
    if a.report_json:
        json.dump({"period_ns": period / tu, "uncert_ns": unc / tu, "wns_ns": ws[0] / tu,
                   "arrival_ns": ws[1] / tu, "setup_ns": ws[2] / tu, "violating_endpoints": nviol,
                   "path_stages": len(path), "fmax_mhz": 1e3 / ((ws[1] + ws[2] + unc) / tu)},
                  open(a.report_json, "w"), indent=1)


if __name__ == "__main__":
    main()
