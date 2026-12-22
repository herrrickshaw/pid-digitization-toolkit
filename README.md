# pidkit: P&ID drawings to process deliverables

Reads P&IDs, builds one connected data model, and writes the line, valve, specialty, tie-in and demolition lists,
equipment and instrument indexes, cause and effect, and draft control narratives. Consistency checks always run.

**Status: v0.2, early.** Lists from CAD drawings are fully scored only on generated drawings. Scans give tag lists that need checking.

## Test results

| Test | Result |
|---|---|
| Generated CAD drawings (PDF, DXF, messy PDF), up to 89 sheets | All items and planted errors correct. The generator shares this tool's assumptions, so this tests the code, not real-world accuracy. |
| Code tests | 23 pass, 95% of lines covered |
| Public scans, 5 not used for tuning | Instrument tags readable 164 of 196 (3 of 196 with the earlier OCR). Equipment 70 of 118 (15 before) |
| Same 5: instrument bubbles read as complete tags | 178 of 199 match the answer key; 191 of 199 match the drawing when checked by eye |
| Public scans, 3 used for tuning | Instruments 90 of 111, equipment 43 of 44 |

Notes on the public test:
- Drawings and answer key come from [DiagEx-Repro](https://github.com/hkoziolek/DiagEx-Repro). Repeat with `python tests/external_check.py DiagEx-Repro`.
- It checks tag text, not pipe connections or finished lists.
- One fix (upside-down reading of short tags) was made after seeing errors on the 5 drawings. The first run, before that, gave 163 of 196 and 174 of 199.
- The key has errors. On `open100-1` the drawing shows 11857 and 11561 where the key has 1857 and 1156. Scores above use the key as published.
- Low-resolution scans are weakest: on `two-tanks`, 27 of 67 equipment tags were readable.

## Quick start

    pip install -r requirements.txt          # includes the OCR used for scans; runs offline
    python -m pidkit synth demo --sheets 3   # make test drawings
    python -m pidkit run demo/drawings --registers demo/registers --out demo/output --demo
    python -m pidkit score demo/output/model.json demo/truth.json
    python -m pidkit diff old/model.json new/model.json     # revision compare
    python -m pytest -q

## How it works

| Stage | File | What it does |
|---|---|---|
| 1 Read | `ingest.py` | Vector PDF, DXF or scan becomes plain lines, shapes and text. Convert DWG to DXF first. |
| 2 Interpret | `interpret.py` | Shapes become symbols, text becomes tags, pipes and signals become a connected graph. |
| 3 Deliver | `deliver.py` | The graph becomes the lists. Lines that cross sheets are merged. |
| 4 Check | `checks.py` | 30 rules plus a count check: symbols seen must equal rows written. |
| 5 Export | `export.py` | Excel review workbook, narrative text, `model.json`. |

A run starts with a pilot of 3 drawings spread across the set. If the pilot gate fails, the run stops before scaling.
Progress, elapsed time and time left are shown at each stage. Unchanged drawings are taken from cache on a rerun.

## Where each deliverable comes from

| Deliverable | Taken from the drawing | Must come from elsewhere |
|---|---|---|
| Line list | Number, size, fluid, class, insulation, from, to | Design and operating P/T (heat and mass balance) |
| Valve and specialty lists | Tag, type by tag prefix, line, size, class | Set pressures (register), datasheet data |
| Tie-in list | Point number, existing line, new line, sizes | Hot tap or shutdown, isolation plan |
| Demolition list | Everything in the demolition colour | Isolation, cleaning, permit steps |
| Equipment and instrument indexes | Tags, data block, location | Datasheet register, for comparison |
| Cause and effect, narratives | Signal lines through each interlock | Voting, delay, reset, fail position, SIL |

Cause and effect output is a draft. Verify it against the HAZOP/LOPA and the safety requirements specification.

## Using it on your own drawings

1. Edit `config/project.yaml` to match your legend sheet: number formats, valve prefixes, colours, pipe classes, sizes in points.
2. Put your datasheet and instrument registers in the two CSV formats shown in `sample/registers`.
3. Hand-check 3 to 5 drawings, save the answers in the `truth.json` format, and run `score`.
4. Scale only when the score meets your target. Keep a person signing off every High finding.

## Known limits

- Valve type comes from the tag prefix, not from the symbol shape. Untagged valves are listed, but not typed.
- Scans give tag lists only: no from/to, tie-ins, demolition scope, loops or trips. Allow about a minute per sheet, and check every tag.
- Symbols it looks for: bow-tie valves, bubbles, diamonds, five-sided connectors, rectangles and circles for equipment. Other shapes need new rules in `interpret.py`.
- PDFs whose text is drawn as strokes (common with SHX fonts) have no readable text. Export again with TrueType text, or print to image and use the scan route.
- New/existing/demolition scope relies on line colour. Hatching and revision clouds are not read.
- PyMuPDF is AGPL or commercial. Check the licence before you sell or host this for clients.

## Next steps, in order

1. Run on 3 to 5 real drawings and tune the legend.
2. Symbol templates for your valve types.
3. Line tracing on scans, so they get from/to as well (see `LANDSCAPE.md`, reusable repos).
4. DEXPI export through pyDEXPI, for Smart P&ID, AVEVA, COMOS or Plant 3D.
5. Rule-suggested interlocks, compared with the ones drawn.

See `LANDSCAPE.md` for vendors, users and papers.

## Licence

This code is MIT. Its PDF library, PyMuPDF, is AGPL or commercial, so check that before you distribute or host a product built on it.
Drawings in `sample/` are generated and describe no real plant.
