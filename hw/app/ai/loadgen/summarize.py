#!/usr/bin/env python3
"""CoolerCheck serving summary (stage C3/C4, track A): loadgen_raw.jsonl (+ failover_timeline.json) -> summary.json

  python3 ai/loadgen/summarize.py                       # ~/hw/results/serving/{loadgen_raw.jsonl,failover_timeline.json}
  python3 ai/loadgen/summarize.py --raw R.jsonl --timeline T.json --out summary.json

Definitions are the ones hw_checker uses (spec/README.md "การวัด Serving"), applied to loadgen_raw.jsonl only:

  D1 counted request of a level = t_start in [level_start + 10 s, level_start + 70 s)
     (lower bound counted, upper bound not; a request that starts inside and ends later still counts)
  D2 error = HTTP status != 200 · timeout · cannot connect   (row: status != 200, or error set, or t_end null)
  D3 error_rate_pct = counted errors / counted requests x 100
  D4 latency_ms = t_end - t_start; percentile nearest-rank over counted *successful* requests:
     xs sorted ascending, p(q) = xs[ceil(q * len(xs)) - 1]   (20 values -> p95 = 19th value)
  D5 throughput_rps = counted successful requests / 60
  D6 pass = p95_ms <= 1000 (spec/10 §8) and error_rate_pct < 1
  D7 capacity of c1/c2/c3 = largest N whose run 1 passed; none -> 0 (later runs are listed but not used)
  D8 failover: errors by t_start - t0 in [0,30) [30,40) [40,90); a request that started before 30 s but
     had not ended at stop_utc (t_end > stop_utc or null) belongs to [30,40); pass = errors_40_90 == 0

Values are not rounded beyond 4 decimals (hw_checker tolerance 1 %; capacity and error counts exact).
level_stats() is also imported by loadgen.py to apply the stop rule (2 failing levels in a row).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

try:  # contract of ai/common/hw.py (B08)
    from ai.common.hw import TAG  # type: ignore
except Exception:  # pragma: no cover
    TAG = "hw-75a-btmz8o"

SLO_P95_MS = 1000          # spec/10 §8
SLO_ERROR_PCT_LT = 1       # error rate < 1 %
WARMUP_S = 10
MEASURE_S = 60
CONFIGS = ("c1", "c2", "c3")
FAILOVER_STOP_S = 30
FAILOVER_SETTLE_S = 40
FAILOVER_END_S = 90
DEFAULT_DIR = "~/hw/results/serving"


# ----------------------------------------------------------------------------- time
def to_ms(v) -> float | None:
    """UTC time -> epoch milliseconds. Accepts '2026-12-20T08:15:30.123Z' (hw.utc_ms format, any
    fraction, any offset) or a number (epoch seconds if < 1e11 else epoch milliseconds). None -> None."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ValueError(f"bad time value {v!r}")
    if isinstance(v, (int, float)):
        return float(v) * 1000.0 if abs(v) < 1e11 else float(v)
    s = str(v).strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    # exact integer arithmetic (avoid float drift on the [lo, hi) boundaries)
    delta = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    us = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    return us / 1000.0


# ----------------------------------------------------------------------------- per-request helpers
def is_success(r: dict) -> bool:
    """D2: success = HTTP 200, no error, and the request ended (t_end not null)."""
    st = r.get("status")
    try:
        st = int(st) if st is not None else None
    except (TypeError, ValueError):
        st = None
    return st == 200 and r.get("error") in (None, "") and r.get("t_end") not in (None, "")


def latency_ms(r: dict) -> float:
    return to_ms(r["t_end"]) - to_ms(r["t_start"])


def percentile(xs, q: float):
    """Nearest-rank: xs sorted ascending, p(q) = xs[ceil(q*len) - 1]. Empty -> None."""
    xs = sorted(xs)
    if not xs:
        return None
    k = math.ceil(round(q * len(xs), 9)) - 1      # round(): 0.95*20 = 19.000000000000004 -> 19
    return xs[min(max(k, 0), len(xs) - 1)]


