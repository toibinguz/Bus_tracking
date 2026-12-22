"""
Step 3.4 — Runtime mô hình XGBoost causal-eta.v1 (40 feature, residual -> absolute).
Module: modules/eta/serving/model_runtime.py

Canonical artifact:
  - Bundle: immutable release model/ (model.json + manifest.json)
XGBoost dự báo RESIDUAL; serving dựng ETA = max(5.0, baseline_eta_p50_sec + delta).
"""

import hashlib
import logging
import os
from typing import Any, Dict, Optional, Tuple

from modules.eta.training.causal_eta_training import ResidualETA

logger = logging.getLogger(__name__)


def assign_horizon_bucket(n_stations_ahead: int) -> int:
    """Ánh xạ n_stations_ahead -> bucket 0:==1, 1:2..5, 2:6..15, 3:>15."""
    if n_stations_ahead <= 1:
        return 0
    if n_stations_ahead <= 5:
        return 1
    if n_stations_ahead <= 15:
        return 2
    return 3


class ModelRuntime:
    """Bọc ResidualETA (causal-eta.v1); an toàn khi artifact thiếu/hỏng (available == False)."""

    def __init__(
        self,
        residual_eta: Optional[ResidualETA] = None,
        manifest_routes: Tuple[str, ...] = (),
        *,
        model_dir: Optional[str] = None,
        baseline_build_id: Optional[str] = None,
        baseline_fit_end_date: Optional[str] = None,
    ):
        self._residual_eta = residual_eta
        self._known_routes = (
            set(residual_eta.domains.get("route_id_idx", [])) if residual_eta is not None else set()
        )
        self.manifest_routes: Tuple[str, ...] = tuple(str(r) for r in manifest_routes)
        self.model_dir: Optional[str] = model_dir
        self.baseline_build_id: Optional[str] = baseline_build_id
        self.baseline_fit_end_date: Optional[str] = baseline_fit_end_date
        self.identity: Dict[str, Any] = {}

    @classmethod
    def load(cls, model_dir: Optional[str] = None) -> "ModelRuntime":
        """Nạp bundle causal-eta.v1 từ model_dir tường minh; trả unavailable nếu thiếu/lỗi."""
        if not model_dir or not str(model_dir).strip():
            return cls(residual_eta=None, model_dir=None)
        effective_dir = str(model_dir)
        try:
            import json as _json

            residual = ResidualETA.load(effective_dir)
            model_path = os.path.join(effective_dir, "model.json")
            manifest_path = os.path.join(effective_dir, "manifest.json")
            manifest_routes: Tuple[str, ...] = ()
            baseline_build_id: Optional[str] = None
            baseline_fit_end_date: Optional[str] = None
            dataset_summary: Optional[Dict[str, Any]] = None
            if os.path.exists(manifest_path):
                meta = _json.loads(open(manifest_path, "r", encoding="utf-8").read())
                prov = meta.get("provenance") or {}
                raw_routes = prov.get("routes") or ()
                if not raw_routes and isinstance(meta.get("feature_files"), dict):
                    raw_routes = sorted(
                        {
                            str(k).replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".parquet")
                            for k in meta["feature_files"]
                            if str(k).endswith(".parquet")
                        }
                    )
                manifest_routes = tuple(str(r) for r in raw_routes)
                raw_bid = prov.get("baseline_build_id")
                raw_fit = prov.get("baseline_fit_end_date")
                baseline_build_id = str(raw_bid).strip() if isinstance(raw_bid, str) and raw_bid.strip() else None
                baseline_fit_end_date = str(raw_fit).strip() if isinstance(raw_fit, str) and raw_fit.strip() else None
                eval_doc = meta.get("evaluation") if isinstance(meta.get("evaluation"), dict) else {}
                overall = eval_doc.get("overall") if isinstance(eval_doc.get("overall"), dict) else {}
                base_ev = overall.get("baseline") if isinstance(overall.get("baseline"), dict) else {}
                mod_ev = overall.get("model") if isinstance(overall.get("model"), dict) else {}
                base_mae = base_ev.get("mae")
                mod_mae = mod_ev.get("mae")
                gain_pct = (
                    round((float(base_mae) - float(mod_mae)) / float(base_mae) * 100.0, 1)
                    if isinstance(base_mae, (int, float)) and isinstance(mod_mae, (int, float)) and base_mae > 0
                    else None
                )
                dataset_summary = {
                    "fit_start": prov.get("silver_start"),
                    "fit_end": prov.get("fit_end_date") or baseline_fit_end_date,
                    "train_start": prov.get("from_day"),
                    "train_end": prov.get("train_end"),
                    "validation_start": prov.get("validation_start"),
                    "validation_end": prov.get("validation_end"),
                    "test_start": prov.get("test_start"),
                    "test_end": prov.get("to_day"),
                    "rows_by_split": eval_doc.get("rows_by_split") if isinstance(eval_doc.get("rows_by_split"), dict) else None,
                    "test_metrics": {
                        "baseline_mae": round(float(base_mae), 1) if isinstance(base_mae, (int, float)) else None,
                        "model_mae": round(float(mod_mae), 1) if isinstance(mod_mae, (int, float)) else None,
                        "model_p90_ae": round(float(mod_ev["p90_ae"]), 1) if isinstance(mod_ev.get("p90_ae"), (int, float)) else None,
                        "gain_pct": gain_pct,
                    } if (base_mae is not None or mod_mae is not None) else None,
                }

            def _sha256(path: str) -> str:
                with open(path, "rb") as stream:
                    return hashlib.file_digest(stream, "sha256").hexdigest()

            runtime = cls(
                residual_eta=residual,
                manifest_routes=manifest_routes,
                model_dir=effective_dir,
                baseline_build_id=baseline_build_id,
                baseline_fit_end_date=baseline_fit_end_date,
            )
            runtime.identity = {
                "schema": "causal-eta.v1",
                "model_dir": effective_dir,
                "model_sha256": _sha256(model_path),
                "metadata_sha256": _sha256(manifest_path) if os.path.exists(manifest_path) else None,
                "best_iteration": residual.best_iteration,
                "features": list(residual.features),
                "baseline_build_id": baseline_build_id,
                "baseline_fit_end_date": baseline_fit_end_date,
                "dataset": dataset_summary,
            }
            logger.info(
                "Đã nạp causal-eta.v1 (%d feature, best_iteration=%s, %d tuyến)",
                len(residual.features),
                residual.best_iteration,
                len(runtime._known_routes),
            )
            return runtime
        except Exception as e:
            logger.error("Không nạp được causal-eta runtime (%s): %s", effective_dir, e)
            return cls(residual_eta=None, model_dir=effective_dir)

    def validate_baseline_compatibility(self, db_manifest: Optional[Dict[str, Any]]) -> str:
        """Kiểm khớp baseline_build_id và fit_end_date giữa SQLite và model manifest."""
        if not self.available:
            return "model_unavailable"
        if not self.baseline_build_id:
            logger.error("Model manifest thiếu provenance.baseline_build_id; vô hiệu hóa ML runtime (fail-closed).")
            self._residual_eta = None
            return "missing_provenance"
        db_meta = db_manifest or {}
        db_build_id = db_meta.get("build_id")
        db_fit_end = db_meta.get("fit_end_date")
        if not db_build_id or db_build_id != self.baseline_build_id:
            logger.error(
                "Mismatch baseline_build_id giữa SQLite (%r) và model (%r); vô hiệu hóa ML runtime.",
                db_build_id,
                self.baseline_build_id,
            )
            self._residual_eta = None
            return "mismatch"
        if self.baseline_fit_end_date and db_fit_end != self.baseline_fit_end_date:
            logger.error(
                "Mismatch fit_end_date giữa SQLite (%r) và model (%r); vô hiệu hóa ML runtime.",
                db_fit_end,
                self.baseline_fit_end_date,
            )
            self._residual_eta = None
            return "mismatch"
        return "verified"

    def validate_route_mapping(self, route_idx_by_code: Dict[str, int]) -> bool:
        """Kiểm tra thứ tự route_id_idx trong SQLite khớp 1:1 với danh sách route lúc train."""
        if not self.available:
            return False
        if not self.manifest_routes:
            if self._known_routes and set(route_idx_by_code.values()) != self._known_routes:
                logger.error(
                    "Mismatch route_id_idx giữa known_routes (%d tuyến) và SQLite (%d tuyến); vô hiệu hóa ML runtime.",
                    len(self._known_routes),
                    len(route_idx_by_code),
                )
                self._residual_eta = None
                return False
            return True
        expected = {code: idx for idx, code in enumerate(sorted(self.manifest_routes))}
        if len(route_idx_by_code) != len(expected) or any(
            route_idx_by_code.get(code) != idx for code, idx in expected.items()
        ):
            logger.error(
                "Mismatch route_id_idx giữa manifest (%d tuyến) và SQLite (%d tuyến); vô hiệu hóa ML runtime.",
                len(expected),
                len(route_idx_by_code),
            )
            self._residual_eta = None
            return False
        return True

    @property
    def available(self) -> bool:
        """True khi bundle causal-eta.v1 sẵn sàng."""
        return self._residual_eta is not None

    def predict_p50_with_reason(self, feature_row: Optional[Dict[str, Any]]) -> Tuple[Optional[float], str]:
        """Dự báo ETA P50 tuyệt đối kèm lý do ('ok' hoặc lý do fallback baseline)."""
        if not self.available:
            return None, "model_unavailable"
        if not feature_row:
            return None, "cold_start_causal"
        r_idx = feature_row.get("route_id_idx")
        try:
            if r_idx is None or int(r_idx) not in self._known_routes:
                return None, "unknown_route"
            eta = float(self._residual_eta.predict([feature_row], allow_unknown_routes=False)[0])
            base = float(feature_row["baseline_eta_p50_sec"])
            from .request_trace import record

            record(
                "model_prediction",
                features=feature_row,
                delta=eta - base,
                calibrator=None,
                prediction_seconds=eta,
                model=self.identity,
            )
            return eta, "ok"
        except Exception as e:
            logger.warning("Lỗi predict_p50, fallback baseline: %s", e)
            return None, "predict_error"

    def predict_p50(self, feature_row: Optional[Dict[str, Any]]) -> Optional[float]:
        """Dự báo ETA P50 tuyệt đối; trả None để fallback baseline nếu thiếu feature hoặc tuyến ngoài tập train."""
        eta, _ = self.predict_p50_with_reason(feature_row)
        return eta
