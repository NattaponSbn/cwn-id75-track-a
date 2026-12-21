"""Synthetic edge-case tests for the hw_checker serving summary contract."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from ai.loadgen import summarize as sm


BASE = datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)


def iso(seconds: float) -> str:
    return (BASE + timedelta(seconds=seconds)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def row(*, start: float, end: float | None = None, level: float = 0,
        status: int = 200, error: str | None = None, config: str = "c1",
        n: int = 1, run: int = 1, user: int = 0) -> dict:
    return {
        "tag": "hw-75a-btmz8o", "config": config, "n": n, "run": run, "user": user,
        "item_id": f"item-{user}", "level_start": iso(level), "t_start": iso(start),
        "t_first": iso(start + 0.001) if end is not None else None,
        "t_end": iso(end) if end is not None else None,
        "status": status, "error": error, "request_id": None, "x_upstream": None,
    }


def test_nearest_rank_p95_of_twenty_is_nineteenth_value():
    assert sm.percentile(list(range(1, 21)), 0.95) == 19
    assert sm.percentile(list(range(1, 21)), 0.05) == 1
    assert sm.percentile([], 0.95) is None


def test_measure_window_includes_lower_excludes_upper_and_counts_late_completion():
    # The row starting at 10 is counted even though it ends after the window;
    # the row at exactly 70 is not.
    rows = [row(start=9.999, end=10.1), row(start=10, end=71),
            row(start=69.999, end=70.2), row(start=70, end=70.1)]
    stats = sm.level_stats(rows)
    assert stats["requests"] == 2
    assert stats["errors"] == 0
    assert stats["throughput_rps"] == pytest.approx(2 / 60, abs=0.00005)
    assert stats["p95_ms"] == 61_000
    assert stats["pass"] is False  # both counted latencies exceed the 1 s SLO


@pytest.mark.parametrize("bad", [
    {"status": 503, "error": None, "end": 10.1},
    {"status": 200, "error": "timeout", "end": 10.1},
    {"status": 0, "error": "connect", "end": 10.1},
    {"status": 200, "error": None, "end": None},
])
def test_all_failure_shapes_count_as_errors(bad):
    stats = sm.level_stats([row(start=10.0, **bad)])
    assert stats["requests"] == stats["errors"] == 1
    assert stats["error_rate_pct"] == 100.0
    assert stats["throughput_rps"] == 0.0
    assert stats["p95_ms"] is None
    assert stats["pass"] is False


def test_error_slo_is_strict_and_latency_slo_is_inclusive():
    # 100 requests, exactly one error is 1% and therefore fails; 1000 ms passes.
    rows = [row(start=10 + i * 0.01, end=11 + i * 0.01) for i in range(99)]
    rows.append(row(start=11, end=12, status=503))
    assert sm.level_stats(rows)["pass"] is False
    assert sm.level_stats([row(start=10, end=11)])["pass"] is True
    assert sm.level_stats([row(start=10, end=11.001)])["pass"] is False


def test_capacity_uses_largest_passing_run_one_only():
    rows = [row(start=10, end=10.5, n=1, run=1),
            row(start=10, end=10.5, n=2, run=1, status=503),
            # A passing retry of N=2 must not change capacity.
            row(start=10, end=10.5, n=2, run=2),
            row(start=10, end=10.5, n=4, run=1, status=503)]
    got = sm.config_summary(rows, "c1")
    assert got["capacity"] == 1
    assert [(x["n"], x["run"]) for x in got["levels"]] == [(1, 1), (2, 1), (2, 2), (4, 1)]
    assert sm.config_summary([row(start=10, end=10.5, n=8, status=503)], "c1")["capacity"] == 0


def test_failover_buckets_crossing_request_into_30_40_and_boundaries():
    timeline = {"t0_utc": iso(0), "stop_utc": iso(30), "n_users": 3}
    rows = [
        row(start=0, end=0.1, config="failover", n=3),
        # Started before stop but was still running at stop: classify as 30_40.
        row(start=29.999, end=30.001, config="failover", n=3, status=503),
        # Null end is also still running at stop.
        row(start=29, end=None, config="failover", n=3, status=0, error="timeout"),
        row(start=30, end=30.1, config="failover", n=3, status=503),
        row(start=39.999, end=40, config="failover", n=3),
        row(start=40, end=40.1, config="failover", n=3),
        row(start=89.999, end=90, config="failover", n=3),
        row(start=90, end=90.1, config="failover", n=3, status=503),
    ]
    got = sm.failover_stats(rows, timeline)
    assert got == {"n_users": 3, "errors_0_30": 0, "errors_30_40": 3,
                   "errors_40_90": 0, "requests_0_30": 1,
                   "requests_30_40": 4, "requests_40_90": 2, "pass": True}


def test_summary_contains_all_configs_slo_and_failover():
    rows = [row(start=10, end=10.1, config=c) for c in ("c1", "c2", "c3")]
    got = sm.summarize(rows, {"t0_utc": iso(0), "stop_utc": iso(30), "n_users": 1})
    assert got["slo"] == {"p95_ms": 1000.0, "error_rate_pct_lt": 1}
    assert all(got[c]["capacity"] == 1 for c in ("c1", "c2", "c3"))
    assert got["failover"]["n_users"] == 1
