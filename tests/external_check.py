"""Outside test on 10 public P&IDs. Files are not redistributed here:
    git clone https://github.com/hkoziolek/DiagEx-Repro
    python tests/external_check.py DiagEx-Repro [--only tuning|unseen|vector]
Reports, against the published answer key: tag text readable, and instrument bubbles read exactly right.
"""
import argparse, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from pidkit.ingest import read_pdf
from pidkit.progress import Progress
SETS = {"tuning": ["butane1", "grit-washer1", "open100-1"], "unseen": ["butane2", "open100-2", "open100-3", "open100-4", "two-tanks"], "vector": ["dexpi-reference", "tennessee1"]}
norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
def label(s):                                              # key adds notes such as "HS-2901A2 STOP/START"; the tag is the first part
    m = re.match(r"^([A-Z]{1,6})[\s-]+([\d][\w.\-]*)", s); return f"{m[1]}-{m[2]}" if m else s
def check(src, n):
    T = [json.loads(l) for l in open(os.path.join(src, "eval/datasets", n, "annotations.truth.jsonl")) if l.strip()]; t0 = time.perf_counter()
    pg = read_pdf(os.path.join(src, "tests/p-ids-public", n + ".pdf"))[0]
    words = {norm(w) for t in pg["texts"] for w in [t["s"], *re.split(r"[\s/]", t["s"])]} | {norm(w[0]) for c in pg["circles"] for w in c.get("words", [])}
    def seen(l): p = [norm(x) for x in label(l).split("-", 1)]; return norm(label(l)) in words or (all(x in words for x in p) if re.search(r"\d", l) else all(norm(x) in words for x in l.split() if norm(x)))
    K = {k: [t["label"] for t in T if t["kind"] == k and t.get("label")] for k in ("equipment", "instrument")}
    bub = [norm("".join(w[0] for w in c["words"])) for c in pg["circles"] if c.get("words")]; key = {norm(label(l)) for v in K.values() for l in v}; ins = {norm(label(l)) for l in K["instrument"]}
    return dict(name=n, eq=(sum(map(seen, K["equipment"])), len(K["equipment"])), ins=(sum(map(seen, K["instrument"])), len(K["instrument"])),
                bub_right=sum(b in key for b in bub), bub_all=len(bub), bub_ins=len(ins & set(bub)), n_ins=len(ins), wrong=sorted(b for b in bub if b not in key),
                where=[(norm(''.join(w[0] for w in c['words'])), [round(v) for v in (*c['c'], c['r'])]) for c in pg['circles'] if c.get('words')],
                miss=[l for v in K.values() for l in v if not seen(l)][:12], s=time.perf_counter() - t0)
if __name__ == "__main__":
    P = argparse.ArgumentParser(); P.add_argument("src"); P.add_argument("--only", choices=SETS); P.add_argument("--json"); a = P.parse_args()
    for g in [a.only] if a.only else SETS:
        p = Progress(len(SETS[g]), g); R = []
        for n in SETS[g]: R.append(check(a.src, n)); p.step(n)
        print(f"{g:16}{'equipment':>11}{'instruments':>13}{'bubble tags right':>20}{'of key tags':>13}{'time':>7}")
        for r in R: print(f"{r['name']:16}{r['eq'][0]:>7}/{r['eq'][1]:<4}{r['ins'][0]:>8}/{r['ins'][1]:<4}{r['bub_right']:>12}/{r['bub_all']:<6}{r['bub_ins']:>8}/{r['n_ins']:<5}{r['s']:6.0f}s")
        S = lambda f: sum(map(f, R)); print(f"{'TOTAL':16}{S(lambda r: r['eq'][0]):>7}/{S(lambda r: r['eq'][1]):<4}{S(lambda r: r['ins'][0]):>8}/{S(lambda r: r['ins'][1]):<4}{S(lambda r: r['bub_right']):>12}/{S(lambda r: r['bub_all']):<6}{S(lambda r: r['bub_ins']):>8}/{S(lambda r: r['n_ins']):<5}")
        if a.json: json.dump(R, open(a.json, "w"))
        if g != "unseen":
            for r in R: print("  ", r["name"], "not in key:", r["wrong"], "| missed:", r["miss"])
