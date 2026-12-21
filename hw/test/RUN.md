# วิธีรันชุดทดสอบ (test/e2e)

ต้องมี Python 3.11+, `pytest`, `playwright` (`playwright install chromium`), `pillow`

```bash
# 1) เปิดเว็บ (โหมดจำลอง) แล้วรอ /api/health = 200
cd hw/app && cp .env.example .env && docker compose -p cc-smoke up -d --build
curl -s localhost:3430/api/health

# 2) รันชุดทดสอบ (ผลและ GIF เขียนที่ EVIDENCE_DIR)
cd ../test/e2e
export BASE_URL=http://localhost:3430 EVIDENCE_DIR=$PWD/../../evidence/gif \
  CC_COMPOSE_FILE=$PWD/../../app/docker-compose.yml CC_COMPOSE="docker compose -p cc-smoke" \
  CC_NGINX_LOG=$PWD/../../app/logs/nginx_access.log CC_APP_DIR=$PWD/../../app
python -m pytest -q -k "not bug" --tb=line        # ~8 นาที · 124 ผ่าน + 3 BLOCKED

# 3) D5 (BUG_MODE=1): ต้องรัน test_queue.py แล้ว test_rules.py ท้ายสุดใน session เดียว
BUG_MODE=1 docker compose -p cc-smoke up -d web
BUG_MODE=1 python -m pytest -q test_queue.py test_rules.py
docker compose -p cc-smoke up -d web              # คืนเป็นโหมดปกติ

# 4) TC-G9-12 ต้องรันช่วง 00:10–06:50 น. (เวลาไทย)
python -m pytest -q -k "g9_12"
# 5) TC-QUAL-2/3 ต้องมีผลเทรน: ตั้ง CC_TRAIN_DIR=<hw/results/train> แล้ว
python -m pytest -q -k "qual"
```

`explore_probe.py` (ใน `test/`) คือสคริปต์สำรวจของ D1 ใช้ `BASE_URL=http://localhost:3430 python explore_probe.py` (ทำ reset ฐานข้อมูลของเว็บที่ชี้ไป จึงห้ามรันกับเว็บที่มีข้อมูลสำคัญ)
