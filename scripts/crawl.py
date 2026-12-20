"""Unified Crawler & HuggingFace dataset sync CLI entrypoint."""
from __future__ import annotations

import importlib
from pathlib import Path
import sys
from typing import Sequence

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    targets = {
        "cloud": "modules.ingestion.crawler.cloud_crawler_runner",
        "local": "modules.ingestion.crawler.local_production_crawler",
        "sync": "modules.ingestion.crawler.dataset_sync",
        "refresh-catalog": "modules.ingestion.crawler.catalog_refresher",
    }
    if not args or args[0] in ("-h", "--help"):
        print(
            "usage: crawl.py {cloud,local,sync,refresh-catalog} [args ...]\n\n"
            "Crawler & sync commands:\n"
            "  cloud            Single CI crawler step\n"
            "  local            Continuous local production crawler\n"
            "  sync             Sync raw dataset files from Hugging Face\n"
            "  refresh-catalog  Daily vehicle catalog health check & refresh",
            flush=True,
        )
        return 0

    sub, *rest = args
    if sub not in targets:
        raise SystemExit(f"unknown subcommand: {sub!r} (expected one of {', '.join(targets)})")
    if sub in ("cloud", "local", "refresh-catalog") and any(a in ("-h", "--help") for a in rest):
        extra = " [--24x7 | --always | --test]" if sub == "local" else ""
        print(f"usage: crawl.py {sub}{extra}", flush=True)
        return 0

    mod = importlib.import_module(targets[sub])
    saved_argv = sys.argv
    try:
        sys.argv = [f"crawl.py {sub}", *rest]
        rc = mod.main()
    finally:
        sys.argv = saved_argv
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
