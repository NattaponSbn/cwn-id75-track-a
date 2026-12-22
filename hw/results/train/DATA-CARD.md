# DATA-CARD · CoolerCheck (โจทย์ 10 · แทร็ก A) · `hw-75a-btmz8o`

- สร้างเมื่อ 2026-12-22T03:56:25.349Z โดย `ai/train/prepare_data.py` · SEED `4000224726`
- แหล่งข้อมูล: [`roboflow-100/soda-bottles` รุ่น 4](https://universe.roboflow.com/roboflow-100/soda-bottles/dataset/4) รูปแบบ YOLO · สัญญาอนุญาต CC BY 4.0
- ใช้เฉพาะ Training Set (เทรน) และ Validation Set (เลือก checkpoint และ `conf_threshold`) · **ลบโฟลเดอร์ Test Set ทิ้งหลังดาวน์โหลด และ `data.yaml` ไม่อ้างถึง test**
- ชื่อคลาสเดิมใน data.yaml: `['coca-cola', 'fanta', 'sprite']` → remap ตามชื่อเป็น `coca-cola`(0)→0 · `fanta`(1)→1 · `sprite`(2)→2

## จำนวนภาพและกรอบต่อคลาส

| split | ภาพ | ภาพที่ต้องได้ | กรอบ cola (`coca-cola`) | กรอบ fanta | กรอบ sprite | กรอบรวม | ขวดเฉลี่ยต่อภาพ | ภาพที่มีคลาสนั้น (cola/fanta/sprite) | ภาพไม่มีกรอบ |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| train | 1,547 | 1547 | 14,556 | 13,535 | 14,665 | 42,756 | 27.64 | 1489/1494/1495 | 0 |
| val | 486 | 486 | 3,144 | 2,993 | 3,207 | 9,344 | 19.23 | 480/477/480 | 0 |

## การกระจายสถานะจากเฉลย (R1–R4 + G7 · BUG_MODE=0)

| split | OK | WARN | ALERT | INVALID | รวม |
|---|---:|---:|---:|---:|---:|
| train | 1253 (81.0%) | 191 (12.3%) | 103 (6.7%) | 0 (0.0%) | 1547 |
| val | 217 (44.7%) | 120 (24.7%) | 149 (30.7%) | 0 (0.0%) | 486 |

ตัวชี้วัดหลัก `status_agreement` บน validation จึงขึ้นกับการแยก OK/WARN/ALERT รอบเส้น T = 10 · 20 และ N = 0 · 3 · การกระจายของ train (ตู้เต็มเป็นส่วนมาก) ต่างจาก validation

## การตรวจการรั่วของข้อมูล (K6)

- เทียบ sha256 ของภาพ train + val ทั้งหมดกับ `manifest.csv` ของชุดวัดผลลับ (200 รายการ · sha256 ของ manifest `a910ad9d653cfb17fdaa29cf3a467992047eb1f58fa5f6de3ef65aa025e72fca`): **ซ้ำ 0 รายการ**
- ภาพที่ sha256 ซ้ำกันระหว่าง train กับ val: 0 รายการ
- `split.json` เก็บ `id` (ชื่อไฟล์ไม่รวมนามสกุล) และ sha256 ของไฟล์ภาพทุกภาพ
