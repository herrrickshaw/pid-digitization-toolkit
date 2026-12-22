"""Stage 2. Primitives -> symbols, tags and a connected graph for one sheet."""
from collections import Counter
import math, re
from collections import defaultdict
from .isa import decode
from .geometry import Grid, auto_pipe_width, loose_bowties, triangle_bowties

ctr = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
def pbox(pts):
    xs, ys = zip(*pts); return (min(xs), min(ys), max(xs), max(ys))
def inbox(p, b, t=0): return b[0] - t <= p[0] <= b[2] + t and b[1] - t <= p[1] <= b[3] + t
def boxdist(p, b): return math.hypot(max(b[0] - p[0], 0, p[0] - b[2]), max(b[1] - p[1], 0, p[1] - b[3]))
def segdist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; L = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L)) if L else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t

class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, i):
        while s.p[i] != i: s.p[i] = s.p[s.p[i]]; i = s.p[i]
        return i
    def u(s, a, b): s.p[s.f(a)] = s.f(b)

def _cross(a, b, c, d):
    o = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0

def _connect(segs, tol, bridges=()):
    """Group segments into runs. Straight-through at tees; crossings do NOT connect.
    Returns run index per segment and the free/tee ends: (seg, point, host_seg or None)."""
    n = len(segs); uf = UF(n); ends = [(i, k, segs[i][k]) for i in range(n) for k in "pq"]; used = set(); tees = []
    grid = Grid(segs)
    for a, (i, k, p) in enumerate(ends):                # cluster coincident ends
        if a in used: continue
        grp = [a] + [b for j in grid.near(p, tol) for b in (2 * j, 2 * j + 1) if b > a and b not in used and j != i and math.dist(p, ends[b][2]) <= tol]
        if len(grp) == 1: continue
        used.update(grp)
        if len(grp) == 2: uf.u(ends[grp[0]][0], ends[grp[1]][0]); continue
        def d(e):
            s = segs[ends[e][0]]; o = s["q" if ends[e][1] == "p" else "p"]; L = math.dist(o, ends[e][2]) or 1
            return ((o[0] - ends[e][2][0]) / L, (o[1] - ends[e][2][1]) / L)
        best = min(((d(x)[0] * d(y)[0] + d(x)[1] * d(y)[1], x, y) for x in grp for y in grp if x < y))
        uf.u(ends[best[1]][0], ends[best[2]][0])
        tees += [(ends[e][0], ends[e][2], ends[best[1]][0]) for e in grp if e not in best[1:]]
    free = []
    for a, (i, k, p) in enumerate(ends):
        if a in used: continue
        host = next((j for j in grid.near(p, tol) if j != i and segdist(p, segs[j]["p"], segs[j]["q"])[0] <= tol), None)
        (tees if host is not None else free).append((i, p, host))
    for box in bridges:                                  # join the two pipe ends either side of a valve
        t = [e for e in free if inbox(e[1], box, tol)]
        if len(t) == 2:
            uf.u(t[0][0], t[1][0]); free = [e for e in free if e not in t]
    return [uf.f(i) for i in range(n)], tees, free

def _scale(x, k):
    """Scale every coordinate in a page of primitives."""
    pt = lambda p: (p[0] * k, p[1] * k)
    return dict(x, segs=[dict(s, p=pt(s["p"]), q=pt(s["q"]), w=s["w"] * k) for s in x["segs"]], polys=[dict(q, pts=[pt(p) for p in q["pts"]], w=q["w"] * k) for q in x["polys"]],
                circles=[dict(c, c=pt(c["c"]), r=c["r"] * k) for c in x["circles"]], texts=[dict(t, box=tuple(v * k for v in t["box"])) for t in x["texts"]])

def _restore(o, k):
    """Put reported positions back into the units of the original page."""
    if isinstance(o, dict): return {a: ([v * k for v in b] if a == "at" and b else _restore(b, k)) for a, b in o.items()}
    return [_restore(v, k) for v in o] if isinstance(o, list) else o

def interpret(pg, cfg, source=""):
    ref = cfg["geometry"].get("reference_side") or 0; k = ref / pg["size"] if ref and pg.get("size") else 1
    if abs(k - 1) < .02: return _interpret(pg, cfg, source)
    return _restore(_interpret(_scale(pg, k), cfg, source), 1 / k)

