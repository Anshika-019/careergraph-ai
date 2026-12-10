from datetime import date

from careergraph import taxonomy
from careergraph.extraction import extract_job, extract_resume, stable_id

from conftest import sample


def test_taxonomy_is_consistent():
    assert taxonomy.validate() == []


def test_longest_alias_wins(vocab):
    found = vocab.find("Built pipelines with GitHub Actions and a Node.js service")
    assert "github_actions" in found and "nodejs" in found
    assert "git" not in found          # "GitHub" inside "GitHub Actions" is not counted twice
    assert "javascript" not in found   # ".js" inside "Node.js" is not JavaScript


def test_word_boundaries(vocab):
    found = vocab.find("JavaScript and MySQL")
    assert "java" not in found and "sql" not in found
    assert {"javascript", "mysql"} <= set(found)


def test_resume_extraction(vocab):
    p = extract_resume(sample("resumes", "asha_verma_java_fullstack"), vocab, today=date(2026, 12, 10))
    assert p.name == "Asha Verma"
    assert p.headline == "Java Full Stack Developer"
    assert p.total_years == 3.5  # explicit summary statement wins
    assert {"skills", "experience", "projects", "summary"} <= set(p.sections_found)
    assert len(p.experiences) == 2 and len(p.projects) == 2
    first = p.experiences[0]
    assert first.title == "Software Engineer" and first.company == "FinServe Technologies"
    assert first.start == "2024" and first.end == "Present"
    techs = {t.key: t for t in p.technologies}
    assert {"java", "spring_boot", "mysql", "rabbitmq", "docker", "angular"} <= set(techs)
    assert "project" in techs["mysql"].sources and "experience" in techs["mysql"].sources
    assert "postgresql" not in techs and "kubernetes" not in techs


def test_display_name_override_and_stable_ids(vocab):
    text = sample("resumes", "rahul_mehta_data_ml")
    a = extract_resume(text, vocab, display_name="Candidate A")
    b = extract_resume(text, vocab, display_name="Candidate A")
    assert a.name == "Candidate A" and a.id == b.id
    assert stable_id("cand", "x", "one") != stable_id("cand", "x", "two")


def test_resume_without_sections(vocab):
    text = "I am a developer who loves Python, Docker and PostgreSQL. " * 3
    p = extract_resume(text, vocab)
    keys = {t.key for t in p.technologies}
    assert {"python", "docker", "postgresql"} <= keys
    assert all(t.sources == ["other"] for t in p.technologies)


def test_job_extraction(vocab):
    j = extract_job(sample("jobs", "senior_backend_engineer_nimbus"), vocab)
    assert j.title == "Senior Backend Engineer (Java)"
    assert j.company.startswith("Nimbus Cloud")
    assert j.seniority == "Senior" and j.min_years == 3
    req = {k for r in j.requirements if r.importance == "required" for _, k in r.targets}
    pref = {k for r in j.requirements if r.importance == "preferred" for _, k in r.targets}
    assert {"java", "spring_boot", "postgresql", "kafka", "kubernetes", "aws", "junit"} <= req
    assert {"terraform", "prometheus", "grafana", "github_actions"} <= pref
    assert "git" not in pref  # no phantom Git from "GitHub Actions"


def test_job_or_means_any(vocab):
    j = extract_job(sample("jobs", "platform_engineer_skyforge"), vocab)
    cloud = next(r for r in j.requirements if "AWS or Azure" in r.text)
    assert cloud.mode == "any"


def test_job_without_headers(vocab):
    text = ("Backend Developer at Acme\nWe need someone strong in Java and PostgreSQL. "
            "Kubernetes experience is nice to have.\nYou will build REST APIs every day.")
    j = extract_job(text, vocab)
    imp = {k: r.importance for r in j.requirements for _, k in r.targets}
    assert imp["java"] == "required" and imp["kubernetes"] == "preferred"
