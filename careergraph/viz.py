"""Interactive graph rendering with neo4j-viz (Relate's documented viz companion).

Subgraphs are pulled from Relate with ``cursor.graph()``, which returns the
de-duplicated ``Node`` / ``Relationship`` entities of a result; we merge several
such results and hand them to neo4j-viz. The HTML is fully self-contained (no
CDN), so it works offline.
"""
from __future__ import annotations

from typing import Any, Iterable

from .store import GraphStore

LABEL_COLORS = {
    "Candidate": "#6C5CE7", "JobRole": "#0984E3", "JobRequirement": "#74B9FF", "Technology": "#00B894",
    "Skill": "#55EFC4", "Experience": "#A29BFE", "Project": "#FD79A8", "SkillGap": "#2D3436",
    "LearningResource": "#FDCB6E",
}
TIER_COLORS = {"direct": "#00B894", "implied": "#20BF6B", "inferred": "#26DE81", "transferable": "#F39C12", "adjacent": "#E17055",
               "missing": "#D63031"}
LABEL_SIZE = {"Candidate": 52, "JobRole": 52, "SkillGap": 22, "JobRequirement": 24, "Technology": 36,
              "Skill": 32, "Experience": 30, "Project": 30, "LearningResource": 20}

SUBGRAPH_QUERIES = [
    # candidate neighbourhood (only this job's MATCHED / TARGETS edges)
    """MATCH (c:Candidate {id: $cid})-[r]->(x)
       WHERE type(r) IN ['KNOWS', 'HAS_SKILL', 'HAS_EXPERIENCE', 'BUILT']
          OR (type(r) IN ['MATCHED', 'TARGETS'] AND x.id = $jid)
       RETURN c, r, x""",
    # job requirements and their targets
    """MATCH (j:JobRole {id: $jid})-[r1:HAS_REQUIREMENT]->(q:JobRequirement)-[r2:REQUIRES]->(t)
       RETURN j, r1, q, r2, t""",
    # evidence bridges: known technology -> similar / demonstrated target
    """MATCH (c:Candidate {id: $cid})-[:KNOWS]->(x:Technology)-[s:SIMILAR_TO|DEMONSTRATES|BUILDS_ON]-(t)
             <-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(:JobRole {id: $jid})
       RETURN x, s, t""",
    # proof: projects / roles that used a required target
    """MATCH (c:Candidate {id: $cid})-[:HAS_EXPERIENCE|BUILT]->(e)-[u:USED|USES]->(t)
             <-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(:JobRole {id: $jid})
       RETURN e, u, t""",
    # gaps for this job
    """MATCH (c:Candidate {id: $cid})-[h:HAS_GAP]->(g:SkillGap)-[:FOR_JOB]->(:JobRole {id: $jid}),
             (g)-[gi:GAP_IN]->(t)
       RETURN c, h, g, gi, t""",
]

RESOURCE_QUERY = """MATCH (c:Candidate {id: $cid})-[:HAS_GAP]->(g:SkillGap)-[:FOR_JOB]->(:JobRole {id: $jid}),
                          (g)-[:GAP_IN]->(t)<-[te:TEACHES]-(l:LearningResource)
                    RETURN l, te, t"""


def _caption(labels: Iterable[str], props: dict[str, Any]) -> str:
    for key in ("name", "title"):
        if props.get(key):
            return str(props[key])[:28]
    if "JobRequirement" in labels and props.get("text"):
        return str(props["text"])[:28] + "…"
    return next(iter(labels), "node")


def fetch_match_subgraph(store: GraphStore, cid: str, jid: str, include_resources: bool = False):
    nodes: dict[str, Any] = {}
    rels: dict[str, Any] = {}
    queries = SUBGRAPH_QUERIES + ([RESOURCE_QUERY] if include_resources else [])
    with store.connect() as conn:
        for q in queries:
            g = conn.execute(q, {"cid": cid, "jid": jid}).graph()
            for n in g.nodes:
                nodes.setdefault(n.element_id, n)
            for r in g.relationships:
                rels.setdefault(r.element_id, r)
    return list(nodes.values()), list(rels.values())


def to_html(nodes: list[Any], rels: list[Any], tiers: dict[str, str] | None = None, height: int = 620) -> str:
    """Render Relate Node/Relationship entities to standalone HTML."""
    from neo4j_viz import Node, Relationship, VisualizationGraph
    from relate.viz import render_html

    tiers = tiers or {}
    vnodes = []
    for n in nodes:
        labels = list(n.labels)
        label = labels[0] if labels else "Node"
        props = dict(n.properties)
        color = LABEL_COLORS.get(label, "#B2BEC3")
        if label in ("Technology", "Skill") and props.get("key") in tiers:
            color = TIER_COLORS[tiers[props["key"]]]
        vnodes.append(Node(id=n.element_id, caption=_caption(labels, props), color=color,
                           size=LABEL_SIZE.get(label, 14),
                           properties={"label": label, **{k: v for k, v in props.items() if _plain(v)}}))
    ids = {n.element_id for n in nodes}
    vrels = [Relationship(id=r.element_id, source=r.start_node_element_id, target=r.end_node_element_id,
                          caption=r.type, properties={k: v for k, v in dict(r.properties).items() if _plain(v)})
             for r in rels if r.start_node_element_id in ids and r.end_node_element_id in ids]
    vg = VisualizationGraph(nodes=vnodes, relationships=vrels)
    html = render_html(vg, height=f"{height}px", theme="light")
    return getattr(html, "data", str(html))


def _plain(v: Any) -> bool:
    return isinstance(v, (str, int, float, bool)) or (isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v))
