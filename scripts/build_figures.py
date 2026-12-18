"""Draw the seven paper figures from archived inputs."""
import os,json,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FIGURES=ROOT/"figures"

import pandas as pd
def data(name):
    return pd.read_csv(ROOT/"data"/(name+".csv"),float_precision="round_trip")
SPATIAL_INPUT=ROOT/"data/map_plot.geojson"
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import FuncFormatter, MultipleLocator
import numpy as np
"""Physical print style shared by all Paper 1A figures."""

FONT = "Times New Roman"
WIDTH_MM = 159.2
WIDTH_IN = WIDTH_MM / 25.4
PNG_DPI = 600
TAG_PT = 11.5
LABEL_PT = 10.0
TICK_PT = 8.5
ANNOTATION_PT = 8.0
SPINE_PT = 0.75
AXIS_COLOR = "#101010"
TEXT_COLOR = "#1A2126"
GRID_COLOR = "#E5E7EB"
NAVY = "#1F3A5F"
SLATE = "#5C768D"
RUST = "#8C2D19"
PINE = "#2E6B5E"
GRAY = "#9AA5B1"

PRINT_STYLE = {
    "font.family": "serif",
    "font.serif": [FONT],
    "font.size": ANNOTATION_PT,
    "mathtext.fontset": "stix",
    "axes.labelsize": LABEL_PT,
    "axes.titlesize": LABEL_PT,
    "axes.edgecolor": AXIS_COLOR,
    "axes.linewidth": SPINE_PT,
    "axes.labelcolor": TEXT_COLOR,
    "text.color": TEXT_COLOR,
    "xtick.labelsize": TICK_PT,
    "ytick.labelsize": TICK_PT,
    "xtick.color": AXIS_COLOR,
    "ytick.color": AXIS_COLOR,
    "xtick.direction": "out",
    "ytick.direction": "out",
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "xtick.major.width": 0.7,
    "ytick.major.width": 0.7,
    "legend.fontsize": ANNOTATION_PT,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.bbox": None,
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
}


def style_ax(ax, grid_axis):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID_COLOR, lw=0.45, ls="--", alpha=0.85)
    ax.set_axisbelow(True)


def add_tag(ax, letter, title):
    ax.annotate(
        f"({letter})", (0, 1), xycoords="axes fraction",
        xytext=(-19, 10), textcoords="offset points",
        fontsize=TAG_PT, fontweight="bold", va="baseline",
    )
    ax.set_title(title, loc="left", x=0, pad=10)


def export_figure(fig, stem):
    fig.savefig(FIGURES / f"{stem}.pdf", metadata={"Title": stem.replace("_", " ")})
    fig.savefig(FIGURES / f"{stem}.png", dpi=PNG_DPI)
    plt.close(fig)


