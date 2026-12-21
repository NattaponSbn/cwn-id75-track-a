I wrote `test/e2e/test_queue.py`: 45 test functions, one for each TC the plan assigns to this file. It is not run yet, because the site wasn't up (8080 and 3430 both didn't respond), so there are no pass/fail results.

**What it covers**
- The plan assigns 45 TCs to this file, not just G1–G6. Besides G1–G6 it includes TC-RES-2/3, TC-OUT-1, TC-TEL-1, TC-LB-1..4 and TC-KEY-1/2, so I wrote all of them.
- Functions are in the run order from section 1.7 of the plan, so they need to run serially. G6-4 through G6-8 continue from G6-2 and keep the dispatcher paused between tests. A module-level fixture resumes it when the file finishes. If one of these is run on its own, it rebuilds the P = 200 state itself and writes that in the note.
- I read the real page and route code first, and every data-testid comes from it. Expected values come from the plan's tables, not from the site's code.
- Submissions and rejections go through the real UI: a rejection must show a message in `submit-error`. HTTP status codes and `Retry-After` are read from the actual response. Waiting for results uses `expect` or polls `/api/results` every second. The only fixed waits are the three the plan specifies: 5 s in G5-3, 10 s in LB-2 and 15 s in LB-3.
- Tests that need docker compose, psql or the NGINX log are marked BLOCKED if those can't be reached. These are OUT-1, G5-3, LB-1..4 and KEY-1/2. LB-2 always starts `mock-ai-1` again in `finally`.

**What I actually checked**
- `py_compile` passes and `pytest --collect-only` finds 45 tests.
- A script compared the TC IDs in the plan against the markers in the file: none missing, none extra, none duplicated.
- I checked the 4:1 ordering checker offline: the plan's expected order for the V9 scene gives no violations and seq values of exactly 1–20, and a run of 5 consecutive urgent items is flagged.

**Not yet checked**
- Nothing has been run against the real site. Timing, selectors and the 429 values still need a run on the started stack.
- The KEY tests call nginx through `node` inside the `web` service, and that path hasn't been tried.
- LB-2 finds the `mock-ai-1` row by port `:8201`. Once `mock-ai-1` is stopped, the telemetry page may not show its row at all, which would make LB-2 fail.
- If the site is down, `api.reset()` fails and the conftest records that as FAIL, not BLOCKED.