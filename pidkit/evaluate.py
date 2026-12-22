"""Score a run against known answers (synthetic truth, or a hand-checked sheet of your own)."""
def _pr(got, exp):
    got, exp = list(got), list(exp); tp = 0; g = got[:]
    for e in exp:
        if e in g: g.remove(e); tp += 1
    return dict(expected=len(exp), found=len(got), correct=tp, precision=tp / len(got) if got else float(not exp), recall=tp / len(exp) if exp else 1.0,
                missed=[e for e in exp if e not in got][:8], extra=g[:8])
def score(M, T):
    S = M["sheets"]; t = lambda x: tuple(x)
    R = {"line + from + to": _pr([(s["dwg"], l["tag"], l.get("frm"), l.get("to")) for s in S for l in s["lines"]], map(t, T["lines"])),
         "line numbers": _pr([(s["dwg"], l["tag"]) for s in S for l in s["lines"]], [t(x[:2]) for x in T["lines"]]),
         "valve + its line": _pr([(s["dwg"], v["tag"], v["line"]) for s in S for v in s["valves"]], map(t, T["valves"])),
         "valve tags": _pr([(s["dwg"], v["tag"]) for s in S for v in s["valves"]], [t(x[:2]) for x in T["valves"]])}
    for k in ("equipment", "instruments", "specialties", "interlocks"): R[k] = _pr([(s["dwg"], o["tag"]) for s in S for o in s[k]], map(t, T[k]))
    R["tie-in + both lines"] = _pr([(s["dwg"], x["tag"], x.get("header"), x.get("branch")) for s in S for x in s["tieins"]], map(t, T["tieins"]))
    R["cause -> effect"] = _pr([(r["Interlock"], r["Cause"], r["Effect"]) for r in M["deliverables"]["Cause & Effect"]], map(t, T["ce"]))
    R["control loops"] = _pr([(r["Loop"], r["Sensor"], r["Final element"]) for r in M["deliverables"]["Control Narratives"] if r["Kind"] == "Control"], map(t, T["loops"]))
    R["planted errors"] = _pr([(f["Code"], f["Drawing"], f["Item"]) for f in M["findings"]], map(t, T["errors"]))
    return R
def show(R):
    print(f"{'item':22}{'expected':>9}{'found':>7}{'correct':>9}{'precision':>11}{'recall':>8}")
    for k, r in R.items(): print(f"{k:22}{r['expected']:9}{r['found']:7}{r['correct']:9}{r['precision']:11.1%}{r['recall']:8.1%}")
    for k, r in R.items():
        if r["missed"] or r["extra"]: print(f"  {k}: missed {r['missed'][:4]} | extra {r['extra'][:4]}")
