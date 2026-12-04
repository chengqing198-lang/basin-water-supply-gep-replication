"""Conservative daily graph water engine with explicit source and crossing state.

The graph is a registered single-downstream DAG. Zero-lag edges propagate in
topological order; positive integer lag edges hold tagged water across days.
Storage, in-transit water and returns keep (source, first-crossing state).
Water is credited once at a registered raw-water withdrawal node. Returned
water is ALREADY_CROSSED, while UNKNOWN remains UNKNOWN.

This is a deterministic scenario solver, not measured engineering operation or
independent source-composition validation. Soil/groundwater generation belongs
to the upstream process adapter and is not manufactured again here.
"""
from __future__ import annotations

import csv
import ctypes
import atexit
import _ctypes
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import os
import shutil
import tempfile
from functools import lru_cache
import subprocess
import time
from collections import deque
import numpy as np

VIRGIN = "NOT_YET_CROSSED"
CROSSED = "ALREADY_CROSSED"
UNKNOWN = "UNKNOWN"
LINEAGE_STATES = (VIRGIN, CROSSED, UNKNOWN)
BALANCE_FIELDS = (
    "start_stock_m3", "input_m3", "end_stock_m3", "withdrawal_m3",
    "first_delivery_m3", "repeat_withdrawal_m3", "unknown_history_withdrawal_m3",
    "consumptive_use_m3", "export_m3", "edge_loss_m3", "start_not_crossed_m3",
    "new_not_crossed_m3", "end_not_crossed_m3", "not_crossed_export_m3",
    "not_crossed_loss_m3", "water_residual_m3", "first_residual_m3",
    "return_generated_m3", "max_node_residual_m3", "shortage_m3",
)


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass
class GraphTopology:
    node_ids: np.ndarray
    downstream: np.ndarray
    order: np.ndarray
    terminal_allowed: np.ndarray
    source_path: str | None = None
    source_sha256: str | None = None
    terminal_registration_mode: str = "CALLER_TERMINAL_MASK_OR_SYNTHETIC_DEFAULT"
    terminal_registry_ids: tuple[int, ...] | None = None

    @classmethod
    def from_arrays(cls, node_ids, downstream_ids, terminal_allowed=None):
        ids = np.asarray(node_ids, dtype=np.int64)
        down_ids = np.asarray(downstream_ids, dtype=np.int64)
        if ids.ndim != 1 or len(ids) == 0 or down_ids.shape != ids.shape:
            raise ValueError("Nonempty equal-length node/downstream IDs required")
        if len(set(map(int, ids))) != len(ids):
            raise ValueError("Duplicate graph node IDs")
        lookup = {int(n): i for i, n in enumerate(ids)}
        down = np.full(len(ids), -1, np.int32)
        indegree = np.zeros(len(ids), np.int32)
        for i, raw in enumerate(down_ids):
            if int(raw) in (0, -1):
                continue
            if int(raw) not in lookup:
                raise ValueError(f"Unresolved downstream ID {raw}; register an explicit outlet")
            down[i] = lookup[int(raw)]
            indegree[down[i]] += 1
        queue = deque(map(int, np.flatnonzero(indegree == 0)))
        ordered = []
        while queue:
            i = queue.popleft(); ordered.append(i)
            j = int(down[i])
            if j >= 0:
                indegree[j] -= 1
                if indegree[j] == 0:
                    queue.append(j)
        if len(ordered) != len(ids):
            raise ValueError("Graph contains cycle; simultaneous bidirectional gate edges prohibited")
        allowed = np.ones(len(ids), dtype=bool) if terminal_allowed is None else np.asarray(terminal_allowed, dtype=bool)
        if allowed.shape != ids.shape:
            raise ValueError("Terminal mask shape mismatch")
        return cls(np.ascontiguousarray(ids), np.ascontiguousarray(down),
                   np.asarray(ordered, np.int32), np.ascontiguousarray(allowed))

    @classmethod
    def from_csv(cls, path, terminal_registry_ids=None):
        path = Path(path)
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        def truth(value):
            return str(value).strip().lower() in {"true", "1", "yes"}
        node_ids=[int(r["hyriv_id"]) for r in rows]
        ghost_ids={int(r["hyriv_id"]) for r in rows if truth(r.get("is_ghost",False))}
        if terminal_registry_ids is None:
            # Local flags are a conservative default, not a service-area claim.
            allowed=[not truth(r.get("is_ghost",False)) and truth(r.get("is_local_channel_reach",False)) for r in rows]
            mode="LOCAL_REACH_FLAGS_DEFAULT";registered=None
        else:
            # The supplied registry is exact: do not silently allow additional
            # local-channel nodes or reject registered local users whose D8 path
            # connects to a real context reach at the modelling boundary.
            registered=tuple(sorted(set(int(v) for v in terminal_registry_ids)))
            unknown=set(registered)-set(node_ids)
            ghosts=set(registered)&ghost_ids
            if unknown:raise ValueError("Terminal registry contains unknown graph IDs: "+str(sorted(unknown)[:12]))
            if ghosts:raise ValueError("Terminal registry cannot register synthetic ghost nodes: "+str(sorted(ghosts)[:12]))
            registered_set=set(registered)
            allowed=[node in registered_set and node not in ghost_ids for node in node_ids]
            mode="EXPLICIT_MODELLED_TERMINAL_REGISTRY_NOT_OBSERVED_SERVICE_AREA"
        graph = cls.from_arrays(
            node_ids,
            [int(r["next_down"]) for r in rows],
            # A real local reach may also be a registered accounting outlet.
            # Its local abstraction precedes export; only the remaining carrier
            # crosses the boundary. An export flag alone must not delete users.
            allowed,
        )
        graph.source_path = str(path.name); graph.source_sha256 = _hash(path)
        graph.terminal_registration_mode=mode;graph.terminal_registry_ids=registered
        return graph


