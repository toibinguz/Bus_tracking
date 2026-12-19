"""Unified Batch & ML CLI entrypoint for bus ETA reprocessing and lakehouse operations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _dispatch_module(prog: str, rest: Sequence[str], import_path: str) -> int:
    import importlib

    mod = importlib.import_module(import_path)
    saved_argv = sys.argv
    try:
        sys.argv = [prog, *rest]
        mod.main()
    finally:
        sys.argv = saved_argv
    return 0


def _run_continuous(rest: Sequence[str]) -> int:
    from config.system_config import HF_DATASET_ID
    from modules.lakehouse.continuous_pipeline import run_continuous_batch
    from modules.lakehouse.layout import WindowPolicy

    parser = argparse.ArgumentParser(
        prog="batch.py run",
        description="Run continuous end-to-end Batch reprocessing from raw/ to ServingReleaseBundle.",
    )
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--mode", choices=("local", "hdfs-spark"), default="local")
    parser.add_argument("--release-mode", choices=("full_ml", "baseline_only"), default="full_ml")
    parser.add_argument("--routes", nargs="*")
    parser.add_argument("--all-routes", action="store_true")
    parser.add_argument("--silver-start", default=None)
    parser.add_argument("--fit-end-date", default=None)
    parser.add_argument("--from-day", default=None)
    parser.add_argument("--train-end", default=None)
    parser.add_argument("--validation-start", default=None)
    parser.add_argument("--validation-end", default=None)
    parser.add_argument("--test-start", default=None)
    parser.add_argument("--to-day", default=None)
    parser.add_argument("--sync-hf", action="store_true")
    parser.add_argument("--refresh-raw", action="store_true")
    parser.add_argument("--prune-outside-window", action="store_true")
    parser.add_argument("--fit-days", type=int, default=None)
    parser.add_argument("--valid-days", type=int, default=None)
    parser.add_argument("--test-days", type=int, default=None)
    parser.add_argument("--min-train-days", type=int, default=None)
    parser.add_argument("--no-publish", "--dry-run", dest="no_publish", action="store_true")
    parser.add_argument("--no-prune", action="store_true")
    parser.add_argument("--keep-releases", type=int, default=2)
    parser.add_argument("--keep-builds", type=int, default=1)
    parser.add_argument("--release-id", default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--train-rounds", type=int, default=300)
    parser.add_argument("--train-max-depth", type=int, default=4)
    parser.add_argument("--train-device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--no-valid", action="store_true")
    parser.add_argument("--dataset", default=HF_DATASET_ID)
    args = parser.parse_args(list(rest))

    explicit_flags = (
        args.silver_start,
        args.fit_end_date,
        args.from_day,
        args.train_end,
        args.validation_start,
        args.validation_end,
        args.test_start,
        args.to_day,
    )
    count_flags = (args.fit_days, args.valid_days, args.test_days, args.min_train_days)
    has_explicit = any(v is not None for v in explicit_flags)
    has_counts = any(v is not None for v in count_flags)
    if has_explicit and has_counts:
        parser.error("cannot mix explicit date flags (--silver-start/...) with day-count flags (--fit-days/...)")
    if (args.sync_hf or args.refresh_raw or args.prune_outside_window) and not has_explicit:
        parser.error("--sync-hf, --refresh-raw, and --prune-outside-window require explicit date flags")
    if args.refresh_raw and not args.sync_hf:
        parser.error("--refresh-raw requires --sync-hf")

    explicit_window = None
    policy = None
    if has_explicit:
        if not args.silver_start or not args.fit_end_date:
            parser.error("explicit window requires --silver-start and --fit-end-date")
        if args.release_mode == "full_ml" and (not args.from_day or not args.test_start or not args.to_day):
            parser.error("full_ml explicit window requires --from-day, --test-start, and --to-day")
        explicit_window = {
            "silver_start": args.silver_start,
            "fit_end_date": args.fit_end_date,
            "from_day": args.from_day,
            "validation_start": args.validation_start,
            "test_start": args.test_start,
            "to_day": args.to_day,
        }
        if args.train_end is not None:
            explicit_window["train_end"] = args.train_end
        if args.validation_end is not None:
            explicit_window["validation_end"] = args.validation_end
    else:
        valid_days = (
            args.valid_days
            if args.valid_days is not None
            else (1 if (args.release_mode == "full_ml" and not args.no_valid) else 0)
        )
        policy = WindowPolicy(
            fit_days=args.fit_days if args.fit_days is not None else 14,
            valid_days=valid_days,
            test_days=args.test_days if args.test_days is not None else 7,
            min_train_days=args.min_train_days if args.min_train_days is not None else 1,
        )
    receipt = run_continuous_batch(
        args.data_root,
        mode=args.mode,
        release_mode=args.release_mode,
        window_policy=policy,
        explicit_window=explicit_window,
        routes=args.routes,
        all_routes=args.all_routes,
        publish=not args.no_publish,
        prune=not args.no_prune,
        keep_releases=args.keep_releases,
        keep_builds=args.keep_builds,
        release_id=args.release_id,
        workers=args.workers,
        train_rounds=args.train_rounds,
        train_max_depth=args.train_max_depth,
        train_device=args.train_device,
        train_use_validation=not args.no_valid,
        dataset=args.dataset,
        sync_hf=args.sync_hf,
        refresh_raw=args.refresh_raw,
        prune_outside_window=args.prune_outside_window,
    )
    print(json.dumps(receipt, indent=2), flush=True)
    return 0


def _run_cleanup(rest: Sequence[str]) -> int:
    from modules.lakehouse.continuous_pipeline import cleanup_workspace

    parser = argparse.ArgumentParser(
        prog="batch.py cleanup",
        description="Remove temporary artifacts, incomplete builds, and old releases/builds beyond retention.",
    )
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--keep-releases", type=int, default=2)
    parser.add_argument("--keep-builds", type=int, default=1)
    args = parser.parse_args(list(rest))
    summary = cleanup_workspace(
        args.data_root,
        keep_releases=args.keep_releases,
        keep_builds=args.keep_builds,
    )
    print(json.dumps(summary, indent=2), flush=True)
    return 0


def _run_rollback(rest: Sequence[str]) -> int:
    from modules.lakehouse.release_bundle import rollback_release

    parser = argparse.ArgumentParser(
        prog="batch.py rollback",
        description="Atomically roll back serving_current.json to previous_release_id.",
    )
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args(list(rest))
    pointer = rollback_release(args.data_root)
    print(json.dumps(pointer, indent=2), flush=True)
    return 0


def _run_hdfs(rest: Sequence[str]) -> int:
    targets = {
        "silver": "modules.lakehouse.hdfs.silver_spark_job",
        "baseline": "modules.lakehouse.hdfs.gold_baseline_spark",
        "features": "modules.lakehouse.hdfs.gold_features_spark",
        "import": "modules.lakehouse.hdfs.import_history",
        "verify-import": "modules.lakehouse.hdfs.verify_import",
        "export-ref": "modules.lakehouse.hdfs.reference_export",
    }
    if not rest or rest[0] in ("-h", "--help"):
        print(
            "usage: batch.py hdfs {silver,baseline,features,import,verify-import,export-ref} [args ...]\n\n"
            "HDFS / Spark lakehouse commands:\n"
            "  silver         Build HDFS Silver snapshot\n"
            "  baseline       Build HDFS Gold baseline\n"
            "  features       Build HDFS Gold causal features\n"
            "  import         Upload HF history chunks into HDFS\n"
            "  verify-import  Verify HDFS imported batches\n"
            "  export-ref     Export canonical SQLite reference to JSON + HDFS",
            flush=True,
        )
        return 0
    sub, *sub_rest = rest
    if sub not in targets:
        raise SystemExit(f"unknown hdfs subcommand: {sub!r} (expected one of {', '.join(targets)})")
    if sub == "export-ref":
        if any(a in ("-h", "--help") for a in sub_rest):
            print("usage: batch.py hdfs export-ref DATABASE OUTPUT", flush=True)
            return 0
        if len(sub_rest) != 2:
            raise SystemExit("usage: batch.py hdfs export-ref DATABASE OUTPUT")
        from modules.lakehouse.hdfs.reference_export import main as export_ref_main

        export_ref_main(*sub_rest)
        return 0
    return _dispatch_module(f"batch.py hdfs {sub}", sub_rest, targets[sub])


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    direct_targets = {
        "sync": "modules.lakehouse.serving_sync",
        "gtfs": "modules.ingestion.gtfs.ingest_busmap_canonical",
    }
    all_cmds = ("run", "cleanup", "rollback", "hdfs", "sync", "gtfs")
    if not args or args[0] in ("-h", "--help"):
        print(
            "usage: batch.py {run,cleanup,rollback,hdfs,sync,gtfs} [args ...]\n\n"
            "Batch & ML operations:\n"
            "  run       Continuous end-to-end reprocessing pipeline\n"
            "  cleanup   Clean temp/incomplete artifacts and prune old builds/releases\n"
            "  rollback  Atomically roll back serving_current.json\n"
            "  hdfs      HDFS/Spark lakehouse commands\n"
            "  sync      Sync Gold baseline parquet to serving SQLite DB\n"
            "  gtfs      Ingest canonical BusMap master GeoJSON",
            flush=True,
        )
        return 0

    cmd, *rest = args
    if cmd == "run":
        return _run_continuous(rest)
    if cmd == "cleanup":
        return _run_cleanup(rest)
    if cmd == "rollback":
        return _run_rollback(rest)
    if cmd == "hdfs":
        return _run_hdfs(rest)
    if cmd in direct_targets:
        if cmd == "gtfs" and any(a in ("-h", "--help") for a in rest):
            print("usage: batch.py gtfs\n\nIngest canonical BusMap master GeoJSON into SQLite.", flush=True)
            return 0
        return _dispatch_module(f"batch.py {cmd}", rest, direct_targets[cmd])
    raise SystemExit(f"unknown subcommand: {cmd!r} (expected one of {', '.join(all_cmds)})")


if __name__ == "__main__":
    raise SystemExit(main())
