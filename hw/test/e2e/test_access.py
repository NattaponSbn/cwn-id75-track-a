"""test_access.py · การเข้าระบบ บทบาท เขต 403 และการแก้ผลพร้อมเหตุผล/ประวัติ (FR-01 · FR-02 · G8 · G12)

ที่มาของ TC: test/TEST-PLAN.md หัวข้อ 2.4 (TC-G8-1…11) และ 2.6 (TC-AUTH-1…3 · TC-G12-1…13 · TC-SYS-1…3)
รวม 30 ข้อ ตรงกับคอลัมน์ "สคริปต์ = test_access.py" ของแผน 1:1
ลำดับการรัน (แผน 1.7): TC-SYS-1 → TC-AUTH-* → TC-SYS-2/3 → TC-G12-1…13 → TC-G8-*
  · TC-SYS-1 ไม่ผ่าน → ข้อที่เหลือในไฟล์นี้ถูกข้ามเป็น BLOCKED (ระบบไม่พร้อม)

หลักการ
- ทดสอบผ่านหน้าเว็บจริงเป็นหลัก (data-testid ตามโจทย์กลาง ข้อกำหนดเว็บ และที่อ่านจาก web/app จริง)
  · login-username · login-password · login-submit · login-error · result-row (data-item · data-unit · data-status
  · data-original-status) · override-open · override-status · override-reason · override-submit · override-error
  · submit-files · submit-send · submit-error · report-row · report-export-csv · telemetry-pending · upstream-row
  · build-stamp
- Test API ใช้เฉพาะ POST /api/test/reset และ /api/test/dispatcher (header X-Test-Key) · การเตรียมรายการ
  (staff1 ส่งรูป) ใช้ POST /api/submit ปกติด้วย cookie ของบัญชีนั้น · รหัส HTTP ของ API ที่แผนกำหนดยิงตรงด้วย cookie
  ของบัญชีที่ล็อกอินผ่านหน้าเว็บ (หรือ /api/auth/login เมื่อแผนเป็นระดับ API)
- รอด้วย expect (auto-wait) และ poll GET /api/results (WAIT-FINAL) ไม่ใช้ sleep ยาว
- ประวัติการแก้ผล (FR-10) ไม่มีหน้าเว็บ → ตรวจตาราง overrides ด้วย psql ผ่าน docker compose (แผน DB(ตาราง))
  ถ้าเรียกไม่ได้: ส่วนหน้าเว็บ/API ยังตรวจครบ แล้วจบเป็น BLOCKED พร้อมเหตุผล (แผน หัวข้อ 6 ความเสี่ยง 3)

ตัวแปรแวดล้อมเพิ่มเติม (นอกเหนือจาก conftest.py)
  CC_COMPOSE_FILE  docker-compose.yml ของระบบที่ทดสอบ (ค่าเริ่ม /workspace/plans/coolercheck/app/docker-compose.yml)
  CC_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose")
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import expect

# ---------------------------------------------------------------- ค่าคงที่
STUDENT_TAG = "hw-75a-btmz8o"
AI_MODE = "mock"
BKK = ZoneInfo("Asia/Bangkok")
PASSWORD = os.environ.get("CC_PASSWORD", "Hw-test-pass")
COMPOSE_FILE = os.environ.get("CC_COMPOSE_FILE") or "/workspace/plans/coolercheck/app/docker-compose.yml"
COMPOSE_BASE = (os.environ.get("CC_COMPOSE") or "docker compose").split()

FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
PENDING = {"QUEUED", "PROCESSING"}
ROW = '[data-testid="result-row"]'
UI_TIMEOUT = 15_000            # ms · รอค่าบนหน้า (ตาราง /results รีเฟรชทุก 2 วิ)
WAIT_FINAL_S = 60              # WAIT-FINAL ≤ 60 วินาทีต่อ ≤ 30 รายการ (แผน 1.2)
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
ISO_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")

WARN_FILE = "a7_f6_s6.jpg"            # T = 19 → WARN (R1) · ไฟล์ตั้งต้นของ TC-G8-*
POISON_FILE = "a8_f8_s8_poison.jpg"   # ลองครบ 3 ครั้ง → ERROR (G5)

# ---------------------------------------------------------------- สถานะ TC-SYS-1 (ประตูของทั้งไฟล์)
_SYS = {"ok": None}  # None = ยังไม่ได้รัน · True/False = ผลของ TC-SYS-1


@pytest.fixture(autouse=True)
def _gate_on_sys1(request: pytest.FixtureRequest):
    """แผน 1.7: TC-SYS-1 ไม่ผ่าน = หยุดรันชุดนี้ (ระบบไม่พร้อม) → ข้อถัดไปเป็น BLOCKED"""
    if request.node.name != "test_sys_1_health" and _SYS["ok"] is False:
        pytest.skip("BLOCKED: TC-SYS-1 (/api/health) ไม่ผ่าน ระบบไม่พร้อม")
    yield


# ---------------------------------------------------------------- ตัวช่วย: บัญชี · API · รอผล
def _login_cookie(api, user: str, password: str = PASSWORD) -> str:
    cookie, r = api.login(user, password)
    assert cookie, f"ล็อกอิน {user} ผ่าน /api/auth/login ไม่ได้: HTTP {r.status} {r.text[:200]}"
    return cookie


def _page_cookie(page) -> str | None:
    """cookie cc_session ของ context หน้าเว็บ (session เดียวกับที่ล็อกอินผ่าน UI) → 'cc_session=...'"""
    for c in page.context.cookies():
        if c["name"] == "cc_session" and c["value"]:
            return f"cc_session={c['value']}"
    return None


def _rows_of(resp) -> list[dict]:
    body = resp.json()
    rows = body.get("rows") if isinstance(body, dict) else body
    assert isinstance(rows, list), f"GET /api/results ไม่ได้รายการแถว: {resp.text[:200]}"
    return rows


def _poll(fn: Callable[[], Any], timeout: float, interval: float = 1.0, message: str = "") -> Any:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"รอเกิน {timeout:.0f} วินาที: {message} (ค่าสุดท้าย {last!r})"[:600])


def _wait_final(api, files: list[str], timeout: float = WAIT_FINAL_S) -> dict[str, dict]:
    """WAIT-FINAL: poll GET /api/results (cookie reviewer1) ทุก 1 วินาทีจนทุกไฟล์มีสถานะสุดท้ายและไม่มี QUEUED/PROCESSING"""
    cookie = _login_cookie(api, "reviewer1")
    state: dict[str, Any] = {}

    def check():
        r = api.get("/api/results", cookie=cookie)
        if r.status != 200:
            state["last"] = f"HTTP {r.status}"
            return None
        rows = _rows_of(r)
        by_file = {x.get("filename"): x for x in rows}
        state["last"] = {f: by_file.get(f, {}).get("status") for f in files}
        if any(x.get("status") in PENDING for x in rows):
            return None
        if all(f in by_file and by_file[f].get("status") in FINAL for f in files):
            return by_file
        return None

    try:
        return _poll(check, timeout, 1.0, f"WAIT-FINAL {files}")
    except AssertionError as e:
        raise AssertionError(f"{e} · สถานะล่าสุด {state.get('last')}") from None


def _count_rows(api) -> int:
    """COUNT-ROWS: จำนวนแถวจาก GET /api/results ด้วย reviewer1"""
    r = api.get("/api/results", cookie=_login_cookie(api, "reviewer1"))
    assert r.status == 200, f"COUNT-ROWS: GET /api/results (reviewer1) ได้ {r.status}"
    return len(_rows_of(r))


def _submit_as(api, make_image, user: str, files: list[str], urgent: bool = False) -> None:
    """เตรียมรายการ: user ส่งไฟล์ผ่าน POST /api/submit (SUBMIT-API) → ต้องได้ 201"""
    r = api.submit(_login_cookie(api, user), [make_image(f) for f in files], urgent=urgent)
    assert r.status == 201, f"เตรียมข้อมูล: {user} ส่ง {files} ได้ {r.status} (ต้อง 201): {r.text[:200]}"


def _prepare_final(api, make_image, files_by_user: dict[str, list[str]]) -> dict[str, dict]:
    """RESET → แต่ละบัญชีส่งไฟล์ → WAIT-FINAL · คืน {ไฟล์: แถวจาก /api/results}"""
    api.reset()
    for user, files in files_by_user.items():
        _submit_as(api, make_image, user, files)
    return _wait_final(api, [f for fs in files_by_user.values() for f in fs])


def _prepare_warn(api, make_image) -> dict:
    """เงื่อนไขของ TC-G8-*: RESET · staff1 ส่ง a7_f6_s6.jpg → WAIT-FINAL → ต้องเป็น WARN · คืนแถว (มี id)"""
    row = _prepare_final(api, make_image, {"staff1": [WARN_FILE]})[WARN_FILE]
    assert row.get("status") == "WARN", f"เตรียมข้อมูล: {WARN_FILE} ได้ {row.get('status')} (ต้อง WARN) · ทดสอบ G8 ต่อไม่ได้"
    assert UUID_RE.match(str(row.get("id", ""))), f"itemId จาก /api/results ไม่ใช่ uuid: {row.get('id')!r}"
    return row


def _api_status(api, item_id: str) -> str | None:
    r = api.get("/api/results", cookie=_login_cookie(api, "reviewer1"))
    for x in _rows_of(r):
        if x.get("id") == item_id:
            return x.get("status")
    return None


def _bkk_today() -> str:
    return datetime.now(BKK).date().isoformat()


# ---------------------------------------------------------------- ตัวช่วย: หน้าเว็บ
def _path(page) -> str:
    return urlparse(page.url).path


def _expect_denied(page, resp, where: str) -> str:
    """กติกาโจทย์กลาง: ผู้ไม่มีสิทธิ์ต้องถูกพากลับ /login หรือได้รหัส HTTP 403 · คืนว่าเป็นแบบไหน"""
    status = resp.status if resp is not None else None
    if _path(page) == "/login":
        return "พากลับ /login"
    assert status == 403, (f"{where}: เปิดได้ HTTP {status} ที่ {page.url} "
                           f"(ต้องถูกพากลับ /login หรือได้รหัส 403)")
    return "HTTP 403"


def _row(page, filename: str):
    return page.locator(f'{ROW}[data-item="{filename}"]')


def _override_ui(page, snap, filename: str, status: str, reason: str) -> None:
    """ROW → override-open → override-status → override-reason → override-submit"""
    row = _row(page, filename)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    btn = row.get_by_test_id("override-open")
    expect(btn).to_be_visible(timeout=UI_TIMEOUT)
    snap(page, f"แถว {filename} · กด override-open", highlight=row)
    btn.click()
    page.get_by_test_id("override-status").select_option(status)
    page.get_by_test_id("override-reason").fill(reason)
    snap(page, f"สถานะ {status} · เหตุผล {len(reason.strip())} ตัว (ดิบ {len(reason)})",
         highlight=page.get_by_test_id("override-reason"))
    page.get_by_test_id("override-submit").click()


def _expect_override_accepted(page, snap) -> None:
    expect(page.get_by_test_id("override-submit")).to_be_hidden(timeout=UI_TIMEOUT)  # กล่องปิด = บันทึกสำเร็จ
    expect(page.get_by_test_id("override-error")).to_have_count(0)
    snap(page, "บันทึกการแก้ผลแล้ว")


def _reload_results(page, snap, filename: str):
    page.reload(wait_until="domcontentloaded")
    row = _row(page, filename)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    snap(page, f"reload /results · แถว {filename}", highlight=row)
    return row


def _card(evidence_card, page, title: str, data: list[tuple[str, Any]], checks: list[tuple[str, bool]]) -> None:
    """การ์ดหลักฐาน (ข้อระดับ API) แล้ว assert ทุกข้อ · การ์ดแสดง PASS/FAIL ตามผลจริง"""
    ok = all(c for _, c in checks)
    rows = list(data) + [("ผลตรวจ", "\n".join(f"{'✔' if c else '✘'} {label}" for label, c in checks))]
    evidence_card(page, title, rows, "PASS" if ok else "FAIL")
    bad = [label for label, c in checks if not c]
    assert not bad, f"{title}: ไม่ผ่าน → {bad}"


# ---------------------------------------------------------------- ตัวช่วย: DB(ตาราง) ผ่าน psql
class DbUnavailable(RuntimeError):
    pass


def _db(sql: str) -> list[list[str]]:
    """DB(ตาราง) ตามแผน 1.4: docker compose -f $CC_COMPOSE_FILE exec -T db psql -U coolercheck -d coolercheck -tAc <SQL>"""
    if not shutil.which(COMPOSE_BASE[0]):
        raise DbUnavailable(f"ไม่มีคำสั่ง {COMPOSE_BASE[0]}")
    if not Path(COMPOSE_FILE).is_file():
        raise DbUnavailable(f"ไม่พบ {COMPOSE_FILE} (ตั้ง CC_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", COMPOSE_FILE, "exec", "-T", "db",
           "psql", "-U", "coolercheck", "-d", "coolercheck", "-tAc", sql]
    try:
        r = subprocess.run(cmd, cwd=str(Path(COMPOSE_FILE).parent), capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise DbUnavailable("psql เกิน 60 วินาที") from None
    if r.returncode != 0:
        msg = ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]
        raise DbUnavailable(f"เรียก psql ใน service db ไม่ได้: {msg}")
    return [line.split("|") for line in r.stdout.decode("utf-8", "replace").splitlines() if line.strip()]


def _overrides_count() -> int:
    return int(_db("SELECT count(*) FROM overrides")[0][0])


def _overrides_of(item_id: str) -> list[dict]:
    assert UUID_RE.match(item_id), item_id
    rows = _db("SELECT o.from_status, o.to_status, u.username, (o.created_at IS NOT NULL), o.reason "
               "FROM overrides o JOIN users u ON u.id = o.user_id "
               f"WHERE o.item_id = '{item_id}' ORDER BY o.created_at, o.id")
    return [{"from": r[0], "to": r[1], "user": r[2], "has_time": r[3] == "t", "reason": "|".join(r[4:])}
            for r in rows]


def _db_checks(note, fn: Callable[[], None]) -> None:
    """ตรวจส่วน DB · ถ้าเรียก DB ไม่ได้ → BLOCKED (ส่วนหน้าเว็บ/API ที่อยู่ก่อนหน้าผ่านแล้ว)"""
    try:
        fn()
    except DbUnavailable as e:
        note(f"ส่วนหน้าเว็บ/API ผ่าน · ส่วน DB ตรวจไม่ได้: {e}")
        pytest.skip(f"BLOCKED (ส่วน DB overrides): {e}")


# ================================================================ TC-SYS-1
@pytest.mark.tc("TC-SYS-1")
def test_sys_1_health(api, page, evidence_card):
    """GET /api/health → 200 · {"status":"ok"}"""
    _SYS["ok"] = False
    r = api.health()
    try:
        body = r.json()
    except Exception:
        body = None
    checks = [("HTTP 200", r.status == 200),
              ('body {"status":"ok"}', isinstance(body, dict) and body.get("status") == "ok")]
    _SYS["ok"] = all(c for _, c in checks)
    _card(evidence_card, page, "TC-SYS-1 · GET /api/health",
          [("คำขอ", "GET /api/health (ไม่ล็อกอิน)"), ("HTTP", r.status), ("body", r.text[:300])], checks)


# ================================================================ TC-AUTH-1…3
@pytest.mark.tc("TC-AUTH-1")
def test_auth_1_login_all_accounts(page, login, logout, snap, note):
    """LOGIN-UI ทีละบัญชี → ออกจาก /login ได้ · ไม่มี login-error · มี cookie cc_session → logout"""
    for user in ("staff1", "staff2", "reviewer1", "admin1"):
        login(user)
        assert _path(page) != "/login", f"{user}: ยังอยู่ที่ /login"
        expect(page.get_by_test_id("login-error")).to_have_count(0)
        assert _page_cookie(page), f"{user}: ไม่มี cookie cc_session หลังล็อกอิน"
        note(f"{user} → {_path(page)}")
        logout()
        assert _page_cookie(page) is None


@pytest.mark.tc("TC-AUTH-2")
def test_auth_2_wrong_password(page, api, login, snap):
    """LOGIN-UI(staff1, wrong-pass) → ยังอยู่ /login · login-error · ไม่มี cookie · API 401"""
    login("staff1", password="wrong-pass", expect_ok=False)
    expect(page.get_by_test_id("login-error")).to_be_visible()
    assert _path(page) == "/login", f"รหัสผิดแต่ไปที่ {page.url}"
    assert _page_cookie(page) is None, "รหัสผิดแต่ได้ cookie cc_session"
    cookie, r = api.login("staff1", "wrong-pass")
    snap(page, f"POST /api/auth/login (wrong-pass) → HTTP {r.status}", highlight=page.get_by_test_id("login-error"))
    assert r.status == 401, f"POST /api/auth/login รหัสผิดได้ {r.status} (ต้อง 401)"
    assert cookie is None, "API รหัสผิดแต่ส่ง cookie cc_session"


@pytest.mark.tc("TC-AUTH-3")
def test_auth_3_cookie_httponly(page, api, login, evidence_card):
    """Set-Cookie: cc_session=… มี HttpOnly · document.cookie อ่าน cc_session ไม่ได้"""
    cookie, r = api.login("staff1")
    sc = [c for c in r.set_cookies if c.strip().startswith("cc_session=")]
    login("staff1")
    doc_cookie = page.evaluate("() => document.cookie")
    ctx_cookie = next((c for c in page.context.cookies() if c["name"] == "cc_session"), None)
    checks = [("POST /api/auth/login → 200", r.status == 200),
              ("มี Set-Cookie cc_session", bool(sc and cookie)),
              ("Set-Cookie มี HttpOnly", bool(sc) and all(re.search(r";\s*HttpOnly\b", c, re.I) for c in sc)),
              ("document.cookie ไม่มี cc_session", "cc_session" not in doc_cookie),
              ("cookie ในเบราว์เซอร์ httpOnly = true", bool(ctx_cookie and ctx_cookie.get("httpOnly")))]
    _card(evidence_card, page, "TC-AUTH-3 · cookie cc_session HttpOnly",
          [("คำขอ", 'POST /api/auth/login {"username":"staff1"}'), ("HTTP", r.status),
           ("Set-Cookie", re.sub(r"(cc_session=)[^;]{6}[^;]*", r"\1******…", "\n".join(sc) or "(ไม่มี)")),
           ("document.cookie (หลัง LOGIN-UI)", doc_cookie or "(ว่าง)"),
           ("context cookie httpOnly", ctx_cookie.get("httpOnly") if ctx_cookie else "(ไม่มี)")], checks)


# ================================================================ TC-SYS-2 · TC-SYS-3
@pytest.mark.tc("TC-SYS-2")
def test_sys_2_build_stamp(new_page, login, goto, snap, note):
    """build-stamp ท้ายทุกหน้า: STUDENT_TAG · mock · commit ไม่ว่าง · เวลา UTC ห่างนาฬิกาเครื่อง ≤ 2 นาที"""
    plan = [("/login", None), ("/submit", "staff1"), ("/results", "staff1"),
            ("/report", "reviewer1"), ("/telemetry", "admin1")]
    for path, user in plan:
        pg = new_page()
        if user:
            login(user, page=pg)
        resp = goto(path, page=pg)
        assert _path(pg) == path, f"{path} ({user or 'ไม่ล็อกอิน'}): ไปอยู่ที่ {pg.url} (HTTP {resp.status if resp else '?'})"
        stamp = pg.get_by_test_id("build-stamp").last
        expect(stamp).to_be_visible(timeout=UI_TIMEOUT)
        text = stamp.inner_text().strip()
        now = datetime.now(timezone.utc)
        snap(pg, f"{path}: build-stamp", highlight=stamp)
        note(f"{path}: {text}")
        where = f"{path} build-stamp '{text}'"
        assert STUDENT_TAG in text, f"{where}: ไม่มี {STUDENT_TAG}"
        tokens = [t.strip() for t in re.split(r"\s*·\s*|\s+\|\s+", text) if t.strip()]
        assert AI_MODE in tokens, f"{where}: ไม่มีโหมด {AI_MODE}"
        m = ISO_UTC_RE.search(text)
        assert m or "UTC" in text, f"{where}: ไม่มีเวลาที่ระบุว่าเป็น UTC (ลงท้าย Z หรือคำว่า UTC)"
        ts_token = m.group(0) if m else next((t for t in tokens if "UTC" in t), "")
        commit = next((t for t in tokens[tokens.index(AI_MODE) + 1:] if t != ts_token and ts_token not in t), "")
        assert commit, f"{where}: รหัส commit ว่าง"
        if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
            note(f"{path}: รหัส commit = '{commit}' (ไม่ใช่ hex)")
        ts_raw = m.group(0) if m else re.sub(r"\s*UTC\s*", "", ts_token).strip()
        try:
            ts = datetime.fromisoformat(ts_raw.replace(" ", "T").replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except ValueError:
            pytest.fail(f"{where}: อ่านเวลา UTC '{ts_raw}' ไม่ได้")
        drift = abs((now - ts).total_seconds())
        assert drift <= 120, f"{where}: เวลาห่างนาฬิกา UTC ของเครื่องทดสอบ {drift:.0f} วินาที (> 120)"


@pytest.mark.tc("TC-SYS-3")
def test_sys_3_test_api_requires_key(api, make_image, page, evidence_card):
    """Test API ไม่มี key / key ผิด → 4xx แถวยังอยู่ · key ถูก → 200 และ COUNT-ROWS = 0"""
    api.reset()
    _submit_as(api, make_image, "staff1", ["a8_f8_s8_sys3.jpg"])
    n0 = _count_rows(api)
    r_nokey = api.post("/api/test/reset", json_body={})
    n1 = _count_rows(api)
    r_wrong = api.post("/api/test/reset", json_body={}, headers={"X-Test-Key": "wrong"})
    n2 = _count_rows(api)
    r_disp = api.post("/api/test/dispatcher", json_body={"paused": True})
    r_ok = api.post("/api/test/reset", json_body={}, headers={"X-Test-Key": api.test_key})
    api.paused = False
    n3 = _count_rows(api)
    checks = [("เตรียมข้อมูล COUNT-ROWS = 1", n0 == 1),
              ("reset ไม่มี key → 4xx", 400 <= r_nokey.status < 500), ("หลังนั้นแถวยังอยู่ 1", n1 == 1),
              ("reset key ผิด → 4xx", 400 <= r_wrong.status < 500), ("หลังนั้นแถวยังอยู่ 1", n2 == 1),
              ("dispatcher ไม่มี key → 4xx", 400 <= r_disp.status < 500),
              ("reset key ถูก → 200", r_ok.status == 200), ("หลัง reset COUNT-ROWS = 0", n3 == 0)]
    _card(evidence_card, page, "TC-SYS-3 · Test API ต้องมี X-Test-Key",
          [("POST /api/test/reset (ไม่มี key)", f"{r_nokey.status} {r_nokey.text[:80]}"),
           ("POST /api/test/reset (X-Test-Key: wrong)", f"{r_wrong.status} {r_wrong.text[:80]}"),
           ("POST /api/test/dispatcher (ไม่มี key)", f"{r_disp.status} {r_disp.text[:80]}"),
           ("POST /api/test/reset (X-Test-Key ถูก)", f"{r_ok.status} {r_ok.text[:80]}"),
           ("COUNT-ROWS ก่อน/ไม่มี key/key ผิด/key ถูก", f"{n0} / {n1} / {n2} / {n3}")], checks)


# ================================================================ TC-G12-1…13
@pytest.mark.tc("TC-G12-1")
def test_g12_1_staff2_cannot_see_u1(api, make_image, new_page, login, goto, snap):
    """staff2: 0 แถว U1 ทั้งหน้าและ API · staff1 เห็นแถวนั้น"""
    f = "a8_f8_s8_g12.jpg"
    _prepare_final(api, make_image, {"staff1": [f]})
    p2 = new_page()
    login("staff2", page=p2)
    with p2.expect_response(lambda r: "/api/results" in r.url, timeout=10_000):
        goto("/results", page=p2)  # รอรอบ polling 1 ครั้ง (ข้อมูลจาก API ฝั่งหน้า ไม่ใช่แค่ SSR)
    expect(p2.locator(f'{ROW}[data-unit="U1"]')).to_have_count(0)
    expect(_row(p2, f)).to_have_count(0)
    snap(p2, "staff2 /results: ไม่มีแถว U1")
    r = api.get("/api/results", cookie=_page_cookie(p2))
    assert r.status == 200, f"staff2 GET /api/results ได้ {r.status}"
    leaked = [x.get("filename") for x in _rows_of(r) if x.get("unit") == "U1" or x.get("filename") == f]
    assert not leaked, f"staff2 เห็นรายการ U1 ผ่าน API: {leaked}"
    p1 = new_page()
    login("staff1", page=p1)
    goto("/results", page=p1)
    row = _row(p1, f)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    expect(row).to_have_attribute("data-unit", "U1")
    snap(p1, "staff1 /results: เห็นแถวของตัวเอง", highlight=row)


@pytest.mark.tc("TC-G12-2")
def test_g12_2_reviewer_sees_all_units(api, make_image, page, login, goto, snap):
    """reviewer1 เห็นทั้งแถว U1 และ U2 · มี override-open"""
    f1, f2 = "a8_f8_s8_r1.jpg", "a8_f8_s8_r2.jpg"
    _prepare_final(api, make_image, {"staff1": [f1], "staff2": [f2]})
    login("reviewer1")
    goto("/results")
    for f, unit in ((f1, "U1"), (f2, "U2")):
        row = _row(page, f)
        expect(row).to_have_count(1, timeout=UI_TIMEOUT)
        expect(row).to_have_attribute("data-unit", unit)
        expect(row.get_by_test_id("override-open")).to_be_visible()
    snap(page, "reviewer1 /results: เห็น U1 และ U2 พร้อม override-open", highlight=page.locator(ROW))


@pytest.mark.tc("TC-G12-3")
def test_g12_3_admin_cannot_submit(api, make_image, page, login, goto, snap, note, evidence_card):
    """admin1: /submit → /login หรือ 403 · POST /api/submit 403 · 0 แถวใหม่"""
    api.reset()
    login("admin1")
    resp = goto("/submit")
    kind = _expect_denied(page, resp, "admin1 เปิด /submit")
    expect(page.get_by_test_id("submit-send")).to_have_count(0)
    snap(page, f"admin1 /submit → {kind}")
    note(f"หน้า /submit: {kind}")
    r = api.submit(_page_cookie(page) or _login_cookie(api, "admin1"), [make_image("a8_f8_s8_ad.jpg")])
    n = _count_rows(api)
    _card(evidence_card, page, "TC-G12-3 · admin1 POST /api/submit",
          [("หน้า /submit", kind), ("POST /api/submit (a8_f8_s8_ad.jpg)", f"{r.status} {r.text[:120]}"),
           ("COUNT-ROWS", n)],
          [("API ตอบ 403", r.status == 403), ("0 แถวใหม่", n == 0)])


@pytest.mark.tc("TC-G12-4")
def test_g12_4_admin_cannot_override(api, make_image, page, login, goto, snap, note, evidence_card):
    """admin1 POST /api/override เหตุผล 10 ตัว → 403 · ไม่มี override-open · สถานะไม่เปลี่ยน"""
    item = _prepare_warn(api, make_image)
    login("admin1")
    resp = goto("/results")
    n_btn = page.get_by_test_id("override-open").count()
    snap(page, f"admin1 /results (HTTP {resp.status if resp else '?'}) · override-open {n_btn} ปุ่ม")
    r = api.post("/api/override", json_body={"itemId": item["id"], "status": "OK", "reason": "abcdefghij"},
                 cookie=_page_cookie(page) or _login_cookie(api, "admin1"))
    after = _api_status(api, item["id"])
    _card(evidence_card, page, "TC-G12-4 · admin1 POST /api/override",
          [("คำขอ", f'POST /api/override {{"itemId":"{item["id"]}","status":"OK","reason":"abcdefghij"}}'),
           ("HTTP", f"{r.status} {r.text[:120]}"), ("override-open บนหน้า admin1", n_btn),
           ("สถานะหลังคำขอ (reviewer1 API)", after)],
          [("API ตอบ 403", r.status == 403), ("ไม่มี override-open", n_btn == 0), ("สถานะยัง WARN", after == "WARN")])


@pytest.mark.tc("TC-G12-5")
def test_g12_5_staff_cannot_open_telemetry(api, page, login, goto, snap, note):
    """staff1: /telemetry → /login หรือ 403 · ไม่มี telemetry-pending · GET /api/telemetry 403"""
    login("staff1")
    resp = goto("/telemetry")
    kind = _expect_denied(page, resp, "staff1 เปิด /telemetry")
    expect(page.get_by_test_id("telemetry-pending")).to_have_count(0)
    snap(page, f"staff1 /telemetry → {kind}")
    r = api.get("/api/telemetry", cookie=_page_cookie(page) or _login_cookie(api, "staff1"))
    note(f"หน้า: {kind} · GET /api/telemetry → {r.status}")
    assert r.status == 403, f"staff1 GET /api/telemetry ได้ {r.status} (ต้อง 403)"


@pytest.mark.tc("TC-G12-6")
def test_g12_6_staff_cannot_open_report(api, page, login, goto, snap, note):
    """staff1: /report → /login หรือ 403 · ไม่มี report-row · GET /api/report 403"""
    login("staff1")
    resp = goto("/report")
    kind = _expect_denied(page, resp, "staff1 เปิด /report")
    expect(page.get_by_test_id("report-row")).to_have_count(0)
    snap(page, f"staff1 /report → {kind}")
    r = api.get("/api/report", cookie=_page_cookie(page) or _login_cookie(api, "staff1"))
    note(f"หน้า: {kind} · GET /api/report → {r.status}")
    assert r.status == 403, f"staff1 GET /api/report ได้ {r.status} (ต้อง 403)"


@pytest.mark.tc("TC-G12-7")
def test_g12_7_admin_sees_telemetry(api, page, login, goto, snap):
    """RESET · admin1 /telemetry → telemetry-pending = 0 · upstream-row 2 แถว"""
    api.reset()
    login("admin1")
    resp = goto("/telemetry")
    assert _path(page) == "/telemetry" and resp is not None and resp.status == 200, \
        f"admin1 เปิด /telemetry ไม่ได้: {page.url} HTTP {resp.status if resp else '?'}"
    pending = page.get_by_test_id("telemetry-pending")
    expect(pending).to_have_text(re.compile(r"^\s*0\s*$"), timeout=UI_TIMEOUT)
    expect(page.get_by_test_id("upstream-row")).to_have_count(2, timeout=UI_TIMEOUT)
    snap(page, "admin1 /telemetry: pending 0 · upstream-row 2", highlight=page.get_by_test_id("upstream-row"))


@pytest.mark.tc("TC-G12-8")
def test_g12_8_anonymous_redirected(api, page, goto, snap, note):
    """ไม่มี cookie: /results /submit /report /telemetry → /login · GET /api/results 401"""
    page.context.clear_cookies()
    for path in ("/results", "/submit", "/report", "/telemetry"):
        goto(path, label=f"ไม่ล็อกอิน เปิด {path}")
        assert _path(page) == "/login", f"ไม่ล็อกอินเปิด {path} แล้วอยู่ที่ {page.url} (ต้องพากลับ /login)"
        expect(page.get_by_test_id("login-username")).to_be_visible()
    r = api.get("/api/results")
    note(f"GET /api/results (ไม่มี cookie) → {r.status}")
    assert r.status == 401, f"GET /api/results ไม่มี cookie ได้ {r.status} (ต้อง 401)"


@pytest.mark.tc("TC-G12-9")
def test_g12_9_reviewer_cannot_open_telemetry(api, page, login, goto, snap, note):
    """reviewer1: /telemetry → /login หรือ 403 · GET /api/telemetry 403"""
    login("reviewer1")
    resp = goto("/telemetry")
    kind = _expect_denied(page, resp, "reviewer1 เปิด /telemetry")
    expect(page.get_by_test_id("telemetry-pending")).to_have_count(0)
    snap(page, f"reviewer1 /telemetry → {kind}")
    r = api.get("/api/telemetry", cookie=_page_cookie(page) or _login_cookie(api, "reviewer1"))
    note(f"หน้า: {kind} · GET /api/telemetry → {r.status}")
    assert r.status == 403, f"reviewer1 GET /api/telemetry ได้ {r.status} (ต้อง 403)"


@pytest.mark.tc("TC-G12-10")
def test_g12_10_admin_cannot_view_results(api, make_image, page, login, goto, snap, note):
    """RESET · staff1 ส่ง 1 รูป · admin1: /results → /login หรือ 403 · ไม่มี result-row · API 403"""
    api.reset()
    _submit_as(api, make_image, "staff1", ["a8_f8_s8_g12_10.jpg"])
    assert _count_rows(api) == 1
    login("admin1")
    resp = goto("/results")
    expect(page.locator(ROW)).to_have_count(0)
    snap(page, f"admin1 /results (HTTP {resp.status if resp else '?'}) · result-row 0")
    r = api.get("/api/results", cookie=_page_cookie(page) or _login_cookie(api, "admin1"))
    note(f"GET /api/results (admin1) → {r.status}")
    kind = _expect_denied(page, resp, "admin1 เปิด /results")
    note(f"หน้า: {kind}")
    assert r.status == 403, f"admin1 GET /api/results ได้ {r.status} (ต้อง 403)"


@pytest.mark.tc("TC-G12-11")
def test_g12_11_csv_reviewer_only(api, page, evidence_card):
    """staff1 · staff2 · admin1 GET /api/report/csv → 403 ทั้ง 3 บัญชี · ไม่ได้ไฟล์ CSV"""
    data, checks = [], []
    for user in ("staff1", "staff2", "admin1"):
        r = api.get("/api/report/csv", cookie=_login_cookie(api, user))
        ctype = r.header("content-type") or ""
        is_csv = "text/csv" in ctype or "attachment" in (r.header("content-disposition") or "") \
            or r.text.lstrip("﻿").startswith("date,unit")
        data.append((f"{user} GET /api/report/csv", f"{r.status} · {ctype} · {r.text[:80]}"))
        checks += [(f"{user} → 403", r.status == 403), (f"{user} ไม่ได้ไฟล์ CSV", not is_csv)]
    _card(evidence_card, page, "TC-G12-11 · CSV ให้เฉพาะผู้ตรวจทาน", data, checks)


@pytest.mark.tc("TC-G12-12")
def test_g12_12_reviewer_cannot_submit(api, make_image, page, login, goto, snap, note):
    """reviewer1: /submit → /login หรือ 403 หรือไม่มีฟอร์ม (ถ้ามีแล้วส่ง ต้อง submit-error) · API 403 · COUNT-ROWS 0"""
    api.reset()
    f = make_image("a8_f8_s8_rv.jpg")
    login("reviewer1")
    resp = goto("/submit")
    status = resp.status if resp is not None else None
    if _path(page) == "/login" or status == 403:
        kind = "พากลับ /login" if _path(page) == "/login" else "HTTP 403"
        expect(page.get_by_test_id("submit-send")).to_have_count(0)
    elif page.get_by_test_id("submit-send").count() == 0:
        kind = f"HTTP {status} แต่ไม่มีฟอร์มส่งงาน"
    else:
        kind = f"HTTP {status} มีฟอร์ม → ลอง SUBMIT-UI"
        page.get_by_test_id("submit-files").set_input_files(str(f))
        snap(page, "reviewer1 เลือกไฟล์ใน /submit")
        page.get_by_test_id("submit-send").click()
        err = page.get_by_test_id("submit-error")
        expect(err).to_be_visible(timeout=UI_TIMEOUT)
        snap(page, "reviewer1 ส่งงานแล้วได้ submit-error", highlight=err)
    snap(page, f"reviewer1 /submit → {kind}")
    note(f"หน้า /submit: {kind}")
    r = api.submit(_page_cookie(page) or _login_cookie(api, "reviewer1"), [f])
    n = _count_rows(api)
    note(f"POST /api/submit (reviewer1) → {r.status} · COUNT-ROWS {n}")
    assert r.status == 403, f"reviewer1 POST /api/submit ได้ {r.status} (ต้อง 403)"
    assert n == 0, f"reviewer1 ส่งงานแล้วมี {n} แถว (ต้อง 0)"


@pytest.mark.tc("TC-G12-13")
def test_g12_13_admin_cannot_open_report(api, make_image, page, login, goto, snap, note, evidence_card):
    """admin1: /report → /login หรือ 403 · ไม่มี report-row/report-export-csv · API รายงาน 3 คำขอ 403 · ไม่มีตัวเลขรายงาน"""
    _prepare_final(api, make_image, {"staff1": ["a8_f8_s8_g12_13.jpg"]})
    login("admin1")
    resp = goto("/report")
    kind = _expect_denied(page, resp, "admin1 เปิด /report")
    expect(page.get_by_test_id("report-row")).to_have_count(0)
    expect(page.get_by_test_id("report-export-csv")).to_have_count(0)
    snap(page, f"admin1 /report → {kind}")
    cookie = _page_cookie(page) or _login_cookie(api, "admin1")
    data, checks = [("หน้า /report", kind)], []
    for path in ("/api/report", f"/api/report?date={_bkk_today()}", "/api/report/csv"):
        r = api.get(path, cookie=cookie)
        leak = bool(re.search(r"ok_?rate|okRate|\bU1\b|date,unit", r.text, re.I))
        data.append((f"GET {path}", f"{r.status} · {r.text[:100]}"))
        checks += [(f"{path} → 403", r.status == 403), (f"{path} ไม่มีเนื้อหารายงาน", not leak)]
    _card(evidence_card, page, "TC-G12-13 · admin1 เปิดรายงานไม่ได้", data, checks)


# ================================================================ TC-G8-1…11
_TOUCH = " " * 3 + "abcdefghi" + " " * 2  # TC-G8-7: ช่องว่างจริง U+0020 หน้า 3 หลัง 2 (แผน 1.5 · F-6)

G8_REASON_CASES = [
    # (เหตุผล, ความยาวหลังตัดช่องว่างตามแผน, รับหรือไม่)
    pytest.param("abcdefghi", 9, False, id="g8-1-ascii9", marks=pytest.mark.tc("TC-G8-1")),
    pytest.param("abcdefghij", 10, True, id="g8-2-ascii10", marks=pytest.mark.tc("TC-G8-2")),
    pytest.param("abcdefghijk", 11, True, id="g8-3-ascii11", marks=pytest.mark.tc("TC-G8-3")),
    pytest.param("ตู้ว่างมา", 9, False, id="g8-4-thai9", marks=pytest.mark.tc("TC-G8-4")),
    pytest.param("ตู้ว่างมาก", 10, True, id="g8-5-thai10", marks=pytest.mark.tc("TC-G8-5")),
    pytest.param("นับพลาดจริง", 11, True, id="g8-6-thai11", marks=pytest.mark.tc("TC-G8-6")),
    pytest.param(_TOUCH, 9, False, id="g8-7-trim", marks=pytest.mark.tc("TC-G8-7")),
]


@pytest.mark.parametrize("reason, n_chars, accepted", G8_REASON_CASES)
def test_g8_reason_length(api, make_image, page, login, goto, snap, note, reason, n_chars, accepted):
    """เหตุผลแก้ผล WARN → OK: 9 → ปฏิเสธ · 10 · 11 → รับ (นับ code point หลังตัดช่องว่าง)"""
    # ยืนยันข้อมูลทดสอบก่อนกรอก (แผน 1.5)
    assert len(reason.strip()) == n_chars, f"ข้อมูลทดสอบผิด: len(strip) = {len(reason.strip())} ≠ {n_chars}"
    if reason != reason.strip():  # TC-G8-7
        assert len(reason) == 14 and reason[0] == reason[-1] == " ", "ข้อมูล TC-G8-7 ผิดรูป"
    item = _prepare_warn(api, make_image)
    login("reviewer1")
    goto("/results")
    _override_ui(page, snap, WARN_FILE, "OK", reason)
    if accepted:
        _expect_override_accepted(page, snap)
        row = _reload_results(page, snap, WARN_FILE)
        expect(row).to_have_attribute("data-status", "OK")
        expect(row).to_have_attribute("data-original-status", "WARN")

        def db_part():
            hist = _overrides_of(item["id"])
            note(f"overrides: {hist}")
            assert len(hist) == 1, f"overrides ของรายการนี้ {len(hist)} แถว (ต้อง +1 = 1)"
            h = hist[0]
            assert (h["from"], h["to"]) == ("WARN", "OK"), f"ประวัติ {h['from']}→{h['to']} (ต้อง WARN→OK)"
            assert h["user"] == "reviewer1", f"ผู้แก้ {h['user']!r} (ต้อง reviewer1)"
            assert h["has_time"], "เวลาแก้ว่าง"
            assert h["reason"] == reason.strip(), f"เหตุผลที่บันทึก {h['reason']!r} ≠ {reason.strip()!r}"
        _db_checks(note, db_part)
    else:
        err = page.get_by_test_id("override-error")
        expect(err).to_be_visible(timeout=UI_TIMEOUT)
        snap(page, f"ปฏิเสธ: {err.inner_text()[:60]}", highlight=err)
        row = _reload_results(page, snap, WARN_FILE)
        expect(row).to_have_attribute("data-status", "WARN")
        r = api.post("/api/override", json_body={"itemId": item["id"], "status": "OK", "reason": reason},
                     cookie=_page_cookie(page) or _login_cookie(api, "reviewer1"))
        note(f"POST /api/override (reviewer1, เหตุผลเดียวกัน) → {r.status} {r.text[:80]}")
        assert r.status == 422, f"POST /api/override เหตุผล {n_chars} ตัวได้ {r.status} (ต้อง 422)"
        assert _api_status(api, item["id"]) == "WARN", "สถานะเปลี่ยนหลังคำขอที่ควรถูกปฏิเสธ"

        def db_part():
            n = _overrides_count()
            note(f"overrides ทั้งตาราง {n} แถว")
            assert n == 0, f"overrides มี {n} แถว (ต้อง 0)"
        _db_checks(note, db_part)


@pytest.mark.tc("TC-G8-8")
def test_g8_8_non_reviewer_cannot_override(api, make_image, new_page, login, goto, snap, note, evidence_card):
    """staff1 · staff2 · admin1: ไม่เห็น override-open · POST /api/override 403 · ยัง WARN · overrides 0 แถว"""
    item = _prepare_warn(api, make_image)
    data, checks = [("itemId", item["id"])], []
    for user in ("staff1", "staff2", "admin1"):
        pg = new_page()
        login(user, page=pg)
        resp = goto("/results", page=pg, label=f"{user} เปิด /results")
        n_btn = pg.get_by_test_id("override-open").count()
        snap(pg, f"{user} /results (HTTP {resp.status if resp else '?'}) · override-open {n_btn}")
        r = api.post("/api/override", json_body={"itemId": item["id"], "status": "OK", "reason": "abcdefghij"},
                     cookie=_page_cookie(pg) or _login_cookie(api, user))
        data.append((user, f"/results HTTP {resp.status if resp else '?'} → {_path(pg)} · override-open {n_btn}"
                           f" · POST /api/override → {r.status} {r.text[:60]}"))
        checks += [(f"{user} ไม่เห็น override-open", n_btn == 0), (f"{user} API → 403", r.status == 403)]
    rv = new_page()
    login("reviewer1", page=rv)
    goto("/results", page=rv)
    row = _row(rv, WARN_FILE)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    ui_status = row.get_attribute("data-status")
    snap(rv, f"reviewer1 ตรวจแถว: data-status={ui_status}", highlight=row)
    data.append(("data-status (reviewer1 /results)", ui_status))
    checks.append(("data-status ยัง WARN", ui_status == "WARN"))
    _card(evidence_card, rv, "TC-G8-8 · ผู้ไม่ใช่ผู้ตรวจทานแก้ผลไม่ได้", data, checks)

    def db_part():
        n = _overrides_count()
        note(f"overrides ทั้งตาราง {n} แถว")
        assert n == 0, f"overrides มี {n} แถว (ต้อง 0)"
    _db_checks(note, db_part)


@pytest.mark.tc("TC-G8-9")
def test_g8_9_override_twice_append_only(api, make_image, page, login, goto, snap, note):
    """WARN → OK แล้ว OK → ALERT: overrides 2 แถวตามลำดับ · data-status ALERT · data-original-status WARN"""
    item = _prepare_warn(api, make_image)
    login("reviewer1")
    goto("/results")
    _override_ui(page, snap, WARN_FILE, "OK", "abcdefghij")
    _expect_override_accepted(page, snap)
    row = _reload_results(page, snap, WARN_FILE)
    expect(row).to_have_attribute("data-status", "OK")
    _override_ui(page, snap, WARN_FILE, "ALERT", "klmnopqrst")
    _expect_override_accepted(page, snap)
    row = _reload_results(page, snap, WARN_FILE)
    expect(row).to_have_attribute("data-status", "ALERT")
    expect(row).to_have_attribute("data-original-status", "WARN")

    def db_part():
        hist = _overrides_of(item["id"])
        note(f"overrides: {hist}")
        got = [(h["from"], h["to"]) for h in hist]
        assert got == [("WARN", "OK"), ("OK", "ALERT")], f"ประวัติ {got} (ต้อง WARN→OK แล้ว OK→ALERT)"
        assert [h["reason"] for h in hist] == ["abcdefghij", "klmnopqrst"], f"เหตุผล {[h['reason'] for h in hist]}"
    _db_checks(note, db_part)


@pytest.mark.tc("TC-G8-10")
def test_g8_10_error_item_not_overridable(api, make_image, page, login, goto, snap, note):
    """รายการ ERROR: ไม่มี override-open · API ปฏิเสธ (4xx) · ยัง ERROR · overrides 0 แถว"""
    row_api = _prepare_final(api, make_image, {"staff1": [POISON_FILE]})[POISON_FILE]
    assert row_api.get("status") == "ERROR", f"เตรียมข้อมูล: {POISON_FILE} ได้ {row_api.get('status')} (ต้อง ERROR)"
    item_id = row_api["id"]
    login("reviewer1")
    goto("/results")
    row = _row(page, POISON_FILE)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    expect(row).to_have_attribute("data-status", "ERROR")
    expect(row.get_by_test_id("override-open")).to_have_count(0)
    snap(page, "แถว ERROR ไม่มีปุ่ม override-open", highlight=row)
    r = api.post("/api/override", json_body={"itemId": item_id, "status": "OK", "reason": "abcdefghij"},
                 cookie=_page_cookie(page) or _login_cookie(api, "reviewer1"))
    note(f"POST /api/override (ERROR) → {r.status} {r.text[:80]}")
    assert 400 <= r.status < 500, f"API แก้รายการ ERROR ได้ {r.status} (ต้องถูกปฏิเสธ 4xx)"
    row = _reload_results(page, snap, POISON_FILE)
    expect(row).to_have_attribute("data-status", "ERROR")

    def db_part():
        n = _overrides_count()
        note(f"overrides ทั้งตาราง {n} แถว")
        assert n == 0, f"overrides มี {n} แถว (ต้อง 0)"
    _db_checks(note, db_part)


@pytest.mark.tc("TC-G8-11")
def test_g8_11_override_to_same_status(api, make_image, page, login, goto, snap, note):
    """แก้ WARN → WARN (เหตุผล 10 ตัว): รับ · data-status WARN · overrides 1 แถว WARN→WARN"""
    item = _prepare_warn(api, make_image)
    login("reviewer1")
    goto("/results")
    _override_ui(page, snap, WARN_FILE, "WARN", "abcdefghij")
    _expect_override_accepted(page, snap)
    row = _reload_results(page, snap, WARN_FILE)
    expect(row).to_have_attribute("data-status", "WARN")

    def db_part():
        hist = _overrides_of(item["id"])
        note(f"overrides: {hist}")
        got = [(h["from"], h["to"]) for h in hist]
        assert got == [("WARN", "WARN")], f"ประวัติ {got} (ต้อง 1 แถว WARN→WARN)"
    _db_checks(note, db_part)
