"""Continuous end-to-end Batch reprocessing pipeline and workspace garbage collection."""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
from typing import Any, Dict, List, Optional, Sequence, Set

from config.system_config import CONFIG_FILE, HF_DATASET_ID
from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs
from modules.lakehouse.hdfs.reference_export import load_reference
from modules.lakehouse.layout import (
    DataLayout,
    WindowPolicy,
    cleanup_temp_artifacts,
    discover_raw_days,
)
from modules.lakehouse.local_adapter import LocalAdapter
from modules.lakehouse.pipeline.spec import FORECAST_SECONDS, PipelineSpec, resolve_routes, run_pipeline
from modules.lakehouse.release_bundle import (
    ServingReleaseError,
    _validate_release_id,
    cleanup_releases,
    package_release,
    publish_release,
    read_current_pointer,
)

ROOT = Path(__file__).resolve().parents[2]


def _read_json_dict(path: Path, label: str) -> Dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ServingReleaseError(f"corrupt {label} at {path}: {exc}") from exc
    if not isinstance(doc, dict):
        raise ServingReleaseError(f"{label} at {path} must be a JSON object")
    return doc


def _protected_build_ids(layout: DataLayout) -> tuple[Dict[str, Set[str]], Set[str]]:
    protected: Dict[str, Set[str]] = {
        "silver": set(),
        "baseline": set(),
        "features": set(),
        "models": set(),
    }
    protected_rel_ids: Set[str] = set()
    layer_pointers = (
        ("silver", layout.silver_dir / "manifest.json"),
        ("baseline", layout.baseline_dir / "manifest.json"),
        ("features", layout.features_dir / "manifest.json"),
        ("models", layout.models_dir / "manifest.json"),
    )
    for key, ptr_file in layer_pointers:
        if ptr_file.is_file():
            doc = _read_json_dict(ptr_file, f"{key} manifest")
            if doc.get("build_id"):
                protected[key].add(str(doc["build_id"]))
            if key == "baseline" and doc.get("snapshot_id"):
                protected["silver"].add(str(doc["snapshot_id"]))
            if key == "features":
                if doc.get("snapshot_id"):
                    protected["silver"].add(str(doc["snapshot_id"]))
                if doc.get("baseline_build_id"):
                    protected["baseline"].add(str(doc["baseline_build_id"]))
            if key == "models":
                if doc.get("snapshot_id"):
                    protected["silver"].add(str(doc["snapshot_id"]))
                if doc.get("baseline_build_id"):
                    protected["baseline"].add(str(doc["baseline_build_id"]))
                if doc.get("features_build_id"):
                    protected["features"].add(str(doc["features_build_id"]))

    protected_model_shas: Set[str] = set()
    if layout.current_pointer.exists():
        ptr = read_current_pointer(layout.data_root)
        if ptr:
            active_rid = str(ptr["release_id"])
            protected_rel_ids.add(active_rid)
            if ptr.get("previous_release_id"):
                # Keep previous release bundle in data/releases/ for instant rollback;
                # releases/ is self-contained, so old lakehouse builds do not need pinning.
                protected_rel_ids.add(str(ptr["previous_release_id"]))
            rel_dir = layout.releases_dir / active_rid
            rm_file = rel_dir / "release_manifest.json"
            if rm_file.is_file():
                rm = _read_json_dict(rm_file, f"release_manifest({active_rid})")
                if rm.get("snapshot_id"):
                    protected["silver"].add(str(rm["snapshot_id"]))
                if rm.get("baseline_build_id"):
                    protected["baseline"].add(str(rm["baseline_build_id"]))
                if rm.get("features_build_id"):
                    protected["features"].add(str(rm["features_build_id"]))
                if rm.get("model_build_id"):
                    protected["models"].add(str(rm["model_build_id"]))
                if rm.get("model_sha256"):
                    protected_model_shas.add(str(rm["model_sha256"]))
            model_meta = rel_dir / "model" / "manifest.json"
            if model_meta.is_file():
                mm = _read_json_dict(model_meta, f"model manifest({active_rid})")
                prov = mm.get("provenance")
                if isinstance(prov, dict):
                    if prov.get("snapshot_id"):
                        protected["silver"].add(str(prov["snapshot_id"]))
                    if prov.get("baseline_build_id"):
                        protected["baseline"].add(str(prov["baseline_build_id"]))
                    if prov.get("features_build_id"):
                        protected["features"].add(str(prov["features_build_id"]))

    models_builds = layout.models_dir / "builds"
    if models_builds.is_dir() and (protected["features"] or protected_model_shas):
        for entry in sorted(models_builds.iterdir()):
            sm_file = entry / "manifest.json"
            if entry.is_dir() and sm_file.is_file():
                sm = _read_json_dict(sm_file, f"models manifest({entry.name})")
                if (
                    (sm.get("features_build_id") and str(sm["features_build_id"]) in protected["features"])
                    or (sm.get("model_sha256") and str(sm["model_sha256"]) in protected_model_shas)
                ):
                    protected["models"].add(entry.name)

    return protected, protected_rel_ids


