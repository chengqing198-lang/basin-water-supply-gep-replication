"""Pair two source-availability cases on a shared drinking-water production boundary."""
from dataclasses import dataclass
import math

import numpy as np

from .graph_water import GraphTopology, GraphWaterRouter


@dataclass(frozen=True)
class TreatmentResponse:
    """Per-thousand-tonne operating data, aligned by primary-source share."""
    primary_shares: tuple[float, ...]
    electricity_kwh_per_kt: tuple[float, ...]
    coagulant_kg_per_kt: tuple[float, ...]

    def __post_init__(self):
        fields = (self.primary_shares, self.electricity_kwh_per_kt, self.coagulant_kg_per_kt)
        if len(self.primary_shares) < 2 or len({len(field) for field in fields}) != 1:
            raise ValueError("Treatment curves require aligned records at two or more shares.")
        if not all(math.isfinite(x) and x > 0 for field in fields for x in field):
            raise ValueError("Treatment operating records must be finite and positive.")
        if tuple(sorted(set(self.primary_shares))) != self.primary_shares or self.primary_shares[-1] > 1:
            raise ValueError("Supply shares must increase and lie within 0–1.")


@dataclass(frozen=True)
class ProductCosts:
    electricity_yuan_per_m3: float
    all_chemicals_yuan_per_m3: float
    electricity_exposure_share: float
    coagulant_share_of_chemical_cost: float
    tonnes_per_m3: float
    backup_premium_yuan_per_tonne: float = 0.0
    output_price_yuan_per_tonne: float | None = None
    other_intermediate_yuan_per_tonne: float | None = None
    observed_same_scope_va_yuan: float | None = None
    observed_va_precision_yuan: float = 1.0

    def __post_init__(self):
        levels = (self.electricity_yuan_per_m3, self.all_chemicals_yuan_per_m3, self.observed_va_precision_yuan)
        shares = (self.electricity_exposure_share, self.coagulant_share_of_chemical_cost)
        optional = (self.output_price_yuan_per_tonne, self.other_intermediate_yuan_per_tonne)
        if not all(math.isfinite(v) and v >= 0 for v in levels):
            raise ValueError("Use finite nonnegative costs and denominator precision.")
        if not all(0 <= v <= 1 for v in shares):
            raise ValueError("Cost exposure shares must lie within 0–1.")
        if not math.isfinite(self.tonnes_per_m3) or self.tonnes_per_m3 <= 0:
            raise ValueError("Water density must be finite and positive.")
        if not math.isfinite(self.backup_premium_yuan_per_tonne):
            raise ValueError("The backup water marginal cost differential must be finite.")
        if not all(v is None or (math.isfinite(v) and v >= 0) for v in optional):
            raise ValueError("Optional production valuation fields must be finite and nonnegative.")
        if self.observed_same_scope_va_yuan is not None and not math.isfinite(self.observed_same_scope_va_yuan):
            raise ValueError("Observed same-scope VA must be finite.")


def _nonnegative_series(values, dates):
    array = np.broadcast_to(np.asarray(values, dtype=float), (len(dates),))
    if not np.isfinite(array).all() or np.any(array < 0):
        raise ValueError("Supply and demand must be finite, nonnegative daily series.")
    return array


