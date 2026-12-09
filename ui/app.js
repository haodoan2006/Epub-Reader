const state = {
  settings: {
    theme: "sepia",
    fontFamily: "'Palatino Linotype', 'Book Antiqua', Palatino, serif",
    fontSize: 20,
    lineHeight: 1.8,
    maxWidth: 780,
    readingMode: "scroll",
    columns: 1,
  },
  recent: [],
  book: null,
  currentChapter: 0,
  pageIndex: 0,
  totalPages: 1,
  saveTimer: null,
};

const isDesktop = () => Boolean(window.pywebview && window.pywebview.api);

async function httpJson(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  return resp.json();
}

const backend = {
  async getInitialState() {
    if (isDesktop()) return window.pywebview.api.get_initial_state();
    return httpJson("/api/state");
  },
  async openFileDialog() {
    if (isDesktop()) return window.pywebview.api.open_file_dialog();
    return new Promise((resolve) => {
      const inp = $("file-input");
      inp.value = "";
      inp.onchange = () => {
        const file = inp.files?.[0];
        if (!file) return resolve(null);
        showToast("Đang tải file lên...");
        const reader = new FileReader();
        reader.onload = async () => {
          const b64 = reader.result.split(",")[1];
          const res = await backend.openBookFromBase64(file.name, b64);
          resolve(res);
        };
        reader.readAsDataURL(file);
      };
      inp.click();
    });
  },
  async openBook(path) {
    if (isDesktop()) return window.pywebview.api.open_book(path);
    return httpJson("/api/open", { method: "POST", body: JSON.stringify({ path }) });
  },
  async openBookFromBase64(filename, b64) {
    if (isDesktop()) return window.pywebview.api.open_book_from_base64(filename, b64);
    return httpJson("/api/upload", { method: "POST", body: JSON.stringify({ filename, b64 }) });
  },
  async getChapter(index, path) {
    if (isDesktop()) return window.pywebview.api.get_chapter(index);
    return httpJson(`/api/chapter/${index}?path=${encodeURIComponent(path)}`);
  },
  async saveProgress(path, chapterIndex, scrollRatio, pageIndex) {
    if (isDesktop()) return window.pywebview.api.save_progress(path, chapterIndex, scrollRatio, pageIndex);
    return httpJson("/api/progress", {
      method: "POST",
      body: JSON.stringify({ path, chapterIndex, scrollRatio, pageIndex }),
    });
  },
  async saveSettings(settings) {
    if (isDesktop()) return window.pywebview.api.save_settings(settings);
    return httpJson("/api/settings", { method: "POST", body: JSON.stringify(settings) });
  },
  async removeRecent(path) {
    if (isDesktop()) return window.pywebview.api.remove_recent(path);
    return httpJson("/api/recent/remove", { method: "POST", body: JSON.stringify({ path }) });
  },
  toggleFullscreen() {
    if (isDesktop()) {
      window.pywebview.api.toggle_fullscreen();
    } else if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  },
};

const $ = (id) => document.getElementById(id);

function showToast(msg, duration = 2600) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), duration);
}

function applySettings() {
  const s = state.settings;
  document.body.setAttribute("data-theme", s.theme);

  // Apply typography to both scroll and paginated containers
  const applyTypo = (el) => {
    el.style.fontFamily = s.fontFamily;
    el.style.fontSize = `${s.fontSize}px`;
    el.style.lineHeight = String(s.lineHeight);
  };
  applyTypo($("scroll-content"));
  applyTypo($("paginated-columns"));
  $("scroll-content").style.maxWidth = `${s.maxWidth}px`;

  // Update settings controls
  document.querySelectorAll(".theme-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.themeVal === s.theme);
  });
  document.querySelectorAll(".mode-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.modeVal === s.readingMode);
  });
  document.querySelectorAll(".col-pill").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.colVal) === Number(s.columns));
  });

  $("font-select").value = s.fontFamily;
  $("range-font-size").value = s.fontSize;
  $("val-font-size").textContent = `${s.fontSize}px`;
  $("range-line-height").value = s.lineHeight;
  $("val-line-height").textContent = String(s.lineHeight);
  $("range-max-width").value = s.maxWidth;
  $("val-max-width").textContent = `${s.maxWidth}px`;

  const isPaginated = s.readingMode === "paginated";
  $("scroll-container").classList.toggle("hidden", isPaginated);
  $("paginated-container").classList.toggle("hidden", !isPaginated);
  $("columns-group").classList.toggle("hidden", !isPaginated);
  $("width-group").classList.toggle("hidden", isPaginated);

  if (isPaginated && state.book) {
    requestAnimationFrame(recalcPagination);
  }
}

