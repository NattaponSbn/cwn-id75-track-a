#!/usr/bin/env python3
"""Quality evaluation on the hidden set (spec/README.md "การวัดคุณภาพบนชุดวัดผลลับ", track A).

  python3 ai/eval/eval_hidden.py --hidden ~/hidden_eval --manifest ~/hidden_eval/manifest.csv \
      --model trained --out ~/hw/results/quality/predictions.jsonl

* ids come from manifest.csv, sent in ORDER (hw.order), 4 requests in flight (semaphore)
* 1 request per item, NO retry, timeout 60 s; always via NGINX http://127.0.0.1:8080/v1/count
* exactly one line per id (schema of predictions.jsonl); each line flushed at once (dashboard reads progress)
* failure (status != 200 / timeout / unparsable / answer != answer_from_boxes(raw)) -> answer null + error
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import TAG, answer_from_boxes, order, utc_ms  # noqa: E402

URL = "http://127.0.0.1:8080/v1/count"
CONCURRENCY = 4
TIMEOUT_S = 60
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", "")


def read_manifest(path: Path) -> list[str]:
    with open(path, newline="", encoding="utf-8") as f:
        ids = [str(r["id"]).strip() for r in csv.DictReader(f) if str(r.get("id", "")).strip()]
    if len(set(ids)) != len(ids):
        raise SystemExit("manifest has duplicate ids")
    return ids


def find_image(hidden: Path, item_id: str) -> Path | None:
    for ext in EXTS:
        p = hidden / f"{item_id}{ext}"
        if p.is_file():
            return p
    found = sorted(hidden.glob(f"{item_id}.*"))
    return found[0] if found else None


def parse_response(status: int, body: bytes) -> tuple[dict | None, dict | None, str | None]:
    """-> (raw, answer, error) from the HTTP status and body."""
    if status != 200:
        return None, None, f"http {status}"
    try:
        data = json.loads(body)
        raw = data["raw"]
        boxes, thr = raw["boxes"], float(raw["conf_threshold"])
        expect = answer_from_boxes(boxes, thr)
    except Exception as exc:
        return None, None, f"unparsable response: {type(exc).__name__}: {exc}"
    if data.get("answer") != expect:
        return raw, None, f"answer mismatch: server={data.get('answer')} recomputed={expect}"
    return raw, expect, None


async def one(session, aiohttp, url, model, item_id, path: Path | None) -> dict:
    rec = {"tag": TAG, "id": item_id, "model": model, "request_id": None, "x_upstream": None,
           "t_send": utc_ms(), "t_recv": None, "status": 0, "raw": {}, "answer": None, "error": None}
    if path is None:
        rec["t_recv"] = utc_ms()
        rec["error"] = "image file not found"
        return rec
    try:
        form = aiohttp.FormData()
        form.add_field("file", path.read_bytes(), filename=path.name,
                       content_type="image/png" if path.suffix.lower() == ".png" else "image/jpeg")
        async with session.post(url, data=form) as resp:
            rec["status"] = resp.status
            rec["request_id"] = resp.headers.get("X-Request-Id")
            rec["x_upstream"] = resp.headers.get("X-Upstream")
            body = await resp.read()
        rec["t_recv"] = utc_ms()
        raw, ans, err = parse_response(rec["status"], body)
        rec["raw"] = raw or {}
        rec["answer"], rec["error"] = ans, err
    except asyncio.TimeoutError:
        rec["t_recv"] = utc_ms()
        rec["status"], rec["error"] = 0, f"timeout {TIMEOUT_S}s"
    except Exception as exc:
        rec["t_recv"] = utc_ms()
        rec["status"], rec["error"] = 0, f"{type(exc).__name__}: {exc}"
    return rec


async def run(args) -> int:
    import aiohttp
    hidden = Path(args.hidden).expanduser()
    manifest = Path(args.manifest).expanduser() if args.manifest else hidden / "manifest.csv"
    if not manifest.is_file() and not args.manifest:
        manifest = Path("manifest.csv")
    ids = order(read_manifest(manifest))
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(CONCURRENCY)
    lock = asyncio.Lock()
    done = bad = 0
    timeout = aiohttp.ClientTimeout(total=TIMEOUT_S)
    conn = aiohttp.TCPConnector(limit=CONCURRENCY)
    key = os.environ.get("AI_API_KEY") or os.environ.get("API_KEY") or ""  # bearer key for NGINX; env only, never in files
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    t0 = time.time()
    with open(out, "w", encoding="utf-8") as fh:
        async with aiohttp.ClientSession(timeout=timeout, connector=conn, headers=headers) as session:
            async def work(item_id):
                nonlocal done, bad
                async with sem:
                    rec = await one(session, aiohttp, args.url, args.model, item_id, find_image(hidden, item_id))
                async with lock:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    bad += rec["error"] is not None
                    if done % 10 == 0 or done == len(ids):
                        print(f"[eval_hidden] {done}/{len(ids)} errors={bad} {time.time() - t0:.0f}s", flush=True)

            # tasks are created in ORDER; the semaphore admits them FIFO, so requests start in ORDER
            await asyncio.gather(*(work(i) for i in ids))
    print(f"[eval_hidden] wrote {done} lines ({bad} errors) -> {out}", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hidden", default="~/hidden_eval")
    ap.add_argument("--manifest", default=None, help="default: <hidden>/manifest.csv")
    ap.add_argument("--model", choices=("baseline", "trained"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--url", default=URL, help="always NGINX; override only for tests")
    return asyncio.run(run(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
