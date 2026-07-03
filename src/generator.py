from __future__ import annotations
import random
import threading
import uuid
from pathlib import Path
from typing import Optional

from loguru import logger

from .settings import Settings


class MusicGenerator:
    """Thin wrapper around ACE-Step's pipeline with LoRA hot-swap support.

    Loading the base model takes ~30s and ~10GB VRAM, so we lazy-load on the
    first generation and keep the pipeline alive.
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._pipeline = None
        self._lock = threading.Lock()          # serialize generation calls
        self._current_lora: str | None = None  # basename of loaded adapter dir

    # ------------------------------------------------------------------ init
    def _ensure_loaded(self) -> None:
        if self._pipeline is not None:
            return
        # Import lazily so `python -m src.preferences` etc. don't drag torch in.
        try:
            from acestep.pipeline_ace_step import ACEStepPipeline
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "ACE-Step is not installed. Run setup_ace_step.ps1 or clone "
                "https://github.com/ace-step/ACE-Step.git into vendor/ACE-Step, "
                "then run: pip install -e vendor/ACE-Step"
            ) from exc

        gen = self._settings.generation
        logger.info("Loading ACE-Step base pipeline (this can take ~30s the first time)...")
        pipeline = ACEStepPipeline(
            checkpoint_dir=str(self._settings.checkpoint_dir) if self._settings.checkpoint_dir else None,
            dtype=gen.dtype,
            torch_compile=gen.torch_compile,
            cpu_offload=gen.cpu_offload,
        )
        pipeline.load_checkpoint(pipeline.checkpoint_dir)
        pipeline.loaded = True
        self._pipeline = pipeline
        logger.info("Pipeline ready.")

    # ------------------------------------------------------------------ LoRA
    def set_active_lora(self, adapter_dir: Path | None) -> None:
        """Swap in a new LoRA adapter directory (must contain pytorch_lora_weights.safetensors)."""
        self._ensure_loaded()
        if adapter_dir is None:
            self._pipeline.load_lora("none", 1.0)
            self._current_lora = None
            logger.info("Cleared LoRA adapter.")
            return
        weight = self._settings.training.lora_weight
        self._pipeline.load_lora(str(adapter_dir), weight)
        self._current_lora = adapter_dir.name
        logger.info(f"Loaded LoRA {adapter_dir.name} @ weight={weight}")

    @property
    def current_lora(self) -> str | None:
        return self._current_lora

    # ------------------------------------------------------------------ generate
    def generate(
        self,
        prompt: str,
        lyrics: str = "",
        duration: Optional[float] = None,
        seed: Optional[int] = None,
    ) -> tuple[Path, int]:
        """Generate an mp3 and return (path, seed_used)."""
        self._ensure_loaded()
        gen = self._settings.generation
        seed = seed if seed is not None else random.randint(0, 2**31 - 1)
        dur = duration if duration is not None else gen.audio_duration

        out_path = self._settings.outputs_dir / f"gen_{uuid.uuid4().hex[:12]}.mp3"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        with self._lock:
            result = self._pipeline(
                format="mp3",
                audio_duration=dur,
                prompt=prompt,
                lyrics=lyrics or "",
                infer_step=gen.infer_step,
                guidance_scale=gen.guidance_scale,
                manual_seeds=[seed],
                save_path=str(out_path),
                # keep whatever LoRA is currently loaded (don't override per-call)
                lora_name_or_path=str(self._settings.lora_dir / self._current_lora) if self._current_lora else "none",
                lora_weight=self._settings.training.lora_weight,
            )
        if isinstance(result, list) and result:
            generated = Path(result[0])
            if generated.exists():
                out_path = generated
        return out_path, seed