function updateSettings(patch) {
  Object.assign(state.settings, patch);
  applySettings();
  backend.saveSettings(state.settings);
}

function renderRecent() {
  const list = $("recent-list");
  if (!state.recent || state.recent.length === 0) {
    list.innerHTML = '<p class="empty-hint">Chưa có truyện nào được mở gần đây.</p>';
    return;
  }
  list.innerHTML = "";
  state.recent.forEach((item) => {
    const row = document.createElement("div");
    row.className = "recent-item";

    const info = document.createElement("div");
    info.className = "recent-info";
    const title = document.createElement("div");
    title.className = "recent-title";
    title.textContent = item.title || item.path;

    const meta = document.createElement("div");
    meta.className = "recent-meta";
    const chNum = (item.lastChapter || 0) + 1;
    const total = item.totalChapters || "?";
    meta.textContent = `${item.author || ""} • Đang đọc: Chương ${chNum} / ${total}`;

    info.appendChild(title);
    info.appendChild(meta);

    const rm = document.createElement("button");
    rm.className = "recent-remove";
    rm.textContent = "✕";
    rm.title = "Xóa khỏi danh sách gần đây";
    rm.addEventListener("click", async (e) => {
      e.stopPropagation();
      state.recent = await backend.removeRecent(item.path);
      renderRecent();
    });

    row.appendChild(info);
    row.appendChild(rm);
    row.addEventListener("click", () => openBookByPath(item.path));
    list.appendChild(row);
  });
}

const TOC_ITEM_HEIGHT = 34;
let tocMatches = [];

function renderToc(filterText = "", scrollToActive = true) {
  const container = $("toc-list");
  if (!state.book) {
    container.innerHTML = "";
    tocMatches = [];
    return;
  }

  const q = filterText.trim().toLowerCase();
  const chapters = state.book.chapters;
  tocMatches = q
    ? chapters.filter((c) => c.title.toLowerCase().includes(q))
    : chapters;

  container.innerHTML = "";
  const spacer = document.createElement("div");
  spacer.id = "toc-spacer";
  spacer.style.position = "relative";
  spacer.style.width = "100%";
  spacer.style.height = `${tocMatches.length * TOC_ITEM_HEIGHT}px`;

  const viewport = document.createElement("div");
  viewport.id = "toc-viewport";
  viewport.style.position = "absolute";
  viewport.style.left = "0";
  viewport.style.right = "0";
  viewport.style.top = "0";

  spacer.appendChild(viewport);
  container.appendChild(spacer);

  if (scrollToActive) {
    const activePos = tocMatches.findIndex((c) => c.index === state.currentChapter);
    if (activePos !== -1) {
      const targetTop = Math.max(
        0,
        activePos * TOC_ITEM_HEIGHT - container.clientHeight / 2 + TOC_ITEM_HEIGHT / 2
      );
      container.scrollTop = targetTop;
    } else {
      container.scrollTop = 0;
    }
  }

  renderTocWindow();
}

function renderTocWindow() {
  const container = $("toc-list");
  const viewport = $("toc-viewport");
  if (!container || !viewport) return;

  const total = tocMatches.length;
  if (total === 0) {
    viewport.innerHTML = '<div class="toc-more-note">Không tìm thấy chương phù hợp.</div>';
    viewport.style.top = "0px";
    return;
  }

  const scrollTop = container.scrollTop;
  const viewH = container.clientHeight || 500;
  const buffer = 10;
  const start = Math.max(0, Math.floor(scrollTop / TOC_ITEM_HEIGHT) - buffer);
  const end = Math.min(total, Math.ceil((scrollTop + viewH) / TOC_ITEM_HEIGHT) + buffer);

  viewport.style.top = `${start * TOC_ITEM_HEIGHT}px`;
  const frag = document.createDocumentFragment();
  for (let i = start; i < end; i++) {
    const c = tocMatches[i];
    const div = document.createElement("div");
    div.className = "toc-item" + (c.index === state.currentChapter ? " active" : "");
    div.dataset.chapIndex = String(c.index);
    div.textContent = c.title;
    frag.appendChild(div);
  }
  viewport.innerHTML = "";
  viewport.appendChild(frag);
}

