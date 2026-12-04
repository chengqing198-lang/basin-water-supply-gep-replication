"""Daily conservative research prototype; not a calibrated Hangzhou model.

Water is tagged by (source, first-crossing state) in every compartment. The
economic entry is the hypothetical raw-water intake, before transit losses.
Unknown crossing history stays unknown. Returns never acquire virgin status.
All parameters are explicit scenarios until measured/calibrated externally.
No TN/sediment or monetary module is enabled by this water-only prototype.
"""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

VIRGIN = "NOT_YET_CROSSED"
CROSSED = "ALREADY_CROSSED"
UNKNOWN = "UNKNOWN"


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    if not fields:
        raise ValueError("Empty tables require a declared schema")
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


@dataclass(frozen=True)
class Parameters:
    soil_capacity_mm: float = 150.0
    quick_fraction: float = 0.15
    percolation_fraction_day: float = 0.03
    baseflow_fraction_day: float = 0.02
    reservoir_capacity_m3: float = 10_000_000.0
    intake_capacity_m3_day: float = 1_500_000.0
    transit_days: int = 1
    pipe_loss_fraction: float = 0.03
    return_fraction: float = 0.20
    reservoir_evap_m3_day: float = 0.0
    water_atol_m3: float = 0.001
    water_rtol: float = 1e-8

    def __post_init__(self):
        for name, value in asdict(self).items():
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid {name}: {value}")
        for name in ("quick_fraction", "percolation_fraction_day", "baseflow_fraction_day",
                     "pipe_loss_fraction", "return_fraction"):
            if getattr(self, name) > 1:
                raise ValueError(f"{name} must be <= 1")
        if not isinstance(self.transit_days, int):
            raise ValueError("transit_days must be an integer")


