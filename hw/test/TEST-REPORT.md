# TEST-REPORT · CoolerCheck (โจทย์ข้อ 10 · แทร็ก A) · ระยะ D4

**โหมด:** `AI_MODE=mock` · `BUG_MODE=0` (ยกเว้น TC-BUG-1) · เว็บ: `docker compose -p cc-smoke` บนเครื่องผู้ทำ · เข้าที่ `http://localhost:3430` · เบราว์เซอร์: Chromium (Playwright python, headless) · วันที่รัน 21 ธ.ค. 2026

**ที่มาของผล:** `evidence/gif/results.jsonl` (1 บรรทัดต่อ TC เขียนโดย hook ใน `test/e2e/conftest.py` ไม่ได้พิมพ์มือ) · ล็อกรอบรัน `test/evidence/runs/` · GIF ต่อ TC ใน `evidence/gif/TC-*.gif`

## 1. สรุปผล

| รายการ | ค่า |
|---|---|
| Test Case ทั้งหมดในแผน | 129 |
| PASS | 127 |
| FAIL | 0 |
| BLOCKED | 2 (เหตุสภาพแวดล้อม ดูหัวข้อ 4) |
| Must ผ่าน | 113/115 (BLOCKED 2) |
| Should ผ่าน | 11/11 |
| Could ผ่าน | 3/3 |
| รอบรันครบชุดสุดท้าย (BUG_MODE=0, ไฟล์ทั้ง 4 + TC-BUG-2) | 124 passed · 3 skipped(BLOCKED) · 0 failed ใน 485 วินาที |
| GIF | 129 ไฟล์ · รวม 46.9 MB · ใหญ่สุด 0.86 MB (เพดาน 3 MB ต่อไฟล์ · 90 MB รวม) |

## 2. เทียบ Exit Criteria (TEST-PLAN หัวข้อ 4)

| # | เกณฑ์ | ผลจริง | ผล |
|---|---|---|---|
| 1 | Must ผ่าน 100% ของข้อที่รันได้ | 113/113 | ✔ |
| 2 | Should ≥ 90% | 11/11 | ✔ |
| 3 | Could ≥ 50% | 3/3 | ✔ |
| 4 | ทุก TC มีผลและ GIF ≤ เพดาน | 129/129 มีผล · 129/129 มี GIF · ใหญ่สุด 0.86 MB | ✔ |
| 5 | BLOCKED ≤ 3 และเป็นเหตุสภาพแวดล้อม | 2 (TC-QUAL-2 · TC-QUAL-3 รอผลเทรน GPU) · TC-G9-12 รันซ้ำ 22 ธ.ค. 00:12 น. (เวลาไทย) แล้ว PASS | ✔ (BLOCKED ที่เหลือเป็นเหตุ GPU เท่านั้น) |
| 6 | Defect เปิดค้าง Critical 0 · High 0 · Medium ≤ 2 | 0 / 0 / 0 (พบ 3 ข้อระหว่างรัน แก้และรันซ้ำผ่านแล้ว ดูหัวข้อ 3) | ✔ |
| 7 | FR 20/20 · BR 16/16 มี TC ที่ PASS ≥ 1 | ดูหัวข้อ 5 | FR 19/20 · BR 16/16 · **FR-17 ยังไม่มี TC ผ่าน** (TC-QUAL-2/3 BLOCKED รอผลเทรนจริง · แผนอนุญาตให้นับ BLOCKED ได้) → ปิดหลังวัน GPU |
| 8 | ค่าขอบ R1–R4 · G7 (ขั้นต่ำโจทย์ §9) 20/20 PASS ที่ BUG_MODE=0 | 27/27 (รหัสในโจทย์ §9 ครบ: TC-R1-1…6 · R2-1 · R3-1…4 · R4-1…6 · PRI-1…2 · MOCK-1) | ✔ |
| 9 | จับบั๊ก D5 ≥ 2 จาก 3 · ผิดพลาดเท็จ 0 | จับได้ 3/3 (R1 · R4 · G6) · TC-BUG-2 (กลับโหมดปกติ) PASS ผิดพลาดเท็จ 0 ดู `BUG-HUNT.md` | ✔ |
| 10 | ความนิ่ง: TC ที่ผลไม่คงที่ ≤ 2% | รันครบชุด 3 ครั้ง (ก่อนและหลังแก้เว็บ) ไม่พบ TC ที่ผลสลับเองโดยไม่มีการแก้เว็บ · ที่เปลี่ยนผลคือ 3 ข้อที่เว็บถูกแก้ (หัวข้อ 3) | ✔ บางส่วน: หลังแก้เว็บครั้งสุดท้ายรันครบชุดสำเร็จ 1 รอบ (ไม่ได้รันซ้ำ 3 รอบตามวิธีวัดในแผน) |
| 11 | 30 รายการ ≤ 60 วิ · /results 300 แถว ≤ 3,000 ms · ทั้งชุด ≤ 45 นาที | TC-G1-2: 2.2 วินาที · TC-RES-2: 64 ms · ทั้งชุด 8 นาที 5 วินาที | ✔ |

**ข้อสรุปตาม Exit Criteria:** ผ่านครบทุกข้อในตัวเลข ยกเว้น TC-QUAL-2/3 ที่รอผลเทรนจริงจากวัน GPU ให้ถือเป็น *ยังไม่ปิดงานทดสอบ* จนกว่าจะรันซ้ำและมาอัปเดตไฟล์นี้

