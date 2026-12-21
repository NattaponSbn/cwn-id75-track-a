"""test_queue.py · การรับชุด G1–G3 · ลำดับคิว G4 · ลองซ้ำ G5 · เพดาน 429 G6 · Outbox · telemetry · NGINX

ครอบ TC ทุกข้อในแผน test/TEST-PLAN.md ที่คอลัมน์ "ไฟล์สคริปต์" = test_queue.py (45 ข้อ · 1 ฟังก์ชันต่อ 1 รหัส)
ลำดับฟังก์ชันในไฟล์ = ลำดับการรันตามหัวข้อ 1.7 ของแผน:
  G1 → G2 → G3 → G4 → RES-3 → OUT-1 → G5 → G6 (G6-1 · G6-3 แยก RESET · G6-2 → G6-4 → G6-6 → G6-7 → G6-9 → G6-5 → G6-8)
  → TEL-1 → RES-2 → LB-1 → LB-4 → LB-2 → LB-3 → KEY-1/2
ห้ามรันขนาน (ห้าม pytest-xdist) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน

วิธีรัน (ตัวอย่าง):  BASE_URL=http://127.0.0.1:3430 /tmp/e0venv/bin/python -m pytest test/e2e/test_queue.py -v
ค่าตั้งเพิ่มเติมของไฟล์นี้:
  CC_COMPOSE_FILE  docker-compose.yml ของระบบที่ทดสอบ (ค่าเริ่ม /workspace/plans/coolercheck/app/docker-compose.yml)
  CC_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose")
  CC_NGINX_LOG     ไฟล์ล็อก NGINX บนเครื่อง (ค่าเริ่ม <โฟลเดอร์ compose>/logs/nginx_access.log)
ข้อที่ต้องใช้ docker compose / psql / ล็อก NGINX แล้วใช้ไม่ได้ → pytest.skip → conftest บันทึกเป็น BLOCKED

ข้อตกลงในไฟล์นี้
- ผลคาดหวังทุกค่าคัดจากตารางในแผน (ไม่อ่านค่าจากโค้ดของเว็บ) · selector ใช้ data-testid ตามโค้ดหน้าเว็บจริง:
  submit-files · submit-urgent · submit-send · submit-error · result-row (data-item/unit/urgent/status/seq/attempts/
  upstream/request-id) · telemetry-pending · upstream-row (data-upstream/state/count)
- WAIT-FINAL / COUNT-ROWS ใช้ GET /api/results ด้วย cookie ของ reviewer1 (ตามหัวข้อ 1.4 ของแผน) · poll ทุก 1 วินาที
  · timeout 60 วินาทีต่อ 30 รายการ · ไม่มี sleep ตายตัวเป็นเกณฑ์ผ่าน ยกเว้นการรอที่แผนสั่งไว้ตรง ๆ
  (TC-G5-3 รอ 5 วิ · TC-LB-2 รอ 10 วิ · TC-LB-3 รอ 15 วิ)
- API ทดสอบใช้เฉพาะ reset/dispatcher · การส่งงานผ่าน API (SUBMIT-API) ใช้ POST /api/submit ปกติด้วย cookie ของผู้ใช้
- กลุ่มที่ "ต่อจาก TC-G6-2" คง PAUSE ข้ามเทสต์ (ตั้ง api.paused = False เพื่อไม่ให้ fixture เปิดคืน)
  และมี fixture ระดับโมดูลเปิด Dispatcher คืนเสมอตอนจบไฟล์ · ถ้ารันข้อในกลุ่มแยกเดี่ยว จะสร้างสภาพ P = 200 ใหม่เองและจดใน note
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import Error as PWError
from playwright.sync_api import expect

# ---------------------------------------------------------------- ค่าตั้งของไฟล์นี้
COMPOSE_FILE = os.environ.get("CC_COMPOSE_FILE") or "/workspace/plans/coolercheck/app/docker-compose.yml"
COMPOSE_BASE = (os.environ.get("CC_COMPOSE") or "docker compose").split()
NGINX_LOG = Path(os.environ.get("CC_NGINX_LOG") or Path(COMPOSE_FILE).parent / "logs" / "nginx_access.log")
BKK = ZoneInfo("Asia/Bangkok")
STUDENT_TAG = "hw-75a-btmz8o"

ACTIVE = {"QUEUED", "PROCESSING"}
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
ROW = '[data-testid="result-row"]'
ACTIVE_ROWS = f'{ROW}[data-status="QUEUED"], {ROW}[data-status="PROCESSING"]'

# สถานะที่ต้องคงไว้ข้ามเทสต์ในไฟล์ (กลุ่ม "ต่อจาก")
_STATE: dict[str, Any] = {}


# ---------------------------------------------------------------- ตัวช่วยทั่วไป
def _poll(fn: Callable[[], Any], timeout: float, interval: float = 1.0, message: str = "") -> Any:
    """เรียก fn ซ้ำทุก interval วินาทีจนคืนค่าจริง · หมดเวลา = AssertionError (ใช้แทน sleep ตายตัว)"""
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


def _multipart(files: Iterable[Path], urgent: bool) -> tuple[bytes, str]:
    """multipart/form-data แบบเดียวกับหน้า /submit: ส่วน files ซ้ำได้ + urgent=true|false เสมอ"""
    boundary = f"----ccq{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for p in map(Path, files):
        ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                 ".webp": "image/webp", ".pdf": "application/pdf"}.get(p.suffix.lower(), "application/octet-stream")
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{p.name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="urgent"\r\n\r\n'
                 f'{"true" if urgent else "false"}\r\n'.encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _seq(v: Any) -> int | None:
    s = str(v if v is not None else "").strip()
    return int(s) if s.isdigit() else None


# ---------------------------------------------------------------- docker compose · psql · ล็อก NGINX
def compose(*args: str, input_bytes: bytes | None = None, timeout: float = 180,
            env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """เรียก docker compose -f $CC_COMPOSE_FILE ... · ไม่มีคำสั่ง/ไม่มีไฟล์ = BLOCKED"""
    if not shutil.which(COMPOSE_BASE[0]):
        pytest.skip(f"BLOCKED: ไม่มีคำสั่ง {COMPOSE_BASE[0]} บนเครื่องที่รันเทสต์")
    if not Path(COMPOSE_FILE).is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {COMPOSE_FILE} (ตั้ง CC_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", COMPOSE_FILE, *args]
    try:
        return subprocess.run(cmd, cwd=str(Path(COMPOSE_FILE).parent), input=input_bytes, capture_output=True,
                              timeout=timeout, env={**os.environ, **(env_extra or {})})
    except subprocess.TimeoutExpired:
        pytest.skip(f"BLOCKED: {' '.join(cmd[:6])} … เกิน {timeout} วินาที")


def _out(r: subprocess.CompletedProcess) -> str:
    return (r.stdout or b"").decode("utf-8", "replace")


def _err(r: subprocess.CompletedProcess) -> str:
    return ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]


def db(sql: str) -> list[list[str]]:
    """DB(ตาราง) ตามแผน: docker compose exec -T db psql -U coolercheck -d coolercheck -tAc <SQL> → แถวคั่น |"""
    r = compose("exec", "-T", "db", "psql", "-U", "coolercheck", "-d", "coolercheck", "-tAc", sql)
    if r.returncode != 0:
        pytest.skip(f"BLOCKED: เรียก psql ใน service db ไม่ได้: {_err(r)}")
    return [line.split("|") for line in _out(r).splitlines() if line.strip()]


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def log_offset() -> int | None:
    try:
        return NGINX_LOG.stat().st_size
    except OSError:
        return None


def log_lines_since(offset: int | None) -> list[str]:
    if offset is None or not NGINX_LOG.is_file():
        pytest.skip(f"BLOCKED: อ่านล็อก NGINX ไม่ได้ ({NGINX_LOG}) · ตั้ง CC_NGINX_LOG")
    with open(NGINX_LOG, "rb") as f:
        f.seek(offset)
        return [ln for ln in f.read().decode("utf-8", "replace").splitlines() if ln.strip()]


# ---------------------------------------------------------------- ตัวช่วยหลักของไฟล์ (รวม fixture ของ conftest)
class Q:
    def __init__(self, api, page, goto, login, new_page, snap, make_image, evidence_card, note):
        self.api, self.page, self.goto, self.login, self.new_page = api, page, goto, login, new_page
        self.snap, self.make_image, self.evidence_card, self.note = snap, make_image, evidence_card, note
        self._cookies: dict[str, str] = {}
        self._admin = None
        self.t_click: float | None = None

    # --- ไฟล์
    def files(self, names: Iterable[str]) -> list[Path]:
        return [self.make_image(n) for n in names]

    def sized(self, name: str, nbytes: int) -> Path:
        p = self.make_image(name, size=nbytes)
        assert os.path.getsize(p) == nbytes, f"สร้างไฟล์ {name} ได้ {os.path.getsize(p)} ไบต์ ไม่ใช่ {nbytes}"
        return p

    # --- cookie ผ่าน API ล็อกอิน (ใช้กับ SUBMIT-API · WAIT-FINAL · COUNT-ROWS) · session อยู่รอดหลัง RESET
    def cookie(self, user: str) -> str:
        if user not in self._cookies:
            c, r = self.api.login(user)
            assert c, f"ล็อกอิน API ด้วย {user} ไม่สำเร็จ: {r}"
            self._cookies[user] = c
        return self._cookies[user]

    # --- PAUSE ที่ตั้งใจคงไว้ข้ามเทสต์ (กลุ่ม "ต่อจาก TC-G6-2")
    def hold_pause(self) -> None:
        self.api.pause()
        self.api.paused = False  # ไม่ให้ fixture api เปิดคืนตอนจบเทสต์ · fixture ระดับโมดูลเปิดคืนตอนจบไฟล์
        _STATE["paused_held"] = True

    # --- SUBMIT-API
    def submit_api(self, user: str, files: Iterable[Path], urgent: bool = False):
        data, ctype = _multipart(files, urgent)
        return self.api.post("/api/submit", data=data, cookie=self.cookie(user), content_type=ctype, timeout=120)

    def submit_ok(self, user: str, files: list[Path], urgent: bool = False) -> None:
        r = self.submit_api(user, files, urgent)
        assert r.status == 201, f"SUBMIT-API {user} {len(files)} รูป (urgent={urgent}) ได้ {r.status}: {r.text[:200]}"

    # --- COUNT-ROWS / WAIT-FINAL ผ่าน GET /api/results (reviewer1 เห็นทุกเขต)
    def rows(self, user: str = "reviewer1") -> list[dict]:
        r = self.api.get("/api/results", cookie=self.cookie(user))
        assert r.status == 200, f"GET /api/results ({user}) ได้ {r.status}: {r.text[:200]}"
        body = r.json()
        return body["rows"] if isinstance(body, dict) else body

    def count(self) -> int:
        return len(self.rows())

    def pending(self) -> int:
        """P = รายการปกติที่ยังไม่จบ (QUEUED/PROCESSING) ทั้งระบบ"""
        return sum(1 for x in self.rows() if not x["urgent"] and x["status"] in ACTIVE)

    def wait_final(self, total: int, timeout: float | None = None, interval: float = 1.0) -> list[dict]:
        """WAIT-FINAL: รอจนมีอย่างน้อย total แถวและไม่มีแถว QUEUED/PROCESSING"""
        def done():
            rows = self.rows()
            return rows if len(rows) >= total and not any(x["status"] in ACTIVE for x in rows) else None
        return _poll(done, timeout or _final_timeout(total), interval, f"WAIT-FINAL {total} แถว")

    # --- SUBMIT-UI
    def ui_submit(self, files: list[Path], urgent: bool = False, page=None, label: str = "") -> tuple[int, dict]:
        """เปิด /submit → submit-files → submit-urgent → submit-send · คืน (รหัส HTTP ของ /api/submit, header)"""
        page = page or self.page
        self.goto("/submit", page=page, label=f"เปิด /submit {label}".strip())
        inp = page.get_by_test_id("submit-files")
        if files:
            inp.set_input_files([str(f) for f in files])
        box = page.get_by_test_id("submit-urgent")
        box.set_checked(urgent)
        if urgent:
            expect(box).to_be_checked()
        else:
            expect(box).not_to_be_checked()
        self.snap(page, f"เลือก {len(files)} ไฟล์ · ด่วน={'ใช่' if urgent else 'ไม่'}",
                  highlight=box if urgent else inp)
        with page.expect_response(lambda r: "/api/submit" in r.url and r.request.method == "POST",
                                  timeout=120_000) as info:
            self.t_click = time.monotonic()
            page.get_by_test_id("submit-send").click()
        resp = info.value
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}

    def ui_rows(self, page=None) -> list[dict]:
        page = page or self.page
        return page.locator(ROW).evaluate_all("els => els.map(e => Object.assign({}, e.dataset))")

    def ui_wait_rows(self, n: int, page=None, timeout: float = 20_000) -> list[dict]:
        """รอหน้า /results (ตารางดึงใหม่ทุก 2 วิ) จนมี n แถวและไม่มีแถวค้าง แล้วคืน dataset ของทุกแถว"""
        page = page or self.page
        expect(page.locator(ROW)).to_have_count(n, timeout=timeout)
        expect(page.locator(ACTIVE_ROWS)).to_have_count(0, timeout=timeout)
        return self.ui_rows(page)

    def accept_ui(self, files: list[Path], urgent: bool = False, page=None) -> tuple[list[dict], float]:
        """SUBMIT-UI (ต้องได้ 201) → /results → WAIT-FINAL → อ่านแถวบนหน้า · คืน (แถว, วินาทีจากกด submit-send)"""
        page = page or self.page
        status, _ = self.ui_submit(files, urgent, page)
        assert status == 201, f"/api/submit จากหน้า /submit ได้ {status} ไม่ใช่ 201"
        page.wait_for_url(re.compile(r"/results"), timeout=15_000)
        self.snap(page, "ได้ 201 → พาไป /results")
        self.wait_final(len(files))
        elapsed = time.monotonic() - (self.t_click or time.monotonic())
        rows = self.ui_wait_rows(len(files), page)
        self.snap(page, f"{len(rows)} แถวได้สถานะสุดท้าย", highlight=page.locator(ROW))
        return rows, elapsed

    def reject_ui_api(self, tc: str, files: list[Path], urgent: bool = False, user: str = "staff1",
                      code: int = 422, retry_after: str | None = None, page=None) -> None:
        """SUBMIT-UI → อ่าน submit-error → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS
        หน้า page ต้องล็อกอินเป็น user อยู่แล้ว · ตัดสินด้วยการ์ดหลักฐานท้ายเทสต์"""
        page = page or self.page
        before = self.count()
        ui_status, ui_headers = self.ui_submit(files, urgent, page)
        err = page.get_by_test_id("submit-error")
        expect(err).to_be_visible(timeout=15_000)
        expect(err).to_have_text(re.compile(r"\S"))
        err_text = err.inner_text().strip()
        self.snap(page, f"UI ได้ HTTP {ui_status} · submit-error", highlight=err)
        after_ui = self.count()
        r = self.submit_api(user, files, urgent)
        after_api = self.count()
        checks = [
            (f"UI: /api/submit = {code}", ui_status == code, ui_status),
            ("UI: submit-error มีข้อความ", bool(err_text), err_text),
            ("UI: ยังอยู่หน้า /submit", "/submit" in page.url, page.url),
            ("COUNT-ROWS หลัง UI = ก่อนส่ง (0 แถวใหม่)", after_ui == before, f"{before} → {after_ui}"),
            (f"API: /api/submit = {code}", r.status == code, f"{r.status} {r.text[:160]}"),
            ("COUNT-ROWS หลัง API = ก่อนส่ง (0 แถวใหม่)", after_api == before, f"{before} → {after_api}"),
        ]
        if retry_after is not None:
            checks += [(f"UI: Retry-After = {retry_after}", ui_headers.get("retry-after") == retry_after,
                        ui_headers.get("retry-after")),
                       (f"API: Retry-After = {retry_after}", r.header("Retry-After") == retry_after,
                        r.header("Retry-After"))]
        self.verdict(f"{tc} · ชุดถูกปฏิเสธทั้งชุด", checks,
                     {"ไฟล์": [f"{p.name} ({p.stat().st_size} B)" for p in files][:12],
                      "urgent": urgent, "ผู้ส่ง": user})

    # --- telemetry (admin1 บนหน้าแยก cookie)
    def admin_page(self):
        if self._admin is None:
            self._admin = self.new_page()
            self.login("admin1", page=self._admin)
        return self._admin

    def telemetry(self, expect_pending: int | None = None, timeout: float = 15_000, label: str = "") -> int:
        p = self.admin_page()
        self.goto("/telemetry", page=p, label=label or "admin1 เปิด /telemetry")
        pend = p.get_by_test_id("telemetry-pending")
        if expect_pending is not None:
            expect(pend).to_have_text(str(expect_pending), timeout=timeout)
        value = self._retry(lambda: pend.inner_text().strip())
        self.snap(p, f"telemetry-pending = {value}", highlight=pend)
        return int(value)

    def upstreams(self) -> list[dict]:
        p = self.admin_page()
        return self._retry(lambda: p.get_by_test_id("upstream-row").evaluate_all(
            "els => els.map(e => ({upstream: e.dataset.upstream || '', state: e.dataset.state || '',"
            " count: e.dataset.count}))"))

    @staticmethod
    def _retry(fn: Callable[[], Any], tries: int = 6) -> Any:
        """หน้า /telemetry รีเฟรชตัวเองทุก 2 วิ (meta refresh) · อ่านซ้ำถ้าบริบทหน้าเปลี่ยนกลางคัน"""
        for i in range(tries):
            try:
                return fn()
            except PWError:
                if i == tries - 1:
                    raise
                time.sleep(0.3)

    # --- การ์ดหลักฐาน + assert
    def verdict(self, title: str, checks: list[tuple[str, bool, Any]], extra: dict | None = None, page=None) -> None:
        page = page or self.page
        data: list[tuple[str, Any]] = [(f"{'✔' if ok else '✘'} {label}", detail if isinstance(detail, str)
                                        else json.dumps(detail, ensure_ascii=False, default=str))
                                       for label, ok, detail in checks]
        data += list((extra or {}).items())
        ok_all = all(ok for _, ok, _ in checks)
        self.evidence_card(page, title, data, "PASS" if ok_all else "FAIL")
        failed = [f"{label} (ได้ {detail!r})" for label, ok, detail in checks if not ok]
        assert not failed, " · ".join(failed)


@pytest.fixture
def q(api, page, goto, login, new_page, snap, make_image, evidence_card, note) -> Q:
    return Q(api, page, goto, login, new_page, snap, make_image, evidence_card, note)


@pytest.fixture(scope="module", autouse=True)
def _queue_module_guard(base_url: str, test_key: str):
    """ตอนจบไฟล์: เปิด Dispatcher คืนเสมอ (กรณีกลุ่ม G6 คง PAUSE ไว้) และล้างสถานะข้ามเทสต์"""
    yield
    if _STATE.get("paused_held"):
        try:
            req = urllib.request.Request(f"{base_url}/api/test/dispatcher", data=b'{"paused": false}', method="POST",
                                         headers={"Content-Type": "application/json", "X-Test-Key": test_key})
            urllib.request.urlopen(req, timeout=15).close()
        except Exception:
            pass
    _STATE.clear()


def _names(prefix: str, a: int, b: int, width: int = 2, ext: str = ".jpg") -> list[str]:
    return [f"{prefix}{i:0{width}d}{ext}" for i in range(a, b + 1)]


def _all_status(rows: list[dict], names: list[str], status: str, key: str = "status") -> list[tuple[str, bool, Any]]:
    by = {r.get("item") or r.get("filename"): r for r in rows}
    missing = [n for n in names if n not in by]
    wrong = {n: by[n].get(key) for n in names if n in by and by[n].get(key) != status}
    return [(f"มีแถวครบ {len(names)} ไฟล์", not missing, missing or "ครบ"),
            (f"ทุกแถว {key} = {status}", not wrong, wrong or "ครบ")]


def _assert_checks(checks: list[tuple[str, bool, Any]]) -> None:
    failed = [f"{label} (ได้ {detail!r})" for label, ok, detail in checks if not ok]
    assert not failed, " · ".join(failed)


# ====================================================================== 2.2 G1 จำนวนรูปต่อชุด
def _g1_accept(q: Q, n: int) -> tuple[list[dict], float]:
    q.api.reset()
    q.login("staff1")
    names = _names("a8_f8_s8_", 1, n)
    rows, elapsed = q.accept_ui(q.files(names))
    _assert_checks([(f"result-row ใหม่ = {n}", len(rows) == n, len(rows))] + _all_status(rows, names, "OK"))
    return rows, elapsed


@pytest.mark.tc("TC-G1-1")
def test_g1_1_batch_29_accepted(q: Q):
    _g1_accept(q, 29)


@pytest.mark.tc("TC-G1-2")
def test_g1_2_batch_30_accepted_within_60s(q: Q):
    _rows, elapsed = _g1_accept(q, 30)
    q.note(f"เวลาจากกด submit-send จนครบ 30 แถวสุดท้าย = {elapsed:.1f} วินาที")
    q.snap(q.page, f"30 แถวครบใน {elapsed:.1f} วิ (เกณฑ์ ≤ 60)")
    assert elapsed <= 60.0, f"NFR-06: 30 รายการใช้ {elapsed:.1f} วินาที เกิน 60"


@pytest.mark.tc("TC-G1-3")
def test_g1_3_batch_31_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G1-3", q.files(_names("a8_f8_s8_", 1, 31)))


@pytest.mark.tc("TC-G1-4")
def test_g1_4_batch_0_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G1-4", [])  # UI: กด submit-send โดยไม่เลือกไฟล์ · API: ไม่มีส่วน files (มีแค่ urgent=false)


@pytest.mark.tc("TC-G1-5")
def test_g1_5_batch_1_accepted(q: Q):
    _g1_accept(q, 1)


@pytest.mark.tc("TC-G1-6")
def test_g1_6_batch_2_accepted(q: Q):
    _g1_accept(q, 2)


# ====================================================================== 2.2 G2 ขนาดและชนิดไฟล์
G2_LIMIT = 5 * 1024 * 1024  # 5,242,880 ไบต์ (REQUIREMENTS BR-G2)


def _accept_files(q: Q, files: list[Path]) -> list[dict]:
    q.api.reset()
    q.login("staff1")
    rows, _ = q.accept_ui(files)
    names = [f.name for f in files]
    _assert_checks([(f"result-row ใหม่ = {len(files)}", len(rows) == len(files), len(rows))]
                   + _all_status(rows, names, "OK"))
    return rows


@pytest.mark.tc("TC-G2-1")
def test_g2_1_size_5242879_accepted(q: Q):
    _accept_files(q, [q.sized("a8_f8_s8_size_a.jpg", G2_LIMIT - 1)])


@pytest.mark.tc("TC-G2-2")
def test_g2_2_size_5242880_accepted(q: Q):
    _accept_files(q, [q.sized("a8_f8_s8_size_b.jpg", G2_LIMIT)])


@pytest.mark.tc("TC-G2-3")
def test_g2_3_size_5242881_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-3", [q.sized("a8_f8_s8_size_c.jpg", G2_LIMIT + 1)])


@pytest.mark.tc("TC-G2-4")
def test_g2_4_mixed_batch_oversize_rejects_all(q: Q):
    q.api.reset()
    q.login("staff1")
    normal = q.files([f"a8_f8_s8_m{i}.jpg" for i in range(1, 5)])
    q.reject_ui_api("TC-G2-4", normal + [q.sized("a8_f8_s8_size_c.jpg", G2_LIMIT + 1)])
    leaked = [r["filename"] for r in q.rows() if re.match(r"a8_f8_s8_m[1-4]\.jpg$", r["filename"])]
    assert not leaked, f"มีแถวของ m1…m4 ถูกบันทึก (ชุดไม่ atomic): {leaked}"


@pytest.mark.tc("TC-G2-5")
def test_g2_5_png_accepted(q: Q):
    _accept_files(q, q.files(["a8_f8_s8_x.png"]))


@pytest.mark.tc("TC-G2-6")
def test_g2_6_gif_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-6", q.files(["a8_f8_s8_x.gif"]))


@pytest.mark.tc("TC-G2-7")
def test_g2_7_webp_and_pdf_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    failures = []
    for name in ("a8_f8_s8_x.webp", "a8_f8_s8_x.pdf"):  # 2 ชุดแยกกัน
        try:
            q.reject_ui_api(f"TC-G2-7 · {name}", q.files([name]))
        except AssertionError as e:  # รอบแรกล้มก็ยังทำรอบที่ 2 แล้วค่อยรายงานรวม
            failures.append(f"{name}: {e}")
    assert not failures, " || ".join(failures)


@pytest.mark.tc("TC-G2-8")
def test_g2_8_jpeg_and_upper_JPG_accepted(q: Q):
    _accept_files(q, q.files(["a8_f8_s8_y.jpeg", "a8_f8_s8_z.JPG"]))


# ====================================================================== 2.2 G3 ชุดด่วน
def _urgent_accept(q: Q, names: list[str], urgent: bool) -> None:
    q.api.reset()
    q.login("staff1")
    rows, _ = q.accept_ui(q.files(names), urgent=urgent)
    _assert_checks([(f"result-row ใหม่ = {len(names)}", len(rows) == len(names), len(rows))]
                   + _all_status(rows, names, "OK")
                   + _all_status(rows, names, "true" if urgent else "false", key="urgent"))


@pytest.mark.tc("TC-G3-1")
def test_g3_1_urgent_4_accepted(q: Q):
    _urgent_accept(q, [f"a8_f8_s8_u{i}.jpg" for i in range(1, 5)], urgent=True)


@pytest.mark.tc("TC-G3-2")
def test_g3_2_urgent_5_accepted(q: Q):
    _urgent_accept(q, [f"a8_f8_s8_u{i}.jpg" for i in range(1, 6)], urgent=True)


@pytest.mark.tc("TC-G3-3")
def test_g3_3_urgent_6_rejected(q: Q):
    q.api.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G3-3", q.files([f"a8_f8_s8_u{i}.jpg" for i in range(1, 7)]), urgent=True)


@pytest.mark.tc("TC-G3-4")
def test_g3_4_normal_6_not_capped(q: Q):
    _urgent_accept(q, [f"a8_f8_s8_n{i}.jpg" for i in range(1, 7)], urgent=False)


# ====================================================================== 2.3 G4 ลำดับ 4 : 1
G41_NORMAL = _names("a8_f8_s8_n", 1, 10)
G41_URGENT_A = _names("a8_f8_s8_u", 1, 5)
G41_URGENT_B = _names("a8_f8_s8_u", 6, 10)
G41_EXPECTED = {**{f"a8_f8_s8_u{i:02d}.jpg": i for i in range(1, 5)}, "a8_f8_s8_n01.jpg": 5,
                **{f"a8_f8_s8_u{i:02d}.jpg": i + 1 for i in range(5, 9)}, "a8_f8_s8_n02.jpg": 10,
                "a8_f8_s8_u09.jpg": 11, "a8_f8_s8_u10.jpg": 12,
                **{f"a8_f8_s8_n{i:02d}.jpg": i + 10 for i in range(3, 11)}}


def _g4_run(q: Q, batches: list[tuple[list[str], bool]]) -> list[dict]:
    """RESET → PAUSE → SUBMIT-API ตามลำดับ → RESUME → WAIT-FINAL → staff1 เปิด /results อ่าน data-seq"""
    q.api.reset()
    q.api.pause()
    total = 0
    for names, urgent in batches:
        q.submit_ok("staff1", q.files(names), urgent)
        total += len(names)
    q.api.resume()
    q.wait_final(total)
    if "/results" not in q.page.url:
        q.login("staff1")
    q.goto("/results", label="staff1 เปิด /results อ่าน data-seq")
    rows = q.ui_wait_rows(total)
    q.snap(q.page, "data-seq ของทุกแถว", highlight=q.page.locator(ROW))
    return rows


def _seq_map(rows: list[dict]) -> dict[str, int | None]:
    return {r["item"]: _seq(r.get("seq")) for r in rows}


def _streak_violations(rows: list[dict]) -> list[str]:
    """ด่วนติดกันเกิน 4 ขณะยังมีรายการปกติรออยู่ (ปกติที่ seq มากกว่า = ยังไม่ถูกหยิบ ณ ตอนนั้น)"""
    order = sorted((r for r in rows if _seq(r.get("seq")) is not None), key=lambda r: _seq(r["seq"]))
    out, streak = [], 0
    for i, r in enumerate(order):
        if r.get("urgent") == "true":
            streak += 1
            if streak > 4 and any(o.get("urgent") != "true" for o in order[i:]):
                out.append(f"{r['item']} (seq {r['seq']}) เป็นด่วนลำดับที่ {streak} ติดกัน")
        else:
            streak = 0
    return out


@pytest.mark.tc("TC-G4-1")
def test_g4_1_ratio_4_to_1_v9(q: Q):
    rows = _g4_run(q, [(G41_NORMAL, False), (G41_URGENT_A, True), (G41_URGENT_B, True)])
    got = _seq_map(rows)
    wrong = {n: (got.get(n), exp) for n, exp in G41_EXPECTED.items() if got.get(n) != exp}
    n03 = got.get("a8_f8_s8_n03.jpg")
    late_urgent = {n: s for n, s in got.items() if "_u" in n and (s is None or n03 is None or s >= n03)}
    viol = _streak_violations(rows)
    _STATE["g41_rows"] = rows
    q.verdict("TC-G4-1 · ลำดับ 4 : 1 (ฉาก V9)", [
        ("seq ตรงตารางแผนทุกไฟล์ (ได้, คาด)", not wrong, wrong or "ตรงทั้ง 20"),
        ("ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ", not viol, viol or "ไม่มี"),
        ("ด่วนทุกรายการ seq < seq(n03)", not late_urgent, late_urgent or f"n03 = {n03}"),
    ], {"ลำดับที่ได้": [f"{s}:{n.replace('a8_f8_s8_', '')}" for n, s in sorted(got.items(), key=lambda x: x[1] or 999)]})


@pytest.mark.tc("TC-G4-2")
def test_g4_2_urgent_only_no_cap(q: Q):
    names = _names("a8_f8_s8_u", 1, 15)
    rows = _g4_run(q, [(names[0:5], True), (names[5:10], True), (names[10:15], True)])
    got = _seq_map(rows)
    wrong = {n: (got.get(n), i + 1) for i, n in enumerate(names) if got.get(n) != i + 1}
    not_urgent = [r["item"] for r in rows if r.get("urgent") != "true"]
    q.verdict("TC-G4-2 · ไม่มีปกติรอ ด่วนติดกันเกิน 4 ได้", [
        ("u01 = 1 … u15 = 15 (ได้, คาด)", not wrong, wrong or "ตรงทั้ง 15"),
        ("ทุกแถว data-urgent = true", not not_urgent, not_urgent or "ครบ"),
    ])


@pytest.mark.tc("TC-G4-3")
def test_g4_3_back_to_normal_after_urgent(q: Q):
    normal = [f"a8_f8_s8_n{i}.jpg" for i in range(1, 4)]
    urgent = [f"a8_f8_s8_u{i}.jpg" for i in range(1, 6)]
    rows = _g4_run(q, [(normal, False), (urgent, True)])
    expected = {**{f"a8_f8_s8_u{i}.jpg": i for i in range(1, 5)}, "a8_f8_s8_n1.jpg": 5, "a8_f8_s8_u5.jpg": 6,
                "a8_f8_s8_n2.jpg": 7, "a8_f8_s8_n3.jpg": 8}
    got = _seq_map(rows)
    wrong = {n: (got.get(n), e) for n, e in expected.items() if got.get(n) != e}
    q.verdict("TC-G4-3 · ด่วนหมดแล้วกลับไปปกติตามเวลาที่รับ", [
        ("u1–u4 = 1–4 · n1 = 5 · u5 = 6 · n2 = 7 · n3 = 8 (ได้, คาด)", not wrong, wrong or "ตรงทั้ง 8"),
    ])


@pytest.mark.tc("TC-G4-4")
def test_g4_4_seq_unique_and_restart_after_reset(q: Q):
    # ต่อจาก TC-G4-1: ถ้าข้อมูลในระบบไม่ใช่ชุดของ TC-G4-1 (รันแยก/ลำดับเปลี่ยน) ให้สร้างฉากเดิมใหม่
    expected_names = set(G41_EXPECTED)
    current = q.rows()
    if {r["filename"] for r in current} != expected_names or any(r["status"] in ACTIVE for r in current):
        q.note("ไม่พบข้อมูลของ TC-G4-1 ในระบบ จึงสร้างฉาก V9 ใหม่ก่อนอ่าน data-seq")
        _g4_run(q, [(G41_NORMAL, False), (G41_URGENT_A, True), (G41_URGENT_B, True)])
    q.login("staff1")
    q.goto("/results", label="อ่าน data-seq ของแถว TC-G4-1")
    seqs_raw = [r.get("seq") for r in q.ui_wait_rows(20)]
    seqs = [_seq(s) for s in seqs_raw]
    q.snap(q.page, "data-seq ก่อน reset", highlight=q.page.locator(ROW))
    q.api.reset()
    q.submit_ok("staff1", q.files(["a8_f8_s8_s1.jpg"]))
    q.wait_final(1)
    q.page.reload()
    row = q.page.locator(f'{ROW}[data-item="a8_f8_s8_s1.jpg"]')
    expect(row).to_have_attribute("data-status", re.compile("|".join(FINAL)), timeout=15_000)
    seq_after = row.get_attribute("data-seq")
    q.snap(q.page, f"หลัง reset แถวใหม่ data-seq = {seq_after}", highlight=row)
    q.verdict("TC-G4-4 · data-seq ไม่ซ้ำ ไม่ข้าม เริ่ม 1 ใหม่หลัง reset", [
        ("เซต seq ของ TC-G4-1 = {1…20} พอดี", sorted(s for s in seqs if s is not None) == list(range(1, 21))
         and None not in seqs, sorted(seqs_raw, key=lambda s: _seq(s) or 0)),
        ("ไม่มี seq ซ้ำ", len(set(seqs)) == len(seqs), len(seqs) - len(set(seqs))),
        ("หลัง reset แถวใหม่ data-seq = 1", seq_after == "1", seq_after),
    ])


# ====================================================================== 2.3 RES-3 · OUT-1
@pytest.mark.tc("TC-RES-3")
def test_res_3_unpicked_row_has_empty_seq_and_zero_attempts(q: Q):
    q.api.reset()
    q.api.pause()
    q.login("staff1")
    names = ["a8_f8_s8_q1.jpg", "a8_f8_s8_q2.jpg"]
    status, _ = q.ui_submit(q.files(names))
    assert status == 201, f"/api/submit ได้ {status}"
    q.page.wait_for_url(re.compile(r"/results"), timeout=15_000)
    rows = q.page.locator(ROW)
    expect(rows).to_have_count(2)
    for n in names:
        r = q.page.locator(f'{ROW}[data-item="{n}"]')
        expect(r).to_have_attribute("data-status", "QUEUED")
        expect(r).to_have_attribute("data-seq", "")
        expect(r).to_have_attribute("data-attempts", "0")
    q.snap(q.page, "ก่อน RESUME: QUEUED · seq ว่าง · attempts 0", highlight=rows)
    q.api.resume()
    q.wait_final(2)
    q.page.reload()
    q.snap(q.page, "หลัง RESUME + WAIT-FINAL (reload)")
    after = q.ui_wait_rows(2)
    seqs = sorted(_seq(r.get("seq")) or 0 for r in after)
    q.snap(q.page, f"หลังจบ seq = {seqs}", highlight=rows)
    _assert_checks([("seq ∈ {1, 2} ครบทั้งสองแถว", seqs == [1, 2], seqs)]
                   + _all_status(after, names, "OK") + _all_status(after, names, "1", key="attempts"))


@pytest.mark.tc("TC-OUT-1")
def test_out_1_outbox_one_row_per_image(q: Q):
    q.api.reset()
    q.api.pause()
    files = q.files(["a9_f7_s5_o1.jpg", "a8_f8_s8_o2.png", "a3_f3_s3_o3.jpg"])
    sizes = {f.name: f.stat().st_size for f in files}
    day_before = datetime.now(BKK).date().isoformat()
    q.submit_ok("staff2", files)
    day_after = datetime.now(BKK).date().isoformat()
    queued = q.rows("staff2")
    by = {r["filename"]: r for r in queued}
    checks: list[tuple[str, bool, Any]] = [
        ("GET /api/results (staff2) = 3 แถว", len(queued) == 3, len(queued)),
        ("ทั้ง 3 แถว QUEUED", all(r["status"] == "QUEUED" for r in queued), [r["status"] for r in queued]),
        ("ทุกแถว unit = U2", all(r["unit"] == "U2" for r in queued), [r["unit"] for r in queued]),
        ("ทุกแถว urgent = false", all(r["urgent"] is False for r in queued), [r["urgent"] for r in queued]),
        ("ชื่อไฟล์ครบ 3", set(by) == set(sizes), sorted(by)),
    ]
    # DB: items + item_blobs (ไม่มีหน้าเว็บแสดง)
    db_rows = db("SELECT i.filename, i.submitted_date::text, i.size_bytes, octet_length(b.data) "
                 "FROM items i LEFT JOIN item_blobs b ON b.item_id = i.id ORDER BY i.enqueue_no")
    dbmap = {r[0]: r for r in db_rows}
    checks += [
        ("DB items = 3 แถว (1 แถวต่อภาพ)", len(db_rows) == 3, len(db_rows)),
        ("submitted_date = วันนี้ Asia/Bangkok", all(r[1] in {day_before, day_after} for r in db_rows),
         {r[0]: r[1] for r in db_rows}),
        ("ขนาด blob = ขนาดไฟล์ที่ส่ง", all(n in dbmap and dbmap[n][3] == str(s) for n, s in sizes.items()),
         {n: (dbmap.get(n, [None] * 4)[3], s) for n, s in sizes.items()}),
    ]
    q.api.resume()
    final = {r["filename"]: r["status"] for r in q.wait_final(3)}
    exp = {"a9_f7_s5_o1.jpg": "OK", "a8_f8_s8_o2.png": "OK", "a3_f3_s3_o3.jpg": "ALERT"}
    checks.append(("หลังจบ OK · OK · ALERT", final == exp, final))
    q.login("staff2")
    q.goto("/results", label="staff2 เปิด /results หลังจบ")
    q.ui_wait_rows(3)
    q.snap(q.page, "แถวของ U2 หลังจบ", highlight=q.page.locator(ROW))
    q.verdict("TC-OUT-1 · Outbox 1 แถวต่อภาพ", checks, {"วันที่ไทยตอนส่ง": day_before})


# ====================================================================== 2.4 G5 ลองซ้ำ 3 ครั้ง
def _g5_rows(q: Q, names: list[str]) -> dict[str, dict]:
    q.api.reset()
    q.login("staff1")
    rows, _ = q.accept_ui(q.files(names))
    return {r["item"]: r for r in rows}


@pytest.mark.tc("TC-G5-1")
def test_g5_1_success_first_attempt(q: Q):
    r = _g5_rows(q, ["a8_f8_s8_g5.jpg"])["a8_f8_s8_g5.jpg"]
    _assert_checks([("status = OK", r["status"] == "OK", r["status"]),
                    ("data-attempts = 1", r["attempts"] == "1", r["attempts"])])


@pytest.mark.tc("TC-G5-2")
def test_g5_2_fail2_succeeds_on_third(q: Q):
    name = "a8_f6_s6_fail2.jpg"
    r = _g5_rows(q, [name])[name]
    q.snap(q.page, "fail2 → attempts 3", highlight=q.page.locator(f'{ROW}[data-item="{name}"]'))
    _assert_checks([("status = OK", r["status"] == "OK", r["status"]),
                    ("data-attempts = 3", r["attempts"] == "3", r["attempts"]),
                    ("data-seq มีค่าเดียว = 1 (ลองซ้ำไม่หยิบใหม่)", r["seq"] == "1", r["seq"])])


@pytest.mark.tc("TC-G5-3")
def test_g5_3_poison_error_no_fourth_attempt(q: Q):
    name = "a8_f8_s8_poison.jpg"
    first = _g5_rows(q, [name])[name]
    row = q.page.locator(f'{ROW}[data-item="{name}"]')
    q.snap(q.page, f"poison → {first['status']} attempts {first['attempts']}", highlight=row)
    q.page.wait_for_timeout(5_000)  # ตามแผน: รออีก 5 วินาทีแล้วอ่านซ้ำ (พิสูจน์ว่าไม่มีครั้งที่ 4)
    q.page.reload()
    expect(row).to_have_count(1)
    again = {"status": row.get_attribute("data-status"), "attempts": row.get_attribute("data-attempts")}
    q.snap(q.page, f"หลังรอ 5 วิ: {again['status']} attempts {again['attempts']}", highlight=row)
    n_attempts = db("SELECT count(*) FROM attempts a JOIN items i ON i.id = a.item_id "
                    f"WHERE i.filename = {_sql_str(name)}")
    n_attempts_v = n_attempts[0][0] if n_attempts else None
    q.verdict("TC-G5-3 · poison → ERROR ไม่มีครั้งที่ 4", [
        ("status = ERROR", first["status"] == "ERROR", first["status"]),
        ("data-attempts = 3", first["attempts"] == "3", first["attempts"]),
        ("หลังรอ 5 วิ ยัง ERROR / 3", again == {"status": "ERROR", "attempts": "3"}, again),
        ("ตาราง attempts ของรายการนี้ = 3 แถว", n_attempts_v == "3", n_attempts_v),
    ])


@pytest.mark.tc("TC-G5-4")
def test_g5_4_failure_isolated_in_mixed_batch_v10(q: Q):
    expected = {"a8_f8_s8_p1.jpg": ("OK", "1"), "a3_f3_s3_p2.jpg": ("ALERT", "1"),
                "a8_f8_s8_poison_p3.jpg": ("ERROR", "3"), "a12_f12_s0_fail2_p4.jpg": ("ALERT", "3")}
    by = _g5_rows(q, list(expected))
    got = {n: (by[n]["status"], by[n]["attempts"]) if n in by else None for n in expected}
    wrong = {n: (got[n], e) for n, e in expected.items() if got[n] != e}
    assert not wrong, f"(ได้, คาด) ไม่ตรง: {wrong}"


# ====================================================================== 2.5 G6 เพดาน 200 + 429
def _build_p180(q: Q) -> None:
    """RESET → PAUSE → SUBMIT-API ปกติ 30 × 6 ชุด (a8_f8_s8_p001…p180.jpg) → P = 180"""
    q.api.reset()
    q.api.pause()
    for b in range(6):
        q.submit_ok("staff1", q.files(_names("a8_f8_s8_p", b * 30 + 1, b * 30 + 30, width=3)))
    p = q.pending()
    assert p == 180, f"สร้าง P ได้ {p} ไม่ใช่ 180"


def _ensure_p200(q: Q, tc: str) -> None:
    """สภาพเริ่มของกลุ่ม "ต่อจาก TC-G6-2": P = 200 และ Dispatcher หยุดอยู่"""
    if _STATE.get("g6_p200") and q.pending() == 200:
        q.hold_pause()
        return
    q.note(f"{tc}: ไม่ได้รันต่อจาก TC-G6-2 จึงสร้าง P = 200 ใหม่ (RESET → PAUSE → 30 × 6 + 20)")
    _build_p180(q)
    q.submit_ok("staff1", q.files(_names("a8_f8_s8_p", 181, 200, width=3)))
    assert q.pending() == 200
    q.hold_pause()
    _STATE["g6_p200"] = True


def _g6_reject_api(q: Q, tc: str, user: str, names: list[str], retry_after: str) -> None:
    before_rows, before_p = q.count(), q.pending()
    r = q.submit_api(user, q.files(names))
    after_rows, after_p = q.count(), q.pending()
    q.verdict(f"{tc} · P {before_p} + n {len(names)} = {before_p + len(names)}", [
        ("สภาพก่อน P = 200", before_p == 200, before_p),
        ("HTTP 429", r.status == 429, f"{r.status} {r.text[:160]}"),
        (f"Retry-After = {retry_after}", r.header("Retry-After") == retry_after, r.header("Retry-After")),
        ("0 แถวใหม่ (COUNT-ROWS เท่าเดิม)", after_rows == before_rows, f"{before_rows} → {after_rows}"),
        ("P ไม่เปลี่ยน", after_p == before_p, f"{before_p} → {after_p}"),
    ], {"ผู้ส่ง": user, "ไฟล์": f"{names[0]} … {names[-1]}" if len(names) > 1 else names[0]})


@pytest.mark.tc("TC-G6-1")
def test_g6_1_p_plus_n_199_accepted(q: Q):
    _build_p180(q)
    r = q.submit_api("staff1", q.files(_names("a8_f8_s8_p", 181, 199, width=3)))
    pend = q.telemetry(expect_pending=199)
    q.verdict("TC-G6-1 · P 180 + n 19 = 199", [
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("telemetry-pending = 199", pend == 199, pend),
    ])


@pytest.mark.tc("TC-G6-3")
def test_g6_3_p_plus_n_201_gets_429(q: Q):
    _build_p180(q)
    files = q.files(_names("a8_f8_s8_p", 181, 201, width=3))
    before = q.count()
    r = q.submit_api("staff1", files)
    q.login("staff1")
    ui_status, ui_headers = q.ui_submit(files)
    err = q.page.get_by_test_id("submit-error")
    expect(err).to_be_visible(timeout=15_000)
    expect(err).to_have_text(re.compile(r"\S"))
    err_text = err.inner_text().strip()
    q.snap(q.page, f"UI ได้ {ui_status} · submit-error", highlight=err)
    after = q.count()
    pend = q.telemetry()
    q.verdict("TC-G6-3 · P 180 + n 21 = 201", [
        ("API: HTTP 429", r.status == 429, f"{r.status} {r.text[:160]}"),
        ("API: Retry-After = 60", r.header("Retry-After") == "60", r.header("Retry-After")),
        ("UI: HTTP 429", ui_status == 429, ui_status),
        ("UI: submit-error มีข้อความ", bool(err_text), err_text),
        ("0 แถวใหม่", after == before, f"{before} → {after}"),
        ("telemetry-pending = 180", pend == 180, pend),
    ], {"UI Retry-After": ui_headers.get("retry-after")})


@pytest.mark.tc("TC-G6-2")
def test_g6_2_p_plus_n_200_accepted(q: Q):
    _STATE.pop("g6_p200", None)
    _build_p180(q)
    r = q.submit_api("staff1", q.files(_names("a8_f8_s8_p", 181, 200, width=3)))
    q.hold_pause()  # คง PAUSE ไว้ให้ G6-4 → G6-6 → G6-7 → G6-9 → G6-5 → G6-8
    pend = q.telemetry(expect_pending=200)
    if r.status == 201 and pend == 200:
        _STATE["g6_p200"] = True
    q.verdict("TC-G6-2 · P 180 + n 20 = 200", [
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("telemetry-pending = 200", pend == 200, pend),
    ])


@pytest.mark.tc("TC-G6-4")
def test_g6_4_other_unit_gets_429_when_p_200(q: Q):
    _ensure_p200(q, "TC-G6-4")
    _g6_reject_api(q, "TC-G6-4 · staff2 (U2)", "staff2", ["a8_f8_s8_z201.jpg"], "60")


@pytest.mark.tc("TC-G6-6")
def test_g6_6_p_plus_n_208_retry_60(q: Q):
    _ensure_p200(q, "TC-G6-6")
    _g6_reject_api(q, "TC-G6-6", "staff1", _names("a8_f8_s8_e", 1, 8), "60")


@pytest.mark.tc("TC-G6-7")
def test_g6_7_p_plus_n_209_retry_120(q: Q):
    _ensure_p200(q, "TC-G6-7")
    _g6_reject_api(q, "TC-G6-7", "staff1", _names("a8_f8_s8_e", 1, 9), "120")


@pytest.mark.tc("TC-G6-9")
def test_g6_9_retry_after_at_216_and_217(q: Q):
    _ensure_p200(q, "TC-G6-9")
    before = q.count()
    r16 = q.submit_api("staff1", q.files(_names("a8_f8_s8_e", 1, 16)))
    r17 = q.submit_api("staff1", q.files(_names("a8_f8_s8_e", 1, 17)))
    after = q.count()
    q.verdict("TC-G6-9 · P 200 + n 16 / n 17", [
        ("n 16: HTTP 429", r16.status == 429, r16.status),
        ("n 16: Retry-After = 120", r16.header("Retry-After") == "120", r16.header("Retry-After")),
        ("n 17: HTTP 429", r17.status == 429, r17.status),
        ("n 17: Retry-After = 180", r17.header("Retry-After") == "180", r17.header("Retry-After")),
        ("0 แถวใหม่", after == before, f"{before} → {after}"),
    ])


@pytest.mark.tc("TC-G6-5")
def test_g6_5_urgent_not_counted_not_429(q: Q):
    _ensure_p200(q, "TC-G6-5")
    names = [f"a8_f8_s8_uq{i}.jpg" for i in range(1, 6)]
    r = q.submit_api("staff1", q.files(names), urgent=True)
    q.login("staff1")
    q.goto("/results", label="staff1 เปิด /results หาแถว uq1…uq5")
    uq = q.page.locator(f'{ROW}[data-item^="a8_f8_s8_uq"]')
    expect(uq).to_have_count(5, timeout=15_000)
    urg = uq.evaluate_all("els => els.map(e => e.dataset.urgent)")
    q.snap(q.page, "5 แถวด่วน", highlight=uq)
    pend = q.telemetry(expect_pending=200)
    q.verdict("TC-G6-5 · ชุดด่วนไม่นับและไม่ถูก 429", [
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("5 แถว data-urgent = true", urg == ["true"] * 5, urg),
        ("telemetry-pending ยัง = 200", pend == 200, pend),
    ])


@pytest.mark.tc("TC-G6-8")
def test_g6_8_capacity_returns_after_done(q: Q):
    _ensure_p200(q, "TC-G6-8")
    q.api.resume()
    _STATE["paused_held"] = False
    _STATE.pop("g6_p200", None)
    q.wait_final(q.count(), timeout=_final_timeout(220))
    pend = q.telemetry(expect_pending=0, label="admin1 /telemetry หลังงานเสร็จ")
    before = q.count()
    r = q.submit_api("staff1", q.files(_names("a8_f8_s8_w", 1, 30)))
    after = q.count()
    q.verdict("TC-G6-8 · เพดานคืนค่าเมื่องานเสร็จ", [
        ("telemetry-pending = 0 ก่อนส่ง", pend == 0, pend),
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("30 แถวใหม่", after - before == 30, f"{before} → {after}"),
    ])


# ====================================================================== 2.5 TEL-1 · RES-2
@pytest.mark.tc("TC-TEL-1")
def test_tel_1_pending_counts_normal_both_units(q: Q):
    q.api.reset()
    q.api.pause()
    q.login("staff1")
    for names, urgent in ((_names("a8_f8_s8_t", 1, 7), False), ([f"a8_f8_s8_tu{i}.jpg" for i in (1, 2, 3)], True)):
        status, _ = q.ui_submit(q.files(names), urgent)
        assert status == 201, f"staff1 ส่ง {len(names)} รูป (urgent={urgent}) ได้ {status}"
        q.page.wait_for_url(re.compile(r"/results"), timeout=15_000)
    p2 = q.new_page()
    q.login("staff2", page=p2)
    status, _ = q.ui_submit(q.files(_names("a8_f8_s8_t", 8, 11)), False, page=p2)
    assert status == 201, f"staff2 ส่ง 4 รูปได้ {status}"
    pend_before = q.telemetry(expect_pending=11, label="ก่อน RESUME")
    ups_before = q.upstreams()
    q.api.resume()
    q.wait_final(14)
    pend_after = q.telemetry(expect_pending=0, label="หลัง WAIT-FINAL (reload)")
    ups_after = q.upstreams()
    total_after = sum(int(u["count"] or 0) for u in ups_after)
    q.verdict("TC-TEL-1 · telemetry-pending และ upstream-row", [
        ("ก่อน RESUME telemetry-pending = 11", pend_before == 11, pend_before),
        ("upstream-row 2 แถว", len(ups_before) == 2, len(ups_before)),
        ("data-upstream ไม่ว่าง", all(u["upstream"] for u in ups_before), [u["upstream"] for u in ups_before]),
        ("data-state ∈ {up, down}", all(u["state"] in ("up", "down") for u in ups_before),
         [u["state"] for u in ups_before]),
        ("data-count = 0 ก่อน RESUME", all(str(u["count"]) == "0" for u in ups_before),
         [u["count"] for u in ups_before]),
        ("หลังจบ telemetry-pending = 0", pend_after == 0, pend_after),
        ("ผลรวม data-count = 14", total_after == 14, ups_after),
    ])


@pytest.mark.tc("TC-RES-2")
def test_res_2_results_300_rows_single_page_under_3s(q: Q):
    q.api.reset()
    names = _names("a8_f8_s8_r", 1, 300, width=3)
    for b in range(10):
        q.submit_ok("staff1", q.files(names[b * 30:(b + 1) * 30]))
        if b in (4, 9):  # WAIT-FINAL ทุก 5 ชุด ให้ P ≤ 200
            q.wait_final((b + 1) * 30)
    q.login("staff1")
    page = q.page
    t0 = time.monotonic()
    page.goto(f"{q.api.base_url}/results", wait_until="domcontentloaded")
    expect(page.locator(ROW)).to_have_count(300, timeout=10_000)
    elapsed_ms = (time.monotonic() - t0) * 1000
    nav_ms = page.evaluate("() => { const n = performance.getEntriesByType('navigation')[0];"
                           " return n ? Math.round(n.domContentLoadedEventEnd) : null; }")
    first = page.locator(ROW).first.get_attribute("data-item")
    last = page.locator(ROW).last.get_attribute("data-item")
    pager = page.get_by_text(re.compile(r"หน้าถัดไป|หน้าก่อน|next page|previous page", re.I)).count()
    q.snap(page, f"300 แถวใน {elapsed_ms:.0f} ms · บน {first}", highlight=page.locator(ROW).first)
    page.locator(ROW).last.scroll_into_view_if_needed()
    q.snap(page, f"แถวล่างสุด {last}", highlight=page.locator(ROW).last)
    q.note(f"/results 300 แถว: {elapsed_ms:.0f} ms (wall clock) · navigation DCL {nav_ms} ms")
    _assert_checks([
        ("result-row = 300 ในหน้าเดียว", page.locator(ROW).count() == 300, page.locator(ROW).count()),
        ("ไม่มีตัวแบ่งหน้า", pager == 0, pager),
        ("แถวบนสุด = a8_f8_s8_r300.jpg", first == "a8_f8_s8_r300.jpg", first),
        ("แถวล่างสุด = a8_f8_s8_r001.jpg", last == "a8_f8_s8_r001.jpg", last),
        ("โหลดเสร็จ ≤ 3,000 ms (NFR-10)", elapsed_ms <= 3000, round(elapsed_ms)),
    ])


# ====================================================================== 2.6 NGINX · least_conn · Failover · log hw · key
LB_NAMES = _names("a8_f8_s8_lb", 1, 30)


def _lb1_scene(q: Q) -> tuple[int | None, list[dict]]:
    """RESET → staff1 SUBMIT-API 30 รูป (lb01…lb30) → WAIT-FINAL · คืน (offset ล็อกก่อนส่ง, แถว)"""
    q.api.reset()
    offset = log_offset()
    q.submit_ok("staff1", q.files(LB_NAMES))
    rows = q.wait_final(30)
    _STATE["lb1"] = {"offset": offset}
    return offset, rows


def _by_port(ups: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for u in ups:
        port = u["upstream"].rsplit(":", 1)[-1]
        out[port] = out.get(port, 0) + int(u["count"] or 0)
    return out


@pytest.mark.tc("TC-LB-1")
def test_lb_1_least_conn_spreads_two_upstreams_v15(q: Q):
    offset, rows = _lb1_scene(q)
    q.telemetry(label="admin1 /telemetry หลัง 30 รายการ")
    ups = q.upstreams()
    q.snap(q.admin_page(), "upstream-row", highlight=q.admin_page().get_by_test_id("upstream-row"))
    counts = [int(u["count"] or 0) for u in ups]
    checks: list[tuple[str, bool, Any]] = [
        ("30 รายการได้สถานะสุดท้ายครบ", len(rows) == 30 and all(r["status"] in FINAL for r in rows), len(rows)),
        ("upstream-row 2 แถว", len(ups) == 2, ups),
        ("data-count > 0 ทั้งคู่", len(counts) == 2 and all(c > 0 for c in counts), counts),
        ("ผลรวม data-count = 30", sum(counts) == 30, sum(counts)),
    ]
    lines = [ln.split("|") for ln in log_lines_since(offset)]
    addrs = {a.strip() for f in lines if len(f) >= 8 and f[7] == "/v1/count" for a in f[2].split(",") if a.strip()}
    checks.append(("ล็อกมี upstream_addr ต่างกัน ≥ 2 ค่า", len(addrs) >= 2, sorted(addrs)))
    q.verdict("TC-LB-1 · least_conn (ฉาก V15)", checks, {"บรรทัดล็อกใหม่": len(lines), "ล็อก": str(NGINX_LOG)})


@pytest.mark.tc("TC-LB-4")
def test_lb_4_nginx_hw_log_format_and_request_id(q: Q):
    # ต่อจาก TC-LB-1: ใช้ offset ล็อกและแถวเดิม · ถ้ารันแยก ให้สร้างฉาก LB-1 ใหม่
    current = {r["filename"] for r in q.rows()}
    if "lb1" not in _STATE or current != set(LB_NAMES):
        q.note("ไม่ได้รันต่อจาก TC-LB-1 จึงสร้างฉาก 30 รายการใหม่")
        _lb1_scene(q)
    offset = _STATE["lb1"]["offset"]
    q.login("staff1")
    q.goto("/results", label="staff1 อ่าน data-request-id 3 แถวแรก")
    q.ui_wait_rows(30)
    top3 = q.page.locator(ROW).evaluate_all("els => els.slice(0, 3).map(e => e.dataset.requestId || '')")
    q.snap(q.page, "data-request-id 3 แถวแรก", highlight=q.page.locator(f"{ROW}:nth-child(-n+3)"))
    raw = log_lines_since(offset)
    count_lines = [ln for ln in raw if len(ln.split("|")) >= 8 and ln.split("|")[7] == "/v1/count"]
    bad: list[str] = []
    for ln in count_lines:
        f = ln.split("|")
        ok = (len(f) == 9 and re.fullmatch(r"[0-9a-f]{32}", f[0]) is not None
              and re.fullmatch(r"\d+\.\d+", f[1]) is not None and f[2] != ""
              and re.fullmatch(r"\d{3}", f[5]) is not None and f[6] == "POST" and f[7] == "/v1/count"
              and f[8] == STUDENT_TAG)
        if not ok:
            bad.append(ln[:200])
    ids_in_log = {ln.split("|")[0] for ln in count_lines}
    missing = [rid for rid in top3 if rid not in ids_in_log]
    q.verdict("TC-LB-4 · ล็อก NGINX รูปแบบ hw", [
        ("มีบรรทัด /v1/count ใหม่", len(count_lines) > 0, len(count_lines)),
        ("ทุกบรรทัด 9 ช่องตามลำดับ hw · request_id 32 hex · ปิดท้าย tag", not bad, bad[:3] or "ครบ"),
        ("data-request-id 3 แถวแรกไม่ว่าง", len(top3) == 3 and all(top3), top3),
        ("พบ data-request-id ทั้ง 3 ในล็อก", not missing and len(top3) == 3, missing or top3),
    ], {"ตัวอย่างบรรทัด": count_lines[:2]})


@pytest.mark.tc("TC-LB-2")
def test_lb_2_failover_when_mock_ai_1_stopped_v16(q: Q):
    q.api.reset()
    r = compose("stop", "mock-ai-1")
    if r.returncode != 0:
        pytest.skip(f"BLOCKED: docker compose stop mock-ai-1 ไม่สำเร็จ: {_err(r)}")
    t_stop = time.monotonic()
    try:
        q.page.wait_for_timeout(10_000)  # ตามแผน: รอ 10 วินาทีหลังหยุด
        names = _names("a8_f8_s8_fo", 1, 20)
        q.submit_ok("staff1", q.files(names))
        q.telemetry(label="admin1 /telemetry หลังหยุด mock-ai-1")
        row1 = q.admin_page().locator('[data-testid="upstream-row"][data-upstream$=":8201"]')
        budget_ms = max(1_000, (35 - (time.monotonic() - t_stop)) * 1000)
        down_ok, down_at = True, None
        try:
            expect(row1).to_have_attribute("data-state", "down", timeout=budget_ms)
            down_at = time.monotonic() - t_stop
        except AssertionError:
            down_ok = False
        q.snap(q.admin_page(), "แถว mock-ai-1 (:8201)", highlight=q.admin_page().get_by_test_id("upstream-row"))
        ups = q.upstreams()
        rows = q.wait_final(20)
        statuses = {r["filename"]: r["status"] for r in rows}
        q.verdict("TC-LB-2 · Failover (ฉาก V16)", [
            ("20 / 20 ได้สถานะสุดท้าย", len(rows) == 20 and all(s in FINAL for s in statuses.values()), len(rows)),
            ("ไม่มี ERROR", "ERROR" not in statuses.values(), [n for n, s in statuses.items() if s == "ERROR"]),
            ("ทั้ง 20 = OK", all(s == "OK" for s in statuses.values()), sorted(set(statuses.values()))),
            ("แถว mock-ai-1 data-state = down ภายใน 35 วิหลังหยุด", down_ok,
             f"{down_at:.1f} วิ" if down_at is not None else "ไม่เห็น down ในเวลา"),
        ], {"upstream-row": ups})
    finally:
        rs = compose("start", "mock-ai-1")  # teardown ตามแผน: เปิดคืนเสมอแม้ล้ม
        if rs.returncode != 0:
            q.note(f"start mock-ai-1 คืนไม่สำเร็จ: {_err(rs)}")


@pytest.mark.tc("TC-LB-3")
def test_lb_3_mock_ai_1_back_gets_work(q: Q):
    r = compose("start", "mock-ai-1")
    if r.returncode != 0:
        pytest.skip(f"BLOCKED: docker compose start mock-ai-1 ไม่สำเร็จ: {_err(r)}")
    q.page.wait_for_timeout(15_000)  # ตามแผน: รอ 15 วินาที (เกิน fail_timeout=10s)
    q.telemetry(label="admin1 /telemetry ก่อนส่ง")
    before = _by_port(q.upstreams())
    total_before = q.count()
    names = _names("a8_f8_s8_fb", 1, 20)
    q.submit_ok("staff1", q.files(names))
    rows = q.wait_final(total_before + 20)
    q.telemetry(label="admin1 /telemetry หลัง 20 รายการ")
    after = _by_port(q.upstreams())
    st = {r["filename"]: r["status"] for r in rows if r["filename"] in names}
    q.verdict("TC-LB-3 · mock-ai-1 กลับมาแล้วได้งาน", [
        ("data-count ของ :8101 (mock-ai-0) เพิ่มขึ้น", after.get("8101", 0) > before.get("8101", 0),
         f"{before.get('8101', 0)} → {after.get('8101', 0)}"),
        ("data-count ของ :8201 (mock-ai-1) เพิ่มขึ้น", after.get("8201", 0) > before.get("8201", 0),
         f"{before.get('8201', 0)} → {after.get('8201', 0)}"),
        ("20 / 20 OK", len(st) == 20 and all(s == "OK" for s in st.values()), sorted(set(st.values()))),
    ])


_NODE_CALL_NGINX = r"""
const buf = require('fs').readFileSync(0);
const auth = process.env.CC_AUTH || '';
const fd = new FormData();
fd.append('file', new Blob([buf], { type: 'image/jpeg' }), 'a8_f8_s8.jpg');
const headers = auth ? { Authorization: auth } : {};
fetch('http://nginx:8080/v1/count', { method: 'POST', headers, body: fd })
  .then(r => console.log(JSON.stringify({ status: r.status, requestId: r.headers.get('x-request-id') })))
  .catch(e => { console.log(JSON.stringify({ error: String(e) })); process.exit(3); });
