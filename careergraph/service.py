"""High-level operations used by the UI, the CLI scripts and the tests."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import extraction, ingest, matching
from .extraction import CandidateProfile, JobPosting, Vocabulary
from .parsing import InputError, validate_text
from .store import GraphStore

Q_SKILL_UNLOCKS = """
MATCH (c:Candidate {id: $cid})-[:HAS_GAP]->(g:SkillGap)-[:GAP_IN]->(t)
MATCH (g)-[:FOR_JOB]->(j:JobRole)
RETURN t.name AS skill, labels(t)[0] AS kind, count(DISTINCT j) AS jobs,
       collect(DISTINCT j.title) AS job_titles, round(sum(g.weight * (1 - g.credit)) * 100) / 100 AS impact
ORDER BY impact DESC, jobs DESC
LIMIT 10
"""

Q_MARKET_DEMAND = """
MATCH (j:JobRole)-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t:Technology)
RETURN t.name AS technology, count(DISTINCT j) AS jobs,
       sum(CASE r.importance WHEN 'required' THEN 1 ELSE 0 END) AS required_in
ORDER BY jobs DESC, required_in DESC, technology
LIMIT 15
"""

Q_MATCH_MATRIX = """
MATCH (c:Candidate)-[m:MATCHED]->(j:JobRole)
RETURN c.name AS candidate, j.title AS job, m.score AS score, m.keyword_score AS keyword_score
ORDER BY candidate, job
"""


@dataclass
class AnalysisResult:
    candidate_id: str
    job_id: str
    profile: CandidateProfile
    job: JobPosting
    report: matching.MatchReport


def vocabulary(store: GraphStore) -> Vocabulary:
    rows = store.vocabulary()
    if not rows:
        raise RuntimeError("The knowledge layer is empty. Use 'Factory reset' on the Inspect page.")
    return Vocabulary(rows)


def add_candidate(store: GraphStore, resume_text: str, display_name: str | None = None,
                  source: str = "upload") -> CandidateProfile:
    text = validate_text(resume_text, "resume")
    profile = extraction.extract_resume(text, vocabulary(store), display_name)
    if not profile.technologies and not profile.skills:
        raise InputError("No recognisable skills or technologies were found in the resume.")
    ingest.ingest_candidate(store, profile, source)
    return profile


def add_job(store: GraphStore, job_text: str, source: str = "upload") -> JobPosting:
    text = validate_text(job_text, "job description")
    job = extraction.extract_job(text, vocabulary(store))
    if not job.requirements:
        raise InputError("No recognisable requirements were found in the job description. "
                         "Add bullet points that name technologies or skills.")
    ingest.ingest_job(store, job, source)
    return job


def analyze(store: GraphStore, resume_text: str, job_text: str, display_name: str | None = None,
            source: str = "upload", job_source: str | None = None) -> AnalysisResult:
    """Ingest both documents and match them. ``source``/``job_source`` tag each node as
    'sample' or 'upload' so "Delete uploaded data" never removes sample data."""
    store.ensure_ready()
    profile = add_candidate(store, resume_text, display_name, source)
    job = add_job(store, job_text, job_source or source)
    store.query("MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid}) MERGE (c)-[:TARGETS]->(j)",
                {"cid": profile.id, "jid": job.id})
    report = matching.match(store, profile.id, job.id)
    return AnalysisResult(profile.id, job.id, profile, job, report)


def seed_samples(store: GraphStore, verbose: bool = False) -> None:
    """Load every sample resume and job, then match all candidates against all jobs."""
    from . import config

    for f in sorted((config.SAMPLES_DIR / "resumes").glob("*.txt")):
        p = add_candidate(store, f.read_text(encoding="utf-8"), source="sample")
        if verbose:
            print(f"  + Candidate {p.name:<14} {len(p.technologies):>2} technologies, "
                  f"{len(p.experiences)} roles, {len(p.projects)} projects")
    for f in sorted((config.SAMPLES_DIR / "jobs").glob("*.txt")):
        j = add_job(store, f.read_text(encoding="utf-8"), source="sample")
        if verbose:
            print(f"  + JobRole   {j.title:<34} {len(j.requirements)} requirements")
    for c in list_candidates(store):
        for r in match_all_jobs(store, c["id"]):
            if verbose:
                print(f"  {c['name']:<12} → {r.job['title']:<34} graph {r.score:5.1f}%  keyword {r.keyword_score:5.1f}%")


def list_candidates(store: GraphStore) -> list[dict[str, Any]]:
    return store.query("MATCH (c:Candidate) OPTIONAL MATCH (c)-[:KNOWS]->(t) "
                       "RETURN c.id AS id, c.name AS name, c.headline AS headline, c.total_years AS years, "
                       "c.source AS source, count(t) AS technologies ORDER BY name")


def list_jobs(store: GraphStore) -> list[dict[str, Any]]:
    return store.query("MATCH (j:JobRole) OPTIONAL MATCH (j)-[:HAS_REQUIREMENT]->(r) "
                       "RETURN j.id AS id, j.title AS title, j.company AS company, j.seniority AS seniority, "
                       "j.source AS source, count(r) AS requirements ORDER BY title")


def match_all_jobs(store: GraphStore, cid: str) -> list[matching.MatchReport]:
    reports = [matching.match(store, cid, j["id"]) for j in list_jobs(store)]
    return sorted(reports, key=lambda r: r.score, reverse=True)


def skill_unlocks(store: GraphStore, cid: str) -> list[dict[str, Any]]:
    return store.query(Q_SKILL_UNLOCKS, {"cid": cid})


def market_demand(store: GraphStore) -> list[dict[str, Any]]:
    return store.query(Q_MARKET_DEMAND)


def match_matrix(store: GraphStore) -> list[dict[str, Any]]:
    return store.query(Q_MATCH_MATRIX)
