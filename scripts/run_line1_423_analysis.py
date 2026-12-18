"""Replay the five tables from synthetic trajectories and treatment coefficients."""
from pathlib import Path
import math
import sys, os, json, ast, itertools, hashlib, re, argparse, shutil
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[1]
import numpy as np
import pandas as pd
REPO=ROOT
DATA=ROOT/'data'
TABLES=[DATA/(n+'.csv') for n in ['stress_sensor_grid_512', 'stress_missing_and_switching', 'metering_five_field_template', 'breakeven_cost_frontier', 'audit_20270131_priority']]
def table(i,rows):
    expected=csv(TABLES[i-1])
    frame=pd.DataFrame(rows)
    pd.testing.assert_frame_equal(frame,expected,check_dtype=False,rtol=1e-9,atol=1e-6)
    print(TABLES[i-1].name,len(frame),'PASS')
STATUS='NOT_ESTIMABLE'
GATE='2027-01-31'
SEED=20261217
DATES=np.arange('2015-01-01','2026-01-01',dtype='datetime64[D]')
WIN={'modern':slice(2192,None),'natural':slice(None)}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False,default=lambda x:x.item())+'\n',encoding='utf8')
def csv(p): return pd.read_csv(p,float_precision='round_trip',encoding='utf-8-sig')
def model():
    g=csv(DATA/'grid_512.csv')
    z=np.load(DATA/'synthetic_2024.npz')
    np.testing.assert_array_equal(z['index'],np.flatnonzero(g.C2))
    np.testing.assert_array_equal(g.C1,g.C0 & g.D20 & g.D22 & g.D24)
    np.testing.assert_array_equal(g.C2,g.C1 & g.ET & g.D15 & g.D13)
    values={w:g[w+'_m3'].to_numpy() for w in WIN}
    checks=g
    report={}
    rows1,rows2=[],[]
    for grid,n in [('baseline',128),('extended',512)]:
        out=report[grid]={}
        for level in ('C0','C1','C2'):
            j=np.flatnonzero(checks[level][:n])
            out[level]={'count':len(j)}
            for window,x in values.items():
                v=x[j]
                stats=dict(lower_m3=v.min(),upper_m3=v.max(),width_m3=np.ptp(v),reduction_from_C0_pct=100*(1-np.ptp(v)/np.ptp(x[:n])))
                out[level][window]=stats
                rows1.append(dict(grid=grid,test=level,window=window,n_candidates=len(j),**stats))
        print(grid,[out[l]['count'] for l in ['C0','C1','C2']],flush=True)
        if grid=='baseline':
            for w,expect in [('modern',(3.543750,3.921750,378.,86.21)),('natural',(7.530732,8.476722,945.99,84.39))]:
                m=out['C2'][w]
                assert (round(m['lower_m3']/1e9,6),round(m['upper_m3']/1e9,6),round(m['width_m3']/1e6,3),round(m['reduction_from_C0_pct'],2))==expect
        arrivals=z['arrivals'][:len(j)]
        flow=z['flow'][:len(j)]
        obs=np.array([x[j] for x in values.values()])
        if grid=='baseline':
            out['C3']=verify_voi(arrivals,flow,obs,z['opening'][:32])
            for design in ('BRANCH_MONTHLY_METER','INDEPENDENT_DAILY_Q'):
                for w,d in out['C3'][design].items():
                    rows1.append(dict(grid=grid,test=design,window='modern' if w=='opening_unknown_share' else w,
                                     metric='opening_unknown_share' if w=='opening_unknown_share' else 'first_delivery',
                                     width_unit='percentage points' if w=='opening_unknown_share' else 'm3',
                                     n_candidates=len(j),tolerance_pct=2 if design.startswith('BRANCH') else 10,**d))
        sensors(grid,arrivals,obs,rows1,rows2,out)
    table(1,rows1)
    table(2,rows2)
    return report


MONTHS=DATES[DATES.astype('datetime64[Y]')==np.datetime64('2024')].astype('datetime64[M]').astype(int)%12
def monthly(a): return np.stack([a[:,MONTHS==k].sum(axis=1) for k in range(12)],axis=1)
def verify_voi(a,q,obs,opening):
    ref=csv(DATA/'voi.csv')
    result={}
    errors=[]
    for name,y,e,floor in [('BRANCH_MONTHLY_METER',monthly(a),.02,1e5),('INDEPENDENT_DAILY_Q',q,.1,5)]:
        keep=matches(y,e,floor)
        result[name]={}
        for w,x in zip(['modern','natural','opening_unknown_share'],[*obs,opening]):
            metric='opening_unknown_share' if w=='opening_unknown_share' else 'first_delivery'
            v=ref[(ref.design==name)&(ref.window.str.startswith('2015' if w=='natural' else '2021'))&(ref.metric==metric)].iloc[0]
            post=np.array([np.ptp(x[k]) for k in keep])
            d=dict(prior_width=np.ptp(x),mean_posterior_width=post.mean(),avg_reduction_pct=(100*(1-post/np.ptp(x))).mean())
            errors.extend(abs(z-v[k]) for k,z in d.items())
            result[name][w]=d
    result['max_abs_diff']=max(errors)
    assert max(errors)<=1e-6,errors
    return result

