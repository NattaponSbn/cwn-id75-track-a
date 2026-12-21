# Test Plan · CoolerCheck (โจทย์ข้อ 10 · แทร็ก A) · ระยะ D2

**ระบบ:** CoolerCheck · **ป้ายเครื่อง (`STUDENT_TAG`):** `hw-75a-btmz8o` · **โหมดที่ทดสอบ:** `AI_MODE=mock` (`MOCK_DELAY_MS=200`)
**เอกสารอ้างอิง:** [REQUIREMENTS.md](../docs/REQUIREMENTS.md) · [TEST-DATA.md](../docs/TEST-DATA.md) · [DESIGN.md](../docs/DESIGN.md) · [USER-STORIES.md](../docs/USER-STORIES.md) · โจทย์ `problems/10_coolercheck.md` (หัวข้อ 5 · 9) · โจทย์กลาง `README.md` (G1–G12 · ข้อกำหนดของเว็บเพื่อการตรวจ · ระยะ D · เกณฑ์ D1–D5)
**สถานะเอกสาร:** แผนก่อนรัน ฉบับแก้ไขตาม `test/PLAN-REVIEW.md` (F-1 ถึง F-6 · ดูหัวข้อ 7) — เอกสารนี้ **ไม่มีผลการรัน** · ผลรายข้อจริงจะบันทึกใน `test/TEST-REPORT.md` (D4) และ `test/BUG-HUNT.md` (D5) หลังรันสคริปต์ · จำนวน Test Case ทั้งหมด **129 ข้อ** (ฉบับก่อน 124 ข้อ + เพิ่ม 5 ข้อ: TC-G9-11 · TC-G9-12 · TC-G12-12 · TC-G12-13 · TC-QUAL-3)

---

## 1. ขอบเขต กลยุทธ์ สภาพแวดล้อม และข้อมูล

### 1.1 ขอบเขต

| อยู่ในขอบเขต (ทดสอบในระยะ D) | นอกขอบเขต (เหตุผล) |
|---|---|
| กติกาสถานะ R1–R4 และลำดับ G7 ที่ค่าขอบ 3 จุดทุกเส้น · รูปแบบชื่อไฟล์ของ mock | โหมด `AI_MODE=gpu` และเครื่องที่เช่า (ทำในระยะ M/C) |
| กติกากลาง G1–G12 ทั้งหน้าเว็บและ API (`/api/submit` · `/api/override` · `/api/results` · `/api/report` · `/api/report/csv` · `/api/telemetry` · `/api/test/*`) | NFR-01 · NFR-02 (p95 ≤ 1,000 ms · error < 1% บน GPU) → วัดในระยะ C3 |
| Dispatcher: ลำดับ 4 : 1 · ลองซ้ำ 3 ครั้ง · เพดาน 429 · Outbox แบบ atomic | NFR-03 · NFR-04 (`status_agreement` บนชุดวัดผลลับ) → ระยะ C2 · ตรวจเฉพาะสูตรใน TC-QUAL-1 |
| NGINX ของโหมดจำลอง: `least_conn` · Failover · API key · รูปแบบล็อก `hw` | NFR-05 (เปิดระบบ ≤ 600 วินาที) ตรวจโดย K14 ของผู้สอน · ในแผนนี้ใช้เป็นเงื่อนไขก่อนเริ่ม (ต้องได้ 200 ก่อนรัน) |
| รายงานรายวัน อัตราปกติ สีแดง CSV · วันตาม Asia/Bangkok | กติกาข้อความ 1–500 ตัวอักษรของ G2 (ใช้กับแทร็ก B เท่านั้น ตาม REQUIREMENTS BR-G2) |
| สิทธิ์ 4 บัญชี · session cookie · `build-stamp` · `/api/health` · Test API | การทดสอบความปลอดภัยเชิงลึก (เช่น SQL injection) และความเข้ากันได้หลายเบราว์เซอร์ (ใช้ Chromium ตัวเดียว) |
| `BUG_MODE=1` แบบไม่ดูเฉลย (D5) · หลักฐานการเทรนแบบตรวจไฟล์ (TC-QUAL-2) | การอ่าน `docs/BUGS-SECRET.md` ก่อนจบ D5 (ห้าม) |

NFR ที่ได้รับการตรวจทางอ้อมผ่าน TC: NFR-06 (TC-G1-2) · NFR-07 (TC-LB-2) · NFR-08 (TC-KEY-1/2 · TC-AUTH-3) · NFR-09 (TC-G1-3 · TC-G2-4 · TC-G3-3 · TC-G6-3 · TC-G4-4 · TC-G5-3) · NFR-10 (TC-RES-2 · TC-G6-2) · NFR-11 (TC-G9-10 · TC-G9-12) · NFR-12 (18 TC ของ R1–R4 + แผนนี้มี TC เฉพาะข้อ ≥ 20)

### 1.2 กลยุทธ์

| เรื่อง | แนวทาง |
|---|---|
| เทคนิคออกแบบ | Boundary Value Analysis 3 จุด (ต่ำกว่า · เท่ากับ · สูงกว่าเส้น) ทุกกติกาที่มีตัวเลข · Equivalence Partition สำหรับชนิดไฟล์และบทบาท · Decision table สำหรับ G7 (กติกาชนกัน) · State transition สำหรับ `QUEUED → PROCESSING → สถานะสุดท้าย → แก้ผล` |
| ลำดับความสำคัญ | ตาม User Story: **Must** (US-01…14 · 17 · 19…23) · **Should** (US-15 สีแดง · US-16 CSV · US-18 telemetry · ข้อตัดสินใจเสริม) · **Could** (US-24 · US-25 · ข้อตัดสินใจที่โจทย์ไม่บังคับ) |
| ระดับการทดสอบ | **UI** = Playwright (Python sync API) ผ่านเบราว์เซอร์ อ่านค่าจาก `data-testid` / `data-*` · **API** = HTTP ตรง (Playwright `APIRequestContext`) หรือฟังก์ชัน/ไฟล์ที่ไม่มีหน้าเว็บ (ตาราง `overrides` `attempts` ผ่าน `psql` · `nginx_access.log` · ไฟล์ผลเทรน) · ข้อ UI ที่ต้องอ่านรหัส HTTP หรือ header จะยิง API ซ้ำในขั้นเดียวกัน |
| ความเป็นอิสระของ TC | ทุก TC เริ่มด้วย RESET ยกเว้นข้อที่เขียนว่า "ต่อจาก" · รันแบบอนุกรม (ห้าม `pytest-xdist`) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน · teardown: RESUME เสมอ และ `docker compose start mock-ai-1` หลัง TC-LB-2 แม้ล้ม |
| Oracle (ผลที่ถูก) | ค่าขอบและผลคาดหวังทุกค่าคัดจาก REQUIREMENTS.md / โจทย์ (ตาราง 1.6) และตรงกับ TEST-DATA.md · ไม่อ่านค่าจากโค้ดของเว็บ (กันการทดสอบที่ "ตามโค้ด" แทน "ตามข้อกำหนด") |
| การรอผล | ไม่ใช้ `sleep` ตายตัวเป็นเกณฑ์ผ่าน: poll `GET /api/results` ทุก 1 วินาทีจนไม่มี `QUEUED`/`PROCESSING` (WAIT-FINAL) · timeout 60 วินาทีต่อ 30 รายการ |
| ล่าบั๊ก D5 | เขียน TC จากข้อกำหนดล้วน · รันชุดเดียวกันกับ `BUG_MODE=1` (TC-BUG-1) · ผู้เขียนแผนไม่อ่าน `BUGS-SECRET.md` และไม่อ่านส่วนที่อ่าน `BUG_MODE` ในโค้ด |

### 1.3 สภาพแวดล้อม

