import relate
import pytest

from careergraph import config, service
from careergraph.store import GraphStore, ReadOnlyQueryError, StoreBusyError

from conftest import sample


def test_knowledge_layer_seeded(store):
    s = store.stats()
    labels = {r["label"]: r["count"] for r in s["labels"]}
    assert labels["Technology"] >= 40 and labels["Skill"] >= 20 and labels["LearningResource"] >= 40
    rels = {r["type"] for r in s["relationship_types"]}
    assert {"DEMONSTRATES", "SIMILAR_TO", "BUILDS_ON", "TEACHES"} <= rels


def test_seeding_is_idempotent(store):
    before = store.stats()
    store.seed_knowledge()
    after = store.stats()
    assert (before["nodes"], before["relationships"]) == (after["nodes"], after["relationships"])


def test_graph_persists_across_connections(store):
    service.add_candidate(store, sample("resumes", "asha_verma_java_fullstack"))
    # brand new raw Relate connection to the same file
    conn = relate.connect(str(store.path))
    n = conn.execute("MATCH (c:Candidate {name: 'Asha Verma'})-[:KNOWS]->(t) RETURN count(t) AS n").single().n
    conn.close()
    assert n >= 10


def test_reingest_replaces_subgraph(store):
    text = sample("resumes", "asha_verma_java_fullstack")
    service.add_candidate(store, text)
    first = store.stats()["relationships"]
    service.add_candidate(store, text)
    assert store.stats()["relationships"] == first
    assert store.query("MATCH (c:Candidate) RETURN count(c) AS n")[0]["n"] == 1


def test_console_is_read_only(store):
    rows, graph = store.run_readonly("MATCH (t:Technology {key: 'docker'}) RETURN t")
    assert len(rows) == 1 and len(graph.nodes) == 1
    for q in ("CREATE (:X)", "MATCH (n) DETACH DELETE n", "MATCH (t:Technology) SET t.name = 'x'"):
        with pytest.raises(ReadOnlyQueryError):
            store.run_readonly(q)
    assert store.query("MATCH (t:Technology {key: 'docker'}) RETURN t.name AS n")[0]["n"] == "Docker"


def test_transaction_rolls_back(store):
    with pytest.raises(RuntimeError):
        with store.transaction() as conn:
            conn.execute("CREATE (:Temp {v: 1})")
            raise RuntimeError("boom")
    assert store.query("MATCH (t:Temp) RETURN count(t) AS n")[0]["n"] == 0


def test_busy_store_gives_friendly_error(store):
    holder = relate.connect(str(store.path))
    try:
        with pytest.raises(StoreBusyError):
            with store.connect():
                pass
    finally:
        holder.close()


def test_ensure_ready_copies_sample_and_factory_reset(tmp_path, monkeypatch):
    sample_store = GraphStore(tmp_path / "sample.rl")
    sample_store.init_schema()
    sample_store.seed_knowledge()
    service.add_candidate(sample_store, sample("resumes", "rahul_mehta_data_ml"), source="sample")
    monkeypatch.setattr(config, "SAMPLE_STORE", sample_store.path)

    work = GraphStore(tmp_path / "work" / "w.rl")
    work.ensure_ready()
    assert len(service.list_candidates(work)) == 1
    service.add_candidate(work, sample("resumes", "priya_nair_devops"), source="upload")
    assert len(service.list_candidates(work)) == 2
    assert work.delete_uploaded() == 1
    assert [c["name"] for c in service.list_candidates(work)] == ["Rahul Mehta"]
    service.add_candidate(work, sample("resumes", "priya_nair_devops"), source="upload")
    work.factory_reset()
    assert [c["name"] for c in service.list_candidates(work)] == ["Rahul Mehta"]


def test_directory_store_mode(tmp_path, monkeypatch):
    """CAREERGRAPH_STORE may point at a folder: Relate's directory (WAL + Parquet) mode."""
    monkeypatch.setattr(config, "SAMPLE_STORE", tmp_path / "missing.rl")
    store = GraphStore(tmp_path / "dirstore")
    store.ensure_ready()
    assert store.path.is_dir()
    s = store.stats()
    assert s["mode"].startswith("directory") and s["file_bytes"] > 0
    assert len(service.list_candidates(store)) == 3 and len(service.list_jobs(store)) == 4
    store.factory_reset()
    assert len(service.list_candidates(store)) == 3