def matches(y,e,floor):
    return (abs(y[:,None,:]-y[None,:,:])<=np.maximum(e*abs(y[:,None,:]),floor)).all(axis=2)
def stress(m,x,keep,tol,noise=None):
    """One row per truth and draw. Empty sets are excluded from width means."""
    readings=m if noise is None else (m[None,:,:]*(1+noise)).reshape(-1,12)
    truth=np.arange(len(readings))%len(m)
    fits=np.ones((len(readings),len(m)),bool)
    for k in np.flatnonzero(keep):
        y=readings[:,k,None]
        fits &= abs(m[:,k]-y)<=np.maximum(.01*tol*abs(y),1e5)
    ok=fits.any(axis=1)
    info=dict(draws_per_truth=len(ok)//len(m),trials=len(ok),feasible_trials=ok.sum(),
              truth_exclusion_pct=100*(~fits[np.arange(len(ok)),truth]).mean(),empty_pct=100*(~ok).mean(),
              feasible_candidates_mean=fits.sum(axis=1).mean())
    post=fits[ok]
    for w,v in zip(WIN,x):
        prior=np.ptp(v)
        width=(np.where(post,v,-np.inf).max(axis=1)-np.where(post,v,np.inf).min(axis=1)).mean() if len(post) else None
        retention=None if width is None else min(100.,width/prior*100)
        info[w+'_posterior_m3']=width
        info[w+'_width_retained_pct']=retention
        info[w+'_reduction_pct']=None if width is None else 100-retention
    return info

def switching(a,days,fraction):
    """Pair each interrupted day with one later day in its own calendar month."""
    delta=np.zeros_like(a)
    for mo in range(12):
        j=np.flatnonzero(MONTHS==mo)
        lost=a[:,j[:days]]*fraction
        delta[:,j[:days]]=-lost
        delta[:,j[days:2*days]]=lost
    actual=a+delta
    net_delta=np.array([[math.fsum(v[MONTHS==k]) for k in range(12)] for v in delta])
    assert (net_delta==0).all() and (actual>=0).all()
    mismatch=abs(monthly(actual)-monthly(a))
    assert mismatch.max()<1e-6
    daily=abs(actual-a)>.02*a
    net=mismatch>np.maximum(.02*monthly(a),1e5)
    events=delta<0
    d=dict(days_per_month=days,interruption_pct=fraction*100,monthly_net_difference_m3=abs(net_delta).max(),
           monthly_detection_pct=100*net.mean(),daily_detection_pct=100*daily[events].mean(),
           gross_two_way_million_m3=abs(delta).sum(axis=1).mean()/1e6,
           shifted_one_way_million_m3=np.maximum(-delta,0).sum(axis=1).mean()/1e6)
    for pct in (95,90):
        gap=np.maximum(a*(pct/100)-actual,0)
        count=(gap>0).sum(axis=1)
        assert (count==days*12).all()
        d[f'breach_{pct}_days']=count.mean()
        d[f'deficit_{pct}_million_m3']=gap.sum(axis=1).mean()/1e6
    assert d['daily_detection_pct']==100 and d['monthly_detection_pct']==0
    return d

