"""python -m pytest -q   Every route is scored against known answers."""
import json, subprocess, sys, pytest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def cli(*a): return subprocess.run([sys.executable, "-m", "pidkit", *map(str, a)], cwd=ROOT, capture_output=True, text=True)
def go(tmp, fmt, n, *x):
    cli("synth", tmp / "s", "--sheets", n, "--format", fmt, *x)
    r = cli("run", tmp / "s/drawings", "--registers", tmp / "s/registers", "--out", tmp / "o"); assert r.returncode == 0, r.stdout + r.stderr
    from pidkit.evaluate import score
    return score(json.load(open(tmp / "o/model.json")), json.load(open(tmp / "s/truth.json"))), json.load(open(tmp / "o/model.json")), r.stdout
@pytest.mark.parametrize("fmt", ["pdf", "dxf", "messy"])
def test_vector_routes(tmp_path, fmt):
    R, M, _ = go(tmp_path, fmt, 18)
    for k, r in R.items(): assert r["precision"] == r["recall"] == 1, (k, r)
    assert all(x["Seen on drawings"] == x["Rows in list"] for x in M["reconciliation"])
def test_clean_set_has_no_false_alarms(tmp_path):
    _, M, _ = go(tmp_path, "pdf", 6, "--clean"); assert M["findings"] == []
def test_scan_reads_tags(tmp_path):
    R, M, out = go(tmp_path, "scan", 2); assert R["valve tags"]["precision"] > .95 and R["equipment"]["recall"] == 1 and R["instruments"]["recall"] >= .9; exp = R["line numbers"]["expected"]; assert R["line numbers"]["correct"] >= exp - 1
    assert "WARNING" in out and M["deliverables"]["Cause & Effect"] == []
def test_wrong_legend_stops_at_pilot(tmp_path):
    cli("synth", tmp_path / "s", "--sheets", 5); c = tmp_path / "bad.yaml"; c.write_text((ROOT / "config/project.yaml").read_text().replace("valve_size: [9, 22]", "valve_size: [30, 40]"))
    r = cli("run", tmp_path / "s/drawings", "--out", tmp_path / "o", "--config", c); assert r.returncode == 2 and "STOPPED" in r.stdout and "STAGE 2" not in r.stdout
def test_corrupt_file_is_reported(tmp_path):
    cli("synth", tmp_path / "s", "--sheets", 3); (tmp_path / "s/drawings/PID-9999.pdf").write_text("not a pdf")
    cli("run", tmp_path / "s/drawings", "--out", tmp_path / "o", "--force"); assert any(f["Item"] == "PID-9999.pdf" for f in json.load(open(tmp_path / "o/model.json"))["findings"])
