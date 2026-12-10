"""Thin, safe wrapper around a persistent Relate store.

Design notes
------------
* **Single-file store (``.rl``)**: one portable file holds the WAL, snapshot and
  catalog. Easy to commit as a sample, copy, back up and attach to a bug report.
* **Short-lived connections**: Relate connections are thread-affine and a
  writable ``.rl`` store admits one process at a time. Streamlit reruns scripts
  on different threads, so every operation opens a connection, runs, and closes
  it (opening takes ~2 ms). A process-wide lock serialises access.
* **Autocommit per statement** for reads; ``transaction()`` groups writes so an
  ingest is all-or-nothing.
"""
from __future__ import annotations

import shutil
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import relate

from . import config, taxonomy

_LOCK = threading.RLock()


class StoreBusyError(RuntimeError):
    """Raised when another process holds the store's writer lease."""


class ReadOnlyQueryError(ValueError):
    """Raised when a write statement is sent to the read-only Cypher console."""


class GraphStore:
    """All graph access goes through this class."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else config.WORK_STORE

    # ------------------------------------------------------------------ #
    # Connection handling
    # ------------------------------------------------------------------ #
    @contextmanager
    def connect(self, read_only: bool = False) -> Iterator[relate.Connection]:
        with _LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                conn = relate.connect(str(self.path), read_only=read_only)
            except relate.OperationalError as exc:
                if "locked" in str(exc).lower():
                    raise StoreBusyError(
                        f"The Relate store {self.path} is open in another process "
                        "(e.g. the Streamlit app). Stop it or wait a moment and retry."
                    ) from exc
                raise
            try:
                yield conn
            finally:
                conn.close()

    @contextmanager
    def transaction(self) -> Iterator[relate.Connection]:
        """Group writes atomically; rolls back on any exception."""
        with self.connect() as conn:
            conn.autocommit = False
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def query(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Run a statement and return plain dict rows (nodes become property dicts)."""
        with self.connect() as conn:
            return [row.data() for row in conn.execute(cypher, params or {})]

    def run_readonly(self, cypher: str, params: dict[str, Any] | None = None):
        """Console entry point: refuse anything that is not a pure read.

        Uses Relate's own planner (``Connection.classify``) instead of keyword
        guessing, so ``PROFILE CREATE`` etc. are caught. Returns
        ``(rows, ResultGraph)``.
        """
        with self.connect() as conn:
            summary = conn.classify(cypher, params or {})
            if summary.query_type != "r":
                raise ReadOnlyQueryError(
                    f"Only read queries are allowed here (Relate classified this as '{summary.query_type}')."
                )
            cur = conn.execute(cypher, params or {})
            rows = cur.fetchall()
            graph = cur.graph()  # public API: de-duplicated Node/Relationship entities
            return [r.to_dict() for r in rows], graph

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def exists(self) -> bool:
        return self.path.exists()

    def ensure_ready(self) -> None:
        """Create the working store on first run (copy of the sample, else seed)."""
        with _LOCK:
            if self.path.exists():
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            is_file_store = self.path.suffix == ".rl"
            if is_file_store and self.path != config.SAMPLE_STORE and config.SAMPLE_STORE.exists():
                shutil.copyfile(config.SAMPLE_STORE, self.path)  # fast path: copy the committed sample
            else:
                self.init_schema()
                self.seed_knowledge()
                if not is_file_store:  # directory store: rebuild the sample graph from source files
                    from .service import seed_samples

                    seed_samples(self)

    def factory_reset(self) -> bool:
        """Delete the working store and restore it from the committed sample."""
        with _LOCK:
            if self.path.is_dir():
                shutil.rmtree(self.path)
            elif self.path.exists():
                self.path.unlink()
            self.ensure_ready()
        return True

    def clear_user_data(self) -> None:
        """Remove candidates, jobs and analysis results; keep the knowledge layer."""
        with self.transaction() as conn:
            for label in ("SkillGap", "Experience", "Project", "JobRequirement", "Candidate", "JobRole"):
                conn.execute(f"MATCH (n:{label}) DETACH DELETE n")

    def delete_uploaded(self) -> int:
        """Remove only user-uploaded candidates/jobs (keeps samples + knowledge layer)."""
        with self.transaction() as conn:
            n = conn.execute("MATCH (c:Candidate {source: 'upload'}) RETURN count(c) AS n").single().n
            n += conn.execute("MATCH (j:JobRole {source: 'upload'}) RETURN count(j) AS n").single().n
            conn.execute("MATCH (c:Candidate {source: 'upload'}) "
                         "OPTIONAL MATCH (c)-[:HAS_EXPERIENCE|BUILT|HAS_GAP]->(x) DETACH DELETE x, c")
            conn.execute("MATCH (j:JobRole {source: 'upload'}) OPTIONAL MATCH (j)-[:HAS_REQUIREMENT]->(r) "
                         "OPTIONAL MATCH (g:SkillGap)-[:FOR_JOB]->(j) DETACH DELETE r, g, j")
        return n

    def init_schema(self) -> None:
        stmts = [
            "CREATE CONSTRAINT candidate_id IF NOT EXISTS FOR (n:Candidate) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT job_id IF NOT EXISTS FOR (n:JobRole) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT skill_key IF NOT EXISTS FOR (n:Skill) REQUIRE n.key IS UNIQUE",
            "CREATE CONSTRAINT tech_key IF NOT EXISTS FOR (n:Technology) REQUIRE n.key IS UNIQUE",
            "CREATE CONSTRAINT resource_key IF NOT EXISTS FOR (n:LearningResource) REQUIRE n.key IS UNIQUE",
            "CREATE INDEX req_id IF NOT EXISTS FOR (n:JobRequirement) ON (n.id)",
            "CREATE INDEX gap_id IF NOT EXISTS FOR (n:SkillGap) ON (n.id)",
        ]
        with self.connect() as conn:
            for s in stmts:
                conn.execute(s)

    def seed_knowledge(self) -> None:
        """MERGE the taxonomy into the graph (idempotent)."""
        problems = taxonomy.validate()
        if problems:
            raise ValueError("Taxonomy problems: " + "; ".join(problems))
        skills = [{"key": k, **v} for k, v in taxonomy.SKILLS.items()]
        techs = [{"key": k, "name": v["name"], "category": v["category"], "aliases": v["aliases"],
                  "hours": v.get("hours", 10)} for k, v in taxonomy.TECHNOLOGIES.items()]
        demonstrates = [{"t": k, "s": s} for k, v in taxonomy.TECHNOLOGIES.items() for s in v.get("demonstrates", [])]
        builds_on = [{"t": k, "p": p} for k, v in taxonomy.TECHNOLOGIES.items() for p in v.get("builds_on", [])]
        similar = [{"a": a, "b": b, "w": w} for a, b, w in taxonomy.SIMILAR_TO]
        resources = [{"key": k, "title": t, "url": u, "provider": p, "target": tg}
                     for k, t, u, p, tg in taxonomy.RESOURCES]
        with self.transaction() as conn:
            conn.execute("UNWIND $rows AS r MERGE (s:Skill {key: r.key}) "
                         "SET s.name = r.name, s.category = r.category, s.aliases = r.aliases", {"rows": skills})
            conn.execute("UNWIND $rows AS r MERGE (t:Technology {key: r.key}) "
                         "SET t.name = r.name, t.category = r.category, t.aliases = r.aliases, t.hours = r.hours",
                         {"rows": techs})
            conn.execute("UNWIND $rows AS r MATCH (t:Technology {key: r.t}), (s:Skill {key: r.s}) "
                         "MERGE (t)-[:DEMONSTRATES]->(s)", {"rows": demonstrates})
            conn.execute("UNWIND $rows AS r MATCH (t:Technology {key: r.t}), (p:Technology {key: r.p}) "
                         "MERGE (t)-[:BUILDS_ON]->(p)", {"rows": builds_on})
            conn.execute("UNWIND $rows AS r MATCH (a:Technology {key: r.a}), (b:Technology {key: r.b}) "
                         "MERGE (a)-[s:SIMILAR_TO]->(b) SET s.weight = r.w", {"rows": similar})
            conn.execute("UNWIND $rows AS r MERGE (l:LearningResource {key: r.key}) "
                         "SET l.title = r.title, l.url = r.url, l.provider = r.provider, l.cost = 'free'",
                         {"rows": resources})
            conn.execute("UNWIND $rows AS r MATCH (l:LearningResource {key: r.key}) "
                         "MATCH (x) WHERE (x:Technology OR x:Skill) AND x.key = r.target "
                         "MERGE (l)-[:TEACHES]->(x)", {"rows": resources})

    # ------------------------------------------------------------------ #
    # Inspection
    # ------------------------------------------------------------------ #
    def stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            labels = [r.data() for r in conn.execute(
                "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS count ORDER BY count DESC")]
            rels = [r.data() for r in conn.execute(
                "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count ORDER BY count DESC")]
            mem = conn.memory_usage()
        return {
            "path": str(self.path),
            "mode": "single-file (.rl)" if self.path.suffix == ".rl" else "directory (WAL + Parquet)",
            "file_bytes": _size_on_disk(self.path),
            "nodes": sum(r["count"] for r in labels),
            "relationships": sum(r["count"] for r in rels),
            "labels": labels,
            "relationship_types": rels,
            "logical_bytes": mem.used,
        }

    def vocabulary(self) -> list[dict[str, Any]]:
        """Names + aliases of every Skill/Technology, read from the graph."""
        return self.query(
            "MATCH (n) WHERE n:Technology OR n:Skill "
            "RETURN n.key AS key, labels(n)[0] AS kind, n.name AS name, n.aliases AS aliases")


def _size_on_disk(path: Path) -> int:
    if path.is_dir():
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return path.stat().st_size if path.exists() else 0
