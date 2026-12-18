"""ServingReleaseBundle packaging, 6-gate Preflight verification, atomic switch, rollback, and cleanup."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
from typing import Any, Dict, List, Optional, Sequence
from uuid import uuid4

from modules.eta.features.causal_eta import FEATURES
from modules.eta.serving.data_access import DataAccess
from modules.eta.serving.model_runtime import ModelRuntime
from modules.lakehouse.hdfs.hf_bronze import atomic_write
from modules.lakehouse.layout import DataLayout, to_relpath
from modules.lakehouse.pipeline.spec import encoded
from modules.lakehouse.serving_sync import SERVING_TABLES

_SAFE_RELEASE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SUPPORTED_RELEASE_MODES = ("full_ml", "baseline_only")


class ServingReleaseError(RuntimeError):
    """Raised when a release bundle, pointer, or preflight gate fails validation."""


def _sha256_file(path: Path) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _validate_safe_relpath(rel: Any, label: str) -> PurePosixPath:
    if not isinstance(rel, str) or not rel or rel == ".":
        raise ServingReleaseError(f"missing or invalid {label}: {rel!r}")
    if "\\" in rel or (len(rel) >= 2 and rel[1] == ":"):
        raise ServingReleaseError(f"unsafe {label}: {rel!r}")
    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts:
        raise ServingReleaseError(f"unsafe {label}: {rel!r}")
    return posix


def _require_nonempty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ServingReleaseError(f"missing or empty {label}: {value!r}")
    return value.strip()


def _ensure_contained(path: Path, root: Path, label: str) -> Path:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ServingReleaseError(f"{label} escapes {root}: {path}") from exc
    return path.resolve()


def _validate_release_id(release_id: str) -> str:
    if not isinstance(release_id, str) or not _SAFE_RELEASE_ID_RE.fullmatch(release_id):
        raise ServingReleaseError(f"invalid release_id: {release_id!r}")
    return release_id


def _cleanup_staging_and_tmp(releases_dir: Path, staging_dir: Optional[Path] = None) -> None:
    if staging_dir is not None and staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)
    if releases_dir.is_dir():
        for entry in releases_dir.iterdir():
            if entry.is_dir() and entry.name.startswith(".staging-"):
                shutil.rmtree(entry, ignore_errors=True)
            elif entry.is_file() and entry.name.endswith(".tmp"):
                entry.unlink(missing_ok=True)


def verify_release(release_dir: Path | str) -> Dict[str, Any]:
    """Run 6 hard Preflight gates on a release directory; raises ServingReleaseError on any failure."""
    root = Path(release_dir).resolve()
    manifest_path = root / "release_manifest.json"
    if not manifest_path.is_file():
        raise ServingReleaseError(f"missing release_manifest.json in {root}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ServingReleaseError(f"corrupt release_manifest.json: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ServingReleaseError("release_manifest.json must be a JSON object")

    mode = manifest.get("mode")
    if mode not in SUPPORTED_RELEASE_MODES:
        raise ServingReleaseError(f"unsupported release mode: {mode!r}")

    _validate_release_id(str(manifest.get("release_id") or ""))
    req_build_id = _require_nonempty_str(manifest.get("baseline_build_id"), "baseline_build_id")
    req_fit_end = _require_nonempty_str(manifest.get("fit_end_date"), "fit_end_date")
    db_rel = _validate_safe_relpath(manifest.get("db_relpath"), "db_relpath")
    db_path = _ensure_contained(root / db_rel, root, "db_relpath")
    if not db_path.is_file():
        raise ServingReleaseError(f"missing serving DB: {db_path}")

    # Gate 1: Exact 5 SQLite tables + non-empty canonical catalog + eta_baseline_manifest consistency
    try:
        conn = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
    except Exception as exc:
        raise ServingReleaseError(f"cannot open serving DB: {exc}") from exc
    try:
        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        if tables != set(SERVING_TABLES):
            raise ServingReleaseError(f"SQLite tables mismatch: got {sorted(tables)}, expected {sorted(SERVING_TABLES)}")
        route_master_cnt = conn.execute("SELECT COUNT(*) FROM canonical_route_master").fetchone()[0]
        if int(route_master_cnt) < 1:
            raise ServingReleaseError("canonical_route_master must not be empty")
        manifest_rows = conn.execute(
            "SELECT fit_end_date, train_end_date, test_start_date, snapshot_id, build_id FROM eta_baseline_manifest"
        ).fetchall()
        if len(manifest_rows) != 1:
            raise ServingReleaseError(f"eta_baseline_manifest must have 1 row, got {len(manifest_rows)}")
        db_fit_end, _db_train_end, _db_test_start, db_snapshot_id, db_build_id = manifest_rows[0]
        if _require_nonempty_str(db_build_id, "SQLite build_id") != req_build_id:
            raise ServingReleaseError(
                f"SQLite build_id {db_build_id!r} != release baseline_build_id {req_build_id!r}"
            )
        if _require_nonempty_str(db_fit_end, "SQLite fit_end_date") != req_fit_end:
            raise ServingReleaseError(
                f"SQLite fit_end_date {db_fit_end!r} != release fit_end_date {req_fit_end!r}"
            )
        if manifest.get("snapshot_id") and db_snapshot_id != manifest.get("snapshot_id"):
            raise ServingReleaseError(
                f"SQLite snapshot_id {db_snapshot_id!r} != release snapshot_id {manifest.get('snapshot_id')!r}"
            )
        db_codes = sorted({
            str(r[0]).strip()
            for r in conn.execute("SELECT DISTINCT route_code FROM agg_segment_travel_times").fetchall()
            if r[0] is not None
        })
    finally:
        conn.close()

    # Gate 2: DB SHA-256 verification
    actual_db_sha = _sha256_file(db_path)
    if actual_db_sha != manifest.get("db_sha256"):
        raise ServingReleaseError(f"serving DB SHA-256 mismatch: {actual_db_sha} != {manifest.get('db_sha256')}")

    expected_routes = sorted({str(r).strip() for r in (manifest.get("routes") or ()) if str(r).strip()})
    if not expected_routes or db_codes != expected_routes:
        raise ServingReleaseError(f"DB routes {db_codes} != manifest routes {expected_routes}")

    model_dir: Optional[Path] = None
    if mode == "full_ml":
        # Gate 3: model.json & manifest.json existence + SHA-256 verification
        model_rel = _validate_safe_relpath(manifest.get("model_relpath"), "model_relpath")
        model_dir = _ensure_contained(root / model_rel, root, "model_relpath")
        model_file = model_dir / "model.json"
        model_meta_file = model_dir / "manifest.json"
        if not model_file.is_file() or not model_meta_file.is_file():
            raise ServingReleaseError(f"incomplete model directory: {model_dir}")
        actual_model_sha = _sha256_file(model_file)
        if actual_model_sha != manifest.get("model_sha256"):
            raise ServingReleaseError(
                f"model.json SHA-256 mismatch: {actual_model_sha} != {manifest.get('model_sha256')}"
            )
        actual_meta_sha = _sha256_file(model_meta_file)
        if actual_meta_sha != manifest.get("metadata_sha256"):
            raise ServingReleaseError(
                f"model manifest.json SHA-256 mismatch: {actual_meta_sha} != {manifest.get('metadata_sha256')}"
            )
        try:
            model_meta = json.loads(model_meta_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ServingReleaseError(f"corrupt model manifest.json: {exc}") from exc
        if not isinstance(model_meta, dict):
            raise ServingReleaseError("model manifest.json must be a JSON object")

        # Gate 4: 1:1 route_id_idx mapping check
        prov = model_meta.get("provenance") if isinstance(model_meta.get("provenance"), dict) else {}
        model_routes = sorted(str(r) for r in (prov.get("routes") or ()))
        if model_routes != db_codes:
            raise ServingReleaseError(f"route_id_idx mismatch: model routes {model_routes} != DB routes {db_codes}")
        domains = model_meta.get("category_domains") if isinstance(model_meta.get("category_domains"), dict) else {}
        if domains.get("route_id_idx") != list(range(len(db_codes))):
            raise ServingReleaseError(
                f"model route_id_idx domain {domains.get('route_id_idx')} != expected {list(range(len(db_codes)))}"
            )

        # Gate 5: baseline_build_id and fit_end_date lock between DB and Model
        if _require_nonempty_str(prov.get("baseline_build_id"), "model provenance baseline_build_id") != req_build_id:
            raise ServingReleaseError(
                f"model provenance baseline_build_id {prov.get('baseline_build_id')!r} != {req_build_id!r}"
            )
        if _require_nonempty_str(prov.get("baseline_fit_end_date"), "model provenance baseline_fit_end_date") != req_fit_end:
            raise ServingReleaseError(
                f"model provenance baseline_fit_end_date {prov.get('baseline_fit_end_date')!r} != {req_fit_end!r}"
            )

    # Gate 6: Smoke DataAccess (+ ModelRuntime for full_ml) lookup & finite prediction >= 5.0
    da = DataAccess(db_path=str(db_path))
    if not da.route_idx_by_code or not da._baseline_matrix:
        raise ServingReleaseError("smoke check failed: empty baseline matrix or route index")
    sample_val = next(iter(da._baseline_matrix.values()))
    sample_p50 = float(sample_val[1])
    if not math.isfinite(sample_p50) or sample_p50 <= 0.0:
        raise ServingReleaseError(f"smoke check failed: invalid baseline p50 {sample_p50}")

    if mode == "full_ml":
        assert model_dir is not None
        rt = ModelRuntime.load(str(model_dir))
        if not rt.available:
            raise ServingReleaseError("smoke check failed: ModelRuntime failed to load")
        if not rt.validate_route_mapping(da.route_idx_by_code):
            raise ServingReleaseError("smoke check failed: ModelRuntime route mapping validation failed")
        first_route_idx = next(iter(da.route_idx_by_code.values()))
        smoke_vec: Dict[str, Any] = {f: 1.0 for f in FEATURES}
        smoke_vec.update(
            {
                "route_id_idx": first_route_idx,
                "direction_id": 0,
                "day_type": 0,
                "hour_slot": 8,
                "baseline_eta_p50_sec": max(5.0, sample_p50),
            }
        )
        eta, reason = rt.predict_p50_with_reason(smoke_vec)
        if reason != "ok" or eta is None or not math.isfinite(eta) or eta < 5.0:
            raise ServingReleaseError(f"smoke check failed: invalid ML prediction eta={eta!r}, reason={reason!r}")

    return manifest


def package_release(
    data_root: Path | str,
    *,
    serving_db_src: Path | str,
    mode: str,
    snapshot_id: Optional[str],
    baseline_build_id: str,
    fit_end_date: str,
    routes: Sequence[str],
    model_dir_src: Optional[Path | str] = None,
    release_id: Optional[str] = None,
) -> Path:
    """Package an immutable ServingReleaseBundle inside .staging-<uuid>, run 6-gate Preflight, and promote."""
    if mode not in SUPPORTED_RELEASE_MODES:
        raise ServingReleaseError(f"unsupported release mode: {mode!r}")
    if mode == "full_ml" and model_dir_src is None:
        raise ServingReleaseError("full_ml release requires model_dir_src")
    db_src = Path(serving_db_src).resolve()
    if not db_src.is_file():
        raise ServingReleaseError(f"missing serving_db_src: {db_src}")

    layout = DataLayout(data_root)
    layout.releases_dir.mkdir(parents=True, exist_ok=True)
    rid = _validate_release_id(release_id or uuid4().hex)
    final_dir = layout.releases_dir / rid
    if final_dir.exists():
        raise ServingReleaseError(f"release already exists: {final_dir}")

    staging_dir = layout.releases_dir / f".staging-{uuid4().hex}"
    try:
        staging_dir.mkdir(parents=True, exist_ok=False)
        db_dst = staging_dir / "serving_bus_system.db"
        shutil.copy2(db_src, db_dst)
        db_sha = _sha256_file(db_dst)

        model_sha: Optional[str] = None
        meta_sha: Optional[str] = None
        model_rel: Optional[str] = None
        if mode == "full_ml":
            src_model = Path(model_dir_src).resolve()
            if not (src_model / "model.json").is_file() or not (src_model / "manifest.json").is_file():
                raise ServingReleaseError(f"incomplete model_dir_src: {src_model}")
            dst_model = staging_dir / "model"
            dst_model.mkdir(parents=True, exist_ok=False)
            shutil.copy2(src_model / "model.json", dst_model / "model.json")
            shutil.copy2(src_model / "manifest.json", dst_model / "manifest.json")
            model_sha = _sha256_file(dst_model / "model.json")
            meta_sha = _sha256_file(dst_model / "manifest.json")
            model_rel = "model"

        manifest = {
            "schema_version": "serving-release.v1",
            "release_id": rid,
            "mode": mode,
            "snapshot_id": snapshot_id,
            "baseline_build_id": baseline_build_id,
            "fit_end_date": fit_end_date,
            "routes": sorted(str(r) for r in routes),
            "db_relpath": "serving_bus_system.db",
            "db_sha256": db_sha,
            "model_relpath": model_rel,
            "model_sha256": model_sha,
            "metadata_sha256": meta_sha,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        atomic_write(staging_dir / "release_manifest.json", encoded(manifest))
        verify_release(staging_dir)
        os.replace(staging_dir, final_dir)
        return final_dir
    finally:
        _cleanup_staging_and_tmp(layout.releases_dir, staging_dir)


def read_current_pointer(data_root: Path | str) -> Optional[Dict[str, Any]]:
    """Read and validate serving_current.json; return None if absent, raise ServingReleaseError if corrupt."""
    layout = DataLayout(data_root)
    ptr_path = layout.current_pointer
    if not ptr_path.exists():
        return None
    try:
        data = json.loads(ptr_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ServingReleaseError(f"corrupt serving_current.json: {exc}") from exc
    if not isinstance(data, dict):
        raise ServingReleaseError("serving_current.json must be a JSON object")
    rid = _validate_release_id(str(data.get("release_id") or ""))
    rel = _validate_safe_relpath(data.get("release_relpath"), "release_relpath")
    target_dir = (layout.data_root / rel).resolve()
    if target_dir.parent != layout.releases_dir.resolve() or target_dir.name != rid or not target_dir.is_dir():
        raise ServingReleaseError(f"active release directory missing or mismatched: {target_dir}")
    return dict(data, release_dir=str(target_dir))


def publish_release(data_root: Path | str, release_dir: Path | str) -> Dict[str, Any]:
    """Verify release_dir and atomically switch serving_current.json to it."""
    layout = DataLayout(data_root)
    target = Path(release_dir).resolve()
    if target.parent != layout.releases_dir.resolve():
        raise ServingReleaseError(f"release_dir must be a direct child of {layout.releases_dir}: {target}")

    manifest = verify_release(target)
    rid = manifest["release_id"]
    if target.name != rid:
        raise ServingReleaseError(f"release directory name {target.name!r} != release_id {rid!r}")
    prev_id: Optional[str] = None
    if layout.current_pointer.exists():
        current = read_current_pointer(layout.data_root)
        if current is not None:
            if current["release_id"] == rid:
                prev_id = current.get("previous_release_id")
            else:
                prev_id = current["release_id"]

    pointer_doc = {
        "schema_version": "serving-pointer.v1",
        "release_id": rid,
        "release_relpath": to_relpath(target, layout.data_root),
        "previous_release_id": prev_id,
        "published_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write(layout.current_pointer, encoded(pointer_doc))
    return pointer_doc


def rollback_release(data_root: Path | str) -> Dict[str, Any]:
    """Verify previous_release_id and atomically switch serving_current.json back to it."""
    layout = DataLayout(data_root)
    current = read_current_pointer(layout.data_root)
    if current is None:
        raise ServingReleaseError("no serving_current.json pointer to roll back")
    prev_id = current.get("previous_release_id")
    if not prev_id:
        raise ServingReleaseError("no previous_release_id recorded in serving_current.json")
    _validate_release_id(str(prev_id))
    prev_dir = (layout.releases_dir / str(prev_id)).resolve()
    if not prev_dir.is_dir():
        raise ServingReleaseError(f"previous release directory missing: {prev_dir}")

    verify_release(prev_dir)
    pointer_doc = {
        "schema_version": "serving-pointer.v1",
        "release_id": str(prev_id),
        "release_relpath": to_relpath(prev_dir, layout.data_root),
        "previous_release_id": current["release_id"],
        "published_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write(layout.current_pointer, encoded(pointer_doc))
    return pointer_doc


def cleanup_releases(data_root: Path | str, keep: int = 2) -> List[Path]:
    """Remove staging/tmp leftovers and old releases outside (active, previous) beyond keep."""
    layout = DataLayout(data_root)
    releases_dir = layout.releases_dir
    _cleanup_staging_and_tmp(releases_dir)
    if not releases_dir.is_dir():
        return []

    protected = set()
    if layout.current_pointer.exists():
        current = read_current_pointer(layout.data_root)
        if current is not None:
            protected.add(str(current["release_id"]))
            if current.get("previous_release_id"):
                protected.add(str(current["previous_release_id"]))

    candidates = [p for p in releases_dir.iterdir() if p.is_dir() and not p.name.startswith(".")]
    non_protected = sorted(
        (p for p in candidates if p.name not in protected),
        key=lambda p: (p.stat().st_mtime, p.name),
        reverse=True,
    )
    extra_keep = max(0, int(keep) - len(protected))
    removed: List[Path] = []
    for old_dir in non_protected[extra_keep:]:
        shutil.rmtree(old_dir, ignore_errors=False)
        removed.append(old_dir)
    return removed
