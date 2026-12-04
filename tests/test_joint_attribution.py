import unittest
from pathlib import Path
from src.joint_attribution import exact_joint_shapley


class JointGameTest(unittest.TestCase):
    def setUp(self):
        self.players=[dict(player_id="A_W",source_group="A",mechanism="water"),
                      dict(player_id="B_N",source_group="B",mechanism="nitrogen")]
        self.metrics=[dict(name="delivered_water",unit="m3"),dict(name="TN",unit="kg TN")]

    def test_signed_interaction_common_increment(self):
        # Additive water terms +4 and -2, interaction +6; signed TN differs.
        game={0:[10,0],1:[14,-4],2:[8,2],3:[18,-6]}
        rows,closure=exact_joint_shapley(game,self.players,self.metrics)
        by={(r["player_id"],r["outcome"]):r["signed_contribution"] for r in rows}
        self.assertEqual(by["A_W","delivered_water"],7)
        self.assertEqual(by["B_N","delivered_water"],1)
        self.assertEqual(by["A_W","TN"],-6)
        self.assertEqual(by["B_N","TN"],0)
        self.assertTrue(all(c["residual"]==0 for c in closure))

    def test_missing_or_nonfinite_not_imputed(self):
        with self.assertRaises(ValueError):exact_joint_shapley({0:[0,0]},self.players,self.metrics)
        with self.assertRaises(ValueError):exact_joint_shapley({0:[0,0],1:[1,0],2:[0,0],3:[float("nan"),0]},self.players,self.metrics)

    def test_no_independent_share_multiplication(self):
        players=[dict(player_id=str(i),source_group="A" if i%2==0 else "B",mechanism=["water","TN","sed"][i//2]) for i in range(6)]
        game={mask:[sum((i+1)*(1 if i%2==0 else -1) for i in range(6) if mask&(1<<i)) + (10 if mask&3==3 else 0)] for mask in range(64)}
        rows,c=exact_joint_shapley(game,players,[dict(name="native",unit="m3")])
        self.assertEqual(len(rows),6);self.assertEqual(c[0]["residual"],0)
        self.assertTrue(any(r["signed_contribution"]<0 for r in rows))


if __name__=="__main__":unittest.main()
