"""Write extracted profiles and job postings into the Relate graph.

Each ingest runs in a single Relate transaction: either the whole candidate /
job subgraph is written, or nothing is. Ingest is idempotent: ids are derived
from the document text, so re-uploading the same resume replaces its subgraph.

Graph written for a candidate::

    (c:Candidate)-[:KNOWS {sources, mentions, years}]->(:Technology)
    (c)-[:HAS_SKILL {sources, mentions}]->(:Skill)
    (c)-[:HAS_EXPERIENCE]->(e:Experience)-[:USED]->(:Technology|:Skill)
    (c)-[:BUILT]->(p:Project)-[:USES]->(:Technology|:Skill)

Graph written for a job::

    (j:JobRole)-[:HAS_REQUIREMENT]->(r:JobRequirement {importance, mode, weight})
    (r)-[:REQUIRES]->(:Technology|:Skill)
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import config
from .extraction import CandidateProfile, JobPosting
from .store import GraphStore


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ingest_candidate(store: GraphStore, profile: CandidateProfile, source: str = "upload") -> str:
    techs = [{"key": t.key, "sources": t.sources, "mentions": t.mentions, "years": t.years} for t in profile.technologies]
    skills = [{"key": s.key, "sources": s.sources, "mentions": s.mentions} for s in profile.skills]
    exps = [{"id": f"{profile.id}:e{i}", "title": e.title, "company": e.company, "start": e.start, "end": e.end,
             "years": e.years, "highlights": e.highlights, "keys": e.techs + e.skills}
            for i, e in enumerate(profile.experiences, 1)]
    projs = [{"id": f"{profile.id}:p{i}", "name": p.name, "description": p.description, "keys": p.techs + p.skills}
             for i, p in enumerate(profile.projects, 1)]

    with store.transaction() as conn:
        _delete_candidate(conn, profile.id)
        conn.execute(
            "CREATE (c:Candidate {id: $id, name: $name, headline: $headline, total_years: $years, "
            "source: $source, created_at: $now})",
            {"id": profile.id, "name": profile.name, "headline": profile.headline, "years": profile.total_years,
             "source": source, "now": _now()})
        conn.execute(
            "MATCH (c:Candidate {id: $id}) UNWIND $rows AS r MATCH (t:Technology {key: r.key}) "
            "CREATE (c)-[:KNOWS {sources: r.sources, mentions: r.mentions, years: r.years}]->(t)",
            {"id": profile.id, "rows": techs})
        conn.execute(
            "MATCH (c:Candidate {id: $id}) UNWIND $rows AS r MATCH (s:Skill {key: r.key}) "
            "CREATE (c)-[:HAS_SKILL {sources: r.sources, mentions: r.mentions}]->(s)",
            {"id": profile.id, "rows": skills})
        conn.execute(
            "MATCH (c:Candidate {id: $id}) UNWIND $rows AS r "
            "CREATE (c)-[:HAS_EXPERIENCE]->(:Experience {id: r.id, title: r.title, company: r.company, "
            "start: r.start, end: r.end, years: r.years, highlights: r.highlights})",
            {"id": profile.id, "rows": exps})
        conn.execute(
            "UNWIND $rows AS r MATCH (e:Experience {id: r.id}) UNWIND r.keys AS k "
            "MATCH (x) WHERE (x:Technology OR x:Skill) AND x.key = k MERGE (e)-[:USED]->(x)",
            {"rows": exps})
        conn.execute(
            "MATCH (c:Candidate {id: $id}) UNWIND $rows AS r "
            "CREATE (c)-[:BUILT]->(:Project {id: r.id, name: r.name, description: r.description})",
            {"id": profile.id, "rows": projs})
        conn.execute(
            "UNWIND $rows AS r MATCH (p:Project {id: r.id}) UNWIND r.keys AS k "
            "MATCH (x) WHERE (x:Technology OR x:Skill) AND x.key = k MERGE (p)-[:USES]->(x)",
            {"rows": projs})
    return profile.id


def _delete_candidate(conn, candidate_id: str) -> None:
    conn.execute("MATCH (c:Candidate {id: $id}) OPTIONAL MATCH (c)-[:HAS_EXPERIENCE|BUILT|HAS_GAP]->(x) "
                 "DETACH DELETE x", {"id": candidate_id})
    conn.execute("MATCH (c:Candidate {id: $id}) DETACH DELETE c", {"id": candidate_id})


def ingest_job(store: GraphStore, job: JobPosting, source: str = "upload") -> str:
    reqs = [{"id": r.id, "text": r.text, "importance": r.importance, "mode": r.mode, "min_years": r.min_years,
             "weight": config.IMPORTANCE_WEIGHT[r.importance], "keys": [k for _, k in r.targets]}
            for r in job.requirements]
    with store.transaction() as conn:
        conn.execute("MATCH (j:JobRole {id: $id}) OPTIONAL MATCH (j)-[:HAS_REQUIREMENT]->(r) "
                     "OPTIONAL MATCH (g:SkillGap)-[:FOR_JOB]->(j) DETACH DELETE r, g", {"id": job.id})
        conn.execute("MATCH (j:JobRole {id: $id}) DETACH DELETE j", {"id": job.id})
        conn.execute(
            "CREATE (:JobRole {id: $id, title: $title, company: $company, seniority: $seniority, "
            "min_years: $min_years, unrecognized: $unrecognized, source: $source, created_at: $now})",
            {"id": job.id, "title": job.title, "company": job.company, "seniority": job.seniority,
             "min_years": job.min_years, "unrecognized": job.unrecognized, "source": source, "now": _now()})
        conn.execute(
            "MATCH (j:JobRole {id: $id}) UNWIND $rows AS r "
            "CREATE (j)-[:HAS_REQUIREMENT]->(:JobRequirement {id: r.id, text: r.text, importance: r.importance, "
            "mode: r.mode, min_years: r.min_years, weight: r.weight})",
            {"id": job.id, "rows": reqs})
        conn.execute(
            "UNWIND $rows AS r MATCH (q:JobRequirement {id: r.id}) UNWIND r.keys AS k "
            "MATCH (x) WHERE (x:Technology OR x:Skill) AND x.key = k MERGE (q)-[:REQUIRES]->(x)",
            {"rows": reqs})
    return job.id