_CPP = r'''
// Generated from graph_water.py; no external runtime or library dependency.
#ifdef _MSC_VER
extern "C" { int _fltused = 0; }
#define WATER_EXPORT __declspec(dllexport)
#else
#define WATER_EXPORT
#endif
static double ab(double x) { return x < 0 ? -x : x; }
static double mn(double a,double b) { return a < b ? a : b; }
static double mx(double a,double b) { return a > b ? a : b; }
static bool finite_nonnegative(double x) { return x >= 0 && x <= 1.7976931348623157e308; }
extern "C" WATER_EXPORT
int solve_graph_water(int T,int N,int S,int EQ,int RQ,int rlag,
 const int* order,const int* down,const int* source_state,const int* lag,const int* return_to,
 const double* local,const double* boundary,const double* demand,const double* intake_cap,
 const double* storage_cap,const double* release,const double* return_fraction,const double* edge_loss,
 const int* ordinals,double atol,double rtol,
 double* storage,double* equeue,double* rqueue,double* work,
 double* daily,double* arrivals,double* takes,double* flows,double* first_daily,
 double* first_node_source,double* node_repeat,double* node_unknown,double* node_export,
 double* node_max_residual,int* error_location) {
 const int K=S*3; const long long NK=(long long)N*K;
 for(int t=0;t<T;t++) {
  double start=0,startv=0,input=0,inputv=0,used=0,first=0,repeat=0,unknown=0;
  double consumption=0,exports=0,losses=0,exportv=0,lossv=0,returned=0,shortage=0,maxnr=0;
  for(long long z=0;z<NK;z++) { start+=storage[z]; if(z%3==0)startv+=storage[z]; }
  for(long long z=0;z<(long long)EQ*NK;z++) { start+=equeue[z];if(z%3==0)startv+=equeue[z]; }
  for(long long z=0;z<(long long)RQ*NK;z++) { start+=rqueue[z];if(z%3==0)startv+=rqueue[z]; }
  int eslot=ordinals[t]%EQ,rslot=ordinals[t]%RQ;
  for(int i=0;i<N;i++) {
   for(int k=0;k<K;k++) {
    long long z=(long long)i*K+k,ez=(long long)eslot*NK+z,rz=(long long)rslot*NK+z;
    work[z]=equeue[ez]+rqueue[rz];equeue[ez]=0;rqueue[rz]=0;
   }
  }
  for(int oi=0;oi<N;oi++) {
   int i=order[oi],j=down[i];long long base=(long long)i*K;
   double available=0,opening=0,arrived=0,added=0;
   for(int k=0;k<K;k++) { opening+=storage[base+k];arrived+=work[base+k]; }
   arrivals[(long long)t*N+i]=opening+arrived;
   for(int s=0;s<S;s++) {
    double a=local[((long long)t*N+i)*S+s]; int state=source_state[s];
    work[base+s*3+state]+=a;input+=a;added+=a;if(state==0)inputv+=a;
   }
   if(boundary) for(int k=0;k<K;k++) {
    double a=boundary[((long long)t*N+i)*K+k];work[base+k]+=a;input+=a;added+=a;if(k%3==0)inputv+=a;
   }
   for(int k=0;k<K;k++) { work[base+k]+=storage[base+k]; available+=work[base+k]; }
   arrivals[(long long)t*N+i]=available;
   if(!finite_nonnegative(available)) {error_location[0]=t;error_location[1]=i;return 101;}
   double request=demand[(long long)t*N+i],take=mn(request,mn(intake_cap[i],available));
   double fraction=available>0 ? take/available : 0;
   takes[(long long)t*N+i]=take;used+=take;shortage+=request-take;
   double rf=return_fraction[i];int ri=return_to[i],rrslot=(ordinals[t]+rlag)%RQ;
   for(int k=0;k<K;k++) {
    double amount=work[base+k],part=amount*fraction;work[base+k]=amount-part;
    int state=k%3,s=k/3,target_state=state==0 ? 1:state;
    if(state==0) {first+=part;first_daily[(long long)t*S+s]+=part;first_node_source[(long long)i*S+s]+=part;}
    else if(state==1) {repeat+=part;node_repeat[i]+=part;}
    else {unknown+=part;node_unknown[i]+=part;}
    double ret=part*rf;returned+=ret;consumption+=part-ret;
    rqueue[(long long)rrslot*NK+(long long)ri*K+s*3+target_state]+=ret;
   }
   double remaining=available-take;
   double wanted=mx(remaining*release[i],remaining-storage_cap[i]);
   double send=mx(0,wanted);
   // Edge capacity is supplied separately via the workspace tail after N*K.
   double edgecap=work[NK+i];send=mn(send,edgecap);
   double closing=remaining-send;
   if(closing>storage_cap[i]+atol+rtol*mx(1,remaining)) {error_location[0]=t;error_location[1]=i;return 102;}
   double sf=remaining>0 ? send/remaining:0;
   flows[(long long)t*N+i]=send;
   for(int k=0;k<K;k++) {
    double amount=work[base+k],sent=amount*sf;storage[base+k]=amount-sent;
    double loss=sent*edge_loss[i],delivered=sent-loss;losses+=loss;if(k%3==0)lossv+=loss;
    if(j<0) {exports+=delivered;node_export[i]+=delivered;if(k%3==0)exportv+=delivered;}
    else if(lag[i]==0) work[(long long)j*K+k]+=delivered;
    else {
     int slot=(ordinals[t]+lag[i])%EQ;
     equeue[(long long)slot*NK+(long long)j*K+k]+=delivered;
    }
   }
   double actual_close=0;for(int k=0;k<K;k++)actual_close+=storage[base+k];
   double nr=opening+arrived+added-take-send-actual_close;
   double anr=ab(nr);node_max_residual[i]=mx(node_max_residual[i],anr);maxnr=mx(maxnr,anr);
   if(anr>atol+rtol*mx(1,available)) {error_location[0]=t;error_location[1]=i;return 103;}
  }
  double end=0,endv=0;
  for(long long z=0;z<NK;z++) {end+=storage[z];if(z%3==0)endv+=storage[z];}
  for(long long z=0;z<(long long)EQ*NK;z++) {end+=equeue[z];if(z%3==0)endv+=equeue[z];}
  for(long long z=0;z<(long long)RQ*NK;z++) {end+=rqueue[z];if(z%3==0)endv+=rqueue[z];}
  double wr=start+input-end-consumption-exports-losses;
  double fr=startv+inputv-endv-first-exportv-lossv;
  double* row=daily+(long long)t*20;
  row[0]=start;row[1]=input;row[2]=end;row[3]=used;row[4]=first;row[5]=repeat;row[6]=unknown;
  row[7]=consumption;row[8]=exports;row[9]=losses;row[10]=startv;row[11]=inputv;row[12]=endv;
  row[13]=exportv;row[14]=lossv;row[15]=wr;row[16]=fr;row[17]=returned;row[18]=maxnr;row[19]=shortage;
  if(!finite_nonnegative(end)||ab(wr)>atol+rtol*mx(1,start+input)||ab(fr)>atol+rtol*mx(1,startv+inputv)) {
   error_location[0]=t;error_location[1]=-1;return 104;
  }
 }
 return 0;
}
'''


