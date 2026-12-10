import pytest

from careergraph import matching, service
from careergraph.parsing import InputError
from careergraph.roadmap import build_roadmap

from conftest import sample


def targets(report):
    return {t.key: t for r in report.requirements for t in r.targets}


def test_tiers_and_paths(asha_backend):
    _, res = asha_backend
    t = targets(res.report)
    assert t["spring_boot"].tier == "direct" and t["spring_boot"].credit == 1.0
    assert "Expense Tracker" in t["spring_boot"].best.detail  # proof via a Project node
    assert t["postgresql"].tier == "transferable" and t["postgresql"].credit == 0.7
    assert "MySQL" in t["postgresql"].best.path and "SIMILAR_TO" in t["postgresql"].best.path
    assert t["kafka"].tier == "transferable" and t["kafka"].best.via == "RabbitMQ"
    assert t["relational_databases"].tier == "inferred"
    assert t["kubernetes"].tier == "missing" and t["aws"].tier == "missing"


def test_graph_beats_keyword_baseline(asha_backend):
    _, res = asha_backend
    r = res.report
    assert r.score > r.keyword_score
    assert 0 <= r.keyword_score <= 100 and 0 <= r.score <= 100
    assert r.met + r.partial + r.gaps == len(r.requirements)


def test_results_persisted_in_graph(asha_backend):
    store, res = asha_backend
    m = store.query("MATCH (:Candidate {id: $c})-[m:MATCHED]->(:JobRole {id: $j}) RETURN m.score AS s",
                    {"c": res.candidate_id, "j": res.job_id})
    assert m[0]["s"] == res.report.score
    gaps = {g["key"]: g for g in store.query(
        "MATCH (:Candidate {id: $c})-[:HAS_GAP]->(g:SkillGap)-[:GAP_IN]->(t) RETURN t.key AS key, g.severity AS sev",
        {"c": res.candidate_id})}
    assert gaps["kubernetes"]["sev"] == "critical"
    assert gaps["kafka"]["sev"] == "upskill"
    assert "spring_boot" not in gaps


def test_implied_tier(store):
    resume = "Jane Roe\nSKILLS\nMySQL, Docker, Kubernetes, Python\n" + "Experienced engineer. " * 5
    job = ("Data Engineer - Acme\nAbout us\nWe build analytics products for retailers.\n"
           "Requirements\n- Strong SQL skills for analytics work\n- Docker containers for local development\n")
    res = service.analyze(store, resume, job)
    t = targets(res.report)
    assert t["sql"].tier == "implied" and t["sql"].credit == 0.9  # MySQL BUILDS_ON SQL
    assert t["docker"].tier == "direct"


def test_any_mode_takes_best_alternative(store):
    resume = "John Doe\nSKILLS\nAzure, Terraform\n" + "Cloud engineer with automation focus. " * 4
    job = ("Cloud Engineer - Acme\nAbout us\nWe run a managed hosting platform.\n"
           "Requirements\n- AWS or Azure cloud platforms\n- Terraform for all infrastructure changes\n")
    res = service.analyze(store, resume, job)
    cloud = next(r for r in res.report.requirements if r.mode == "any")
    assert cloud.status == "met" and cloud.credit >= 0.8
    aws = next(t for t in cloud.targets if t.key == "aws")
    assert aws.tier != "implied"  # Terraform must not imply AWS
    assert not any(t.key == "aws" for _, t in res.report.gap_targets())


def test_what_if(asha_backend):
    _, res = asha_backend
    r = res.report
    assert matching.what_if(r, "kubernetes") > r.score
    assert matching.what_if(r, "spring_boot") == r.score


def test_roadmap_uses_graph_structure(asha_backend):
    store, res = asha_backend
    steps = build_roadmap(store, res.candidate_id, res.job_id, hours_per_week=8)
    names = [s.name for s in steps]
    by = {s.key: s for s in steps}
    assert names.index("Linux") < names.index("Kubernetes")          # missing prerequisite first
    assert by["linux"].is_prerequisite
    assert "Docker" in by["kubernetes"].known_foundations             # known prerequisite acknowledged
    assert "sql" not in by                                            # implied by MySQL, not re-taught
    assert "Observability" in by["prometheus"].also_closes            # skill folded into tech step
    assert "RabbitMQ" in by["kafka"].bridge and by["kafka"].hours < 20
    assert all(s.resources for s in steps if not s.is_prerequisite)
    assert steps[0].week_start == 1 and steps[-1].week_end >= steps[0].week_end


def test_match_all_jobs_and_unlocks(store):
    service.add_candidate(store, sample("resumes", "priya_nair_devops"), source="sample")
    for j in ("platform_engineer_skyforge", "ai_engineer_graphmind", "senior_backend_engineer_nimbus"):
        service.add_job(store, sample("jobs", j), source="sample")
    cid = service.list_candidates(store)[0]["id"]
    reports = service.match_all_jobs(store, cid)
    assert reports[0].job["title"] == "Platform Engineer"
    unlocks = service.skill_unlocks(store, cid)
    assert unlocks and unlocks[0]["impact"] >= unlocks[-1]["impact"]
    assert len(service.match_matrix(store)) == 3


def test_invalid_inputs(store):
    with pytest.raises(InputError):
        service.analyze(store, "too short", sample("jobs", "ai_engineer_graphmind"))
    with pytest.raises(InputError, match="requirements"):
        service.analyze(store, sample("resumes", "rahul_mehta_data_ml"),
                        "We are a friendly company that values teamwork and good coffee. " * 3)


def test_sources_tagged_independently(store):
    """Uploading a resume against a sample job must not turn the sample job into user data."""
    resume = "Jane Roe\nSKILLS\nPython, Docker, AWS, Kubernetes\n" + "Platform engineer. " * 6
    service.analyze(store, resume, sample("jobs", "platform_engineer_skyforge"), source="upload", job_source="sample")
    assert store.delete_uploaded() == 1
    assert len(service.list_jobs(store)) == 1 and service.list_candidates(store) == []