def _num(x: float | None, nd: int = 4):
    if x is None:
        return None
    return round(float(x), nd)


# ----------------------------------------------------------------------------- one level
def counted_rows(rows, warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S):
    """D1: rows whose t_start is in [level_start + warmup, level_start + warmup + measure)."""
    out = []
    for r in rows:
        ls, ts = to_ms(r.get("level_start")), to_ms(r.get("t_start"))
        if ls is None or ts is None:
            continue
        if ls + warmup_s * 1000.0 <= ts < ls + (warmup_s + measure_s) * 1000.0:
            out.append(r)
    return out


def level_stats(rows, warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S,
                slo_p95_ms: float = SLO_P95_MS, slo_error_pct_lt: float = SLO_ERROR_PCT_LT) -> dict:
    """Stats of ONE level (rows of one config/n/run, warm-up rows included; the window filters them).

    Returns {n, run, requests, errors, error_rate_pct, throughput_rps, p95_ms, pass}.
    A level with no counted request, or no successful one, has no p95 and fails."""
    rows = list(rows)
    counted = counted_rows(rows, warmup_s, measure_s)
    ok = [r for r in counted if is_success(r)]
    n_req, n_err = len(counted), len(counted) - len(ok)
    p95 = percentile([latency_ms(r) for r in ok], 0.95)
    err_pct = (100.0 * n_err / n_req) if n_req else 100.0
    passed = bool(n_req) and p95 is not None and p95 <= slo_p95_ms and err_pct < slo_error_pct_lt
    first = rows[0] if rows else {}
    return {
        "n": first.get("n"),
        "run": first.get("run"),
        "requests": n_req,
        "errors": n_err,
        "error_rate_pct": _num(err_pct),
        "throughput_rps": _num(len(ok) / float(measure_s)),
        "p95_ms": _num(p95, 3),
        "pass": bool(passed),
    }


# ----------------------------------------------------------------------------- one config
def config_summary(rows, config: str, **kw) -> dict:
    """{capacity, levels:[{n,run,requests,error_rate_pct,throughput_rps,p95_ms,pass}]} for c1/c2/c3."""
    groups: dict = {}
    for r in rows:
        if r.get("config") != config:
            continue
        groups.setdefault((int(r["n"]), int(r.get("run") or 1)), []).append(r)
    levels = []
    for (n, run) in sorted(groups):
        st = level_stats(groups[(n, run)], **kw)
        levels.append({"n": n, "run": run, "requests": st["requests"], "errors": st["errors"],
                       "error_rate_pct": st["error_rate_pct"], "throughput_rps": st["throughput_rps"],
                       "p95_ms": st["p95_ms"], "pass": st["pass"]})
    capacity = max((lv["n"] for lv in levels if lv["run"] == 1 and lv["pass"]), default=0)
    return {"capacity": capacity, "levels": levels}


# ----------------------------------------------------------------------------- failover
def failover_stats(rows, timeline: dict | None = None) -> dict | None:
    """D8 over rows with config == 'failover' (run 1 only). t0 = timeline.t0_utc (else level_start),
    stop = timeline.stop_utc (else t0 + 30 s)."""
    frows = [r for r in rows if r.get("config") == "failover"]
    runs = sorted({int(r.get("run") or 1) for r in frows})
    if runs:
        frows = [r for r in frows if int(r.get("run") or 1) == runs[0]]
    timeline = timeline or {}
    if not frows and not timeline:
        return None
    t0 = to_ms(timeline.get("t0_utc"))
    if t0 is None and frows:
        t0 = min(to_ms(r["level_start"]) for r in frows if r.get("level_start") is not None)
    stop = to_ms(timeline.get("stop_utc"))
    if stop is None and t0 is not None:
        stop = t0 + FAILOVER_STOP_S * 1000.0
    buckets = {"errors_0_30": 0, "errors_30_40": 0, "errors_40_90": 0}
    requests = {"0_30": 0, "30_40": 0, "40_90": 0}
    for r in frows:
        ts = to_ms(r.get("t_start"))
        if ts is None or t0 is None:
            continue
        rel = (ts - t0) / 1000.0
        if rel < 0 or rel >= FAILOVER_END_S:
            continue
        if rel < FAILOVER_STOP_S:
            te = to_ms(r.get("t_end"))
            still_running = te is None or (stop is not None and te > stop)
            key = "30_40" if still_running else "0_30"
        elif rel < FAILOVER_SETTLE_S:
            key = "30_40"
        else:
            key = "40_90"
        requests[key] += 1
        if not is_success(r):
            buckets["errors_" + key] += 1
    n_users = timeline.get("n_users")
    if n_users is None and frows:
        n_users = frows[0].get("n")
    return {"n_users": int(n_users) if n_users is not None else None, **buckets,
            "requests_0_30": requests["0_30"], "requests_30_40": requests["30_40"],
            "requests_40_90": requests["40_90"],
            "pass": bool(frows) and buckets["errors_40_90"] == 0}


