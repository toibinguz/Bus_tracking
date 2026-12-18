"""Compare local and Docker Spark outputs using stable keys and dtype-aware tolerances."""
import json
from pathlib import Path
import pyarrow.parquet as pq
import pandas as pd
import numpy as np

BASE = Path("docs/bao-cao/kiem-chung/revisions/R05")
LOCAL = BASE / "work/local"
DOCKER = BASE / "work/docker_out"
EV = BASE / "evidence"
EV.mkdir(parents=True, exist_ok=True)


def read_tree(root):
    frames = []
    root = Path(root)
    for p in sorted(root.rglob("*.parquet")):
        df = pq.ParquetFile(p).read().to_pandas()
        part = {q.split("=", 1)[0]: q.split("=", 1)[1] for q in p.relative_to(root).parts[:-1] if "=" in q}
        if "route" not in df.columns:
            if "route" in part:
                df["route"] = part["route"]
            elif "route_code" in part:
                df["route"] = part["route_code"]
        if "dt" not in df.columns and "dt" in part:
            df["dt"] = part["dt"]
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def compare(name, left, right, keys, tol_rules):
    result = {"rows_local": int(len(left)), "rows_docker": int(len(right)),
              "same_columns": set(left.columns) == set(right.columns),
              "duplicate_keys_local": int(left.duplicated(subset=keys).sum()),
              "duplicate_keys_docker": int(right.duplicated(subset=keys).sum()),
              "mismatch_rows": 0, "columns": {}}
    if not result["same_columns"] or len(left) != len(right):
        result["fatal"] = "schema_or_row_count"
        return result
    a = left.sort_values(keys).reset_index(drop=True)
    b = right[a.columns].sort_values(keys).reset_index(drop=True)
    key_equal = True
    for k in keys:
        if not a[k].equals(b[k]):
            key_equal = False
            result["mismatch_rows"] += 1
    result["keys_equal"] = key_equal
    for col in a.columns:
        if col in keys:
            continue
        sa, sb = a[col], b[col]
        if pd.api.types.is_numeric_dtype(sa) and pd.api.types.is_numeric_dtype(sb):
            av = pd.to_numeric(sa, errors="coerce").to_numpy(dtype=float)
            bv = pd.to_numeric(sb, errors="coerce").to_numpy(dtype=float)
            finite = np.isfinite(av) & np.isfinite(bv)
            nan_bad = int(np.sum(np.isfinite(av) != np.isfinite(bv)))
            delta = np.abs(av[finite] - bv[finite]) if finite.any() else np.array([0.0])
            tol = float(tol_rules.get(col, tol_rules.get("*", 0.0)))
            bad = int(np.sum(delta > tol)) + nan_bad
            result["columns"][col] = {"max_abs_delta": float(delta.max()) if delta.size else 0.0,
                                      "mismatches": bad, "tolerance": tol}
        else:
            bad = int((sa.astype(str) != sb.astype(str)).sum())
            result["columns"][col] = {"mismatches": bad}
        result["mismatch_rows"] = max(result["mismatch_rows"], bad)
    return result


local = json.loads((BASE / "work/local.result.json").read_text(encoding="utf-8")) if (BASE / "work/local.result.json").exists() else None
# paths from the saved CLI JSON (encoded in local.stdout.json)
import re
text = (BASE / "work/local.stdout.json").read_text(encoding="utf-16")
i = text.find('{\n  "mode"')
local = json.loads(text[i:])
silver_l = Path(local["silver"]["silver_path"])
gold_l = Path(local["gold_baseline"]["gold_data_path"])
feat_l = Path(local["causal_features"]["data_path"])

silver = compare("silver", read_tree(silver_l), read_tree(DOCKER / "silver"),
                 ["event_id"], {"cross_track_m": 1e-5, "s_bus_m": 1e-5, "*": 1e-6})
gold = compare("gold_baseline", read_tree(gold_l), read_tree(DOCKER / "gold"),
               ["route_code", "direction", "from_station_order", "to_station_order", "day_type", "hour_slot"],
               {"*": 0.05})
feat = compare("causal_features", read_tree(feat_l), read_tree(DOCKER / "features"),
               ["route", "vehicle", "journey", "target", "as_of", "direction_id"], {"*": 1e-6})
out = {"silver": silver, "gold_baseline": gold, "causal_features": feat,
       "local_engines": local["silver"].get("engines"), "docker_engines": ["cpp_native"]}
(EV / "parity.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: {kk: v.get(kk) for kk in ("rows_local", "rows_docker", "keys_equal", "mismatch_rows", "fatal")} for k, v in out.items() if isinstance(v, dict)}, ensure_ascii=False))