"""CoolerCheck · track A · prepare soda-bottles v4 (phase `setup`, M1).

Real run (rented GPU, after `echo setup > ~/hw/PHASE`):
    export ROBOFLOW_API_KEY=...            # read from env only, never written to disk
    python3 ai/train/prepare_data.py --hidden-manifest ~/hidden_eval/manifest.csv

Smoke (no network · synthetic Roboflow-like export with a test/ split, a superclass and
shuffled class indices so the remap path is exercised):
    python3 ai/train/prepare_data.py --synthetic --data /tmp/hwdata --results /tmp/hwsmoke

Steps
  1. download roboflow-100/soda-bottles version 4 (YOLO format) into <data> (default ~/hw/data)
     unless <data>/train/images and <data>/valid/images already hold images
  2. delete <data>/test immediately (Test Set is forbidden; data.yaml never references it)
  3. remap class ids **by name** to coca-cola=0 fanta=1 sprite=2 (other classes are dropped);
     originals kept in <split>/labels_orig and data.orig.yaml so re-runs are idempotent
  4. write <data>/data.yaml (path/train/val/nc/names only) and copy it to <results>/train/data.yaml
  5. require train = 1,547 and valid = 486 images (spec §2)
  6. with --hidden-manifest: any sha256 of a train/val image equal to a manifest sha256 → exit 2
     (K6) and nothing is written
  7. write <results>/train/split.json {"train":[{id,sha256}],"val":[...]} and DATA-CARD.md

Exit codes: 0 ok · 2 overlap with hidden manifest (K6) · 3 dataset problem (counts/classes/...)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sys
from collections import Counter
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
from ai.common.hw import CLASSES, RAW_CLASSES, SEED, TAG, status, utc_ms  # noqa: E402

RF_WORKSPACE = "roboflow-100"
RF_PROJECT = "soda-bottles"
RF_VERSION = 4
EXPECTED = {"train": 1547, "val": 486}
SPLIT_DIRS = {"train": "train", "val": "valid"}  # roboflow folder names
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
HOME_HW = Path(os.path.expanduser("~/hw"))
ALIASES = {"coca-cola": "coca-cola", "cocacola": "coca-cola", "coca": "coca-cola", "coke": "coca-cola",
           "cola": "coca-cola", "fanta": "fanta", "sprite": "sprite"}
STATUSES = ["OK", "WARN", "ALERT", "INVALID"]


class DatasetError(SystemExit):
    def __init__(self, msg: str):
        print(f"[prepare_data] ERROR: {msg}", file=sys.stderr, flush=True)
        super().__init__(3)


def log(msg: str) -> None:
    print(f"[prepare_data {utc_ms()}] {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_name(name) -> str | None:
    s = str(name).strip().lower().replace("_", "-").replace(" ", "-")
    return ALIASES.get(s) or ALIASES.get(s.replace("-", ""))


def read_names(yaml_path: Path) -> list[str]:
    import yaml

    cfg = yaml.safe_load(yaml_path.read_text()) or {}
    names = cfg.get("names")
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names, key=int)]
    if not names:
        raise DatasetError(f"{yaml_path}: no 'names'")
    return [str(n) for n in names]


# ----------------------------------------------------------------------------- 1. download
def has_images(d: Path) -> bool:
    return d.is_dir() and any(p.suffix.lower() in IMG_EXT for p in d.iterdir())


def download(data_dir: Path) -> None:
    if all(has_images(data_dir / s / "images") for s in SPLIT_DIRS.values()):
        log(f"dataset already present in {data_dir} · skip download")
        return
    key = os.environ.pop("ROBOFLOW_API_KEY", None)  # pop: not inherited by child processes
    if not key:
        raise DatasetError("ROBOFLOW_API_KEY is not set (export it in the shell, never in a file)")
    from roboflow import Roboflow

    data_dir.mkdir(parents=True, exist_ok=True)
    version = Roboflow(api_key=key).workspace(RF_WORKSPACE).project(RF_PROJECT).version(RF_VERSION)
    del key
    log(f"downloading {RF_WORKSPACE}/{RF_PROJECT} v{RF_VERSION} (YOLO) → {data_dir}")
    # overwrite=True: roboflow silently skips when the location already exists
    version.download("yolov8", location=str(data_dir), overwrite=True)


# ----------------------------------------------------------------------------- 2. forbid test
def delete_test(data_dir: Path) -> None:
    for name in ("test", "Test", "testing"):
        p = data_dir / name
        if p.exists():
            shutil.rmtree(p)
            log(f"deleted {p} (Test Set is forbidden)")


# ----------------------------------------------------------------------------- 3. remap by name
def build_mapping(orig_names: list[str]) -> dict[int, int]:
    mapping: dict[int, int] = {}
    for i, n in enumerate(orig_names):
        canon = norm_name(n)
        if canon is not None:
            if RAW_CLASSES.index(canon) in mapping.values():
                raise DatasetError(f"class name {canon!r} appears twice in {orig_names}")
            mapping[i] = RAW_CLASSES.index(canon)
    missing = [c for c in RAW_CLASSES if RAW_CLASSES.index(c) not in mapping.values()]
    if missing:
        raise DatasetError(f"classes {missing} not found in data.yaml names {orig_names}")
    return mapping


def remap_labels(data_dir: Path, mapping: dict[int, int], n_orig: int) -> Counter:
    """Rewrite <split>/labels from <split>/labels_orig. Returns dropped-box counts per orig name idx."""
    dropped: Counter = Counter()
    identity = n_orig == 3 and all(mapping.get(i) == i for i in range(3))
    for sd in SPLIT_DIRS.values():
        lab, orig = data_dir / sd / "labels", data_dir / sd / "labels_orig"
        if identity and not orig.exists():
            continue
        if not orig.exists():
            if not lab.is_dir():
                raise DatasetError(f"{lab} missing")
            lab.rename(orig)
        if lab.exists():
            shutil.rmtree(lab)
        lab.mkdir(parents=True)
        for src in sorted(orig.glob("*.txt")):
            out = []
            for line in src.read_text().splitlines():
                parts = line.split()
                if not parts:
                    continue
                c = int(float(parts[0]))
                if c in mapping:
                    out.append(" ".join([str(mapping[c])] + parts[1:]))
                else:
                    dropped[c] += 1
            (lab / src.name).write_text("\n".join(out) + ("\n" if out else ""))
        for cache in (data_dir / sd).glob("*.cache"):
            cache.unlink()
    return dropped


# ----------------------------------------------------------------------------- scan split
def scan(data_dir: Path, split: str) -> list[dict]:
    sd = data_dir / SPLIT_DIRS[split]
    imgs = sorted(p for p in (sd / "images").iterdir() if p.suffix.lower() in IMG_EXT)
    rows, seen = [], set()
    for p in imgs:
        if p.stem in seen:
            raise DatasetError(f"duplicate id {p.stem!r} in {split}")
        seen.add(p.stem)
        counts = [0, 0, 0]
        lf = sd / "labels" / f"{p.stem}.txt"
        if lf.exists():
            for line in lf.read_text().splitlines():
                if line.strip():
                    c = int(float(line.split()[0]))
                    if not 0 <= c < 3:
                        raise DatasetError(f"{lf}: class {c} outside 0..2 after remap")
                    counts[c] += 1
        rows.append({"id": p.stem, "sha256": sha256_file(p), "truth": dict(zip(CLASSES, counts))})
    return rows


# ----------------------------------------------------------------------------- 6. K6
def read_manifest_sha(path: Path) -> dict[str, str]:
    """sha256 (lowercase) → id from manifest.csv (columns id, sha256)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        cols = {c.strip().lower(): c for c in (rd.fieldnames or [])}
        if "sha256" not in cols:
            raise DatasetError(f"{path}: no 'sha256' column (got {rd.fieldnames})")
        out = {}
        for r in rd:
            sha = (r[cols["sha256"]] or "").strip().lower()
            if sha:
                out[sha] = (r.get(cols.get("id", ""), "") or "").strip()
    return out