| รายการ | ค่า |
|---|---|
| URL เว็บ | ตัวแปร `CC_BASE_URL` ค่าเริ่มต้น `http://localhost:8080` (ตามที่ทีมกำหนดสำหรับรอบนี้) · ถ้าใช้ compose ตามโจทย์ตรง ๆ ให้ตั้ง `CC_BASE_URL=http://127.0.0.1:3430` (เว็บพอร์ต 3430 ตามโจทย์กลาง) |
| ระบบที่ทดสอบ | `/workspace/plans/coolercheck/app` · `docker compose` 5 service: `web` `db` `nginx` `mock-ai-0` `mock-ai-1` · ตัวแปร `CC_COMPOSE_FILE` ชี้ `docker-compose.yml` ของชุดนี้ |
| `.env` | `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` (D5 ใช้ 1) · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-75a-btmz8o` |
| บัญชี | `staff1` (U1) · `staff2` (U2) · `reviewer1` · `admin1` · รหัสผ่าน `Hw-test-pass` |
| Test API | `POST /api/test/reset` · `POST /api/test/dispatcher` `{"paused": true} หรือ {"paused": false}` · header `X-Test-Key: hw-test-key` |
| เครื่องมือ | Python ≥ 3.11 · `pytest` · `playwright` (Chromium headless · viewport 1280 × 800 · `record_video_dir`) · `ffmpeg` (แปลงวิดีโอเป็น GIF) · `docker compose` (สำหรับ TC-LB-2/3 · TC-KEY-1/2 · ตรวจ DB) |
| เขตเวลา | ผลคาดหวังเรื่องวันที่คิดด้วย `zoneinfo('Asia/Bangkok')` · ห้ามรันกลุ่มรายงานช่วง 23:55–00:05 เวลาไทย (สคริปต์ต้องรอให้พ้นช่วงนี้) · **TC-G9-12 รันแยกด้วย marker `tz_window`** และต้องรันในช่วง 00:10–06:50 เวลาไทย (= 17:10Z–23:50Z ซึ่งวันที่ UTC ยังเป็นวันก่อนหน้า) โดยตั้งเวลาด้วย `cron`/`at` ล่วงหน้า · สคริปต์ตรวจนาฬิกาก่อนเริ่ม ถ้าอยู่นอกช่วงให้ข้ามเป็น `BLOCKED` พร้อมเวลาที่อ่านได้ |
| ตำแหน่งสคริปต์ | `test/e2e/test_rules.py` · `test_queue.py` · `test_access.py` · `test_report.py` (ฟังก์ชันช่วยร่วม เช่น login · reset · wait · สร้างไฟล์ อยู่ใน `conftest.py` หรือในแต่ละไฟล์ · ตัดสินในขั้น D4) |

### 1.4 ขั้นตอนมาตรฐาน (คำย่อที่ใช้ในตาราง)

| คำย่อ | ความหมาย |
|---|---|
| RESET | `POST {BASE}/api/test/reset` + `X-Test-Key: hw-test-key` → ต้องได้ 200 (ล้างรายการ · seq กลับ 0 · Dispatcher ทำงาน) |
| PAUSE / RESUME | `POST {BASE}/api/test/dispatcher` body `{"paused": true}` / `{"paused": false}` + `X-Test-Key` |
| LOGIN-UI(u, p) | `/login` → `login-username` = u · `login-password` = p (ค่าเริ่มต้น `Hw-test-pass`) → `login-submit` |
| SUBMIT-UI(u, ไฟล์, ด่วน) | LOGIN-UI(u) → `/submit` → `submit-files` (set_input_files หลายไฟล์) → ติ๊ก `submit-urgent` ถ้าด่วน → `submit-send` |
| SUBMIT-API(u, ไฟล์, ด่วน) | `POST /api/submit` แบบ `multipart/form-data` ส่วน `files` ซ้ำได้หลายไฟล์ + ช่อง `urgent=true` หรือ `false` พร้อม cookie ของ u · อ่านรหัส HTTP และ `Retry-After` |
| WAIT-FINAL | poll `GET /api/results` (cookie ของ `reviewer1`) ทุก 1 วินาทีจนไม่มีแถว `QUEUED`/`PROCESSING` · timeout 60 วินาทีต่อ 30 รายการ |
| ROW(ไฟล์) | `[data-testid="result-row"][data-item="<ไฟล์>"]` บน `/results` |
| COUNT-ROWS | จำนวนแถวจาก `GET /api/results` ด้วย `reviewer1` (ใช้ยืนยัน "0 แถวใหม่" ของชุดที่ถูกปฏิเสธ) |
| REPORT(วันที่) | LOGIN-UI(`reviewer1`) → `/report` (วันนี้) หรือ `/report?date=YYYY-MM-DD` → อ่าน `report-row[data-unit=…]` |
| DB(ตาราง) | `docker compose -f $CC_COMPOSE_FILE exec -T db psql -U coolercheck -d coolercheck -tAc "<SQL>"` · ใช้เฉพาะสิ่งที่ไม่มีหน้าเว็บแสดง (`overrides` · `attempts` · `items.submitted_date` · `items.submitted_at` · `item_blobs`) |
| SET-TS(ไฟล์, ts) | เตรียมข้อมูลขอบเวลา (ใช้เฉพาะ TC-G9-10): หลัง WAIT-FINAL สั่ง DB `UPDATE items SET submitted_at = '<ts>'::timestamptz, submitted_date = '<วันที่ไทย>'::date WHERE filename = '<ไฟล์>'` โดย `<วันที่ไทย>` คำนวณในสคริปต์ด้วย `datetime.fromisoformat(ts).astimezone(ZoneInfo('Asia/Bangkok')).date()` (ไม่ใช้ค่าจากเว็บ) แล้ว SELECT กลับมายืนยันว่าแก้ 1 แถวพอดี · เป็นการจำลองสภาพข้อมูลที่ตัวบันทึกที่ถูกต้องจะสร้าง เพื่อทดสอบฝั่งรายงาน ส่วนฝั่งบันทึกทดสอบด้วยการส่งจริงใน TC-G9-12 |

### 1.5 ข้อมูลทดสอบ

| ชุดข้อมูล | รายละเอียด |
|---|---|
| ไฟล์ภาพ | สร้างตอนรันในโฟลเดอร์ชั่วคราว (ไม่ commit): PNG 1 × 1 จริง (เขียนด้วย `zlib`) และ JPEG ขนาดเล็กจริง · ระบบตัดสินชนิดจากนามสกุล (REQUIREMENTS ข้อตัดสินใจ 3) ผลของ mock มาจากชื่อไฟล์ `a<cola>_f<fanta>_s<sprite>[_ต่อท้าย].ext` |
| ไฟล์ขนาดขอบ G2 | JPEG จริงต่อท้ายด้วยไบต์ศูนย์จนได้ 5,242,879 · 5,242,880 · 5,242,881 ไบต์ · สคริปต์ assert ขนาดด้วย `os.path.getsize` ก่อนส่ง |
| ชุด **B-R** (28 ไฟล์ ชุดปกติเดียว ≤ 30) | ไฟล์ของ TC-R1-1…TC-R4-6 · TC-PRI-1…5 · TC-MOCK-1…3 · TC-RES-1 ตามคอลัมน์ข้อมูล · ชื่อไม่ซ้ำกัน · แต่ละ TC ตัดสินจากแถวของตัวเองเท่านั้น |
| องค์ประกอบรายงาน | **OK** = `a8_f8_s8_*.jpg` · **WARN** = `a7_f6_s6_*.jpg` · **ALERT** = `a3_f3_s3_*.jpg` · **INVALID** = `a0_f0_s0_*.jpg` · **ERROR** = `a8_f8_s8_poison_*.jpg` · ส่งด้วย `staff1` (U1) เว้นแต่ระบุ |
| ตัวสร้าง P ของ G6 | PAUSE แล้ว SUBMIT-API ปกติ 30 × 6 ชุด (`a8_f8_s8_p001…p180.jpg`) → P = 180 · ส่งชุดทดสอบผ่าน API เพื่ออ่าน `Retry-After` |
| เหตุผลแก้ผล | `abcdefghi` (9) · `abcdefghij` (10) · `abcdefghijk` (11) · `ตู้ว่างมา` (9) · `ตู้ว่างมาก` (10) · `นับพลาดจริง` (11) — นับด้วย `len(s.strip())` ของ Python (= code point) ตรวจแล้วตรงตัวเลขในวงเล็บ |
| เหตุผลมีช่องว่างหัวท้าย (TC-G8-7) | สร้างในสคริปต์ด้วยนิพจน์ Python `" " * 3 + "abcdefghi" + " " * 2` (ช่องว่าง U+0020 หน้า 3 ตัว หลัง 2 ตัว) · ห้ามคัดลอกจากตารางหรือใช้สัญลักษณ์แทนช่องว่าง · สคริปต์ assert ก่อนกรอก: `len(raw) == 14` · `len(raw.strip()) == 9` · `raw[0] == raw[-1] == " "` · กรอกด้วย `fill()` ค่าเดียวกันทั้ง UI และ body ของ API |
| ชุดขอบวันที่ (TC-G9-10) | `a8_f8_s8_tz1.jpg` (OK) → SET-TS `2026-12-20T16:59:59Z` (= 2026-12-20 23:59:59 ไทย) · `a3_f3_s3_tz2.jpg` (ALERT) → SET-TS `2026-12-20T17:00:00Z` (= 2026-12-21 00:00:00 ไทย) · ทั้งสองส่งโดย `staff1` (U1) |
| ชุดรวมทุกสถานะ 2 เขต (TC-G11-3) | U1 (`staff1`): OK 3 · WARN 1 · ALERT 1 · INVALID 2 · ERROR 1 → total 8 · d 5 · 60.0 · U2 (`staff2`): OK 2 · ALERT 1 · INVALID 1 · ERROR 1 → total 5 · d 3 · 2/3 = 66.7 (ชื่อไฟล์ตามองค์ประกอบรายงาน ต่อท้าย `_c1…` ไม่ซ้ำกัน) |
| ไฟล์ผลเทรน (TC-QUAL-2/3) | `results/train/`: `split.json` · `train-config.json` · `train-log.csv` · `val-log.csv` · `model-card.json` · `data.yaml` · `val_predictions.jsonl` · asset `best.pt` `baseline.pt` (จาก Release หรือ `train/weights/`) · Test Set ของ Dataset `soda-bottles` รุ่น 4 (216 ภาพ ในโฟลเดอร์ `test/images/` ของไฟล์ที่ดาวน์โหลด) ใช้คำนวณ sha256 เพื่อเทียบ |

### 1.6 แหล่งของค่าขอบ (อ่านจากเอกสารจริง ไม่เดา)

| กติกา | ค่าที่ใช้ใน TC | ที่มา |
|---|---|---|
| R1 | T 9 · 10 · 11 · 19 · 20 · 21 → ALERT · WARN · WARN · WARN · OK · OK | REQUIREMENTS BR-R1 · โจทย์ §5 ตารางค่าขอบ · โจทย์ §9 |
| R2 | `a12_f12_s0` · `s1` · `s2` → ALERT · WARN · WARN | REQUIREMENTS BR-R2 · โจทย์ §5 · §9 (TC-R2-1) |
| R3 | `a12_f12_s1` · `s2` · `s3` · `s4` → WARN · WARN · OK · OK | REQUIREMENTS BR-R3 · โจทย์ §9 |
| R4 | T 0 · 1 · 2 · 44 · 45 · 46 → INVALID · ALERT · ALERT · OK · OK · INVALID | REQUIREMENTS BR-R4 · โจทย์ §5 · §9 |
| G7 | `a0_f0_s0` → INVALID · `a30_f15_s1` → INVALID · `a3_f3_s3` → ALERT | REQUIREMENTS BR-G7 · โจทย์ §5 "เมื่อหลายกติกาชนกัน" · §9 |
| Mock | ชื่อไม่ตรงรูปแบบ = `a8_f8_s8` · ค่าเกิน 999 = ไม่ตรงรูปแบบ | โจทย์ §4 รูปแบบจำลอง · REQUIREMENTS ข้อตัดสินใจ 2 |
| G1 | 0 · 1 · 2 · 29 · 30 · 31 รูป | REQUIREMENTS BR-G1 · โจทย์กลาง G1 |
| G2 | 5 × 1024 × 1024 = 5,242,880 ไบต์ (± 1) · `.png` `.jpg` รับ · `.gif` `.webp` `.pdf` ปฏิเสธ | REQUIREMENTS BR-G2 · โจทย์กลาง G2 |
| G3 | ชุดด่วน 4 · 5 รับ · 6 ปฏิเสธ | REQUIREMENTS BR-G3 · โจทย์กลาง G3 |
| G4 | ด่วนติดกัน 3 → ด่วนต่อได้ · 4 → ถัดไปปกติ · ไม่มีปกติรอ → ไม่จำกัด · ฉาก V9 (ปกติ 10 + ด่วน 5 + 5) | REQUIREMENTS BR-G4 · โจทย์กลาง G4 และ V9 |
| G5 | สูงสุด 3 ครั้ง · `fail2` → ผลปกติ attempts 3 · `poison` → ERROR attempts 3 | REQUIREMENTS BR-G5 · ข้อกำหนดเว็บ ส่วน 3 |
| G6 | P + n = 199 · 200 รับ · 201 → 429 `Retry-After` 60 · 208 → 60 · 209 → 120 · 216 → 120 · 217 → 180 (สูตร max(60, ⌈(P + n − 200) ÷ 8⌉ × 60) คำนวณซ้ำแล้ว) | REQUIREMENTS BR-G6 · โจทย์กลาง G6 |
| G8 | เหตุผล 9 → ปฏิเสธ · 10 · 11 → รับ · นับ code point หลังตัดช่องว่าง | REQUIREMENTS BR-G8 · โจทย์กลาง G8 และหมายเหตุใต้ตาราง G |
| G9 | 1·7·8 → 6.3 · 2·1·0 → 66.7 · ตัวหาร 0 → `NA` · ไม่นับ INVALID/ERROR · ใช้สถานะหลังแก้ | REQUIREMENTS BR-G9 |
| G10 | 82/137 → 59.9 แดง · 3/5 → 60.0 ไม่แดง · 83/138 → 60.1 ไม่แดง · เกณฑ์ < 60.0 | REQUIREMENTS BR-G10 · โจทย์ §5 "เกณฑ์สีแดง" |
| G11 | `date,unit,total,ok,warn,alert,invalid,error,ok_rate` | REQUIREMENTS BR-G11 · โจทย์กลาง G11 |
| G12 | ตารางสิทธิ์ 4 บัญชี · ไม่มีสิทธิ์ → `/login` หรือ 403 | REQUIREMENTS BR-G12 · ข้อกำหนดเว็บ ส่วน 4 |
| วันที่ | 2026-12-20T16:59:59Z → 2026-12-20 · 17:00:00Z → 2026-12-21 · ส่งจริงช่วง 17:00:00Z–23:59:59Z → วันที่ไทย = วันที่ UTC + 1 | REQUIREMENTS NFR-11 · FR-04 · TEST-DATA TC-G9-10 |
| เทรน | `yolo11s.pt` · Training Set 1,547 · Validation Set 486 · ห้ามใช้ Test Set 216 · ≥ 10 epoch · ช่วง `train` ≤ 60 นาที · `baseline.pt` = จบ epoch 3 · `best.pt` และ `conf_threshold` เลือกจาก validation เท่านั้น | REQUIREMENTS FR-17 · โจทย์ §2 · §3 · โจทย์กลาง "รูปแบบไฟล์" (`split.json` · `train-config.json` · `train-log.csv` · `val-log.csv` · `model-card.json`) · K5 · K6 |
| SEED | int(sha256(`btmz8o4n23gt`)[:8], 16) = 4000224726 (คำนวณซ้ำด้วย Python) | โจทย์กลาง "ค่าที่ได้จาก nonce" · REQUIREMENTS ส่วนหัว |
| คุณภาพ | 50.0 · 11.8 · 3.8 จากตัวอย่าง 4 ภาพ | โจทย์ §6 · TEST-DATA §5 |

### 1.7 ลำดับการรันและการพึ่งพา

| ลำดับ | ไฟล์ | กลุ่ม | หมายเหตุ |
|---|---|---|---|
| 1 | `test_access.py` | TC-SYS-1 → TC-AUTH-* → TC-SYS-2/3 → TC-G12-1…13 → TC-G8-* | SYS-1 ไม่ผ่าน = หยุดรันทั้งชุด (ระบบไม่พร้อม) |
| 2 | `test_rules.py` | ชุด B-R ครั้งเดียว → ตรวจ 28 TC | ใช้ Dispatcher ทำงานปกติ |
| 3 | `test_queue.py` | G1 → G2 → G3 → G4 → RES-3 → OUT-1 → G5 → G6 (G6-1 · G6-3 แยก RESET · G6-2 → G6-4 → G6-6 → G6-7 → G6-9 → G6-5 → G6-8) → TEL-1 → RES-2 → LB-1 → LB-4 → LB-2 → LB-3 · KEY-1/2 | G6 ที่ "ต่อจาก TC-G6-2" ต้องรันตามลำดับนี้ (ชุดที่ถูกปฏิเสธไม่เปลี่ยน P) |
| 4 | `test_report.py` | RPT-1 → G10-2 → G11-2 → RPT-2 → G9-6 → G9-7 → G9-1 → G9-2 → G9-3 → G11-3 → G9-4 → G9-5 → G9-8 → G9-11 → G9-9 → G10-1 → G10-3 → G9-10 → RPT-3 → G11-1 → QUAL-1/2/3 | G11-2 ต้องรันก่อน G9-6 (ข้อมูล G10-2 ยังไม่ถูกแก้) · G9-5 และ G9-8 ต่อจาก G9-4 · G11-3 เริ่มด้วย RESET ของตัวเอง (ไม่พึ่งรอบอื่น) |
| 4b | `test_report.py -m tz_window` | TC-G9-12 | รันแยกตามเวลาที่ตั้งไว้ในช่วง 00:10–06:50 เวลาไทย (หัวข้อ 1.3) · ไม่อยู่ในชุดหลัก |
| 5 | ทั้งชุด | TC-BUG-1 แล้ว TC-BUG-2 | รันหลังรอบปกติผ่าน Exit Criteria ข้อ 1 และข้อ 8 แล้วเท่านั้น |

### 1.8 การบันทึกผล หลักฐาน ระดับความรุนแรง และการจัดสาเหตุ

| เรื่อง | ข้อกำหนด |
|---|---|
| ผลรายข้อ | `PASS` · `FAIL` · `BLOCKED` (สภาพแวดล้อมไม่พร้อม เช่นไม่มี `docker compose` หรือไม่มีไฟล์ผลเทรน) · บันทึกใน `test/TEST-REPORT.md` พร้อมค่าที่อ่านได้จริง |
| GIF | 1 ไฟล์ต่อ TC ที่ `evidence/gif/<รหัส TC>.gif` · 10 fps · กว้าง 960 px · ≤ 3 MB · ≤ 20 วินาที (เพดานของโจทย์กลาง) · งบรวม GIF ของ TC ≤ 75 MB (เผื่อ 15 MB ให้ฉาก GPU 3 ไฟล์ในเพดานรวม 90 MB) → 129 ไฟล์ เฉลี่ย ≤ 0.58 MB · ข้อ UI อัดจากเบราว์เซอร์จริงและไฮไลต์แถวที่ตรวจ · ข้อ API แสดง "การ์ดหลักฐาน" (คำขอ · รหัส · header · ค่าที่ assert) ในเบราว์เซอร์แล้วอัด |
| ระดับความรุนแรง | **Critical** = ระบบเปิด/ล็อกอินไม่ได้ · สถานะผิดที่ค่าขอบ R1–R4/G7 · ข้อมูลรั่วข้ามเขตหรือข้ามบทบาท · ชุดที่ถูกปฏิเสธมีแถวถูกบันทึก · **High** = G1–G6 · G8 · G9 ผิดที่ค่าขอบ · Failover ล้ม · **Medium** = G10 สี · G11 CSV · telemetry · build-stamp · **Low** = ข้อความหรือการแสดงผลที่ไม่กระทบค่า |
| จัดสาเหตุ (D4b) | **เว็บผิด** = ผลจริงขัดกับ REQUIREMENTS/โจทย์ · **แผนผิด** = ผลคาดหวังในเอกสารนี้ขัดกับ REQUIREMENTS/โจทย์ (แก้แผนแล้วรันซ้ำ) · **สคริปต์ผิด** = selector · การรอ · ข้อมูลที่สร้างผิด (แก้สคริปต์แล้วรันซ้ำ) · ข้อที่ล้มต้องรันซ้ำ 2 ครั้งก่อนสรุป |

---

## 2. ตาราง Test Case (129 ข้อ)

สรุป: Must **115** · Should **11** · Could **3** · UI **97** · API **32** · `test_rules.py` 30 · `test_queue.py` 45 · `test_access.py` 30 · `test_report.py` 24 (นับจากคอลัมน์ในตารางด้วยสคริปต์ ไม่ใช่นับมือ)

Test Case ขั้นต่ำของโจทย์ §9 ครบ 20 ข้อ: TC-R1-1…6 · TC-R2-1 · TC-R3-1…4 · TC-R4-1…6 · TC-PRI-1 · TC-PRI-2 · TC-MOCK-1 (อยู่ในหัวข้อ 2.1) · เพิ่ม TC-R2-2/3 ให้ R2 ครบ 3 จุด · ประเภท **API** หมายถึงตรวจผ่าน HTTP/ไฟล์/ฐานข้อมูลโดยไม่ผ่านหน้าจอ

### 2.1 กติกาสถานะ R1–R4 · G7 · Mock (ชุด B-R) (28 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-R1-1 | R1 T = 9 ต่ำกว่าเส้น 10 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a3_f3_s3.jpg` (T 9 · N 3) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-R1-2 | R1 T = 10 เท่าเส้น 10 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a4_f3_s3.jpg` (T 10 · N 3) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-3 | R1 T = 11 สูงกว่าเส้น 10 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a5_f3_s3.jpg` (T 11 · N 3) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-4 | R1 T = 19 ต่ำกว่าเส้น 20 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a7_f6_s6.jpg` (T 19 · N 6) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-5 | R1 T = 20 เท่าเส้น 20 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a8_f6_s6.jpg` (T 20 · N 6) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R1-6 | R1 T = 21 สูงกว่าเส้น 20 | FR-07 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a9_f6_s6.jpg` (T 21 · N 6) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R2-1 | R2 ยี่ห้อหมด N = 0 (ขั้นต่ำของโจทย์) | FR-07 · BR-R2 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s0.jpg` (T 24 · N 0) | `data-status="ALERT"` (ทั้งที่ R1 = OK) | Must | UI | `test_rules.py` |
| TC-R2-2 | R2 N = 1 เท่าเส้นตามตารางโจทย์ (ไม่เข้า R2) | FR-07 · BR-R2 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s1.jpg` (T 25 · N 1) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R2-3 | R2 N = 2 สูงกว่าเส้น | FR-07 · BR-R2 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s2.jpg` (T 26 · N 2) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R3-1 | R3 N = 1 ยี่ห้อใกล้หมด | FR-07 · BR-R3 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s1_b.jpg` (T 25 · N 1) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R3-2 | R3 N = 2 ต่ำกว่าเส้น N = 3 | FR-07 · BR-R3 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s2_b.jpg` (T 26 · N 2) | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R3-3 | R3 N = 3 เท่าเส้น | FR-07 · BR-R3 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s3.jpg` (T 27 · N 3) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R3-4 | R3 N = 4 สูงกว่าเส้น | FR-07 · BR-R3 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s4.jpg` (T 28 · N 4) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R4-1 | R4 T = 0 ต่ำกว่าเส้น T = 1 | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a0_f0_s0.jpg` (T 0 · N 0) | `data-status="INVALID"` | Must | UI | `test_rules.py` |
| TC-R4-2 | R4 T = 1 เท่าเส้น (ใช้ R1 · R2) | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a1_f0_s0.jpg` (T 1 · N 0) | `data-status="ALERT"` (ไม่ใช่ `INVALID`) | Must | UI | `test_rules.py` |
| TC-R4-3 | R4 T = 2 สูงกว่าเส้น T = 1 | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a1_f1_s0.jpg` (T 2 · N 0) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-R4-4 | R4 T = 44 ต่ำกว่าเส้น T = 45 | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a20_f18_s6.jpg` (T 44 · N 6) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R4-5 | R4 T = 45 เท่าเส้น | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a20_f19_s6.jpg` (T 45 · N 6) | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R4-6 | R4 T = 46 สูงกว่าเส้น | FR-07 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a20_f20_s6.jpg` (T 46 · N 6) | `data-status="INVALID"` | Must | UI | `test_rules.py` |
| TC-PRI-1 | G7 R2 ชน R4 (ขั้นต่ำของโจทย์) | FR-07 · BR-G7 · BR-R2 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a0_f0_s0_pri.jpg` (T 0 · N 0) | `data-status="INVALID"` (ไม่ใช่ `ALERT`) | Must | UI | `test_rules.py` |
| TC-PRI-2 | G7 R1/R3 ชน R4 (ขั้นต่ำของโจทย์) | FR-07 · BR-G7 · BR-R3 · BR-R4 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a30_f15_s1.jpg` (T 46 · N 1) | `data-status="INVALID"` (ไม่ใช่ `WARN`) | Must | UI | `test_rules.py` |
| TC-PRI-3 | G7 R1 `ALERT` เหนือกว่า | FR-07 · BR-G7 · BR-R1 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a3_f3_s3_pri.jpg` (T 9 · N 3) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-PRI-4 | G7 R1 `OK` แต่ R3 ดันเป็น `WARN` | FR-07 · BR-G7 · BR-R1 · BR-R3 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a12_f12_s2_pri.jpg` (T 26 · N 2) | `data-status="WARN"` (ไม่ลดเป็น `OK`) | Must | UI | `test_rules.py` |
| TC-PRI-5 | G7 R1 `WARN` ชน R2 `ALERT` | FR-07 · BR-G7 · BR-R1 · BR-R2 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a15_f0_s0_pri.jpg` (T 15 · N 0) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-MOCK-1 | Mock ชื่อไฟล์ไม่ตรงรูปแบบ (ขั้นต่ำของโจทย์) | FR-15 · FR-07 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `cooler.jpg` (ค่าตั้งต้น 8 · 8 · 8) | `data-status="OK"` · ช่อง Cola/Fanta/Sprite = 8/8/8 · T = 24 | Must | UI | `test_rules.py` |
| TC-MOCK-2 | Mock ชื่อไฟล์มีข้อความต่อท้าย | FR-15 · FR-07 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a9_f7_s5_a.jpg` (T 21 · N 5) | `data-status="OK"` · 9/7/5 · T = 21 | Must | UI | `test_rules.py` |
| TC-MOCK-3 | Mock ค่าในชื่อเกิน 999 (ข้อตัดสินใจ 5.2) | FR-15 · FR-07 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a1000_f1_s1.jpg` | ถือว่าไม่ตรงรูปแบบ → 8/8/8 · `data-status="OK"` | Could | UI | `test_rules.py` |
| TC-RES-1 | แสดงจำนวนขวด 3 ยี่ห้อและ T ในแถวผล | FR-08 · FR-06 · FR-07 | RESET · `staff1` (U1) | SUBMIT-UI(`staff1`, ชุด **B-R** ปกติ) → WAIT-FINAL → `staff1` เปิด `/results` → อ่าน ROW(ไฟล์) | `a9_f7_s5.jpg` (ตัวอย่างในโจทย์ §4) | แถวแสดง Cola 9 · Fanta 7 · Sprite 5 · T 21 · `data-status="OK"` · `data-attempts="1"` · `data-upstream` และ `data-request-id` ไม่ว่าง · `data-unit="U1"` · `data-urgent="false"` | Must | UI | `test_rules.py` |

### 2.2 การรับชุด G1 · G2 · G3 (18 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G1-1 | ชุด 29 รูป (ต่ำกว่าขอบบน) | FR-03 · FR-04 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | 29 ไฟล์ `a8_f8_s8_01…29.jpg` | HTTP 201 · 29 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G1-2 | ชุด 30 รูป (เท่าขอบบน) + เวลา 60 วินาที | FR-03 · FR-04 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW · จับเวลาจากกด `submit-send` | 30 ไฟล์ `a8_f8_s8_01…30.jpg` | HTTP 201 · 30 `result-row` ใหม่ · ทุกแถวได้ `OK` · ครบทั้ง 30 แถวได้สถานะสุดท้ายภายใน 60 วินาที (NFR-06) | Must | UI | `test_queue.py` |
| TC-G1-3 | ชุด 31 รูป (เกินขอบบน) | FR-03 · BR-G1 | RESET · `staff1` | SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS | 31 ไฟล์ `a8_f8_s8_01…31.jpg` | ปฏิเสธทั้งชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G1-4 | ชุด 0 รูป (ต่ำกว่าขอบล่าง) | FR-03 · BR-G1 | RESET · `staff1` | กด `submit-send` โดยไม่เลือกไฟล์ → อ่าน `submit-error` → SUBMIT-API ที่ไม่มีส่วน `files` → COUNT-ROWS | 0 ไฟล์ | ปฏิเสธ · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G1-5 | ชุด 1 รูป (เท่าขอบล่าง) | FR-03 · FR-04 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_01.jpg` | HTTP 201 · 1 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G1-6 | ชุด 2 รูป (สูงกว่าขอบล่าง) | FR-03 · FR-04 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_01.jpg` · `a8_f8_s8_02.jpg` | HTTP 201 · 2 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G2-1 | ไฟล์ 5,242,879 ไบต์ (ต่ำกว่าเส้น) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_size_a.jpg` = 5,242,879 ไบต์ (JPEG จริง + ไบต์ศูนย์ต่อท้าย) | HTTP 201 · 1 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G2-2 | ไฟล์ 5,242,880 ไบต์ = 5 × 1024 × 1024 (เท่าเส้น) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_size_b.jpg` = 5,242,880 ไบต์ | HTTP 201 · 1 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G2-3 | ไฟล์ 5,242,881 ไบต์ (เกินเส้น) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS | `a8_f8_s8_size_c.jpg` = 5,242,881 ไบต์ | ปฏิเสธทั้งชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G2-4 | ชุดผสม: รูปเกินขนาด 1 รูปทำให้ทั้งชุดตก (atomic) | FR-03 · FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS | `a8_f8_s8_m1…m4.jpg` (ปกติ) + `a8_f8_s8_size_c.jpg` (5,242,881 ไบต์) | ปฏิเสธทั้งชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) · ไม่มีแถว `m1…m4` | Must | UI | `test_queue.py` |
| TC-G2-5 | ชนิด `.png` รับ | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_x.png` (PNG จริง) | HTTP 201 · 1 `result-row` ใหม่ · ทุกแถวได้ `OK` | Must | UI | `test_queue.py` |
| TC-G2-6 | ชนิด `.gif` ปฏิเสธ | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS | `a8_f8_s8_x.gif` | ปฏิเสธทั้งชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G2-7 | ชนิด `.webp` และ `.pdf` ปฏิเสธ (แยก 2 ชุด) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS (ทำ 2 รอบ) | `a8_f8_s8_x.webp` · `a8_f8_s8_x.pdf` | ปฏิเสธทั้ง 2 ชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G2-8 | นามสกุล `.jpeg` และตัวพิมพ์ใหญ่ `.JPG` รับ (ข้อตัดสินใจ 5.3) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_y.jpeg` · `a8_f8_s8_z.JPG` (ชุดเดียว) | HTTP 201 · 2 `result-row` ใหม่ · ทุกแถวได้ `OK` | Should | UI | `test_queue.py` |
| TC-G3-1 | ชุดด่วน 4 รูป (ต่ำกว่าเส้น) | FR-03 · FR-08 · BR-G3 | RESET · `staff1` | ติ๊ก `submit-urgent` → SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_u1…u4.jpg` | HTTP 201 · 4 `result-row` ใหม่ · ทุกแถวได้ `OK` · ทุกแถว `data-urgent="true"` | Must | UI | `test_queue.py` |
| TC-G3-2 | ชุดด่วน 5 รูป (เท่าเส้น) | FR-03 · FR-08 · BR-G3 | RESET · `staff1` | ติ๊ก `submit-urgent` → SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_u1…u5.jpg` | HTTP 201 · 5 `result-row` ใหม่ · ทุกแถวได้ `OK` · ทุกแถว `data-urgent="true"` | Must | UI | `test_queue.py` |
| TC-G3-3 | ชุดด่วน 6 รูป (เกินเส้น) | FR-03 · BR-G3 | RESET · `staff1` | ติ๊ก `submit-urgent` → SUBMIT-UI → อ่าน `submit-error` → COUNT-ROWS → SUBMIT-API ชุดเดิม (อ่านรหัส HTTP) → COUNT-ROWS (API ส่ง `urgent=true`) | `a8_f8_s8_u1…u6.jpg` | ปฏิเสธทั้งชุด · `submit-error` มีข้อความ · API ตอบ 422 (DESIGN §3 ขั้น 2) · COUNT-ROWS = 0 (ไม่บันทึกแถวใด) | Must | UI | `test_queue.py` |
| TC-G3-4 | ชุดปกติ 6 รูปไม่ติดเพดานด่วน | FR-03 · FR-08 · BR-G3 | RESET · `staff1` | ไม่ติ๊ก `submit-urgent` → SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_n1…n6.jpg` | HTTP 201 · 6 `result-row` ใหม่ · ทุกแถวได้ `OK` · ทุกแถว `data-urgent="false"` | Must | UI | `test_queue.py` |

