# System Design Document · CoolerCheck (โจทย์ข้อ 10 · แทร็ก A)

**ระบบ:** CoolerCheck — นับขวด `cola` · `fanta` · `sprite` ในตู้แช่ แล้วจัดสถานะ `OK` / `WARN` / `ALERT` / `INVALID`
**เลขผู้สอบ:** 75 · **แทร็ก:** A · **nonce:** `btmz8o4n23gt` · **`nonce6`:** `btmz8o` · **ป้ายเครื่อง (`tag` / `STUDENT_TAG`):** `hw-75a-btmz8o`
**ไฟล์ที่เกี่ยวข้อง:** [USER-STORIES.md](USER-STORIES.md) · [REQUIREMENTS.md](REQUIREMENTS.md) · [TEST-DATA.md](TEST-DATA.md)

**หลักการออกแบบ**
1. เครื่องที่เช่าเรียกกลับเครื่องเราไม่ได้ ดังนั้น Dispatcher เป็นฝ่ายเรียก NGINX เสมอ ไม่มีโบรกเกอร์ข้อความ
2. ฝั่ง GPU ส่งกลับเฉพาะ "ผลของโมเดล" (กรอบและจำนวนต่อยี่ห้อ) · **สถานะคิดที่เว็บ** ด้วย `web/lib/rules.ts` ไฟล์เดียวทั้งโหมด `mock` และ `gpu`
3. ตาราง `items` ใน PostgreSQL เป็น Outbox (คิวงาน) ในตัว · Dispatcher ทำงานเป็น worker loop ภายในโปรเซสของ service `web` (ไม่เพิ่ม service ใหม่ เพื่อให้ชื่อ service ตรงตามโจทย์)

---

## 1. สถาปัตยกรรมระบบ (Architecture · Mermaid 1/4)

```mermaid
flowchart LR
    subgraph OURS["เครื่องเรา · docker compose · พอร์ตภายนอก 3430"]
        direction TB
        B["เบราว์เซอร์ผู้ใช้<br/>staff1 staff2 reviewer1 admin1"]
        subgraph WEB["service web · Next.js :3430"]
            UI["หน้า /login /submit /results<br/>/report /telemetry"]
            API["API Routes<br/>submit · override · report · test"]
            RULES["lib/rules.ts<br/>R1–R4 · G7 · G1–G3 · G6 · G9"]
            DSP["Dispatcher worker loop<br/>G4 · G5"]
        end
        DB[("service db<br/>PostgreSQL<br/>items = Outbox")]
        NG["service nginx :8080<br/>least_conn · Failover · API key<br/>log_format hw"]
        M0["service mock-ai-0 :8101<br/>(โหมด mock)"]
        M1["service mock-ai-1 :8201<br/>(โหมด mock)"]
    end
    subgraph RENT["เครื่องที่เช่า · 1 โหนด × 2 GPU · โหมด gpu"]
        direction TB
        RN["NGINX :8080<br/>พอร์ตเดียวที่เปิดออกอินเทอร์เน็ต"]
        G0["GPU 0 · FastAPI micro-batch<br/>8101–810k"]
        G1["GPU 1 · FastAPI micro-batch<br/>8201–820k"]
        RN --> G0
        RN --> G1
    end
    B -->|HTTP| UI
    UI --> API
    API --> RULES
    API <-->|SQL| DB
    DSP <-->|"SELECT ... FOR UPDATE SKIP LOCKED"| DB
    DSP -->|"POST /v1/count + Bearer API key<br/>(AI_MODE=mock · AI_BASE_URL=http://nginx:8080)"| NG
    NG -->|least_conn| M0
    NG -->|least_conn| M1
    DSP -.->|"POST /v1/count + Bearer API key<br/>(AI_MODE=gpu · AI_BASE_URL=http://IP:8080)"| RN
    DSP --> RULES
```

| ส่วน | อยู่ที่ | หน้าที่ |
|---|---|---|
| `web` | เครื่องเรา | หน้าจอทั้งหมด · ตรวจสิทธิ์ G12 · ตรวจ G1 G2 G3 G6 · แปลงผลโมเดลเป็นสถานะ · รายงาน · `/telemetry` · Dispatcher |
| `db` | เครื่องเรา | บัญชี รายการ ผลโมเดล ประวัติการแก้ผล และคิวงาน (Outbox) |
| `nginx` | เครื่องเรา (mock) / เครื่องเช่า (gpu) | ตรวจ API key · `least_conn` · `proxy_next_upstream error timeout non_idempotent` · แนบ `X-Upstream` `X-Request-Id` · เขียนล็อก |
| `mock-ai-0` · `mock-ai-1` | เครื่องเรา (mock) | ตอบจากชื่อไฟล์ · API contract เดียวกับ GPU |
| GPU 0 / GPU 1 | เครื่องเช่า (gpu) | `yolo11s` fine-tune · process กลุ่ม GPU 0 ตั้ง `CUDA_VISIBLE_DEVICES=0` · กลุ่ม GPU 1 ตั้ง `=1` |

