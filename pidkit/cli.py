"""Command line: python -m pidkit.cli run|synth|score|diff"""
import argparse, csv, glob, hashlib, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import yaml
from . import __version__
from .checks import reconcile, run_checks
from .deliver import build
from .export import narratives, workbook
from .ingest import read_any, sha
from .interpret import interpret
from .progress import Progress, hms

EXT = (".pdf", ".dxf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")

def work(path, cfg, key, cache):
    c = os.path.join(cache, f"{hashlib.sha256((sha(path) + key).encode()).hexdigest()[:32]}.json")
    if os.path.exists(c): return json.load(open(c)), True
    try: S = [interpret(pg, cfg, os.path.basename(path)) for pg in read_any(path)]
    except Exception as e: return dict(error=f"{type(e).__name__}: {e}", source=os.path.basename(path)), False
    S = json.loads(json.dumps(S)); json.dump(S, open(c, "w")); return S, False

def registers(d):
    out = {}
    for k, f in (("equipment", "equipment_datasheets.csv"), ("instruments", "instrument_register.csv")):
        p = os.path.join(d or "", f)
        if d and os.path.exists(p): out[k] = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    return out

def finish(sheets, reg, cfg):
    sheets.sort(key=lambda S: S["dwg"]); D = build(sheets, reg, cfg); return D, run_checks(sheets, D, reg, cfg), reconcile(sheets, D)

def gate(sheets, recon, errs, cfg):
    g = cfg["pilot_gate"]; vec = [S for S in sheets if S["symbols"]]
    att = 100 * sum(S["n_attached"] for S in vec) / max(sum(S["n_tags"] for S in vec), 1); rec = 100 * sum(r["Seen on drawings"] == r["Rows in list"] for r in recon) / len(recon)
    ok = not errs and all(S["title_found"] for S in sheets) and (not vec or att >= g["min_attached_pct"] and rec >= g["min_reconciled_pct"])
    print(f"  files unreadable: {len(errs)} | title blocks read: {sum(S['title_found'] for S in sheets)}/{len(sheets)} | " + (f"tags tied to symbols: {att:.1f}% (need {g['min_attached_pct']}%) | counts reconciled: {rec:.0f}%" if vec else "scans only: tag lists, no connectivity"))
    if len(vec) < len(sheets): print(f"  WARNING {len(sheets) - len(vec)} scanned sheet(s): from/to, tie-ins and trips must be completed by hand")
    return ok

