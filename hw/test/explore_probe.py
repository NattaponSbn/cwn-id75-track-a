"""สคริปต์สำรวจ (D1): สำรวจเว็บจริงนอกสคริปต์ TC — ใช้ Api ของ e2e/conftest.py + Playwright (python)
ผลทุกข้อเขียนลง evidence/exploration/probe-results.json (ค่าที่ 'พบ' มาจากเว็บจริงทั้งหมด)
ใช้: BASE_URL=http://localhost:3430 python explore_probe.py"""
import json, os, sys, time, tempfile, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent / "e2e"))
import conftest as c
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3430")
OUT = pathlib.Path(__file__).parent / "evidence" / "exploration"
OUT.mkdir(parents=True, exist_ok=True)
api = c.Api(BASE, c.TEST_KEY)
tmp = pathlib.Path(tempfile.mkdtemp())
R = []

def rec(ch, key, expect, found, note=""):
    R.append({"charter": ch, "probe": key, "expected": expect, "found": found, "note": note})
    print(ch, key, "->", str(found)[:150])

def mk(name, size=None):
    p = tmp / name
    b = c.image_bytes(name)
    if size and len(b) < size: b += b"\0" * (size - len(b))
    p.write_bytes(b)
    return p

def rows(ck):
    r = api.get("/api/results", cookie=ck)
    j = r.json()
    if isinstance(j, list): return j
    for k in ("rows","items"):
        if isinstance(j, dict) and k in j: return j[k]
    return []
def wait_final(ck, n, t=60):
    end = time.time() + t
    while time.time() < end:
        rs = rows(ck)
        if len(rs) >= n and all(x.get("status") in ("OK","WARN","ALERT","INVALID","ERROR") for x in rs): return rs
        time.sleep(0.5)
    return rows(ck)
def fresh():
    api.reset()
    return {u: api.login(u)[0] for u in ("staff1","staff2","reviewer1","admin1")}

# ---------------- CH-1
ck = fresh()
s1 = ck["staff1"]
for n in (0,1,29,30,31):
    api.reset(); s1 = api.login("staff1")[0]
    r = api.submit(s1, [mk(f"a8_f8_s8_n{i:02d}.jpg") for i in range(n)])
    rec("CH-1", f"batch-{n}", "รับถ้า 1–30 · ปฏิเสธถ้า 0/31", f"HTTP {r.status} {r.text[:90]}")
api.reset(); s1 = api.login("staff1")[0]
for ext in (".JPG",".jpeg",".PNG",".gif",".webp",".pdf",".jpg.gif",".txt"):
    r = api.submit(s1, [mk(f"a8_f8_s8_x{ext}")])
    rec("CH-1", f"ext{ext}", "jpg/jpeg/png รับ · อื่นปฏิเสธ (.JPG ไม่ระบุ)", f"HTTP {r.status} {r.text[:70]}")
for nm in ("ภาพตู้แช่.jpg","a8 f8 s8 space.jpg","a8_f8_s8_'quote.jpg"):
    api.reset(); s1 = api.login("staff1")[0]
    r = api.submit(s1, [mk(nm)])
    rr = wait_final(s1,1,15) if r.status<300 else []
    rec("CH-1", f"filename-{nm}", "รับและไม่พัง (ไม่ระบุ)", f"HTTP {r.status}", f"status={rr[0].get('status') if rr else None}")
api.reset(); s1 = api.login("staff1")[0]
r = api.submit(s1, [mk("a8_f8_s8_atomic_bad.jpg", 5242881)] + [mk(f"a8_f8_s8_atomic{i}.jpg") for i in range(4)])
rec("CH-1","atomic","ปฏิเสธทั้งชุด · 0 แถวใหม่", f"HTTP {r.status} · rows={len(rows(s1))}")
for n in (5,6):
    api.reset(); s1 = api.login("staff1")[0]
    r = api.submit(s1, [mk(f"a8_f8_s8_u{i}.jpg") for i in range(n)], urgent=True)
    rec("CH-1", f"urgent-{n}", "5 รับ · 6 ปฏิเสธ", f"HTTP {r.status} {r.text[:60]}")
r = api.submit(None, [mk("a8_f8_s8_noauth.jpg")])
rec("CH-1","submit-no-login","401/redirect", f"HTTP {r.status}")

