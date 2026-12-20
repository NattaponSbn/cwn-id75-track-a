# PLAN · coolercheck

**โจทย์:** สร้างระบบ CoolerCheck (โจทย์ 10 · แทร็ก A · เลขผู้สอบ 75 · ป้ายเครื่อง hw-75a-btmz8o · nonce btmz8o4n23gt · SEED 4000224726) ครบทั้งเว็บ Next.js + PostgreSQL Outbox + Dispatcher ในโปรเซส web + โหมดจำลอง (docker compose 5 service web/db/nginx/mock-ai-0/mock-ai-1 พอร์ต 3430 · NGINX least_conn + failover + log_format hw) ที่ผ่านชุดตรวจ V1–V17 และ BUG_MODE=1 ผิด 3 กติกา (R1 R4 G6) และชุด AI แทร็ก A: เทรน YOLO11s soda-bottles 3 คลาส ≥10 epoch ≤60 นาที (baseline.pt จบ epoch 3) · Serving FastAPI micro-batching 8101–8104/8201–8204 หลัง NGINX c1/c2/c3 · eval_hidden · loadgen · failover · summarize ตามนิยาม hw_checker (K7–K11) และ Live Training Dashboard + timelapse 20 วินาที (K15) · โค้ดทั้งหมดอยู่ใน app/ (= hw/app) · เอกสารอ้างอิงอยู่ที่ /workspace/plans/coolercheck/ref/ (docs · spec · sitesafe · lab1 · lab6)

วางแผนเมื่อ 20/12/2026 22:16 · MAX_AGENTS 6 · บัญชี cyolo1, yolo1, yolo2 · ตัวปรับเวลา k (ยังไม่มี calib.json → k=1)

> แผนนี้ยังไม่ได้รันจริง — KC-QUEST เลือกบัญชีจากโควตา แล้วจำลองเวลาตาม dependency

## 1) โควตาของแต่ละบัญชี

| บัญชี | แพลน | ใช้ไป 5 ชม. | ใช้ไปสัปดาห์ | headroom | รีเซ็ต/หมดอายุ (ชม.) | U | slot | ที่มา |
|---|---|---|---|---|---|---|---|---|
| cyolo1 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |
| yolo1 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |
| yolo2 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |

- ⚠ ทุกบัญชีเป็นค่าสมมติ (--accounts มี % ครบ) → ไม่ได้เรียก team.py check/quota

## 2) DAG + สกิล + บัญชี

![DAG](dag.png)

**สายวิกฤต:** B08 → B10 → B12 · ยาว 7.5M tok

## 3) ตารางแจกงาน (เหตุผล KC-QUEST ทุกบล็อก)