@lru_cache(maxsize=1)
def _runtime_directory():
    return tempfile.TemporaryDirectory(prefix="water-kernel-")


@lru_cache(maxsize=None)
def build_native_kernel(runtime_dir=None):
    """Compile the embedded C++ routing equations once per process."""
    directory = Path(runtime_dir or _runtime_directory().name).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "graph_water_kernel.cpp"
    source.write_text(_CPP, encoding="utf-8")
    if os.name == "nt":
        compiler = shutil.which("cl")
        if compiler is None:
            raise RuntimeError("Run native tests in an x64 Visual C++ developer shell.")
        library = directory / "graph_water_kernel.dll"
        command = [compiler, "/nologo", "/LD", "/O2", "/Oi", "/GS-", "/Zl",
                   source.name, "/Fe:" + library.name, "/link", "/NODEFAULTLIB",
                   "/NOENTRY", "/MACHINE:X64"]
    else:
        compiler = shutil.which("c++")
        if compiler is None:
            raise RuntimeError("Native routing tests require a C++ compiler on PATH.")
        library = directory / "graph_water_kernel.so"
        command = [compiler, "-O2", "-fPIC", "-shared", source.name, "-o", library.name]
    subprocess.run(command, cwd=directory, check=True)
    return library


@lru_cache(maxsize=None)
def _native_library(runtime_dir):
    library = ctypes.CDLL(str(build_native_kernel(runtime_dir)))
    # Release the loader handle before the temporary build directory is removed.
    unload = _ctypes.FreeLibrary if os.name == "nt" else _ctypes.dlclose
    atexit.register(unload, library._handle)
    return library