---

## 2. แบบจำลองข้อมูล (ER Diagram · Mermaid 2/4)

```mermaid
erDiagram
    USERS ||--o{ BATCHES : "ส่ง"
    USERS ||--o{ SESSIONS : "มี"
    USERS ||--o{ OVERRIDES : "แก้ผล"
    BATCHES ||--|{ ITEMS : "ประกอบด้วย"
    ITEMS ||--|| ITEM_BLOBS : "เก็บไบต์ภาพ"
    ITEMS ||--o{ ATTEMPTS : "ถูกส่ง 1-3 ครั้ง"
    ITEMS ||--o{ OVERRIDES : "ถูกแก้"
    DISPATCH_STATE ||--o{ ITEMS : "ออกเลข seq ให้"

    USERS {
        int id PK
        text username UK
        text password_hash
        text role "staff / reviewer / admin"
        text unit "U1 / U2 / NULL"
    }
    SESSIONS {
        text token_hash PK
        int user_id FK
        timestamptz expires_at
    }
    BATCHES {
        uuid id PK
        int user_id FK
        text unit
        boolean urgent
        int size "1-30 (ด่วน 1-5)"
        timestamptz created_at
    }
    ITEMS {
        uuid id PK
        bigint enqueue_no UK "เลขลำดับรับเข้า ใช้เรียงในกลุ่ม"
        uuid batch_id FK
        int position "ลำดับในชุด เริ่ม 1"
        text unit "U1 / U2"
        text filename
        int size_bytes
        boolean urgent
        text status "QUEUED PROCESSING OK WARN ALERT INVALID ERROR"
        text original_status "ผลที่ระบบคำนวณ ไม่เปลี่ยนเมื่อแก้"
        int seq "เลขที่ Dispatcher หยิบครั้งแรก NULL ถ้ายังไม่หยิบ"
        int attempts "0-3"
        text upstream
        text request_id
        int cola
        int fanta
        int sprite
        jsonb raw
        text error
        timestamptz submitted_at
        date submitted_date "วันที่ตาม Asia/Bangkok"
        timestamptz finished_at
    }
    ITEM_BLOBS {
        uuid item_id PK
        bytea data
    }
    ATTEMPTS {
        bigint id PK
        uuid item_id FK
        int attempt_no "1-3"
        text upstream
        text request_id
        int http_status "0 = ต่อไม่ได้หรือ timeout"
        boolean ok
        timestamptz t_send
        timestamptz t_recv
        text error
    }
    OVERRIDES {
        bigint id PK
        uuid item_id FK
        text from_status
        text to_status
        text reason "ยาว >= 10"
        int user_id FK
        timestamptz created_at
    }
    DISPATCH_STATE {
        int id PK "ค่าเดียว = 1"
        boolean paused
        int seq_counter "เลข seq ล่าสุด เริ่ม 0"
        int urgent_streak "ด่วนติดกันล่าสุด"
    }
```

**ดัชนีสำคัญ:** `items(status, urgent, enqueue_no)` สำหรับหยิบงาน · `items(unit, submitted_date)` สำหรับรายงาน · `items(unit, submitted_at DESC)` สำหรับ `/results` · `attempts(upstream)` สำหรับ `/telemetry`

---

## 3. ลำดับการทำงาน (Sequence Diagram · Mermaid 3/4)

