"""Outside test on 10 public P&IDs. Files are not redistributed here:
    git clone https://github.com/hkoziolek/DiagEx-Repro
    python tests/external_check.py DiagEx-Repro
Asks two questions: (1) does the pilot gate stop a set whose legend is not configured? (2) is the tag text itself readable?
"""
import glob, json, os, re, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from pidkit.ingest import read_pdf
from pidkit.progress import Progress
src = sys.argv[1]; pdfs = sorted(glob.glob(os.path.join(src, "tests/p-ids-public/*.pdf"))); norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
r = subprocess.run([sys.executable, "-m", "pidkit", "run", os.path.abspath(os.path.dirname(pdfs[0])), "--out", tempfile.mkdtemp()], cwd=ROOT, capture_output=True, text=True)
print("pilot gate:", "STOPPED the run (correct)" if "STOPPED" in r.stdout else "did not stop"); p = Progress(len(pdfs), "read"); rows = []
for f in pdfs:
    n = os.path.basename(f)[:-4]; pg = read_pdf(f)[0]; T = [json.loads(l) for l in open(os.path.join(src, "eval/datasets", n, "annotations.truth.jsonl")) if l.strip()]
    words = {norm(w) for t in pg["texts"] for w in [t["s"], *t["s"].split()]} | {norm(w[0]) for c in pg["circles"] for w in c.get("words", [])}
    def seen(l): parts = [norm(x) for x in re.split(r"[\s\-]+", str(l)) if norm(x)]; return norm(l) in words or all(x in words for x in parts)
    out = [n, pg["kind"]]
    for k in ("equipment", "instrument"): L = [t["label"] for t in T if t["kind"] == k and t.get("label")]; out += [sum(map(seen, L)), len(L)]
    rows.append(out); p.step(n)
print(f"{'drawing':18}{'source':8}{'equipment':>12}{'instruments':>13}   (tag text readable / tags in answer key)")
for r in rows: print(f"{r[0]:18}{r[1]:8}{r[2]:>7}/{r[3]:<4}{r[4]:>8}/{r[5]}")
for k in ("pdf", "scan"):
    R = [r for r in rows if r[1] == k]; print(f"{k}: equipment {sum(r[2] for r in R)}/{sum(r[3] for r in R)}, instruments {sum(r[4] for r in R)}/{sum(r[5] for r in R)}")
