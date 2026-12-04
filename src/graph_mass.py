"""Conservative TN / sediment-index routing on an actual single-downstream DAG.

The routing equation is executable; measured removal rates are not supplied by
this module. TN capacity is an
explicit assumed irreversible response; sediment capacity adds reversible bed
stock rather than silently deleting sediment. Source tags and mechanism-location
interventions are different inputs. No cross-unit aggregation is permitted.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import numpy as np


def _array(value, shape, name, bounded=False):
    raw=np.asarray(value)
    if raw.dtype.kind=="b":raise ValueError(f"{name}: boolean is not a physical quantity")
    try:a=np.broadcast_to(np.asarray(value,dtype=np.float64),shape).copy()
    except (TypeError,ValueError):raise ValueError(f"{name}: expected {shape}") from None
    if not np.isfinite(a).all() or (a<0).any() or (bounded and (a>1).any()):
        raise ValueError(f"{name}: finite nonnegative"+(" fraction <=1" if bounded else " quantity")+" required")
    return a


@dataclass(frozen=True)
class MassTopology:
    """Node identifiers plus downstream indices, with -1 an explicit export."""
    node_ids: np.ndarray
    downstream_idx: np.ndarray
    order: np.ndarray

    def __init__(self,node_ids,downstream_idx,order=None):
        ids=np.asarray(node_ids,dtype=np.int64).copy();down=np.asarray(downstream_idx,dtype=np.int64).copy()
        if ids.ndim!=1 or len(ids)==0 or down.shape!=ids.shape or len(np.unique(ids))!=len(ids):
            raise ValueError("Unique nonempty node IDs and equally sized downstream indices required")
        n=len(ids)
        if ((down< -1)|(down>=n)).any() or (down==np.arange(n)).any():
            raise ValueError("Downstream index must be an existing other node or explicit -1 export")
        indegree=np.bincount(down[down>=0],minlength=n);queue=deque(np.flatnonzero(indegree==0).tolist());computed=[]
        while queue:
            i=queue.popleft();computed.append(i);j=int(down[i])
            if j>=0:
                indegree[j]-=1
                if indegree[j]==0:queue.append(j)
        if len(computed)!=n:raise ValueError("Cyclic/ambiguous flow graph rejected; conditional gate cycles must be resolved before routing")
        if order is not None:
            given=np.asarray(order,dtype=np.int64)
            if given.shape!=(n,) or sorted(given.tolist())!=list(range(n)):raise ValueError("Invalid supplied topological order")
            ranks=np.empty(n,dtype=int);ranks[given]=np.arange(n)
            if any(ranks[i]>=ranks[j] for i,j in enumerate(down) if j>=0):raise ValueError("Supplied order contradicts downstream graph")
            computed=given
        ids.flags.writeable=False;down.flags.writeable=False;ordered=np.asarray(computed,dtype=np.int64);ordered.flags.writeable=False
        object.__setattr__(self,"node_ids",ids);object.__setattr__(self,"downstream_idx",down);object.__setattr__(self,"order",ordered)

    @classmethod
    def from_frame(cls,frame,id_col="hyriv_id",down_col="next_down"):
        ids=frame[id_col].astype("int64").to_numpy();index={int(x):i for i,x in enumerate(ids)};down=[]
        for value in frame[down_col]:
            key=int(value)
            if key==0:down.append(-1)
            elif key in index:down.append(index[key])
            else:raise ValueError(f"Unresolved downstream {key}; cannot silently turn a clipped edge into export")
        return cls(ids,down)


def complete_source_weights(weights,labels,n):
    """Keep uncovered material origins explicitly UNKNOWN, never renormalize them.

    Weights describe generation locations. A capacity intervention uses its own
    location weights and is not inferred from these transported material tags.
    """
    if weights is None:return np.ones((n,1)),("LOCAL_UNRESOLVED",)
    w=np.asarray(weights,dtype=np.float64)
    if w.ndim!=2 or w.shape[0]!=n or not np.isfinite(w).all() or (w<0).any():raise ValueError("Invalid source weights")
    labs=tuple(str(x) for x in labels or [f"SOURCE_{i}" for i in range(w.shape[1])])
    if len(labs)!=w.shape[1] or len(set(labs))!=len(labs) or any(not x.strip() for x in labs):raise ValueError("Unique source labels required")
    sums=w.sum(axis=1)
    if (sums>1+1e-10).any():raise ValueError("Overlapping generation-source weights exceed one")
    # Tiny positive roundoff is removed from the largest existing component only.
    w=w.copy()
    for i in np.flatnonzero(sums>1):w[i,int(np.argmax(w[i]))]-=sums[i]-1
    remainder=np.maximum(0,1-w.sum(axis=1))
    if (remainder>1e-12).any():
        if "UNKNOWN_SOURCE" in labs:raise ValueError("Use an explicitly complete existing UNKNOWN column or leave its name available")
        w=np.column_stack([w,remainder]);labs+= ("UNKNOWN_SOURCE",)
    return w,labs


def water_withdrawal_fraction(available_water_m3,withdrawn_water_m3):
    """Complete-mixing mass extraction fraction; no inferred observed volumes."""
    available=np.asarray(available_water_m3,dtype=float);taken=np.asarray(withdrawn_water_m3,dtype=float)
    if available.shape!=taken.shape or not np.isfinite(available).all() or not np.isfinite(taken).all() or (available<0).any() or (taken<0).any() or (taken>available+1e-8*np.maximum(1,available)).any():
        raise ValueError("Withdrawal water must be nonnegative and bounded by same-support available water")
    return np.divide(taken,available,out=np.zeros_like(taken),where=available>0)


class MassRouter:
    """Stateful graph transport with mobile and reversible deposited inventories.

    Node order: opening stock + upstream + generated + remobilized -> withdrawal
    -> explicitly configured reaction/deposition -> release or mobile carryover.
    `capacity` is native mass/interval. Its units/time support are never changed.
    """
    def __init__(self,topology:MassTopology,source_weights=None,source_labels=None,
                 substance="TN",retention_mode=None,initial_mobile=None,initial_deposited=None,
                 atol=1e-6,rtol=1e-9):
        if substance not in ("TN","SEDIMENT_INDEX"):raise ValueError("Separate TN or SEDIMENT_INDEX router required")
        self.graph=topology;self.n=len(topology.node_ids)
        self.weights,self.source_labels=complete_source_weights(source_weights,source_labels,self.n);self.k=len(self.source_labels)
        self.substance=substance;self.unit="kg TN" if substance=="TN" else "t-equivalent index"
        self.retention_mode=retention_mode or ("irreversible_removal" if substance=="TN" else "deposition")
        if self.retention_mode not in ("irreversible_removal","deposition"):raise ValueError("Retention mode must be explicit irreversible_removal or deposition")
        self.mobile=np.zeros((self.n,self.k)) if initial_mobile is None else _array(initial_mobile,(self.n,self.k),"initial_mobile")
        self.deposited=np.zeros((self.n,self.k)) if initial_deposited is None else _array(initial_deposited,(self.n,self.k),"initial_deposited")
        if not np.isfinite(atol) or not np.isfinite(rtol) or atol<0 or rtol<0:raise ValueError("Finite nonnegative tolerances required")
        self.atol=float(atol);self.rtol=float(rtol);self.steps=0

    def step(self,local_load,capacity,release_fraction=1.,remobilization_fraction=0.,withdrawal_fraction=0.):
        raw=np.asarray(local_load)
        load=_array(local_load,(self.n,),"local_load")[:,None]*self.weights if raw.ndim<=1 else _array(local_load,(self.n,self.k),"tagged_local_load")
        cap=_array(capacity,(self.n,),"capacity");release=_array(release_fraction,(self.n,),"release_fraction",True)
        remob=_array(remobilization_fraction,(self.n,),"remobilization_fraction",True);withdraw=_array(withdrawal_fraction,(self.n,),"withdrawal_fraction",True)
        # All mutation happens to candidate state. Any invalid or failed step is atomic.
        mobile=self.mobile.copy();bed=self.deposited.copy();opening_mobile=mobile.copy();opening_bed=bed.copy()
        upstream=np.zeros_like(load);outflow=np.zeros_like(load);removed=np.zeros_like(load);deposit=np.zeros_like(load)
        taken=np.zeros_like(load);remobilized=np.zeros_like(load);max_abs=0.;max_relative=0.
        for i in self.graph.order:
            i=int(i)
            wake=mobile[i]+load[i]+upstream[i]+bed[i]*remob[i]
            if not np.any(wake):continue
            remobilized[i]=bed[i]*remob[i];bed[i]-=remobilized[i]
            available=mobile[i]+load[i]+upstream[i]+remobilized[i]
            taken[i]=available*withdraw[i];remaining=available-taken[i]
            total=float(remaining.sum());retained=min(float(cap[i]),total)
            response=remaining*(retained/total) if total>0 else np.zeros(self.k)
            remaining-=response
            if self.retention_mode=="irreversible_removal":removed[i]=response
            else:deposit[i]=response;bed[i]+=response
            outflow[i]=remaining*release[i];mobile[i]=remaining-outflow[i]
            j=int(self.graph.downstream_idx[i])
            if j>=0:upstream[j]+=outflow[i]
            residual=opening_mobile[i]+opening_bed[i]+load[i]+upstream[i]-mobile[i]-bed[i]-taken[i]-removed[i]-outflow[i]
            scale=np.maximum(1,opening_mobile[i]+opening_bed[i]+load[i]+upstream[i]);error=np.abs(residual)
            max_abs=max(max_abs,float(error.max()));max_relative=max(max_relative,float((error/scale).max()))
            if (error>self.atol+self.rtol*scale).any():raise ArithmeticError(f"Node mass/source balance failed at {self.graph.node_ids[i]}")
        export=outflow[self.graph.downstream_idx<0].sum(axis=0)
        source_residual=opening_mobile.sum(axis=0)+opening_bed.sum(axis=0)+load.sum(axis=0)-mobile.sum(axis=0)-bed.sum(axis=0)-taken.sum(axis=0)-removed.sum(axis=0)-export
        scale=np.maximum(1,opening_mobile.sum(axis=0)+opening_bed.sum(axis=0)+load.sum(axis=0))
        if (np.abs(source_residual)>self.atol+self.rtol*scale).any():raise ArithmeticError("Graph source-mass budget failed")
        self.mobile=mobile;self.deposited=bed;self.steps+=1
        arrays=dict(opening_mobile=opening_mobile.sum(axis=1),opening_deposited=opening_bed.sum(axis=1),
            local_load=load.sum(axis=1),upstream_inflow=upstream.sum(axis=1),withdrawn=taken.sum(axis=1),
            irreversible_removed=removed.sum(axis=1),deposited_this_step=deposit.sum(axis=1),remobilized=remobilized.sum(axis=1),
            outflow=outflow.sum(axis=1),closing_mobile=mobile.sum(axis=1),closing_deposited=bed.sum(axis=1))
        arrays["residual"]=arrays["opening_mobile"]+arrays["opening_deposited"]+arrays["local_load"]+arrays["upstream_inflow"]-arrays["withdrawn"]-arrays["irreversible_removed"]-arrays["outflow"]-arrays["closing_mobile"]-arrays["closing_deposited"]
        return dict(arrays=arrays,generated=float(load.sum()),withdrawn=float(taken.sum()),irreversible_removed=float(removed.sum()),
            deposition=float(deposit.sum()),remobilized=float(remobilized.sum()),export=float(export.sum()),
            opening_mobile=float(opening_mobile.sum()),opening_deposited=float(opening_bed.sum()),closing_mobile=float(mobile.sum()),closing_deposited=float(bed.sum()),
            source_generated=load.sum(axis=0),source_withdrawn=taken.sum(axis=0),source_removed=removed.sum(axis=0),
            source_deposited_this_step=deposit.sum(axis=0),source_export=export,source_residual=source_residual,
            max_node_abs_residual=max_abs,max_node_relative_residual=max_relative,global_residual=float(source_residual.sum()),
            mass_unit=self.unit,water_withdrawal_is_scenario=True,net_permanent_removal=float(removed.sum()))


def simulate_mass(topology,loads,capacities,substance="TN",source_weights=None,source_labels=None,
                  retention_mode=None,release_fraction=1.,remobilization_fraction=0.,withdrawal_fraction=0.,
                  initial_mobile=None,initial_deposited=None,period_labels=None,native_support="MONTHLY",keep_history=True):
    """Run contiguous native-support arrays [T,N]; optional fractions same shape."""
    l=np.asarray(loads,dtype=float);c=np.asarray(capacities,dtype=float)
    if l.ndim not in (2,3) or l.shape[1]!=len(topology.node_ids) or c.shape!=l.shape[:2]:raise ValueError("loads [T,N] or [T,N,K], capacity [T,N] required")
    t,n=l.shape[:2]
    if t==0:raise ValueError("Nonempty interval sequence required")
    rf=_array(release_fraction,(t,n),"release_fraction",True);mf=_array(remobilization_fraction,(t,n),"remobilization_fraction",True);wf=_array(withdrawal_fraction,(t,n),"withdrawal_fraction",True)
    router=MassRouter(topology,source_weights,source_labels,substance,retention_mode,initial_mobile,initial_deposited)
    labels=[str(i) for i in range(t)] if period_labels is None else list(period_labels)
    if len(labels)!=t or len(set(labels))!=t:raise ValueError("Unique interval labels required")
    periods=[];history={};source_export=[];source_removed=[];source_generated=[];source_withdrawn=[]
    for i in range(t):
        step=router.step(l[i],c[i],rf[i],mf[i],wf[i])
        if keep_history:
            for key,value in step["arrays"].items():history.setdefault(key,[]).append(value)
        periods.append(dict(period=labels[i],**{key:value for key,value in step.items() if key!="arrays" and not isinstance(value,np.ndarray)}))
        source_export.append(step["source_export"]);source_removed.append(step["source_removed"]);source_generated.append(step["source_generated"]);source_withdrawn.append(step["source_withdrawn"])
    sumcols=["generated","withdrawn","irreversible_removed","deposition","remobilized","export"]
    totals={key:float(sum(r[key] for r in periods)) for key in sumcols}
    totals.update(mobile_end=float(router.mobile.sum()),deposited_end=float(router.deposited.sum()),
        mobile_start=periods[0]["opening_mobile"],deposited_start=periods[0]["opening_deposited"],
        max_node_abs_residual=max(r["max_node_abs_residual"] for r in periods),
        max_node_relative_residual=max(r["max_node_relative_residual"] for r in periods),
        max_global_abs_residual=max(abs(r["global_residual"]) for r in periods))
    totals["annual_residual"]=totals["mobile_start"]+totals["deposited_start"]+totals["generated"]-totals["mobile_end"]-totals["deposited_end"]-totals["withdrawn"]-totals["irreversible_removed"]-totals["export"]
    return dict(totals=totals,periods=periods,history={k:np.stack(v) for k,v in history.items()},
        source_labels=list(router.source_labels),source_export=np.stack(source_export),source_removed=np.stack(source_removed),
        source_generated=np.stack(source_generated),source_withdrawn=np.stack(source_withdrawn),
        state=dict(mobile=router.mobile,deposited=router.deposited),substance=substance,unit=router.unit,
        native_support=native_support,retention_mode=router.retention_mode,evidence_level="PROCESS_SCENARIO_NOT_OBSERVATION_VALIDATED")
