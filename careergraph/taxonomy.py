"""Seed knowledge base for CareerGraph AI.

This module is *seed data only*. At start-up it is written into the Relate
graph as the "knowledge layer":

    (:Skill)                          competencies, e.g. "Container Orchestration"
    (:Technology)-[:DEMONSTRATES]->(:Skill)
    (:Technology)-[:SIMILAR_TO {weight}]->(:Technology)   transferable knowledge
    (:Technology)-[:BUILDS_ON]->(:Technology)             learning prerequisites
    (:LearningResource)-[:TEACHES]->(:Technology|:Skill)

After seeding, every matching / gap / roadmap decision is made by Cypher
traversals over this graph; Python never consults these dicts at query time.
Extraction also reads its vocabulary (names + aliases) back from the graph, so
a Technology added directly to the store becomes recognisable immediately.

Learning resources are free, official or widely used community docs.
"""
from __future__ import annotations

from typing import TypedDict


class SkillSpec(TypedDict):
    name: str
    category: str
    aliases: list[str]


class TechSpec(TypedDict, total=False):
    name: str
    category: str
    aliases: list[str]
    demonstrates: list[str]      # Skill keys
    builds_on: list[str]         # Technology keys (prerequisites)
    hours: int                   # rough hours to job-ready basics


# --------------------------------------------------------------------------- #
# Skills (competencies)
# --------------------------------------------------------------------------- #
SKILLS: dict[str, SkillSpec] = {
    "backend_development": {"name": "Backend Development", "category": "Engineering",
                            "aliases": ["backend development", "back-end development", "server-side development"]},
    "frontend_development": {"name": "Frontend Development", "category": "Engineering",
                             "aliases": ["frontend development", "front-end development", "ui development"]},
    "rest_api_design": {"name": "REST API Design", "category": "Engineering",
                        "aliases": ["rest api", "rest apis", "restful", "restful apis", "rest services", "api design"]},
    "microservices": {"name": "Microservices Architecture", "category": "Architecture",
                      "aliases": ["microservices", "microservice", "micro-services", "microservice architecture"]},
    "system_design": {"name": "System Design", "category": "Architecture",
                      "aliases": ["system design", "distributed systems", "scalable systems", "high availability"]},
    "relational_databases": {"name": "Relational Databases", "category": "Data",
                             "aliases": ["relational databases", "rdbms", "relational database", "database design"]},
    "nosql_databases": {"name": "NoSQL Databases", "category": "Data",
                        "aliases": ["nosql", "document databases", "key-value stores"]},
    "graph_databases": {"name": "Graph Databases", "category": "Data",
                        "aliases": ["graph database", "graph databases", "knowledge graph", "knowledge graphs", "graph data modeling"]},
    "containerization": {"name": "Containerization", "category": "DevOps",
                         "aliases": ["containerization", "containers", "containerized"]},
    "container_orchestration": {"name": "Container Orchestration", "category": "DevOps",
                                "aliases": ["container orchestration", "orchestration"]},
    "cloud_platforms": {"name": "Cloud Platforms", "category": "DevOps",
                        "aliases": ["cloud platforms", "cloud platform", "cloud computing", "cloud-native", "cloud native", "public cloud"]},
    "infrastructure_as_code": {"name": "Infrastructure as Code", "category": "DevOps",
                               "aliases": ["infrastructure as code", "iac"]},
    "ci_cd": {"name": "CI/CD", "category": "DevOps",
              "aliases": ["ci/cd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment", "devops"]},
    "observability": {"name": "Observability", "category": "DevOps",
                      "aliases": ["observability", "monitoring", "logging and monitoring", "alerting"]},
    "event_driven": {"name": "Event-Driven Systems", "category": "Architecture",
                     "aliases": ["event-driven", "event driven", "message queues", "messaging", "event streaming", "pub/sub"]},
    "automated_testing": {"name": "Automated Testing", "category": "Quality",
                          "aliases": ["unit testing", "automated testing", "test automation", "integration testing", "tdd", "test-driven development"]},
    "version_control": {"name": "Version Control", "category": "Engineering",
                        "aliases": ["version control", "source control"]},
    "data_analysis": {"name": "Data Analysis", "category": "Data & AI",
                      "aliases": ["data analysis", "data analytics", "exploratory data analysis", "eda"]},
    "machine_learning": {"name": "Machine Learning", "category": "Data & AI",
                         "aliases": ["machine learning", "ml models", "predictive modeling", "ml engineering"]},
    "deep_learning": {"name": "Deep Learning", "category": "Data & AI",
                      "aliases": ["deep learning", "neural networks", "neural network"]},
    "llm_applications": {"name": "LLM Applications", "category": "Data & AI",
                         "aliases": ["llm", "llms", "large language models", "generative ai", "genai", "rag",
                                     "retrieval-augmented generation", "prompt engineering", "ai agents"]},
    "security": {"name": "Application Security", "category": "Engineering",
                 "aliases": ["application security", "authentication", "authorization", "oauth", "oauth2", "jwt", "owasp"]},
    "agile": {"name": "Agile Delivery", "category": "Ways of Working",
              "aliases": ["agile", "scrum", "kanban", "sprint planning"]},
}

