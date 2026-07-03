from __future__ import annotations

import random
import subprocess
from pathlib import Path


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
SLIDESHOW_IMAGE_COUNT = 127
SLIDESHOW_SECONDS_PER_IMAGE = 3
SLIDESHOW_SECONDS = SLIDESHOW_IMAGE_COUNT * SLIDESHOW_SECONDS_PER_IMAGE


def choose_background(primary_dir: Path, fallback_dir: Path | None = None) -> Path:
    candidates = _find_images(primary_dir)
    if not candidates and fallback_dir is not None:
        candidates = _find_images(fallback_dir)
    if not candidates:
        raise RuntimeError(
            f"No background images found. Put .jpg/.png/.webp/.bmp files in {primary_dir}."
        )
    return random.choice(candidates)


def choose_backgrounds(
    primary_dir: Path,
    count: int = SLIDESHOW_IMAGE_COUNT,
    fallback_dir: Path | None = None,
) -> list[Path]:
    candidates = _find_images(primary_dir)
    if not candidates and fallback_dir is not None:
        candidates = _find_images(fallback_dir)
    if not candidates:
        raise RuntimeError(
            f"No background images found. Put .jpg/.png/.webp/.bmp files in {primary_dir}."
        )
    if len(candidates) >= count:
        return random.sample(candidates, count)
    return [random.choice(candidates) for _ in range(count)]


def make_mp4(audio_path: Path, image_path: Path, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(image_path),
        "-i",
        str(audio_path),
        "-vf",
        "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "stillimage",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)
    return output_path


def make_slideshow_mp4(
    audio_path: Path,
    image_paths: list[Path],
    output_path: Path,
    duration: int = SLIDESHOW_SECONDS,
) -> Path:
    if not image_paths:
        raise RuntimeError("No images were provided for slideshow.")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    list_path = output_path.with_suffix(".ffconcat")
    seconds_per_image = duration / len(image_paths)
    lines = ["ffconcat version 1.0"]
    for image_path in image_paths:
        escaped = str(image_path.resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {seconds_per_image:.6f}")
    escaped = str(image_paths[-1].resolve()).replace("\\", "/").replace("'", "'\\''")
    lines.append(f"file '{escaped}'")
    list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        "-safe",
        "0",
        "-f",
        "concat",
        "-i",
        str(list_path),
        "-i",
        str(audio_path),
        "-t",
        str(duration),
        "-vf",
        "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuv420p",
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    try:
        subprocess.run(cmd, check=True)
    finally:
        try:
            list_path.unlink()
        except OSError:
            pass
    return output_path


def _find_images(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    return [
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]
