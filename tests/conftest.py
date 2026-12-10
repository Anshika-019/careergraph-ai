from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from careergraph import config, service  # noqa: E402
from careergraph.extraction import Vocabulary  # noqa: E402
from careergraph.store import GraphStore  # noqa: E402

SAMPLES = ROOT / "data" / "samples"


def sample(kind: str, name: str) -> str:
    return (SAMPLES / kind / f"{name}.txt").read_text(encoding="utf-8")


@pytest.fixture()
def vocab() -> Vocabulary:
    return Vocabulary.from_taxonomy()


@pytest.fixture()
def store(tmp_path, monkeypatch) -> GraphStore:
    """A fresh store with only the knowledge layer (no sample copy)."""
    monkeypatch.setattr(config, "SAMPLE_STORE", tmp_path / "missing_sample.rl")
    s = GraphStore(tmp_path / "test.rl")
    s.ensure_ready()
    return s


@pytest.fixture()
def asha_backend(store):
    """Asha (Java full stack) analysed against the Senior Backend job."""
    res = service.analyze(store, sample("resumes", "asha_verma_java_fullstack"),
                          sample("jobs", "senior_backend_engineer_nimbus"), source="sample")
    return store, res
