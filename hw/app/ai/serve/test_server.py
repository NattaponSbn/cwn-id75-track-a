"""Tests for ai/serve/server.py using FAKE_MODEL=1 (no GPU needed)."""
import importlib
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
KEY = "k"
AUTH = {"Authorization": f"Bearer {KEY}"}


def load(monkeypatch, **env):
    monkeypatch.setenv("FAKE_MODEL", "1")
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setenv("CONF_THRESHOLD", "0.30")
    monkeypatch.setenv("SERVER_ID", "t1")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import server
    return importlib.reload(server)


def jpeg(seed=0, w=320, h=240):
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


@pytest.fixture
def micro(monkeypatch):
    from fastapi.testclient import TestClient
    mod = load(monkeypatch, MODE="micro", MAX_BATCH="32", MAX_WAIT_MS="200")
    with TestClient(mod.app) as c:
        yield mod, c


@pytest.fixture
def single(monkeypatch):
    from fastapi.testclient import TestClient
    mod = load(monkeypatch, MODE="single")
    with TestClient(mod.app) as c:
        yield mod, c


def post(c, data, headers=AUTH):
    return c.post("/v1/count", files={"file": ("a.jpg", data, "image/jpeg")}, headers=headers)


def test_auth(micro):
    _, c = micro
    assert post(c, jpeg(), headers={}).status_code == 401
    assert post(c, jpeg(), headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert post(c, b"junk", headers={"Authorization": "Basic k"}).status_code == 401


def test_bad_image(micro):
    _, c = micro
    assert post(c, b"not an image").status_code == 400
    assert post(c, b"").status_code == 400


def test_health(micro):
    _, c = micro
    r = c.get("/health")
    assert r.status_code == 200
    j = r.json()
    for k in ("status", "server", "mode", "max_batch", "model", "conf_threshold"):
        assert k in j
    assert j["mode"] == "micro" and j["conf_threshold"] == 0.30


def test_count_contract(micro):
    _, c = micro
    seen = 0
    for s in range(12):
        r = post(c, jpeg(s))
        assert r.status_code == 200
        j = r.json()
        assert j["server"] == "t1"
        raw = j["raw"]
        assert raw["conf_threshold"] == 0.30 and raw["imgsz"] == 640
        exp = {"cola": 0, "fanta": 0, "sprite": 0}
        key = {"coca-cola": "cola", "fanta": "fanta", "sprite": "sprite"}
        for b in raw["boxes"]:
            seen += 1
            assert b["cls"] in key
            assert b["conf"] >= 0.10
            assert round(b["conf"], 4) == b["conf"]
            x1, y1, x2, y2 = b["xyxy"]
            assert 0 <= x1 < x2 <= 320 and 0 <= y1 < y2 <= 240
            if b["conf"] >= 0.30:
                exp[key[b["cls"]]] += 1
        assert j["answer"] == exp
    assert seen > 0


def test_micro_batches(micro):
    mod, c = micro
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda s: post(c, jpeg(s)), range(8)))
    assert all(r.status_code == 200 for r in rs)
    sizes = mod.worker.model.batch_sizes
    assert sum(sizes) == 8
    assert max(sizes) >= 2


def test_single_batch_one(single):
    mod, c = single
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda s: post(c, jpeg(s)), range(8)))
    assert all(r.status_code == 200 for r in rs)
    assert mod.worker.model.batch_sizes == [1] * 8
    assert c.get("/health").json()["max_batch"] == 1
