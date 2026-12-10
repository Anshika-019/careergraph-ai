# 🕸️ CareerGraph AI

**Career intelligence on an embedded knowledge graph, powered by [Relate](https://github.com/relatedb/relate).**

CareerGraph AI reads a resume and a job description, turns both into a connected graph inside a persistent
Relate store, and answers *"How well do I fit this job, why, and what should I learn next?"* using real Cypher
traversals. Every score comes with the graph path that produced it.

> Keyword filters see "MySQL ≠ PostgreSQL" and score zero. CareerGraph follows
> `(Asha)-[:KNOWS]->(MySQL)-[:SIMILAR_TO {0.7}]-(PostgreSQL)<-[:REQUIRES]-(job)` and gives transferable credit,
> then plans the remaining gap with the prerequisites you already have.

| | |
|---|---|
| **Relate mode** | Single-file persistent store (`.rl`): WAL + snapshot + catalog in one portable file |
| **No API keys** | Deterministic extraction; the core works fully offline |
| **Sample graph** | `data/sample_store/careergraph_sample.rl`: 3 candidates × 4 jobs, 287 nodes, 848 relationships |
| **Tests** | 36 pytest tests, including a headless Streamlit end-to-end test |

---

## Contents
1. [Quick start (Windows PowerShell)](#quick-start-windows-powershell)
2. [Quick start (macOS / Linux)](#quick-start-macos--linux)
3. [What you can do](#what-you-can-do)
4. [Why Relate is essential](#why-relate-is-essential)
5. [Architecture](#architecture)
6. [Graph data model](#graph-data-model)
7. [How matching works](#how-matching-works)
8. [Example Cypher queries](#example-cypher-queries)
9. [Project layout](#project-layout)
10. [Privacy](#privacy)
11. [Troubleshooting](#troubleshooting)

---

## Quick start (Windows PowerShell)

**Prerequisites:** Python **3.11, 3.12 or 3.13** ([python.org](https://www.python.org/downloads/), tick
*"Add python.exe to PATH"*) and Git. Check them:

```powershell
python --version
git --version
```

**Option A: one command** (creates `.venv`, installs, verifies Relate, runs the tests):

```powershell
git clone https://github.com/<your-username>/careergraph-ai.git
cd careergraph-ai
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\.venv\Scripts\python.exe -m streamlit run app.py
```

**Option B: step by step**

```powershell
git clone https://github.com/<your-username>/careergraph-ai.git
cd careergraph-ai
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 1) prove Relate is installed and persists data
.\.venv\Scripts\python.exe scripts\verify_relate.py

# 2) run the tests
.\.venv\Scripts\python.exe -m pytest -q

# 3) start the app → opens http://localhost:8501
.\.venv\Scripts\python.exe -m streamlit run app.py
```

> Prefer an activated venv? Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and then
> `.\.venv\Scripts\Activate.ps1`; after that `python` and `streamlit` work directly.

**Terminal-only demo (no UI):**

```powershell
.\.venv\Scripts\python.exe scripts\analyze_cli.py --resume data\samples\resumes\asha_verma_java_fullstack.txt --job data\samples\jobs\senior_backend_engineer_nimbus.txt
.\.venv\Scripts\python.exe scripts\inspect_graph.py --sample
```

## Quick start (macOS / Linux)

```bash
git clone https://github.com/<your-username>/careergraph-ai.git && cd careergraph-ai
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/verify_relate.py && pytest -q
streamlit run app.py
```

---

## What you can do

| Page | What it shows |
|---|---|
| **🔗 Analyze** | Pick a sample, upload a **PDF/TXT** resume, or paste text, then add a job description. You get the **graph score vs keyword-only score**, per-requirement **evidence paths**, a **personalised roadmap** with what-if scores, an **interactive graph**, the **exact Cypher** that ran, and the raw extraction. |
| **🧭 Career Explorer** | Match a candidate against **every job** in the graph, see **"learn once, unlock many"** skills aggregated over SkillGap nodes, market demand, and a recruiter **candidate × job matrix**. |
| **🧪 Graph Explorer** | A **read-only Cypher console** with example queries; results render as a table plus an interactive graph. Writes are rejected using Relate's own planner (`Connection.classify`). |
| **🗄️ Inspect & Reset** | Node/relationship counts, data-model diagram, store path and size, **download the `.rl` file**, delete uploaded data only, or **factory reset** to the sample graph. |

---

## Why Relate is essential

Relate is the reasoning engine here, not a place to dump results:

1. **The knowledge layer lives in the graph.** Skills, technologies, `SIMILAR_TO` weights, `BUILDS_ON`
   prerequisites and `TEACHES` resources are nodes and relationships. Even the extractor's vocabulary is
   read back from Relate, so a `Technology` you add to the store is recognised immediately.
2. **Matching is traversal.** Five Cypher patterns (direct, implied, inferred, transferable, adjacent) find
   evidence; the score is computed from the paths they return.
3. **Roadmaps are traversal.** Variable-length `BUILDS_ON*1..2` finds missing prerequisites; `EXISTS {}`
   subqueries detect foundations you already have; demand is counted across every `JobRole` in the graph.
4. **Results are written back as graph.** `MATCHED` relationships and `SkillGap` nodes make cross-job questions
   ("which single skill unlocks the most roles?") a single aggregation query.
5. **Embedded + persistent.** No server, no Docker, no credentials: `relate.connect("careergraph.rl")`.
   Judges can open the committed sample store with any Relate client.

**How connected context changes the answer (sample data):**

| Candidate → Job | Keyword-only | Graph | Why |
|---|---|---|---|
| Asha → Senior Backend Engineer | 44.1 % | **57.1 %** | MySQL→PostgreSQL, RabbitMQ→Kafka, Jenkins→GitHub Actions (SIMILAR_TO); Hibernate→Relational DBs (DEMONSTRATES) |
| Asha → Full Stack Engineer | 59.0 % | **73.2 %** | Angular→React, Spring Boot→Node.js, inferred Frontend Development |
| Rahul → AI Engineer | 33.3 % | **47.3 %** | Flask→FastAPI, OpenAI API→LangChain, TensorFlow→PyTorch |

The graph can also score *lower* than keywords. A skill that is only listed, with no project or role using it,
gets 0.8 instead of 1.0 (Rahul → Full Stack: 46.2 % keyword vs 45.0 % graph), so evidence matters.

### Store mode: single file vs directory

Relate supports `:memory:`, a **directory** store (WAL + Parquet shards) and a **single `.rl` file**.
CareerGraph uses **single-file** because it is one portable artifact that is easy to commit as a sample,
download as a backup from the UI, and attach to a bug report. Trade-off: a `.rl` file admits **one process at a
time**, so the app opens a short-lived connection per operation (~2 ms) behind a process lock. Relate
connections are also thread-affine, which matters because Streamlit reruns on different threads. To use a
directory store instead, set `CAREERGRAPH_STORE` to a folder path; nothing else changes.

| Store | Path | In Git? |
|---|---|---|
| Sample (reproducible) | `data/sample_store/careergraph_sample.rl` | ✅ committed |
| Working (your data) | `data/store/careergraph.rl` | ❌ git-ignored; created on first run as a copy of the sample |

Rebuild the sample deterministically from `data/samples/`: `python scripts/seed_sample_graph.py --reset-work`.

---

## Architecture

```mermaid
flowchart LR
  subgraph Input
    R[Resume PDF / TXT / paste]:::in
    J[Job description]:::in
  end
  subgraph Pipeline["careergraph/ (Python)"]
    P[parsing.py<br/>validate + PDF text]
    E[extraction.py<br/>sections, roles, projects,<br/>requirements, any/all]
    I[ingest.py<br/>atomic transactions]
    M[matching.py<br/>5 evidence tiers + scoring]
    RM[roadmap.py<br/>prereqs, bridges, demand]
    V[viz.py<br/>cursor.graph → neo4j-viz]
  end
  DB[(Relate<br/>careergraph.rl)]:::db
  UI[Streamlit app.py<br/>Analyze · Explorer · Console · Inspect]:::ui
  R --> P --> E
  J --> E
  DB -- vocabulary --> E
  E --> I --> DB
  DB -- Cypher traversals --> M -- MATCHED + SkillGap --> DB
  DB -- Cypher traversals --> RM
  DB -- subgraph --> V
  M & RM & V --> UI
  classDef db fill:#c7f2e6,stroke:#00b894;
  classDef ui fill:#d6d1ff,stroke:#6c5ce7;
  classDef in fill:#fff1c9,stroke:#fdcb6e;
```

## Graph data model

```mermaid
graph LR
  C((Candidate)) -- KNOWS --> T((Technology))
  C -- HAS_SKILL --> S((Skill))
  C -- HAS_EXPERIENCE --> E((Experience)) -- USED --> T
  C -- BUILT --> P((Project)) -- USES --> T
  J((JobRole)) -- HAS_REQUIREMENT --> Q((JobRequirement)) -- REQUIRES --> T
  Q -- REQUIRES --> S
  T -- DEMONSTRATES --> S
  T -- "SIMILAR_TO {weight}" --- T
  T -- BUILDS_ON --> T
  L((LearningResource)) -- TEACHES --> T
  C -- "MATCHED {score, keyword_score}" --> J
  C -- HAS_GAP --> G((SkillGap)) -- GAP_IN --> T
  G -- FOR_JOB --> J
  G -- BLOCKS --> Q
```

| Label | Key properties | Created by |
|---|---|---|
| `Candidate` | `id, name, headline, total_years, source` | resume ingest |
| `Experience` | `title, company, start, end, years, highlights` | resume ingest |
| `Project` | `name, description` | resume ingest |
| `Technology` | `key, name, category, aliases, hours` | knowledge layer |
| `Skill` | `key, name, category, aliases` | knowledge layer |
| `JobRole` | `id, title, company, seniority, min_years` | job ingest |
| `JobRequirement` | `text, importance (required/preferred), mode (all/any), weight` | job ingest |
| `SkillGap` | `key, severity, credit, importance, weight` | matching |
| `LearningResource` | `title, url, provider, cost` | knowledge layer |

Relationship properties carry evidence: `KNOWS {sources, mentions, years}`, `SIMILAR_TO {weight}`,
`MATCHED {score, keyword_score, met, partial, gaps, computed_at}`.

---

## How matching works

For every `(JobRequirement)-[:REQUIRES]->(target)`, CareerGraph runs these traversals and keeps the strongest:

| Tier | Cypher pattern | Credit |
|---|---|---|
| **Direct** | `(c)-[:KNOWS\|HAS_SKILL]->(t)`; proof via `(c)-[:BUILT]->(:Project)-[:USES]->(t)` or `(:Experience)-[:USED]->(t)` | 1.0 with proof, 0.8 listed only |
| **Implied** | `(c)-[:KNOWS]->(x)-[:BUILDS_ON*1..2]->(t)`: MySQL ⇒ SQL, Angular ⇒ TypeScript | 0.9 |
| **Inferred** | `(c)-[:KNOWS]->(x)-[:DEMONSTRATES]->(skill t)`: JUnit ⇒ Automated Testing | 0.85 |
| **Transferable** | `(c)-[:KNOWS]->(x)-[:SIMILAR_TO {w}]-(t)`: MySQL ~ PostgreSQL | `w` |
| **Adjacent** | `(c)-[:KNOWS]->(x)-[:DEMONSTRATES]->(s)<-[:DEMONSTRATES]-(t)` | 0.25 |

* Requirement credit = mean of targets (`all`) or max (`any`, detected from "X **or** Y").
* **Score** = Σ weight × credit / Σ weight, with required = 2 and preferred = 1.
* **Keyword baseline** = same formula, crediting only literal mentions (what an ATS filter does).
* Targets below 0.8 become `SkillGap` nodes: `critical`/`high` for required, `medium`/`low` for preferred,
  `upskill` when partly covered.
* **Roadmap**: gaps are ordered by `weight × gap size × market demand`, never before their missing
  `BUILDS_ON` prerequisites. Effort is reduced when a `SIMILAR_TO` bridge exists, skill gaps are folded into
  the technology that closes them, and free `TEACHES` resources are attached. Each step shows a what-if score.

All constants live in `careergraph/config.py`. The UI shows every query under **Analyze → 🧪 Cypher**.

---

## Example Cypher queries

Run any of these in **Graph Explorer**, or from a terminal:
`python scripts/inspect_graph.py --sample -q "<query>"`. Outputs are real results from the sample store.

**1. Transferable skills a keyword filter would miss**
```cypher
MATCH (c:Candidate {name: 'Asha Verma'})-[:KNOWS]->(x:Technology)-[s:SIMILAR_TO]-(t:Technology)
      <-[:REQUIRES]-(:JobRequirement)<-[:HAS_REQUIREMENT]-(j:JobRole)
WHERE NOT (c)-[:KNOWS]->(t)
RETURN x.name AS known, s.weight AS similarity, t.name AS required, j.title AS job
ORDER BY similarity DESC
```
```
MySQL     0.7  PostgreSQL      Senior Backend Engineer (Java)
MySQL     0.7  PostgreSQL      Full Stack Engineer
Jenkins   0.6  GitHub Actions  Senior Backend Engineer (Java)
RabbitMQ  0.5  Apache Kafka    Senior Backend Engineer (Java)
```

**2. Learn once, unlock many: the highest-impact gaps across all jobs**
```cypher
MATCH (c:Candidate {name: 'Asha Verma'})-[:HAS_GAP]->(g:SkillGap)-[:GAP_IN]->(t)
MATCH (g)-[:FOR_JOB]->(j:JobRole)
RETURN t.name AS gap, count(DISTINCT j) AS jobs, round(sum(g.weight * (1 - g.credit)) * 100) / 100 AS impact
ORDER BY impact DESC LIMIT 5
```
```
AWS          4 jobs  impact 6.0
Kubernetes   2 jobs  impact 4.0
Terraform    2 jobs  impact 3.0
```

**3. Prerequisite chains (variable-length traversal)**
```cypher
MATCH path = (t:Technology {key: 'angular'})-[:BUILDS_ON*1..3]->(p:Technology)
RETURN [n IN nodes(path) | n.name] AS chain
```
```
["Angular", "TypeScript"]
["Angular", "TypeScript", "JavaScript"]
```

**4. Proof behind a skill**
```cypher
MATCH (c:Candidate)-[k:KNOWS]->(t:Technology)
OPTIONAL MATCH (c)-[:BUILT]->(p:Project)-[:USES]->(t)
RETURN c.name, t.name, k.sources, collect(p.name) AS projects
```

**5. Recruiter leaderboard**
```cypher
MATCH (c:Candidate)-[m:MATCHED]->(j:JobRole)
RETURN c.name, j.title, m.score, m.keyword_score ORDER BY m.score DESC
```

**Python API used throughout** (from the official `relate-db` package):

```python
import relate
conn = relate.connect("data/store/careergraph.rl")           # single-file persistent store
conn.autocommit = False                                      # ingest = one transaction
conn.execute("UNWIND $rows AS r MERGE (t:Technology {key: r.key})", {"rows": rows})
conn.commit()
rows = conn.execute("MATCH (c:Candidate) RETURN c.name AS name").fetchall()
graph = conn.execute("MATCH (a)-[r]->(b) RETURN a, r, b").graph()   # → neo4j-viz
conn.classify("MATCH (n) DETACH DELETE n").query_type                # 'w' → console refuses it
conn.close()
```

---

## Project layout

```
careergraph-ai/
├── app.py                      Streamlit dashboard (4 pages)
├── careergraph/
│   ├── config.py               paths + scoring constants
│   ├── taxonomy.py             seed knowledge: 23 skills, 46 technologies, similarities, prerequisites, 50 free resources
│   ├── store.py                Relate wrapper: connections, transactions, schema, seeding, reset, read-only console
│   ├── parsing.py              PDF/TXT reading + input validation
│   ├── extraction.py           rule-based resume / job extraction (vocabulary read from the graph)
│   ├── ingest.py               writes candidate / job subgraphs atomically
│   ├── matching.py             evidence traversals, scoring, SkillGap persistence, what-if
│   ├── roadmap.py              graph-driven learning plan
│   ├── service.py              orchestration + cross-job queries
│   └── viz.py                  subgraph → interactive HTML (neo4j-viz via relate.viz)
├── data/
│   ├── samples/                fictional resumes (TXT + one PDF) and job descriptions
│   └── sample_store/           committed Relate store (careergraph_sample.rl)
├── scripts/                    verify_relate · seed_sample_graph · inspect_graph · analyze_cli
├── tests/                      36 pytest tests (store, extraction, parsing, matching, roadmap, UI)
├── docs/                       demo script + Devpost text
├── setup.ps1                   Windows one-shot setup
└── requirements.txt
```

## Privacy

* Uploaded files are processed **in memory**; the raw text is never written to disk or into the graph.
* Only extracted entities (skills, role titles, project names) are stored, in the **git-ignored** working store.
* E-mail addresses and phone numbers are never extracted. Use **Display name** to anonymise the candidate.
* **Inspect & Reset → Delete uploaded data** removes everything you added; samples stay.
* All sample people and companies are fictional.

## Optional LLM integration

The core is deliberately **LLM-free**: every answer is derived from graph paths, so nothing is made up and
results are reproducible without paid APIs. An LLM could be added as an alternative extractor (behind the same
`CandidateProfile` / `JobPosting` dataclasses) or to phrase the evidence as prose. That is not included in
this version.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Use `.\.venv\Scripts\python.exe ...` directly, or `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`. |
| `python` opens the Microsoft Store | Install Python from python.org with "Add to PATH", or use `py -3.12`. |
| `pip install relate-db` finds no wheel | Use 64-bit Python 3.9+ on Windows x86-64, macOS arm64 or Linux x86-64/aarch64 (the published wheels). Upgrade pip first. |
| `ModuleNotFoundError: relate` | The PyPI name is **`relate-db`** (the `relate` name belongs to another project). |
| `storage locked: ...careergraph.rl` / "open in another process" | A `.rl` store admits one process at a time. Stop the other process (e.g. a second Streamlit), or inspect the sample with `--sample`. |
| Graph view is blank | Wait a second for the layout, then use the *fit* button (bottom-right). It needs a browser with canvas support. |
| PDF says "no selectable text" | Scanned PDFs have no text layer. Export a text PDF or upload `.txt`. |
| Scores look stale after editing `taxonomy.py` | Run `python scripts/seed_sample_graph.py --reset-work`, or use **Factory reset**. |
| Port 8501 in use | `streamlit run app.py --server.port 8502` |

## Hackathon checklist

- [x] Relate is a core dependency (`relate-db==1.6.0`); all reasoning runs as Cypher on Relate
- [x] Persistent store committed: `data/sample_store/careergraph_sample.rl`
- [x] Reproducible: `scripts/seed_sample_graph.py` rebuilds it from `data/samples/`
- [x] Judges can verify with `scripts/verify_relate.py`, `pytest`, and the in-app Inspect page
- [ ] GitHub topics `relate` and `relate-neo4j-hackathon` (see `docs/DEVPOST.md` for the command)

License: MIT. Relate is Apache-2.0 and belongs to its authors.

_Author: Anshika Pandey_
