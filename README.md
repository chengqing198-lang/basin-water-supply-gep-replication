# Hydraulic Control Sections Govern Delivery Identifiability and Sensor Value in Regulated Watersheds

[![Zenodo preprint DOI](https://img.shields.io/badge/Zenodo%20Preprint-10.5281%2Fzenodo.24811803-1682D4)](https://doi.org/10.5281/zenodo.24811803)
[![Zenodo software DOI](https://img.shields.io/badge/Zenodo%20Software-10.5281%2Fzenodo.24813924-194C48)](https://doi.org/10.5281/zenodo.24813924)
[![SSRN working paper](https://img.shields.io/badge/SSRN-7777958-214761)](https://ssrn.com/abstract=7777958)
[![License](https://img.shields.io/badge/license-MIT%20%7C%20CC%20BY%204.0-386951)](LICENSE)

**Chenchen Wang · Preprint v3.2 · Replication release v1.3.0 · 7 December 2026**  
[ORCID](https://orcid.org/0009-0005-4884-3861) · [Zenodo Preprint (Concept DOI)](https://doi.org/10.5281/zenodo.24811803) · [Zenodo Software (Concept DOI)](https://doi.org/10.5281/zenodo.24813924) · [SSRN](https://ssrn.com/abstract=7777958) · [Data sources and access](DATA_SOURCES.md)

In a buffered reservoir-and-tunnel supply network, which hydraulic control section actually identifies reliable water delivery, and where does adding a new gauge yield the largest reduction in accounting uncertainty? This Hangzhou Qiandao Lake benchmark enforces exact daily mass and first-crossing lineage conservation across 87,660 scenario-days, pairs 256-run finite-set partial identification with synthetic Value-of-Information sensor trials, benchmarks 34 U.S. donor gauges, maps transboundary dependency across 148 disjoint hydro-administrative units, and compares municipal utility value added against equal-output treatment savings.

## Quickstart

Use Python 3.10 or later. The regression suite compares the Python water engine with a compiled implementation of the same equations when a C++ compiler is available, while the numerical benchmark verifier uses only the Python standard library.

```sh
pip install -r requirements.txt && pytest && python scripts/run_benchmark_verification.py
```

Run the three commands on separate lines in Windows PowerShell 5.1. A successful benchmark reports 87,660 scenario-days, unit HHI 0.252829, 59.21% of dependency outside Zhejiang, and a headline value-added to net ecological proxy ratio of 42.94–57.96. A failed comparison raises an error and exits with a nonzero status.

## Repository contents

| Directory | Contents |
|---|---|
| `src/` | Source-tagged water and mass routing, exact joint Shapley attribution, and paired value added. The public water engine is `src.graph_water.GraphWaterRouter`. |
| `tests/` | Mechanistic regressions for graph water, mass, joint attribution, and the daily M0 prototype. The four synthetic reference intervals are frozen outputs of an independent fragment-routing implementation. |
| `scripts/` | Benchmark verification and the standalone M0 synthetic example. Run `python scripts/water_m0.py --output example_output` to save the example ledgers. |
| `data/` | UTF-8 CSV and JSON tables. Window totals retain source precision; Table S2 contrasts retain display precision. |
| `figures/` | Six publication-grade Figures (`Figure_1_` through `Figure_6_`) supplied as both pure-vector TrueType Times New Roman PDFs (`159.20 mm` ISO A4 width) and 600 DPI PNGs. |

## Paper-to-file crosswalk

Table paths below are relative to `data/`. Figure numbers match the `Figure_1_` through `Figure_6_` filenames in `figures/`. The functions listed belong to `scripts/run_benchmark_verification.py`.

| Paper result | Files | What can be reproduced |
|---|---|---|
| Table 1, Table S1, Text S1 | `accounts.csv`, `evidence.csv`, `study_support.json` | Four account definitions and selected public evidence classes. The qualification gate is detailed in [DATA_SOURCES.md](DATA_SOURCES.md). |
| Figure 1a–b | `spatial_units.csv` and Figure 1 PDF/PNG | Unit membership, primary and six-domain scope, and disjoint area by owner label. |
| Figure 2a–b, Table S2 | `ledger_windows.csv`, `ledger_audit.json`, `counterfactuals.csv` | `water()` reconstructs physical and first-crossing window balances, reconciles published daily maxima, and checks each paired contrast. |
| Table S3, Text S3 | `proxy_comparisons.csv` | Seven published monthly proxy comparisons, paired support, Pearson and rank correlations. |
| Figure 3a–b, Table S4 | `ensemble.csv`, `bounds.csv`, `voi.csv` | `bounds()` recovers C0–C2 delivery endpoints from baseline members and recalculates C3 mean width reductions for prospective terminal branch meters and upstream daily gauges. |
| Figure 4a–b, Table S5 | `donor_stations.csv`, `donor_holdouts.csv`, `transfer.json` | Mean blind scores for 24 temporal and 10 spatial holdout basins. Target comparisons report monthly correlations and inflow envelope inclusion without model retraining. |
| Text S6, bulletin audit | `bulletins.csv`, `study_support.json` | 66 year-by-family entries, public locators where available, and local qualification outcomes. |
| Table 3, Figure 5a–b, Text S6 | `spatial_units.csv`, `mechanism_weights.csv` | `spatial()` checks primary-scope concentration across four administrative levels and cross-border dependency. |
| Table 2, Figure 6a, Text S7 | `utility_valuation.csv`, `financial_sources.csv`, `study_support.json` | `finance()` divides each endpoint of the issuer-matched VA interval by the W262 equal-output cost saving. |
| Figure 6b, Table S6, Text S7 | `stress_matrix.csv`, `study_support.json` | `finance()` recomputes each drought cost shock and cost per sold cubic metre across the stress grid. |

The modern window (2021–2025) is a slice of the natural-window history (2015–2025). Scenario-day counts span both windows and multiple arms. In `spatial_units.csv`, each scope contains the same 148 disjoint units; select one scope before summing shares or areas. The primary result places 59.21% of dependency outside Zhejiang (59.11% in Anhui and 0.10% in Jiangxi). Local gauge validation, branch-level metered delivery, and formal statutory contribution coefficients remain subject to the preregistered 31 January 2027 review gate.

## Citation

> Wang, C. (2026). *Hydraulic Control Sections Govern Delivery Identifiability and Sensor Value in Regulated Watersheds* (Version 3.2). Zenodo Preprint. https://doi.org/10.5281/zenodo.24811803 (also archived at https://ssrn.com/abstract=7777958)

For the replication code, figures, and benchmark tables, cite Chenchen Wang (2026), *Basin water-supply GEP replication*, version 1.3.0 (https://doi.org/10.5281/zenodo.24813924). Machine-readable citation metadata are provided in [CITATION.cff](CITATION.cff). Code uses the MIT License; author-created data, figures, and documentation use CC BY 4.0 ([License terms](LICENSE)).
