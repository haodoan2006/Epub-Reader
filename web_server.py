import base64
import hashlib
import hmac
import json
import os
import secrets
import socket
import sys
import threading
from functools import wraps
from bottle import Bottle, HTTPResponse, redirect, request, response, static_file

from epub_reader import EpubBook
from storage import (
    BOOKS_DIR,
    DATA_DIR,
    get_book_progress,
    load_state,
    save_state,
    update_recent,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(BASE_DIR, "ui")
AUTH_FILE = os.path.join(DATA_DIR, "auth.json")
SESSION_COOKIE = "epub_session"
DEFAULT_PORT = int(os.environ.get("PORT", 8765))

app = Bottle()
_books_lock = threading.Lock()
_books_cache: dict[str, EpubBook] = {}


def _load_auth() -> dict | None:
    env_pin = os.environ.get("EPUB_PIN", "").strip()
    if env_pin:
        secret = os.environ.get("EPUB_SECRET") or hashlib.sha256(("epub:" + env_pin).encode("utf-8")).hexdigest()
        return {"env_pin": env_pin, "secret": secret}
    if not os.path.exists(AUTH_FILE):
        return None
    try:
        with open(AUTH_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def set_pin(pin: str):
    os.makedirs(DATA_DIR, exist_ok=True)
    salt = secrets.token_hex(16)
    secret = secrets.token_hex(32)
    pin_hash = hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()
    with open(AUTH_FILE, "w", encoding="utf-8") as f:
        json.dump({"salt": salt, "pin_hash": pin_hash, "secret": secret}, f, indent=2)


def _verify_pin(pin: str, auth: dict) -> bool:
    if "env_pin" in auth:
        return hmac.compare_digest(pin, auth["env_pin"])
    expected = auth.get("pin_hash", "")
    salt = auth.get("salt", "")
    actual = hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()
    return hmac.compare_digest(actual, expected)


def _make_token(auth: dict) -> str:
    msg = b"epub-reader-auth"
    return hmac.new(auth["secret"].encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _is_authenticated() -> bool:
    auth = _load_auth()
    if not auth:
        return True
    token = request.get_cookie(SESSION_COOKIE) or ""
    return hmac.compare_digest(token, _make_token(auth))


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not _is_authenticated():
            if request.path.startswith("/api/"):
                return json_resp({"ok": False, "error": "Unauthorized"}, status=401)
            redirect("/login")
        return fn(*args, **kwargs)
    return wrapper


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def get_or_open_book(file_path: str) -> EpubBook:
    norm = os.path.abspath(file_path)
    with _books_lock:
        if norm in _books_cache:
            return _books_cache[norm]
        book = EpubBook(norm)
        _books_cache[norm] = book
        return book


def json_resp(data: dict, status: int = 200):
    response.content_type = "application/json; charset=utf-8"
    response.status = status
    return json.dumps(data, ensure_ascii=False)


@app.route("/login", method=["GET", "POST"])
def login():
    error_html = ""
    if request.method == "POST":
        pin = (request.forms.get("pin") or "").strip()
        auth = _load_auth()
        if not auth or _verify_pin(pin, auth):
            if auth:
                response.set_cookie(
                    SESSION_COOKIE,
                    _make_token(auth),
                    path="/",
                    max_age=30 * 24 * 3600,
                    httponly=True,
                    samesite="Lax",
                )
            redirect("/")
        error_html = '<p class="err">Mã PIN không đúng, vui lòng thử lại.</p>'

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Đăng nhập - EPUB Reader</title>
  <style>
    body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center;
           background:#f4ecd8; color:#3b2e1e; font-family:'Segoe UI',sans-serif; padding:20px; }}
    .card {{ width:100%; max-width:360px; background:#fbf5e6; border:1px solid #dcccb0;
             border-radius:14px; padding:28px 24px; box-shadow:0 8px 24px rgba(0,0,0,0.08); }}
    h1 {{ margin:0 0 8px; font-size:20px; text-align:center; }}
    p.sub {{ margin:0 0 20px; font-size:13px; color:#7a6850; text-align:center; }}
    input {{ width:100%; box-sizing:border-box; padding:12px; font-size:16px; border-radius:8px;
             border:1px solid #dcccb0; background:#fff; margin-bottom:14px; text-align:center; }}
    button {{ width:100%; padding:12px; font-size:15px; font-weight:600; border:none;
              border-radius:8px; background:#8b5a2b; color:#fff; cursor:pointer; }}
    .err {{ color:#b42318; font-size:13px; text-align:center; margin:0 0 12px; }}
  </style>
</head>
<body>
  <form class="card" method="POST" action="/login">
    <h1>📖 EPUB Reader</h1>
    <p class="sub">Nhập mã PIN để truy cập từ xa</p>
    {error_html}
    <input type="password" name="pin" placeholder="Nhập mã PIN..." autofocus required />
    <button type="submit">Mở khóa</button>
  </form>
</body>
</html>"""


@app.route("/logout")
def logout():
    response.delete_cookie(SESSION_COOKIE, path="/")
    redirect("/login")


@app.route("/manifest.json")
def pwa_manifest():
    return static_file("manifest.json", root=UI_DIR)


@app.route("/sw.js")
def pwa_sw():
    return static_file("sw.js", root=UI_DIR)


@app.route("/icon-192.png")
def pwa_icon_192():
    return static_file("icon-192.png", root=UI_DIR)


@app.route("/icon-512.png")
def pwa_icon_512():
    return static_file("icon-512.png", root=UI_DIR)


@app.route("/")
@require_auth
def index():
    return static_file("index.html", root=UI_DIR)


def _ensure_books_indexed(state: dict) -> list:
    recent = list(state.get("recent", []))
    known = {os.path.abspath(r.get("path", "")) for r in recent if r.get("path")}
    if os.path.isdir(BOOKS_DIR):
        for fname in sorted(os.listdir(BOOKS_DIR)):
            if not fname.lower().endswith(".epub"):
                continue
            fpath = os.path.abspath(os.path.join(BOOKS_DIR, fname))
            if fpath not in known:
                try:
                    b = get_or_open_book(fpath)
                    recent = update_recent(
                        path=b.file_path,
                        title=b.title,
                        author=b.author,
                        total_chapters=len(b.chapters),
                    )
                    known.add(fpath)
                except Exception:
                    pass
    return recent


@app.route("/api/state", method="GET")
@require_auth
def api_state():
    state = load_state()
    recent = _ensure_books_indexed(state)
    ip = get_lan_ip()
    return json_resp({
        "settings": state["settings"],
        "recent": recent,
        "lanUrl": f"http://{ip}:{DEFAULT_PORT}",
    })


@app.route("/api/open", method="POST")
@require_auth
def api_open():
    try:
        body = request.json or {}
        file_path = body.get("path", "")
        book = get_or_open_book(file_path)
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
        return json_resp({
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
        })
    except Exception as e:
        return json_resp({"ok": False, "error": str(e)}, status=400)


@app.route("/api/upload", method="POST")
@require_auth
def api_upload():
    try:
        body = request.json or {}
        filename = os.path.basename(body.get("filename") or "uploaded.epub")
        b64_data = body.get("b64", "")
        drop_dir = os.path.join(DATA_DIR, "dropped")
        os.makedirs(drop_dir, exist_ok=True)
        target_path = os.path.join(drop_dir, filename)
        with open(target_path, "wb") as f:
            f.write(base64.b64decode(b64_data))
        book = get_or_open_book(target_path)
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
        return json_resp({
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
        })
    except Exception as e:
        return json_resp({"ok": False, "error": str(e)}, status=400)


@app.route("/api/chapter/<index:int>", method="GET")
@require_auth
def api_chapter(index: int):
    file_path = request.query.get("path", "")
    if not file_path:
        return json_resp({"ok": False, "error": "Thiếu đường dẫn sách."}, status=400)
    try:
        book = get_or_open_book(file_path)
        data = book.get_chapter(int(index))
        return json_resp({"ok": True, "chapter": data})
    except Exception as e:
        return json_resp({"ok": False, "error": str(e)}, status=400)


@app.route("/api/progress", method="POST")
@require_auth
def api_progress():
    body = request.json or {}
    path = body.get("path", "")
    if not path:
        return json_resp({"ok": False})
    try:
        book = get_or_open_book(path)
        update_recent(
            path=book.file_path,
            title=book.title,
            author=book.author,
            total_chapters=len(book.chapters),
            last_chapter=int(body.get("chapterIndex", 0)),
            scroll_ratio=float(body.get("scrollRatio", 0.0)),
            page_index=int(body.get("pageIndex", 0)),
        )
        return json_resp({"ok": True})
    except Exception:
        return json_resp({"ok": False})


@app.route("/api/settings", method="POST")
@require_auth
def api_settings():
    body = request.json or {}
    state = load_state()
    state["settings"].update(body)
    save_state(state)
    return json_resp(state["settings"])


@app.route("/api/recent/remove", method="POST")
@require_auth
def api_remove_recent():
    body = request.json or {}
    path = body.get("path", "")
    state = load_state()
    norm = os.path.abspath(path)
    state["recent"] = [
        r for r in state["recent"] if os.path.abspath(r.get("path", "")) != norm
    ]
    save_state(state)
    return json_resp(state["recent"])


@app.route("/<filepath:path>")
@require_auth
def serve_static(filepath: str):
    return static_file(filepath, root=UI_DIR)


def start_server_background(port: int = DEFAULT_PORT):
    t = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=port, quiet=True, reloader=False),
        daemon=True,
    )
    t.start()
    return f"http://{get_lan_ip()}:{port}"


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--set-pin":
        new_pin = sys.argv[2] if len(sys.argv) >= 3 else input("Nhap ma PIN moi: ").strip()
        if not new_pin:
            print("PIN khong duoc de trong.")
            sys.exit(1)
        set_pin(new_pin)
        print("Da luu ma PIN thanh cong!")
        sys.exit(0)

    ip = get_lan_ip()
    print("=" * 54)
    print("  EPUB Reader Web Server dang chay!")
    print(f"  Mo tren may tinh : http://127.0.0.1:{DEFAULT_PORT}")
    print(f"  Mo tren dien thoai: http://{ip}:{DEFAULT_PORT}")
    print("  (Dam bao dien thoai va may tinh chung mang Wi-Fi)")
    print("=" * 54)
    app.run(host="0.0.0.0", port=DEFAULT_PORT, quiet=False)
