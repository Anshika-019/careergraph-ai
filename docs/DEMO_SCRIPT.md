# CareerGraph AI — 2-minute demo script

**Setup before recording:** run `python scripts/seed_sample_graph.py --reset-work`, start
`streamlit run app.py`, browser at 100 % zoom, window ~1400 px wide. Total ≈ 1:55.

| Time | Screen | Say |
|---|---|---|
| **0:00–0:12** | Analyze page, top | "Job filters match keywords. If the job says PostgreSQL and you wrote MySQL, you score zero. CareerGraph AI uses a knowledge graph in **Relate**, an embedded graph database, to explain the match from real connections." |
| **0:12–0:25** | Sample resume *Asha Verma — Java Full Stack Developer*, sample job *Senior Backend Engineer (Java)*. Click **Build graph & analyze match**. | "Here's a Java full-stack developer applying for a senior backend role. One click extracts her skills, roles, projects and the job's requirements, and writes them into a persistent Relate store as one transaction." |
| **0:25–0:45** | KPI row + blue "Connected context changed the answer" banner | "A keyword filter gives her **44 %**. The graph gives **57 %**. Connected context added 13 points: MySQL transfers to PostgreSQL, RabbitMQ to Kafka, Jenkins to GitHub Actions, and Hibernate demonstrates relational database design." |
| **0:45–1:00** | **Evidence** view; scroll to the PostgreSQL and Spring Boot cards | "Every number has a path. Spring Boot is *proven*: it's used in her Expense Tracker project and her FinServe role. PostgreSQL is *transferable*: Asha KNOWS MySQL, which is SIMILAR_TO PostgreSQL at 0.7. These are the actual graph paths, not LLM text." |
| **1:00–1:20** | **Roadmap** view | "Gaps become a plan. AWS comes first because three other jobs in the graph also need it. Before Kubernetes it adds Linux, a missing BUILDS_ON prerequisite, and notes she already has Docker. Kafka needs less effort because she can build on RabbitMQ. Each step shows a what-if score." |
| **1:20–1:35** | **Graph** view; drag a node, click the PostgreSQL node | "Here's the subgraph straight from Relate: green is proven, orange is transferable, red is missing." |
| **1:35–1:47** | **Career Explorer** → *Match against all jobs* | "Across every job in the graph, her best fit is Full Stack at 73 %, and AWS is the one skill that unlocks all four roles." |
| **1:47–1:55** | **Inspect & Reset** (data model + store path) | "It all lives in one portable Relate file that's committed to the repo. Clone it, pip install, run. No API keys and no server." |

**Backup lines if something is slow:** "The graph layout is force-directed, so it settles in a second." /
"All queries are visible under the Cypher tab."

**Terminal alternative (no UI):**
```powershell
.\.venv\Scripts\python.exe scripts\analyze_cli.py --resume data\samples\resumes\asha_verma_java_fullstack.txt --job data\samples\jobs\senior_backend_engineer_nimbus.txt
```
