"""test_rules.py · กติกาสถานะ R1–R4 · ลำดับ G7 · รูปแบบชื่อไฟล์ของ Mock · แถวผล (ชุด B-R) + ล่าบั๊ก D5

ครอบ TC ใน test/TEST-PLAN.md ที่คอลัมน์ "ไฟล์สคริปต์" ชี้มาที่ไฟล์นี้ (30 ข้อ)
- หัวข้อ 2.1 (28 ข้อ): TC-R1-1…6 · TC-R2-1…3 · TC-R3-1…4 · TC-R4-1…6 · TC-PRI-1…5 · TC-MOCK-1…3 · TC-RES-1
- TC-BUG-1 · TC-BUG-2 (ประเภท API · "รันทั้งชุด") สรุปผลจาก results.jsonl ของรอบเดียวกัน

ขั้นตอนตามแผน (หัวข้อ 1.4 · 1.7 ลำดับ 2)
  RESET → SUBMIT-UI(staff1, ชุด B-R 28 ไฟล์ ปกติ ครั้งเดียว) → WAIT-FINAL (poll /api/results ด้วย reviewer1 ทุก 1 วิ
  ≤ 60 วิ) → แต่ละ TC: staff1 เปิด /results → ROW(ไฟล์) = [data-testid="result-row"][data-item="<ไฟล์>"] → อ่าน data-status
  แต่ละ TC ตัดสินจากแถวของตัวเองเท่านั้น · ผลคาดหวังคัดจาก TEST-PLAN 2.1 (= REQUIREMENTS / โจทย์ §5 §9) ไม่ได้อ่านจากโค้ดเว็บ

testid/แอตทริบิวต์ที่ใช้ (ตรวจกับโค้ดจริง web/app/submit/page.tsx · web/components/ResultsTable.tsx แล้ว)
  /submit: submit-files (input file multiple) · submit-urgent · submit-send · submit-error · ส่งสำเร็จ (201) หน้าไป /results
  /results: result-row + data-item · data-unit · data-urgent · data-status · data-attempts · data-upstream · data-request-id
  ค่า Cola/Fanta/Sprite/T เป็นข้อความในเซลล์ หาคอลัมน์จากหัวตาราง (thead th) ไม่ใช้ตำแหน่งตายตัว

วิธีรัน (venv ที่มี playwright: /tmp/e0venv/bin/python)
  รอบปกติ:   BASE_URL=http://localhost:8080 python -m pytest test/e2e/test_rules.py
  ล่าบั๊ก D5: (เว็บเปิดด้วย BUG_MODE=1) BUG_MODE=1 EVIDENCE_DIR=test/evidence/bughunt RESULTS_RESET=1 python -m pytest test/e2e
             → TC-BUG-1 อ่าน EVIDENCE_DIR/results.jsonl ของรอบนี้ แล้วเขียน EVIDENCE_DIR/bug-summary.json
  หลังล่าบั๊ก: (เว็บกลับ BUG_MODE=0) BUG_MODE=0 RESULTS_RESET=1 python -m pytest test/e2e
             → TC-BUG-2 ต้องเห็น test/evidence/bughunt/bug-summary.json (หรือ env BUGHUNT_SUMMARY) จึงจะรัน
  TC-BUG-1/2 ต้องรันหลัง TC กลุ่ม R1–R4 · G7 · G3–G6 ทั้งหมดในรอบ (ไฟล์นี้เรียงท้ายสุดตามชื่อเมื่อรันทั้งโฟลเดอร์)
  ถ้ามี TC กลุ่มนั้นจะรันหลังจากนี้ หรือไม่ได้ตั้ง env BUG_MODE ให้ตรง → ข้ามเป็น BLOCKED พร้อมเหตุผล
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import expect


def _load_conftest():
    """โมดูล conftest ตัวที่ pytest โหลดไว้แล้ว (ต้องเป็นตัวเดียวกัน เพราะ snap() ใช้ตัวแปร _CURRENT ของโมดูลนั้น)"""
    want = (Path(__file__).resolve().parent / "conftest.py")
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve() == want:
            return mod
    import conftest  # noqa: PLC0415  (สำรอง: import-mode=prepend)
    return conftest


cc = _load_conftest()

# เวลาเริ่มเก็บผลของรอบนี้ (โมดูลถูก import ตอน collect ซึ่งเกิดก่อนเทสต์ใด ๆ รัน) · ใช้กรอง results.jsonl ใน TC-BUG-*
_SESSION_T0 = datetime.now(timezone.utc).replace(microsecond=0)

ROW_TIMEOUT_MS = 15_000          # รอแถว/ค่าใน /results (ตารางรีเฟรชทุก 2 วิ)
WAIT_FINAL_S = 60                # WAIT-FINAL: ≤ 60 วินาทีต่อ ≤ 30 รายการ (แผน 1.2 · โจทย์กลาง ข้อกำหนดเว็บ ส่วน 1)
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
PENDING = {"QUEUED", "PROCESSING"}

# ---------------------------------------------------------------- ชุด B-R (TEST-PLAN 2.1 · ชื่อไฟล์ตามคอลัมน์ข้อมูล)
# (รหัส TC, ไฟล์, data-status ที่คาดหวัง)
R1 = [
    ("TC-R1-1", "a3_f3_s3.jpg", "ALERT"),     # T 9 ต่ำกว่าเส้น 10
    ("TC-R1-2", "a4_f3_s3.jpg", "WARN"),      # T 10 เท่าเส้น 10
    ("TC-R1-3", "a5_f3_s3.jpg", "WARN"),      # T 11 สูงกว่าเส้น 10
    ("TC-R1-4", "a7_f6_s6.jpg", "WARN"),      # T 19 ต่ำกว่าเส้น 20
    ("TC-R1-5", "a8_f6_s6.jpg", "OK"),        # T 20 เท่าเส้น 20
    ("TC-R1-6", "a9_f6_s6.jpg", "OK"),        # T 21 สูงกว่าเส้น 20
]
R2 = [
    ("TC-R2-1", "a12_f12_s0.jpg", "ALERT"),   # N 0 (R1 = OK)
    ("TC-R2-2", "a12_f12_s1.jpg", "WARN"),    # N 1 ไม่เข้า R2
    ("TC-R2-3", "a12_f12_s2.jpg", "WARN"),    # N 2
]
R3 = [
    ("TC-R3-1", "a12_f12_s1_b.jpg", "WARN"),  # N 1
    ("TC-R3-2", "a12_f12_s2_b.jpg", "WARN"),  # N 2 ต่ำกว่าเส้น 3
    ("TC-R3-3", "a12_f12_s3.jpg", "OK"),      # N 3 เท่าเส้น
    ("TC-R3-4", "a12_f12_s4.jpg", "OK"),      # N 4 สูงกว่าเส้น
]
R4 = [
    ("TC-R4-1", "a0_f0_s0.jpg", "INVALID"),   # T 0 ต่ำกว่าเส้น 1
    ("TC-R4-2", "a1_f0_s0.jpg", "ALERT"),     # T 1 เท่าเส้น (ไม่ใช่ INVALID)
    ("TC-R4-3", "a1_f1_s0.jpg", "ALERT"),     # T 2
    ("TC-R4-4", "a20_f18_s6.jpg", "OK"),      # T 44
    ("TC-R4-5", "a20_f19_s6.jpg", "OK"),      # T 45 เท่าเส้น
    ("TC-R4-6", "a20_f20_s6.jpg", "INVALID"), # T 46 สูงกว่าเส้น
]
PRI = [
    ("TC-PRI-1", "a0_f0_s0_pri.jpg", "INVALID"),   # R2 ชน R4 (ไม่ใช่ ALERT)
    ("TC-PRI-2", "a30_f15_s1.jpg", "INVALID"),     # R1/R3 ชน R4 (ไม่ใช่ WARN)
    ("TC-PRI-3", "a3_f3_s3_pri.jpg", "ALERT"),     # R1 ALERT เหนือกว่า
    ("TC-PRI-4", "a12_f12_s2_pri.jpg", "WARN"),    # R1 OK แต่ R3 ดันเป็น WARN
    ("TC-PRI-5", "a15_f0_s0_pri.jpg", "ALERT"),    # R1 WARN ชน R2 ALERT
]
# (รหัส TC, ไฟล์, data-status, (Cola, Fanta, Sprite, T))
MOCK = [
    ("TC-MOCK-1", "cooler.jpg", "OK", (8, 8, 8, 24)),        # ไม่ตรงรูปแบบ → ค่าตั้งต้น 8·8·8
    ("TC-MOCK-2", "a9_f7_s5_a.jpg", "OK", (9, 7, 5, 21)),    # มีข้อความต่อท้าย
    ("TC-MOCK-3", "a1000_f1_s1.jpg", "OK", (8, 8, 8, 24)),   # ค่าเกิน 999 = ไม่ตรงรูปแบบ (ข้อตัดสินใจ 5.2)
]
RES1 = ("TC-RES-1", "a9_f7_s5.jpg", "OK", (9, 7, 5, 21))     # ตัวอย่างในโจทย์ §4

BR_FILES = [f for _, f, *_ in R1 + R2 + R3 + R4 + PRI + MOCK] + [RES1[1]]
assert len(BR_FILES) == 28 and len(set(BR_FILES)) == 28, "ชุด B-R ต้องมี 28 ไฟล์ไม่ซ้ำกัน (≤ 30 ตาม G1)"


def _params(cases):
    return [pytest.param(*c, id=c[0], marks=pytest.mark.tc(c[0])) for c in cases]


# ---------------------------------------------------------------- เตรียมชุด B-R ครั้งเดียวต่อโมดูล
def _wait_final(api, reviewer_cookie: str, files: list[str]) -> tuple[dict[str, dict], str | None]:
    """WAIT-FINAL: poll GET /api/results (reviewer1) ทุก 1 วินาที จนทุกไฟล์ของชุดมีแถวและไม่มี QUEUED/PROCESSING
    คืน (แถวล่าสุดตามชื่อไฟล์, ข้อความถ้าหมดเวลา) · ไม่ raise เพื่อให้แต่ละ TC ตัดสินจากแถวของตัวเอง"""
    deadline = time.monotonic() + WAIT_FINAL_S
    by_file: dict[str, dict] = {}
    last_err = ""
    while True:
        r = api.get("/api/results", cookie=reviewer_cookie, timeout=15)
        if r.status == 200:
            rows = r.json().get("rows", [])
            by_file = {row["filename"]: row for row in rows}
            missing = [f for f in files if f not in by_file]
            pending = [row["filename"] for row in rows if row.get("status") in PENDING]
            if not missing and not pending:
                return by_file, None
            last_err = f"ยังไม่มีแถว {len(missing)} ไฟล์ · ค้าง QUEUED/PROCESSING {len(pending)} แถว"
        else:
            last_err = f"/api/results ตอบ {r.status}"
        if time.monotonic() >= deadline:
            return by_file, f"WAIT-FINAL เกิน {WAIT_FINAL_S} วินาที: {last_err}"
        time.sleep(1)


@pytest.fixture(scope="module")
def br_batch(browser, tmp_path_factory):
    """RESET → SUBMIT-UI(staff1, ชุด B-R 28 ไฟล์ ไม่ติ๊กด่วน) → WAIT-FINAL
    คืน {'cookies': cookie ของ staff1, 'rows': แถวจาก API ตามชื่อไฟล์, 'wait_error', 'frames': ภาพหลักฐานขั้นส่ง}
    ล้มตรงนี้ (RESET/ล็อกอิน/ส่งไม่ผ่าน) = ทุก TC ในชุดเป็น BLOCKED (setup error)"""
    api = cc.Api(cc.BASE_URL, cc.TEST_KEY)
    health = api.health()
    assert health.status == 200, f"/api/health ตอบ {health.status} (ระบบไม่พร้อม)"
    api.reset()

    fdir = tmp_path_factory.mktemp("br_files")
    paths = [cc.write_image(fdir, name) for name in BR_FILES]

    # ภาพหลักฐานขั้นส่ง เก็บไว้แปะหน้า GIF ของทุก TC ในชุด (ใช้ snap() ของ conftest ผ่าน Recorder ชั่วคราว)
    shared = cc.Recorder("B-R", tmp_path_factory.mktemp("br_frames"))
    prev, cc._CURRENT = cc._CURRENT, shared
    ctx = cc_browser_context(browser)
    try:
        page = ctx.new_page()
        cc.login_ui(page, cc.BASE_URL, "staff1")
        cc._goto(page, cc.BASE_URL, "/submit", "SUBMIT-UI ชุด B-R")
        page.get_by_test_id("submit-files").set_input_files([str(p) for p in paths])
        urgent = page.get_by_test_id("submit-urgent")
        if urgent.is_checked():
            urgent.uncheck()
        expect(urgent).not_to_be_checked()
        n_sel = page.get_by_test_id("submit-files").evaluate("el => el.files.length")
        assert n_sel == len(paths), f"เลือกไฟล์ได้ {n_sel} จาก {len(paths)}"
        f_form = cc.snap(page, f"เลือก {n_sel} ไฟล์ (ชุด B-R ปกติ)", highlight=page.get_by_test_id("submit-files"))
        page.get_by_test_id("submit-send").click()
        try:
            page.wait_for_url("**/results", timeout=30_000)
        except Exception:
            err = page.get_by_test_id("submit-error")
            text = err.inner_text() if err.is_visible() else "(ไม่มีข้อความ)"
            cc.snap(page, "ส่งชุด B-R ไม่สำเร็จ", highlight=err)
            raise AssertionError(f"ส่งชุด B-R ไม่สำเร็จ · submit-error: {text}")

        rv_cookie, rv = api.login("reviewer1")
        assert rv_cookie, f"ล็อกอิน reviewer1 ผ่าน API ไม่ได้: {rv}"
        rows, wait_error = _wait_final(api, rv_cookie, BR_FILES)

        page.reload(wait_until="domcontentloaded")
        expect(page.get_by_test_id("result-row").first).to_be_visible(timeout=ROW_TIMEOUT_MS)
        f_done = cc.snap(page, "หลัง WAIT-FINAL" + (f" · {wait_error}" if wait_error else " · ครบ 28 แถว"))
        cookies = ctx.cookies()
    finally:
        cc._CURRENT = prev
        ctx.close()
    return {"cookies": cookies, "rows": rows, "wait_error": wait_error,
            "frames": [p for p in (f_form, f_done) if p]}


def cc_browser_context(browser):
    return browser.new_context(base_url=cc.BASE_URL, viewport=cc.VIEWPORT, locale="th-TH",
                               timezone_id="Asia/Bangkok", accept_downloads=True)


# ---------------------------------------------------------------- ตัวช่วยต่อ TC
def _open_row(page, goto, br_batch, rec, note, tc: str, filename: str):
    """staff1 เปิด /results (cookie จากขั้นส่ง) → คืน Locator ของ ROW(ไฟล์) ที่มีพอดี 1 แถว"""
    rec.frames.extend(br_batch["frames"])          # หน้า GIF: หลักฐานการส่งชุด B-R
    if br_batch["wait_error"]:
        note(br_batch["wait_error"])
    page.context.add_cookies(br_batch["cookies"])
    goto("/results", label=f"staff1 เปิด /results · หา {filename}")
    row = page.locator(f'[data-testid="result-row"][data-item="{filename}"]')
    expect(row).to_have_count(1, timeout=ROW_TIMEOUT_MS)
    expect(row).to_have_attribute("data-unit", "U1")
    return row


def _final_status(row) -> str:
    """อ่าน data-status · ถ้ายังไม่เป็นสถานะสุดท้ายให้รอ (ตารางรีเฟรชทุก 2 วิ) ภายใน ROW_TIMEOUT_MS"""
    deadline = time.monotonic() + ROW_TIMEOUT_MS / 1000
    status = row.get_attribute("data-status") or ""
    while status not in FINAL and time.monotonic() < deadline:
        time.sleep(0.5)
        status = row.get_attribute("data-status") or ""
    return status


def _cell_values(page, row) -> dict[str, str]:
    """อ่านข้อความเซลล์ Cola · Fanta · Sprite · T ของแถว โดยหาลำดับคอลัมน์จากหัวตาราง"""
    heads = [h.strip() for h in page.locator("table thead th").all_inner_texts()]
    out = {}
    for col in ("Cola", "Fanta", "Sprite", "T"):
        assert col in heads, f"ไม่พบคอลัมน์ {col} ในหัวตาราง {heads}"
        out[col] = row.locator("td").nth(heads.index(col)).inner_text().strip()
    return out


def _check_status(page, goto, snap, note, br_batch, rec, tc, filename, expected):
    row = _open_row(page, goto, br_batch, rec, note, tc, filename)
    actual = _final_status(row)
    note(f"{filename}: data-status={actual!r} (คาด {expected})")
    snap(page, f"{filename} → data-status={actual} (คาด {expected})", highlight=row)
    expect(row).to_have_attribute("data-status", expected, timeout=ROW_TIMEOUT_MS)
    return row


def _check_counts(page, snap, note, row, filename, counts):
    cola, fanta, sprite, total = (str(v) for v in counts)
    cells = _cell_values(page, row)
    note(f"{filename}: Cola/Fanta/Sprite/T = {cells['Cola']}/{cells['Fanta']}/{cells['Sprite']}/{cells['T']}"
         f" (คาด {cola}/{fanta}/{sprite}/{total})")
    snap(page, f"{filename} → {cells['Cola']}/{cells['Fanta']}/{cells['Sprite']} · T {cells['T']}", highlight=row)
    assert cells == {"Cola": cola, "Fanta": fanta, "Sprite": sprite, "T": total}, \
        f"{filename}: ค่าในแถว {cells} ไม่ตรงกับที่คาด {cola}/{fanta}/{sprite}/T {total}"


# ---------------------------------------------------------------- 2.1 กติกาสถานะ (ชุด B-R)
@pytest.mark.parametrize("tc,filename,expected", _params(R1))
def test_r1_total_bottles(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected):
    """R1 ค่าขอบ T 10 และ 20 (3 จุดต่อเส้น)"""
    _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(R2))
def test_r2_brand_out(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected):
    """R2 ยี่ห้อหมด N = 0 → ALERT · ค่าขอบ N 0 · 1 · 2"""
    _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(R3))
def test_r3_brand_low(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected):
    """R3 ยี่ห้อใกล้หมด N 1–2 → WARN · ค่าขอบ N 1 · 2 · 3 · 4"""
    _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(R4))
def test_r4_invalid_total(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected):
    """R4 T < 1 หรือ T > 45 → INVALID · ค่าขอบ T 0 · 1 · 2 · 44 · 45 · 46"""
    _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(PRI))
def test_g7_priority(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected):
    """G7 กติกาชนกัน: INVALID > ALERT > WARN > OK"""
    _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)


@pytest.mark.parametrize("tc,filename,expected,counts", _params(MOCK))
def test_mock_filename(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected, counts):
    """Mock: ผลจากชื่อไฟล์ a<cola>_f<fanta>_s<sprite>[_ต่อท้าย] · ไม่ตรงรูปแบบ = 8·8·8"""
    row = _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)
    _check_counts(page, snap, note, row, filename, counts)


@pytest.mark.tc(RES1[0])
def test_res_1_row_fields(page, goto, snap, note, br_batch, _gif_recorder):
    """TC-RES-1 แถวผลแสดงจำนวน 3 ยี่ห้อ + T และแอตทริบิวต์ของ result-row ครบ"""
    tc, filename, expected, counts = RES1
    row = _check_status(page, goto, snap, note, br_batch, _gif_recorder, tc, filename, expected)
    _check_counts(page, snap, note, row, filename, counts)
    attrs = {a: row.get_attribute(a) for a in
             ("data-attempts", "data-upstream", "data-request-id", "data-unit", "data-urgent")}
    note(f"{filename}: {attrs}")
    expect(row).to_have_attribute("data-attempts", "1")
    expect(row).to_have_attribute("data-unit", "U1")
    expect(row).to_have_attribute("data-urgent", "false")
    assert (attrs["data-upstream"] or "").strip(), "data-upstream ว่าง"
    assert (attrs["data-request-id"] or "").strip(), "data-request-id ว่าง"


# ---------------------------------------------------------------- D5 ล่าบั๊ก (TC-BUG-1 · TC-BUG-2)
GROUP_PREFIX = [("TC-R1-", "R1"), ("TC-R2-", "R2"), ("TC-R3-", "R3"), ("TC-R4-", "R4"), ("TC-PRI-", "G7"),
                ("TC-G3-", "G3"), ("TC-G4-", "G4"), ("TC-G5-", "G5"), ("TC-G6-", "G6")]
COUNTED = ["R1", "R2", "R3", "R4", "G3", "G4", "G5", "G6"]   # กลุ่มที่นับตามแผน / V17 (R1–R4 · G3–G6)
BUGHUNT_SUMMARY = Path(os.environ.get("BUGHUNT_SUMMARY")
                       or Path(__file__).resolve().parent.parent / "evidence" / "bughunt" / "bug-summary.json")


def _group(tc: str) -> str | None:
    for prefix, g in GROUP_PREFIX:
        if tc.startswith(prefix):
            return g
    return None


def _session_results() -> dict[str, dict]:
    """ผลของรอบนี้จาก EVIDENCE_DIR/results.jsonl (ts ≥ เวลา import โมดูล) · TC ซ้ำใช้แถวล่าสุด"""
    path = cc.EVIDENCE_DIR / "results.jsonl"
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            ts = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
        except Exception:
            continue
        if ts >= _SESSION_T0 and _group(row.get("tc", "")):
            out[row["tc"]] = row
    return out


def _pending_later(request) -> list[str]:
    """TC กลุ่มกติกาที่ยังจะรันหลังเทสต์นี้ในรอบเดียวกัน (ถ้ามี = ยังสรุปไม่ได้)"""
    items = request.session.items
    idx = items.index(request.node)
    return [t for t in (cc.resolve_tc(it) for it in items[idx + 1:]) if _group(t)]


def _by_group(results: dict[str, dict]) -> dict[str, dict[str, list[str]]]:
    groups: dict[str, dict[str, list[str]]] = {}
    for tc, row in sorted(results.items()):
        g = groups.setdefault(_group(tc), {"PASS": [], "FAIL": [], "BLOCKED": []})
        g.setdefault(row.get("outcome", "BLOCKED"), []).append(tc)
    return groups


def _precheck(request, bug_mode: str) -> dict[str, dict]:
    env = os.environ.get("BUG_MODE")
    if env != bug_mode:
        pytest.skip(f"ต้องรันด้วย env BUG_MODE={bug_mode} (ตรงกับเว็บที่เปิดอยู่) · ตอนนี้ BUG_MODE={env!r}")
    later = _pending_later(request)
    if later:
        pytest.skip(f"ยังมี TC กลุ่มกติกาที่จะรันหลังจากนี้ {len(later)} ข้อ (เช่น {later[:3]}) "
                    "· รันทั้งชุดให้ไฟล์นี้อยู่ท้ายสุด")
    results = _session_results()
    if not results:
        pytest.skip(f"ไม่มีผล TC กลุ่ม R1–R4 · G7 · G3–G6 ของรอบนี้ใน {cc.EVIDENCE_DIR / 'results.jsonl'}")
    if all(r.get("outcome") == "BLOCKED" for r in results.values()):
        pytest.skip(f"TC กลุ่มกติกาของรอบนี้ BLOCKED ทั้งหมด {len(results)} ข้อ (ระบบไม่พร้อม) · สรุปไม่ได้")
    return results


def _card_rows(groups) -> list[tuple[str, Any]]:
    return [(g, {k: v for k, v in groups[g].items() if v}) for g in sorted(groups)]


@pytest.mark.tc("TC-BUG-1")
def test_bug_1_bug_mode_caught(request, page, evidence_card, note):
    """TC-BUG-1 · BUG_MODE=1: TC ของรอบนี้ต้องไม่ผ่านใน ≥ 2 กติกา (เป้า 3) ของกลุ่ม R1–R4 · G3–G6
    ไม่อ่าน docs/BUGS-SECRET.md · ผลดิบเขียนที่ EVIDENCE_DIR/bug-summary.json เพื่อนำไปเขียน test/BUG-HUNT.md"""
    results = _precheck(request, "1")
    groups = _by_group(results)
    caught = [g for g in COUNTED if groups.get(g, {}).get("FAIL")]
    summary = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_url": cc.BASE_URL,
        "bug_mode": 1,
        "groups": groups,
        "caught_rules": caught,
        "caught_g7": bool(groups.get("G7", {}).get("FAIL")),
        "failed_tcs": sorted(tc for tc, r in results.items() if r.get("outcome") == "FAIL"),
        "blocked_tcs": sorted(tc for tc, r in results.items() if r.get("outcome") == "BLOCKED"),
        "not_run_groups": [g for g in COUNTED if g not in groups],
    }
    out = cc.EVIDENCE_DIR / "bug-summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    note(f"กติกาที่จับได้ {len(caught)}/3: {caught} · TC ไม่ผ่าน {summary['failed_tcs']} · บันทึก {out}")
    if summary["not_run_groups"]:
        note(f"กลุ่มที่ไม่มีผลในรอบนี้: {summary['not_run_groups']}")
    verdict = "PASS" if len(caught) >= 2 else "FAIL"
    evidence_card(page, "TC-BUG-1 · BUG_MODE=1 · TC ที่ไม่ผ่านแยกตามกติกา",
                  [("กติกาที่จับได้ (R1–R4 · G3–G6)", caught), ("G7", summary["caught_g7"])]
                  + _card_rows(groups) + [("ไฟล์ผลดิบ", str(out))], verdict)
    assert len(caught) >= 2, f"จับได้ {len(caught)} กติกา ({caught}) ต้อง ≥ 2 จาก 3"


@pytest.mark.tc("TC-BUG-2")
def test_bug_2_back_to_normal(request, page, evidence_card, note):
    """TC-BUG-2 · หลัง TC-BUG-1 เปิดเว็บกลับ BUG_MODE=0: TC กลุ่ม R1–R4 · G7 · G3–G6 ของรอบนี้ต้องผ่าน 100%
    และ TC ที่ไม่ผ่านในรอบล่าบั๊กต้องถูกรันซ้ำในรอบนี้ครบ"""
    if not BUGHUNT_SUMMARY.exists():
        pytest.skip(f"ยังไม่มีผล TC-BUG-1 ({BUGHUNT_SUMMARY}) · ต้องรันรอบ BUG_MODE=1 ก่อน")
    results = _precheck(request, "0")
    prior = json.loads(BUGHUNT_SUMMARY.read_text(encoding="utf-8"))
    groups = _by_group(results)
    not_pass = sorted(tc for tc, r in results.items() if r.get("outcome") != "PASS")
    not_rerun = sorted(tc for tc in prior.get("failed_tcs", []) if tc not in results)
    note(f"ผลรอบนี้ {len(results)} TC · ไม่ผ่าน/BLOCKED {not_pass} · TC จากรอบล่าบั๊กที่ไม่ได้รันซ้ำ {not_rerun}")
    verdict = "PASS" if not not_pass and not not_rerun else "FAIL"
    evidence_card(page, "TC-BUG-2 · BUG_MODE=0 · รันกลุ่มกติกาซ้ำ",
                  [("จำนวน TC ในรอบนี้", len(results)), ("ไม่ผ่าน/BLOCKED", not_pass),
                   ("ไม่ผ่านในรอบล่าบั๊ก", prior.get("failed_tcs", [])), ("ไม่ได้รันซ้ำ", not_rerun)]
                  + _card_rows(groups), verdict)
    assert not not_pass, f"มี TC ไม่ผ่านหลังกลับ BUG_MODE=0: {not_pass}"
    assert not not_rerun, f"TC ที่ไม่ผ่านในรอบล่าบั๊กไม่ได้รันซ้ำ: {not_rerun}"