## 3. ข้อบกพร่องที่พบ (แยกเว็บผิด / แผนผิด / สคริปต์ผิด)

พบจากการรันครั้งแรกของชุดทดสอบ (รอบที่ 1: ผ่าน 101 · ล้ม 2 · BLOCKED 24) และรอบที่ 2 (ผ่าน 123 · ล้ม 1) ทั้งหมดแก้แล้วและรันซ้ำผ่าน (รอบที่ 3)

| รหัส | TC ที่จับได้ | ประเภท | ความรุนแรง | สิ่งที่ผิด | การแก้ | สถานะ |
|---|---|---|---|---|---|---|
| DEF-1 | TC-G12-10 | **เว็บผิด** | Medium | `/results` ของ `admin1` ตอบ HTTP 200 พร้อมข้อความ "403" ในหน้า (ไม่ใช่ 403 จริง) ทั้งที่หน้า `/submit` `/report` `/telemetry` ใช้ `forbidden()` ถูกแล้ว | `web/app/results/page.tsx` เรียก `forbidden()` | แก้แล้ว · TC-G12-10 PASS |
| DEF-2 | TC-RPT-2 | **เว็บผิด** | High | ช่องวันที่ `report-date` ใช้ `value={date}` โดยไม่มี handler ทำให้ React รีเซ็ตค่ากลับเป็นวันนี้ทุกครั้งที่ผู้ใช้เลือกวันอื่น → ดูรายงานย้อนหลังไม่ได้ (FR-11/US-25) | `web/app/report/page.tsx` ใช้ `defaultValue` | แก้แล้ว · TC-RPT-2 PASS |
| DEF-3 | TC-LB-2 | **เว็บผิด** | Medium | หน้า `/telemetry` ตีความ `$upstream_addr` แบบ failover (`…:8201, …:8101`) โดยนับทุก hop ว่าตอบสำเร็จ → upstream ที่ดับยังขึ้น `up` (ขัด V16/FR-13) · NGINX failover เองทำงานถูก (20/20 ได้ผล) | `web/app/telemetry/page.tsx` นับเฉพาะ hop สุดท้ายเป็น ok | แก้แล้ว · TC-LB-1…4 PASS |
| ENV-1 | TC-G8-1…11 · TC-G5-3 · TC-OUT-1 · TC-LB-1…4 · TC-KEY-1…2 · TC-G9-10 · TC-QUAL-1…3 (24 ข้อ BLOCKED ในรอบที่ 1) | **สคริปต์ผิด** (ค่าตั้งต้น) | Low | ค่าเริ่มต้นของ path ใน `test_*.py` ชี้ไปโฟลเดอร์ในคอนเทนเนอร์ผู้เขียน (`/workspace/plans/...`) ทำให้ TC ที่ต้องใช้ `docker compose`/ล็อก NGINX/โค้ดแอปข้ามตัวเอง | ตั้ง env `CC_COMPOSE_FILE` `CC_COMPOSE` `CC_NGINX_LOG` `CC_APP_DIR` ตอนรัน (ระบุใน `RUN.md`) | แก้แล้ว · เหลือ BLOCKED จริง 3 ข้อ |

ไม่พบข้อบกพร่องประเภท **แผนผิด** (ค่าคาดหวังในแผนตรงกับ REQUIREMENTS) ในการรันครั้งนี้ · ผลตรวจไขว้ของ Codex (6 ข้อ) แก้ในแผนก่อนรันแล้ว ดู `PLAN-REVIEW.md`

## 4. TC ที่ BLOCKED

| TC | เหตุ | ทำอย่างไรต่อ |
|---|---|---|
| TC-QUAL-2 | ไม่พบโฟลเดอร์ผลเทรน <repo>/hw/test/e2e/../../app/results/train (ตั้ง CC_TRAIN_DIR) | รันซ้ำหลังมี `hw/results/train/` จากวัน GPU |
| TC-QUAL-3 | ไม่พบโฟลเดอร์ผลเทรน <repo>/hw/test/e2e/../../app/results/train (ตั้ง CC_TRAIN_DIR) | รันซ้ำหลังมี `hw/results/train/` จากวัน GPU |
## 5. Traceability ที่ผ่านจริง (FR / BR → TC)

