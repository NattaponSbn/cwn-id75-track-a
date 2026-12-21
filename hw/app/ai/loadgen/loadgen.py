#!/usr/bin/env python3
"""CoolerCheck load generator (stage C3, track A): closed-loop users against NGINX.

Run ON the rented machine; it always shoots at NGINX http://127.0.0.1:8080/v1/count (never an upstream
directly). The target is fixed in code: there is no --url option, and run_level() refuses any other host,
path or an upstream port (8101-8104 / 8201-8204):

  python3 ai/loadgen/loadgen.py --config c1 --hidden ~/hidden_eval
  python3 ai/loadgen/loadgen.py --config c3 --hidden ~/hidden_eval --levels 1,2,4,8,16,32,48,64,96,128,192,256

Protocol (spec/README.md "การวัด Serving", track A):
  * one level = N simulated users; user u sends request j with ORDER[(u + j) % len(ORDER)],
    waits for the answer and sends the next one at once (think time 0)
  * level_start = UTC time taken before warm-up; users keep starting requests while
    t_start < level_start + warmup + measure (10 s + 60 s); a request started before that limit
    is followed to its end / 60 s timeout and recorded
  * every request (warm-up and errors too) is appended as one JSON line to loadgen_raw.jsonl
  * error = HTTP status != 200 · timeout (60 s) · cannot connect / connection broken
  * after each level summarize.level_stats() (the same function summarize.py uses) decides
    pass/fail; the ladder stops after 2 failing levels in a row; 5 s pause between levels
  * run = 1 + number of earlier runs of the same (config, n) already in the output file

Images are sent exactly as stored in hidden_eval/ (1920x1080, never resized).
Only the Python standard library is needed (uvloop is used when installed).

Row fields: tag config n run user item_id level_start t_start t_first t_end status error request_id x_upstream
  t_first = first byte of the response (null when no byte came back)
  t_end   = time the request finished (complete response or connection error);
            null only for a timeout (the response never ended)
  status  = HTTP status, 0 when there was no status (connect error, broken connection, timeout)
  request_id / x_upstream = the X-Request-Id / X-Upstream headers exactly as received, null when absent

failover.py reuses load_items() / next_run() / run_level() from this module.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import inspect
import json
import math
import multiprocessing as mp
import os
import queue as queue_mod
import resource
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parents[1]
for _p in (str(APP_DIR), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ----------------------------------------------------------------------------- shared constants (B08)
try:  # contract of ai/common/hw.py
    from ai.common.hw import TAG, order  # type: ignore
except Exception:  # pragma: no cover - same formulas, keeps the script standalone
    TAG = "hw-75a-btmz8o"
    _NONCE = "btmz8o4n23gt"

    def order(ids):
        return sorted(ids, key=lambda i: hashlib.sha256(f"{_NONCE}:{i}".encode()).hexdigest())

NGINX_HOST, NGINX_PORT, NGINX_PATH = "127.0.0.1", 8080, "/v1/count"
DEFAULT_URL = f"http://{NGINX_HOST}:{NGINX_PORT}{NGINX_PATH}"   # the ONLY target (spec: never an upstream)
UPSTREAM_PORTS = frozenset(range(8101, 8105)) | frozenset(range(8201, 8205))
TEST_PORT_ENV = "HW_LOADGEN_FAKE_NGINX_PORT"   # tests only: port of ai/loadgen/fake_upstream.py on 127.0.0.1
DEFAULT_LEVELS = "1,2,4,8,16,32,48,64,96,128,192,256"
SLO_P95_MS = 1000            # spec/10 §8: p95 latency_ms <= 1000 ms
SLO_ERROR_PCT_LT = 1         # error rate < 1 %
BOUNDARY = "----coolercheckLoadgen75aBtmz8o"
FIELDS = ("tag", "config", "n", "run", "user", "item_id", "level_start",
          "t_start", "t_first", "t_end", "status", "error", "request_id", "x_upstream")


def say(*a):
    print(*a, flush=True)


def now_ms() -> int:
    """Wall clock in integer milliseconds (UTC epoch). The same clock in every process."""
    return time.time_ns() // 1_000_000


def iso_ms(ms: int) -> str:
    """Integer epoch milliseconds -> '2026-12-20T08:15:30.123Z' (the format of hw.utc_ms())."""
    s, rem = divmod(int(ms), 1000)
    return datetime.fromtimestamp(s, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f".{rem:03d}Z"


def parse_iso_ms(text: str) -> int:
    """'2026-12-20T08:15:30.123Z' -> integer epoch milliseconds."""
    dt = datetime.strptime(text.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z")
    return int(round(dt.timestamp() * 1000))


def target_url() -> str:
    """The URL every request goes to: NGINX http://127.0.0.1:8080/v1/count.

    There is no --url option. Host and path are fixed. The only override is the env var
    HW_LOADGEN_FAKE_NGINX_PORT, used by test_e2e.py to point at fake_upstream.py (an NGINX look-alike)
    on another 127.0.0.1 port; it can never be an upstream port (8101-8104 / 8201-8204)."""
    raw = os.environ.get(TEST_PORT_ENV, "").strip()
    if not raw:
        return DEFAULT_URL
    try:
        port = int(raw)
    except ValueError:
        raise SystemExit(f"{TEST_PORT_ENV} must be a port number, got {raw!r}")
    check_target(f"http://{NGINX_HOST}:{port}{NGINX_PATH}")
    return f"http://{NGINX_HOST}:{port}{NGINX_PATH}"


def check_target(url: str) -> None:
    """Refuse anything that is not NGINX on 127.0.0.1 /v1/count (never call an upstream directly)."""
    u = urlsplit(url)
    port = u.port or 80
    ok = (u.scheme == "http" and u.hostname == NGINX_HOST and u.path == NGINX_PATH and not u.query
          and 1024 <= port <= 65535 and port not in UPSTREAM_PORTS)
    if port != NGINX_PORT and os.environ.get(TEST_PORT_ENV, "").strip() != str(port):
        ok = False
    if not ok:
        raise SystemExit(f"refusing target {url!r}: loadgen only sends to NGINX {DEFAULT_URL}")


# ----------------------------------------------------------------------------- the decision function (summarize.py)
def _local_level_stats(rows, warmup_s=10, measure_s=60, slo_p95_ms=SLO_P95_MS):
    """Fallback ONLY when summarize.py cannot be imported; same hw_checker definitions."""
    if not rows:
        return {"requests": 0, "error_rate_pct": 100.0, "throughput_rps": 0.0, "p95_ms": None, "pass": False}
    ls = parse_iso_ms(rows[0]["level_start"])
    lo, hi = ls + int(warmup_s * 1000), ls + int((warmup_s + measure_s) * 1000)
    counted = [r for r in rows if lo <= parse_iso_ms(r["t_start"]) < hi]
    ok = [r for r in counted if r.get("status") == 200 and r.get("error") is None and r.get("t_end")]
    n_err = len(counted) - len(ok)
    lats = sorted(parse_iso_ms(r["t_end"]) - parse_iso_ms(r["t_start"]) for r in ok)
    p95 = lats[math.ceil(0.95 * len(lats)) - 1] if lats else None
    err_pct = 100.0 * n_err / len(counted) if counted else 100.0
    passed = bool(lats) and p95 <= slo_p95_ms and 100 * n_err < SLO_ERROR_PCT_LT * len(counted)
    return {"n": rows[0].get("n"), "run": rows[0].get("run"), "requests": len(counted),
            "error_rate_pct": round(err_pct, 4), "throughput_rps": round(len(ok) / measure_s, 4),
            "p95_ms": p95, "pass": passed}


try:
    from ai.loadgen.summarize import level_stats as _level_stats  # type: ignore
except Exception:
    try:
        from summarize import level_stats as _level_stats  # type: ignore
    except Exception:  # pragma: no cover
        _level_stats = None


_WARNED: list = []


def level_stats(rows, warmup_s=10, measure_s=60):
    """Call summarize.level_stats() (the very function summarize.py uses for summary.json).

    Passes the window lengths only if that function accepts them (as warmup_s/measure_s or
    warmup/measure); with the fixed protocol 10 s + 60 s the defaults of summarize.py apply.
    """
    if _level_stats is None:
        if not _WARNED:
            _WARNED.append(1)
            say("WARNING: ai/loadgen/summarize.py not importable - using the built-in copy of level_stats")
        return _local_level_stats(rows, warmup_s, measure_s)
    try:
        params = inspect.signature(_level_stats).parameters
    except (TypeError, ValueError):
        params = {}
    kw = {}
    for names, value in ((("warmup_s", "warmup"), warmup_s), (("measure_s", "measure"), measure_s)):
        for name in names:
            if name in params:
                kw[name] = value
                break
    return _level_stats(rows, **kw)


# ----------------------------------------------------------------------------- input: hidden_eval + manifest
def read_manifest(path: Path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("id") or "").strip()]
    return [(r["id"].strip(), (r.get("sha256") or "").strip().lower()) for r in rows]


def find_image(hidden: Path, item_id: str) -> Path:
    for ext in (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG", ""):
        p = hidden / f"{item_id}{ext}"
        if p.is_file():
            return p
    hits = sorted(p for p in hidden.glob(f"{item_id}.*") if p.is_file() and p.suffix.lower() != ".csv")
    if hits:
        return hits[0]
    raise FileNotFoundError(f"no input file for id {item_id!r} in {hidden}")


def resolve_manifest(hidden: Path, manifest: str | None) -> Path:
    if not manifest:
        return hidden / "manifest.csv"
    p = Path(os.path.expanduser(manifest))
    if p.is_file() or p.is_absolute():
        return p
    return hidden / manifest


def load_items(hidden, manifest=None):
    """-> (ORDER, {id: (filename, image bytes)}). ORDER = hw.order(ids of manifest.csv)."""
    hidden = Path(os.path.expanduser(str(hidden)))
    entries = read_manifest(resolve_manifest(hidden, manifest))
    if not entries:
        raise SystemExit("manifest has no ids")
    ids = [i for i, _ in entries]
    if len(set(ids)) != len(ids):
        raise SystemExit("manifest has duplicate ids")
    payloads, bad = {}, []
    for item_id, sha in entries:
        path = find_image(hidden, item_id)
        data = path.read_bytes()
        if sha and hashlib.sha256(data).hexdigest() != sha:
            bad.append(item_id)
        payloads[item_id] = (path.name, data)
    if bad:
        say(f"WARNING: sha256 differs from manifest for {len(bad)} file(s), e.g. {bad[:3]}")
    return list(order(ids)), payloads


def build_request(url: str, filename: str, data: bytes, api_key: str | None) -> bytes:
    """One ready-to-send HTTP/1.1 multipart request (field 'file', image bytes unchanged)."""
    u = urlsplit(url)
    ctype = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
    body = (f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n").encode() + data + f"\r\n--{BOUNDARY}--\r\n".encode()
    head = [f"POST {u.path or '/'}{'?' + u.query if u.query else ''} HTTP/1.1",
            f"Host: {u.netloc}",
            f"Content-Type: multipart/form-data; boundary={BOUNDARY}",
            f"Content-Length: {len(body)}",
            "Connection: keep-alive"]
    if api_key:
        head.append(f"Authorization: Bearer {api_key}")
    return ("\r\n".join(head) + "\r\n\r\n").encode() + body


# ----------------------------------------------------------------------------- output file
def existing_runs(path) -> dict:
    """{(config, n): highest run already recorded} from an existing loadgen_raw.jsonl."""
    runs: dict = {}
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return runs
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                key = (str(r["config"]), int(r["n"]))
                runs[key] = max(runs.get(key, 0), int(r.get("run") or 1))
            except (ValueError, KeyError, TypeError):
                continue
    return runs


def next_run(path, config: str, n: int) -> int:
    """run = 1 + number of earlier runs of (config, n) in the file."""
    return existing_runs(path).get((config, int(n)), 0) + 1


# ----------------------------------------------------------------------------- one HTTP exchange
class _Conn:
    __slots__ = ("reader", "writer")

    def __init__(self):
        self.reader = self.writer = None

    def drop(self):
        if self.writer is not None:
            try:
                self.writer.transport.abort()
            except Exception:
                pass
        self.reader = self.writer = None


async def _exchange(conn: _Conn, host: str, port: int, req: bytes, st: dict):
    """Send req, read the full response. Fills st['t_first'] / st['status'] / headers as they arrive.
    A reused keep-alive connection that the server had already closed (no byte received) is reopened
    and the same request sent again once - NGINX never saw the first copy, so it is not a 2nd request."""
    for attempt in (0, 1):
        reused = conn.writer is not None
        if not reused:
            conn.reader, conn.writer = await asyncio.open_connection(host, port, limit=1 << 20)
        try:
            conn.writer.write(req)
            await conn.writer.drain()
            first = await conn.reader.readexactly(1)
        except (ConnectionError, asyncio.IncompleteReadError):
            conn.drop()
            if reused and attempt == 0:
                continue
            raise
        st["t_first"] = now_ms()
        head = first + await conn.reader.readuntil(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ", 2)
        status = int(parts[1])
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers.setdefault(k.strip().lower(), v.strip())
        st["request_id"] = headers.get("x-request-id")
        st["x_upstream"] = headers.get("x-upstream")
        st["http_status"] = status
        closes = headers.get("connection", "").lower() == "close"
        if "content-length" in headers:
            await conn.reader.readexactly(int(headers["content-length"]))
        elif "chunked" in headers.get("transfer-encoding", "").lower():
            while True:
                size = int((await conn.reader.readline()).split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    await conn.reader.readuntil(b"\r\n")   # (no trailers expected)
                    break
                await conn.reader.readexactly(size + 2)
        elif status not in (204, 304) and not 100 <= status < 200:
            await conn.reader.read()                     # body until close
            closes = True
        if closes:
            conn.drop()
        return status
    raise ConnectionError("unreachable")


async def _one_request(conn, host, port, req, timeout_s) -> dict:
    st = {"t_first": None, "request_id": None, "x_upstream": None, "http_status": None}
    t_start = now_ms()
    status, error, t_end = 0, None, None
    try:
        async with asyncio.timeout(timeout_s):
            status = await _exchange(conn, host, port, req, st)
        t_end = now_ms()
        if status != 200:
            error = f"http_{status}"
    except TimeoutError:
        conn.drop()
        status, error = 0, "timeout"                     # spec: status 0 on timeout · t_end null
    except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError, IndexError) as exc:
        conn.drop()
        t_end = now_ms()
        status = 0
        error = f"{'connect' if st['t_first'] is None else 'read'}: {type(exc).__name__}"
    return {"t_start": t_start, "t_first": st["t_first"], "t_end": t_end, "status": status,
            "error": error, "request_id": st["request_id"], "x_upstream": st["x_upstream"]}


# ----------------------------------------------------------------------------- worker process
async def _user(u, ctx, reqs, order_ids, out_rows):
    """One closed-loop user: request j uses ORDER[(u + j) % len(ORDER)]."""
    delay_ms = ctx["ramp_ms"] * ((u * 0.618034) % 1.0)
    wait = (ctx["level_start_ms"] + delay_ms - now_ms()) / 1000.0
    if wait > 0:
        await asyncio.sleep(wait)
    conn = _Conn()
    L = len(order_ids)
    j = 0
    try:
        while now_ms() < ctx["end_ms"]:
            idx = (u + j) % L
            j += 1
            res = await _one_request(conn, ctx["host"], ctx["port"], reqs[idx], ctx["timeout_s"])
            out_rows.append({
                "tag": TAG, "config": ctx["config"], "n": ctx["n"], "run": ctx["run"], "user": u,
                "item_id": order_ids[idx], "level_start": ctx["level_start"],
                "t_start": iso_ms(res["t_start"]),
                "t_first": iso_ms(res["t_first"]) if res["t_first"] is not None else None,
                "t_end": iso_ms(res["t_end"]) if res["t_end"] is not None else None,
                "status": res["status"], "error": res["error"],
                "request_id": res["request_id"], "x_upstream": res["x_upstream"]})
            if res["status"] == 0 and res["t_end"] is not None and res["t_end"] - res["t_start"] < 50:
                await asyncio.sleep(0.05)               # door closed (refused): do not spin at 100 % CPU
    finally:
        conn.drop()


def _worker_main(wid, users, ctx, reqs, order_ids, q):
    rows: list = []
    try:
        async def main():
            async def flusher():
                while True:
                    await asyncio.sleep(0.25)
                    if rows:
                        batch = rows[:]
                        del rows[:]
                        q.put(("rows", batch))
            fl = asyncio.ensure_future(flusher())
            try:
                await asyncio.gather(*(_user(u, ctx, reqs, order_ids, rows) for u in users))
            finally:
                fl.cancel()
        try:
            import uvloop  # type: ignore
            factory = uvloop.new_event_loop
        except ImportError:
            factory = None
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(main())
        if rows:
            q.put(("rows", rows[:]))
        q.put(("done", wid))
    except BaseException as exc:  # the parent must never wait forever
        if rows:
            q.put(("rows", rows[:]))
        q.put(("fail", f"worker {wid}: {type(exc).__name__}: {exc}"))


def _raise_nofile():
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = min(hard, 65536) if hard != resource.RLIM_INFINITY else 65536
        if soft < want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    except (ValueError, OSError):
        pass


def run_level(*, config: str, n: int, run: int, order_ids, payloads, out, url=None,
              send_s: float, ramp_s: float = 0.0, level_start_ms: int | None = None,
              timeout_s: float = 60.0, api_key: str | None = None, procs: int | None = None,
              row_sink=None) -> list:
    """Shoot one level and append every request to `out` (flushed as rows arrive).

    Users start at level_start_ms (default: now) and keep starting requests while
    now < level_start_ms + send_s*1000; requests in flight at that limit run to their end/timeout.
    Returns the list of rows of this level (dicts with FIELDS). row_sink(row) is called per row.
    """
    url = url or target_url()
    check_target(url)                      # NGINX 127.0.0.1:8080/v1/count only
    u = urlsplit(url)
    host, port = u.hostname, u.port or 80
    _raise_nofile()
    if level_start_ms is None:
        level_start_ms = now_ms()
    reqs = [build_request(url, payloads[i][0], payloads[i][1], api_key) for i in order_ids]
    ctx = {"config": config, "n": int(n), "run": int(run), "host": host, "port": port,
           "level_start": iso_ms(level_start_ms), "level_start_ms": level_start_ms,
           "end_ms": level_start_ms + int(round(send_s * 1000)), "ramp_ms": max(0.0, ramp_s * 1000.0),
           "timeout_s": float(timeout_s)}
    n_procs = max(1, min(int(n), procs or min(8, os.cpu_count() or 1)))
    groups = [list(range(w, int(n), n_procs)) for w in range(n_procs)]
    mpc = mp.get_context("fork")
    q = mpc.Queue()
    workers = [mpc.Process(target=_worker_main, args=(w, g, ctx, reqs, list(order_ids), q), daemon=True)
               for w, g in enumerate(groups)]
    for w in workers:
        w.start()
    out_path = Path(os.path.expanduser(str(out)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list = []
    finished, failures = 0, []
    hard_deadline = ctx["end_ms"] + int(timeout_s * 1000) + 30_000
    with open(out_path, "a", encoding="utf-8") as fh:
        while finished < len(workers):
            try:
                kind, payload = q.get(timeout=1.0)
            except queue_mod.Empty:
                if now_ms() > hard_deadline:
                    failures.append("level did not finish before its deadline")
                    break
                if not any(w.is_alive() for w in workers) and q.empty():
                    failures.append("a worker process died without reporting")
                    break
                continue
            if kind == "rows":
                for r in payload:
                    fh.write(json.dumps({k: r[k] for k in FIELDS}, ensure_ascii=False) + "\n")
                    if row_sink is not None:
                        row_sink(r)
                rows.extend(payload)
                fh.flush()
            else:
                finished += 1
                if kind == "fail":
                    failures.append(payload)
    for w in workers:
        w.join(timeout=5)
        if w.is_alive():
            w.terminate()
    if failures:
        raise RuntimeError("; ".join(failures))
    return rows


# ----------------------------------------------------------------------------- CLI
def parse_levels(text: str):
    levels = [int(x) for x in text.replace(" ", "").split(",") if x]
    if not levels or any(n < 1 for n in levels):
        raise argparse.ArgumentTypeError("levels must be positive integers")
    return levels


def fmt(st: dict) -> str:
    p95 = st.get("p95_ms")
    return (f"requests={st.get('requests')} error={st.get('error_rate_pct')}% "
            f"throughput={st.get('throughput_rps')} rps p95={p95 if p95 is not None else '-'} ms "
            f"-> {'PASS' if st.get('pass') else 'FAIL'}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True, choices=["c1", "c2", "c3"])
    ap.add_argument("--levels", type=parse_levels, default=parse_levels(DEFAULT_LEVELS))
    ap.add_argument("--warmup", type=float, default=10.0, help="warm-up seconds (not counted)")
    ap.add_argument("--measure", type=float, default=60.0, help="measured seconds")
    ap.add_argument("--out", default="~/hw/results/serving/loadgen_raw.jsonl", help="appended, never truncated")
    ap.add_argument("--hidden", default="~/hidden_eval", help="folder of the hidden evaluation images")
    ap.add_argument("--manifest", default=None, help="manifest.csv (default <hidden>/manifest.csv)")
    ap.add_argument("--timeout", type=float, default=60.0, help="per-request timeout, seconds")
    ap.add_argument("--pause", type=float, default=5.0, help="seconds between levels")
    ap.add_argument("--procs", type=int, default=None, help="worker processes (default min(8, CPUs, N))")
    ap.add_argument("--api-key-env", default="AI_API_KEY",
                    help="env var holding the bearer key (also falls back to API_KEY); never put keys in files")
    args = ap.parse_args(argv)

    api_key = os.environ.get(args.api_key_env) or os.environ.get("API_KEY") or None
    order_ids, payloads = load_items(args.hidden, args.manifest)
    out = Path(os.path.expanduser(args.out))
    send_s = args.warmup + args.measure
    url = target_url()                     # fixed: http://127.0.0.1:8080/v1/count (no --url option)
    say(f"[loadgen] tag={TAG} config={args.config} url={url} items={len(order_ids)} "
        f"levels={args.levels} warmup={args.warmup}s measure={args.measure}s out={out}")
    prev_failed = False
    results = []
    for i, n in enumerate(args.levels):
        if i > 0 and args.pause > 0:
            time.sleep(args.pause)
        run = next_run(out, args.config, n)
        say(f"[loadgen] {args.config} N={n} run={run} ...")
        rows = run_level(config=args.config, n=n, run=run, order_ids=order_ids, payloads=payloads, out=out,
                         url=url, send_s=send_s, ramp_s=min(1.0, args.warmup / 4.0),
                         timeout_s=args.timeout, api_key=api_key, procs=args.procs)
        st = level_stats(rows, warmup_s=args.warmup, measure_s=args.measure)
        results.append((n, run, st))
        say(f"[loadgen] {args.config} N={n} run={run} rows={len(rows)} {fmt(st)}")
        if not st.get("pass"):
            if prev_failed:
                say(f"[loadgen] 2 failing levels in a row -> stop after N={n}")
                break
            prev_failed = True
        else:
            prev_failed = False
    capacity = max((n for n, run, st in results if st.get("pass")), default=0)
    say(f"[loadgen] {args.config} done · capacity (this invocation) = {capacity} · "
        f"run summarize.py for summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