```mermaid
sequenceDiagram
    actor U as พนักงานขาย (staff1)
    participant W as web (API + rules.ts)
    participant DB as db (PostgreSQL Outbox)
    participant D as Dispatcher (ใน web)
    participant N as nginx :8080
    participant M as mock-ai-0/1 หรือ GPU 0/1
    actor R as หัวหน้าเขต (reviewer1)

    U->>W: 1 POST /api/submit (ไฟล์ 1-30 · urgent?)
    W->>W: 2 ตรวจ G1 G2 G3 (ไม่ผ่าน → 422 ปฏิเสธทั้งชุด)
    W->>DB: 3 BEGIN · advisory lock · นับ P (เฉพาะชุดปกติ) ตรวจ G6
    alt P + n > 200 (ชุดปกติ)
        W-->>U: 429 + Retry-After (ไม่บันทึกแถวใด)
    else ผ่าน
        W->>DB: 4 INSERT items สถานะ QUEUED · COMMIT
        W-->>U: 201 รับแล้ว
    end
    loop worker แต่ละตัวจนคิวว่าง
        D->>DB: 5 หยิบ 1 รายการตาม G4 (ล็อก dispatch_state) → PROCESSING · seq++
        loop attempt 1..3 (G5)
            D->>N: 6 POST /v1/count + Bearer key + X-Attempt
            N->>M: 7 least_conn (ล้ม → next upstream)
            M-->>N: 8 200 {raw, answer} หรือ 500
            N-->>D: 9 ผล + X-Upstream + X-Request-Id
            D->>DB: 10 INSERT attempts · UPDATE items.attempts
        end
        D->>W: 11 rules.computeStatus(answer)
        D->>DB: 12 UPDATE items สถานะ OK/WARN/ALERT/INVALID (หรือ ERROR เมื่อครบ 3 ครั้งล้ม)
    end
    U->>W: 13 เปิด /results (อ่านจากฐานข้อมูล)
    R->>W: 14 POST /api/override (reason ≥ 10)
    W->>DB: 15 INSERT overrides · UPDATE items.status (original_status คงเดิม)
    R->>W: 16 GET /report → นับจาก status หลังแก้ (G9)
```

---

## 4. สถานะของรายการ (State Diagram · Mermaid 4/4)

```mermaid
stateDiagram-v2
    [*] --> QUEUED : รับชุด (ผ่าน G1 G2 G3 G6)
    QUEUED --> PROCESSING : Dispatcher หยิบ (G4) · กำหนด seq · attempts เป็น 1
    PROCESSING --> PROCESSING : HTTP ≠ 200 หรือเกิน 60 วินาที และ attempts < 3 (ลองซ้ำ)
    PROCESSING --> OK : 200 และ rules = OK
    PROCESSING --> WARN : 200 และ rules = WARN
    PROCESSING --> ALERT : 200 และ rules = ALERT
    PROCESSING --> INVALID : 200 และ rules = INVALID (R4)
    PROCESSING --> ERROR : ล้มเหลวครบ 3 ครั้ง (ไม่มีครั้งที่ 4)
    OK --> WARN : ผู้ตรวจทานแก้ (G8)
    OK --> ALERT : ผู้ตรวจทานแก้
    OK --> INVALID : ผู้ตรวจทานแก้
    WARN --> OK : ผู้ตรวจทานแก้
    WARN --> ALERT : ผู้ตรวจทานแก้
    WARN --> INVALID : ผู้ตรวจทานแก้
    ALERT --> OK : ผู้ตรวจทานแก้
    ALERT --> WARN : ผู้ตรวจทานแก้
    ALERT --> INVALID : ผู้ตรวจทานแก้
    INVALID --> OK : ผู้ตรวจทานแก้
    INVALID --> WARN : ผู้ตรวจทานแก้
    INVALID --> ALERT : ผู้ตรวจทานแก้
    ERROR --> [*] : ผู้ส่งงานส่งรูปใหม่เป็นรายการใหม่
    OK --> [*]
    WARN --> [*]
    ALERT --> [*]
    INVALID --> [*]
```

- `original_status` ถูกตั้งครั้งเดียวตอนออกสถานะสุดท้ายครั้งแรก · `status` เปลี่ยนได้เมื่อแก้ผล
- `ERROR` แก้ผลไม่ได้ (ไม่มีผลโมเดลให้แก้) · ส่งรูปนั้นใหม่ผ่าน `/submit`
- รายการค้าง `PROCESSING` เกิน 200 วินาที (เช่น web รีสตาร์ตกลางงาน) ถูก reaper คืนเป็น `QUEUED` โดยคง `seq` เดิม

---

## 5. API Contract · Dispatcher ↔ NGINX ↔ Upstream

ใช้สัญญาเดียวกันทั้งโหมด `mock` และ `gpu` · `AI_BASE_URL` ของโหมด mock คือ `http://nginx:8080` · ของโหมด gpu คือที่อยู่ของเครื่องเช่า (เปลี่ยนทุกครั้งที่เช่า)

### 5.1 Endpoints

| Method และ Path | ผู้ตอบ | Auth | หน้าที่ |
|---|---|---|---|
| `GET /lb/health` | NGINX | ไม่ต้อง | `200 {"status":"ok","service":"nginx"}` |
| `GET /health` | upstream (`mock-ai-0` · `mock-ai-1` หรือ `81xx` `82xx`) | ไม่ต้อง | ตรวจความพร้อมของ process |
| `POST /v1/count` | NGINX → upstream (`least_conn`) | `Authorization: Bearer <AI_API_KEY>` | รับภาพ 1 ไฟล์ ตอบจำนวนขวด 3 ยี่ห้อ |

### 5.2 Request (`POST /v1/count`)

