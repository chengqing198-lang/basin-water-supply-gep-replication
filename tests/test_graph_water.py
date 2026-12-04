"""Mechanistic validation of registered edges, history and conservative states."""
from pathlib import Path
from datetime import date,timedelta
import unittest
import tempfile
import csv
import json
import numpy as np

from src.graph_water import GraphTopology,GraphWaterRouter,VIRGIN,CROSSED,UNKNOWN


def days(n,start=date(2024,12,28)):
    return [(start+timedelta(days=i)).isoformat() for i in range(n)]


class GraphWaterTests(unittest.TestCase):
    def compare(self,graph,labels,local,demand,dates,**kwargs):
        native=GraphWaterRouter(graph,labels,backend="native",**kwargs).run(local,demand,dates)
        reference=GraphWaterRouter(graph,labels,backend="python",**kwargs).run(local,demand,dates)
        for name in ["daily_node_arrival_before_withdraw","daily_node_withdrawal","daily_node_outflow","daily_source_first","node_source_first","node_export"]:
            np.testing.assert_allclose(native[name],reference[name],rtol=1e-12,atol=1e-8)
        for left,right in zip(native["daily_balance"],reference["daily_balance"]):
            self.assertEqual(left["date"],right["date"])
            np.testing.assert_allclose([v for k,v in left.items() if k!="date"],
                                       [v for k,v in right.items() if k!="date"],rtol=1e-11,atol=1e-7)
        return native

    def test_zero_lag_uses_real_downstream_path(self):
        g=GraphTopology.from_arrays([30,10,20],[0,20,30])
        local=np.zeros((1,3,1));local[0,1,0]=100
        demand=np.zeros((1,3));demand[0,0]=60
        r=self.compare(g,["A"],local,demand,days(1),return_fraction=0)
        self.assertAlmostEqual(r["node_source_first"][0,0],60)
        self.assertAlmostEqual(r["summary"]["export_m3"],40)
        self.assertEqual(list(g.order),[1,2,0])

    def test_positive_lag_preserves_in_transit_and_pulse(self):
        g=GraphTopology.from_arrays([1,2,3],[2,3,0]);local=np.zeros((6,3,1));local[0,0,0]=100
        demand=np.zeros((6,3));demand[:,2]=100
        r=self.compare(g,["A"],local,demand,days(6),return_fraction=0,edge_lag_days=[2,2,0])
        np.testing.assert_array_equal(r["daily_node_withdrawal"][:,2],[0,0,0,0,100,0])
        self.assertEqual(r["daily_balance"][0]["end_stock_m3"],100)

    def test_cut_edge_cannot_jump_to_terminal(self):
        g=GraphTopology.from_arrays([1,2,3],[2,3,0]);local=np.zeros((3,3,1));local[0,0,0]=100
        demand=np.zeros((3,3));demand[:,2]=100
        r=self.compare(g,["A"],local,demand,days(3),return_fraction=0,edge_capacity_m3_day=[0,np.inf,np.inf])
        self.assertEqual(r["summary"]["first_delivery_m3"],0)
        self.assertEqual(r["summary"]["end_stock_m3"],100)

    def test_external_export_and_disconnected_source_not_local_benefit(self):
        g=GraphTopology.from_arrays([1,2,3],[2,0,0]);local=np.zeros((1,3,1));local[0,2,0]=80
        demand=np.zeros((1,3));demand[0,1]=100
        r=self.compare(g,["A"],local,demand,days(1),return_fraction=0)
        self.assertEqual(r["summary"]["first_delivery_m3"],0)
        self.assertEqual(r["summary"]["export_m3"],80)

    def test_typed_boundary_and_local_source_history(self):
        g=GraphTopology.from_arrays([1],[0]);local=np.array([[[10.,20.,30.]]]);demand=np.array([[60.]])
        r=self.compare(g,["natural","reuse","unknown"],local,demand,days(1),return_fraction=0,
                       source_lineage=[VIRGIN,CROSSED,UNKNOWN])
        self.assertEqual(r["summary"]["first_delivery_m3"],10)
        self.assertEqual(r["summary"]["repeat_withdrawal_m3"],20)
        self.assertEqual(r["summary"]["unknown_history_withdrawal_m3"],30)
        typed=np.zeros((1,1,1,3));typed[0,0,0]=[10,20,30]
        for backend in ["native","python"]:
            r=GraphWaterRouter(g,["mixed"],return_fraction=0,backend=backend).run(np.zeros((1,1,1)),demand,days(1),typed)
            np.testing.assert_allclose([r["summary"]["first_delivery_m3"],r["summary"]["repeat_withdrawal_m3"],r["summary"]["unknown_history_withdrawal_m3"]],[10,20,30])

    def test_cross_year_returns_never_reset_first_history(self):
        g=GraphTopology.from_arrays([1],[0]);local=np.zeros((12,1,1));local[0,0,0]=100
        r=self.compare(g,["A"],local,np.full((12,1),100.),days(12),return_fraction=1)
        self.assertEqual(r["summary"]["first_delivery_m3"],100)
        self.assertEqual(r["summary"]["repeat_withdrawal_m3"],1100)
        self.assertEqual(r["summary"]["end_stock_m3"],100)

    def test_unknown_returns_never_become_first(self):
        g=GraphTopology.from_arrays([1],[0]);local=np.zeros((10,1,1));local[0,0,0]=100
        r=self.compare(g,["U"],local,np.full((10,1),100.),days(10),return_fraction=1,source_lineage=[UNKNOWN])
        self.assertEqual(r["summary"]["first_delivery_m3"],0)
        self.assertEqual(r["summary"]["unknown_history_withdrawal_m3"],1000)

    def test_resume_equivalent_to_unbroken_cross_year_execution(self):
        g=GraphTopology.from_arrays([1,2],[2,0]);local=np.zeros((12,2,1));local[0,0,0]=100
        demand=np.zeros((12,2));demand[:,1]=30
        for backend in ["native","python"]:
            solver=GraphWaterRouter(g,["A"],backend=backend,edge_lag_days=[3,0],return_fraction=.7,return_lag_days=2)
            whole=solver.run(local,demand,days(12))
            first=solver.run(local[:5],demand[:5],days(12)[:5])
            second=solver.run(local[5:],demand[5:],days(12)[5:],initial_state=first["final_state"])
            np.testing.assert_allclose(np.r_[first["daily_node_withdrawal"],second["daily_node_withdrawal"]],whole["daily_node_withdrawal"])
            np.testing.assert_allclose(second["final_state"]["edge_queue"],whole["final_state"]["edge_queue"])

    def test_edge_loss_has_own_virgin_balance(self):
        g=GraphTopology.from_arrays([1,2],[2,0]);local=np.array([[[100.],[0.]]]);demand=np.array([[0.,40.]])
        r=self.compare(g,["A"],local,demand,days(1),return_fraction=0,edge_loss_fraction=[.1,0])
        self.assertEqual(r["summary"]["edge_loss_m3"],10)
        self.assertEqual(r["summary"]["first_delivery_m3"],40)
        self.assertEqual(r["summary"]["export_m3"],50)

    def test_capacity_binds_and_stocks_store_actual_unmoved_water(self):
        g=GraphTopology.from_arrays([1,2],[2,0]);local=np.zeros((4,2,1));local[0,0,0]=100
        demand=np.zeros((4,2));demand[:,1]=100
        r=self.compare(g,["A"],local,demand,days(4),return_fraction=0,edge_capacity_m3_day=[25,np.inf])
        np.testing.assert_allclose(r["daily_node_withdrawal"][:,1],[25,25,25,25])
        self.assertEqual(r["summary"]["first_delivery_m3"],100)

    def test_finite_capacity_infeasibility_is_rejected(self):
        g=GraphTopology.from_arrays([1,2],[2,0]);local=np.array([[[100.],[0.]]]);demand=np.zeros((1,2));before=local.copy()
        for backend in ["native","python"]:
            with self.assertRaises(ValueError):GraphWaterRouter(g,["A"],backend=backend,node_storage_capacity_m3=10,edge_capacity_m3_day=0).run(local,demand,days(1))
        np.testing.assert_array_equal(local,before)

    def test_ghost_terminal_demand_and_cycles_rejected(self):
        with self.assertRaises(ValueError):GraphTopology.from_arrays([1,2],[2,1])
        with self.assertRaises(ValueError):GraphTopology.from_arrays([1],[99])
        g=GraphTopology.from_arrays([1],[0],terminal_allowed=[False])
        with self.assertRaises(ValueError):GraphWaterRouter(g,["A"]).run(np.zeros((1,1,1)),np.ones((1,1)),days(1))

    def test_csv_local_outlet_allows_registered_take_before_remaining_export(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'topology.csv'
            with path.open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=['hyriv_id','next_down','is_ghost','is_local_channel_reach','is_external_export'])
                writer.writeheader();writer.writerows([
                    dict(hyriv_id=1,next_down=0,is_ghost=False,is_local_channel_reach=True,is_external_export=True),
                    dict(hyriv_id=2,next_down=0,is_ghost=True,is_local_channel_reach=True,is_external_export=True),
                    dict(hyriv_id=3,next_down=0,is_ghost=False,is_local_channel_reach=False,is_external_export=True),
                    dict(hyriv_id=4,next_down=0,is_ghost=False,is_local_channel_reach=False,is_external_export=False)])
            g=GraphTopology.from_csv(path)
            np.testing.assert_array_equal(g.terminal_allowed,[True,False,False,False])
            local=np.zeros((1,4,1));local[0,0,0]=100;demand=np.zeros((1,4));demand[0,0]=40
            r=self.compare(g,['A'],local,demand,days(1),return_fraction=0)
            self.assertEqual(r['summary']['first_delivery_m3'],40)
            self.assertEqual(r['summary']['export_m3'],60)
            for node in [1,2,3]:
                bad=demand.copy();bad[0,node]=1
                with self.assertRaises(ValueError):GraphWaterRouter(g,['A']).run(local,bad,days(1))

    def test_csv_explicit_terminal_registry_includes_context_but_not_unregistered_or_ghost(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'topology.csv'
            with path.open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=['hyriv_id','next_down','is_ghost','is_local_channel_reach','is_external_export'])
                writer.writeheader();writer.writerows([
                    dict(hyriv_id=1,next_down=2,is_ghost=False,is_local_channel_reach=True,is_external_export=False),
                    dict(hyriv_id=2,next_down=0,is_ghost=False,is_local_channel_reach=False,is_external_export=True),
                    dict(hyriv_id=3,next_down=0,is_ghost=True,is_local_channel_reach=False,is_external_export=True)])
            default=GraphTopology.from_csv(path)
            np.testing.assert_array_equal(default.terminal_allowed,[True,False,False])
            g=GraphTopology.from_csv(path,terminal_registry_ids=[2])
            np.testing.assert_array_equal(g.terminal_allowed,[False,True,False])
            self.assertEqual(g.terminal_registry_ids,(2,))
            local=np.array([[[100.],[0.],[0.]]]);demand=np.array([[0.,40.,0.]])
            r=self.compare(g,['LOCAL'],local,demand,days(1),return_fraction=0)
            self.assertEqual(r['summary']['first_delivery_m3'],40)
            self.assertEqual(r['summary']['export_m3'],60)
            self.assertIn('NOT_OBSERVED',r['summary']['terminal_registration_mode'])
            with self.assertRaises(ValueError):GraphTopology.from_csv(path,terminal_registry_ids=[999])
            with self.assertRaises(ValueError):GraphTopology.from_csv(path,terminal_registry_ids=[3])
            for requested in [np.array([[1.,0.,0.]]),np.array([[0.,0.,1.]])]:
                with self.assertRaises(ValueError):GraphWaterRouter(g,['LOCAL']).run(local,requested,days(1))

    def test_group_order_does_not_change_totals_or_origin_trace(self):
        rng=np.random.default_rng(13);g=GraphTopology.from_arrays([1,2,3],[3,3,0])
        local=rng.random((90,3,2))*100;demand=np.zeros((90,3));demand[:,2]=120
        left=self.compare(g,["A","B"],local,demand,days(90),return_fraction=.65,edge_lag_days=[1,2,0])
        right=self.compare(g,["B","A"],local[:,:,::-1],demand,days(90),return_fraction=.65,edge_lag_days=[1,2,0])
        np.testing.assert_allclose(left["daily_node_withdrawal"],right["daily_node_withdrawal"],rtol=1e-12,atol=1e-8)
        np.testing.assert_allclose(left["node_source_first"],right["node_source_first"][:,::-1],rtol=1e-12,atol=1e-8)

    def test_zero_storage_allows_same_day_flow_through(self):
        g=GraphTopology.from_arrays([1,2],[2,0]);local=np.array([[[100.],[0.]]]);demand=np.array([[0.,60.]])
        r=self.compare(g,["A"],local,demand,days(1),return_fraction=0,node_storage_capacity_m3=0)
        self.assertEqual(r["summary"]["first_delivery_m3"],60)
        self.assertEqual(r["summary"]["end_stock_m3"],0)

    def test_registered_day_and_input_validation(self):
        g=GraphTopology.from_arrays([1],[0]);m=GraphWaterRouter(g,["A"])
        with self.assertRaises(ValueError):m.run(np.array([[[np.nan]]]),np.zeros((1,1)),days(1))
        with self.assertRaises(ValueError):m.run(np.ones((2,1,1)),np.zeros((2,1)),["2024-01-01","2024-01-03"])
        with self.assertRaises(ValueError):GraphWaterRouter(g,["A"],edge_lag_days=.5)
        with self.assertRaises(ValueError):GraphWaterRouter(g,["A"],return_lag_days=0)

    def test_native_contract_reproduces_legacy_single_interval_without_returns(self):
        # Frozen outputs of the independent fragment-routing reference, seed 7.
        reference = json.loads(Path(__file__).with_name("reference_interval.json").read_text())
        g=GraphTopology.from_arrays([1,2,3,4],[3,3,4,0]);rng=np.random.default_rng(7)
        for step in range(4):
            supply=rng.random(4)*100;boundary=rng.random(4)*20;request=rng.random(4)*80
            old = reference[step]
            local=np.stack([supply,boundary],axis=1)[None,:,:]
            new=self.compare(g,['LOCAL','BOUNDARY_UNKNOWN'],local,request[None,:],days(1),
                return_fraction=0,source_lineage=[VIRGIN,UNKNOWN])
            self.assertAlmostEqual(new['summary']['withdrawal_m3'],old['withdrawal'],places=8)
            self.assertAlmostEqual(new['summary']['first_delivery_m3'],old['local_service'],places=8)
            self.assertAlmostEqual(new['summary']['export_m3'],old['outlet'],places=8)
            np.testing.assert_allclose(new['daily_node_outflow'][0],
                old['outflow'],rtol=1e-12,atol=1e-8)


if __name__=="__main__":unittest.main()
