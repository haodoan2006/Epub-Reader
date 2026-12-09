import json
import os
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("EPUB_DATA_DIR") or os.path.join(BASE_DIR, "data")
BOOKS_DIR = os.path.join(BASE_DIR, "books")
STATE_FILE = os.path.join(DATA_DIR, "state.json")

DEFAULT_SETTINGS = {
    "theme": "sepia",         # light | sepia | dark
    "fontFamily": "'Palatino Linotype', 'Book Antiqua', Palatino, serif",
    "fontSize": 20,           # px
    "lineHeight": 1.8,
    "maxWidth": 780,          # px
    "readingMode": "scroll",  # scroll | paginated
    "columns": 1,             # 1 | 2 (for paginated)
}


def load_state() -> dict:
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(STATE_FILE):
        return {"settings": dict(DEFAULT_SETTINGS), "recent": []}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        settings = dict(DEFAULT_SETTINGS)
        settings.update(data.get("settings", {}))
        if settings.get("fontFamily", "").startswith("Georgia"):
            settings["fontFamily"] = DEFAULT_SETTINGS["fontFamily"]
        return {
            "settings": settings,
            "recent": data.get("recent", []),
        }
    except Exception:
        return {"settings": dict(DEFAULT_SETTINGS), "recent": []}


def save_state(state: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def update_recent(
    path: str,
    title: str,
    author: str,
    total_chapters: int,
    last_chapter: int = 0,
    scroll_ratio: float = 0.0,
    page_index: int = 0,
):
    state = load_state()
    norm_path = os.path.abspath(path)
    recent = [r for r in state["recent"] if os.path.abspath(r.get("path", "")) != norm_path]
    entry = {
        "path": norm_path,
        "title": title,
        "author": author,
        "totalChapters": total_chapters,
        "lastChapter": last_chapter,
        "scrollRatio": scroll_ratio,
        "pageIndex": page_index,
        "updatedAt": int(time.time()),
    }
    recent.insert(0, entry)
    state["recent"] = recent[:20]
    save_state(state)
    return state["recent"]


def get_book_progress(path: str) -> dict:
    state = load_state()
    norm_path = os.path.abspath(path)
    for r in state["recent"]:
        if os.path.abspath(r.get("path", "")) == norm_path:
            return r
    return {"lastChapter": 0, "scrollRatio": 0.0, "pageIndex": 0}