def _vector(value,n,name,integer=False,allow_inf=False,minimum=0,maximum=None):
    array=np.full(n,value,dtype=np.float64) if np.isscalar(value) else np.asarray(value,dtype=np.float64)
    if array.shape!=(n,) or np.isnan(array).any() or (not allow_inf and not np.isfinite(array).all()):
        raise ValueError(name+" must be a valid scalar or N-vector")
    if (array<minimum).any() or (maximum is not None and (array>maximum).any()):
        raise ValueError(name+" out of range")
    if integer:
        if not np.isfinite(array).all() or (array!=np.floor(array)).any():
            raise ValueError(name+" must contain finite integers")
        return np.ascontiguousarray(array,dtype=np.int32)
    return np.ascontiguousarray(array)


class GraphWaterRouter:
    def __init__(self,topology,source_labels,source_lineage=None,return_fraction=.2,
                 return_lag_days=1,edge_lag_days=0,edge_capacity_m3_day=np.inf,
                 node_storage_capacity_m3=np.inf,release_fraction_day=1.0,
                 intake_capacity_m3_day=np.inf,edge_loss_fraction=0.0,
                 return_destination=None,water_atol_m3=.001,water_rtol=1e-8,
                 backend="python",runtime_dir=None):
        self.topology=topology;self.source_labels=tuple(source_labels)
        if not self.source_labels or len(self.source_labels)>6 or any(not isinstance(s,str) or not s.strip() for s in self.source_labels) or len(set(self.source_labels))!=len(self.source_labels):
            raise ValueError("Register one to six unique nonempty source groups")
        self.source_lineage=tuple([VIRGIN]*len(self.source_labels) if source_lineage is None else source_lineage)
        if len(self.source_lineage)!=len(self.source_labels) or any(s not in LINEAGE_STATES for s in self.source_lineage):
            raise ValueError("Every source requires a recognized crossing state")
        self.states=np.array([LINEAGE_STATES.index(s) for s in self.source_lineage],np.int32)
        n=len(topology.node_ids)
        self.return_fraction=_vector(return_fraction,n,"return_fraction",maximum=1)
        self.edge_lag=_vector(edge_lag_days,n,"edge_lag_days",integer=True)
        self.edge_capacity=_vector(edge_capacity_m3_day,n,"edge_capacity",allow_inf=True)
        self.storage_capacity=_vector(node_storage_capacity_m3,n,"storage_capacity",allow_inf=True)
        self.release=_vector(release_fraction_day,n,"release_fraction",maximum=1)
        self.intake_capacity=_vector(intake_capacity_m3_day,n,"intake_capacity",allow_inf=True)
        self.edge_loss=_vector(edge_loss_fraction,n,"edge_loss",maximum=1)
        if isinstance(return_lag_days,bool) or int(return_lag_days)!=return_lag_days or return_lag_days<1:
            raise ValueError("Return lag must be at least one complete day")
        self.return_lag=int(return_lag_days)
        self.return_destination=np.arange(n,dtype=np.int32) if return_destination is None else _vector(return_destination,n,"return_destination",integer=True,maximum=n-1)
        if not math.isfinite(water_atol_m3) or not math.isfinite(water_rtol) or water_atol_m3<0 or water_rtol<0:
            raise ValueError("Invalid water tolerance")
        self.atol=float(water_atol_m3);self.rtol=float(water_rtol)
        if backend not in {"native","python"}:raise ValueError("Unknown backend")
        self.backend=backend;self.runtime_dir=runtime_dir

    def run(self,local_water_m3,demand_m3,dates,boundary_water_m3=None,initial_state=None):
        started=time.perf_counter();local=np.ascontiguousarray(local_water_m3,dtype=np.float64)
        demand=np.ascontiguousarray(demand_m3,dtype=np.float64)
        dates=[date.fromisoformat(str(d)) if not isinstance(d,date) else d for d in dates]
        n=len(self.topology.node_ids);s=len(self.source_labels);t=len(dates);k=s*3
        if not t or local.shape!=(t,n,s) or demand.shape!=(t,n):raise ValueError("Expected local(T,N,S), demand(T,N) and T dates")
        if not np.isfinite(local).all() or (local<0).any() or not np.isfinite(demand).all() or (demand<0).any():
            raise ValueError("Finite nonnegative drivers required; missing values cannot become zero")
        if any(b!=a+timedelta(days=1) for a,b in zip(dates,dates[1:])):raise ValueError("Consecutive native daily support required")
        if (demand[:,~self.topology.terminal_allowed]>0).any():raise ValueError("Demand at ghost/nonlocal or unregistered terminal prohibited")
        boundary=None if boundary_water_m3 is None else np.ascontiguousarray(boundary_water_m3,dtype=np.float64)
        if boundary is not None and (boundary.shape!=(t,n,s,3) or not np.isfinite(boundary).all() or (boundary<0).any()):
            raise ValueError("Typed boundary must be finite nonnegative (T,N,S,3)")
        eq=max(1,int(self.edge_lag.max())+1);rq=self.return_lag+1
        shapes={"storage":(n,s,3),"edge_queue":(eq,n,s,3),"return_queue":(rq,n,s,3)}
        state={}
        for key,shape in shapes.items():
            state[key]=np.zeros(shape,np.float64) if initial_state is None else np.array(initial_state[key],dtype=np.float64,copy=True)
            if state[key].shape!=shape or not np.isfinite(state[key]).all() or (state[key]<0).any():raise ValueError("Invalid initial tagged state "+key)
        if initial_state is not None:
            if tuple(initial_state["source_labels"])!=self.source_labels or not np.array_equal(initial_state["node_ids"],self.topology.node_ids):raise ValueError("Initial state source/graph identity mismatch")
            if dates[0]!=date.fromisoformat(initial_state["last_date"])+timedelta(days=1):raise ValueError("Continuation date cannot reset at year boundary")
        if (state["storage"].sum(axis=(1,2))>self.storage_capacity+self.atol).any():raise ValueError("Initial storage exceeds registered capacity")
        arrays=dict(daily=np.zeros((t,len(BALANCE_FIELDS))),arrival=np.zeros((t,n)),withdrawal=np.zeros((t,n)),outflow=np.zeros((t,n)),
                    first_daily=np.zeros((t,s)),first_node=np.zeros((n,s)),repeat_node=np.zeros(n),unknown_node=np.zeros(n),export_node=np.zeros(n),node_max=np.zeros(n))
        ordinals=np.array([d.toordinal() for d in dates],np.int32)
        if self.backend=="native":
            dll=_native_library(self.runtime_dir)
            function=dll.solve_graph_water;function.restype=ctypes.c_int
            def pi(a):return a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
            def pd(a):return None if a is None else a.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
            # Tail stores immutable edge capacities, never tagged water.
            work=np.zeros(n*k+n,np.float64);work[n*k:]=self.edge_capacity
            location=np.array([-1,-1],np.int32)
            code=function(ctypes.c_int(t),ctypes.c_int(n),ctypes.c_int(s),ctypes.c_int(eq),ctypes.c_int(rq),ctypes.c_int(self.return_lag),
                pi(self.topology.order),pi(self.topology.downstream),pi(self.states),pi(self.edge_lag),pi(self.return_destination),
                pd(local),pd(boundary),pd(demand),pd(self.intake_capacity),pd(self.storage_capacity),pd(self.release),pd(self.return_fraction),pd(self.edge_loss),
                pi(ordinals),ctypes.c_double(self.atol),ctypes.c_double(self.rtol),pd(state["storage"]),pd(state["edge_queue"]),pd(state["return_queue"]),pd(work),
                pd(arrays["daily"]),pd(arrays["arrival"]),pd(arrays["withdrawal"]),pd(arrays["outflow"]),pd(arrays["first_daily"]),pd(arrays["first_node"]),
                pd(arrays["repeat_node"]),pd(arrays["unknown_node"]),pd(arrays["export_node"]),pd(arrays["node_max"]),pi(location))
            if code:raise ValueError(f"Graph solve rejected code={code}, day_index={location[0]}, node_index={location[1]} (102=capacity infeasible)")
        else:
            self._python(local,boundary,demand,ordinals,state,arrays)
        if not all(np.isfinite(a).all() for a in arrays.values()):raise ArithmeticError("Nonfinite solver output")
        daily=[dict(date=d.isoformat(),**{name:float(v) for name,v in zip(BALANCE_FIELDS,row)}) for d,row in zip(dates,arrays["daily"])]
        state.update(source_labels=self.source_labels,node_ids=self.topology.node_ids.copy(),last_date=dates[-1].isoformat())
        summary={"days":t,"nodes":n,"sources":s,"backend":self.backend,"wall_seconds":time.perf_counter()-started,
                 "evidence_level":"SCENARIO","independent_Q_validation":False,"actual_engineering_operations":False,
                 "terminal_registration_mode":self.topology.terminal_registration_mode,
                 "registered_terminal_nodes":int(self.topology.terminal_allowed.sum()),
                 "input_m3":float(arrays["daily"][:,1].sum()),"withdrawal_m3":float(arrays["daily"][:,3].sum()),
                 "first_delivery_m3":float(arrays["daily"][:,4].sum()),"repeat_withdrawal_m3":float(arrays["daily"][:,5].sum()),
                 "unknown_history_withdrawal_m3":float(arrays["daily"][:,6].sum()),"end_stock_m3":float(arrays["daily"][-1,2]),
                 "export_m3":float(arrays["daily"][:,8].sum()),"edge_loss_m3":float(arrays["daily"][:,9].sum()),
                 "consumptive_use_m3":float(arrays["daily"][:,7].sum()),"shortage_m3":float(arrays["daily"][:,19].sum()),
                 "max_node_residual_m3":float(arrays["node_max"].max()),
                 "max_water_residual_m3":float(np.abs(arrays["daily"][:,15]).max()),
                 "max_first_residual_m3":float(np.abs(arrays["daily"][:,16]).max())}
        return dict(dates=[d.isoformat() for d in dates],node_ids=self.topology.node_ids.copy(),source_labels=self.source_labels,
            daily_balance=daily,daily_node_arrival_before_withdraw=arrays["arrival"],daily_node_withdrawal=arrays["withdrawal"],
            daily_node_outflow=arrays["outflow"],daily_source_first=arrays["first_daily"],node_source_first=arrays["first_node"],
            node_repeat_withdrawal=arrays["repeat_node"],node_unknown_withdrawal=arrays["unknown_node"],node_export=arrays["export_node"],
            node_max_residual=arrays["node_max"],final_state=state,summary=summary)

    def _python(self,local,boundary,demand,ordinals,state,a):
        """Independent small-graph reference with explicit arrays and accounting."""
        storage=state["storage"];edge=state["edge_queue"];returns=state["return_queue"]
        for t,ordinal in enumerate(ordinals):
            start=storage.sum()+edge.sum()+returns.sum();startv=storage[:,:,0].sum()+edge[:,:,:,0].sum()+returns[:,:,:,0].sum()
            arriving=edge[ordinal%len(edge)].copy()+returns[ordinal%len(returns)]
            edge[ordinal%len(edge)]=0;returns[ordinal%len(returns)]=0
            fresh=0.;freshv=0.;take_total=0.;first=0.;repeat=0.;unknown=0.;cons=0.;export=0.;loss=0.;exportv=0.;lossv=0.;ret_total=0.;shortage=0.;maxnr=0.
            for i in self.topology.order:
                opening=storage[i].sum();arr=arriving[i].sum();added=np.zeros_like(storage[i])
                for s,st in enumerate(self.states):added[s,st]+=local[t,i,s]
                if boundary is not None:added+=boundary[t,i]
                fresh+=added.sum();freshv+=added[:,0].sum()
                available=storage[i]+arriving[i]+added;volume=available.sum();a["arrival"][t,i]=volume
                take=min(demand[t,i],self.intake_capacity[i],volume);parts=available*(take/volume if volume>0 else 0)
                remain=available-parts;remaining=remain.sum();first+=parts[:,0].sum();repeat+=parts[:,1].sum();unknown+=parts[:,2].sum()
                a["first_daily"][t]+=parts[:,0];a["first_node"][i]+=parts[:,0];a["repeat_node"][i]+=parts[:,1].sum();a["unknown_node"][i]+=parts[:,2].sum()
                take_total+=take;shortage+=demand[t,i]-take;a["withdrawal"][t,i]=take
                returned=parts*self.return_fraction[i];returned[:,1]+=returned[:,0];returned[:,0]=0
                returns[(ordinal+self.return_lag)%len(returns),self.return_destination[i]]+=returned
                ret_total+=returned.sum();cons+=take-returned.sum()
                wanted=max(remaining*self.release[i],remaining-self.storage_capacity[i]);send=min(max(0,wanted),self.edge_capacity[i])
                if remaining-send>self.storage_capacity[i]+self.atol+self.rtol*max(1,remaining):raise ValueError("Capacity infeasible")
                sent=remain*(send/remaining if remaining>0 else 0);storage[i]=remain-sent
                lost=sent*self.edge_loss[i];delivered=sent-lost;loss+=lost.sum();lossv+=lost[:,0].sum();j=self.topology.downstream[i]
                if j<0:export+=delivered.sum();exportv+=delivered[:,0].sum();a["export_node"][i]+=delivered.sum()
                elif self.edge_lag[i]==0:arriving[j]+=delivered
                else:edge[(ordinal+self.edge_lag[i])%len(edge),j]+=delivered
                a["outflow"][t,i]=send;nr=opening+arr+added.sum()-take-send-storage[i].sum()
                a["node_max"][i]=max(a["node_max"][i],abs(nr));maxnr=max(maxnr,abs(nr))
                if abs(nr)>self.atol+self.rtol*max(1,volume):raise ArithmeticError("Node balance failed")
            end=storage.sum()+edge.sum()+returns.sum();endv=storage[:,:,0].sum()+edge[:,:,:,0].sum()+returns[:,:,:,0].sum()
            wr=start+fresh-end-cons-export-loss;fr=startv+freshv-endv-first-exportv-lossv
            a["daily"][t]=[start,fresh,end,take_total,first,repeat,unknown,cons,export,loss,startv,freshv,endv,exportv,lossv,wr,fr,ret_total,maxnr,shortage]
            if abs(wr)>self.atol+self.rtol*max(1,start+fresh) or abs(fr)>self.atol+self.rtol*max(1,startv+freshv):raise ArithmeticError("Global/first balance failed")


def save_graph_result(result,directory,save_daily_node_arrays=True):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    with (directory/"DAILY_BALANCE.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["date",*BALANCE_FIELDS]);writer.writeheader();writer.writerows(result["daily_balance"])
    (directory/"SUMMARY.json").write_text(json.dumps(result["summary"],ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    small={name:result[name] for name in ["node_ids","daily_source_first","node_source_first","node_repeat_withdrawal","node_unknown_withdrawal","node_export","node_max_residual"]}
    small["source_labels"]=np.asarray(result["source_labels"]);small["dates"]=np.asarray(result["dates"])
    if save_daily_node_arrays:
        small.update({name:result[name] for name in ["daily_node_arrival_before_withdraw","daily_node_withdrawal","daily_node_outflow"]})
    np.savez_compressed(directory/"GRAPH_OUTPUTS.npz",**small)
    state=result["final_state"]
    np.savez_compressed(directory/"FINAL_STATE.npz",storage=state["storage"],edge_queue=state["edge_queue"],return_queue=state["return_queue"],
                        node_ids=state["node_ids"],source_labels=np.asarray(state["source_labels"]),last_date=np.asarray(state["last_date"]))
