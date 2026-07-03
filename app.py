"""
Local desktop front-end for ACE-Step text-to-music-video generation.

Run:
    python app.py
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import threading
import time
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from loguru import logger

from src import settings as settings_mod
from src.generator import MusicGenerator
from src.poems import choose_poem
from src.preferences import PreferenceStore
from src.trainer_worker import TrainerWorker
from src.video import (
    SLIDESHOW_IMAGE_COUNT,
    SLIDESHOW_SECONDS,
    SLIDESHOW_SECONDS_PER_IMAGE,
    choose_backgrounds,
    make_slideshow_mp4,
)


S = settings_mod.load()
STORE = PreferenceStore(S.db_path)
GEN = MusicGenerator(S)
WORKER = TrainerWorker(S, STORE, GEN)
WORKER.start()


DEFAULT_PROMPT = "melodic electronic pop, bright synth, cinematic, 100 bpm, uplifting"
POEM_DIR = Path("poem")
IMAGE_DIR = Path("image")


class MusicApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ACE-Step Text to MP4")
        self.geometry("860x430")
        self.minsize(760, 360)

        self.current_id: int | None = None
        self.current_audio: Path | None = None
        self.current_video: Path | None = None
        self.busy = False

        self.duration_var = tk.DoubleVar(value=SLIDESHOW_SECONDS)
        self.background_dir_var = tk.StringVar(value=str((Path.cwd() / IMAGE_DIR).resolve()))
        self.status_var = tk.StringVar(value="Ready.")
        self.info_var = tk.StringVar(value="")

        self._build_ui()
        self._refresh_status()
        self.after(3000, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=14)
        root.pack(fill=tk.BOTH, expand=True)

        ttk.Label(root, text="Prompt source").pack(anchor=tk.W)
        self.prompt_text = tk.Text(root, height=7, wrap=tk.WORD)
        self.prompt_text.insert(
            "1.0",
            f"Generate will randomly choose one poem from {POEM_DIR.resolve()} as the prompt.",
        )
        self.prompt_text.configure(state=tk.DISABLED)
        self.prompt_text.pack(fill=tk.BOTH, expand=True, pady=(4, 12))

        top = ttk.Frame(root)
        top.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(top, text="Duration").pack(side=tk.LEFT)
        duration = ttk.Spinbox(
            top,
            from_=SLIDESHOW_SECONDS,
            to=SLIDESHOW_SECONDS,
            increment=5,
            textvariable=self.duration_var,
            width=8,
            state="readonly",
        )
        duration.pack(side=tk.LEFT, padx=(8, 4))
        ttk.Label(top, text="seconds").pack(side=tk.LEFT)

        bg_row = ttk.Frame(root)
        bg_row.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(
            bg_row,
            text=f"Image folder ({SLIDESHOW_IMAGE_COUNT} random images, {SLIDESHOW_SECONDS_PER_IMAGE}s each)",
        ).pack(side=tk.LEFT)
        bg_entry = ttk.Entry(bg_row, textvariable=self.background_dir_var)
        bg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 8))
        ttk.Button(bg_row, text="Choose", command=self.choose_background_folder).pack(side=tk.LEFT)

        buttons = ttk.Frame(root)
        buttons.pack(fill=tk.X, pady=(0, 12))

        self.generate_btn = ttk.Button(buttons, text="Generate", command=self.generate)
        self.ok_btn = ttk.Button(buttons, text="OK", command=lambda: self.rate("ok"))
        self.no_btn = ttk.Button(buttons, text="NO", command=lambda: self.rate("no"))
        self.download_btn = ttk.Button(buttons, text="Download", command=self.download)
        self.update_btn = ttk.Button(buttons, text="Update", command=self.update_model)

        for btn in (
            self.generate_btn,
            self.ok_btn,
            self.no_btn,
            self.download_btn,
            self.update_btn,
        ):
            btn.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(root, textvariable=self.info_var).pack(anchor=tk.W, pady=(0, 8))
        ttk.Label(root, textvariable=self.status_var, justify=tk.LEFT).pack(anchor=tk.W)

    def generate(self) -> None:
        if self.busy:
            return
        duration = float(SLIDESHOW_SECONDS)

        self._set_busy(
            True,
            f"Choosing poem and images, then generating {SLIDESHOW_SECONDS}s mp4...",
        )

        def work() -> None:
            try:
                poem_path, prompt = choose_poem((Path.cwd() / POEM_DIR).resolve())
                audio_path, seed = GEN.generate(prompt, "", duration)
                image_dir = Path(self.background_dir_var.get()).expanduser()
                backgrounds = choose_backgrounds(
                    image_dir,
                    count=SLIDESHOW_IMAGE_COUNT,
                    fallback_dir=S.ace_step_repo / "assets",
                )
                video_path = S.videos_dir / f"video_{uuid.uuid4().hex[:12]}.mp4"
                make_slideshow_mp4(audio_path, backgrounds, video_path, duration=SLIDESHOW_SECONDS)
                gen_id = STORE.record_generation(
                    prompt=prompt,
                    lyrics="",
                    duration=duration,
                    seed=seed,
                    audio_path=audio_path,
                    lora_version=GEN.current_lora,
                )
                self.after(
                    0,
                    lambda: self._generation_done(
                        gen_id,
                        audio_path,
                        video_path,
                        poem_path,
                        backgrounds,
                        seed,
                    ),
                )
            except Exception as exc:
                logger.exception("generation failed")
                self.after(0, lambda: self._fail(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _generation_done(
        self,
        gen_id: int,
        audio_path: Path,
        video_path: Path,
        poem_path: Path,
        backgrounds: list[Path],
        seed: int,
    ) -> None:
        self.current_id = gen_id
        self.current_audio = audio_path
        self.current_video = video_path
        self.info_var.set(
            f"Generated: {video_path.name} | Poem: {poem_path.name} | "
            f"Images: {len(backgrounds)} | "
            f"Seed {seed} | LoRA {GEN.current_lora or 'base'}"
        )
        self._set_busy(False, "Generated mp4.")
        self._refresh_status()
        try:
            os.startfile(video_path)
        except OSError:
            pass

    def rate(self, rating: str) -> None:
        if self.current_id is None:
            messagebox.showinfo("No video", "Generate a video first.")
            return
        STORE.rate(self.current_id, rating)
        target = S.positives_dir if rating == "ok" else S.negatives_dir
        copied = self._copy_into(self.current_id, target)
        self.status_var.set(f"Rated {rating.upper()}. Copy: {copied or 'missing'}")
        self._refresh_status()

    def download(self) -> None:
        if self.current_id is None or self.current_video is None:
            messagebox.showinfo("No video", "Generate a video first.")
            return
        dst = filedialog.asksaveasfilename(
            title="Save mp4",
            initialfile=self.current_video.name,
            defaultextension=".mp4",
            filetypes=[("MP4 video", "*.mp4")],
        )
        if not dst:
            return
        STORE.rate(self.current_id, "download")
        S.favorites_dir.mkdir(parents=True, exist_ok=True)
        favorite = S.favorites_dir / f"{self.current_id:06d}_{self.current_video.name}"
        if not favorite.exists():
            shutil.copy2(self.current_video, favorite)
        shutil.copy2(self.current_video, dst)
        self.status_var.set(f"Downloaded to: {dst}")
        self._refresh_status()

    def update_model(self) -> None:
        message = WORKER.request_update()
        self.status_var.set(message)
        self._refresh_status()

    def choose_background_folder(self) -> None:
        folder = filedialog.askdirectory(
            title="Choose image folder",
            initialdir=self.background_dir_var.get(),
        )
        if not folder:
            return
        self.background_dir_var.set(folder)
        self._refresh_status()

    def _copy_into(self, gen_id: int, target_dir: Path) -> Path | None:
        with sqlite3.connect(S.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM generations WHERE id = ?", (gen_id,)).fetchone()
        if not row:
            return None
        src = Path(row["audio_path"])
        if not src.exists():
            return None
        target_dir.mkdir(parents=True, exist_ok=True)
        dst = target_dir / f"{gen_id:06d}_{src.name}"
        if not dst.exists():
            shutil.copy2(src, dst)
        return dst

    def _refresh_status(self) -> None:
        counts = STORE.counts()
        unused = len(STORE.unused_positives())
        last = STORE.last_run()
        lines = [
            f"Ratings  OK: {counts['ok']} | NO: {counts['no']} | Download: {counts['download']}",
            f"Unused OK for update: {unused}",
            f"Poem folder: {(Path.cwd() / POEM_DIR).resolve()}",
            f"Image folder: {self.background_dir_var.get()}",
            f"Video recipe: {SLIDESHOW_IMAGE_COUNT} random images x {SLIDESHOW_SECONDS_PER_IMAGE}s = {SLIDESHOW_SECONDS}s",
            f"Active LoRA: {GEN.current_lora or 'none (base model)'}",
            f"Trainer: {WORKER.status}" + (f" | {WORKER.last_error}" if WORKER.status == "error" else ""),
        ]
        if last:
            finished = last["finished_at"]
            when = time.strftime("%H:%M:%S", time.localtime(finished)) if finished else "running"
            lines.append(f"Last update: {last['run_id']} | {last['status']} @ {when}")
        self.status_var.set("\n".join(lines))

    def _set_busy(self, busy: bool, message: str) -> None:
        self.busy = busy
        self.status_var.set(message)
        self.generate_btn.configure(state=tk.DISABLED if busy else tk.NORMAL)

    def _fail(self, message: str) -> None:
        self._set_busy(False, "Failed.")
        messagebox.showerror("Error", message)
        self._refresh_status()

    def _tick(self) -> None:
        if not self.busy:
            self._refresh_status()
        self.after(3000, self._tick)

    def _on_close(self) -> None:
        WORKER.stop()
        self.destroy()


if __name__ == "__main__":
    (Path.cwd() / IMAGE_DIR).mkdir(parents=True, exist_ok=True)
    S.videos_dir.mkdir(parents=True, exist_ok=True)
    MusicApp().mainloop()