def fig1(gj):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 4.25), gridspec_kw={"width_ratios": [1.32, 1.0]})
    for feat in gj["features"]:
        props = feat["properties"]
        dom = props.get("owner_label") or "S02_628"
        prov = str(props.get("province") or "")
        if props.get("primary_s01") or dom == "S01_618":
            fc = NAVY if "\u5b89\u5fbd" in prov else SLATE
            ec, lw = "#222222", 0.25
        elif dom == "S03_609":
            fc, ec, lw = PINE, "#444444", 0.24
        else:
            fc, ec, lw = "#EFF2F5", "#BAC1CA", 0.20
        geom = feat["geometry"]
        polys = [geom["coordinates"][0]] if geom["type"] == "Polygon" else [p[0] for p in geom["coordinates"]]
        for ring in polys:
            arr = np.array(ring)
            ax1.fill(arr[:, 0], arr[:, 1], facecolor=fc, edgecolor=ec, linewidth=lw, alpha=0.92)
    for lon, lat, lbl, ofs in [(118.31, 29.71, "Tunxi", (-22, 0)), (118.73, 29.66, "Jiekou", (-20, 0)),
                                (119.04, 29.55, "Qiandao", (4, 0)), (120.15, 30.27, "Hangzhou", (-30, 0))]:
        ax1.scatter([lon], [lat], s=18, color=RUST if lbl == "Jiekou" else TEXT_COLOR, zorder=6, edgecolors="white", lw=0.6)
        ax1.annotate(lbl, (lon, lat), xytext=((lon-117.55)/3.2+ofs[0]/240,1.04), textcoords="axes fraction",arrowprops=dict(arrowstyle="-",lw=.5,color="#111111"), fontsize=ANNOTATION_PT, fontweight="bold",
                     color=TEXT_COLOR, bbox=dict(boxstyle="square,pad=0.10", fc="white", ec="none", alpha=0.82))
    ax1.set_xlabel("Longitude (°E)")
    ax1.set_ylabel("Latitude (°N)")
    ax1.set_xlim(117.55, 120.75)
    ax1.set_ylim(28.0, 30.55)
    style_ax(ax1, "both")
    handles = [
        Rectangle((0, 0), 1, 1, fc=NAVY, label="Anhui 59.11%"),
        Rectangle((0, 0), 1, 1, fc=SLATE, label="Zhejiang 40.79%"),
        Rectangle((0, 0), 1, 1, fc=PINE, label="S03 Qingshan"),
        Rectangle((0, 0), 1, 1, fc="#E5E7EB", ec="#BAC1CA", lw=0.4, label="S02 Fuchun/L12"),
    ]
    ax1.legend(handles=handles, title="S01 attribution share", loc="upper center",bbox_to_anchor=(.51,-.23),ncol=2,columnspacing=.7, frameon=False, fontsize=ANNOTATION_PT, handlelength=1.0, labelspacing=0.22)
    ax1.set_title("148-unit catchment partition",loc="left",pad=26); ax1.annotate("(a)",(0,1),xycoords="axes fraction",xytext=(-19,26),textcoords="offset points",fontsize=TAG_PT,fontweight="bold")

    doms = ["S02_628\nFuchun", "S01_618\nXin'an*", "S02_007\nJiangdong", "S02_001\nJiuxi", "S03_609\nQingshan", "S02_002\nChishanbu"]
    areas_k = [21.448, 10.411, 6.601, 3.630, 0.472, 0.234]
    y2 = np.arange(len(doms))
    cols = [GRAY, NAVY, GRAY, SLATE, PINE, GRAY]
    ax2.barh(y2, areas_k, height=0.58, color=cols, zorder=3)
    for i, a in enumerate(areas_k):
        ax2.text(a + 0.6, i, f"{a:.2f}", va="center", fontsize=ANNOTATION_PT, fontweight="bold" if i == 1 else "normal", color=TEXT_COLOR)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(doms, fontsize=TICK_PT)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 28.5)
    ax2.set_xlabel("Disjoint area (10³ km²)")
    style_ax(ax2, "x")
    ax2.set_title("Disjoint areas (*S01)",loc="left",pad=26); ax2.annotate("(b)",(0,1),xycoords="axes fraction",xytext=(-19,26),textcoords="offset points",fontsize=TAG_PT,fontweight="bold")
    fig.subplots_adjust(left=0.115, right=0.985, wspace=0.48, bottom=0.31, top=0.81)
    export_figure(fig, "Figure_1_Study_System_and_Catchment_Partition")


