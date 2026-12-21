"""CoolerCheck · track A · fine-tune YOLO11s on soda-bottles (phase `train`).

Real run (rented GPU, after `echo train > ~/hw/PHASE`):
    python3 ai/train/train.py                       # data ~/hw/data/data.yaml, results ~/hw/results
    python3 ai/train/train.py --epochs 20 --imgsz 960 --batch 16
    python3 ai/train/train.py --resume              # continue an interrupted run from last.pt

Smoke test (CPU, synthetic images, no downloads):
    python3 ai/train/train.py --smoke --results /tmp/hwsmoke

Outputs (under <results>/train/):
    train-log.csv   tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb   (1 row per optimizer step)
    val-log.csv     tag,ts_utc,epoch,step,val_loss,val_metric        (1 row per epoch, metric = mAP50)
    train-config.json · model-card.json · curves.png
    weights/best.pt · weights/baseline.pt (checkpoint saved at the end of epoch 3, 1-indexed)

Notes
  * never pass `time=` to Ultralytics (it then ignores `epochs`); a time guard below stops the
    run after epoch >= 10 when the next epoch would push it past --max-train-min.
  * baseline.pt is copied in `on_model_save` of epoch index 2, i.e. after Ultralytics has written
    last.pt for that epoch.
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
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# ----------------------------------------------------------------------------- shared constants
APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
try:  # contract of ai/common/hw.py
    from ai.common.hw import SEED, TAG, utc_ms  # type: ignore
except Exception:  # pragma: no cover - fallback keeps this script standalone
    TAG = "hw-75a-btmz8o"
    NONCE = "btmz8o4n23gt"
    SEED = int(hashlib.sha256(NONCE.encode()).hexdigest()[:8], 16)

    def utc_ms() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

assert SEED == 4000224726, SEED

BASE_MODEL = "yolo11s.pt"
CLASS_NAMES = ["coca-cola", "fanta", "sprite"]
MIN_EPOCHS = 10
BASELINE_EPOCH_INDEX = 2  # 0-indexed -> end of epoch 3
HARD_LIMIT_MIN = 60.0
TRAIN_LOG_HEADER = ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"]
VAL_LOG_HEADER = ["tag", "ts_utc", "epoch", "step", "val_loss", "val_metric"]
HOME_HW = Path(os.path.expanduser("~/hw"))


def log(msg: str) -> None:
    print(f"[train {utc_ms()}] {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


# ----------------------------------------------------------------------------- CSV logger
class CsvLog:
    """Append-only CSV writer that flushes after every row (dashboard tails these files)."""

    def __init__(self, path: Path, header: list[str], fresh: bool):
        path.parent.mkdir(parents=True, exist_ok=True)
        if fresh and path.exists():
            path.unlink()
        new = not path.exists() or path.stat().st_size == 0
        self.f = open(path, "a", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        if new:
            self.w.writerow(header)
            self.flush()

    def row(self, values: list) -> None:
        self.w.writerow(values)
        self.flush()

    def flush(self) -> None:
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self) -> None:
        self.f.close()


def loss_sum(li) -> float:
    """Sum of trainer.loss_items (dict in Ultralytics >= 8.4, tensor in older releases)."""
    if li is None:
        return float("nan")
    if isinstance(li, dict):
        return float(sum(float(v) for v in li.values()))
    return float(li.sum())


def last_csv_value(path: Path, column: str, default=0):
    if not path.exists():
        return default
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows[-1][column] if rows else default


# ----------------------------------------------------------------------------- callbacks
class TrainLogger:
    def __init__(self, out_dir: Path, *, resume: bool, max_train_min: float, min_epochs: int,
                 prev_seconds: float, t0: float):
        self.out_dir = out_dir
        self.weights_dir = out_dir / "weights"
        self.weights_dir.mkdir(parents=True, exist_ok=True)
        self.train_csv = CsvLog(out_dir / "train-log.csv", TRAIN_LOG_HEADER, fresh=not resume)
        self.val_csv = CsvLog(out_dir / "val-log.csv", VAL_LOG_HEADER, fresh=not resume)
        self.step = int(last_csv_value(out_dir / "train-log.csv", "step", 0)) if resume else 0
        self.max_train_s = max_train_min * 60.0
        self.min_epochs = min_epochs
        self.prev_seconds = prev_seconds
        self.t0 = t0
        self.epoch_t0 = None
        self.epoch_started = None  # 0-indexed epoch of the last on_train_epoch_start
        self.epoch_durations: list[float] = []
        self.best_epoch = None
        self.initial_lr = None
        self.baseline_src = None
        self.stopped_by_guard = False
        self._pending_steps = 0
        self._cuda = None

    # --- helpers
    def elapsed(self) -> float:
        return self.prev_seconds + (time.time() - self.t0)

    def gpu_mem_mb(self) -> float:
        import torch

        if self._cuda is None:
            self._cuda = torch.cuda.is_available()
        return round(torch.cuda.memory_reserved() / 2**20, 1) if self._cuda else 0

    # --- Ultralytics hooks
    def on_train_start(self, trainer):
        # count real optimizer steps (Ultralytics accumulates gradients over several batches)
        orig = trainer.optimizer_step

        def optimizer_step_counted(*a, **kw):
            out = orig(*a, **kw)
            self._pending_steps += 1
            return out

        trainer.optimizer_step = optimizer_step_counted
        pg = trainer.optimizer.param_groups[0]
        self.initial_lr = float(pg.get("initial_lr", pg["lr"]))
        log(f"start: epochs={trainer.epochs} batch={trainer.batch_size} imgsz={trainer.args.imgsz} "
            f"optimizer={type(trainer.optimizer).__name__} lr0={self.initial_lr:g} "
            f"device={trainer.device} save_dir={trainer.save_dir}")

    def on_train_epoch_start(self, trainer):
        self.epoch_t0 = time.time()
        self.epoch_started = trainer.epoch

    def on_train_batch_end(self, trainer):
        if self._pending_steps == 0:
            return  # gradient accumulation: no optimizer step on this batch
        n, self._pending_steps = self._pending_steps, 0
        train_loss = loss_sum(trainer.loss_items)
        lr = float(trainer.optimizer.param_groups[0]["lr"])
        mem = self.gpu_mem_mb()
        for _ in range(n):
            self.step += 1
            self.train_csv.row([TAG, utc_ms(), self.step, trainer.epoch + 1,
                                f"{train_loss:.6f}", f"{lr:.8g}", mem])

    def on_model_save(self, trainer):
        if trainer.epoch == BASELINE_EPOCH_INDEX:
            last = Path(trainer.last)
            if not last.exists():
                log(f"WARNING: {last} missing at epoch {trainer.epoch + 1}; baseline not copied")
                return
            dst = Path(trainer.wdir) / "baseline.pt"
            shutil.copy2(last, dst)
            self.baseline_src = dst
            log(f"baseline.pt <- last.pt (end of epoch {trainer.epoch + 1}) sha256={sha256_file(dst)[:12]}")

    def on_fit_epoch_end(self, trainer):
        m = trainer.metrics or {}
        if self.epoch_started is None or trainer.epoch != self.epoch_started:
            # Ultralytics final_eval() re-fires this hook with epoch+1 after training (best.pt
            # validation). It is not a training epoch: keep val-log.csv at 1 row per epoch.
            log(f"final validation of best.pt: mAP50={float(m.get('metrics/mAP50(B)', float('nan'))):.4f}")
            return
        self.epoch_started = None
        done = trainer.epoch + 1
        keys = ("val/box_loss", "val/cls_loss", "val/dfl_loss")
        val_loss = sum(float(m[k]) for k in keys) if all(k in m for k in keys) else float("nan")
        val_metric = float(m.get("metrics/mAP50(B)", float("nan")))
        self.val_csv.row([TAG, utc_ms(), done, self.step, f"{val_loss:.6f}", f"{val_metric:.6f}"])
        if trainer.fitness is not None and trainer.best_fitness is not None \
                and float(trainer.fitness) == float(trainer.best_fitness):
            self.best_epoch = done

        # ---- time guard (never stop before MIN_EPOCHS)
        if self.epoch_t0 is not None:
            self.epoch_durations.append(time.time() - self.epoch_t0)
        avg = sum(self.epoch_durations) / max(len(self.epoch_durations), 1)
        el = self.elapsed()
        log(f"epoch {done}/{trainer.epochs} val_loss={val_loss:.4f} mAP50={val_metric:.4f} "
            f"step={self.step} elapsed={el / 60:.1f}min avg_epoch={avg:.0f}s")
        if done < trainer.epochs:
            if done >= self.min_epochs:
                if el + avg * 1.2 > self.max_train_s:
                    trainer.stop = True
                    self.stopped_by_guard = True
                    log(f"time guard: stopping after epoch {done} "
                        f"({el / 60:.1f} + 1.2x{avg / 60:.1f} min > {self.max_train_s / 60:.0f} min)")
            else:
                eta10 = el + avg * (self.min_epochs - done)
                if eta10 > HARD_LIMIT_MIN * 60:
                    log(f"WARNING: reaching epoch {self.min_epochs} is projected at {eta10 / 60:.1f} min "
                        f"> {HARD_LIMIT_MIN:.0f} min. Lower --imgsz/--epochs or use a faster GPU.")
                eta_all = el + avg * (trainer.epochs - done)
                if eta_all > self.max_train_s:
                    log(f"note: {trainer.epochs} epochs projected at {eta_all / 60:.1f} min; the time guard "
                        f"will stop after epoch >= {self.min_epochs}")
        state = {"train_seconds": round(el, 1), "last_epoch": done, "step": self.step,
                 "best_epoch": self.best_epoch, "initial_lr": self.initial_lr}
        write_json(Path(trainer.save_dir) / "train_state.json", state)

    def close(self):
        self.train_csv.close()
        self.val_csv.close()


# ----------------------------------------------------------------------------- smoke dataset
def make_smoke_dataset(root: Path, n_train: int = 16, n_val: int = 8, size: int = 64) -> Path:
    """Synthetic 3-class dataset: coloured rectangles (red=coca-cola, orange=fanta, green=sprite)."""
    import numpy as np
    from PIL import Image

    rng = random.Random(SEED)
    colors = [(200, 20, 20), (255, 140, 0), (20, 170, 60)]
    for split, n in (("train", n_train), ("valid", n_val)):
        (root / split / "images").mkdir(parents=True, exist_ok=True)
        (root / split / "labels").mkdir(parents=True, exist_ok=True)
        for i in range(n):
            img = np.full((size, size, 3), 235, dtype=np.uint8)
            lines = []
            for k in range(rng.randint(1, 3)):
                c = (i + k) % 3
                w, h = rng.randint(8, 16), rng.randint(16, 30)
                x0, y0 = rng.randint(0, size - w), rng.randint(0, size - h)
                img[y0:y0 + h, x0:x0 + w] = colors[c]
                lines.append(f"{c} {(x0 + w / 2) / size:.6f} {(y0 + h / 2) / size:.6f} "
                             f"{w / size:.6f} {h / size:.6f}")
            stem = f"smoke_{split}_{i:03d}"
            Image.fromarray(img).save(root / split / "images" / f"{stem}.jpg", quality=95)
            (root / split / "labels" / f"{stem}.txt").write_text("\n".join(lines) + "\n")
    data_yaml = root / "data.yaml"
    data_yaml.write_text(
        f"path: {root}\ntrain: train/images\nval: valid/images\n"
        f"nc: 3\nnames: {json.dumps(CLASS_NAMES)}\n"
    )
    return data_yaml


# ----------------------------------------------------------------------------- data.yaml check
def check_data_yaml(path: Path) -> None:
    import yaml

    cfg = yaml.safe_load(path.read_text())
    if cfg.get("test"):
        raise SystemExit(f"{path}: data.yaml must not reference a test split (got test={cfg['test']!r})")
    names = cfg.get("names")
    names = [names[k] for k in sorted(names)] if isinstance(names, dict) else list(names or [])
    if names != CLASS_NAMES:
        raise SystemExit(f"{path}: class names must be {CLASS_NAMES} (got {names}); run prepare_data.py")


# ----------------------------------------------------------------------------- curves.png
def plot_curves(out_dir: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def read(p: Path):
        with open(p, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    tr, va = read(out_dir / "train-log.csv"), read(out_dir / "val-log.csv")
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2), constrained_layout=True)
    ax = axes[0]
    ax.plot([int(r["step"]) for r in tr], [float(r["train_loss"]) for r in tr], lw=1, color="#2a6fdb")
    ax.set(title="Train loss (box+cls+dfl) per optimizer step", xlabel="step", ylabel="loss")
    ax = axes[1]
    ax.plot([int(r["epoch"]) for r in va], [float(r["val_loss"]) for r in va], "o-", color="#d9480f")
    ax.set(title="Validation loss per epoch", xlabel="epoch", ylabel="loss")
    ax = axes[2]
    ax.plot([int(r["epoch"]) for r in va], [float(r["val_metric"]) for r in va], "o-", color="#2b8a3e")
    ax.set(title="Validation mAP50 per epoch", xlabel="epoch", ylabel="mAP50", ylim=(0, 1))
    for a in axes:
        a.grid(alpha=0.3)
        a.axvline(BASELINE_EPOCH_INDEX + 1, color="gray", ls=":", lw=1) if a is not axes[0] else None
    fig.suptitle(f"{TAG} · YOLO11s fine-tune · soda-bottles", fontsize=11)
    path = out_dir / "curves.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


# ----------------------------------------------------------------------------- main
def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=None, help="data.yaml (default ~/hw/data/data.yaml)")
    p.add_argument("--results", default=str(HOME_HW / "results"), help="results root (default ~/hw/results)")
    p.add_argument("--project", default=None, help="Ultralytics project dir (default ~/hw/runs)")
    p.add_argument("--name", default="coolercheck_yolo11s")
    p.add_argument("--model", default=BASE_MODEL)
    p.add_argument("--epochs", type=int, default=20)
    p.add_argument("--imgsz", type=int, default=960)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--device", default="0")
    p.add_argument("--max-train-min", type=float, default=float(os.environ.get("MAX_TRAIN_MIN", 52)))
    p.add_argument("--conf", type=float, default=0.25, help="initial conf_threshold (eval_val --sweep overrides)")
    p.add_argument("--resume", action="store_true", help="resume <project>/<name>/weights/last.pt")
    p.add_argument("--smoke", action="store_true", help="CPU smoke test on synthetic images (4 epochs)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    a = parse_args(argv)
    results = Path(a.results).expanduser().resolve()
    out_dir = results / "train"
    out_dir.mkdir(parents=True, exist_ok=True)
    min_epochs = MIN_EPOCHS
    model_src, base_model = a.model, BASE_MODEL
    extra = {}

    if a.smoke:
        tmp = Path(tempfile.mkdtemp(prefix="hwsmoke_data_"))
        data_yaml = make_smoke_dataset(tmp)
        project = Path(a.project).expanduser().resolve() if a.project else results / "runs"
        model_src = "yolo11n.yaml"  # architecture only: no weight download
        a.epochs, a.imgsz, a.batch, a.workers, a.device = 4, 64, 4, 0, "cpu"
        min_epochs = 0
        extra = dict(plots=False, amp=False, cache=False, nbs=a.batch)  # nbs=batch: 1 step per batch
        log(f"SMOKE mode: synthetic data at {tmp} · model {model_src} · 4 epochs · cpu")
    else:
        if a.epochs < MIN_EPOCHS:
            raise SystemExit(f"--epochs must be >= {MIN_EPOCHS} (got {a.epochs})")
        data_yaml = Path(a.data).expanduser() if a.data else HOME_HW / "data" / "data.yaml"
        if not data_yaml.exists():
            raise SystemExit(f"{data_yaml} not found; run ai/train/prepare_data.py first (phase setup)")
        check_data_yaml(data_yaml)
        project = Path(a.project).expanduser().resolve() if a.project else HOME_HW / "runs"
        phase_file = HOME_HW / "PHASE"
        if phase_file.exists() and phase_file.read_text().strip() != "train":
            log(f"WARNING: ~/hw/PHASE is '{phase_file.read_text().strip()}', expected 'train'")
        if a.max_train_min * 1.0 > HARD_LIMIT_MIN:
            log(f"WARNING: --max-train-min {a.max_train_min} > {HARD_LIMIT_MIN} hard limit")

    import torch
    from ultralytics import YOLO

    run_dir = project / a.name
    last = run_dir / "weights" / "last.pt"
    prev_seconds = 0.0
    if a.resume:
        if not last.exists():
            raise SystemExit(f"--resume: {last} not found")
        st = run_dir / "train_state.json"
        if st.exists():
            prev_seconds = float(json.loads(st.read_text()).get("train_seconds", 0.0))
    elif run_dir.exists():
        shutil.rmtree(run_dir)  # fresh run: never mix checkpoints of an older run

    t0 = time.time()
    logger = TrainLogger(out_dir, resume=a.resume, max_train_min=a.max_train_min,
                         min_epochs=min_epochs, prev_seconds=prev_seconds, t0=t0)
    random.seed(SEED)
    torch.manual_seed(SEED)

    model = YOLO(str(last) if a.resume else model_src)
    for ev in ("on_train_start", "on_train_epoch_start", "on_train_batch_end",
               "on_model_save", "on_fit_epoch_end"):
        model.add_callback(ev, getattr(logger, ev))

    cfg = {
        "tag": TAG, "base_model": base_model, "method": "finetune", "seed": SEED,
        "epochs": a.epochs, "batch_size": a.batch, "learning_rate": None, "image_size": a.imgsz,
        "gpus": 1, "conf_threshold": a.conf, "selected_checkpoint": "best.pt",
        "optimizer": "auto", "deterministic": True, "data": str(data_yaml),
        "max_train_min": a.max_train_min, "smoke": bool(a.smoke), "status": "running",
        "started_utc": utc_ms(),
    }
    write_json(out_dir / "train-config.json", cfg)

    log(f"data={data_yaml} project={project} name={a.name} epochs={a.epochs} imgsz={a.imgsz} "
        f"batch={a.batch} seed={SEED}")
    try:
        if a.resume:
            model.train(resume=True)
        else:
            # NOTE: do NOT pass time= (Ultralytics would ignore epochs)
            model.train(
                data=str(data_yaml), epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, seed=SEED,
                deterministic=True, device=a.device, workers=a.workers, project=str(project),
                name=a.name, exist_ok=True, val=True, save=True, verbose=True, **extra,
            )
    finally:
        logger.close()
    train_seconds = logger.elapsed()
    trainer = model.trainer

    # ---- copy weights
    wdir = Path(trainer.wdir)
    dst_w = out_dir / "weights"
    dst_w.mkdir(parents=True, exist_ok=True)
    for f in ("best.pt", "baseline.pt"):
        src = wdir / f
        if not src.exists():
            raise SystemExit(f"missing {src} (training ended before epoch {BASELINE_EPOCH_INDEX + 1}?)")
        shutil.copy2(src, dst_w / f)
    epochs_done = int(last_csv_value(out_dir / "val-log.csv", "epoch", 0))

    # ---- train-config.json (final)
    cfg.update({
        "epochs": epochs_done, "epochs_requested": a.epochs,
        "batch_size": int(trainer.batch_size),
        "learning_rate": logger.initial_lr if logger.initial_lr is not None else float(trainer.args.lr0),
        "optimizer": type(trainer.optimizer).__name__ if trainer.optimizer is not None else "auto",
        "image_size": int(trainer.args.imgsz),
        "stopped_by_time_guard": logger.stopped_by_guard,
        "optimizer_steps": logger.step, "status": "done", "finished_utc": utc_ms(),
    })
    write_json(out_dir / "train-config.json", cfg)

    # ---- model-card.json
    best_epoch = logger.best_epoch
    if best_epoch is None:
        st = run_dir / "train_state.json"
        best_epoch = json.loads(st.read_text()).get("best_epoch") if st.exists() else None
    card = {
        "tag": TAG, "base_model": base_model, "train_seconds": round(train_seconds, 1),
        "best_epoch": best_epoch, "baseline_epoch": BASELINE_EPOCH_INDEX + 1,
        "epochs": epochs_done, "image_size": int(trainer.args.imgsz),
        "files": [{"name": f, "sha256": sha256_file(dst_w / f), "bytes": (dst_w / f).stat().st_size}
                  for f in ("best.pt", "baseline.pt")],
    }
    write_json(out_dir / "model-card.json", card)
    plot_curves(out_dir)

    log(f"done: {epochs_done} epochs · {logger.step} optimizer steps · {train_seconds / 60:.2f} min · "
        f"best_epoch={best_epoch} -> {out_dir}")
    if not a.smoke and train_seconds > HARD_LIMIT_MIN * 60:
        log(f"WARNING: training took {train_seconds / 60:.1f} min > {HARD_LIMIT_MIN:.0f} min (K5)")
    for f in card["files"]:
        log(f"  {f['name']}: {f['bytes']} bytes sha256={f['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
