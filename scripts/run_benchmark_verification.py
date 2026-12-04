"""Recompute published quantities from annual/window summaries and unit allocations."""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def rows(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(value, target, tolerance, label):
    check(math.isclose(value, target, rel_tol=0, abs_tol=tolerance),
          f"{label}: computed {value}, expected {target} (tolerance {tolerance})")


def water():
    cases = rows("ledger_windows")
    audit = json.loads((DATA / "ledger_audit.json").read_text(encoding="utf-8"))
    days = sum(int(row["days"]) for row in cases)
    check(len(cases) == 30 and days == 87660, "scenario-window coverage")
    for row in cases:
        def total(*fields):
            return math.fsum(float(row[field]) for field in fields)

        close(total("start_stock_m3", "input_m3"),
              total("end_stock_m3", "loss_consumption_m3", "export_m3"), 0.001, "physical balance")
        close(total("start_virgin_stock_m3", "input_m3"),
              total("end_virgin_stock_m3", "first_intake_m3", "pre_delivery_loss_m3",
                    "not_crossed_export_m3"), 0.001, "first-crossing balance")
        close(total("all_intake_m3"), total("first_intake_m3", "repeat_intake_m3",
              "unknown_history_intake_m3"), 0.001, "intake history")
        close(total("user_use_m3", "shortage_m3"), total("demand_m3"), 0.001, "terminal demand")
    for level, column in [("global", "global"), ("first_crossing", "first"), ("node", "node")]:
        reported = audit["daily_maxima"][level]
        worst = max(float(r[f"max_{column}_absolute_daily_residual_m3"]) for r in cases)
        close(worst, reported["max_absolute_residual_m3"], 1e-12, level)
        check(0 <= reported["max_tolerance_utilization"] <= 1, level)
    index = {(r["window"], r["scenario"]): r for r in cases}
    contrasts = rows("counterfactuals")
    check(len(index) == 30 and len(contrasts) == 20, "contrast coverage")
    for row in contrasts:
        metric = row["metric"]
        value = float(index[row["window"], row["arm"]][metric])
        if row["reference"]:
            value -= float(index[row["window"], row["reference"]][metric])
        tolerance = 0 if row["unit"] == "days" else 0.005
        close(value, float(row["reported_value"]), tolerance, row["contrast"])
    return days


def bounds():
    members = rows("ensemble")
    check(len({(r["candidate_id"], r["branch"]) for r in members}) == 256, "ensemble size")
    intervals = [r for r in rows("bounds") if r["metric"] == "first_delivery"]
    check(len(intervals) == 6, "first-delivery intervals")
    widths = {}
    for r in intervals:
        valid = [float(m[r["window"] + "_first_delivery"]) for m in members
                 if m["branch"] == "base" and m[r["level"]] == "True"]
        check(len(valid) == int(r["n_support"]), "admitted members")
        close(min(valid), float(r["lb"]), 0.001, "lower bound")
        close(max(valid), float(r["ub"]), 0.001, "upper bound")
        widths[r["window"], r["level"]] = max(valid) - min(valid)
    for window, expected in [("2015–2025", 84.39), ("2021–2025", 86.21)]:
        reduction = 100 * (1 - widths[window, "C2"] / widths[window, "C0"])
        close(reduction, expected, 0.005, "C2 reduction")
    for r in rows("voi"):
        if r["metric"] == "first_delivery":
            prior = widths[r["window"], "C2"]
            close(prior, float(r["prior_width"]), 0.001, "C3 prior width")
            close(100 * (1 - float(r["mean_posterior_width"]) / prior),
                  float(r["avg_reduction_pct"]), 0.00001, "synthetic information gain")


def spatial():
    units = [r for r in rows("spatial_units") if r["scope"] == "S01_PRIMARY"]
    check(len({r["unit_id"] for r in units}) == len(units) == 148, "spatial coverage")
    shares = [float(r["base_total_share"]) for r in units]
    check(all(s >= 0 for s in shares) and sum(s > 0 for s in shares) == 28, "active units")
    close(sum(shares), 1, 1e-9, "unit-share closure")
    hhi = sum(s * s for s in shares)
    close(hhi, 0.252829, 0.0000005, "unit HHI")
    close(sum(sorted(shares, reverse=True)[:3]) * 100, 81.03, 0.005, "top three units")
    for field, active, count, target in [
        ("county_code", 18, 49, 0.253063),
        ("prefecture_code", 6, 11, 0.445799),
        ("province_code", 3, 4, 0.515825),
    ]:
        grouped = defaultdict(float)
        for r, share in zip(units, shares):
            if r[field] not in ("", "UNRESOLVED"):
                grouped[r[field]] += share
        check(len(grouped) == count and sum(s > 0 for s in grouped.values()) == active, field)
        resolved = sum(grouped.values())
        close(sum((s / resolved) ** 2 for s in grouped.values()), target, 0.0000005, field)
    by_province = defaultdict(float)
    for r, share in zip(units, shares):
        by_province[r["province_code"]] += share
    external = 100 * sum(v for k, v in by_province.items() if k and k != "330000")
    close(external, 59.21, 0.005, "outside Zhejiang")
    close(by_province["340000"] * 100, 59.11, 0.005, "Anhui")
    return round(hhi, 6), round(external, 2)


def finance():
    values = {r["metric"]: r for r in rows("utility_valuation")}
    base = float(values["w262_base_net"]["low"])
    ratios = [float(values["headline_va"][side]) / base for side in ("low", "high")]
    for value, target in zip(ratios, (42.94, 57.96)):
        close(value, target, 0.005, "headline value added / equal-output benefit")
    support = json.loads((DATA / "study_support.json").read_text(encoding="utf-8"))
    output = support["main_city_saleable_output_m3"]
    stress = rows("stress_matrix")
    check(len(stress) == 7, "stress grid")
    for r in stress:
        cost = sum(float(r[k]) for k in ("electricity_increment_yuan", "pac_increment_yuan",
                                         "raw_water_premium_yuan"))
        close(cost, float(r["incremental_opex_and_raw_yuan_year"]), 0.01, "annual cost shock")
        close(cost / output, float(r["delta_unit_cost_cny_per_sold_m3"]), 1e-9, "unit cost shock")
    return [round(v, 2) for v in ratios]


def main():
    days = water()
    bounds()
    hhi, outside = spatial()
    ratios = finance()
    donor = rows("donor_holdouts")
    counts = {r["split"]: int(r["basin_count"]) for r in donor if r["model"] == "M2"}
    stations = rows("donor_stations")
    check(len(stations) == len({r["usgs_site_no"] for r in stations}) == 34, "station roster")
    check(sum(r["split"] == "development" for r in stations) == 24, "development roster")
    check(sorted(counts.values()) == [10, 24] and len(donor) == 10, "donor benchmark")
    check(all(r["passes_screen"] == "False" for r in donor), "holdout qualification")
    bulletins = rows("bulletins")
    check(len({(r["year"], r["category_id"]) for r in bulletins}) == len(bulletins) == 66,
          "public bulletin coverage")
    check(all(r[k] == "NO" for r in bulletins for k in ("L2_direct", "L3_direct", "L4_direct")),
          "local evidence qualification")
    print(json.dumps(dict(result="PASS", scenario_days=days, ensemble_runs=256,
                          donor_stations=sum(counts.values()), bulletin_entries=len(bulletins),
                          primary_units=148, unit_hhi=hhi, outside_zhejiang_pct=outside,
                          headline_va_to_net_proxy=ratios), indent=2))


if __name__ == "__main__":
    main()
