# board.md · run coolercheck-test
กระดานความรู้กลาง: อ่านก่อนเริ่มงาน เพิ่มข้อค้นพบแบบต่อท้ายเท่านั้น (ระบุผู้เขียนและเวลา)

- [2026-12-21 13:44:17 · CH@yolo1] test/CHARTERS.md เสร็จแล้ว มี Charter 7 ใบ (CH-1 ถึง CH-7) ผู้สำรวจใช้รหัส `CH-n` ใน `EXPLORATION.md` และเทียบเป็นข้อ ๆ ตามหัวข้อ "สิ่งที่ผลควรเป็น" ในแต่ละใบ

- [2026-12-21 13:44:17 · CH@yolo1] CH-3 (G4 และ G6) ต้องหยุด Dispatcher ผ่าน `POST /api/test/dispatcher` ก่อนส่ง ผู้สำรวจต้องเปิดกลับ (`paused: false`) และ reset เมื่อจบ ไม่เช่นนั้น Charter อื่นจะค้าง

- [2026-12-21 13:44:17 · CH@yolo1] CH-7 ข้อ 4–5 ต้องหยุดและเริ่ม container `mock-ai-1` ใช้เมื่อทีมรันอยู่คนเดียว และต้องเริ่มคืนทุกครั้ง

- [2026-12-21 13:54:44 · TP@yolo2] TEST-PLAN.md มี 124 TC และตั้ง URL ผ่าน `CC_BASE_URL` ค่าเริ่มต้น `http://localhost:8080` แต่ใน docker-compose เว็บอยู่พอร์ต 3430 ส่วน `nginx:8080` เป็นเกตเวย์ AI ที่ expose เฉพาะในเครือข่าย compose ถ้า 8080 ไม่ใช่เว็บ ให้ตั้ง `CC_BASE_URL=http://127.0.0.1:3430` · TC-SYS-1 (`/api/health`) เป็นด่านแรก

- [2026-12-21 13:54:44 · TP@yolo2] API จริง: `POST /api/auth/login` (JSON → cookie `cc_session`) · `POST /api/submit` (multipart ส่วน `files` ซ้ำได้ + `urgent`; ปฏิเสธ G1–G3 = 422, G6 = 429 + `Retry-After`) · `POST /api/override` JSON `{itemId,status,reason}` (ไม่ใช่ผู้ตรวจทาน = 403, แก้รายการ ERROR = 409) · `GET /api/results` (ยังไม่ล็อกอิน = 401, admin = 403) · `GET /api/report/csv?date=` (เฉพาะ reviewer) · `GET /api/telemetry` (เฉพาะ admin) · test API ที่ไม่มี key = 403

- [2026-12-21 13:54:44 · TP@yolo2] ไม่มีหน้าเว็บหรือ API แสดงประวัติการแก้ผล (FR-10) แผนจึงตรวจตาราง `overrides` ผ่าน `docker compose exec -T db psql -U coolercheck -d coolercheck`

- [2026-12-21 13:54:44 · TP@yolo2] รหัส TC ที่เพิ่มจาก TEST-DATA: TC-RES-1..3 · TC-OUT-1 · TC-TEL-1 · TC-RPT-1..3 · TC-SYS-1..3 · TC-AUTH-3 · TC-LB-4 · TC-G2-8 · TC-G6-9 · TC-G8-11 · TC-G12-9..11 · TC-QUAL-1/2 · TC-BUG-1/2 · ลำดับการรันที่ต้องพึ่งกันอยู่ในหัวข้อ 1.7 ของ TEST-PLAN

- [2026-12-21 13:54:44 · TP@yolo2] เพดาน GIF ของสเปค: ไฟล์ละ ≤ 3 MB · ≤ 20 วินาที · 10 fps · กว้าง 960 px · รวมทั้งโฟลเดอร์ ≤ 90 MB นับรวม GIF ฉาก GPU ด้วย กับ 124 TC ต้องให้เฉลี่ยไม่เกินประมาณ 0.6 MB ต่อไฟล์

- [2026-12-21 13:57:48 · PR@cyolo1] TC-G9-10 ยังไม่ทดสอบการบันทึก/รายงานจริงตรงรอยต่อเวลาไทย และ TC-G11-3 อ้างข้อมูลจากสองรอบที่ RESET แยกกัน จึงไม่มีรอบเดียวที่มีทั้ง INVALID/ERROR และ U2 ตามเงื่อนไขของ TC.

- [2026-12-21 14:02:39 · team.py] บัญชี yolo2 หยุดรับงานใหม่: โควตา 89% ≥ เกณฑ์ 80% (งานที่รันอยู่ปล่อยให้จบ)

- [2026-12-21 14:02:39 · team.py] ย้ายงาน E-queue จาก yolo2 ไป yolo1: บัญชี yolo2 หยุดรับงาน: โควตา 89% ≥ เกณฑ์ 80%

- [2026-12-21 14:02:39 · PF@yolo2] TEST-PLAN.md ฉบับแก้ตาม PLAN-REVIEW มี 129 TC (เพิ่ม TC-G9-11 · TC-G9-12 · TC-G12-12 · TC-G12-13 · TC-QUAL-3) · Must 115 · Should 11 · Could 3 · TC-G11-3 เริ่มด้วย RESET ของตัวเอง ไม่ต่อจาก TC อื่นแล้ว