# --------------------------------------------------------------------------- #
# Technologies (concrete tools, languages, frameworks, platforms)
# --------------------------------------------------------------------------- #
TECHNOLOGIES: dict[str, TechSpec] = {
    # Languages
    "java": {"name": "Java", "category": "Language", "aliases": ["java", "java 8", "java 11", "java 17", "java 21", "core java", "j2ee", "jakarta ee"],
             "demonstrates": ["backend_development"], "hours": 60},
    "python": {"name": "Python", "category": "Language", "aliases": ["python", "python3", "python 3"],
               "demonstrates": ["backend_development", "data_analysis"], "hours": 30},
    "javascript": {"name": "JavaScript", "category": "Language", "aliases": ["javascript", "js", "es6", "ecmascript"],
                   "demonstrates": ["frontend_development"], "hours": 30},
    "typescript": {"name": "TypeScript", "category": "Language", "aliases": ["typescript"],
                   "demonstrates": ["frontend_development"], "builds_on": ["javascript"], "hours": 15},
    "go": {"name": "Go", "category": "Language", "aliases": ["golang", "go lang"],
           "demonstrates": ["backend_development"], "hours": 30},
    "sql": {"name": "SQL", "category": "Language", "aliases": ["sql", "t-sql", "pl/sql", "plsql"],
            "demonstrates": ["relational_databases", "data_analysis"], "hours": 20},
    # Backend frameworks
    "spring_boot": {"name": "Spring Boot", "category": "Framework", "aliases": ["spring boot", "springboot", "spring framework", "spring mvc", "spring"],
                    "demonstrates": ["backend_development", "rest_api_design", "microservices"], "builds_on": ["java"], "hours": 40},
    "hibernate": {"name": "Hibernate / JPA", "category": "Framework", "aliases": ["hibernate", "jpa", "spring data jpa"],
                  "demonstrates": ["backend_development", "relational_databases"], "builds_on": ["java", "sql"], "hours": 15},
    "fastapi": {"name": "FastAPI", "category": "Framework", "aliases": ["fastapi", "fast api"],
                "demonstrates": ["backend_development", "rest_api_design"], "builds_on": ["python"], "hours": 12},
    "django": {"name": "Django", "category": "Framework", "aliases": ["django", "django rest framework", "drf"],
               "demonstrates": ["backend_development", "rest_api_design"], "builds_on": ["python"], "hours": 25},
    "flask": {"name": "Flask", "category": "Framework", "aliases": ["flask"],
              "demonstrates": ["backend_development", "rest_api_design"], "builds_on": ["python"], "hours": 10},
    "nodejs": {"name": "Node.js", "category": "Framework", "aliases": ["node.js", "nodejs", "node js", "express.js", "expressjs"],
               "demonstrates": ["backend_development", "rest_api_design"], "builds_on": ["javascript"], "hours": 25},
    "graphql": {"name": "GraphQL", "category": "Framework", "aliases": ["graphql"],
                "demonstrates": ["rest_api_design", "backend_development"], "hours": 10},
    # Frontend
    "angular": {"name": "Angular", "category": "Frontend", "aliases": ["angular", "angularjs", "angular 2+", "rxjs"],
                "demonstrates": ["frontend_development"], "builds_on": ["typescript"], "hours": 40},
    "react": {"name": "React", "category": "Frontend", "aliases": ["react", "react.js", "reactjs", "next.js", "nextjs"],
              "demonstrates": ["frontend_development"], "builds_on": ["javascript"], "hours": 35},
    # Data stores
    "postgresql": {"name": "PostgreSQL", "category": "Database", "aliases": ["postgresql", "postgres", "psql"],
                   "demonstrates": ["relational_databases"], "builds_on": ["sql"], "hours": 15},
    "mysql": {"name": "MySQL", "category": "Database", "aliases": ["mysql", "mariadb"],
              "demonstrates": ["relational_databases"], "builds_on": ["sql"], "hours": 12},
    "oracle_db": {"name": "Oracle Database", "category": "Database", "aliases": ["oracle db", "oracle database", "oracle 19c", "oracle"],
                  "demonstrates": ["relational_databases"], "builds_on": ["sql"], "hours": 15},
    "mongodb": {"name": "MongoDB", "category": "Database", "aliases": ["mongodb", "mongo"],
                "demonstrates": ["nosql_databases"], "hours": 12},
    "redis": {"name": "Redis", "category": "Database", "aliases": ["redis"],
              "demonstrates": ["nosql_databases", "system_design"], "hours": 8},
    "neo4j": {"name": "Neo4j", "category": "Database", "aliases": ["neo4j"],
              "demonstrates": ["graph_databases"], "builds_on": ["cypher"], "hours": 15},
    "relate": {"name": "Relate", "category": "Database", "aliases": ["relatedb", "relate-db", "relate by neo4j", "relate graph database"],
               "demonstrates": ["graph_databases"], "builds_on": ["cypher", "python"], "hours": 6},
    "cypher": {"name": "Cypher", "category": "Language", "aliases": ["cypher", "opencypher"],
               "demonstrates": ["graph_databases"], "hours": 10},
    # Messaging
    "kafka": {"name": "Apache Kafka", "category": "Messaging", "aliases": ["kafka", "apache kafka", "kafka streams"],
              "demonstrates": ["event_driven", "system_design"], "hours": 20},
    "rabbitmq": {"name": "RabbitMQ", "category": "Messaging", "aliases": ["rabbitmq", "amqp"],
                 "demonstrates": ["event_driven"], "hours": 10},
    # DevOps & cloud
    "docker": {"name": "Docker", "category": "DevOps", "aliases": ["docker", "dockerfile", "docker compose", "docker-compose"],
               "demonstrates": ["containerization"], "hours": 12},
    "kubernetes": {"name": "Kubernetes", "category": "DevOps", "aliases": ["kubernetes", "k8s", "helm", "eks", "aks", "gke"],
                   "demonstrates": ["container_orchestration", "cloud_platforms"], "builds_on": ["docker", "linux"], "hours": 30},
    "aws": {"name": "AWS", "category": "Cloud", "aliases": ["aws", "amazon web services", "ec2", "s3", "aws lambda"],
            "demonstrates": ["cloud_platforms"], "hours": 40},
    "azure": {"name": "Microsoft Azure", "category": "Cloud", "aliases": ["azure", "microsoft azure"],
              "demonstrates": ["cloud_platforms"], "hours": 40},
    "gcp": {"name": "Google Cloud", "category": "Cloud", "aliases": ["gcp", "google cloud", "google cloud platform"],
            "demonstrates": ["cloud_platforms"], "hours": 40},
    "terraform": {"name": "Terraform", "category": "DevOps", "aliases": ["terraform"],
                  "demonstrates": ["infrastructure_as_code", "cloud_platforms"], "hours": 15},
    "jenkins": {"name": "Jenkins", "category": "DevOps", "aliases": ["jenkins"],
                "demonstrates": ["ci_cd"], "builds_on": ["git"], "hours": 8},
    "github_actions": {"name": "GitHub Actions", "category": "DevOps", "aliases": ["github actions", "gitlab ci", "gitlab-ci"],
                       "demonstrates": ["ci_cd"], "builds_on": ["git"], "hours": 6},
    "git": {"name": "Git", "category": "Tooling", "aliases": ["git", "github", "gitlab", "bitbucket"],
            "demonstrates": ["version_control"], "hours": 6},
    "linux": {"name": "Linux", "category": "Tooling", "aliases": ["linux", "unix", "bash", "shell scripting"],
              "demonstrates": ["cloud_platforms"], "hours": 12},
    "prometheus": {"name": "Prometheus", "category": "DevOps", "aliases": ["prometheus"],
                   "demonstrates": ["observability"], "hours": 8},
    "grafana": {"name": "Grafana", "category": "DevOps", "aliases": ["grafana"],
                "demonstrates": ["observability"], "hours": 5},
    # Testing
    "junit": {"name": "JUnit", "category": "Testing", "aliases": ["junit", "junit5", "mockito"],
              "demonstrates": ["automated_testing"], "builds_on": ["java"], "hours": 8},
    "pytest": {"name": "pytest", "category": "Testing", "aliases": ["pytest", "unittest"],
               "demonstrates": ["automated_testing"], "builds_on": ["python"], "hours": 6},
    # Data & AI
    "pandas": {"name": "pandas", "category": "Data & AI", "aliases": ["pandas"],
               "demonstrates": ["data_analysis"], "builds_on": ["python"], "hours": 12},
    "numpy": {"name": "NumPy", "category": "Data & AI", "aliases": ["numpy"],
              "demonstrates": ["data_analysis"], "builds_on": ["python"], "hours": 6},
    "scikit_learn": {"name": "scikit-learn", "category": "Data & AI", "aliases": ["scikit-learn", "sklearn", "scikit learn"],
                     "demonstrates": ["machine_learning"], "builds_on": ["python", "pandas"], "hours": 25},
    "pytorch": {"name": "PyTorch", "category": "Data & AI", "aliases": ["pytorch", "torch"],
                "demonstrates": ["deep_learning", "machine_learning"], "builds_on": ["python", "numpy"], "hours": 40},
    "tensorflow": {"name": "TensorFlow", "category": "Data & AI", "aliases": ["tensorflow", "keras"],
                   "demonstrates": ["deep_learning", "machine_learning"], "builds_on": ["python", "numpy"], "hours": 40},
    "langchain": {"name": "LangChain", "category": "Data & AI", "aliases": ["langchain", "langgraph", "llamaindex", "llama index"],
                  "demonstrates": ["llm_applications"], "builds_on": ["python"], "hours": 15},
    "openai_api": {"name": "LLM APIs", "category": "Data & AI", "aliases": ["openai api", "openai", "anthropic api", "claude api", "gpt-4", "hugging face", "huggingface"],
                   "demonstrates": ["llm_applications"], "builds_on": ["python"], "hours": 8},
}

