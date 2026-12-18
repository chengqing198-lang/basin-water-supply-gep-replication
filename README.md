# Finite-Set Delivery Identifiability and Synthetic Sensor Value in a Regulated Municipal Watershed

**Chenchen Wang · Preprint v3.3 · Software v1.4.0 · 2026-12-18**

[Preprint concept DOI 10.5281/zenodo.24811803](https://doi.org/10.5281/zenodo.24811803) · [Software concept DOI 10.5281/zenodo.24813924](https://doi.org/10.5281/zenodo.24813924)

## What can be checked

This archive supports summary-level verification of the Hangzhou ledger, donor holdouts, geographic allocations and utility benchmarks. It also reproduces the five synthetic monitoring and cost tables from modeled series and response coefficients. The 512-member grid retains 128 candidates. Exact monthly arrivals narrow the modern first-delivery range by 83.33% at ±2% acceptance and 33.33% at ±5%. At ±5% uniform noise and ±5% acceptance, 21.10% of trials are empty and 24.94% exclude the generating member.

![Delivery intervals and measurement designs](figures/Figure_3_Partial_Identification_and_VoI.png)

## Reproduce from the repository root

Use Python 3.11 in a clean environment. Keep assertions enabled. The analysis and verifier need NumPy and pandas. Figure generation additionally needs Matplotlib, PyMuPDF and a local installation of Times New Roman. Existing figure files are replaced on redraw.

~~~sh
python -m pip install -r requirements.txt
python -B scripts/run_line1_423_analysis.py
python -B scripts/run_benchmark_verification.py
python -B scripts/run_benchmark_verification.py --self-test-mutations
python -B scripts/build_figures.py
~~~

The analysis recomputes all five tables in memory and compares each with the distributed CSV. The verifier adds balance equations, constraint endpoints, sensor widths, coverage, donor thresholds, Gini, concentration ratios, utility and cost checks and data fingerprints. The self-test changes four values in memory and requires every altered benchmark to fail. No input table is edited.

### Unit tests

For 19 compiler-free tests use the standard library.

~~~sh
python -B -m unittest tests.test_graph_mass tests.test_joint_attribution tests.test_water_m0
~~~

To run all 37 tests use the command below. Native graph tests compile embedded C++ in a temporary directory. Use an x64 Visual C++ developer shell with cl.exe on Windows, or a C++ compiler named c++ on PATH on Unix.

~~~sh
python -B -m unittest discover -s tests
~~~

## Five additional tables

| Source identifier | Archived file | Rows |
| --- | --- | --- |
| Table_423_1 | [data/stress_sensor_grid_512.csv](data/stress_sensor_grid_512.csv) | 50 |
| Table_423_2 | [data/stress_missing_and_switching.csv](data/stress_missing_and_switching.csv) | 234 |
| Table_423_3 | [data/metering_five_field_template.csv](data/metering_five_field_template.csv) | 5 |
| Table_423_4 | [data/breakeven_cost_frontier.csv](data/breakeven_cost_frontier.csv) | 750 |
| Table_423_5 | [data/audit_20270131_priority.csv](data/audit_20270131_priority.csv) | 6 |

## Interpretation and scope

The two delivery windows overlap. M0_BASE is a diagnostic outside the screened interval. The 256 original solves include 128 base members. The 512 grid extends those base members. The synthetic readings test 2024 operations within each grid. Paired daily deviations preserve monthly net volume, so a net reading misses all 12–120 simulated breach days per year.

The 35% backup switch at unit treatment response has a signed cost range of −4.131 to +26.114 million CNY/yr. The midpoint-exposure breakeven price spread is −0.0571 CNY per switched m³. Formal statutory CC remains NOT_ESTIMABLE pending custodian evidence. The 2027-01-31 review date carries no guarantee of access.

The source-tracing prototype in scripts/water_m0.py and the accounting and graph modules in src/ are tested independently. The archive omits the original forcing pipeline, full daily ledger, raw satellite panel, donor model fitting and spatial score generation. See [data sources and limits](DATA_SOURCES.md) for the exact data inventory, external downloads and restricted records.

Please cite both version numbers with the concept identifiers above. [License](LICENSE) covers code and tests under MIT and author-produced data, figures and documentation under CC BY 4.0. Third-party inputs remain subject to their providers’ terms.
