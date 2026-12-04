"""Exact joint source-by-mechanism Shapley for vector-valued native outcomes.

Every coordinate is decomposed separately; water, nitrogen and sediment are
never summed. The game table must be fully solved under a frozen common demand
and physical reference. Negative values are retained; no normalization to VA*CC.
"""
from __future__ import annotations
from math import factorial,fsum,isfinite
from typing import Sequence


def exact_joint_shapley(game: dict[int,Sequence[float]],players:list[dict],outcomes:list[dict],
                        atol:float=1e-6,rtol:float=1e-10):
    n=len(players);m=len(outcomes)
    if n<1 or n>8:raise ValueError("Bounded exact game requires 1..8 joint players")
    if set(game)!=set(range(1<<n)):raise ValueError("Every feasible coalition must have a result")
    if any(len(v)!=m or any(not isfinite(x) for x in v) for v in game.values()):
        raise ValueError("Every native outcome must be finite; missing games cannot be filled")
    if len({(p["source_group"],p["mechanism"]) for p in players})!=n:
        raise ValueError("Joint source/mechanism players must be unique")
    contributions=[];closure=[]
    for metric,outcome in enumerate(outcomes):
        phis=[]
        for i,p in enumerate(players):
            terms=[]
            for mask in range(1<<n):
                if mask&(1<<i):continue
                k=mask.bit_count();weight=factorial(k)*factorial(n-k-1)/factorial(n)
                terms.append(weight*(game[mask|(1<<i)][metric]-game[mask][metric]))
            phi=fsum(terms);phis.append(phi)
            contributions.append(dict(player_id=p["player_id"],source_group=p["source_group"],
                mechanism=p["mechanism"],outcome=outcome["name"],unit=outcome["unit"],
                signed_contribution=phi,evidence_level="MODEL_CONDITIONAL_SCENARIO",
                is_observed_causal_effect=False,is_normative_allocation=False))
        full=game[(1<<n)-1][metric];empty=game[0][metric];delta=full-empty;residual=fsum(phis)-delta
        tolerance=atol+rtol*max(abs(full),abs(empty),abs(delta),1)
        if abs(residual)>tolerance:raise AssertionError("Joint contribution does not close to common increment")
        closure.append(dict(outcome=outcome["name"],unit=outcome["unit"],v_empty=empty,v_full=full,
            common_increment=delta,sum_signed_contributions=fsum(phis),residual=residual,
            exact_enumeration=True,coalitions=1<<n,negative_values_retained=True,
            Monte_Carlo_error=None,data_parameter_uncertainty=None))
    return contributions,closure