| ข้อกำหนด | TC ที่ผูก | PASS | BLOCKED | ผล |
|---|---|---|---|---|
| FR-01 | 4 | 4 | 0 | ✔ |
| FR-02 | 14 | 14 | 0 | ✔ |
| FR-03 | 20 | 20 | 0 | ✔ |
| FR-04 | 9 | 9 | 0 | ✔ |
| FR-05 | 5 | 5 | 0 | ✔ |
| FR-06 | 10 | 10 | 0 | ✔ |
| FR-07 | 29 | 29 | 0 | ✔ |
| FR-08 | 9 | 9 | 0 | ✔ |
| FR-09 | 14 | 14 | 0 | ✔ |
| FR-10 | 3 | 3 | 0 | ✔ |
| FR-11 | 20 | 20 | 0 | ✔ |
| FR-12 | 7 | 7 | 0 | ✔ |
| FR-13 | 10 | 10 | 0 | ✔ |
| FR-14 | 2 | 2 | 0 | ✔ |
| FR-15 | 5 | 5 | 0 | ✔ |
| FR-16 | 2 | 2 | 0 | ✔ |
| FR-17 | 2 | 0 | 2 | ✘ |
| FR-18 | 6 | 6 | 0 | ✔ |
| FR-19 | 9 | 9 | 0 | ✔ |
| FR-20 | 2 | 1 | 1 | ✔ |
| BR-R1 | 9 | 9 | 0 | ✔ |
| BR-R2 | 5 | 5 | 0 | ✔ |
| BR-R3 | 6 | 6 | 0 | ✔ |
| BR-R4 | 8 | 8 | 0 | ✔ |
| BR-G1 | 7 | 7 | 0 | ✔ |
| BR-G2 | 8 | 8 | 0 | ✔ |
| BR-G3 | 5 | 5 | 0 | ✔ |
| BR-G4 | 4 | 4 | 0 | ✔ |
| BR-G5 | 4 | 4 | 0 | ✔ |
| BR-G6 | 10 | 10 | 0 | ✔ |
| BR-G7 | 5 | 5 | 0 | ✔ |
| BR-G8 | 13 | 13 | 0 | ✔ |
| BR-G9 | 18 | 18 | 0 | ✔ |
| BR-G10 | 7 | 7 | 0 | ✔ |
| BR-G11 | 4 | 4 | 0 | ✔ |
| BR-G12 | 15 | 15 | 0 | ✔ |

ข้อกำหนดที่ไม่มี TC ผ่านเลย: ['FR-17']


## 6. ผลรายข้อของทุก Test Case

ผล = `evidence/gif/results.jsonl` · GIF = `evidence/gif/<TC>.gif`

