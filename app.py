import base64
import os
import sys
import webview

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from epub_reader import EpubBook
from storage import (
    DATA_DIR,
    get_book_progress,
    load_state,
    save_state,
    update_recent,
)
from web_server import start_server_background

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_INDEX = os.path.join(BASE_DIR, "ui", "index.html")


class ReaderApi:
    def __init__(self, initial_file: str | None = None, lan_url: str = ""):
        self.window = None
        self.current_book: EpubBook | None = None
        self.initial_file = initial_file
        self.lan_url = lan_url

    def set_window(self, window):
        self.window = window

    def get_initial_state(self):
        state = load_state()
        return {
            "settings": state["settings"],
            "recent": state["recent"],
            "initialFile": self.initial_file,
            "lanUrl": self.lan_url,
        }

    def open_file_dialog(self):
        if not self.window:
            return None
        dialog_type = getattr(webview, "FileDialog", None)
        open_mode = dialog_type.OPEN if dialog_type else webview.OPEN_DIALOG
        result = self.window.create_file_dialog(
            open_mode,
            allow_multiple=False,
            file_types=("EPUB Files (*.epub)", "All files (*.*)"),
        )
        if not result:
            return None
        file_path = result[0]
        return self.open_book(file_path)

    def open_book(self, file_path: str):
        try:
            if self.current_book:
                self.current_book.close()
                self.current_book = None

            book = EpubBook(file_path)
            self.current_book = book
            progress = get_book_progress(book.file_path)
            last_ch = min(
                max(0, int(progress.get("lastChapter", 0))),
                max(0, len(book.chapters) - 1),
            )
            recent = update_recent(
                path=book.file_path,
                title=book.title,
                author=book.author,
                total_chapters=len(book.chapters),
                last_chapter=last_ch,
                scroll_ratio=float(progress.get("scrollRatio", 0.0)),
                page_index=int(progress.get("pageIndex", 0)),
            )

            if self.window:
                self.window.set_title(f"{book.title} - EPUB Reader")

            return {
                "ok": True,
                "book": {
                    "path": book.file_path,
                    "title": book.title,
                    "author": book.author,
                    "cover": book.cover_data_url,
                    "totalChapters": len(book.chapters),
                    "chapters": [{"index": c.index, "title": c.title} for c in book.chapters],
                },
                "progress": {
                    "lastChapter": last_ch,
                    "scrollRatio": float(progress.get("scrollRatio", 0.0)),
                    "pageIndex": int(progress.get("pageIndex", 0)),
                },
                "recent": recent,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_book_from_base64(self, filename: str, b64_data: str):
        try:
            drop_dir = os.path.join(DATA_DIR, "dropped")
            os.makedirs(drop_dir, exist_ok=True)
            safe_name = os.path.basename(filename) or "dropped.epub"
            target_path = os.path.join(drop_dir, safe_name)
            raw = base64.b64decode(b64_data)
            with open(target_path, "wb") as f:
                f.write(raw)
            return self.open_book(target_path)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_chapter(self, index: int):
        if not self.current_book:
            return {"ok": False, "error": "Chưa mở truyện nào."}
        try:
            data = self.current_book.get_chapter(int(index))
            return {"ok": True, "chapter": data}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def save_progress(self, path: str, chapter_index: int, scroll_ratio: float, page_index: int):
        if not self.current_book:
            return
        update_recent(
            path=path,
            title=self.current_book.title,
            author=self.current_book.author,
            total_chapters=len(self.current_book.chapters),
            last_chapter=int(chapter_index),
            scroll_ratio=float(scroll_ratio),
            page_index=int(page_index),
        )

    def save_settings(self, settings: dict):
        state = load_state()
        state["settings"].update(settings)
        save_state(state)
        return state["settings"]

    def remove_recent(self, path: str):
        state = load_state()
        norm = os.path.abspath(path)
        state["recent"] = [
            r for r in state["recent"] if os.path.abspath(r.get("path", "")) != norm
        ]
        save_state(state)
        return state["recent"]

    def toggle_fullscreen(self):
        if self.window:
            self.window.toggle_fullscreen()


def main():
    initial_file = None
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        initial_file = os.path.abspath(sys.argv[1])

    lan_url = start_server_background()
    api = ReaderApi(initial_file=initial_file, lan_url=lan_url)
    window = webview.create_window(
        title="EPUB Reader",
        url=UI_INDEX,
        js_api=api,
        width=1180,
        height=820,
        min_size=(760, 560),
    )
    api.set_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
