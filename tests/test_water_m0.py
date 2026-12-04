"""Mechanistic tests for repeated delivery, unknown history and conservation."""
import math
import unittest
from datetime import date, timedelta
from pathlib import Path

from scripts.water_m0 import WaterModel, Parameters, VIRGIN, UNKNOWN, synthetic_probe


class WaterAccountingTest(unittest.TestCase):
    def test_recycling_does_not_create_first_water_across_year(self):
        p = Parameters(reservoir_capacity_m3=1_000, intake_capacity_m3_day=100,
                       transit_days=0, pipe_loss_fraction=0, return_fraction=1)
        m = WaterModel(p)
        for i in range(5):
            m.step((date(2024,12,30)+timedelta(days=i)).isoformat(),
                   boundary_m3={"KNOWN": 100 if i == 0 else 0}, demand_m3=100)
        self.assertAlmostEqual(m.summary()["first_delivery_m3"], 100)
        self.assertAlmostEqual(m.summary()["intake_m3"], 500)
        self.assertAlmostEqual(m.summary()["repeat_intake_m3"], 400)
        self.assertAlmostEqual(m.summary()["end_stock_m3"], 100)

    def test_unknown_history_stays_unknown(self):
        p = Parameters(reservoir_capacity_m3=1_000, intake_capacity_m3_day=100,
                       transit_days=0, pipe_loss_fraction=0, return_fraction=1)
        m = WaterModel(p, initial_stocks=[dict(node="reservoir", source="U", lineage=UNKNOWN, quantity_m3=100)])
        m.step("2025-01-01", demand_m3=100)
        m.step("2025-01-02", demand_m3=100)
        self.assertEqual(m.summary()["first_delivery_m3"], 0)
        self.assertAlmostEqual(m.summary()["unknown_history_intake_m3"], 200)
        self.assertAlmostEqual(m.total(lineage=UNKNOWN), 100)

    def test_lag_and_pipe_loss_are_separate_from_entry(self):
        p = Parameters(reservoir_capacity_m3=1000, transit_days=2, pipe_loss_fraction=.1, return_fraction=0)
        m = WaterModel(p)
        for i in range(3):
            m.step(f"2025-01-0{i+1}", boundary_m3={"A":100 if i == 0 else 0}, demand_m3=100)
        self.assertEqual([r["user_use_m3"] for r in m.full], [0,0,90])
        self.assertEqual(m.summary()["first_delivery_m3"], 100)
        self.assertEqual(m.summary()["use_m3"], 90)

    def test_probe_closes_every_node_and_virgin_balance(self):
        m = synthetic_probe()
        self.assertLess(m.summary()["max_node_residual_m3"], 1e-7)
        self.assertLess(m.summary()["max_first_residual_m3"], 1e-7)
        self.assertAlmostEqual(sum(r["quantity_m3"] for r in m.trace), m.summary()["first_delivery_m3"])
        self.assertTrue(all(r["quantity_m3"] >= 0 for r in m.trace))

    def test_zero_storage_permits_direct_supply_and_spills_surplus(self):
        m = WaterModel(Parameters(reservoir_capacity_m3=0,transit_days=0,pipe_loss_fraction=0))
        m.step("2025-01-01", boundary_m3={"A":100}, demand_m3=80)
        self.assertEqual(m.summary()["intake_m3"],80)
        self.assertEqual(m.full[0]["export_m3"],20)
        self.assertEqual(m.total("reservoir"),0)
        m.step("2025-01-02", demand_m3=100)
        self.assertGreaterEqual(m.summary()["shortage_m3"],84)

    def test_invalid_inputs_fail_before_running(self):
        with self.assertRaises(ValueError):
            Parameters(return_fraction=1.01)
        m = WaterModel(Parameters(), {"A":1000})
        with self.assertRaises(ValueError):
            m.step("2025-01-01", {"A": math.nan}, {"A":1})
        m.step("2025-01-01", {"A":1}, {"A":1})
        with self.assertRaises(ValueError):
            m.step("2025-01-03", {"A":1}, {"A":1})


if __name__ == "__main__":
    unittest.main()
