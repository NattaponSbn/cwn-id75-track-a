#!/usr/bin/env python3
"""Synthetic fixture builder for test_selfcheck.py; no GPU, network, or Vast.ai."""
import hashlib, json, os, random, shutil, struct, subprocess, sys
from datetime import datetime, timedelta, timezone

APP = str(__import__("pathlib").Path(__file__).resolve().parents[1])
sys.path.insert(0, APP)
from ai.common import hw  # noqa: E402
from ai.loadgen import summarize as SUM  # noqa: E402

RECORDER_SHA = "954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a"
TAG, NONCE = hw.TAG, hw.NONCE
INST = "12345678"
rnd = random.Random(7)
BASE = datetime(2026, 12, 20, 2, 0, 0, tzinfo=timezone.utc)


def at(s):  # วินาทีจาก BASE → datetime
    return BASE + timedelta(seconds=s)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rid():
    return "".join(rnd.choice("0123456789abcdef") for _ in range(32))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(path, mode, **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as f:
        f.write(data)


def jpeg(w=1280, h=720, salt=b""):
    com = b"frame " + salt + bytes(rnd.getrandbits(8) for _ in range(64))
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + b"\xff\xfe" + struct.pack(">H", len(com) + 2) + com + sof + b"\xff\xd9"


def gif(w=960, h=540, frames=2, delay_cs=500):
    b = b"GIF89a" + struct.pack("<HHBBB", w, h, 0, 0, 0)
    for _ in range(frames):
        b += b"\x21\xf9\x04\x00" + struct.pack("<H", delay_cs) + b"\x00\x00"
        b += b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0) + b"\x02\x02\x4c\x01\x00"
    return b + b"\x3b"


def mp4(seconds):
    ftyp = struct.pack(">I4s", 16, b"ftyp") + b"isom" + b"\x00\x00\x02\x00"
    mvhd_payload = b"\x00\x00\x00\x00" + struct.pack(">IIII", 0, 0, 1000, int(seconds * 1000)) + b"\x00" * 80
    mvhd = struct.pack(">I4s", 8 + len(mvhd_payload), b"mvhd") + mvhd_payload
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    return ftyp + moov + b"\x00" * 1000


