"""Personalised learning roadmap built from graph traversals.

Inputs are all read from Relate:

* the candidate's persisted ``SkillGap`` nodes for the job,
* ``BUILDS_ON`` prerequisite chains (and which prerequisites the candidate already has),
* ``SIMILAR_TO`` bridges from known technologies (they shorten the effort),
* ``DEMONSTRATES`` links that let one technology close a competency gap too,
* ``TEACHES`` learning resources,
* market demand: how many JobRoles in the graph require each gap.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .store import GraphStore

Q_GAPS = """
MATCH (c:Candidate {id: $cid})-[:HAS_GAP]->(g:SkillGap)-[:FOR_JOB]->(j:JobRole {id: $jid})
MATCH (g)-[:GAP_IN]->(t)
OPTIONAL MATCH (t)<-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(other:JobRole)
RETURN g.key AS key, g.name AS name, g.kind AS kind, g.importance AS importance, g.weight AS weight,
       g.credit AS credit, g.severity AS severity, coalesce(t.hours, 10) AS hours,
       count(DISTINCT other) AS demand
"""

Q_PREREQS = """
MATCH (c:Candidate {id: $cid})
UNWIND $keys AS k
MATCH (t:Technology {key: k})-[:BUILDS_ON*1..2]->(p:Technology)
RETURN k AS key, p.key AS pre_key, p.name AS pre_name, coalesce(p.hours, 10) AS hours,
       (EXISTS { (c)-[:KNOWS]->(p) } OR EXISTS { (c)-[:KNOWS]->(:Technology)-[:BUILDS_ON]->(p) }) AS known
