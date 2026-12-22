# pidkit: P&ID drawings to process deliverables

Reads P&IDs, builds one connected data model, and writes the line, valve, specialty, tie-in and demolition lists,
equipment and instrument indexes, cause and effect, and draft control narratives. Consistency checks always run.

**Status: v0.1, early.** Full scores exist only for generated test drawings. On 10 outside public P&IDs the result was mixed; see below.

## Test results

| Test | Result |
|---|---|
| Generated CAD drawings (PDF, DXF, messy PDF), up to 89 sheets | All items and planted errors correct. The generator shares this tool's assumptions, so this tests the code, not real-world accuracy. |
| 10 public P&IDs, legend not configured | Pilot gate stopped the run, as it should |
| Tag text readable, 2 public vector PDFs | 24 of 29 equipment, 42 of 42 instruments |
| Tag text readable, 8 public scans or image PDFs | 26 of 162 equipment, 3 of 307 instruments. **Do not use the scan route for real work yet.** |

The public set is from [DiagEx-Repro](https://github.com/hkoziolek/DiagEx-Repro). Repeat it with `python tests/external_check.py DiagEx-Repro`.
It measures whether tag text can be read, not whether the lists are right.

## Quick start

    pip install -r requirements.txt          # scans also need the Tesseract program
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
| 4 Check | `checks.py` | 28 rules plus a count check: symbols seen must equal rows written. |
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
- Scans are weak on real drawings (see test results) and give tag lists only: no from/to, tie-ins, demolition scope, loops or trips.
- Symbols it looks for: bow-tie valves, bubbles, diamonds, five-sided connectors, rectangles and circles for equipment. Other shapes need new rules in `interpret.py`.
- PDFs whose text is drawn as strokes (common with SHX fonts) have no readable text. Export again with TrueType text, or print to image and use the scan route.
- New/existing/demolition scope relies on line colour. Hatching and revision clouds are not read.
- PyMuPDF is AGPL or commercial. Check the licence before you sell or host this for clients.

## Next steps, in order

1. Run on 3 to 5 real drawings and tune the legend.
2. Symbol templates for your valve types.
3. Replace the scan route with a trained detector or a vision-model agent (see `LANDSCAPE.md`, reusable repos).
4. DEXPI export through pyDEXPI, for Smart P&ID, AVEVA, COMOS or Plant 3D.
5. Rule-suggested interlocks, compared with the ones drawn.

See `LANDSCAPE.md` for vendors, users and papers.

## Licence

No licence has been chosen yet, so normal copyright applies: others can view this code but not reuse it.
Drawings in `sample/` are generated and describe no real plant.
