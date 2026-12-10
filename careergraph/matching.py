"""Graph-based job matching with explainable evidence paths.

Every job requirement points at one or more targets (a Technology or Skill).
For each target, four Cypher traversals look for evidence, strongest first:

====================  =====================================================================  ==========
Tier                  Graph pattern                                                          Credit
====================  =====================================================================  ==========
direct                (c)-[:KNOWS|HAS_SKILL]->(t)   (+ proof via Project / Experience)       1.0 / 0.8
implied               (c)-[:KNOWS]->(x)-[:BUILDS_ON*1..2]->(t)                                 0.9
inferred              (c)-[:KNOWS]->(x)-[:DEMONSTRATES]->(skill t)                            0.85
transferable          (c)-[:KNOWS]->(x)-[:SIMILAR_TO {weight}]-(t)                             weight
adjacent              (c)-[:KNOWS]->(x)-[:DEMONSTRATES]->(s)<-[:DEMONSTRATES]-(t)              0.25
====================  =====================================================================  ==========

The *keyword baseline* gives credit only for literal matches, which is what a
typical ATS filter does. The difference between the two scores is the value
added by connected context, and the UI shows both.

Results are written back to the graph::

    (c)-[:MATCHED {score, keyword_score, ...}]->(j)
    (c)-[:HAS_GAP]->(g:SkillGap)-[:GAP_IN]->(t), (g)-[:FOR_JOB]->(j), (g)-[:BLOCKS]->(r)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from . import config
from .store import GraphStore

# --------------------------------------------------------------------------- #
# Cypher (kept as constants so the UI can show exactly what ran)
# --------------------------------------------------------------------------- #

Q_TARGETS = """
MATCH (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t)
RETURN r.id AS req, r.text AS text, r.importance AS importance, r.mode AS mode, r.weight AS weight,
       labels(t)[0] AS kind, t.key AS key, t.name AS name
ORDER BY r.id, t.name
"""

Q_DIRECT = """
MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t)
MATCH (c)-[k:KNOWS|HAS_SKILL]->(t)
OPTIONAL MATCH (c)-[:BUILT]->(p:Project)-[:USES]->(t)
OPTIONAL MATCH (c)-[:HAS_EXPERIENCE]->(e:Experience)-[:USED]->(t)
RETURN r.id AS req, t.key AS key, type(k) AS rel, k.sources AS sources, k.years AS years,
       collect(DISTINCT p.name) AS projects, collect(DISTINCT e.title + ' @ ' + e.company) AS roles
