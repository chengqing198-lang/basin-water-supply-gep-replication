"""Recompute published quantities from annual/window summaries and unit allocations."""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def rows(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close(value, target, tolerance, label):
    check(math.isclose(value, target, rel_tol=0, abs_tol=tolerance),
          f"{label}: computed {value}, expected {target} (tolerance {tolerance})")


def water():
    cases = rows("ledger_windows")
    audit = json.loads((DATA / "ledger_audit.json").read_text(encoding="utf-8"))
    days = sum(int(row["days"]) for row in cases)
    check(len(cases) == 30 and days == 87660, "scenario-window coverage")
    for row in cases:
        def total(*fields):
            return math.fsum(float(row[field]) for field in fields)

        close(total("start_stock_m3", "input_m3"),
              total("end_stock_m3", "loss_consumption_m3", "export_m3"), 0.001, "physical balance")
        close(total("start_virgin_stock_m3", "input_m3"),
              total("end_virgin_stock_m3", "first_intake_m3", "pre_delivery_loss_m3",
                    "not_crossed_export_m3"), 0.001, "first-crossing balance")
        close(total("all_intake_m3"), total("first_intake_m3", "repeat_intake_m3",
              "unknown_history_intake_m3"), 0.001, "intake history")
        close(total("user_use_m3", "shortage_m3"), total("demand_m3"), 0.001, "terminal demand")
    for level, column in [("global", "global"), ("first_crossing", "first"), ("node", "node")]:
        reported = audit["daily_maxima"][level]
        worst = max(float(r[f"max_{column}_absolute_daily_residual_m3"]) for r in cases)
        close(worst, reported["max_absolute_residual_m3"], 1e-12, level)
        check(0 <= reported["max_tolerance_utilization"] <= 1, level)
    index = {(r["window"], r["scenario"]): r for r in cases}
    contrasts = rows("counterfactuals")
    check(len(index) == 30 and len(contrasts) == 20, "contrast coverage")
    for row in contrasts:
        metric = row["metric"]
        value = float(index[row["window"], row["arm"]][metric])
        if row["reference"]:
            value -= float(index[row["window"], row["reference"]][metric])
        tolerance = 0 if row["unit"] == "days" else 0.005
        close(value, float(row["reported_value"]), tolerance, row["contrast"])
    return days


def bounds():
    members = rows("ensemble")
    check(len({(r["candidate_id"], r["branch"]) for r in members}) == 256, "ensemble size")
    intervals = [r for r in rows("bounds") if r["metric"] == "first_delivery"]
    check(len(intervals) == 6, "first-delivery intervals")
    widths = {}
    for r in intervals:
        valid = [float(m[r["window"] + "_first_delivery"]) for m in members
                 if m["branch"] == "base" and m[r["level"]] == "True"]
        check(len(valid) == int(r["n_support"]), "admitted members")
        close(min(valid), float(r["lb"]), 0.001, "lower bound")
        close(max(valid), float(r["ub"]), 0.001, "upper bound")
        widths[r["window"], r["level"]] = max(valid) - min(valid)
    for window, expected in [("2015–2025", 84.39), ("2021–2025", 86.21)]:
        reduction = 100 * (1 - widths[window, "C2"] / widths[window, "C0"])
        close(reduction, expected, 0.005, "C2 reduction")
    for r in rows("voi"):
        if r["metric"] == "first_delivery":
            prior = widths[r["window"], "C2"]
            close(prior, float(r["prior_width"]), 0.001, "C3 prior width")
            close(100 * (1 - float(r["mean_posterior_width"]) / prior),
                  float(r["avg_reduction_pct"]), 0.00001, "synthetic information gain")


def spatial():
    units = [r for r in rows("spatial_units") if r["scope"] == "S01_PRIMARY"]
    check(len({r["unit_id"] for r in units}) == len(units) == 148, "spatial coverage")
    shares = [float(r["base_total_share"]) for r in units]
    check(all(s >= 0 for s in shares) and sum(s > 0 for s in shares) == 28, "active units")
    close(sum(shares), 1, 1e-9, "unit-share closure")
    hhi = sum(s * s for s in shares)
    close(hhi, 0.252829, 0.0000005, "unit HHI")
    close(sum(sorted(shares, reverse=True)[:3]) * 100, 81.03, 0.005, "top three units")
    for field, active, count, target in [
        ("county_code", 18, 49, 0.253063),
        ("prefecture_code", 6, 11, 0.445799),
        ("province_code", 3, 4, 0.515825),
    ]:
        grouped = defaultdict(float)
        for r, share in zip(units, shares):
            if r[field] not in ("", "UNRESOLVED"):
                grouped[r[field]] += share
        check(len(grouped) == count and sum(s > 0 for s in grouped.values()) == active, field)
        resolved = sum(grouped.values())
        close(sum((s / resolved) ** 2 for s in grouped.values()), target, 0.0000005, field)
    by_province = defaultdict(float)
    for r, share in zip(units, shares):
        by_province[r["province_code"]] += share
    external = 100 * sum(v for k, v in by_province.items() if k and k != "330000")
    close(external, 59.21, 0.005, "outside Zhejiang")
    close(by_province["340000"] * 100, 59.11, 0.005, "Anhui")
    return round(hhi, 6), round(external, 2)


def finance():
    values = {r["metric"]: r for r in rows("utility_valuation")}
    base = float(values["equal_output_base"]["low"])
    ratios = [float(values["headline_va"][side]) / base for side in ("low", "high")]
    for value, target in zip(ratios, (42.94, 57.96)):
        close(value, target, 0.005, "headline value added / equal-output benefit")
    support = json.loads((DATA / "study_support.json").read_text(encoding="utf-8"))
    output = support["main_city_saleable_output_m3"]
    stress = rows("stress_matrix")
    check(len(stress) == 7, "stress grid")
    for r in stress:
        cost = sum(float(r[k]) for k in ("electricity_increment_yuan", "pac_increment_yuan",
                                         "raw_water_premium_yuan"))
        close(cost, float(r["incremental_opex_and_raw_yuan_year"]), 0.01, "annual cost shock")
        close(cost / output, float(r["delta_unit_cost_cny_per_sold_m3"]), 1e-9, "unit cost shock")
    return [round(v, 2) for v in ratios]


EXPECTED={
    "accounts.csv": "e011f865f2c3576d3de5f5bd4a3d92b13eda508b91b2ca49c5506acacb47cdf6",
    "audit_20270131_priority.csv": "b40b288172ecec3a278c9a9f53c8beb20b59e9ca5cabd80e3d2ee3b376a8ff70",
    "bounds.csv": "5443a6f49f5fa5f8efc676b17a3c40e1c2e4a80a9ba0765d6a5b90c40166c8ad",
    "breakeven_cost_frontier.csv": "f165987d241064881866807e30198964eada4f00909282d5ef806589efddf911",
    "bulletins.csv": "f2e5ea6e5bd21374e4b9fb22913f709302fd26b623bd9ce1ed59bfeb5cc42a80",
    "counterfactuals.csv": "5113ac7e107697c015a17e4e0ea3e95975461215844add467fbfbe068a488e1e",
    "donor_holdouts.csv": "72f76d25bb7d799180610c6ce078bfdc41e5e574c4cf3fc80d614830e519aad3",
    "donor_stations.csv": "5c3515b4ab53824e9e05d8bf1e42cbbdf5ee0f8fd448c8c7afa287314e05c7c2",
    "ensemble.csv": "71ee9d11d228b9e6f058dd32011dcba21e879a482c000414b22a7bf2b90b648c",
    "evidence.csv": "22a104cb98fd689a7ca790b695769d74843bd22eb51c7099606348e52dd578ac",
    "financial_sources.csv": "6610fc33c30336c2325ed5d2df78ab64d3fae1b4ead440818d22201990b1e3e5",
    "grid_512.csv": "55619e48b1e789064f88b0ccd7d63fb0e05a2fe4e59b297cfcfeb2511be8d2f5",
    "ledger_audit.json": "c3db25327898489e3aea42a0cae8a53fbb4927924920789763b72327e91c0357",
    "ledger_windows.csv": "c2762523c49070f49e8ffb96eed731d4b6b8ec9de638e86b288a448e9e0e1246",
    "map_plot.geojson": "56f9e3bc5a6fcd43ef8a9e7b61c0575c264566df21ff18b460a24f23a7dcd974",
    "mechanism_weights.csv": "b7592e29c7ebd3f5cc050698b466fc598f7268f7a88c32497fe9144f6e60cca7",
    "metering_five_field_template.csv": "774632cdeaea5ca94e609735257fad4292291b0edb89c310574671a7fc769da3",
    "proxy_comparisons.csv": "4ad560b005b857227f3b09bd9d304ea24b14ae45abf623e71de7ff98d97c9ded",
    "spatial_units.csv": "20b675213e8053c152a335fdd6b522a283b87f4cba2e7b9c78f4c7c938dae0b8",
    "stress_matrix.csv": "7e5209cee5c22b4bf9c78bd57fd1b4860d4594395aed373199ebf99c7912845f",
    "stress_missing_and_switching.csv": "963db586991e6355b41cd6dc5150b8d090b4d871f7006faf2b99bda10c19f30e",
    "stress_sensor_grid_512.csv": "d191b07cd25ba89497eb198f9f6cf5bd53a868ffd7b05159c276528f6badec0b",
    "study_support.json": "156df22aa9e78e5592ea300ccae5aeecbc64e8226e08ee5d568459095795750b",
    "synthetic_2024.npz": "ce986472aacfec22260fc03f9d892290d4e37466be9f8895428820fde7964dfd",
    "transfer.json": "49a8345ceba99703b96b4f8f44f203c24437d9ac2f929355860c88a1c0007dd2",
    "utility_valuation.csv": "ab13fd67d23d7e6b03996b69ff138e65d60d2f94fddab23824e197f3d3c989e4",
    "voi.csv": "b73e1c6285c161859c87c1e6171582ebef444618b43290db28240dc905d1e52c"
}

import argparse
import hashlib
import numpy as np
import pandas as pd
import run_line1_423_analysis as replay

def require(x, y, label, tol=.005):
    np.testing.assert_allclose(x,y,rtol=0,atol=tol,err_msg=label)

def frame(name):
    return pd.DataFrame(rows(name))

def verify():
    water()
    bounds()
    spatial()
    finance()
    cases=frame('ledger_windows')
    for w,n,v in [('modern',27390,[4725000000,4725000000,4701367961.49,23632038.51,1826]),
                  ('natural',60270,[10395000000,10197719860.48,10340448904.11,54551095.89,4018])]:
        c=cases[cases.window==w]
        check(len(c.drop(columns="scenario").drop_duplicates())==13,"unique window summaries")
        check(c.days.astype(int).sum()==n,w)
        row=c[c.scenario=='M0_BASE'].iloc[0]
        require(row[['all_intake_m3','first_intake_m3','user_use_m3','shortage_m3','shortage_days']].astype(float),v,w)
        if w=='modern':
            require(100*float(row.all_intake_m3)/float(row.reservoir_inflow_m3),10.36,'withdrawal')
    ens=frame('ensemble')
    check(ens.branch.value_counts().to_dict()==dict(base=128,seasonal=32,shift=32,control=32,control_shift=32),'branch counts')
    bb=frame('bounds').query("metric!='formal_CC'")
    require(bb.ub.astype(float)-bb.lb.astype(float),bb.width.astype(float),'all widths',.0001)
    h=bb[(bb.level=='C2') & bb.window.str.startswith('2015')].set_index('metric')
    require(h.loc[['structure_shifted_shortage_volume','structure_shifted_shortage_days'],['lb','ub']].astype(float),[[-1760366.99,0],[0,281]],'engineering')
    v=frame('voi').query("metric!='formal_CC'")
    for x in v.itertuples():
        if float(x.prior_width)==0:
            check(x.avg_reduction_pct=='NA','zero-width NA')
        else:
            require(100*(1-float(x.mean_posterior_width)/float(x.prior_width)),float(x.avg_reduction_pct),x.metric,1e-6)
    u=v[(v.metric=='unknown_intake_share') & v.window.str.startswith('2015')]
    require(u.prior_width.astype(float),1.9126,'prior pp',.00005)
    require(u.avg_reduction_pct.astype(float),[6.76,39.35,45.74],'intake share')
    z=np.load(DATA/'synthetic_2024.npz')
    m=replay.matches(replay.monthly(z['arrivals'][:32]),.02,1e5)
    q=replay.matches(z['flow'][:32],.1,5)
    x=z['unknown'][:32]
    require([100*(1-np.mean([np.ptp(x[i]) for i in mask])/np.ptp(x)) for mask in [m,q,m&q]],u.avg_reduction_pct.astype(float),'synthetic intake',1e-6)
    t=frame('donor_holdouts')
    check(len(t)==10 and (t.passes_screen=='False').all() and t.kge_n_finite_basin_seed.astype(int).sum()==442,'donors')
    check((t[['kge_mean','nse_mean']].astype(float)<.5).all().all(),'efficiencies')
    for split,kge,nse,lo,hi in [('time_holdout',.438,.476,48.71,63.65),('space_holdout',.278,.301,95.61,319.20)]:
        a=t[t.split==split].set_index('model').astype({'abs_q95_error_mean':float})
        require(a.loc['M2',['kge_mean','nse_mean']].astype(float),[kge,nse],'M2 KGE/NSE',.0005)
        require([a.abs_q95_error_mean.min(),a.abs_q95_error_mean.max()],[lo,hi],'Q95')
    require(float(t[(t.split=='time_holdout')&(t.model=='M2')].iloc[0].abs_q95_error_mean),48.71,'M2 Q95')
    check(frame('donor_stations').usgs_site_no.nunique()==34,'stations')
    a=json.loads((DATA/'transfer.json').read_text(encoding='utf8'))['monthly_comparisons']['M2_pub_mm']
    require([a[k]['mean_monthly_bias_mm'] for k in ('P_ERA5_minus_ET_PML','frozen_M0')],[-12.21,-4.26],'transfer')
    a=frame('bulletins')
    check(len(a.drop_duplicates(['year','category_id']))==len(a)==66,'bulletins')
    check((a.audit_status=='NOT_VERIFIED').sum()==18 and (a.audit_status=='PRIMARY_ORIGINAL_READ').sum()==19,'inspection')
    check((a.loc[a.audit_status!='NOT_VERIFIED',['L2_direct','L3_direct','L4_direct']]=='NO').all().all(),'inspected only')
    check(len(rows('financial_sources'))==45,'link count')
    a=frame('spatial_units')
    for scope,target in [('S01_PRIMARY',59.21),('SIX_DOMAIN_UNION',17.92)]:
        g=a[a.scope==scope]
        shares=g.base_total_share.astype(float)
        require(shares.sum(),1,scope,1e-9)
        require(g[['flow_weighted_share','sed_weighted_share','wq_weighted_share']].astype(float).sum(axis=1),shares,'components',1e-9)
        require(100*shares[g.IS_OUT_OF_ZHEJIANG_PROVINCE=='True'].sum(),target,scope)
    g=a[a.scope=='S01_PRIMARY']
    area=g[g.owner_label=='S01_618']
    ha=area.area_km2.astype(float).groupby(area.province_code).sum()
    require(100*ha.loc[['340000','330000','360000']]/ha.sum(),[57.77,42.14,.09],'primary area shares')
    def gini(x):
        return np.abs(x[:,None]-x).sum()/(2*len(x)*sum(x))
    for key,hhi,ga,gt,cr in [
        ('unit_id',.252829,.857306,.973004,[40.14,61.17,81.03,87.39,91.79]),
        ('county_code',.253063,.779902,.919148,[40.14,61.17,81.07,87.47,91.88]),
        ('prefecture_code',.445799,.651274,.809786,[52.72,93.19,99.58,99.90,99.99]),
        ('province_code',.515825,.393446,.545085,[59.11,99.90,100,100])]:
        x=g.base_total_share.astype(float).groupby(g[key]).sum().drop(['','UNRESOLVED'],errors='ignore').sort_values(ascending=False).to_numpy()
        require([sum(x*x),gini(x[x>0]),gini(x)],[hhi,ga,gt],key,5.1e-7)
        require(100*x.cumsum()[:5],cr,'CR1–5')
    u=frame('utility_valuation').set_index('metric')
    require(u.loc[['gross_revenue','headline_va','grey_wedge','equal_output_base','signed_equal_output_net'],['low','high']].astype(float)/1e6,[[1261.0054]*2,[471.955,637.087],[562.525,962.320],[10.991]*2,[-4.131,26.114]],'utility',.0005)
    check((u.statutory_cc_status=='NOT_ESTIMABLE').all(),'qualification')
    require(frame('stress_matrix')[['surplus_erosion_pct_low','surplus_erosion_pct_high']].astype(float),[[1.31,1.34],[3.52,3.60],[4.10,4.20],[8.20,8.40],[8.20,8.40],[15.39,15.76],[26.16,26.80]],'erosion')
    pr=frame('audit_20270131_priority')
    require(pr.share_pct.astype(float)[:4],[63.66,18.82,17.52,69.37],'F10/F11')
    require(pr.B_star_mid.astype(float).iloc[[0,3]],[-.0571,-.0442],'B*',.00005)
    require(float(pr.B_star_low_exposures.iloc[0]),-.02854,'low exposure',.000005)
    t=replay.csv(DATA/'stress_sensor_grid_512.csv').query("grid=='extended'")
    for w,delta,pct in [('modern',567,81.82),('natural',1401.83,79.45)]:
        p=t[t.window==w]
        require(p.n_candidates,[512,128,128],w)
        require(p.width_m3.iloc[1:]/1e6,delta,w)
        require(p.reduction_from_C0_pct.iloc[1:],pct,w)
    exact=t[t.test=='exact']
    require(exact.modern_reduction_pct,[100,83.33,83.33,83.33,33.33,33.33,0,0],'modern narrowing')
    require(exact.natural_reduction_pct,[86.24,71.74,71.74,71.74,29.04,29.04,0,0],'natural narrowing')
    risk=t[t.test=='uniform']
    require(risk.empty_pct,[10.52,0,100,21.10],'conflicts')
    require(risk.truth_exclusion_pct,[10.92,0,100,24.94],'exclusions')
    require(risk.iloc[1][['modern_reduction_pct','natural_reduction_pct']].astype(float),[63.76,55.23],'noise-aware widths')
    require(t.query("test=='positive_bias' and noise_pct==5 and tolerance_pct==2")[['empty_pct','truth_exclusion_pct']].to_numpy(),[[50,100]],'silent failures')
    gaps=replay.csv(DATA/'stress_missing_and_switching.csv').query("grid=='extended'")
    require(gaps.query("test=='uniform_5pct' and tolerance_pct==5")[['empty_pct','truth_exclusion_pct']].mean(),[15.53,19.29],'three missing months')
    switches=gaps.query("test=='paired_switch'")
    require(switches.monthly_detection_pct,0,'monthly detection')
    require(switches.daily_detection_pct,100,'daily detection')
    require(switches.query("days_per_month==4 and interruption_pct==50").gross_two_way_million_m3,96.36,'gross reversals')
    require(switches.breach_90_days,[days*12 for days in [1,2,4,6,10] for _ in range(3)],'daily minimum')
    require(switches.breach_95_days,switches.breach_90_days,'both thresholds')
    require(u.loc['headline_va',['low','high']].astype(float)/float(u.loc['signed_equal_output_net','high']),[18.07,24.40],'upper scale')
    # Recalculate all five tables, including the conditional and unconditional risks.
    replay.model()
    replay.template()
    replay.costs()
    for name,digest in EXPECTED.items():
        raw=(DATA/name).read_bytes().replace(b'\r\n',b'\n') if name.endswith(('.csv','.json','.geojson')) else (DATA/name).read_bytes()
        check(hashlib.sha256(raw).hexdigest()==digest,'data integrity '+name)
    print('PASS: 87,660 scenario-days | 512 -> 128 -> 128 | 83.33 / 33.33% | 21.10 / 24.94% | 0 / 100% | B* and F10')

def mutations():
    global rows
    original=rows
    for file,i,key in [('donor_holdouts',7,'kge_mean'),('stress_matrix',6,'surplus_erosion_pct_high'),('voi',7,'avg_reduction_pct'),('audit_20270131_priority',0,'B_star_mid')]:
        def changed(name):
            values=original(name)
            if name==file:
                values[i][key]=str(float(values[i][key])+1)
            return values
        rows=changed
        try:
            verify()
        except (ValueError,AssertionError):
            print('Rejected',file,key)
        else:
            raise RuntimeError('Missed mutation '+key)
        finally:
            rows=original
    print('PASS: 4/4 mutations rejected')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--self-test-mutations',action='store_true')
    args=p.parse_args()
    verify()
    if args.self_test_mutations:
        mutations()

