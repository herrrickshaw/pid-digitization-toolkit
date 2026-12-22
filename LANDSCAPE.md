# Who else is doing this

Searched 22 December 2026. Vendor accuracy and time-saving figures are the vendors' own claims, not independently checked.

## Companies

| Who | What | Reported result | Link |
|---|---|---|---|
| ABB (CAYENNE research prototype) | P&ID topology to interlocks, cause-and-effect matrices, control logic | Rules could generate 91% of interlocks across four plant studies; about 15% less control-logic effort estimated | https://new.abb.com/news/detail/116716/topology-machine |
| TCS | Paper P&IDs to intelligent formats for operators in Qatar and the UAE | None published in the article | https://www.khaleejtimes.com/business/tcs-steps-up-digital-ai-and-sectorwide-transformation-push-across-uae-and-gcc |
| Tata Consulting Engineers | Asset information system for ten IOCL refinery sites, P&IDs in scope | Millions of documents over two phases | https://www.tataconsultingengineers.com/case_study/asset-information-management-system-for-iocl-refineries-division/ |
| Cognite | Links P&IDs to live plant data | Vendor blog | https://www.cognite.com/en/resources/blog/unlocking-the-power-of-operations-cognite-s-unique-approach-to-interactive-documents-and-p-and |
| Worley (Replic8) | Automated engineering for repeat well pads | 14 P&IDs in place of about 120 | https://www.worley.com/en/solutions/case-studies/digital-and-technology/automating-engineering-for-standardized-facilities |
| Pathnovo | Line and valve lists from P&IDs | Claims six weeks cut to 48 hours | https://pathnovo.com/blog/line-list-automation-p-and-id |
| Markovate | Equipment list, instrument index, line list | Product page | https://markovate.com/ai-pid-digitization/ |
| Novek | Line, tag and instrument lists, MTO | Product page | https://novek.ai/use-cases/ |
| Semantum, PNID.IO and CAD vendors | DEXPI conversion and support | Software list | https://dexpi.org/software/ |

## Papers and data

| Source | Why it matters | Link |
|---|---|---|
| Jamieson et al., 2024, review | Best starting point on deep learning for engineering diagrams | https://doi.org/10.1007/s10462-024-10779-2 |
| Moreno-Garcia et al., review and framework | Earlier review with an industry case study | https://doi.org/10.1007/s00521-018-3583-1 |
| Stuermer et al., PID2Graph, 2024-25 | Public dataset with connections labelled; transformer beats separate steps on edges | https://arxiv.org/abs/2411.13929 |
| Paliwal et al., Digitize-PID, 2021 | Full pipeline plus a 500-sheet synthetic dataset | https://arxiv.org/abs/2109.03794 |
| Prasad and Mahapatra (IIT Bombay), SynthPID, 2026 | Synthetic training data; 63.8% edge mAP on real drawings; code published | https://arxiv.org/abs/2604.16513 |
| Zhu et al. (Imperial College), 2026 | Multimodal LLMs: tags near 100%, connections 74-81% at best, two drawings only | https://arxiv.org/abs/2607.19568 |
| ID2 conversion tool, Energies, 2019 | Images to intelligent P&ID, about 16 times faster than manual in its case study | https://doi.org/10.3390/en12132593 |
| An et al. (Loughborough) | Rules that write cause-and-effect tables from P&IDs | https://www.scribd.com/doc/298935496/41An-pdf |

## Reusable GitHub repos

Cloned and inspected on 22 December 2026. None of their code is included here. Repos with no licence are for reading only.

| Repo | Licence | Use it for |
|---|---|---|
| [hkoziolek/DiagEx-Repro](https://github.com/hkoziolek/DiagEx-Repro) (ABB authors) | Apache-2.0 | Scan route: vision-model agent that writes DEXPI. Its own results file averages F1 0.92 for equipment and 0.90 for instruments on 10 drawings, but 0.29 for connections on 3. Also 10 public P&IDs with an answer key (it has some errors, see README) |
| [process-intelligence-research/pyDEXPI](https://github.com/process-intelligence-research/pyDEXPI) (TU Delft) | AGPL-3.0 | DEXPI 2.0.1 read, write and graph tools |
| [Azure-Samples/digitization-of-piping-and-instrument-diagrams](https://github.com/Azure-Samples/digitization-of-piping-and-instrument-diagrams) (Microsoft) | MIT | Symbol, text and line detection plus graph building as a service |
| [mgupta70/PID_Symbol_Detection](https://github.com/mgupta70/PID_Symbol_Detection) | MIT | Two-stage symbol detection with few-shot classes; suits a client's own legend |
| [hassan-hfk/pnid-symbol-detection-yolo26](https://github.com/hassan-hfk/pnid-symbol-detection-yolo26) | MIT | Trained symbol detector and training scripts. Check the YOLO library's own licence |
| [mgupta70/PIDQA](https://github.com/mgupta70/PIDQA) | CC0 | Question and answer test data |
| [TUDoAD/DEXPI2graphML](https://github.com/TUDoAD/DEXPI2graphML) | LGPL-3.0 | DEXPI to graph conversion |
| [ChemE-as-Code/core](https://github.com/ChemE-as-Code/core) | AGPL-3.0 | Validate and compare DEXPI P&IDs kept in git |
| [anuptiwari2001/Py_pid_lib](https://github.com/anuptiwari2001/Py_pid_lib) | MIT | ISA, PIP and ISO tag rules |
| [WeiKangda/PnIDAgent](https://github.com/WeiKangda/PnIDAgent) | None stated | Reading only: interactive correction screens |
| [equinor/NOAKADEXPI](https://github.com/equinor/NOAKADEXPI) | None stated | Reading only: symbol legend and DEXPI mapping from a real project |
| [jgaz/pid_reader](https://github.com/jgaz/pid_reader) | GPL-3.0 | Ideas for synthetic training drawings. Last commit 2020; no trained model or symbol images included |
| [shailavij/P_ID-Symbol-Objectdetection](https://github.com/shailavij/P_ID-Symbol-Objectdetection) | None stated | Reading only: one 2021-era TensorFlow notebook for pumps and valves; its data sits on a private drive |

Note on the Azure sample: symbol detection calls a hosted model that is not included, and text reading calls a paid Azure service.
Line detection and graph building are plain Python and could be reused without Azure.

DigitalSketch.ai is a commercial service, not a repo: https://www.digitalsketch.ai/

## Standards

DEXPI is the P&ID exchange format, built on ISO 15926. Version 2.0 came out in late 2025:
https://www.arcweb.com/industry-best-practices/dexpi-standard-engineering-data-interoperability-process-industry

## Patents

US 12638827 covers a visual method for specifying interlocks from an imported P&ID and producing a cause-and-effect matrix.
Have a patent professional check it before you sell similar functions: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12638827

## What this changed in the design

- Connections are the weak point of image-based AI, so pidkit traces vector geometry where it exists and claims no connections from scans.
- ABB shows that rules on topology work for interlocks. pidkit reads drawn trips today; suggesting missing ones is a next step.
- DEXPI is the export target, so results can go back into the main CAD tools.
