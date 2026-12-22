"""Stage 4. Data consistency checks. Always run; findings are never silently fixed."""
from collections import defaultdict
from .deliver import TRIP, number

RULES = {  # code: (severity, what it means)
 "E01": ("High", "Sheet could not be fully read"), "E02": ("High", "Tag text not tied to any symbol or pipe"), "E03": ("Medium", "Text looks like a tag but breaks the numbering rule"),
 "E04": ("High", "OCR confidence too low"), "E05": ("High", "Same drawing number in more than one file or page"),
 "L01": ("High", "Pipe has no line number"), "L02": ("High", "Pipe carries two different line numbers"),
 "L03": ("High", "Same line sequence has different size, class or insulation"), "L04": ("High", "Pipe class not in the piping specification"), "L05": ("High", "Pipe class not allowed for this fluid"),
 "L06": ("Medium", "Pipe end is not connected to anything"), "L07": ("Medium", "Branch is larger than its header"), "L08": ("Low", "Flow direction not shown"),
 "V01": ("High", "Valve or specialty symbol has no tag"), "V02": ("High", "Tag used more than once"), "V03": ("High", "Relief valve set pressure missing or above vessel design pressure"),
 "O01": ("High", "Off-page connector has no matching connector on the other sheet"), "Q01": ("High", "Equipment is not in the datasheet register"), "Q02": ("High", "P&ID and datasheet values differ"), "Q04": ("Medium", "Register value is not a number, so it was not compared"), "Q03": ("Medium", "Datasheet exists but equipment is not on any P&ID"),
 "I01": ("Medium", "Instrument is not in the instrument register"), "I02": ("Medium", "Register instrument is not on any P&ID"), "I03": ("High", "Control loop is incomplete"), "I04": ("High", "Trip instrument is not wired to an interlock"),
 "C01": ("High", "Interlock has no cause or no effect"), "C02": ("Medium", "Trip setting missing from register"), "T01": ("High", "New-to-existing connection has no tie-in number"), "T02": ("High", "Tie-in is not at a new-to-existing connection"),
 "D01": ("Medium", "Demolition line has no demolition note")}