| ส่วน | ค่า |
|---|---|
| `Authorization` | `Bearer <AI_API_KEY>` · NGINX ตรวจก่อนส่งต่อ ไม่มีหรือไม่ตรง → `401` (upstream ตรวจซ้ำ) |
| `Content-Type` | `multipart/form-data` |
| `X-Attempt` | `1` · `2` · `3` (เลขครั้งที่ส่ง · ให้ mock ตอบ `fail2` ได้สม่ำเสมอโดยไม่ต้องมี state ข้าม container) |
| `X-Item-Id` | uuid ของรายการ (ใช้ trace) |
| Body | form field `file` = ไบต์ภาพ JPG/PNG พร้อม `filename` เดิม เช่น `a9_f7_s5.jpg` |
| Timeout | Dispatcher 60,000 ms · NGINX `proxy_connect_timeout 2s` `proxy_send_timeout 30s` `proxy_read_timeout 60s` |

### 5.3 Response `200 OK`

Header ที่ NGINX แนบเสมอ (`add_header ... always`): `X-Request-Id: <32 ตัวฐาน 16>` · `X-Upstream: <upstream_addr>` เช่น `127.0.0.1:8201` (โหมด gpu) หรือ `172.18.0.4:8201` (โหมด mock) · Dispatcher บันทึกค่าที่ได้รับ ไม่สร้างเอง · ถ้า `X-Upstream` มีหลายค่า (เกิด failover) ใช้ค่าสุดท้าย

```json
{
  "server": "gpu1-8201",
  "raw": {
    "boxes": [
      {"cls": "coca-cola", "conf": 0.9134, "xyxy": [12, 40, 118, 96]},
      {"cls": "fanta",     "conf": 0.8512, "xyxy": [210, 140, 390, 310]},
      {"cls": "sprite",    "conf": 0.2210, "xyxy": [300, 210, 420, 330]}
    ],
    "conf_threshold": 0.25,
    "imgsz": 640
  },
  "answer": {"cola": 9, "fanta": 7, "sprite": 5}
}
```

- `raw.boxes` มีทุกกรอบที่ `conf ≥ 0.10` · `cls` ∈ {`coca-cola`, `fanta`, `sprite`} · `xyxy` เป็นพิกเซลของภาพต้นฉบับ 1920 × 1080
- `answer` นับกรอบที่ `conf ≥ conf_threshold` แยกคลาส (`cola` = `coca-cola`) เป็นจำนวนเต็ม 0–999
- **ไม่มีสถานะในคำตอบ** สถานะคิดที่เว็บเท่านั้น
- Mock คืน `raw.boxes` สังเคราะห์ให้จำนวนกรอบตรงกับ `answer`

### 5.4 Error responses

| HTTP | เกิดเมื่อ | การจัดการของ Dispatcher |
|---|---|---|
| 400 | ภาพอ่านไม่ได้ (โหมด gpu) | นับเป็นล้มเหลว (G5) |
| 401 | key ขาดหรือผิด | นับเป็นล้มเหลว และแจ้งเตือนใน `/telemetry` |
| 413 | ไฟล์ใหญ่เกิน `client_max_body_size 32m` | นับเป็นล้มเหลว |
| 500 | ตัว mock `poison` / `fail2` หรือ inference ล้ม | นับเป็นล้มเหลว (G5) |
| 502 · 503 · 504 | upstream ล้มหรือ timeout (หลัง Failover แล้วยังล้ม) | นับเป็นล้มเหลว (G5) |
| (timeout 60 วินาที) | ไม่ได้คำตอบ | `http_status = 0` นับเป็นล้มเหลว (G5) |

### 5.5 NGINX configuration และรูปแบบล็อก

```nginx
log_format hw '$request_id|$msec|$upstream_addr|$upstream_response_time|$request_time|$status|$request_method|$uri|hw-75a-btmz8o';
access_log /var/log/nginx/nginx_access.log hw;   # โหมด mock: mount เป็น hw/app/logs/nginx_access.log
error_log  /var/log/nginx/nginx_error.log warn;
add_header X-Request-Id $request_id always;
add_header X-Upstream   $upstream_addr always;
client_max_body_size 32m;

map $http_authorization $hw_key_ok { default 0; "Bearer ${AI_API_KEY}" 1; }   # แทนค่าด้วย envsubst ตอนสตาร์ต

upstream count_servers {
    least_conn;
    server mock-ai-0:8101 max_fails=1 fail_timeout=10s;   # กลุ่ม GPU 0
    server mock-ai-1:8201 max_fails=1 fail_timeout=10s;   # กลุ่ม GPU 1
}
server {
    listen 8080;
    location = /lb/health { return 200 '{"status":"ok","service":"nginx"}'; }
    location /v1/ {
        if ($hw_key_ok = 0) { return 401; }
        proxy_pass http://count_servers;
        proxy_http_version 1.1;
        proxy_next_upstream error timeout non_idempotent;
        proxy_connect_timeout 2s; proxy_send_timeout 30s; proxy_read_timeout 60s;
    }
}
```

