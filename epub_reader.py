import base64
import html as html_lib
import mimetypes
import os
import posixpath
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from typing import Optional


@dataclass
class ChapterInfo:
    index: int
    title: str
    href: str  # path inside zip


class EpubBook:
    """Lightweight, fast EPUB2/EPUB3 reader backed by zipfile."""

    def __init__(self, file_path: str):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Không tìm thấy file: {file_path}")
        self.file_path = os.path.abspath(file_path)
        self.zf = zipfile.ZipFile(self.file_path, "r")
        self.title = os.path.splitext(os.path.basename(file_path))[0]
        self.author = "Không rõ tác giả"
        self.cover_data_url: Optional[str] = None
        self.chapters: list[ChapterInfo] = []
        self._opf_dir = ""
        self._manifest: dict[str, tuple[str, str]] = {}  # id -> (zip_path, media_type)
        self._parse()

    def close(self):
        try:
            self.zf.close()
        except Exception:
            pass

    def _read_text(self, zip_path: str) -> str:
        with self.zf.open(zip_path) as f:
            return f.read().decode("utf-8", errors="replace")

    def _parse(self):
        # 1. Locate OPF via META-INF/container.xml
        container_xml = self._read_text("META-INF/container.xml")
        c_root = ET.fromstring(container_xml)
        opf_path = None
        for elem in c_root.iter():
            if elem.tag.endswith("rootfile") and "full-path" in elem.attrib:
                opf_path = elem.attrib["full-path"]
                break
        if not opf_path:
            raise ValueError("File EPUB không hợp lệ (thiếu rootfile trong container.xml).")

        self._opf_dir = posixpath.dirname(opf_path)
        opf_xml = self._read_text(opf_path)
        opf_root = ET.fromstring(opf_xml)

        # 2. Metadata
        cover_id = None
        for elem in opf_root.iter():
            tag = elem.tag.split("}")[-1].lower()
            if tag == "title" and elem.text and elem.text.strip():
                self.title = unicodedata.normalize("NFC", elem.text.strip())
            elif tag == "creator" and elem.text and elem.text.strip():
                self.author = unicodedata.normalize("NFC", elem.text.strip())
            elif tag == "meta" and elem.attrib.get("name") == "cover":
                cover_id = elem.attrib.get("content")

        # 3. Manifest
        ncx_path = None
        nav_path = None
        for elem in opf_root.iter():
            if elem.tag.split("}")[-1].lower() == "item":
                item_id = elem.attrib.get("id", "")
                href = urllib.parse.unquote(elem.attrib.get("href", ""))
                media_type = elem.attrib.get("media-type", "")
                props = elem.attrib.get("properties", "")
                full_href = posixpath.normpath(posixpath.join(self._opf_dir, href)) if self._opf_dir else href
                self._manifest[item_id] = (full_href, media_type)
                if media_type == "application/x-dtbncx+xml":
                    ncx_path = full_href
                if "nav" in props.split():
                    nav_path = full_href
                if not cover_id and "cover-image" in props.split():
                    cover_id = item_id

        if cover_id and cover_id in self._manifest:
            c_path, c_mime = self._manifest[cover_id]
            try:
                raw = self.zf.read(c_path)
                b64 = base64.b64encode(raw).decode("ascii")
                mime = c_mime or "image/jpeg"
                self.cover_data_url = f"data:{mime};base64,{b64}"
            except Exception:
                pass

        # 4. TOC title mapping (NCX or NAV)
        toc_titles: dict[str, str] = {}
        if ncx_path:
            try:
                ncx_dir = posixpath.dirname(ncx_path)
                ncx_root = ET.fromstring(self._read_text(ncx_path))
                for np in ncx_root.iter():
                    if np.tag.split("}")[-1] == "navPoint":
                        label = ""
                        src = ""
                        for child in np:
                            ctag = child.tag.split("}")[-1]
                            if ctag == "navLabel":
                                for t in child.iter():
                                    if t.tag.split("}")[-1] == "text" and t.text:
                                        label = t.text.strip()
                                        break
                            elif ctag == "content":
                                src = urllib.parse.unquote(child.attrib.get("src", ""))
                        if src and label:
                            src_no_frag = src.split("#")[0]
                            norm = posixpath.normpath(posixpath.join(ncx_dir, src_no_frag)) if ncx_dir else src_no_frag
                            toc_titles.setdefault(norm, label)
            except Exception:
                pass
        elif nav_path:
            try:
                nav_dir = posixpath.dirname(nav_path)
                nav_html = self._read_text(nav_path)
                for href, text in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', nav_html, re.S | re.I):
                    src_no_frag = urllib.parse.unquote(href).split("#")[0]
                    norm = posixpath.normpath(posixpath.join(nav_dir, src_no_frag)) if nav_dir else src_no_frag
                    clean = html_lib.unescape(re.sub(r"<[^>]+>", "", text)).strip()
                    if norm and clean:
                        toc_titles.setdefault(norm, clean)
            except Exception:
                pass

        # 5. Spine order
        spine_ids = []
        for elem in opf_root.iter():
            if elem.tag.split("}")[-1].lower() == "itemref":
                idref = elem.attrib.get("idref")
                if idref and idref in self._manifest:
                    spine_ids.append(idref)

        for idx, idref in enumerate(spine_ids):
            zip_path, _ = self._manifest[idref]
            title = unicodedata.normalize("NFC", toc_titles.get(zip_path) or f"Phần {idx + 1}")
            self.chapters.append(ChapterInfo(index=idx, title=title, href=zip_path))

    def get_chapter(self, index: int) -> dict:
        if index < 0 or index >= len(self.chapters):
            raise IndexError("Chương không tồn tại.")
        ch = self.chapters[index]
        raw_html = self._read_text(ch.href)
        ch_dir = posixpath.dirname(ch.href)

        # Extract title from <h1>/<h2>/<title> if TOC had generic name
        title = ch.title
        if title.startswith("Phần "):
            m = re.search(r"<h[12][^>]*>(.*?)</h[12]>", raw_html, re.S | re.I)
            if m:
                extracted = html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
                if extracted:
                    title = extracted

        # Extract <body>...</body> and normalize Vietnamese Unicode to NFC
        body_m = re.search(r"<body[^>]*>(.*?)</body>", raw_html, re.S | re.I)
        body_html = body_m.group(1) if body_m else raw_html
        body_html = unicodedata.normalize("NFC", body_html)
        title = unicodedata.normalize("NFC", title)

        # Strip <script> and <style>
        body_html = re.sub(r"<script[^>]*>.*?</script>", "", body_html, flags=re.S | re.I)
        body_html = re.sub(r"<style[^>]*>.*?</style>", "", body_html, flags=re.S | re.I)

        # Remove duplicate leading heading if it matches the chapter title
        lead_m = re.match(r"^\s*<h[1-3][^>]*>(.*?)</h[1-3]>\s*", body_html, re.S | re.I)
        if lead_m:
            lead_text = html_lib.unescape(re.sub(r"<[^>]+>", "", lead_m.group(1))).strip()
            if lead_text.lower() == title.strip().lower():
                body_html = body_html[lead_m.end():]

        # Resolve local <img src="..."> to base64 data URLs
        def replace_img(match):
            prefix, src, suffix = match.group(1), match.group(2), match.group(3)
            if src.startswith(("http://", "https://", "data:")):
                return match.group(0)
            clean_src = urllib.parse.unquote(src).split("#")[0]
            img_zip_path = posixpath.normpath(posixpath.join(ch_dir, clean_src)) if ch_dir else clean_src
            try:
                data = self.zf.read(img_zip_path)
                mime, _ = mimetypes.guess_type(img_zip_path)
                mime = mime or "image/jpeg"
                b64 = base64.b64encode(data).decode("ascii")
                return f'{prefix}data:{mime};base64,{b64}{suffix}'
            except Exception:
                return match.group(0)

        body_html = re.sub(
            r'(<img[^>]+src=["\'])([^"\']+)(["\'][^>]*>)',
            replace_img,
            body_html,
            flags=re.I,
        )

        return {
            "index": index,
            "title": title,
            "html": body_html,
        }
