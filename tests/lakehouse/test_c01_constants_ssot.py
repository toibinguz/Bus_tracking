"""Contract tests for C01: zero dead constants in config/system_config.py and single-source SSOT."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

# Dynamically referenced via getattr(policy, key) in modules/lakehouse/hdfs/silver_spark_job.py
_DYNAMIC_POLICY_KEYS = {
    "FRENET_MIN_FORWARD_WINDOW_M",
    "MAX_CORRIDOR_CROSS_TRACK_M",
    "MAX_GPS_BACKWARD_JITTER_M",
    "GPS_DRIFT_MAX_SPEED_KMPH",
    "GPS_DRIFT_MIN_DIST_M",
    "BATCH_HMM_HORIZON_SEC",
    "FRENET_MAX_SPEED_MPS",
    "TERMINAL_RESET_ZONE_M",
}


def _declared_upper_constants(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    names.append(target.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id.isupper():
                names.append(node.target.id)
    return names


def _ast_used_names(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            used.add(node.attr)
        elif isinstance(node, ast.alias):
            used.add(node.name)
    return used


def test_ac1_1_zero_dead_constants_in_system_config():
    cfg_file = ROOT / "config" / "system_config.py"
    constants = _declared_upper_constants(cfg_file)
    assert constants, "expected constants in config/system_config.py"

    used: set[str] = set(_DYNAMIC_POLICY_KEYS)
    for base in ("config", "modules", "core_cpp", "scripts"):
        d = ROOT / base
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            if p.suffix == ".py":
                tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"), filename=str(p))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                        used.add(node.id)
                    elif isinstance(node, ast.Attribute):
                        used.add(node.attr)
                    elif isinstance(node, ast.ImportFrom) and p.resolve() != cfg_file.resolve():
                        for alias in node.names:
                            used.add(alias.name)
            elif p.suffix in {".cpp", ".hpp"}:
                text = p.read_text(encoding="utf-8", errors="ignore")
                used.update(re.findall(r"\b[A-Z][A-Z0-9_]+\b", text))

    dead = [name for name in constants if name not in used]
    assert dead == [], f"Dead constants remaining in config/system_config.py: {dead}"


def test_ac1_1_pool_growth_and_dead_helpers_removed():
    import config.system_config as cfg

    for removed in (
        "POOL_START_DATE",
        "BASE_POOL_SIZE",
        "HOURLY_GROWTH_RATE",
        "DAILY_GROWTH_RATE",
        "get_current_progressive_pool_size",
        "OSM_TILE_SERVERS",
        "DEFAULT_TILE_SERVER",
        "get_tile_layer_config",
        "get_database_path",
        "is_peak_hours",
        "normalize_direction_int",
        "MIN_CLUSTER_ROUTE_DAYS",
        "DEAD_RECKONING_TAU_HALF_LIFE_S",
        "PHYS_W_PROBE",
        "NEXT_BUS_HEADWAY_HINT_TEXT",
    ):
        assert not hasattr(cfg, removed), f"Removed symbol still present on system_config: {removed}"

    # Verify get_busmap_device_id samples valid IDs and rotates when forced
    id_a = cfg.get_busmap_device_id()
    assert id_a in cfg.MASTER_DEVICE_POOL
    assert len(cfg.MASTER_DEVICE_POOL) == cfg.MAX_POOL_SIZE == 5000
    assert cfg.get_busmap_device_id(bad_device_id=id_a, force_rotate=True) in cfg.MASTER_DEVICE_POOL


def test_ac1_2_zero_duplicate_ssot_and_no_hardcoded_hdfs_uris():
    import config.system_config as cfg
    from modules.eta.serving import nats_speed_view, speed_view_store
    from modules.ingestion.crawler import device_pool

    cfg_constants = set(_declared_upper_constants(ROOT / "config" / "system_config.py"))
    assert device_pool.MASTER_DEVICE_POOL is cfg.MASTER_DEVICE_POOL
    assert device_pool.MAX_POOL_SIZE == cfg.MAX_POOL_SIZE
    assert nats_speed_view.DEFAULT_SPEED_VIEW_TTL_SEC == cfg.DEFAULT_SPEED_VIEW_TTL_SEC
    assert speed_view_store.DEFAULT_SPEED_VIEW_TTL_SEC == cfg.DEFAULT_SPEED_VIEW_TTL_SEC
    assert nats_speed_view.DEFAULT_HEALTH_STALE_SEC == cfg.DEFAULT_HEALTH_STALE_SEC
    assert speed_view_store.DEFAULT_HEALTH_STALE_SEC == cfg.DEFAULT_HEALTH_STALE_SEC

    # Scan all modules/ & scripts/ for top-level UPPER_CASE redeclarations colliding with system_config
    collisions: list[str] = []
    for base in ("modules", "scripts"):
        for p in (ROOT / base).rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            for name in _declared_upper_constants(p):
                if name in cfg_constants:
                    collisions.append(f"{p.relative_to(ROOT).as_posix()}: {name}")
    assert collisions == [], f"Duplicate constants colliding with config/system_config.py: {collisions}"

    pattern = re.compile(r"hdfs://|/bus-eta/|http://namenode:9870")
    offenders: list[str] = []
    for base in ("modules", "scripts"):
        for p in (ROOT / base).rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            for idx, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
                if pattern.search(line):
                    # Allow scheme check `startswith("hdfs://")` in layout.py
                    if p.name == "layout.py" and 'startswith("hdfs://")' in line:
                        continue
                    offenders.append(f"{p.relative_to(ROOT).as_posix()}:{idx}: {line.strip()}")
    assert offenders == [], f"Hardcoded HDFS URIs outside config/system_config.py: {offenders}"


def test_ac1_2_hdfs_env_overrides_normalized():
    env = os.environ.copy()
    env.update(
        {
            "HDFS_BASE_PREFIX": "custom-bus/v2/",
            "HDFS_NAMENODE_URI": "hdfs://alt-nn:8020/",
            "WEBHDFS_URL": "http://alt-nn:9870/",
        }
    )
    code = (
        "import config.system_config as cfg; "
        "assert cfg.HDFS_BASE_PREFIX == '/custom-bus/v2', cfg.HDFS_BASE_PREFIX; "
        "assert cfg.HDFS_DEFAULT_NAMENODE == 'hdfs://alt-nn:8020', cfg.HDFS_DEFAULT_NAMENODE; "
        "assert cfg.WEBHDFS_DEFAULT_URL == 'http://alt-nn:9870', cfg.WEBHDFS_DEFAULT_URL; "
        "assert cfg.HDFS_DEFAULT_ROOT == 'hdfs://alt-nn:8020/custom-bus/v2', cfg.HDFS_DEFAULT_ROOT"
    )
    res = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr


def test_ac1_5_crawl_cloud_uses_max_pool_size_without_heavy_imports():
    code = (
        "import sys, types; "
        "import modules.ingestion.crawler.cloud_crawler_runner as runner; "
        "assert runner.MAX_POOL_SIZE == 5000; "
        "assert not hasattr(runner, 'get_current_progressive_pool_size'); "
        "called = []; "
        "runner.main = lambda: called.append(list(sys.argv)); "
        "sys.path.insert(0, 'scripts'); "
        "import crawl; "
        "rc = crawl.main(['cloud']); "
        "heavy = [m for m in ('pyarrow', 'xgboost', 'fastapi', 'pandas', 'pyspark', 'sklearn', 'torch', 'scipy') if m in sys.modules]; "
        "assert rc == 0 and called == [['crawl.py cloud']] and not heavy, (rc, called, heavy)"
    )
    res = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
