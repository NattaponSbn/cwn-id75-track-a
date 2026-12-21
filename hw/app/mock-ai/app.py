"""CoolerCheck mock upstream (mock-ai-0 / mock-ai-1) · contract = DESIGN §5 / §7 ส่วนที่ 3.

ผลมาจากชื่อไฟล์ a<cola>_f<fanta>_s<sprite>[_...].<ext> · ชื่อแบบอื่น = 8/8/8
`poison` → 500 เสมอ · `fail2` → 500 เมื่อ X-Attempt ∈ {1,2} · ไม่คืนสถานะ (สถานะคิดที่เว็บ)
"""
import asyncio
import hashlib
import os
import random
import re
import socket
from typing import Optional

from fastapi import FastAPI, File, Header, UploadFile
from fastapi.responses import JSONResponse

NAME_RE = re.compile(r"^a(\d+)_f(\d+)_s(\d+)(?:_.*)?\.[A-Za-z]+$")
DEFAULT_COUNTS = (8, 8, 8)
MAX_COUNT = 999
CONF_THRESHOLD = 0.25
IMGSZ = 640
IMG_W, IMG_H = 1920, 1080
CLASSES = (("cola", "coca-cola"), ("fanta", "fanta"), ("sprite", "sprite"))

app = FastAPI(title="CoolerCheck mock-ai")


def server_id() -> str:
    return os.environ.get("SERVER_ID") or socket.gethostname()


def api_key() -> str:
    return os.environ.get("AI_API_KEY", "")


def delay_seconds() -> float:
    try:
        return max(0.0, float(os.environ.get("MOCK_DELAY_MS", "200")) / 1000.0)
    except ValueError:
        return 0.2


def basename(filename: Optional[str]) -> str:
    name = (filename or "").replace("\\", "/")
    return name.rsplit("/", 1)[-1]


def parse_counts(name: str) -> dict:
    m = NAME_RE.match(name)
    if m:
        vals = tuple(int(g) for g in m.groups())
        if all(0 <= v <= MAX_COUNT for v in vals):
            return dict(zip(("cola", "fanta", "sprite"), vals))
    return dict(zip(("cola", "fanta", "sprite"), DEFAULT_COUNTS))


def parse_attempt(value: Optional[str]) -> int:
    try:
        return int(value) if value not in (None, "") else 1
    except ValueError:
        return 1


def synth_boxes(name: str, answer: dict) -> list:
    """กรอบสังเคราะห์ (กำหนดได้จากชื่อไฟล์) · ทุกกรอบ conf ∈ [0.30,0.99] ≥ threshold
    ดังนั้นจำนวนกรอบต่อคลาส = answer พอดี · xyxy เป็นจำนวนเต็มภายใน 1920×1080"""
    rng = random.Random(int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:8], 16))
    boxes = []
    for key, cls in CLASSES:
        for _ in range(answer[key]):
            w = rng.randint(40, 160)
            h = rng.randint(80, 320)
            x1 = rng.randint(0, IMG_W - 1 - w)
            y1 = rng.randint(0, IMG_H - 1 - h)
            conf = round(rng.uniform(0.30, 0.99), 4)
            conf = min(0.99, max(0.30, conf))
            boxes.append({"cls": cls, "conf": conf, "xyxy": [x1, y1, x1 + w, y1 + h]})
    return boxes


def error(status: int, msg: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": msg, "server": server_id()})


@app.get("/health")
async def health():
    return {"status": "ok", "server": server_id()}


@app.post("/v1/count")
async def count(
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(default=None),
    x_attempt: Optional[str] = Header(default=None),
):
    key = api_key()
    if not key or authorization != f"Bearer {key}":
        return error(401, "unauthorized")

    await file.read()  # consume body (ไม่ใช้เนื้อภาพในโหมดจำลอง)
    await asyncio.sleep(delay_seconds())

    name = basename(file.filename)
    if "poison" in name:
        return error(500, "mock poison")
    if "fail2" in name and parse_attempt(x_attempt) in (1, 2):
        return error(500, "mock fail2")

    answer = parse_counts(name)
    return {
        "server": server_id(),
        "raw": {
            "boxes": synth_boxes(name, answer),
            "conf_threshold": CONF_THRESHOLD,
            "imgsz": IMGSZ,
        },
        "answer": answer,
    }
