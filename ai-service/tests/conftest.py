import pytest


@pytest.fixture(autouse=True)
def isolated_metrics(tmp_path, monkeypatch):
    monkeypatch.setattr("config.CATALOG_MODE", "file")
    monkeypatch.setattr("config.CATALOG_DATABASE_URL", "")
    monkeypatch.setenv("SEARCH_METRICS_PATH", str(tmp_path / "metrics.sqlite3"))