def run(a):
    t0 = time.perf_counter(); raw = open(a.config).read(); cfg = yaml.safe_load(raw); key = raw + __version__ + code_hash()
    files = sorted(p for p in glob.glob(os.path.join(a.input, "*")) if p.lower().endswith(EXT))
    if not files: sys.exit(f"No drawings found in {a.input}")
    cache = os.path.join(a.out, "cache"); os.makedirs(cache, exist_ok=True); reg = registers(a.registers); sheets, errs, hits = [], [], 0
    def take(res):
        nonlocal hits
        S, h = res; hits += h
        if isinstance(S, dict): errs.append(S)
        else: sheets.extend(S)
    n = min(a.pilot, len(files)); pilot = [files[round(i * (len(files) - 1) / max(n - 1, 1))] for i in range(n)]   # spread across the set
    print(f"STAGE 1  Pilot: {len(pilot)} of {len(files)} drawings"); p = Progress(len(pilot), "pilot"); t1 = time.perf_counter()
    for f in pilot: take(work(f, cfg, key, cache)); p.step(os.path.basename(f))
    per = (time.perf_counter() - t1) / len(pilot); D, F, R = finish(sheets, reg, cfg); ok = gate(sheets, R, errs, cfg)
    print(f"  pilot gate: {'PASS' if ok else 'FAIL'}")
    if not ok and not a.force:
        print("STOPPED. Fix config/project.yaml using the pilot workbook, or add --force."); files = pilot
    rest = [f for f in files if f not in pilot]
    if rest:
        print(f"STAGE 2  Scale up: {len(rest)} drawings on {a.workers} workers | estimate {hms(per * len(rest) / a.workers)}"); p = Progress(len(rest), "extract")
        with ProcessPoolExecutor(a.workers) as ex:
            for fu in as_completed([ex.submit(work, f, cfg, key, cache) for f in rest]): take(fu.result()); p.step()
    print("STAGE 3  Consistency checks and deliverables"); p = Progress(4, "output")
    D, F, R = finish(sheets, reg, cfg); p.step("checks")
    if errs:
        from .checks import RULES
        F[:0] = [{"Code": "E01", "Severity": "High", "Finding": RULES["E01"][1], "Item": e["source"], "Detail": e["error"], "Drawing": "", "X": None, "Y": None, "Reviewer decision": None} for e in errs]
    workbook(os.path.join(a.out, "PID_deliverables.xlsx"), sheets, D, F, R, a.demo); p.step("workbook")
    narratives(os.path.join(a.out, "control_narratives.md"), D); p.step("narratives")
    json.dump(dict(version=__version__, sheets=sheets, deliverables=D, findings=F, reconciliation=R), open(os.path.join(a.out, "model.json"), "w"), indent=1); p.step("model")
    print(f"DONE  {len(sheets)} sheets, {len(D['Line List'])} lines, {len(D['Valve List'])} valves, {len(D['Instrument Index'])} instruments, {len(F)} findings | {hits} from cache | total {hms(time.perf_counter() - t0)}")
    return 0 if ok or a.force else 2

def code_hash():
    h = hashlib.sha256(); d = os.path.dirname(__file__)
    for f in ("ingest.py", "interpret.py"): h.update(open(os.path.join(d, f), "rb").read())
    return h.hexdigest()

def diff(a):
    """Revision compare: what was added, removed or changed between two runs."""
    A, B = (json.load(open(p))["deliverables"] for p in (a.old, a.new)); n = 0
    for k in A:
        if k in ("Control Narratives", "Cause & Effect"): continue
        key = next(iter((A[k] or B[k] or [{"": 0}])[0])); skip = {"X", "Y", "Rev"}
        x, y = ({r[key]: r for r in q[k]} for q in (A, B))
        for t in sorted(x.keys() | y.keys(), key=str):
            m = "ADDED" if t not in x else "REMOVED" if t not in y else "; ".join(f"{c}: {x[t][c]} -> {y[t][c]}" for c in x[t] if c not in skip and x[t][c] != y[t][c])
            if m: print(f"{k:18} {t}: {m}"); n += 1
    print(f"{n} differences")

def main():
    P = argparse.ArgumentParser(prog="pidkit"); s = P.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("run"); r.add_argument("input"); r.add_argument("--out", default="output"); r.add_argument("--registers"); r.add_argument("--config", default="config/project.yaml")
    r.add_argument("--pilot", type=int, default=3); r.add_argument("--workers", type=int, default=os.cpu_count()); r.add_argument("--force", action="store_true"); r.add_argument("--demo", action="store_true")
    y = s.add_parser("synth"); y.add_argument("out"); y.add_argument("--sheets", type=int, default=3); y.add_argument("--seed", type=int, default=7); y.add_argument("--format", choices=("pdf", "dxf", "messy", "scan"), default="pdf"); y.add_argument("--clean", action="store_true")
    c = s.add_parser("score"); c.add_argument("model"); c.add_argument("truth")
    d = s.add_parser("diff"); d.add_argument("old"); d.add_argument("new"); a = P.parse_args()
    if a.cmd == "run": sys.exit(run(a))
    if a.cmd == "synth":
        from .synth import make
        make(a.out, a.sheets, a.seed, a.format, not a.clean)
    if a.cmd == "score":
        from .evaluate import score, show
        show(score(json.load(open(a.model)), json.load(open(a.truth))))
    if a.cmd == "diff": diff(a)

if __name__ == "__main__": main()