| TC | ชื่อ | FR/BR | ความสำคัญ | ผล | วินาที | GIF |
|---|---|---|---|---|---|---|
| TC-R1-1 | R1 T = 9 ต่ำกว่าเส้น 10 | FR-07 · BR-R1 | Must | **PASS** | 5.3 | `TC-R1-1.gif` (577 KB) |
| TC-R1-2 | R1 T = 10 เท่าเส้น 10 | FR-07 · BR-R1 | Must | **PASS** | 0.9 | `TC-R1-2.gif` (577 KB) |
| TC-R1-3 | R1 T = 11 สูงกว่าเส้น 10 | FR-07 · BR-R1 | Must | **PASS** | 0.9 | `TC-R1-3.gif` (577 KB) |
| TC-R1-4 | R1 T = 19 ต่ำกว่าเส้น 20 | FR-07 · BR-R1 | Must | **PASS** | 0.9 | `TC-R1-4.gif` (577 KB) |
| TC-R1-5 | R1 T = 20 เท่าเส้น 20 | FR-07 · BR-R1 | Must | **PASS** | 0.9 | `TC-R1-5.gif` (577 KB) |
| TC-R1-6 | R1 T = 21 สูงกว่าเส้น 20 | FR-07 · BR-R1 | Must | **PASS** | 0.9 | `TC-R1-6.gif` (577 KB) |
| TC-R2-1 | R2 ยี่ห้อหมด N = 0 (ขั้นต่ำของโจทย์) | FR-07 · BR-R2 | Must | **PASS** | 0.9 | `TC-R2-1.gif` (578 KB) |
| TC-R2-2 | R2 N = 1 เท่าเส้นตามตารางโจทย์ (ไม่เข้า R2) | FR-07 · BR-R2 | Must | **PASS** | 0.9 | `TC-R2-2.gif` (578 KB) |
| TC-R2-3 | R2 N = 2 สูงกว่าเส้น | FR-07 · BR-R2 | Must | **PASS** | 1.0 | `TC-R2-3.gif` (578 KB) |
| TC-R3-1 | R3 N = 1 ยี่ห้อใกล้หมด | FR-07 · BR-R3 | Must | **PASS** | 1.0 | `TC-R3-1.gif` (578 KB) |
| TC-R3-2 | R3 N = 2 ต่ำกว่าเส้น N = 3 | FR-07 · BR-R3 | Must | **PASS** | 0.9 | `TC-R3-2.gif` (578 KB) |
| TC-R3-3 | R3 N = 3 เท่าเส้น | FR-07 · BR-R3 | Must | **PASS** | 0.9 | `TC-R3-3.gif` (577 KB) |
| TC-R3-4 | R3 N = 4 สูงกว่าเส้น | FR-07 · BR-R3 | Must | **PASS** | 0.9 | `TC-R3-4.gif` (578 KB) |
| TC-R4-1 | R4 T = 0 ต่ำกว่าเส้น T = 1 | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-1.gif` (576 KB) |
| TC-R4-2 | R4 T = 1 เท่าเส้น (ใช้ R1 · R2) | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-2.gif` (580 KB) |
| TC-R4-3 | R4 T = 2 สูงกว่าเส้น T = 1 | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-3.gif` (566 KB) |
| TC-R4-4 | R4 T = 44 ต่ำกว่าเส้น T = 45 | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-4.gif` (554 KB) |
| TC-R4-5 | R4 T = 45 เท่าเส้น | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-5.gif` (542 KB) |
| TC-R4-6 | R4 T = 46 สูงกว่าเส้น | FR-07 · BR-R4 | Must | **PASS** | 0.9 | `TC-R4-6.gif` (527 KB) |
| TC-PRI-1 | G7 R2 ชน R4 (ขั้นต่ำของโจทย์) | FR-07 · BR-G7 · BR-R2 · BR-R4 | Must | **PASS** | 0.9 | `TC-PRI-1.gif` (515 KB) |
| TC-PRI-2 | G7 R1/R3 ชน R4 (ขั้นต่ำของโจทย์) | FR-07 · BR-G7 · BR-R3 · BR-R4 | Must | **PASS** | 0.9 | `TC-PRI-2.gif` (501 KB) |
| TC-PRI-3 | G7 R1 `ALERT` เหนือกว่า | FR-07 · BR-G7 · BR-R1 | Must | **PASS** | 0.9 | `TC-PRI-3.gif` (486 KB) |
| TC-PRI-4 | G7 R1 `OK` แต่ R3 ดันเป็น `WARN` | FR-07 · BR-G7 · BR-R1 · BR-R3 | Must | **PASS** | 1.0 | `TC-PRI-4.gif` (471 KB) |
| TC-PRI-5 | G7 R1 `WARN` ชน R2 `ALERT` | FR-07 · BR-G7 · BR-R1 · BR-R2 | Must | **PASS** | 0.9 | `TC-PRI-5.gif` (277 KB) |
| TC-MOCK-1 | Mock ชื่อไฟล์ไม่ตรงรูปแบบ (ขั้นต่ำของโจทย์) | FR-15 · FR-07 | Must | **PASS** | 1.0 | `TC-MOCK-1.gif` (324 KB) |
| TC-MOCK-2 | Mock ชื่อไฟล์มีข้อความต่อท้าย | FR-15 · FR-07 | Must | **PASS** | 1.0 | `TC-MOCK-2.gif` (325 KB) |
| TC-MOCK-3 | Mock ค่าในชื่อเกิน 999 (ข้อตัดสินใจ 5.2) | FR-15 · FR-07 | Could | **PASS** | 1.0 | `TC-MOCK-3.gif` (324 KB) |
| TC-RES-1 | แสดงจำนวนขวด 3 ยี่ห้อและ T ในแถวผล | FR-08 · FR-06 · FR-07 | Must | **PASS** | 1.0 | `TC-RES-1.gif` (324 KB) |
| TC-G1-1 | ชุด 29 รูป (ต่ำกว่าขอบบน) | FR-03 · FR-04 · BR-G1 | Must | **PASS** | 4.7 | `TC-G1-1.gif` (335 KB) |
| TC-G1-2 | ชุด 30 รูป (เท่าขอบบน) + เวลา 60 วินาที | FR-03 · FR-04 · BR-G1 | Must | **PASS** | 4.7 | `TC-G1-2.gif` (392 KB) |
| TC-G1-3 | ชุด 31 รูป (เกินขอบบน) | FR-03 · BR-G1 | Must | **PASS** | 2.7 | `TC-G1-3.gif` (323 KB) |
| TC-G1-4 | ชุด 0 รูป (ต่ำกว่าขอบล่าง) | FR-03 · BR-G1 | Must | **PASS** | 2.7 | `TC-G1-4.gif` (299 KB) |
| TC-G1-5 | ชุด 1 รูป (เท่าขอบล่าง) | FR-03 · FR-04 · BR-G1 | Must | **PASS** | 4.9 | `TC-G1-5.gif` (306 KB) |
| TC-G1-6 | ชุด 2 รูป (สูงกว่าขอบล่าง) | FR-03 · FR-04 · BR-G1 | Must | **PASS** | 4.9 | `TC-G1-6.gif` (316 KB) |
| TC-G2-1 | ไฟล์ 5,242,879 ไบต์ (ต่ำกว่าเส้น) | FR-03 · BR-G2 | Must | **PASS** | 5.0 | `TC-G2-1.gif` (306 KB) |
| TC-G2-2 | ไฟล์ 5,242,880 ไบต์ = 5 × 1024 × 1024 (เท่าเส้น) | FR-03 · BR-G2 | Must | **PASS** | 4.9 | `TC-G2-2.gif` (306 KB) |
| TC-G2-3 | ไฟล์ 5,242,881 ไบต์ (เกินเส้น) | FR-03 · BR-G2 | Must | **PASS** | 2.8 | `TC-G2-3.gif` (305 KB) |
| TC-G2-4 | ชุดผสม: รูปเกินขนาด 1 รูปทำให้ทั้งชุดตก (atomic) | FR-03 · FR-04 · BR-G2 | Must | **PASS** | 2.7 | `TC-G2-4.gif` (313 KB) |
| TC-G2-5 | ชนิด `.png` รับ | FR-03 · BR-G2 | Must | **PASS** | 4.9 | `TC-G2-5.gif` (305 KB) |
| TC-G2-6 | ชนิด `.gif` ปฏิเสธ | FR-03 · BR-G2 | Must | **PASS** | 2.7 | `TC-G2-6.gif` (304 KB) |
| TC-G2-7 | ชนิด `.webp` และ `.pdf` ปฏิเสธ (แยก 2 ชุด) | FR-03 · BR-G2 | Must | **PASS** | 3.7 | `TC-G2-7.gif` (465 KB) |
| TC-G2-8 | นามสกุล `.jpeg` และตัวพิมพ์ใหญ่ `.JPG` รับ (ข้อตัดสินใจ 5.3) | FR-03 · BR-G2 | Should | **PASS** | 4.9 | `TC-G2-8.gif` (316 KB) |
| TC-G3-1 | ชุดด่วน 4 รูป (ต่ำกว่าเส้น) | FR-03 · FR-08 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-1.gif` (334 KB) |
| TC-G3-2 | ชุดด่วน 5 รูป (เท่าเส้น) | FR-03 · FR-08 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-2.gif` (334 KB) |
| TC-G3-3 | ชุดด่วน 6 รูป (เกินเส้น) | FR-03 · BR-G3 | Must | **PASS** | 2.7 | `TC-G3-3.gif` (309 KB) |
| TC-G3-4 | ชุดปกติ 6 รูปไม่ติดเพดานด่วน | FR-03 · FR-08 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-4.gif` (333 KB) |
| TC-G4-1 | ลำดับ 4 : 1 ปกติ 10 + ด่วน 5 + 5 (ฉาก V9) | FR-05 · BR-G4 | Must | **PASS** | 4.6 | `TC-G4-1.gif` (297 KB) |
| TC-G4-2 | ไม่มีปกติรอ ด่วนติดกันเกิน 4 ได้ | FR-05 · BR-G4 | Must | **PASS** | 4.8 | `TC-G4-2.gif` (267 KB) |
| TC-G4-3 | ด่วนหมดแล้วกลับไปปกติตามเวลาที่รับ | FR-05 · BR-G4 | Must | **PASS** | 3.6 | `TC-G4-3.gif` (266 KB) |
| TC-G4-4 | `data-seq` ไม่ซ้ำ ไม่ข้าม และเริ่ม 1 ใหม่หลัง reset | FR-05 · FR-15 · BR-G4 | Must | **PASS** | 8.1 | `TC-G4-4.gif` (540 KB) |
| TC-RES-3 | แถวที่ยังไม่ถูกหยิบ: seq ว่าง attempts 0 | FR-04 · FR-05 · FR-08 | Must | **PASS** | 3.8 | `TC-RES-3.gif` (365 KB) |
| TC-OUT-1 | Outbox: 1 แถวต่อภาพ พร้อมเขต ด่วน วันที่ไทย และไบต์ภาพ | FR-04 · BR-G1 | Must | **PASS** | 3.6 | `TC-OUT-1.gif` (328 KB) |
| TC-RES-2 | `/results` หน้าเดียว ≥ 300 แถว ใหม่อยู่บน ≤ 3 วินาที | FR-08 | Must | **PASS** | 20.7 | `TC-RES-2.gif` (587 KB) |
| TC-G5-1 | ไม่ล้ม ได้ผลครั้งแรก | FR-06 · BR-G5 | Must | **PASS** | 4.9 | `TC-G5-1.gif` (305 KB) |
| TC-G5-2 | `fail2` ล้ม 2 ครั้ง สำเร็จครั้งที่ 3 | FR-06 · BR-G5 | Must | **PASS** | 5.1 | `TC-G5-2.gif` (348 KB) |
| TC-G5-3 | `poison` ล้ม 3 ครั้ง → `ERROR` ไม่มีครั้งที่ 4 | FR-06 · BR-G5 | Must | **PASS** | 10.4 | `TC-G5-3.gif` (402 KB) |
| TC-G5-4 | ชุดผสม: รายการล้มไม่กระทบรายการอื่น (ฉาก V10) | FR-06 · BR-G5 | Must | **PASS** | 5.0 | `TC-G5-4.gif` (337 KB) |
| TC-G6-1 | P + n = 199 รับ | FR-19 · FR-13 · BR-G6 | Must | **PASS** | 2.6 | `TC-G6-1.gif` (200 KB) |
| TC-G6-2 | P + n = 200 รับ | FR-19 · FR-13 · BR-G6 | Must | **PASS** | 2.6 | `TC-G6-2.gif` (201 KB) |
| TC-G6-3 | P + n = 201 ได้ 429 | FR-19 · FR-03 · BR-G6 | Must | **PASS** | 4.9 | `TC-G6-3.gif` (441 KB) |
| TC-G6-4 | P = 200 แล้วเขตอื่นส่ง 1 รูป ได้ 429 (P นับทั้งระบบ) | FR-19 · BR-G6 | Must | **PASS** | 0.3 | `TC-G6-4.gif` (69 KB) |
| TC-G6-5 | ชุดด่วนไม่นับและไม่ถูก 429 | FR-19 · FR-13 · BR-G6 · BR-G3 | Must | **PASS** | 4.6 | `TC-G6-5.gif` (398 KB) |
| TC-G6-6 | P + n = 208 → `Retry-After: 60` | FR-19 · BR-G6 | Must | **PASS** | 0.3 | `TC-G6-6.gif` (68 KB) |
| TC-G6-7 | P + n = 209 → `Retry-After: 120` | FR-19 · BR-G6 | Must | **PASS** | 0.3 | `TC-G6-7.gif` (68 KB) |
| TC-G6-8 | เพดานคืนค่าเมื่องานเสร็จ | FR-19 · BR-G6 | Must | **PASS** | 14.8 | `TC-G6-8.gif` (209 KB) |
| TC-G6-9 | สูตร `Retry-After` ที่ 216 และ 217 | FR-19 · BR-G6 | Should | **PASS** | 0.3 | `TC-G6-9.gif` (55 KB) |
| TC-TEL-1 | `telemetry-pending` นับเฉพาะปกติทั้ง 2 เขต · `upstream-row` ครบแอตทริบ | FR-13 · BR-G6 | Should | **PASS** | 9.6 | `TC-TEL-1.gif` (721 KB) |
| TC-LB-1 | `least_conn` กระจายไป 2 upstream (ฉาก V15) | FR-18 · FR-13 · FR-06 | Must | **PASS** | 4.7 | `TC-LB-1.gif` (258 KB) |
| TC-LB-2 | Failover: หยุด `mock-ai-1` แล้วงานไม่ `ERROR` (ฉาก V16) | FR-18 · FR-06 · FR-13 | Must | **PASS** | 25.2 | `TC-LB-2.gif` (238 KB) |
| TC-LB-3 | เปิด `mock-ai-1` กลับแล้วได้งานอีก | FR-18 · FR-13 | Must | **PASS** | 20.3 | `TC-LB-3.gif` (250 KB) |
| TC-LB-4 | รูปแบบล็อก NGINX `hw` และ `request_id` ตรงกับผล | FR-18 · FR-06 | Must | **PASS** | 2.4 | `TC-LB-4.gif` (322 KB) |
| TC-KEY-1 | NGINX ไม่มี `Authorization` → 401 | FR-18 · FR-06 | Must | **PASS** | 0.3 | `TC-KEY-1.gif` (60 KB) |
| TC-KEY-2 | NGINX key ผิด → 401 | FR-18 · FR-06 | Must | **PASS** | 0.3 | `TC-KEY-2.gif` (66 KB) |
| TC-G8-1 | เหตุผล 9 ตัวอักษร (ต่ำกว่าเส้น) | FR-09 · BR-G8 | Must | **PASS** | 4.2 | `TC-G8-1.gif` (388 KB) |
| TC-G8-2 | เหตุผล 10 ตัวอักษร (เท่าเส้น) + บันทึกประวัติครบ | FR-09 · FR-10 · BR-G8 | Must | **PASS** | 3.9 | `TC-G8-2.gif` (387 KB) |
| TC-G8-3 | เหตุผล 11 ตัวอักษร (สูงกว่าเส้น) | FR-09 · BR-G8 | Must | **PASS** | 3.8 | `TC-G8-3.gif` (386 KB) |
| TC-G8-4 | ภาษาไทย 9 code point | FR-09 · BR-G8 | Must | **PASS** | 4.1 | `TC-G8-4.gif` (389 KB) |
| TC-G8-5 | ภาษาไทย 10 code point (สระ/วรรณยุกต์นับ 1) | FR-09 · BR-G8 | Must | **PASS** | 4.0 | `TC-G8-5.gif` (386 KB) |
| TC-G8-6 | ภาษาไทย 11 code point | FR-09 · BR-G8 | Must | **PASS** | 3.9 | `TC-G8-6.gif` (385 KB) |
| TC-G8-7 | ตัดช่องว่างหัวท้ายก่อนนับ | FR-09 · BR-G8 | Must | **PASS** | 4.1 | `TC-G8-7.gif` (387 KB) |
| TC-G8-8 | ผู้ไม่ใช่ผู้ตรวจทานแก้ผลไม่ได้ | FR-02 · FR-09 · BR-G8 · BR-G12 | Must | **PASS** | 10.2 | `TC-G8-8.gif` (859 KB) |
| TC-G8-9 | แก้ซ้ำ 2 ครั้ง: ประวัติ append-only และสถานะเดิมคงที่ | FR-10 · BR-G8 | Must | **PASS** | 4.4 | `TC-G8-9.gif` (561 KB) |
| TC-G8-10 | รายการ `ERROR` แก้ผลไม่ได้ (ข้อตัดสินใจ 5.5) | FR-09 · BR-G8 | Must | **PASS** | 3.8 | `TC-G8-10.gif` (295 KB) |
| TC-G8-11 | แก้เป็นสถานะเดิมยอมรับและบันทึกประวัติ (ข้อตัดสินใจ 5.5) | FR-09 · FR-10 · BR-G8 | Could | **PASS** | 4.0 | `TC-G8-11.gif` (388 KB) |
| TC-G10-1 | 59.9 → แดง (ต่ำกว่าเส้น 60.0) | FR-11 · BR-G10 · BR-G9 | Should | **PASS** | 12.9 | `TC-G10-1.gif` (318 KB) |
| TC-G10-2 | 60.0 → ไม่แดง (เท่าเส้น) | FR-11 · BR-G10 · BR-G9 | Should | **PASS** | 5.9 | `TC-G10-2.gif` (596 KB) |
| TC-G10-3 | 60.1 → ไม่แดง (สูงกว่าเส้น) | FR-11 · BR-G10 · BR-G9 | Should | **PASS** | 5.9 | `TC-G10-3.gif` (599 KB) |
| TC-G9-1 | ปัดครึ่งขึ้นพอดี 6.25 → 6.3 | FR-11 · BR-G9 · BR-G10 | Must | **PASS** | 5.9 | `TC-G9-1.gif` (579 KB) |
| TC-G9-2 | ทศนิยมไม่ลงตัว 66.666… → 66.7 | FR-11 · BR-G9 | Must | **PASS** | 5.9 | `TC-G9-2.gif` (571 KB) |
| TC-G9-3 | ไม่นับ `INVALID` และ `ERROR` ในตัวหาร แต่นับใน `total` | FR-11 · BR-G9 | Must | **PASS** | 5.9 | `TC-G9-3.gif` (611 KB) |
| TC-G9-4 | ตัวหาร 0 (มีแต่ `INVALID`) → `NA` | FR-11 · BR-G9 · BR-G10 | Must | **PASS** | 5.9 | `TC-G9-4.gif` (569 KB) |
| TC-G9-5 | เขตที่ไม่มีรายการเลย → `NA` และ total 0 | FR-11 · BR-G9 | Must | **PASS** | 2.3 | `TC-G9-5.gif` (300 KB) |
| TC-G9-6 | อัตราเปลี่ยนตามการแก้ผล `WARN → OK` | FR-11 · FR-09 · BR-G9 · BR-G8 | Must | **PASS** | 3.4 | `TC-G9-6.gif` (513 KB) |
| TC-G9-7 | แก้ `OK → ALERT` แล้วกลายเป็นแดง | FR-11 · FR-09 · BR-G9 · BR-G10 | Must | **PASS** | 6.8 | `TC-G9-7.gif` (782 KB) |
| TC-G9-8 | แก้ `INVALID → OK` แล้วเข้าตัวหาร | FR-11 · FR-09 · BR-G9 | Must | **PASS** | 3.3 | `TC-G9-8.gif` (453 KB) |
| TC-G9-11 | ตัวหาร 0 เพราะมีแต่ `ERROR` และแต่ `INVALID` ปน `ERROR` → `NA` ไม่แดง | FR-11 · BR-G9 · BR-G10 | Must | **PASS** | 5.5 | `TC-G9-11.gif` (462 KB) |
| TC-G9-9 | แยกเขต U1 / U2 | FR-11 · BR-G9 · BR-G12 | Must | **PASS** | 9.2 | `TC-G9-9.gif` (829 KB) |
| TC-G9-10 | รายงานแยกวันตาม Asia/Bangkok ที่เส้น 17:00:00Z (ข้อมูลขอบเวลา) | FR-04 · FR-11 · FR-12 · BR-G9 · BR-G11 | Must | **PASS** | 5.5 | `TC-G9-10.gif` (583 KB) |
| TC-G9-12 | ส่งจริงหลังเที่ยงคืนไทยแต่ยังเป็นวันก่อนตาม UTC → บันทึกและรายงานเป็นว | FR-04 · FR-11 · BR-G9 | Must | **PASS** | 5.4 | `TC-G9-12.gif` (463 KB) |
| TC-G11-1 | CSV หัวคอลัมน์ตามลำดับ | FR-12 · BR-G11 | Should | **PASS** | 2.6 | `TC-G11-1.gif` (294 KB) |
| TC-G11-2 | CSV แถวข้อมูลของ TC-G10-2 | FR-12 · BR-G11 · BR-G9 | Should | **PASS** | 2.4 | `TC-G11-2.gif` (339 KB) |
| TC-G11-3 | ทุกค่าใน CSV ตรงกับ `report-row` (รอบเดียวมีครบทุกสถานะ 2 เขต) | FR-12 · BR-G11 · BR-G9 | Should | **PASS** | 4.8 | `TC-G11-3.gif` (393 KB) |
| TC-RPT-1 | `/report` เปิดมาเป็นวันนี้และมี 2 แถวเสมอ | FR-11 | Must | **PASS** | 2.4 | `TC-RPT-1.gif` (271 KB) |
| TC-RPT-2 | เลือกวันที่อื่นใน `report-date` | FR-11 · FR-12 | Could | **PASS** | 2.5 | `TC-RPT-2.gif` (349 KB) |
| TC-RPT-3 | `total` นับเฉพาะสถานะสุดท้าย | FR-11 · BR-G9 | Must | **PASS** | 6.7 | `TC-RPT-3.gif` (715 KB) |
| TC-QUAL-1 | สูตรวัดคุณภาพ `status_agreement` · `wape_*` (ตัวอย่างโจทย์ §6) | FR-20 · FR-07 | Must | **PASS** | 0.2 | `TC-QUAL-1.gif` (115 KB) |
| TC-QUAL-2 | หลักฐานการแบ่งข้อมูล: ขนาด split และไม่ใช้ Test Set | FR-17 | Must | **BLOCKED** | 0.1 | `TC-QUAL-2.gif` (13 KB) |
| TC-QUAL-3 | หลักฐานการเทรน: config · log · การเลือก checkpoint/threshold · asset | FR-17 · FR-20 | Must | **BLOCKED** | 0.1 | `TC-QUAL-3.gif` (13 KB) |
| TC-AUTH-1 | ล็อกอินครบ 4 บัญชี | FR-01 | Must | **PASS** | 5.7 | `TC-AUTH-1.gif` (436 KB) |
| TC-AUTH-2 | รหัสผิดเข้าไม่ได้ | FR-01 | Must | **PASS** | 1.3 | `TC-AUTH-2.gif` (189 KB) |
| TC-AUTH-3 | session cookie เป็น `HttpOnly` | FR-01 | Must | **PASS** | 1.7 | `TC-AUTH-3.gif` (189 KB) |
| TC-G12-1 | `staff2` ไม่เห็นรายการของ U1 (หน้าและ API) | FR-02 · FR-08 · BR-G12 | Must | **PASS** | 7.1 | `TC-G12-1.gif` (460 KB) |
| TC-G12-2 | `reviewer1` เห็นทุกเขต | FR-02 · FR-08 · BR-G12 | Must | **PASS** | 3.5 | `TC-G12-2.gif` (274 KB) |
| TC-G12-3 | `admin1` ส่งงานไม่ได้ | FR-02 · BR-G12 | Must | **PASS** | 2.4 | `TC-G12-3.gif` (182 KB) |
| TC-G12-4 | `admin1` แก้ผลไม่ได้ | FR-02 · FR-09 · BR-G12 · BR-G8 | Must | **PASS** | 3.5 | `TC-G12-4.gif` (194 KB) |
| TC-G12-5 | `staff1` เปิด `/telemetry` ไม่ได้ | FR-02 · FR-13 · BR-G12 | Must | **PASS** | 2.1 | `TC-G12-5.gif` (160 KB) |
| TC-G12-6 | `staff1` เปิด `/report` ไม่ได้ | FR-02 · FR-11 · BR-G12 | Must | **PASS** | 2.1 | `TC-G12-6.gif` (160 KB) |
| TC-G12-7 | `admin1` เห็น `/telemetry` | FR-02 · FR-13 · BR-G12 | Should | **PASS** | 2.2 | `TC-G12-7.gif` (158 KB) |
| TC-G12-8 | ยังไม่ล็อกอินเปิดหน้าที่ต้องล็อกอิน | FR-01 · FR-02 · BR-G12 | Must | **PASS** | 2.5 | `TC-G12-8.gif` (181 KB) |
| TC-G12-9 | `reviewer1` เปิด `/telemetry` ไม่ได้ | FR-02 · FR-13 · BR-G12 | Must | **PASS** | 2.2 | `TC-G12-9.gif` (162 KB) |
| TC-G12-10 | `admin1` ดูผลไม่ได้ | FR-02 · FR-08 · BR-G12 | Must | **PASS** | 2.4 | `TC-G12-10.gif` (146 KB) |
| TC-G12-11 | CSV ให้เฉพาะผู้ตรวจทาน | FR-02 · FR-12 · BR-G12 | Must | **PASS** | 0.4 | `TC-G12-11.gif` (75 KB) |
| TC-G12-12 | `reviewer1` ส่งงานไม่ได้ (หน้าและ API) | FR-02 · FR-03 · BR-G12 | Should | **PASS** | 2.3 | `TC-G12-12.gif` (162 KB) |
| TC-G12-13 | `admin1` เปิดรายงานไม่ได้ (หน้าและ API) | FR-02 · FR-11 · FR-12 · BR-G12 | Must | **PASS** | 3.4 | `TC-G12-13.gif` (202 KB) |
| TC-SYS-1 | `/api/health` | FR-14 | Must | **PASS** | 0.4 | `TC-SYS-1.gif` (50 KB) |
| TC-SYS-2 | `build-stamp` ท้ายทุกหน้า | FR-14 | Must | **PASS** | 9.5 | `TC-SYS-2.gif` (876 KB) |
| TC-SYS-3 | Test API ต้องมี `X-Test-Key` | FR-15 | Must | **PASS** | 0.7 | `TC-SYS-3.gif` (97 KB) |
| TC-BUG-1 | `BUG_MODE=1` ชุดทดสอบจับกติกาที่ผิดได้ | FR-16 | Must | **PASS** | 0.1 | `TC-BUG-1.gif` (73 KB) |
| TC-BUG-2 | กลับเป็น `BUG_MODE=0` ถูกต้อง 100% | FR-16 | Must | **PASS** | 0.2 | `TC-BUG-2.gif` (75 KB) |