### 2.3 Dispatcher และคิว G4 · G5 · G6 · Outbox · Telemetry · LB (27 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G4-1 | ลำดับ 4 : 1 ปกติ 10 + ด่วน 5 + 5 (ฉาก V9) | FR-05 · BR-G4 | RESET → PAUSE · `staff1` | SUBMIT-API ปกติ 10 → ด่วน 5 → ด่วน 5 (ตามลำดับนี้) → RESUME → WAIT-FINAL → เรียงแถวตาม `data-seq` | ปกติ `a8_f8_s8_n01…n10.jpg` · ด่วน `a8_f8_s8_u01…u05.jpg` แล้ว `u06…u10.jpg` | `u01–u04` = seq 1–4 (ด่วนติดกัน 3 แล้วถัดไปยังเป็นด่วน u04 ได้) · `n01` = 5 · `u05–u08` = 6–9 · `n02` = 10 · `u09` = 11 · `u10` = 12 · `n03…n10` = 13–20 · ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ · ด่วนทุกรายการ seq < 13 (seq ของ `n03`) | Must | API | `test_queue.py` |
| TC-G4-2 | ไม่มีปกติรอ ด่วนติดกันเกิน 4 ได้ | FR-05 · BR-G4 | RESET → PAUSE · `staff1` | SUBMIT-API ด่วน 5 × 3 ชุด → RESUME → WAIT-FINAL | `a8_f8_s8_u01…u15.jpg` (ด่วนทั้งหมด) | `data-seq` 1–15 เป็นด่วนทั้งหมด เรียงตามเวลาที่รับ (`u01` = 1 … `u15` = 15) | Must | API | `test_queue.py` |
| TC-G4-3 | ด่วนหมดแล้วกลับไปปกติตามเวลาที่รับ | FR-05 · BR-G4 | RESET → PAUSE · `staff1` | SUBMIT-API ปกติ 3 → ด่วน 5 → RESUME → WAIT-FINAL | `a8_f8_s8_n1…n3.jpg` · `a8_f8_s8_u1…u5.jpg` | `u1–u4` = 1–4 · `n1` = 5 · `u5` = 6 · `n2` = 7 · `n3` = 8 | Must | API | `test_queue.py` |
| TC-G4-4 | `data-seq` ไม่ซ้ำ ไม่ข้าม และเริ่ม 1 ใหม่หลัง reset | FR-05 · FR-15 · BR-G4 | ต่อจาก TC-G4-1 | อ่าน `data-seq` ทุกแถว → RESET → SUBMIT-API ปกติ 1 รูป → WAIT-FINAL | แถวของ TC-G4-1 · `a8_f8_s8_s1.jpg` | เซต seq ของ TC-G4-1 = {1…20} พอดี (ไม่ซ้ำ ไม่ข้าม) · หลัง reset แถวใหม่ `data-seq="1"` | Must | API | `test_queue.py` |
| TC-RES-3 | แถวที่ยังไม่ถูกหยิบ: seq ว่าง attempts 0 | FR-04 · FR-05 · FR-08 | RESET → PAUSE · `staff1` | SUBMIT-UI ปกติ 2 รูป → เปิด `/results` → RESUME → WAIT-FINAL → reload | `a8_f8_s8_q1.jpg` · `a8_f8_s8_q2.jpg` | ก่อน RESUME: `data-status="QUEUED"` · `data-seq=""` · `data-attempts="0"` · หลังจบ: seq ∈ {1, 2} · `data-attempts="1"` · `OK` | Must | UI | `test_queue.py` |
| TC-OUT-1 | Outbox: 1 แถวต่อภาพ พร้อมเขต ด่วน วันที่ไทย และไบต์ภาพ | FR-04 · BR-G1 | RESET → PAUSE · `staff2` (U2) | SUBMIT-API ปกติ 3 รูป → `GET /api/results` (staff2) → DB(`items` · `item_blobs`) → RESUME → WAIT-FINAL | `a9_f7_s5_o1.jpg` · `a8_f8_s8_o2.png` · `a3_f3_s3_o3.jpg` | 3 แถว `QUEUED` · `data-unit="U2"` · `data-urgent="false"` · `submitted_date` = วันนี้ตาม Asia/Bangkok · ขนาด blob = ขนาดไฟล์ที่ส่ง · หลังจบได้ `OK` `OK` `ALERT` | Must | API | `test_queue.py` |
| TC-RES-2 | `/results` หน้าเดียว ≥ 300 แถว ใหม่อยู่บน ≤ 3 วินาที | FR-08 | RESET · `staff1` (Dispatcher ทำงาน) | SUBMIT-API 10 ชุด × 30 (WAIT-FINAL ทุก 5 ชุด เพื่อให้ P ≤ 200) → เปิด `/results` จับเวลาจน 300 แถวแสดง | `a8_f8_s8_r001…r300.jpg` | `result-row` = 300 ในหน้าเดียว ไม่มีตัวแบ่งหน้า · แถวบนสุด `data-item="a8_f8_s8_r300.jpg"` แถวล่างสุด `r001` · โหลดเสร็จ ≤ 3,000 ms (NFR-10) | Must | UI | `test_queue.py` |
| TC-G5-1 | ไม่ล้ม ได้ผลครั้งแรก | FR-06 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_g5.jpg` | `OK` · `data-attempts="1"` | Must | UI | `test_queue.py` |
| TC-G5-2 | `fail2` ล้ม 2 ครั้ง สำเร็จครั้งที่ 3 | FR-06 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f6_s6_fail2.jpg` (T 20) | `OK` · `data-attempts="3"` · `data-seq` มีค่าเดียว (ลองซ้ำไม่หยิบใหม่) | Must | UI | `test_queue.py` |
| TC-G5-3 | `poison` ล้ม 3 ครั้ง → `ERROR` ไม่มีครั้งที่ 4 | FR-06 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW → รออีก 5 วินาที → อ่านซ้ำ · DB(`attempts`) | `a8_f8_s8_poison.jpg` | `ERROR` · `data-attempts="3"` และยังเป็น 3 หลังรอ · ตาราง `attempts` ของรายการนี้ = 3 แถว | Must | UI | `test_queue.py` |
| TC-G5-4 | ชุดผสม: รายการล้มไม่กระทบรายการอื่น (ฉาก V10) | FR-06 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → นับ ROW | `a8_f8_s8_p1.jpg` · `a3_f3_s3_p2.jpg` · `a8_f8_s8_poison_p3.jpg` · `a12_f12_s0_fail2_p4.jpg` | `OK` (attempts 1) · `ALERT` (1) · `ERROR` (3) · `ALERT` (3) ตามลำดับ | Must | UI | `test_queue.py` |
| TC-G6-1 | P + n = 199 รับ | FR-19 · FR-13 · BR-G6 | RESET → PAUSE · `staff1` · สร้าง P = 180 ด้วย SUBMIT-API ปกติ 30 × 6 ชุด | SUBMIT-API ปกติ 19 รูป → `admin1` เปิด `/telemetry` | P 180 + n 19 (`a8_f8_s8_p181…p199.jpg`) | HTTP 201 · `telemetry-pending` = 199 | Must | API | `test_queue.py` |
| TC-G6-2 | P + n = 200 รับ | FR-19 · FR-13 · BR-G6 | RESET → PAUSE · `staff1` · P = 180 | SUBMIT-API ปกติ 20 รูป → `admin1` เปิด `/telemetry` | P 180 + n 20 (`a8_f8_s8_p181…p200.jpg`) | HTTP 201 · `telemetry-pending` = 200 | Must | API | `test_queue.py` |
| TC-G6-3 | P + n = 201 ได้ 429 | FR-19 · FR-03 · BR-G6 | RESET → PAUSE · `staff1` · P = 180 | SUBMIT-API ปกติ 21 รูป → อ่าน header → SUBMIT-UI ชุดเดิม → อ่าน `submit-error` → COUNT-ROWS → `/telemetry` | P 180 + n 21 (`a8_f8_s8_p181…p201.jpg`) | HTTP **429** · `Retry-After: 60` · `submit-error` มีข้อความ · 0 แถวใหม่ · `telemetry-pending` = 180 | Must | API | `test_queue.py` |
| TC-G6-4 | P = 200 แล้วเขตอื่นส่ง 1 รูป ได้ 429 (P นับทั้งระบบ) | FR-19 · BR-G6 | ต่อจาก TC-G6-2 (P = 200) | `staff2` SUBMIT-API ปกติ 1 รูป | P 200 + n 1 = 201 | HTTP 429 · `Retry-After: 60` · 0 แถวใหม่ | Must | API | `test_queue.py` |
| TC-G6-5 | ชุดด่วนไม่นับและไม่ถูก 429 | FR-19 · FR-13 · BR-G6 · BR-G3 | ต่อจาก TC-G6-2 (P = 200) | SUBMIT-API ด่วน 5 รูป → `/telemetry` | `a8_f8_s8_uq1…uq5.jpg` (`urgent=true`) | HTTP 201 · 5 แถว `data-urgent="true"` · `telemetry-pending` ยัง = 200 | Must | API | `test_queue.py` |
| TC-G6-6 | P + n = 208 → `Retry-After: 60` | FR-19 · BR-G6 | ต่อจาก TC-G6-2 (P = 200) | SUBMIT-API ปกติ 8 รูป | P 200 + n 8 | HTTP 429 · `Retry-After: 60` (⌈8 ÷ 8⌉ × 60) | Must | API | `test_queue.py` |
| TC-G6-7 | P + n = 209 → `Retry-After: 120` | FR-19 · BR-G6 | ต่อจาก TC-G6-2 (P = 200) | SUBMIT-API ปกติ 9 รูป | P 200 + n 9 | HTTP 429 · `Retry-After: 120` (⌈9 ÷ 8⌉ × 60) | Must | API | `test_queue.py` |
| TC-G6-8 | เพดานคืนค่าเมื่องานเสร็จ | FR-19 · BR-G6 | ต่อจาก TC-G6-2 | RESUME → WAIT-FINAL (`telemetry-pending` = 0) → SUBMIT-API ปกติ 30 รูป | P 0 + n 30 | HTTP 201 · 30 แถวใหม่ | Must | API | `test_queue.py` |
| TC-G6-9 | สูตร `Retry-After` ที่ 216 และ 217 | FR-19 · BR-G6 | ต่อจาก TC-G6-2 (P = 200) | SUBMIT-API ปกติ 16 รูป แล้ว 17 รูป | P 200 + n 16 · P 200 + n 17 | 429 `Retry-After: 120` · 429 `Retry-After: 180` | Should | API | `test_queue.py` |
| TC-TEL-1 | `telemetry-pending` นับเฉพาะปกติทั้ง 2 เขต · `upstream-row` ครบแอตทริบิวต์ | FR-13 · BR-G6 | RESET → PAUSE | `staff1` ปกติ 7 + ด่วน 3 · `staff2` ปกติ 4 → `admin1` `/telemetry` → RESUME → WAIT-FINAL → reload | `a8_f8_s8_t01…t07.jpg` · `a8_f8_s8_tu1…tu3.jpg` · `a8_f8_s8_t08…t11.jpg` | ก่อน RESUME `telemetry-pending` = 11 · `upstream-row` 2 แถว มี `data-upstream` ไม่ว่าง `data-state` ∈ {up, down} `data-count` = 0 · หลังจบ pending = 0 · ผลรวม `data-count` = 14 | Should | UI | `test_queue.py` |
| TC-LB-1 | `least_conn` กระจายไป 2 upstream (ฉาก V15) | FR-18 · FR-13 · FR-06 | RESET · `staff1` · `admin1` | SUBMIT-API 30 รูป → WAIT-FINAL → `admin1` `/telemetry` → อ่านบรรทัดใหม่ของ `logs/nginx_access.log` | `a8_f8_s8_lb01…lb30.jpg` | `upstream-row` 2 แถว · `data-count` > 0 ทั้งคู่ · ผลรวม = 30 · ล็อกมี `upstream_addr` ต่างกัน ≥ 2 ค่า | Must | UI | `test_queue.py` |
| TC-LB-2 | Failover: หยุด `mock-ai-1` แล้วงานไม่ `ERROR` (ฉาก V16) | FR-18 · FR-06 · FR-13 | RESET · `staff1` · มีสิทธิ์สั่ง `docker compose` | `docker compose stop mock-ai-1` → รอ 10 วินาที → SUBMIT-API 20 รูป → WAIT-FINAL → `/telemetry` · teardown: `docker compose start mock-ai-1` เสมอ | `a8_f8_s8_fo01…fo20.jpg` | 20 / 20 ได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` (`OK`) · แถว upstream ของ `mock-ai-1` `data-state="down"` ภายใน 35 วินาทีหลังหยุด | Must | API | `test_queue.py` |
| TC-LB-3 | เปิด `mock-ai-1` กลับแล้วได้งานอีก | FR-18 · FR-13 | ต่อจาก TC-LB-2 | `docker compose start mock-ai-1` → รอ 15 วินาที (เกิน `fail_timeout=10s`) → SUBMIT-API 20 รูป → WAIT-FINAL → `/telemetry` | `a8_f8_s8_fb01…fb20.jpg` | `data-count` ของทั้ง 2 upstream เพิ่มขึ้น · 20 / 20 `OK` | Must | API | `test_queue.py` |
| TC-LB-4 | รูปแบบล็อก NGINX `hw` และ `request_id` ตรงกับผล | FR-18 · FR-06 | ต่อจาก TC-LB-1 | อ่านบรรทัดใหม่ของ `logs/nginx_access.log` → ค้น `data-request-id` 3 แถวแรกในล็อก | บรรทัดที่ `$uri` = `/v1/count` | ทุกบรรทัดมี 9 ช่องคั่น `\|` ตามลำดับ `request_id\|msec\|upstream_addr\|upstream_response_time\|request_time\|status\|request_method\|uri\|hw-75a-btmz8o` · `request_id` 32 ตัวฐาน 16 · พบ `data-request-id` ทั้ง 3 ในล็อก | Must | API | `test_queue.py` |
| TC-KEY-1 | NGINX ไม่มี `Authorization` → 401 | FR-18 · FR-06 | เรียกจากในเครือข่าย compose (`docker compose exec`) | `POST http://nginx:8080/v1/count` ไม่มี header `Authorization` | ไฟล์ `a8_f8_s8.jpg` | HTTP 401 | Must | API | `test_queue.py` |
| TC-KEY-2 | NGINX key ผิด → 401 | FR-18 · FR-06 | เหมือน TC-KEY-1 | `POST http://nginx:8080/v1/count` + `Authorization: Bearer wrong` | ไฟล์ `a8_f8_s8.jpg` | HTTP 401 | Must | API | `test_queue.py` |

