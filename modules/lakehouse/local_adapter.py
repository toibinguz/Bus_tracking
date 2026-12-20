"""Filesystem/Arrow implementation of the historical pipeline stages."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from itertools import groupby, islice
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from config.hardware_guard import check_memory_pressure, recommend_workers, set_process_below_normal_priority
from modules.ingestion.projection.tomtom_incident_projector import SILVER_INCIDENT_COLUMNS, _silver_incident_arrow_schema
from modules.lakehouse.hdfs.hf_bronze import atomic_write
from modules.lakehouse.layout import resolve_manifest, strip_abs_paths_for_disk
from modules.lakehouse.pipeline import baseline, features, schema, silver
from modules.lakehouse.pipeline.spec import (
    MAX_BATCH_BYTES, MAX_SESSION_EVENTS, batch_identity, digest, encoded, stage_manifest, validate_counts,
)
from modules.lakehouse.serving_sync import sync_gold_to_serving_db


def arrow_schema(fields):
    return pa.schema([pa.field(name, kind, nullable) for name, kind, nullable in fields])


def chunks(rows, size=8192):
    rows = iter(rows)
    while batch := list(islice(rows, size)):
        yield batch


def part_rows(paths, columns=None):
    for path in paths:
        for batch in pq.ParquetFile(path).iter_batches(batch_size=8192, columns=columns):
            yield from batch.to_pylist()


def write_feature_part(path, rows):
    fields = arrow_schema(schema.CAUSAL)
    splits = Counter()
    with pq.ParquetWriter(path, fields) as writer:
        for batch in chunks(rows):
            table = pa.Table.from_pylist([dict(zip(fields.names, row)) for row in batch], schema=fields)
            writer.write_table(table)
            splits.update(table["split"].to_pylist())
    return splits


def parquet_count(path):
    return sum(pq.ParquetFile(p).metadata.num_rows for p in path.rglob("*.parquet"))


def new_build(root):
    build = root / "builds" / uuid4().hex
    build.mkdir(parents=True)
    return build


def publish(build, manifest, lakehouse_root=None):
    if lakehouse_root is not None:
        base = Path(lakehouse_root)
    else:
        parent_root = build.parent.parent
        base = parent_root.parent.parent if parent_root.parent.name == "gold" else parent_root.parent
    disk_manifest = strip_abs_paths_for_disk(manifest, base)
    content = encoded(disk_manifest)
    atomic_write(build / "manifest.json", content)
    atomic_write(build.parent.parent / "manifest.json", content)
    return resolve_manifest(disk_manifest, base)


class LocalAdapter:
    def __init__(
        self,
        raw,
        lakehouse,
        reference,
        static_db,
        serving_db,
        dataset,
        workers,
        max_route_events=None,
        *,
        train_rounds: int = 300,
        train_max_depth: int = 4,
        train_device: str = "cpu",
        train_use_validation: bool = True,
        logger=None,
    ):
        self.raw = raw
        self.root = lakehouse
        self.reference = reference
        self.static_db = static_db
        self.serving_db = serving_db
        self.dataset = dataset
        if max_route_events is not None and max_route_events < 1:
            raise ValueError("max_route_events must be positive")
        self.max_route_events = max_route_events
        self.train_rounds = int(train_rounds)
        self.train_max_depth = int(train_max_depth)
        self.train_device = str(train_device)
        self.train_use_validation = bool(train_use_validation)
        self.logger = logger
        set_process_below_normal_priority()
        self.workers = recommend_workers(workers, per_worker_ram_gb=0.6, min_free_ram_gb=1.5, max_cpu_frac=0.75)

    def _log(self, msg: str, *args) -> None:
        if self.logger is not None:
            self.logger.info(msg, *args)

    def pin(self, product, inputs):
        if product == "silver" and "baseline" in inputs:
            silver_manifest_path = inputs["baseline"].get("silver_manifest_path")
            if silver_manifest_path and Path(silver_manifest_path).is_file():
                path = Path(silver_manifest_path)
            else:
                path = Path(resolve_manifest(inputs["baseline"], self.root)["silver_manifest_path"])
        elif product == "features":
            path = self.root / "gold" / "causal_features" / "manifest.json"
        elif product == "train":
            path = self.root / "models" / "manifest.json"
        else:
            directory = self.root / ("silver" if product == "silver" else "gold/agg_segment_travel_times")
            path = directory / "manifest.json"
        return resolve_manifest(json.loads(path.read_text(encoding="utf-8")), self.root)

    @staticmethod
    def pinned_reference(source):
        snap_dir = Path(source["snapshot_path"])
        ref_path = snap_dir / "audit" / "reference.json"
        if not ref_path.is_file():
            ref_path = snap_dir / "reference.json"
        content = ref_path.read_bytes()
        if digest(content) != source["reference_sha256"]:
            raise ValueError("reference hash mismatch")
        return json.loads(content)

    def silver(self, spec, inputs):
        import orjson

        t_stage = time.monotonic()
        build = new_build(self.root / "silver")
        data_dir = build / "data"
        audit_dir = build / "audit"
        output = data_dir / "route_projected_telemetry"
        output.mkdir(parents=True)
        audit_dir.mkdir(parents=True)
        self._log("[silver] START build=%s raw=%s silver_out=%s", build, self.raw, output)
        counts = Counter()
        engines = set()
        batches = []
        bus_bufs: dict[int, list[bytes]] = {}
        route_files: dict[int, Path] = {}
        route_handles: dict[int, Any] = {}
        reject_rows: list[dict] = []
        incident_reject_rows: list[dict] = []
        lineage_schema = pa.schema([
            ("event_id", pa.string()), ("route_id", pa.int64()), ("route_code", pa.string()),
            ("vehicle_id", pa.int64()), ("observed_ms", pa.int64()), ("captured_ms", pa.int64()),
            ("lat", pa.float64()), ("lon", pa.float64()), ("batch_id", pa.string()),
            ("raw_json", pa.string()), ("batch_ids", pa.list_(pa.string())),
        ])
        reject_schema = pa.schema([
            ("reason", pa.string()), ("event_id", pa.string()),
            ("batch_id", pa.string()), ("raw_json", pa.string()),
        ])
        inc_reject_schema = pa.schema([
            ("reason", pa.string()), ("batch_id", pa.string()), ("raw_json", pa.string()),
        ])
        session_schema = pa.schema([
            ("route_id", pa.int64()), ("vehicle_id", pa.int64()),
            ("session_start_ms", pa.int64()), ("session_end_ms", pa.int64()),
            ("input_events", pa.int64()),
        ])
        silver_fields = arrow_schema(schema.SILVER + (("dt", "string", True),))

        def flush_route_buf(rid: int, tmp_dir: Path, stack: ExitStack) -> None:
            buf = bus_bufs.get(rid)
            if not buf:
                return
            handle = route_handles.get(rid)
            if handle is None:
                rpath = tmp_dir / f"r_{rid}.ndjson"
                route_files[rid] = rpath
                handle = stack.enter_context(rpath.open("wb", buffering=1024 * 1024))
                route_handles[rid] = handle
            handle.write(b"".join(buf))
            buf.clear()

        def flush_rejects(writer, rows, sch):
            if not rows:
                return
            writer.write_table(pa.Table.from_pylist(rows, schema=sch))
            rows.clear()

        def read_raw_batch(path: Path):
            category = path.parent.name
            logical_path = "raw_data/" + path.relative_to(self.raw).as_posix()
            with path.open("rb") as stream:
                raw = stream.read(MAX_BATCH_BYTES + 1)
            if len(raw) > MAX_BATCH_BYTES:
                raise ValueError("raw batch exceeds byte limit: " + logical_path)
            sha = digest(raw)
            bid = batch_identity(self.dataset, logical_path, sha)
            return category, logical_path, sha, bid, raw

        with TemporaryDirectory(dir=build) as tmp, closing(sqlite3.connect(Path(tmp) / "incidents.db")) as inc_db:
            tmp_dir = Path(tmp)
            inc_db.execute("PRAGMA journal_mode=OFF")
            inc_db.execute("PRAGMA synchronous=OFF")
            inc_db.execute("PRAGMA temp_store=MEMORY")
            inc_db.execute("PRAGMA cache_size=-32768")
            inc_db.execute("CREATE TABLE incidents(id TEXT, obs_id TEXT, raw TEXT, batch TEXT, PRIMARY KEY(obs_id, batch))")

            raw_paths = [p for p in sorted(self.raw.glob("*/*/*.jsonl")) if p.parent.name in ("bus", "incidents", "traffic")]
            cat_counts = Counter(p.parent.name for p in raw_paths)
            self._log(
                "[silver] tmp=%s raw_files=%d (bus=%d incidents=%d traffic=%d)",
                tmp_dir, len(raw_paths), cat_counts["bus"], cat_counts["incidents"], cat_counts["traffic"],
            )
            t_raw = time.monotonic()
            with (
                pq.ParquetWriter(audit_dir / "rejects.parquet", reject_schema, compression="zstd") as rej_writer,
                pq.ParquetWriter(audit_dir / "incident_rejects.parquet", inc_reject_schema, compression="zstd") as irej_writer,
            ):
                with ExitStack() as route_stack, ThreadPoolExecutor(max_workers=8) as io_pool:
                    raw_batches = list(chunks(raw_paths, 64))
                    for bi, batch_paths in enumerate(raw_batches, 1):
                        for category, logical_path, sha, bid, raw in io_pool.map(read_raw_batch, batch_paths):
                            batches.append(dict(batch_id=bid, path=logical_path, content_sha256=sha, category=category))
                            if category == "traffic":
                                continue
                            inc_batch: list[tuple[str, str, str]] = []
                            for kind, row in silver.normalize_batch(category, raw, bid, self.reference):
                                counts["raw_" + category] += 1
                                if kind == "reject":
                                    if category == "bus":
                                        reject_rows.append(dict(
                                            reason=row.get("reason"), event_id=row.get("event_id"),
                                            batch_id=row.get("batch_id"), raw_json=row.get("raw_json"),
                                        ))
                                        if len(reject_rows) >= 8192:
                                            flush_rejects(rej_writer, reject_rows, reject_schema)
                                    else:
                                        incident_reject_rows.append(dict(
                                            reason=row.get("reason"), batch_id=row.get("batch_id"),
                                            raw_json=row.get("raw_json"),
                                        ))
                                        if len(incident_reject_rows) >= 8192:
                                            flush_rejects(irej_writer, incident_reject_rows, inc_reject_schema)
                                    counts["reject_" + category] += 1
                                elif category == "bus":
                                    rid = row["route_id"]
                                    buf = bus_bufs.get(rid)
                                    if buf is None:
                                        buf = []
                                        bus_bufs[rid] = buf
                                    buf.append(orjson.dumps((
                                        row["vehicle_id"], row["observed_ms"], row["event_id"],
                                        row["captured_ms"], row["lat"], row["lon"],
                                        row["route_code"], row["batch_id"], row["raw_json"],
                                    )) + b"\n")
                                    if len(buf) >= 8192:
                                        flush_route_buf(rid, tmp_dir, route_stack)
                                else:
                                    inc_batch.append((str(orjson.loads(row["raw_json"])["incident_id"]), row["observation_id"], row["raw_json"], bid))
                            if inc_batch:
                                inc_db.executemany("INSERT OR IGNORE INTO incidents VALUES(?,?,?,?)", inc_batch)
                        if bi == len(raw_batches) or bi % 10 == 0:
                            self._log(
                                "[silver] raw chunk %d/%d | files=%d/%d | bus=%d inc=%d | %.1fs",
                                bi, len(raw_batches), len(batches), len(raw_paths),
                                counts["raw_bus"], counts["raw_incidents"], time.monotonic() - t_raw,
                            )
                    for rid in list(bus_bufs):
                        flush_route_buf(rid, tmp_dir, route_stack)
                    route_handles.clear()
                    bus_bufs.clear()
                inc_db.commit()
                if not any(b["category"] == "bus" for b in batches):
                    raise ValueError("no bus batches in selected input")

                # Per-route in-memory dedup + sort avoids global disk external sort across 48 routes.
                # Match exact merge_bus semantics: keep min((captured_ms, raw_json, batch_id)) and union batch_ids.
                def load_unique_route(rid: int):
                    rpath = route_files[rid]
                    dedup: dict[str, tuple] = {}
                    batch_sets: dict[str, set[str]] = {}
                    with rpath.open("rb") as rf:
                        for line in rf:
                            rec = orjson.loads(line)
                            vid, obs_ms, ev_id, cap_ms, lat, lon, r_code, b_id, raw_j = rec
                            prev = dedup.get(ev_id)
                            if prev is None:
                                dedup[ev_id] = (vid, obs_ms, ev_id, cap_ms, lat, lon, r_code, b_id, raw_j)
                                batch_sets[ev_id] = {b_id}
                            else:
                                batch_sets[ev_id].add(b_id)
                                if (cap_ms, raw_j, b_id) < (prev[3], prev[8], prev[7]):
                                    dedup[ev_id] = (vid, obs_ms, ev_id, cap_ms, lat, lon, r_code, b_id, raw_j)
                    rpath.unlink(missing_ok=True)
                    ordered_items = sorted(dedup.values(), key=lambda t: (t[0], t[1], t[2]))
                    rows_out = [
                        (
                            (rid, t[0], t[1], t[2]),
                            dict(
                                event_id=t[2], route_id=rid, route_code=t[6], vehicle_id=t[0],
                                observed_ms=t[1], captured_ms=t[3], lat=t[4], lon=t[5],
                                batch_id=t[7], raw_json=t[8], batch_ids=sorted(batch_sets[t[2]]),
                            ),
                        )
                        for t in ordered_items
                    ]
                    return rows_out

                def project_one(session_args):
                    route_id, vehicle_id, rows = session_args
                    return silver.project_vehicle_session(route_id, vehicle_id, rows, self.reference, spec=spec)

                with (
                    pq.ParquetWriter(audit_dir / "event_lineage.parquet", lineage_schema, compression="zstd") as lin_writer,
                    pq.ParquetWriter(audit_dir / "sessions.parquet", session_schema, compression="zstd") as ses_writer,
                ):
                    part_idx = 0
                    sorted_rids = sorted(route_files)
                    if self.workers > 1:
                        silver._get_reference_cache(self.reference)
                    with ThreadPoolExecutor(max(self.workers, 1)) as pool:
                        for ri, rid in enumerate(sorted_rids, 1):
                            t_rt = time.monotonic()
                            check_memory_pressure(label="local_silver")
                            route_events = load_unique_route(rid)
                            counts["unique"] += len(route_events)
                            r_code = route_events[0][1]["route_code"] if route_events else str(rid)
                            lin_rows = [row for _, row in route_events]
                            for batch in chunks(lin_rows, 16384):
                                lin_writer.write_table(pa.Table.from_pylist(batch, schema=lineage_schema))
                            del lin_rows

                            sessions_iter = silver.iter_vehicle_sessions(route_events, MAX_SESSION_EVENTS)
                            if self.workers > 1:
                                proj_iter = (
                                    s
                                    for session_chunk in chunks(sessions_iter, max(self.workers * 16, 64))
                                    for s in pool.map(project_one, session_chunk)
                                )
                            else:
                                proj_iter = (project_one(sa) for sa in sessions_iter)

                            route_accepted: list[dict] = []
                            route_rej = 0
                            ses_rows: list[dict] = []
                            for session in proj_iter:
                                ses_rows.append({
                                    k: session[k]
                                    for k in ("route_id", "vehicle_id", "session_start_ms", "session_end_ms", "input_events")
                                })
                                engines.add(session["engine"])
                                for rejected in session["rejected"]:
                                    reject_rows.append(dict(
                                        reason=rejected.get("reason"), event_id=rejected.get("event_id"),
                                        batch_id=rejected.get("batch_id"), raw_json=rejected.get("raw_json"),
                                    ))
                                    if len(reject_rows) >= 8192:
                                        flush_rejects(rej_writer, reject_rows, reject_schema)
                                    counts["projection_reject"] += 1
                                    route_rej += 1
                                route_accepted.extend(session["rows"])
                            if ses_rows:
                                ses_writer.write_table(pa.Table.from_pylist(ses_rows, schema=session_schema))
                            if route_accepted:
                                for batch in chunks(route_accepted, 65536):
                                    table = pa.Table.from_pylist(batch, schema=silver_fields)
                                    ds.write_dataset(
                                        table, output, format="parquet", partitioning=["route_code", "dt"],
                                        partitioning_flavor="hive", basename_template=f"part-{part_idx}-{{i}}.parquet",
                                        existing_data_behavior="overwrite_or_ignore",
                                    )
                                    part_idx += 1
                                    counts["accepted"] += len(batch)
                            self._log(
                                "[silver] route %d/%d code=%s (id=%d) unique=%d accepted=%d rej=%d %.2fs",
                                ri, len(sorted_rids), r_code, rid,
                                len(route_events), len(route_accepted), route_rej, time.monotonic() - t_rt,
                            )
                flush_rejects(rej_writer, reject_rows, reject_schema)
                flush_rejects(irej_writer, incident_reject_rows, inc_reject_schema)

            # Store each canonical observation once, with all its source batches.
            obs_schema = pa.schema([("observation_id", pa.string()), ("raw_json", pa.string()),
                                    ("batch_ids", pa.list_(pa.string()))])
            obs_dir = data_dir / "incident_observations"
            obs_dir.mkdir(parents=True)
            with pq.ParquetWriter(obs_dir / "part.parquet", obs_schema) as writer:
                ordered = inc_db.execute("SELECT obs_id, raw, batch FROM incidents ORDER BY id, raw, batch")
                observations = (dict(raw_json=raw, observation_id=obs_id, batch_ids=[b for _, _, b in group])
                                for (obs_id, raw), group in groupby(ordered, key=lambda r: (r[0], r[1])))
                for rows in chunks(observations):
                    writer.write_table(pa.Table.from_pylist(rows, schema=obs_schema))
                    counts["observations"] += len(rows)

        if parquet_count(output) != counts["accepted"] or counts["accepted"] + counts["projection_reject"] != counts["unique"]:
            raise ValueError("Silver output row accounting mismatch")
        codes = sorted(p.name.split("=", 1)[1] for p in output.glob("route_code=*"))
        meta = features.build_route_feature_metadata(self.reference, codes, [], codes)
        facts_dir = data_dir / "fact_route_tomtom_incidents"
        facts_dir.mkdir(parents=True)
        incident_schema = _silver_incident_arrow_schema()
        observations = (orjson.loads(r["raw_json"]) for r in part_rows([obs_dir / "part.parquet"]))
        for index, facts in enumerate(features.incident_fact_batches(observations, meta)):
            if not facts:
                continue
            table = pa.Table.from_pylist([dict(zip(SILVER_INCIDENT_COLUMNS, f)) for f in facts], schema=incident_schema)
            ds.write_dataset(table, facts_dir, format="parquet", partitioning=["route_code"], partitioning_flavor="hive",
                             basename_template=f"part-{index}-{{i}}.parquet", existing_data_behavior="overwrite_or_ignore")
        fact_count = parquet_count(facts_dir)
        atomic_write(audit_dir / "reference.json", encoded(self.reference))
        self._log(
            "[silver] DONE id=%s raw_bus=%d unique=%d accepted=%d rej=%d obs=%d inc_facts=%d "
            "engines=%s facts_out=%s %.2fs",
            build.name, counts["raw_bus"], counts["unique"], counts["accepted"],
            counts["reject_bus"] + counts["projection_reject"], counts["observations"], fact_count,
            sorted(engines), facts_dir, time.monotonic() - t_stage,
        )
        return publish(build, stage_manifest("silver", spec, engines, build_id=build.name, snapshot_id=build.name,
            silver_path=str(output), snapshot_path=str(build), source_manifests=batches,
            reference_sha256=digest(encoded(self.reference)), accepted_bus_rows=counts["accepted"],
            raw_bus_rows=counts["raw_bus"], unique_bus_events=counts["unique"],
            rejected_bus_normalize=counts["reject_bus"], incident_observations=counts["observations"],
            rejected_rows=counts["reject_bus"] + counts["projection_reject"],
            raw_incident_rows=counts["raw_incidents"], rejected_incidents=counts["reject_incidents"],
            duplicate_bus_observations=counts["raw_bus"] - counts["reject_bus"] - counts["unique"],
            incident_facts_path=str(facts_dir), incident_fact_rows=fact_count), self.root)

    def check_route_size(self, parts):
        if self.max_route_events is not None:
            total = sum(pq.ParquetFile(p).metadata.num_rows for p in parts)
            if total > self.max_route_events:
                raise ValueError(f"route has {total} rows, exceeding local limit {self.max_route_events}")

    def baseline(self, spec, inputs):
        t_stage = time.monotonic()
        source = inputs["silver"]
        routes = sorted(Path(source["silver_path"]).glob("route_code=*"))
        if not routes:
            raise ValueError("no Silver routes for baseline")
        shapes, stations = baseline.build_reference_lookup(self.pinned_reference(source))
        build = new_build(self.root / "gold" / "agg_segment_travel_times")
        data = build / "data"
        data.mkdir()
        fields = arrow_schema(schema.BASELINE)
        self._log(
            "[baseline] START build=%s silver=%s out=%s routes=%d fit_end=%s train_end=%s",
            build, source["silver_path"], data, len(routes), spec.fit_end_date, spec.train_end_date,
        )

        def write_route(route):
            code = route.name.split("=", 1)[1]
            parts = sorted(p for p in route.glob("dt=*/*.parquet") if spec.includes_fit(p.parent.name[3:]))
            self.check_route_size(parts)
            columns = ["vehicle_id", "direction", "device_epoch_s", "s_bus_m"]
            rows = []
            for p in parts:
                dt_str = p.parent.name[3:]
                tbl = pq.read_table(p, columns=columns)
                if tbl.num_rows == 0:
                    continue
                v_col = tbl["vehicle_id"].to_pylist()
                d_col = tbl["direction"].to_pylist()
                e_col = tbl["device_epoch_s"].to_pylist()
                s_col = tbl["s_bus_m"].to_pylist()
                rows.extend(zip(v_col, d_col, e_col, s_col, (dt_str,) * tbl.num_rows))
            engines = set()
            cells = baseline.compute_route_baseline(
                code, rows, shapes, stations, spec.fit_end_date, engines.add, train_end_date=spec.train_end_date
            )
            if cells:
                cols = list(zip(*cells))
                table = pa.Table.from_arrays(
                    [pa.array(cols[i], type=fields.field(i).type) for i in range(len(fields))],
                    schema=fields,
                )
            else:
                table = pa.Table.from_arrays([pa.array([], type=f.type) for f in fields], schema=fields)
            pq.write_table(table, data / f"part-{code}.parquet")
            return Counter(table["quality_tier"].to_pylist()), engines

        tiers, engines = Counter(), set()
        with ThreadPoolExecutor(self.workers) as pool:
            for bi, (counts, used) in enumerate(pool.map(write_route, routes), 1):
                check_memory_pressure(label="local_baseline")
                tiers.update(counts)
                engines.update(used)
                if bi == len(routes) or bi % 12 == 0:
                    self._log("[baseline] progress %d/%d routes (tiers=%s)", bi, len(routes), dict(tiers))
        total = parquet_count(data)
        validate_counts(tiers, total, range(4))
        self._log(
            "[baseline] DONE id=%s rows=%d tiers=%s engines=%s %.2fs",
            build.name, total, dict(tiers), sorted(engines), time.monotonic() - t_stage,
        )
        return publish(build, stage_manifest("baseline", spec, engines, build_id=build.name,
            snapshot_id=source["snapshot_id"], reference_sha256=source["reference_sha256"], fit_end_date=spec.fit_end_date,
            train_end_date=spec.train_end_date, test_start_date=spec.test_start,
            silver_manifest_path=str(Path(source["snapshot_path"]) / "manifest.json"),
            routes=[r.name.split("=",1)[1] for r in routes], row_count=total, tier_counts=tiers, gold_data_path=str(data)),
            self.root)

    def features(self, spec, inputs):
        t_stage = time.monotonic()
        source, base = inputs["silver"], inputs["baseline"]
        build = new_build(self.root / "gold" / "causal_features")
        data = build / "data"
        audit_dir = build / "audit"
        data.mkdir()
        audit_dir.mkdir()
        silver_root = Path(source["silver_path"])
        parts = sorted(p for p in silver_root.glob("route_code=*/dt=*/*.parquet") if spec.includes_features(p.parent.name[3:])
                       and (spec.selected_features is None or p.parent.parent.name[11:] in spec.selected_features))
        routes = sorted({p.parent.parent.name.split("=",1)[1] for p in parts})
        if not routes:
            raise ValueError("no Silver routes in chosen feature window")
        self._log(
            "[features] START build=%s silver=%s baseline=%s out=%s routes=%d silver_parts=%d",
            build, silver_root, base["gold_data_path"], data, len(routes), len(parts),
        )
        baseline_rows = list(part_rows(sorted(Path(base["gold_data_path"]).glob("*.parquet"))))
        catalog = sorted({row["route_code"] for row in baseline_rows})
        meta = features.build_route_feature_metadata(self.pinned_reference(source), routes, baseline_rows, catalog)
        _, start, end = features.incident_window(spec.from_day, spec.to_day)
        facts_root = Path(source["incident_facts_path"])
        splits, engines = Counter(), set()

        def process_route(route):
            route_parts = [p for p in parts if p.parent.parent.name == "route_code=" + route]
            self.check_route_size(route_parts)
            by_dir = {0: [], 1: []}
            for record in part_rows(sorted((facts_root / f"route_code={route}").glob("*.parquet"))):
                record["route_code"] = route
                fact = tuple(record[c] for c in SILVER_INCIDENT_COLUMNS)
                for _, (direction, interval) in features.window_interval(fact, start, end):
                    by_dir[direction].append(interval)
            route_engines = set()
            feat_cols = ["direction", "device_epoch_s", "s_bus_m", "vehicle_id", "lat", "lon", "plate"]
            silver_table = (
                pa.concat_tables([pq.read_table(p, columns=feat_cols) for p in route_parts])
                if route_parts else None
            )
            col_res = features.compute_route_features_table(
                route,
                silver_table,
                by_dir,
                meta,
                fit_end_date=spec.fit_end_date,
                validation_epoch=spec.validation_epoch,
                test_epoch=spec.test_epoch,
                cadence_sec=spec.forecast_every,
                record_engine=route_engines.add,
            )
            if col_res is not None:
                table, split_map = col_res
                pq.write_table(table, data / f"{route}.parquet")
                counts = Counter(split_map)
            else:
                rows = features.compute_route_features(route, part_rows(route_parts), by_dir, meta,
                    fit_end_date=spec.fit_end_date, validation_epoch=spec.validation_epoch, test_epoch=spec.test_epoch,
                    cadence_sec=spec.forecast_every, record_engine=route_engines.add)
                counts = write_feature_part(data / f"{route}.parquet", rows)
            atomic_write(data / f"{route}.json", encoded(dict(route_code=route, rows=sum(counts.values()))))
            return counts, route_engines

        if self.workers > 1 and len(routes) > 1:
            with ThreadPoolExecutor(self.workers) as pool:
                for fi, (route, (counts, used)) in enumerate(zip(routes, pool.map(process_route, routes)), 1):
                    check_memory_pressure(label="local_features")
                    splits.update(counts)
                    engines.update(used)
                    self._log("[features] route %d/%d code=%s rows=%d splits=%s", fi, len(routes), route, sum(counts.values()), dict(counts))
        else:
            for fi, route in enumerate(routes, 1):
                check_memory_pressure(label="local_features")
                counts, used = process_route(route)
                splits.update(counts)
                engines.update(used)
                self._log("[features] route %d/%d code=%s rows=%d splits=%s", fi, len(routes), route, sum(counts.values()), dict(counts))
        total = parquet_count(data)
        validate_counts(splits, total, features.SPLIT_NAMES)
        self._log(
            "[features] DONE id=%s rows=%d splits=%s engines=%s %.2fs",
            build.name, total, dict(splits), sorted(engines), time.monotonic() - t_stage,
        )
        atomic_write(audit_dir / "feature_inputs.json", encoded(dict(input_mode="busmap_silver",
            baseline_fit_end_date=spec.fit_end_date, baseline_build_id=base["build_id"], **dict(spec.manifest(), routes=routes))))
        return publish(build, stage_manifest("features", spec, engines, build_id=build.name, snapshot_id=source["snapshot_id"],
            baseline_build_id=base["build_id"], row_count=total, split_counts=splits, routes=routes, data_path=str(data)),
            self.root)

    def train(self, spec, inputs):
        import shutil
        from modules.eta.training.partition_checkpoint_fitter import run as fit_model

        source, base, feat = inputs["silver"], inputs["baseline"], inputs["features"]
        if base.get("snapshot_id") != source["snapshot_id"]:
            raise ValueError("baseline and Silver snapshot mismatch")
        if feat.get("baseline_build_id") != base["build_id"]:
            raise ValueError("features and baseline build mismatch")
        if feat.get("snapshot_id") != source["snapshot_id"]:
            raise ValueError("features and Silver snapshot mismatch")

        feat_data_dir = Path(feat["data_path"])
        feat_build_dir = feat_data_dir.parent
        feat_spec = feat.get("spec") if isinstance(feat.get("spec"), dict) else {}
        build = new_build(self.root / "models")
        artifact_dir = build / "artifact"
        eval_dir = build / "eval"
        t_stage = time.monotonic()
        self._log(
            "[train] START build=%s features_dir=%s device=%s rounds=%d max_depth=%d use_validation=%s",
            build, feat_data_dir, self.train_device, self.train_rounds, self.train_max_depth, self.train_use_validation,
        )
        extra_prov = {
            "snapshot_id": source["snapshot_id"],
            "baseline_build_id": base["build_id"],
            "features_build_id": feat["build_id"],
            "baseline_fit_end_date": base["fit_end_date"],
            "from_day": feat_spec.get("from_day", spec.from_day),
            "to_day": feat_spec.get("to_day", spec.to_day),
            "routes": list(feat["routes"]),
        }
        try:
            model_meta = fit_model(
                feat_build_dir,
                rounds=self.train_rounds,
                max_depth=self.train_max_depth,
                features_dir=feat_data_dir,
                use_validation=self.train_use_validation,
                device=self.train_device,
                output_dir=artifact_dir,
                eval_dir=eval_dir,
                extra_provenance=extra_prov,
            )
        except BaseException:
            shutil.rmtree(build, ignore_errors=True)
            raise
        stage_doc = strip_abs_paths_for_disk(
            stage_manifest(
                "train",
                spec,
                ["xgboost"],
                build_id=build.name,
                snapshot_id=source["snapshot_id"],
                baseline_build_id=base["build_id"],
                features_build_id=feat["build_id"],
                baseline_fit_end_date=base["fit_end_date"],
                routes=list(feat["routes"]),
                model_dir=str(artifact_dir),
                model_sha256=model_meta["hashes"]["model"],
                best_iteration=model_meta["best_iteration"],
                early_stopped_on_test=model_meta["early_stopped_on_test"],
                evaluation=model_meta["evaluation"]["overall"],
            ),
            self.root,
        )
        content = encoded(stage_doc)
        atomic_write(build / "manifest.json", content)
        atomic_write(self.root / "models" / "manifest.json", content)
        self._log(
            "[train] DONE id=%s best_iter=%s early_stopped_on_test=%s overall=%s %.2fs",
            build.name, model_meta["best_iteration"], model_meta["early_stopped_on_test"],
            model_meta["evaluation"]["overall"], time.monotonic() - t_stage,
        )
        return resolve_manifest(stage_doc, self.root)

    def serving(self, spec, inputs):
        t_stage = time.monotonic()
        if digest(encoded(self.reference)) != inputs["baseline"]["reference_sha256"]:
            raise ValueError("serving reference differs from pinned Gold baseline")
        self._log("[serving] START gold=%s out_db=%s", inputs["baseline"]["gold_data_path"], self.serving_db)
        res = sync_gold_to_serving_db(
            source_db=self.static_db,
            output_db=self.serving_db,
            gold_parquet_dir=Path(inputs["baseline"]["gold_data_path"]),
            fit_end_date=spec.fit_end_date,
            train_end_date=spec.train_end_date,
            test_start_date=spec.test_start,
        )
        self._log("[serving] DONE out_db=%s build_id=%s fit_end=%s %.2fs", self.serving_db, res.get("build_id"), res.get("fit_end_date"), time.monotonic() - t_stage)
        return res