async function openBookByPath(path) {
  showToast("Đang mở truyện...");
  const res = await backend.openBook(path);
  handleOpenResult(res);
}

async function handleOpenResult(res) {
  if (!res) return;
  if (!res.ok) {
    showToast("Lỗi mở file: " + (res.error || "Không xác định"), 4000);
    return;
  }
  state.book = res.book;
  state.recent = res.recent || state.recent;

  $("home-view").classList.add("hidden");
  $("reader-view").classList.remove("hidden");
  $("book-title-bar").textContent = state.book.title;

  const prog = res.progress || { lastChapter: 0, scrollRatio: 0, pageIndex: 0 };
  await loadChapter(prog.lastChapter || 0, prog);
  renderToc($("toc-search").value);
}

async function loadChapter(index, restore = { scrollRatio: 0, pageIndex: 0 }) {
  if (!state.book) return;
  if (index < 0 || index >= state.book.totalChapters) return;

  const res = await backend.getChapter(index, state.book.path);
  if (!res.ok) {
    showToast("Không tải được chương: " + res.error);
    return;
  }

  state.currentChapter = index;
  const ch = res.chapter;
  $("chapter-progress-bar").textContent = `Chương ${index + 1} / ${state.book.totalChapters}`;

  $("scroll-chap-title").textContent = ch.title;
  $("scroll-chap-body").innerHTML = ch.html;
  $("page-chap-title").textContent = ch.title;
  $("page-chap-body").innerHTML = ch.html;

  // Update active state in TOC
  if (!$("toc-sidebar").classList.contains("hidden")) {
    renderToc($("toc-search").value);
  }

  if (state.settings.readingMode === "paginated") {
    requestAnimationFrame(() => {
      recalcPagination();
      const targetPage =
        restore.pageIndex === -1
          ? Math.max(0, state.totalPages - 1)
          : Math.min(restore.pageIndex || 0, Math.max(0, state.totalPages - 1));
      goToPage(targetPage);
    });
  } else {
    const sc = $("scroll-container");
    requestAnimationFrame(() => {
      const maxScroll = Math.max(0, sc.scrollHeight - sc.clientHeight);
      sc.scrollTop = (restore.scrollRatio || 0) * maxScroll;
    });
  }

  scheduleSaveProgress();
}

function recalcPagination() {
  const vp = $("paginated-viewport");
  const cols = $("paginated-columns");
  if (!vp || !cols) return;

  const vpWidth = vp.clientWidth;
  if (vpWidth <= 0) return;

  const colCount = Number(state.settings.columns) === 2 ? 2 : 1;
  const gap = 48;
  const colWidth = colCount === 2 ? (vpWidth - gap) / 2 : vpWidth;

  cols.style.columnWidth = `${colWidth}px`;
  cols.style.columnCount = String(colCount);
  cols.style.columnGap = `${gap}px`;

  // Measure total scrollWidth after layout
  const totalWidth = cols.scrollWidth;
  const step = vpWidth + gap;
  state.totalPages = Math.max(1, Math.round((totalWidth + gap) / step));
  if (state.pageIndex >= state.totalPages) {
    state.pageIndex = state.totalPages - 1;
  }
  applyPageTransform();
}

function applyPageTransform() {
  const vp = $("paginated-viewport");
  const cols = $("paginated-columns");
  const gap = 48;
  const step = vp.clientWidth + gap;
  cols.style.transform = `translateX(-${state.pageIndex * step}px)`;
  $("page-indicator").textContent = `Trang ${state.pageIndex + 1} / ${state.totalPages}`;
}