def check_hidden(manifest: Path, rows: dict[str, list[dict]], out: Path) -> tuple[int, str]:
    hidden = read_manifest_sha(manifest)
    hits = [(split, r["id"], r["sha256"], hidden[r["sha256"]])
            for split, rs in rows.items() for r in rs if r["sha256"] in hidden]
    if hits:
        print(f"[prepare_data] K6 FAIL: {len(hits)} train/val image(s) identical to the hidden set "
              f"({manifest}):", file=sys.stderr)
        for split, i, sha, hid in hits[:50]:
            print(f"  {split}:{i}  sha256={sha}  hidden_id={hid}", file=sys.stderr)
        stale = out / "split.json"
        if stale.exists():  # never leave a split.json that overlaps the hidden set
            stale.unlink()
        print("[prepare_data] refusing to write split.json · remove these images and re-run",
              file=sys.stderr, flush=True)
        raise SystemExit(2)
    log(f"K6 ok: 0 of {sum(map(len, rows.values()))} train/val images match {len(hidden)} hidden sha256")
    return len(hidden), sha256_file(manifest)


# ----------------------------------------------------------------------------- 7. outputs
def write_data_yaml(data_dir: Path) -> Path:
    p = data_dir / "data.yaml"
    p.write_text(
        f"# written by ai/train/prepare_data.py · {TAG} · test split deliberately absent\n"
        f"path: {data_dir.resolve()}\ntrain: {SPLIT_DIRS['train']}/images\nval: {SPLIT_DIRS['val']}/images\n"
        f"nc: 3\nnames: {json.dumps(RAW_CLASSES)}\n"
    )
    return p


