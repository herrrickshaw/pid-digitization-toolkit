"""Stage 3. Sheets -> plant-wide deliverables (plain lists of dicts)."""
import re
from collections import defaultdict
from .isa import decode

TRIP = re.compile(r"(HH|LL)$|^[A-Z]S[HL]")
def src(S, o): return dict(Drawing=S["dwg"], Rev=S["rev"], X=round(o["at"][0]), Y=round(o["at"][1]))
def found(o): return {"Found by": o["found"]} if o.get("found") else {}
def join(xs): return ", ".join(dict.fromkeys(str(x) for x in xs if x))

def number(x):
    """Leading number of a register value ("20 m3" -> 20.0), or None."""
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(x or "")); return float(m[1]) if m else None

def build(sheets, reg, cfg):
    D = {}; eq_reg = {r["tag"]: r for r in reg.get("equipment", [])}; in_reg = {r["tag"]: r for r in reg.get("instruments", [])}
    # --- line list: one row per line number, merged across sheets
    by = defaultdict(list)
    for S in sheets:
        for l in S["lines"]: by[l["tag"] or f"(no number) {S['dwg']}@{round(l['at'][0])},{round(l['at'][1])}"].append((S, l))
    nv = defaultdict(int)
    for S in sheets:
        for v in S["valves"]: nv[v["line"]] += 1
    rows = []
    for tag, L in sorted(by.items()):
        S0, l0 = L[0]; pc = cfg["pipe_classes"].get(l0.get("spec"), {})
        real = lambda k, bad: [l.get(k) for S, l in L if l.get(k) and not l[k].startswith("P&ID-")] or [l.get(k) for S, l in L if l.get(k)]
        rows.append({"Line number": tag, "Size (in)": l0.get("size"), "Fluid": l0.get("fluid"), "Service": cfg["fluids"].get(l0.get("fluid"), ""),
            "Pipe class": l0.get("spec"), "Material": pc.get("material", ""), "Rating": pc.get("rating", ""), "Insulation": l0.get("insul"),
            "Insulation type": str(cfg["insulation"].get(l0.get("insul"), "")), "Scope": l0["status"], "From": join(real("frm", 0)), "To": join(real("to", 0)),
            "Flow direction": "Arrow found" if any(l.get("directed") for S, l in L) else "Not confirmed", "Valves on line": nv.get(tag, 0),
            "Design P (barg)": None, "Design T (C)": None, "Drawings": join(S["dwg"] for S, l in L), "X": round(l0["at"][0]), "Y": round(l0["at"][1])})
    D["Line List"] = rows
    sz = {r["Line number"]: r for r in rows}
    def ln(v): return v["line"] or " / ".join(x for x in dict.fromkeys(v.get("runs") or []) if x)
    D["Valve List"] = [{"Tag": v["tag"] or "(untagged)", "Group": cfg["valve_groups"].get(v["cls"], ""), "Type": cfg["valve_types"].get(v["cls"], "Valve symbol, no tag"),
        "Line number": " / ".join(x for x in dict.fromkeys(v.get("runs") or []) if x) if v.get("breaks") else ln(v), "Size (in)": sz.get(ln(v).split(" / ")[0], {}).get("Size (in)"),
        "Pipe class": sz.get(ln(v).split(" / ")[0], {}).get("Pipe class"), "Set point": in_reg.get(v["tag"], {}).get("setpoint", ""), "Scope": v["status"], **found(v), **src(S, v)} for S in sheets for v in S["valves"]]
    D["Specialty Items"] = [{"Tag": v["tag"] or "(untagged)", "Type": cfg["specialty_types"].get(v["cls"], ""), "Line number": v.get("line"),
        "Size (in)": sz.get(v.get("line"), {}).get("Size (in)"), "Scope": v["status"], **found(v), **src(S, v)} for S in sheets for v in S["specialties"]]
    D["Tie-in List"] = [{"Tie-in": t["tag"] or "(untagged)", "Existing line": t.get("header"), "New line": t.get("branch"), "Existing size": sz.get(t.get("header"), {}).get("Size (in)"),
        "New size": sz.get(t.get("branch"), {}).get("Size (in)"), "Pipe class": sz.get(t.get("header"), {}).get("Pipe class"), "Method / shutdown need": None, **src(S, t)} for S in sheets for t in S["tieins"]]
    dem = []
    for S in sheets:
        for l in S["lines"]:
            if l["status"] == "demolish": dem.append({"Item": l["tag"] or "(no number)", "Kind": "Line", "Remove from": l.get("frm"), "Remove to": l.get("to"), "Note on drawing": "Yes" if l.get("demolish_note") else "No", "Isolation before removal": None, **src(S, l)})
        for k, n in (("valves", "Valve"), ("specialties", "Specialty"), ("equipment", "Equipment"), ("instruments", "Instrument")):
            for o in S[k]:
                if o["status"] == "demolish": dem.append({"Item": o["tag"] or "(untagged)", "Kind": n, "Remove from": o.get("line") or o.get("loc") or "", "Remove to": "", "Note on drawing": "", "Isolation before removal": None, **src(S, o)})
    D["Demolition List"] = dem
    data = {e["tag"]: e for S in sheets for e in S["equipment_data"]}
    out = []
    for S in sheets:
        for e in S["equipment"]:
            d, r = data.get(e["tag"], {}), eq_reg.get(e["tag"], {}); f = number
            out.append({"Tag": e["tag"] or "(untagged)", "Type": cfg["equipment_types"].get(e.get("cls"), ""), "Service": d.get("service", ""), "P&ID capacity": f(d.get("cap")),
                "Datasheet capacity": f(r.get("capacity")), "Unit": d.get("unit", ""), "P&ID design P (barg)": f(d.get("dp")), "Datasheet design P (barg)": f(r.get("design_p")),
                "P&ID design T (C)": f(d.get("dt")), "Datasheet design T (C)": f(r.get("design_t")), "Match": None, "Connected lines": join(e.get("lines", [])), "Scope": e["status"], **found(e), **src(S, e)})
    D["Equipment Index"] = sorted(out, key=lambda r: r["Tag"])
    D["Instrument Index"] = sorted([{"Tag": i["tag"] or "(unread)", "Function": i.get("fn"), "Measures": decode(i.get("fn"))[0], "Does": decode(i.get("fn"))[1], "Loop": f"{i['fn'][0]}-{i['loop']}" if i.get("fn") else "", "Location": i.get("loc") or "Control system",
        "In datasheet register": "Yes" if i["tag"] in in_reg else "No", "Range": in_reg.get(i["tag"], {}).get("range", ""), "Set point": in_reg.get(i["tag"], {}).get("setpoint", ""), "Scope": i["status"], **found(i), **src(S, i)}
        for S in sheets for i in S["instruments"]], key=lambda r: r["Tag"])
    # --- cause and effect: follow signal lines through each interlock
    ce, loops = [], []
    for S in sheets:
        if S["kind"] == "scan": continue                  # no signal lines from OCR, so no logic is claimed
        adj = defaultdict(set)
        for a, b in S["signals"]:
            a, b = tuple(a), tuple(b); adj[a].add(b); adj[b].add(a)
        loc = {i["tag"]: i.get("loc") for i in S["instruments"]}
        for I in S["interlocks"]:
            nb = adj.get(("interlock", I["tag"]), set())
            cs = sorted(t for k, t in nb if k == "instrument" and t); ef = sorted((k, t) for k, t in nb if k in ("valve", "equipment") and t)
            for c in cs or [None]:
                for k, t in ef or [(None, None)]:
                    act = {"valve": "CLOSE (confirm fail position)", "equipment": "STOP"}.get(k, "")
                    ce.append({"Interlock": I["tag"], "Cause": c or "(none found)", "Trip condition": _cond(c, cfg), "Sensed at": loc.get(c) or "", "Trip setting": in_reg.get(c, {}).get("setpoint", ""),
                        "Effect": t or "(none found)", "Action": act, "Voting / delay / reset": None, **src(S, I)})
        groups = defaultdict(list)
        for i in S["instruments"]:
            if i["tag"] and not TRIP.search(i["fn"]): groups[(i["fn"][0], i["loop"])].append(i)
        for (m, n), G in sorted(groups.items()):
            ctl = next((i for i in G if "C" in i["fn"][1:]), None); tag = f"{m}-{n}"
            sens = [t for k, t in adj.get(("instrument", ctl["tag"]), ()) if k == "instrument"] if ctl else [i["tag"] for i in G]
            fin = [t for k, t in adj.get(("instrument", ctl["tag"]), ()) if k == "valve" and t] if ctl else []
            var = cfg["measured"].get(m, "the variable"); where = next((loc.get(s) for s in sens if loc.get(s)), None) or "(location not found)"
            vl = next((v["line"] for v in S["valves"] if v["tag"] in fin), None)
            txt = (f"{join(sens) or '(no sensor found)'} measures {var} at {where}. {ctl['tag']} compares it with the set point and adjusts {join(fin) or '(no final element found)'}" + (f" on {vl}." if vl else ".")
                   if ctl else f"{join(sens)} indicates {var} at {where}. Indication only, no control action.")
            loops.append({"Loop": tag, "Kind": "Control" if ctl else "Indication", "Sensor": join(sens), "Controller": ctl["tag"] if ctl else "", "Final element": join(fin), "Narrative (draft)": txt, "Drawing": S["dwg"], "Rev": S["rev"]})
    D["Cause & Effect"], D["Control Narratives"] = ce, loops
    for ic in {(r["Interlock"], r["Drawing"]) for r in ce}:
        R = [r for r in ce if (r["Interlock"], r["Drawing"]) == ic]; r = R[0]
        c = join(f"{x['Cause']} ({x['Trip condition']} at {x['Sensed at'] or '?'}, setting {x['Trip setting'] or 'TBC'})" for x in R)
        e = join(f"{'closes' if x['Action'].startswith('CLOSE') else 'stops'} {x['Effect']}" if x["Action"] else "has no final element shown" for x in R)
        loops.append({"Loop": r["Interlock"], "Kind": "Trip", "Sensor": join(x["Cause"] for x in R), "Controller": r["Interlock"], "Final element": join(x["Effect"] for x in R),
            "Narrative (draft)": f"On {c}, interlock {r['Interlock']} {e}. Reset, bypass and voting to be confirmed.", "Drawing": r["Drawing"], "Rev": r["Rev"]})
    loops.sort(key=lambda r: (r["Drawing"], r["Kind"], r["Loop"]))
    return D

def _cond(tag, cfg):
    if not tag: return ""
    fn = tag.split("-")[0]; lvl = "High-high" if "HH" in fn else "Low-low" if "LL" in fn else "High" if fn.endswith("H") else "Low" if fn.endswith("L") else "Trip"
    return f"{lvl} {cfg['measured'].get(fn[0], '')}".strip()
