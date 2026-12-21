I've rewritten `test/TEST-PLAN.md` in place. It now covers all 6 points from PLAN-REVIEW and has 129 test cases instead of 124. The review had no "สูง" items, and I fixed every "กลาง" and "ต่ำ" one, so the "ข้อที่ไม่แก้" section (6) lists none. It only notes two limits that remain after the fixes. Nothing has been run against the website yet.

**What changed (each F-n → fix is in section 7, ประวัติการแก้ตาม PLAN-REVIEW):**
- **F-1 (dates at the 17:00Z boundary):** this is now two cases.
  - TC-G9-10 submits 2 images, then sets their timestamps to 16:59:59Z and 17:00:00Z with a new step, SET-TS. It checks that `/report` and the CSV put them on 2026-12-20 and 2026-12-21. The expected Thai date is computed in the script, not taken from the website.
  - New TC-G9-12 submits for real between 00:10 and 06:50 Thai time, when the UTC date is still the day before. This is the case that catches the site saving dates in UTC. It has to be scheduled with `cron`/`at` under the `tz_window` marker. If it runs outside that window it is recorded as BLOCKED.
- **F-2:** TC-G11-3 now starts from its own RESET and builds one round where both U1 and U2 have every status. The two expected CSV rows are written out in full.
- **F-3:** the training checks are now two cases.
  - TC-QUAL-2 checks the data split: 1,547 train and 486 validation images, and none of the 216 Test Set images inside the split (compared by sha256 and id). It also checks the class names in `data.yaml` and that `val_predictions.jsonl` contains only validation images.
  - New TC-QUAL-3 checks the training config, the two log files and `model-card.json`. That covers base model `yolo11s.pt`, the seed, `best_epoch` being the epoch with the highest validation score, `baseline.pt` being from the end of epoch 3, and the file sha256 values.
- **F-4:** two new cases.
  - TC-G12-12: `reviewer1` cannot submit, through the page or the API. I set this to Should, not Must, because REQUIREMENTS contradicts itself on whether reviewers may submit. That is recorded as assumption 13.
  - TC-G12-13: `admin1` cannot open `/report`, `/api/report` or `/api/report/csv`.
- **F-5:** new TC-G9-11 covers a day with only ERROR items, then INVALID mixed with ERROR. Both should show `NA` and not turn red.
- **F-6:** TC-G8-7 now builds its input as a Python expression with real spaces instead of the `␣` symbol. The script checks the lengths (14 raw, 9 after trimming) before typing it in.
- **Also fixed:** the old run order put TC-G9-5 before TC-G9-4, even though G9-5 depends on G9-4's data. I moved it after.

I also regenerated the totals, the traceability table, the exit-criteria figures and the GIF size budget from the case table with a script. Totals are now Must 115, Should 11, Could 3, UI 97, API 32.

**Checked for real:**
- A script confirmed every table row has 10 columns, the 129 IDs are unique, and each section heading's count matches its rows.
- Every case appears in the traceability table, nothing references a missing case, and FR 20/20 and BR 16/16 are covered.
- The SEED value (4000224726) and the whitespace lengths were recomputed in Python.
- I checked the facts from the source documents (model, training files, data split, permissions) against the spec and REQUIREMENTS.
- To design SET-TS, I read the database schema and confirmed the app's submit route writes `submitted_date` itself; a database trigger fills it only when it is empty.

**Not yet checked:**
- None of this has been run against `localhost:8080`, so it is unknown whether the expected values or SET-TS actually work in practice.
- `results/train/` and the downloaded Test Set have not been checked, so TC-QUAL-2/3 may end up BLOCKED.
- I did not open `docs/BUGS-SECRET.md`.