# pidkit: P&ID drawings to process deliverables

Reads P&IDs, builds one connected data model, and writes the line, valve, specialty, tie-in and demolition lists,
equipment and instrument indexes, cause and effect, and draft control narratives. Consistency checks always run.

**Status: v0.3, early.** Lists from CAD drawings are fully scored only on generated drawings. It now reads public real-world P&ID PDFs, partly. Check every row.

## Test results

| Test | Result |
|---|---|
| Generated CAD drawings (PDF, DXF, messy PDF), up to 89 sheets | All items and planted errors correct. The generator shares this tool's assumptions, so this tests the code, not real-world accuracy. |
| Code tests | 39 pass |
| Public scans, 5 not used for tuning | Instrument tags readable 164 of 196 (3 of 196 with the earlier OCR). Equipment 70 of 118 (15 before) |
| Same 5: instrument bubbles read as complete tags | 178 of 199 match the answer key; 191 of 199 match the drawing when checked by eye |
| Public scans, 3 used for tuning | Instruments 90 of 111, equipment 43 of 44 |

Notes on the public test:
- Drawings and answer key come from [DiagEx-Repro](https://github.com/hkoziolek/DiagEx-Repro). Repeat with `python tests/external_check.py DiagEx-Repro`.
- It checks tag text, not pipe connections or finished lists.
- One fix (upside-down reading of short tags) was made after seeing errors on the 5 drawings. The first run, before that, gave 163 of 196 and 174 of 199.
- The key has errors. On `open100-1` the drawing shows 11857 and 11561 where the key has 1857 and 1156. Scores above use the key as published.
- Low-resolution scans are weakest: on `two-tanks`, 27 of 67 equipment tags were readable.

## Reading real P&ID PDFs

    python -m pidkit fetch https://host/drawings.pdf --out drawings     # https only, refuses anything that is not a PDF
    python -m pidkit inspect drawings/drawings.pdf                      # which pages are P&IDs, and how each will be read
    python -m pidkit run drawings --profile isa --pid-only --csv --out out

`--profile isa` (`config/isa.yaml`) is a loose ISA-5.1 starting point for a drawing whose legend you have not set up.
`--pages 2,4,6-8` picks pages. `--csv` writes one CSV per list next to the workbook.
When lettering is drawn as strokes, the pipes and shapes are kept from the vectors and the words are read by OCR.

### What it did on public drawings

Four sets used while building the profile (8 P&ID sheets): 93 lines, 66 valves, 201 instruments, title block on 7 of 8, about 14 s.
The previous version found no lines, 3 valves, no title blocks and 6,899 findings on the same pages.
There is no answer key for these; the notes are hand counts by eye.

| Source | What was checked |
|---|---|
| [City of Winnipeg bid drawing](https://legacy.winnipeg.ca/finance/findata/matmgt/documents/2024/721-2024/721-2024_ADDENDUM_11/721-2024_Addendum_11-Drawing_1-0101-MPID-P601-001-R01.pdf) | 27 of 27 tagged valves, 31 of 31 instruments, 9 of 9 equipment. About 25 small untagged drain valves missed, 1 false valve from a logo |
| [EPA-hosted Pahala WWTP design-build set](https://www.epa.gov/system/files/documents/2021-08/pahala-wwtp-design-build-drawings-2021-07-23.pdf) | Sheet P-101: 25 of 25 instruments |
| [Vaal Central Water tender drawings](https://vaalcentralwater.co.za/wp-content/uploads/2026/08/Drawings_combined.pdf) | 18 of 18 tagged valves on sheet 006 |
| [City of Eureka cogeneration set](https://www.eurekaca.gov/DocumentCenter/View/8163/Elk_River_WWTP_Cogen_Rehab_Drawings_Half_Size?bidId=) | `--pid-only` picks the one P&ID of 34 pages; 24 of about 28 instruments |

These numbers flatter the tool, because the profile was adjusted to these sheets.

### On a set it had not seen

A 33-page [Utah wastewater instrumentation set](https://morrisele.com/wp-content/uploads/Mtn-Green-BNR-WWTP-2023-12.23.22-Instrumentation-Drawings.pdf)
was run only after the work above. 16 pages are drawings with lettering drawn as strokes or P&ID text.

| | First run, unchanged | After adding the OCR-text route and a drawing number fix |
|---|---|---|
| Instruments | 5 | 265 |
| Valves | 15 | 30 |
| Lines | 0 | 38 (not checked) |
| Drawing numbers | none of them correct | 3 exact, 10 with the letter I read as 1, 1 wrong, 2 not read |
| Time | 3.5 min | 4 min |

On sheet I121, 41 instruments were read of about 118 counted by eye. Valve tags such as `PB-V-BB-00201` do not match
the `isa` patterns, so many valves are missed. No equipment was listed. The second column is no longer a blind test.
**Expect a new drawing set to need its own patterns, and do not treat any list as complete.**

The drawings are not included in this repository; they belong to their publishers.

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
| 1 Read | `ingest.py`, `pdftools.py` | Vector PDF, DXF or scan becomes plain lines, shapes and text. Convert DWG to DXF first. |
| 2 Interpret | `interpret.py`, `geometry.py`, `isa.py` | Shapes become symbols, text becomes tags, pipes and signals become a connected graph. |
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
- With the `isa` profile several consistency checks are switched off (see `skip_checks`), since it does not know your legend.
- `--pid-only` cannot judge a page with no text layer, so it keeps it.
- Scans give tag lists only: no from/to, tie-ins, demolition scope, loops or trips. Allow about a minute per sheet, and check every tag.
- Symbols it looks for: bow-tie valves, bubbles, diamonds, five-sided connectors, rectangles and circles for equipment. Other shapes need new rules in `interpret.py`.
- Text drawn as strokes (common with SHX fonts) is read by OCR, which misses tags. Export with TrueType text where you can.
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