# ---------------- CH-2
api.reset(); s1 = api.login("staff1")[0]
cases = ["a3_f3_s3.jpg","a1000_f1_s1.jpg","A8_F8_S8.jpg","a8_f8_s8.JPG","a08_f8_s8.jpg","a8_f8.jpg","cooler.jpg","a8_f8_s8_.jpg","a0_f0_s0_x.jpg","a999_f999_s999.jpg"]
exp = {"a3_f3_s3.jpg":"ALERT","a1000_f1_s1.jpg":"OK (ค่าตั้งต้น a8_f8_s8)","cooler.jpg":"OK","a0_f0_s0_x.jpg":"INVALID"}
api.submit(s1, [mk(n) for n in cases])
rs = wait_final(s1, len(cases))
for x in rs:
    nm = x.get("filename") or x.get("item") or x.get("name")
    rec("CH-2", f"mock-{nm}", exp.get(nm,"ตามตาราง/ค่าตั้งต้น (ไม่ระบุ)"), x.get("status"), json.dumps({k:x.get(k) for k in ("cola","fanta","sprite","total") if k in x}))

# ---------------- CH-3
api.reset(); s1 = api.login("staff1")[0]; api.pause()
api.submit(s1, [mk(f"n{i:02d}.jpg") for i in range(1,11)])
api.submit(s1, [mk(f"u{i:02d}.jpg") for i in range(1,6)], urgent=True)
api.submit(s1, [mk(f"u{i:02d}.jpg") for i in range(6,11)], urgent=True)
api.resume(); rs = wait_final(s1,20)
rec("CH-3","row-keys","-", ",".join(rs[0].keys()) if rs else "none")
sk = next((k for k in (rs[0] if rs else {}) if "seq" in k.lower()), "seq")
order = [x.get("filename") for x in sorted(rs, key=lambda x: int(x.get(sk) or 0))]
rec("CH-3","order-4to1","u1-4,n1,u5-8,n2 …", " ".join(str(o).replace(".jpg","") for o in order[:12]))
api.reset(); s1 = api.login("staff1")[0]; api.pause()
for k in range(10): api.submit(s1, [mk(f"p{k}_{i:02d}.jpg") for i in range(20)])
rec("CH-3","pending-after-10x20","200 ค้างคิว", f"{len(rows(s1))} rows")
r = api.submit(s1, [mk("over1.jpg")]); rec("CH-3","cap-201","429 · Retry-After 60", f"HTTP {r.status} retry-after={r.header('retry-after')} rows={len(rows(s1))}")
r = api.submit(s1, [mk(f"o{i}.jpg") for i in range(8)]); rec("CH-3","cap-208","429 · Retry-After 60", f"HTTP {r.status} retry-after={r.header('retry-after')}")
r = api.submit(s1, [mk(f"o{i}.jpg") for i in range(9)]); rec("CH-3","cap-209","429 · Retry-After 120", f"HTTP {r.status} retry-after={r.header('retry-after')}")
r = api.submit(s1, [mk(f"uu{i}.jpg") for i in range(5)], urgent=True); rec("CH-3","urgent-at-cap","รับ ไม่ถูก 429", f"HTTP {r.status}")
api.resume()

# ---------------- CH-4
api.reset(); s1 = api.login("staff1")[0]
api.submit(s1, [mk("a8_f8_s8_p1.jpg"), mk("a3_f3_s3_p2.jpg"), mk("a8_f8_s8_poison_p3.jpg"), mk("a12_f12_s0_fail2_p4.jpg")])
rs = wait_final(s1,4,60)
rec("CH-4","retry-poison","OK,ALERT,ERROR(3),ALERT", json.dumps({x.get("filename"):[x.get("status"),x.get("attempts")] for x in rs}, ensure_ascii=False))
poison = [x for x in rs if "poison" in str(x.get("filename"))]
if poison:
    pid = poison[0].get("id") or poison[0].get("itemId")
    r = api.post("/api/override", json_body={"itemId": pid, "status":"OK","reason":"x"*12}, cookie=api.login("reviewer1")[0])
    rec("CH-4","override-ERROR-item","ปฏิเสธ", f"HTTP {r.status} {r.text[:80]}")
