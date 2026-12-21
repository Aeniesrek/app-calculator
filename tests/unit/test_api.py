"""API のユニットテスト（クラウド不要）。データストアはアダプターのインメモリ実装を使う。"""

import pytest
from fastapi.testclient import TestClient
from hosting_kit.storage import MemoryStore

from app.main import app, store_dep


@pytest.fixture
def client():
    store = MemoryStore()
    app.dependency_overrides[store_dep] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_does_not_need_storage():
    app.dependency_overrides.clear()
    res = TestClient(app).get("/health")
    assert res.status_code == 200 and res.json()["status"] == "ok"


def test_index_and_static(client):
    res = client.get("/")
    assert res.status_code == 200 and "AWS Calculator" in res.text
    assert client.get("/static/app.js").status_code == 200


def test_calculate_and_history_newest_first(client):
    res = client.post("/api/calculate", json={"expression": "1+2"})
    assert res.status_code == 200 and res.json() == {"expression": "1+2", "result": "3"}
    client.post("/api/calculate", json={"expression": "3*3"})
    assert [h["result"] for h in client.get("/api/history").json()] == ["9", "3"]


def test_calculate_error_is_not_recorded(client):
    res = client.post("/api/calculate", json={"expression": "1/0"})
    assert res.status_code == 400 and "0で割る" in res.json()["detail"]
    assert client.get("/api/history").json() == []


class BrokenStore:
    def put(self, *a, **k):
        raise RuntimeError("datastore down")

    def query(self, *a, **k):
        raise RuntimeError("datastore down")


def test_calculate_succeeds_even_if_saving_fails():
    app.dependency_overrides[store_dep] = lambda: BrokenStore()
    try:
        res = TestClient(app).post("/api/calculate", json={"expression": "2*3"})
        assert res.status_code == 200 and res.json()["result"] == "6"
    finally:
        app.dependency_overrides.clear()


def test_history_returns_503_when_storage_is_down():
    app.dependency_overrides[store_dep] = lambda: BrokenStore()
    try:
        assert TestClient(app).get("/api/history").status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_history_limit(client):
    for i in range(5):
        client.post("/api/calculate", json={"expression": f"{i}+0"})
    assert len(client.get("/api/history?limit=2").json()) == 2
    assert len(client.get("/api/history?limit=0").json()) == 1
