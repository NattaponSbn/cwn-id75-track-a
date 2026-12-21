"""ค่ากลางและตรรกะร่วมของฝั่ง AI (CoolerCheck · โจทย์ 10 · แทร็ก A).

- TAG / NONCE / SEED / order(ids) ตาม spec/README.md 'ค่าที่ได้จาก nonce'
- utc_ms() เวลา UTC ISO 8601 ละเอียดมิลลิวินาที (เช่น 2026-12-20T08:15:30.123Z)
- answer_from_boxes / status (R1–R4 + G7 ตาม DESIGN §6.6 · BUG_MODE=0) / metrics ตาม spec §6
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Mapping, Sequence

TAG = "hw-75a-btmz8o"
NONCE = "btmz8o4n23gt"
SEED = int(hashlib.sha256(NONCE.encode()).hexdigest()[:8], 16)  # = 4000224726

# ชื่อคลาสในเฉลยดิบ → ค่าที่ใช้ในโจทย์ · เลขคลาสใน data.yaml ตามลำดับนี้ (0 1 2)
CLASS_MAP = {"coca-cola": "cola", "fanta": "fanta", "sprite": "sprite"}
RAW_CLASSES = ["coca-cola", "fanta", "sprite"]
CLASSES = ["cola", "fanta", "sprite"]

STATUS_RANK = {"OK": 0, "WARN": 1, "ALERT": 2, "INVALID": 3}  # G7: INVALID > ALERT > WARN > OK


def order(ids: Iterable) -> list:
    """ORDER = sorted(IDS, key=sha256(f'{NONCE}:{i}'))."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())


def utc_ms(dt: datetime | None = None) -> str:
    """เวลา UTC รูปแบบ '2026-12-20T08:15:30.123Z'."""
    dt = (dt or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _class_name(c) -> str | None:
    """รับชื่อดิบ ('coca-cola') ชื่อโจทย์ ('cola') หรือเลขคลาส (0/1/2) → ชื่อโจทย์."""
    if isinstance(c, bool):
        return None
    if isinstance(c, (int,)) or (isinstance(c, float) and c.is_integer()):
        i = int(c)
        return CLASSES[i] if 0 <= i < len(CLASSES) else None
    s = str(c).strip().lower()
    if s in CLASS_MAP:
        return CLASS_MAP[s]
    if s in CLASSES:
        return s
    return None


def answer_from_boxes(boxes: Sequence[Mapping], conf_threshold: float) -> dict:
    """answer = จำนวนกรอบที่ conf ≥ conf_threshold ของแต่ละคลาส ({'cola','fanta','sprite'})."""
    ans = {k: 0 for k in CLASSES}
    for b in boxes or []:
        name = _class_name(b.get("cls"))
        if name is None:
            continue
        if float(b.get("conf", 0.0)) >= conf_threshold:
            ans[name] += 1
    return ans


def status(cola: int, fanta: int, sprite: int) -> str:
    """สถานะตาม R1–R4 และ G7 (ตรรกะเดียวกับ DESIGN §6.6 ที่ BUG_MODE=0)."""
    t = cola + fanta + sprite
    n = min(cola, fanta, sprite)
    if t == 0 or t > 45:  # R4 (สำคัญสุด)
        return "INVALID"
    s = "OK" if t >= 20 else "WARN" if t >= 10 else "ALERT"  # R1

    def mx(a: str, b: str) -> str:
        return a if STATUS_RANK[a] >= STATUS_RANK[b] else b

    if n == 0:  # R2
        s = mx(s, "ALERT")
    elif n in (1, 2):  # R3
        s = mx(s, "WARN")
    return s


def status_of(ans: Mapping | None) -> str | None:
    """สถานะจาก dict answer/truth · None เมื่อ answer เป็น null."""
    if ans is None:
        return None
    return status(int(ans.get("cola", 0)), int(ans.get("fanta", 0)), int(ans.get("sprite", 0)))


def round1(num: int | Decimal, den: int | Decimal) -> float | None:
    """num ÷ den × 100 ปัดครึ่งขึ้นทศนิยม 1 ตำแหน่ง · None เมื่อ den = 0."""
    if den == 0:
        return None
    v = (Decimal(num) * 100 / Decimal(den)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(v)


def metrics(rows: Iterable[Mapping]) -> dict:
    """ตัวชี้วัดตาม spec §6 จากแถวที่มี 'answer' (dict หรือ None) และ 'truth' (dict).

    answer = null → นับสถานะไม่ตรง และใช้จำนวน 0 ทุกคลาส.
    คืน {'n', 'status_agreement', 'wape_cola', 'wape_fanta', 'wape_sprite', 'wape_total'}
    (wape เป็น None ถ้าผลรวมเฉลยของคลาสนั้นเป็น 0 · status_agreement None ถ้า n = 0)
    """
    n = match = 0
    err = {k: 0 for k in CLASSES}
    tot = {k: 0 for k in CLASSES}
    err_t = tot_t = 0
    for r in rows:
        truth = r["truth"]
        ans = r.get("answer")
        n += 1
        tv = {k: int(truth.get(k, 0)) for k in CLASSES}
        av = {k: int(ans.get(k, 0)) for k in CLASSES} if ans is not None else {k: 0 for k in CLASSES}
        if ans is not None and status(**av) == status(**tv):
            match += 1
        for k in CLASSES:
            err[k] += abs(av[k] - tv[k])
            tot[k] += tv[k]
        err_t += abs(sum(av.values()) - sum(tv.values()))
        tot_t += sum(tv.values())
    out = {"n": n, "status_agreement": round1(match, n)}
    for k in CLASSES:
        out[f"wape_{k}"] = round1(err[k], tot[k])
    out["wape_total"] = round1(err_t, tot_t)
    return out


__all__ = [
    "TAG", "NONCE", "SEED", "CLASS_MAP", "RAW_CLASSES", "CLASSES", "STATUS_RANK",
    "order", "utc_ms", "answer_from_boxes", "status", "status_of", "round1", "metrics",
]
