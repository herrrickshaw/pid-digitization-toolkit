"""Behaviour found on real CAD drawings, rebuilt here from small synthetic cases. No third-party drawings are stored."""
import csv, subprocess, sys, urllib.request
from pathlib import Path
import pymupdf, pytest, yaml

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from pidkit import geometry, ingest, interpret, isa, pdftools
from pidkit.export import csv_lists

def seg(p, q, w=.5): return dict(p=p, q=q, w=w, dash=False, rgb=(0, 0, 0))

def test_valve_drawn_as_four_loose_lines():
    segs = [seg((0, 0), (16, 8)), seg((0, 8), (16, 0)), seg((0, 0), (0, 8)), seg((16, 0), (16, 8))]
    assert len(geometry.loose_bowties(segs, 6, 24)) == 1
    assert not geometry.loose_bowties(segs[:2], 6, 24)          # a bare crossing is not a valve

def test_valve_drawn_as_two_triangles():
    tri = lambda pts: dict(pts=pts, w=.5, fill=False, rgb=(0, 0, 0))
    assert len(geometry.triangle_bowties([tri([(0, 0), (0, 8), (8, 4)]), tri([(16, 0), (16, 8), (8, 4)])], 6, 24)) == 1

@pytest.mark.parametrize("fn,want", [("PI", ("Pressure", "indicate")), ("LDAH", ("Level differential", "alarm high")), ("QQQ", ("", ""))])
def test_isa_letters(fn, want): assert isa.decode(fn) == want

def test_merged_tags_are_split():
    cfg = yaml.safe_load((ROOT / "config/isa.yaml").read_text())
    import re
    pat = {k: [re.compile(p) for p in (v if isinstance(v, list) else [v])] for k, v in cfg["patterns"].items()}
    parts = interpret._split_tags(dict(s="HV-101 STR-102", box=(0, 0, 140, 10), rot=False), pat)
    assert [p["s"] for p in parts] == ["HV-101", "STR-102"] and parts[0]["box"][2] <= parts[1]["box"][0]

def test_letters_stacked_over_a_number_make_an_instrument():
    cfg = yaml.safe_load((ROOT / "config/isa.yaml").read_text())
    t = lambda s, x, y: dict(s=s, box=(x, y, x + 12, y + 6), rot=False)
    got = interpret._stacked([t("PI", 100, 100), t("223", 100, 107), t("AT", 300, 300)], cfg)
    assert [o["tag"] for o in got] == ["PI-223"]

def test_page_list():
    assert pdftools.parse_pages("2,4,6-8", 7) == [1, 3, 5, 6]
    with pytest.raises(ValueError): pdftools.parse_pages("two", 7)

def test_pid_pages_are_told_from_legends():
    d = pymupdf.open()
    for title in ("PIPING AND INSTRUMENTATION DIAGRAM", "P&ID LEGEND AND SYMBOLS"):
        p = d.new_page(width=1224, height=792); p.insert_text((900, 750), title)
        p.insert_text((100, 100), "PI"); p.insert_text((200, 100), "FT")
    assert [pdftools.is_pid(p) for p in d] == [True, False]

def test_lettering_drawn_as_strokes_keeps_the_vector_pipes(tmp_path, monkeypatch):
    d = pymupdf.open(); p = d.new_page(width=600, height=400)
    sh = p.new_shape(); sh.draw_line((50, 200), (550, 200)); sh.finish(width=1.5, closePath=False)
    for i in range(ingest.OUTLINED_MIN + 50):                    # the "letters": short strokes inside one box
        x = 100 + i % 40; sh.draw_line((x, 102), (x + .8, 108)); sh.finish(width=.3, closePath=False)
    sh.commit(); f = tmp_path / "o.pdf"; d.save(f)
    monkeypatch.setattr(ingest, "read_scan", lambda img, zoom: dict(ingest._new("scan"), texts=[dict(s="PI", box=(98, 100, 145, 110), rot=False, conf=.9)]))
    pg, = ingest.read_pdf(str(f))
    assert pg["kind"] == "pdf" and pg["ocr_text"] and [t["s"] for t in pg["texts"]] == ["PI"]
    assert len(pg["segs"]) == 1

@pytest.mark.parametrize("url", ["http://example.org/a.pdf", "file:///etc/hosts"])
def test_fetch_is_https_only(url, tmp_path):
    with pytest.raises(ValueError): pdftools.fetch(url, tmp_path / "x.pdf")

def test_fetch_refuses_a_web_page(tmp_path, monkeypatch):
    class Page:
        def __enter__(s): return s
        def __exit__(*a): pass
        def geturl(s): return "https://example.org/a.pdf"
        def read(s, n): return b"<html>are you a robot?</html>"
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Page())
    with pytest.raises(ValueError, match="did not return a PDF"): pdftools.fetch("https://example.org/a.pdf", tmp_path / "x.pdf")
    assert not (tmp_path / "x.pdf").exists()

def test_csv_cells_cannot_run_as_formulas(tmp_path):
    csv_lists(tmp_path, {"Valve List": [{"Tag": "=1+1"}]})
    assert list(csv.reader(open(tmp_path / "valve_list.csv")))[1] == ["'=1+1"]

def test_isa_profile_runs_on_the_synthetic_set(tmp_path):
    cli = lambda *a: subprocess.run([sys.executable, "-m", "pidkit", *map(str, a)], cwd=ROOT, capture_output=True, text=True)
    cli("synth", tmp_path, "--sheets", 2)
    r = cli("run", tmp_path / "drawings", "--profile", "isa", "--out", tmp_path / "o", "--csv")
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stdout[-800:] + r.stderr[-800:]
    rows = list(csv.DictReader(open(tmp_path / "o/csv/instrument_index.csv")))
    assert rows and all(x["Tag"] for x in rows)

def test_drawing_number_comes_from_its_label_not_from_a_tag_series():
    t = lambda s, x, y, h=6: dict(s=s, box=(x, y, x + 8 * len(s), y + h), rot=False)
    tags = [t(f"AB-V-CD-0{n}", 900, 700 + n % 7 * 9) for n in (201, 202, 203)]
    assert interpret._title_guess(dict(texts=tags + [t("X", 0, 0), t("Y", 1000, 800)])) is None
    assert interpret._title_guess(dict(texts=tags + [t("DRAWING NO.", 900, 740), t("I121", 930, 760, 14)])) == "I121"
