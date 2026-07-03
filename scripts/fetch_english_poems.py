from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "poem"
TARGET = 127
START_INDEX = 128



def api_get(url: str):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 poetry corpus builder"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def safe_filename(text: str) -> str:
    text = re.sub(r'[<>:"/\\\\|?*]', "_", text)
    text = re.sub(r"\s+", "_", text.strip())
    return text[:80] or "poem"


def get_poems() -> list[dict]:
    rows = api_get(f"https://poetrydb.org/random/{TARGET}/author,title,lines")
    if not isinstance(rows, list):
        return []
    poems: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        title = row.get("title", "").strip()
        author = row.get("author", "").strip()
        lines = [line.rstrip() for line in row.get("lines", [])]
        if not title or not author or not lines:
            continue
        key = (author.lower(), title.lower())
        if key in seen:
            continue
        seen.add(key)
        poems.append({"title": title, "author": author, "lines": lines})
    return poems


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    poems = get_poems()
    if len(poems) < TARGET:
        raise RuntimeError(f"Only fetched {len(poems)} poems; need {TARGET}.")
    for offset, poem in enumerate(poems[:TARGET]):
        index = START_INDEX + offset
        title = poem["title"]
        author = poem["author"]
        body = "\n".join(
            [
                f"Title: {title}",
                f"Author: {author}",
                "Language: English",
                "Source: PoetryDB public-domain poetry API",
                "",
                *poem["lines"],
                "",
            ]
        )
        filename = f"{index:03d}_{safe_filename(title)}_{safe_filename(author)}.txt"
        (OUT / filename).write_text(body, encoding="utf-8")
    print(f"Wrote {TARGET} English poems to {OUT}")


if __name__ == "__main__":
    main()