time.sleep(4); rs2 = rows(s1)
rec("CH-4","attempts-stable-after-wait","attempts ไม่เพิ่ม", json.dumps([x.get("attempts") for x in rs2]))
tel = api.get("/api/health"); rec("CH-4","health","200", f"HTTP {tel.status} {tel.text[:40]}")

# ---------------- CH-5
api.reset(); ck = {u: api.login(u)[0] for u in ("staff1","staff2","reviewer1","admin1")}
api.submit(ck["staff1"], [mk("a7_f6_s6.jpg")]); rs = wait_final(ck["staff1"],1); iid = rs[0].get("id") or rs[0].get("itemId")
for label, reason in [("9 ตัว","abcdefghi"),("10 ตัว","abcdefghij"),("ไทย 9","ตู้ว่างมา"),("ไทย 10","ตู้ว่างมาก"),("ช่องว่าง+9","   abcdefghi  "),("emoji ×10","😀"*10),("ว่าง","")]:
    api.reset(); ck = {u: api.login(u)[0] for u in ("staff1","staff2","reviewer1","admin1")}
    api.submit(ck["staff1"], [mk("a7_f6_s6.jpg")]); rs = wait_final(ck["staff1"],1); iid = rs[0].get("id") or rs[0].get("itemId")
    r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":reason}, cookie=ck["reviewer1"])
    rec("CH-5", f"reason-{label}", "≥10 code point หลัง trim รับ", f"HTTP {r.status} {r.text[:60]}")
for u in ("staff1","staff2","admin1"):
    r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}, cookie=ck[u]); rec("CH-5", f"override-by-{u}","403", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}); rec("CH-5","override-no-login","401/403", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": iid,"status":"BOGUS","reason":"x"*12}, cookie=ck["reviewer1"]); rec("CH-5","override-bad-status","422", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": "nope","status":"OK","reason":"x"*12}, cookie=ck["reviewer1"]); rec("CH-5","override-unknown-id","404/4xx", f"HTTP {r.status} {r.text[:60]}")
r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}, cookie=ck["reviewer1"])
r2 = api.post("/api/override", json_body={"itemId": iid,"status":"ALERT","reason":"y"*12}, cookie=ck["reviewer1"])
rr = [x for x in rows(ck["reviewer1"]) if (x.get("id") or x.get("itemId"))==iid][0]
rec("CH-5","two-overrides","original_status คงเดิม", json.dumps(rr, ensure_ascii=False)[:400])
rec("CH-5","staff2-sees-U1","0 แถว", f"{len(rows(ck['staff2']))} rows · raw={api.get('/api/results', cookie=ck['staff2']).text[:160]}")
rec("CH-5","staff2-reads-U1-item-by-API","ไม่ได้ข้อมูล", f"HTTP {api.get('/api/results', cookie=ck['staff2']).status}")
r = api.submit(ck["admin1"], [mk("a8_f8_s8_adm.jpg")]); rec("CH-5","admin-submit","403", f"HTTP {r.status}")
for u in ("staff1","admin1","reviewer1"):
    for p in ("/telemetry","/report","/submit","/results"):
        r = api.get(p, cookie=ck[u]); rec("CH-5", f"{u}-GET{p}", "ตามสิทธิ์ (ดู REQUIREMENTS)", f"HTTP {r.status}")
for p in ("/results","/report","/telemetry","/submit"):
    r = api.get(p); rec("CH-5", f"anon-GET{p}", "redirect /login", f"HTTP {r.status} → {r.header('location')}")
_, r = api.login("staff1","wrong-pass"); rec("CH-5","wrong-pass","401 ไม่ตั้ง cookie", f"HTTP {r.status}")
_, r = api.login("nobody"); rec("CH-5","unknown-user","401", f"HTTP {r.status}")
_, r = api.login("staff1"); rec("CH-5","cookie-flags","HttpOnly", "; ".join(r.set_cookies))