def sensors(grid,a,x,t1,t2,out):
    m=monthly(a)
    n=len(a)
    rng=np.random.default_rng(SEED)
    unit=rng.uniform(-1,1,(100,n,12))
    base=dict(grid=grid,n_candidates=n)
    full=np.ones(12,bool)
    out['exact']={}
    out['noise']={}
    for tol in (.5,1,2,3,4,5,8,10):
        row=stress(m,x,full,tol)
        out['exact'][str(tol)]=row
        t1.append(dict(base,test='exact',tolerance_pct=tol,**row))
    for size in (2,5):
        for kind,z in [('uniform',unit*size/100),('positive_bias',np.full((1,n,12),size/100))]:
            for tol in (2,5):
                row=stress(m,x,full,tol,z)
                out['noise'][f'{kind}_{size}_tol_{tol}']=row
                t1.append(dict(base,test=kind,noise_pct=size,tolerance_pct=tol,**row))
    out['missing']=[]
    for k in (0,1,2,3,6):
        for tol in (2,5):
            for test,z in [('exact',None)]+([('uniform_5pct',unit*.05)] if k==3 else []):
                group=[]
                for j in range(13-k if k else 1):
                    keep=full.copy()
                    keep[j:j+k]=False
                    row=stress(m,x,keep,tol,z)
                    group.append(row)
                    t2.append(dict(base,test=test,missing_months=k,first_month=j+1 if k else None,last_month=j+k if k else None,
                                   tolerance_pct=tol,**row))
                record=dict(k=k,tolerance_pct=tol,test=test,windows=len(group))
                for key in ('modern_reduction_pct','natural_reduction_pct','empty_pct','truth_exclusion_pct'):
                    vals=[g[key] for g in group if g[key] is not None]
                    record[key]=dict(mean=np.mean(vals),min=min(vals),max=max(vals)) if vals else None
                out['missing'].append(record)
    out['switching']=[]
    for days,f in itertools.product([1,2,4,6,10],[.25,.5,1]):
        row=switching(a,days,f)
        out['switching'].append(row)
        t2.append(dict(base,test='paired_switch',**row))


FIELDS=[
('M01','取水许可','Withdrawal permit','水行政主管部门、取水户','许可水源及取水口，许可上限与表计实取分列','许可有效期及变更日，实取按日汇总至许可年度','逐证核上限，实取按检定误差复核，缺证不判合规','许可变更、跨期、共用取水口','可见部分取水口月值，完整对应关系待核','许可证号、变更单、取水口表号及实取台账'),
('M02','支路输送','Branch conveyance','调度中心、支路运营方','支路交接断面，正向与反向累计量分记','保留短时原始读数、切换起止时刻及日结，按月净额对账','拟用月差限 max(2%×读数绝对值, 10万m³)，日偏差超2%复核，均待检定','反送、停运、补送、在途量、管损','缺同口径连续双向记录','支路编号、双向表底、检定证及调度日志'),
('M03','水厂进水','Plant inflow','水厂生产部门','各水源进厂总表，混合点上游','逐时记录，按日结算并按输水时滞对齐','按进出表检定误差和在途变化核算，缺参数暂缓','多源混合、调蓄、排空、跨日到达','厂级逐源进水待核','厂站与水源编码、进水表底、池容变化及混水记录'),
('M04','出厂供水','Treated water supplied','水厂、供水调度部门','合格清水出厂总表，扣厂内自用','按日汇总合格出水，月末封账并关联水质批次','按检定误差核厂内水量平衡，不合格批次另列','反冲洗、厂内自用、清水池变动','有集团供水汇总，分厂合格量待核','出厂表号、检定证、水质批次及自用水单'),
('M05','售水','Billed water','营销计量及财务部门','结算用户表，同一服务区分开批发与零售','保留抄表起讫、账期及冲销日，另汇自然月','依用户表检定及结算规则逐户核差，未对齐不推损耗率','漏损、未计费授权用水、估抄、冲销、跨期','有主城区年售水当量，逐户账期未核','脱敏户号、表号、账期、抄表量与更正凭据')]
def template():
    cols='field_code field_name_zh field_name_en custodian hydraulic_section_boundary frequency_and_timestamp_rule allowed_tolerance_and_check reconciliation_gap_items current_public_status unseal_20270131_interface'.split()
    rows=[dict(zip(cols,row,strict=True)) for row in FIELDS]
    for row in rows: row[cols[5]]+='（北京时间，保留原时区，左闭右开）'
    table(3,rows)

