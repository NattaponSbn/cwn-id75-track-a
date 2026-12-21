# agent-team/ — แทร็ก A

- `board.md` · `state.json` · `ledger.jsonl` (ระดับบนสุด) = สำเนาของรอบ **`run1-initial/`** ซึ่งรันตาม `plan/blocks.json` โดยตรง: รหัส node ใน `state.json` คือ B01–B12 ตรงกับ `blocks.json` ทุกตัว (retry/review ใช้คำต่อท้าย `#w1 #r1` ใน ledger)
- สถานะในรอบนั้น: B10 = `bad_output` · B12 = `blocked` (ไม่ได้ทำใน agent-team; ส่วนที่ขาดถูกเติมในรอบ `coolercheck-files|web|rest|final` ที่แตกงานเป็นไฟล์ละ node — รหัส node ของรอบเหล่านั้นไม่ใช่รหัสบล็อก; ตารางแปลงอยู่ใน `plan/REPORT.md`)
- `coolercheck-test*` = รอบสร้างชุดทดสอบ (`hw/test`) ไม่ใช่บล็อกสร้างระบบ