## 7. ผลรัน TC-QUAL กับผลเทรนจริง (22 ธ.ค. 2026, หลังวัน GPU)

รันซ้ำด้วย `CC_TRAIN_DIR=hw/results/train` (ผลเทรนจริงจาก 2×RTX 3090):

| TC | ผล | รายละเอียด |
|---|---|---|
| TC-QUAL-1 | **PASS** | |
| TC-QUAL-2 | **BLOCKED (บางส่วน)** | ข้ออื่นผ่าน; ข้อ (ค) ต้องใช้ Test Set ในเครื่อง (`CC_TESTSET_DIR`) ซึ่งไม่มี จึงยืนยันไม่ได้ว่าไม่ได้ใช้ Test Set ด้วยการเทียบไฟล์ |
| TC-QUAL-3 | **FAIL (พบจริง ไม่แก้ผล)** | ข้อ (ง) `val_metric` ของ `best_epoch` ต้องเป็นค่าสูงสุด: `best_epoch=20` ได้ mAP50 0.95669 แต่ค่าสูงสุดอยู่ที่ epoch 18 = 0.95889 (ต่าง 0.0022) |

สาเหตุที่น่าจะเป็น (ยังไม่พิสูจน์): `best.pt` ถูกเลือกด้วย fitness ของ Ultralytics (ถ่วง mAP50 และ mAP50-95) ไม่ใช่ mAP50 อย่างเดียว ขณะที่ตัวทดสอบเทียบกับ mAP50 สูงสุด. เครื่องเช่าถูกลบแล้วและไฟล์ผลมี sha256 ที่ recorder บันทึกไว้ จึงไม่แก้ไฟล์ผลและไม่เทรนซ้ำ; ระบุเป็นข้อบกพร่องที่ทราบ.