### 2.4 การแก้ผลและประวัติ G8 (11 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G8-1 | เหตุผล 9 ตัวอักษร (ต่ำกว่าเส้น) | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `abcdefghi` (9) | ปฏิเสธ · `override-error` แสดง · `data-status` ยัง `WARN` · `POST /api/override` เหตุผลเดียวกันได้ 422 · `overrides` 0 แถว | Must | UI | `test_access.py` |
| TC-G8-2 | เหตุผล 10 ตัวอักษร (เท่าเส้น) + บันทึกประวัติครบ | FR-09 · FR-10 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `abcdefghij` (10) | รับ · `data-status="OK"` · `data-original-status="WARN"` · `overrides` +1 แถว · แถว `overrides`: ก่อน `WARN` · หลัง `OK` · ผู้แก้ `reviewer1` · เวลาไม่ว่าง · เหตุผล `abcdefghij` | Must | UI | `test_access.py` |
| TC-G8-3 | เหตุผล 11 ตัวอักษร (สูงกว่าเส้น) | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `abcdefghijk` (11) | รับ · `data-status="OK"` · `data-original-status="WARN"` · `overrides` +1 แถว | Must | UI | `test_access.py` |
| TC-G8-4 | ภาษาไทย 9 code point | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `ตู้ว่างมา` (9) | ปฏิเสธ · `override-error` แสดง · `data-status` ยัง `WARN` · `POST /api/override` เหตุผลเดียวกันได้ 422 · `overrides` 0 แถว | Must | UI | `test_access.py` |
| TC-G8-5 | ภาษาไทย 10 code point (สระ/วรรณยุกต์นับ 1) | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `ตู้ว่างมาก` (10) | รับ · `data-status="OK"` · `data-original-status="WARN"` · `overrides` +1 แถว | Must | UI | `test_access.py` |
| TC-G8-6 | ภาษาไทย 11 code point | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `นับพลาดจริง` (11) | รับ · `data-status="OK"` · `data-original-status="WARN"` · `overrides` +1 แถว | Must | UI | `test_access.py` |
| TC-G8-7 | ตัดช่องว่างหัวท้ายก่อนนับ | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | `/results` → ROW → `override-open` → `override-status` = `OK` → `override-reason` = ข้อมูล → `override-submit` → reload · DB(`overrides`) | `" " * 3 + "abcdefghi" + " " * 2` (นิพจน์ Python · ช่องว่างจริง U+0020 · ยาว 14 · หลังตัดเหลือ 9 · ดูหัวข้อ 1.5) | ปฏิเสธ · `override-error` แสดง · `data-status` ยัง `WARN` · `POST /api/override` เหตุผลเดียวกันได้ 422 · `overrides` 0 แถว | Must | UI | `test_access.py` |
| TC-G8-8 | ผู้ไม่ใช่ผู้ตรวจทานแก้ผลไม่ได้ | FR-02 · FR-09 · BR-G8 · BR-G12 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL · จด `itemId` จาก `GET /api/results` | `staff1` · `staff2` · `admin1` แต่ละคน: เปิด `/results` (ถ้าเข้าได้) หา `override-open` → `POST /api/override` `{itemId, status:"OK", reason:"abcdefghij"}` | เหตุผลถูกต้อง 10 ตัว | ไม่เห็น `override-open` · API ได้ 403 ทั้ง 3 บัญชี · `data-status` ยัง `WARN` · `overrides` 0 แถว | Must | API | `test_access.py` |
| TC-G8-9 | แก้ซ้ำ 2 ครั้ง: ประวัติ append-only และสถานะเดิมคงที่ | FR-10 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | แก้ `WARN → OK` แล้ว `OK → ALERT` (เหตุผลละ 10 ตัว) → reload → DB(`overrides` เรียงตามเวลา) | `abcdefghij` · `klmnopqrst` | `overrides` 2 แถว: (`WARN`→`OK`) แล้ว (`OK`→`ALERT`) · `data-status="ALERT"` · `data-original-status="WARN"` | Must | UI | `test_access.py` |
| TC-G8-10 | รายการ `ERROR` แก้ผลไม่ได้ (ข้อตัดสินใจ 5.5) | FR-09 · BR-G8 | RESET · `staff1` ส่ง `a8_f8_s8_poison.jpg` → WAIT-FINAL (`ERROR`) · `reviewer1` | `/results` หา `override-open` ในแถวนั้น → `POST /api/override` `{status:"OK", reason:"abcdefghij"}` | เหตุผล 10 ตัว | ไม่มี `override-open` ในแถว `ERROR` · API ปฏิเสธ (4xx) · `data-status` ยัง `ERROR` · `overrides` 0 แถว | Must | UI | `test_access.py` |
| TC-G8-11 | แก้เป็นสถานะเดิมยอมรับและบันทึกประวัติ (ข้อตัดสินใจ 5.5) | FR-09 · FR-10 · BR-G8 | RESET · `staff1` ส่ง `a7_f6_s6.jpg` → WAIT-FINAL (`WARN`) · `reviewer1` | เหมือน TC-G8-2 แต่เลือก `override-status` = `WARN` | `abcdefghij` | รับ · `data-status="WARN"` · `overrides` 1 แถว (`WARN`→`WARN`) | Could | UI | `test_access.py` |

