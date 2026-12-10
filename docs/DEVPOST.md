# Devpost submission text: CareerGraph AI

**Tagline:** Explainable job matching and career roadmaps from a knowledge graph, embedded with Relate.

## Inspiration
Job seekers get rejected by keyword filters that don't know MySQL is close to PostgreSQL or that a Spring Boot
developer already understands REST APIs. Career advice tools that use LLMs can sound confident but can't show
their reasoning. We wanted answers you can check: every score backed by a path through a graph.

## What it does
CareerGraph AI takes a resume (PDF, TXT or pasted) and a job description and:
- extracts skills, technologies, roles, projects and requirements (required vs preferred, "X or Y" alternatives);
- writes them into a **persistent Relate graph** alongside a knowledge layer of 23 skills, 46 technologies,
  similarity weights, prerequisite chains and 50 free learning resources;
- scores the match with **five Cypher traversal tiers** (direct with proof, implied, inferred, transferable,
  adjacent) and shows the **exact path** behind every credit;
- compares the score with a **keyword-only baseline**, so you see how much connected context changed the answer
  (sample: 44 % → 57 %);
- persists `MATCHED` relationships and `SkillGap` nodes, then builds a **roadmap**: missing prerequisites first,
  known foundations acknowledged, effort reduced through transferable bridges, priority boosted by demand across
  all jobs in the graph, with free resources and what-if scores;
- answers cross-job questions ("which single skill unlocks the most roles?") and shows a recruiter matrix;
- offers an interactive graph view, a **read-only Cypher console** (writes blocked with Relate's
  `Connection.classify`), and an inspect/reset/backup page.

## How we built it
Python + **Relate** (`relate-db`, single-file `.rl` store) + Streamlit + neo4j-viz (through Relate's `relate.viz`
helper and `cursor.graph()`). Ingests are atomic Relate transactions; extraction reads its vocabulary from the
graph; matching, roadmap and analytics are all Cypher (variable-length paths, `EXISTS {}` subqueries,
undirected similarity edges, aggregation). There are no paid APIs and no LLM, so results are deterministic.

## Why Relate
Embedded and persistent with zero setup: `relate.connect("careergraph.rl")`. Judges get the whole graph as one
committed file. Full openCypher made the reasoning short to write and readable for anyone who knows Cypher. The
planner-based `classify()` gave us a safe query console almost for free.

## Challenges
- Streamlit reruns on different threads while Relate connections are thread-affine and a `.rl` store has a single
  writer, so we used short-lived per-operation connections (~2 ms to open) behind a process lock.
- Avoiding false matches: "GitHub Actions" must not also count as Git, and "Node.js" isn't JavaScript. We used
  longest-span alias matching.
- Making the knowledge edges honest. A test caught that `Terraform BUILDS_ON AWS` would wrongly imply AWS
  knowledge, so we removed it.

## Accomplishments
Every number on screen can be traced to a path in the graph. The project has 36 automated tests, including a
headless end-to-end UI test. Clone, `pip install -r requirements.txt`, `streamlit run app.py`.

## What's next
Optional LLM extractor behind the same data classes; user-editable similarity weights; ingesting live job feeds
to make the market-demand signal real; candidate-to-candidate similarity for mentorship matching.

## Built with
`python` `relate` `cypher` `streamlit` `neo4j-viz` `pypdf` `pandas` `pytest`

---

### GitHub repository settings (run after pushing)
```powershell
gh repo edit --add-topic relate --add-topic relate-neo4j-hackathon --add-topic knowledge-graph --add-topic streamlit --add-topic career
gh repo edit --description "Explainable job matching & career roadmaps on an embedded Relate knowledge graph"
```
Or on github.com: repo page → ⚙️ next to **About** → **Topics** → add `relate`, `relate-neo4j-hackathon`.
