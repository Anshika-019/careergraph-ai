"""Rebuild the committed sample Relate store from the files in data/samples/.

    python scripts/seed_sample_graph.py            # rebuild data/sample_store/careergraph_sample.rl
    python scripts/seed_sample_graph.py --reset-work  # also replace the app's working store with it
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):  # Windows consoles/pipes may default to cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from careergraph import config, service  # noqa: E402
from careergraph.store import GraphStore  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset-work", action="store_true", help="also reset the app's working store")
    args = parser.parse_args()

    path = config.SAMPLE_STORE
    if path.exists():
        path.unlink()
    store = GraphStore(path)
    store.init_schema()
    store.seed_knowledge()
    print(f"Knowledge layer seeded into {path}")

    print("Loading samples and matching every candidate against every job…")
    service.seed_samples(store, verbose=True)

    stats = store.stats()
    print(f"\nDone: {stats['nodes']} nodes, {stats['relationships']} relationships, {stats['file_bytes'] / 1024:.0f} KB")
    if args.reset_work:
        GraphStore().factory_reset()
        print(f"Working store reset: {config.WORK_STORE}")


if __name__ == "__main__":
    main()
