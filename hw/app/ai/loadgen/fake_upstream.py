#!/usr/bin/env python3
"""Small local HTTP stand-in for the CoolerCheck NGINX endpoint.

It accepts requests on any path, adds the response headers consumed by the
load generator, and returns a predictable count response after a configurable
delay.  It is intended for local tests only.
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import cycle


class FakeNGINX(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, *, latency_ms: float, error_rate: float,
                 upstreams: tuple[str, ...], seed: int):
        super().__init__(address, Handler)
        self.latency_ms = latency_ms
        self.error_rate = error_rate
        self.upstreams = cycle(upstreams)
        self.upstream_lock = threading.Lock()
        self.rng = random.Random(seed)
        self.rng_lock = threading.Lock()

    def next_upstream(self) -> str:
        with self.upstream_lock:
            return next(self.upstreams)

    def should_error(self) -> bool:
        with self.rng_lock:
            return self.rng.random() < self.error_rate


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return  # Keep load tests quiet; results are written by the client.

    def _serve(self):
        server: FakeNGINX = self.server
        upstream = server.next_upstream()
        time.sleep(server.latency_ms / 1000.0)
        failed = server.should_error()
        request_id = uuid.uuid4().hex
        status = 503 if failed else 200
        payload = (json.dumps({"detail": "simulated upstream error"}) if failed else
                   json.dumps({"count": 0, "detections": [], "raw": {"boxes": [],
                                "conf_threshold": 0.25}})).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Request-Id", request_id)
        self.send_header("X-Upstream", upstream)
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        # Consume request body so persistent HTTP connections remain usable.
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length > 0:
            self.rfile.read(length)
        self._serve()

    def do_GET(self):
        self._serve()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--latency-ms", type=float, default=20.0)
    p.add_argument("--error-rate", type=float, default=0.0,
                   help="probability from 0 to 1 that a request returns HTTP 503")
    p.add_argument("--upstreams", default="127.0.0.1:8101,127.0.0.1:8201",
                   help="comma-separated upstream labels rotated per request")
    p.add_argument("--seed", type=int, default=1, help="seed for reproducible error decisions")
    a = p.parse_args(argv)
    upstreams = tuple(x.strip() for x in a.upstreams.split(",") if x.strip())
    if a.port < 1 or a.port > 65535 or a.latency_ms < 0:
        p.error("port must be 1..65535 and latency-ms must be non-negative")
    if not 0 <= a.error_rate <= 1:
        p.error("error-rate must be between 0 and 1")
    if not upstreams:
        p.error("at least one upstream is required")
    server = FakeNGINX((a.host, a.port), latency_ms=a.latency_ms,
                       error_rate=a.error_rate, upstreams=upstreams, seed=a.seed)
    print(f"fake NGINX listening on http://{a.host}:{a.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
