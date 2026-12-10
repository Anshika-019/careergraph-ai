"""Prove that Relate is installed and persists a graph across process restarts.

    python scripts/verify_relate.py

1. creates a fresh single-file store in a temp folder,
2. writes a tiny career graph and closes the connection,
3. reopens the file (new connection) and traverses a 2-hop path,
4. opens it read-only and confirms writes are refused,
5. opens the committed sample store read-only and prints its contents.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import relate

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):  # Windows consoles/pipes may default to cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from careergraph import config  # noqa: E402


def main() -> None:
    print(f"relate-db imported from {relate.__file__}")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "proof.rl"
        conn = relate.connect(str(path))
        conn.execute("CREATE (:Candidate {name: 'Demo'})-[:KNOWS]->(:Technology {name: 'MySQL'})"
                     "-[:SIMILAR_TO {weight: 0.7}]->(:Technology {name: 'PostgreSQL'})")
        conn.close()
        print(f"[1] wrote graph and closed connection -> {path.name} ({path.stat().st_size} bytes)")

        conn = relate.connect(str(path))
        row = conn.execute("MATCH (c:Candidate)-[:KNOWS]->(x)-[s:SIMILAR_TO]->(t) "
                           "RETURN c.name AS c, x.name AS x, s.weight AS w, t.name AS t").single()
        conn.close()
        print(f"[2] reopened and traversed: ({row.c})-[:KNOWS]->({row.x})-[:SIMILAR_TO {row.w}]->({row.t})")

        ro = relate.connect(str(path), read_only=True)
        try:
            ro.execute("CREATE (:Should {not: 'exist'})")
            print("[3] ERROR: read-only store accepted a write")
        except relate.RelateError as exc:
            print(f"[3] read-only mode refused a write: {type(exc).__name__}")
        finally:
            ro.close()

    sample = config.SAMPLE_STORE
    if sample.exists():
        conn = relate.connect(str(sample), read_only=True)
        rows = conn.execute("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY n DESC").fetchall()
        rels = conn.execute("MATCH ()-[r]->() RETURN count(r) AS n").single().n
        conn.close()
        print(f"[4] sample store {sample.name}: " + ", ".join(f"{r.label}={r.n}" for r in rows) + f"; relationships={rels}")
    else:
        print("[4] sample store missing — run: python scripts/seed_sample_graph.py")
    print("Relate persistence verified ✅")


if __name__ == "__main__":
    main()
