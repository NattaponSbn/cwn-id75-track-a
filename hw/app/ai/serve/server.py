"""CoolerCheck GPU counting API with a single-threaded micro-batch worker."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import queue
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse


MODEL_PATH = os.getenv("MODEL_PATH", "best.pt")
MODE = os.getenv("MODE", "single").lower()
MAX_BATCH = 1 if MODE == "single" else int(os.getenv("MAX_BATCH", "32"))
MAX_WAIT_MS = float(os.getenv("MAX_WAIT_MS", "5"))
IMGSZ = int(os.getenv("IMGSZ", "640"))
SERVER_ID = os.getenv("SERVER_ID", "gpu")
PORT = int(os.getenv("PORT", "8101"))
API_KEY = os.getenv("API_KEY", "")
FAKE_MODEL = os.getenv("FAKE_MODEL", "0") == "1"
GPU_MEM_FRACTION = float(os.getenv("GPU_MEM_FRACTION", "0"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "32")) * 1024 * 1024
CLASSES = ("coca-cola", "fanta", "sprite")
ANSWER_KEYS = {"coca-cola": "cola", "fanta": "fanta", "sprite": "sprite"}


def _conf_threshold() -> float:
    value = os.getenv("CONF_THRESHOLD")
    if value is not None:
        return float(value)
    config = Path.home() / "hw/results/train/train-config.json"
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
        for key in ("conf_threshold", "conf", "CONF_THRESHOLD"):
            if key in data:
                return float(data[key])
    except (OSError, ValueError, TypeError):
        pass
    return 0.25


CONF_THRESHOLD = _conf_threshold()
if not API_KEY:
    raise SystemExit("API_KEY is not set")
if MODE not in {"single", "micro"}:
    raise SystemExit("MODE must be 'single' or 'micro'")
if MAX_BATCH < 1 or IMGSZ < 1:
    raise SystemExit("MAX_BATCH and IMGSZ must be positive")


class Job:
    def __init__(self, image: np.ndarray, loop: asyncio.AbstractEventLoop):
        self.image = image
        self.loop = loop
        self.future = loop.create_future()


def _resolve(future: asyncio.Future, result: Any = None, error: Exception | None = None) -> None:
    if future.done():
        return
    if error is not None:
        future.set_exception(error)
    else:
        future.set_result(result)


class FakeModel:
    """Stable image-derived detections for API and batching tests."""
    names = {0: CLASSES[0], 1: CLASSES[1], 2: CLASSES[2]}

    def __init__(self) -> None:
        self.batch_sizes: list[int] = []
        self.calls = 0

    def predict(self, images, conf=0.10, imgsz=IMGSZ, verbose=False):
        self.calls += 1
        self.batch_sizes.append(len(images))
        outputs = []
        for image in images:
            digest = hashlib.sha256(np.ascontiguousarray(image).tobytes()).digest()
            height, width = image.shape[:2]
            boxes = []
            # Number, class, and confidence are deterministic for each image.
            for i in range(digest[0] % 7):
                class_id = digest[(i + 1) % len(digest)] % 3
                score = 0.10 + (digest[(i + 9) % len(digest)] / 255.0) * 0.89
                x1 = int(digest[(i + 17) % len(digest)] / 255 * max(1, width - 1))
                y1 = int(digest[(i + 25) % len(digest)] / 255 * max(1, height - 1))
                x2 = min(width, x1 + max(1, width // 5))
                y2 = min(height, y1 + max(1, height // 5))
                boxes.append((class_id, score, [x1, y1, x2, y2]))
            outputs.append(boxes)
        return outputs


class Worker(threading.Thread):
    def __init__(self) -> None:
        super().__init__(name="count-inference-worker", daemon=True)
        self.jobs: queue.Queue[Job | None] = queue.Queue()
        self.ready = threading.Event()
        self.error: str | None = None
        self.model: Any = None
        self.names: dict[int, str] = {}
        self.device = "fake" if FAKE_MODEL else "cpu"

    def _load(self) -> None:
        if FAKE_MODEL:
            self.model = FakeModel()
            self.names = dict(self.model.names)
            return
        import torch
        from ultralytics import YOLO
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        if self.device.startswith("cuda") and 0 < GPU_MEM_FRACTION < 1:
            torch.cuda.set_per_process_memory_fraction(GPU_MEM_FRACTION, 0)
        self.model = YOLO(MODEL_PATH)
        self.model.to(self.device)
        self.names = {int(k): str(v) for k, v in dict(self.model.names).items()}
        dummy = np.zeros((IMGSZ, IMGSZ, 3), dtype=np.uint8)
        self.model.predict([dummy], conf=0.10, imgsz=IMGSZ, verbose=False)

    def _batch(self) -> list[Job] | None:
        first = self.jobs.get()
        if first is None:
            return None
        batch = [first]
        if MODE == "micro":
            deadline = time.monotonic() + MAX_WAIT_MS / 1000
            while len(batch) < MAX_BATCH:
                remaining = deadline - time.monotonic()
                try:
                    job = self.jobs.get(timeout=max(0, remaining)) if remaining > 0 else self.jobs.get_nowait()
                except queue.Empty:
                    break
                if job is None:
                    self.jobs.put(None)
                    break
                batch.append(job)
        return batch

    def _decode_results(self, results: Any, images: list[np.ndarray]) -> list[list[dict[str, Any]]]:
        all_boxes = []
        for idx, result in enumerate(results):
            if FAKE_MODEL:
                entries = result
            else:
                b = result.boxes
                xyxy = b.xyxy.detach().cpu().numpy()
                confs = b.conf.detach().cpu().numpy()
                clss = b.cls.detach().cpu().numpy().astype(int)
                entries = zip(clss, confs, xyxy)
            boxes = []
            for class_id, score, coords in entries:
                class_id, score = int(class_id), float(score)
                name = self.names.get(class_id, "")
                if name not in CLASSES or score < 0.10:
                    continue
                boxes.append({"cls": name, "conf": round(score, 4),
                              "xyxy": [int(round(float(v))) for v in coords]})
            all_boxes.append(boxes)
        return all_boxes

    def run(self) -> None:
        try:
            self._load()
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            self.ready.set()
            return
        self.ready.set()
        while True:
            batch = self._batch()
            if batch is None:
                return
            try:
                results = self.model.predict([job.image for job in batch], conf=0.10,
                                             imgsz=IMGSZ, verbose=False)
                detections = self._decode_results(results, [job.image for job in batch])
                for job, boxes in zip(batch, detections):
                    answer = {"cola": 0, "fanta": 0, "sprite": 0}
                    for box in boxes:
                        if box["conf"] >= CONF_THRESHOLD:
                            answer[ANSWER_KEYS[box["cls"]]] += 1
                    payload = {"server": SERVER_ID,
                               "raw": {"boxes": boxes, "conf_threshold": CONF_THRESHOLD, "imgsz": IMGSZ},
                               "answer": answer}
                    job.loop.call_soon_threadsafe(_resolve, job.future, payload, None)
            except Exception as exc:
                for job in batch:
                    job.loop.call_soon_threadsafe(_resolve, job.future, None, exc)


worker = Worker()


@asynccontextmanager
async def lifespan(_: FastAPI):
    worker.start()
    await asyncio.to_thread(worker.ready.wait)
    if worker.error:
        raise RuntimeError(f"model startup failed: {worker.error}")
    yield
    worker.jobs.put(None)
    await asyncio.to_thread(worker.join, 5)


app = FastAPI(title="CoolerCheck count API", lifespan=lifespan)


@app.middleware("http")
async def auth_before_body(request: Request, call_next):
    if request.url.path.startswith("/v1/"):
        auth = request.headers.get("authorization", "")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(token.strip(), API_KEY):
            return JSONResponse({"detail": "missing or invalid API key"}, status_code=401,
                                headers={"WWW-Authenticate": "Bearer"})
    return await call_next(request)


@app.get("/health")
async def health():
    ready = worker.ready.is_set() and worker.error is None and worker.is_alive()
    return JSONResponse({"status": "ready" if ready else "not_ready", "server": SERVER_ID,
                         "mode": MODE, "max_batch": MAX_BATCH, "model": MODEL_PATH,
                         "conf_threshold": CONF_THRESHOLD}, status_code=200 if ready else 503)


def _decode(data: bytes):
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)


@app.post("/v1/count")
async def count(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file too large")
    image = await asyncio.to_thread(_decode, data) if data else None
    if image is None:
        raise HTTPException(400, "file is not a readable image")
    job = Job(image, asyncio.get_running_loop())
    worker.jobs.put(job)
    try:
        return await job.future
    except Exception as exc:
        raise HTTPException(500, f"inference failed: {type(exc).__name__}") from exc