function goToPage(pageIdx) {
  if (pageIdx < 0) {
    if (state.currentChapter > 0) {
      loadChapter(state.currentChapter - 1, { pageIndex: -1 });
    }
    return;
  }
  if (pageIdx >= state.totalPages) {
    if (state.book && state.currentChapter < state.book.totalChapters - 1) {
      loadChapter(state.currentChapter + 1, { pageIndex: 0 });
    }
    return;
  }
  state.pageIndex = pageIdx;
  applyPageTransform();
  scheduleSaveProgress();
}

function scheduleSaveProgress() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(() => {
    if (!state.book) return;
    const sc = $("scroll-container");
    const maxScroll = Math.max(1, sc.scrollHeight - sc.clientHeight);
    const ratio = state.settings.readingMode === "scroll" ? sc.scrollTop / maxScroll : 0;
    backend.saveProgress(
      state.book.path,
      state.currentChapter,
      ratio,
      state.pageIndex
    );
  }, 350);
}

function setupEvents() {
  const openDialog = async () => {
    const res = await backend.openFileDialog();
    handleOpenResult(res);
  };

  $("btn-home-open").addEventListener("click", openDialog);
  $("btn-reader-open").addEventListener("click", openDialog);
  $("drop-zone").addEventListener("click", openDialog);

  $("btn-copy-lan")?.addEventListener("click", async () => {
    const url = $("lan-url-text")?.textContent || "";
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      showToast("Đã copy link kết nối điện thoại!");
    } catch {
      showToast("Hãy copy link: " + url);
    }
  });

  $("btn-back-home").addEventListener("click", async () => {
    scheduleSaveProgress();
    const init = await backend.getInitialState();
    state.recent = init.recent || [];
    renderRecent();
    $("reader-view").classList.add("hidden");
    $("home-view").classList.remove("hidden");
    $("toc-sidebar").classList.add("hidden");
    $("settings-panel").classList.add("hidden");
  });

  $("btn-toggle-toc").addEventListener("click", () => {
    const sb = $("toc-sidebar");
    sb.classList.toggle("hidden");
    if (!sb.classList.contains("hidden")) {
      renderToc($("toc-search").value);
    }
  });
  $("btn-close-toc").addEventListener("click", () => $("toc-sidebar").classList.add("hidden"));
  $("toc-search").addEventListener("input", (e) => renderToc(e.target.value, false));
  $("toc-list").addEventListener("scroll", renderTocWindow);
  $("toc-list").addEventListener("click", (e) => {
    const item = e.target.closest(".toc-item");
    if (!item) return;
    const idx = Number(item.dataset.chapIndex);
    if (!Number.isNaN(idx)) {
      loadChapter(idx, { scrollRatio: 0, pageIndex: 0 });
      if (window.innerWidth < 960) {
        $("toc-sidebar").classList.add("hidden");
      }
    }
  });

  $("btn-toggle-settings").addEventListener("click", () => {
    $("settings-panel").classList.toggle("hidden");
  });
  $("btn-close-settings").addEventListener("click", () => $("settings-panel").classList.add("hidden"));

  $("btn-prev-chap").addEventListener("click", () => loadChapter(state.currentChapter - 1));
  $("btn-next-chap").addEventListener("click", () => loadChapter(state.currentChapter + 1));
  $("btn-footer-prev").addEventListener("click", () => loadChapter(state.currentChapter - 1));
  $("btn-footer-next").addEventListener("click", () => loadChapter(state.currentChapter + 1));

  $("btn-page-prev").addEventListener("click", () => goToPage(state.pageIndex - 1));
  $("btn-page-next").addEventListener("click", () => goToPage(state.pageIndex + 1));
  $("btn-fullscreen").addEventListener("click", () => backend.toggleFullscreen());

  // Touch swipe for paginated mode on mobile
  let touchStartX = 0;
  $("paginated-viewport").addEventListener("touchstart", (e) => {
    touchStartX = e.changedTouches[0]?.clientX || 0;
  }, { passive: true });
  $("paginated-viewport").addEventListener("touchend", (e) => {
    const dx = (e.changedTouches[0]?.clientX || 0) - touchStartX;
    if (Math.abs(dx) > 45) {
      if (dx < 0) goToPage(state.pageIndex + 1);
      else goToPage(state.pageIndex - 1);
    }
  }, { passive: true });

  // Settings listeners
  document.querySelectorAll(".theme-pill").forEach((b) => {
    b.addEventListener("click", () => updateSettings({ theme: b.dataset.themeVal }));
  });
  document.querySelectorAll(".mode-pill").forEach((b) => {
    b.addEventListener("click", () => updateSettings({ readingMode: b.dataset.modeVal }));
  });
  document.querySelectorAll(".col-pill").forEach((b) => {
    b.addEventListener("click", () => updateSettings({ columns: Number(b.dataset.colVal) }));
  });
  $("font-select").addEventListener("change", (e) => updateSettings({ fontFamily: e.target.value }));
  $("range-font-size").addEventListener("input", (e) => updateSettings({ fontSize: Number(e.target.value) }));
  $("btn-font-dec").addEventListener("click", () =>
    updateSettings({ fontSize: Math.max(14, state.settings.fontSize - 1) })
  );
  $("btn-font-inc").addEventListener("click", () =>
    updateSettings({ fontSize: Math.min(32, state.settings.fontSize + 1) })
  );
  $("range-line-height").addEventListener("input", (e) =>
    updateSettings({ lineHeight: Number(e.target.value) })
  );
  $("range-max-width").addEventListener("input", (e) =>
    updateSettings({ maxWidth: Number(e.target.value) })
  );

  $("scroll-container").addEventListener("scroll", scheduleSaveProgress);
  window.addEventListener("resize", () => {
    if (state.settings.readingMode === "paginated" && state.book) {
      recalcPagination();
    }
  });

  // Keyboard shortcuts
  window.addEventListener("keydown", (e) => {
    if (!state.book || document.activeElement.tagName === "INPUT") return;
    if (e.key === "ArrowRight") {
      if (state.settings.readingMode === "paginated") goToPage(state.pageIndex + 1);
      else loadChapter(state.currentChapter + 1);
    } else if (e.key === "ArrowLeft") {
      if (state.settings.readingMode === "paginated") goToPage(state.pageIndex - 1);
      else loadChapter(state.currentChapter - 1);
    } else if (e.key === "F11") {
      e.preventDefault();
      backend.toggleFullscreen();
    }
  });

  // Drag & Drop .epub anywhere in window
  let dragCounter = 0;
  window.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragCounter++;
    $("drop-overlay").classList.remove("hidden");
  });
  window.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dragCounter--;
    if (dragCounter <= 0) {
      dragCounter = 0;
      $("drop-overlay").classList.add("hidden");
    }
  });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragCounter = 0;
    $("drop-overlay").classList.add("hidden");
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".epub")) {
      showToast("Vui lòng chọn file có đuôi .epub");
      return;
    }
    showToast("Đang đọc file...");
    const reader = new FileReader();
    reader.onload = async () => {
      const b64 = reader.result.split(",")[1];
      const res = await backend.openBookFromBase64(file.name, b64);
      handleOpenResult(res);
    };
    reader.readAsDataURL(file);
  });
}

