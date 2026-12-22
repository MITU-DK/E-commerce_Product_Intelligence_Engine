import logging
import subprocess
import sys
import textwrap

from fastapi.testclient import TestClient

from main import app
from services.catalog import qdrant_store as store


def test_logs_carry_the_request_id_filter():
    from services.infra.telemetry import RequestIdFilter
    assert any(isinstance(f, RequestIdFilter) for h in logging.getLogger().handlers for f in h.filters)


def test_readiness_reports_missing_catalog(monkeypatch):
    class Empty:
        def get_aliases(self):
            from types import SimpleNamespace
            return SimpleNamespace(aliases=[])
    monkeypatch.setattr(store, "database", lambda: Empty())
    with TestClient(app) as client:
        response = client.get("/ready")
    assert response.status_code == 503 and "No catalog" in response.json()["detail"]


def test_readiness_when_vector_database_is_down(monkeypatch):
    def broken():
        raise ConnectionError("down")
    monkeypatch.setattr(store, "database", broken)
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 503


def test_request_id_header_round_trip():
    with TestClient(app) as client:
        sent = "abcd1234-trace"
        assert client.post("/compare", json={"products": []}, headers={"X-Request-Id": sent}).headers["X-Request-Id"] == sent
        assert "X-Request-Id" not in client.post("/compare", json={"products": []}).headers


def test_metrics_merge_across_worker_processes(tmp_path):
    """Each process writes its own counts. The scrape must add them up, not report one worker."""
    script = textwrap.dedent("""
        import sys
        from services.infra.telemetry import LATENCY
        LATENCY.labels("/search", "200").observe(0.1)
    """)
    env = {"PROMETHEUS_MULTIPROC_DIR": str(tmp_path), "PATH": "", "PYTHONPATH": "."}
    for _ in range(3):
        subprocess.run([sys.executable, "-c", script], check=True, env=env)
    merged = subprocess.run([sys.executable, "-c", textwrap.dedent("""
        from prometheus_client import generate_latest
        from services.infra.telemetry import registry
        print(generate_latest(registry()).decode())
    """)], check=True, env=env, capture_output=True, text=True).stdout
    line = next(x for x in merged.splitlines() if x.startswith("facet_request_seconds_count"))
    assert line.endswith(" 3.0")


def test_repeated_llm_questions_are_answered_from_the_cache(monkeypatch):
    from types import SimpleNamespace
    from services.infra import llm_service
    from services.infra import search_metrics
    calls = []

    class Client:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs["messages"][1]["content"])
                    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"brand": "hp"}'))])

    shared = {}
    monkeypatch.setattr(llm_service, "_client", Client)
    monkeypatch.setattr(search_metrics, "read", shared.get)
    monkeypatch.setattr(search_metrics, "save", lambda key, value: shared.__setitem__(key, value))
    def ask(text):
        return llm_service._complete_json("system", text, temperature=0, max_tokens=50)

    first = ask("hp laptops")
    second = ask("hp laptops")
    ask("dell laptops")
    assert first == second and first["brand"] == "hp"
    assert calls == ["hp laptops", "dell laptops"]


def test_failed_llm_calls_are_not_cached(monkeypatch):
    from services.infra import llm_service
    from services.infra import search_metrics
    saved = []

    class Client:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(**kwargs):
                    raise TimeoutError("slow")

    monkeypatch.setattr(llm_service, "_client", Client)
    monkeypatch.setattr(search_metrics, "read", lambda key: None)
    monkeypatch.setattr(search_metrics, "save", lambda key, value: saved.append(key))
    products = [{"name": name, "price": 1.0, "specs": {}} for name in ("A", "B")]
    assert llm_service.generate_comparison_summary(products)["source"] == "catalog"
    assert saved == []