def fig2():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 3.20), gridspec_kw={"width_ratios": [1.0, 1.28]})
    cats = ["Natural\n(2015–25)", "Modern\n(2021–25)"]
    x = np.arange(2)
    w = 0.34
    fd, uk, tu, sh = [10.1977, 4.7250], [0.1973, 0.0], [10.3404, 4.7014], [0.0546, 0.0236]
    ax1.bar(x - w / 2, fd, width=w, color=NAVY, label="First delivery")
    ax1.bar(x - w / 2, uk, width=w, bottom=fd, color=GRAY, label="Unknown history")
    ax1.bar(x + w / 2, tu, width=w, color=PINE, label="Terminal use")
    ax1.bar(x + w / 2, sh, width=w, bottom=tu, color=RUST, label="Shortage")
    for i in range(2):
        ax1.text(x[i] - w / 2, fd[i] + uk[i] + 0.25, f"{fd[i]+uk[i]:.3f}", ha="center", fontsize=ANNOTATION_PT, color=TEXT_COLOR)
        ax1.text(x[i] + w / 2, tu[i] + sh[i] + 0.25, f"{tu[i]:.3f}", ha="center", fontsize=ANNOTATION_PT, color=TEXT_COLOR)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=TICK_PT)
    ax1.set_ylim(0, 14.5)
    ax1.set_ylabel("Cumulative volume (10⁹ m³)")
    style_ax(ax1, "y")
    ax1.legend(loc="upper right", frameon=False, fontsize=ANNOTATION_PT, handlelength=1.0, labelspacing=0.20)
    add_tag(ax1, "a", "Dual-ledger closure")

    lbls = ["Far − Near\nconveyance", "Raw-intake\napprox. bias", "Bundled eng.\n(shifted dem.)"]
    nat_v, mod_v = [215.51, 54.10, -2.35], [94.52, 23.63, -0.006]
    y = np.arange(3)
    ax2.axvline(0, color="#444444", lw=0.75, ls="--", zorder=1)
    ax2.barh(y - 0.17, nat_v, height=0.30, color=NAVY, label="Natural (2015–25)", zorder=3)
    ax2.barh(y + 0.17, mod_v, height=0.30, color=SLATE, label="Modern (2021–25)", zorder=3)
    ax2.text(215.5 + 7, -0.17, "+215.5 (+4,018 d)", va="center", fontsize=ANNOTATION_PT, color=TEXT_COLOR)
    ax2.text(94.5 + 7, 0.17, "+94.5 (+1,826 d)", va="center", fontsize=ANNOTATION_PT, color="#475569")
    ax2.text(54.1 + 7, 1 - 0.17, "+54.1", va="center", fontsize=ANNOTATION_PT, color=TEXT_COLOR)
    ax2.text(9, 2 - 0.17, "−2.35 vol / +397 d", va="center", fontsize=ANNOTATION_PT, fontweight="bold", color=RUST)
    ax2.text(9, 2 + 0.17, "−0.01 vol / +181 d", va="center", fontsize=ANNOTATION_PT, color="#475569")
    ax2.set_yticks(y)
    ax2.set_yticklabels(lbls, fontsize=TICK_PT)
    ax2.invert_yaxis()
    ax2.set_xlim(-20, 365)
    ax2.set_xlabel("Shortage or bias contrast (10⁶ m³)")
    style_ax(ax2, "x")
    ax2.legend(loc="center right", frameon=False, fontsize=ANNOTATION_PT)
    add_tag(ax2, "b", "Counterfactual contrasts")
    fig.subplots_adjust(left=0.105, right=0.985, wspace=0.52, bottom=0.19, top=0.86)
    export_figure(fig, "Figure_2_Dual_Ledger_and_Counterfactuals")


def fig4():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 3.15), gridspec_kw={"width_ratios": [1.08, 1.0]})
    models = ["M0", "M1", "M2*", "M3", "M4"]
    x = np.arange(5)
    t_kge, t_sd = [0.360, 0.428, 0.438, 0.366, 0.383], [0.0, 0.031, 0.024, 0.014, 0.017]
    s_kge, s_sd = [0.169, 0.250, 0.278, 0.243, 0.235], [0.0, 0.016, 0.010, 0.017, 0.018]
    ax1.axhline(0.50, color=RUST, lw=0.9, ls="--", label="KGE screen (0.50)")
    ax1.errorbar(x - 0.14, t_kge, yerr=t_sd, fmt="o", color=NAVY, ms=5.2, lw=1.1, capsize=2.5, label="Time (24)")
    ax1.errorbar(x + 0.14, s_kge, yerr=s_sd, fmt="D", color=PINE, ms=4.8, lw=1.1, capsize=2.5, label="Space (10)")
    ax1.plot(x - 0.14, t_kge, color=NAVY, lw=0.85, alpha=0.55)
    ax1.plot(x + 0.14, s_kge, color=PINE, lw=0.85, alpha=0.55)
    ax1.set_xticks(x)
    ax1.set_xticklabels(models, fontsize=TICK_PT)
    ax1.set_ylim(-0.08, 0.58)
    ax1.set_ylabel("Kling–Gupta Efficiency (KGE)")
    ax1.set_xlabel("* Highest mean KGE   /   ±1 SD (3 seeds)")
    style_ax(ax1, "y")
    ax1.legend(loc="lower right", frameon=False, fontsize=ANNOTATION_PT, labelspacing=0.22)
    add_tag(ax1, "a", "USGS blind skill")

    r_m0 = [1.000, 0.920, 0.919, 0.905, 0.920]
    r_pet = [0.825, 0.907, 0.871, 0.860, 0.833]
    c2_in = [1.000, 0.530, 0.515, 0.439, 0.553]
    ax2.plot(x, r_m0, marker="s", ms=4.6, lw=1.2, color=GRAY, ls=":", label="r vs. M0")
    ax2.plot(x, r_pet, marker="o", ms=5.0, lw=1.4, color=NAVY, label="r vs. PML P−ET")
    ax2.plot(x, c2_in, marker="^", ms=5.0, lw=1.4, color=RUST, label="C2 envelope share")
    ax2.set_xticks(x)
    ax2.set_xticklabels(models, fontsize=TICK_PT)
    ax2.set_ylim(0.10, 1.08)
    ax2.set_ylabel("Correlation or fraction")
    ax2.set_xlabel("Zero-shot Hangzhou transfer")
    style_ax(ax2, "y")
    ax2.legend(loc="lower left", frameon=False, fontsize=ANNOTATION_PT, labelspacing=0.22)
    add_tag(ax2, "b", "Hangzhou 618 proxy check")
    fig.subplots_adjust(left=0.11, right=0.985, wspace=0.36, bottom=0.18, top=0.86)
    export_figure(fig, "Figure_4_USGS_PUB_and_Hangzhou_Transfer")


