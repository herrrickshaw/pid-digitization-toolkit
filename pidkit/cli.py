"""Command line: python -m pidkit.cli run|synth|score|diff"""
import argparse, csv, glob, hashlib, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import yaml
from . import __version__
from .checks import reconcile, run_checks
from .deliver import build
from .export import csv_lists, narratives, workbook
from .ingest import read_any, sha
from .interpret import interpret
from .progress import Progress, hms

EXT = (".pdf", ".dxf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")

def work(path, cfg, key, cache, pages=None, pid_only=False):
    c = os.path.join(cache, f"{hashlib.sha256((sha(path) + key).encode()).hexdigest()[:32]}.json")
    if os.path.exists(c):
        try: return json.load(open(c)), True
        except ValueError: os.remove(c)                   # half-written by an interrupted run
    try: S = [interpret(pg, cfg, os.path.basename(path)) for pg in read_any(path, pages, pid_only)]
    except Exception as e: return dict(error=f"{type(e).__name__}: {e}", source=os.path.basename(path)), False
    S = json.loads(json.dumps(S)); 
    with open(c + ".tmp", "w") as h: json.dump(S, h)
    os.replace(c + ".tmp", c); return S, False

def registers(d):
    out = {}
    for k, f in (("equipment", "equipment_datasheets.csv"), ("instruments", "instrument_register.csv")):
        p = os.path.join(d or "", f)
        if d and os.path.exists(p): 
            with open(p, encoding="utf-8-sig", newline="") as h: out[k] = [{(a or "").strip().lower(): (b or "").strip() for a, b in r.items() if a is not None} for r in csv.DictReader(h)]
            if out[k] and "tag" not in out[k][0]: sys.exit(f"{f} needs a 'tag' column")
            out[k] = [r for r in out[k] if r["tag"]]
    return out

def finish(sheets, reg, cfg):
    sheets.sort(key=lambda S: S["dwg"]); D = build(sheets, reg, cfg); return D, run_checks(sheets, D, reg, cfg), reconcile(sheets, D)

def gate(sheets, recon, errs, cfg):
    g = cfg["pilot_gate"]; vec = [S for S in sheets if S["symbols"]]
    att = 100 * sum(S["n_attached"] for S in vec) / max(sum(S["n_tags"] for S in vec), 1); rec = 100 * sum(r["Seen on drawings"] == r["Rows in list"] for r in recon) / len(recon)
    ok = not errs and (not g.get("require_titles", True) or all(S["title_found"] for S in sheets)) and (not vec or att >= g["min_attached_pct"] and rec >= g["min_reconciled_pct"])
    print(f"  files unreadable: {len(errs)} | title blocks read: {sum(S['title_found'] for S in sheets)}/{len(sheets)} | " + (f"tags tied to symbols: {att:.1f}% (need {g['min_attached_pct']}%) | counts reconciled: {rec:.0f}%" if vec else "scans only: tag lists, no connectivity"))
    if len(vec) < len(sheets): print(f"  WARNING {len(sheets) - len(vec)} scanned sheet(s): from/to, tie-ins and trips must be completed by hand")
    return ok

def load_config(raw, name):
    """Read the legend and say plainly what is wrong with it."""
    import re
    try: cfg = yaml.safe_load(raw)
    except yaml.YAMLError as e: sys.exit(f"Config {name} is not valid YAML: {e}")
    need = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "..", "config", "project.yaml"))).keys(); miss = sorted(need - set(cfg or {}))
    if miss: sys.exit(f"Config {name} is missing: {', '.join(miss)}")
    for k, v in {**cfg["patterns"], "drawing_no": cfg["drawing_no"], "revision": cfg["revision"], "equipment_data": cfg["equipment_data"]}.items():
        try: [re.compile(x) for x in ([v] if isinstance(v, str) else v)]
        except re.error as e: sys.exit(f"Config {name}: pattern '{k}' is not a valid expression ({e})")
    return cfg