### 2.5 รายงาน อัตราปกติ สีแดง CSV G9 · G10 · G11 · คุณภาพ (24 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G10-1 | 59.9 → แดง (ต่ำกว่าเส้น 60.0) | FR-11 · BR-G10 · BR-G9 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | OK 82 · WARN 27 · ALERT 28 (d = 137 · ส่ง 30·30·30·30·17) | `data-ok-rate="59.9"` · `data-alert="red"` · `data-total="137"` · `data-n-ok="82"` | Should | UI | `test_report.py` |
| TC-G10-2 | 60.0 → ไม่แดง (เท่าเส้น) | FR-11 · BR-G10 · BR-G9 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | OK 3 · WARN 1 · ALERT 1 | `data-ok-rate="60.0"` · `data-alert="none"` · `data-total="5"` | Should | UI | `test_report.py` |
| TC-G10-3 | 60.1 → ไม่แดง (สูงกว่าเส้น) | FR-11 · BR-G10 · BR-G9 | ต่อจาก TC-G10-1 | ส่ง OK เพิ่ม 1 รูป → WAIT-FINAL → REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | OK 83 · WARN 27 · ALERT 28 (d = 138) | `data-ok-rate="60.1"` · `data-alert="none"` · `data-total="138"` | Should | UI | `test_report.py` |
| TC-G9-1 | ปัดครึ่งขึ้นพอดี 6.25 → 6.3 | FR-11 · BR-G9 · BR-G10 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | OK 1 · WARN 7 · ALERT 8 (d = 16) | `data-ok-rate="6.3"` (ไม่ใช่ `6.2`) · `data-alert="red"` | Must | UI | `test_report.py` |
| TC-G9-2 | ทศนิยมไม่ลงตัว 66.666… → 66.7 | FR-11 · BR-G9 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | OK 2 · WARN 1 · ALERT 0 | `data-ok-rate="66.7"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-G9-3 | ไม่นับ `INVALID` และ `ERROR` ในตัวหาร แต่นับใน `total` | FR-11 · BR-G9 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | ข้อมูล TC-G10-2 + `a0_f0_s0_v1.jpg` `a0_f0_s0_v2.jpg` (INVALID) + `a8_f8_s8_poison_e1.jpg` (ERROR) | `data-ok-rate="60.0"` · `data-total="8"` · `data-n-invalid="2"` · `data-n-error="1"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-G9-4 | ตัวหาร 0 (มีแต่ `INVALID`) → `NA` | FR-11 · BR-G9 · BR-G10 | RESET · `staff1` ส่งตามองค์ประกอบ (ชุดละ ≤ 30 · WAIT-FINAL ทุกชุด) · `reviewer1` | REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | `a0_f0_s0_v1.jpg` · `a0_f0_s0_v2.jpg` | `data-ok-rate="NA"` · `data-alert="none"` · `data-total="2"` | Must | UI | `test_report.py` |
| TC-G9-5 | เขตที่ไม่มีรายการเลย → `NA` และ total 0 | FR-11 · BR-G9 | ต่อจาก TC-G9-4 (U2 ไม่ได้ส่ง) | REPORT(วันนี้) → อ่าน `report-row[data-unit="U2"]` | U2 ว่าง | `data-ok-rate="NA"` · `data-total="0"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-G9-6 | อัตราเปลี่ยนตามการแก้ผล `WARN → OK` | FR-11 · FR-09 · BR-G9 · BR-G8 | ต่อจาก TC-G10-2 | `reviewer1` แก้แถว `WARN` เป็น `OK` (เหตุผล 10 ตัว) → REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | หลังแก้ OK 4 · WARN 0 · ALERT 1 | `data-ok-rate="80.0"` · `data-n-ok="4"` · `data-n-warn="0"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-G9-7 | แก้ `OK → ALERT` แล้วกลายเป็นแดง | FR-11 · FR-09 · BR-G9 · BR-G10 | RESET แล้วสร้างข้อมูลแบบ TC-G10-2 ใหม่ · `reviewer1` | `reviewer1` แก้แถว `OK` 1 แถวเป็น `ALERT` → REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | หลังแก้ OK 2 · WARN 1 · ALERT 2 | `data-ok-rate="40.0"` · `data-n-alert="2"` · `data-alert="red"` | Must | UI | `test_report.py` |
| TC-G9-8 | แก้ `INVALID → OK` แล้วเข้าตัวหาร | FR-11 · FR-09 · BR-G9 | ต่อจาก TC-G9-4 | `reviewer1` แก้ `a0_f0_s0_v1.jpg` เป็น `OK` → REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` | หลังแก้ OK 1 · INVALID 1 | `data-ok-rate="100.0"` · `data-n-ok="1"` · `data-n-invalid="1"` | Must | UI | `test_report.py` |
| TC-G9-11 | ตัวหาร 0 เพราะมีแต่ `ERROR` และแต่ `INVALID` ปน `ERROR` → `NA` ไม่แดง | FR-11 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | (1) SUBMIT-API ปกติ 2 รูป → WAIT-FINAL → REPORT(วันนี้) → อ่าน `report-row[data-unit="U1"]` · (2) SUBMIT-API ปกติอีก 1 รูป (INVALID) → WAIT-FINAL → REPORT(วันนี้) อ่านซ้ำ | (1) `a8_f8_s8_poison_e1.jpg` · `a8_f8_s8_poison_e2.jpg` (ERROR ทั้งคู่) · (2) `a0_f0_s0_v3.jpg` (INVALID) | (1) `data-ok-rate="NA"` · `data-alert="none"` · `data-total="2"` · `data-n-error="2"` · `data-n-ok="0"` · (2) `data-ok-rate="NA"` · `data-alert="none"` · `data-total="3"` · `data-n-invalid="1"` · `data-n-error="2"` | Must | UI | `test_report.py` |
| TC-G9-9 | แยกเขต U1 / U2 | FR-11 · BR-G9 · BR-G12 | RESET · `staff1` · `staff2` · `reviewer1` | `staff1` ส่ง 5 รูป · `staff2` ส่ง 2 รูป → WAIT-FINAL → REPORT(วันนี้) | U1: OK 3 · WARN 1 · ALERT 1 · U2: `a8_f8_s8_s2a.jpg` `a8_f8_s8_s2b.jpg` | `report-row` 2 แถว · U1 `60.0` total 5 · U2 `100.0` total 2 · ทั้งคู่ `none` | Must | UI | `test_report.py` |
| TC-G9-10 | รายงานแยกวันตาม Asia/Bangkok ที่เส้น 17:00:00Z (ข้อมูลขอบเวลา) | FR-04 · FR-11 · FR-12 · BR-G9 · BR-G11 | RESET · `staff1` · `reviewer1` · สั่ง DB ได้ | (ก) SUBMIT-API ปกติ 2 รูป → WAIT-FINAL · (ข) SET-TS ทั้ง 2 ไฟล์ตามข้อมูล → DB `SELECT filename, submitted_at, submitted_date FROM items ORDER BY filename` ยืนยันค่าที่ตั้ง · (ค) REPORT(`2026-12-20`) · REPORT(`2026-12-21`) อ่าน `report-row[data-unit="U1"]` · (ง) `GET /api/report/csv?date=2026-12-20` และ `?date=2026-12-21` · (จ) ค่าเริ่มต้นของ `report-date` เมื่อเปิด `/report` ไม่ใส่พารามิเตอร์ | `a8_f8_s8_tz1.jpg` → `2026-12-20T16:59:59Z` · `a3_f3_s3_tz2.jpg` → `2026-12-20T17:00:00Z` (หัวข้อ 1.5) | (ค) วันที่ 2026-12-20: `data-total="1"` · `data-n-ok="1"` · `data-ok-rate="100.0"` · `data-alert="none"` · วันที่ 2026-12-21: `data-total="1"` · `data-n-alert="1"` · `data-ok-rate="0.0"` · `data-alert="red"` (รายการ 17:00:00Z ไม่ถูกนับในวันที่ UTC 2026-12-20) · (ง) CSV แถว U1 = `2026-12-20,U1,1,1,0,0,0,0,100.0` และ `2026-12-21,U1,1,0,0,1,0,0,0.0` · (จ) = วันนี้ตาม `zoneinfo('Asia/Bangkok')` | Must | API | `test_report.py` |
| TC-G9-12 | ส่งจริงหลังเที่ยงคืนไทยแต่ยังเป็นวันก่อนตาม UTC → บันทึกและรายงานเป็นวันที่ไทย | FR-04 · FR-11 · BR-G9 | RESET · `staff1` · `reviewer1` · **รันในช่วง 00:10–06:50 เวลาไทย** (marker `tz_window` · หัวข้อ 1.3) · นอกช่วง → `BLOCKED` | จด `t0` = เวลา UTC ของเครื่องทดสอบ → assert `t0.date()` ≠ วันที่ไทยของ `t0` → SUBMIT-API ปกติ 1 รูป → จด `t1` → WAIT-FINAL → DB `SELECT submitted_at, submitted_date FROM items WHERE filename='a8_f8_s8_tzw.jpg'` → REPORT(วันที่ไทย) · REPORT(วันที่ UTC) · `GET /api/report/csv?date=<วันที่ไทย>` | `a8_f8_s8_tzw.jpg` · D_TH = วันที่ไทยของ `t0` (= วันที่ UTC + 1) | `submitted_at` อยู่ในช่วง [`t0` − 5 วินาที, `t1` + 5 วินาที] · `submitted_date` = D_TH (ไม่ใช่วันที่ UTC) · REPORT(D_TH) U1 `data-total="1"` `data-n-ok="1"` · REPORT(วันที่ UTC) U1 `data-total="0"` `data-ok-rate="NA"` · CSV(D_TH) แถว U1 = `<D_TH>,U1,1,1,0,0,0,0,100.0` | Must | API | `test_report.py` |
| TC-G11-1 | CSV หัวคอลัมน์ตามลำดับ | FR-12 · BR-G11 | RESET · `reviewer1` | REPORT(วันนี้) → กด `report-export-csv` (รับไฟล์ดาวน์โหลด) · และ `GET /api/report/csv` | — | บรรทัดแรก = `date,unit,total,ok,warn,alert,invalid,error,ok_rate` ตรงทุกตัวอักษร | Should | UI | `test_report.py` |
| TC-G11-2 | CSV แถวข้อมูลของ TC-G10-2 | FR-12 · BR-G11 · BR-G9 | ต่อจาก TC-G10-2 | กด `report-export-csv` → แยกบรรทัด | U1: 3 · 1 · 1 · U2 ว่าง | มี 2 แถวข้อมูล: `<วันนี้>,U1,5,3,1,1,0,0,60.0` และ `<วันนี้>,U2,0,0,0,0,0,0,NA` | Should | UI | `test_report.py` |
| TC-G11-3 | ทุกค่าใน CSV ตรงกับ `report-row` (รอบเดียวมีครบทุกสถานะ 2 เขต) | FR-12 · BR-G11 · BR-G9 | RESET · `staff1` · `staff2` · `reviewer1` (ไม่พึ่ง TC อื่น) | `staff1` SUBMIT-API 8 รูป · `staff2` SUBMIT-API 5 รูป → WAIT-FINAL → REPORT(วันนี้) อ่าน `report-row` ทั้ง 2 แถว → กด `report-export-csv` (ไฟล์ดาวน์โหลด) และ `GET /api/report/csv` → เทียบรายคอลัมน์ | ชุดรวมทุกสถานะ 2 เขต (หัวข้อ 1.5) · U1 OK 3 · WARN 1 · ALERT 1 · INVALID 2 · ERROR 1 · U2 OK 2 · ALERT 1 · INVALID 1 · ERROR 1 | `report-row` U1: total 8 · n-ok 3 · n-warn 1 · n-alert 1 · n-invalid 2 · n-error 1 · `60.0` · `none` · U2: total 5 · 2 · 0 · 1 · 1 · 1 · `66.7` · `none` · CSV มีหัว + 2 แถวพอดี: `<วันนี้>,U1,8,3,1,1,2,1,60.0` และ `<วันนี้>,U2,5,2,0,1,1,1,66.7` · ทุกคอลัมน์ `total` `ok` `warn` `alert` `invalid` `error` `ok_rate` = `data-total` `data-n-*` `data-ok-rate` ของแถวเขตเดียวกัน · ไฟล์จากปุ่มและจาก API เหมือนกันทุกไบต์ | Should | UI | `test_report.py` |
| TC-RPT-1 | `/report` เปิดมาเป็นวันนี้และมี 2 แถวเสมอ | FR-11 | RESET · `reviewer1` | เปิด `/report` ไม่ใส่พารามิเตอร์ | ไม่มีรายการ | `report-date` = วันนี้ตาม Asia/Bangkok · `report-row` 2 แถว `data-unit` = `U1` และ `U2` | Must | UI | `test_report.py` |
| TC-RPT-2 | เลือกวันที่อื่นใน `report-date` | FR-11 · FR-12 | ต่อจาก TC-G10-2 | ตั้ง `report-date` = เมื่อวาน (ไทย) → ส่งฟอร์ม → อ่าน `report-row` · `GET /api/report/csv?date=<เมื่อวาน>` | เมื่อวาน | ทั้ง 2 แถว `data-total="0"` `data-ok-rate="NA"` · CSV คอลัมน์ `date` = เมื่อวาน | Could | UI | `test_report.py` |
| TC-RPT-3 | `total` นับเฉพาะสถานะสุดท้าย | FR-11 · BR-G9 | RESET → PAUSE · `staff1` · `reviewer1` | ส่งปกติ 3 รูป → REPORT(วันนี้) → RESUME → WAIT-FINAL → REPORT(วันนี้) | `a8_f8_s8_f1…f3.jpg` | ก่อน RESUME U1 `data-total="0"` (`QUEUED` ไม่นับ) · หลังจบ `data-total="3"` `data-n-ok="3"` `100.0` | Must | UI | `test_report.py` |
| TC-QUAL-1 | สูตรวัดคุณภาพ `status_agreement` · `wape_*` (ตัวอย่างโจทย์ §6) | FR-20 · FR-07 | ไม่ต้องใช้เว็บ | เรียกฟังก์ชันวัดผลของ repo (`ai/common/hw.py` `metrics`) ด้วย 4 ภาพตัวอย่าง + 1 แถว `answer = null` | เฉลย/answer ตาม TEST-DATA §5 | 4 ภาพ: `status_agreement` = 50.0 · `wape_sprite` = 11.8 · `wape_total` = 3.8 · แถว `null` นับเป็นไม่ตรงและใช้ 0 ทุกคลาส | Must | API | `test_report.py` |
| TC-QUAL-2 | หลักฐานการแบ่งข้อมูล: ขนาด split และไม่ใช้ Test Set | FR-17 | มี `results/train/` (ไม่มี → BLOCKED) · มี Test Set 216 ภาพของ Dataset ในเครื่อง (ไม่มี → ข้อ (ค) BLOCKED แยก) | (ก) อ่าน `split.json` · (ข) นับรายการและตรวจรูปแบบ · (ค) คำนวณ sha256 ของ 216 ภาพใน Test Set แล้วเทียบ · (ง) อ่าน `data.yaml` · (จ) อ่าน `val_predictions.jsonl` | ไฟล์ผลเทรน (หัวข้อ 1.5) | (ข) `len(train)` = **1,547** · `len(val)` = **486** · ทุกรายการมี `id` และ `sha256` (64 ตัวฐาน 16) · `id` ไม่ซ้ำภายในและไม่ซ้ำระหว่าง train/val · (ค) Test Set นับได้ 216 ภาพ · sha256 ของ Test Set ∩ (train ∪ val) = ∅ · `id` ของ Test Set ∩ (train ∪ val) = ∅ · (ง) ชื่อคลาสมี `coca-cola` `fanta` `sprite` ครบ 3 คลาส · (จ) `id` ทุกแถว ⊆ `val` ของ `split.json` และนับได้ 486 (ค่าที่ใช้เลือก threshold มาจาก validation ไม่ใช่ Test Set) | Must | API | `test_report.py` |
| TC-QUAL-3 | หลักฐานการเทรน: config · log · การเลือก checkpoint/threshold · asset | FR-17 · FR-20 | มี `results/train/` (ไม่มี → BLOCKED) | (ก) อ่าน `train-config.json` · (ข) อ่าน `train-log.csv` · (ค) อ่าน `val-log.csv` · (ง) อ่าน `model-card.json` · (จ) โหลด `best.pt` `baseline.pt` (อ่านข้อมูลอย่างเดียว) และคำนวณ sha256 | nonce `btmz8o4n23gt` → `SEED` = int(sha256(nonce)[:8], 16) = 4000224726 · `STUDENT_TAG` = `hw-75a-btmz8o` | (ก) `tag` = `hw-75a-btmz8o` · `base_model` ลงท้าย `yolo11s.pt` · `method` = `finetune` · `seed` = 4000224726 · `epochs` ≥ 10 · `conf_threshold` เป็นตัวเลขค่าเดียวใน (0, 1) · `selected_checkpoint` ไม่ว่าง · `gpus` ∈ {1, 2} · (ข) หัว `tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb` · `tag` ถูกทุกบรรทัด · epoch สูงสุด = `epochs` ของ config · `ts_utc` แรกถึงสุดท้าย ≤ 3,600 วินาที · (ค) หัว `tag,ts_utc,epoch,step,val_loss,val_metric` · 1 บรรทัดต่อ epoch ครบ 1…`epochs` · (ง) `base_model` ตรงกับ config · `train_seconds` ≤ 3,600 · `best_epoch` อยู่ใน `val-log.csv` และ `val_metric` ของ `best_epoch` = ค่าสูงสุดของคอลัมน์ (ถ้าทีมใช้กติกาอื่น ต้องเขียนกติกานั้นใน `COMPARE.md` และอ้างเฉพาะ validation) · `files` มี `best.pt` และ `baseline.pt` · (จ) sha256 ของ asset = ค่าใน `files` · ถ้า checkpoint มีคีย์ `epoch` (Ultralytics นับจาก 0) `baseline.pt` ต้องได้ 2 (= จบ epoch ที่ 3) | Must | API | `test_report.py` |

### 2.6 การเข้าระบบ สิทธิ์ และระบบ (G12 · FR-01 · FR-14 · FR-15) (19 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-AUTH-1 | ล็อกอินครบ 4 บัญชี | FR-01 | ยังไม่ล็อกอิน | LOGIN-UI ทีละบัญชี → logout | `staff1` `staff2` `reviewer1` `admin1` · `Hw-test-pass` | ทุกบัญชีออกจาก `/login` ได้ · ไม่แสดง `login-error` · มี cookie `cc_session` | Must | UI | `test_access.py` |
| TC-AUTH-2 | รหัสผิดเข้าไม่ได้ | FR-01 | ยังไม่ล็อกอิน | LOGIN-UI(`staff1`, `wrong-pass`) | `wrong-pass` | ยังอยู่ `/login` · `login-error` แสดง · ไม่มี cookie `cc_session` · `POST /api/auth/login` ได้ 401 | Must | UI | `test_access.py` |
| TC-AUTH-3 | session cookie เป็น `HttpOnly` | FR-01 | ยังไม่ล็อกอิน | `POST /api/auth/login` `staff1` → อ่าน `Set-Cookie` | `Hw-test-pass` | `Set-Cookie: cc_session=…` มี `HttpOnly` · `document.cookie` ในหน้าเว็บอ่าน `cc_session` ไม่ได้ | Must | API | `test_access.py` |
| TC-G12-1 | `staff2` ไม่เห็นรายการของ U1 (หน้าและ API) | FR-02 · FR-08 · BR-G12 | RESET · `staff1` ส่ง `a8_f8_s8_g12.jpg` → WAIT-FINAL | `staff2` เปิด `/results` · `GET /api/results` ด้วย cookie ของ `staff2` · `staff1` เปิด `/results` | — | `staff2`: 0 แถว `data-unit="U1"` ทั้งหน้าและ API · `staff1` เห็นแถวนั้น | Must | UI | `test_access.py` |
| TC-G12-2 | `reviewer1` เห็นทุกเขต | FR-02 · FR-08 · BR-G12 | RESET · `staff1` และ `staff2` ส่งคนละ 1 รูป → WAIT-FINAL | `reviewer1` เปิด `/results` | `a8_f8_s8_r1.jpg` (U1) · `a8_f8_s8_r2.jpg` (U2) | เห็นทั้งแถว `U1` และ `U2` · มี `override-open` | Must | UI | `test_access.py` |
| TC-G12-3 | `admin1` ส่งงานไม่ได้ | FR-02 · BR-G12 | RESET · `admin1` | เปิด `/submit` · `POST /api/submit` 1 รูป → COUNT-ROWS | `a8_f8_s8_ad.jpg` | หน้า: ถูกพากลับ `/login` หรือ 403 · API 403 · 0 แถวใหม่ | Must | UI | `test_access.py` |
| TC-G12-4 | `admin1` แก้ผลไม่ได้ | FR-02 · FR-09 · BR-G12 · BR-G8 | เหมือน TC-G8-8 | `admin1` `POST /api/override` เหตุผล 10 ตัว | `abcdefghij` | 403 · ไม่มี `override-open` ให้ `admin1` · สถานะไม่เปลี่ยน | Must | API | `test_access.py` |
| TC-G12-5 | `staff1` เปิด `/telemetry` ไม่ได้ | FR-02 · FR-13 · BR-G12 | `staff1` | เปิด `/telemetry` · `GET /api/telemetry` | — | หน้า: พากลับ `/login` หรือ 403 · ไม่มี `telemetry-pending` · API 403 | Must | UI | `test_access.py` |
| TC-G12-6 | `staff1` เปิด `/report` ไม่ได้ | FR-02 · FR-11 · BR-G12 | `staff1` | เปิด `/report` · `GET /api/report` | — | หน้า: พากลับ `/login` หรือ 403 · ไม่มี `report-row` · API 403 | Must | UI | `test_access.py` |
| TC-G12-7 | `admin1` เห็น `/telemetry` | FR-02 · FR-13 · BR-G12 | RESET · `admin1` | เปิด `/telemetry` | — | เห็น `telemetry-pending` (= 0) และ `upstream-row` 2 แถว | Should | UI | `test_access.py` |
| TC-G12-8 | ยังไม่ล็อกอินเปิดหน้าที่ต้องล็อกอิน | FR-01 · FR-02 · BR-G12 | ไม่มี cookie | เปิด `/results` `/submit` `/report` `/telemetry` · `GET /api/results` | — | ทุกหน้าพากลับ `/login` · API 401 | Must | UI | `test_access.py` |
| TC-G12-9 | `reviewer1` เปิด `/telemetry` ไม่ได้ | FR-02 · FR-13 · BR-G12 | `reviewer1` | เปิด `/telemetry` · `GET /api/telemetry` | — | หน้า: พากลับ `/login` หรือ 403 · API 403 | Must | UI | `test_access.py` |
| TC-G12-10 | `admin1` ดูผลไม่ได้ | FR-02 · FR-08 · BR-G12 | RESET · `staff1` ส่ง 1 รูป · `admin1` | เปิด `/results` · `GET /api/results` | — | หน้า: พากลับ `/login` หรือ 403 · ไม่มี `result-row` · API 403 | Must | UI | `test_access.py` |
| TC-G12-11 | CSV ให้เฉพาะผู้ตรวจทาน | FR-02 · FR-12 · BR-G12 | `staff1` · `staff2` · `admin1` | แต่ละบัญชี `GET /api/report/csv` | — | 403 ทั้ง 3 บัญชี · ไม่ได้ไฟล์ CSV | Must | API | `test_access.py` |
| TC-G12-12 | `reviewer1` ส่งงานไม่ได้ (หน้าและ API) | FR-02 · FR-03 · BR-G12 | RESET · `reviewer1` | LOGIN-UI(`reviewer1`) → เปิด `/submit` (ถ้ามีฟอร์มให้ลอง SUBMIT-UI 1 รูป) → `POST /api/submit` 1 รูป ด้วย cookie ของ `reviewer1` → COUNT-ROWS | `a8_f8_s8_rv.jpg` | หน้า: ถูกพากลับ `/login` หรือ 403 หรือไม่มีฟอร์มส่งงาน (`submit-send` ไม่ปรากฏ) · ถ้ามีฟอร์มแล้วกดส่ง ต้องได้ `submit-error` · API ตอบ 403 · COUNT-ROWS = 0 | Should | UI | `test_access.py` |
| TC-G12-13 | `admin1` เปิดรายงานไม่ได้ (หน้าและ API) | FR-02 · FR-11 · FR-12 · BR-G12 | RESET · `staff1` ส่ง 1 รูป → WAIT-FINAL · `admin1` | LOGIN-UI(`admin1`) → เปิด `/report` · `GET /api/report` · `GET /api/report?date=<วันนี้>` · `GET /api/report/csv` ด้วย cookie ของ `admin1` | — | หน้า: ถูกพากลับ `/login` หรือ 403 · ไม่มี `report-row` และ `report-export-csv` · API ทั้ง 3 คำขอตอบ 403 · ไม่มีเนื้อหาตัวเลขรายงานใน body | Must | UI | `test_access.py` |
| TC-SYS-1 | `/api/health` | FR-14 | ไม่ต้องล็อกอิน | `GET /api/health` | — | HTTP 200 · body `{"status":"ok"}` | Must | API | `test_access.py` |
| TC-SYS-2 | `build-stamp` ท้ายทุกหน้า | FR-14 | บัญชีตามหน้า | เปิด `/login` · `/submit` (staff1) · `/results` (staff1) · `/report` (reviewer1) · `/telemetry` (admin1) → อ่าน `build-stamp` | — | ทุกหน้ามี `build-stamp` ที่มี `hw-75a-btmz8o` · `mock` · รหัส commit ไม่ว่าง · เวลาที่ระบุว่าเป็น UTC (ลงท้าย `Z` หรือมีคำว่า UTC) ห่างจากนาฬิกา UTC ของเครื่องทดสอบ ≤ 2 นาที | Must | UI | `test_access.py` |
| TC-SYS-3 | Test API ต้องมี `X-Test-Key` | FR-15 | RESET · `staff1` ส่ง 1 รูป | `POST /api/test/reset` ไม่มี key · key ผิด `wrong` → COUNT-ROWS · `POST /api/test/dispatcher` ไม่มี key · สุดท้าย reset ด้วย key ถูก → COUNT-ROWS | `hw-test-key` · `wrong` | ไม่มี key / key ผิด → ถูกปฏิเสธ (4xx) และแถวยังอยู่ 1 แถว · key ถูก → 200 และ COUNT-ROWS = 0 | Must | API | `test_access.py` |

### 2.7 โหมดฝังบั๊ก BUG_MODE (D5) (2 ข้อ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-BUG-1 | `BUG_MODE=1` ชุดทดสอบจับกติกาที่ผิดได้ | FR-16 | `BUG_MODE=1 docker compose up -d web` → รอ `/api/health` 200 · ยังไม่เปิด `BUGS-SECRET.md` | รัน `test_rules.py` + `test_queue.py` + ไฟล์อื่นทั้งชุด → จัด TC ที่ไม่ผ่านตามกติกา (R1–R4 · G3–G6) → เขียน `test/BUG-HUNT.md` ก่อนเปิดเฉลย | ข้อมูลเดียวกับรอบปกติ | จำนวนกติกาที่มี TC ไม่ผ่าน ≥ 2 จาก 3 (เป้า 3 / 3) · ทุกข้อที่จับได้ระบุรหัส TC · ผลดิบเก็บใน `test/evidence/bughunt/` | Must | API | `test_rules.py` (รันทั้งชุด) |
| TC-BUG-2 | กลับเป็น `BUG_MODE=0` ถูกต้อง 100% | FR-16 | หลัง TC-BUG-1 · `BUG_MODE=0 docker compose up -d web` | รัน TC กลุ่ม R1–R4 · G7 · G3–G6 ซ้ำ | ข้อมูลเดียวกัน | ผ่าน 100% (ไม่มีผลค้างจากโหมดบั๊ก) | Must | API | `test_rules.py` (รันทั้งชุด) |

---

## 3. Traceability (FR / BR → Test Case)

ครบทุกรหัสใน REQUIREMENTS.md: FR **20/20** · BR **16/16** มี Test Case ≥ 1 ข้อ (ตารางนี้สร้างจากคอลัมน์ "FR/BR ที่ครอบ" ของหัวข้อ 2 โดยตรง)

| รหัส | ชื่อ | Test Case | จำนวน TC | Must |
|---|---|---|---|---|
| **FR-01** | ยืนยันตัวตน | TC-AUTH-1 · TC-AUTH-2 · TC-AUTH-3 · TC-G12-8 | 4 | 4 |
| **FR-02** | สิทธิ์ตามบทบาท (G12) | TC-G8-8 · TC-G12-1 · TC-G12-2 · TC-G12-3 · TC-G12-4 · TC-G12-5 · TC-G12-6 · TC-G12-7 · TC-G12-8 · TC-G12-9 · TC-G12-10 · TC-G12-11 · TC-G12-12 · TC-G12-13 | 14 | 12 |
| **FR-03** | รับชุดภาพแบบ atomic | TC-G1-1 · TC-G1-2 · TC-G1-3 · TC-G1-4 · TC-G1-5 · TC-G1-6 · TC-G2-1 · TC-G2-2 · TC-G2-3 · TC-G2-4 · TC-G2-5 · TC-G2-6 · TC-G2-7 · TC-G2-8 · TC-G3-1 · TC-G3-2 · TC-G3-3 · TC-G3-4 · TC-G6-3 · TC-G12-12 | 20 | 18 |
| **FR-04** | Outbox | TC-G1-1 · TC-G1-2 · TC-G1-5 · TC-G1-6 · TC-G2-4 · TC-RES-3 · TC-OUT-1 · TC-G9-10 · TC-G9-12 | 9 | 9 |
| **FR-05** | Dispatcher 4 : 1 (G4) | TC-G4-1 · TC-G4-2 · TC-G4-3 · TC-G4-4 · TC-RES-3 | 5 | 5 |
| **FR-06** | ส่งไป NGINX และลองซ้ำ (G5) | TC-RES-1 · TC-G5-1 · TC-G5-2 · TC-G5-3 · TC-G5-4 · TC-LB-1 · TC-LB-2 · TC-LB-4 · TC-KEY-1 · TC-KEY-2 | 10 | 10 |
| **FR-07** | Rule engine | TC-R1-1 · TC-R1-2 · TC-R1-3 · TC-R1-4 · TC-R1-5 · TC-R1-6 · TC-R2-1 · TC-R2-2 · TC-R2-3 · TC-R3-1 · TC-R3-2 · TC-R3-3 · TC-R3-4 · TC-R4-1 · TC-R4-2 · TC-R4-3 · TC-R4-4 · TC-R4-5 · TC-R4-6 · TC-PRI-1 · TC-PRI-2 · TC-PRI-3 · TC-PRI-4 · TC-PRI-5 · TC-MOCK-1 · TC-MOCK-2 · TC-MOCK-3 · TC-RES-1 · TC-QUAL-1 | 29 | 28 |
| **FR-08** | หน้า `/results` | TC-RES-1 · TC-G3-1 · TC-G3-2 · TC-G3-4 · TC-RES-3 · TC-RES-2 · TC-G12-1 · TC-G12-2 · TC-G12-10 | 9 | 9 |
| **FR-09** | แก้ผล (G8) | TC-G8-1 · TC-G8-2 · TC-G8-3 · TC-G8-4 · TC-G8-5 · TC-G8-6 · TC-G8-7 · TC-G8-8 · TC-G8-10 · TC-G8-11 · TC-G9-6 · TC-G9-7 · TC-G9-8 · TC-G12-4 | 14 | 13 |
| **FR-10** | ประวัติการแก้ผล | TC-G8-2 · TC-G8-9 · TC-G8-11 | 3 | 2 |
| **FR-11** | รายงานรายวัน (G9 G10) | TC-G10-1 · TC-G10-2 · TC-G10-3 · TC-G9-1 · TC-G9-2 · TC-G9-3 · TC-G9-4 · TC-G9-5 · TC-G9-6 · TC-G9-7 · TC-G9-8 · TC-G9-11 · TC-G9-9 · TC-G9-10 · TC-G9-12 · TC-RPT-1 · TC-RPT-2 · TC-RPT-3 · TC-G12-6 · TC-G12-13 | 20 | 16 |
| **FR-12** | ส่งออก CSV (G11) | TC-G9-10 · TC-G11-1 · TC-G11-2 · TC-G11-3 · TC-RPT-2 · TC-G12-11 · TC-G12-13 | 7 | 3 |
| **FR-13** | หน้า `/telemetry` | TC-G6-1 · TC-G6-2 · TC-G6-5 · TC-TEL-1 · TC-LB-1 · TC-LB-2 · TC-LB-3 · TC-G12-5 · TC-G12-7 · TC-G12-9 | 10 | 8 |
| **FR-14** | Health และ build stamp | TC-SYS-1 · TC-SYS-2 | 2 | 2 |
| **FR-15** | โหมดจำลองและ Test API | TC-MOCK-1 · TC-MOCK-2 · TC-MOCK-3 · TC-G4-4 · TC-SYS-3 | 5 | 4 |
| **FR-16** | `BUG_MODE=1` | TC-BUG-1 · TC-BUG-2 | 2 | 2 |
| **FR-17** | เทรนโมเดล | TC-QUAL-2 · TC-QUAL-3 | 2 | 2 |
| **FR-18** | Serving 2 GPU / NGINX | TC-LB-1 · TC-LB-2 · TC-LB-3 · TC-LB-4 · TC-KEY-1 · TC-KEY-2 | 6 | 6 |
| **FR-19** | เพดานคิว (G6) | TC-G6-1 · TC-G6-2 · TC-G6-3 · TC-G6-4 · TC-G6-5 · TC-G6-6 · TC-G6-7 · TC-G6-8 · TC-G6-9 | 9 | 8 |
| **FR-20** | วัดคุณภาพ | TC-QUAL-1 · TC-QUAL-3 | 2 | 2 |
| **BR-R1** | สต็อกรวม | TC-R1-1 · TC-R1-2 · TC-R1-3 · TC-R1-4 · TC-R1-5 · TC-R1-6 · TC-PRI-3 · TC-PRI-4 · TC-PRI-5 | 9 | 9 |
| **BR-R2** | ยี่ห้อหมด | TC-R2-1 · TC-R2-2 · TC-R2-3 · TC-PRI-1 · TC-PRI-5 | 5 | 5 |
| **BR-R3** | ยี่ห้อใกล้หมด | TC-R3-1 · TC-R3-2 · TC-R3-3 · TC-R3-4 · TC-PRI-2 · TC-PRI-4 | 6 | 6 |
| **BR-R4** | ภาพใช้ไม่ได้ | TC-R4-1 · TC-R4-2 · TC-R4-3 · TC-R4-4 · TC-R4-5 · TC-R4-6 · TC-PRI-1 · TC-PRI-2 | 8 | 8 |
| **BR-G1** | ขนาดชุด 1–30 | TC-G1-1 · TC-G1-2 · TC-G1-3 · TC-G1-4 · TC-G1-5 · TC-G1-6 · TC-OUT-1 | 7 | 7 |
| **BR-G2** | ขนาดและชนิดไฟล์ | TC-G2-1 · TC-G2-2 · TC-G2-3 · TC-G2-4 · TC-G2-5 · TC-G2-6 · TC-G2-7 · TC-G2-8 | 8 | 7 |
| **BR-G3** | ชุดด่วน ≤ 5 | TC-G3-1 · TC-G3-2 · TC-G3-3 · TC-G3-4 · TC-G6-5 | 5 | 5 |
| **BR-G4** | ลำดับ 4 : 1 | TC-G4-1 · TC-G4-2 · TC-G4-3 · TC-G4-4 | 4 | 4 |
| **BR-G5** | ลองซ้ำ ≤ 3 ครั้ง | TC-G5-1 · TC-G5-2 · TC-G5-3 · TC-G5-4 | 4 | 4 |
| **BR-G6** | เพดาน 429 | TC-G6-1 · TC-G6-2 · TC-G6-3 · TC-G6-4 · TC-G6-5 · TC-G6-6 · TC-G6-7 · TC-G6-8 · TC-G6-9 · TC-TEL-1 | 10 | 8 |
| **BR-G7** | ลำดับสถานะ | TC-PRI-1 · TC-PRI-2 · TC-PRI-3 · TC-PRI-4 · TC-PRI-5 | 5 | 5 |
| **BR-G8** | แก้ผล | TC-G8-1 · TC-G8-2 · TC-G8-3 · TC-G8-4 · TC-G8-5 · TC-G8-6 · TC-G8-7 · TC-G8-8 · TC-G8-9 · TC-G8-10 · TC-G8-11 · TC-G9-6 · TC-G12-4 | 13 | 12 |
| **BR-G9** | อัตราปกติรายวัน | TC-G10-1 · TC-G10-2 · TC-G10-3 · TC-G9-1 · TC-G9-2 · TC-G9-3 · TC-G9-4 · TC-G9-5 · TC-G9-6 · TC-G9-7 · TC-G9-8 · TC-G9-11 · TC-G9-9 · TC-G9-10 · TC-G9-12 · TC-G11-2 · TC-G11-3 · TC-RPT-3 | 18 | 13 |
| **BR-G10** | สีแดง < 60.0 | TC-G10-1 · TC-G10-2 · TC-G10-3 · TC-G9-1 · TC-G9-4 · TC-G9-7 · TC-G9-11 | 7 | 4 |
| **BR-G11** | CSV | TC-G9-10 · TC-G11-1 · TC-G11-2 · TC-G11-3 | 4 | 1 |
| **BR-G12** | สิทธิ์ | TC-G8-8 · TC-G9-9 · TC-G12-1 · TC-G12-2 · TC-G12-3 · TC-G12-4 · TC-G12-5 · TC-G12-6 · TC-G12-7 · TC-G12-8 · TC-G12-9 · TC-G12-10 · TC-G12-11 · TC-G12-12 · TC-G12-13 | 15 | 13 |

---

## 4. Exit Criteria (เงื่อนไขตัวเลข)

| # | เกณฑ์ | ค่าที่ต้องได้ | วิธีวัด |
|---|---|---|---|
| 1 | Test Case ความสำคัญ Must ผ่าน | **100%** (115/115) ของข้อที่รันได้ | นับ `PASS` ÷ Must ที่ไม่ใช่ `BLOCKED` ใน TEST-REPORT |
| 2 | Test Case ความสำคัญ Should ผ่าน | **≥ 90%** (≥ 10 จาก 11) | นับ `PASS` ÷ Should |
| 3 | Test Case ความสำคัญ Could ผ่าน | **≥ 50%** (≥ 2 จาก 3) | นับ `PASS` ÷ Could |
| 4 | รันครบและมีหลักฐาน | **100%** ของ 129 TC มีผล (PASS/FAIL/BLOCKED) และมี GIF ไม่เกินเพดาน | เทียบรายการรหัสในหัวข้อ 2 กับ TEST-REPORT และ `evidence/gif/` |
| 5 | TC ที่ BLOCKED | **≤ 3** ข้อ และต้องเป็นเหตุสภาพแวดล้อม (ไม่ใช่เว็บ) · TC-G9-12 ต้องตั้งเวลารันในช่วงที่กำหนดล่วงหน้า (หัวข้อ 1.3) จึงไม่ควรเป็นเหตุ BLOCKED | นับ `BLOCKED` พร้อมเหตุผล |
| 6 | Defect ที่เปิดค้าง | Critical **0** · High **0** · Medium **≤ 2** (มีทางเลี่ยงเขียนไว้) | ตารางข้อบกพร่องใน TEST-REPORT |
| 7 | Traceability ที่ผ่านจริง | FR **20/20** · BR **16/16** มี TC ที่ `PASS` ≥ 1 ข้อ (FR-17 นับ BLOCKED ได้ถ้าไม่มีไฟล์ผลเทรนในเครื่องทดสอบ · TC-QUAL-2/3) | ตารางหัวข้อ 3 + ผลรายข้อ |
| 8 | ค่าขอบ R1–R4 · G7 (ขั้นต่ำโจทย์ §9) | **20/20** PASS ที่ `BUG_MODE=0` | TC-R1-1…TC-MOCK-1 |
| 9 | จับบั๊กที่ฝัง (D5) | `BUG_MODE=1` จับได้ **≥ 2 จาก 3** กติกา (เป้า 3/3) · `BUG_MODE=0` ผิดพลาดเท็จ **0** ข้อ | TC-BUG-1 · TC-BUG-2 · `test/evidence/bughunt/` |
| 10 | ความนิ่งของชุดทดสอบ | TC ที่ผลไม่คงที่ (รัน 3 รอบได้ทั้งผ่านและไม่ผ่าน) **≤ 2%** (≤ 2 ข้อ) | รันซ้ำข้อที่ล้ม 2 รอบ |
| 11 | เวลาและความเร็ว | ชุด 30 รายการได้สถานะสุดท้ายภายใน **60 วินาที** · `/results` 300 แถว ≤ **3,000 ms** · รันทั้งชุด ≤ **45 นาที** | TC-G1-2 · TC-RES-2 · เวลารวมของ pytest |

ส่งมอบได้ (ระยะ E3) เมื่อผ่านครบทุกข้อในตารางนี้ · ข้อใดไม่ผ่านต้องระบุใน `DELIVERY.md` ว่าไม่ผ่านเกณฑ์ข้อใดและเพราะอะไร

---

## 5. ข้อสมมติและความเสี่ยง

| # | ประเภท | รายละเอียด | ผลกระทบ | การรับมือ |
|---|---|---|---|---|
| 1 | ข้อสมมติ | URL ที่ทีมให้ใช้คือ `http://localhost:8080` แต่ใน compose ของโจทย์ เว็บอยู่พอร์ต 3430 และ `nginx:8080` เป็นทางเข้า AI ภายในเครือข่าย (expose เท่านั้น) · ขณะเขียนแผน เครื่องที่เขียนเรียกทั้ง 2 พอร์ตไม่ได้ (ยังไม่มีเว็บรัน) | ถ้า 8080 ไม่ใช่เว็บ ทุก TC จะล้มด้วยเหตุสภาพแวดล้อม | ตั้งค่าผ่าน `CC_BASE_URL` · TC-SYS-1 เป็นด่านแรก ถ้าล้มให้หยุดและแก้ URL (จัดเป็นสคริปต์ผิด ไม่ใช่เว็บผิด) |
| 2 | ข้อสมมติ | การปฏิเสธ G1–G3 ตอบ HTTP 422 ตาม DESIGN (โจทย์บังคับแค่ข้อความใน `submit-error` + ไม่บันทึก) | รหัสอื่นที่ยังปฏิเสธถูกต้องจะถูกนับว่าไม่ผ่าน | assert หลัก = `submit-error` + 0 แถว · รหัส 422 เป็น assert รอง ถ้าต่างให้บันทึกเป็นความไม่ตรง DESIGN ระดับ Low |
| 3 | ความเสี่ยง | ไม่มีหน้าเว็บแสดงประวัติการแก้ผล (FR-10) จึงตรวจผ่านตาราง `overrides` ด้วย `psql` | ถ้าเครื่องทดสอบสั่ง `docker compose exec` ไม่ได้ ส่วนประวัติของ TC-G8-2/9/11 จะ BLOCKED · และอาจถูกมองว่า US-12 "ดูย้อนหลังได้" ยังไม่ครบ | รันบนเครื่องเดียวกับ compose · บันทึกข้อสังเกตเรื่อง UI ประวัติใน TEST-REPORT ให้ผู้ส่งมอบตัดสิน |
| 4 | ความเสี่ยง | สถานะ `data-state="down"` ของ TC-LB-2 ขึ้นกับนิยาม 30 วินาทีและการที่ Dispatcher เห็น `X-Upstream` หลายค่า | ผลอาจไม่คงที่ (flaky) | รอได้ถึง 35 วินาทีนับจากหยุด · ตัดสิน 20/20 ไม่ใช่ `ERROR` เป็นเงื่อนไขหลัก (V16) · `down` เป็นเงื่อนไขรอง |
| 5 | ความเสี่ยง | G6 ต้องหยุด Dispatcher ก่อนส่ง ถ้ามีรายการกำลัง `PROCESSING` ค้างจาก TC ก่อนหน้า P จะคลาด | ค่า `telemetry-pending` และ 429 คลาด 1–4 | RESET → PAUSE ทันที แล้วตรวจ `telemetry-pending` = 0 ก่อนสร้าง P |
| 6 | ความเสี่ยง | รายงานคิดวันตาม Asia/Bangkok ถ้ารันคร่อมเที่ยงคืนไทย ข้อมูลจะแยก 2 วัน | TC กลุ่ม G9–G11 ล้มเท็จ | สคริปต์ไม่เริ่มกลุ่มรายงานช่วง 23:55–00:05 เวลาไทย |
| 7 | ความเสี่ยง | GIF 129 ไฟล์อาจเกินเพดานรวม 90 MB | หักคะแนนรูปแบบไฟล์ | งบเฉลี่ย ≤ 0.58 MB · ตัดคลิปเหลือช่วงที่ assert · ลดจานสี · ตรวจขนาดรวมก่อนส่ง |
| 8 | ความเสี่ยง | TC-G10-1/3 และ TC-RES-2 ใช้ 137–300 รายการ เวลารันนาน | ชุดทดสอบช้า เกินเกณฑ์ 45 นาที | ส่งเป็นชุด 30 และรอเฉพาะจุดจำเป็น · แยก marker `slow` ให้รันเฉพาะได้ |
| 9 | ข้อสมมติ | FR-17 (เทรน) และ FR-20 (วัดคุณภาพ) อยู่นอกเว็บ ทดสอบได้เฉพาะสูตรและไฟล์หลักฐาน | TC-QUAL-2/3 อาจ BLOCKED ถ้าไม่มี `results/train/` ในเครื่องทดสอบ · ข้อ (ค) ของ TC-QUAL-2 ต้องมี Test Set 216 ภาพในเครื่อง | นับใน Exit Criteria ข้อ 5 และ 7 · ตรวจซ้ำเมื่อได้ไฟล์จากระยะ M |
| 10 | ข้อสมมติ | ผลของ mock ขึ้นกับชื่อไฟล์เท่านั้น · `fail2` ใช้ header `X-Attempt` จึงคงที่ข้าม container | ถ้า mock ไม่ทำตาม ผล G5 ผิดจากเหตุ mock ไม่ใช่เว็บ | แยกตรวจ mock ได้ด้วย TC-KEY (ใส่ key ถูก) ก่อนสรุปสาเหตุ |
| 11 | ความเสี่ยง | D5 ทำแบบไม่ดูเฉลย ชุดทดสอบอาจไม่โดนจุดที่ฝังบั๊ก | จับได้ < 2 จาก 3 | ทุกกติกา R1–R4 · G3–G6 มี TC ครบ 3 จุดของเส้น · ข้อที่จับไม่ได้ต้องเขียนสาเหตุและ TC ที่ควรเพิ่มใน BUG-HUNT (D5b) |
| 12 | ข้อสมมติ | ชุดทดสอบใช้ฐานข้อมูลเดียวกับการใช้งานจริงของเครื่องทดสอบ และ RESET ล้างทุกรายการ | ข้อมูลอื่นในฐานหายเมื่อรัน | รันกับ stack ทดสอบเท่านั้น · ไม่รันกับข้อมูลที่ต้องเก็บ |
| 13 | ข้อสมมติ | REQUIREMENTS BR-G12 ระบุผู้ตรวจทาน "ดูทุกเขต (ไม่ส่งงาน)" แต่หมายเหตุใต้ตารางเขียนว่า "ไม่จำเป็นต้องส่งงาน" และโจทย์กลาง G12 ไม่ได้ห้ามตรง ๆ | TC-G12-12 อาจล้มเพราะการตีความ ไม่ใช่บั๊กชัดเจน | ใช้ตาราง BR-G12 เป็น oracle · ตั้งความสำคัญ Should · ถ้าล้มให้จัดเป็นความไม่ตรง REQUIREMENTS ระดับ Medium และส่งให้ผู้เขียน REQUIREMENTS ตัดสินว่าแก้เว็บหรือแก้ข้อความ |
| 14 | ความเสี่ยง | TC-G9-10 ใช้ SET-TS แก้ `submitted_at` และ `submitted_date` ในฐานข้อมูลโดยตรง จึงทดสอบเฉพาะฝั่งรายงาน/CSV | บั๊กฝั่งบันทึกวันที่จะไม่ถูกจับโดย TC-G9-10 | ฝั่งบันทึกครอบด้วย TC-G9-12 (ส่งจริงในช่วงที่วันที่ UTC ≠ วันที่ไทย) · ห้ามสรุป NFR-11 ว่าผ่านถ้า TC-G9-12 ยังไม่ได้รัน |
| 15 | ความเสี่ยง | TC-G9-12 ต้องรันช่วง 00:10–06:50 เวลาไทย ซึ่งอาจไม่มีคนเฝ้า | ผลอาจหายหรือรันไม่ทัน | ตั้ง `cron`/`at` ให้รัน `pytest -m tz_window` พร้อมเก็บผลดิบและ GIF ลง `test/evidence/` อัตโนมัติ · stack ต้องเปิดค้างไว้ถึงเวลารัน |