| บล็อก | สกิล | ชื่อ | ขนาด · c | รอ | rank | บัญชี (บทบาท) | เริ่ม–จบ (นาที) | เหตุผล KC-QUEST |
|---|---|---|---|---|---|---|---|---|
| **B08** | 🧠 yolo | AI เทรน: เตรียม soda-bottles · YOLO11s ≥10 epoch ≤60 นาที · baseline.pt จบ epoch 3 · logger ทุก step · eval validation | L · 3 | – | 7.5 | yolo1 (ทำ) | 0.0–25.0 | ทำ: yolo1 31.0 (U=0.125 F=0.01 S=0.722 S=1.0 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo2 31.0 |
| B01 | ⚙️ cyolo | โครง docker-compose 5 service · .env.example · Next.js scaffold พอร์ต 3430 | S · 0.6 | – | 6.6 | cyolo1 (ทำ) | 0.0–7.5 | ทำ: cyolo1 26.0 (U=0.125 F=0.002 S=0.784 S=0.616 L=0.0) · 0.60M ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B09 | ⚙️ cyolo | GPU Serving: FastAPI micro-batching /v1/count (8101–8104 · 8201–8204) · nginx c1/c2/c3 · cluster.sh | M · 1.5 | – | 6 | cyolo1 (ทำ) | 0.0–18.8 | ทำ: cyolo1 21.3 (U=0.125 F=0.005 S=0.745 S=0.56 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B02 | 🖼️ image | โลโก้ CoolerCheck (PNG) | S · 0.6 | – | 5.1 | cyolo1 (ทำ) | 0.0–7.5 | ทำ: cyolo1 16.5 (U=0.125 F=0.002 S=0.73 S=0.476 L=0.667) · 0.60M ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B03 | ⚙️ cyolo | PostgreSQL schema (Outbox) · migrate/seed · session auth + RBAC (G12) | M · 1.5 | B01 | 6 | cyolo1 (ทำ) | 7.5–26.2 | ทำ: cyolo1 20.5 (U=0.125 F=0.005 S=0.691 S=0.56 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B05 | ⚙️ cyolo | mock-ai-0/1 (FastAPI · ชื่อไฟล์ a<c>_f<f>_s<s> · poison/fail2) + NGINX โหมดจำลอง least_conn/failover/log hw | M · 1.5 | B01 | 3 | cyolo1 (ทำ) | 7.5–26.2 | ทำ: cyolo1 12.4 (U=0.125 F=0.005 S=0.652 S=0.28 L=0.667) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B04 | 🔍 review | rules.ts: R1–R4 · G7 · G1–G3 · G4 · G6 · G8–G10 + BUG_MODE=1 (3 บั๊ก) + unit tests | M · 1.5 | B01 | 6 | yolo2 (ทำ), cyolo1 (ตรวจ) | 18.8–36.9 | ทำ: yolo2 28.5 (U=0.125 F=0.005 S=0.761 S=0.8 L=0.0) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo1 24.0 <br> ตรวจ: cyolo1 16.4 (U=0.125 F=0.001 S=0.64 S=0.56 L=0.667) · 0.45M ≈ 5ชม. 1.17% / สัปดาห์ 0.15% |
| **B10** | 🔍 review | Benchmark: eval_hidden (ORDER · พร้อมกัน 4) · loadgen c1/c2/c3 · failover 90 วินาที · summarize ตามนิยาม hw_checker | L · 3 | B08, B09 | 4.5 | yolo1 (ทำ), cyolo1 (ตรวจ) | 26.2–62.5 | ทำ: yolo1 23.9 (U=0.125 F=0.01 S=0.644 S=0.6 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo2 21.1 <br> ตรวจ: cyolo1 13.4 (U=0.125 F=0.003 S=0.578 S=0.42 L=0.667) · 0.90M ≈ 5ชม. 2.34% / สัปดาห์ 0.29% |
| B11 | ⚙️ cyolo | Live Training Dashboard 1280×720 4 ช่อง + จับภาพทุก 20 วินาที (timelapse) + ส่งขึ้นเครื่องเช่า | M · 1.5 | B08 | 3 | cyolo1 (ทำ) | 26.2–45.0 | ทำ: cyolo1 15.0 (U=0.125 F=0.005 S=0.601 S=0.28 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B06 | 🧠 yolo | POST /api/submit (G1 G2 G3 G6 atomic + 429) · Dispatcher Outbox (G4 4:1 · G5 ลองซ้ำ 3) · Test API | L · 3 | B03, B04 | 4.5 | yolo2 (ทำ) | 36.9–61.9 | ทำ: yolo2 24.4 (U=0.125 F=0.01 S=0.683 S=0.6 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo1 19.4 |
| B07 | 🧠 yolo | หน้าเว็บทั้งหมด + data-testid · results/override (G8) · report/CSV (G9–G11) · telemetry · build-stamp · RBAC (G12) | L · 3 | B02, B03, B04 | 4.5 | yolo2 (ทำ) | 36.9–61.9 | ทำ: yolo2 19.9 (U=0.125 F=0.01 S=0.605 S=0.6 L=0.333) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo1 19.4 |
| **B12** | 🔍 review | รวมระบบ + Smoke test V1–V17 โหมดจำลอง + ตรวจไขว้ (Codex) ก่อนส่ง | M · 1.5 | B05, B06, B07, B10, B11 | 1.5 | yolo1 (ทำ), cyolo1 (ตรวจ) | 62.5–80.6 | ทำ: yolo1 17.2 (U=0.125 F=0.005 S=0.605 S=0.2 L=0.0) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo2 16.6 <br> ตรวจ: cyolo1 15.6 (U=0.125 F=0.002 S=0.566 S=0.14 L=0.0) · 0.45M ≈ 5ชม. 1.17% / สัปดาห์ 0.15% |

## 4) Gantt แผน

![Gantt](gantt-plan.png)

## 5) รอบแจกงาน

| นาทีที่ | บล็อกที่เริ่ม |
|---|---|
| 0 | B01→cyolo1, B09→cyolo1, B02→cyolo1, B08→yolo1 |
| 7.5 | B03→cyolo1, B05→cyolo1 |
| 18.8 | B04→yolo2+cyolo1 |
| 26.2 | B11→cyolo1, B10→yolo1+cyolo1 |
| 36.9 | B06→yolo2, B07→yolo2 |
| 62.5 | B12→yolo1+cyolo1 |

## 6) สรุป

- บล็อก 12 · แจกได้ 12 · agent พร้อมกันสูงสุด 5/6
- เวลาประมาณ 80.6 นาที (แท่ง Gantt) · ไฟล์ผลของทีม: `/workspace/plans/coolercheck/app/`

ต่อไป: `dagplan.py export coolercheck` → `dagplan.py run coolercheck` → `dagplan.py report coolercheck`

## 7) บล็อกที่เสี่ยงที่สุด

**B08 (AI เทรน YOLO11s)** เสี่ยงที่สุด เพราะ (1) อยู่บนสายวิกฤต B08 → B10 → B12 ทุกชั่วโมงที่ช้าไปดันงานท้ายทั้งหมด (2) ต้องหยุดเทรนให้ไม่เกิน 60 นาทีและเก็บ `baseline.pt` ตอนจบ epoch 3 ผ่าน callback ของ Ultralytics ซึ่งยังไม่เคยลองจริง (ตรวจได้ด้วย `--smoke` ก่อนเช่า GPU) (3) ผลของมันตัดสินคะแนนกลุ่ม M และ C ต่างจากบล็อกเว็บที่แก้ซ้ำได้ฟรี ความผิดพลาดที่ค้นพบหลังเช่า GPU เสียทั้งเงินและเวลา
ตัวรองคือ **B06** (Outbox/Dispatcher G3–G6 ต้องถูกแบบ atomic)

## 8) What-if: บัญชี Claude หนึ่งบัญชีโควตาหมด (yolo2)

จำลองด้วย `--accounts yolo1:80,cyolo1:80` (ตัดบัญชี yolo2 ออก) ผล: ยังแจกครบ 12 บล็อก เวลารวม ≈ 80.0 นาที (เทียบ 80.6 นาที) สายวิกฤตเดิม
ข้อสังเกต: ตัวจำลองไม่นับการแย่งใช้บัญชีเดียวกันพร้อมกัน บล็อก B06 B07 B08 B10 B12 ตกที่ yolo1 ทั้งหมดและบางช่วงซ้อนกัน (เช่น B06 กับ B07 ที่ 26–51 นาที) ในทางปฏิบัติ `agent-team` จะรันซ้อนบัญชีเดียวกันได้จำกัด จึงคาดว่าจริงช้ากว่า 80 นาที
แนวทาง: ย้าย B06/B07 ไปรอให้ yolo1 ว่าง (เสียเวลาเพิ่มราว 25 นาที) หรือล็อกอินบัญชี Claude สำรอง (yolo3–5) ก่อนเริ่ม และอ่านโควตาจริงด้วย `team.py check` ก่อนรัน
