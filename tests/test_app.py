import sqlite3
import math

import pytest
from fastapi.testclient import TestClient

from app import database, model
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize("x1,x2", [(20, 35), (10, 20), (30, 50), (15.5, 25.7)])
def test_valid_calculation(client, x1, x2):
    response = client.post("/api/calculate", json={"x1": x1, "x2": x2})
    assert response.status_code == 200
    result = response.json()
    expected = model.load_model().predict([[x1, x2]])[0]
    assert result["y"] == pytest.approx(expected)
    assert result["warnings"] == []
    assert result["is_out_of_range"] is False
    assert client.get("/api/history").json()[0]["id"] == result["id"]


@pytest.mark.parametrize("x1,x2,fields", [(9, 35, ["X1"]), (20, 51, ["X2"]), (31, 19, ["X1", "X2"])])
def test_out_of_range(client, x1, x2, fields):
    response = client.post("/api/calculate", json={"x1": x1, "x2": x2})
    assert response.status_code == 200
    result = response.json()
    assert result["is_out_of_range"] is True
    assert len(result["warnings"]) == len(fields) + 1
    assert all(any(name in warning for warning in result["warnings"]) for name in fields)
    assert "Точность результата не гарантируется." in result["warnings"]
    assert client.get("/api/history").json()[0]["is_out_of_range"] is True


