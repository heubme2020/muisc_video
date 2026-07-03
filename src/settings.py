from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import yaml


ROOT = Path(__file__).resolve().parent.parent


def _resolve_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve()


@dataclass
class GenCfg:
    infer_step: int
    guidance_scale: float
    audio_duration: float
    dtype: str
    torch_compile: bool
    cpu_offload: bool


@dataclass
class TrainCfg:
    trigger_positive_count: int
    max_steps_per_run: int
    learning_rate: float
    repeat_count: int
    lora_config: str
    lora_weight: float


@dataclass
class Settings:
    ace_step_repo: Path
    checkpoint_dir: Path | None
    generation: GenCfg
    training: TrainCfg

    # Derived paths
    favorites_dir: Path
    positives_dir: Path
    negatives_dir: Path
    outputs_dir: Path
    videos_dir: Path
    backgrounds_dir: Path
    lora_dir: Path
    datasets_dir: Path
    db_path: Path


def load(config_path: Path = ROOT / "config.yaml") -> Settings:
    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    ckpt = raw.get("checkpoint_dir")
    return Settings(
        ace_step_repo=_resolve_path(raw["ace_step_repo"]),
        checkpoint_dir=_resolve_path(ckpt) if ckpt else None,
        generation=GenCfg(**raw["generation"]),
        training=TrainCfg(**raw["training"]),
        favorites_dir=ROOT / "data" / "favorites",
        positives_dir=ROOT / "data" / "positives",
        negatives_dir=ROOT / "data" / "negatives",
        outputs_dir=ROOT / "data" / "outputs",
        videos_dir=ROOT / "data" / "videos",
        backgrounds_dir=ROOT / "backgrounds",
        lora_dir=ROOT / "checkpoints" / "lora",
        datasets_dir=ROOT / "datasets",
        db_path=ROOT / "data" / "preferences.db",
    )