def fig5():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 3.25), gridspec_kw={"width_ratios": [1.22, 1.0]})
    regs = ["Huangshan (AH)", "Chun'an (ZJ)", "Xuancheng (AH)", "Jiande (ZJ)", "Quzhou (ZJ)", "Other / Unres."]
    u=pd.read_csv(ROOT/"data/spatial_units.csv",dtype=str)
    u["group"]=np.select([u.prefecture_code.eq("341000"),u.county_code.eq("330127"),
        u.prefecture_code.eq("341800"),u.county_code.eq("330182"),u.prefecture_code.eq("330800")],range(5),default=5)
    cols=["flow_weighted_share","sed_weighted_share","wq_weighted_share","base_total_share"]
    def shares(scope):
        t=u.loc[u.scope==scope]
        return t[cols].astype(float).groupby(t.group).sum().to_numpy().T*100
    f_sh,s_sh,q_sh,tot=shares("S01_PRIMARY")
    six=shares("SIX_DOMAIN_UNION")[-1]
    np.testing.assert_allclose(f_sh+s_sh+q_sh,tot,rtol=0,atol=1e-7)
    assert round(six[-1],2)==46.42
    y = np.arange(len(regs))
    ax1.barh(y, f_sh, height=0.52, color=NAVY, label="Flow")
    ax1.barh(y, s_sh, height=0.52, left=f_sh, color=RUST, label="Soil")
    ax1.barh(y, q_sh, height=0.52, left=f_sh + s_sh, color=PINE, label="WQ proxy")
    ax1.scatter(six, y, s=30, facecolors="white", edgecolors=TEXT_COLOR, marker="D", lw=1.0, zorder=5, label="6-domain")
    # Check every vector rectangle, segment boundary and diamond before PDF emission.
    bars=np.array([[bar.get_width() for bar in series] for series in ax1.containers])
    np.testing.assert_allclose(bars,shares("S01_PRIMARY")[:3],atol=1e-7,rtol=0)
    np.testing.assert_allclose([bar.get_x()+bar.get_width() for bar in ax1.containers[-1]],tot,atol=1e-7,rtol=0)
    np.testing.assert_allclose(ax1.collections[-1].get_offsets(),np.c_[six,y],atol=1e-7,rtol=0)
    ax1.text(six[-1]+2,5,f"{six[-1]:.2f}%",va="center")
    for i in range(3):
        ax1.text(tot[i] + 1.4, i, f"{tot[i]:.1f}%", va="center", fontsize=ANNOTATION_PT, fontweight="bold", color=TEXT_COLOR)
    ax1.set_yticks(y)
    ax1.set_yticklabels(regs, fontsize=TICK_PT)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 68)
    ax1.xaxis.set_major_locator(MultipleLocator(10))
    ax1.set_xlabel("Share of allocated total (%)")
    style_ax(ax1, "x")
    ax1.legend(loc="center right",bbox_to_anchor=(1.06,.40), frameon=False, fontsize=ANNOTATION_PT, ncol=2, handlelength=0.95, columnspacing=0.65)
    add_tag(ax1, "a", "Jurisdictional attribution")

    scens = ["BASE_3", "ROBUST_2", "WQ_20", "FLOW_HIGH", "SED_HIGH"]
    weights=data("mechanism_weights").pivot(index="scenario",columns="service",values="mechanism_weight")
    wf,ws,wq=weights.loc[scens,["flow","sed","wq"]].to_numpy().T*100
    ys = np.arange(len(scens))
    ax2.barh(ys, wf, height=0.54, color=NAVY)
    ax2.barh(ys, ws, height=0.54, left=wf, color=RUST)
    ax2.barh(ys, wq, height=0.54, left=wf + ws, color=PINE)
    for i in range(len(scens)):
        ax2.text(wf[i] / 2, i, f"{wf[i]:.0f}", ha="center", va="center", fontsize=ANNOTATION_PT, color="white", fontweight="bold")
        ax2.text(wf[i] + ws[i] / 2, i, f"{ws[i]:.0f}", ha="center", va="center", fontsize=ANNOTATION_PT, color="white", fontweight="bold")
        if wq[i] > 0:
            ax2.text(wf[i] + ws[i] + wq[i] / 2, i, f"{wq[i]:.0f}", ha="center", va="center", fontsize=ANNOTATION_PT, color="white", fontweight="bold")
    ax2.set_yticks(ys)
    ax2.set_yticklabels(scens, fontsize=TICK_PT)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 100)
    ax2.xaxis.set_major_locator(MultipleLocator(10))
    ax2.set_xlabel("Mechanism weight (%)")
    style_ax(ax2, "x")
    add_tag(ax2, "b", "Mechanism weights")
    fig.subplots_adjust(left=0.185, right=0.980, wspace=0.48, bottom=0.18, top=0.86)
    export_figure(fig, "Figure_5_Transboundary_Spatial_Attribution")
    # Read the PDF content stream at its native precision (not float32 page boxes).
    import pymupdf
    import re
    with pymupdf.open(FIGURES/"Figure_5_Transboundary_Spatial_Attribution.pdf") as doc:
        stream=doc[0].read_contents().decode('latin1')
    rects=re.findall(r'([\d.]+) [\d.]+ ([\d.]+) [\d.]+ re W n [^\n]*(?:\n[^\n]+)*?\n\n([\d.]+) [\d.]+ m\n([\d.]+) [\d.]+ l\n[\d.]+ [\d.]+ l\n[\d.]+ [\d.]+ l\nh\n\nf\b',stream)
    rects=np.array(rects,dtype=float)[:bars.size]
    assert len(rects)==bars.size
    origin,span=rects[0,:2]
    unit=span/np.ptp(ax1.get_xlim())
    measured=((rects[:,3]-rects[:,2])/unit).reshape(bars.shape)
    np.testing.assert_allclose(measured,shares("S01_PRIMARY")[:3],rtol=0,atol=1e-6)
    moves=re.findall(r'1 0 0 1 ([-\d.]+) [-\d.]+ cm /M\d+ Do',stream)
    markers=(np.cumsum(np.array(moves,dtype=float))-origin)/unit
    np.testing.assert_allclose(markers,six,rtol=0,atol=1e-6)
    print("Figure 5 PDF max absolute error (percentage points)",abs(measured-bars).max())