let _appStarted = false;
async function initApp() {
  if (_appStarted) return;
  _appStarted = true;
  setupEvents();
  const init = await backend.getInitialState();
  if (init.settings) Object.assign(state.settings, init.settings);
  state.recent = init.recent || [];
  if (init.lanUrl && isDesktop()) {
    $("lan-url-text").textContent = init.lanUrl;
    $("lan-banner").classList.remove("hidden");
  }
  applySettings();
  renderRecent();

  if (init.initialFile) {
    openBookByPath(init.initialFile);
  }

  if (!isDesktop() && "serviceWorker" in navigator && location.protocol.startsWith("http")) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

window.addEventListener("pywebviewready", initApp);
window.addEventListener("DOMContentLoaded", () => {
  setTimeout(() => {
    if (!isDesktop()) initApp();
  }, 250);
});

// PWA Service Worker & Install prompt (in browser/phone)
let deferredInstallPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  $("btn-install-pwa")?.classList.remove("hidden");
});
$("btn-install-pwa")?.addEventListener("click", async () => {
  if (!deferredInstallPrompt) return;
  deferredInstallPrompt.prompt();
  await deferredInstallPrompt.userChoice;
  deferredInstallPrompt = null;
  $("btn-install-pwa")?.classList.add("hidden");
});
