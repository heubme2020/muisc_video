from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parent.parent
POEM_DIR = ROOT / "poem"
SOURCE_DIR = POEM_DIR / "chinese-poetry"
ARCHIVE_DIR = POEM_DIR / "_source_chinese-poetry"

INCLUDE_DIRS = {
    "五代诗词",
    "元曲",
    "全唐诗",
    "四书五经",
    "宋词",
    "幽梦影",
    "御定全唐詩",
    "曹操诗集",
    "楚辞",
    "水墨唐诗",
    "纳兰性德",
    "蒙学",
    "论语",
    "诗经",
}


def safe_name(text: str) -> str:
    text = re.sub(r'[<>:"/\\\\|?*\x00-\x1f]', "_", text)
    text = re.sub(r"\s+", "_", text.strip())
    return text[:80] or "未题"


def next_index() -> int:
    max_index = 0
    for path in POEM_DIR.glob("*.txt"):
        match = re.match(r"^(\d+)_", path.name)
        if match:
            max_index = max(max_index, int(match.group(1)))
    return max_index + 1


def iter_json_files() -> Iterable[Path]:
    for top in INCLUDE_DIRS:
        base = SOURCE_DIR / top
        if base.exists():
            yield from base.rglob("*.json")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def as_lines(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        lines: list[str] = []
        for item in value:
            lines.extend(as_lines(item))
        return lines
    if isinstance(value, dict):
        return extract_lines(value)
    return [str(value).strip()] if str(value).strip() else []


def extract_lines(row: dict[str, Any]) -> list[str]:
    for key in ("paragraphs", "paragraph", "content", "chapter", "chapters", "sections"):
        lines = as_lines(row.get(key))
        if lines:
            return lines
    return []


def extract_title(row: dict[str, Any], source_file: Path) -> str:
    for key in ("title", "rhythmic", "chapter", "name"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return source_file.stem


def extract_author(row: dict[str, Any]) -> str:
    value = row.get("author") or row.get("poet") or row.get("writer")
    return str(value).strip() if value else "佚名"


def extract_dynasty(row: dict[str, Any], source_file: Path) -> str:
    value = row.get("dynasty")
    if value:
        return str(value).strip()
    rel = source_file.relative_to(SOURCE_DIR)
    top = rel.parts[0] if rel.parts else ""
    if top in {"全唐诗", "御定全唐詩", "水墨唐诗"}:
        return "唐"
    if top == "宋词":
        return "宋"
    if top == "元曲":
        return "元"
    if top == "五代诗词":
        return "五代"
    if top == "曹操诗集":
        return "东汉"
    return top or "未知"


def normalize_items(data: Any, source_file: Path) -> Iterable[dict[str, Any]]:
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                yield item
    elif isinstance(data, dict):
        # Many classical texts are dicts whose values are chapters/sections.
        if extract_lines(data):
            yield data
        else:
            for key, value in data.items():
                if isinstance(value, dict):
                    row = {"title": str(key), **value}
                    yield row
                elif isinstance(value, list):
                    for index, item in enumerate(value, start=1):
                        if isinstance(item, dict):
                            row = {"title": str(item.get("title") or key), **item}
                            yield row
                        else:
                            yield {"title": f"{key}_{index}", "paragraphs": as_lines(item)}


def poem_identity(title: str, author: str, lines: list[str]) -> tuple[str, str, str]:
    return title, author, "\n".join(lines)


def main() -> None:
    if not SOURCE_DIR.exists():
        raise RuntimeError(f"Source folder not found: {SOURCE_DIR}")

    POEM_DIR.mkdir(parents=True, exist_ok=True)
    index = next_index()
    written = 0
    skipped = 0
    seen: set[tuple[str, str, str]] = set()

    for json_file in sorted(iter_json_files()):
        try:
            data = load_json(json_file)
        except Exception as exc:
            skipped += 1
            print(f"skip unreadable {json_file}: {exc}")
            continue
        for row in normalize_items(data, json_file):
            title = extract_title(row, json_file)
            author = extract_author(row)
            dynasty = extract_dynasty(row, json_file)
            lines = extract_lines(row)
            lines = [line for line in lines if line]
            if not lines:
                skipped += 1
                continue
            ident = poem_identity(title, author, lines)
            if ident in seen:
                skipped += 1
                continue
            seen.add(ident)
            body = "\n".join(
                [
                    f"标题：{title}",
                    f"作者：{author}",
                    f"朝代：{dynasty}",
                    f"来源：chinese-poetry/{json_file.relative_to(SOURCE_DIR).as_posix()}",
                    "",
                    *lines,
                    "",
                ]
            )
            filename = f"{index:06d}_{safe_name(title)}_{safe_name(author)}.txt"
            (POEM_DIR / filename).write_text(body, encoding="utf-8")
            index += 1
            written += 1

    if ARCHIVE_DIR.exists():
        suffix = 1
        while (POEM_DIR / f"_source_chinese-poetry_{suffix}").exists():
            suffix += 1
        archive = POEM_DIR / f"_source_chinese-poetry_{suffix}"
    else:
        archive = ARCHIVE_DIR
    shutil.move(str(SOURCE_DIR), str(archive))
    print(f"Wrote {written} txt files to {POEM_DIR}")
    print(f"Skipped {skipped} entries")
    print(f"Moved source folder to {archive}")


if __name__ == "__main__":
    main()