"""

Q_IMPLIED = """
MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t:Technology)
WHERE NOT (c)-[:KNOWS]->(t)
MATCH (c)-[:KNOWS]->(x:Technology)-[:BUILDS_ON*1..2]->(t)
RETURN r.id AS req, t.key AS key, collect(DISTINCT x.name) AS via
"""

Q_INFERRED = """
MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(s:Skill)
MATCH (c)-[:KNOWS]->(x:Technology)-[:DEMONSTRATES]->(s)
RETURN r.id AS req, s.key AS key, collect(DISTINCT x.name) AS via
"""

Q_TRANSFERABLE = """
MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t:Technology)
WHERE NOT (c)-[:KNOWS]->(t)
MATCH (c)-[:KNOWS]->(x:Technology)-[sim:SIMILAR_TO]-(t)
RETURN r.id AS req, t.key AS key, x.name AS via, sim.weight AS weight
ORDER BY weight DESC
"""

Q_ADJACENT = """
MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid})-[:HAS_REQUIREMENT]->(r:JobRequirement)-[:REQUIRES]->(t:Technology)
WHERE NOT (c)-[:KNOWS]->(t)
MATCH (c)-[:KNOWS]->(x:Technology)-[:DEMONSTRATES]->(s:Skill)<-[:DEMONSTRATES]-(t)
WHERE x <> t
RETURN r.id AS req, t.key AS key, collect(DISTINCT x.name) AS via, collect(DISTINCT s.name) AS through
"""

QUERIES = {"Requirements": Q_TARGETS, "Direct": Q_DIRECT, "Implied": Q_IMPLIED, "Inferred": Q_INFERRED,
           "Transferable": Q_TRANSFERABLE, "Adjacent": Q_ADJACENT}


# --------------------------------------------------------------------------- #
# Result types
# --------------------------------------------------------------------------- #


@dataclass
class Evidence:
    tier: str           # direct | implied | inferred | transferable | adjacent
    credit: float
    path: str           # human readable graph path
    detail: str
    via: str = ""       # the known node that provides the evidence


@dataclass
class TargetMatch:
    key: str
    name: str
    kind: str
    credit: float = 0.0
    keyword_credit: float = 0.0
    best: Evidence | None = None
    evidence: list[Evidence] = field(default_factory=list)

    @property
    def tier(self) -> str:
        return self.best.tier if self.best else "missing"


@dataclass
class RequirementMatch:
    id: str
    text: str
    importance: str
    mode: str
    weight: float
    targets: list[TargetMatch]

    @property
    def credit(self) -> float:
        vals = [t.credit for t in self.targets] or [0.0]
        return max(vals) if self.mode == "any" else sum(vals) / len(vals)

    @property
    def keyword_credit(self) -> float:
        vals = [t.keyword_credit for t in self.targets] or [0.0]
        return max(vals) if self.mode == "any" else sum(vals) / len(vals)

    @property
    def status(self) -> str:
        c = self.credit
        return "met" if c >= 0.8 else "partial" if c >= config.GAP_THRESHOLD else "gap"


@dataclass
class MatchReport:
    candidate: dict[str, Any]
    job: dict[str, Any]
    requirements: list[RequirementMatch]
    score: float
    keyword_score: float
    experience_fit: float | None

    @property
    def met(self) -> int:
        return sum(1 for r in self.requirements if r.status == "met")

    @property
    def partial(self) -> int:
        return sum(1 for r in self.requirements if r.status == "partial")

    @property
    def gaps(self) -> int:
        return sum(1 for r in self.requirements if r.status == "gap")

    def tier_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for r in self.requirements:
            for t in r.targets:
                counts[t.tier] = counts.get(t.tier, 0) + 1
        return counts

    def gap_targets(self) -> list[tuple[RequirementMatch, TargetMatch]]:
        """Targets that become SkillGap nodes (an 'any' requirement already met creates none)."""
        out = []
        for r in self.requirements:
            if r.mode == "any" and r.credit >= config.UPSKILL_THRESHOLD:
                continue
            for t in r.targets:
                if t.credit < config.UPSKILL_THRESHOLD:
                    out.append((r, t))
        return out


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #


def match(store: GraphStore, cid: str, jid: str, persist: bool = True) -> MatchReport:
    params = {"cid": cid, "jid": jid}
    with store.connect() as conn:
        cand = conn.execute("MATCH (c:Candidate {id: $cid}) RETURN c", params).fetchone()
        job = conn.execute("MATCH (j:JobRole {id: $jid}) RETURN j", params).fetchone()
        if cand is None or job is None:
            raise LookupError("Candidate or job not found in the graph. Analyze again or reset the store.")
        cand_d, job_d = cand.data()["c"], job.data()["j"]
        targets = [r.data() for r in conn.execute(Q_TARGETS, params)]
        direct = [r.data() for r in conn.execute(Q_DIRECT, params)]
        implied = [r.data() for r in conn.execute(Q_IMPLIED, params)]
        inferred = [r.data() for r in conn.execute(Q_INFERRED, params)]
        transfer = [r.data() for r in conn.execute(Q_TRANSFERABLE, params)]
        adjacent = [r.data() for r in conn.execute(Q_ADJACENT, params)]

    cname = cand_d.get("name", "Candidate")
    reqs: dict[str, RequirementMatch] = {}
    tmap: dict[tuple[str, str], TargetMatch] = {}
    for row in targets:
        req = reqs.setdefault(row["req"], RequirementMatch(
            row["req"], row["text"], row["importance"], row["mode"], float(row["weight"]), []))
        tm = TargetMatch(row["key"], row["name"], row["kind"])
        req.targets.append(tm)
        tmap[(row["req"], row["key"])] = tm

    def add(req_id: str, key: str, ev: Evidence) -> None:
        tm = tmap.get((req_id, key))
        if tm is None:
            return
        tm.evidence.append(ev)
        if ev.credit > tm.credit:
            tm.credit, tm.best = ev.credit, ev

    for r in direct:
        tm = tmap.get((r["req"], r["key"]))
        if tm is None:
            continue
        tm.keyword_credit = 1.0
        proof = r["projects"] + r["roles"]
        credit = config.CREDIT_DIRECT_WITH_EVIDENCE if proof else config.CREDIT_DIRECT_LISTED
        label = "Technology" if r["rel"] == "KNOWS" else "Skill"
        path = f"({cname})-[:{r['rel']}]->(:{label} {tm.name})<-[:REQUIRES]-(requirement)"
        if proof:
            detail = "Proven in " + "; ".join(proof[:3])
            if r.get("years"):
                detail += f" · ~{r['years']} yrs"
        else:
            detail = "Listed in " + ", ".join(r["sources"] or ["resume"]) + " but not tied to a project or role"
        add(r["req"], r["key"], Evidence("direct", credit, path, detail, tm.name))

    for r in implied:
        tm = tmap.get((r["req"], r["key"]))
        if tm is None:
            continue
        via = r["via"]
        path = f"({cname})-[:KNOWS]->(:Technology {via[0]})-[:BUILDS_ON]->(:Technology {tm.name})"
        add(r["req"], r["key"], Evidence("implied", config.CREDIT_IMPLIED, path,
                                         f"Using {', '.join(via[:3])} implies working knowledge of {tm.name}", via[0]))

    for r in inferred:
        tm = tmap.get((r["req"], r["key"]))
        if tm is None:
            continue
        via = r["via"]
        path = f"({cname})-[:KNOWS]->(:Technology {via[0]})-[:DEMONSTRATES]->(:Skill {tm.name})"
        add(r["req"], r["key"], Evidence("inferred", config.CREDIT_INFERRED_SKILL, path,
                                         f"Demonstrated through {', '.join(via[:4])}", ", ".join(via[:2])))

    for r in transfer:
        tm = tmap.get((r["req"], r["key"]))
        if tm is None:
            continue
        w = float(r["weight"])
        path = f"({cname})-[:KNOWS]->(:Technology {r['via']})-[:SIMILAR_TO {{weight: {w}}}]-(:Technology {tm.name})"
        add(r["req"], r["key"], Evidence("transferable", w, path,
                                         f"{r['via']} transfers ~{int(w * 100)}% to {tm.name}", r["via"]))

    for r in adjacent:
        tm = tmap.get((r["req"], r["key"]))
        if tm is None:
            continue
        path = (f"({cname})-[:KNOWS]->(:Technology {r['via'][0]})-[:DEMONSTRATES]->"
                f"(:Skill {r['through'][0]})<-[:DEMONSTRATES]-(:Technology {tm.name})")
        add(r["req"], r["key"], Evidence("adjacent", config.CREDIT_ADJACENT, path,
                                         f"Same competency ({', '.join(r['through'][:2])}) via {', '.join(r['via'][:3])}", r["via"][0]))

    req_list = sorted(reqs.values(), key=lambda r: int(r.id.rsplit(":r", 1)[-1]))
    total_w = sum(r.weight for r in req_list) or 1.0
    score = 100 * sum(r.weight * r.credit for r in req_list) / total_w
    kw = 100 * sum(r.weight * r.keyword_credit for r in req_list) / total_w
    exp_fit = None
    if job_d.get("min_years"):
        exp_fit = min(1.0, float(cand_d.get("total_years") or 0) / float(job_d["min_years"]))

    report = MatchReport(cand_d, job_d, req_list, round(score, 1), round(kw, 1), exp_fit)
    if persist:
        persist_report(store, cid, jid, report)
    return report


def _severity(importance: str, credit: float) -> str:
    if credit >= config.GAP_THRESHOLD:
        return "upskill"
    if importance == "required":
        return "critical" if credit == 0 else "high"
    return "medium" if credit == 0 else "low"


def persist_report(store: GraphStore, cid: str, jid: str, report: MatchReport) -> None:
    gaps = [{"id": f"{cid}|{jid}|{t.key}", "key": t.key, "name": t.name, "kind": t.kind,
             "importance": r.importance, "weight": r.weight, "credit": round(t.credit, 2),
             "severity": _severity(r.importance, t.credit), "req": r.id}
            for r, t in report.gap_targets()]
    params = {"cid": cid, "jid": jid, "rows": gaps, "score": report.score, "kw": report.keyword_score,
              "met": report.met, "partial": report.partial, "gaps": report.gaps,
              "now": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with store.transaction() as conn:
        conn.execute("MATCH (c:Candidate {id: $cid})-[:HAS_GAP]->(g:SkillGap)-[:FOR_JOB]->(:JobRole {id: $jid}) "
                     "DETACH DELETE g", params)
        conn.execute("MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid}) "
                     "MERGE (c)-[m:MATCHED]->(j) SET m.score = $score, m.keyword_score = $kw, m.met = $met, "
                     "m.partial = $partial, m.gaps = $gaps, m.computed_at = $now", params)
        conn.execute(
            "MATCH (c:Candidate {id: $cid}), (j:JobRole {id: $jid}) UNWIND $rows AS g "
            "MATCH (t) WHERE (t:Technology OR t:Skill) AND t.key = g.key "
            "MATCH (r:JobRequirement {id: g.req}) "
            "MERGE (gap:SkillGap {id: g.id}) "
            "SET gap.name = g.name, gap.key = g.key, gap.kind = g.kind, gap.importance = g.importance, "
            "gap.weight = g.weight, gap.credit = g.credit, gap.severity = g.severity "
            "MERGE (c)-[:HAS_GAP]->(gap) MERGE (gap)-[:GAP_IN]->(t) MERGE (gap)-[:FOR_JOB]->(j) "
            "MERGE (gap)-[:BLOCKS]->(r)", params)


def what_if(report: MatchReport, key: str) -> float:
    """Score if the candidate fully acquired ``key`` (pure arithmetic over the report)."""
    total_w = sum(r.weight for r in report.requirements) or 1.0
    acc = 0.0
    for r in report.requirements:
        vals = [1.0 if t.key == key else t.credit for t in r.targets] or [0.0]
        acc += r.weight * (max(vals) if r.mode == "any" else sum(vals) / len(vals))
    return round(100 * acc / total_w, 1)
