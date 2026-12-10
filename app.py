"""CareerGraph AI — Streamlit dashboard.

Run:  streamlit run app.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from careergraph import config, matching, service, viz
from careergraph.parsing import InputError, read_upload
from careergraph.roadmap import ROADMAP_QUERIES, build_roadmap, summarize
from careergraph.store import GraphStore, ReadOnlyQueryError, StoreBusyError

st.set_page_config(page_title="CareerGraph AI", page_icon="🕸️", layout="wide")

CSS = """
<style>
.block-container {padding-top: 2rem; max-width: 1300px;}
.cg-hero h1 {font-size: 2.1rem; margin-bottom: .2rem;}
.cg-hero p {color: #5f6b7a; font-size: 1.05rem; margin-top: 0;}
.cg-path {font-family: ui-monospace, Menlo, Consolas, monospace; font-size: .82rem; background: #f4f6fb;
          border-radius: 6px; padding: 4px 8px; display: block; margin: 2px 0 4px; color: #2d3436; white-space: pre-wrap;}
.cg-pill {display:inline-block; padding:1px 9px; border-radius:999px; font-size:.75rem; font-weight:600; color:white; margin-right:6px;}
.cg-muted {color:#6b7785; font-size:.88rem;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

TIER_LABEL = {"direct": "Direct", "implied": "Implied", "inferred": "Inferred", "transferable": "Transferable",
              "adjacent": "Adjacent", "missing": "Missing"}
STATUS_BADGE = {"met": ("Met", "green"), "partial": ("Partial", "orange"), "gap": ("Gap", "red")}
SEVERITY_BADGE = {"critical": "red", "high": "orange", "upskill": "blue", "medium": "violet", "low": "gray",
                  "prerequisite": "gray"}


@st.cache_resource
def get_store() -> GraphStore:
    store = GraphStore()
    store.ensure_ready()
    return store


def pill(text: str, color: str) -> str:
    return f'<span class="cg-pill" style="background:{color}">{text}</span>'


def sample_files(kind: str) -> dict[str, Path]:
    """Label each sample by its first line(s) so the picker reads like real data."""
    out: dict[str, Path] = {}
    for p in sorted((config.SAMPLES_DIR / kind).glob("*.txt")):
        lines = [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        label = f"{lines[0]} — {lines[1].split('|')[0].strip()}" if kind == "resumes" and len(lines) > 1 else lines[0]
        out[label] = p
    return out


DEFAULT_JOB = "senior_backend_engineer_nimbus"


def guarded(fn, *args, **kwargs):
    """Run a store operation and turn known failures into friendly messages."""
    try:
        return fn(*args, **kwargs)
    except InputError as exc:
        st.error(f"⚠️ {exc}")
    except StoreBusyError as exc:
        st.error(f"🔒 {exc}")
    except LookupError as exc:
        st.warning(str(exc))
    except Exception as exc:  # last resort: never show a raw stack trace to end users
        st.error(f"Something went wrong: {type(exc).__name__}: {exc}")
        with st.expander("Technical details"):
            st.exception(exc)
    return None


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #

def sidebar(store: GraphStore) -> None:
    with st.sidebar:
        st.markdown("### 🕸️ CareerGraph AI")
        st.caption("Career intelligence on an embedded **Relate** knowledge graph.")
        stats = guarded(store.stats)
        if stats:
            c1, c2 = st.columns(2)
            c1.metric("Nodes", stats["nodes"])
            c2.metric("Relationships", stats["relationships"])
            st.caption(f"Store: `{Path(stats['path']).name}` · {stats['mode']} · {stats['file_bytes'] / 1024:.0f} KB on disk")
        st.divider()
        st.caption("No API keys required. Uploaded resumes are parsed in memory; only extracted entities "
                   "are stored in your local graph.")


# --------------------------------------------------------------------------- #
# Analyze page
# --------------------------------------------------------------------------- #

def page_analyze() -> None:
    store = get_store()
    sidebar(store)
    st.markdown('<div class="cg-hero"><h1>Explain your job match with a knowledge graph</h1>'
                '<p>Upload a resume and a job description. CareerGraph builds a connected graph in Relate, '
                'scores the match from real graph paths, and turns the gaps into a roadmap.</p></div>',
                unsafe_allow_html=True)

    left, right = st.columns(2, gap="large")
    resume_text, display_name, source = None, None, "sample"
    with left:
        st.subheader("1 · Candidate resume")
        mode = st.segmented_control("Resume source", ["Sample", "Upload PDF/TXT", "Paste text"], default="Sample",
                                    key="resume_mode")
        if mode == "Upload PDF/TXT":
            up = st.file_uploader("Resume file", type=["pdf", "txt"], help="Max 5 MB. Text-based PDFs only.")
            if up is not None:
                resume_text = guarded(read_upload, up.name, up.getvalue())
            source = "upload"
        elif mode == "Paste text":
            resume_text = st.text_area("Resume text", height=260, placeholder="Paste the resume here…")
            source = "upload"
        else:
            samples = sample_files("resumes")
            choice = st.selectbox("Sample resume", list(samples))
            resume_text = samples[choice].read_text(encoding="utf-8")
            with st.expander("Preview sample"):
                st.text(resume_text)
        display_name = st.text_input("Display name (optional)", help="Overrides the detected name, e.g. to anonymise.")

    job_text, job_source = None, "sample"
    with right:
        st.subheader("2 · Job description")
        jmode = st.segmented_control("Job source", ["Sample", "Paste text"], default="Sample", key="job_mode")
        if jmode == "Paste text":
            job_text = st.text_area("Job description", height=260, placeholder="Paste the job description here…")
            job_source = "upload"
        else:
            jobs = sample_files("jobs")
            names = list(jobs)
            default_idx = next((i for i, n in enumerate(names) if jobs[n].stem == DEFAULT_JOB), 0)
            jchoice = st.selectbox("Sample job", names, index=default_idx)
            job_text = jobs[jchoice].read_text(encoding="utf-8")
            with st.expander("Preview sample"):
                st.text(job_text)

    if st.button("🔗 Build graph & analyze match", type="primary", use_container_width=True):
        if not resume_text or not job_text:
            st.error("Please provide both a resume and a job description.")
        else:
            with st.spinner("Extracting entities, writing to Relate, traversing the graph…"):
                # A renamed sample is user-modified data, so it is tagged as an upload.
                cand_source = "upload" if (source == "upload" or display_name) else "sample"
                res = guarded(service.analyze, store, resume_text, job_text, display_name or None,
                              cand_source, job_source)
            if res:
                st.session_state["analysis"] = {"cid": res.candidate_id, "jid": res.job_id,
                                                "profile": res.profile.to_dict(), "job": res.job.to_dict()}
                st.toast("Graph updated in Relate ✅")

    analysis = st.session_state.get("analysis")
    if analysis:
        st.divider()
        render_report(store, analysis)


def render_report(store: GraphStore, analysis: dict) -> None:
    cid, jid = analysis["cid"], analysis["jid"]
    report = guarded(matching.match, store, cid, jid, False)
    if report is None:
        return
    cand, job = report.candidate, report.job
    st.markdown(f"### {cand.get('name')} → {job.get('title')}" + (f" · {job.get('company')}" if job.get("company") else ""))

    uplift = round(report.score - report.keyword_score, 1)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Graph match score", f"{report.score:.0f}%", border=True,
              help="Weighted by requirement importance (required ×2, preferred ×1); credit per evidence tier.")
    k2.metric("Keyword-only score", f"{report.keyword_score:.0f}%", border=True,
              help="What a literal keyword (ATS-style) filter would see: credit only for exact mentions.")
    k3.metric("Graph uplift", f"{uplift:+.0f} pts", border=True,
              help="How much the graph's relationships changed the answer.")
    k4.metric("Requirements met", f"{report.met}/{len(report.requirements)}",
              f"{report.partial} partial · {report.gaps} gaps", delta_color="off", delta_arrow="off", border=True)
    if report.experience_fit is not None:
        k5.metric("Experience", f"{cand.get('total_years', 0)} yrs", f"needs {job.get('min_years'):g}+",
                  delta_color="normal" if report.experience_fit >= 1 else "inverse", border=True)
    else:
        k5.metric("Experience", f"{cand.get('total_years', 0)} yrs", border=True)

    rescued = [(r, t) for r in report.requirements for t in r.targets
               if t.tier in ("implied", "inferred", "transferable") and t.keyword_credit == 0]
    if rescued:
        items = ", ".join(f"**{t.name}** ({TIER_LABEL[t.tier].lower()} via {t.best.via})" for _, t in rescued[:6])
        st.info(f"🧠 **Connected context changed the answer.** {len(rescued)} requirement target(s) a keyword "
                f"filter scores as zero were credited through graph paths: {items}.")

    view = st.segmented_control("View", ["🔎 Evidence", "🧭 Roadmap", "🕸️ Graph", "🧪 Cypher", "📄 Extracted data"],
                                default="🔎 Evidence", key="report_view", label_visibility="collapsed")
    # Only the selected view is rendered: the graph canvas must be visible when it initialises.
    if view == "🧭 Roadmap":
        render_roadmap(store, cid, jid, report)
    elif view == "🕸️ Graph":
        render_graph(store, cid, jid, report)
    elif view == "🧪 Cypher":
        render_cypher(cid, jid)
    elif view == "📄 Extracted data":
        c1, c2 = st.columns(2)
        c1.markdown("**Candidate extraction**")
        c1.json(analysis.get("profile", {}), expanded=False)
        c2.markdown("**Job extraction**")
        c2.json(analysis.get("job", {}), expanded=False)
        unrec = analysis.get("job", {}).get("unrecognized") or []
        if unrec:
            c2.warning("Lines without recognised skills (not scored):\n\n- " + "\n- ".join(unrec))
    else:
        render_evidence(report)


def render_evidence(report: matching.MatchReport) -> None:
    st.caption("Each requirement is scored from the strongest graph path found for each target. "
               "Credits: direct 1.0 (0.8 if only listed) · implied 0.9 · inferred 0.85 · transferable = SIMILAR_TO weight · adjacent 0.25.")
    for r in report.requirements:
        label, color = STATUS_BADGE[r.status]
        with st.container(border=True):
            h1, h2 = st.columns([5, 1])
            h1.markdown(f"**{r.text}**")
            h2.badge(label, color=color)
            st.caption(f"{r.importance.capitalize()} · weight {r.weight:g} · "
                       f"{'any one of' if r.mode == 'any' else 'all of'} {len(r.targets)} target(s) · credit {r.credit:.2f}")
            for t in r.targets:
                color = viz.TIER_COLORS.get(t.tier, "#999")
                st.markdown(f"{pill(TIER_LABEL[t.tier], color)} **{t.name}** "
                            f"<span class='cg-muted'>({t.kind}, credit {t.credit:.2f})</span>", unsafe_allow_html=True)
                if t.best:
                    st.markdown(f"<span class='cg-path'>{t.best.path}</span><span class='cg-muted'>{t.best.detail}</span>",
                                unsafe_allow_html=True)
                else:
                    st.markdown("<span class='cg-muted'>No path from the candidate to this node — recorded as a SkillGap.</span>",
                                unsafe_allow_html=True)


def render_roadmap(store: GraphStore, cid: str, jid: str, report: matching.MatchReport) -> None:
    hpw = st.slider("Study hours per week", 2, 30, 8, key="hpw")
    steps = guarded(build_roadmap, store, cid, jid, hpw)
    if steps is None:
        return
    if not steps:
        st.success("No gaps for this role — you match every requirement. 🎉")
        return
    s = summarize(steps)
    c1, c2, c3 = st.columns(3)
    c1.metric("Roadmap steps", s["steps"], border=True)
    c2.metric("Estimated effort", f"{s['hours']:.0f} h", border=True)
    c3.metric("At your pace", f"~{s['weeks']} weeks", border=True)
    for i, step in enumerate(steps, 1):
        with st.container(border=True):
            a, b = st.columns([5, 2])
            a.markdown(f"**{i}. {step.name}**  \n<span class='cg-muted'>Week {step.week_start}"
                       f"{'–' + str(step.week_end) if step.week_end != step.week_start else ''} · ~{step.hours:.0f} h · "
                       f"{step.reason}</span>", unsafe_allow_html=True)
            with b:
                st.badge(step.severity, color=SEVERITY_BADGE.get(step.severity, "gray"))
                if not step.is_prerequisite:
                    new_score = matching.what_if(report, step.key)
                    if new_score > report.score:
                        st.caption(f"What-if: score {report.score:.0f}% → **{new_score:.0f}%**")
            notes = []
            if step.bridge:
                notes.append(f"🌉 {step.bridge}")
            if step.known_foundations:
                notes.append(f"✅ You already have the foundation: {', '.join(step.known_foundations)}")
            if step.also_closes:
                notes.append(f"🎯 Also closes: {', '.join(step.also_closes)}")
            if step.options:
                notes.append(f"🧩 Learn it through: {', '.join(step.options)}")
            for n in notes:
                st.markdown(n)
            if step.resources:
                st.markdown(" · ".join(f"[{r['title']}]({r['url']}) <span class='cg-muted'>({r['provider']}, free)</span>"
                                       for r in step.resources), unsafe_allow_html=True)


def render_graph(store: GraphStore, cid: str, jid: str, report: matching.MatchReport) -> None:
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(" ".join(pill(TIER_LABEL[k], v) for k, v in viz.TIER_COLORS.items()) +
                    "<span class='cg-muted'> requirement targets coloured by match tier</span>", unsafe_allow_html=True)
    include_res = c2.toggle("Show learning resources", value=False)
    data = guarded(viz.fetch_match_subgraph, store, cid, jid, include_res)
    if not data:
        return
    nodes, rels = data
    st.caption(f"{len(nodes)} nodes · {len(rels)} relationships pulled from Relate with `cursor.graph()`. "
               "Drag nodes, scroll to zoom, click for properties.")
    tiers = {t.key: t.tier for r in report.requirements for t in r.targets}
    components.html(viz.to_html(nodes, rels, tiers, height=640), height=660)


def render_cypher(cid: str, jid: str) -> None:
    st.caption("These are the exact Cypher statements CareerGraph runs against Relate for this analysis.")
    st.code(json.dumps({"cid": cid, "jid": jid}, indent=2), language="json")
    for name, q in {**matching.QUERIES, **ROADMAP_QUERIES}.items():
        with st.expander(name):
            st.code(q.strip(), language="cypher")


# --------------------------------------------------------------------------- #
# Career explorer
# --------------------------------------------------------------------------- #

def page_explorer() -> None:
    store = get_store()
    sidebar(store)
    st.title("🧭 Career Explorer")
    st.caption("Match one candidate against every job in the graph, then find the skills that unlock the most roles.")
    cands = guarded(service.list_candidates, store) or []
    if not cands:
        st.info("No candidates yet. Analyze a resume first, or run a factory reset to load the samples.")
        return
    labels = {f"{c['name']} — {c['headline'] or 'candidate'}": c["id"] for c in cands}
    choice = st.selectbox("Candidate", list(labels))
    cid = labels[choice]
    if st.button("Match against all jobs in the graph", type="primary"):
        with st.spinner("Traversing paths for every job…"):
            reports = guarded(service.match_all_jobs, store, cid)
        if reports:
            st.session_state["explorer"] = {"cid": cid, "reports": [
                {"job": r.job["title"], "company": r.job.get("company", ""), "graph": r.score,
                 "keyword": r.keyword_score, "met": r.met, "gaps": r.gaps} for r in reports]}

    data = st.session_state.get("explorer")
    if data and data["cid"] == cid:
        df = pd.DataFrame(data["reports"])
        best = df.iloc[0]
        st.success(f"Best fit: **{best['job']}** at {best['company']} — {best['graph']:.0f}% graph match "
                   f"({best['graph'] - best['keyword']:+.0f} pts vs keyword-only).")
        st.dataframe(df, hide_index=True, use_container_width=True, column_config={
            "graph": st.column_config.ProgressColumn("Graph score", min_value=0, max_value=100, format="%.0f%%"),
            "keyword": st.column_config.ProgressColumn("Keyword-only", min_value=0, max_value=100, format="%.0f%%"),
        })
        st.bar_chart(df.set_index("job")[["keyword", "graph"]], stack=False, horizontal=True)

        st.subheader("🔓 Learn once, unlock many")
        st.caption("Aggregated over this candidate's SkillGap nodes across all jobs: "
                   "`(c)-[:HAS_GAP]->(g)-[:GAP_IN]->(skill), (g)-[:FOR_JOB]->(job)`")
        unlocks = guarded(service.skill_unlocks, store, cid) or []
        if unlocks:
            st.dataframe(pd.DataFrame(unlocks), hide_index=True, use_container_width=True)

    st.subheader("📈 Market demand in this graph")
    demand = guarded(service.market_demand, store) or []
    if demand:
        st.dataframe(pd.DataFrame(demand), hide_index=True, use_container_width=True)

    st.subheader("👥 Recruiter view: every candidate × every job")
    if st.button("Compute full match matrix"):
        with st.spinner("Matching all candidates against all jobs…"):
            for c in cands:
                guarded(service.match_all_jobs, store, c["id"])
    matrix = guarded(service.match_matrix, store) or []
    if matrix:
        pivot = pd.DataFrame(matrix).pivot_table(index="candidate", columns="job", values="score")
        st.dataframe(pivot.round(0), use_container_width=True,
                     column_config={c: st.column_config.ProgressColumn(c, min_value=0, max_value=100, format="%.0f%%")
                                    for c in pivot.columns})


# --------------------------------------------------------------------------- #
# Graph explorer (read-only Cypher console)
# --------------------------------------------------------------------------- #

EXAMPLES = {
    "Candidate skills with proof": "MATCH (c:Candidate)-[k:KNOWS]->(t:Technology)\n"
                                   "OPTIONAL MATCH (c)-[:BUILT]->(p:Project)-[:USES]->(t)\n"
                                   "RETURN c.name AS candidate, t.name AS technology, k.sources AS sources, collect(p.name) AS projects\n"
                                   "ORDER BY candidate, technology",
    "Transferable skill paths": "MATCH path = (c:Candidate)-[:KNOWS]->(:Technology)-[:SIMILAR_TO]-(t:Technology)\n"
                                "      <-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(j:JobRole)\n"
                                "WHERE NOT (c)-[:KNOWS]->(t)\nRETURN path LIMIT 25",
    "Gaps and what teaches them": "MATCH (c:Candidate)-[:HAS_GAP]->(g:SkillGap)-[:GAP_IN]->(t)<-[:TEACHES]-(l:LearningResource)\n"
                                  "RETURN c.name AS candidate, g.severity AS severity, t.name AS gap, l.title AS resource, l.url AS url\n"
                                  "ORDER BY candidate, severity LIMIT 50",
    "Prerequisite chains": "MATCH path = (t:Technology)-[:BUILDS_ON*1..3]->(p:Technology)\nWHERE t.key IN ['kubernetes', 'angular', 'pytorch']\nRETURN path",
    "Shortest path candidate → job": "MATCH (c:Candidate), (j:JobRole)\nWITH c, j LIMIT 1\n"
                                      "MATCH path = shortestPath((c)-[*..6]-(j))\nRETURN path",
    "Job match leaderboard": "MATCH (c:Candidate)-[m:MATCHED]->(j:JobRole)\n"
                             "RETURN c.name AS candidate, j.title AS job, m.score AS graph_score, m.keyword_score AS keyword_score\n"
                             "ORDER BY graph_score DESC",
    "Schema overview": "MATCH (a)-[r]->(b)\nRETURN labels(a)[0] AS from, type(r) AS rel, labels(b)[0] AS to, count(*) AS n\nORDER BY n DESC",
}


def page_console() -> None:
    store = get_store()
    sidebar(store)
    st.title("🧪 Graph Explorer")
    st.caption("Run read-only Cypher against the Relate store. Writes are rejected using Relate's own planner "
               "classification (`Connection.classify`).")
    ex = st.selectbox("Example queries", list(EXAMPLES))
    q = st.text_area("Cypher", value=EXAMPLES[ex], height=150, key=f"q_{ex}")
    if st.button("Run query", type="primary"):
        try:
            rows, graph = store.run_readonly(q)
        except ReadOnlyQueryError as exc:
            st.error(str(exc))
            return
        except StoreBusyError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"{type(exc).__name__}: {exc}")
            return
        st.caption(f"{len(rows)} row(s)")
        if graph.nodes:
            components.html(viz.to_html(list(graph.nodes), list(graph.relationships), height=520), height=540)
        flat = [{k: _cell(v) for k, v in r.items()} for r in rows]
        if flat:
            st.dataframe(pd.DataFrame(flat), hide_index=True, use_container_width=True)


def _cell(v):
    if isinstance(v, dict) and "properties" in v:
        props = v["properties"]
        return props.get("name") or props.get("title") or props.get("text") or json.dumps(props)[:80]
    if isinstance(v, (dict, list)):
        return json.dumps(v, default=str)[:200]
    return v


# --------------------------------------------------------------------------- #
# Inspect & reset
# --------------------------------------------------------------------------- #

SCHEMA_DOT = """
digraph G {
  rankdir=LR; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, color="#dfe6e9"];
  Candidate [fillcolor="#d6d1ff"]; JobRole [fillcolor="#cfe6fb"]; JobRequirement [fillcolor="#e3f1ff"];
  Technology [fillcolor="#c7f2e6"]; Skill [fillcolor="#dcfcf3"]; Experience [fillcolor="#e6e3ff"];
  Project [fillcolor="#ffe0ef"]; SkillGap [fillcolor="#ffd6d6"]; LearningResource [fillcolor="#fff1c9"];
  Candidate -> Technology [label="KNOWS"]; Candidate -> Skill [label="HAS_SKILL"];
  Candidate -> Experience [label="HAS_EXPERIENCE"]; Candidate -> Project [label="BUILT"];
  Experience -> Technology [label="USED"]; Project -> Technology [label="USES"];
  JobRole -> JobRequirement [label="HAS_REQUIREMENT"]; JobRequirement -> Technology [label="REQUIRES"];
  JobRequirement -> Skill [label="REQUIRES"];
  Technology -> Skill [label="DEMONSTRATES"]; Technology -> Technology [label="SIMILAR_TO / BUILDS_ON"];
  LearningResource -> Technology [label="TEACHES"];
  Candidate -> JobRole [label="MATCHED / TARGETS"]; Candidate -> SkillGap [label="HAS_GAP"];
  SkillGap -> Technology [label="GAP_IN"]; SkillGap -> JobRole [label="FOR_JOB"]; SkillGap -> JobRequirement [label="BLOCKS"];
}
"""


def page_inspect() -> None:
    store = get_store()
    sidebar(store)
    st.title("🗄️ Inspect & Reset")
    stats = guarded(store.stats)
    if stats:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Nodes", stats["nodes"], border=True)
        c2.metric("Relationships", stats["relationships"], border=True)
        c3.metric("File size", f"{stats['file_bytes'] / 1024:.0f} KB", border=True)
        c4.metric("Logical graph size", f"{stats['logical_bytes'] / 1024:.0f} KB", border=True)
        st.markdown(f"**Store path:** `{stats['path']}`  \n**Mode:** {stats['mode']} — WAL, snapshot and catalog in one "
                    "portable file, durable after every commit.")
        a, b = st.columns(2)
        a.dataframe(pd.DataFrame(stats["labels"]), hide_index=True, use_container_width=True)
        b.dataframe(pd.DataFrame(stats["relationship_types"]), hide_index=True, use_container_width=True)
    st.subheader("Data model")
    st.graphviz_chart(SCHEMA_DOT)

    st.subheader("Data in the graph")
    a, b = st.columns(2)
    a.markdown("**Candidates**")
    a.dataframe(pd.DataFrame(guarded(service.list_candidates, store) or []), hide_index=True, use_container_width=True)
    b.markdown("**Jobs**")
    b.dataframe(pd.DataFrame(guarded(service.list_jobs, store) or []), hide_index=True, use_container_width=True)

    st.subheader("Backup & reset")
    if store.exists():
        st.download_button("⬇️ Download the Relate store (.rl)", data=store.path.read_bytes(),
                           file_name="careergraph.rl", mime="application/octet-stream")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Delete my uploaded data** — removes uploaded/pasted candidates and jobs; keeps samples and the knowledge layer.")
        if st.button("Delete uploaded data"):
            n = guarded(store.delete_uploaded)
            if n is not None:
                st.session_state.pop("analysis", None)
                st.success(f"Removed {n} uploaded candidate/job node(s).")
    with c2:
        st.markdown("**Factory reset** — replaces the working store with the committed sample store.")
        confirm = st.checkbox("I understand this deletes everything I added")
        if st.button("Factory reset", disabled=not confirm, type="primary"):
            if guarded(store.factory_reset):
                st.session_state.clear()
                st.success("Store restored from the sample graph.")


nav = st.navigation([
    st.Page(page_analyze, title="Analyze", icon="🔗", default=True, url_path="analyze"),
    st.Page(page_explorer, title="Career Explorer", icon="🧭", url_path="explorer"),
    st.Page(page_console, title="Graph Explorer", icon="🧪", url_path="console"),
    st.Page(page_inspect, title="Inspect & Reset", icon="🗄️", url_path="inspect"),
])
nav.run()