- โหมด gpu: upstream เป็น `127.0.0.1:8101`–`810k` (GPU 0) และ `127.0.0.1:8201`–`820k` (GPU 1) จำนวนเท่ากัน (ค่าเริ่มต้น `k` = 4)
- `nginx.conf` ที่ commit ไม่มี API key จริง (ใช้ตัวแปรจาก `.env` หรือ `<AI_API_KEY>`) · ล็อกเป็นไฟล์เดียวต่อเนื่อง ไม่หมุนไฟล์

---

## 6. การออกแบบ Outbox และ Dispatcher (G3 · G4 · G5 · G6)

ตาราง `items` คือ Outbox · แถวถูกสร้างพร้อมการตรวจในธุรกรรมเดียว (ไม่มีแถวค้างครึ่งชุด) · ตารางเดียว `dispatch_state` (1 แถว) ใช้เป็นล็อกลำดับการหยิบและเก็บ `paused` `seq_counter` `urgent_streak`

### 6.1 G3 · ชุดด่วนไม่เกิน 5 รายการ
- API `/api/submit` อ่าน `urgent` ของทั้งชุด · ถ้า `urgent = true` และ `n > 5` → `422` ปฏิเสธทั้งชุด (ก่อนบันทึก) · ข้อความใน `submit-error`
- `n = 5` รับ · ชุดด่วนข้ามการนับของ G6 ทั้งหมด (ไม่ถูก 429)
- ทุกแถวของชุดบันทึก `urgent` ตามชุด → `data-urgent="true"` · ค่าสูงสุด `MAX_URGENT_BATCH = 5` อยู่ใน `lib/rules.ts`

### 6.2 G6 · เพดาน 200 และ HTTP 429
- ชุดปกติเท่านั้น: เปิดธุรกรรม → `pg_advisory_xact_lock(6)` (กันสองชุดผ่านพร้อมกันจนเกิน 200) → `P = SELECT count(*) FROM items WHERE urgent = false AND status IN ('QUEUED','PROCESSING')`
- ถ้า `P + n ≤ 200` → INSERT ทั้งชุด · ถ้าเกิน → ตอบ `429` และ `Retry-After: max(60, ceil((P + n − 200) / 8) × 60)` โดยคิดด้วยจำนวนเต็ม (`Math.ceil(x / 8)` ของจำนวนเต็ม) · ไม่ INSERT
- `P + n = 201` → `Retry-After: 60` · `209` → `120` · รายการ `ERROR` และสถานะสุดท้ายไม่นับใน P
- `/telemetry` แสดงค่า P เดียวกันใน `telemetry-pending` (query เดียวกัน)

### 6.3 G4 · ลำดับ 4 : 1 และ `data-seq`
Dispatcher มี worker หลายตัว (`DISPATCH_CONCURRENCY` เริ่มต้น 4) แต่ "การหยิบ" ถูกทำให้เป็นอนุกรมด้วยล็อกแถว `dispatch_state`

```sql
BEGIN;
SELECT paused, seq_counter, urgent_streak FROM dispatch_state WHERE id = 1 FOR UPDATE;  -- ถ้า paused → ROLLBACK แล้วรอ
-- ตัดสินใจจากสถานะคิว
--   normal_waiting := EXISTS(รายการ QUEUED ที่ urgent = false)
--   urgent_waiting := EXISTS(รายการ QUEUED ที่ urgent = true)
--   want_urgent := urgent_waiting AND (urgent_streak < 4 OR NOT normal_waiting)
SELECT id FROM items
 WHERE status = 'QUEUED' AND urgent = :want_urgent
 ORDER BY enqueue_no
 LIMIT 1 FOR UPDATE SKIP LOCKED;
UPDATE items SET status = 'PROCESSING', seq = :seq_counter + 1 WHERE id = :id;
UPDATE dispatch_state SET seq_counter = seq_counter + 1,
       urgent_streak = CASE WHEN :want_urgent THEN urgent_streak + 1 ELSE 0 END;
COMMIT;
```