# Undirected similarity: knowing one gives partial, *transferable* credit for the
# other. Weight = share of credit transferred (0..1).
SIMILAR_TO: list[tuple[str, str, float]] = [
    ("postgresql", "mysql", 0.7), ("postgresql", "oracle_db", 0.6), ("mysql", "oracle_db", 0.6),
    ("aws", "azure", 0.6), ("aws", "gcp", 0.6), ("azure", "gcp", 0.6),
    ("angular", "react", 0.5),
    ("kafka", "rabbitmq", 0.5),
    ("jenkins", "github_actions", 0.6),
    ("junit", "pytest", 0.5),
    ("pytorch", "tensorflow", 0.7),
    ("spring_boot", "fastapi", 0.4), ("spring_boot", "django", 0.4), ("spring_boot", "nodejs", 0.4),
    ("fastapi", "flask", 0.7), ("django", "flask", 0.6), ("fastapi", "django", 0.6),
    ("java", "go", 0.3), ("java", "python", 0.3),
    ("neo4j", "relate", 0.8),
    ("langchain", "openai_api", 0.5),
    ("mongodb", "redis", 0.3),
    ("prometheus", "grafana", 0.4),
]

# Free learning resources. (key, title, url, provider, teaches: Technology/Skill key)
RESOURCES: list[tuple[str, str, str, str, str]] = [
    ("res_java", "Dev.java Learn", "https://dev.java/learn/", "Oracle", "java"),
    ("res_python", "The Python Tutorial", "https://docs.python.org/3/tutorial/", "Python.org", "python"),
    ("res_js", "JavaScript Guide", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide", "MDN", "javascript"),
    ("res_ts", "TypeScript Handbook", "https://www.typescriptlang.org/docs/handbook/intro.html", "Microsoft", "typescript"),
    ("res_go", "A Tour of Go", "https://go.dev/tour/", "Go.dev", "go"),
    ("res_sql", "SQL tutorial (PostgreSQL docs)", "https://www.postgresql.org/docs/current/tutorial-sql.html", "PostgreSQL", "sql"),
    ("res_spring", "Spring Guides", "https://spring.io/guides", "Spring", "spring_boot"),
    ("res_hibernate", "Hibernate ORM Documentation", "https://hibernate.org/orm/documentation/", "Hibernate", "hibernate"),
    ("res_fastapi", "FastAPI Tutorial", "https://fastapi.tiangolo.com/tutorial/", "FastAPI", "fastapi"),
    ("res_django", "Writing your first Django app", "https://docs.djangoproject.com/en/stable/intro/tutorial01/", "Django", "django"),
    ("res_flask", "Flask Tutorial", "https://flask.palletsprojects.com/en/stable/tutorial/", "Pallets", "flask"),
    ("res_node", "Learn Node.js", "https://nodejs.org/en/learn", "Node.js", "nodejs"),
    ("res_graphql", "Learn GraphQL", "https://graphql.org/learn/", "GraphQL Foundation", "graphql"),
    ("res_angular", "Angular Tutorials", "https://angular.dev/tutorials", "Google", "angular"),
    ("res_react", "Learn React", "https://react.dev/learn", "Meta", "react"),
    ("res_postgres", "PostgreSQL Tutorial", "https://www.postgresql.org/docs/current/tutorial.html", "PostgreSQL", "postgresql"),
    ("res_mysql", "MySQL Tutorial", "https://dev.mysql.com/doc/refman/8.0/en/tutorial.html", "Oracle", "mysql"),
    ("res_mongo", "MongoDB University", "https://learn.mongodb.com/", "MongoDB", "mongodb"),
    ("res_redis", "Redis Docs", "https://redis.io/docs/latest/", "Redis", "redis"),
    ("res_neo4j", "Neo4j GraphAcademy", "https://graphacademy.neo4j.com/", "Neo4j", "neo4j"),
    ("res_cypher", "Cypher Fundamentals (GraphAcademy)", "https://graphacademy.neo4j.com/", "Neo4j", "cypher"),
    ("res_relate", "Relate embedded graph database", "https://github.com/relatedb/relate", "Relate", "relate"),
    ("res_kafka", "Apache Kafka Quickstart", "https://kafka.apache.org/quickstart", "Apache", "kafka"),
    ("res_rabbit", "RabbitMQ Tutorials", "https://www.rabbitmq.com/tutorials", "RabbitMQ", "rabbitmq"),
    ("res_docker", "Docker Get Started", "https://docs.docker.com/get-started/", "Docker", "docker"),
    ("res_k8s", "Kubernetes Basics", "https://kubernetes.io/docs/tutorials/kubernetes-basics/", "CNCF", "kubernetes"),
    ("res_aws", "AWS Skill Builder (free tier)", "https://skillbuilder.aws/", "AWS", "aws"),
    ("res_azure", "Microsoft Learn: Azure", "https://learn.microsoft.com/en-us/training/azure/", "Microsoft", "azure"),
    ("res_gcp", "Google Cloud Skills Boost", "https://www.cloudskillsboost.google/", "Google", "gcp"),
    ("res_terraform", "Terraform Tutorials", "https://developer.hashicorp.com/terraform/tutorials", "HashiCorp", "terraform"),
    ("res_jenkins", "Jenkins Tutorials", "https://www.jenkins.io/doc/tutorials/", "Jenkins", "jenkins"),
    ("res_gha", "GitHub Actions Docs", "https://docs.github.com/en/actions", "GitHub", "github_actions"),
    ("res_git", "Pro Git Book", "https://git-scm.com/book/en/v2", "Git", "git"),
    ("res_linux", "The Linux command line for beginners", "https://ubuntu.com/tutorials/command-line-for-beginners", "Canonical", "linux"),
    ("res_prom", "Prometheus Overview", "https://prometheus.io/docs/introduction/overview/", "CNCF", "prometheus"),
    ("res_grafana", "Grafana Tutorials", "https://grafana.com/tutorials/", "Grafana Labs", "grafana"),
    ("res_junit", "JUnit 5 User Guide", "https://junit.org/junit5/docs/current/user-guide/", "JUnit", "junit"),
    ("res_pytest", "pytest: Get Started", "https://docs.pytest.org/en/stable/getting-started.html", "pytest", "pytest"),
    ("res_pandas", "pandas Getting Started", "https://pandas.pydata.org/docs/getting_started/index.html", "pandas", "pandas"),
    ("res_numpy", "NumPy Learn", "https://numpy.org/learn/", "NumPy", "numpy"),
    ("res_sklearn", "scikit-learn Getting Started", "https://scikit-learn.org/stable/getting_started.html", "scikit-learn", "scikit_learn"),
    ("res_pytorch", "PyTorch Tutorials", "https://pytorch.org/tutorials/", "PyTorch", "pytorch"),
    ("res_tf", "TensorFlow Tutorials", "https://www.tensorflow.org/tutorials", "Google", "tensorflow"),
    ("res_langchain", "LangChain Docs", "https://python.langchain.com/", "LangChain", "langchain"),
    ("res_llm", "DeepLearning.AI Short Courses", "https://www.deeplearning.ai/short-courses/", "DeepLearning.AI", "openai_api"),
    # Skill-level resources
    ("res_microservices", "Microservices patterns", "https://microservices.io/", "Chris Richardson", "microservices"),
    ("res_sysdesign", "System Design Primer", "https://github.com/donnemartin/system-design-primer", "Open source", "system_design"),
    ("res_ml", "Machine Learning Crash Course", "https://developers.google.com/machine-learning/crash-course", "Google", "machine_learning"),
    ("res_owasp", "OWASP Top Ten", "https://owasp.org/www-project-top-ten/", "OWASP", "security"),
    ("res_graphdb", "Neo4j GraphAcademy", "https://graphacademy.neo4j.com/", "Neo4j", "graph_databases"),
]


def validate() -> list[str]:
    """Return a list of referential-integrity problems in the seed data."""
    problems: list[str] = []
    for key, t in TECHNOLOGIES.items():
        for s in t.get("demonstrates", []):
            if s not in SKILLS:
                problems.append(f"{key}: unknown skill {s}")
        for p in t.get("builds_on", []):
            if p not in TECHNOLOGIES:
                problems.append(f"{key}: unknown prerequisite {p}")
    for a, b, w in SIMILAR_TO:
        if a not in TECHNOLOGIES or b not in TECHNOLOGIES or not 0 < w <= 1:
            problems.append(f"bad similarity {a}-{b}")
    for rk, _, _, _, target in RESOURCES:
        if target not in TECHNOLOGIES and target not in SKILLS:
            problems.append(f"{rk}: unknown target {target}")
    return problems
