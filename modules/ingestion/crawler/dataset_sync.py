"""Sync canonical bus and incident data from Hugging Face Dataset into local data/raw/.

Canonical local layout: data/raw/YYYY-MM-DD/{bus,incidents}/*.jsonl
Two-phase sync when check_remote=True:
  Phase 1 (file-level presence): compare remote file list vs local non-empty files and
    download only missing/incomplete files.
  Phase 2 (post-download integrity): verify byte size + Git blob SHA-1 (or LFS SHA-256)
    against HF metadata; redownload only corrupted files and fail-fast if still invalid.

Usage:
  python scripts/crawl.py sync --from-date YYYY-MM-DD --to-date YYYY-MM-DD [--refresh] [--plan-only] [--prune-extra] [--no-verify-hash]
  python scripts/crawl.py sync --dates YYYY-MM-DD YYYY-MM-DD ... [--refresh] [--plan-only] [--prune-extra] [--no-verify-hash]
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
import glob
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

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
_REMOTE_JSONL_RE = re.compile(r"^raw_data/(\d{4}-\d{2}-\d{2})/([^/]+)/([^/]+\.jsonl)$")
_HASH_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class _RemoteFileInfo:
    rel_path: str
    day: str
    category: str
    filename: str
    size: Optional[int] = None
    blob_id: Optional[str] = None
    lfs_sha256: Optional[str] = None

    @property
    def has_integrity_metadata(self) -> bool:
        return (
            self.size is not None
            or self.blob_id is not None
            or self.lfs_sha256 is not None
        )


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


def _local_valid_filenames(out_path: Path, day: str, category: str) -> set[str]:
    cat_dir = out_path / day / category
    if not cat_dir.is_dir():
        return set()
    valid: set[str] = set()
    for p in cat_dir.glob("*.jsonl"):
        try:
            if p.is_file() and p.stat().st_size > 0:
                valid.add(p.name)
        except OSError:
            continue
    return valid


def _day_has_local_data(out_path: Path, day: str, categories: Sequence[str]) -> bool:
    for cat in categories:
        if not _local_valid_filenames(out_path, day, cat):
            return False
    return True


def _day_has_any_local_data(out_path: Path, day: str, categories: Sequence[str]) -> bool:
    for cat in categories:
        if _local_valid_filenames(out_path, day, cat):
            return True
    return False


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


def _parse_remote_entry(entry: Any) -> Optional[_RemoteFileInfo]:
    if isinstance(entry, _RemoteFileInfo):
        return entry
    if isinstance(entry, str):
        rel = entry.replace("\\", "/")
        m = _REMOTE_JSONL_RE.match(rel)
        if not m:
            return None
        return _RemoteFileInfo(rel_path=rel, day=m.group(1), category=m.group(2), filename=m.group(3))

    if isinstance(entry, dict):
        raw_path = entry.get("path") or entry.get("rfilename") or ""
        size = entry.get("size")
        blob_id = entry.get("blob_id")
        lfs = entry.get("lfs")
    else:
        raw_path = getattr(entry, "path", None) or getattr(entry, "rfilename", None) or ""
        size = getattr(entry, "size", None)
        blob_id = getattr(entry, "blob_id", None)
        lfs = getattr(entry, "lfs", None)

    rel = str(raw_path).replace("\\", "/")
    m = _REMOTE_JSONL_RE.match(rel)
    if not m:
        return None

    lfs_sha256: Optional[str] = None
    if isinstance(lfs, dict):
        lfs_sha256 = lfs.get("sha256")
        if size is None:
            size = lfs.get("size")
    elif lfs is not None:
        lfs_sha256 = getattr(lfs, "sha256", None)
        if size is None:
            size = getattr(lfs, "size", None)

    return _RemoteFileInfo(
        rel_path=rel,
        day=m.group(1),
        category=m.group(2),
        filename=m.group(3),
        size=int(size) if size is not None else None,
        blob_id=str(blob_id) if blob_id else None,
        lfs_sha256=str(lfs_sha256) if lfs_sha256 else None,
    )


def _index_remote_entries(
    remote_files: Iterable[Any],
    day_set: set[str],
    cat_set: set[str],
) -> Dict[Tuple[str, str], List[_RemoteFileInfo]]:
    by_key: Dict[Tuple[str, str], Dict[str, _RemoteFileInfo]] = {}
    for raw in remote_files:
        info = _parse_remote_entry(raw)
        if info is None or info.day not in day_set or info.category not in cat_set:
            continue
        by_key.setdefault((info.day, info.category), {})[info.filename] = info
    return {
        k: [files[name] for name in sorted(files)]
        for k, files in by_key.items()
    }


def _compute_git_blob_sha1(path: Path) -> Tuple[int, str]:
    size = path.stat().st_size
    h = hashlib.sha1(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as f:
        while True:
            chunk = f.read(_HASH_CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
    return size, h.hexdigest()


def _compute_sha256(path: Path) -> Tuple[int, str]:
    size = 0
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(_HASH_CHUNK_BYTES)
            if not chunk:
                break
            size += len(chunk)
            h.update(chunk)
    return size, h.hexdigest()


def _verify_files_against_remote(
    out_path: Path,
    remote_infos: Sequence[_RemoteFileInfo],
) -> Tuple[int, List[str]]:
    """Verify local files against HF byte size and Git blob SHA-1 / LFS SHA-256."""
    verified_count = 0
    corrupted: List[str] = []
    for info in remote_infos:
        if not info.has_integrity_metadata:
            continue
        verified_count += 1
        local_path = out_path / info.day / info.category / info.filename
        if not local_path.is_file():
            corrupted.append(info.rel_path)
            continue
        try:
            local_size = local_path.stat().st_size
        except OSError:
            corrupted.append(info.rel_path)
            continue
        if info.size is not None and local_size != info.size:
            corrupted.append(info.rel_path)
            continue
        if info.lfs_sha256:
            _, digest = _compute_sha256(local_path)
            if digest != info.lfs_sha256:
                corrupted.append(info.rel_path)
        elif info.blob_id:
            _, digest = _compute_git_blob_sha1(local_path)
            if digest != info.blob_id:
                corrupted.append(info.rel_path)
    return verified_count, corrupted


def plan_sync(
    target_days: Sequence[str],
    *,
    categories: Sequence[str] = ("bus", "incidents"),
    output_dir: str | Path = RAW_DATA_DIR,
    remote_files: Optional[Iterable[Any]] = None,
) -> Dict[str, object]:
    """Compare target_days against local raw/ and optional HF repo file metadata."""
    days = _normalize_days(target_days)
    cats = _normalize_categories(categories)
    out_path = Path(output_dir)
    day_set = set(days)
    cat_set = set(cats)

    already_local_days: List[str] = []
    incomplete_local_days: List[str] = []
    missing_local_days: List[str] = []
    missing_local_files: List[str] = []
    missing_on_hf_days: Optional[List[str]] = None

    if remote_files is not None:
        remote_by_key = _index_remote_entries(remote_files, day_set, cat_set)
        missing_on_hf_days = []
        for d in days:
            present_cats = {c for c in cats if remote_by_key.get((d, c))}
            if not cat_set.issubset(present_cats):
                missing_on_hf_days.append(d)

            day_remote: List[_RemoteFileInfo] = [
                info for c in cats for info in remote_by_key.get((d, c), ())
            ]
            if not day_remote:
                if _day_has_local_data(out_path, d, cats):
                    already_local_days.append(d)
                else:
                    missing_local_days.append(d)
                continue

            day_missing: List[str] = []
            for c in cats:
                rem_list = remote_by_key.get((d, c), ())
                if not rem_list:
                    continue
                local_names = _local_valid_filenames(out_path, d, c)
                for info in rem_list:
                    if info.filename not in local_names:
                        day_missing.append(info.rel_path)

            if not day_missing:
                already_local_days.append(d)
            else:
                if _day_has_any_local_data(out_path, d, cats):
                    incomplete_local_days.append(d)
                else:
                    missing_local_days.append(d)
                missing_local_files.extend(day_missing)
    else:
        for d in days:
            if _day_has_local_data(out_path, d, cats):
                already_local_days.append(d)
            else:
                missing_local_days.append(d)

    extra_local_days = [d for d in _discover_local_date_dirs(out_path) if d not in day_set]

    return {
        "target_days": days,
        "categories": list(cats),
        "already_local_days": already_local_days,
        "incomplete_local_days": incomplete_local_days,
        "missing_local_days": missing_local_days,
        "missing_local_files": missing_local_files,
        "missing_on_hf_days": missing_on_hf_days,
        "extra_local_days": extra_local_days,
        "output_dir": str(out_path.resolve()),
    }


def _fetch_remote_entries(
    token: str,
    days: Sequence[str],
    categories: Sequence[str],
    list_repo_files_fn: Optional[Callable] = None,
) -> List[_RemoteFileInfo]:
    if list_repo_files_fn is not None:
        raw_items = list(list_repo_files_fn(repo_id=HF_DATASET_ID, repo_type="dataset", token=token))
        parsed = [_parse_remote_entry(item) for item in raw_items]
        return [info for info in parsed if info is not None]

    from huggingface_hub import HfApi
    from huggingface_hub.errors import EntryNotFoundError

    api = HfApi(token=token)
    targets = [(d, c) for d in days for c in categories]

    def _list_one(target: Tuple[str, str]) -> List[_RemoteFileInfo]:
        d, c = target
        try:
            items = api.list_repo_tree(
                repo_id=HF_DATASET_ID,
                path_in_repo=f"raw_data/{d}/{c}",
                repo_type="dataset",
            )
            out: List[_RemoteFileInfo] = []
            for item in items:
                info = _parse_remote_entry(item)
                if info is not None:
                    out.append(info)
            return out
        except EntryNotFoundError:
            return []

    results: List[_RemoteFileInfo] = []
    max_workers = min(8, max(1, len(targets)))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for batch in pool.map(_list_one, targets):
            results.extend(batch)
    return results


def _download_and_move(
    *,
    out_path: Path,
    allow_patterns: Sequence[str],
    token: str,
    snapshot_download_fn: Optional[Callable] = None,
    force_download: bool = False,
) -> int:
    if not allow_patterns:
        return 0
    if snapshot_download_fn is None:
        from huggingface_hub import snapshot_download

        snapshot_download_fn = snapshot_download

    kwargs: Dict[str, Any] = {
        "repo_id": HF_DATASET_ID,
        "repo_type": "dataset",
        "local_dir": str(out_path),
        "allow_patterns": list(allow_patterns),
        "token": token,
    }
    if force_download:
        try:
            sig = inspect.signature(snapshot_download_fn)
            if "force_download" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                kwargs["force_download"] = True
        except (TypeError, ValueError):
            kwargs["force_download"] = True

    snapshot_download_fn(**kwargs)

    moved_files = 0
    hf_raw_subdir = out_path / "raw_data"
    if hf_raw_subdir.exists():
        for chunk in glob.glob(os.path.join(str(hf_raw_subdir), "*", "*", "*.jsonl")):
            rel = os.path.relpath(chunk, str(hf_raw_subdir))
            dst = out_path / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(chunk, dst)
            moved_files += 1
        shutil.rmtree(hf_raw_subdir, ignore_errors=True)
    return moved_files


def sync_dates_from_hf(
    *,
    dates: Sequence[str],
    categories: Sequence[str] = ("bus", "incidents"),
    output_dir: str | Path = RAW_DATA_DIR,
    refresh: bool = False,
    prune_extra: bool = False,
    check_remote: bool = False,
    plan_only: bool = False,
    verify_hash: bool = True,
    snapshot_download_fn: Optional[Callable] = None,
    list_repo_files_fn: Optional[Callable] = None,
) -> Dict[str, object]:
    """Incrementally sync explicit (possibly non-contiguous) dates from HF Dataset into output_dir.

    Phase 1: File-level presence sync (downloads only missing/incomplete files when check_remote=True).
    Phase 2: Post-download hash verification against HF metadata (redownloads only corrupted files).
    """
    token = get_hf_token()
    if not token:
        raise RuntimeError("Missing access_token_hf.txt!")

    days = _normalize_days(dates)
    cats = _normalize_categories(categories)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    remote_entries = (
        _fetch_remote_entries(token, days, cats, list_repo_files_fn)
        if (check_remote or plan_only)
        else None
    )
    plan = plan_sync(days, categories=cats, output_dir=out_path, remote_files=remote_entries)

    incomplete_days = list(plan["incomplete_local_days"])  # type: ignore[arg-type]
    missing_days = list(plan["missing_local_days"])  # type: ignore[arg-type]
    missing_files = list(plan["missing_local_files"])  # type: ignore[arg-type]
    download_days = list(days) if refresh else sorted(set(missing_days) | set(incomplete_days))

    if plan_only:
        return dict(
            plan,
            from_date=days[0],
            to_date=days[-1],
            download_days=download_days,
            moved_files=0,
            hash_verified_files=0,
            corrupted_files=[],
            redownloaded_files=0,
            local_files=sum(
                len(_local_valid_filenames(out_path, d, c)) for d in days for c in cats
            ),
            pruned_extras=0,
            pruned_days=[],
            refreshed=bool(refresh),
            plan_only=True,
        )

    # Phase 1: Download missing / incomplete files to reach full file presence
    moved_files = 0
    if refresh:
        allow_patterns = [f"raw_data/{d}/{c}/*.jsonl" for d in days for c in cats]
    elif remote_entries is not None:
        allow_patterns = list(missing_files)
    else:
        allow_patterns = [f"raw_data/{d}/{c}/*.jsonl" for d in download_days for c in cats]

    if allow_patterns:
        print("=" * 68, flush=True)
        print(f"SYNCING CANONICAL TELEMETRY FROM HF -> {out_path}", flush=True)
        print(f"Dataset : https://huggingface.co/datasets/{HF_DATASET_ID}", flush=True)
        print(
            f"Phase 1 : {len(download_days)}/{len(days)} day(s) "
            f"(missing={len(missing_days)}, incomplete={len(incomplete_days)}) | "
            f"patterns={len(allow_patterns)} ({'refresh' if refresh else 'incremental'}) | "
            f"Categories: {list(cats)}",
            flush=True,
        )
        print("=" * 68, flush=True)
        moved_files += _download_and_move(
            out_path=out_path,
            allow_patterns=allow_patterns,
            token=token,
            snapshot_download_fn=snapshot_download_fn,
            force_download=bool(refresh),
        )
    else:
        print(
            f"[HF Sync] Phase 1: All {len(days)} target day(s) already have complete file presence locally.",
            flush=True,
        )

    # Phase 2: Post-download hash integrity check (runs only after Phase 1 file presence)
    hash_verified_files = 0
    corrupted_files: List[str] = []
    redownloaded_files = 0
    if verify_hash and remote_entries is not None:
        day_set = set(days)
        cat_set = set(cats)
        target_infos = [
            info for info in remote_entries
            if info.day in day_set and info.category in cat_set
        ]
        hash_verified_files, corrupted_files = _verify_files_against_remote(out_path, target_infos)
        if corrupted_files:
            print(
                f"[HF Sync] Phase 2: Detected {len(corrupted_files)} size/hash mismatch(es); "
                f"redownloading corrupted files...",
                flush=True,
            )
            redownloaded_files = _download_and_move(
                out_path=out_path,
                allow_patterns=corrupted_files,
                token=token,
                snapshot_download_fn=snapshot_download_fn,
                force_download=True,
            )
            moved_files += redownloaded_files
            corrupted_set = set(corrupted_files)
            recheck_infos = [info for info in target_infos if info.rel_path in corrupted_set]
            _, still_bad = _verify_files_against_remote(out_path, recheck_infos)
            if still_bad:
                raise RuntimeError(
                    f"HF sync integrity verification failed after redownload for "
                    f"{len(still_bad)} file(s): {still_bad[:5]}"
                )
            print(
                f"[HF Sync] Phase 2: Re-verified {len(corrupted_files)} redownloaded file(s) OK.",
                flush=True,
            )
        elif hash_verified_files > 0:
            print(
                f"[HF Sync] Phase 2: Integrity verified OK for {hash_verified_files} file(s).",
                flush=True,
            )

    pruned_list = _prune_extra_local(out_path, set(days), set(cats)) if prune_extra else []
    local_files = sum(
        len(_local_valid_filenames(out_path, d, c)) for d in days for c in cats
    )
    print(
        f"[OK] Downloaded days={len(download_days)} | Moved files={moved_files} "
        f"| Hash verified={hash_verified_files} | Corrupted fixed={len(corrupted_files)} "
        f"| Local canonical files={local_files} | Pruned={len(pruned_list)}",
        flush=True,
    )
    return dict(
        plan,
        from_date=days[0],
        to_date=days[-1],
        download_days=download_days,
        moved_files=moved_files,
        hash_verified_files=hash_verified_files,
        corrupted_files=corrupted_files,
        redownloaded_files=redownloaded_files,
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
    verify_hash: bool = True,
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
        verify_hash=verify_hash,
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
    parser.add_argument("--no-verify-hash", action="store_true")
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
            verify_hash=not args.no_verify_hash,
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
            verify_hash=not args.no_verify_hash,
        )
    else:
        parser.error("provide either --dates or both --from-date and --to-date")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
