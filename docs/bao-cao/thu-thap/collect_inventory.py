"""Collect on-disk inventory and recover attributable measurements from repository history."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import pandas as pd
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"docs/bao-cao/so-lieu"
DATA=ROOT/"data"
REV=subprocess.check_output(["git","rev-parse","328fa10f^"],cwd=ROOT,text=True).strip()


def inventory():
    raw=defaultdict(lambda: [0,0,0])
    for p in sorted((DATA/"raw").glob("*/*/*.jsonl")):
        key=(p.parents[1].name,p.parent.name)
        row=raw[key]
        row[0]+=1
        row[1]+=p.stat().st_size
        with p.open("rb") as f:
            last=b""
            for block in iter(lambda:f.read(1024*1024),b""):
                row[2]+=block.count(b"\n")
                last=block[-1:]
            row[2]+=int(last not in (b"",b"\n"))
    pd.DataFrame([(*k,*v) for k,v in raw.items()],columns=["day","category","files","bytes","physical_lines"]).to_csv(OUT/"raw-day.csv",index=False)
    parts=[]
    for p in sorted((DATA/"lakehouse").rglob("*.parquet")):
        path=p.relative_to(DATA/"lakehouse")
        m=pq.ParquetFile(p).metadata
        parts.append(dict(path=path.as_posix(),layer=path.parts[0],product=path.parts[1],bytes=p.stat().st_size,
                          rows=m.num_rows,row_groups=m.num_row_groups,columns=m.num_columns,
                          encoding_codec=m.row_group(0).column(0).compression if m.num_row_groups else None,
                          raw_column_chunk_bytes=sum(m.row_group(i).total_byte_size for i in range(m.num_row_groups))))
    files=pd.DataFrame(parts)
    files.to_csv(OUT/"parquet-files.csv",index=False)
    totals=files.groupby(["layer","product"]).agg(files=("path","size"),bytes=("bytes","sum"),rows=("rows","sum"),
                row_groups=("row_groups","sum"),raw_column_chunk_bytes=("raw_column_chunk_bytes","sum")).reset_index()
    totals.to_csv(OUT/"parquet-products.csv",index=False)
    with closing(sqlite3.connect((DATA/"serving_bus_system.db").as_uri()+"?mode=ro",uri=True)) as db:
        pd.read_sql_query("SELECT route_code,direction,quality_tier,count(*) cells,sum(sample_count) cell_samples FROM agg_segment_travel_times GROUP BY route_code,direction,quality_tier",db).to_csv(OUT/"baseline-route-tier.csv",index=False)
    manifest=json.loads((DATA/"models/causal_eta_v3/manifest.json").read_text())
    (OUT/"v3-evaluation.json").write_text(json.dumps({k:manifest[k] for k in ("evaluation","provenance","best_iteration","trained_rounds","early_stopped_on_test","hashes","features")},indent=2),encoding="utf8")
    pd.DataFrame(manifest["training_history"]["valid_test"]).to_csv(OUT/"training-history.csv",index_label="round_zero_based")
    tree=["data/"]
    for d in sorted(DATA.iterdir()):
        if d.is_file():
            tree.append(f"  {d.name} ({d.stat().st_size:,} bytes)")
        elif d.is_dir():
            children=sorted(x.name for x in d.iterdir())
            tree.append(f"  {d.name}/ ({len(children)} entries)")
            for item in (children if len(children)<=12 else children[:3]+['...']+children[-3:]):
                tree.append("    "+item)
    (OUT/"data-tree.txt").write_text("\n".join(tree)+"\n",encoding="utf8")


def archive():
    # Harvest every evidence and figure artifact present before the docs cleanup commit.
    listing=subprocess.check_output(["git","ls-tree","-r","--name-only",REV,"--","docs/evidence","docs/figures"],cwd=ROOT,text=True)
    dest=OUT/"archive"
    dest.mkdir(exist_ok=True)
    provenance=[]
    for src in listing.splitlines():
        data=subprocess.check_output(["git","show",f"{REV}:{src}"],cwd=ROOT)
        target=dest/src
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        provenance.append(dict(commit=REV,path=src,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    pd.DataFrame(provenance).to_csv(OUT/"archive-sources.csv",index=False)
    live=pd.read_csv(dest/"docs/figures/ml_evaluation/live_raw_20261117/signed_percent_errors.csv",dtype={"route":str})
    records=[]
    for hop in [0,1,2,5,10]:
        f=live if hop==0 else live[live.hops==hop]
        stats={"hops":"all" if hop==0 else hop,"n":len(f),"events":len(f.drop_duplicates(["route","vehicle","trip","station_order"]))}
        if len(f):
            err=f.predicted_sec-f.actual_sec
            eligible=f.actual_sec>=30
            stats.update(mae_s=err.abs().mean(),p90_ae_s=err.abs().quantile(.9),bias_s=err.mean(),
                         wape_pct=100*err.abs().sum()/f.actual_sec.sum(),n_pct=eligible.sum(),
                         mape_ge30_pct=(100*err[eligible].abs()/f.actual_sec[eligible]).mean())
        records.append(stats)
    pd.DataFrame(records).to_csv(OUT/"live-errors.csv",index=False)


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    archive()
    inventory()