def fig3():
    f,(a,b)=plt.subplots(1,2,figsize=(WIDTH_IN,3.7))
    t=data("stress_sensor_grid_512")
    v=data("voi")
    for grid,dy,color,m,label in [('baseline',-.15,SLATE,'o','128 → 32'),('extended',.15,NAVY,'s','512 → 128')]:
        for i,(w,k) in enumerate((w,k) for w in ('modern','natural') for k in ('C0','C1','C2')):
            r=t[(t.grid==grid)&(t.test==k)&(t.window==w)].iloc[0]
            a.plot(np.array([r.lower_m3,r.upper_m3])/1e9,[i+dy]*2,marker=m,ms=3,lw=1.5,color=color,label=label if i==0 else None)
    a.set(yticks=range(6),yticklabels=[w+' '+k for w in ['Modern','Natural'] for k in ['C0','C1','C2']],xlim=(0,11.5),ylim=(6.9,-.6),xlabel='First delivery (10⁹ m³)')
    a.legend(loc='lower left',ncol=2,frameon=False,handlelength=1.4,columnspacing=1)
    add_tag(a,'a','Admissible bounds')
    ext=t[(t.grid=='extended')&(t.test=='exact')].set_index('tolerance_pct')
    for j,(name,color,marker) in enumerate(zip(['Meter','Daily Q','Joint'],[NAVY,RUST,PINE],['o','^','D'])):
        vals=[v[(v.window.str.startswith(w))&(v.metric==k)].avg_reduction_pct.iloc[j] for w,k in [('2015','unknown_intake_share'),('2021','first_delivery'),('2015','first_delivery')]]
        y=np.arange(3)+.18*(j-1)
        if not j:
            vals.extend(ext.loc[k,w+'_reduction_pct'] for k in (2,5) for w in ('modern','natural'))
            y=np.r_[y,3:7]
        b.scatter(vals,y,c=color,marker=marker,s=20,label=name,zorder=4)
    b.set(yticks=range(7),yticklabels=['Intake¹','Modern¹','Natural¹','Modern²','Natural²','Modern³','Natural³'],xlim=(-5,105),ylim=(7.65,-.55),xlabel='Mean width reduction (%)')
    b.legend(loc='lower left',ncol=3,handletextpad=.25,columnspacing=.5,handlelength=1,frameon=False)
    add_tag(b,'b','Synthetic observations')
    for ax in (a,b):style_ax(ax,'x')
    f.subplots_adjust(left=.148,right=.975,bottom=.23,top=.875,wspace=.42)
    f.text(.54,.035,'¹ Baseline (32)     ² Extended (128), ±2%     ³ Extended (128), ±5%     •     Intake = natural unknown share',ha='center')
    export_figure(f,'Figure_3_Partial_Identification_and_VoI')

