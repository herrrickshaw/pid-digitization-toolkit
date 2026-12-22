"""Stage 5. Review workbook, narratives and JSON model."""
import csv, os
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL
from .checks import RULES

HEAD, FILL = PatternFill("solid", fgColor="1F3A4D"), PatternFill("solid", fgColor="FFF2CC")
SEV = {"High": "F4B6B0", "Medium": "FCE0A6", "Low": "DDE7EE"}; LINE = Border(bottom=Side(style="thin", color="D9D9D9"))
F = lambda **k: Font(name="Arial", size=k.pop("size", 10), **k)
TODO = {"Design P (barg)", "Design T (C)", "Method / shutdown need", "Isolation before removal", "Voting / delay / reset", "Reviewer decision"}

def table(wb, name, rows, note):
    ws = wb.create_sheet(name); ws["A1"] = name; ws["A1"].font = F(size=14, bold=True); ws["A2"] = note; ws["A2"].font = F(italic=True, color="595959")
    if not rows: ws["A4"] = "No items found."; ws["A4"].font = F(); return ws
    cols = list(dict.fromkeys(c for r in rows for c in r))
    for j, c in enumerate(cols, 1):
        x = ws.cell(4, j, c); x.font = F(bold=True, color="FFFFFF"); x.fill = HEAD; x.alignment = Alignment(wrap_text=True, vertical="center")
        w = max([len(c) * .7] + [len(str(r[c])) for r in rows if r.get(c) is not None]); ws.column_dimensions[CL(j)].width = min(max(w + 3, 9), 26 if "Narrative" not in c else 95)
    ws.row_dimensions[4].height = 32
    for i, r in enumerate(rows, 5):
        for j, c in enumerate(cols, 1):
            v = r.get(c)
            if c == "Match":
                t = {k: CL(cols.index(k) + 1) + str(i) for k in cols}; P = ("capacity", "design P (barg)", "design T (C)")
                v = f'=IF({t["Datasheet capacity"]}="","No datasheet",IF(AND(' + ",".join(f'{t["P&ID " + p]}={t["Datasheet " + p]}' for p in P) + '),"OK","DIFFERS"))'
            x = ws.cell(i, j, v); x.font = F(); x.border = LINE
            if isinstance(v, str) and c != "Match": x.data_type = "s"    # drawing text never becomes a formula
            x.alignment = Alignment(vertical="top", wrap_text=True)
            if c in TODO: x.fill = FILL
            if c == "Severity": x.fill = PatternFill("solid", fgColor=SEV[v])
    ws.freeze_panes = "B5"; ws.auto_filter.ref = f"A4:{CL(len(cols))}{len(rows) + 4}"
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.print_title_rows = "4:4"
    return ws

NOTES = {"Line List": "One row per line number, merged across sheets. Yellow = not on the P&ID; take from the heat and mass balance.", "Valve List": "One row per valve symbol, tagged or not.",
 "Specialty Items": "Strainers and other in-line items.", "Tie-in List": "Where new lines meet existing lines.", "Demolition List": "Everything drawn in the demolition colour.",
 "Equipment Index": "P&ID values against the datasheet register.", "Instrument Index": "Instrument bubbles against the instrument register.",
 "Cause & Effect": "DRAFT from signal lines only. Must be verified against the HAZOP/LOPA and safety requirements specification.", "Control Narratives": "DRAFT text for automation and process engineers to edit."}