def _interpret(pg, cfg, source):
    g, pat, tol = cfg["geometry"], {k: [re.compile(x) for x in ([v] if isinstance(v, str) else v)] for k, v in cfg["patterns"].items()}, cfg["geometry"]["touch_tol"]
    alltext = "\n".join(t["s"] for t in pg["texts"])
    m = re.search(cfg["drawing_no"], alltext); r = re.search(cfg["revision"], alltext)
    dwg = m["dwg"] if m else (_title_guess(pg) if cfg.get("title_fallback") else None)
    S = dict(dwg=dwg or (f"{source} p{pg['page']}" if pg.get("page") else source), title_found=bool(dwg), rev=r["rev"] if r else "", source=source, kind=pg["kind"],
             lines=[], valves=[], specialties=[], equipment=[], instruments=[], tieins=[], interlocks=[], opcs=[], signals=[],
             equipment_data=[], orphans=[], unread=[])
    def status(rgb):
        return min(cfg["status_colours"], key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, cfg["status_colours"][k])))

    # --- text -> typed tags
    tags = defaultdict(list); frag = []
    texts = [u for t in pg["texts"] for u in _split_tags(t, pat)] if cfg.get("tag_only_rows") else pg["texts"]
    for t in texts:
        s = re.sub(r"[”“″]|''", '"', t["s"])
        e = re.fullmatch(cfg["equipment_data"], s)
        if e: S["equipment_data"].append(e.groupdict()); continue
        for k, P in pat.items():
            mm = next((x for x in (p.fullmatch(s) for p in P) if x), None)
            if mm: tags[k].append(dict(t, tag=s, **mm.groupdict(), used=False)); break
        else:
            frag.append(t)
            if re.search(r'"-[A-Z]{1,3}-|^[A-Z]{1,3}-?\d{3,5}[A-Z]?$', s): S["unread"].append(dict(text=s, at=ctr(t["box"])))
    S["raw_counts"] = {k: len(v) for k, v in tags.items()}
    if pg["kind"] == "scan": return _scan(S, tags, pg["circles"], cfg)

    # --- shapes -> symbols
    lo, hi = g["valve_size"]; valves, spec, dia, opc, equip, arrows = [], [], [], [], [], []
    closed = pg["polys"]
    loose = [q for q in loose_bowties(pg["segs"], lo, hi) + triangle_bowties(closed, lo, hi) if not any(inbox(ctr(pbox(q["pts"])), pbox(o["pts"]), tol) for o in closed if len(o["pts"]) == 4 and max(pbox(o["pts"])[2] - pbox(o["pts"])[0], pbox(o["pts"])[3] - pbox(o["pts"])[1]) <= hi * 1.5)]
    for q in closed + [dict(q, bowtie=True) for q in loose]:
        P, b = q["pts"], pbox(q["pts"]); w, h = b[2] - b[0], b[3] - b[1]; o = dict(box=b, at=ctr(b), st=status(q["rgb"]))
        if q.get("bowtie") or len(P) == 4 and lo <= max(w, h) <= hi and (_cross(P[0], P[1], P[2], P[3]) or _cross(P[1], P[2], P[3], P[0])): valves.append(o)
        elif len(P) == 3 and q["fill"] and max(w, h) < 12:
            tip = max(P, key=lambda v: min(math.dist(v, z) for z in P if z != v)); arrows.append((tip, ctr(b)))
        elif len(P) == 4 and not any(inbox(p, (b[0] + .2*w, b[1] + .2*h, b[2] - .2*w, b[3] - .2*h)) for p in P) and all(
                min(abs(p[0] - o["at"][0]), abs(p[1] - o["at"][1])) < 1 for p in P) and w < 50:
            if not q["fill"] and w >= 16: dia.append(o)              # small or solid diamonds are text and junction marks
        elif len(P) == 5: opc.append(o)
        elif len(P) == 4 and max(w, h) <= hi: spec.append(o)
        elif len(P) == 4 and 25 < min(w, h) and max(w, h) < 300: equip.append(o)
    bub, tps = [], []
    for c in pg["circles"]:
        x, y = c["c"]; rr = c["r"]; o = dict(box=(x - rr, y - rr, x + rr, y + rr), at=(x, y), st=status(c["rgb"]))
        if g["tiein_radius"][0] <= rr <= g["tiein_radius"][1] and c["fill"]: tps.append(o)
        elif g["bubble_radius"][0] <= rr <= g["bubble_radius"][1]: bub.append(o)
        elif rr > g["bubble_radius"][1]: equip.append(o)

    # --- tags -> nearest symbol, one to one
    def pair(symbols, cand, maxd):
        for d, i, j in sorted((boxdist(ctr(t["box"]), s["box"]), i, j) for i, s in enumerate(symbols) for j, t in enumerate(cand)):
            if d <= maxd and "tag" not in symbols[i] and not cand[j]["used"]:
                symbols[i]["tag"] = cand[j]["tag"]; symbols[i]["cls"] = cand[j].get("cls"); cand[j]["used"] = True
    pair(valves, tags["valve"], g["valve_tag_max_dist"]); pair(spec, tags["specialty"], g["valve_tag_max_dist"])
    pair(equip, tags["equipment"], 12); pair(dia, tags["interlock"], 4); pair(tps, tags["tiein"], 26)
    for o in opc:
        for t in tags["opc"]:
            if inbox(ctr(t["box"]), o["box"], 2) and not t["used"]: o.update(dir=t["dir"], ref=t["ref"]); t["used"] = True
    valves = [v for i, v in enumerate(valves) if not any(math.dist(v["at"], w["at"]) < 3 for w in valves[:i])]          # one valve per place
    for o in bub:
        ins = sorted((t for t in frag if inbox(ctr(t["box"]), o["box"])), key=lambda t: t["box"][1])
        toks = [x for t in ins for x in t["s"].split()]
        fn = [x for x in toks if re.fullmatch(cfg["bubble_function"], x)]; lp = [x for x in toks if re.fullmatch(cfg["bubble_loop"], x)]
        if len(fn) == 1 and len(lp) != 1:                # a loop number written in two parts: "100, 002"
            rest = " ".join(x for x in toks if x != fn[0])
            lp = [rest] if re.fullmatch(cfg["bubble_loop"], rest) else lp
        if len(fn) == 1 and len(lp) == 1: o.update(tag=f"{fn[0]}-{lp[0]}", fn=fn[0], loop=lp[0])
        o["words"] = toks
    if cfg.get("tag_only_rows"):
        bub = [o for o in bub if "tag" in o or any(len(x) > 1 for x in o["words"])]   # motor and solenoid circles
        bub += [o for o in _stacked(frag, cfg) if not any(inbox(o["at"], b["box"], tol) for b in bub)]

    drop = set(cfg.get("drop_untagged", ()))
    keep = lambda kind, L: [o for o in L if "tag" in o or o.get("ref")] if kind in drop else L
    spec, equip, tps, dia = keep("specialties", spec), keep("equipment", equip), keep("tieins", tps), keep("interlocks", dia)
    if cfg.get("tag_only_rows"):                          # a readable tag is worth a row even if its shape is unknown
        for kind, L in (("valve", valves), ("specialty", spec), ("equipment", equip)):
            have = {o.get("tag") for o in L}
            for t in tags[kind]:
                if not t["used"] and t["tag"] not in have:
                    have.add(t["tag"]); L.append(dict(box=t["box"], at=ctr(t["box"]), st="existing", tag=t["tag"], cls=t.get("cls"), text_only=True))
                t["used"] = True                          # repeats of one tag (heading and symbol) are one item

    # --- pipes
    wmin = g["pipe_min_width"]
    if wmin == "auto": wmin = auto_pipe_width(pg["segs"], 1.2, tags["line"], g["label_max_dist"])
    pipes = [s for s in pg["segs"] if not s["dash"] and s["w"] >= wmin]
    inline = [v["box"] for v in valves if v.get("cls") not in cfg["line_break_valves"] and not v.get("text_only")] + [s["box"] for s in spec if not s.get("text_only")]
    rid, tees, free = _connect(pipes, tol, inline)
    runs = {k: dict(id=k, segs=[], labels=[], ends=[]) for k in dict.fromkeys(rid)}
    for i, k in enumerate(rid): runs[k]["segs"].append(i)
    pgrid = Grid(pipes)
    near = lambda p, t=tol: min(((segdist(p, pipes[i]["p"], pipes[i]["q"])[0], i) for i in pgrid.near(p, t)), default=(9e9, None))
    for t in tags["line"]:
        c = ctr(t["box"]); best = (9e9, None); half = min(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1]) / 2
        for i, s in enumerate(pipes):
            vert = abs(s["q"][1] - s["p"][1]) > abs(s["q"][0] - s["p"][0])
            d = segdist(c, s["p"], s["q"])[0] - half      # measured from the text edge
            if vert == t["rot"] and d < best[0]: best = (d, i)
        if best[0] <= g["label_max_dist"]: runs[rid[best[1]]]["labels"].append(t); t["used"] = True
    name = lambda r: runs[r]["labels"][0]["tag"] if runs[r]["labels"] else None
    for i, p, host in tees: runs[rid[i]]["ends"].append(dict(at=p, kind="line", run=rid[host]))
    for i, p, _ in free:
        e = dict(at=p, kind="open", ref="OPEN END")
        for kind, L in (("equipment", equip), ("opc", opc), ("valve", valves)):
            o = next((o for o in L if not o.get("text_only") and inbox(p, o["box"], tol)), None)
            if o:
                e.update(kind=kind, ref=o.get("tag") or (f"{o.get('ref')}" if kind == "opc" else "UNTAGGED")); o.setdefault("runs", []).append(rid[i]); break
        runs[rid[i]]["ends"].append(e)
    for v in valves + spec + tps:
        reach = math.dist(v["box"][:2], v["box"][2:]) / 2 + tol
        d, i = near(v["at"]) if v in tps else min(((boxdist(pt, v["box"]), i) for i in pgrid.near(v["at"], reach) for s in [pipes[i]] for pt in (s["p"], s["q"], ctr((*s["p"], *s["q"])))), default=(9e9, None))
        hit = i is not None and (d <= tol)
        if not hit: d, i = near(v["at"]); hit = d <= tol
        v["run"] = rid[i] if hit else None
    demo = [t for t in frag if re.search(cfg["demolish_note"], t["s"])]
    for r in runs.values():
        ss = [pipes[i] for i in r["segs"]]; L = r["labels"][0] if r["labels"] else {}
        E = r["ends"][:]; frm = to = None; directed = False
        rb = pbox([p for s in ss for p in (s["p"], s["q"])])
        for tip, c in (a for a in arrows if inbox(a[1], rb, 1.5)):   # flow arrow orients the run
            hit = [s for s in ss if segdist(c, s["p"], s["q"])[0] < 1.5]
            if hit and len(E) == 2:
                order = _walk(ss, E[0]["at"], tol, [v["box"] for v in valves + spec])
                pos = _along(order, c); post = _along(order, tip)
                if pos is not None and post is not None:
                    frm, to = (E[0], E[1]) if post > pos else (E[1], E[0]); directed = True; break
        if not directed and len(E) == 2: frm, to = E
        ref = lambda e: "" if e is None else (e.get("ref") or f"LINE {name(e['run']) or '(no number)'}")
        st = max(set(status(s["rgb"]) for s in ss), key=lambda k: sum(math.dist(s["p"], s["q"]) for s in ss if status(s["rgb"]) == k))
        at = ctr(L["box"]) if L else ctr((*ss[0]["p"], *ss[0]["q"]))
        S["lines"].append(dict(run=r["id"], tag=L.get("tag"), all_labels=sorted({x["tag"] for x in r["labels"]}), n_labels=len(r["labels"]),
            **{k: L.get(k) for k in ("size", "fluid", "seq", "spec", "insul")}, status=st, frm=ref(frm), to=ref(to), directed=directed,
            end_kinds=[e["kind"] for e in E], tee_to=[e["run"] for e in E if e["kind"] == "line"], ends=E, at=at,
            demolish_note=any(boxdist(ctr(t["box"]), pbox([p for s in ss for p in (s["p"], s["q"])])) < 30 for t in demo)))
    if cfg.get("line_rows") == "connected":              # a stroke with no label and no symbol is artwork, not a pipe
        held = {v["run"] for v in valves + spec} | {x for o in valves + equip + opc for x in o.get("runs", [])}
        S["lines"] = [l for l in S["lines"] if l["tag"] or l["run"] in held]
        kept = {l["run"] for l in S["lines"]}
        for l in S["lines"]: l["tee_to"] = [h for h in l["tee_to"] if h in kept]
    st_of = {l["run"]: l["status"] for l in S["lines"]}
    st_of.update({r: "existing" for r in runs if r not in st_of})
    lname = lambda r: name(r) if r is not None and r in runs else None
    for v in valves:                                     # relief valve belongs to its inlet line
        if len(v.get("runs", [])) == 2 and v.get("tag"):
            inlet = [l["run"] for l in S["lines"] if l["run"] in v["runs"] and l["to"] == v["tag"]]
            if len(inlet) == 1: v["run"] = inlet[0]; v["runs"].sort(key=lambda x: x != inlet[0])
    how = (lambda o: dict(found="tag text" if o.get("text_only") else "symbol")) if cfg.get("tag_only_rows") else (lambda o: {})
    for v in valves: S["valves"].append(dict(tag=v.get("tag"), cls=v.get("cls"), line=lname(v["run"]) or (lname(v["runs"][0]) if v.get("runs") else None), run=v["run"], at=v["at"], status=v["st"], breaks=len(v.get("runs", [])) == 2, runs=[lname(x) for x in v.get("runs", [])], **how(v)))
    for v in spec: S["specialties"].append(dict(tag=v.get("tag"), cls=v.get("cls"), line=lname(v["run"]), at=v["at"], status=v["st"], **how(v)))
    for e in equip: S["equipment"].append(dict(tag=e.get("tag"), cls=e.get("cls"), at=e["at"], status=e["st"], lines=sorted({lname(x) or "(no number)" for x in e.get("runs", [])}), **how(e)))
    for o in opc: S["opcs"].append(dict(dir=o.get("dir"), ref=o.get("ref"), line=lname(o["runs"][0]) if o.get("runs") else None, at=o["at"]))
    for t in tps:
        br = [r for r in runs.values() if any(e["kind"] == "line" and math.dist(e["at"], t["at"]) <= 5 for e in r["ends"])]
        S["tieins"].append(dict(tag=t.get("tag"), at=t["at"], header=lname(t["run"]) if not br else lname(next(e["run"] for e in br[0]["ends"] if e["kind"] == "line")),
            branch=lname(br[0]["id"]) if br else None, header_status=st_of.get(t["run"]) if not br else st_of[next(e["run"] for e in br[0]["ends"] if e["kind"] == "line")], branch_status=st_of[br[0]["id"]] if br else None))
    S["untied"] = [dict(line=lname(r["id"]), at=e["at"]) for r in runs.values() if st_of[r["id"]] == "new" for e in r["ends"]
                   if e["kind"] == "line" and st_of[e["run"]] == "existing" and not any(math.dist(t["at"], e["at"]) <= 5 for t in tps)]

    # --- signals and impulse lines -> who talks to whom
    objs = [("instrument", o) for o in bub] + [("interlock", o) for o in dia] + [("valve", o) for o in valves] + [("equipment", o) for o in equip]
    def nets(segs):
        nid, te, fr = _connect(segs, tol)
        uf = UF(len(segs))
        for i, k in enumerate(nid): uf.u(i, k)
        for i, _, h in te: uf.u(i, h)
        out = defaultdict(list)
        for i, s in enumerate(segs):
            for p in (s["p"], s["q"]):
                out[uf.f(i)].append(p)
        return out.values()
    for ps in nets([s for s in pg["segs"] if s["dash"]]):
        hit = {id(o): (k, o) for p in ps for k, o in objs if boxdist(p, o["box"]) <= tol}
        L = list(hit.values())
        for a in range(len(L)):
            for b in range(a + 1, len(L)):
                S["signals"].append([[L[a][0], L[a][1].get("tag")], [L[b][0], L[b][1].get("tag")]])
    for ps in nets([s for s in pg["segs"] if not s["dash"] and s["w"] < wmin]):
        B = [o for o in bub if any(boxdist(p, o["box"]) <= tol for p in ps)]
        tgt = next((o.get("tag") for o in equip for p in ps if boxdist(p, o["box"]) <= tol), None)
        if not tgt:
            i = next((i for p in ps for d, i in [near(p)] if d <= tol), None); tgt = f"LINE {lname(rid[i]) or '(no number)'}" if i is not None else None
        for o in B: o["loc"] = tgt
    for o in bub: S["instruments"].append(dict(tag=o.get("tag"), fn=o.get("fn"), loop=o.get("loop"), loc=o.get("loc"), at=o["at"], status=o["st"], **how(o)))
    for o in dia: S["interlocks"].append(dict(tag=o.get("tag"), at=o["at"]))
    for k, L in tags.items():
        S["orphans"] += [dict(kind=k, tag=t["tag"], at=ctr(t["box"])) for t in L if not t["used"]]
    S["n_tags"] = sum(map(len, tags.values())) + len(bub)
    S["n_attached"] = S["n_tags"] - len(S["orphans"]) - sum(1 for o in bub if "tag" not in o)
    S["symbols"] = dict(lines=len(tags["line"]), valves=len(valves), specialties=len(spec), equipment=len(equip), instruments=len(bub), tieins=len(tps), interlocks=len(dia))
    return S

