#!/usr/bin/env python3
"""Validation evaluation (phase eval · spec M3): own validation split only, never the hidden set.

  python3 ai/eval/eval_val.py --sweep                       # in-process, pick conf_threshold on val (best.pt)
  python3 ai/eval/eval_val.py --url http://127.0.0.1:8080 --model baseline|trained   # via NGINX, append jsonl
  python3 ai/eval/eval_val.py --report                      # metrics of baseline / trained for COMPARE.md

Files (default root ~/hw): data/valid/{images,labels} · results/train/{split.json,train-config.json,
weights/,val_predictions.jsonl,val_sweep.json}. truth = per-class box count from the label files.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import CLASSES, TAG, answer_from_boxes, metrics, order, utc_ms  # noqa: E402

HOME_HW = Path(os.environ.get("HW_HOME", str(Path.home() / "hw")))
URL = "http://127.0.0.1:8080"
CONCURRENCY = 4
TIMEOUT_S = 60
THRESHOLDS = [round(0.10 + 0.05 * i, 2) for i in range(17)]  # 0.10 … 0.90
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def load_split(train_dir: Path) -> list[str]:
    return [str(r["id"]) for r in json.loads((train_dir / "split.json").read_text())["val"]]


def find_image(data_dir: Path, item_id: str) -> Path | None:
    for ext in IMG_EXTS:
        p = data_dir / "valid" / "images" / f"{item_id}{ext}"
        if p.is_file():
            return p
    return None


def load_truth(data_dir: Path, item_id: str) -> dict:
    """label file (cls cx cy w h) -> {'cola','fanta','sprite'} box counts (class ids 0/1/2)."""
    t = {k: 0 for k in CLASSES}
    lbl = data_dir / "valid" / "labels" / f"{item_id}.txt"
    if lbl.is_file():
        for line in lbl.read_text().splitlines():
            parts = line.split()
            if parts:
                c = int(float(parts[0]))
                if 0 <= c < len(CLASSES):
                    t[CLASSES[c]] += 1
    return t


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


# ---------------------------------------------------------------- (1) sweep
def predict_boxes(weights: Path, paths: list[Path], imgsz: int, device) -> list[list[dict]]:
    from ultralytics import YOLO
    model = YOLO(str(weights))
    out = []
    for p in paths:
        res = model.predict(str(p), imgsz=imgsz, conf=0.10, device=device, verbose=False)[0]
        names = res.names
        boxes = [{"cls": names[int(c)], "conf": float(s)}
                 for c, s in zip(res.boxes.cls.tolist(), res.boxes.conf.tolist())]
        out.append(boxes)
    return out


def sweep(a) -> int:
    train_dir = Path(a.results).expanduser() / "train"
    data_dir = Path(a.data).expanduser()
    cfg_path = train_dir / "train-config.json"
    cfg = json.loads(cfg_path.read_text())
    imgsz = int(a.imgsz or cfg.get("image_size", 960))
    ids = load_split(train_dir)
    paths, truths = [], []
    for i in ids:
        p = find_image(data_dir, i)
        if p is None:
            raise SystemExit(f"val image not found: {i}")
        paths.append(p)
        truths.append(load_truth(data_dir, i))
    print(f"[eval_val] sweep on {len(ids)} val images imgsz={imgsz}", flush=True)
    result = {"tag": TAG, "n": len(ids), "imgsz": imgsz, "models": {}}
    for name in ("baseline", "best"):
        w = train_dir / "weights" / f"{name}.pt"
        if not w.is_file():
            print(f"[eval_val] skip {name}: {w} missing", flush=True)
            continue
        boxes = predict_boxes(w, paths, imgsz, a.device)
        rows_by_thr = {}
        for thr in THRESHOLDS:
            rows = [{"answer": answer_from_boxes(b, thr), "truth": t} for b, t in zip(boxes, truths)]
            rows_by_thr[f"{thr:.2f}"] = metrics(rows)
        result["models"][name] = rows_by_thr
        print(f"[eval_val] {name}: " + " ".join(f"{k}={v['status_agreement']}" for k, v in rows_by_thr.items()), flush=True)
    if "best" not in result["models"]:
        raise SystemExit("best.pt missing: cannot choose conf_threshold")
    sa = result["models"]["best"]
    chosen = max(THRESHOLDS, key=lambda t: (sa[f"{t:.2f}"]["status_agreement"] or 0.0, -t))  # ties -> lowest
    result["conf_threshold"] = chosen
    result["selected_by"] = "max status_agreement of best.pt on val (ties: lowest threshold)"
    (train_dir / "val_sweep.json").write_text(json.dumps(result, indent=2) + "\n")
    cfg["conf_threshold"] = chosen
    cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    print(f"[eval_val] conf_threshold = {chosen} -> train-config.json, val_sweep.json", flush=True)
    return 0


# ---------------------------------------------------------------- (2) via NGINX
async def one(session, aiohttp, url, model, item_id, path, truth, parse_response) -> dict:
    rec = {"tag": TAG, "id": item_id, "model": model, "request_id": None, "x_upstream": None,
           "t_send": utc_ms(), "t_recv": None, "status": 0, "raw": {}, "answer": None,
           "truth": truth, "error": None}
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
        rec["raw"], rec["answer"], rec["error"] = raw or {}, ans, err
    except asyncio.TimeoutError:
        rec["t_recv"], rec["status"], rec["error"] = utc_ms(), 0, f"timeout {TIMEOUT_S}s"
    except Exception as exc:
        rec["t_recv"], rec["status"], rec["error"] = utc_ms(), 0, f"{type(exc).__name__}: {exc}"
    return rec


async def run_url(a) -> int:
    import aiohttp
    from ai.eval.eval_hidden import parse_response
    train_dir = Path(a.results).expanduser() / "train"
    data_dir = Path(a.data).expanduser()
    key = os.environ.get("AI_API_KEY", "")
    if not key:
        raise SystemExit("AI_API_KEY is not set")
    ids = order(load_split(train_dir))
    out = Path(a.out).expanduser() if a.out else train_dir / "val_predictions.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    url = a.url.rstrip("/") + "/v1/count"
    sem, lock = asyncio.Semaphore(CONCURRENCY), asyncio.Lock()
    done = bad = 0
    t0 = time.time()
    with open(out, "a", encoding="utf-8") as fh:
        async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=TIMEOUT_S),
                connector=aiohttp.TCPConnector(limit=CONCURRENCY),
                headers={"Authorization": f"Bearer {key}"}) as session:
            async def work(i):
                nonlocal done, bad
                p = find_image(data_dir, i)
                truth = load_truth(data_dir, i)
                async with sem:
                    if p is None:
                        rec = {"tag": TAG, "id": i, "model": a.model, "request_id": None, "x_upstream": None,
                               "t_send": utc_ms(), "t_recv": utc_ms(), "status": 0, "raw": {}, "answer": None,
                               "truth": truth, "error": "image file not found"}
                    else:
                        rec = await one(session, aiohttp, url, a.model, i, p, truth, parse_response)
                async with lock:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    bad += rec["error"] is not None
                    if done % 50 == 0 or done == len(ids):
                        print(f"[eval_val] {a.model} {done}/{len(ids)} errors={bad} {time.time() - t0:.0f}s", flush=True)
            await asyncio.gather(*(work(i) for i in ids))
    print(f"[eval_val] appended {done} lines ({bad} errors) -> {out}", flush=True)
    return 0


# ---------------------------------------------------------------- (3) report
def report(a) -> int:
    path = Path(a.out).expanduser() if a.out else Path(a.results).expanduser() / "train" / "val_predictions.jsonl"
    rows = read_jsonl(path)
    if not rows:
        raise SystemExit(f"no rows in {path}")
    for model in ("baseline", "trained"):
        # one line per id: keep the last line if a run was appended twice
        last = {r["id"]: r for r in rows if r.get("model") == model}
        if not last:
            print(f"{model}: (no rows)")
            continue
        m = metrics(last.values())
        errs = sum(1 for r in last.values() if r.get("error"))
        print(f"{model}: n={m['n']} errors={errs} status_agreement={m['status_agreement']} "
              f"wape_cola={m['wape_cola']} wape_fanta={m['wape_fanta']} wape_sprite={m['wape_sprite']} "
              f"wape_total={m['wape_total']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--url", default=None, help=f"NGINX base url, e.g. {URL}")
    ap.add_argument("--model", choices=("baseline", "trained"))
    ap.add_argument("--results", default=str(HOME_HW / "results"))
    ap.add_argument("--data", default=str(HOME_HW / "data"))
    ap.add_argument("--out", default=None, help="val_predictions.jsonl path (default <results>/train/...)")
    ap.add_argument("--imgsz", type=int, default=None, help="default: image_size of train-config.json")
    ap.add_argument("--device", default=0)
    a = ap.parse_args(argv)
    if a.sweep:
        return sweep(a)
    if a.url:
        if not a.model:
            ap.error("--url needs --model baseline|trained")
        return asyncio.run(run_url(a))
    if a.report:
        return report(a)
    ap.error("choose --sweep, --url ... --model ..., or --report")


if __name__ == "__main__":
    sys.exit(main())
