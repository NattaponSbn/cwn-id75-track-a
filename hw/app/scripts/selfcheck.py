#!/usr/bin/env python3
"""selfcheck.py · ตรวจตัวเองก่อนส่ง (CoolerCheck · โจทย์ 10 · แทร็ก A) รันบนเครื่องเรา

  python3 scripts/selfcheck.py --results ../results --evidence ~/evidence-live --repo .. \\
      [--release-dir ~/release-assets] [--capture-log dashboard/runtime/capture.log] [--json report.json]

  --results DIR     hw/results (สำเนาที่คัดลอกกลับจากเครื่องเช่า ห้ามแก้)
  --evidence DIR    clone ของ branch evidence-live (ที่มี evidence/live/) หรือโฟลเดอร์ evidence/live เอง
  --repo DIR        root ของ repository (README.md · submission.json · hw/ · git สำหรับสแกนความลับทุก branch)
  --release-dir DIR โฟลเดอร์ที่มีไฟล์ asset ของ Release hw-final (best.pt · baseline.pt)

พิมพ์ 1 บรรทัดต่อข้อ: PASS / FAIL / WARN / SKIP + รหัส K + เหตุผลและตัวเลข
  SKIP = ไฟล์ที่ต้องใช้ยังไม่มี หรือตรวจจากไฟล์ไม่ได้ (ไม่ใช่ PASS) · WARN = ไม่ใช่ธงแดงแต่ควรดู
exit code = จำนวน FAIL (สูงสุด 255) · ไม่ใช้ GPU / อินเทอร์เน็ต / Vast.ai · Python stdlib เท่านั้น
ไม่อ่านเนื้อหาไฟล์ storage state (ตรวจจากชื่อไฟล์เท่านั้น) · ไม่พิมพ์ค่าความลับ (พิมพ์แบบปิดบัง)

นิยามที่ใช้ (spec/README.md): K1 hash chain ตาม ref/t0_kit/recorder.py (prev_hash = sha256 ของบรรทัดก่อนหน้า
ไม่รวม '\\n' · บรรทัดแรก = '0'*64 · static.recorder_sha256) · K10 คำนวณอิสระจาก loadgen_raw.jsonl
(ไม่พึ่ง summarize.py · แล้วเทียบ summarize.py อีกข้อเป็น WARN) · K3 ใช้ last_push_ok_utc ใน heartbeat และเวลา commit
ของ recorder ใน clone (เวลา push ฝั่ง GitHub ตรวจออฟไลน์ไม่ได้) · K9 คำนวณ answer ซ้ำด้วย ai/common/hw.py answer_from_boxes()
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import gzip
import hashlib
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
import traceback
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
try:
    from ai.common import hw as HW  # TAG NONCE SEED answer_from_boxes CLASSES
    HW_ERR = None
except Exception as _e:  # noqa: BLE001
    HW, HW_ERR = None, _e

RECORDER_SHA256 = "954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a"
DEFAULT_TAG = getattr(HW, "TAG", "hw-75a-btmz8o")
DEFAULT_NONCE = getattr(HW, "NONCE", "btmz8o4n23gt")
DEFAULT_EXAMINEE = "75a"
DEFAULT_PROBLEM = 10
DEFAULT_REPO_NAME = "cwn-id75-track-a"
GPU0_PORTS = {8101, 8102, 8103, 8104}
GPU1_PORTS = {8201, 8202, 8203, 8204}
LEVELS_A = [1, 2, 4, 8, 16, 32, 48, 64, 96, 128, 192, 256]
SLO_P95_MS = 1000           # spec/10 §8 (ตรงกับ ai/loadgen/summarize.py)
WARMUP_US = 10_000_000
MEASURE_US = 60_000_000
TOL = 0.01                  # K10 ≤ 1 %
MIN = 60_000_000            # 1 นาทีเป็น µs
EXPECTED_ASSETS = ("best.pt", "baseline.pt")
MACHINE_FILES = (           # ไฟล์ที่ต้องเขียนบนเครื่องเช่า (ขั้นที่ 3) → ต้องมี sha256 ใน heartbeat
    "train/split.json", "train/train-log.csv", "train/val-log.csv", "train/train-config.json",
    "train/val_predictions.jsonl", "quality/baseline_predictions.jsonl", "quality/predictions.jsonl",
    "serving/loadgen_raw.jsonl", "serving/nginx_access.log", "serving/nginx_error.log",
    "serving/failover_timeline.json",
)
SECRET_KEYS = ("extra_env", "jupyter_token", "onstart", "ssh_key")
KB, MB = 1024, 1024 * 1024
ISO_MS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ISO = re.compile(r"^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:[.,](\d{1,9}))?\s*(Z|z|UTC|[+-]\d\d:?\d\d)?$")


# =============================================================================== report
class Report:
    def __init__(self, verbose: bool = False):
        self.items: list[dict] = []
        self.verbose = verbose

    def add(self, status: str, code: str, title: str, reason: str, details=None):
        self.items.append({"status": status, "code": code, "title": title, "reason": reason,
                           "details": list(details or [])})
        print(f"{status:<4}  {code:<4} {title}: {reason}", flush=True)
        for d in (details or [])[: (50 if self.verbose else 5)]:
            print(f"            · {d}", flush=True)
        if details and len(details) > 5 and not self.verbose:
            print(f"            · … อีก {len(details) - 5} รายการ (ใช้ --verbose)", flush=True)

    def count(self, status: str) -> int:
        return sum(1 for i in self.items if i["status"] == status)


def guard(rep: Report, code: str, title: str):
    """decorator: ข้อที่ตรวจแล้ว selfcheck เองล้ม → FAIL (ไม่ใช่ PASS) พร้อมสาเหตุ"""
    def deco(fn):
        def run(*a, **kw):
            try:
                return fn(*a, **kw)
            except Exception as e:  # noqa: BLE001
                tb = traceback.format_exc().strip().splitlines()[-1]
                rep.add("FAIL", code, title, f"selfcheck ตรวจไม่สำเร็จ ({type(e).__name__}: {e}) · {tb}")
        return run
    return deco


# =============================================================================== helpers
def parse_us(v) -> int | None:
    """เวลา → µs ตั้งแต่ epoch (จำนวนเต็ม ไม่มีความคลาดของ float) · ISO 8601 / epoch วินาที / epoch ms"""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        return int(round(x * 1e6)) if abs(x) < 1e11 else int(round(x * 1e3))
    s = str(v).strip()
    if re.fullmatch(r"\d+(\.\d+)?", s):
        try:
            d = Decimal(s)
        except InvalidOperation:
            return None
        return int(d * 1_000_000) if d < Decimal(10) ** 11 else int(d * 1000)
    m = _ISO.match(s)
    if not m:
        return None
    y, mo, d, h, mi, se = (int(m.group(i)) for i in range(1, 7))
    frac = int((m.group(7) or "").ljust(6, "0")[:6] or 0)
    tz = m.group(8)
    off = timedelta(0)
    if tz and tz not in ("Z", "z", "UTC"):
        sign = 1 if tz[0] == "+" else -1
        t = tz[1:].replace(":", "")
        off = sign * timedelta(hours=int(t[:2]), minutes=int(t[2:]))
    dt = datetime(y, mo, d, h, mi, se, frac, tzinfo=timezone(off))
    return (dt - EPOCH) // timedelta(microseconds=1)


def fmt_us(us: int | None) -> str:
    if us is None:
        return "-"
    return (EPOCH + timedelta(microseconds=us)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def fmt_dur(us: float) -> str:
    s = us / 1e6
    return f"{s / 60:.1f} นาที" if abs(s) >= 120 else f"{s:.1f} วินาที"


def find(base: Path | None, rel: str) -> Path | None:
    """ไฟล์ rel หรือ rel.gz ใต้ base"""
    if base is None:
        return None
    for p in (base / rel, base / (rel + ".gz")):
        if p.is_file():
            return p
    return None


def open_text(p: Path):
    if p.suffix == ".gz":
        return io.TextIOWrapper(gzip.open(p, "rb"), encoding="utf-8", errors="replace")
    return open(p, encoding="utf-8", errors="replace")


def read_jsonl(p: Path) -> tuple[list[dict], list[str]]:
    rows, bad = [], []
    with open_text(p) as fh:
        for i, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                bad.append(f"บรรทัด {i}: JSON ผิด ({e.msg})")
                continue
            if not isinstance(obj, dict):
                bad.append(f"บรรทัด {i}: ไม่ใช่ object")
                continue
            obj["_line"] = i
            rows.append(obj)
    return rows, bad


def read_json(p: Path):
    with open_text(p) as fh:
        return json.load(fh)


def read_csv(p: Path) -> list[dict]:
    with open_text(p) as fh:
        return list(csv.DictReader(fh))


def sha256_file(p: Path, decompress: bool = False) -> str:
    h = hashlib.sha256()
    opener = gzip.open if decompress else open
    with opener(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel_close(rep_v, calc_v, tol=TOL) -> bool:
    if calc_v is None or rep_v is None:
        return calc_v is None and rep_v is None
    try:
        a, b = float(rep_v), float(calc_v)
    except (TypeError, ValueError):
        return False
    if b == 0:
        return abs(a) <= 1e-9
    return abs(a - b) <= tol * abs(b)


def addr_list(s) -> list[str]:
    """$upstream_addr → รายการที่อยู่ ('a, b' เมื่อ NGINX ลองซ้ำ · 'a : b' เมื่อ internal redirect)"""
    if s is None:
        return []
    return [x.strip() for x in re.split(r",|\s:\s", str(s)) if x.strip()]


def norm_addr(s) -> str:
    return ",".join(addr_list(s))


def group_of(addr: str) -> int | None:
    m = re.fullmatch(r"127\.0\.0\.1:(\d+)", addr)
    if not m:
        return None
    p = int(m.group(1))
    return 0 if p in GPU0_PORTS else 1 if p in GPU1_PORTS else None


def mask(s: str) -> str:
    s = s.strip()
    return (s[:6] + "…" + f"({len(s)} ตัว)") if len(s) > 6 else "…"


# =============================================================================== context
class Ctx:
    def __init__(self, a):
        self.a = a
        self.tag, self.nonce, self.examinee = a.tag, a.nonce, a.examinee
        self.R = Path(a.results).expanduser().resolve() if a.results else None
        self.repo = Path(a.repo).expanduser().resolve() if a.repo else None
        self.release = Path(a.release_dir).expanduser().resolve() if a.release_dir else None
        self.live = self._live_dir(a.evidence)
        self.hb = Heartbeat(self.live / "heartbeat.jsonl") if self.live and (self.live / "heartbeat.jsonl").is_file() else None
        self._cache = {}

    @staticmethod
    def _live_dir(e):
        if not e:
            return None
        e = Path(e).expanduser().resolve()
        for c in (e / "evidence" / "live", e / "live", e):
            if (c / "heartbeat.jsonl").is_file() or (c / "TAG").is_file():
                return c
        return e / "evidence" / "live" if (e / "evidence" / "live").is_dir() else None

    def jsonl(self, rel):
        if rel not in self._cache:
            p = find(self.R, rel)
            self._cache[rel] = (p, *read_jsonl(p)) if p else (None, [], [])
        return self._cache[rel]

    def access_log(self):
        if "access" not in self._cache:
            p = find(self.R, "serving/nginx_access.log")
            lines, bad = [], []
            if p:
                with open_text(p) as fh:
                    for i, line in enumerate(fh, 1):
                        line = line.rstrip("\n")
                        if not line.strip():
                            continue
                        f = line.split("|")
                        if len(f) != 9:
                            bad.append(f"บรรทัด {i}: มี {len(f)} ช่อง (ต้อง 9)")
                            continue
                        lines.append({"i": i, "rid": f[0], "msec": parse_us(f[1]), "up": f[2], "status": f[5],
                                      "uri": f[7], "tag": f[8]})
            self._cache["access"] = (p, lines, bad)
        return self._cache["access"]

    def evidence_roots(self) -> list[Path]:
        out = []
        if self.live:
            out.append(self.live.parent if self.live.name == "live" else self.live)
        if self.repo:
            for c in (self.repo / "hw" / "evidence", self.repo / "evidence"):
                if c.is_dir():
                    out.append(c)
                    break
        return out


class Heartbeat:
    """อ่าน heartbeat.jsonl ตามรูปแบบของ ref/t0_kit/recorder.py 1.0-rc1"""

    def __init__(self, path: Path):
        self.path = path
        raw = path.read_bytes()
        self.ends_with_nl = raw.endswith(b"\n")
        parts = raw.split(b"\n")
        if parts and parts[-1] == b"":
            parts.pop()
        self.raw = parts
        self.recs: list[dict | None] = []
        self.bad: list[str] = []
        for i, b in enumerate(parts):
            try:
                r = json.loads(b.decode("utf-8"))
                self.recs.append(r if isinstance(r, dict) else None)
                if not isinstance(r, dict):
                    self.bad.append(f"บรรทัด {i + 1}: ไม่ใช่ object")
            except (UnicodeDecodeError, json.JSONDecodeError) as e:
                self.recs.append(None)
                self.bad.append(f"บรรทัด {i + 1}: {type(e).__name__}")
        self.ok = [(i, r, parse_us(r.get("ts_utc"))) for i, r in enumerate(self.recs) if r]
        self.ok = [(i, r, t) for i, r, t in self.ok if t is not None]
        # ช่วง phase: ลำดับบรรทัดที่ phase เดียวกันต่อกัน → (phase, first_ts, last_ts, next_ts)
        self.segments = []
        for i, r, t in self.ok:
            ph = r.get("phase")
            if self.segments and self.segments[-1]["phase"] == ph:
                self.segments[-1]["last"] = t
            else:
                if self.segments:
                    self.segments[-1]["next"] = t
                self.segments.append({"phase": ph, "first": t, "last": t, "next": None, "first_idx": i})
        # ประวัติ sha256 ของไฟล์
        self.file_hist: dict[str, list[tuple[int, int, str, str]]] = {}
        self.sha_seen: dict[str, list[tuple[int, int, str, str]]] = {}
        for i, r, t in self.ok:
            files = r.get("files") or {}
            if not isinstance(files, dict):
                continue
            for key, v in files.items():
                sha = v.get("sha256") if isinstance(v, dict) else None
                if not sha:
                    continue
                ent = (i, t, sha, r.get("phase"))
                self.file_hist.setdefault(key, []).append(ent)
                self.sha_seen.setdefault(sha, []).append((i, t, key, r.get("phase")))

    def windows(self, phase):
        return [s for s in self.segments if s["phase"] == phase]

    def latest(self, key):
        h = self.file_hist.get(key)
        return h[-1] if h else None

    def first_ts_of_phase(self, phase):
        w = self.windows(phase)
        return w[0]["first"] if w else None

    def phase_at(self, t):
        for s in self.segments:
            end = s["next"] if s["next"] is not None else s["last"]
            if s["first"] <= t < end or (s["next"] is None and s["first"] <= t <= end):
                return s["phase"]
        return None


# =============================================================================== K9 · predictions
PRED_FIELDS = ("tag", "id", "model", "request_id", "x_upstream", "t_send", "t_recv", "status", "raw", "answer", "error")
PRED_FILES = (("quality/predictions.jsonl", "trained"), ("quality/baseline_predictions.jsonl", "baseline"))


def manifest_ids(ctx):
    p = find(ctx.R, "quality/manifest.csv")
    if not p:
        return None, None
    return p, [str(r.get("id", "")).strip() for r in read_csv(p) if str(r.get("id", "")).strip()]


def check_k9_counts(ctx, rep):
    mp, ids = manifest_ids(ctx)
    for rel, model in PRED_FILES:
        title = f"{Path(rel).name} ครบตาม manifest"
        p, rows, bad = ctx.jsonl(rel)
        if mp is None:
            rep.add("SKIP", "K9", title, f"ไม่มี {ctx.R}/quality/manifest.csv")
            continue
        if p is None:
            rep.add("SKIP", "K9", title, f"ยังไม่มีไฟล์ results/{rel}")
            continue
        mids = set(ids)
        got = [str(r.get("id")) for r in rows]
        seen, dup = set(), []
        for i in got:
            if i in seen:
                dup.append(i)
            seen.add(i)
        missing, extra = sorted(mids - seen), sorted(seen - mids)
        mdup = len(ids) - len(mids)
        lines = len(rows) + len(bad)
        det = bad[:]
        det += [f"id ซ้ำ: {d}" for d in dup[:20]] + [f"ขาด id: {m}" for m in missing[:20]] + [f"id นอก manifest: {e}" for e in extra[:20]]
        if mdup:
            det.append(f"manifest.csv มี id ซ้ำ {mdup} รายการ")
        ok = not bad and not dup and not missing and not extra and lines == len(ids) and not mdup
        rep.add("PASS" if ok else "FAIL", "K9", title,
                f"{lines} บรรทัด · manifest {len(ids)} · ซ้ำ {len(dup)} · ขาด {len(missing)} · เกิน {len(extra)} · JSON ผิด {len(bad)}", det)

        # schema
        errs = []
        for r in rows:
            ln = r["_line"]
            miss = [k for k in PRED_FIELDS if k not in r]
            if miss:
                errs.append(f"บรรทัด {ln}: ขาดช่อง {miss}")
                continue
            if r["model"] != model:
                errs.append(f"บรรทัด {ln}: model={r['model']!r} (ต้อง {model!r})")
            if not isinstance(r["status"], int) or isinstance(r["status"], bool):
                errs.append(f"บรรทัด {ln}: status ไม่ใช่ integer")
            for k in ("t_send", "t_recv"):
                if r[k] is not None and not ISO_MS.match(str(r[k])):
                    errs.append(f"บรรทัด {ln}: {k}={r[k]!r} ไม่ใช่ ISO 8601 ms Z")
            if r["t_send"] is None:
                errs.append(f"บรรทัด {ln}: t_send เป็น null")
            if r["request_id"] is not None and not HEX32.match(str(r["request_id"])):
                errs.append(f"บรรทัด {ln}: request_id ไม่ใช่ hex 32 ตัว")
            if r["status"] == 200 and r["request_id"] is None:
                errs.append(f"บรรทัด {ln}: status 200 แต่ request_id เป็น null")
            if not isinstance(r["raw"], dict):
                errs.append(f"บรรทัด {ln}: raw ไม่ใช่ object")
            if r["answer"] is not None and not isinstance(r["answer"], dict):
                errs.append(f"บรรทัด {ln}: answer ไม่ใช่ object/null")
            if r["error"] is not None and not isinstance(r["error"], str):
                errs.append(f"บรรทัด {ln}: error ไม่ใช่ string/null")
            if isinstance(r["raw"], dict) and r["error"] is None:
                raw = r["raw"]
                if not isinstance(raw.get("boxes"), list) or "conf_threshold" not in raw or "imgsz" not in raw:
                    errs.append(f"บรรทัด {ln}: raw ต้องมี boxes(list) · conf_threshold · imgsz")
                else:
                    for b in raw["boxes"]:
                        if not (isinstance(b, dict) and "cls" in b and isinstance(b.get("conf"), (int, float))
                                and isinstance(b.get("xyxy"), list) and len(b["xyxy"]) == 4):
                            errs.append(f"บรรทัด {ln}: กรอบผิดรูป {str(b)[:80]}")
                            break
        rep.add("PASS" if not errs else "FAIL", "K9", f"{Path(rel).name} ตรง schema",
                f"{len(rows)} บรรทัด · ผิด {len(errs)}", errs)


def check_k9_answer(ctx, rep):
    title = "answer คำนวณซ้ำจาก raw ด้วย ai/common/hw.py"
    if HW is None:
        rep.add("FAIL", "K9", title, f"import ai.common.hw ไม่ได้: {HW_ERR}")
        return
    thr_all, imgsz_all = {}, {}
    any_file = False
    for rel, model in PRED_FILES:
        p, rows, _ = ctx.jsonl(rel)
        name = Path(rel).name
        if p is None:
            rep.add("SKIP", "K9", f"{name}: {title}", f"ยังไม่มีไฟล์ results/{rel}")
            continue
        any_file = True
        bad, confs, low, dec, n_ok, n_err = [], [], 0, 0, 0, 0
        thrs, imgs = set(), set()
        for r in rows:
            ln, raw, ans, err, st = r["_line"], r.get("raw"), r.get("answer"), r.get("error"), r.get("status")
            failed = err is not None or st != 200
            if failed:
                n_err += 1
                if ans is not None:
                    bad.append(f"บรรทัด {ln} id={r.get('id')}: error/status≠200 แต่ answer ไม่เป็น null")
                continue
            n_ok += 1
            if not isinstance(raw, dict) or not isinstance(raw.get("boxes"), list) or raw.get("conf_threshold") is None:
                bad.append(f"บรรทัด {ln} id={r.get('id')}: สำเร็จแต่ raw ไม่มี boxes/conf_threshold")
                continue
            thr = float(raw["conf_threshold"])
            thrs.add(thr)
            imgs.add(json.dumps(raw.get("imgsz")))
            for b in raw["boxes"]:
                c = b.get("conf") if isinstance(b, dict) else None
                if isinstance(c, (int, float)):
                    confs.append(float(c))
                    low += c < 0.10
                    dec += round(c, 4) != c
            exp = HW.answer_from_boxes(raw["boxes"], thr)
            if not isinstance(ans, dict):
                bad.append(f"บรรทัด {ln} id={r.get('id')}: สำเร็จแต่ answer เป็น null")
            elif set(ans) != set(HW.CLASSES) or any(not isinstance(v, int) or isinstance(v, bool) for v in ans.values()):
                bad.append(f"บรรทัด {ln} id={r.get('id')}: answer ต้องมีเฉพาะ {HW.CLASSES} เป็นจำนวนเต็ม ได้ {ans}")
            elif ans != exp:
                bad.append(f"บรรทัด {ln} id={r.get('id')}: answer={ans} คำนวณซ้ำได้ {exp}")
        thr_all[name], imgsz_all[name] = thrs, imgs
        det = list(bad)
        if len(thrs) > 1:
            det.append(f"conf_threshold ไม่ใช่ค่าเดียว: {sorted(thrs)}")
        if any(not (0.10 <= t <= 0.90) for t in thrs):
            det.append(f"conf_threshold นอกช่วง 0.10–0.90: {sorted(thrs)}")
        if confs and len(set(confs)) <= 1:
            det.append(f"conf ทุกกรอบเป็นค่าคงที่ {confs[0]} (K9 ธงแดง)")
        if n_ok and not confs:
            det.append("ไม่มีกรอบใดเลยในทุกบรรทัดที่สำเร็จ (conf ไม่มีให้ตรวจ)")
        ok = not det
        rep.add("PASS" if ok else "FAIL", "K9", f"{name}: {title}",
                f"สำเร็จ {n_ok} · error {n_err} · ไม่ตรง {len(bad)} · conf_threshold {sorted(thrs) or '-'} · "
                f"conf ต่างกัน {len(set(confs))} ค่า จาก {len(confs)} กรอบ", det)
        if low or dec:
            rep.add("WARN", "K9", f"{name}: รูปแบบ conf",
                    f"กรอบ conf < 0.10 {low} กรอบ (spec ให้ส่งกรอบ conf ≥ 0.10) · conf เกิน 4 ตำแหน่ง {dec} กรอบ")
    if not any_file:
        return
    sets = [s for s in thr_all.values() if s]
    allthr = set().union(*sets) if sets else set()
    cfg = find(ctx.R, "train/train-config.json")
    cfg_thr = None
    if cfg:
        try:
            cfg_thr = read_json(cfg).get("conf_threshold")
        except Exception:  # noqa: BLE001
            pass
    imgs = set().union(*[s for s in imgsz_all.values() if s]) if any(imgsz_all.values()) else set()
    if len(sets) == 2:
        same = len(allthr) == 1 and len(imgs) <= 1
        extra = "" if cfg_thr is None or {float(cfg_thr)} == allthr else f" · แต่ train-config.json conf_threshold={cfg_thr}"
        rep.add("PASS" if same and not extra else ("WARN" if same else "FAIL"), "K9",
                "baseline กับ trained ใช้ conf_threshold/imgsz เดียวกัน",
                f"conf_threshold {sorted(allthr)} · imgsz {sorted(imgs)}{extra}")


# =============================================================================== K7 / K8
def result_sources(ctx):
    out = []
    for rel, _ in PRED_FILES:
        p, rows, _ = ctx.jsonl(rel)
        if p:
            out.append((Path(rel).name, rows, "t_recv"))
    p, rows, _ = ctx.jsonl("serving/loadgen_raw.jsonl")
    if p:
        out.append(("loadgen_raw.jsonl", rows, "t_end"))
    return out


def check_k7(ctx, rep):
    lp, log, bad = ctx.access_log()
    srcs = result_sources(ctx)
    if lp is None:
        rep.add("SKIP", "K7", "request_id ↔ nginx_access.log", "ยังไม่มี results/serving/nginx_access.log")
        return
    if bad:
        rep.add("FAIL", "K7", "รูปแบบ nginx_access.log", f"{len(bad)} บรรทัดไม่ใช่ 9 ช่องคั่นด้วย '|'", bad)
    if not srcs:
        rep.add("SKIP", "K7", "request_id ↔ nginx_access.log", "ยังไม่มี predictions / baseline / loadgen_raw")
        return
    by_rid: dict[str, list[dict]] = {}
    for ln in log:
        by_rid.setdefault(ln["rid"], []).append(ln)
    used: dict[str, str] = {}
    cross_dup = []
    for name, rows, tkey in srcs:
        miss, dup, upm, late, nullok, n = [], [], [], [], [], 0
        for r in rows:
            rid = r.get("request_id")
            if rid is None:
                if r.get("status") == 200:
                    nullok.append(f"บรรทัด {r['_line']}: status 200 แต่ request_id null")
                continue
            n += 1
            if rid in used:
                cross_dup.append(f"{rid} ซ้ำใน {name} (บรรทัด {r['_line']})" if used[rid] == name
                                 else f"{rid} อยู่ทั้งใน {used[rid]} และ {name}")
            used[rid] = name
            hits = by_rid.get(rid, [])
            if not hits:
                miss.append(f"บรรทัด {r['_line']}: request_id {rid} ไม่พบในล็อก")
                continue
            if len(hits) > 1:
                dup.append(f"บรรทัด {r['_line']}: request_id {rid} พบในล็อก {len(hits)} บรรทัด")
            h = hits[0]
            xu = r.get("x_upstream")
            if xu is None or norm_addr(xu) != norm_addr(h["up"]):
                upm.append(f"บรรทัด {r['_line']}: x_upstream={xu!r} แต่ล็อก $upstream_addr={h['up']!r}")
            te = parse_us(r.get(tkey))
            if te is not None and h["msec"] is not None and abs(te - h["msec"]) > 2_000_000:
                late.append(f"บรรทัด {r['_line']}: |{tkey} − $msec| = {abs(te - h['msec']) / 1e6:.3f} วินาที > 2.0")
        det = miss + dup + upm + late + nullok
        rep.add("PASS" if not det else "FAIL", "K7", f"{name} ↔ nginx_access.log 1:1",
                f"{n} request_id · ไม่พบ {len(miss)} · ซ้ำในล็อก {len(dup)} · x_upstream ไม่ตรง {len(upm)} · "
                f"เวลาห่าง > 2 วินาที {len(late)} · 200 แต่ไม่มี id {len(nullok)}", det)
    if cross_dup:
        rep.add("FAIL", "K7", "request_id ไม่ซ้ำในและข้ามไฟล์ผล", f"{len(cross_dup)} รายการ", cross_dup)


def _share(groups: list[int]) -> tuple[bool, str]:
    n = len(groups)
    g0, g1 = groups.count(0), groups.count(1)
    if n == 0:
        return False, "ไม่มีคำขอที่มี upstream"
    s0, s1 = 100 * g0 / n, 100 * g1 / n
    return (s0 >= 20 and s1 >= 20), f"GPU0 {g0} ({s0:.1f}%) · GPU1 {g1} ({s1:.1f}%) จาก {n}"


def check_k8(ctx, rep):
    lp, log, _ = ctx.access_log()
    if lp is None:
        rep.add("SKIP", "K8", "$upstream_addr เป็น 127.0.0.1 พอร์ตแทร็ก A", "ยังไม่มี results/serving/nginx_access.log")
        return
    badaddr, dash = [], 0
    for ln in log:
        al = addr_list(ln["up"])
        if not al or al == ["-"]:
            dash += 1
            continue
        for a in al:
            if a == "-":
                continue
            if group_of(a) is None:
                badaddr.append(f"บรรทัด {ln['i']}: {ln['up']!r}")
                break
    rep.add("PASS" if not badaddr else "FAIL", "K8", "$upstream_addr ทุกบรรทัดเป็น 127.0.0.1:8101–8104/8201–8204",
            f"{len(log)} บรรทัด · นอกเงื่อนไข {len(badaddr)} · ไม่มี upstream ('-') {dash}", badaddr)
    if dash:
        rep.add("WARN", "K8", "บรรทัดที่ไม่มี upstream", f"{dash} บรรทัดมี $upstream_addr='-' (เช่น 401 จากการตรวจ key) ไม่ใช่ host ภายนอก")

    by_rid = {}
    for ln in log:
        by_rid.setdefault(ln["rid"], ln)

    def grp(r):
        ln = by_rid.get(r.get("request_id"))
        al = addr_list(ln["up"] if ln else r.get("x_upstream"))
        al = [a for a in al if a != "-"]
        return group_of(al[-1]) if al else None

    for rel, _ in PRED_FILES:
        p, rows, _ = ctx.jsonl(rel)
        t = f"{Path(rel).name}: แต่ละกลุ่ม GPU ≥ 20%"
        if p is None:
            rep.add("SKIP", "K8", t, f"ยังไม่มี results/{rel}")
            continue
        ok, msg = _share([g for g in (grp(r) for r in rows) if g is not None])
        rep.add("PASS" if ok else "FAIL", "K8", t, msg)
    p, rows, _ = ctx.jsonl("serving/loadgen_raw.jsonl")
    if p is None:
        rep.add("SKIP", "K8", "loadgen c3: แต่ละกลุ่ม GPU ≥ 20%", "ยังไม่มี results/serving/loadgen_raw.jsonl")
    else:
        c3 = [r for r in rows if r.get("config") == "c3"]
        if not c3:
            rep.add("FAIL", "K8", "loadgen c3: แต่ละกลุ่ม GPU ≥ 20%", "ไม่มีแถว config=c3")
        else:
            ok, msg = _share([g for g in (grp(r) for r in c3) if g is not None])
            ports = {}
            for r in c3:
                for a in addr_list(by_rid.get(r.get("request_id"), {}).get("up") or r.get("x_upstream")):
                    g = group_of(a)
                    if g is not None:
                        ports.setdefault(g, set()).add(a)
            rep.add("PASS" if ok else "FAIL", "K8", "loadgen c3: แต่ละกลุ่ม GPU ≥ 20%", msg)
            if len(ports.get(0, ())) != len(ports.get(1, ())):
                rep.add("WARN", "K8", "จำนวนพอร์ตต่อ GPU ใน c3",
                        f"GPU0 {sorted(ports.get(0, ()))} · GPU1 {sorted(ports.get(1, ()))} (spec: จำนวนเท่ากันทั้ง 2 ใบ)")
    # ช่วง eval ตาม heartbeat
    t = "ล็อกในช่วง phase eval (heartbeat): แต่ละกลุ่ม GPU ≥ 20%"
    if ctx.hb is None:
        rep.add("SKIP", "K8", t, "ไม่มี evidence/live/heartbeat.jsonl")
        return
    wins = ctx.hb.windows("eval")
    if not wins:
        rep.add("SKIP", "K8", t, "heartbeat ยังไม่มี phase eval")
        return
    gs = []
    for ln in log:
        if ln["msec"] is None:
            continue
        if any(w["first"] <= ln["msec"] <= (w["next"] or w["last"]) for w in wins):
            al = [a for a in addr_list(ln["up"]) if a != "-"]
            g = group_of(al[-1]) if al else None
            if g is not None:
                gs.append(g)
    ok, msg = _share(gs)
    rep.add("PASS" if ok else "FAIL", "K8", t, msg)


# =============================================================================== K10 (อิสระ)
def _is_err(r) -> bool:
    return r.get("status") != 200 or r.get("t_end") in (None, "") or r.get("error") not in (None, "")


def _p95(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = (95 * len(xs) + 99) // 100        # ceil(0.95 × len) ด้วยจำนวนเต็ม
    return xs[k - 1]


def recompute_level(rows, slo):
    ls = parse_us(rows[0].get("level_start"))
    cnt = []
    for r in rows:
        ts = parse_us(r.get("t_start"))
        rl = parse_us(r.get("level_start"))
        if ts is None or rl is None:
            continue
        if rl + WARMUP_US <= ts < rl + WARMUP_US + MEASURE_US:
            cnt.append(r)
    ok = [r for r in cnt if not _is_err(r)]
    lat = [(parse_us(r["t_end"]) - parse_us(r["t_start"])) / 1000.0 for r in ok]
    n, e = len(cnt), len(cnt) - len(ok)
    rate = (100.0 * e / n) if n else None
    p95 = _p95(lat)
    passed = bool(n) and p95 is not None and p95 <= slo and rate is not None and rate < 1
    return {"requests": n, "errors": e, "error_rate_pct": rate, "throughput_rps": len(ok) / 60.0,
            "p95_ms": p95, "pass": passed, "level_start": ls,
            "level_starts": len({r.get("level_start") for r in rows})}


def check_k10(ctx, rep):
    raw_p, rows, bad = ctx.jsonl("serving/loadgen_raw.jsonl")
    sp = find(ctx.R, "serving/summary.json")
    if raw_p is None:
        rep.add("SKIP", "K10", "summary.json ↔ คำนวณซ้ำจาก loadgen_raw.jsonl", "ยังไม่มี results/serving/loadgen_raw.jsonl")
        return
    if bad:
        rep.add("FAIL", "K10", "loadgen_raw.jsonl อ่านได้ทุกบรรทัด", f"JSON ผิด {len(bad)} บรรทัด", bad)
    summ = read_json(sp) if sp else None
    slo = ctx.a.slo_p95_ms
    if summ is not None:
        s_slo = (summ.get("slo") or {}).get("p95_ms") if isinstance(summ.get("slo"), dict) else summ.get("slo")
        if s_slo is not None and float(s_slo) != float(slo):
            rep.add("WARN", "K10", "ค่า SLO", f"summary.json slo.p95_ms={s_slo} แต่ selfcheck ใช้ {slo} (เปลี่ยนด้วย --slo-p95-ms)")
    caps = {}
    for cfg in ("c1", "c2", "c3"):
        groups: dict[tuple[int, int], list] = {}
        for r in rows:
            if r.get("config") == cfg:
                try:
                    groups.setdefault((int(r["n"]), int(r.get("run") or 1)), []).append(r)
                except (KeyError, TypeError, ValueError):
                    pass
        calc = {k: recompute_level(v, slo) for k, v in sorted(groups.items())}
        cap = max((n for (n, run), s in calc.items() if run == 1 and s["pass"]), default=0)
        caps[cfg] = cap
        # ลำดับขั้นและกติกาหยุด (รอบแรก)
        run1 = [(n, calc[(n, 1)]["pass"]) for (n, run) in sorted(calc) if run == 1]
        ns = [n for n, _ in run1]
        seq_det = []
        if not ns:
            seq_det.append("ไม่มีขั้น run=1")
        else:
            if ns != LEVELS_A[: len(ns)]:
                seq_det.append(f"ขั้นที่รัน {ns} ไม่ใช่ลำดับต้นของ {LEVELS_A} (ข้ามขั้น/ผิดค่า)")
            fails_run = 0
            for idx, (n, ps) in enumerate(run1):
                fails_run = 0 if ps else fails_run + 1
                if fails_run >= 2 and idx != len(run1) - 1:
                    seq_det.append(f"ไม่ผ่าน SLO 2 ขั้นติดกันที่ N={n} แต่ยังรันต่อ")
                    break
            if len(ns) < len(LEVELS_A) and fails_run < 2 and not seq_det:
                seq_det.append(f"หยุดที่ N={ns[-1]} ก่อนกติกาหยุด (ยังไม่ไม่ผ่าน 2 ขั้นติดกัน และยังไม่ครบ {len(LEVELS_A)} ขั้น)")
        multi = [f"N={n} run={run}: level_start {s['level_starts']} ค่า" for (n, run), s in calc.items() if s["level_starts"] > 1]
        if groups:
            rep.add("PASS" if not seq_det else "FAIL", "K10", f"{cfg}: ขั้น N ตามลำดับจนถึงกติกาหยุด",
                    f"run1 = {[(n, 'P' if p else 'F') for n, p in run1]}", seq_det + multi)
        else:
            rep.add("FAIL", "K10", f"{cfg}: ขั้น N ตามลำดับจนถึงกติกาหยุด", f"loadgen_raw.jsonl ไม่มีแถว config={cfg}")
            continue
        if summ is None:
            continue
        sc = summ.get(cfg)
        t = f"{cfg}: summary.json ↔ คำนวณซ้ำ (≤1% · ความจุ/error เท่ากันพอดี)"
        if not isinstance(sc, dict):
            rep.add("FAIL", "K10", t, f"summary.json ไม่มี key {cfg}")
            continue
        det = []
        if sc.get("capacity") != cap:
            det.append(f"capacity รายงาน {sc.get('capacity')} คำนวณได้ {cap}")
        rl = {}
        for lv in sc.get("levels") or []:
            try:
                rl[(int(lv["n"]), int(lv.get("run") or 1))] = lv
            except (KeyError, TypeError, ValueError):
                det.append(f"level ผิดรูป: {str(lv)[:80]}")
        for k, c in calc.items():
            lv = rl.get(k)
            tag = f"N={k[0]} run={k[1]}"
            if lv is None:
                det.append(f"{tag}: ไม่มีใน summary.json")
                continue
            if lv.get("requests") != c["requests"] and not rel_close(lv.get("requests"), c["requests"]):
                det.append(f"{tag}: requests {lv.get('requests')} ≠ {c['requests']}")
            rep_err = lv.get("errors")
            if rep_err is None and lv.get("error_rate_pct") is not None and lv.get("requests"):
                rep_err = round(float(lv["error_rate_pct"]) * float(lv["requests"]) / 100.0)
            if rep_err != c["errors"]:
                det.append(f"{tag}: จำนวน error {rep_err} ≠ {c['errors']}")
            if c["error_rate_pct"] is not None and not rel_close(lv.get("error_rate_pct"), c["error_rate_pct"]):
                det.append(f"{tag}: error_rate_pct {lv.get('error_rate_pct')} ≠ {c['error_rate_pct']:.4f}")
            if not rel_close(lv.get("throughput_rps"), c["throughput_rps"]):
                det.append(f"{tag}: throughput_rps {lv.get('throughput_rps')} ≠ {c['throughput_rps']:.4f}")
            if not rel_close(lv.get("p95_ms"), c["p95_ms"]):
                det.append(f"{tag}: p95_ms {lv.get('p95_ms')} ≠ {c['p95_ms']}")
            if bool(lv.get("pass")) != c["pass"]:
                det.append(f"{tag}: pass {lv.get('pass')} ≠ {c['pass']}")
        for k in rl:
            if k not in calc:
                det.append(f"N={k[0]} run={k[1]}: อยู่ใน summary.json แต่ไม่มีใน loadgen_raw.jsonl")
        rep.add("PASS" if not det else "FAIL", "K10", t,
                f"{len(calc)} ขั้น · ความจุ {cap} (รายงาน {sc.get('capacity')}) · ไม่ตรง {len(det)}", det)
    if summ is None:
        rep.add("SKIP", "K10", "summary.json ↔ คำนวณซ้ำ", f"ยังไม่มี results/serving/summary.json (คำนวณได้: ความจุ {caps})")
    # failover
    fr = [r for r in rows if r.get("config") == "failover"]
    tl_p = find(ctx.R, "serving/failover_timeline.json")
    tl = read_json(tl_p) if tl_p else None
    t = "failover: error 3 ช่วง ↔ คำนวณซ้ำ (เท่ากันพอดี)"
    if not fr:
        rep.add("SKIP", "K10", t, "loadgen_raw.jsonl ยังไม่มีแถว config=failover")
        return
    runs = sorted({int(r.get("run") or 1) for r in fr})
    fr = [r for r in fr if int(r.get("run") or 1) == runs[0]]
    det = []
    t0 = parse_us((tl or {}).get("t0_utc"))
    if t0 is None:
        det.append("ไม่มี failover_timeline.json t0_utc → ใช้ level_start แรกแทน")
        t0 = min(x for x in (parse_us(r.get("level_start")) for r in fr) if x is not None)
    stop = parse_us((tl or {}).get("stop_utc"))
    if stop is None:
        det.append("ไม่มี stop_utc → ใช้ t0 + 30 วินาที")
        stop = t0 + 30_000_000
    b = {"0_30": 0, "30_40": 0, "40_90": 0}
    for r in fr:
        ts = parse_us(r.get("t_start"))
        if ts is None:
            continue
        rel = ts - t0
        if rel < 0 or rel >= 90_000_000:
            continue
        if rel < 30_000_000:
            te = parse_us(r.get("t_end"))
            key = "30_40" if (te is None or te > stop) else "0_30"
        elif rel < 40_000_000:
            key = "30_40"
        else:
            key = "40_90"
        b[key] += _is_err(r)
    nf = max(1, math.floor(caps.get("c3", 0) * 0.5))
    ns = {r.get("n") for r in fr}
    sf = (summ or {}).get("failover") if summ else None
    if ns != {nf}:
        det.append(f"จำนวนผู้ใช้ในแถว failover {sorted(ns, key=str)} ≠ N_f = max(1, ⌊{caps.get('c3', 0)} × 0.5⌋) = {nf}")
    if tl is not None and tl.get("n_users") != nf:
        det.append(f"failover_timeline.json n_users={tl.get('n_users')} ≠ N_f {nf}")
    hard = []
    if isinstance(sf, dict):
        for k in b:
            if sf.get("errors_" + k) != b[k]:
                hard.append(f"errors_{k} รายงาน {sf.get('errors_' + k)} คำนวณได้ {b[k]}")
        if sf.get("n_users") != nf:
            hard.append(f"n_users รายงาน {sf.get('n_users')} ≠ N_f {nf}")
        if bool(sf.get("pass")) != (b["40_90"] == 0):
            hard.append(f"pass รายงาน {sf.get('pass')} ≠ {b['40_90'] == 0}")
        rep.add("PASS" if not hard else "FAIL", "K10", t,
                f"คำนวณได้ [0,30)={b['0_30']} [30,40)={b['30_40']} [40,90)={b['40_90']} · N_f={nf}", hard + det)
    else:
        rep.add("SKIP" if summ is None else "FAIL", "K10", t,
                ("ยังไม่มี summary.json" if summ is None else "summary.json ไม่มี key failover") +
                f" · คำนวณได้ [0,30)={b['0_30']} [30,40)={b['30_40']} [40,90)={b['40_90']}", det)
    rep.add("PASS" if b["40_90"] == 0 else "FAIL", "K10", "failover: error ช่วง [40,90) = 0 (C4c)", f"{b['40_90']} error")


def check_k10_impl(ctx, rep):
    """ai/loadgen/summarize.py (ที่ใช้สร้าง summary.json) ให้ผลตรงกับการคำนวณอิสระข้างบนหรือไม่"""
    t = "ai/loadgen/summarize.py ↔ การคำนวณอิสระของ selfcheck"
    raw_p, rows, _ = ctx.jsonl("serving/loadgen_raw.jsonl")
    if raw_p is None:
        rep.add("SKIP", "K10", t, "ยังไม่มี results/serving/loadgen_raw.jsonl")
        return
    try:
        from ai.loadgen import summarize as SUM  # noqa: WPS433
    except Exception as e:  # noqa: BLE001
        rep.add("SKIP", "K10", t, f"import ai.loadgen.summarize ไม่ได้: {e}")
        return
    rows = [{k: v for k, v in r.items() if k != "_line"} for r in rows]
    slo = ctx.a.slo_p95_ms
    det = []
    for cfg in ("c1", "c2", "c3"):
        mine: dict = {}
        for r in rows:
            if r.get("config") == cfg:
                try:
                    mine.setdefault((int(r["n"]), int(r.get("run") or 1)), []).append(r)
                except (KeyError, TypeError, ValueError):
                    pass
        calc = {k: recompute_level(v, slo) for k, v in mine.items()}
        theirs = SUM.config_summary(rows, cfg, slo_p95_ms=slo)
        cap = max((n for (n, run), s in calc.items() if run == 1 and s["pass"]), default=0)
        if theirs["capacity"] != cap:
            det.append(f"{cfg}: capacity summarize.py {theirs['capacity']} ≠ อิสระ {cap}")
        for lv in theirs["levels"]:
            c = calc.get((lv["n"], lv["run"]))
            if c is None:
                det.append(f"{cfg} N={lv['n']} run={lv['run']}: ไม่มีในการคำนวณอิสระ")
                continue
            for k in ("requests", "errors", "pass"):
                if lv.get(k) != c[k]:
                    det.append(f"{cfg} N={lv['n']}: {k} summarize.py {lv.get(k)} ≠ อิสระ {c[k]}")
            for k in ("p95_ms", "throughput_rps"):
                if not rel_close(lv.get(k), c[k], 1e-6) and not (c[k] is not None and lv.get(k) is not None
                                                                   and abs(lv[k] - c[k]) < 1e-3):
                    det.append(f"{cfg} N={lv['n']}: {k} summarize.py {lv.get(k)} ≠ อิสระ {c[k]}")
    rep.add("PASS" if not det else "WARN", "K10", t,
            "ตรงกันทุกขั้น" if not det else f"ต่างกัน {len(det)} จุด (summary.json ที่สร้างจาก summarize.py อาจผิดนิยาม)", det)


# =============================================================================== K11 (ส่วนที่ตรวจจากไฟล์ได้)
def check_k11(ctx, rep):
    tl_p = find(ctx.R, "serving/failover_timeline.json")
    t = "failover_timeline ↔ nginx_error.log ↔ heartbeat"
    if tl_p is None:
        rep.add("SKIP", "K11", t, "ยังไม่มี results/serving/failover_timeline.json")
        return
    tl = read_json(tl_p)
    t0, stop = parse_us(tl.get("t0_utc")), parse_us(tl.get("stop_utc"))
    det, warn = [], []
    if t0 is None or stop is None:
        rep.add("FAIL", "K11", t, f"t0_utc/stop_utc อ่านไม่ได้: {tl.get('t0_utc')!r} {tl.get('stop_utc')!r}")
        return
    d = (stop - t0) / 1e6
    if not (28 <= d <= 32):
        det.append(f"stop_utc − t0_utc = {d:.2f} วินาที (ต้อง 30 ± 2)")
    rs = parse_us(tl.get("restart_utc"))
    if rs is not None and rs < t0 + 90_000_000:
        det.append(f"restart_utc เร็วกว่า t0 + 90 วินาที ({(rs - t0) / 1e6:.1f} วินาที)")
    su = tl.get("stopped_upstreams") or []
    if not su or any(group_of(a) != 1 for a in su):
        det.append(f"stopped_upstreams {su} ต้องเป็นพอร์ต 82xx ทั้งหมด")
    ep = find(ctx.R, "serving/nginx_error.log")
    if ep is None:
        det.append("ไม่มี nginx_error.log")
    else:
        hits = []
        with open_text(ep) as fh:
            for line in fh:
                m = re.match(r"^(\d{4})/(\d\d)/(\d\d) (\d\d:\d\d:\d\d)", line)
                if m and re.search(r"127\.0\.0\.1:82\d\d", line):
                    hits.append(parse_us(f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}Z"))
        near = [h for h in hits if stop - 1_000_000 <= h <= stop + 11_000_000]
        if not hits:
            det.append("nginx_error.log ไม่มีบรรทัดที่อ้าง 127.0.0.1:82xx")
        elif not near:
            warn.append(f"มี {len(hits)} บรรทัดอ้าง 82xx แต่ไม่มีบรรทัดใน [stop−1, stop+11] วินาที "
                        f"(ใกล้สุดห่าง {min(abs(h - stop) for h in hits) / 1e6:.0f} วินาที · ตรวจ timezone ของ error_log)")
    if ctx.hb is None:
        warn.append("ไม่มี heartbeat ให้ตรวจหน่วยความจำ GPU 1 ลดลง")
    else:
        def mem1(r):
            for g in r.get("gpus") or []:
                if g.get("index") == 1:
                    return g.get("mem_used_mb")
            return None
        before = [mem1(r) for i, r, ts in ctx.hb.ok if ts <= stop and mem1(r) is not None]
        after = [mem1(r) for i, r, ts in ctx.hb.ok if stop < ts <= stop + 15_000_000 and mem1(r) is not None]
        if not before or not after:
            det.append(f"heartbeat ไม่มีค่า GPU1 ก่อน/หลัง stop ภายใน 15 วินาที (ก่อน {len(before)} · หลัง {len(after)})")
        elif not min(after) < before[-1]:
            det.append(f"หน่วยความจำ GPU1 ไม่ลดภายใน 15 วินาที (ก่อน {before[-1]} MB · หลัง {after})")
    if det:
        rep.add("FAIL", "K11", t, f"ปัญหา {len(det)} ข้อ", det + warn)
    elif warn:
        rep.add("WARN", "K11", t, "ตรวจได้บางส่วน", warn)
    else:
        rep.add("PASS", "K11", t, f"stop−t0 {d:.2f} วินาที · error_log พบ 82xx ใน 10 วินาที · GPU1 mem ลดลง")


# =============================================================================== K1 / K3 / K2(heartbeat)
def check_k1(ctx, rep):
    t = "hash chain ของ heartbeat.jsonl + recorder_sha256"
    hb = ctx.hb
    if hb is None:
        rep.add("SKIP", "K1", t, f"ไม่มี heartbeat.jsonl ใน {ctx.live or '--evidence'}")
        return
    det = list(hb.bad)
    prev = "0" * 64
    for i, b in enumerate(hb.raw):
        r = hb.recs[i]
        if r is not None:
            if r.get("prev_hash") != prev:
                det.append(f"บรรทัด {i + 1}: prev_hash ไม่ตรง sha256 ของบรรทัดก่อนหน้า (โซ่ขาด)")
            if r.get("seq") != i:
                det.append(f"บรรทัด {i + 1}: seq={r.get('seq')} (ต้อง {i})")
        prev = hashlib.sha256(b).hexdigest()
    if not hb.ends_with_nl:
        det.append("บรรทัดสุดท้ายไม่จบด้วย '\\n' (ไฟล์อาจถูกตัด)")
    statics = [(i, r["static"]) for i, r in enumerate(hb.recs) if r and isinstance(r.get("static"), dict)]
    shas = {s.get("recorder_sha256") for _, s in statics}
    if not statics:
        det.append("ไม่มีบรรทัดที่มี static.recorder_sha256")
    elif shas != {RECORDER_SHA256}:
        det.append(f"recorder_sha256 ใน heartbeat = {sorted(map(str, shas))} ≠ ค่าที่ผู้สอนประกาศ")
    ts = [t_ for _, _, t_ in hb.ok]
    back = sum(1 for a, b in zip(ts, ts[1:]) if b < a)
    if back:
        det.append(f"ts_utc ย้อนเวลา {back} ครั้ง")
    rep.add("PASS" if not det else "FAIL", "K1", t,
            f"{len(hb.raw)} บรรทัด · static {len(statics)} บรรทัด · ปัญหา {len(det)}", det)
    ref = APP_DIR.parent / "ref" / "t0_kit" / "recorder.py"
    if ref.is_file():
        s = sha256_file(ref)
        rep.add("PASS" if s == RECORDER_SHA256 else "WARN", "K1", "sha256 ของ ref/t0_kit/recorder.py",
                "ตรงค่าที่ประกาศ" if s == RECORDER_SHA256 else f"ได้ {s[:16]}… ไม่ตรงค่าที่ประกาศ")


def check_k3(ctx, rep):
    hb = ctx.hb
    if hb is None or not hb.ok:
        rep.add("SKIP", "K3", "ช่วงห่าง heartbeat / push ≤ 15 นาที", "ไม่มี heartbeat.jsonl")
        return
    ts = [t for _, _, t in hb.ok]
    gaps = [(b - a, a) for a, b in zip(ts, ts[1:])]
    big = [f"{fmt_us(a)} → ห่าง {fmt_dur(g)}" for g, a in gaps if g > 15 * MIN]
    mid = [f"{fmt_us(a)} → ห่าง {fmt_dur(g)}" for g, a in gaps if 3 * MIN < g <= 15 * MIN]
    rep.add("PASS" if not big else "FAIL", "K3", "ช่วงห่างระหว่างบรรทัด heartbeat ≤ 15 นาที",
            f"{len(ts)} บรรทัด · ห่างสุด {fmt_dur(max((g for g, _ in gaps), default=0))} · เกิน 15 นาที {len(big)}", big)
    if mid:
        rep.add("WARN", "K3", "heartbeat ขาดช่วง > 3 นาที", f"{len(mid)} ครั้ง (recorder อาจหยุด)", mid)
    pushes = sorted({p for p in (parse_us(r.get("last_push_ok_utc")) for _, r, _ in hb.ok) if p is not None})
    t = "เวลา push สำเร็จ (last_push_ok_utc ที่ recorder บันทึก) ห่าง ≤ 15 นาที"
    if not pushes:
        rep.add("FAIL", "K3", t, "ไม่มี last_push_ok_utc เลย (push ไม่เคยสำเร็จ หรือรันแบบ --no-push)")
        return
    pts = [ts[0]] + pushes + [ts[-1]]
    pg = [(b - a, a) for a, b in zip(pts, pts[1:]) if b >= a]
    big = [f"{fmt_us(a)} → ห่าง {fmt_dur(g)}" for g, a in pg if g > 15 * MIN]
    states = {}
    for _, r, _ in hb.ok:
        s = str(r.get("last_push") or "").split(":")[0]
        states[s] = states.get(s, 0) + 1
    rep.add("PASS" if not big else "FAIL", "K3", t,
            f"push สำเร็จ {len(pushes)} ครั้ง · ห่างสุด {fmt_dur(max((g for g, _ in pg), default=0))} · "
            f"สถานะ {states} · (เวลาฝั่ง server ของ GitHub ตรวจออฟไลน์ไม่ได้)", big)
    check_k3_commits(ctx, rep, ts)


def check_k3_commits(ctx, rep, ts):
    """commit ของ recorder ใน clone evidence-live (committer date = นาฬิกาเครื่องเช่า ไม่ใช่เวลา push ฝั่ง server)"""
    t = "commit ของ recorder ใน clone evidence-live ห่าง ≤ 15 นาที (แทนเวลา push)"
    r = _git(ctx.live, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        rep.add("SKIP", "K3", t, f"{ctx.live} ไม่อยู่ใน git clone")
        return
    root = r.stdout.strip()
    if _git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        rep.add("SKIP", "K3", t, "clone แบบ shallow · ประวัติไม่ครบ (clone ใหม่โดยไม่ใช้ --depth)")
        return
    log = _git(root, "log", "--format=%ct %s", "HEAD").stdout.splitlines()
    cts = sorted(int(x.split(" ", 1)[0]) * 1_000_000 for x in log
                 if " evidence-live: heartbeat" in f" {x.split(' ', 1)[-1]}" and x.split(" ", 1)[0].isdigit())
    if not cts:
        rep.add("FAIL", "K3", t, f"HEAD ของ {root} ไม่มี commit 'evidence-live: heartbeat …' ของ recorder")
        return
    first, last = ts[0], ts[-1]
    pts = [first] + [c for c in cts if first <= c <= last + 15 * MIN] + [last]
    gaps = [(b - a, a) for a, b in zip(pts, pts[1:]) if b >= a]
    big = [f"{fmt_us(a)} → ห่าง {fmt_dur(g)}" for g, a in gaps if g > 15 * MIN]
    after = [c for c in cts if c >= last - 1_000_000]      # %ct ปัดเป็นวินาที
    if not after:
        big.append(f"ไม่มี commit หลัง heartbeat สุดท้าย {fmt_us(last)} (push รอบสุดท้ายไม่ถูก fetch หรือไม่สำเร็จ)")
    rep.add("PASS" if not big else "FAIL", "K3", t,
            f"{len(cts)} commit · ห่างสุด {fmt_dur(max((g for g, _ in gaps), default=0))} "
            f"(ช่วง heartbeat {fmt_dur(last - first)})", big)


# =============================================================================== K5
def check_k5_train(ctx, rep):
    p = find(ctx.R, "train/train-log.csv")
    t = "train-log.csv อยู่ในช่วง phase train · ช่วง train ≤ 60 นาที"
    if p is None:
        rep.add("SKIP", "K5", t, "ยังไม่มี results/train/train-log.csv")
        return
    rows = read_csv(p)
    cols = ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"]
    with open_text(p) as fh:
        header = next(csv.reader(fh), [])
    if header != cols:
        rep.add("FAIL", "K5", "หัวคอลัมน์ train-log.csv", f"ได้ {header} ต้อง {cols}")
    tss = [(i + 2, parse_us(r.get("ts_utc"))) for i, r in enumerate(rows)]
    badts = [f"บรรทัด {ln}: ts_utc อ่านไม่ได้" for ln, x in tss if x is None]
    tss = [(ln, x) for ln, x in tss if x is not None]
    if not tss:
        rep.add("FAIL", "K5", t, "train-log.csv ไม่มีบรรทัดที่อ่านเวลาได้", badts)
        return
    span = tss[-1][1] - tss[0][1] if len(tss) > 1 else 0
    span = max(x for _, x in tss) - min(x for _, x in tss)
    if ctx.hb is None:
        rep.add("SKIP", "K5", t, f"ไม่มี heartbeat ให้เทียบ · train-log ยาว {fmt_dur(span)} ({len(tss)} บรรทัด)")
        return
    wins = ctx.hb.windows("train")
    if not wins:
        rep.add("FAIL", "K5", t, "heartbeat ไม่มี phase train เลย")
        return
    det, warn = list(badts), []
    if len(wins) > 1:
        warn.append(f"phase train มี {len(wins)} ช่วงแยกกัน: " + ", ".join(f"{fmt_us(w['first'])}–{fmt_us(w['last'])}" for w in wins))
    strict_out, lenient_out = [], []
    for ln, x in tss:
        if not any(w["first"] <= x <= w["last"] for w in wins):
            strict_out.append(ln)
            if not any(w["first"] <= x <= (w["next"] or w["last"]) for w in wins):
                lenient_out.append(f"บรรทัด {ln}: {fmt_us(x)} อยู่นอกช่วง train")
    det += lenient_out[:50]
    first, last = wins[0]["first"], wins[-1]["last"]
    nxt = wins[-1]["next"]
    dur = last - first
    if dur > 60 * MIN:
        det.append(f"ช่วง train (บรรทัดแรก→บรรทัดสุดท้ายของ phase) = {fmt_dur(dur)} > 60 นาที")
    if span > 60 * MIN:
        det.append(f"train-log.csv บรรทัดแรก→สุดท้าย = {fmt_dur(span)} > 60 นาที")
    if nxt and nxt - first > 60 * MIN and dur <= 60 * MIN:
        warn.append(f"นับถึง heartbeat ของ phase ถัดไป = {fmt_dur(nxt - first)} > 60 นาที")
    if strict_out and not lenient_out:
        warn.append(f"{len(strict_out)} บรรทัดอยู่หลัง heartbeat train สุดท้ายแต่ก่อนเปลี่ยน phase")
    rep.add("PASS" if not det else "FAIL", "K5", t,
            f"{len(tss)} บรรทัด · นอกช่วง {len(lenient_out)} · ช่วง train {fmt_dur(dur)} · train-log {fmt_dur(span)}", det)
    if warn:
        rep.add("WARN", "K5", "ช่วง train (หมายเหตุ)", "; ".join(warn[:1]), warn[1:])


def check_k5_assets(ctx, rep):
    mc_p = find(ctx.R, "train/model-card.json")
    mc = read_json(mc_p) if mc_p else None
    files = {}
    if mc is not None:
        for f in mc.get("files") or []:
            if isinstance(f, dict) and f.get("name"):
                files[f["name"]] = f
    tear = ctx.hb.first_ts_of_phase("teardown") if ctx.hb else None

    def in_hb_before_teardown(sha):
        if ctx.hb is None:
            return None
        return [x for x in ctx.hb.sha_seen.get(sha, []) if x[3] != "teardown" and (tear is None or x[1] < tear)]

    # (1) model-card ↔ release
    t = "sha256 ของ asset ใน Release ตรง model-card.json"
    if ctx.release is None:
        rep.add("SKIP", "K5", t, "ไม่ได้ใส่ --release-dir")
    elif mc is None:
        rep.add("SKIP", "K5", t, "ยังไม่มี results/train/model-card.json")
    else:
        det = []
        rel_files = {p.name: p for p in ctx.release.iterdir() if p.is_file() and not p.name.startswith(".")} if ctx.release.is_dir() else {}
        if not ctx.release.is_dir():
            det.append(f"ไม่มีโฟลเดอร์ {ctx.release}")
        for name in EXPECTED_ASSETS:
            if name not in rel_files:
                det.append(f"ไม่มี {name} ใน --release-dir")
        for name, p in sorted(rel_files.items()):
            card = files.get(name)
            if card is None:
                det.append(f"{name}: ไม่มีใน model-card.json files")
                continue
            s = sha256_file(p)
            if s != card.get("sha256"):
                det.append(f"{name}: sha256 {s[:12]}… ≠ model-card {str(card.get('sha256'))[:12]}…")
            if card.get("bytes") != p.stat().st_size:
                det.append(f"{name}: bytes {p.stat().st_size} ≠ model-card {card.get('bytes')}")
        for name in files:
            if name not in rel_files:
                det.append(f"{name}: อยู่ใน model-card แต่ไม่มีใน --release-dir")
        rep.add("PASS" if not det else "FAIL", "K5", t, f"asset {sorted(rel_files)} · model-card {sorted(files)}", det)
    # (2) model-card sha ปรากฏใน heartbeat ก่อน teardown
    t = "sha256 ของ asset (model-card.json) ปรากฏใน heartbeat ก่อน teardown"
    if mc is None:
        rep.add("SKIP", "K5", t, "ยังไม่มี results/train/model-card.json")
    elif ctx.hb is None:
        rep.add("SKIP", "K5", t, "ไม่มี heartbeat.jsonl")
    else:
        det, ok = [], []
        for name in EXPECTED_ASSETS:
            if name not in files:
                det.append(f"model-card.json ไม่มี {name} (baseline เป็น checkpoint จึงต้องแนบ baseline.pt ด้วย)")
        for name, f in sorted(files.items()):
            hits = in_hb_before_teardown(f.get("sha256"))
            if hits:
                ok.append(f"{name} @ {fmt_us(hits[0][1])} ({hits[0][2]})")
            else:
                det.append(f"{name}: sha256 {str(f.get('sha256'))[:12]}… ไม่เคยปรากฏใน heartbeat ก่อน teardown")
        rep.add("PASS" if not det else "FAIL", "K5", t,
                f"teardown เริ่ม {fmt_us(tear)} · พบ {len(ok)}/{len(files)}", det + ok)


# =============================================================================== results sha ↔ heartbeat
def check_results_sha(ctx, rep):
    t = "ไฟล์ใน results/ มี sha256 ตรงค่าล่าสุดใน heartbeat"
    if ctx.R is None or not ctx.R.is_dir():
        rep.add("SKIP", "K5", t, "ไม่มีโฟลเดอร์ --results")
        return
    if ctx.hb is None:
        rep.add("SKIP", "K5", t, "ไม่มี heartbeat.jsonl")
        return
    mism, never_req, never_other, ok = [], [], [], 0
    seen_rel = set()
    for p in sorted(ctx.R.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ctx.R).as_posix()
        if rel.split("/")[0] == "weights" or "/weights/" in f"/{rel}" or p.name.startswith("."):
            continue
        key, dec = "results/" + rel, False
        if rel.endswith(".gz") and ctx.hb.latest("results/" + rel[:-3]) and not ctx.hb.latest(key):
            key, dec, rel = "results/" + rel[:-3], True, rel[:-3]
        seen_rel.add(rel)
        lt = ctx.hb.latest(key)
        if lt is None:
            (never_req if rel in MACHINE_FILES else never_other).append(rel)
            continue
        s = sha256_file(p, decompress=dec)
        if s != lt[2]:
            mism.append(f"{rel}: sha256 {s[:12]}… ≠ heartbeat ล่าสุด {lt[2][:12]}… ({fmt_us(lt[1])})")
        else:
            ok += 1
    missing_local = [m for m in MACHINE_FILES if m not in seen_rel and ctx.hb.latest("results/" + m)]
    det = mism + [f"{r}: ไม่เคยปรากฏใน heartbeat (ต้องเขียนบนเครื่องเช่า)" for r in never_req]
    rep.add("PASS" if not det else "FAIL", "K5", t,
            f"ตรง {ok} · ไม่ตรง {len(mism)} · ไฟล์เครื่องเช่าที่ไม่อยู่ใน heartbeat {len(never_req)}", det)
    if never_other:
        rep.add("WARN", "K5", "ไฟล์ใน results/ ที่ไม่อยู่ใน heartbeat",
                f"{len(never_other)} ไฟล์ (ปกติถ้าเขียนบนเครื่องเรา เช่น cost.md · COMPARE.md)", never_other)
    if missing_local:
        rep.add("WARN", "K5", "ไฟล์ที่อยู่ใน heartbeat แต่ไม่มีใน --results",
                f"{len(missing_local)} ไฟล์ (ลืมคัดลอกกลับ?)", missing_local)


# =============================================================================== K15 timelapse
def jpeg_size(p: Path):
    b = p.read_bytes()
    if b[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7 or m == 0xFF:
            i += 1 if m == 0xFF else 2
            continue
        ln = struct.unpack(">H", b[i + 2:i + 4])[0]
        if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", b[i + 5:i + 9])
            return w, h
        i += 2 + ln
    return None


def mp4_duration(p: Path):
    with open(p, "rb") as f:
        data = f.read()

    def boxes(buf, start, end):
        i = start
        while i + 8 <= end:
            size, typ = struct.unpack(">I4s", buf[i:i + 8])
            hdr = 8
            if size == 1:
                size = struct.unpack(">Q", buf[i + 8:i + 16])[0]
                hdr = 16
            elif size == 0:
                size = end - i
            if size < hdr:
                return
            yield typ, i + hdr, i + size
            i += size
    for typ, s, e in boxes(data, 0, len(data)):
        if typ == b"moov":
            for t2, s2, e2 in boxes(data, s, e):
                if t2 == b"mvhd":
                    v = data[s2]
                    if v == 1:
                        ts, dur = struct.unpack(">IQ", data[s2 + 20:s2 + 32])
                    else:
                        ts, dur = struct.unpack(">II", data[s2 + 12:s2 + 20])
                    return dur / ts if ts else None
    return None


def gif_info(p: Path):
    """(width, height, duration วินาที, frames) จาก GIF89a ด้วย stdlib"""
    b = p.read_bytes()
    if b[:3] != b"GIF":
        return None
    w, h, flags = struct.unpack("<HHB", b[6:11])
    i = 13 + (3 * (2 ** ((flags & 7) + 1)) if flags & 0x80 else 0)
    delay, frames = 0, 0

    def skip_sub(j):
        while j < len(b):
            n = b[j]
            j += 1
            if n == 0:
                return j
            j += n
        return j
    while i < len(b):
        c = b[i]
        if c == 0x3B:
            break
        if c == 0x21:
            label = b[i + 1]
            if label == 0xF9 and i + 6 < len(b):
                delay += struct.unpack("<H", b[i + 4:i + 6])[0]
            i = skip_sub(i + 2)
        elif c == 0x2C:
            frames += 1
            fl = b[i + 9]
            i += 10 + (3 * (2 ** ((fl & 7) + 1)) if fl & 0x80 else 0)
            i = skip_sub(i + 1)
        else:
            break
    return w, h, delay / 100.0, frames


def check_k15(ctx, rep):
    t = "timelapse: sha256 ทุกภาพอยู่ใน heartbeat"
    if ctx.live is None:
        rep.add("SKIP", "K15", t, "ไม่ได้ใส่ --evidence หรือไม่พบ evidence/live")
        return
    fdir = ctx.live / "timelapse" / "frames"
    frames = sorted(p for p in fdir.glob("*.jpg")) if fdir.is_dir() else []
    if not frames:
        rep.add("SKIP", "K15", t, f"ยังไม่มีภาพใน {fdir}")
        return
    pat = re.compile(r"^(train|eval)_(\d{4,})\.jpg$")
    byphase: dict[str, list[tuple[int, Path]]] = {}
    oddname = []
    for p in frames:
        m = pat.match(p.name)
        if not m:
            oddname.append(p.name)
            continue
        byphase.setdefault(m.group(1), []).append((int(m.group(2)), p))
    first_seen = {}
    if ctx.hb is None:
        rep.add("SKIP", "K15", t, f"{len(frames)} ภาพ แต่ไม่มี heartbeat.jsonl")
    else:
        miss, mism = [], []
        for p in frames:
            s = sha256_file(p)
            key = "live/timelapse/frames/" + p.name
            hist = ctx.hb.file_hist.get(key, [])        # (idx, ts, sha, phase) ของ path นี้
            seen = ctx.hb.sha_seen.get(s, [])           # (idx, ts, key, phase) ของ sha นี้ (ทุก path)
            if not seen:
                miss.append(f"{p.name}: sha256 {s[:12]}… ไม่อยู่ใน heartbeat")
            elif hist and hist[-1][2] != s:
                mism.append(f"{p.name}: sha256 ปัจจุบันไม่ตรงค่าล่าสุดใน heartbeat (ภาพถูกแก้/แทนที่)")
            if seen:
                first_seen[p.name] = (seen[0][1], seen[0][3])
        det = miss + mism
        rep.add("PASS" if not det else "FAIL", "K15", t,
                f"{len(frames)} ภาพ · ไม่อยู่ในโซ่ {len(miss)} · ไม่ตรงค่าล่าสุด {len(mism)}", det)
    if oddname:
        rep.add("WARN", "K15", "ชื่อภาพ timelapse", f"{len(oddname)} ไฟล์ไม่ตรง train_NNNN.jpg/eval_NNNN.jpg", oddname)
    for ph, lst in sorted(byphase.items()):
        idx = [i for i, _ in lst]
        gaps = [f"ขาด {ph}_{i:04d}.jpg" for i in range(1, max(idx) + 1) if i not in set(idx)]
        if ph == "train" and len(lst) > 180:
            rep.add("FAIL", "K15", "จำนวนภาพ train ≤ 180", f"{len(lst)} ภาพ")
        if gaps:
            rep.add("WARN", "K15", f"ลำดับภาพ {ph}", f"เลขไม่ต่อเนื่อง {len(gaps)} จุด", gaps)
    # เวลาภาพ (ห่าง 20 ± 5 วินาที)
    t2 = "timelapse: เวลาภาพเรียงห่าง 20±5 วินาที และอยู่ในช่วง train/eval"
    cl = Path(ctx.a.capture_log).expanduser() if ctx.a.capture_log else None
    if cl is None:
        d = APP_DIR / "dashboard" / "runtime" / "capture.log"
        cl = d if d.is_file() else None
    cap_t = {}
    if cl and cl.is_file():
        for line in cl.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^(\S+)\s+captured\s+((?:train|eval)_\d{4,}\.jpg)\b", line)
            if m and parse_us(m.group(1)) is not None:
                cap_t[m.group(2)] = parse_us(m.group(1))   # ครั้งล่าสุดของชื่อนั้น
    if not cap_t:
        info = ""
        if first_seen and ctx.hb:
            for ph, lst in sorted(byphase.items()):
                w = ctx.hb.windows(ph)
                if w:
                    dur = sum(((x["next"] or x["last"]) - x["first"]) for x in w) / 1e6
                    info += f" · {ph}: {len(lst)} ภาพ / ช่วง {dur / 60:.1f} นาที ≈ 1 ภาพต่อ {dur / max(len(lst), 1):.1f} วินาที"
        rep.add("SKIP", "K15", t2, "ไม่มีเวลาของแต่ละภาพ (ใส่ --capture-log ของ dashboard/capture.py) · "
                "heartbeat ละเอียด 60 วินาทีในช่วง train จึงยืนยันระยะ 20 วินาทีไม่ได้" + info)
        return
    det, warn = [], []
    for ph, lst in sorted(byphase.items()):
        named = [(i, p.name, cap_t.get(p.name)) for i, p in sorted(lst)]
        nolog = [n for _, n, x in named if x is None]
        if nolog:
            det.append(f"{ph}: {len(nolog)} ภาพไม่มีใน capture log (เช่น {nolog[:3]})")
        seq = [(n, x) for _, n, x in named if x is not None]
        for (n1, a), (n2, b) in zip(seq, seq[1:]):
            d = (b - a) / 1e6
            if not 15 <= d <= 25:
                det.append(f"{n1} → {n2}: ห่าง {d:.0f} วินาที")
        if ctx.hb:
            wins = ctx.hb.windows(ph)
            for n, x in seq:
                if not any(w["first"] - 5_000_000 <= x <= (w["next"] or w["last"]) + 5_000_000 for w in wins):
                    det.append(f"{n}: เวลา {fmt_us(x)} อยู่นอกช่วง phase {ph}")
                fs = first_seen.get(n)
                if fs and fs[0] - x > 120_000_000:
                    det.append(f"{n}: ปรากฏใน heartbeat ช้ากว่าเวลาจับ {(fs[0] - x) / 1e6:.0f} วินาที (> 60 วินาที + รอบ heartbeat)")
                elif fs and fs[0] < x - 5_000_000:
                    warn.append(f"{n}: ปรากฏใน heartbeat ก่อนเวลาจับ {(x - fs[0]) / 1e6:.0f} วินาที (นาฬิกาสองเครื่องไม่ตรง?)")
    rep.add("PASS" if not det else "FAIL", "K15", t2, f"capture log {cl} · {len(cap_t)} ภาพมีเวลา · ปัญหา {len(det)}", det)
    if warn:
        rep.add("WARN", "K15", "เวลา capture log ↔ heartbeat", f"{len(warn)} ภาพ", warn)


# =============================================================================== เพดานขนาดไฟล์
def check_sizes(ctx, rep):
    did = False
    if ctx.live:
        fdir = ctx.live / "timelapse" / "frames"
        frames = sorted(fdir.glob("*.jpg")) if fdir.is_dir() else []
        if frames:
            did = True
            big = [f"{p.name}: {p.stat().st_size / KB:.0f} KB" for p in frames if p.stat().st_size > 150 * KB]
            tot = sum(p.stat().st_size for p in frames)
            wbad = []
            for p in frames:
                wh = jpeg_size(p)
                if wh is None or wh[0] != 1280:
                    wbad.append(f"{p.name}: {wh}")
            det = big + ([f"รวม {tot / MB:.1f} MB > 30 MB"] if tot > 30 * MB else [])
            rep.add("PASS" if not det else "FAIL", "SIZE", "ภาพ timelapse ≤ 150 KB/ภาพ · รวม ≤ 30 MB",
                    f"{len(frames)} ภาพ · ใหญ่สุด {max(p.stat().st_size for p in frames) / KB:.0f} KB · รวม {tot / MB:.1f} MB", det)
            if wbad:
                rep.add("WARN", "SIZE", "ภาพ timelapse กว้าง 1280 px", f"{len(wbad)} ภาพไม่ใช่ 1280", wbad)
        vids = [p for p in (ctx.live / "timelapse" / "train.mp4", ctx.live / "timelapse" / "eval.mp4") if p.is_file()]
        if vids:
            did = True
            det, info = [], []
            for p in vids:
                d = mp4_duration(p)
                info.append(f"{p.name} {p.stat().st_size / MB:.1f} MB {d if d is None else round(d)} วินาที")
                if p.stat().st_size > 10 * MB:
                    det.append(f"{p.name} > 10 MB")
                if d is None:
                    det.append(f"{p.name}: อ่านความยาวไม่ได้ (ไม่ใช่ MP4?)")
                elif d > 180:
                    det.append(f"{p.name}: ยาว {d:.0f} วินาที > 3 นาที")
            if sum(p.stat().st_size for p in vids) > 20 * MB:
                det.append("train.mp4 + eval.mp4 > 20 MB")
            rep.add("PASS" if not det else "FAIL", "SIZE", "train.mp4/eval.mp4 ≤ 10 MB · ≤ 3 นาที · รวม ≤ 20 MB", " · ".join(info), det)
        else:
            rep.add("SKIP", "SIZE", "train.mp4/eval.mp4", f"ยังไม่มีใน {ctx.live / 'timelapse'}")
        bc = ctx.live / "vast_backcheck.mp4"
        if bc.is_file():
            did = True
            d = mp4_duration(bc)
            det = ([f"{bc.stat().st_size / MB:.1f} MB > 10 MB"] if bc.stat().st_size > 10 * MB else []) + \
                  (["อ่านความยาวไม่ได้"] if d is None else [f"ยาว {d:.0f} วินาที > 60"] if d > 60 else [])
            rep.add("PASS" if not det else "FAIL", "SIZE", "vast_backcheck.mp4 ≤ 10 MB · ≤ 60 วินาที",
                    f"{bc.stat().st_size / MB:.1f} MB · {d if d is None else round(d, 1)} วินาที", det)
        else:
            rep.add("SKIP", "SIZE", "vast_backcheck.mp4", "ยังไม่มีไฟล์ (ทำหลังลบเครื่อง)")
    gifdir = None
    if ctx.repo:
        for c in (ctx.repo / "hw" / "evidence" / "gif", ctx.repo / "evidence" / "gif"):
            if c.is_dir():
                gifdir = c
                break
    gifs = sorted(gifdir.glob("*.gif")) if gifdir else []
    if gifs:
        did = True
        det, warn = [], []
        for p in gifs:
            gi = gif_info(p)
            if p.stat().st_size > 3 * MB:
                det.append(f"{p.name}: {p.stat().st_size / MB:.1f} MB > 3 MB")
            if gi is None:
                det.append(f"{p.name}: ไม่ใช่ GIF")
                continue
            if gi[2] > 20.05:
                det.append(f"{p.name}: ยาว {gi[2]:.1f} วินาที > 20")
            if gi[0] != 960:
                warn.append(f"{p.name}: กว้าง {gi[0]} px (spec 960)")
        tot = sum(p.stat().st_size for p in gifs)
        if tot > 90 * MB:
            det.append(f"GIF รวม {tot / MB:.1f} MB > 90 MB")
        rep.add("PASS" if not det else "FAIL", "SIZE", "GIF ≤ 3 MB · ≤ 20 วินาที · รวม ≤ 90 MB",
                f"{len(gifs)} ไฟล์ · รวม {tot / MB:.1f} MB", det)
        if warn:
            rep.add("WARN", "SIZE", "ความกว้าง GIF", f"{len(warn)} ไฟล์ไม่ใช่ 960 px", warn)
    roots = ctx.evidence_roots()
    if roots:
        did = True
        allf = [p for r in roots for p in r.rglob("*") if p.is_file() and ".git" not in p.parts]
        big = [f"{p}: {p.stat().st_size / MB:.1f} MB" for p in allf if p.stat().st_size > 25 * MB]
        tot = sum(p.stat().st_size for p in allf)
        det = big + ([f"รวม {tot / MB:.1f} MB > 200 MB"] if tot > 200 * MB else [])
        rep.add("PASS" if not det else "FAIL", "SIZE", "evidence/ (2 branch) ไม่มีไฟล์ > 25 MB · รวม ≤ 200 MB",
                f"{len(allf)} ไฟล์ · รวม {tot / MB:.1f} MB · จาก {', '.join(map(str, roots))}", det)
    if ctx.R and (ctx.R / "serving").is_dir():
        det, warn = [], []
        for p in (ctx.R / "serving").iterdir():
            if p.is_file():
                s = p.stat().st_size
                if s > 100 * MB:
                    det.append(f"{p.name}: {s / MB:.0f} MB > 100 MB (GitHub ไม่รับ)")
                elif s > 50 * MB and p.suffix != ".gz":
                    warn.append(f"{p.name}: {s / MB:.0f} MB > 50 MB ควรบีบอัดเป็น .gz")
        if det or warn:
            rep.add("FAIL" if det else "WARN", "SIZE", "ไฟล์ล็อกใน results/serving", f"{len(det) + len(warn)} ไฟล์", det + warn)
    if not did:
        rep.add("SKIP", "SIZE", "เพดานขนาดไฟล์", "ยังไม่มีไฟล์ timelapse / วิดีโอ / GIF / evidence ให้ตรวจ")


# =============================================================================== K2 tag / label / nonce
def check_k2(ctx, rep):
    exp_tag = f"hw-{ctx.examinee}-{ctx.nonce[:6]}"
    rep.add("PASS" if exp_tag == ctx.tag else "FAIL", "K2", "ป้ายเครื่องตามสูตร hw-<เลขผู้สอบ><a|b>-<nonce6>",
            f"{ctx.tag} (สูตรได้ {exp_tag})")
    seed = int(hashlib.sha256(ctx.nonce.encode()).hexdigest()[:8], 16)
    checks = []   # (ชื่อ, จำนวนที่ตรวจ, รายการผิด)

    def jl(rel):
        p, rows, _ = ctx.jsonl(rel)
        if p:
            bad = [f"บรรทัด {r['_line']}: tag={r.get('tag')!r}" for r in rows if r.get("tag") != ctx.tag]
            checks.append((Path(rel).name, len(rows), bad))
    for rel in ("quality/predictions.jsonl", "quality/baseline_predictions.jsonl", "train/val_predictions.jsonl",
                "serving/loadgen_raw.jsonl"):
        jl(rel)
    for rel in ("train/train-log.csv", "train/val-log.csv"):
        p = find(ctx.R, rel)
        if p:
            rows = read_csv(p)
            bad = [f"บรรทัด {i + 2}: tag={r.get('tag')!r}" for i, r in enumerate(rows) if r.get("tag") != ctx.tag]
            checks.append((Path(rel).name, len(rows), bad))
    lp, log, _ = ctx.access_log()
    if lp:
        checks.append(("nginx_access.log", len(log), [f"บรรทัด {x['i']}: {x['tag']!r}" for x in log if x["tag"] != ctx.tag]))
    for rel in ("serving/failover_timeline.json", "train/model-card.json", "train/train-config.json"):
        p = find(ctx.R, rel)
        if p:
            d = read_json(p)
            bad = [] if d.get("tag") == ctx.tag else [f"tag={d.get('tag')!r}"]
            if rel.endswith("train-config.json") and d.get("seed") != seed:
                bad.append(f"seed={d.get('seed')!r} ≠ สูตร {seed}")
            checks.append((Path(rel).name, 1, bad))
    if ctx.hb:
        bad = [f"บรรทัด {i + 1}: tag={r.get('tag')!r} nonce={r.get('nonce')!r}" for i, r in enumerate(ctx.hb.recs)
               if r and (r.get("tag") != ctx.tag or r.get("nonce") != ctx.nonce)]
        checks.append(("heartbeat.jsonl (tag+nonce)", len(ctx.hb.raw), bad))
    if ctx.live and (ctx.live / "TAG").is_file():
        v = (ctx.live / "TAG").read_text(encoding="utf-8").strip()
        checks.append(("evidence/live/TAG", 1, [] if v == ctx.tag else [f"{v!r}"]))
    if ctx.live:
        for name in ("vast_instance_start.json", "vast_instance_end.json"):
            p = ctx.live / name
            if p.is_file():
                d = read_json(p)
                d = d[0] if isinstance(d, list) and d else d
                lab = d.get("label") if isinstance(d, dict) else None
                checks.append((f"{name} label", 1, [] if lab == ctx.tag else [f"label={lab!r}"]))
    if ctx.repo:
        for c in (ctx.repo / "hw" / "app" / ".env.example", ctx.repo / "app" / ".env.example"):
            if c.is_file():
                m = re.search(r"^STUDENT_TAG=(.*)$", c.read_text(encoding="utf-8"), re.M)
                v = m.group(1).strip().strip('"\'') if m else None
                checks.append((".env.example STUDENT_TAG", 1, [] if v == ctx.tag else [f"{v!r}"]))
                break
        sp = ctx.repo / "submission.json"
        if sp.is_file():
            v = read_json(sp).get("tag")
            checks.append(("submission.json tag", 1, [] if v == ctx.tag else [f"{v!r}"]))
    if not checks:
        rep.add("SKIP", "K2", "tag ในทุกล็อก", "ยังไม่มีไฟล์ให้ตรวจ")
        return
    for name, n, bad in checks:
        rep.add("PASS" if not bad else "FAIL", "K2", f"tag/label: {name}", f"ตรวจ {n} · ผิด {len(bad)}", bad)


# =============================================================================== machine JSON secrets
def _find_keys(obj, path=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in SECRET_KEYS:
                out.append((path + "/" + k, v))
            out += _find_keys(v, path + "/" + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _find_keys(v, f"{path}[{i}]")
    return out


def check_machine_json(ctx, rep):
    t = "ไฟล์ JSON ของเครื่องไม่มี extra_env/jupyter_token/onstart/ssh_key"
    if ctx.live is None:
        rep.add("SKIP", "SEC", t, "ไม่มี --evidence")
        return
    files = sorted(p for p in ctx.live.glob("*.json") if "storage" not in p.name.lower())
    if not files:
        rep.add("SKIP", "SEC", t, f"ยังไม่มี *.json ใน {ctx.live}")
        return
    fail, warn = [], []
    for p in files:
        try:
            d = read_json(p)
        except Exception as e:  # noqa: BLE001
            fail.append(f"{p.name}: อ่าน JSON ไม่ได้ ({e})")
            continue
        for path, v in _find_keys(d):
            empty = v in (None, "", [], {}) or (isinstance(v, str) and re.fullmatch(r"[<\[(*]*\s*(redacted|removed|\*+)\s*[>\])]*", v, re.I))
            (warn if empty else fail).append(f"{p.name}{path}: {'ค่าว่าง/ปิดบังแล้ว' if empty else 'มีค่า (ไม่แสดง)'}")
    if fail:
        rep.add("FAIL", "SEC", t, f"{len(files)} ไฟล์ · มีค่าลับ {len(fail)} จุด", fail + warn)
    elif warn:
        rep.add("WARN", "SEC", t, f"{len(files)} ไฟล์ · มี key แต่ค่าว่าง {len(warn)} จุด (ลบ key ทิ้งจะชัดกว่า)", warn)
    else:
        rep.add("PASS", "SEC", t, f"{len(files)} ไฟล์: {', '.join(p.name for p in files)}")


# =============================================================================== secret scan ทุก branch
SECRET_PATTERNS = [
    ("github_pat", "github" + r"_pat_[A-Za-z0-9_]{20,}"),
    ("gh_token", r"\bgh[opsur]" + r"_[A-Za-z0-9]{30,}"),
    ("sk-key", r"(^|[^A-Za-z0-9_-])s" + r"k-[A-Za-z0-9_-]{20,}"),
    ("private_key", "-----BEGIN " + r"([A-Z0-9]+ )*PRIVATE KEY-----"),
]
# รูปแบบหลวม (WARN): prefix เดียวกันแต่สั้นกว่า เช่น token ที่ถูกตัด/ตัวอย่าง · ไม่รวม '...' หรือ '<...>'
SECRET_LOOSE = [
    ("github_pat?", "github" + r"_pat_[A-Za-z0-9_]{6,}"),
    ("gh_token?", r"\bgh[opsur]" + r"_[A-Za-z0-9]{8,}"),
    ("sk-key?", r"(^|[^A-Za-z0-9_-])s" + r"k-[A-Za-z0-9_-]{8,}"),
    ("private_key?", "BEGIN " + r"[A-Z ]*PRIVATE"),
]


def _git(repo, *args, timeout=120):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,
                          errors="replace")


def check_secrets(ctx, rep):
    t = "สแกนความลับทุก branch/tag (git grep ต่อ ref)"
    if ctx.repo is None:
        rep.add("SKIP", "SEC", t, "ไม่ได้ใส่ --repo")
        return
    r = _git(ctx.repo, "rev-parse", "--is-inside-work-tree")
    if r.returncode != 0:
        rep.add("SKIP", "SEC", t, f"{ctx.repo} ไม่ใช่ git repository")
        return
    refs = _git(ctx.repo, "for-each-ref", "--format=%(objectname) %(refname)").stdout.split("\n")
    commits: dict[str, list[str]] = {}
    for line in refs:
        if " " in line:
            sha, name = line.split(" ", 1)
            c = _git(ctx.repo, "rev-parse", "--verify", "-q", sha + "^{commit}").stdout.strip()
            if c:
                commits.setdefault(c, []).append(name)
    if not commits:
        h = _git(ctx.repo, "rev-parse", "--verify", "-q", "HEAD").stdout.strip()
        if h:
            commits[h] = ["HEAD"]
    if not commits:
        rep.add("SKIP", "SEC", t, "repository ยังไม่มี commit")
        return
    hits, fhits, loose = [], [], []
    strict_at = set()
    for c, names in commits.items():
        label = names[0].replace("refs/heads/", "").replace("refs/remotes/", "").replace("refs/tags/", "tag:")
        for strict, pats in ((True, SECRET_PATTERNS), (False, SECRET_LOOSE)):
            for pname, pat in pats:
                g = _git(ctx.repo, "grep", "-I", "-n", "-o", "-E", "-e", pat, c, "--")
                if g.returncode not in (0, 1):
                    rep.add("FAIL", "SEC", t, f"git grep ล้มที่ {label}: {g.stderr.strip()[:200]}")
                    return
                for line in g.stdout.splitlines():
                    parts = line.split(":", 3)          # <commit>:<path>:<line>:<match>
                    if len(parts) != 4:
                        continue
                    where = (label, parts[1], parts[2])
                    msg = f"[{label}] {parts[1]}:{parts[2]} {pname} {mask(re.sub(r'^[^A-Za-z-]', '', parts[3]))}"
                    if strict:
                        strict_at.add(where)
                        hits.append(msg)
                    elif where not in strict_at:
                        loose.append(msg)
        names_out = _git(ctx.repo, "ls-tree", "-r", "--name-only", c).stdout.splitlines()
        for path in names_out:
            base = path.rsplit("/", 1)[-1]
            bl = base.lower()
            if (bl == ".env" or (bl.startswith(".env.") and bl not in (".env.example",))):
                fhits.append(f"[{label}] {path}: ไฟล์ .env (มีได้เฉพาะ .env.example)")
            elif fnmatch.fnmatch(bl, "*storage*.json"):
                fhits.append(f"[{label}] {path}: storage state ของ Playwright (ไม่ได้เปิดอ่าน)")
    det = sorted(set(hits)) + sorted(set(fhits))
    rep.add("PASS" if not det else "FAIL", "SEC", t,
            f"{len(commits)} commit จาก {sum(len(v) for v in commits.values())} ref · พบรูปแบบความลับ {len(set(hits))} · "
            f"ไฟล์ต้องห้าม {len(set(fhits))} (ตรวจเฉพาะปลาย ref ไม่รวมประวัติ เว้นแต่ใส่ --history)", det)
    if loose:
        rep.add("WARN", "SEC", "รูปแบบคล้ายความลับ (สั้นกว่าปกติ) ควรเปิดดูเอง", f"{len(set(loose))} จุด", sorted(set(loose)))
    if ctx.a.history:
        hh = []
        for pname, pat in SECRET_PATTERNS:
            g = _git(ctx.repo, "log", "--all", "-E", f"-G{pat}", "--format=%h", timeout=600)
            for h in sorted(set(g.stdout.split())):
                hh.append(f"commit {h}: diff มีรูปแบบ {pname}")
        g = _git(ctx.repo, "log", "--all", "--format=%h", "--name-only", "--diff-filter=A", timeout=600)
        cur = None
        for line in g.stdout.splitlines():
            if re.fullmatch(r"[0-9a-f]{7,40}", line.strip()):
                cur = line.strip()
            elif line.strip():
                bl = line.strip().rsplit("/", 1)[-1].lower()
                if bl == ".env" or (bl.startswith(".env.") and bl != ".env.example") or fnmatch.fnmatch(bl, "*storage*.json"):
                    hh.append(f"commit {cur}: เพิ่มไฟล์ {line.strip()}")
        rep.add("PASS" if not hh else "FAIL", "SEC", "สแกนความลับในประวัติทุก commit (--history)", f"พบ {len(hh)}", hh)


# =============================================================================== README ↔ submission.json
def check_readme(ctx, rep):
    t = "README header ตรง submission.json"
    if ctx.repo is None:
        rep.add("SKIP", "SUB", t, "ไม่ได้ใส่ --repo")
        return
    rp, sp = ctx.repo / "README.md", ctx.repo / "submission.json"
    if not rp.is_file() or not sp.is_file():
        rep.add("SKIP", "SUB", t, f"ยังไม่มี {'README.md' if not rp.is_file() else ''} {'submission.json' if not sp.is_file() else ''}".strip())
        return
    sub = read_json(sp)
    lines = [ln.strip() for ln in rp.read_text(encoding="utf-8").splitlines()]
    body = [ln for ln in lines if ln and not ln.startswith("```")]
    head = body[:20]
    det = []
    if not head or head[0] != "แบบทดสอบจบการศึกษา Teaching CWN":
        det.append(f"บรรทัดแรกต้องเป็น 'แบบทดสอบจบการศึกษา Teaching CWN' ได้ {head[0] if head else None!r}")

    def grab(rx):
        for ln in head:
            m = re.match(rx, ln)
            if m:
                return m
        return None
    name = grab(r"^ชื่อ-นามสกุล:\s*(.+)$")
    emp = grab(r"^รหัสพนักงาน:\s*(.+)$")
    exa = grab(r"^เลขผู้สอบ:\s*(\d+)\s*$")
    this = grab(r"^repository นี้:\s*แทร็ก\s*([AB])\s*ข้อ\s*(\d+)\b\s*(.*)$")
    tra = grab(r"^แทร็ก A:\s*ข้อ\s*(\d+)\b")
    trb = grab(r"^แทร็ก B:\s*ข้อ\s*(\d+)\b")
    for lbl, m in (("ชื่อ-นามสกุล", name), ("รหัสพนักงาน", emp), ("เลขผู้สอบ", exa), ("repository นี้", this),
                   ("แทร็ก A", tra), ("แทร็ก B", trb)):
        if m is None:
            det.append(f"ไม่พบบรรทัด '{lbl}:' ใน 20 บรรทัดแรก")
    if name and (str(sub.get("full_name", "")).strip() != name.group(1).strip() or "<" in name.group(1)):
        det.append(f"full_name: README {name.group(1)!r} ≠ submission {sub.get('full_name')!r}")
    if emp and (str(sub.get("employee_id", "")).strip() != emp.group(1).strip() or "<" in emp.group(1)):
        det.append(f"employee_id: README {emp.group(1)!r} ≠ submission {sub.get('employee_id')!r}")
    if exa and str(sub.get("examinee")) != exa.group(1):
        det.append(f"examinee: README {exa.group(1)} ≠ submission {sub.get('examinee')!r}")
    if this:
        if str(sub.get("track")) != this.group(1):
            det.append(f"track: README {this.group(1)} ≠ submission {sub.get('track')!r}")
        if str(sub.get("problem")) != this.group(2):
            det.append(f"problem: README {this.group(2)} ≠ submission {sub.get('problem')!r}")
    if tra and this and this.group(1) == "A" and tra.group(1) != this.group(2):
        det.append(f"บรรทัด 'แทร็ก A: ข้อ {tra.group(1)}' ≠ 'repository นี้' ข้อ {this.group(2)}")
    # ค่าที่ต้องเป็นของงานนี้
    exp_exa = int(re.match(r"\d+", ctx.examinee).group(0))
    exp_track = ctx.examinee[-1].upper()
    if sub.get("examinee") != exp_exa:
        det.append(f"submission.examinee={sub.get('examinee')!r} (ต้องเป็นจำนวนเต็ม {exp_exa})")
    if sub.get("track") != exp_track or sub.get("problem") != ctx.a.problem:
        det.append(f"submission track/problem = {sub.get('track')!r}/{sub.get('problem')!r} (งานนี้ {exp_track}/{ctx.a.problem})")
    for k in ("full_name", "employee_id", "hw_final_commit"):
        if not str(sub.get(k) or "").strip():
            det.append(f"submission.json ไม่มี {k}")
    if f"/{ctx.a.repo_name}" not in "\n".join(head):
        det.append(f"ไม่พบลิงก์ github.com/<owner>/{ctx.a.repo_name} ในส่วนหัว")
    rep.add("PASS" if not det else "FAIL", "SUB", t,
            f"full_name/employee_id/problem/track/examinee · ปัญหา {len(det)}", det)
    hc = str(sub.get("hw_final_commit") or "")
    r = _git(ctx.repo, "rev-parse", "--verify", "-q", "hw-final^{commit}") if (ctx.repo / ".git").exists() else None
    if r is None or r.returncode != 0:
        rep.add("SKIP", "SUB", "hw_final_commit ↔ tag hw-final", "ยังไม่มี tag hw-final ใน repo นี้")
    else:
        t2 = "hw_final_commit ↔ tag hw-final"
        c = r.stdout.strip()
        hcl = hc.strip().lower()
        if hcl and re.fullmatch(r"[0-9a-f]{7,40}", hcl) and c.startswith(hcl):
            rep.add("PASS", "SUB", t2, f"tag {c[:12]} = submission {hcl[:12]}")
            return
        full = _git(ctx.repo, "rev-parse", "--verify", "-q", hcl + "^{commit}").stdout.strip() \
            if re.fullmatch(r"[0-9a-f]{7,40}", hcl) else ""
        if not full:
            rep.add("FAIL", "SUB", t2, f"tag {c[:12]} · submission.hw_final_commit={hc[:40]!r} ไม่ใช่ commit ใน repo นี้")
            return
        anc = _git(ctx.repo, "merge-base", "--is-ancestor", full, c).returncode == 0
        if not anc:
            rep.add("FAIL", "SUB", t2, f"tag {c[:12]} · submission {full[:12]} ไม่ใช่ commit ของ tag และไม่ใช่บรรพบุรุษของ tag")
            return
        changed = _git(ctx.repo, "diff", "--name-only", full, c).stdout.split()
        rep.add("WARN", "SUB", t2,
                f"tag {c[:12]} · submission {full[:12]} เป็นบรรพบุรุษของ tag ({len(changed)} ไฟล์ต่างกัน) · "
                "commit ใส่ hash ของตัวเองไม่ได้ ให้กรอก commit ของ tag ใน Google Form และให้ hw_final_commit อยู่ห่างไม่เกิน 1 commit",
                [f"เปลี่ยนหลัง hw_final_commit: {x}" for x in changed])


# =============================================================================== K12 cost
def _md_tables(text):
    tables, cur = [], []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("|") and s.count("|") >= 2:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            cur.append(cells)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def _money(s):
    m = re.findall(r"-?\$?\s*-?\d[\d,]*\.?\d*", str(s))
    vals = []
    for x in m:
        x = x.replace("$", "").replace(",", "").replace(" ", "")
        try:
            vals.append(float(x))
        except ValueError:
            pass
    return vals


def check_k12(ctx, rep):
    t = "cost.md ยอดรวม ↔ vast_billing.csv (≤ 1%)"
    cp = find(ctx.R, "cost.md")
    bp = ctx.live / "vast_billing.csv" if ctx.live else None
    inst = None
    if ctx.live:
        for name in ("vast_instance_start.json", "vast_instance_end.json"):
            p = ctx.live / name
            if p.is_file():
                try:
                    d = read_json(p)
                    d = d[0] if isinstance(d, list) and d else d
                    inst = str(d.get("id") or d.get("instance_id") or "") or inst
                except Exception:  # noqa: BLE001
                    pass
    if inst is None and ctx.hb:
        inst = next((str(r.get("instance_id")) for _, r, _ in ctx.hb.ok if r.get("instance_id")), None)
    if cp is None or bp is None or not bp.is_file():
        rep.add("SKIP", "K12", t, f"ยังไม่มี {'results/cost.md ' if cp is None else ''}"
                f"{'evidence/live/vast_billing.csv' if bp is None or not bp.is_file() else ''}".strip())
    else:
        keys = [k for k in (inst, ctx.tag) if k]
        # cost.md
        total, how = None, ""
        for tb in _md_tables(cp.read_text(encoding="utf-8")):
            hdr = [c.lower() for c in tb[0]]
            col = next((i for i, c in enumerate(hdr) if "ยอดรวม" in c or c == "total" or "total" in c), None)
            if col is None:
                continue
            rows = [r for r in tb[1:] if any(k and k in " ".join(r) for k in keys)]
            if not rows and len(tb) == 2:
                rows = tb[1:]
            if len(rows) == 1 and col < len(rows[0]) and _money(rows[0][col]):
                total, how = _money(rows[0][col])[-1], f"ตาราง คอลัมน์ '{tb[0][col]}' แถวของ instance"
                break
        if total is None:
            for tb in _md_tables(cp.read_text(encoding="utf-8")):
                for r in tb:
                    if r and re.search(r"ยอดรวม|^total", r[0], re.I) and _money(" ".join(r[1:])):
                        total, how = _money(" ".join(r[1:]))[-1], f"แถว '{r[0]}'"
                        break
                if total is not None:
                    break
        # billing
        with open(bp, encoding="utf-8-sig", errors="replace") as fh:
            brows = list(csv.DictReader(fh))
        hdrs = list(brows[0].keys()) if brows else []
        amt = next((h for h in hdrs if re.search(r"amount", h or "", re.I)), None) or \
            next((h for h in hdrs if re.search(r"cost|charge|total|usd|\$", h or "", re.I)), None)
        mine = [r for r in brows if any(k and k in " ".join(str(v) for v in r.values()) for k in keys)]
        if total is None:
            rep.add("FAIL", "K12", t, "มี cost.md แต่อ่านยอดรวมไม่ได้ (ต้องมีตารางที่มีคอลัมน์/แถว 'ยอดรวม' หรือ 'total' "
                    f"และแถวของ instance {inst} / {ctx.tag})")
        elif amt is None or not mine:
            rep.add("FAIL", "K12", t, f"หาแถวของ instance {inst} / {ctx.tag} หรือคอลัมน์ยอดเงินใน vast_billing.csv ไม่ได้ "
                    f"(คอลัมน์ {hdrs}) · cost.md = {total}")
        else:
            vals = [_money(r.get(amt))[-1] for r in mine if _money(r.get(amt))]
            bill = abs(sum(vals))
            diff = abs(abs(total) - bill)
            ok = bill > 0 and diff <= 0.01 * bill
            rep.add("PASS" if ok else "FAIL", "K12", t,
                    f"cost.md {total:.4f} ({how}) · billing {bill:.4f} จาก {len(vals)} แถว คอลัมน์ '{amt}' · "
                    f"ต่าง {100 * diff / bill if bill else float('inf'):.2f}%")
    # instances_empty.txt
    t2 = "instances_empty.txt: เวลาบรรทัดแรกหลัง heartbeat สุดท้าย และไม่มีเครื่องป้ายนี้"
    ip = ctx.live / "instances_empty.txt" if ctx.live else None
    if ip is None or not ip.is_file():
        rep.add("SKIP", "K12", t2, "ยังไม่มี evidence/live/instances_empty.txt")
        return
    txt = ip.read_text(encoding="utf-8", errors="replace")
    first = txt.splitlines()[0].strip() if txt.strip() else ""
    m = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?\s*(?:Z|UTC|[+-]\d\d:?\d\d)?", first)
    tt = parse_us(m.group(0).replace(" UTC", "Z").replace("UTC", "Z")) if m else None
    det = []
    if ctx.tag in txt:
        det.append(f"ยังมีป้าย {ctx.tag} ในรายการเครื่อง")
    if inst and re.search(rf"\b{re.escape(inst)}\b", "\n".join(txt.splitlines()[1:])):
        det.append(f"ยังมี instance id {inst} ในรายการเครื่อง")
    last = ctx.hb.ok[-1][2] if ctx.hb and ctx.hb.ok else None
    if tt is None:
        det.append(f"บรรทัดแรกไม่มีเวลา UTC ที่อ่านได้: {first[:60]!r}")
    elif last is not None and tt <= last:
        det.append(f"เวลา {fmt_us(tt)} ไม่หลัง heartbeat สุดท้าย {fmt_us(last)}")
    rep.add("PASS" if not det else "FAIL", "K12", t2, f"เวลา {fmt_us(tt)} · heartbeat สุดท้าย {fmt_us(last)}", det)


# =============================================================================== main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", help="โฟลเดอร์ hw/results")
    ap.add_argument("--evidence", help="clone ของ branch evidence-live (มี evidence/live/)")
    ap.add_argument("--repo", help="root ของ repository ที่ส่ง (README.md · submission.json · git)")
    ap.add_argument("--release-dir", help="โฟลเดอร์ที่มี asset ของ Release hw-final (best.pt · baseline.pt)")
    ap.add_argument("--capture-log", help="capture.log ของ dashboard/capture.py (เวลาของแต่ละภาพ timelapse) "
                    "ค่าเริ่มต้น dashboard/runtime/capture.log ถ้ามี")
    ap.add_argument("--tag", default=DEFAULT_TAG, help=f"ป้ายเครื่อง (ค่าเริ่มต้นจาก ai/common/hw.py: {DEFAULT_TAG})")
    ap.add_argument("--nonce", default=DEFAULT_NONCE, help="nonce ของข้อนี้ (ค่าเริ่มต้นจาก ai/common/hw.py)")
    ap.add_argument("--examinee", default=DEFAULT_EXAMINEE, help=f"เลขผู้สอบ+แทร็ก (ค่าเริ่มต้น {DEFAULT_EXAMINEE})")
    ap.add_argument("--problem", type=int, default=DEFAULT_PROBLEM, help="เลขข้อ (ค่าเริ่มต้น 10)")
    ap.add_argument("--repo-name", default=DEFAULT_REPO_NAME, help=f"ชื่อ repository (ค่าเริ่มต้น {DEFAULT_REPO_NAME})")
    ap.add_argument("--slo-p95-ms", type=float, default=SLO_P95_MS, help="SLO p95 ของโจทย์ (ค่าเริ่มต้น 1000)")
    ap.add_argument("--history", action="store_true", help="สแกนความลับในประวัติทุก commit ด้วย (ช้ากว่า)")
    ap.add_argument("--json", help="เขียนผลทั้งหมดเป็น JSON ที่ path นี้")
    ap.add_argument("--verbose", action="store_true", help="แสดงรายละเอียดทุกรายการ (สูงสุด 50 ต่อข้อ)")
    a = ap.parse_args(argv)
    if not (a.results or a.evidence or a.repo or a.release_dir):
        ap.error("ต้องใส่อย่างน้อย 1 อย่าง: --results / --evidence / --repo / --release-dir")

    ctx = Ctx(a)
    rep = Report(verbose=a.verbose)
    print(f"selfcheck · tag {ctx.tag} · results={ctx.R} · evidence/live={ctx.live} · repo={ctx.repo} · release={ctx.release}")
    if a.results and (ctx.R is None or not ctx.R.is_dir()):
        rep.add("FAIL", "ARG", "--results", f"ไม่มีโฟลเดอร์ {ctx.R}")
    if a.evidence and ctx.live is None:
        rep.add("FAIL", "ARG", "--evidence", f"ไม่พบ evidence/live ใน {a.evidence}")
    if a.repo and (ctx.repo is None or not ctx.repo.is_dir()):
        rep.add("FAIL", "ARG", "--repo", f"ไม่มีโฟลเดอร์ {ctx.repo}")

    steps = [
        ("K9", "จำนวนบรรทัด/schema", check_k9_counts), ("K9", "answer ↔ raw", check_k9_answer),
        ("K7", "request_id ↔ ล็อก", check_k7), ("K8", "upstream", check_k8),
        ("K10", "summary ↔ loadgen_raw", check_k10), ("K10", "summarize.py", check_k10_impl),
        ("K11", "failover", check_k11),
        ("K5", "train-log ↔ phase", check_k5_train), ("K1", "hash chain", check_k1), ("K3", "ช่วงห่าง", check_k3),
        ("K15", "timelapse", check_k15), ("SIZE", "เพดานขนาด", check_sizes),
        ("K5", "asset", check_k5_assets), ("K5", "results sha256", check_results_sha),
        ("K2", "tag", check_k2), ("SEC", "JSON เครื่อง", check_machine_json), ("SEC", "สแกนความลับ", check_secrets),
        ("SUB", "README", check_readme), ("K12", "ค่าใช้จ่าย", check_k12),
    ]
    for code, title, fn in steps:
        guard(rep, code, title)(fn)(ctx, rep)

    n = {s: rep.count(s) for s in ("PASS", "FAIL", "WARN", "SKIP")}
    print(f"\nสรุป: PASS {n['PASS']} · FAIL {n['FAIL']} · WARN {n['WARN']} · SKIP {n['SKIP']}  (exit code = จำนวน FAIL)")
    if a.json:
        Path(a.json).expanduser().write_text(json.dumps({"tag": ctx.tag, "counts": n, "items": rep.items},
                                                         ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return min(n["FAIL"], 255)


if __name__ == "__main__":
    sys.exit(main())