---

## 6. ข้อที่ไม่แก้

ไม่มีข้อที่ปฏิเสธ · PLAN-REVIEW ไม่มีข้อความรุนแรง "สูง" · ข้อ "กลาง" F-1 ถึง F-4 และข้อ "ต่ำ" F-5 · F-6 แก้ครบทุกข้อ

ข้อจำกัดที่ยังเหลือหลังแก้ (ไม่ใช่การปฏิเสธ):

| ข้อ | ข้อจำกัด | เหตุผลสั้น |
|---|---|---|
| F-1 | ฝั่งบันทึกวันที่ (TC-G9-12) ทดสอบได้เฉพาะเมื่อรันจริงช่วง 00:10–06:50 เวลาไทย | ไม่ฉีดนาฬิกาเข้าเว็บ (เช่น libfaketime) เพราะต้องแก้ image ของระบบที่ทดสอบ ซึ่งอยู่นอกไฟล์ที่แผนนี้แก้ได้ |
| F-3 | "ไม่ใช้ Test Set เลือก `conf_threshold`" พิสูจน์ได้ทางอ้อม (ไฟล์ทำนายที่ใช้เลือกมีเฉพาะ id ของ validation + ไม่มีภาพ Test Set ใน split) | ไฟล์หลักฐานตามโจทย์ไม่มีช่องบันทึกชุดที่ใช้เลือก threshold โดยตรง |

