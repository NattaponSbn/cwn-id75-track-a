"""test_report.py · รายงานรายวัน · อัตราปกติ G9 · สีแดง G10 · CSV G11 · วันตาม Asia/Bangkok · คุณภาพ (TC-QUAL)

ครอบ TC ทุกข้อในแผน test/TEST-PLAN.md ที่คอลัมน์ "ไฟล์สคริปต์" = test_report.py (24 ข้อ · 1 ฟังก์ชันต่อ 1 รหัส)
ลำดับฟังก์ชันในไฟล์ = ลำดับการรันตามหัวข้อ 1.7 ของแผน (ลำดับ 4):
  RPT-1 → G10-2 → G11-2 → RPT-2 → G9-6 → G9-7 → G9-1 → G9-2 → G9-3 → G11-3 → G9-4 → G9-5 → G9-8 → G9-11
  → G9-9 → G10-1 → G10-3 → G9-10 → RPT-3 → G11-1 → QUAL-1/2/3
  TC-G9-12 (ลำดับ 4b) มี marker tz_window · รันแยก:  pytest test/e2e/test_report.py -m tz_window
  ในช่วง 00:10–06:50 เวลาไทยเท่านั้น · นอกช่วง → pytest.skip → conftest บันทึกเป็น BLOCKED พร้อมเวลาที่อ่านได้
ห้ามรันขนาน (ห้าม pytest-xdist) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน

วิธีรัน (ตัวอย่าง):  BASE_URL=http://localhost:8080 /tmp/e0venv/bin/python -m pytest test/e2e/test_report.py -v
ค่าตั้งเพิ่มเติมของไฟล์นี้:
  CC_COMPOSE_FILE  docker-compose.yml ของระบบที่ทดสอบ (ค่าเริ่ม /workspace/plans/coolercheck/app/docker-compose.yml)
                   ใช้กับ psql เฉพาะ TC-G9-10 (SET-TS) และ TC-G9-12 · ใช้ไม่ได้ → BLOCKED
  CC_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose")
  CC_APP_DIR       โฟลเดอร์ repo ของระบบ (ค่าเริ่ม /workspace/plans/coolercheck/app) → ai/common/hw.py (TC-QUAL-1)
  CC_TRAIN_DIR     โฟลเดอร์ผลเทรน (ค่าเริ่ม <CC_APP_DIR>/results/train) · ไม่มี → TC-QUAL-2/3 BLOCKED
  CC_TESTSET_DIR   โฟลเดอร์ Test Set 216 ภาพของ soda-bottles รุ่น 4 (หรือโฟลเดอร์ที่มี images/) · ไม่มี → TC-QUAL-2 ข้อ (ค) BLOCKED
  CC_WEIGHTS_DIR   โฟลเดอร์ที่มี best.pt / baseline.pt (ค่าเริ่ม ค้นใน <CC_TRAIN_DIR>/weights · <CC_TRAIN_DIR>)

ข้อตกลงในไฟล์นี้
- ผลคาดหวังทุกค่าคัดจากตารางในแผนหัวข้อ 2.5 (= REQUIREMENTS BR-G9/G10/G11 · โจทย์) · ไม่อ่านค่าจากโค้ดของเว็บ
- selector ใช้ data-testid ตามโค้ดหน้าเว็บจริง (ตรวจแล้วกับ web/app/report/page.tsx · web/components/ResultsTable.tsx ·
  web/app/submit/page.tsx · web/app/login/page.tsx ผ่าน conftest):
    /report : report-date (input type=date ในฟอร์ม GET name=date + ปุ่ม "ดูรายงาน") · report-row (data-unit · data-ok-rate ·
              data-alert · data-total · data-n-ok · data-n-warn · data-n-alert · data-n-invalid · data-n-error) ·
              report-export-csv (ลิงก์ดาวน์โหลด /api/report/csv?date=…)
    /results: result-row[data-item][data-status] · override-open (ปุ่มในแถว) · override-status · override-reason ·
              override-submit · override-error
    /submit : submit-files · submit-urgent · submit-send (201 → หน้าไป /results)
- REPORT(วันที่) อ่านจากหน้า /report จริงด้วย reviewer1 (ล็อกอินผ่าน UI) · การแก้ผล (G9-6/7/8) ทำผ่านกล่องแก้ผลบน /results
- การสร้างข้อมูล "ส่งตามองค์ประกอบ": ชุดเดียว ≤ 30 รูป → SUBMIT-UI (staff ล็อกอินผ่าน UI) · หลายชุด (TC-G10-1 137 รูป)
  และข้อที่แผนเขียน SUBMIT-API (G9-10 · G9-11 · G9-12 · G11-3) → POST /api/submit ปกติด้วย cookie ของผู้ใช้
- API ทดสอบใช้เฉพาะ RESET / PAUSE / RESUME (/api/test/reset · /api/test/dispatcher)
- WAIT-FINAL ใช้ GET /api/results ด้วย cookie ของ reviewer1 poll ทุก 1 วินาที · timeout 60 วินาทีต่อ 30 รายการ
  ไม่มี sleep ตายตัวเป็นเกณฑ์ผ่าน · ยกเว้นการรอให้พ้นช่วง 23:55–00:05 เวลาไทยตามแผนหัวข้อ 1.3
- ข้อ "ต่อจาก" ใช้สถานะข้อมูลที่ข้อก่อนหน้าสร้างไว้ (_STATE["data"]) · ถ้ารันแยกเดี่ยวหรือข้อก่อนหน้าไม่ได้สร้างข้อมูล
  จะ RESET และสร้างข้อมูลชุดนั้นใหม่เอง แล้วจดใน note
- ท้ายทุกข้อแสดง "การ์ดหลักฐาน" (ค่าคาดหวัง/ค่าที่อ่านได้) แล้ว assert รวมทุกเงื่อนไขในครั้งเดียว
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import expect

# ---------------------------------------------------------------- ค่าตั้งของไฟล์นี้
COMPOSE_FILE = os.environ.get("CC_COMPOSE_FILE") or "/workspace/plans/coolercheck/app/docker-compose.yml"
COMPOSE_BASE = (os.environ.get("CC_COMPOSE") or "docker compose").split()
APP_DIR = Path(os.environ.get("CC_APP_DIR") or "/workspace/plans/coolercheck/app")
TRAIN_DIR = Path(os.environ.get("CC_TRAIN_DIR") or APP_DIR / "results" / "train")
TESTSET_DIR = os.environ.get("CC_TESTSET_DIR") or ""
WEIGHTS_DIR = os.environ.get("CC_WEIGHTS_DIR") or ""

BKK = ZoneInfo("Asia/Bangkok")
STUDENT_TAG = "hw-75a-btmz8o"
NONCE = "btmz8o4n23gt"
SEED = 4000224726                     # แผน 1.6: int(sha256(nonce)[:8], 16) (คำนวณซ้ำด้วย assert ด้านล่าง)
assert int(hashlib.sha256(NONCE.encode()).hexdigest()[:8], 16) == SEED

CSV_HEADER = "date,unit,total,ok,warn,alert,invalid,error,ok_rate"   # แผน TC-G11-1 · REQUIREMENTS BR-G11
REASON10 = "abcdefghij"               # แผน 1.5 เหตุผลแก้ผล 10 ตัว
assert len(REASON10.strip()) == 10

ACTIVE = {"QUEUED", "PROCESSING"}
ROW = '[data-testid="result-row"]'
REPORT_ROW = '[data-testid="report-row"]'
ATTRS = ["data-unit", "data-ok-rate", "data-alert", "data-total", "data-n-ok", "data-n-warn",
         "data-n-alert", "data-n-invalid", "data-n-error"]

# องค์ประกอบรายงาน (แผน 1.5): ชื่อไฟล์ → ผลของ mock
PREFIX = {"OK": "a8_f8_s8", "WARN": "a7_f6_s6", "ALERT": "a3_f3_s3", "INVALID": "a0_f0_s0",
          "ERROR": "a8_f8_s8_poison"}

# สถานะข้อมูลในฐานข้อมูลที่ข้อถัดไปพึ่ง ("ต่อจาก")
_STATE: dict[str, Any] = {}


# ---------------------------------------------------------------- ตัวช่วยทั่วไป
def _poll(fn: Callable[[], Any], timeout: float, interval: float = 1.0, message: str = "") -> Any:
    """เรียก fn ซ้ำทุก interval วินาทีจนคืนค่าจริง · หมดเวลา = AssertionError"""
    deadline = time.monotonic() + timeout
    last = None
    while True:
        last = fn()
        if last:
            return last
        if time.monotonic() >= deadline:
            raise AssertionError(f"รอเกิน {timeout:.0f} วินาที: {message} (ค่าสุดท้าย {str(last)[:300]})")
        time.sleep(interval)


def _final_timeout(n: int) -> float:
    """WAIT-FINAL: 60 วินาทีต่อ 30 รายการ (ขั้นต่ำ 60)"""
    return 60.0 * max(1, math.ceil(n / 30))


def bkk_today() -> str:
    return datetime.now(BKK).date().isoformat()


def bkk_yesterday() -> str:
    return (datetime.now(BKK).date() - timedelta(days=1)).isoformat()


def thai_date_of(ts_utc: str) -> str:
    """แผน 1.4 SET-TS: วันที่ไทยคำนวณในสคริปต์ (ไม่ใช้ค่าจากเว็บ)"""
    return datetime.fromisoformat(ts_utc.replace("Z", "+00:00")).astimezone(BKK).date().isoformat()


def comp(tag: str, ok: int = 0, warn: int = 0, alert: int = 0, invalid: int = 0, error: int = 0,
         width: int = 1) -> list[str]:
    """ชื่อไฟล์ตามองค์ประกอบรายงาน · comp('k', ok=3) → a8_f8_s8_k1.jpg … (ไม่ซ้ำกันข้ามสถานะ)"""
    out: list[str] = []
    for status, n in (("OK", ok), ("WARN", warn), ("ALERT", alert), ("INVALID", invalid), ("ERROR", error)):
        out += [f"{PREFIX[status]}_{tag}{i:0{width}d}.jpg" for i in range(1, n + 1)]
    return out


def _multipart(files: Iterable[Path], urgent: bool) -> tuple[bytes, str]:
    """multipart/form-data แบบเดียวกับหน้า /submit: ส่วน files ซ้ำได้ + urgent=true|false"""
    boundary = f"----ccr{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for p in map(Path, files):
        ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(
            p.suffix.lower(), "application/octet-stream")
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{p.name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="urgent"\r\n\r\n'
                 f'{"true" if urgent else "false"}\r\n'.encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def csv_lines(body: bytes) -> list[str]:
    """แยกบรรทัด CSV (ตัด \\r ท้ายบรรทัด · ไม่ตัด BOM เพื่อให้ตรวจหัวคอลัมน์ "ตรงทุกตัวอักษร" ได้จริง)"""
    return [ln.rstrip("\r") for ln in body.decode("utf-8", "replace").split("\n") if ln.strip()]


def csv_row(d: str, unit: str, total: int, ok: int, warn: int, alert: int, invalid: int, error: int,
            rate: str) -> str:
    return ",".join(map(str, [d, unit, total, ok, warn, alert, invalid, error, rate]))


# ---------------------------------------------------------------- docker compose · psql (เฉพาะ G9-10 · G9-12)
def compose(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    if not shutil.which(COMPOSE_BASE[0]):
        pytest.skip(f"BLOCKED: ไม่มีคำสั่ง {COMPOSE_BASE[0]} บนเครื่องที่รันเทสต์ (ใช้สั่ง DB)")
    if not Path(COMPOSE_FILE).is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {COMPOSE_FILE} (ตั้ง CC_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", COMPOSE_FILE, *args]
    try:
        return subprocess.run(cmd, cwd=str(Path(COMPOSE_FILE).parent), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.skip(f"BLOCKED: {' '.join(cmd[:6])} … เกิน {timeout} วินาที")


def db(sql: str) -> list[list[str]]:
    """DB(ตาราง) ตามแผน 1.4: docker compose exec -T db psql -U coolercheck -d coolercheck -tAc <SQL> → แถวคั่น |"""
    r = compose("exec", "-T", "db", "psql", "-U", "coolercheck", "-d", "coolercheck", "-qtAc", sql)
    if r.returncode != 0:
        err = ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]
        pytest.skip(f"BLOCKED: เรียก psql ใน service db ไม่ได้: {err}")
    return [ln.split("|") for ln in (r.stdout or b"").decode("utf-8", "replace").splitlines() if ln.strip()]


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


# ---------------------------------------------------------------- ตัวช่วยหลักของไฟล์
class R:
    def __init__(self, api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url):
        self.api, self.page, self.new_page, self.goto, self.login = api, page, new_page, goto, login
        self.snap, self.make_image, self.evidence_card, self.note = snap, make_image, evidence_card, note
        self.base_url = base_url
        self._cookies: dict[str, str] = {}
        self._staff_pages: dict[str, Any] = {}
        self._rev_ready = False

    # --- RESET (API ทดสอบ)
    def reset(self) -> None:
        self.api.reset()
        _STATE["data"] = None

    # --- cookie ผ่าน API ล็อกอิน (ใช้กับ SUBMIT-API · WAIT-FINAL)
    def cookie(self, user: str) -> str:
        if user not in self._cookies:
            c, r = self.api.login(user)
            assert c, f"ล็อกอิน API ด้วย {user} ไม่สำเร็จ: {r}"
            self._cookies[user] = c
        return self._cookies[user]

    def files(self, names: Iterable[str]) -> list[Path]:
        return [self.make_image(n) for n in names]

    # --- WAIT-FINAL (reviewer1 เห็นทุกเขต)
    def rows(self) -> list[dict]:
        r = self.api.get("/api/results", cookie=self.cookie("reviewer1"))
        assert r.status == 200, f"GET /api/results (reviewer1) ได้ {r.status}: {r.text[:200]}"
        body = r.json()
        return body["rows"] if isinstance(body, dict) else body

    def wait_final(self, total: int) -> list[dict]:
        """รอจนมีอย่างน้อย total แถวและไม่มีแถว QUEUED/PROCESSING"""
        def done():
            rows = self.rows()
            return rows if len(rows) >= total and not any(x["status"] in ACTIVE for x in rows) else None
        return _poll(done, _final_timeout(total), 1.0, f"WAIT-FINAL {total} แถว")

    # --- SUBMIT-API
    def submit_api(self, user: str, names: list[str], urgent: bool = False) -> None:
        data, ctype = _multipart(self.files(names), urgent)
        r = self.api.post("/api/submit", data=data, cookie=self.cookie(user), content_type=ctype, timeout=120)
        assert r.status == 201, f"SUBMIT-API {user} {len(names)} รูป ได้ {r.status}: {r.text[:200]}"

    # --- SUBMIT-UI (staff ล็อกอินผ่าน /login บนหน้าแยก cookie)
    def staff_page(self, user: str):
        if user not in self._staff_pages:
            p = self.new_page()
            self.login(user, page=p)
            self._staff_pages[user] = p
        return self._staff_pages[user]

    def submit_ui(self, user: str, names: list[str]) -> None:
        assert 1 <= len(names) <= 30, "SUBMIT-UI ใช้กับชุดเดียว ≤ 30 รูป"
        p = self.staff_page(user)
        self.goto("/submit", page=p, label=f"{user} เปิด /submit")
        inp = p.get_by_test_id("submit-files")
        inp.set_input_files([str(f) for f in self.files(names)])
        box = p.get_by_test_id("submit-urgent")
        box.set_checked(False)
        expect(box).not_to_be_checked()
        self.snap(p, f"{user} เลือก {len(names)} ไฟล์ (ปกติ)", highlight=inp)
        with p.expect_response(lambda r: "/api/submit" in r.url and r.request.method == "POST",
                               timeout=120_000) as info:
            p.get_by_test_id("submit-send").click()
        status = info.value.status
        assert status == 201, f"/api/submit จากหน้า /submit ({user}) ได้ {status} ไม่ใช่ 201"
        p.wait_for_url(re.compile(r"/results"), timeout=15_000)
        self.snap(p, f"{user} ส่ง {len(names)} รูป ได้ 201 → /results")

    def seed(self, user: str, names: list[str], already: int = 0) -> list[dict]:
        """ส่งตามองค์ประกอบ (แผน: ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · already = จำนวนแถวที่มีอยู่ก่อนส่ง
        ชุดเดียว → SUBMIT-UI · หลายชุด → SUBMIT-API ทีละ 30"""
        if len(names) <= 30:
            self.submit_ui(user, names)
            return self.wait_final(already + len(names))
        rows: list[dict] = []
        for i in range(0, len(names), 30):
            chunk = names[i:i + 30]
            self.submit_api(user, chunk)
            rows = self.wait_final(already + i + len(chunk))
        self.note(f"{user} ส่ง {len(names)} รูปผ่าน SUBMIT-API ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด")
        return rows

    # --- reviewer1 (หน้า page หลักของเทสต์)
    def reviewer(self):
        if not self._rev_ready:
            self.login("reviewer1", page=self.page)
            self._rev_ready = True
        return self.page

    # --- REPORT(วันที่)
    def report(self, d: str | None = None, label: str = "") -> dict[str, dict[str, str]]:
        """เปิด /report (หรือ /report?date=…) ด้วย reviewer1 → คืน {unit: {data-*: ค่า}} ของทุก report-row"""
        p = self.reviewer()
        path = "/report" if d is None else f"/report?date={d}"
        self.goto(path, page=p, label=label or f"reviewer1 เปิด {path}")
        return self.read_report(label)

    def read_report(self, label: str = "", highlight_unit: str | None = None) -> dict[str, dict[str, str]]:
        p = self.page
        rows = p.locator(REPORT_ROW)
        expect(rows.first).to_be_visible()
        data = rows.evaluate_all(
            "(els, names) => els.map(e => Object.fromEntries(names.map(n => [n, e.getAttribute(n)])))", ATTRS)
        hl = p.locator(f'{REPORT_ROW}[data-unit="{highlight_unit}"]') if highlight_unit else rows
        self.snap(p, label or "อ่าน report-row", highlight=hl)
        out: dict[str, dict[str, str]] = {}
        for row in data:
            out.setdefault(str(row.get("data-unit")), row)
        out["__count__"] = {"n": str(len(data))}  # type: ignore[assignment]
        return out

    def report_date_value(self) -> str:
        return self.page.get_by_test_id("report-date").input_value()

    # --- แก้ผลผ่านกล่องบน /results
    def override(self, filename: str, from_status: str, to_status: str, reason: str = REASON10) -> int:
        p = self.reviewer()
        self.goto("/results", page=p, label="reviewer1 เปิด /results เพื่อแก้ผล")
        row = p.locator(f'{ROW}[data-item="{filename}"]')
        expect(row).to_have_count(1)
        expect(row).to_have_attribute("data-status", from_status)
        row.get_by_test_id("override-open").click()
        sel = p.get_by_test_id("override-status")
        expect(sel).to_be_visible()
        sel.select_option(to_status)
        p.get_by_test_id("override-reason").fill(reason)
        self.snap(p, f"แก้ {filename}: {from_status} → {to_status} · เหตุผล {len(reason.strip())} ตัว", highlight=sel)
        with p.expect_response(lambda r: "/api/override" in r.url and r.request.method == "POST") as info:
            p.get_by_test_id("override-submit").click()
        status = info.value.status
        assert 200 <= status < 300, (f"แก้ผล {filename} → {to_status} ได้ HTTP {status}"
                                     f" · override-error: {self._override_error()}")
        expect(p.get_by_test_id("override-submit")).to_be_hidden()
        expect(row).to_have_attribute("data-status", to_status)
        self.snap(p, f"{filename} data-status = {to_status}", highlight=row)
        return status

    def _override_error(self) -> str:
        e = self.page.get_by_test_id("override-error")
        return e.inner_text() if e.count() else ""

    # --- CSV
    def csv_download(self) -> tuple[bytes, str]:
        """กด report-export-csv บนหน้า /report ที่เปิดอยู่ → (ไบต์ของไฟล์ที่ดาวน์โหลด, ชื่อไฟล์)"""
        p = self.page
        btn = p.get_by_test_id("report-export-csv")
        expect(btn).to_be_visible()
        self.snap(p, "กด report-export-csv", highlight=btn)
        with p.expect_download() as info:
            btn.click()
        dl = info.value
        body = Path(dl.path()).read_bytes()
        return body, dl.suggested_filename

    def csv_api(self, d: str | None = None) -> tuple[int, bytes]:
        """GET /api/report/csv[?date=…] ด้วย cookie ของหน้า reviewer1 (Playwright APIRequestContext)"""
        p = self.reviewer()
        url = f"{self.base_url}/api/report/csv" + (f"?date={d}" if d else "")
        r = p.request.get(url)
        return r.status, r.body()

    # --- การ์ดหลักฐาน + assert
    def verdict(self, title: str, checks: list[tuple[str, bool, Any]], extra: dict | None = None) -> None:
        data: list[tuple[str, Any]] = [(f"{'✔' if ok else '✘'} {label}", detail if isinstance(detail, str)
                                        else json.dumps(detail, ensure_ascii=False, default=str))
                                       for label, ok, detail in checks]
        data += list((extra or {}).items())
        ok_all = all(ok for _, ok, _ in checks)
        self.evidence_card(self.page, title, data, "PASS" if ok_all else "FAIL")
        failed = [f"{label} (ได้ {detail!r})" for label, ok, detail in checks if not ok]
        assert not failed, " · ".join(failed)


def expect_row(rep: dict[str, dict[str, str]], unit: str, prefix: str = "", **exp: Any) -> list[tuple[str, bool, Any]]:
    """เทียบค่า data-* ของ report-row[data-unit=unit] · คีย์: ok_rate · alert · total · n_ok · n_warn · n_alert · n_invalid · n_error"""
    row = rep.get(unit)
    tag = f"{prefix}{unit}"
    if row is None:
        return [(f"{tag}: มี report-row[data-unit=\"{unit}\"]", False, sorted(k for k in rep if k != "__count__"))]
    checks = []
    for k, v in exp.items():
        attr = "data-" + k.replace("_", "-")
        got = row.get(attr)
        checks.append((f"{tag} {attr} = \"{v}\"", got == str(v), got))
    return checks


def count_check(rep: dict[str, dict[str, str]], n: int = 2) -> tuple[str, bool, Any]:
    got = int(rep.get("__count__", {}).get("n", "0"))
    units = sorted(k for k in rep if k != "__count__")
    return (f"report-row {n} แถว (U1 · U2)", got == n and units == ["U1", "U2"], f"{got} แถว {units}")


@pytest.fixture
def r(api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url) -> R:
    return R(api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url)


@pytest.fixture(autouse=True)
def _avoid_midnight(request: pytest.FixtureRequest):
    """แผน 1.3: ห้ามรันกลุ่มรายงานช่วง 23:55–00:05 เวลาไทย → รอให้พ้นช่วง (ไม่ใช้กับ TC-QUAL และ tz_window)"""
    if request.node.name.startswith("test_qual") or request.node.get_closest_marker("tz_window"):
        yield
        return
    now = datetime.now(BKK)
    minutes = now.hour * 60 + now.minute
    if minutes >= 23 * 60 + 55 or minutes < 5:
        day = now.date() + (timedelta(days=1) if now.hour == 23 else timedelta())
        target = datetime(day.year, day.month, day.day, 0, 5, 5, tzinfo=BKK)
        wait_s = max(0.0, (target - now).total_seconds())
        time.sleep(wait_s)  # การรอที่แผนสั่งไว้ตรง ๆ (≤ 10 นาที) ไม่ใช่เกณฑ์ผ่าน
    yield


# ---------------------------------------------------------------- ตัวสร้างข้อมูลที่ข้ออื่นพึ่ง
G10_2 = comp("k", ok=3, warn=1, alert=1)          # OK 3 · WARN 1 · ALERT 1 (แผน TC-G10-2)
G9_4 = ["a0_f0_s0_v1.jpg", "a0_f0_s0_v2.jpg"]      # INVALID 2 (แผน TC-G9-4)
G10_1 = comp("ok", ok=82, width=3) + comp("w", warn=27, width=3) + comp("a", alert=28, width=3)  # d = 137


def build_g10_2(r: R) -> None:
    r.reset()
    r.seed("staff1", G10_2)
    _STATE["data"] = "G10-2"


def build_g9_4(r: R) -> None:
    r.reset()
    r.seed("staff1", G9_4)
    _STATE["data"] = "G9-4"


def build_g10_1(r: R) -> None:
    assert len(G10_1) == 137 and len(set(G10_1)) == 137
    r.reset()
    r.seed("staff1", G10_1)
    _STATE["data"] = "G10-1"


def need(r: R, key: str, builder: Callable[[R], None]) -> None:
    """ข้อ "ต่อจาก": ถ้าข้อมูลในฐานไม่ใช่ชุด key (รันแยก/ข้อก่อนหน้าล้มก่อนสร้างข้อมูล) → สร้างใหม่เองและจดใน note"""
    if _STATE.get("data") != key:
        r.note(f"ไม่มีข้อมูลชุด {key} จากข้อก่อนหน้า (สถานะ {_STATE.get('data')!r}) → RESET และสร้างใหม่เอง")
        builder(r)


# ====================================================================== TC-RPT-1
@pytest.mark.tc("TC-RPT-1")
def test_rpt_1_report_opens_today_with_two_rows(r: R):
    r.reset()
    rep = r.report(label="reviewer1 เปิด /report ไม่ใส่พารามิเตอร์")
    today = bkk_today()
    got_date = r.report_date_value()
    checks = [("report-date = วันนี้ตาม Asia/Bangkok", got_date == today, f"{got_date} (คาด {today})"),
              count_check(rep)]
    r.verdict("TC-RPT-1 · /report เปิดมาเป็นวันนี้และมี 2 แถว", checks, {"report-row": rep})


# ====================================================================== TC-G10-2
@pytest.mark.tc("TC-G10-2")
def test_g10_2_rate_60_0_not_red(r: R):
    build_g10_2(r)
    rep = r.report()
    r.read_report("U1 = 3/5", highlight_unit="U1")
    checks = [count_check(rep)] + expect_row(rep, "U1", ok_rate="60.0", alert="none", total=5)
    r.verdict("TC-G10-2 · 60.0 → ไม่แดง (เท่าเส้น)", checks, {"ข้อมูล": G10_2, "U1": rep.get("U1")})


# ====================================================================== TC-G11-2
@pytest.mark.tc("TC-G11-2")
def test_g11_2_csv_rows_of_g10_2(r: R):
    need(r, "G10-2", build_g10_2)
    today = bkk_today()
    r.report(label="reviewer1 เปิด /report (วันนี้)")
    body, fname = r.csv_download()
    lines = csv_lines(body)
    exp_u1 = csv_row(today, "U1", 5, 3, 1, 1, 0, 0, "60.0")
    exp_u2 = csv_row(today, "U2", 0, 0, 0, 0, 0, 0, "NA")
    data_lines = lines[1:]
    checks = [
        ("บรรทัดแรก = หัวคอลัมน์", lines[:1] == [CSV_HEADER], lines[:1]),
        ("มี 2 แถวข้อมูลพอดี", len(data_lines) == 2, data_lines),
        (f"มีแถว {exp_u1}", exp_u1 in data_lines, data_lines),
        (f"มีแถว {exp_u2}", exp_u2 in data_lines, data_lines),
    ]
    r.verdict("TC-G11-2 · CSV แถวข้อมูลของ TC-G10-2", checks, {"ไฟล์ที่ดาวน์โหลด": fname,
                                                               "เนื้อหา": body.decode("utf-8", "replace")})


# ====================================================================== TC-RPT-2
@pytest.mark.tc("TC-RPT-2")
def test_rpt_2_pick_other_date(r: R):
    need(r, "G10-2", build_g10_2)
    yday = bkk_yesterday()
    p = r.reviewer()
    r.goto("/report", page=p, label="reviewer1 เปิด /report (วันนี้)")
    inp = p.get_by_test_id("report-date")
    inp.fill(yday)
    r.snap(p, f"ตั้ง report-date = {yday}", highlight=inp)
    p.get_by_role("button", name="ดูรายงาน").click()
    p.wait_for_url(re.compile(rf"date={yday}"))
    expect(p.get_by_test_id("report-date")).to_have_value(yday)
    rep = r.read_report(f"report-row ของ {yday}")
    status, body = r.csv_api(yday)
    lines = csv_lines(body)
    dates = [ln.split(",")[0] for ln in lines[1:]]
    checks = [count_check(rep),
              ("report-date หลังส่งฟอร์ม = เมื่อวาน", r.report_date_value() == yday, r.report_date_value())]
    for unit in ("U1", "U2"):
        checks += expect_row(rep, unit, total=0, ok_rate="NA")
    checks += [(f"GET /api/report/csv?date={yday} = 200", status == 200, status),
               ("CSV มีแถวข้อมูล", len(lines) > 1, lines),
               (f"CSV คอลัมน์ date = {yday} ทุกแถว", bool(dates) and all(x == yday for x in dates), dates)]
    r.verdict("TC-RPT-2 · เลือกวันที่อื่นใน report-date", checks, {"CSV": body.decode("utf-8", "replace")})


# ====================================================================== TC-G9-6
@pytest.mark.tc("TC-G9-6")
def test_g9_6_override_warn_to_ok_changes_rate(r: R):
    need(r, "G10-2", build_g10_2)
    warn_file = comp("k", warn=1)[0]
    _STATE["data"] = "G10-2+แก้ผล"   # ข้อมูลจะไม่ใช่ชุด G10-2 อีกต่อไป
    r.override(warn_file, "WARN", "OK")
    rep = r.report(label="REPORT(วันนี้) หลังแก้ WARN → OK")
    r.read_report("U1 หลังแก้", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="80.0", n_ok=4, n_warn=0, alert="none")
    r.verdict("TC-G9-6 · อัตราเปลี่ยนตามการแก้ผล WARN → OK", checks,
              {"แถวที่แก้": warn_file, "เหตุผล": REASON10, "U1": rep.get("U1")})


# ====================================================================== TC-G9-7
@pytest.mark.tc("TC-G9-7")
def test_g9_7_override_ok_to_alert_turns_red(r: R):
    build_g10_2(r)
    ok_file = comp("k", ok=1)[0]
    _STATE["data"] = "G10-2+แก้ผล"
    r.override(ok_file, "OK", "ALERT")
    rep = r.report(label="REPORT(วันนี้) หลังแก้ OK → ALERT")
    r.read_report("U1 หลังแก้", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="40.0", n_alert=2, alert="red")
    r.verdict("TC-G9-7 · แก้ OK → ALERT แล้วกลายเป็นแดง", checks,
              {"แถวที่แก้": ok_file, "U1": rep.get("U1")})


# ====================================================================== TC-G9-1 · G9-2 · G9-3
@pytest.mark.tc("TC-G9-1")
def test_g9_1_round_half_up_6_25(r: R):
    names = comp("h", ok=1, warn=7, alert=8)
    r.reset()
    r.seed("staff1", names)
    _STATE["data"] = "G9-1"
    rep = r.report()
    r.read_report("U1 = 1/16", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="6.3", alert="red")
    r.verdict("TC-G9-1 · ปัดครึ่งขึ้นพอดี 6.25 → 6.3 (ไม่ใช่ 6.2)", checks, {"U1": rep.get("U1")})


@pytest.mark.tc("TC-G9-2")
def test_g9_2_repeating_decimal_66_7(r: R):
    names = comp("t", ok=2, warn=1)
    r.reset()
    r.seed("staff1", names)
    _STATE["data"] = "G9-2"
    rep = r.report()
    r.read_report("U1 = 2/3", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="66.7", alert="none")
    r.verdict("TC-G9-2 · ทศนิยมไม่ลงตัว 66.666… → 66.7", checks, {"U1": rep.get("U1")})


@pytest.mark.tc("TC-G9-3")
def test_g9_3_invalid_error_not_in_denominator(r: R):
    names = G10_2 + ["a0_f0_s0_v1.jpg", "a0_f0_s0_v2.jpg", "a8_f8_s8_poison_e1.jpg"]
    r.reset()
    r.seed("staff1", names)
    _STATE["data"] = "G9-3"
    rep = r.report()
    r.read_report("U1 = 3/5 · total 8", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="60.0", total=8, n_invalid=2, n_error=1, alert="none")
    r.verdict("TC-G9-3 · ไม่นับ INVALID/ERROR ในตัวหาร แต่นับใน total", checks,
              {"ข้อมูล": names, "U1": rep.get("U1")})


# ====================================================================== TC-G11-3
@pytest.mark.tc("TC-G11-3")
def test_g11_3_csv_matches_report_rows(r: R):
    u1 = comp("c", ok=3, warn=1, alert=1, invalid=2, error=1)               # total 8 · 3/5
    u2 = comp("d", ok=2, alert=1, invalid=1, error=1)                       # total 5 · 2/3
    assert len(set(u1 + u2)) == 13
    r.reset()
    r.submit_api("staff1", u1)
    r.submit_api("staff2", u2)
    r.wait_final(13)
    _STATE["data"] = "G11-3"
    today = bkk_today()
    rep = r.report(label="REPORT(วันนี้) 2 เขต")
    body_dl, fname = r.csv_download()
    status, body_api = r.csv_api()
    lines = csv_lines(body_dl)
    checks = [count_check(rep)]
    checks += expect_row(rep, "U1", total=8, n_ok=3, n_warn=1, n_alert=1, n_invalid=2, n_error=1,
                         ok_rate="60.0", alert="none")
    checks += expect_row(rep, "U2", total=5, n_ok=2, n_warn=0, n_alert=1, n_invalid=1, n_error=1,
                         ok_rate="66.7", alert="none")
    exp_u1 = csv_row(today, "U1", 8, 3, 1, 1, 2, 1, "60.0")
    exp_u2 = csv_row(today, "U2", 5, 2, 0, 1, 1, 1, "66.7")
    checks += [("CSV บรรทัดแรก = หัวคอลัมน์", lines[:1] == [CSV_HEADER], lines[:1]),
               ("CSV มีหัว + 2 แถวพอดี", len(lines) == 3, lines),
               (f"CSV มีแถว {exp_u1}", exp_u1 in lines[1:], lines[1:]),
               (f"CSV มีแถว {exp_u2}", exp_u2 in lines[1:], lines[1:])]
    # เทียบรายคอลัมน์ CSV ↔ report-row ของเขตเดียวกัน
    cols = CSV_HEADER.split(",")
    attr_of = {"total": "data-total", "ok": "data-n-ok", "warn": "data-n-warn", "alert": "data-n-alert",
               "invalid": "data-n-invalid", "error": "data-n-error", "ok_rate": "data-ok-rate"}
    for rec in csv.DictReader(io.StringIO("\n".join(lines))):
        unit = rec.get("unit", "")
        row = rep.get(unit)
        if row is None:
            checks.append((f"CSV แถว {unit} มี report-row เขตเดียวกัน", False, rec))
            continue
        diff = {c: (rec.get(c), row.get(a)) for c, a in attr_of.items() if rec.get(c) != row.get(a)}
        checks.append((f"CSV {unit} ทุกคอลัมน์ = report-row", not diff, diff or "ตรงทุกคอลัมน์"))
    checks += [("GET /api/report/csv = 200", status == 200, status),
               ("ไฟล์จากปุ่ม = ไฟล์จาก API ทุกไบต์", body_dl == body_api,
                f"ปุ่ม {len(body_dl)} B · API {len(body_api)} B")]
    r.verdict("TC-G11-3 · ทุกค่าใน CSV ตรงกับ report-row (2 เขต ครบทุกสถานะ)", checks,
              {"คอลัมน์": cols, "ไฟล์": fname, "CSV (ปุ่ม)": body_dl.decode("utf-8", "replace"),
               "U1": rep.get("U1"), "U2": rep.get("U2")})


# ====================================================================== TC-G9-4 · G9-5 · G9-8
@pytest.mark.tc("TC-G9-4")
def test_g9_4_only_invalid_is_na(r: R):
    build_g9_4(r)
    rep = r.report()
    r.read_report("U1 มีแต่ INVALID", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="NA", alert="none", total=2)
    r.verdict("TC-G9-4 · ตัวหาร 0 (มีแต่ INVALID) → NA", checks, {"ข้อมูล": G9_4, "U1": rep.get("U1")})


@pytest.mark.tc("TC-G9-5")
def test_g9_5_empty_unit_is_na_total_0(r: R):
    need(r, "G9-4", build_g9_4)
    rep = r.report()
    r.read_report("U2 ไม่มีรายการ", highlight_unit="U2")
    checks = expect_row(rep, "U2", ok_rate="NA", total=0, alert="none")
    r.verdict("TC-G9-5 · เขตที่ไม่มีรายการเลย → NA และ total 0", checks, {"U2": rep.get("U2")})


@pytest.mark.tc("TC-G9-8")
def test_g9_8_override_invalid_to_ok_enters_denominator(r: R):
    need(r, "G9-4", build_g9_4)
    _STATE["data"] = "G9-4+แก้ผล"
    r.override("a0_f0_s0_v1.jpg", "INVALID", "OK")
    rep = r.report(label="REPORT(วันนี้) หลังแก้ INVALID → OK")
    r.read_report("U1 หลังแก้", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="100.0", n_ok=1, n_invalid=1)
    r.verdict("TC-G9-8 · แก้ INVALID → OK แล้วเข้าตัวหาร", checks, {"U1": rep.get("U1")})


# ====================================================================== TC-G9-11
@pytest.mark.tc("TC-G9-11")
def test_g9_11_only_error_and_invalid_plus_error_is_na(r: R):
    r.reset()
    step1 = ["a8_f8_s8_poison_e1.jpg", "a8_f8_s8_poison_e2.jpg"]
    r.submit_api("staff1", step1)
    r.wait_final(2)
    rep1 = r.report(label="(1) มีแต่ ERROR 2 รายการ")
    r.read_report("(1) U1", highlight_unit="U1")
    step2 = ["a0_f0_s0_v3.jpg"]
    r.submit_api("staff1", step2)
    r.wait_final(3)
    _STATE["data"] = "G9-11"
    rep2 = r.report(label="(2) INVALID 1 + ERROR 2")
    r.read_report("(2) U1", highlight_unit="U1")
    checks = expect_row(rep1, "U1", "(1) ", ok_rate="NA", alert="none", total=2, n_error=2, n_ok=0)
    checks += expect_row(rep2, "U1", "(2) ", ok_rate="NA", alert="none", total=3, n_invalid=1, n_error=2)
    r.verdict("TC-G9-11 · ตัวหาร 0 เพราะมีแต่ ERROR / INVALID ปน ERROR → NA ไม่แดง", checks,
              {"(1) U1": rep1.get("U1"), "(2) U1": rep2.get("U1")})


# ====================================================================== TC-G9-9
@pytest.mark.tc("TC-G9-9")
def test_g9_9_units_u1_u2_separate(r: R):
    r.reset()
    r.seed("staff1", G10_2)
    r.seed("staff2", ["a8_f8_s8_s2a.jpg", "a8_f8_s8_s2b.jpg"], already=5)
    _STATE["data"] = "G9-9"
    rep = r.report()
    checks = [count_check(rep)]
    checks += expect_row(rep, "U1", ok_rate="60.0", total=5, alert="none")
    checks += expect_row(rep, "U2", ok_rate="100.0", total=2, alert="none")
    r.verdict("TC-G9-9 · แยกเขต U1 / U2", checks, {"U1": rep.get("U1"), "U2": rep.get("U2")})


# ====================================================================== TC-G10-1 · G10-3
@pytest.mark.tc("TC-G10-1")
@pytest.mark.slow
def test_g10_1_rate_59_9_is_red(r: R):
    build_g10_1(r)
    rep = r.report()
    r.read_report("U1 = 82/137", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="59.9", alert="red", total=137, n_ok=82)
    r.verdict("TC-G10-1 · 59.9 → แดง (ต่ำกว่าเส้น 60.0)", checks,
              {"ข้อมูล": "OK 82 · WARN 27 · ALERT 28 (ส่ง 30·30·30·30·17)", "U1": rep.get("U1")})


@pytest.mark.tc("TC-G10-3")
@pytest.mark.slow
def test_g10_3_rate_60_1_not_red(r: R):
    need(r, "G10-1", build_g10_1)
    extra = ["a8_f8_s8_ok083.jpg"]
    assert extra[0] not in G10_1
    _STATE["data"] = "G10-1+1"
    r.seed("staff1", extra, already=137)
    rep = r.report()
    r.read_report("U1 = 83/138", highlight_unit="U1")
    checks = expect_row(rep, "U1", ok_rate="60.1", alert="none", total=138)
    r.verdict("TC-G10-3 · 60.1 → ไม่แดง (สูงกว่าเส้น)", checks, {"U1": rep.get("U1")})


# ====================================================================== TC-G9-10
@pytest.mark.tc("TC-G9-10")
def test_g9_10_report_day_split_at_1700z(r: R):
    plan = {"a8_f8_s8_tz1.jpg": "2026-12-20T16:59:59Z", "a3_f3_s3_tz2.jpg": "2026-12-20T17:00:00Z"}
    thai = {f: thai_date_of(ts) for f, ts in plan.items()}
    assert thai == {"a8_f8_s8_tz1.jpg": "2026-12-20", "a3_f3_s3_tz2.jpg": "2026-12-21"}, thai
    r.reset()
    # (ก) SUBMIT-API ปกติ 2 รูป → WAIT-FINAL
    r.submit_api("staff1", list(plan))
    r.wait_final(2)
    _STATE["data"] = "G9-10"
    # (ข) SET-TS แล้ว SELECT ยืนยัน
    for f, ts in plan.items():
        db(f"UPDATE items SET submitted_at = {_sql_str(ts)}::timestamptz, submitted_date = {_sql_str(thai[f])}::date"
           f" WHERE filename = {_sql_str(f)}")
    sel = db("SELECT filename, to_char(submitted_at AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'),"
             " submitted_date::text FROM items ORDER BY filename")
    got_db = {row[0]: (row[1], row[2]) for row in sel}
    checks = [("DB มี 2 แถวพอดี", len(sel) == 2, sel)]
    for f, ts in plan.items():
        checks.append((f"DB {f} = ({ts}, {thai[f]})", got_db.get(f) == (ts, thai[f]), got_db.get(f)))
    # (ค) REPORT สองวัน
    rep20 = r.report("2026-12-20")
    r.read_report("วันที่ 2026-12-20 · U1", highlight_unit="U1")
    rep21 = r.report("2026-12-21")
    r.read_report("วันที่ 2026-12-21 · U1", highlight_unit="U1")
    checks += expect_row(rep20, "U1", "2026-12-20 ", total=1, n_ok=1, ok_rate="100.0", alert="none")
    checks += expect_row(rep21, "U1", "2026-12-21 ", total=1, n_alert=1, ok_rate="0.0", alert="red")
    # (ง) CSV สองวัน
    csv_bodies = {}
    for d, exp in (("2026-12-20", "2026-12-20,U1,1,1,0,0,0,0,100.0"),
                   ("2026-12-21", "2026-12-21,U1,1,0,0,1,0,0,0.0")):
        status, body = r.csv_api(d)
        lines = csv_lines(body)
        u1 = [ln for ln in lines[1:] if ln.split(",")[1:2] == ["U1"]]
        csv_bodies[d] = body.decode("utf-8", "replace")
        checks += [(f"GET /api/report/csv?date={d} = 200", status == 200, status),
                   (f"CSV {d} แถว U1 = {exp}", u1 == [exp], u1)]
    # (จ) ค่าเริ่มต้นของ report-date
    today = bkk_today()
    r.goto("/report", page=r.page, label="เปิด /report ไม่ใส่พารามิเตอร์")
    got_default = r.report_date_value()
    r.snap(r.page, f"report-date = {got_default}", highlight=r.page.get_by_test_id("report-date"))
    checks.append(("(จ) report-date เริ่มต้น = วันนี้ตาม Asia/Bangkok", got_default == today,
                   f"{got_default} (คาด {today})"))
    r.verdict("TC-G9-10 · รายงานแยกวันตาม Asia/Bangkok ที่เส้น 17:00:00Z", checks,
              {"SET-TS": plan, "CSV": csv_bodies})


# ====================================================================== TC-G9-12 (ลำดับ 4b · tz_window)
@pytest.mark.tc("TC-G9-12")
@pytest.mark.tz_window
def test_g9_12_real_submit_after_thai_midnight(r: R):
    now_bkk = datetime.now(BKK)
    minutes = now_bkk.hour * 60 + now_bkk.minute
    if not (0 * 60 + 10 <= minutes <= 6 * 60 + 50):
        pytest.skip(f"BLOCKED: ต้องรันช่วง 00:10–06:50 เวลาไทย · เวลาที่อ่านได้ {now_bkk.isoformat(timespec='seconds')}")
    r.reset()
    t0 = datetime.now(timezone.utc)
    d_th = t0.astimezone(BKK).date().isoformat()
    d_utc = t0.date().isoformat()
    assert d_utc != d_th, f"t0={t0.isoformat()} วันที่ UTC = วันที่ไทย ({d_th}) · ไม่อยู่ในช่วงที่ทดสอบได้"
    fname = "a8_f8_s8_tzw.jpg"
    r.submit_api("staff1", [fname])
    t1 = datetime.now(timezone.utc)
    r.wait_final(1)
    _STATE["data"] = "G9-12"
    sel = db(f"SELECT extract(epoch FROM submitted_at)::float8, submitted_date::text FROM items"
             f" WHERE filename = {_sql_str(fname)}")
    checks: list[tuple[str, bool, Any]] = [("DB มี 1 แถว", len(sel) == 1, sel)]
    if len(sel) == 1:
        sub_at = datetime.fromtimestamp(float(sel[0][0]), timezone.utc)
        lo, hi = t0 - timedelta(seconds=5), t1 + timedelta(seconds=5)
        checks += [("submitted_at อยู่ใน [t0 − 5 วิ, t1 + 5 วิ]", lo <= sub_at <= hi,
                    f"{sub_at.isoformat()} ช่วง {lo.isoformat()} – {hi.isoformat()}"),
                   (f"submitted_date = {d_th} (วันที่ไทย ไม่ใช่ {d_utc})", sel[0][1] == d_th, sel[0][1])]
    rep_th = r.report(d_th)
    r.read_report(f"REPORT({d_th}) · U1", highlight_unit="U1")
    rep_utc = r.report(d_utc)
    r.read_report(f"REPORT({d_utc}) · U1", highlight_unit="U1")
    checks += expect_row(rep_th, "U1", f"{d_th} ", total=1, n_ok=1)
    checks += expect_row(rep_utc, "U1", f"{d_utc} ", total=0, ok_rate="NA")
    status, body = r.csv_api(d_th)
    exp = f"{d_th},U1,1,1,0,0,0,0,100.0"
    u1 = [ln for ln in csv_lines(body)[1:] if ln.split(",")[1:2] == ["U1"]]
    checks += [(f"GET /api/report/csv?date={d_th} = 200", status == 200, status),
               (f"CSV แถว U1 = {exp}", u1 == [exp], u1)]
    r.verdict("TC-G9-12 · ส่งจริงหลังเที่ยงคืนไทย → วันที่ไทย", checks,
              {"t0": t0.isoformat(), "t1": t1.isoformat(), "D_TH": d_th, "วันที่ UTC": d_utc})


# ====================================================================== TC-RPT-3
@pytest.mark.tc("TC-RPT-3")
def test_rpt_3_total_counts_final_only(r: R):
    names = ["a8_f8_s8_f1.jpg", "a8_f8_s8_f2.jpg", "a8_f8_s8_f3.jpg"]
    r.reset()
    r.api.pause()
    r.submit_ui("staff1", names)
    queued = [x["status"] for x in r.rows()]
    rep_before = r.report(label="REPORT(วันนี้) ขณะ PAUSE (QUEUED)")
    r.read_report("ก่อน RESUME · U1", highlight_unit="U1")
    r.api.resume()
    r.wait_final(3)
    _STATE["data"] = "RPT-3"
    rep_after = r.report(label="REPORT(วันนี้) หลัง RESUME + WAIT-FINAL")
    r.read_report("หลังจบ · U1", highlight_unit="U1")
    checks = [("ขณะ PAUSE ทั้ง 3 แถวยังไม่จบ (QUEUED/PROCESSING)",
               len(queued) == 3 and all(s in ACTIVE for s in queued), queued)]
    checks += expect_row(rep_before, "U1", "ก่อน RESUME ", total=0)
    checks += expect_row(rep_after, "U1", "หลังจบ ", total=3, n_ok=3, ok_rate="100.0")
    r.verdict("TC-RPT-3 · total นับเฉพาะสถานะสุดท้าย", checks,
              {"ก่อน": rep_before.get("U1"), "หลัง": rep_after.get("U1")})


# ====================================================================== TC-G11-1
@pytest.mark.tc("TC-G11-1")
def test_g11_1_csv_header_exact(r: R):
    r.reset()
    _STATE["data"] = None
    r.report(label="REPORT(วันนี้)")
    body_dl, fname = r.csv_download()
    status, body_api = r.csv_api()
    first_dl = csv_lines(body_dl)[:1]
    first_api = csv_lines(body_api)[:1]
    checks = [("ปุ่ม: บรรทัดแรก = หัวคอลัมน์ตรงทุกตัวอักษร", first_dl == [CSV_HEADER], first_dl),
              ("GET /api/report/csv = 200", status == 200, status),
              ("API: บรรทัดแรก = หัวคอลัมน์ตรงทุกตัวอักษร", first_api == [CSV_HEADER], first_api)]
    r.verdict("TC-G11-1 · CSV หัวคอลัมน์ตามลำดับ", checks, {"คาด": CSV_HEADER, "ไฟล์": fname})


# ====================================================================== TC-QUAL-1
def _load_hw():
    path = APP_DIR / "ai" / "common" / "hw.py"
    if not path.is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {path} (ตั้ง CC_APP_DIR)")
    spec = importlib.util.spec_from_file_location("cc_hw_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.tc("TC-QUAL-1")
def test_qual_1_metric_formula(r: R):
    hw = _load_hw()
    # ตัวอย่าง 4 ภาพ (TEST-DATA §5 · โจทย์ §6) ค่า cola · fanta · sprite
    sample = [
        {"truth": {"cola": 8, "fanta": 6, "sprite": 6}, "answer": {"cola": 8, "fanta": 6, "sprite": 5}},
        {"truth": {"cola": 12, "fanta": 12, "sprite": 0}, "answer": {"cola": 12, "fanta": 11, "sprite": 0}},
        {"truth": {"cola": 3, "fanta": 3, "sprite": 3}, "answer": {"cola": 3, "fanta": 3, "sprite": 4}},
        {"truth": {"cola": 10, "fanta": 9, "sprite": 8}, "answer": {"cola": 10, "fanta": 9, "sprite": 8}},
    ]
    null_row = {"truth": {"cola": 8, "fanta": 8, "sprite": 8}, "answer": None}
    m4 = hw.metrics(sample)
    m5 = hw.metrics(sample + [null_row])
    m1 = hw.metrics([null_row])
    # ผลคำนวณมือ: 4 ภาพ → 2/4 = 50.0 · 2/17 = 11.8 · 3/80 = 3.8
    # + แถว null (นับไม่ตรง · ใช้ 0 ทุกคลาส): 2/5 = 40.0 · (2+8)/(17+8) = 40.0 · (3+24)/(80+24) = 25.96 → 26.0
    checks = [
        ("4 ภาพ: status_agreement = 50.0", m4.get("status_agreement") == 50.0, m4.get("status_agreement")),
        ("4 ภาพ: wape_sprite = 11.8", m4.get("wape_sprite") == 11.8, m4.get("wape_sprite")),
        ("4 ภาพ: wape_total = 3.8", m4.get("wape_total") == 3.8, m4.get("wape_total")),
        ("+null: status_agreement = 40.0 (null นับไม่ตรง)", m5.get("status_agreement") == 40.0,
         m5.get("status_agreement")),
        ("+null: wape_sprite = 40.0 (ใช้ 0 ทุกคลาส)", m5.get("wape_sprite") == 40.0, m5.get("wape_sprite")),
        ("+null: wape_total = 26.0 (ใช้ 0 ทุกคลาส)", m5.get("wape_total") == 26.0, m5.get("wape_total")),
        ("null แถวเดียว: status_agreement = 0.0", m1.get("status_agreement") == 0.0, m1.get("status_agreement")),
    ]
    r.verdict("TC-QUAL-1 · สูตร status_agreement · wape_*", checks,
              {"ฟังก์ชัน": f"{APP_DIR}/ai/common/hw.py metrics()", "4 ภาพ": m4, "+null": m5})


# ====================================================================== TC-QUAL-2 · QUAL-3 (ไฟล์ผลเทรน)
def _train_file(name: str) -> Path:
    if not TRAIN_DIR.is_dir():
        pytest.skip(f"BLOCKED: ไม่พบโฟลเดอร์ผลเทรน {TRAIN_DIR} (ตั้ง CC_TRAIN_DIR)")
    p = TRAIN_DIR / name
    if not p.is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {p}")
    return p


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _class_names_from_yaml(text: str) -> list[str]:
    try:
        import yaml  # type: ignore
        names = (yaml.safe_load(text) or {}).get("names")
        if isinstance(names, dict):
            return [str(v) for v in names.values()]
        if isinstance(names, list):
            return [str(v) for v in names]
    except Exception:
        pass
    return re.findall(r"[A-Za-z][A-Za-z0-9_-]*", text.split("names", 1)[-1]) if "names" in text else []


HEX64 = re.compile(r"^[0-9a-f]{64}$")


@pytest.mark.tc("TC-QUAL-2")
def test_qual_2_split_evidence(r: R):
    split = json.loads(_train_file("split.json").read_text(encoding="utf-8"))
    data_yaml = _train_file("data.yaml").read_text(encoding="utf-8")
    val_pred = _train_file("val_predictions.jsonl")
    train, val = split.get("train") or [], split.get("val") or []
    checks: list[tuple[str, bool, Any]] = []
    blocked: list[str] = []
    # (ข) ขนาด · รูปแบบ · ไม่ซ้ำ
    bad = [e for e in train + val if not (isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"]
                                          and isinstance(e.get("sha256"), str) and HEX64.match(e["sha256"]))]
    tr_ids, va_ids = [e.get("id") for e in train if isinstance(e, dict)], [e.get("id") for e in val if isinstance(e, dict)]
    checks += [("(ข) len(train) = 1,547", len(train) == 1547, len(train)),
               ("(ข) len(val) = 486", len(val) == 486, len(val)),
               ("(ข) ทุกรายการมี id และ sha256 (64 ตัวฐาน 16)", not bad, bad[:3] or "ครบ"),
               ("(ข) id ไม่ซ้ำภายใน train", len(set(tr_ids)) == len(tr_ids), len(tr_ids) - len(set(tr_ids))),
               ("(ข) id ไม่ซ้ำภายใน val", len(set(va_ids)) == len(va_ids), len(va_ids) - len(set(va_ids))),
               ("(ข) id ไม่ซ้ำระหว่าง train/val", not (set(tr_ids) & set(va_ids)),
                sorted(set(tr_ids) & set(va_ids))[:5] or "ไม่ซ้ำ")]
    # (ค) Test Set 216 ภาพ ไม่อยู่ใน split
    ts_dir = Path(TESTSET_DIR) if TESTSET_DIR else None
    if ts_dir is not None and (ts_dir / "images").is_dir():
        ts_dir = ts_dir / "images"
    if ts_dir is None or not ts_dir.is_dir():
        blocked.append(f"(ค) ไม่มี Test Set ในเครื่อง (ตั้ง CC_TESTSET_DIR) · ค่าที่ตั้ง {TESTSET_DIR!r}")
    else:
        imgs = sorted(p for p in ts_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
        ts_sha = {_sha256_file(p) for p in imgs}
        ts_ids = {p.name for p in imgs} | {p.stem for p in imgs}
        split_sha = {e.get("sha256") for e in train + val if isinstance(e, dict)}
        split_ids = set(tr_ids) | set(va_ids)
        checks += [("(ค) Test Set นับได้ 216 ภาพ", len(imgs) == 216, len(imgs)),
                   ("(ค) sha256 Test Set ∩ (train ∪ val) = ∅", not (ts_sha & split_sha), len(ts_sha & split_sha)),
                   ("(ค) id Test Set ∩ (train ∪ val) = ∅", not (ts_ids & split_ids),
                    sorted(ts_ids & split_ids)[:5] or "ไม่ซ้ำ")]
    # (ง) ชื่อคลาสใน data.yaml
    names = _class_names_from_yaml(data_yaml)
    missing = [c for c in ("coca-cola", "fanta", "sprite") if c not in names]
    checks.append(("(ง) data.yaml มีคลาส coca-cola · fanta · sprite", not missing, names))
    # (จ) val_predictions.jsonl ⊆ val และนับได้ 486
    pred_ids: list[str] = []
    per_model: dict[str, set] = {}
    for ln in val_pred.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            o = json.loads(ln)
            pred_ids.append(o.get("id"))
            per_model.setdefault(str(o.get("model")), set()).add(o.get("id"))
    outside = sorted({i for i in pred_ids if i not in set(va_ids)}, key=str)
    checks += [("(จ) id ทุกแถว ⊆ val ของ split.json", not outside, outside[:5] or "ครบ"),
               ("(จ) id ไม่ซ้ำนับได้ 486", len(set(pred_ids)) == 486, len(set(pred_ids)))]
    extra = {"TRAIN_DIR": str(TRAIN_DIR), "จำนวน id ต่อ model": {k: len(v) for k, v in per_model.items()},
             "ส่วนที่ BLOCKED": blocked or "ไม่มี"}
    r.verdict("TC-QUAL-2 · หลักฐานการแบ่งข้อมูล", checks, extra)
    if blocked:
        r.note(" · ".join(blocked))
        pytest.skip("BLOCKED บางส่วน (ข้ออื่นผ่าน): " + " · ".join(blocked))


def _read_csv(p: Path) -> tuple[list[str], list[dict[str, str]]]:
    with open(p, newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        return list(rd.fieldnames or []), list(rd)


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().replace("Z", "+00:00"))


def _num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _find_asset(name: str) -> Path | None:
    dirs = [Path(WEIGHTS_DIR)] if WEIGHTS_DIR else []
    dirs += [TRAIN_DIR / "weights", TRAIN_DIR, APP_DIR / "train" / "weights"]
    for d in dirs:
        if (d / name).is_file():
            return d / name
    return None


@pytest.mark.tc("TC-QUAL-3")
def test_qual_3_training_evidence(r: R):
    cfg = json.loads(_train_file("train-config.json").read_text(encoding="utf-8"))
    tl_head, tl = _read_csv(_train_file("train-log.csv"))
    vl_head, vl = _read_csv(_train_file("val-log.csv"))
    card = json.loads(_train_file("model-card.json").read_text(encoding="utf-8"))
    checks: list[tuple[str, bool, Any]] = []
    blocked: list[str] = []
    # (ก) train-config.json
    epochs = cfg.get("epochs")
    conf = cfg.get("conf_threshold")
    checks += [
        (f"(ก) tag = {STUDENT_TAG}", cfg.get("tag") == STUDENT_TAG, cfg.get("tag")),
        ("(ก) base_model ลงท้าย yolo11s.pt", str(cfg.get("base_model", "")).endswith("yolo11s.pt"), cfg.get("base_model")),
        ("(ก) method = finetune", cfg.get("method") == "finetune", cfg.get("method")),
        (f"(ก) seed = {SEED}", cfg.get("seed") == SEED, cfg.get("seed")),
        ("(ก) epochs ≥ 10", isinstance(epochs, int) and not isinstance(epochs, bool) and epochs >= 10, epochs),
        ("(ก) conf_threshold เป็นตัวเลขค่าเดียวใน (0, 1)",
         isinstance(conf, (int, float)) and not isinstance(conf, bool) and 0 < conf < 1, conf),
        ("(ก) selected_checkpoint ไม่ว่าง", bool(str(cfg.get("selected_checkpoint") or "").strip()),
         cfg.get("selected_checkpoint")),
        ("(ก) gpus ∈ {1, 2}", cfg.get("gpus") in (1, 2), cfg.get("gpus")),
    ]
    # (ข) train-log.csv
    tl_epochs = [_num(x.get("epoch")) for x in tl]
    tl_ts = []
    try:
        tl_ts = [_ts(x["ts_utc"]) for x in tl]
    except Exception as e:  # noqa: BLE001
        checks.append(("(ข) ts_utc อ่านเป็นเวลา ISO 8601 ได้", False, f"{e.__class__.__name__}: {e}"))
    span = (max(tl_ts) - min(tl_ts)).total_seconds() if tl_ts else None
    checks += [
        ("(ข) หัว train-log.csv", tl_head == "tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb".split(","), tl_head),
        ("(ข) มีข้อมูลอย่างน้อย 1 บรรทัด", len(tl) > 0, len(tl)),
        ("(ข) tag ถูกทุกบรรทัด", all(x.get("tag") == STUDENT_TAG for x in tl),
         sorted({x.get("tag") for x in tl if x.get("tag") != STUDENT_TAG}, key=str)[:3] or "ครบ"),
        ("(ข) epoch สูงสุด = epochs ของ config",
         bool(tl_epochs) and None not in tl_epochs and isinstance(epochs, int) and max(tl_epochs) == epochs,
         f"{max((e for e in tl_epochs if e is not None), default=None)} (config {epochs})"),
        ("(ข) ts_utc แรกถึงสุดท้าย ≤ 3,600 วินาที", span is not None and span <= 3600, span),
    ]
    # (ค) val-log.csv
    vl_epochs = [_num(x.get("epoch")) for x in vl]
    want = [float(i) for i in range(1, epochs + 1)] if isinstance(epochs, int) else None
    checks += [
        ("(ค) หัว val-log.csv", vl_head == "tag,ts_utc,epoch,step,val_loss,val_metric".split(","), vl_head),
        ("(ค) 1 บรรทัดต่อ epoch ครบ 1…epochs", want is not None and sorted(e for e in vl_epochs if e is not None) == want
         and len(vl_epochs) == len(want), vl_epochs),
        ("(ค) tag ถูกทุกบรรทัด", all(x.get("tag") == STUDENT_TAG for x in vl), len(vl)),
    ]
    # (ง) model-card.json
    metric = {_num(x.get("epoch")): _num(x.get("val_metric")) for x in vl}
    best = _num(card.get("best_epoch"))
    vmax = max((v for v in metric.values() if v is not None), default=None)
    files = {f.get("name"): f for f in (card.get("files") or []) if isinstance(f, dict)}
    ts_ = _num(card.get("train_seconds"))
    checks += [
        ("(ง) base_model ตรงกับ config", card.get("base_model") == cfg.get("base_model"),
         f"{card.get('base_model')} / {cfg.get('base_model')}"),
        ("(ง) train_seconds ≤ 3,600", ts_ is not None and ts_ <= 3600, card.get("train_seconds")),
        ("(ง) best_epoch อยู่ใน val-log.csv", best in metric, card.get("best_epoch")),
        ("(ง) val_metric ของ best_epoch = ค่าสูงสุด", best in metric and metric[best] is not None
         and metric[best] == vmax, f"{metric.get(best)} (สูงสุด {vmax})"),
        ("(ง) files มี best.pt และ baseline.pt", "best.pt" in files and "baseline.pt" in files, sorted(files, key=str)),
    ]
    # (จ) asset: sha256 = model-card · epoch ของ baseline.pt
    asset_info: dict[str, Any] = {}
    for name in ("best.pt", "baseline.pt"):
        p = _find_asset(name)
        if p is None:
            blocked.append(f"(จ) ไม่พบไฟล์ {name} ในเครื่อง (ตั้ง CC_WEIGHTS_DIR)")
            continue
        sha = _sha256_file(p)
        want_sha = (files.get(name) or {}).get("sha256")
        asset_info[name] = {"path": str(p), "sha256": sha, "bytes": p.stat().st_size}
        checks.append((f"(จ) sha256 ของ {name} = model-card", sha == want_sha, f"{sha} / {want_sha}"))
        if name == "baseline.pt":
            try:
                import torch  # type: ignore  # noqa: PLC0415
                ck = torch.load(str(p), map_location="cpu", weights_only=False)
                if isinstance(ck, dict) and "epoch" in ck:
                    checks.append(("(จ) baseline.pt epoch = 2 (จบ epoch ที่ 3 · นับจาก 0)", ck["epoch"] == 2, ck["epoch"]))
                else:
                    asset_info["baseline.pt epoch"] = "checkpoint ไม่มีคีย์ epoch (แผน: ตรวจเฉพาะถ้ามีคีย์)"
            except Exception as e:  # noqa: BLE001
                asset_info["baseline.pt epoch"] = f"โหลดไม่ได้: {e.__class__.__name__}: {str(e)[:160]}"
                r.note(f"(จ) อ่านคีย์ epoch ของ baseline.pt ไม่ได้: {e.__class__.__name__}")
    r.verdict("TC-QUAL-3 · หลักฐานการเทรน", checks,
              {"TRAIN_DIR": str(TRAIN_DIR), "asset": asset_info or "—", "ส่วนที่ BLOCKED": blocked or "ไม่มี"})
    if blocked:
        r.note(" · ".join(blocked))
        pytest.skip("BLOCKED บางส่วน (ข้ออื่นผ่าน): " + " · ".join(blocked))
