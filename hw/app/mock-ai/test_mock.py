import time

import pytest
from fastapi.testclient import TestClient

import app as mock_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "k")
    monkeypatch.setenv("MOCK_DELAY_MS", "0")
    monkeypatch.setenv("SERVER_ID", "mock-test")
    return TestClient(mock_app.app)


def count(client, filename, *, key="k", attempt=None):
    headers = {}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    if attempt is not None:
        headers["X-Attempt"] = str(attempt)
    return client.post(
        "/v1/count",
        headers=headers,
        files={"file": (filename, b"fake image", "image/jpeg")},
    )


def assert_result(response, expected):
    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"] == expected
    assert payload["server"] == "mock-test"
    raw = payload["raw"]
    assert raw["conf_threshold"] == 0.25
    assert raw["imgsz"] == 640
    boxes = raw["boxes"]
    assert len(boxes) == sum(expected.values())
    expected_by_class = {
        "coca-cola": expected["cola"],
        "fanta": expected["fanta"],
        "sprite": expected["sprite"],
    }
    for cls, n in expected_by_class.items():
        matching = [box for box in boxes if box["cls"] == cls and box["conf"] >= 0.25]
        assert len(matching) == n
    assert {box["cls"] for box in boxes} <= set(expected_by_class)
    for box in boxes:
        assert 0.30 <= box["conf"] <= 0.99
        assert round(box["conf"], 4) == box["conf"]
        x1, y1, x2, y2 = box["xyxy"]
        assert all(isinstance(v, int) for v in box["xyxy"])
        assert 0 <= x1 < x2 < 1920
        assert 0 <= y1 < y2 < 1080


def test_health_identifies_server(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "server": "mock-test"}


@pytest.mark.parametrize("filename", ["a9_f7_s5.jpg", "a9_f7_s5_a.jpg"])
def test_filename_counts_and_synthetic_boxes(client, filename):
    response = count(client, filename)
    assert_result(response, {"cola": 9, "fanta": 7, "sprite": 5})


@pytest.mark.parametrize("filename", ["cooler.jpg", "a1000_f1_s1.jpg"])
def test_invalid_or_out_of_range_filename_uses_defaults(client, filename):
    assert_result(count(client, filename), {"cola": 8, "fanta": 8, "sprite": 8})


@pytest.mark.parametrize("attempt", [1, 2, 3, 4, "bad"])
def test_poison_always_fails(client, attempt):
    assert count(client, f"a1_f2_s3_poison.jpg", attempt=attempt).status_code == 500


@pytest.mark.parametrize("attempt,expected_status", [(1, 500), (2, 500), (3, 200)])
def test_fail2_uses_attempt_header(client, attempt, expected_status):
    response = count(client, "a1_f2_s3_fail2.jpg", attempt=attempt)
    assert response.status_code == expected_status
    if expected_status == 200:
        assert_result(response, {"cola": 1, "fanta": 2, "sprite": 3})


@pytest.mark.parametrize("key", [None, "wrong", ""])
def test_missing_or_wrong_bearer_key_is_rejected(client, key):
    assert count(client, "a9_f7_s5.jpg", key=key).status_code == 401


def test_configured_mock_delay_is_applied(client, monkeypatch):
    monkeypatch.setenv("MOCK_DELAY_MS", "80")
    started = time.perf_counter()
    response = count(client, "a1_f1_s1.jpg")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert elapsed >= 0.07