def _title_guess(pg):
    """Drawing number when the title_block pattern finds none: the value under a "DRAWING NO." label, else the
    largest number-like text in the bottom right corner that does not belong to a family of tags."""
    if not pg["texts"]: return None
    height = lambda t: min(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1])
    for lab in pg["texts"]:
        if not re.fullmatch(r"(DRAWING|DWG\.?)\s*(NO\.?|NUMBER|#)\s*:?", lab["s"], re.I): continue
        a, h = lab["box"], height(lab)
        under = [t for t in pg["texts"] if re.fullmatch(r"(?=.*\d)[A-Z0-9][A-Z0-9&.\-]{1,30}", t["s"]) and 0 <= t["box"][1] - a[1] < 8 * h
                 and t["box"][0] < a[2] + 4 * h and t["box"][2] > a[0] - 4 * h and t is not lab]
        if under: return max(under, key=height)["s"]
    W = max(t["box"][2] for t in pg["texts"]); H = max(t["box"][3] for t in pg["texts"])
    seen = lambda t: t.get("view") or (ctr(t["box"])[0] / W, ctr(t["box"])[1] / H)    # "view" allows for page rotation
    number = r"((?=\S*\d{2})[A-Z0-9&]{1,10}(?:-[A-Z0-9&]{1,10}){1,5})(?:\s+\d{1,3})?"     # a sheet number may ride along
    c = [dict(t, s=m[1]) for t in pg["texts"] if seen(t)[0] > .75 and seen(t)[1] > .75 for m in [re.fullmatch(number, t["s"])] if m]
    size = lambda t: min(t["box"][2] - t["box"][0], t["box"][3] - t["box"][1])
    usual = sorted(map(size, pg["texts"]))[len(pg["texts"]) // 2]
    family = Counter(re.sub(r"\d+", "#", t["s"]) for t in pg["texts"])
    c = [t for t in c if family[re.sub(r"\d+", "#", t["s"])] < 3]         # repeated numbering is a tag series, not this sheet
    c = [t for t in c if t["s"].count("-") >= 2 or size(t) > 1.2 * usual]   # one hyphen reads like a tag: then it must be lettered larger
    return max(c, key=lambda t: (round(size(t)), seen(t)[1]))["s"] if c else None

def _stacked(texts, cfg):
    """Instrument letters written directly over a loop number, whatever shape (if any) surrounds them."""
    mid = lambda t: (t["box"][0] + t["box"][2]) / 2
    nums = [t for t in texts if re.fullmatch(cfg["bubble_loop"], t["s"]) and sum(c.isdigit() for c in t["s"]) >= 2]
    out, used = [], set()
    for f in texts:
        if not re.fullmatch(cfg["bubble_function"], f["s"]) or f["rot"] or not all(decode(f["s"])): continue
        a = f["box"]; h = a[3] - a[1]
        near = [(abs(n["box"][1] - a[3]) + abs(mid(n) - mid(f)), i) for i, n in enumerate(nums)
                if i not in used and not n["rot"] and -.6 * h < n["box"][1] - a[3] < h and abs(mid(n) - mid(f)) < h]
        if not near: continue
        i = min(near)[1]; used.add(i); n = nums[i]
        box = (min(a[0], n["box"][0]), a[1], max(a[2], n["box"][2]), n["box"][3])
        out.append(dict(box=box, at=ctr(box), st="existing", tag=f"{f['s']}-{n['s']}", fn=f["s"], loop=n["s"], text_only=True, words=[f["s"], n["s"]]))
    return out

def _split_tags(t, pat):
    """CAD exports often hand over two neighbouring tags as one string: "HV-1-A STR-1-A". Split when tags cover all of it."""
    s = t["s"]; kinds = [p for k, P in pat.items() if k in ("valve", "specialty", "equipment") for p in P]
    if t["rot"] or any(p.fullmatch(s) for P in pat.values() for p in P): return [t]
    pos, parts = 0, []
    while pos < len(s):
        m = next((x for x in (p.match(s, pos) for p in kinds) if x), None)
        if not m or m.end() == pos: return [t]
        parts.append((pos, m.end())); pos = m.end()
        while pos < len(s) and s[pos] == " ": pos += 1
    if len(parts) < 2: return [t]
    x0, y0, x1, y1 = t["box"]; w = (x1 - x0) / len(s)
    return [dict(t, s=s[a:b], box=(x0 + a * w, y0, x0 + b * w, y1)) for a, b in parts]

def _walk(ss, start, tol, boxes):
    """Order a run's segments from one end so that distance along it can be measured."""
    left, cur, out = ss[:], start, []
    while left:
        def gap(s):
            d = min((math.dist(cur, s["p"]), 0), (math.dist(cur, s["q"]), 1))
            if d[0] > tol:
                for b in boxes:
                    if inbox(cur, b, tol) and inbox(s["pq"[d[1]]], b, tol): return (tol, d[1])
            return d
        d, k, i = min((*gap(s), i) for i, s in enumerate(left))
        s = left.pop(i); a, b = (s["p"], s["q"]) if k == 0 else (s["q"], s["p"]); out.append((a, b)); cur = b
    return out
def _along(order, p):
    acc = 0; best = None
    for a, b in order:
        d, t = segdist(p, a, b); L = math.dist(a, b)
        if d < 1.5 and (best is None or d < best[0]): best = (d, acc + t * L)
        acc += L
    return best and best[1]

def _scan(S, tags, bubbles, cfg):
    """Scans: list what OCR read. No from/to, no loops: every row needs a reviewer."""
    for k, dst in (("line", "lines"), ("valve", "valves"), ("specialty", "specialties"), ("equipment", "equipment"), ("tiein", "tieins"), ("interlock", "interlocks")):
        best = {}
        for t in tags[k]:                                 # keep the clearest reading of each tag on the sheet
            if t["tag"] not in best or t["conf"] > best[t["tag"]]["conf"]: best[t["tag"]] = t
        for t in best.values():
            S[dst].append(dict(tag=t["tag"], cls=t.get("cls"), at=ctr(t["box"]), conf=t["conf"], status="existing", line=None,
                **({x: t.get(x) for x in ("size", "fluid", "seq", "spec", "insul")} if k == "line" else {})))
    for o in bubbles:
        fn = [w for w in o["words"] if re.fullmatch(cfg["bubble_function"], w[0])]; lp = [w for w in o["words"] if re.fullmatch(cfg["bubble_loop"], w[0])]
        ok = len(fn) == 1 and len(lp) == 1
        if not fn and not lp: S["circles_ignored"] = S.get("circles_ignored", 0) + 1; continue   # a circle, but nothing tag-like inside
        S["instruments"].append(dict(tag=f"{fn[0][0]}-{lp[0][0]}" if ok else None, fn=fn[0][0] if ok else None, loop=lp[0][0] if ok else None, loc=None, at=o["c"], conf=min(w[1] for w in o["words"]), status="existing"))
    S["n_tags"] = S["n_attached"] = sum(len(S[k]) for k in ("lines", "valves", "equipment", "instruments")); S["symbols"] = None; S["untied"] = []
    return S