def fig6():
    f,(a,b)=plt.subplots(1,2,figsize=(WIDTH_IN,3.6))
    u=data('utility_valuation').set_index('metric')
    lo,hi=u.loc['signed_equal_output_net',['low','high']].astype(float)/1e6
    mid=u.loc['equal_output_base','low']/1e6
    a.axvline(0,color=GRAY,lw=1,ls='--')
    a.plot([lo,hi],[.62]*2,'o-',lw=2,color=NAVY)
    a.scatter([mid],[.62],s=32,color=RUST,zorder=4)
    for x in [lo,mid,hi]:
        a.text(x,.68,f'{x:+.2f}'.replace('-','−'),ha='center',fontweight='bold')
    a.text(mid,.51,'Base spread B = 0',ha='center',color=RUST)
    a.text(2,.91,'Equal output • 550.10 Mm³/yr',color=NAVY,fontweight='bold')
    a.text(2,.31,'Breakeven B* (CNY/switched m³)',fontweight='bold')
    a.text(2,.21,'E = P = 0.50      −0.0571')
    a.text(2,.11,'E = P = 0.25      −0.02854')
    a.set(xlim=(-8,30),ylim=(0,1),yticks=[],xticks=[-5,0,5,10,15,20,25,30],xlabel='Signed ΔIC (million CNY/yr)')
    a.spines[['left','right','top']].set_visible(False)
    add_tag(a,'a','Treatment and raw water')
    t=data('stress_matrix').iloc[[2,3,5,6]]
    for k in (5,10):
        b.axvline(k,color=GRAY,ls='--',lw=.85)
        b.text(k,3.7,f'{k}%',ha='center',bbox=dict(fc='white',ec='none',pad=1))
    for i,row in enumerate(t.itertuples()):
        x,y=row.surplus_erosion_pct_low,row.surplus_erosion_pct_high
        b.plot([x,y],[i,i],color=NAVY if i<2 else RUST,marker='|',ms=9,lw=2)
        b.text((x+y)/2,i-.24,f'{x:.1f}–{y:.1f}',ha='center',fontweight='bold')
    b.set(yticks=range(4),yticklabels=['S3   1×','S3   2×','+0.10','+0.25'],xlim=(-1,31),ylim=(3.9,-.7),xlabel='Operating surplus erosion (%)')
    b.spines[['right','top']].set_visible(False)
    add_tag(b,'b','35% backup switch')
    f.subplots_adjust(left=.065,right=.974,wspace=.35,bottom=.21,top=.84)
    export_figure(f,'Figure_6_Signed_Cost_and_Drought_Switching')

