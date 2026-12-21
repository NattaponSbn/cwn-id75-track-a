"""Integration tests for the local rehearsal mode of dashboard/server.py.

Run with: python -m pytest -q dashboard/test_server.py
The fixture uses only temporary files, a loopback HTTP port, and --fake-gpu.
"""
from __future__ import annotations

import csv
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest


APP = Path(__file__).resolve().parents[1]
SERVER = APP / "dashboard" / "server.py"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def dashboard(tmp_path: Path):
    root = tmp_path / "root"
    train_dir = root / "hw" / "results" / "train"
    quality_dir = root / "hw" / "results" / "quality"
    train_dir.mkdir(parents=True)
    quality_dir.mkdir(parents=True)
    (root / "hw" / "PHASE").write_text("train\n", encoding="utf-8")
    _write_csv(train_dir / "train-log.csv", ["step", "epoch", "train_loss", "lr", "gpu_mem_mb", "ts_utc"], [
        {"step": 1, "epoch": 1, "train_loss": 1.25, "lr": 0.01, "gpu_mem_mb": 1000, "ts_utc": "2026-12-21T00:00:00Z"},
    ])
    _write_csv(train_dir / "val-log.csv", ["epoch", "step", "val_loss", "val_metric", "ts_utc"], [
        {"epoch": 3, "step": 1, "val_loss": 0.75, "val_metric": 0.61, "ts_utc": "2026-12-21T00:00:01Z"},
    ])
    _write_csv(root / "hidden_eval_manifest.csv", ["id", "image"], [{"id": "sample-1", "image": "unused.jpg"}])
    (quality_dir / "manifest.csv").write_text("id,image\nsample-1,unused.jpg\n", encoding="utf-8")
    for filename in ("baseline_predictions.jsonl", "predictions.jsonl"):
        row = {
            "id": "sample-1", "raw": {"boxes": [], "conf_threshold": 0.25},
            "answer": {"cola": 0, "fanta": 0, "sprite": 0},
            "error": None, "x_upstream": "127.0.0.1:8101", "status": "200",
        }
        (quality_dir / filename).write_text(json.dumps(row) + "\n", encoding="utf-8")

    port = _free_port()
    vast_image = tmp_path / "missing-vast.jpg"
    command = [sys.executable, str(SERVER), "--root", str(root), "--fake-gpu",
               "--listen", str(port), "--vast-image", str(vast_image)]
    proc = subprocess.Popen(command, cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate()
            pytest.fail(f"dashboard exited during startup (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=0.2) as response:
                if response.status == 200:
                    break
        except (OSError, urllib.error.URLError):
            time.sleep(0.05)
    else:
        proc.terminate()
        pytest.fail("dashboard did not become ready")
    try:
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


def _get_json(base: str, path: str) -> dict:
    with urllib.request.urlopen(base + path, timeout=2) as response:
        assert response.status == 200
        return json.load(response)


def test_dashboard_endpoints_match_page_fields(dashboard: str) -> None:
    gpu = _get_json(dashboard, "/api/gpu")
    assert isinstance(gpu.get("gpus"), list) and len(gpu["gpus"]) == 2
    assert {"index", "uuid", "utilization", "memory_used", "memory_total"} <= gpu["gpus"][0].keys()

    train = _get_json(dashboard, "/api/train")
    assert isinstance(train.get("train"), list) and isinstance(train.get("val"), list)
    assert {"step", "train_loss"} <= train["train"][0].keys()
    assert {"step", "val_loss", "val_metric"} <= train["val"][0].keys()

    evaluation = _get_json(dashboard, "/api/eval")
    assert evaluation["total"] == 1
    for name in ("baseline", "trained"):
        result = evaluation[name]
        assert {"done", "errors", "per_upstream"} <= result.keys()
        assert result["done"] == 1

    meta = _get_json(dashboard, "/api/meta")
    assert {"utc", "nonce", "phase", "commit", "evidence_sha"} <= meta.keys()
    assert meta["phase"] == "train"


def test_missing_vast_image_is_404(dashboard: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(dashboard + "/vast.jpg", timeout=2)
    assert caught.value.code == 404


@pytest.mark.parametrize("remote", [
    "host;touch /tmp/injected", "host|id", "host$HOME", "host`id`", "host name",
    "user;id@example.com", "-oProxyCommand=evil",
])
def test_remote_shell_metacharacters_rejected(remote: str) -> None:
    result = subprocess.run(
        [sys.executable, str(SERVER), "--remote", remote, "--listen", "18765"],
        cwd=APP, capture_output=True, text=True, timeout=3,
    )
    assert result.returncode != 0
    assert "--remote must look like" in result.stderr or "expected one argument" in result.stderr