- ด่วนติดกัน 3 → ถัดไปเป็นด่วนได้ (streak 3 < 4) · ด่วนติดกัน 4 และมีปกติรอ → ถัดไปเป็นปกติ แล้ว streak รีเซ็ตเป็น 0 · ไม่มีปกติรอ → ด่วนต่อได้ไม่จำกัด (streak นับต่อ)
- `seq` ตั้งครั้งเดียวตอนหยิบครั้งแรก (เริ่ม 1 เพิ่มทีละ 1 ทั้งระบบ) · การลองซ้ำไม่หยิบใหม่ จึงไม่เปลี่ยน `seq`
- ในกลุ่มเดียวกันเรียงตาม `enqueue_no` (เวลาที่รับ)
- `POST /api/test/dispatcher {"paused": true}` ตั้ง `dispatch_state.paused = true` · `reset` ตั้ง `seq_counter = 0` `urgent_streak = 0` `paused = false`
- ตัวอย่างผล (ปกติ N1–N10 ส่งก่อน · ด่วน U1–U10 ส่ง 5 + 5 ทีหลัง · เปิด Dispatcher): `U1 U2 U3 U4 N1 U5 U6 U7 U8 N2 U9 U10 N3 ... N10` → ไม่มีด่วนติดกันเกิน 4 และด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3 (`seq` ของ N3 = 13)
- **หมายเหตุ:** เมื่อ `paused` ค่า worker ไม่หยิบงาน แต่รายการที่กำลัง `PROCESSING` อยู่แล้วทำต่อจนเสร็จ

### 6.4 G5 · ลองซ้ำสูงสุด 3 ครั้ง และข้อมูล Failover
- worker ที่หยิบรายการเป็นผู้ลองซ้ำเองต่อเนื่อง (ไม่คืนคิว) · ก่อนส่งแต่ละครั้ง `attempts += 1` และ INSERT `attempts` หลังได้คำตอบหรือ timeout
- สำเร็จ = HTTP 200 และ body ถูก schema ภายใน 60 วินาที · อื่น ๆ = ล้มเหลว (HTTP ไม่ใช่ 200 · timeout · ต่อไม่ได้ · body ผิด)
- ล้มเหลวและ `attempts < 3` → ส่งอีกครั้งทันที พร้อม `X-Attempt = attempts + 1` · ล้มเหลวและ `attempts = 3` → `status = ERROR` `error = <สาเหตุครั้งสุดท้าย>` ไม่มีครั้งที่ 4
- `fail2`: ล้ม 2 ครั้งแรก สำเร็จครั้งที่ 3 → ได้สถานะปกติ `data-attempts="3"` · `poison`: ล้มทั้ง 3 ครั้ง → `ERROR` `data-attempts="3"`
- ความล้มเหลวของรายการหนึ่งไม่กระทบรายการอื่นของชุด

### 6.5 การคำนวณของ `/telemetry`
- `telemetry-pending` = `P` ตามหัวข้อ 6.2
- `upstream-row`: 1 แถวต่อ upstream ที่รู้จัก (resolve ชื่อ `mock-ai-0` `mock-ai-1` ในโหมด mock รวมกับที่เคยเห็นจาก `attempts.upstream`) · `data-upstream` = ค่าเดียวกับ `X-Upstream`
- `data-count` = จำนวนแถว `attempts` ที่ `ok = true` และ `upstream` นั้น ตั้งแต่ reset
- `data-state = down` เมื่อ (ก) คำขอล่าสุดที่ส่งไป upstream นี้ล้มเหลว หรือ (ข) ไม่มีคำตอบจาก upstream นี้ใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี · นอกนั้น `up`

### 6.6 การคิดสถานะ (`lib/rules.ts`)

```ts
const T = cola + fanta + sprite;  const N = Math.min(cola, fanta, sprite);
if (T === 0 || T > 45) return 'INVALID';                 // R4 (สำคัญสุด · G7)
let s: Status = T >= 20 ? 'OK' : T >= 10 ? 'WARN' : 'ALERT';   // R1
if (N === 0) s = max(s, 'ALERT');                         // R2
else if (N === 1 || N === 2) s = max(s, 'WARN');          // R3
return s;                                                 // ลำดับ INVALID > ALERT > WARN > OK
```

อัตราปกติเป็นจำนวนเต็มสิบเท่า: `tenths = floor((2 × ok × 1000 + d) / (2 × d))` โดย `d = ok + warn + alert` (ปัดครึ่งขึ้น) · แสดง `tenths / 10` 1 ตำแหน่ง · แดงเมื่อ `tenths < 600`

---

## 7. ข้อกำหนดของเว็บเพื่อการตรวจ (ครบ 5 ส่วน)

### ส่วนที่ 1 · การเปิดระบบ

```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```

- หลังคำสั่งที่ 3 จบ `GET http://127.0.0.1:3430/api/health` ตอบ 200 `{"status":"ok"}` ภายใน **600 วินาที** โดยไม่แก้ไฟล์ใด (web รอ db ด้วย healthcheck · รัน migration และ seed บัญชีอัตโนมัติตอนสตาร์ต)
- `.env.example` (โหมดจำลอง):