def main(out):
    if os.path.exists(out):
        shutil.rmtree(out)
    R = f"{out}/results"
    EV = f"{out}/evidence"
    LIVE = f"{EV}/evidence/live"
    files_at = []  # (เวลา, key, sha, bytes) → ใส่ใน heartbeat ที่ beat แรก ≥ เวลา

    def put_result(rel, data, t):
        write(f"{R}/{rel}", data)
        b = data if isinstance(data, bytes) else data.encode()
        files_at.append((t, "results/" + rel, sha(b), len(b)))

    def put_live(rel, data, t, track=True):
        write(f"{LIVE}/{rel}", data)
        b = data if isinstance(data, bytes) else data.encode()
        if track:
            files_at.append((t, "live/" + rel, sha(b), len(b)))

    # ---------------- ช่วงเวลา (วินาทีจาก BASE)
    SETUP, TRAIN, EVAL, SERVE, LOAD = 0, 300, 2700, 3600, 3900
    # ---------------- manifest + split
    ids = [f"{rnd.getrandbits(32):08x}" for _ in range(200)]
    write(f"{R}/quality/manifest.csv", "id,sha256\n" + "".join(f"{i},{sha(i.encode())}\n" for i in ids))
    put_result("train/split.json", json.dumps({"train": [{"id": f"t{i}", "sha256": sha(f't{i}'.encode())} for i in range(5)],
                                               "val": [{"id": f"v{i}", "sha256": sha(f'v{i}'.encode())} for i in range(2)]}), 200)
    # ---------------- train
    rows = ["tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb"]
    for k in range(70):
        rows.append(f"{TAG},{iso(at(TRAIN + 20 + k * 30))},{k + 1},{k // 7 + 1},{2.0 - k * 0.02:.4f},0.01,9000")
    put_result("train/train-log.csv", "\n".join(rows) + "\n", TRAIN + 2390)
    put_result("train/val-log.csv", "tag,ts_utc,epoch,step,val_loss,val_metric\n" +
               "".join(f"{TAG},{iso(at(TRAIN + 200 + e * 210))},{e + 1},{(e + 1) * 7},{1.5 - e * 0.05:.4f},{0.3 + e * 0.04:.4f}\n" for e in range(10)),
               TRAIN + 2390)
    cfg = {"tag": TAG, "base_model": "yolo11n.pt", "method": "finetune", "seed": hw.SEED, "epochs": 10, "batch_size": 16,
           "learning_rate": 0.01, "image_size": 640, "gpus": 2, "conf_threshold": 0.25, "selected_checkpoint": "best.pt"}
    put_result("train/train-config.json", json.dumps(cfg), TRAIN + 30)
    best, base_pt = bytes(rnd.getrandbits(8) for _ in range(5000)), bytes(rnd.getrandbits(8) for _ in range(4000))
    put_result("train/weights/baseline.pt", base_pt, TRAIN + 700)
    put_result("train/weights/best.pt", best, TRAIN + 2390)
    os.makedirs(f"{out}/release", exist_ok=True)
    write(f"{out}/release/best.pt", best)
    write(f"{out}/release/baseline.pt", base_pt)
    put_result("train/model-card.json", json.dumps({"tag": TAG, "base_model": "yolo11n.pt", "train_seconds": 2390, "best_epoch": 9,
                                                    "files": [{"name": "best.pt", "sha256": sha(best), "bytes": len(best)},
                                                              {"name": "baseline.pt", "sha256": sha(base_pt), "bytes": len(base_pt)}]}),
               EVAL + 10)

    # ---------------- eval: predictions + nginx log
    log = []  # (msec_s, line)

    def nginx(r_id, t_end_dt, up, status, uri="/predict"):
        ms = t_end_dt.timestamp()
        log.append((ms, f"{r_id}|{ms:.3f}|{up}|0.250|0.300|{status}|POST|{uri}|{TAG}"))

    ups4 = ["127.0.0.1:8101", "127.0.0.1:8102", "127.0.0.1:8201", "127.0.0.1:8202"]

    def preds(model, t0, err_at=None):
        out_rows = []
        for k, i in enumerate(hw.order(ids)):
            ts = at(t0 + k * 1.2)
            tr = ts + timedelta(milliseconds=300 + rnd.randint(0, 80))
            r_id, up = rid(), ups4[k % 4]
            if k == err_at:
                nginx(r_id, tr, up, 502)
                out_rows.append({"tag": TAG, "id": i, "model": model, "request_id": r_id, "x_upstream": up, "t_send": iso(ts),
                                 "t_recv": iso(tr), "status": 502, "raw": {}, "answer": None, "error": "HTTP 502"})
                continue
            boxes = [{"cls": rnd.choice(hw.RAW_CLASSES), "conf": round(rnd.uniform(0.1, 0.99), 4),
                      "xyxy": [rnd.randint(0, 1800), rnd.randint(0, 1000), rnd.randint(0, 1900), rnd.randint(0, 1070)]}
                     for _ in range(rnd.randint(3, 30))]
            raw = {"boxes": boxes, "conf_threshold": 0.25, "imgsz": 640}
            nginx(r_id, tr, up, 200)
            out_rows.append({"tag": TAG, "id": i, "model": model, "request_id": r_id, "x_upstream": up, "t_send": iso(ts),
                             "t_recv": iso(tr), "status": 200, "raw": raw, "answer": hw.answer_from_boxes(boxes, 0.25), "error": None})
        return "".join(json.dumps(r) + "\n" for r in out_rows)

    put_result("quality/baseline_predictions.jsonl", preds("baseline", EVAL + 60, err_at=17), EVAL + 900)
    put_result("quality/predictions.jsonl", preds("trained", EVAL + 400), EVAL + 900)
    put_result("train/val_predictions.jsonl", "".join(json.dumps({"tag": TAG, "id": f"v{i}", "model": "trained", "answer": {"cola": 1, "fanta": 1, "sprite": 1},
                                                                  "truth": {"cola": 1, "fanta": 1, "sprite": 1}}) + "\n" for i in range(2)), EVAL + 30)

    # ---------------- load
    lrows = []
    order_ids = hw.order(ids)

    def level(config, n, lat_ms, ls, ups):
        for u in range(n):
            t = ls + 0.01 * u
            j = 0
            while t < ls + 70:
                ts, te = at(t), at(t + lat_ms / 1000.0)
                r_id, up = rid(), ups[(u + j) % len(ups)]
                nginx(r_id, te, up, 200)
                lrows.append({"tag": TAG, "config": config, "n": n, "run": 1, "user": u, "item_id": order_ids[(u + j) % 200],
                              "level_start": iso(at(ls)), "t_start": iso(ts), "t_first": iso(te), "t_end": iso(te),
                              "status": 200, "error": None, "request_id": r_id, "x_upstream": up})
                t += lat_ms / 1000.0
                j += 1
    ls = LOAD + 5
    plan = [("c1", [(1, 300), (2, 1200), (4, 2000)], ["127.0.0.1:8101"]),
            ("c2", [(1, 250), (2, 400), (4, 1100), (8, 1500)], ["127.0.0.1:8101"]),
            ("c3", [(1, 200), (2, 220), (4, 300), (8, 1200), (16, 1500)], ups4)]
    for cfgname, levels, ups in plan:
        for n, lat in levels:
            level(cfgname, n, lat, ls, ups)
            ls += 72
    # failover: c3 capacity = 4 → N_f = 2
    F0 = ls + 5
    stop = F0 + 30.1
    for u in range(2):
        t, j = F0 + 0.01 * u, 0
        while t < F0 + 90:
            lat = 0.3
            ts, te = at(t), at(t + lat)
            r_id = rid()
            up = ups4[(u + j) % 4] if t < stop else ups4[(u + j) % 2]
            st, err = 200, None
            if u == 0 and stop <= t < stop + 0.3:
                up, st, err = "127.0.0.1:8201, 127.0.0.1:8101", 502, "HTTP 502"
            nginx(r_id, te, up, st)
            lrows.append({"tag": TAG, "config": "failover", "n": 2, "run": 1, "user": u, "item_id": order_ids[(u + j) % 200],
                          "level_start": iso(at(F0)), "t_start": iso(ts), "t_first": iso(te), "t_end": iso(te),
                          "status": st, "error": err, "request_id": r_id, "x_upstream": up})
            t += lat
            j += 1
    FEND = F0 + 95
    timeline = {"tag": TAG, "t0_utc": iso(at(F0)), "stop_utc": iso(at(stop)), "restart_utc": iso(at(F0 + 92)),
                "stopped_upstreams": ["127.0.0.1:8201", "127.0.0.1:8202"], "n_users": 2}
    put_result("serving/loadgen_raw.jsonl", "".join(json.dumps(r) + "\n" for r in lrows), FEND)
    log.sort()
    put_result("serving/nginx_access.log", "".join(line + "\n" for _, line in log), FEND)
    sdt = at(stop + 1)
    put_result("serving/nginx_error.log", sdt.strftime("%Y/%m/%d %H:%M:%S") +
               ' [error] 77#77: *1 connect() failed (111: Connection refused) while connecting to upstream, client: 127.0.0.1, '
               'server: _, request: "POST /predict HTTP/1.1", upstream: "http://127.0.0.1:8201/predict", host: "127.0.0.1:8080"\n', FEND)
    put_result("serving/failover_timeline.json", json.dumps(timeline), FEND)
    summ = SUM.summarize(lrows, timeline)
    put_result("serving/summary.json", json.dumps(summ, indent=2), FEND + 10)
    write(f"{R}/cost.md", "# ค่าใช้จ่าย\n\n| instance id | ป้ายเครื่อง | รุ่น GPU | ราคา/ชม. | เริ่ม | จบ | ค่า GPU | ค่า disk | รับส่งข้อมูล | ยอดรวม (USD) |\n"
          "|---|---|---|---|---|---|---|---|---|---|\n"
          f"| {INST} | {TAG} | 2x RTX 4090 | 0.700 | 2026-12-20T02:00Z | 2026-12-20T03:50Z | 1.1000 | 0.1200 | 0.0145 | 1.2345 |\n")

    # ---------------- timelapse frames + capture log
    cap = []
    for ph, t0, t1 in (("train", TRAIN + 5, EVAL - 5), ("eval", EVAL + 5, SERVE - 5)):
        k, t = 1, t0
        while t <= t1:
            name = f"{ph}_{k:04d}.jpg"
            put_live(f"timelapse/frames/{name}", jpeg(salt=name.encode()), t + 4)
            cap.append(f"{at(t).strftime('%Y-%m-%dT%H:%M:%SZ')} captured {name} 1234 bytes")
            k += 1
            t += 20 + rnd.choice([-1, 0, 1])
    write(f"{out}/capture.log", "\n".join(cap) + "\n")
    put_live("timelapse/train.mp4", mp4(120), SERVE + 30)
    put_live("timelapse/eval.mp4", mp4(45), SERVE + 30)
    put_live("TAG", TAG + "\n", 1)
    put_live("vast_instance_start.json", json.dumps({"id": int(INST), "label": TAG, "gpu_name": "RTX 4090", "num_gpus": 2}), 100)

    # ---------------- heartbeat (รูปแบบ recorder.py 1.0-rc1)
    beats, t = [], SETUP
    sched = [("setup", SETUP, TRAIN, 60), ("train", TRAIN, EVAL, 60), ("eval", EVAL, SERVE, 5), ("serve", SERVE, LOAD, 60),
             ("load", LOAD, F0 - 2, 5), ("failover", F0 - 2, FEND + 20, 5), ("teardown", FEND + 20, FEND + 80, 5)]
    for ph, a, b, every in sched:
        t = a
        first = True
        while t < b:
            beats.append((t, ph, "phase-change" if first and ph != "setup" else ("start" if t == 0 else "interval")))
            first = False
            t += every
    TEAR = FEND + 20
    put_live("vast_instance_end.json", json.dumps({"id": int(INST), "label": TAG, "actual_status": "running"}), TEAR + 5)
    beats.append((FEND + 81, "teardown", "exit"))
    pushes = [2.0] + [600.0 * k for k in range(1, 100) if 600 * k < FEND + 81] + [FEND + 82]
    pending = sorted(files_at)
    lines, prev = [], "0" * 64
    for seq, (t, ph, reason) in enumerate(beats):
        files = {}
        while pending and pending[0][0] <= t:
            _, key, s, n = pending.pop(0)
            files[key] = {"sha256": s, "bytes": n}
        mem1 = 6000.0 if not (ph in ("failover", "teardown") and t > stop) else 450.0
        gpus = [{"index": 0, "uuid": "GPU-aaaa", "model": "NVIDIA GeForce RTX 4090", "util_pct": 80.0 if ph != "setup" else 0.0,
                 "mem_used_mb": 9000.0, "mem_total_mb": 24564.0, "power_w": 300.0, "temp_c": 60.0},
                {"index": 1, "uuid": "GPU-bbbb", "model": "NVIDIA GeForce RTX 4090", "util_pct": 70.0 if ph != "setup" else 0.0,
                 "mem_used_mb": mem1, "mem_total_mb": 24564.0, "power_w": 280.0, "temp_c": 58.0}]
        okp = [p for p in pushes if p <= t]
        rec = {"seq": seq, "ts_utc": iso(at(t)), "nonce": NONCE, "tag": TAG, "instance_id": INST, "phase": ph, "reason": reason,
               "gpus": gpus, "files": files, "last_push": "ok" if okp else "none",
               "last_push_ok_utc": iso(at(okp[-1])) if okp else None, "prev_hash": prev}
        if seq == 0 or seq % 60 == 0 or reason in ("phase-change", "exit"):
            rec["static"] = {"recorder_sha256": RECORDER_SHA, "recorder_version": "1.0-rc1", "nvidia_smi_path": "/usr/bin/nvidia-smi"}
            rec["instance_id_source"] = "env"
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        lines.append((t, line))
        prev = sha(line.encode())
    assert not pending, pending[:3]

    # ---------------- evidence-live git: commit ทีละ push (เวลา commit = เวลา push)
    def git(cwd, *a, env=None):
        e = dict(os.environ, GIT_AUTHOR_NAME="cwn-recorder", GIT_AUTHOR_EMAIL="recorder@cwn.local",
                 GIT_COMMITTER_NAME="cwn-recorder", GIT_COMMITTER_EMAIL="recorder@cwn.local", **(env or {}))
        subprocess.run(["git", "-C", cwd, *a], check=True, capture_output=True, env=e)
    git(EV, "init", "-q", "-b", "evidence-live") if False else subprocess.run(["git", "init", "-q", "-b", "evidence-live", EV], check=True)
    hb = f"{LIVE}/heartbeat.jsonl"
    for p in pushes:
        with open(hb, "w", encoding="utf-8") as f:
            f.write("".join(line + "\n" for t, line in lines if t <= p))
        d = at(p).strftime("%Y-%m-%dT%H:%M:%S+00:00")
        git(EV, "add", "-A", "evidence")
        git(EV, "commit", "-q", "--allow-empty", "-m", f"evidence-live: heartbeat {iso(at(p))}", env={"GIT_COMMITTER_DATE": d, "GIT_AUTHOR_DATE": d})
    # ปิดงานจากเครื่องเรา
    put_live("instances_empty.txt", f"{at(FEND + 400).strftime('%Y-%m-%dT%H:%M:%SZ')}\nID  Machine  Status  Num  Model\n", 0, track=False)
    put_live("vast_billing.csv", "Instance ID,Description,Start,End,Amount ($)\n"
             f"{INST},{TAG} 2x RTX 4090,2026-12-20 02:00,2026-12-20 03:50,1.2340\n99999999,other,2026-12-01,2026-12-01,5.00\n", 0, track=False)
    put_live("vast_backcheck.mp4", mp4(40), 0, track=False)
    git(EV, "add", "-A", "evidence")
    git(EV, "commit", "-q", "-m", "evidence-live: closing files")

    # ---------------- repo main
    RP = f"{out}/repo"
    subprocess.run(["git", "init", "-q", "-b", "main", RP], check=True)
    shutil.copytree(R, f"{RP}/hw/results", ignore=shutil.ignore_patterns("weights"))
    write(f"{RP}/hw/app/.env.example", f"STUDENT_TAG={TAG}\nAI_API_KEY=<AI_API_KEY>\n")
    write(f"{RP}/hw/evidence/gif/gpu-e2e.gif", gif())
    write(f"{RP}/README.md", "แบบทดสอบจบการศึกษา Teaching CWN\n\nชื่อ-นามสกุล: สมชาย ทดสอบ\nรหัสพนักงาน: E0075\nเลขผู้สอบ: 75\n"
          "repository นี้: แทร็ก A ข้อ 10 CoolerCheck\n\nแทร็ก A: ข้อ 10 CoolerCheck\ngithub.com/owner/cwn-id75-track-a\n\n"
          "แทร็ก B: ข้อ 2 VoiceOfCustomer\ngithub.com/owner/cwn-id75-track-b\n")
    write(f"{RP}/submission.json", json.dumps({"examinee": 75, "employee_id": "E0075", "full_name": "สมชาย ทดสอบ", "problem": 10,
                                               "track": "A", "tag": TAG, "hw_final_commit": "PENDING"}))
    git(RP, "add", "-A")
    git(RP, "commit", "-q", "-m", "hw")
    c = subprocess.run(["git", "-C", RP, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    sub = json.load(open(f"{RP}/submission.json", encoding="utf-8"))
    sub["hw_final_commit"] = c
    write(f"{RP}/submission.json", json.dumps(sub, ensure_ascii=False))
    git(RP, "commit", "-q", "-am", "submission: hw_final_commit")
    git(RP, "tag", "hw-final")
    git(RP, "fetch", "-q", EV, "evidence-live:evidence-live")
    print("fixture ok:", out, "heartbeat", len(lines), "lines · loadgen", len(lrows), "rows · nginx", len(log), "lines")





import shutil
from pathlib import Path
import pytest

SELF_CHECK = Path(__file__).with_name("selfcheck.py")


@pytest.fixture(scope="session")
def valid_fixture(tmp_path_factory):
    """Build complete offline evidence with predictions, loadgen, summary and chain."""
    root = tmp_path_factory.mktemp("selfcheck-valid") / "case"
    main(str(root))
    return root


def clone_case(valid_fixture, tmp_path):
    root = tmp_path / "case"
    shutil.copytree(valid_fixture, root)
    return root


def run_selfcheck(root):
    report_path = root / "report.json"
    cmd = [sys.executable, str(SELF_CHECK),
           "--results", str(root / "results"), "--evidence", str(root / "evidence"),
           "--repo", str(root / "repo"), "--release-dir", str(root / "release"),
           "--capture-log", str(root / "capture.log"), "--json", str(report_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert proc.returncode == min(report["counts"]["FAIL"], 255), proc.stdout + proc.stderr
    return report


def rechain_heartbeat(path):
    lines = path.read_bytes().splitlines()
    previous = "0" * 64
    output = []
    for raw in lines:
        row = json.loads(raw)
        row["prev_hash"] = previous
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        output.append(line)
        previous = sha(line.encode("utf-8"))
    path.write_text("".join(line + "\n" for line in output), encoding="utf-8")


def update_result_hash(root, relative):
    """Keep K5 file-to-heartbeat integrity valid after a deliberate mutation."""
    result = root / "results" / relative
    digest = sha(result.read_bytes())
    heartbeat = root / "evidence/evidence/live/heartbeat.jsonl"
    rows = [json.loads(line) for line in heartbeat.read_text(encoding="utf-8").splitlines()]
    key = "results/" + relative
    for row in reversed(rows):
        if key in row.get("files", {}):
            row["files"][key]["sha256"] = digest
            row["files"][key]["bytes"] = result.stat().st_size
            break
    else:
        raise AssertionError(f"heartbeat missing {key}")
    heartbeat.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")
    rechain_heartbeat(heartbeat)


def test_complete_synthetic_fixture_has_zero_failures(valid_fixture, tmp_path):
    report = run_selfcheck(clone_case(valid_fixture, tmp_path))
    assert report["counts"]["FAIL"] == 0


def test_missing_request_id_fails_only_k7(valid_fixture, tmp_path):
    root = clone_case(valid_fixture, tmp_path)
    log = root / "results/serving/nginx_access.log"
    lines = log.read_text(encoding="utf-8").splitlines()
    fields = lines[0].split("|")
    fields[0] = ""
    lines[0] = "|".join(fields)
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    update_result_hash(root, "serving/nginx_access.log")
    report = run_selfcheck(root)
    failed = [item for item in report["items"] if item["status"] == "FAIL"]
    assert len(failed) == 1 and failed[0]["code"] == "K7", failed


def test_broken_hash_chain_fails_only_k1(valid_fixture, tmp_path):
    root = clone_case(valid_fixture, tmp_path)
    heartbeat = root / "evidence/evidence/live/heartbeat.jsonl"
    rows = heartbeat.read_text(encoding="utf-8").splitlines()
    row = json.loads(rows[1])
    row["prev_hash"] = "f" * 64
    rows[1] = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    heartbeat.write_text("\n".join(rows) + "\n", encoding="utf-8")
    report = run_selfcheck(root)
    failed = [item for item in report["items"] if item["status"] == "FAIL"]
    assert len(failed) == 1 and failed[0]["code"] == "K1", failed


def test_summary_p95_over_one_percent_fails_only_k10(valid_fixture, tmp_path):
    root = clone_case(valid_fixture, tmp_path)
    summary_path = root / "results/serving/summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["c2"]["levels"][1]["p95_ms"] *= 1.02
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    update_result_hash(root, "serving/summary.json")
    report = run_selfcheck(root)
    failed = [item for item in report["items"] if item["status"] == "FAIL"]
    assert len(failed) == 1 and failed[0]["code"] == "K10", failed


def test_github_pat_on_other_branch_fails_only_secret_scan(valid_fixture, tmp_path):
    root = clone_case(valid_fixture, tmp_path)
    repo = root / "repo"
    env = dict(os.environ, GIT_AUTHOR_NAME="selfcheck-test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="selfcheck-test", GIT_COMMITTER_EMAIL="test@example.invalid")
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "fixture-other"], check=True, env=env)
    (repo / "branch-note.txt").write_text("github_pat_" + "A1b2C3d4E5f6G7h8I9j0K1l2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "branch-note.txt"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "synthetic secret on other branch"], check=True, env=env)
    report = run_selfcheck(root)
    failed = [item for item in report["items"] if item["status"] == "FAIL"]
    assert len(failed) == 1 and failed[0]["code"] == "SEC", failed


def test_training_over_sixty_minutes_fails_only_k5(valid_fixture, tmp_path):
    root = clone_case(valid_fixture, tmp_path)
    train_log = root / "results/train/train-log.csv"
    lines = train_log.read_text(encoding="utf-8").splitlines()
    fields = lines[-1].split(",")
    fields[1] = "2026-12-20T03:06:00.000Z"  # over 60 minutes after the first train-log row
    lines[-1] = ",".join(fields)
    train_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    update_result_hash(root, "train/train-log.csv")
    report = run_selfcheck(root)
    failed = [item for item in report["items"] if item["status"] == "FAIL"]
    assert len(failed) == 1 and failed[0]["code"] == "K5", failed


if __name__ == "__main__":
    import argparse

    argparse.ArgumentParser(description="pytest regression tests for scripts/selfcheck.py; run with python -m pytest scripts/test_selfcheck.py").parse_args()
