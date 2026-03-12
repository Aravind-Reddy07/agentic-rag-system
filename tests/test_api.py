from fastapi.testclient import TestClient

from backend.api.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_query_empty():
    response = client.post("/api/query", json={"question": ""})
    assert response.status_code == 422


def test_upload_no_file():
    response = client.post("/api/upload")
    assert response.status_code == 422