def workbook(path, sheets, D, findings, recon, demo):
    wb = Workbook(); ws = wb.active; ws.title = "Summary"; ws.sheet_view.showGridLines = False
    def put(r, c, v, **k): x = ws.cell(r, c, v); x.font = F(**k); return x
    put(1, 1, "P&ID data extraction: review workbook", size=15, bold=True)
    put(2, 1, "SAMPLE: generated test drawings, not a real plant." if demo else "Draft for engineering review. Not for construction.", bold=True, color="C00000")
    def head(r, hs):
        for j, h in enumerate(hs, 1): x = put(r, j, h, bold=True, color="FFFFFF"); x.fill = HEAD
    head(4, ["Deliverable", "Rows"]); r = 5
    for n in D: put(r, 1, n); put(r, 2, f"=COUNTA('{n}'!A5:A{max(len(D[n]), 1) + 4})" if D[n] else 0); r += 1
    r += 1; head(r, ["Open findings", "Count"]); r += 1; end = max(len(findings), 1) + 4; r0 = r
    for s in SEV: put(r, 1, s).fill = PatternFill("solid", fgColor=SEV[s]); put(r, 2, f"=COUNTIF('Findings'!B5:B{end},A{r})"); r += 1
    put(r, 1, "Total", bold=True); put(r, 2, f"=SUM(B{r0}:B{r - 1})", bold=True); r += 2
    head(r, ["Count check", "Seen on drawings", "Rows in list", "Result"]); r += 1
    for x in recon:
        put(r, 1, x["Item"].capitalize()); put(r, 2, x["Seen on drawings"]); put(r, 3, x["Rows in list"]); put(r, 4, f'=IF(B{r}=C{r},"OK","CHECK")'); r += 1
    r += 1
    for t in ("How to use: clear High findings first, then fill the yellow cells.", "X and Y are positions on the drawing in points from the top left, so each row can be traced back.", "Changing a legend rule: edit config/project.yaml and rerun."): put(r, 1, t, color="595959"); r += 1
    ws.column_dimensions["A"].width = 24
    for c in "BCD": ws.column_dimensions[c].width = 18
    table(wb, "Findings", findings, "Consistency check results. Record a decision for each one.")
    for n, rows in D.items(): table(wb, n, rows, NOTES[n])
    cause_matrix(wb, D["Cause & Effect"])
    table(wb, "Drawing Register", [{"Drawing": S["dwg"], "Rev": S["rev"], "File": S["source"], "Read as": S["kind"], "Tags read": S["n_tags"], "Tags tied to symbols": S["n_attached"], "Findings": sum(f["Drawing"] == S["dwg"] for f in findings)} for S in sheets], "Drawings in this run.")
    table(wb, "Check Rules", [{"Code": k, "Severity": v[0], "Meaning": v[1]} for k, v in RULES.items()], "All checks that were run, including those with no findings.")
    wb.save(path)

def cause_matrix(wb, ce):
    ws = wb.create_sheet("C&E Matrix", wb.sheetnames.index("Cause & Effect") + 1)
    ws["A1"] = "C&E Matrix"; ws["A1"].font = F(size=14, bold=True); ws["A2"] = "DRAFT. X = this cause trips this effect."; ws["A2"].font = F(italic=True, color="595959")
    ef = sorted({r["Effect"] for r in ce}); cs = sorted({(r["Cause"], r["Trip condition"], r["Interlock"]) for r in ce}); on = {(r["Cause"], r["Interlock"], r["Effect"]) for r in ce}
    for j, h in enumerate(["Cause", "Condition", "Interlock"] + ef, 1):
        x = ws.cell(4, j, h); x.font = F(bold=True, color="FFFFFF"); x.fill = HEAD; x.alignment = Alignment(text_rotation=90 if j > 3 else 0, horizontal="center", vertical="bottom"); ws.column_dimensions[CL(j)].width = 16 if j < 4 else 5
    ws.row_dimensions[4].height = 75
    for i, c in enumerate(cs, 5):
        for j, v in enumerate(c, 1): x = ws.cell(i, j, v); x.font = F(); x.data_type = "s"
        for j, e in enumerate(ef, 4):
            x = ws.cell(i, j, "X" if (c[0], c[2], e) in on else None); x.font = F(bold=True); x.alignment = Alignment(horizontal="center"); x.border = LINE
    ws.freeze_panes = "D5"

def csv_lists(folder, D):
    """One CSV per list. Cells that a spreadsheet would run as a formula are quoted."""
    os.makedirs(folder, exist_ok=True)
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
    for name, rows in D.items():
        with open(os.path.join(folder, name.lower().replace(" & ", "_and_").replace(" ", "_") + ".csv"), "w", newline="", encoding="utf-8") as f:
            cols = list(dict.fromkeys(c for r in rows for c in r)); w = csv.writer(f); w.writerow(cols)
            w.writerows([safe(r.get(c)) for c in cols] for r in rows)

def narratives(path, D):
    out = ["# Control narratives and trips (DRAFT)\n", "Generated from P&ID signal lines. Verify against the HAZOP/LOPA and safety requirements specification before use.\n"]; d = None
    for r in D["Control Narratives"]:
        if r["Drawing"] != d: d = r["Drawing"]; out.append(f"\n## {d} rev {r['Rev']}\n")
        out.append(f"- **{r['Loop']}** ({r['Kind'].lower()}): {r['Narrative (draft)']}")
    open(path, "w").write("\n".join(out) + "\n")
