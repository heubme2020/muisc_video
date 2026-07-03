from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from loguru import logger

from .preferences import PreferenceStore
from .settings import Settings


class TrainerWorker:
    """Background LoRA trainer triggered by enough OK-rated generations."""

    def __init__(self, settings: Settings, store: PreferenceStore, generator):
        self._s = settings
        self._store = store
        self._gen = generator
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = "idle"
        self._last_error = ""
        self._force_update = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="TrainerWorker")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._force_update.set()

    def request_update(self) -> str:
        """Ask the background worker to train on any unused OK examples now."""
        if self._status == "training":
            return "training is already running"
        if not self._store.unused_positives():
            return "no unused OK ratings to train on"
        self._force_update.set()
        return "update queued"

    @property
    def status(self) -> str:
        return self._status

    @property
    def last_error(self) -> str:
        return self._last_error

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                unused = self._store.unused_positives()
                threshold = self._s.training.trigger_positive_count
                force = self._force_update.is_set()
                if len(unused) >= threshold or (force and unused):
                    self._force_update.clear()
                    self._run_once(unused)
            except Exception as e:
                logger.exception(f"Trainer loop error: {e}")
                self._status = "error"
                self._last_error = str(e)
            self._stop.wait(5.0)

    def _run_once(self, unused_rows) -> None:
        run_id = f"run_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        positives = len(unused_rows)
        self._status = "training"
        self._last_error = ""
        self._store.start_run(run_id, positives)
        logger.info(f"[{run_id}] triggering LoRA fine-tune on {positives} positives")

        stage = self._s.datasets_dir / run_id
        audio_dir = stage / "audio"
        hf_dir = stage / "hf"
        audio_dir.mkdir(parents=True, exist_ok=True)

        examples = []
        for row in unused_rows:
            key = f"pos_{row['id']:06d}"
            src_audio = Path(row["audio_path"])
            if not src_audio.exists():
                logger.warning(f"[{run_id}] missing audio {src_audio}, skipping")
                continue

            dst_audio = audio_dir / f"{key}{src_audio.suffix.lower()}"
            shutil.copy2(src_audio, dst_audio)
            prompt = row["prompt"] or ""
            examples.append(
                {
                    "keys": key,
                    "filename": str(dst_audio),
                    "tags": [tag.strip() for tag in prompt.split(",") if tag.strip()],
                    "speaker_emb_path": "",
                    "norm_lyrics": row["lyrics"] or "",
                    "recaption": {},
                }
            )

        if not examples:
            self._fail(run_id, "no readable positive audio files were found")
            return

        try:
            from datasets import Dataset

            repeated = examples * self._s.training.repeat_count
            Dataset.from_list(repeated).save_to_disk(str(hf_dir))
        except Exception as e:
            self._fail(run_id, f"dataset build failed: {e}")
            return

        trainer_script = self._s.ace_step_repo / "trainer.py"
        if not trainer_script.exists():
            self._fail(run_id, f"trainer.py not found under {self._s.ace_step_repo}")
            return

        try:
            self._run_cmd(
                [
                    sys.executable,
                    str(trainer_script),
                    "--dataset_path",
                    str(hf_dir),
                    "--exp_name",
                    run_id,
                    "--learning_rate",
                    str(self._s.training.learning_rate),
                    "--max_steps",
                    str(self._s.training.max_steps_per_run),
                    "--lora_config_path",
                    str(Path(self._s.training.lora_config).resolve()),
                    "--every_n_train_steps",
                    str(self._s.training.max_steps_per_run),
                    "--precision",
                    "bf16-mixed",
                ],
                cwd=self._s.ace_step_repo,
            )
        except subprocess.CalledProcessError as e:
            self._fail(run_id, f"trainer.py failed: {e}")
            return

        adapter_src = self._find_latest_adapter(run_id)
        if adapter_src is None:
            self._fail(run_id, "trainer finished but no LoRA adapter file was produced")
            return

        adapter_dst_dir = self._s.lora_dir / run_id
        adapter_dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adapter_src, adapter_dst_dir / "pytorch_lora_weights.safetensors")

        self._store.mark_used([r["id"] for r in unused_rows], run_id)
        self._store.finish_run(run_id, "ok", str(adapter_dst_dir))
        try:
            self._gen.set_active_lora(adapter_dst_dir)
        except Exception as e:
            logger.warning(f"[{run_id}] LoRA hot-swap failed: {e}")

        self._status = "idle"
        logger.info(f"[{run_id}] done. adapter -> {adapter_dst_dir}")

    def _run_cmd(self, cmd: list[str], cwd: Path) -> None:
        logger.info("$ " + " ".join(cmd))
        env = os.environ.copy()
        subprocess.run(cmd, cwd=str(cwd), env=env, check=True)

    def _find_latest_adapter(self, exp_name: str) -> Path | None:
        search_root = self._s.ace_step_repo / "exps" / "logs"
        if not search_root.exists():
            return None
        candidates = [
            p
            for p in search_root.rglob("pytorch_lora_weights.safetensors")
            if exp_name in str(p)
        ]
        if not candidates:
            candidates = list(search_root.rglob("pytorch_lora_weights.safetensors"))
        if not candidates:
            return None
        return max(candidates, key=lambda p: p.stat().st_mtime)

    def _fail(self, run_id: str, msg: str) -> None:
        logger.error(f"[{run_id}] {msg}")
        self._status = "error"
        self._last_error = msg
        self._store.finish_run(run_id, "failed", None, msg)
