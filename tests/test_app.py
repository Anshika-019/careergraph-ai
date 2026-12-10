"""Headless UI smoke test using Streamlit's official AppTest harness."""
import pytest

from careergraph import config

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    # Point the app at a throwaway working store copied from the committed sample.
    monkeypatch.setattr(config, "WORK_STORE", tmp_path / "app.rl")
    at = AppTest.from_file(str(config.PROJECT_ROOT / "app.py"), default_timeout=60)
    return at


def test_analyze_page_runs_end_to_end(app):
    app.run()
    assert not app.exception
    app.button[0].click().run()   # "Build graph & analyze match" with sample inputs
    assert not app.exception
    labels = [m.label for m in app.metric]
    assert "Graph match score" in labels and "Keyword-only score" in labels
    assert any("Connected context changed the answer" in i.value for i in app.info)
