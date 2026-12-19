"""Sync canonical bus and incident data from Hugging Face Dataset into local data/raw/.

Canonical local layout: data/raw/YYYY-MM-DD/{bus,incidents}/*.jsonl
Usage:
  python scripts/crawl.py sync --from-date YYYY-MM-DD --to-date YYYY-MM-DD [--refresh] [--plan-only] [--prune-extra]
  python scripts/crawl.py sync --dates YYYY-MM-DD YYYY-MM-DD ... [--refresh] [--plan-only] [--prune-extra]
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import glob
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config.system_config import (
    HF_DATASET_ID,
    RAW_DATA_DIR,
    get_hf_token,
)

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REMOTE_JSONL_RE = re.compile(r"^raw_data/(\d{4}-\d{2}-\d{2})/([^/]+)/[^/]+\.jsonl$")


def _date_range(from_date: str, to_date: str) -> List[str]:
    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)
    if start > end:
        raise ValueError(f"from_date ({from_date}) must be <= to_date ({to_date})")
    days: List[str] = []
    cur = start
    while cur <= end:
        days.append(cur.isoformat())
        cur += timedelta(days=1)
    return days


def _normalize_days(dates: Sequence[str]) -> List[str]:
    clean = sorted({str(d).strip() for d in dates if str(d).strip()})
    if not clean:
        raise ValueError("at least one ISO date is required")
    for d in clean:
        date.fromisoformat(d)
    return clean


def _normalize_categories(categories: Sequence[str]) -> Tuple[str, ...]:
    cats = tuple(dict.fromkeys(str(c).strip() for c in categories if str(c).strip()))
    if not cats:
        raise ValueError("at least one category is required")
    return cats


def _day_has_local_data(out_path: Path, day: str, categories: Sequence[str]) -> bool:
    for cat in categories:
        cat_dir = out_path / day / cat
        if not cat_dir.is_dir() or not any(cat_dir.glob("*.jsonl")):
            return False
    return True


def _discover_local_date_dirs(out_path: Path) -> List[str]:
    if not out_path.is_dir():
        return []
    return sorted(
        entry.name
        for entry in out_path.iterdir()
        if entry.is_dir() and _DATE_DIR_RE.fullmatch(entry.name)
    )


def _prune_extra_local(output_dir: Path, valid_dates: set[str], valid_categories: set[str]) -> List[str]:
    removed: List[str] = []
    if not output_dir.exists():
        return removed
    for day_dir in sorted(output_dir.iterdir()):
        if not day_dir.is_dir() or day_dir.name.startswith("."):
            continue
        if not _DATE_DIR_RE.fullmatch(day_dir.name):
            continue
        if day_dir.name not in valid_dates:
            shutil.rmtree(day_dir)
            removed.append(day_dir.name)
            continue
        for cat_dir in sorted(day_dir.iterdir()):
            if cat_dir.is_dir() and cat_dir.name not in valid_categories:
                shutil.rmtree(cat_dir)
                removed.append(f"{day_dir.name}/{cat_dir.name}")
    return removed


def prune_outside_days(
    output_dir: str | Path,
    keep_days: Iterable[str],
    *,
    valid_categories: Sequence[str] = ("bus", "incidents"),
) -> List[str]:
    """Remove local raw date directories outside keep_days (safe post-publish cleanup)."""
    valid_dates = {str(d).strip() for d in keep_days if str(d).strip()}
    for d in valid_dates:
        date.fromisoformat(d)
    valid_cats = set(_normalize_categories(valid_categories))
    return _prune_extra_local(Path(output_dir), valid_dates, valid_cats)


def plan_sync(
    target_days: Sequence[str],
    *,
    categories: Sequence[str] = ("bus", "incidents"),
    output_dir: str | Path = RAW_DATA_DIR,
    remote_files: Optional[Iterable[str]] = None,
) -> Dict[str, object]:
    """Compare target_days against local raw/ and optional HF repo file listing."""
    days = _normalize_days(target_days)
    cats = _normalize_categories(categories)
    out_path = Path(output_dir)
    day_set = set(days)

    already_local_days: List[str] = []
    missing_local_days: List[str] = []
    for d in days:
        if _day_has_local_data(out_path, d, cats):
            already_local_days.append(d)
        else:
            missing_local_days.append(d)

    extra_local_days = [d for d in _discover_local_date_dirs(out_path) if d not in day_set]
    missing_on_hf_days: Optional[List[str]] = None
    if remote_files is not None:
        present_remote: Dict[str, set[str]] = {}
        for rel in remote_files:
            m = _REMOTE_JSONL_RE.match(str(rel).replace("\\", "/"))
            if m:
                r_day, r_cat = m.group(1), m.group(2)
                present_remote.setdefault(r_day, set()).add(r_cat)
        cat_set = set(cats)
        missing_on_hf_days = [
            d for d in days if not cat_set.issubset(present_remote.get(d, set()))
        ]

    return {
        "target_days": days,
        "categories": list(cats),
        "already_local_days": already_local_days,
        "missing_local_days": missing_local_days,
        "missing_on_hf_days": missing_on_hf_days,
        "extra_local_days": extra_local_days,
        "output_dir": str(out_path.resolve()),
    }


def _list_hf_repo_files(token: str, list_repo_files_fn: Optional[Callable] = None) -> List[str]:
    if list_repo_files_fn is None:
        from huggingface_hub import HfApi

        api = HfApi(token=token)
        return list(api.list_repo_files(repo_id=HF_DATASET_ID, repo_type="dataset"))
    return list(list_repo_files_fn(repo_id=HF_DATASET_ID, repo_type="dataset", token=token))


def sync_dates_from_hf(
    *,
    dates: Sequence[str],
    categories: Sequence[str] = ("bus", "incidents"),
    output_dir: str | Path = RAW_DATA_DIR,
    refresh: bool = False,
    prune_extra: bool = False,
    check_remote: bool = False,
    plan_only: bool = False,
    snapshot_download_fn: Optional[Callable] = None,
    list_repo_files_fn: Optional[Callable] = None,
) -> Dict[str, object]:
    """Incrementally sync explicit (possibly non-contiguous) dates from HF Dataset into output_dir."""
    token = get_hf_token()
    if not token:
        raise RuntimeError("Missing access_token_hf.txt!")

    days = _normalize_days(dates)
    cats = _normalize_categories(categories)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    remote_files = _list_hf_repo_files(token, list_repo_files_fn) if (check_remote or plan_only) else None
    plan = plan_sync(days, categories=cats, output_dir=out_path, remote_files=remote_files)
    download_days = list(days) if refresh else list(plan["missing_local_days"])  # type: ignore[arg-type]

    if plan_only:
        return dict(
            plan,
            from_date=days[0],
            to_date=days[-1],
            download_days=download_days,
            moved_files=0,
            local_files=sum(
                1 for d in days for c in cats for _ in (out_path / d / c).glob("*.jsonl") if (out_path / d / c).is_dir()
            ),
            pruned_extras=0,
            pruned_days=[],
            refreshed=bool(refresh),
            plan_only=True,
        )

    moved_files = 0
    if download_days:
        allow_patterns = [f"raw_data/{d}/{c}/*.jsonl" for d in download_days for c in cats]
        print("=" * 68, flush=True)
        print(f"SYNCING CANONICAL TELEMETRY FROM HF -> {out_path}", flush=True)
        print(f"Dataset : https://huggingface.co/datasets/{HF_DATASET_ID}", flush=True)
        print(
            f"Days    : {len(download_days)}/{len(days)} to download "
            f"({'refresh' if refresh else 'incremental'}) | Categories: {list(cats)}",
            flush=True,
        )
        print("=" * 68, flush=True)

        if snapshot_download_fn is None:
            from huggingface_hub import snapshot_download

            snapshot_download_fn = snapshot_download
        snapshot_download_fn(
            repo_id=HF_DATASET_ID,
            repo_type="dataset",
            local_dir=str(out_path),
            allow_patterns=allow_patterns,
            token=token,
        )

        hf_raw_subdir = out_path / "raw_data"
        if hf_raw_subdir.exists():
            for chunk in glob.glob(os.path.join(str(hf_raw_subdir), "*", "*", "*.jsonl")):
                rel = os.path.relpath(chunk, str(hf_raw_subdir))
                dst = out_path / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(chunk, dst)
                moved_files += 1
            shutil.rmtree(hf_raw_subdir, ignore_errors=True)
    else:
        print(
            f"[HF Sync] All {len(days)} target day(s) already present locally; skipping network download.",
            flush=True,
        )

    pruned_list = _prune_extra_local(out_path, set(days), set(cats)) if prune_extra else []
    local_files = sum(
        1 for d in days for c in cats for _ in (out_path / d / c).glob("*.jsonl") if (out_path / d / c).is_dir()
    )
    print(
        f"[OK] Downloaded days={len(download_days)} | Moved files={moved_files} "
        f"| Local canonical files={local_files} | Pruned={len(pruned_list)}",
        flush=True,
    )
    return dict(
        plan,
        from_date=days[0],
        to_date=days[-1],
        download_days=download_days,
        moved_files=moved_files,
        local_files=local_files,
        pruned_extras=len(pruned_list),
        pruned_days=pruned_list,
        refreshed=bool(refresh),
        plan_only=False,
    )


def sync_from_hf(
    *,
    from_date: str,
    to_date: str,
    categories: Sequence[str] = ("bus", "incidents"),
    output_dir: str | Path = RAW_DATA_DIR,
    refresh: bool = False,
    prune_extra: bool = False,
    check_remote: bool = False,
    plan_only: bool = False,
    snapshot_download_fn: Optional[Callable] = None,
    list_repo_files_fn: Optional[Callable] = None,
) -> Dict[str, object]:
    """Sync contiguous date range [from_date, to_date] from HF Dataset (required dates)."""
    return sync_dates_from_hf(
        dates=_date_range(from_date, to_date),
        categories=categories,
        output_dir=output_dir,
        refresh=refresh,
        prune_extra=prune_extra,
        check_remote=check_remote,
        plan_only=plan_only,
        snapshot_download_fn=snapshot_download_fn,
        list_repo_files_fn=list_repo_files_fn,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", default=None)
    parser.add_argument("--to-date", default=None)
    parser.add_argument("--dates", nargs="+", default=None)
    parser.add_argument("--categories", nargs="+", default=["bus", "incidents"])
    parser.add_argument("--output-dir", default=RAW_DATA_DIR)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--check-remote", action="store_true")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--prune-extra", action="store_true")
    args = parser.parse_args(argv)

    if args.dates and (args.from_date or args.to_date):
        parser.error("cannot mix --dates with --from-date/--to-date")
    if args.dates:
        report = sync_dates_from_hf(
            dates=args.dates,
            categories=args.categories,
            output_dir=args.output_dir,
            refresh=args.refresh,
            prune_extra=args.prune_extra,
            check_remote=args.check_remote,
            plan_only=args.plan_only,
        )
    elif args.from_date and args.to_date:
        report = sync_from_hf(
            from_date=args.from_date,
            to_date=args.to_date,
            categories=args.categories,
            output_dir=args.output_dir,
            refresh=args.refresh,
            prune_extra=args.prune_extra,
            check_remote=args.check_remote,
            plan_only=args.plan_only,
        )
    else:
        parser.error("provide either --dates or both --from-date and --to-date")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