# ---------------- CH-6 (ส่วนที่ไม่ซ้ำ e2e: CSV/วันที่/ขอบ)
api.reset(); ck = {u: api.login(u)[0] for u in ("staff1","reviewer1")}
api.submit(ck["staff1"], [mk(f) for f in ("a1_f1_s1_k1.jpg","a1_f1_s1_k2.jpg","a1_f1_s1_k3.jpg")]); wait_final(ck["staff1"],3)
r = api.get("/api/report/csv", cookie=ck["reviewer1"]); rec("CH-6","csv-default","header ตามโจทย์", r.text.replace("\n"," | ")[:200]+f" · content-type={r.header('content-type')} disp={r.header('content-disposition')}")
for q in ("date=2026-12-20","date=2026-02-30","date=abc","date=","date=2099-01-01"):
    r = api.get(f"/api/report/csv?{q}", cookie=ck["reviewer1"]); rec("CH-6", f"csv-{q}","ไม่พัง (ไม่ระบุ)", f"HTTP {r.status} {r.text[:60]!r}")
r = api.get("/api/report/csv", cookie=ck["staff1"]); rec("CH-6","csv-by-staff","403", f"HTTP {r.status}")
r = api.get("/api/report/csv"); rec("CH-6","csv-anon","401/403", f"HTTP {r.status}")

# ---------------- CH-7
r = api.get("/api/health"); rec("CH-7","health","200 ok", f"HTTP {r.status} {r.text}")
api.reset(); ck = {u: api.login(u)[0] for u in ("staff1","admin1")}
api.submit(ck["staff1"], [mk(f"a8_f8_s8_lb{i:02d}.jpg") for i in range(30)]); wait_final(ck["staff1"],30)

# UI: ภาพหน้าจอจริง + สิ่งที่ตา/DOM เห็น
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1280,"height":800}); pg = ctx.new_page()
    def login(u):
        pg.goto(BASE+"/login"); pg.get_by_test_id("login-username").fill(u); pg.get_by_test_id("login-password").fill(c.PASSWORD); pg.get_by_test_id("login-submit").click(); pg.wait_for_load_state("networkidle")
    login("admin1"); pg.goto(BASE+"/telemetry"); pg.wait_for_load_state("networkidle")
    ups = pg.get_by_test_id("upstream-row").evaluate_all("els=>els.map(e=>({u:e.dataset.upstream,s:e.dataset.state,c:e.dataset.count}))")
    rec("CH-7","telemetry-ui","2 upstream · ผลรวม count=30 · build-stamp", json.dumps(ups)+" pending="+pg.get_by_test_id("telemetry-pending").inner_text()+" stamp="+(pg.get_by_test_id("build-stamp").inner_text().replace("\n"," ") if pg.get_by_test_id("build-stamp").count() else "ไม่พบ"))
    pg.screenshot(path=str(OUT/"ch7-telemetry-admin.png"))
    pg.goto(BASE+"/results"); rec("CH-5","admin-ui-results","403 (UI)", f"url={pg.url} text={pg.inner_text('body')[:80]!r}"); pg.screenshot(path=str(OUT/"ch5-admin-results-403.png"))
    ctx.clear_cookies(); login("staff1"); pg.goto(BASE+"/submit"); pg.screenshot(path=str(OUT/"ch1-submit-staff1.png"))
    f = [str(mk(f"a8_f8_s8_dbl{i}.jpg")) for i in range(3)]
    api.reset(); login("staff1"); pg.goto(BASE+"/submit"); pg.get_by_test_id("submit-files").set_input_files(f)
    btn = pg.get_by_test_id("submit-send"); btn.dblclick(); pg.wait_for_timeout(2500)
    ck2 = api.login("staff1")[0]; rec("CH-1","double-click-send","ไม่เกิดชุดซ้ำ (ไม่ระบุ)", f"{len(rows(ck2))} rows จากไฟล์ 3 ไฟล์ · url={pg.url}")
    pg.screenshot(path=str(OUT/"ch1-double-click.png"))
    pg.goto(BASE+"/submit"); pg.get_by_test_id("submit-send").click(); pg.wait_for_timeout(800); rec("CH-1","send-no-file","มี submit-error", (pg.get_by_test_id("submit-error").inner_text() if pg.get_by_test_id("submit-error").count() else "ไม่พบ submit-error"))
    pg.screenshot(path=str(OUT/"ch1-no-file-error.png"))
    b.close()
api.reset()
(OUT/"probe-results.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
print("DONE", len(R), "probes")
