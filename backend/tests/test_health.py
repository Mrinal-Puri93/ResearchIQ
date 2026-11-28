from fastapi.testclient import TestClient


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "ResearchIQ"
    assert payload["health"] == "/api/v1/health"


def test_health_endpoint_connected(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"]["connected"] is True
    assert payload["app_name"] == "ResearchIQ"
    readiness = payload["readiness"]
    assert "embedding_model" in readiness
    assert "reranker_model" in readiness
    assert "qdrant_mode" in readiness
    assert "neo4j_mode" in readiness


def test_dashboard_summary_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/dashboard/summary")
    assert response.status_code == 200
    payload = response.json()
    assert payload["database_connected"] is True
    assert payload["total_papers"] == 0
    assert payload["processed_papers"] == 0
    assert payload["indexed_papers"] == 0
    assert payload["indexed_chunks"] == 0
    assert payload["total_agent_runs"] == 0
    assert payload["recent_uploads"] == []
    assert payload["recent_queries"] == []
    assert len(payload["activity_series"]) == 7
    assert {"date", "uploads", "queries"} <= set(payload["activity_series"][0].keys())