def run_checks(sheets, D, reg, cfg):
    F = []
    def add(code, S, item, detail, at=None):
        if code in cfg.get("skip_checks", ()): return
        F.append({"Code": code, "Severity": RULES[code][0], "Finding": RULES[code][1], "Item": str(item), "Detail": detail, "Drawing": S["dwg"] if isinstance(S, dict) else (S or ""),
                  "X": round(at[0]) if at else None, "Y": round(at[1]) if at else None, "Reviewer decision": None})
    eq = {r["tag"]: r for r in reg.get("equipment", [])}; ins = {r["tag"]: r for r in reg.get("instruments", [])}; seen = defaultdict(list)
    vec = [S for S in sheets if S["kind"] != "scan"]; names = {S["dwg"] for S in sheets}
    for S in sheets:
        if not S["title_found"]: add("E01", S, S["source"], "Drawing number not found in title block")
        if S.get("circles_ignored"): add("E02", S, "(circles)", f"{S['circles_ignored']} circle(s) on the scan had no readable tag; check for missed instruments")
        for o in S["orphans"]: add("E02", S, o["tag"], f"{o['kind']} text has no symbol nearby", o["at"])
        for u in S["unread"]: add("E03", S, u["text"], "Check against the numbering rule", u["at"])
        for k in ("lines", "valves", "equipment", "instruments"):
            for o in S[k]:
                if o.get("conf", 1) < .8: add("E04", S, o["tag"] or "(unread)", f"OCR confidence {o['conf']:.0%}", o["at"])
        for k in ("valves", "specialties", "equipment", "tieins", "interlocks", "instruments"):
            for o in S[k]:
                if o["tag"]: seen[o["tag"]].append((S, o))
                elif k in ("valves", "specialties", "tieins", "equipment"): add("V01", S, "(untagged)", f"{k[:-1] if k != 'equipment' else k} symbol", o["at"])
                else: add("E02", S, "(unread)", f"{k[:-1]} symbol text not readable", o["at"])
    for t, L in seen.items():
        if len(L) > 1: add("V02", L[1][0], t, "Also on " + ", ".join(x[0]["dwg"] for x in L[:1]), L[1][1]["at"])
    seqs = defaultdict(dict); sizes = {}
    f = size_in
    by = defaultdict(list)
    for S in sheets: by[S["dwg"]].append(S)
    for d, L in by.items():
        if len(L) > 1: add("E05", L[1], d, "Files: " + ", ".join(f"{S['source']} (rev {S['rev'] or '?'})" for S in L) + ". Keep one and rerun")
    for r in reg.get("equipment", []):
        bad = [k for k in ("capacity", "design_p", "design_t") if r.get(k) and number(r[k]) is None]
        if bad: add("Q04", "", r["tag"], ", ".join(f"{k} = {r[k]}" for k in bad))
    for S in vec:
        for l in S["lines"]:
            if not l["tag"]: add("L01", S, "(no number)", f"From {l['frm'] or '?'} to {l['to'] or '?'}", l["at"])
            if len(l["all_labels"]) > 1: add("L02", S, l["tag"], " and ".join(l["all_labels"]), l["at"])
            for e in l["ends"]:
                if e["kind"] == "open" and l["status"] != "demolish": add("L06", S, l["tag"] or "(no number)", "Open end", e["at"])
            if l["tag"] and not l["directed"] and l["status"] != "demolish": add("L08", S, l["tag"], "No flow arrow found", l["at"])
            if l["status"] == "demolish" and not l["demolish_note"]: add("D01", S, l["tag"], "Drawn as demolition only by colour", l["at"])
        L = {l["run"]: l for l in S["lines"]}
        for l in S["lines"]:
            for h in l["tee_to"]:
                a, b = l.get("size"), L[h].get("size")
                if a and b and f(a) > f(b): add("L07", S, l["tag"], f'{a}" branch on {b}" header {L[h]["tag"]}', l["at"])
    for S in sheets:
        for l in S["lines"]:
            if not l["tag"]: continue
            if l.get("seq"): seqs[l["seq"], l["fluid"]].setdefault((l["size"], l["spec"], l["insul"]), (S, l))
            pc = cfg["pipe_classes"].get(l["spec"])
            if sizes.setdefault(l["tag"], S["dwg"]) == S["dwg"]:
                if not l.get("spec"): pass
                elif not pc: add("L04", S, l["tag"], f"Class {l['spec']}", l["at"])
                elif l["fluid"] not in pc["fluids"]: add("L05", S, l["tag"], f"{l['fluid']} in class {l['spec']}", l["at"])
    for (q, fl), V in seqs.items():
        if len(V) > 1:
            S, l = list(V.values())[1]; add("L03", S, l["tag"], " vs ".join(f"{x[1]['tag']} ({x[0]['dwg']})" for x in V.values()), l["at"])
    ops = {(S["dwg"], o["dir"], o["ref"], o["line"]) for S in vec for o in S["opcs"]}
    for S in vec:
        for o in S["opcs"]:
            if (o["ref"] or "").startswith("P&ID-"):
                back = (o["ref"], "FROM" if o["dir"] == "TO" else "TO", S["dwg"], o["line"])
                if o["ref"] not in names: add("O01", S, o["ref"], f"{o['dir']} {o['ref']}: drawing not in this set", o["at"])
                elif back not in ops: add("O01", S, o["line"] or "(no number)", f"{o['dir']} {o['ref']} is not returned with the same line number", o["at"])
        st = {v["tag"]: v for v in S["valves"]}; dps = [float(e["dp"]) for e in S["equipment_data"] if e["tag"].startswith("V")]
        for t, v in st.items():
            if v["cls"] == "PSV":
                sp = number(ins.get(t, {}).get("setpoint"))
                if sp is None: add("V03", S, t, "No set pressure in register", v["at"])
                elif dps and sp > min(dps): add("V03", S, t, f"Set {sp:g} barg, vessel design {min(dps)} barg", v["at"])
        wired = {tuple(x) for ab in S["signals"] for x in ab if any(y[0] == "interlock" for y in ab)}
        for i in S["instruments"]:
            if i["tag"] and TRIP.search(i["fn"]):
                if ("instrument", i["tag"]) not in wired: add("I04", S, i["tag"], "No signal line to an interlock", i["at"])
                if not ins.get(i["tag"], {}).get("setpoint") and i["tag"] in ins: add("C02", S, i["tag"], "Set point blank", i["at"])
        for u in S["untied"]: add("T01", S, u["line"] or "(no number)", "New line meets existing line", u["at"])
        for t in S["tieins"]:
            if not (t["header_status"] == "existing" and t["branch_status"] == "new"): add("T02", S, t["tag"], f"Found {t['header_status']} / {t['branch_status']}", t["at"])
    for r in D["Control Narratives"]:
        if r["Kind"] == "Control" and not (r["Sensor"] and r["Final element"]): add("I03", r["Drawing"], r["Loop"], f"Sensor: {r['Sensor'] or 'none'}; final element: {r['Final element'] or 'none'}")
    for t in {(r["Interlock"], r["Drawing"]) for r in D["Cause & Effect"] if "(none found)" in (r["Cause"], r["Effect"])}: add("C01", t[1], t[0], "Follow the signal lines on the drawing")
    on = set()
    for r in D["Equipment Index"]:
        on.add(r["Tag"])
        if r["Tag"].startswith("("): continue
        if eq and r["Tag"] not in eq: add("Q01", r["Drawing"], r["Tag"], "", (r["X"], r["Y"])); continue
        bad = [f"{n}: P&ID {r['P&ID ' + n]:g}, datasheet {r['Datasheet ' + n]:g}" for n in ("capacity", "design P (barg)", "design T (C)") if None not in (r["P&ID " + n], r["Datasheet " + n]) and abs(r["P&ID " + n] - r["Datasheet " + n]) > 1e-6]
        if bad: add("Q02", r["Drawing"], r["Tag"], "; ".join(bad), (r["X"], r["Y"]))
    for t in eq.keys() - on: add("Q03", "", t, "Register only")
    have = {i["tag"]: (S, i) for S in sheets for i in S["instruments"] if i["tag"]}; vt = {v["tag"] for S in sheets for v in S["valves"]}
    if ins:
        for t, (S, i) in have.items():
            if t not in ins: add("I01", S, t, "", i["at"])
        for t in ins.keys() - have.keys() - vt: add("I02", "", t, "Register only")
    o = {"High": 0, "Medium": 1, "Low": 2}; F.sort(key=lambda r: (o[r["Severity"]], r["Code"], r["Drawing"], r["Item"]))
    return F