```dotenv
AI_MODE=mock
AI_BASE_URL=http://nginx:8080
AI_API_KEY=mock-only-key
ENABLE_TEST_API=1
TEST_KEY=hw-test-key
BUG_MODE=0
MOCK_DELAY_MS=200
STUDENT_TAG=hw-75a-btmz8o
DATABASE_URL=postgres://coolercheck:coolercheck@db:5432/coolercheck
```

- service ใน `docker-compose.yml`: **`web`** (พอร์ต `3430:3430`) · **`db`** · **`nginx`** (พอร์ต `8080` ภายในเครือข่าย compose) · **`mock-ai-0`** (`:8101`) · **`mock-ai-1`** (`:8201`)
- NGINX โหมดจำลองใช้ `least_conn` + Failover และรูปแบบล็อก `hw` เขียน `hw/app/logs/nginx_access.log` (mount ออกนอก container)
- ชุด 30 รายการได้สถานะสุดท้ายครบภายใน 60 วินาที (30 × 200 ms ÷ worker 4 ขนาน ≈ 2 วินาที)

### ส่วนที่ 2 · บัญชีทดสอบ

รหัสผ่านทุกบัญชี `Hw-test-pass` (ใช้ได้เฉพาะโหมดจำลอง)

| ชื่อผู้ใช้ | บทบาท | หน่วยงาน |
|---|---|---|
| `staff1` | ผู้ส่งงาน (พนักงานขายเขตเหนือ) | `U1` |
| `staff2` | ผู้ส่งงาน (พนักงานขายเขตใต้) | `U2` |
| `reviewer1` | ผู้ตรวจทาน (หัวหน้าเขตขาย) | ทุกหน่วยงาน |
| `admin1` | ผู้ดูแลระบบ (ไอที) | — |

### ส่วนที่ 3 · ตัวประมวลผลจำลองและ API สำหรับทดสอบ

- `mock-ai-0` และ `mock-ai-1` ใช้ contract เดียวกับ GPU (หัวข้อ 5) · หยุดรอ `MOCK_DELAY_MS` ms ต่อรายการ
- ผลมาจากชื่อไฟล์ `a<cola>_f<fanta>_s<sprite>` (regex `^a(\d+)_f(\d+)_s(\d+)(?:_.*)?\.[A-Za-z]+$` ตัด path ออกก่อน) เช่น `a9_f7_s5.jpg` → `{"cola":9,"fanta":7,"sprite":5}` · มีข้อความต่อท้ายได้ เช่น `a9_f7_s5_a.jpg` · **ชื่อแบบอื่น = `a8_f8_s8`** (T 24 → `OK`)
- ชื่อไฟล์มีคำว่า `poison` → HTTP 500 ทุกครั้ง · มีคำว่า `fail2` → HTTP 500 เมื่อ `X-Attempt` เป็น 1 หรือ 2 แล้วตอบปกติเมื่อเป็น 3
- Test API (เปิดเมื่อ `ENABLE_TEST_API=1` ต้องมี header `X-Test-Key: hw-test-key` ไม่มี/ผิด → 403)

| API | ผล |
|---|---|
| `POST /api/test/reset` | ล้าง `items` `batches` `item_blobs` `attempts` `overrides` (และรายงาน) · คงบัญชี · `paused = false` · `seq_counter = 0` · `urgent_streak = 0` |
| `POST /api/test/dispatcher` body `{"paused": true}` หรือ `{"paused": false}` | หยุดหรือเปิด Dispatcher |

### ส่วนที่ 4 · หน้าเว็บและ `data-testid`

| หน้า | เส้นทาง | `data-testid` |
|---|---|---|
| เข้าสู่ระบบ | `/login` | `login-username` · `login-password` · `login-submit` · `login-error` |
| ส่งงาน | `/submit` | `submit-files` (input type=file เลือกหลายไฟล์) · `submit-urgent` (checkbox) · `submit-send` · `submit-error` |
| ผล | `/results` | `result-row` · ในแถวมี `override-open` (เห็นเฉพาะผู้ตรวจทาน) |
| แก้ผล | กล่องโต้ตอบ | `override-status` (select) · `override-reason` · `override-submit` · `override-error` |
| รายงานรายวัน | `/report` | `report-date` (input type=date) · `report-row` (1 แถวต่อเขต) · `report-export-csv` |
| สถานะระบบ | `/telemetry` | `telemetry-pending` · `upstream-row` |
| ทุกหน้า | — | `build-stamp` ท้ายหน้า แสดง `STUDENT_TAG` · `AI_MODE` · commit สั้น · เวลา UTC ของเซิร์ฟเวอร์ (โหมด gpu แสดง instance id ของ Vast.ai ด้วย) |