# ----------------------------------------------------------------------------- whole file
def load_rows(path) -> list:
    rows = []
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return rows
    with open(p, encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:   # a torn last line from an interrupted run
                print(f"[summarize] skip bad line {i} of {p}: {e}", file=sys.stderr)
    return rows


def load_timeline(path) -> dict | None:
    if path is None:
        return None
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def summarize(rows, timeline: dict | None = None, slo_p95_ms: float = SLO_P95_MS,
              warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S) -> dict:
    kw = {"warmup_s": warmup_s, "measure_s": measure_s, "slo_p95_ms": slo_p95_ms}
    out = {"tag": TAG, "slo": {"p95_ms": _num(slo_p95_ms), "error_rate_pct_lt": SLO_ERROR_PCT_LT}}
    for c in CONFIGS:
        out[c] = config_summary(rows, c, **kw)
    out["failover"] = failover_stats(rows, timeline)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--raw", default=f"{DEFAULT_DIR}/loadgen_raw.jsonl")
    ap.add_argument("--timeline", default=None, help="default: failover_timeline.json next to --raw")
    ap.add_argument("--out", default=None, help="default: summary.json next to --raw")
    ap.add_argument("--slo-p95-ms", type=float, default=SLO_P95_MS)
    ap.add_argument("--warmup", type=float, default=WARMUP_S, help="warm-up seconds (protocol: 10; tests only change it)")
    ap.add_argument("--measure", type=float, default=MEASURE_S, help="measured seconds (protocol: 60)")
    args = ap.parse_args(argv)

    raw = Path(os.path.expanduser(args.raw))
    timeline_path = Path(os.path.expanduser(args.timeline)) if args.timeline else raw.parent / "failover_timeline.json"
    out = Path(os.path.expanduser(args.out)) if args.out else raw.parent / "summary.json"
    rows = load_rows(raw)
    if not rows:
        print(f"[summarize] no rows in {raw}", file=sys.stderr)
        return 1
    summary = summarize(rows, load_timeline(timeline_path), slo_p95_ms=args.slo_p95_ms,
                        warmup_s=args.warmup, measure_s=args.measure)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, out)

    print(f"[summarize] {len(rows)} rows from {raw} -> {out}")
    for c in CONFIGS:
        s = summary[c]
        print(f"  {c}: capacity={s['capacity']}")
        for lv in s["levels"]:
            print(f"    N={lv['n']:>3} run={lv['run']} req={lv['requests']:>6} err={lv['error_rate_pct']}% "
                  f"thr={lv['throughput_rps']} rps p95={lv['p95_ms']} ms {'PASS' if lv['pass'] else 'FAIL'}")
    f = summary["failover"]
    if f:
        print(f"  failover: n_users={f['n_users']} errors 0-30={f['errors_0_30']} 30-40={f['errors_30_40']} "
              f"40-90={f['errors_40_90']} -> {'PASS' if f['pass'] else 'FAIL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
