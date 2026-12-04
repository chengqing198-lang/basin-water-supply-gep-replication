"""Mechanistic graph tests use known truths, never model output as observations."""
from pathlib import Path
import unittest
import numpy as np

from src.graph_mass import MassTopology,MassRouter,simulate_mass,complete_source_weights,water_withdrawal_fraction


class MassProcessTests(unittest.TestCase):
    def test_chain_true_path_capacity_and_export(self):
        g=MassTopology([10,20,30],[1,2,-1]);m=MassRouter(g)
        r=m.step([100,0,0],[10,20,30])
        self.assertEqual(r["irreversible_removed"],60)
        self.assertEqual(r["export"],40)
        np.testing.assert_allclose(r["arrays"]["upstream_inflow"],[0,90,70])
        np.testing.assert_allclose(r["arrays"]["residual"],0)

    def test_cut_edge_becomes_explicit_export_not_downstream_treatment(self):
        g=MassTopology([10,20,30],[-1,2,-1]);m=MassRouter(g)
        r=m.step([100,0,0],[0,100,100])
        self.assertEqual(r["export"],100);self.assertEqual(r["irreversible_removed"],0)

    def test_deposition_is_inventory_and_can_remobilize(self):
        g=MassTopology([1],[-1]);m=MassRouter(g,substance="SEDIMENT_INDEX")
        a=m.step([100],[50]);b=m.step([0],[0],remobilization_fraction=.5)
        self.assertEqual(a["deposition"],50);self.assertEqual(a["irreversible_removed"],0)
        self.assertEqual(a["export"],50);self.assertEqual(a["closing_deposited"],50)
        self.assertEqual(b["remobilized"],25);self.assertEqual(b["export"],25);self.assertEqual(b["closing_deposited"],25)
        self.assertEqual(m.unit,"t-equivalent index")

    def test_hydraulic_withdrawal_removes_mass_before_reaction(self):
        m=MassRouter(MassTopology([1],[-1]));r=m.step([100],[30],withdrawal_fraction=.2)
        self.assertEqual(r["withdrawn"],20);self.assertEqual(r["irreversible_removed"],30);self.assertEqual(r["export"],50)
        np.testing.assert_allclose(water_withdrawal_fraction([0,100],[0,20]),[0,.2])
        with self.assertRaises(ValueError):water_withdrawal_fraction([100],[101])

    def test_no_release_carries_mass_to_next_interval(self):
        m=MassRouter(MassTopology([1],[-1]));a=m.step([100],[0],release_fraction=0)
        b=m.step([0],[0],release_fraction=1)
        self.assertEqual(a["export"],0);self.assertEqual(a["closing_mobile"],100)
        self.assertEqual(b["opening_mobile"],100);self.assertEqual(b["export"],100)

    def test_unknown_source_not_redistributed(self):
        weights,labels=complete_source_weights([[.3,.2],[0,0]],["A","B"],2)
        self.assertEqual(labels,("A","B","UNKNOWN_SOURCE"))
        np.testing.assert_allclose(weights,[[.3,.2,.5],[0,0,1]])
        m=MassRouter(MassTopology([1,2],[1,-1]),[[.3,.2],[0,0]],["A","B"])
        r=m.step([100,20],[0,0])
        np.testing.assert_allclose(r["source_export"],[30,20,70])
        np.testing.assert_allclose(r["source_residual"],0)

    def test_invalid_step_does_not_change_state(self):
        m=MassRouter(MassTopology([1],[-1]));m.step([100],[50],release_fraction=0)
        before=m.mobile.copy();bed=m.deposited.copy();steps=m.steps
        for kwargs in [dict(local_load=[float("nan")],capacity=[0]),dict(local_load=[1],capacity=[-1]),
                       dict(local_load=[1],capacity=[0],withdrawal_fraction=1.01)]:
            with self.assertRaises(ValueError):m.step(**kwargs)
        np.testing.assert_array_equal(m.mobile,before);np.testing.assert_array_equal(m.deposited,bed);self.assertEqual(m.steps,steps)

    def test_cycle_and_missing_downstream_rejected(self):
        with self.assertRaises(ValueError):MassTopology([1,2],[1,0])
        with self.assertRaises(ValueError):MassTopology([1,2],[2,-1])
        with self.assertRaises(ValueError):MassTopology([1,1],[1,-1])
        with self.assertRaises(ValueError):MassTopology([1,2],[1,-1],[1,0])

    def test_source_and_node_order_permutation_invariance(self):
        g=MassTopology([10,20,30],[2,2,-1]);weights=np.array([[1,0],[0,1],[.5,.5]])
        load=np.array([[10,20,30],[3,2,1]],dtype=float);cap=np.array([[1,2,3],[1,2,3]],dtype=float)
        a=simulate_mass(g,load,cap,source_weights=weights,source_labels=["A","B"])
        perm=[2,0,1];newindex={old:new for new,old in enumerate(perm)}
        down=[-1 if g.downstream_idx[old]<0 else newindex[int(g.downstream_idx[old])] for old in perm]
        b=simulate_mass(MassTopology(g.node_ids[perm],down),load[:,perm],cap[:,perm],source_weights=weights[perm][:,::-1],source_labels=["B","A"])
        np.testing.assert_allclose(a["source_export"],b["source_export"][:,::-1])
        self.assertAlmostEqual(a["totals"]["irreversible_removed"],b["totals"]["irreversible_removed"])

    def test_year_boundary_stock_persists_and_sources_close(self):
        g=MassTopology([1,2,3],[2,2,-1]);rng=np.random.default_rng(771)
        load=rng.uniform(0,100,(24,3));cap=rng.uniform(0,30,(24,3))
        result=simulate_mass(g,load,cap,substance="SEDIMENT_INDEX",source_weights=[[1,0],[0,1],[0,0]],source_labels=["A","B"],
            remobilization_fraction=.1,release_fraction=.6,withdrawal_fraction=.15,
            period_labels=[f"{2024+i//12}-{i%12+1:02}" for i in range(24)])
        np.testing.assert_allclose(result["history"]["closing_deposited"][:-1],result["history"]["opening_deposited"][1:])
        np.testing.assert_allclose(result["history"]["closing_mobile"][:-1],result["history"]["opening_mobile"][1:])
        self.assertLess(abs(result["totals"]["annual_residual"]),1e-8)
        self.assertEqual(result["totals"]["irreversible_removed"],0)
        np.testing.assert_allclose(result["source_generated"].sum(axis=0),
            result["source_withdrawn"].sum(axis=0)+result["source_export"].sum(axis=0)+result["state"]["mobile"].sum(axis=0)+result["state"]["deposited"].sum(axis=0))


if __name__=="__main__":unittest.main()
