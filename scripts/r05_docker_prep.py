"""Prepare R05 Docker staging from the same 405-file two-day input."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.ingestion.gtfs import ingest_busmap_canonical as gtfs  # noqa: F401
from modules.lakehouse.hdfs.hf_bronze import descriptor
from modules.lakehouse.hdfs.reference_export import load_reference
from modules.lakehouse.pipeline.spec import digest, encoded

BASE = ROOT / "docs/bao-cao/kiem-chung/revisions/R05"
INPUT = BASE / "work/input"
STAGE = BASE / "work/docker_staging/v1"
DB = ROOT / "data/serving_bus_system.db"
NS = "/bus-eta/v1"

ref = encoded(load_reference(DB))
ref_path = f"reference/history/sha256={digest(ref)}/reference.json"
(STAGE / ref_path).parent.mkdir(parents=True, exist_ok=True)
(STAGE / ref_path).write_bytes(ref)

revision = hashlib.sha256(b"r05-two-day-real-subset").hexdigest()[:40]
batch_ids = []
bytes_total = 0
for path in sorted(p for p in INPUT.rglob("*") if p.is_file()):
    content = path.read_bytes()
    rel = path.relative_to(INPUT).as_posix()
    desc = descriptor("r05", revision, "raw_data/" + rel, content)
    batch_ids.append(desc["batch_id"])
    bytes_total += len(content)
    target = STAGE / desc["hdfs_raw_path"][len(NS) + 1:]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    man = STAGE / "_received/hf_batch" / desc["batch_id"] / "manifest.json"
    man.parent.mkdir(parents=True, exist_ok=True)
    man.write_bytes(encoded(desc))

summary = {"reference_path": ref_path, "reference_sha256": digest(ref), "batch_count": len(batch_ids),
           "bytes": bytes_total, "revision": revision, "dataset": "r05",
           "batch_ids_file": str((BASE / "work/docker_batch_ids.json"))}
(BASE / "work/docker_batch_ids.json").write_text(json.dumps(batch_ids), encoding="utf-8")
(BASE / "work/docker_staging_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))