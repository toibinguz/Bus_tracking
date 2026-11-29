"""Collect on-disk inventory of the project data lake (no repository replay)."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import csv
import os
import sqlite3
import pandas as pd
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"docs/bao-cao/so-lieu"
DATA=ROOT/"data"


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


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    inventory()
