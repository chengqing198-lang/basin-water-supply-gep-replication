# Finite-Set Delivery Identifiability and Synthetic Sensor Value in a Regulated Municipal Watershed

**Chenchen Wang · Preprint v3.3 · Software v1.4.0 · 2026-12-18**

[Preprint concept DOI 10.5281/zenodo.24811803](https://doi.org/10.5281/zenodo.24811803) · [Software concept DOI 10.5281/zenodo.24813924](https://doi.org/10.5281/zenodo.24813924)

## Data sources and access

The natural window spans 2015–2025. The modern window covers 2021–2025 within the same simulation. The following products and original documents require external access.

| Publisher and product | Product identifier or sampling support | Use and interpretation | Public access |
|---|---|---|---|
| ECMWF / Copernicus, ERA5-Land | `ECMWF/ERA5_LAND/DAILY_AGGR` and `MONTHLY_AGGR` | Precipitation and temperature forcing, monthly water balance and donor meteorology. Shared forcing conditions the interpretation of correlations. | [Daily catalogue](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR), [monthly catalogue](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_MONTHLY_AGGR) |
| University of Tokyo, MERIT Hydro | Native direction and accumulation grids | Drainage topology, delineation and terrain inputs to the hillslope index. | [MERIT Hydro](https://hydro.iis.u-tokyo.ac.jp/~yamadai/MERIT_Hydro/), [methods](https://doi.org/10.1029/2019WR024873) |
| Yang and Huang, China Land Cover Dataset (CLCD) | Annual 30 m land cover, with opening-year cover frozen in each sensitivity window | Hillslope cover and forest/wetland allocation proxies. Product coverage depends on annual release. | [Product and data access](https://doi.org/10.5194/essd-13-3907-2021) |
| NASA / JAXA, GPM IMERG | Subdaily satellite precipitation | Rainfall erosivity, including a precipitation-phase sensitivity. D30 is a hillslope process index. | [IMERG data collection](https://gpm.nasa.gov/data/imerg) |
| PML evapotranspiration | Earth Engine collection `projects/pml_evapotranspiration/PML/OUTPUT/PML_V22a` | Composite-day weighted terrestrial ET. P minus ET serves as a monthly comparison on available paired months. | [PML data portal](https://developers.google.com/earth-engine/datasets/catalog/projects_pml_evapotranspiration_PML_OUTPUT_PML_V22a) |
| NASA LP DAAC, MOD16 | `MODIS/061/MOD16A2GF`, gap-filled 8-day terrestrial ET | Monthly proxy with valid-composite support. | [MOD16A2GF.061](https://doi.org/10.5067/MODIS/MOD16A2GF.061) |
| ESA / Copernicus, Sentinel-2 | `COPERNICUS/S2_SR_HARMONIZED` | Monthly valid-area lake extent and optical turbidity (NDTI). Section load requires co-located concentration and discharge. | [Product catalogue](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED) |
| European Commission Joint Research Centre, Global Surface Water | `JRC/GSW1_4/MonthlyHistory` and `GlobalSurfaceWater` | Monthly water extent and persistent-water support where coverage exists. | [JRC Global Surface Water](https://global-surface-water.appspot.com/) |
| HydroSHEDS, HydroLAKES | v1.0 Qiandao Lake polygon | Optical search footprint and reference lake geometry. | [HydroLAKES](https://www.hydrosheds.org/products/hydrolakes) |
| NASA / CNES, SWOT RiverSP | Level-2 high-rate single-pass river products | Geometric screen near the buffered lake. Comparability requires compatible time, waterbody and vertical reference. | [NASA PO.DAAC SWOT](https://podaac.jpl.nasa.gov/SWOT) |
| Wang and Li, China Daily River Discharge Records (CDR²) | Satellite-width discharge reconstruction, paired by available dates | Reconstructed reference for runoff checks. Local blind gauge skill has a separate evidence gate. | [Dataset](https://doi.org/10.5281/zenodo.22231453), [methods](https://doi.org/10.5194/essd-18-6973-2026) |
| USGS National Water Information System | Daily observed streamflow at 34 admitted U.S. stations. See [station IDs and split dates](data/donor_stations.csv) | Observational target at donor gauges. The 24 temporal and 10 spatial holdouts support the donor benchmark. | [USGS Water Data](https://waterdata.usgs.gov/), [daily observations API](https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily) |
| CAMELS-US and Caravan | CAMELS-US catchments, Caravan v1.2 HydroATLAS attribute snapshot | Donor characteristics, basin screening and transfer graph. Target-domain runoff is a simulation. | [CAMELS-US attributes](https://doi.org/10.5065/D6G73C3Q), [Caravan v1.2](https://doi.org/10.5281/zenodo.7944025) |
| CTAmap, county boundaries | v2.0 administrative divisions, 2025 reference geography | Intersection with six catchments in EPSG:6933. The 148 polygons are research units. | [CTAmap v2.0](https://doi.org/10.5281/zenodo.22179207) |
| Hangzhou and Zhejiang water and environment authorities, Taihu Basin Authority | 66 year-by-family entries across 2015–2025, including annual bulletins, water-regime reports and monthly water-quality reports | Catalogue coverage and evidence classes. 19 entries have full original-file reviews, 29 partial or summary checks and 18 remain unverified. Continuous daily station discharge appeared in 0/19 full and 0/48 inspected records. Shanghai’s 2024–2025 environment bulletins served as an external comparison. One audit entry can cite multiple documents. | [Document-level locators](data/bulletins.csv), [Shanghai Municipal Bureau of Ecology and Environment](https://sthj.sh.gov.cn/) |
| Hangzhou Water Group, its parent issuer, comparable utilities and municipal/provincial regulators | 45 links index sources. The 27 qualification items span filings and domain checks. The public link index also includes contextual records, engineering disclosures, tariff notices and access portals. | 2024 main-city public tap-water perimeter, 550,096,700 m³ sold equivalent. The author’s proxy interval and stress cases retain the same product and year. | [Public document and portal index](data/financial_sources.csv), [Shanghai Stock Exchange](https://www.sse.com.cn/), [CNINFO](https://www.cninfo.com.cn/) |

## Derivation and reuse

The ledger extract contains one row per scenario and reporting window. The maximum daily residual columns summarize the underlying daily computations. The counterfactual table transcribes the signed, rounded values in Table S2. In that file, an empty reference denotes an annual bias already calculated within the named arm. The Python verifier recomputes window balances from flows and opening and closing stocks and compares scenario effects to the transcribed results.

The finite ensemble has 128 baseline members and 128 paired perturbations. Only baseline members determine the C0–C2 delivery endpoints. C3 readings are synthetic. Donor holdout metrics are means on the published basin and seed support. Table S3 reports paired-month denominators separately for each product. The optical, reconstruction and simulated series measure different quantities.

Spatial shares are fractions of one final-product proxy per scope. Each row records an area in km² and a unit, county, prefecture and province identifier where resolved. Two administrative slivers have unresolved codes. Unit-level calculations retain them. Administrative concentration uses resolved codes and normalizes their shares within level. Out-of-province exposure uses the full primary denominator. Mechanism-weight rows give scenario weights before allocation across units. Financial amounts are nominal CNY at the stated annual perimeter. The seven stress rows (including a repeated zero-premium comparator) vary the backup share, treatment response and incremental raw-water price. Gross ecosystem product (GEP) receives zero incremental posting.

## Custodian review on 31 January 2027

The proposed review date is **2027-01-31, Asia/Shanghai**. It is a decision point. Custodians control access and any subsequent public release. The repository includes aggregate results and synthetic inputs. Its license applies to the author’s contributions, and each external provider sets terms for its own inputs.

| Evidence sought | Acceptance and consequence |
|---|---|
| Independent local daily discharge (L2) | Zhejiang and Anhui hydrological authorities or yearbook custodians must establish instrument and section identity, native reporting day, drainage and regulation context, rating procedure, custody and QA. Freeze the observation mask, predictions, baseline and scoring protocol before inspecting holdout days. Record skill and conservation on the accepted support. |
| Monthly terminal branch meter (L4) | Require original totals, directed edge, instrument role, calibration, uncertainty and valid operating months. Reconcile the measured cross-section with storage, transfers and returns before admitting branch-scoped delivery. An empty compatible set is a reportable conflict. |
| Suspended sediment or nitrogen load (L3) | Require synchronized section concentration and discharge, sample timing, depth and QA. Public concentration summaries retain their native support until the load operator is admissible. |
| Matched utility finance and engineering | The F01–F12 de-identified schema requires a common output boundary, value-added denominator and attributable incremental costs. Utilities or regulators retain customer, contract and meter records. Statutory contribution remains `NOT_ESTIMABLE`, with 0 of 27 recognition items in Tier 1. |

The discharge and meter reviews may conclude independently. Document accepted intervals, provenance fingerprints, permission to disclose and any change in the estimand in a subsequent version. If evidence or permission is missing on the review date, retain the existing qualification.

## Files in data/

| Files | Contents |
| --- | --- |
| accounts.csv, evidence.csv, study_support.json | Account definitions, qualification and scope |
| ledger_windows.csv, ledger_audit.json, counterfactuals.csv | Thirty scenario-window rows, daily maxima and signed contrasts |
| ensemble.csv, bounds.csv, voi.csv | Membership and finite-set endpoints. Natural opening_unknown_share has zero width and NA relative reduction. Blank formal CC cells lack support. |
| donor_stations.csv, donor_holdouts.csv, transfer.json, proxy_comparisons.csv | Station split, pooled metrics, transfer and monthly correlations. Seed SDs in Figure 4 are rounded plotting summaries. |
| bulletins.csv, financial_sources.csv | Year-category reviews and public source links. NO on an unverified entry means no direct evidence established. |
| spatial_units.csv, mechanism_weights.csv, map_plot.geojson | Two modern allocation scopes, weight settings and research plotting polygons derived from the catchment overlay with CTAmap v2.0. Boundaries are unsuitable for legal delineation. |
| utility_valuation.csv, stress_matrix.csv | Matched main-city accounts, signed differences and drought costs. The legacy conditional_delta_VA field equals ΔIC at equal output under the stated case ordering. |
| grid_512.csv, synthetic_2024.npz | Modeled grid, flags, residuals and synthetic inputs described below |

| Source identifier | Archived file | Rows |
| --- | --- | --- |
| Table_423_1 | [data/stress_sensor_grid_512.csv](data/stress_sensor_grid_512.csv) | 50 |
| Table_423_2 | [data/stress_missing_and_switching.csv](data/stress_missing_and_switching.csv) | 234 |
| Table_423_3 | [data/metering_five_field_template.csv](data/metering_five_field_template.csv) | 5 |
| Table_423_4 | [data/breakeven_cost_frontier.csv](data/breakeven_cost_frontier.csv) | 750 |
| Table_423_5 | [data/audit_20270131_priority.csv](data/audit_20270131_priority.csv) | 6 |

The five CSVs preserve the source tables, including bilingual metering fields and Chinese voucher descriptions. The modeled 2024 arrays use one row per extended C2 member, indexed by zero-based grid row. The first 32 are baseline survivors. Columns of arrivals (m³/day) and flow (m³/s) follow the 366 calendar days in UTC. Opening and unknown are modeled modern opening and natural intake shares in percent. The grid stores both cumulative first-delivery targets in m³. The experiment uses 100 draws per truth, seed 20261217 and a 100,000 m³ monthly floor. Width means omit empty sets. Risk rates include all trials.

The analogue maps 95%, 60% and 25% primary blends to electricity intensities of 128.51, 146.24 and 158.58 kWh/kt and polyaluminum chloride (PAC) coagulant intensities of 8.86, 14.55 and 16.75 kg/kt. Contract spreads are per switched m³. The response coefficients are embedded in the replay script. Procurement, metering and billing originals remain with custodians.

The archive has no original station-day time series, basin–seed training output, cloud quality masks or private cost ledgers. All synthetic series are model outputs. A successful replay tests the published arithmetic and measurement designs conditional on those inputs.