def _clean_incomplete_layer_builds(layout: DataLayout) -> tuple[List[str], Dict[str, List[Path]]]:
    removed_incomplete: List[str] = []
    complete_by_layer: Dict[str, List[Path]] = {}
    layers = (
        ("silver", layout.silver_dir, ("manifest.json",)),
        ("baseline", layout.baseline_dir, ("manifest.json",)),
        ("features", layout.features_dir, ("manifest.json",)),
        ("models", layout.models_dir, ("manifest.json", "artifact/model.json", "artifact/manifest.json")),
    )
    for key, layer_dir, markers in layers:
        builds_dir = layer_dir / "builds"
        complete: List[Path] = []
        if builds_dir.is_dir():
            for entry in sorted(builds_dir.iterdir()):
                if not entry.is_dir():
                    continue
                is_complete = all((entry / m).is_file() for m in markers)
                if not is_complete:
                    shutil.rmtree(entry, ignore_errors=True)
                    if not entry.exists():
                        removed_incomplete.append(str(entry))
                else:
                    complete.append(entry)
        complete_by_layer[key] = complete
    return removed_incomplete, complete_by_layer


def cleanup_workspace(
    data_root: Path | str,
    *,
    keep_releases: int = 2,
    keep_builds: int = 1,
) -> Dict[str, List[str]]:
    """Clean temp leftovers, incomplete builds, and old builds/releases beyond retention."""
    layout = DataLayout(data_root)
    removed_temps = [str(p) for p in cleanup_temp_artifacts(layout.data_root)]
    for layer_dir in (layout.silver_dir, layout.baseline_dir, layout.features_dir, layout.models_dir):
        if layer_dir.is_dir():
            for orphan in sorted(layer_dir.glob("*.parquet")):
                orphan.unlink(missing_ok=True)
                if not orphan.exists():
                    removed_temps.append(str(orphan))
    protected, protected_rel_ids = _protected_build_ids(layout)
    removed_incomplete, complete_by_layer = _clean_incomplete_layer_builds(layout)

    if layout.releases_dir.is_dir():
        for entry in sorted(layout.releases_dir.iterdir()):
            if (
                entry.is_dir()
                and not entry.name.startswith(".")
                and entry.name not in protected_rel_ids
                and not (entry / "release_manifest.json").is_file()
            ):
                shutil.rmtree(entry, ignore_errors=True)
                if not entry.exists():
                    removed_incomplete.append(str(entry))

    removed_releases = [str(p) for p in cleanup_releases(layout.data_root, keep=keep_releases)]

    removed_builds: List[str] = []
    for key, complete in complete_by_layer.items():
        prot_set = protected[key]
        non_protected = sorted(
            (p for p in complete if p.name not in prot_set),
            key=lambda p: (p.stat().st_mtime, p.name),
            reverse=True,
        )
        present_prot = sum(1 for p in complete if p.name in prot_set)
        extra_keep = max(0, int(keep_builds) - present_prot)
        for old_build in non_protected[extra_keep:]:
            shutil.rmtree(old_build, ignore_errors=False)
            removed_builds.append(str(old_build))

    return {
        "removed_temps": removed_temps,
        "removed_releases": removed_releases,
        "removed_incomplete": removed_incomplete,
        "removed_builds": removed_builds,
    }