def size_in(s):
    """Pipe size text to inches: 10, 2.5, 3/4, 1-1/2."""
    return sum(float(a) / float(b or 1) for a, _, b in (x.partition("/") for x in s.split("-")))

def reconcile(sheets, D):
    """Conservation check: symbols counted on the drawings must equal rows in the lists."""
    vec = [S for S in sheets if S["symbols"]]; dw = {S["dwg"] for S in vec}; R = []
    for k, name in (("valves", "Valve List"), ("specialties", "Specialty Items"), ("equipment", "Equipment Index"), ("instruments", "Instrument Index"), ("tieins", "Tie-in List")):
        R.append({"Item": k.replace("tieins", "tie-ins"), "Seen on drawings": sum(S["symbols"][k] for S in vec), "Rows in list": sum(1 for r in D[name] if r["Drawing"] in dw)})
    lab = sum(S["symbols"]["lines"] for S in vec)
    R.append({"Item": "line labels", "Seen on drawings": lab, "Rows in list": sum(l["n_labels"] for S in vec for l in S["lines"]) + sum(1 for S in vec for o in S["orphans"] if o["kind"] == "line")})
    R.append({"Item": "interlocks", "Seen on drawings": sum(S["symbols"]["interlocks"] for S in vec), "Rows in list": len({(r["Interlock"], r["Drawing"], r["X"], r["Y"]) for r in D["Cause & Effect"]})})
    return R
