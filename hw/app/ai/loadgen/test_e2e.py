"""Short end-to-end check for loadgen -> fake NGINX -> summarize.

The fake server is bound to loopback and loadgen's test-only port override still
uses the same /v1/count NGINX-shaped target. Each level sends for 1 + 3 seconds;
the measured window is [level_start + 1 s, level_start + 4 s).
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2]
LOADGEN_DIR = APP_DIR / "ai" / "loadgen"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.loadgen import fake_upstream, summarize


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _independent_level(rows: list[dict], warmup: float, measure: float) -> dict:
    """Recompute summary fields directly, without summarize.level_stats()."""
    def epoch_ms(value: str) -> float:
        return summarize.to_ms(value)

    level_start = epoch_ms(rows[0]["level_start"])
    counted = [r for r in rows if level_start + warmup * 1000 <= epoch_ms(r["t_start"])
               < level_start + (warmup + measure) * 1000]
    succeeded = [r for r in counted if r["status"] == 200 and r["error"] is None
                 and r["t_end"] is not None]
    errors = len(counted) - len(succeeded)
    latencies = sorted(epoch_ms(r["t_end"]) - epoch_ms(r["t_start"]) for r in succeeded)
    # nearest rank p95 = xs[ceil(.95 * count) - 1]
    p95 = latencies[(19 * len(latencies) + 19) // 20 - 1] if latencies else None
    error_pct = errors * 100 / len(counted) if counted else 100.0
    return {
        "requests": len(counted),
        "errors": errors,
        "error_rate_pct": round(error_pct, 4),
        "throughput_rps": round(len(succeeded) / measure, 4),
        "p95_ms": round(p95, 3) if p95 is not None else None,
        "pass": bool(counted) and p95 is not None and p95 <= 1000 and error_pct < 1,
    }


def test_loadgen_two_levels_match_independent_summary(tmp_path: Path) -> None:
    port = _free_loopback_port()
    server = fake_upstream.FakeNGINX(
        ("127.0.0.1", port), latency_ms=8, error_rate=0,
        upstreams=("127.0.0.1:8101", "127.0.0.1:8201"), seed=75,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        hidden = tmp_path / "hidden"
        hidden.mkdir()
        (hidden / "manifest.csv").write_text("id,sha256\nitem-a,\nitem-b,\n", encoding="utf-8")
        (hidden / "item-a.jpg").write_bytes(b"fake image a")
        (hidden / "item-b.jpg").write_bytes(b"fake image b")
        raw_path = tmp_path / "loadgen_raw.jsonl"
        summary_path = tmp_path / "summary.json"

        env = os.environ.copy()
        env["HW_LOADGEN_FAKE_NGINX_PORT"] = str(port)
        run = subprocess.run(
            [sys.executable, str(LOADGEN_DIR / "loadgen.py"), "--config", "c1",
             "--levels", "1,2", "--warmup", "1", "--measure", "3", "--pause", "0",
             "--procs", "2", "--timeout", "2", "--hidden", str(hidden), "--out", str(raw_path)],
            cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=15,
        )
        assert run.returncode == 0, f"loadgen failed:\n{run.stdout}\n{run.stderr}"

        rows = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines()]
        assert rows
        required = {"tag", "config", "n", "run", "user", "item_id", "level_start", "t_start",
                    "t_first", "t_end", "status", "error", "request_id", "x_upstream"}
        assert all(set(row) == required for row in rows)
        assert all(row["config"] == "c1" and row["status"] == 200 and row["error"] is None for row in rows)
        assert all(row["request_id"] and len(row["request_id"]) == 32 for row in rows)
        assert all(row["x_upstream"] in {"127.0.0.1:8101", "127.0.0.1:8201"} for row in rows)

        summarize_run = subprocess.run(
            [sys.executable, str(LOADGEN_DIR / "summarize.py"), "--raw", str(raw_path),
             "--out", str(summary_path), "--warmup", "1", "--measure", "3"],
            cwd=APP_DIR, capture_output=True, text=True, timeout=5,
        )
        assert summarize_run.returncode == 0, f"summarize failed:\n{summarize_run.stdout}\n{summarize_run.stderr}"
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        assert summary["slo"] == {"p95_ms": 1000.0, "error_rate_pct_lt": 1}
        assert [level["n"] for level in summary["c1"]["levels"]] == [1, 2]
        assert all(level["run"] == 1 for level in summary["c1"]["levels"])

        for level in summary["c1"]["levels"]:
            level_rows = [r for r in rows if r["n"] == level["n"]]
            expected = _independent_level(level_rows, warmup=1, measure=3)
            for key, value in expected.items():
                assert level[key] == value, f"N={level['n']} field {key}: {level[key]} != {value}"
        expected_capacity = max((level["n"] for level in summary["c1"]["levels"]
                                if level["run"] == 1 and level["pass"]), default=0)
        assert summary["c1"]["capacity"] == expected_capacity
        assert summary["c2"] == {"capacity": 0, "levels": []}
        assert summary["c3"] == {"capacity": 0, "levels": []}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
