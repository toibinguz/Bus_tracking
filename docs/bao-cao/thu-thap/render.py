"""Render report figures from saved measurements, without upstream calls or inference."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

D=Path(__file__).resolve().parents[1]/"so-lieu"
O=D/"hinh"
O.mkdir(exist_ok=True)
plt.rcParams.update({"axes.spines.top":False,"axes.spines.right":False,"font.size":10})
def save(fig,name):
    fig.tight_layout()
    fig.savefig(O/name,dpi=165,bbox_inches="tight")
    plt.close(fig)

hist=pd.read_csv(D/"test-error-histogram.csv")
for unit,label,limit in [("seconds","Sai số (giây)",600),("pct_ge30","Sai số (%) · ETA thực ≥ 30 s",100)]:
    fig,axes=plt.subplots(2,2,figsize=(9,6),sharex=True)
    for hop,ax in zip([1,2,5,10],axes.flat):
        subset=hist[(hist.unit==unit)&(hist.hops==hop)]
        for method,c,title in [("baseline","#777777","Baseline"),("model","#086f8a","Mô hình v3")]:
            h=subset[(subset.method==method)&(subset.left>=-limit)&(subset.right<=limit)]
            ax.stairs(h.pct_cohort, list(h.left)+[h.right.iloc[-1]],label=title,color=c)
        ax.axvline(0,color="black",lw=.6)
        ax.set(title=f"Còn {hop} trạm",xlabel=label,ylabel="% dự báo của nhóm")
    axes[0,0].legend()
    fig.suptitle("Sai số dự báo trừ thời gian thực · test Parquet hiện có\nHai đuôi ngoài khung được giữ trong CSV",fontsize=13)
    save(fig,"test-"+unit+".png")

f=pd.read_csv(D/"archive/docs/figures/ml_evaluation/live_raw_20261117/signed_percent_errors.csv")
err=f.predicted_sec-f.actual_sec
fig,axes=plt.subplots(1,2,figsize=(9,3.6))
for ax,values,label in [(axes[0],err,"Sai số (giây)"),(axes[1],(100*err/f.actual_sec)[f.actual_sec>=30],"Sai số (%) · ETA thực ≥ 30 s")]:
    ax.hist(values,bins=35,color="#086f8a"); ax.axvline(0,color="black",lw=1)
    ax.set(xlabel=label,ylabel="Số dự báo",title=f"n = {len(values):,}")
fig.suptitle("Phiên live 17/11/2026 · thời điểm qua trạm ước lượng từ GPS")
save(fig,"live-errors.png")

s=json.loads((D/"archive/docs/evidence/spec41_20261117/viet_duc_summary.json").read_text(encoding="utf8"))
f=pd.read_csv(D/"archive/docs/evidence/spec41_20261117/viet_duc_timeline.csv")
f=f[(f.vehicle_id==s["primary_vehicle"])&f.gps_remaining_sec.notna()].sort_values("query_epoch")
fig,ax=plt.subplots(figsize=(7.4,4))
ax.plot(f.distance_m,f.gps_remaining_sec,label="Thời gian còn lại theo GPS",color="#333333")
ax.plot(f.distance_m,f.eta_sec,label="ETA đã trả",color="#007c83")
ax.invert_xaxis()
ax.set(xlabel="Khoảng cách còn lại đến trạm (m)",ylabel="Thời gian (giây)",title="Tuyến 02 · Bệnh viện Việt Đức · phiên live 17/11/2026")
ax.legend();save(fig,"live-distance.png")
f=pd.read_csv(D/"test-distance-curves.csv")
fig,axes=plt.subplots(1,3,figsize=(11,3.7),sharey=True)
for (case,part),ax in zip(f.groupby("case_id"),axes):
    part=part.sort_values("as_of")
    for col,title in [("model","Mô hình"),("eta_seconds","Theo nhãn GPS")]:
        ax.plot(part.remaining_distance_m,part[col],marker=".",label=title)
    ax.invert_xaxis()
    ax.set(title=f"Lượt {case} · trạm {int(part.target.iloc[0])}",xlabel="Còn lại (m)")
axes[0].set_ylabel("Thời gian (giây)"); axes[0].legend()
fig.suptitle("Replay tuyến 02 · các mốc 1, 2, 5, 10 trạm")
save(fig,"test-distance.png")

if (D/"raw-day.csv").exists():
    raw=pd.read_csv(D/"raw-day.csv")
    fig,ax=plt.subplots(figsize=(8.6,4))
    for category,g in raw.groupby("category"):
        ax.plot(pd.to_datetime(g.day),g.physical_lines,label=category)
    ax.set(yscale="symlog",xlabel="Ngày phân vùng",ylabel="Số dòng vật lý (thang symlog)",title="Độ phủ dữ liệu raw theo ngày")
    ax.legend();fig.autofmt_xdate();save(fig,"raw-volume.png")

sessions=sorted((D/"live").glob("session_*/live-summary.json")) if (D/"live").exists() else []
if sessions:
    S=sessions[-1].parent
    summ=json.loads((S/"live-summary.json").read_text(encoding="utf8"))
    ev=pd.read_csv(S/"live-eval.csv")
    arr=pd.read_csv(S/"live-arrivals.csv")
    err=ev.predicted_sec-ev.actual_sec
    fig,axes=plt.subplots(1,2,figsize=(9.4,3.8))
    for ax,values,label in [(axes[0],err,"Sai số (giây)"),(axes[1],(100*err/ev.actual_sec)[ev.actual_sec>=30],"Sai số (%) · ETA thực ≥ 30 s")]:
        ax.hist(values.clip(-600,600),bins=40,color="#086f8a"); ax.axvline(0,color="black",lw=1)
        ax.set(xlabel=label,ylabel="Số dự báo",title=f"n = {len(values):,}")
    fig.suptitle(f"Phiên live {summ['session']} · {summ['arrival_events']} lượt qua trạm · {summ['eval_rows']:,} dự báo")
    save(fig,"live-session-errors.png")

    hop=summ["by_exact_hop"]
    ks=[k for k in (1,2,3,5,10) if hop[f"exact_hop_{k}"]["n"]>=5]
    if ks:
        fig,axes=plt.subplots(1,2,figsize=(9.4,3.8))
        x=np.arange(len(ks))
        axes[0].bar(x-0.2,[hop[f"exact_hop_{k}"]["mae_sec"] for k in ks],0.4,label="MAE",color="#086f8a")
        axes[0].bar(x+0.2,[hop[f"exact_hop_{k}"]["p90_abs_sec"] for k in ks],0.4,label="P90 |sai số|",color="#c98a00")
        axes[0].set(xticks=x,xticklabels=[f"còn {k} trạm" for k in ks],ylabel="Giây"); axes[0].legend()
        axes[1].bar(x,[hop[f"exact_hop_{k}"]["n"] for k in ks],color="#777777")
        axes[1].set(xticks=x,xticklabels=[f"còn {k} trạm" for k in ks],ylabel="Số dự báo")
        fig.suptitle("Sai số live theo số trạm còn lại (mốc chính xác)")
        save(fig,"live-session-by-hop.png")

    src=summ.get("by_prediction_source",{}); conf=summ.get("by_confidence",{})
    if src and conf:
        fig,axes=plt.subplots(1,2,figsize=(9.4,3.8))
        for ax,groups,title in [(axes[0],src,"Theo nguồn dự báo"),(axes[1],conf,"Theo mức tin cậy lúc qua trạm")]:
            names=list(groups)
            ax.bar(range(len(names)),[groups[k]["mae_sec"] for k in names],color="#086f8a")
            ax.set(xticks=range(len(names)),xticklabels=[k.replace("_"," ") for k in names],ylabel="MAE (giây)",
                   title=f"{title}\n"+" · ".join(f"{k}: n={groups[k]['n']:,}" for k in names))
        fig.suptitle(f"Phiên live {summ['session']} · chất lượng ETA phân rã (tập actual ≥ 30s)")
        save(fig,"live-session-by-source.png")

    if len(ev):
        pick=ev.groupby(["route","station_order","vehicle","plate"]).size().idxmax()
        g=ev[(ev.route==pick[0])&(ev.station_order==pick[1])&(ev.vehicle==pick[2])&(ev.plate==pick[3])].sort_values("distance_m",ascending=False)
        fig,ax=plt.subplots(figsize=(7.4,4))
        ax.plot(g.distance_m,g.actual_sec,marker=".",label="Thời gian thực còn lại theo GPS",color="#333333")
        ax.plot(g.distance_m,g.predicted_sec,marker=".",label="ETA đã trả",color="#007c83")
        ax.invert_xaxis()
        ax.set(xlabel="Khoảng cách còn lại đến trạm (m)",ylabel="Thời gian (giây)",
               title=f"Tuyến {pick[0]} · trạm {pick[1]} · xe {pick[3]} · phiên live {summ['session']}")
        ax.legend();save(fig,"live-session-convergence.png")

    if len(arr):
        fig,ax=plt.subplots(figsize=(8.2,4))
        cnt=arr.groupby("route").size().sort_values()
        ax.barh([str(r) for r in cnt.index],cnt.values,color="#086f8a")
        ax.set(xlabel="Số lượt qua trạm ghi được",title=f"Lượt qua trạm theo tuyến · phiên {summ['session']} ({summ['vehicles']} xe)")
        save(fig,"live-session-arrivals.png")

# --- Slices of the served test error, and the raw-JSONL hour profile ---
byhop=D/"test-error-by-hop.csv"
if byhop.exists():
    h=pd.read_csv(byhop)
    x=np.arange(len(h)); labels=[f"còn {int(k)} trạm" for k in h.n_stations_ahead]
    fig,axes=plt.subplots(1,3,figsize=(11,3.6))
    for ax,cols,title in [(axes[0],[("baseline_mae_s","Baseline"),("model_mae_s","Mô hình v3")],"MAE"),
                          (axes[1],[("baseline_median_ae_s","Baseline"),("model_median_ae_s","Mô hình v3")],"Sai số tuyệt đối trung vị"),
                          (axes[2],[("baseline_p90_ae_s","Baseline"),("model_p90_ae_s","Mô hình v3")],"P90 |sai số|")]:
        for i,(col,label) in enumerate(cols):
            ax.bar(x+(i-0.5)*0.38,h[col],0.38,label=label,color=["#777777","#086f8a"][i])
        ax.set(xticks=x,xticklabels=labels,ylabel="Giây",title=title)
    axes[0].legend()
    fig.suptitle("Sai số test theo số trạm còn lại · baseline vs mô hình v3")
    save(fig,"test-error-by-hop.png")

bydist=D/"test-error-by-distance.csv"
if bydist.exists():
    d=pd.read_csv(bydist).set_index("dist_bin").reindex(["<200","200-500","500-1k","1k-2k","2k-5k",">5k"]).reset_index()
    fig,ax=plt.subplots(figsize=(7.8,4))
    x=np.arange(len(d))
    ax.plot(x,d.baseline_mae_s,marker="o",label="Baseline",color="#777777")
    ax.plot(x,d.model_mae_s,marker="o",label="Mô hình v3",color="#086f8a")
    ax.set(xticks=x,xticklabels=d.dist_bin,xlabel="Khoảng cách còn lại đến trạm (m)",ylabel="MAE (giây)",
           title="Sai số test theo khoảng cách còn lại")
    ax.legend();save(fig,"test-error-by-distance.png")

byroute=D/"test-error-by-route.csv"
if byroute.exists():
    r=pd.read_csv(byroute)
    fig,ax=plt.subplots(figsize=(6.6,5.4))
    ax.scatter(r.baseline_mae_s,r.model_mae_s,s=20,color="#086f8a")
    lim=float(max(r.baseline_mae_s.max(),r.model_mae_s.max()))*1.05
    ax.plot([0,lim],[0,lim],color="#999999",lw=.8,ls="--")
    ax.set(xlim=(0,lim),ylim=(0,lim),xlabel="MAE baseline (giây)",ylabel="MAE mô hình v3 (giây)",
           title=f"Mỗi điểm = một tuyến×chiều ({len(r)} điểm) · dưới đường chéo là tốt hơn baseline")
    save(fig,"test-error-by-route.png")

hourfile=D/"raw-hour-profile.csv"
if hourfile.exists():
    hh=pd.read_csv(hourfile)
    fig,ax=plt.subplots(figsize=(8.4,3.8))
    for day,g in hh.groupby("day"):
        g=g.sort_values("hour")
        ax.plot(g.hour,g.records,marker="o",label=str(day))
    ax.set(xlabel="Giờ trong ngày (theo device_update_time, UTC+7)",ylabel="Số bản tin",
           title="Bản tin raw theo giờ")
    ax.legend();save(fig,"raw-hours.png")

mvfile=D/"model-versions-by-horizon.csv"
if mvfile.exists():
    m=pd.read_csv(mvfile)
    hs=list(dict.fromkeys(m.horizon))
    x=np.arange(len(hs)); w=0.2
    fig,ax=plt.subplots(figsize=(8.4,4))
    for i,(ver,method,color) in enumerate([("v1","baseline","#c9c9c9"),("v1","model","#8fbccb"),
                                           ("v3","baseline","#7f7f7f"),("v3","model","#086f8a")]):
        vals=[float(m[(m.version==ver)&(m.horizon==h)&(m.method==method)].mae_s.iloc[0]) for h in hs]
        ax.bar(x+(i-1.5)*w,vals,w,label=f"{ver} · {'Baseline' if method=='baseline' else 'Mô hình'}",color=color)
    ax.set(xticks=x,xticklabels=hs,xlabel="Nhóm mốc trạm còn lại",ylabel="MAE (giây)",
           title="Sai số theo phiên bản mô hình · v1 vs v3")
    ax.legend(ncol=2);save(fig,"model-versions.png")

stagefile=D/"batch-stage-timing.csv"
if stagefile.exists():
    st=pd.read_csv(stagefile).sort_values("seconds",ascending=False)
    fig,axes=plt.subplots(1,2,figsize=(9.4,3.6))
    axes[0].bar(st.stage,st.seconds,color="#086f8a");axes[0].set(ylabel="Giây",title="Thời gian từng stage")
    axes[1].bar(st.stage,st.share_pct,color="#c98a00");axes[1].set(ylabel="% tổng thời gian",title="Tỷ trọng từng stage")
    fig.suptitle("Tách wall-time pipeline lịch sử theo stage · snapshot 2 ngày / 2 tuyến")
    save(fig,"batch-stages.png")