def _fmt(v: float) -> str:
    return f"{v:.2f}"


def data_card(rows: dict[str, list[dict]], *, source: str, orig_names: list[str],
              mapping: dict[int, int], dropped: Counter, hidden: tuple[int, str] | None,
              train_val_dup: list[str]) -> str:
    L = [f"# DATA-CARD · CoolerCheck (โจทย์ 10 · แทร็ก A) · `{TAG}`", "",
         f"- สร้างเมื่อ {utc_ms()} โดย `ai/train/prepare_data.py` · SEED `{SEED}`",
         f"- แหล่งข้อมูล: {source} · สัญญาอนุญาต CC BY 4.0",
         "- ใช้เฉพาะ Training Set (เทรน) และ Validation Set (เลือก checkpoint และ `conf_threshold`) · "
         "**ลบโฟลเดอร์ Test Set ทิ้งหลังดาวน์โหลด และ `data.yaml` ไม่อ้างถึง test**",
         f"- ชื่อคลาสเดิมใน data.yaml: `{orig_names}` → remap ตามชื่อเป็น "
         + " · ".join(f"`{orig_names[o]}`({o})→{n}" for o, n in sorted(mapping.items())),
         ]
    if dropped:
        L.append("- กรอบของคลาสที่ไม่ใช่ 3 ยี่ห้อถูกตัดทิ้ง: "
                 + " · ".join(f"`{orig_names[c] if c < len(orig_names) else c}` {n} กรอบ"
                              for c, n in sorted(dropped.items())))
    L += ["", "## จำนวนภาพและกรอบต่อคลาส", "",
          "| split | ภาพ | ภาพที่ต้องได้ | กรอบ cola (`coca-cola`) | กรอบ fanta | กรอบ sprite | กรอบรวม | "
          "ขวดเฉลี่ยต่อภาพ | ภาพที่มีคลาสนั้น (cola/fanta/sprite) | ภาพไม่มีกรอบ |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
    for split, rs in rows.items():
        n = len(rs)
        box = {k: sum(r["truth"][k] for r in rs) for k in CLASSES}
        tot = sum(box.values())
        has = "/".join(str(sum(1 for r in rs if r["truth"][k] > 0)) for k in CLASSES)
        empty = sum(1 for r in rs if sum(r["truth"].values()) == 0)
        L.append(f"| {split} | {n:,} | {EXPECTED.get(split, '—')} "
                 f"| {box['cola']:,} | {box['fanta']:,} | {box['sprite']:,} | {tot:,} | "
                 f"{_fmt(tot / n) if n else 'NA'} | {has} | {empty} |")
    L += ["", "## การกระจายสถานะจากเฉลย (R1–R4 + G7 · BUG_MODE=0)", "",
          "| split | " + " | ".join(STATUSES) + " | รวม |", "|---|" + "---:|" * (len(STATUSES) + 1)]
    for split, rs in rows.items():
        c = Counter(status(**r["truth"]) for r in rs)
        n = len(rs) or 1
        L.append(f"| {split} | " + " | ".join(f"{c[s]} ({c[s] * 100 / n:.1f}%)" for s in STATUSES)
                 + f" | {len(rs)} |")
    L += ["", "ตัวชี้วัดหลัก `status_agreement` บน validation จึงขึ้นกับการแยก OK/WARN/ALERT รอบเส้น "
          "T = 10 · 20 และ N = 0 · 3 · การกระจายของ train (ตู้เต็มเป็นส่วนมาก) ต่างจาก validation", "",
          "## การตรวจการรั่วของข้อมูล (K6)", ""]
    if hidden:
        L.append(f"- เทียบ sha256 ของภาพ train + val ทั้งหมดกับ `manifest.csv` ของชุดวัดผลลับ "
                 f"({hidden[0]} รายการ · sha256 ของ manifest `{hidden[1]}`): **ซ้ำ 0 รายการ**")
    else:
        L.append("- ยังไม่ได้เทียบกับ `manifest.csv` ของชุดวัดผลลับ (รันใหม่ด้วย `--hidden-manifest`)")
    L.append(f"- ภาพที่ sha256 ซ้ำกันระหว่าง train กับ val: {len(train_val_dup)} รายการ"
             + (f" ({', '.join(train_val_dup[:10])})" if train_val_dup else ""))
    L += ["- `split.json` เก็บ `id` (ชื่อไฟล์ไม่รวมนามสกุล) และ sha256 ของไฟล์ภาพทุกภาพ", ""]
    return "\n".join(L)


# ----------------------------------------------------------------------------- synthetic export
def make_synthetic(data_dir: Path, n: dict[str, int], size: int = 64) -> None:
    """Fake Roboflow export: superclass + shuffled indices + a test/ split (deleted later)."""
    import numpy as np
    from PIL import Image

    names = ["bottles", "sprite", "coca-cola", "fanta"]  # deliberately not 0/1/2 order
    colors = {"coca-cola": (200, 20, 20), "fanta": (255, 140, 0), "sprite": (20, 170, 60)}
    rng = random.Random(SEED)
    nprng = np.random.default_rng(SEED)
    for sd, cnt in (("train", n["train"]), ("valid", n["val"]), ("test", 4)):
        (data_dir / sd / "images").mkdir(parents=True, exist_ok=True)
        (data_dir / sd / "labels").mkdir(parents=True, exist_ok=True)
        for i in range(cnt):
            img = nprng.integers(200, 255, (size, size, 3), dtype=np.uint8)
            lines = []
            for _ in range(0 if i % 7 == 6 else rng.randint(1, 6)):
                nm = rng.choice(list(colors))
                w, h = rng.randint(6, 12), rng.randint(12, 24)
                x0, y0 = rng.randint(0, size - w), rng.randint(0, size - h)
                img[y0:y0 + h, x0:x0 + w] = colors[nm]
                lines.append(f"{names.index(nm)} {(x0 + w / 2) / size:.6f} {(y0 + h / 2) / size:.6f} "
                             f"{w / size:.6f} {h / size:.6f}")
            if i % 5 == 0:  # superclass box that must be dropped
                lines.append("0 0.5 0.5 0.9 0.9")
            stem = f"syn_{sd}_{i:04d}_jpg.rf.{hashlib.md5(f'{sd}{i}'.encode()).hexdigest()[:12]}"
            Image.fromarray(img).save(data_dir / sd / "images" / f"{stem}.jpg", quality=95)
            (data_dir / sd / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n")
    (data_dir / "data.yaml").write_text(
        f"train: ../train/images\nval: ../valid/images\ntest: ../test/images\n"
        f"nc: {len(names)}\nnames: {json.dumps(names)}\n")


# ----------------------------------------------------------------------------- main
def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=None, help="dataset folder (default ~/hw/data)")
    p.add_argument("--results", default=None, help="results folder (default ~/hw/results)")
    p.add_argument("--hidden-manifest", default=None, help="hidden_eval manifest.csv (id,sha256) for K6")
    p.add_argument("--synthetic", action="store_true", help="no download: build a small fake export")
    p.add_argument("--synthetic-n", type=int, nargs=2, default=[24, 12], metavar=("TRAIN", "VAL"))
    p.add_argument("--no-count-check", action="store_true", help="do not require 1,547 / 486 images")
    return p.parse_args(argv)


def main(argv=None) -> int:
    a = parse_args(argv)
    data_dir = Path(a.data).expanduser().resolve() if a.data else HOME_HW / "data"
    results = Path(a.results).expanduser().resolve() if a.results else HOME_HW / "results"
    out = results / "train"

    if a.synthetic:
        EXPECTED.update(train=a.synthetic_n[0], val=a.synthetic_n[1])
        if not (data_dir / "data.yaml").exists():
            data_dir.mkdir(parents=True, exist_ok=True)
            make_synthetic(data_dir, EXPECTED)
        source = "synthetic (smoke test · ไม่ใช่ข้อมูลจริง)"
    else:
        phase = HOME_HW / "PHASE"
        if phase.exists() and phase.read_text().strip() != "setup":
            log(f"WARNING: ~/hw/PHASE is '{phase.read_text().strip()}', expected 'setup'")
        download(data_dir)
        source = (f"[`{RF_WORKSPACE}/{RF_PROJECT}` รุ่น {RF_VERSION}]"
                  f"(https://universe.roboflow.com/{RF_WORKSPACE}/{RF_PROJECT}/dataset/{RF_VERSION}) รูปแบบ YOLO")

    delete_test(data_dir)

    orig_yaml = data_dir / "data.orig.yaml"
    if not orig_yaml.exists():
        if not (data_dir / "data.yaml").exists():
            raise DatasetError(f"{data_dir}/data.yaml missing")
        shutil.copy2(data_dir / "data.yaml", orig_yaml)
    orig_names = read_names(orig_yaml)
    mapping = build_mapping(orig_names)
    dropped = remap_labels(data_dir, mapping, len(orig_names))
    log(f"class map {orig_names} → {RAW_CLASSES}: "
        + ", ".join(f"{o}->{n}" for o, n in sorted(mapping.items()))
        + (f" · dropped boxes {dict(dropped)}" if dropped else ""))
    data_yaml = write_data_yaml(data_dir)

    rows = {s: scan(data_dir, s) for s in ("train", "val")}
    for s, rs in rows.items():
        log(f"{s}: {len(rs)} images (expected {EXPECTED[s]})")
    if not a.no_count_check:
        bad = {s: len(rows[s]) for s in rows if len(rows[s]) != EXPECTED[s]}
        if bad:
            raise DatasetError(f"image counts {bad} differ from spec {EXPECTED} (use --no-count-check to override)")

    hidden = check_hidden(Path(a.hidden_manifest).expanduser(), rows, out) if a.hidden_manifest else None
    if not hidden:
        log("WARNING: no --hidden-manifest given · K6 not checked (re-run once hidden_eval is available)")
    tv_sha = {r["sha256"] for r in rows["val"]}
    train_val_dup = [r["id"] for r in rows["train"] if r["sha256"] in tv_sha]
    if train_val_dup:
        log(f"WARNING: {len(train_val_dup)} train images identical to a val image")

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(data_yaml, out / "data.yaml")
    split = {s: [{"id": r["id"], "sha256": r["sha256"]} for r in rs] for s, rs in rows.items()}
    (out / "split.json").write_text(json.dumps(split, ensure_ascii=False, indent=1) + "\n")
    (out / "DATA-CARD.md").write_text(data_card(rows, source=source, orig_names=orig_names, mapping=mapping,
                                                dropped=dropped, hidden=hidden, train_val_dup=train_val_dup))
    log(f"wrote {out / 'split.json'} · {out / 'DATA-CARD.md'} · {out / 'data.yaml'} · data.yaml at {data_yaml}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