"""


def _call_nginx_in_network(q: Q, auth: str | None) -> dict:
    """เรียก http://nginx:8080/v1/count จากในเครือข่าย compose (service web มี node) · ส่ง JPEG จริงทาง stdin"""
    img = q.make_image("a8_f8_s8.jpg").read_bytes()
    args = ["exec", "-T"] + (["-e", f"CC_AUTH={auth}"] if auth else []) + ["web", "node", "-e", _NODE_CALL_NGINX]
    r = compose(*args, input_bytes=img, timeout=60)
    lines = [ln for ln in _out(r).splitlines() if ln.strip().startswith("{")]
    if r.returncode != 0 or not lines:
        pytest.skip(f"BLOCKED: เรียก nginx จากในเครือข่าย compose ไม่ได้: {_err(r)}")
    return json.loads(lines[-1])


@pytest.mark.tc("TC-KEY-1")
def test_key_1_nginx_without_authorization_401(q: Q):
    res = _call_nginx_in_network(q, None)
    q.verdict("TC-KEY-1 · POST http://nginx:8080/v1/count ไม่มี Authorization", [
        ("HTTP 401", res.get("status") == 401, res),
    ], {"คำสั่ง": "docker compose exec -T web node -e fetch(...)", "ไฟล์": "a8_f8_s8.jpg"})


@pytest.mark.tc("TC-KEY-2")
def test_key_2_nginx_wrong_key_401(q: Q):
    res = _call_nginx_in_network(q, "Bearer wrong")
    q.verdict("TC-KEY-2 · POST http://nginx:8080/v1/count + Authorization: Bearer wrong", [
        ("HTTP 401", res.get("status") == 401, res),
    ], {"คำสั่ง": "docker compose exec -T -e CC_AUTH='Bearer wrong' web node -e fetch(...)", "ไฟล์": "a8_f8_s8.jpg"})