@pytest.mark.parametrize("payload", [
    {}, {"x1": 20}, {"x1": "", "x2": 35}, {"x1": "abc", "x2": 35},
    {"x1": "NaN", "x2": 35}, {"x1": 20, "x2": "Infinity"},
    {"x1": "-Inf", "x2": 35}, {"x1": None, "x2": 35},
    {"x1": True, "x2": 35}, {"x1": 20, "x2": []},
])
def test_invalid_input(client, payload):
    response = client.post("/api/calculate", json=payload)
    assert response.status_code == 422
    assert client.get("/api/history").json() == []


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_json(client, value):
    response = client.post("/api/calculate", content=f'{{"x1":{value},"x2":35}}', headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert client.get("/api/history").json() == []


def test_persistence(client):
    result = client.post("/api/calculate", json={"x1": 20, "x2": 35}).json()
    with TestClient(app) as new_client:
        history = new_client.get("/api/history").json()
    assert history[0] == {key: value for key, value in result.items() if key != "warnings"}
    with sqlite3.connect(database.DB_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM calculations").fetchone()[0] == 1


def test_model_error(client, monkeypatch):
    def fail():
        raise RuntimeError("Model error")

    monkeypatch.setattr(model, "load_model", fail)
    assert client.post("/api/calculate", json={"x1": 20, "x2": 35}).status_code == 500
    assert client.get("/api/history").json() == []


def test_non_finite_prediction(client, monkeypatch):
    class BadModel:
        def predict(self, inputs):
            return [float("nan")]

    monkeypatch.setattr(model, "load_model", lambda: BadModel())
    assert client.post("/api/calculate", json={"x1": 20, "x2": 35}).status_code == 500
    assert client.get("/api/history").json() == []


def test_database_error(client, monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "missing" / "test.db")
    assert client.post("/api/calculate", json={"x1": 20, "x2": 35}).status_code == 500
    assert client.get("/api/history").status_code == 500
    assert client.delete("/api/history").status_code == 500


def test_history_limit(client):
    for i in range(22):
        database.save_calculation(20, 35, i, False)
    history = client.get("/api/history").json()
    assert len(history) == 20
    assert history[0]["y"] == 21
    assert history[-1]["y"] == 2
    with sqlite3.connect(database.DB_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM calculations").fetchone()[0] == 22


def test_clear_history_removes_all_rows_and_allows_new_calculations(client):
    for i in range(25):
        database.save_calculation(20, 35, i, False)
    assert len(client.get("/api/history").json()) == 20
    response = client.delete("/api/history")
    assert response.status_code == 200
    assert response.json() == {"deleted": 25}
    with sqlite3.connect(database.DB_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM calculations").fetchone()[0] == 0
    with TestClient(app) as new_client:
        assert new_client.get("/api/history").json() == []
        result = new_client.post("/api/calculate", json={"x1": 20, "x2": 35})
        assert result.status_code == 200
        assert len(new_client.get("/api/history").json()) == 1


def test_clear_empty_history_is_idempotent(client):
    for _ in range(2):
        response = client.delete("/api/history")
        assert response.status_code == 200
        assert response.json() == {"deleted": 0}
    assert client.get("/api/history").json() == []


def test_frontend(client):
    assert client.get("/").status_code == 200
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/script.js").status_code == 200


@pytest.mark.parametrize("value,expected", [
    ("20,5", 20.5), ("  2.05e1  ", 20.5), ("+20.5", 20.5),
    ("20,", 20), (".5", .5), (",5", .5),
])
def test_decimal_formats(client, value, expected):
    response = client.post("/api/calculate", json={"x1": value, "x2": 35})
    assert response.status_code == 200
    assert response.json()["x1"] == expected


@pytest.mark.parametrize("value", [
    "   ", "0x14", "2_0", "20,5.1", "20 5", "1,234,567",
    "2e", "++20", {}, "0" * 65, "1e309", False,
])
def test_invalid_number_formats(client, value):
    response = client.post("/api/calculate", json={"x1": value, "x2": 35})
    assert response.status_code == 422
    assert "x1" in response.json()["fields"]
    assert client.get("/api/history").json() == []


def test_missing_values_have_field_errors(client):
    response = client.post("/api/calculate", json={})
    assert response.status_code == 422
    assert set(response.json()["fields"]) == {"x1", "x2"}


def test_extra_fields_are_rejected(client):
    response = client.post("/api/calculate", json={"x1": 20, "x2": 35, "x3": 10})
    assert response.status_code == 422
    assert client.get("/api/history").json() == []


def test_extreme_values_do_not_create_server_error(client):
    response = client.post("/api/calculate", json={"x1": 1e308, "x2": 1e308})
    assert response.status_code == 422
    assert set(response.json()["fields"]) == {"x1", "x2"}
    assert client.get("/api/history").json() == []


def test_arithmetic_overflow_is_reported_as_input_error(client, monkeypatch):
    class OverflowingModel:
        def predict(self, inputs):
            import numpy as np
            return np.multiply(inputs[0], np.finfo(float).max)

    original_model = model.load_model()
    monkeypatch.setattr(model, "load_model", lambda: OverflowingModel())
    response = client.post("/api/calculate", json={"x1": 20, "x2": 35})
    assert response.status_code == 422
    assert "слишком велики" in response.json()["detail"]
    assert client.get("/api/history").json() == []
    monkeypatch.setattr(model, "load_model", lambda: original_model)
    assert client.post("/api/calculate", json={"x1": 20, "x2": 35}).status_code == 200


@pytest.mark.parametrize("field", ["x1", "x2"])
@pytest.mark.parametrize("value", [-1_000_000, 1_000_000, 0, -999_999.99, 999_999.99, "-1e6", "1000000,0"])
def test_input_limits_are_inclusive(client, field, value):
    payload = {"x1": 20, "x2": 35, field: value}
    response = client.post("/api/calculate", json=payload)
    assert response.status_code == 200
    assert response.json()[field] == float(str(value).replace(",", "."))
    assert response.json()["is_out_of_range"] is True
    assert len(client.get("/api/history").json()) == 1


@pytest.mark.parametrize("field", ["x1", "x2"])
@pytest.mark.parametrize("value", [
    -1_000_001, 1_000_001, "-1000000,01", "1000000,01", "1.000001e6",
    math.nextafter(-1_000_000, -math.inf), math.nextafter(1_000_000, math.inf),
])
def test_values_outside_input_limits_are_rejected(client, field, value):
    payload = {"x1": 20, "x2": 35, field: value}
    response = client.post("/api/calculate", json=payload)
    assert response.status_code == 422
    assert set(response.json()["fields"]) == {field}
    assert "от -1 000 000 до 1 000 000" in response.json()["fields"][field]
    assert client.get("/api/history").json() == []
