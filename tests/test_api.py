from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend import api
from backend.api import app


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_health(client: TestClient):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_list_entities(client: TestClient):
    resp = client.get("/api/entities")
    assert resp.status_code == 200
    entities = resp.json()
    assert isinstance(entities, list)
    if entities:
        e = entities[0]
        assert "entity_id" in e
        assert "name" in e
        assert "sanctioned" in e
        assert "risk_level" in e
        assert "risk_count" in e


def test_summary(client: TestClient):
    resp = client.get("/api/summary")
    assert resp.status_code == 200
    d = resp.json()
    assert "total_entities" in d
    assert "sanctioned_count" in d
    assert "countries" in d
    assert "risk_categories" in d


def test_network(client: TestClient):
    resp = client.get("/api/network")
    assert resp.status_code == 200
    d = resp.json()
    assert "nodes" in d
    assert "edges" in d
    assert isinstance(d["nodes"], list)
    assert isinstance(d["edges"], list)


def test_risk_matrix(client: TestClient):
    resp = client.get("/api/risk-matrix")
    assert resp.status_code == 200
    d = resp.json()
    assert "entities" in d
    assert "categories" in d
    assert isinstance(d["categories"], list)


def test_entity_not_found(client: TestClient):
    resp = client.get("/api/entities/nonexistent-id-12345")
    assert resp.status_code == 404


def test_tenants(client: TestClient):
    resp = client.get("/api/tenants")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_upload_invalid_type(client: TestClient):
    resp = client.post("/api/upload", files={"file": ("test.json", b'{}', "application/json")})
    assert resp.status_code == 400
    assert "csv" in resp.json()["detail"].lower() or "xlsx" in resp.json()["detail"].lower()


def test_upload_too_large(client: TestClient):
    big = b"x" * (6 * 1024 * 1024)
    resp = client.post("/api/upload", files={"file": ("test.csv", big, "text/csv")})
    assert resp.status_code == 400
    assert "large" in resp.json()["detail"].lower()


def test_upload_csv_accepted(client: TestClient):
    csv_content = b"name,address,country\nLukoil,Moscow,RUS\n"
    resp = client.post("/api/upload", files={"file": ("test.csv", csv_content, "text/csv")})
    assert resp.status_code == 200
    data = resp.json()
    assert "tenant_id" in data
    assert data["status"] == "started"
    assert data["entity_count"] == 1


def test_upload_missing_columns(client: TestClient):
    csv_content = b"name,address\nLukoil,Moscow\n"
    resp = client.post("/api/upload", files={"file": ("bad.csv", csv_content, "text/csv")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "validation_error"
    assert data["entity_count"] == 0
    assert len(data["warnings"]) > 0


def test_upload_empty_rows(client: TestClient):
    csv_content = b"name,address,country\n,,\n,,RUS\n"
    resp = client.post("/api/upload", files={"file": ("empty.csv", csv_content, "text/csv")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "validation_error"
    assert data["entity_count"] == 0


def test_upload_status_not_found(client: TestClient):
    resp = client.get("/api/upload/status/nonexistent-tenant-xyz")
    assert resp.status_code == 404


def test_upload_tenant_id_has_timestamp(client: TestClient):
    csv_content = b"name,address,country\nLukoil,Moscow,RUS\n"
    resp = client.post("/api/upload", files={"file": ("test.csv", csv_content, "text/csv")})
    data = resp.json()
    import re
    assert re.match(r"^test_\d{8}_\d{6}$", data["tenant_id"]), f"Unexpected tenant_id format: {data['tenant_id']}"


def test_tenant_id_validation(client: TestClient):
    resp = client.get("/api/entities?tenant_id=../../../etc/passwd")
    assert resp.status_code == 400
    assert "Invalid tenant_id" in resp.json()["detail"]


def test_pipeline_errors_endpoint(client: TestClient):
    resp = client.get("/api/pipeline/errors?tenant_id=nonexistent")
    assert resp.status_code == 200
    data = resp.json()
    assert "errors" in data
    assert "total" in data
    assert isinstance(data["errors"], list)
    assert data["total"] == 0


def test_pipeline_errors_scoped_to_tenant(client: TestClient):
    """Errors from one tenant must not appear in another tenant's response.
    Tested via DB-level tests (test_entity_errors_tenant_isolated).
    This test verifies the API endpoint returns empty for clean tenants."""
    resp_a = client.get("/api/pipeline/errors?tenant_id=err_isolated_a")
    resp_b = client.get("/api/pipeline/errors?tenant_id=err_isolated_b")
    assert resp_a.status_code == 200
    assert resp_b.status_code == 200
    assert resp_a.json()["total"] == 0
    assert resp_b.json()["total"] == 0


def test_cors_headers(client: TestClient):
    resp = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