def fig7():
    f,((a,b),(c,d))=plt.subplots(2,2,figsize=(WIDTH_IN,5.6))
    t=data('stress_sensor_grid_512').query("grid=='extended' and test=='exact'")
    for w,color,marker in [('modern',NAVY,'o'),('natural',RUST,'^')]:
        a.plot(t.tolerance_pct,t[w+'_reduction_pct'],marker=marker,ms=4,lw=1,color=color,label=w.title())
    a.set(xlabel='Acceptance half-width (%)',ylabel='Narrowing (%)',ylim=(-6,106),xticks=[1,2,3,4,5,8,10])
    a.legend(loc='upper right',frameon=False)
    style_ax(a,'y')
    add_tag(a,'a','Tolerance cliff')
    u=data('stress_missing_and_switching').query("grid=='extended'")
    miss=u.query("test=='uniform_5pct' and tolerance_pct==5")
    sw=u.query("test=='paired_switch'")
    vals=[miss.empty_pct.mean(),miss.truth_exclusion_pct.mean(),sw.monthly_detection_pct.mean(),sw.daily_detection_pct.mean()]
    b.barh(range(4),vals,color=[SLATE,RUST,NAVY,PINE],height=.5)
    for i,v in enumerate(vals): b.text(v+2,i,format(v,'.2f' if i<2 else '.0f')+'%',va='center')
    b.set(yticks=range(4),yticklabels=['Empty','Excluded','Monthly','Daily'],ylim=(3.65,-.65),xlim=(0,130),xlabel='Trial or detection rate (%)')
    b.axhline(1.5,color=GRAY,lw=.7)
    b.text(125,.6,'3 missed months\n±5% noise and band',ha='right',va='center')
    b.text(125,2.18,'Paired reversals',ha='right')
    b.spines[['right','top']].set_visible(False)
    add_tag(b,'b','Missing data and switching')
    z=data('breakeven_cost_frontier').query("case=='PRIMARY60' and electricity_multiplier==1 and PAC_multiplier==1 and B_CNY_switched_m3==0")
    mat=z.pivot(index='P',columns='E',values='B_star_CNY_switched_m3')
    a0=mat.to_numpy()
    c.pcolormesh(-a0,cmap='Blues',edgecolors='white',linewidth=.6)
    for (i,j),v in np.ndenumerate(a0):
        c.text(j+.5,i+.5,('%.3f'%v).replace('-','−') if v else '0',ha='center',va='center',color='white' if v<-.065 else TEXT_COLOR)
    ticks=np.arange(5)+.5
    c.set(xticks=ticks,yticks=ticks,xticklabels=mat.columns,yticklabels=mat.index,xlabel='Electricity exposure E',ylabel='Coagulant exposure P')
    add_tag(c,'c','ΔIC = 0 at B* (CNY/m³)')
    pr=data('audit_20270131_priority').query("case=='PRIMARY60'")
    d.barh(range(3),pr.share_pct,color=[NAVY,SLATE,PINE],height=.45)
    for i,v in enumerate(pr.share_pct): d.text(v+1,i,f'{v:.2f}%',va='center',fontweight='bold')
    d.set(yticks=range(3),yticklabels=['F10   B','F11   E','F11   P'],xlim=(0,87),ylim=(4,-.6),xlabel='Share of cost span (%)')
    d.text(3,3,'Review   2027-01-31',color=NAVY)
    d.text(3,3.65,'CC   NOT_ESTIMABLE',color=RUST,fontweight='bold')
    d.spines[['right','top']].set_visible(False)
    add_tag(d,'d','Voucher priorities')
    f.subplots_adjust(left=.122,right=.972,wspace=.42,bottom=.115,top=.916,hspace=.62)
    export_figure(f,'Figure_7_Sensor_Stress_and_Breakeven')


def build_all(spatial_units):
    fig1(spatial_units)
    for build in (fig2, fig3, fig4, fig5, fig6, fig7):
        build()


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    spatial_units = json.loads(SPATIAL_INPUT.read_text(encoding="utf-8"))
    with matplotlib.rc_context(PRINT_STYLE):
        build_all(spatial_units)
    print("Exported seven vector PDFs and seven 600 DPI PNGs.")


if __name__ == "__main__":
    main()