def costs():
    sys.path.insert(0,str(REPO))
    from src.paired_value_added import paired_value_added,TreatmentResponse,ProductCosts
    study=load(REPO/'data/study_support.json')
    q=study['main_city_saleable_output_m3']
    assert q==study['main_city_saleable_output_m3']==550096700
    assert (study['open_finance_tier_1_qualified'],study['open_finance_tier_items'],study['unseal_review_date'])==(0,27,GATE)
    util=csv(REPO/'data/utility_valuation.csv').set_index('metric')
    assert util.statutory_cc_status.eq(STATUS).all()
    stress_ref=csv(REPO/'data/stress_matrix.csv')
    np.testing.assert_allclose(stress_ref.switched_m3,q*stress_ref.delta_backup_share_of_total_output,rtol=0,atol=.001)
    tr=TreatmentResponse((.25,.6,.95),(158.58,146.24,128.51),(16.75,14.55,8.86))
    e0,p0=tr.electricity_kwh_per_kt[-1],tr.coagulant_kg_per_kt[-1]
    ce,cp=.15,.03
    lo,hi=util.loc['signed_equal_output_net',['low','high']]
    result={}
    frontier,priority=[],[]
    grid=[0,.25,.5,.75,1]
    for name,i,shift in [('PRIMARY60',1,.35),('PRIMARY25',0,.70)]:
        de=tr.electricity_kwh_per_kt[i]-e0
        dc=tr.coagulant_kg_per_kt[i]-p0
        a,b=ce*de/e0,cp*dc/p0
        parts=np.array([.1*shift,.5*a,.5*b])*q/1e4
        shares=parts/parts.sum()*100
        sens=[.01*shift*q/1e4,ce*.5*q/e0/1e4,cp*.5*q/p0/1e4]
        base=-(a+b)*.5/shift
        corners={f'E{E}_P{P}':-(a*E+b*P)/shift for E,P in itertools.product([.25,.75],repeat=2)}
        result[name]=dict(shift=shift,switched_m3=round(q*shift),delta_e=de,delta_c=dc,electricity_pct=100*de/e0,pac_pct=100*dc/p0,
            B_star=base,B_star_corners=corners,unit_E=a,unit_P=b,base_delta_cny=-base*shift*q,
            contributions_wan=parts.tolist(),shares_pct=shares.tolist(),sensitivity_wan=dict(zip(['per_001_CNY_m3','per_kWh_kt','per_kg_kt'],sens)))
        if i==1:
            assert abs(parts.sum()*1e4-(hi-lo))<.01
            assert np.round(shares,2).tolist()==[63.66,18.82,17.52]
        for rank,k in enumerate(np.argsort(-parts),1):
            factor=['B','E','P'][k]
            entry=dict(unseal_review_gate=GATE,case=name,rank=rank,field=['F10','F11','F11'][k],factor=factor,
                voucher=['同年同交付断面两水源原水合同、结算单及分源计量','分厂分工序电表、电价及电费发票、合格出水量','混凝剂采购发票、有效成分、领用记录及药剂总账'][k],
                range_basis='published' if i else 'same exposure bounds, hypothetical',low=[-.05,.25,.25][k],high=[.05,.75,.75][k],
                range_wan_per_year=parts[k],share_pct=shares[k],unit_step=['0.01 CNY/switched m3','1 kWh/kt','1 kg/kt'][k],
                base_sensitivity_wan_per_year=sens[k],factor_star_other_shares_half_B_zero=[base,-.5*b/a,-.5*a/b][k],
                factor_star_other_shares_half_B_minus_005=[base,(.05*shift-.5*b)/a,(.05*shift-.5*a)/b][k],
                B_star_low_exposures=corners['E0.25_P0.25'],B_star_mid=base,B_star_high_exposures=corners['E0.75_P0.75'],
                sign_rule='固定其余参数，高于临界值为正，低于临界值为负。排除负值需联合下界不低于零',
                tier1_qualified='0 of 27',formal_statutory_cc=STATUS)
            priority.append(entry)
        for me,mp in [(1,1),(1,1.5),(1,2),(1.5,1.5),(2,2)]:
            u,v=a*me,b*mp
            for E,P,B in itertools.product(grid,grid,[-.05,0,.05]):
                net=u*E+v*P+shift*B
                bs=-(u*E+v*P)/shift
                es=-(v*P+shift*B)/u
                ps=-(u*E+shift*B)/v
                # Critical realized physical increments, holding the other realized increment fixed.
                es_phys=es*de*me/E if E else None
                ps_phys=ps*dc*mp/P if P else None
                assert max(abs(u*E+v*P+shift*bs),abs(u*es+v*P+shift*B),abs(u*E+v*ps+shift*B))<1e-14
                if E: assert abs(ce*E*es_phys/e0+v*P+shift*B)<1e-14
                if P: assert abs(cp*P*ps_phys/p0+u*E+shift*B)<1e-14
                frontier.append(dict(case=name,Q_m3=q,shift=shift,switched_m3=round(q*shift),electricity_multiplier=me,PAC_multiplier=mp,
                    E=E,P=P,B_CNY_switched_m3=B,delta_e_kWh_kt=de*me,delta_c_kg_kt=dc*mp,delta_IC_CNY_year=q*net,
                    B_star_CNY_switched_m3=bs,E_star=es,P_star=ps,E_star_in_unit_interval=0<=es<=1,P_star_in_unit_interval=0<=ps<=1,
                    delta_e_star_kWh_kt=es_phys,delta_c_star_kg_kt=ps_phys,
                    delta_e_status='unique' if E else ('any' if abs(net)<1e-14 else 'none'),
                    delta_c_status='unique' if P else ('any' if abs(net)<1e-14 else 'none'),formal_statutory_cc=STATUS))
    table(4,frontier)
    table(5,priority)
    return result

if __name__=='__main__':
    model()
    template()
    costs()