"""

Q_BRIDGES = """
MATCH (c:Candidate {id: $cid})-[:KNOWS]->(x:Technology)-[s:SIMILAR_TO]-(t:Technology)
WHERE t.key IN $keys
RETURN t.key AS key, x.name AS via, s.weight AS weight
ORDER BY weight DESC
"""

Q_COVERED_SKILLS = """
UNWIND $skill_keys AS sk
MATCH (s:Skill {key: sk})<-[:DEMONSTRATES]-(t:Technology)
WHERE t.key IN $tech_keys
RETURN sk AS skill, collect(t.key) AS covered_by
"""

Q_SKILL_OPTIONS = """
UNWIND $skill_keys AS sk
MATCH (s:Skill {key: sk})<-[:DEMONSTRATES]-(t:Technology)
OPTIONAL MATCH (t)<-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(j:JobRole)
WITH sk, t, count(DISTINCT j) AS demand
ORDER BY demand DESC
RETURN sk AS skill, collect(t.name)[0..3] AS options
"""

Q_RESOURCES = """
UNWIND $keys AS k
MATCH (l:LearningResource)-[:TEACHES]->(x {key: k})
RETURN k AS key, collect({title: l.title, url: l.url, provider: l.provider}) AS resources
"""

ROADMAP_QUERIES = {"Gaps + demand": Q_GAPS, "Prerequisites": Q_PREREQS, "Bridges": Q_BRIDGES,
                   "Skill covered by tech": Q_COVERED_SKILLS, "Skill options": Q_SKILL_OPTIONS,
                   "Resources": Q_RESOURCES}


@dataclass
class RoadmapStep:
    key: str
    name: str
    kind: str
    reason: str
    priority: float
    hours: float
    severity: str
    is_prerequisite: bool = False
    bridge: str | None = None
    known_foundations: list[str] = field(default_factory=list)
    also_closes: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    resources: list[dict[str, str]] = field(default_factory=list)
    week_start: int = 1
    week_end: int = 1


def build_roadmap(store: GraphStore, cid: str, jid: str, hours_per_week: int = 8) -> list[RoadmapStep]:
    hours_per_week = max(1, int(hours_per_week))
    with store.connect() as conn:
        gaps = [r.data() for r in conn.execute(Q_GAPS, {"cid": cid, "jid": jid})]
        if not gaps:
            return []
        tech_keys = [g["key"] for g in gaps if g["kind"] == "Technology"]
        skill_keys = [g["key"] for g in gaps if g["kind"] == "Skill"]
        prereqs = [r.data() for r in conn.execute(Q_PREREQS, {"cid": cid, "keys": tech_keys})]
        bridges = [r.data() for r in conn.execute(Q_BRIDGES, {"cid": cid, "keys": tech_keys})]
        covered = {r["skill"]: r["covered_by"] for r in
                   (x.data() for x in conn.execute(Q_COVERED_SKILLS, {"skill_keys": skill_keys, "tech_keys": tech_keys}))}
        options = {r["skill"]: r["options"] for r in
                   (x.data() for x in conn.execute(Q_SKILL_OPTIONS, {"skill_keys": skill_keys}))}
        missing_pre = sorted({p["pre_key"] for p in prereqs if not p["known"] and p["pre_key"] not in tech_keys})
        all_keys = tech_keys + skill_keys + missing_pre
        resources = {r["key"]: r["resources"] for r in
                     (x.data() for x in conn.execute(Q_RESOURCES, {"keys": all_keys}))}

    by_key = {g["key"]: g for g in gaps}
    steps: dict[str, RoadmapStep] = {}

    best_bridge: dict[str, tuple[str, float]] = {}
    for b in bridges:
        if b["key"] not in best_bridge:
            best_bridge[b["key"]] = (b["via"], float(b["weight"]))

    for g in gaps:
        if g["kind"] == "Skill" and covered.get(g["key"]):
            continue  # folded into the technology step that closes it
        weight = float(g["weight"])
        gap_size = 1.0 - float(g["credit"] or 0)
        demand = int(g["demand"] or 1)
        priority = round(weight * gap_size * (1 + 0.25 * (demand - 1)), 2)
        hours = float(g["hours"])
        bridge = None
        if g["key"] in best_bridge:
            via, w = best_bridge[g["key"]]
            hours = round(hours * (1 - 0.5 * w))
            bridge = f"Leverage your {via} experience (similarity {w}) — effort reduced"
        covered_pct = int(round(float(g["credit"] or 0) * 100))
        prefix = f"Upskill ({covered_pct}% already covered) · " if covered_pct else ""
        reason = (prefix + f"{g['importance'].capitalize()} for this role" +
                  (f"; also requested by {demand - 1} other job(s) in the graph" if demand > 1 else ""))
        steps[g["key"]] = RoadmapStep(
            key=g["key"], name=g["name"], kind=g["kind"], reason=reason, priority=priority, hours=hours,
            severity=g["severity"], bridge=bridge, options=options.get(g["key"], []) if g["kind"] == "Skill" else [],
            resources=resources.get(g["key"], [])[:3])

    # Skills closed by a technology step
    for skill, techs in covered.items():
        for t in techs:
            if t in steps:
                steps[t].also_closes.append(by_key[skill]["name"])

    # Prerequisites: known ones are reassuring context, missing ones become steps
    deps: dict[str, set[str]] = {k: set() for k in steps}
    for p in prereqs:
        if p["key"] not in steps:
            continue
        if p["known"]:
            if p["pre_name"] not in steps[p["key"]].known_foundations:
                steps[p["key"]].known_foundations.append(p["pre_name"])
            continue
        deps[p["key"]].add(p["pre_key"])
        if p["pre_key"] not in steps:
            steps[p["pre_key"]] = RoadmapStep(
                key=p["pre_key"], name=p["pre_name"], kind="Technology",
                reason=f"Prerequisite for {steps[p['key']].name} (BUILDS_ON)", priority=steps[p["key"]].priority + 0.01,
                hours=float(p["hours"]), severity="prerequisite", is_prerequisite=True,
                resources=resources.get(p["pre_key"], [])[:3])
            deps.setdefault(p["pre_key"], set())

    ordered = _topological(steps, deps)
    week_hours = 0.0
    for s in ordered:
        s.week_start = int(week_hours // hours_per_week) + 1
        week_hours += max(1.0, s.hours)
        s.week_end = max(s.week_start, int((week_hours - 0.01) // hours_per_week) + 1)
    return ordered


def _topological(steps: dict[str, RoadmapStep], deps: dict[str, set[str]]) -> list[RoadmapStep]:
    """Highest priority first, but never before its prerequisites."""
    done: set[str] = set()
    out: list[RoadmapStep] = []
    remaining = dict(steps)
    while remaining:
        ready = [s for k, s in remaining.items() if deps.get(k, set()) <= done or not (deps.get(k, set()) & remaining.keys())]
        if not ready:  # cycle guard
            ready = list(remaining.values())
        nxt = max(ready, key=lambda s: (s.priority, -s.hours))
        out.append(nxt)
        done.add(nxt.key)
        remaining.pop(nxt.key)
    return out


def summarize(steps: list[RoadmapStep]) -> dict[str, Any]:
    return {"steps": len(steps), "hours": sum(s.hours for s in steps),
            "weeks": max((s.week_end for s in steps), default=0)}