## 7. ประวัติการแก้ตาม PLAN-REVIEW

อ้างอิง `test/PLAN-REVIEW.md` (ผู้ตรวจ cyolo1) · จำนวน TC 124 → 129

| ข้อ | ความรุนแรง | แก้อย่างไร | ส่วนที่เปลี่ยน |
|---|---|---|---|
| F-1 | กลาง | เลิกใช้ SQL แปลงเวลาลอย ๆ · แยกเป็น 2 TC: **TC-G9-10** (เขียนใหม่) ส่ง 2 รูปจริงแล้วตั้ง `submitted_at` = 16:59:59Z / 17:00:00Z ด้วยขั้น SET-TS (วันที่ไทยคำนวณด้วย `zoneinfo` ในสคริปต์) แล้วตรวจ `/report` และ CSV ของทั้งวันที่ 2026-12-20 และ 2026-12-21 ว่าแยกวันถูก · **TC-G9-12** (ใหม่) ส่งจริงในช่วง 00:10–06:50 เวลาไทย (วันที่ UTC ≠ วันที่ไทย) แล้วตรวจ `submitted_date` · รายงาน · CSV ว่าเป็นวันที่ไทย เพื่อจับบั๊กที่ใช้ UTC ตอนบันทึก | 1.3 เขตเวลา · 1.4 SET-TS · 1.5 ชุดขอบวันที่ · 1.6 วันที่ · 1.7 ลำดับ 4b · TC-G9-10 · TC-G9-12 · ความเสี่ยง 14 · 15 · Exit ข้อ 5 |
| F-2 | กลาง | TC-G11-3 ไม่ต่อจาก TC อื่นแล้ว · เริ่มด้วย RESET และสร้างรอบเดียวที่ U1 มี OK/WARN/ALERT/INVALID/ERROR และ U2 ไม่ว่างและมี INVALID/ERROR · ระบุแถว CSV ที่คาดไว้ครบ 2 แถว (`…,U1,8,3,1,1,2,1,60.0` · `…,U2,5,2,0,1,1,1,66.7`) และเทียบไฟล์จากปุ่มกับ API | 1.5 ชุดรวมทุกสถานะ · 1.7 · TC-G11-3 |
| F-3 | กลาง | แยกหลักฐานเทรนเป็น **TC-QUAL-2** (split: train 1,547 · val 486 · ไม่ซ้ำกัน · sha256/id ของ Test Set 216 ภาพไม่อยู่ใน split · ชื่อคลาสใน `data.yaml` · `val_predictions.jsonl` มีเฉพาะ id ของ val ครบ 486) และ **TC-QUAL-3** (ใหม่: `train-config.json` ทุกช่องที่โจทย์กำหนดรวม `base_model` = `yolo11s.pt` · `method` · `seed` · `conf_threshold` · `selected_checkpoint` · หัวและ `tag` ของ `train-log.csv` / `val-log.csv` · ช่วงเทรน ≤ 3,600 วินาที · `best_epoch` = epoch ที่ `val_metric` สูงสุด · sha256 asset ตรง `model-card.json` · `baseline.pt` = จบ epoch 3) | 1.5 ไฟล์ผลเทรน · 1.6 เทรน · TC-QUAL-2 · TC-QUAL-3 · Traceability FR-17 · FR-20 · ความเสี่ยง 9 |
| F-4 | กลาง | เพิ่ม **TC-G12-12** `reviewer1` ส่งงานไม่ได้ทั้งหน้า `/submit` และ `POST /api/submit` (403 + 0 แถว) · เพิ่ม **TC-G12-13** `admin1` เปิด `/report` · `GET /api/report` · `GET /api/report/csv` ไม่ได้ (403 / พากลับ `/login`) · TC-G12-12 ตั้ง Should เพราะ REQUIREMENTS เขียนไม่สอดคล้องกันเองเรื่องผู้ตรวจทานส่งงาน (บันทึกเป็นข้อสมมติ 13) | TC-G12-12 · TC-G12-13 · 1.7 · Traceability FR-02 · FR-03 · FR-11 · FR-12 · BR-G12 · ความเสี่ยง 13 |
| F-5 | ต่ำ | เพิ่ม **TC-G9-11**: รอบที่มีแต่ `ERROR` 2 รายการ → `NA` · `none` · total 2 แล้วเพิ่ม `INVALID` 1 รายการ (INVALID ปน ERROR ไม่มีสถานะอื่น) → ยัง `NA` · `none` · total 3 | TC-G9-11 · 1.7 · Traceability FR-11 · BR-G9 · BR-G10 |
| F-6 | ต่ำ | TC-G8-7 ระบุข้อมูลเป็นนิพจน์ Python `" " * 3 + "abcdefghi" + " " * 2` (U+0020) แทนสัญลักษณ์ `␣` · หัวข้อ 1.5 เพิ่มแถวให้สคริปต์ assert `len(raw) == 14` และ `len(raw.strip()) == 9` ก่อนกรอก และใช้ค่าเดียวกันทั้ง UI และ API | 1.5 · TC-G8-7 |
| (เพิ่มเติม) | — | พบระหว่างแก้: ลำดับรันเดิมในหัวข้อ 1.7 วาง TC-G9-5 ก่อน TC-G9-4 ทั้งที่ TC-G9-5 "ต่อจาก TC-G9-4" → ย้าย G9-5 ไปหลัง G9-4 · ตัวเลขสรุปหัวข้อ 2 · ตาราง Traceability · Exit Criteria ข้อ 1/2/4 · งบ GIF เฉลี่ย สร้างใหม่จากตาราง TC ด้วยสคริปต์ (Must 115 · Should 11 · Could 3 · UI 97 · API 32) | 1.7 · 2 · 3 · 4 · 1.8 · ความเสี่ยง 7 |