def run(a):
    t0 = time.perf_counter()
    if a.profile: a.config = os.path.join(os.path.dirname(__file__), "..", "config", "isa.yaml" if a.profile == "isa" else "project.yaml")
    raw = open(a.config).read(); cfg = load_config(raw, a.config); key = raw + __version__ + code_hash() + f"|{a.pages}|{a.pid_only}"
    if a.pages:                                         # reject a bad list before any work
        from .pdftools import parse_pages
        try: parse_pages(a.pages, 1)
        except ValueError as e: sys.exit(str(e))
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
    for f in pilot: take(work(f, cfg, key, cache, a.pages, a.pid_only)); p.step(os.path.basename(f))
    if not sheets and not errs and len(files) == len(pilot): sys.exit("No pages to read: check --pages or --pid-only")
    per = (time.perf_counter() - t1) / len(pilot); D, F, R = finish(sheets, reg, cfg); ok = gate(sheets, R, errs, cfg)
    print(f"  pilot gate: {'PASS' if ok else 'FAIL'}")
    if not ok and not a.force:
        print("STOPPED. Fix config/project.yaml using the pilot workbook, or add --force."); files = pilot
    rest = [f for f in files if f not in pilot]
    if rest:
        os.environ["PIDKIT_THREADS"] = str(max(1, (os.cpu_count() or 1) // a.workers))   # share cores between OCR workers
        print(f"STAGE 2  Scale up: {len(rest)} drawings on {a.workers} workers | estimate {hms(per * len(rest) / a.workers)}"); p = Progress(len(rest), "extract")
        with ProcessPoolExecutor(a.workers) as ex:
            for fu in as_completed([ex.submit(work, f, cfg, key, cache, a.pages, a.pid_only) for f in rest]): take(fu.result()); p.step()
    print("STAGE 3  Consistency checks and deliverables"); p = Progress(4, "output")
    if not sheets and not errs: sys.exit("No pages to read: check --pages or --pid-only")
    D, F, R = finish(sheets, reg, cfg); p.step("checks")
    if errs:
        from .checks import RULES
        F[:0] = [{"Code": "E01", "Severity": "High", "Finding": RULES["E01"][1], "Item": e["source"], "Detail": e["error"], "Drawing": "", "X": None, "Y": None, "Reviewer decision": None} for e in errs]
    workbook(os.path.join(a.out, "PID_deliverables.xlsx"), sheets, D, F, R, a.demo); p.step("workbook")
    narratives(os.path.join(a.out, "control_narratives.md"), D); p.step("narratives")
    if a.csv: csv_lists(os.path.join(a.out, "csv"), D)
    json.dump(dict(version=__version__, sheets=sheets, deliverables=D, findings=F, reconciliation=R), open(os.path.join(a.out, "model.json"), "w"), indent=1); p.step("model")
    print(f"DONE  {len(sheets)} sheets, {len(D['Line List'])} lines, {len(D['Valve List'])} valves, {len(D['Instrument Index'])} instruments, {len(F)} findings | {hits} from cache | total {hms(time.perf_counter() - t0)}")
    return 0 if ok or a.force else 2

def code_hash():
    h = hashlib.sha256(); d = os.path.dirname(__file__)
    for f in ("ingest.py", "interpret.py", "geometry.py", "pdftools.py"): h.update(open(os.path.join(d, f), "rb").read())
    return h.hexdigest()

def diff(a):
    """Revision compare: what was added, removed or changed between two runs."""
    A, B = (json.load(open(p))["deliverables"] for p in (a.old, a.new)); n = 0
    for k in A:
        if k in ("Control Narratives", "Cause & Effect"): continue
        key = next(iter((A[k] or B[k] or [{"": 0}])[0])); skip = {"X", "Y", "Rev"}
        x, y = ({r[key]: r for r in q[k]} for q in (A, B))
        for t in sorted(x.keys() | y.keys(), key=str):
            m = "ADDED" if t not in x else "REMOVED" if t not in y else "; ".join(f"{c}: {x[t][c]} -> {y[t].get(c)}" for c in x[t] if c not in skip and x[t][c] != y[t].get(c, x[t][c]))
            if m: print(f"{k:18} {t}: {m}"); n += 1
    print(f"{n} differences")

def main():
    P = argparse.ArgumentParser(prog="pidkit"); s = P.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("run"); r.add_argument("input"); r.add_argument("--out", default="output"); r.add_argument("--registers"); r.add_argument("--config", default="config/project.yaml")
    r.add_argument("--pilot", type=int, default=3); r.add_argument("--workers", type=int, default=os.cpu_count()); r.add_argument("--force", action="store_true"); r.add_argument("--demo", action="store_true")
    r.add_argument("--profile", choices=("isa", "project"), help="isa: loose rules for drawings you did not make")
    r.add_argument("--pages", help="PDF pages to read, such as 2,4,6-8"); r.add_argument("--pid-only", action="store_true", help="skip pages that do not look like P&IDs")
    r.add_argument("--csv", action="store_true", help="also write each list as CSV")
    i = s.add_parser("inspect", help="what is in a PDF, page by page"); i.add_argument("pdf")
    f = s.add_parser("fetch", help="download a PDF over https"); f.add_argument("url"); f.add_argument("--out", default="drawings"); f.add_argument("--name"); f.add_argument("--max-mb", type=int, default=200)
    y = s.add_parser("synth"); y.add_argument("out"); y.add_argument("--sheets", type=int, default=3); y.add_argument("--seed", type=int, default=7); y.add_argument("--format", choices=("pdf", "dxf", "messy", "scan"), default="pdf"); y.add_argument("--clean", action="store_true")
    c = s.add_parser("score"); c.add_argument("model"); c.add_argument("truth")
    d = s.add_parser("diff"); d.add_argument("old"); d.add_argument("new"); a = P.parse_args()
    if a.cmd == "run": sys.exit(run(a))
    if a.cmd == "inspect":
        from .pdftools import inspect
        try: rows = inspect(a.pdf)
        except Exception as e: sys.exit(f"Cannot read {a.pdf}: {e}")
        print(f"{'page':>4} {'size (pt)':>11} {'words':>6} {'paths':>6}  {'P&ID':4}  route")
        for r in rows: print(f"{r['page']:4} {r['width']:>5}x{r['height']:<5} {r['words']:6} {r['paths']:6}  {({True: 'yes', False: 'no', None: '?'})[r['pid']]:4}  {r['route']}{'; ' + r['note'] if r['note'] else ''}")
        yes = [str(r["page"]) for r in rows if r["pid"]]
        unknown = [str(r["page"]) for r in rows if r["pid"] is None]
        print(f"{len(rows)} page(s); P&ID pages: {','.join(yes) or 'none found'}" + (f"; cannot tell without OCR: {','.join(unknown)}" if unknown else ""))
    if a.cmd == "fetch":
        from urllib.parse import unquote, urlparse
        from .pdftools import fetch
        name = os.path.basename(a.name or unquote(urlparse(a.url).path)) or "drawing"
        if not name.lower().endswith(".pdf"): name += ".pdf"
        os.makedirs(a.out, exist_ok=True); dest = os.path.join(a.out, name)
        if os.path.exists(dest): sys.exit(f"{dest} already exists; choose another --name")
        try: n = fetch(a.url, dest, a.max_mb)
        except Exception as e: sys.exit(f"Not fetched: {e}")
        print(f"Saved {dest} ({n / 1e6:.1f} MB)")
    if a.cmd == "synth":
        from .synth import make
        make(a.out, a.sheets, a.seed, a.format, not a.clean)
    if a.cmd == "score":
        from .evaluate import score, show
        show(score(json.load(open(a.model)), json.load(open(a.truth))))
    if a.cmd == "diff": diff(a)

if __name__ == "__main__": main()