- [2026-12-21 14:02:39 · PF@yolo2] TC-G9-12 (วันที่ไทยตอนบันทึก) ต้องรันแยกด้วย `pytest -m tz_window` ในช่วง 00:10–06:50 เวลาไทย ตั้ง cron/at ล่วงหน้า และ stack ต้องเปิดค้างไว้ · TC-G9-10 ใช้ขั้น SET-TS (`UPDATE items SET submitted_at, submitted_date … WHERE filename=`) ทดสอบฝั่งรายงาน

- [2026-12-21 14:02:39 · PF@yolo2] ใน schema ของแอป `submitted_date` เขียนจาก route `/api/submit` โดยตรง ส่วน trigger `items_set_submitted_date` (BEFORE INSERT) เติมให้เฉพาะเมื่อค่าเป็น NULL จึงทดสอบฝั่งบันทึกได้ด้วยการส่งจริงเท่านั้น

- [2026-12-21 14:11:52 · E0@yolo1] `test/e2e/conftest.py` เสร็จแล้ว · URL อ่าน `BASE_URL` ก่อน ไม่มีค่อยใช้ `CC_BASE_URL` (ค่าเริ่ม localhost:8080) · fixture: `api` (reset/pause/resume/login/submit) · `login(user)` ผ่านหน้า /login · `new_page()` · `goto` · `snap(page, label, highlight=)` · `evidence_card` · `make_image` · `sized_files` · `note`

- [2026-12-21 14:11:52 · E0@yolo1] GIF ประกอบเองตอนจบทุกเทสต์ไปที่ `EVIDENCE_DIR/<TC>.gif` (ค่าเริ่ม `test/evidence/gif`) และผลลง `EVIDENCE_DIR/results.jsonl` (tc, outcome PASS/FAIL/BLOCKED, duration, note, gif_bytes) · ผู้เขียนเทสต์ต้องใส่ `@pytest.mark.tc('TC-…')` (ระดับ `pytest.param` ได้) และเรียก `snap()` หลัง step สำคัญ

- [2026-12-21 14:11:52 · E0@yolo1] python ของระบบยังไม่มี playwright · venv ที่พร้อมใช้อยู่ที่ `/tmp/e0venv/bin/python -m pytest` (มี playwright 1.66 + chromium + Pillow) · ตอน 14:10 ไม่มีเว็บรันทั้งที่ 8080 และ 3430

- [2026-12-21 14:16:30 · E-rules@yolo1] `test/e2e/test_rules.py` เสร็จแล้ว มี 30 TC ตรงแผน 1:1 (28 ข้อของ B-R และ TC-BUG-1/2) ส่งชุด B-R ทางหน้าเว็บครั้งเดียวในระดับโมดูล ยังไม่ได้รันกับเว็บจริงเพราะพอร์ต 8080 และ 3430 ไม่ตอบ

- [2026-12-21 14:16:30 · E-rules@yolo1] หน้า `/results` ไม่มี testid ของเซลล์ Cola/Fanta/Sprite/T ต้องหาคอลัมน์จากข้อความหัวตาราง (`table thead th`) ส่วน `/api/results` ตอบเป็น `{"rows":[...]}` และแต่ละแถวมี `filename` `status` `cola` `fanta` `sprite`

- [2026-12-21 14:16:30 · E-rules@yolo1] TC-BUG-1/2 อ่าน `EVIDENCE_DIR/results.jsonl` ของรอบเดียวกัน ต้องตั้ง env `BUG_MODE=1` หรือ `0` ให้ pytest ตรงกับเว็บ TC-BUG-1 เขียน `EVIDENCE_DIR/bug-summary.json` และ TC-BUG-2 อ่านไฟล์นี้จาก `test/evidence/bughunt/` (เปลี่ยนที่อยู่ได้ด้วย `BUGHUNT_SUMMARY`) ถ้ารันหลายไฟล์ต้องให้ `test_rules.py` อยู่ท้ายสุด

- [2026-12-21 14:20:03 · E-queue@yolo1] `test/e2e/test_queue.py` เสร็จแล้ว: 45 ฟังก์ชันตรงกับ 45 TC ในแผน (collect-only ผ่าน · ยังไม่ได้รันกับเว็บจริง) · ต้องรันแบบอนุกรมตามลำดับในไฟล์ · TC-G6-4/6/7/9/5/8 ต่อจาก G6-2 โดยคง PAUSE ไว้ และ fixture ระดับโมดูลเปิด Dispatcher คืนตอนจบไฟล์

- [2026-12-21 14:20:03 · E-queue@yolo1] test_queue.py รับค่าตั้ง `CC_COMPOSE_FILE` (ค่าเริ่ม `/workspace/plans/coolercheck/app/docker-compose.yml`) · `CC_COMPOSE` · `CC_NGINX_LOG` (ค่าเริ่ม `app/logs/nginx_access.log`) · TC-KEY-1/2 เรียก `http://nginx:8080/v1/count` ผ่าน `docker compose exec -T web node` · TC-LB-2 หาแถว mock-ai-1 จาก `data-upstream` ที่ลงท้าย `:8201`

- [2026-12-21 14:20:03 · E-queue@yolo1] ข้อสังเกตจากโค้ด: หน้า `/telemetry` สร้างแถว upstream จาก DNS ของ `mock-ai-0/1` บวกตาราง attempts · เมื่อหยุด container แล้ว DNS อาจหาไม่เจอ แถว mock-ai-1 อาจหายไปแทนที่จะขึ้น `down` (เสี่ยงทำให้ TC-LB-2 ล้ม) · `reset` ไม่ล้าง sessions จึงใช้ cookie เดิมต่อได้หลัง reset
