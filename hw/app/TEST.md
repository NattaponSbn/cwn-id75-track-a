# TEST.md — CoolerCheck (แทร็ก A) ผลทดสอบโหมดจำลอง

วันที่รัน: 2026-12-21 · สภาพแวดล้อม: macOS + OrbStack (Docker Compose v5.5) · project ชื่อ `cc-smoke` · ป้ายเครื่อง `hw-75a-btmz8o`

## คำสั่งและผลจริง
| ขั้น | คำสั่ง | ผล |
|---|---|---|
| V1 build + health | `cp .env.example .env && docker compose up -d --build` | build 2 นาที 20 วินาที · `GET /api/health` → 200 `{"status":"ok"}` (< 600 วินาที) |
| V1–V16 | `python3 scripts/smoke_test.py --base http://127.0.0.1:3430` | **ALL PASSED** (0 FAIL) |
| V17 | `BUG_MODE=1 docker compose up -d --force-recreate web` แล้ว `smoke_test.py --expect-bugmode` | ล้มเฉพาะ **R1 (T=20) · R4 (T=45) · G6 (P+n=200)** → V17 PASS |
| คืนสภาพ | `docker compose up -d --force-recreate web` แล้วรัน smoke_test.py | ALL PASSED |
| Parity | `python3 scripts/check_parity.py` | 18/18 จุด web (`rules.ts`) = AI (`hw.py`) |
| Web unit | `cd web && npx vitest run` · `npx tsc --noEmit` · `npx next build` | 52/52 ผ่าน · tsc ไม่มี error · build สำเร็จ |
| Python unit | `pytest mock-ai ai` | 45/45 ผ่าน |

ตัวอย่างบรรทัด `logs/nginx_access.log` (2 upstream, ลงท้ายด้วยป้ายเครื่อง):
```
45ddc242a6ea29cb9df4787e724c26c3|1797819285.932|192.168.165.4:8201|0.206|0.206|200|POST|/v1/count|hw-75a-btmz8o
7a3f45ef4af6eae43f1397bbbc32930e|1797819285.936|192.168.165.2:8101|0.204|0.204|200|POST|/v1/count|hw-75a-btmz8o
```

## ข้อบกพร่องที่พบจากการรันจริงและแก้แล้ว
1. `/api/test/reset` ตอบ 500 (deadlock: TRUNCATE ก่อน UPDATE `dispatch_state` สลับกับลำดับล็อกของ dispatcher) → สลับลำดับ
2. `/results` มี `build-stamp` 2 ชิ้น (layout + page) → เอา `<BuildStamp/>` ออกจากหน้า
3. หน้า `/submit` (admin) · `/telemetry` และ `/report` (staff) ตอบ 200 พร้อมข้อความ 403 → ใช้ `forbidden()` ตอบ HTTP 403 จริง (`experimental.authInterrupts`)
4. `BUG_MODE=1 docker compose up -d web` ไม่มีผล เพราะ `env_file` ทับ → เพิ่ม `BUG_MODE: "${BUG_MODE:-0}"` ใน `environment` ของ web
5. `web/app/api/telemetry/route.ts` ถูกเขียนผิดโฟลเดอร์ → ย้ายให้ถูก

## ข้อจำกัดที่ยังเหลือ (พูดตรง ๆ)
- ตรวจด้วย `smoke_test.py` ที่เขียนเอง (HTTP + HTML) ไม่ใช่ชุด Playwright ของผู้สอน
- ยังไม่ได้ clone ใหม่จาก GitHub แล้วรัน (รันจากสำเนาของ `hw/app`)
- ยังไม่มีรอบตรวจไขว้โดย Codex สำหรับ B12
- ส่วน GPU (เทรน · serving c1/c2/c3 · loadgen · failover) ยังไม่เคยรันบนเครื่องจริง ทดสอบด้วยหน่วยทดสอบและ fake server เท่านั้น