def paired_value_added(*, dates, output_demand_tonnes, common_treatment_cap_tonnes_per_day,
                       present_primary_available_tonnes, reference_primary_available_tonnes,
                       common_backup_available_tonnes, treatment, costs):
    """Hold daily demand, backup availability, rules and prices fixed while changing primary supply.

    Dispatch takes available primary water first and supplies eligible remaining demand
    from backup. A shared blend curve represents treatment requirements. The study
    runner provides common demand and availability assumptions for the two cases.
    """
    dates = tuple(dates)
    demand = _nonnegative_series(output_demand_tonnes, dates)
    backup = _nonnegative_series(common_backup_available_tonnes, dates)
    cap = float(common_treatment_cap_tonnes_per_day)
    if not math.isfinite(cap) or cap <= 0:
        raise ValueError("A positive, finite common treatment capacity is required.")

    density = costs.tonnes_per_m3
    topology = GraphTopology.from_arrays([1, 2, 3], [3, 3, -1], [False, False, True])
    solver = GraphWaterRouter(topology, ("primary", "backup"), return_fraction=0,
                             node_storage_capacity_m3=0, intake_capacity_m3_day=[0, 0, cap / density],
                             backend="python")
    demand_at_plant = np.zeros((len(dates), 3))
    demand_at_plant[:, 2] = demand / density

    def run(availability):
        target = np.minimum(demand, cap)
        primary_take = np.minimum(_nonnegative_series(availability, dates), target)
        backup_take = np.minimum(backup, target - primary_take)
        local = np.zeros((len(dates), 3, 2))
        local[:, 0, 0] = primary_take / density
        local[:, 1, 1] = backup_take / density
        water = solver.run(local, demand_at_plant, dates)
        delivered = water["daily_node_withdrawal"][:, 2]
        delivered_tonnes = delivered * density
        primary_tonnes = water["daily_source_first"][:, 0] * density
        backup_tonnes = water["daily_source_first"][:, 1] * density
        if not np.allclose(delivered_tonnes, primary_tonnes + backup_tonnes, atol=1e-5, rtol=1e-12):
            raise ArithmeticError("Source delivery does not close.")
        active = delivered_tonnes > 0
        share = np.divide(primary_tonnes, delivered_tonnes, out=np.zeros_like(primary_tonnes), where=active)
        lower, upper = treatment.primary_shares[0], treatment.primary_shares[-1]
        if np.any((share[active] < lower - 1e-9) | (share[active] > upper + 1e-9)):
            raise ValueError("Operating mix falls outside the supported treatment curve.")
        energy_rates = np.interp(share, treatment.primary_shares, treatment.electricity_kwh_per_kt)
        pac_rates = np.interp(share, treatment.primary_shares, treatment.coagulant_kg_per_kt)
        # Regional spending anchors describe the highest mixture class. Exposure fractions
        # specify how much of the reported regional cost follows the plant trial response.
        electricity_unit = costs.electricity_yuan_per_m3 * (1 + costs.electricity_exposure_share *
                           (energy_rates / treatment.electricity_kwh_per_kt[-1] - 1))
        chemical_unit = costs.all_chemicals_yuan_per_m3 * (1 + costs.coagulant_share_of_chemical_cost *
                        (pac_rates / treatment.coagulant_kg_per_kt[-1] - 1))
        energy_cost = float(delivered @ electricity_unit)
        chemical_cost = float(delivered @ chemical_unit)
        backup_cost_differential = float(backup_tonnes.sum()) * costs.backup_premium_yuan_per_tonne
        included_intermediate_cost = energy_cost + chemical_cost + backup_cost_differential
        output_tonnes = float(delivered_tonnes.sum())
        reported_output_value = None
        simulated_va = None
        if costs.output_price_yuan_per_tonne is not None:
            reported_output_value = costs.output_price_yuan_per_tonne * output_tonnes
            if costs.other_intermediate_yuan_per_tonne is not None:
                simulated_va = reported_output_value - costs.other_intermediate_yuan_per_tonne * output_tonnes - included_intermediate_cost
        return dict(
            days=len(dates), requested_tonnes=float(math.fsum(demand)), output_tonnes=output_tonnes,
            primary_tonnes=float(primary_tonnes.sum()), backup_tonnes=float(backup_tonnes.sum()),
            shortage_tonnes=water["summary"]["shortage_m3"] * density,
            analogue_electricity_kwh=float(delivered_tonnes @ energy_rates / 1000),
            analogue_coagulant_kg=float(delivered_tonnes @ pac_rates / 1000),
            electricity_cost_yuan=energy_cost, chemical_cost_yuan=chemical_cost,
            backup_price_differential_yuan=backup_cost_differential,
            included_intermediate_cost_yuan=included_intermediate_cost, simulated_output_value_yuan=reported_output_value,
            simulated_va_yuan=simulated_va, water_balance_abs_max_m3=water["summary"]["max_water_residual_m3"],
            first_crossing_balance_abs_max_m3=water["summary"]["max_first_residual_m3"])

    present = run(present_primary_available_tonnes)
    reference = run(reference_primary_available_tonnes)
    complete_va = all(s["simulated_va_yuan"] is not None for s in (present, reference))
    same_output = math.isclose(present["output_tonnes"], reference["output_tonnes"], rel_tol=0, abs_tol=1e-4)
    if complete_va:
        difference = present["simulated_va_yuan"] - reference["simulated_va_yuan"]
        method = "PAIRED_OUTPUT_MINUS_INTERMEDIATE_INPUT"
    elif same_output:
        difference = reference["included_intermediate_cost_yuan"] - present["included_intermediate_cost_yuan"]
        method = "CONDITIONAL_DIFFERENCE_AT_SAME_OUTPUT_AND_OTHER_INPUTS"
    else:
        difference = None
        method = "REQUIRES_MATCHED_OUTPUT_PRICE_AND_MISSING_INTERMEDIATE_COST"
    observed = costs.observed_same_scope_va_yuan
    denominator_ok = observed is not None and abs(observed) > costs.observed_va_precision_yuan
    return dict(present=present, reference=reference, same_output=same_output, difference_yuan=difference,
                numerator_method=method, observed_same_scope_va_yuan=observed,
                present_va_reconciliation_yuan=present["simulated_va_yuan"] - observed if complete_va and observed is not None else None,
                research_cc=difference / observed if difference is not None and denominator_ok else None)
