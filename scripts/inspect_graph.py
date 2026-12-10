"""Inspect the CareerGraph Relate store from the terminal.

    python scripts/inspect_graph.py                       # summary of the working store
    python scripts/inspect_graph.py --sample              # summary of the committed sample store
    python scripts/inspect_graph.py --query "MATCH (c:Candidate) RETURN c.name AS name"

Queries are read-only (checked with Relate's Connection.classify).
Note: a .rl store admits one process at a time; if the Streamlit app is busy
writing, retry after a second.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):  # Windows consoles/pipes may default to cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from careergraph import config, service  # noqa: E402
from careergraph.store import GraphStore  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", action="store_true", help="inspect the committed sample store")
    ap.add_argument("--query", "-q", help="read-only Cypher to run")
    args = ap.parse_args()

    store = GraphStore(config.SAMPLE_STORE if args.sample else config.WORK_STORE)
    if not store.exists():
        if args.sample:
            sys.exit("Sample store missing. Run: python scripts/seed_sample_graph.py")
        store.ensure_ready()

    if args.query:
        rows, graph = store.run_readonly(args.query)
        for r in rows:
            print(json.dumps(r, default=str))
        print(f"-- {len(rows)} row(s), {len(graph.nodes)} node(s), {len(graph.relationships)} relationship(s)")
        return

    s = store.stats()
    print(f"Store: {s['path']}  ({s['mode']}, {s['file_bytes'] / 1024:.0f} KB)")
    print(f"Nodes: {s['nodes']}   Relationships: {s['relationships']}")
    print("\nNodes by label:")
    for r in s["labels"]:
        print(f"  {r['label']:<18} {r['count']}")
    print("\nRelationships by type:")
    for r in s["relationship_types"]:
        print(f"  {r['type']:<18} {r['count']}")
    print("\nCandidates:")
    for c in service.list_candidates(store):
        print(f"  {c['name']:<16} {c['headline'] or '':<32} {c['technologies']} technologies ({c['source']})")
    print("\nJobs:")
    for j in service.list_jobs(store):
        print(f"  {j['title']:<36} {j['company'] or '':<28} {j['requirements']} requirements ({j['source']})")
    matrix = service.match_matrix(store)
    if matrix:
        print("\nStored MATCHED scores (graph vs keyword):")
        for m in matrix:
            print(f"  {m['candidate']:<14} → {m['job']:<34} {m['score']:5.1f}%  vs {m['keyword_score']:5.1f}%")


if __name__ == "__main__":
    main()
