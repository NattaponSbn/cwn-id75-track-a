#!/usr/bin/env python3
"""Live Training Dashboard server (CoolerCheck · track A) — Python stdlib only.

Serves dashboard/index.html plus the JSON endpoints that page polls:

  /api/gpu    nvidia-smi of the rented machine (cached <= 2 s)
  /api/train  ~/hw/results/train/train-log.csv + val-log.csv -> {"train": [...], "val": [...]}
  /api/eval   progress of quality/baseline_predictions.jsonl + predictions.jsonl vs manifest.csv
  /api/meta   nonce · tag · phase (~/hw/PHASE) · short sha of HEAD in ~/evidence · UTC time
  /vast.jpg   the image written by scripts/vast_capture.py (--vast-image) · 404 if missing

Usage (real run; the machine is reached over ssh, run this on your own computer):
  python3 dashboard/server.py --remote root@HOST --port 12345 --ssh-key ~/.ssh/id_ed25519 \\
      --vast-image dashboard/runtime/vast.jpg
  open http://127.0.0.1:8765/

Rehearsal / tests (no GPU, no internet, no Vast.ai): --root DIR stands in for the remote $HOME
(DIR/hw/PHASE · DIR/hw/results/... · DIR/evidence · DIR/hidden_eval/manifest.csv):
  python3 dashboard/server.py --root /tmp/fakehome --fake-gpu --listen 8765

Design notes
- Every remote read is ONE fixed Python program sent on ssh stdin (`python3 - '<json>'`); the only
  argument is a JSON blob passed through shlex.quote, so no user value reaches the remote shell
  unquoted. ssh runs with BatchMode=yes, ConnectTimeout=5 and a private ControlMaster socket so the
  2-second GPU poll does not open a new TCP/SSH session every time.
- The remote program summarises on the rented machine and prints numbers only: line counts, error
  counts, counts per upstream. No hidden-eval id, image, answer or error text leaves the machine.
- --fake-gpu is accepted only together with --root and the values are labelled FAKE in uuid/name,
  so a rehearsal screen can never pass for real telemetry.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / "index.html"

try:  # single source of truth for TAG / NONCE when run from the repository
    sys.path.insert(0, str(HERE.parent))
    from ai.common.hw import NONCE as _NONCE, TAG as _TAG  # type: ignore
except Exception:  # noqa: BLE001
    _NONCE, _TAG = "btmz8o4n23gt", "hw-75a-btmz8o"
finally:
    if sys.path and sys.path[0] == str(HERE.parent):
        sys.path.pop(0)

GPU_QUERY = "index,uuid,name,utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu"
GPU_CMD = ["nvidia-smi", f"--query-gpu={GPU_QUERY}", "--format=csv,noheader,nounits"]
GPU_TTL = 2.0     # task: cache <= 2 s
FILE_TTL = 3.0    # train / eval / meta: the page polls every 5-10 s
CMD_TIMEOUT = 12  # seconds for one ssh / local call
REMOTE_RE = re.compile(r"^(?:[A-Za-z0-9._-]+@)?[A-Za-z0-9][A-Za-z0-9.-]*$")  # user@host, no leading '-'

# --------------------------------------------------------------------------------------------
# The program below runs on the rented machine (or locally with --root). Python 3.6+ stdlib.
# argv[1] = JSON {"op": "train"|"eval"|"meta", "base": <home dir>, ...}. Prints one JSON object.
# It never prints ids, answers or error strings of the hidden evaluation set: numbers only.
# --------------------------------------------------------------------------------------------
REMOTE_PROG = r'''
import csv, io, json, os, subprocess, sys

a = json.loads(sys.argv[1])
base = os.path.expanduser(a.get("base") or "~")

def p(rel):
    rel = os.path.expanduser(rel)
    return rel if os.path.isabs(rel) else os.path.join(base, rel)

def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and x not in (float("inf"), float("-inf")) else None

def pick(rows, n):
    """n rows spread evenly over the whole file, always keeping the first and the last row."""
    if len(rows) <= n:
        return rows
    idx = sorted({round(i * (len(rows) - 1) / (n - 1)) for i in range(n)})
    return [rows[i] for i in idx]

def read_csv(path, ints, floats, limit):
    if not os.path.isfile(path):
        return [], 0, False
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        text = f.read()
    if text and not text.endswith("\n"):          # last line still being written
        text = text[: text.rfind("\n") + 1]
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        o = {}
        for k in ints:
            v = num(r.get(k))
            o[k] = int(v) if v is not None else None
        for k in floats:
            o[k] = num(r.get(k))
        if "ts_utc" in r:
            o["ts_utc"] = (r.get("ts_utc") or "")[:32]
        rows.append(o)
    return pick(rows, limit), len(rows), True

def op_train():
    d = p(a.get("train_dir", "hw/results/train"))
    tr, ntr, etr = read_csv(os.path.join(d, "train-log.csv"), ("step", "epoch"),
                            ("train_loss", "lr", "gpu_mem_mb"), int(a.get("train_points", 160)))
    va, nva, eva = read_csv(os.path.join(d, "val-log.csv"), ("epoch", "step"),
                            ("val_loss", "val_metric"), int(a.get("val_points", 80)))
    return {"train": tr, "val": va, "train_rows": ntr, "val_rows": nva,
            "train_log_exists": etr, "val_log_exists": eva, "val_metric_name": "mAP50"}

def manifest_total(cands):
    for c in cands:
        path = p(c)
        if os.path.isfile(path):
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                rows = [r for r in csv.reader(f) if r and r[0].strip()]
            if rows and rows[0][0].strip().lower() == "id":
                rows = rows[1:]
            return len({r[0].strip() for r in rows}), True
    return 0, False

def group(addr):
    if not addr:
        return "no header"
    last = str(addr).split(",")[-1].strip()          # failover retry: "a, b" -> the one that answered
    port = last.rsplit(":", 1)[-1]
    if port.startswith("81"):
        return "GPU0 81xx"
    if port.startswith("82"):
        return "GPU1 82xx"
    return "other"

def summarize(path):
    out = {"exists": False, "lines": 0, "done": 0, "errors": 0, "partial": 0,
           "per_upstream": {}, "per_address": {}, "status": {}}
    if not os.path.isfile(path):
        return out
    out["exists"] = True
    seen = set()
    with open(path, "rb") as f:
        for raw in f:
            if not raw.strip():
                continue
            out["lines"] += 1
            try:
                r = json.loads(raw)
                rid = r["id"]
            except Exception:
                out["partial"] += 1                    # torn last line while eval_hidden writes
                continue
            if rid in seen:
                continue
            seen.add(rid)
            bad = r.get("error") is not None or r.get("answer") is None
            out["errors"] += 1 if bad else 0
            g = group(r.get("x_upstream"))
            out["per_upstream"][g] = out["per_upstream"].get(g, 0) + 1
            xu = r.get("x_upstream")
            if isinstance(xu, str) and len(xu) <= 200:
                out["per_address"][xu] = out["per_address"].get(xu, 0) + 1
            st = str(r.get("status"))[:4]
            out["status"][st] = out["status"].get(st, 0) + 1
    out["done"] = len(seen)
    return out

def op_eval():
    q = p(a.get("quality_dir", "hw/results/quality"))
    total, has_manifest = manifest_total(a.get("manifest") or [])
    return {"total": total, "manifest_found": has_manifest,
            "baseline": summarize(os.path.join(q, "baseline_predictions.jsonl")),
            "trained": summarize(os.path.join(q, "predictions.jsonl"))}

def op_meta():
    phase = None
    try:
        with open(p(a.get("phase_file", "hw/PHASE")), encoding="utf-8", errors="replace") as f:
            words = f.read(64).split()
        phase = "".join(c for c in words[0] if c.isalnum() or c in "-_")[:24] or None if words else None
    except Exception:
        phase = None
    sha = None
    try:
        r = subprocess.run(["git", "-C", p(a.get("evidence", "evidence")), "rev-parse", "--short", "HEAD"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
        s = r.stdout.decode("ascii", "replace").strip()
        sha = s if r.returncode == 0 and s and all(c in "0123456789abcdef" for c in s) else None
    except Exception:
        sha = None
    return {"phase": phase, "evidence_sha": sha}

ops = {"train": op_train, "eval": op_eval, "meta": op_meta}
try:
    res = ops[a["op"]]()
except Exception as e:
    res = {"error": "%s: %s" % (type(e).__name__, str(e)[:200])}
sys.stdout.write(json.dumps(res, separators=(",", ":")))
'''


def utc_now() -> str:
    d = datetime.now(timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


class SourceError(RuntimeError):
    pass


# --------------------------------------------------------------------------------------------
# Transports: ssh to the rented machine, or the local --root folder
# --------------------------------------------------------------------------------------------
class Source:
    def __init__(self, args):
        self.a = args
        self.local = args.root is not None
        self.base = str(Path(args.root).expanduser().resolve()) if self.local else "~"
        self._ctl_dir = None
        if not self.local:
            self._ctl_dir = tempfile.mkdtemp(prefix="ccdash-")  # 0700, private ControlMaster socket

    # -- ssh -----------------------------------------------------------------------------
    def ssh_argv(self, remote_cmd: str) -> list:
        return self._ssh_opts() + ["--", self.a.remote, remote_cmd]

    def _ssh_opts(self) -> list:
        o = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
             "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
             "-o", "StrictHostKeyChecking=accept-new", "-o", "LogLevel=ERROR",
             "-o", "ControlMaster=auto", "-o", f"ControlPath={self._ctl_dir}/%C",
             "-o", "ControlPersist=60"]
        if self.a.ssh_key:
            o += ["-i", str(Path(self.a.ssh_key).expanduser()), "-o", "IdentitiesOnly=yes"]
        if self.a.port:
            o += ["-p", str(self.a.port)]
        return o

    def _run(self, argv, stdin_text=None) -> str:
        try:
            r = subprocess.run(argv, input=stdin_text, capture_output=True, text=True,
                               timeout=CMD_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise SourceError(f"timeout after {CMD_TIMEOUT}s") from None
        except OSError as e:
            raise SourceError(f"cannot run {argv[0]}: {e}") from None
        if r.returncode != 0:
            msg = (r.stderr or "").strip().splitlines()
            raise SourceError(f"{Path(argv[0]).name} rc={r.returncode}: {(msg[-1] if msg else '')[:200]}")
        return r.stdout

    # -- operations ------------------------------------------------------------------------
    def program(self, op: str, **kw) -> dict:
        payload = dict(kw, op=op)
        if self.local:
            payload["base"] = self.base
            argv = [sys.executable, "-I", "-", json.dumps(payload)]
        else:
            argv = self.ssh_argv("python3 - " + shlex.quote(json.dumps(payload)))
        out = self._run(argv, stdin_text=REMOTE_PROG)
        try:
            res = json.loads(out)
        except ValueError:
            raise SourceError("unparsable reply from summariser") from None
        if isinstance(res, dict) and res.get("error"):
            raise SourceError(str(res["error"]))
        return res

    def nvidia_smi(self) -> str:
        if self.local:
            if not shutil.which("nvidia-smi"):
                raise SourceError("nvidia-smi not found (use --fake-gpu for a rehearsal)")
            return self._run(GPU_CMD)
        return self._run(self.ssh_argv(" ".join(shlex.quote(x) for x in GPU_CMD)))

    def close(self):
        if self._ctl_dir:
            try:  # stop the master connection if one was opened
                subprocess.run(self._ssh_opts() + ["-O", "exit", "--", self.a.remote],
                               capture_output=True, timeout=5)
            except Exception:  # noqa: BLE001
                pass
            shutil.rmtree(self._ctl_dir, ignore_errors=True)


def parse_gpus(text: str) -> list:
    def num(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return None  # "[N/A]", "[Not Supported]"
        return x if math.isfinite(x) else None

    gpus = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 8:
            continue
        idx = num(p[0])
        if idx is None:
            continue
        util, used, total, power, temp = (num(v) for v in p[-5:])
        name = ", ".join(p[2:-5])
        gpus.append({
            "index": int(idx), "uuid": p[1], "name": name,
            "utilization": int(util) if util is not None else None,
            "memory_used": int(used) if used is not None else None,
            "memory_total": int(total) if total is not None else None,
            "power_draw": power, "temperature": int(temp) if temp is not None else None,
        })
    return gpus


def fake_gpus() -> list:
    t = time.time()
    out = []
    for i in range(2):
        u = int(65 + 20 * math.sin(t / 7 + i * 1.3))
        out.append({"index": i, "uuid": f"GPU-FAKE-{i}", "name": "FAKE (rehearsal, --fake-gpu)",
                    "utilization": u, "memory_used": 9000 + 400 * i + u * 10, "memory_total": 24564,
                    "power_draw": round(180 + u * 2.1, 1), "temperature": 55 + u // 5})
    return out


class TTLCache:
    """One value per key; concurrent callers of an expired key wait for a single refresh."""

    def __init__(self):
        self._lock = threading.Lock()
        self._keys = {}  # key -> (lock, [ts, value, error])

    def get(self, key, ttl, fn):
        with self._lock:
            lk, slot = self._keys.setdefault(key, (threading.Lock(), [0.0, None, None]))
        with lk:
            if time.monotonic() - slot[0] < ttl:
                if slot[2] is not None:
                    raise SourceError(slot[2])
                return slot[1]
            try:
                slot[1], slot[2] = fn(), None
            except SourceError as e:
                slot[1], slot[2] = None, str(e)
            slot[0] = time.monotonic()
            if slot[2] is not None:
                raise SourceError(slot[2])
            return slot[1]


# --------------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------------
class Api:
    def __init__(self, args):
        self.a = args
        self.src = Source(args)
        self.cache = TTLCache()
        m = args.manifest
        self.manifest = [m] if m else ["hw/results/quality/manifest.csv", "hidden_eval/manifest.csv",
                                       "hw/hidden_eval/manifest.csv"]

    def gpu(self):
        def load():
            if self.a.fake_gpu:
                return fake_gpus()
            g = parse_gpus(self.src.nvidia_smi())
            if not g:
                raise SourceError("nvidia-smi returned no GPU")
            return g
        gpus = self.cache.get("gpu", GPU_TTL, load)
        return {"gpus": gpus, "fake": bool(self.a.fake_gpu), "utc": utc_now()}

    def train(self):
        return self.cache.get("train", FILE_TTL, lambda: self.src.program("train"))

    def eval(self):
        return self.cache.get("eval", FILE_TTL, lambda: self.src.program("eval", manifest=self.manifest))

    def meta(self):
        m = self.cache.get("meta", FILE_TTL, lambda: self.src.program("meta"))
        sha = m.get("evidence_sha")
        return {"utc": utc_now(), "nonce": self.a.nonce, "tag": self.a.tag,
                "phase": m.get("phase"), "evidence_sha": sha, "commit": sha,
                "source": "root" if self.src.local else "ssh",
                "fake_gpu": bool(self.a.fake_gpu)}


def make_handler(api: Api, vast_image):
    routes = {"/api/gpu": api.gpu, "/api/train": api.train, "/api/eval": api.eval, "/api/meta": api.meta}

    class Handler(BaseHTTPRequestHandler):
        server_version = "CoolerCheckDashboard/1"
        protocol_version = "HTTP/1.1"

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            if path in ("/", "/index.html"):
                try:
                    return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    return self._json(500, {"error": "index.html missing"})
            if path == "/vast.jpg":
                return self._vast()
            if path == "/api/health":
                return self._json(200, {"status": "ok"})
            fn = routes.get(path)
            if fn is None:
                return self._json(404, {"error": "not found"})
            try:
                return self._json(200, fn())
            except SourceError as e:
                return self._json(502, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"error": f"{type(e).__name__}: {e}"[:300]})

        def _vast(self):
            p = Path(vast_image).expanduser() if vast_image else None
            try:
                data = p.read_bytes() if p and p.is_file() else b""
            except OSError:
                data = b""
            if not data:
                return self._json(404, {"error": "no vast image yet"})
            ctype = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
            return self._send(200, data, ctype)

        def log_message(self, fmt, *args):  # quiet: only non-2xx
            if len(args) >= 2 and str(args[1])[:1] in ("2", "3"):
                return
            sys.stderr.write(f"{utc_now()} {self.address_string()} {fmt % args}\n")

    return Handler


def build_parser():
    ap = argparse.ArgumentParser(
        prog="server.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_argument_group("source (exactly one of --remote / --root)")
    src.add_argument("--remote", help="user@host of the rented machine (ssh)")
    src.add_argument("--port", type=int, help="ssh port of the rented machine")
    src.add_argument("--ssh-key", help="private key file for ssh (-i); never printed or copied")
    src.add_argument("--root", help="rehearsal/test: local folder used instead of the remote $HOME "
                                    "(ROOT/hw/PHASE, ROOT/hw/results/..., ROOT/evidence)")
    src.add_argument("--fake-gpu", action="store_true",
                     help="with --root only: synthetic GPU values labelled FAKE when there is no nvidia-smi")
    ap.add_argument("--manifest", help="manifest.csv path on the source, relative to its $HOME or absolute "
                                       "(default: first of hw/results/quality/, hidden_eval/, hw/hidden_eval/)")
    ap.add_argument("--vast-image", default=str(HERE / "runtime" / "vast.jpg"),
                    help="image written by scripts/vast_capture.py (default: dashboard/runtime/vast.jpg)")
    ap.add_argument("--listen", type=int, default=8765, help="HTTP port (default 8765)")
    ap.add_argument("--bind", default="127.0.0.1", help="HTTP bind address (default 127.0.0.1)")
    ap.add_argument("--nonce", default=_NONCE, help=f"shown in the header (default {_NONCE})")
    ap.add_argument("--tag", default=_TAG, help=f"machine label (default {_TAG})")
    return ap


def check_args(ap, a):
    if bool(a.remote) == bool(a.root):
        ap.error("give exactly one of --remote user@host or --root DIR")
    if a.remote and not REMOTE_RE.match(a.remote):
        ap.error("--remote must look like user@host (letters, digits, . _ -)")
    if a.fake_gpu and not a.root:
        ap.error("--fake-gpu is only allowed with --root (rehearsal), never against the rented machine")
    if a.port is not None and not 1 <= a.port <= 65535:
        ap.error("--port must be 1-65535")
    if a.port and a.root:
        ap.error("--port only applies to --remote")
    if not 1 <= a.listen <= 65535:
        ap.error("--listen must be 1-65535")
    if a.root and not Path(a.root).expanduser().is_dir():
        ap.error(f"--root {a.root} is not a directory")
    if a.ssh_key and not Path(a.ssh_key).expanduser().is_file():
        ap.error("--ssh-key file not found")
    if a.manifest and ("\n" in a.manifest or "\x00" in a.manifest):
        ap.error("--manifest has invalid characters")


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    check_args(ap, a)
    api = Api(a)
    httpd = ThreadingHTTPServer((a.bind, a.listen), make_handler(api, a.vast_image))
    httpd.daemon_threads = True
    where = f"root={api.src.base}" if api.src.local else f"ssh {a.remote}" + (f" -p {a.port}" if a.port else "")
    print(f"{utc_now()} dashboard on http://{a.bind}:{httpd.server_address[1]}/ · {where}"
          f"{' · FAKE GPU' if a.fake_gpu else ''}", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        api.src.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