| องค์ประกอบ | แอตทริบิวต์ที่ต้องมี |
|---|---|
| `result-row` | `data-item` (ชื่อไฟล์) · `data-unit` · `data-urgent` (`true`/`false`) · `data-status` · `data-original-status` · `data-seq` (ว่างเมื่อยังไม่ถูกหยิบ) · `data-attempts` (0–3) · `data-upstream` · `data-request-id` |
| `report-row` | `data-unit` · `data-ok-rate` (เช่น `90.0` หรือ `NA`) · `data-alert` (`red`/`none`) · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` |
| `upstream-row` | `data-upstream` · `data-state` (`up`/`down`) · `data-count` |

- `/results` แสดงทุกรายการที่มีสิทธิ์เห็นในหน้าเดียว ไม่แบ่งหน้า (≥ 300 แถว) รายการใหม่อยู่บน (`ORDER BY enqueue_no DESC`) · รีเฟรชอัตโนมัติทุก ≤ 2 วินาที
- `/report` เปิดมาเป็นวันนี้ตาม `Asia/Bangkok` · `total` = `OK`+`WARN`+`ALERT`+`INVALID`+`ERROR` (ไม่รวม `QUEUED` `PROCESSING`)
- ปฏิเสธต้องแสดงข้อความใน `submit-error` หรือ `override-error` และไม่บันทึกรายการ · G6 → HTTP 429 + `Retry-After` ที่ API ส่งชุด (UI แสดงเวลารอใน `submit-error`)
- ผู้ใช้ไม่มีสิทธิ์เข้าหน้าใด → redirect `/login` (ยังไม่ล็อกอิน) หรือ 403 (ล็อกอินแล้วแต่ไม่มีสิทธิ์) · API → 401 / 403

### ส่วนที่ 5 · สิ่งที่ชุดทดสอบของผู้สอนตรวจ (หมวด V · 22 คะแนน)

| รหัส | ตรวจ | ที่รองรับในการออกแบบนี้ | ข้อมูลทดสอบ |
|---|---|---|---|
| V1 | เปิดระบบ · health · 4 บัญชี · รหัสผิด · รายการปกติได้ `OK` | ส่วน 1 2 · FR-01 | TC-MOCK-1 |
| V2 V3 V4 V5 | R1 R2 R3 R4 ค่าขอบ 3 จุด | หัวข้อ 6.6 | TEST-DATA ส่วน 3 |
| V6 | G7 | หัวข้อ 6.6 | TC-PRI-1 · TC-PRI-2 |
| V7 | G1 G2 | `/api/submit` | TEST-DATA ส่วน 4 |
| V8 | G3 | หัวข้อ 6.1 | TC-G3-1…3 |
| V9 | G4 | หัวข้อ 6.3 | TC-G4-1…3 |
| V10 | G5 | หัวข้อ 6.4 | TC-G5-1…3 |
| V11 | G6 | หัวข้อ 6.2 | TC-G6-1…5 |
| V12 | G8 | `/api/override` | TC-G8-1…5 |
| V13 | G9 G10 G11 | หัวข้อ 6.6 · FR-11 FR-12 | TC-G9/G10/G11 |
| V14 | G12 | FR-02 | TC-G12 |
| V15 | 2 upstream ได้งาน · ล็อกมี 2 ที่อยู่ | หัวข้อ 5.5 6.5 | TC-LB-1 |
| V16 | หยุด `mock-ai-1` | `proxy_next_upstream` | TC-LB-2 |
| V17 | `BUG_MODE=1` ผิด ≥ 3 กติกา | FR-16 | BUGS-SECRET.md |

---

## 8. โครงสร้างโค้ดเป้าหมายใต้ `hw/app/`

```text
hw/app/
├── docker-compose.yml          # web · db · nginx · mock-ai-0 · mock-ai-1
├── .env.example
├── logs/nginx_access.log       # mount จาก container nginx
├── web/                        # Next.js (App Router)
│   ├── lib/rules.ts            # R1–R4 · G7 · ค่าคงที่ G1 G3 G6 · อัตราปกติ (อ่าน BUG_MODE ที่นี่ที่เดียว)
│   ├── lib/dispatcher.ts       # worker loop · หยิบ G4 · ลองซ้ำ G5
│   ├── app/api/...             # submit · override · report · csv · test · health
│   └── app/(pages)/...         # login · submit · results · report · telemetry
├── nginx/nginx.conf.template
└── mock-ai/                    # FastAPI อ่านชื่อไฟล์ → answer
```