def run_continuous_batch(
    data_root: Path | str,
    *,
    mode: str = "local",
    release_mode: str = "full_ml",
    window_policy: Optional[WindowPolicy] = None,
    explicit_window: Optional[Dict[str, Optional[str]]] = None,
    routes: Optional[Sequence[str]] = None,
    all_routes: bool = False,
    publish: bool = True,
    prune: bool = True,
    keep_releases: int = 2,
    keep_builds: int = 1,
    train_rounds: int = 300,
    train_max_depth: int = 4,
    train_device: str = "cpu",
    train_use_validation: bool = True,
    workers: int = 4,
    release_id: Optional[str] = None,
    dataset: str = HF_DATASET_ID,
    forecast_every: float = FORECAST_SECONDS,
    sync_hf: bool = False,
    refresh_raw: bool = False,
    prune_outside_window: bool = False,
) -> Dict[str, Any]:
    """Run continuous end-to-end Batch reprocessing from raw/ under data_root to ServingReleaseBundle."""
    started = time.monotonic()
    if mode not in ("local", "hdfs-spark"):
        raise ValueError(f"unsupported continuous batch mode: {mode!r}")
    if release_mode not in ("baseline_only", "full_ml"):
        raise ValueError(f"unsupported release_mode: {release_mode!r}")

    layout = DataLayout(data_root)
    require_features = release_mode == "full_ml"
    if release_id is not None:
        rid_checked = _validate_release_id(str(release_id))
        if (layout.releases_dir / rid_checked).exists():
            raise ServingReleaseError(f"release already exists: {layout.releases_dir / rid_checked}")

    days = discover_raw_days(layout.raw_dir)
    if explicit_window is not None:
        silver_start = str(explicit_window["silver_start"])
        fit_end_date = str(explicit_window["fit_end_date"])
        if require_features:
            if not explicit_window.get("from_day") or not explicit_window.get("test_start") or not explicit_window.get("to_day"):
                raise ValueError("full_ml explicit_window requires from_day, test_start, and to_day")
            from_day = str(explicit_window["from_day"])
            test_start = str(explicit_window["test_start"])
            to_day = str(explicit_window["to_day"])
            validation_start = explicit_window.get("validation_start")
        else:
            next_day = (date.fromisoformat(fit_end_date) + timedelta(days=1)).isoformat()
            from_day = str(explicit_window.get("from_day") or next_day)
            test_start = str(explicit_window.get("test_start") or next_day)
            to_day = str(explicit_window.get("to_day") or next_day)
            validation_start = explicit_window.get("validation_start")
        win = WindowPolicy.validate_explicit_window(
            silver_start=silver_start,
            fit_end_date=fit_end_date,
            from_day=from_day,
            validation_start=validation_start,
            test_start=test_start,
            to_day=to_day,
            train_end=explicit_window.get("train_end"),
            validation_end=explicit_window.get("validation_end"),
            require_features=require_features,
        )
    else:
        policy = window_policy or WindowPolicy(valid_days=1 if (require_features and train_use_validation) else 0)
        win = policy.resolve(days, require_features=require_features)

    if require_features and train_use_validation and not win.get("validation_start"):
        raise ValueError(
            "full_ml with train_use_validation=True requires non-empty validation_start "
            "(pass valid_days>=1 or explicit validation_start)"
        )

    catalog = json.loads((ROOT / CONFIG_FILE).read_text(encoding="utf-8"))
    selected = resolve_routes(routes, all_routes, catalog)
    stages = ("silver", "baseline", "features", "train", "serving") if require_features else ("silver", "baseline", "serving")
    spec = PipelineSpec(
        stages=stages,
        routes=selected,
        fit_end_date=str(win["fit_end_date"]),
        from_day=win["from_day"],
        to_day=win["to_day"],
        test_start=win["test_start"],
        validation_start=win.get("validation_start"),
        train_end=win.get("train_end"),
        validation_end=win.get("validation_end"),
        forecast_every=forecast_every,
        silver_start=str(win["silver_start"]),
    )

    if mode == "hdfs-spark":
        raise NotImplementedError(
            "End-to-end Spark continuous release packaging requires an active HDFS/Spark cluster; "
            "use scripts/batch.py hdfs ... + sync --snapshot."
        )

    from config.hardware_guard import inspect_hardware
    from modules.lakehouse.run_log import batch_run_log, format_hardware_summary

    required_days = spec.required_days()
    sync_report: Optional[Dict[str, Any]] = None
    with batch_run_log(layout.logs_dir, tag=f"{mode}_{release_mode}") as (log, log_path):
        hw = inspect_hardware(str(layout.data_root))
        log.info("=== BATCH RUN START ===")
        log.info("log_file=%s", log_path)
        log.info("hardware: %s", format_hardware_summary(hw))
        log.info(
            "config: mode=%s release_mode=%s dataset=%s requested_workers=%d "
            "publish=%s prune=%s keep_releases=%d keep_builds=%d "
            "sync_hf=%s refresh_raw=%s prune_raw=%s",
            mode, release_mode, dataset, workers,
            publish, prune, keep_releases, keep_builds,
            sync_hf, refresh_raw, prune_outside_window,
        )
        if require_features:
            log.info(
                "train_config: device=%s rounds=%d max_depth=%d use_validation=%s",
                train_device, train_rounds, train_max_depth, train_use_validation,
            )
        log.info(
            "paths: data_root=%s raw_dir=%s lakehouse_dir=%s releases_dir=%s pointer=%s",
            layout.data_root, layout.raw_dir, layout.lakehouse_dir,
            layout.releases_dir, layout.current_pointer,
        )
        log.info(
            "routes: %s",
            "ALL" if selected is None else f"{len(selected)} ({','.join(selected[:8])}{'...' if len(selected) > 8 else ''})",
        )

        if sync_hf:
            from modules.ingestion.crawler.dataset_sync import sync_dates_from_hf

            log.info("[hf-sync] checking/syncing %d required days (refresh=%s)...", len(required_days), refresh_raw)
            sync_report = sync_dates_from_hf(
                dates=required_days,
                output_dir=layout.raw_dir,
                refresh=refresh_raw,
                prune_extra=False,
                check_remote=True,
            )
            log.info(
                "[hf-sync] already_local=%d incomplete_local=%d downloaded_days=%d moved_files=%d "
                "hash_verified=%d corrupted_fixed=%d missing_on_hf=%s extra_local=%d",
                len(sync_report.get("already_local_days") or []),
                len(sync_report.get("incomplete_local_days") or []),
                len(sync_report.get("download_days") or []),
                sync_report.get("moved_files", 0),
                sync_report.get("hash_verified_files", 0),
                len(sync_report.get("corrupted_files") or []),
                sync_report.get("missing_on_hf_days"),
                len(sync_report.get("extra_local_days") or []),
            )
            days = discover_raw_days(layout.raw_dir)

        present_set = set(days)
        missing_days = [d for d in required_days if d not in present_set]
        avail_range = f"{days[0]}..{days[-1]}" if days else "none"
        train_span = f"{win['from_day']}..{win.get('train_end') or (win.get('validation_start') or win['test_start'])}" if require_features else "skip"
        val_span = f"{win.get('validation_start')}..{win.get('validation_end')}" if (require_features and win.get("validation_start") and win.get("validation_end")) else str(win.get("validation_start"))
        test_span = f"{win['test_start']}..{win['to_day']}" if require_features else "skip"
        log.info(
            "[window] available=%d (%s) required=%d | fit=%s..%s | train=%s | val=%s | test=%s",
            len(days), avail_range, len(required_days),
            win["silver_start"], win["fit_end_date"], train_span, val_span, test_span,
        )
        if missing_days:
            log.warning("[window] missing_days (%d): %s", len(missing_days), missing_days)

        layout.lakehouse_dir.mkdir(parents=True, exist_ok=True)
        try:
            with TemporaryDirectory() as stage_tmp:
                tmp_dir = Path(stage_tmp)
                static_db = tmp_dir / "static_catalog.sqlite"
                staging_serving_db = tmp_dir / "serving_staging.db"
                log.info("[staging] tmp_dir=%s static_db=%s staging_serving_db=%s", tmp_dir, static_db, staging_serving_db)
                gtfs.main(static_db)
                reference = load_reference(static_db)
                log.info(
                    "[reference] routes=%d stations=%d shapes=%d",
                    len(reference.get("routes", {})),
                    len(reference.get("stations", [])),
                    len(reference.get("shapes", {})),
                )
                adapter = LocalAdapter(
                    layout.raw_dir,
                    layout.lakehouse_dir,
                    reference,
                    static_db,
                    staging_serving_db,
                    dataset,
                    workers,
                    train_rounds=train_rounds,
                    train_max_depth=train_max_depth,
                    train_device=train_device,
                    train_use_validation=train_use_validation,
                    logger=log,
                )
                log.info("[pipeline] effective_workers=%d stages=%s", adapter.workers, stages)
                results = run_pipeline(spec, adapter)
                silver_res = results["silver"]
                base_res = results["baseline"]
                feat_res = results.get("features")
                train_res = results.get("train")

                release_dir = package_release(
                    layout.data_root,
                    serving_db_src=staging_serving_db,
                    mode=release_mode,
                    snapshot_id=silver_res["snapshot_id"],
                    baseline_build_id=base_res["build_id"],
                    fit_end_date=base_res["fit_end_date"],
                    routes=base_res["routes"],
                    model_dir_src=train_res["model_dir"] if require_features else None,
                    release_id=release_id,
                )
                log.info("[release] packaged release_dir=%s", release_dir)
        except BaseException:
            log.exception("[batch] FAILED after %.2fs (log_file=%s)", time.monotonic() - started, log_path)
            _clean_incomplete_layer_builds(layout)
            cleanup_temp_artifacts(layout.data_root)
            raise

        release_manifest = _read_json_dict(release_dir / "release_manifest.json", "release_manifest")
        pointer: Optional[Dict[str, Any]] = None
        cleanup_summary: Optional[Dict[str, List[str]]] = None
        pruned_raw_days: List[str] = []
        if publish:
            pointer = publish_release(layout.data_root, release_dir)
            log.info("[publish] switched pointer=%s -> release_id=%s", layout.current_pointer, pointer.get("release_id"))
            if prune:
                cleanup_summary = cleanup_workspace(
                    layout.data_root, keep_releases=keep_releases, keep_builds=keep_builds
                )
                log.info("[cleanup] %s", cleanup_summary)
            if prune_outside_window:
                from modules.ingestion.crawler.dataset_sync import prune_outside_days

                pruned_raw_days = prune_outside_days(layout.raw_dir, keep_days=required_days)
                log.info("[prune-raw] removed %d day(s): %s", len(pruned_raw_days), pruned_raw_days)
        else:
            cleanup_temp_artifacts(layout.data_root)
            log.info("[publish] skipped (no_publish=True); serving pointer unchanged")

        elapsed = round(time.monotonic() - started, 3)
        log.info(
            "[release] id=%s db_sha256=%s model_sha256=%s preflight=PASS published=%s",
            release_dir.name,
            release_manifest.get("db_sha256"),
            release_manifest.get("model_sha256"),
            bool(publish),
        )
        log.info("=== BATCH RUN DONE elapsed=%.2fs log_file=%s ===", elapsed, log_path)

    return {
        "data_root": str(layout.data_root),
        "mode": mode,
        "release_mode": release_mode,
        "window": win,
        "available_days_count": len(days),
        "required_days_count": len(required_days),
        "missing_days": missing_days,
        "sync_report": sync_report,
        "pruned_raw_days": pruned_raw_days,
        "log_path": str(log_path),
        "logic_version": silver_res["logic_version"],
        "snapshot_id": silver_res["snapshot_id"],
        "baseline_build_id": base_res["build_id"],
        "features_build_id": feat_res["build_id"] if feat_res else None,
        "model_build_id": train_res["build_id"] if train_res else None,
        "release_id": release_dir.name,
        "release_dir": str(release_dir),
        "release_manifest": release_manifest,
        "preflight_passed": True,
        "published": bool(publish),
        "pointer": pointer,
        "cleanup": cleanup_summary,
        "elapsed_seconds": elapsed,
    }
