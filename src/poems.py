from __future__ import annotations

import random
from pathlib import Path


def choose_poem(poem_dir: Path, max_chars: int = 1200) -> tuple[Path, str]:
    poems = list(poem_dir.glob("*.txt"))
    if not poems:
        raise RuntimeError(f"No poem txt files found in {poem_dir}.")
    path = random.choice(poems)
    text = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        raise RuntimeError(f"Selected poem is empty: {path}")
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n..."
    return path, text