class WaterModel:
    def __init__(self, parameters: Parameters, areas_m2: dict[str, float] | None = None,
                 initial_stocks: list[dict] | None = None):
        self.p = parameters
        self.areas = areas_m2 or {}
        if any(not math.isfinite(a) or a <= 0 for a in self.areas.values()):
            raise ValueError("Areas must be finite and positive")
        self.stores = defaultdict(lambda: defaultdict(float))
        for name in ["river", "reservoir", "user", "return"]:
            self.stores[name]
        for source in self.areas:
            self.stores[f"soil:{source}"]
            self.stores[f"gw:{source}"]
        for row in initial_stocks or []:
            self._put(row["node"], {(row["source"], row["lineage"]): row["quantity_m3"]})
        if self.total("reservoir") > self.p.reservoir_capacity_m3:
            raise ValueError("Initial reservoir exceeds capacity")
        for source, area in self.areas.items():
            if self.total(f"soil:{source}") > area * self.p.soil_capacity_mm / 1000:
                raise ValueError("Initial soil stock exceeds capacity")
        self.process, self.first, self.full, self.stocks, self.trace = [], [], [], [], []
        self.last_date = None

    def total(self, node=None, lineage=None):
        pools = [self.stores[node]] if node is not None else self.stores.values()
        return math.fsum(v for pool in pools for (_, state), v in pool.items()
                         if lineage is None or state == lineage)

    def _put(self, node, water):
        for (source, state), value in water.items():
            if state not in (VIRGIN, CROSSED, UNKNOWN):
                raise ValueError("Unrecognised first-crossing state")
            if not source or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid tagged volume")
            self.stores[node][source, state] += value

    def _take(self, node, amount):
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("Invalid withdrawal")
        pool = self.stores[node]
        volume = self.total(node)
        amount = min(amount, volume)
        if volume == 0:
            return {}
        fraction = amount / volume
        water = {tag: value * fraction for tag, value in pool.items()}
        for tag, value in water.items():
            pool[tag] -= value
        return water

    def step(self, day: str, precip_mm: dict[str, float] | None = None,
             pet_mm: dict[str, float] | None = None, boundary_m3: dict[str, float] | None = None,
             demand_m3: float = 0):
        dt = date.fromisoformat(day)
        if self.last_date is not None and dt != self.last_date + timedelta(days=1):
            raise ValueError("Daily dates must be consecutive; no implicit interpolation")
        precip_mm, pet_mm, boundary_m3 = precip_mm or {}, pet_mm or {}, boundary_m3 or {}
        for values in (precip_mm, pet_mm, boundary_m3):
            if any(not math.isfinite(v) or v < 0 for v in values.values()):
                raise ValueError("Missing/nonfinite/negative drivers are forbidden")
        if set(precip_mm) != set(self.areas) or set(pet_mm) != set(self.areas):
            raise ValueError("Every HRU needs precipitation and PET for each day")
        if not math.isfinite(demand_m3) or demand_m3 < 0:
            raise ValueError("Demand must be finite and nonnegative")
        self.last_date = dt
        start = {n: self.total(n) for n in self.stores}
        virgin_start, all_start = self.total(lineage=VIRGIN), self.total()
        inflow, outflow, losses, exports = (defaultdict(float) for _ in range(4))
        virgin_in, virgin_loss, virgin_export = 0.0, 0.0, 0.0
        total_input = 0.0

        def add_external(node, source, volume):
            nonlocal total_input, virgin_in
            self._put(node, {(source, VIRGIN): volume})
            inflow[node] += volume
            total_input += volume
            virgin_in += volume

        def transfer(a, b, amount):
            water = self._take(a, amount)
            volume = math.fsum(water.values())
            outflow[a] += volume
            inflow[b] += volume
            self._put(b, water)
            return water

        def leave(a, amount, is_export=False):
            nonlocal virgin_loss, virgin_export
            water = self._take(a, amount)
            volume = math.fsum(water.values())
            target = exports if is_export else losses
            target[a] += volume
            virgin = math.fsum(v for (_, s), v in water.items() if s == VIRGIN)
            if is_export:
                virgin_export += virgin
            else:
                virgin_loss += virgin
            return water

        # Yesterday's return retains lineage, including at calendar-year boundaries.
        returned = self.total("return")
        transfer("return", "reservoir", returned)
        for node in list(self.stores):
            if node.startswith("transit:") and int(node.split(":")[1]) <= dt.toordinal():
                transfer(node, "user", self.total(node))
        for source, area in self.areas.items():
            soil, gw = f"soil:{source}", f"gw:{source}"
            rain = precip_mm[source] * area / 1000
            add_external(soil, source, rain)
            transfer(soil, "river", rain * self.p.quick_fraction)
            leave(soil, pet_mm[source] * area / 1000)
            transfer(soil, "river", max(0, self.total(soil) - area * self.p.soil_capacity_mm / 1000))
            transfer(soil, gw, self.total(soil) * self.p.percolation_fraction_day)
            transfer(gw, "river", self.total(gw) * self.p.baseflow_fraction_day)
        source_reach_arrival = self.total("river")
        transfer("river", "reservoir", source_reach_arrival)
        for source, volume in boundary_m3.items():
            add_external("reservoir", source, volume)
        leave("reservoir", self.p.reservoir_evap_m3_day)
        # Within-day inflow is available for direct diversion. Storage capacity
        # bounds the end-of-day carryover, so zero storage still permits flow-through.
        planned = min(demand_m3, self.p.intake_capacity_m3_day)
        batch = self._take("reservoir", planned)
        intake = math.fsum(batch.values())
        outflow["reservoir"] += intake
        first, repeated, uncertain = 0.0, 0.0, 0.0
        crossed_batch = defaultdict(float)
        for (source, state), volume in batch.items():
            if state == VIRGIN:
                first += volume
                self.trace.append(dict(date=day, source=source, terminal_id="SCENARIO_RAW_INTAKE",
                                       quantity_m3=volume, evidence_level="SYNTHETIC",
                                       lineage_at_entry=state))
            elif state == CROSSED:
                repeated += volume
            else:
                uncertain += volume
            crossed_batch[source, CROSSED if state == VIRGIN else state] += volume
        transit = f"transit:{dt.toordinal() + self.p.transit_days}"
        self._put(transit, crossed_batch)
        inflow[transit] += intake
        leave(transit, intake * self.p.pipe_loss_fraction)
        leave("reservoir", max(0, self.total("reservoir") - self.p.reservoir_capacity_m3), True)
        if self.p.transit_days == 0:
            transfer(transit, "user", self.total(transit))
        # End use may be repeated. This turnover is never added to first delivery.
        used = min(demand_m3, self.total("user"))
        transfer("user", "return", used * self.p.return_fraction)
        leave("user", used * (1 - self.p.return_fraction))
        shortage = max(0, demand_m3 - used)
        virgin_end = self.total(lineage=VIRGIN)
        all_end = self.total()
        global_residual = all_start + total_input - all_end - sum(losses.values()) - sum(exports.values())
        first_residual = virgin_start + virgin_in - first - virgin_loss - virgin_export - virgin_end
        scale = max(1.0, all_start + total_input)
        tolerance = self.p.water_atol_m3 + self.p.water_rtol * scale
        for node in self.stores:
            residual = start.get(node, 0.0) + inflow[node] - self.total(node) - outflow[node] - losses[node] - exports[node]
            self.process.append(dict(date=day, node_id=node, substance="water", unit="m3",
                                     start=start.get(node, 0.0), input=inflow[node], end=self.total(node),
                                     output=outflow[node], loss=losses[node], export=exports[node],
                                     residual=residual, evidence_level="SYNTHETIC"))
            node_tol = self.p.water_atol_m3 + self.p.water_rtol * max(1, start.get(node, 0) + inflow[node])
            if abs(residual) > node_tol:
                raise AssertionError(f"Node water balance failed: {node}, {residual}")
            for (source, state), quantity in self.stores[node].items():
                if quantity < -self.p.water_atol_m3:
                    raise AssertionError("Negative stock")
                self.stocks.append(dict(date=day, node_id=node, source=source, lineage=state,
                                        quantity_m3=quantity, evidence_level="SYNTHETIC"))
        if abs(global_residual) > tolerance or abs(first_residual) > tolerance:
            raise AssertionError("Global/first-crossing balance failed")
        self.first.append(dict(date=day, start_not_crossed_m3=virgin_start, new_not_crossed_m3=virgin_in,
                               first_delivery_m3=first, pre_delivery_loss_m3=virgin_loss,
                               not_crossed_export_m3=virgin_export, end_not_crossed_m3=virgin_end,
                               residual_m3=first_residual, unknown_history_intake_m3=uncertain,
                               evidence_level="SYNTHETIC"))
        self.full.append(dict(date=day, input_m3=total_input, start_stock_m3=all_start,
                              end_stock_m3=all_end, river_arrival_m3=source_reach_arrival,
                              all_intake_m3=intake, first_intake_m3=first, repeat_intake_m3=repeated,
                              unknown_history_intake_m3=uncertain, user_use_m3=used, return_m3=used*self.p.return_fraction,
                              demand_m3=demand_m3, shortage_m3=shortage, loss_consumption_m3=sum(losses.values()),
                              export_m3=sum(exports.values()), residual_m3=global_residual,
                              reservoir_stock_m3=self.total("reservoir"), evidence_level="SYNTHETIC"))
        # Empty transit cohorts have completed their lifetime; retain their audit
        # rows but do not carry empty pools through every future daily snapshot.
        for node in list(self.stores):
            if node.startswith("transit:") and self.total(node) == 0:
                del self.stores[node]

    def summary(self):
        rows = self.full
        return dict(days=len(rows), input_m3=sum(r["input_m3"] for r in rows),
                    intake_m3=sum(r["all_intake_m3"] for r in rows),
                    first_delivery_m3=sum(r["first_intake_m3"] for r in rows),
                    repeat_intake_m3=sum(r["repeat_intake_m3"] for r in rows),
                    unknown_history_intake_m3=sum(r["unknown_history_intake_m3"] for r in rows),
                    use_m3=sum(r["user_use_m3"] for r in rows),
                    demand_m3=sum(r["demand_m3"] for r in rows),
                    shortage_m3=sum(r["shortage_m3"] for r in rows),
                    shortage_days=sum(r["shortage_m3"] > self.p.water_atol_m3 for r in rows),
                    end_stock_m3=self.total(),
                    max_global_residual_m3=max((abs(r["residual_m3"]) for r in rows), default=0),
                    max_first_residual_m3=max((abs(r["residual_m3"]) for r in self.first), default=0),
                    max_node_residual_m3=max((abs(r["residual"]) for r in self.process), default=0))

    def save(self, directory: Path, evidence_level="SYNTHETIC"):
        for name, rows, fields in [
            ("DAILY_PROCESS_RAW.csv", self.process, None),
            ("FIRST_DELIVERY_LEDGER.csv", self.first, None),
            ("FULL_PROCESS_LEDGER.csv", self.full, None),
            ("STOCKS_LEDGER.csv", self.stocks, None),
            ("SOURCE_TRACE.csv", self.trace, ["date","source","terminal_id","quantity_m3","evidence_level","lineage_at_entry"]),
        ]:
            copied = [dict(r, evidence_level=evidence_level) for r in rows]
            write_csv(directory / name, copied, fields)
        write_json(directory / "SUMMARY.json", dict(self.summary(), evidence_level=evidence_level))


def synthetic_probe():
    model = WaterModel(Parameters(reservoir_capacity_m3=200_000, intake_capacity_m3_day=8_000,
                                  return_fraction=0.6), {"SYN_A": 1e6, "SYN_B": 0.7e6},
                       [dict(node="reservoir", source="UNKNOWN_SOURCE", lineage=UNKNOWN, quantity_m3=10_000)])
    for i in range(30):
        day = (date(2024, 12, 20) + timedelta(days=i)).isoformat()
        model.step(day, {"SYN_A": 10 if i % 5 == 0 else 1, "SYN_B": 6 if i % 4 == 0 else 0},
                   {"SYN_A": 1, "SYN_B": 1}, demand_m3=6_000)
    return model


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    model = synthetic_probe()
    model.save(args.output)
    print(json.dumps(model.summary(), indent=2))
