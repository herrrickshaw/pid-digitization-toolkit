"""Awkward inputs that real drawing sets contain."""
import csv, json, subprocess, sys
from pathlib import Path
import openpyxl, pymupdf, pytest, yaml
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from pidkit.evaluate import score
def cli(*a): return subprocess.run([sys.executable, "-m", "pidkit", *map(str, a)], cwd=ROOT, capture_output=True, text=True)
@pytest.fixture
def s(tmp_path): cli("synth", tmp_path / "s", "--sheets", 3); return tmp_path / "s"
def run(s, *x, reg=True):
    r = cli("run", s / "drawings", *(["--registers", s / "registers"] if reg else []), "--out", s / "o", *x); m = s / "o/model.json"
    assert "Traceback" not in r.stderr, r.stderr[-1500:]
    return r, json.load(open(m)) if m.exists() else None
def perfect(s, M): 
    for k, v in score(M, json.load(open(s / "truth.json"))).items(): assert v["precision"] == v["recall"] == 1, (k, v)
def edit(p, fn):
    d = pymupdf.open(p); d = fn(d) or d; b = d.tobytes(); d.close(); Path(p).write_bytes(b)
def scaled(k):
    def f(d): n = pymupdf.open(); pg = n.new_page(width=1190 * k, height=842 * k); pg.show_pdf_page(pg.rect, d, 0); return n
    return f

def test_rotated_page(s):
    for p in (s / "drawings").glob("*.pdf"): edit(p, lambda d: d[0].set_rotation(90))
    perfect(s, run(s)[1])
@pytest.mark.parametrize("k", [2.0, 2.83])
def test_larger_sheet_size(s, k):                          # A1 and A0 instead of A3
    for p in (s / "drawings").glob("*.pdf"): edit(p, scaled(k))
    _, M = run(s); perfect(s, M); v = next(v for v in M["sheets"][0]["valves"] if v["tag"] == "XV-1001"); assert abs(v["at"][0] - 200 * k) < 2   # positions stay in page units
def test_all_sheets_in_one_pdf(s):
    d = pymupdf.open(); fs = sorted((s / "drawings").glob("*.pdf"))
    for p in fs: d.insert_pdf(pymupdf.open(p))
    b = d.tobytes(); [p.unlink() for p in fs]; (s / "drawings/set.pdf").write_bytes(b); perfect(s, run(s)[1])
def test_blank_page_is_reported(s):
    d = pymupdf.open(); d.new_page(); d.save(s / "drawings/blank.pdf"); _, M = run(s, "--force"); assert any(f["Code"] == "E01" and "blank" in f["Item"] for f in M["findings"])
def test_password_protected_pdf_is_reported(s):
    d = pymupdf.open(s / "drawings/PID-1010.pdf"); d.save(s / "drawings/locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"); _, M = run(s, "--force"); assert any(f["Code"] == "E01" and "locked" in f["Item"] for f in M["findings"])
def test_two_revisions_of_one_drawing(s):
    (s / "drawings/old copy.pdf").write_bytes((s / "drawings/PID-1010.pdf").read_bytes()); _, M = run(s); assert any(f["Code"] == "E05" for f in M["findings"])
def test_no_registers(s): _, M = run(s, reg=False); assert M["findings"] and not any(f["Code"] in ("I01", "I02") for f in M["findings"])
def test_register_with_missing_columns(s):
    (s / "registers/equipment_datasheets.csv").write_text("tag,service\nV-1001,DRUM\n"); (s / "registers/instrument_register.csv").write_text("tag\nLT-1001\n"); run(s)
def test_register_with_messy_values(s):
    p = s / "registers/equipment_datasheets.csv"; R = list(csv.DictReader(open(p))); R[0]["capacity"] = "20 m3"; R[1]["design_p"] = "n/a"; R[2]["tag"] = " " + R[2]["tag"] + " "
    with open(p, "w", newline="") as f: w = csv.DictWriter(f, R[0]); w.writeheader(); w.writerows(R)
    q = s / "registers/instrument_register.csv"; q.write_text(q.read_text().replace("12 barg", "TBC")); _, M = run(s); assert not any(f["Code"] == "Q01" and f["Item"] == R[2]["tag"].strip() for f in M["findings"])
def test_drawing_text_cannot_become_an_excel_formula(s):
    edit(s / "drawings/PID-1010.pdf", lambda d: d[0].insert_text((60, 800), 'C-9999 | =HYPERLINK("http://x","y") | CAP 1 m3 | DP 1 barg | DT 1 C', fontsize=6) and None)
    p = s / "registers/instrument_register.csv"; p.write_text(p.read_text().replace("0-100 %", "=1+1")); run(s); wb = openpyxl.load_workbook(s / "o/PID_deliverables.xlsx")
    assert not [c.coordinate for r in wb["Instrument Index"].iter_rows(min_row=5) for c in r if c.data_type == "f"]
def test_fraction_sizes(s):
    import re; c = yaml.safe_load(open(ROOT / "config/project.yaml"))["patterns"]["line"]; from pidkit.checks import size_in
    for t, v in (('1-1/2"-HC-1001-A1A-H', 1.5), ('3/4"-HC-1001-A1A-N', .75), ('10"-HC-1001-A1A-N', 10), ('2.5"-HC-1001-A1A-N', 2.5)): assert size_in(re.fullmatch(c, t)["size"]) == v
def test_revision_compare(s, tmp_path):
    run(s); cli("synth", tmp_path / "n", "--sheets", 3, "--clean"); run(tmp_path / "n"); r = cli("diff", s / "o/model.json", tmp_path / "n/o/model.json"); assert r.returncode == 0 and "differences" in r.stdout and "HV-1003: ADDED" in r.stdout
def test_empty_folder(tmp_path): r = cli("run", tmp_path, "--out", tmp_path / "o"); assert r.returncode and "No drawings" in r.stderr and "Traceback" not in r.stderr
def test_bad_config_is_explained(s, tmp_path):
    c = tmp_path / "c.yaml"; c.write_text("patterns: {line: '('}"); r = cli("run", s / "drawings", "--out", s / "o", "--config", c); assert r.returncode and "Traceback" not in r.stderr and "config" in (r.stderr + r.stdout).lower()
def test_interrupted_cache_file_is_ignored(s):
    run(s); [c.write_text('{"half') for c in (s / "o/cache").glob("*.json")]; perfect(s, run(s)[1])
