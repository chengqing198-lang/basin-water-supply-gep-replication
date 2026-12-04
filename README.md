# From First Water Delivery to Auditable Natural Capital: Physical-Engineering Bounds, Transboundary Dependency, and Grey-Green Inflation

[![Zenodo preprint DOI](https://img.shields.io/badge/Zenodo-10.5281%2Fzenodo.24811804-1682D4)](https://doi.org/10.5281/zenodo.24811804)
[![SSRN working paper](https://img.shields.io/badge/SSRN-7777958-214761)](https://ssrn.com/abstract=7777958)
[![License](https://img.shields.io/badge/license-MIT%20%7C%20CC%20BY%204.0-386951)](LICENSE)

**Chenchen Wang · Working paper v3.1 · Replication release v1.0.0 · 4 December 2026**  
[ORCID](https://orcid.org/0009-0005-4884-3861) · [Zenodo Preprint](https://doi.org/10.5281/zenodo.24811804) · [SSRN](https://ssrn.com/abstract=7777958) · [Data sources and access](DATA_SOURCES.md)

Where does upstream water first enter the engineered supply system, and how much of the resulting product value can be attributed to ecological inputs? The Hangzhou benchmark follows water across the intake, conveyance system and terminal use boundary. It couples signed engineering contrasts to equal-output treatment costs and attributes a single final-product proxy across upstream hydrological units.

## Quickstart

Use Python 3.10 or later. The regression suite compares the Python water engine with a compiled implementation of the same equations. Use an x64 Visual C++ developer shell on Windows, or install a C++ compiler accessible as `c++` on Linux or macOS. The numerical benchmark verifier itself uses only the Python standard library.

```sh
pip install -r requirements.txt && pytest && python scripts/run_benchmark_verification.py
```

Run the three commands on separate lines in Windows PowerShell 5.1. A successful benchmark reports 87,660 scenario-days, unit HHI 0.252829, 59.21% of dependency outside Zhejiang and a headline value-added to net ecological proxy ratio of 42.94–57.96. A failed comparison raises an error and exits with a nonzero status.

## Repository contents

| Directory | Contents |
|---|---|
| `src/` | Source-tagged water and mass routing, exact joint Shapley attribution, and paired value added. The public water engine is `src.graph_water.GraphWaterRouter`. |
| `tests/` | Mechanistic regressions for graph water, mass, joint attribution and the daily M0 prototype. The four synthetic reference intervals are frozen outputs of an independent fragment-routing implementation. |
| `scripts/` | Benchmark verification and the standalone M0 synthetic example. Run `python scripts/water_m0.py --output example_output` to save the example ledgers. |
| `data/` | UTF-8 CSV and JSON tables. Window totals retain the source precision. Table S2 contrasts retain the paper’s display precision. |
| `figures/` | Six author-supplied publication PNGs at their original resolution. |

## Paper-to-file crosswalk

Table paths below are relative to `data/`. Figure numbers match the `Figure_1_` through `Figure_6_` filenames in `figures/`. The functions listed belong to `scripts/run_benchmark_verification.py`.

| Paper result | Files | What can be reproduced |
|---|---|---|
| Table 1, Table S1, Text S1 | `accounts.csv`, `evidence.csv`, `study_support.json` | Four account definitions and selected public evidence classes. The gate is detailed in [DATA_SOURCES.md](DATA_SOURCES.md). |
| Figure 1a–b | `spatial_units.csv` and Figure 1 PNG | Unit membership, primary and six-domain scope, and disjoint area by owner label. The PNG supplies the cartography. |
| Figure 2a–b, Table S2 | `ledger_windows.csv`, `ledger_audit.json`, `counterfactuals.csv` | `water()` reconstructs physical and first-crossing window balances, reconciles the published daily maxima, and checks each paired contrast. |
| Table S3, Text S3 | `proxy_comparisons.csv` | Seven published monthly proxy comparisons, paired support, Pearson and rank correlations. |
| Figure 3a–b, Table S4 | `ensemble.csv`, `bounds.csv`, `voi.csv` | `bounds()` recovers C0–C2 delivery endpoints from baseline members and recalculates C3 mean width reductions for hypothetical observations. |
| Figure 4a–b, Table S5 | `donor_stations.csv`, `donor_holdouts.csv`, `transfer.json` | Mean blind scores for 24 temporal and 10 spatial holdout basins. Target comparisons give monthly correlations and inclusion in the inflow envelope. Frozen summaries support inspection without model retraining. |
| Text S6, bulletin audit | `bulletins.csv`, `study_support.json` | 66 year-by-family entries, public locators where available, and local qualification outcomes. |
| Table 3, Figure 5a–b, Text S6 | `spatial_units.csv`, `mechanism_weights.csv` | `spatial()` checks primary-scope concentration at four administrative levels and cross-border dependency. The second scope and mechanism weights support the figure’s sensitivity panels. |
| Table 2, Figure 6a, Text S7 | `utility_valuation.csv`, `financial_sources.csv`, `study_support.json` | `finance()` divides each endpoint of the issuer-matched VA interval by the W262 equal-output cost saving. |
| Figure 6b, Table S6, Text S7 | `stress_matrix.csv`, `study_support.json` | `finance()` recomputes each cost shock and cost per sold cubic metre. Table S6 displays six cases from the seven-row grid. |

The modern window (2021–2025) is a slice of the natural-window history (2015–2025). Scenario-day counts include both windows and multiple arms. In the allocation table, each scope contains the same 148 units. Select one scope before summing shares or areas. The primary result assigns 59.11% to Anhui and about 0.10% to Jiangxi. Source figures, proxy comparisons and publicly reported benchmark results are distributed at their published level of aggregation. Local gauge validation, branch-level metered delivery and a statutory contribution coefficient require additional evidence.

## Citation

> Wang, C. (2026). *From First Water Delivery to Auditable Natural Capital: Physical-Engineering Bounds, Transboundary Dependency, and Grey-Green Inflation*. Working paper v3.1. Zenodo. https://doi.org/10.5281/zenodo.24811804 (also archived at https://ssrn.com/abstract=7777958)

For the code and tables, cite Chenchen Wang (2026), *Basin water-supply GEP replication*, version 1.0.0, and add the archived release DOI when available. Machine-readable citation metadata are provided in [CITATION.cff](CITATION.cff). Code uses the MIT License. Author-created data, figures and documentation use CC BY 4.0. [License terms](LICENSE)
