"""
Duplicate Image Cleaner
=======================
A desktop tool to scan folders for duplicate images,
preview them side-by-side, and safely delete duplicates.

Author: Generated
Requirements: Pillow, imagehash, tkinter (built-in)
"""

import os
import sys
import hashlib
import threading
import time
from pathlib import Path
from collections import defaultdict
from tkinter import *
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import imagehash

# ─────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────
SUPPORTED_FORMATS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
HASH_SIZE = 8          # Perceptual hash size (higher = more precise)
SIMILARITY_THRESHOLD = 10  # Max hash distance to consider images "duplicate"
PAGE_SIZE = 200        # Show 200 duplicate groups per page
THUMB_SIZE = (130, 130)  # Thumbnail dimensions for the grid

# ─────────────────────────────────────────────────────────
# COLOUR PALETTE  (dark industrial / utilitarian theme)
# ─────────────────────────────────────────────────────────
BG_DARK   = "#111318"
BG_PANEL  = "#1a1d24"
BG_CARD   = "#21252e"
BG_HOVER  = "#2a2f3a"
ACCENT    = "#00c2a8"        # Teal accent
ACCENT2   = "#e05c5c"        # Red for delete actions
TEXT_PRI  = "#e8eaf0"
TEXT_SEC  = "#7b8099"
BORDER    = "#2e3343"
GREEN     = "#3ecf8e"
YELLOW    = "#f5c542"


# ══════════════════════════════════════════════════════════
# SCANNER — runs in a background thread
# ══════════════════════════════════════════════════════════
class ImageScanner:
    """
    Scans a folder recursively, computes perceptual hashes,
    and groups images that are visually similar.
    """

    def __init__(self, folder: str, progress_cb, status_cb, done_cb):
        """
        folder       – root folder to scan
        progress_cb  – called with (current, total) to update progress bar
        status_cb    – called with a status string
        done_cb      – called with the duplicate groups dict when finished
        """
        self.folder = folder
        self.progress_cb = progress_cb
        self.status_cb   = status_cb
        self.done_cb     = done_cb
        self._stop = False

    def stop(self):
        self._stop = True

    def scan(self):
        """Main scanning logic executed in a worker thread."""
        # ── Step 1: collect all image paths ──────────────────
        self.status_cb("📂  Collecting image files…")
        all_images = []
        for root, _, files in os.walk(self.folder):
            for f in files:
                if Path(f).suffix.lower() in SUPPORTED_FORMATS:
                    all_images.append(os.path.join(root, f))

        total = len(all_images)
        if total == 0:
            self.status_cb("No images found.")
            self.done_cb({})
            return

        self.status_cb(f"🔍  Hashing {total} images…")

        # ── Step 2: compute perceptual hash for every image ───
        hash_map = defaultdict(list)   # hash_key → [image_info, …]
        for idx, path in enumerate(all_images):
            if self._stop:
                return
            try:
                img  = Image.open(path)
                phash = imagehash.phash(img, hash_size=HASH_SIZE)
                size  = os.path.getsize(path)
                w, h  = img.size
                hash_map[str(phash)].append({
                    "path": path,
                    "size": size,
                    "width": w,
                    "height": h,
                    "resolution": w * h,
                    "phash": phash,
                })
                img.close()
            except Exception as e:
                # Skip corrupt or unreadable images
                print(f"[SKIP] {path}: {e}")

            self.progress_cb(idx + 1, total)

        # ── Step 3: fuzzy-merge similar hashes ───────────────
        self.status_cb("🔗  Grouping similar images…")
        hash_keys  = list(hash_map.keys())
        visited    = set()
        groups     = []

        for i, key_a in enumerate(hash_keys):
            if key_a in visited:
                continue
            group = list(hash_map[key_a])
            visited.add(key_a)
            ha = imagehash.hex_to_hash(key_a)

            for key_b in hash_keys[i + 1:]:
                if key_b in visited:
                    continue
                hb = imagehash.hex_to_hash(key_b)
                if (ha - hb) <= SIMILARITY_THRESHOLD:
                    group.extend(hash_map[key_b])
                    visited.add(key_b)

            if len(group) > 1:
                # Sort so the "best" image is first
                group.sort(key=lambda x: (x["resolution"], x["size"]), reverse=True)
                groups.append(group)

        self.status_cb(f"✅  Found {len(groups)} duplicate groups.")
        self.done_cb(groups)


# ══════════════════════════════════════════════════════════
# MAIN APPLICATION WINDOW
# ══════════════════════════════════════════════════════════
class DuplicateImageCleaner(Tk):
    """Root Tk window — wires together all panels."""

    def __init__(self):
        super().__init__()
        self.title("Duplicate Image Cleaner")
        self.geometry("1280x820")
        self.minsize(1100, 700)
        self.configure(bg=BG_DARK)

        # ── State ──────────────────────────────────────────
        self.scanner      = None
        self.all_groups   = []       # all duplicate groups from scanner
        self.page_index   = 0        # current page (0-based)
        self.page_groups  = []       # groups visible on current page
        self.check_vars   = {}       # path → BooleanVar  (checkbox state)
        self.thumb_cache  = {}       # path → PhotoImage  (thumbnail cache)
        self._scan_thread = None

        self._build_ui()

    # ──────────────────────────────────────────────────────
    # UI CONSTRUCTION
    # ──────────────────────────────────────────────────────
    def _build_ui(self):
        """Lay out every widget in the window."""
        self._build_header()
        self._build_toolbar()
        self._build_progress_bar()
        self._build_body()
        self._build_status_bar()

    # ── Header ────────────────────────────────────────────
    def _build_header(self):
        hdr = Frame(self, bg=BG_PANEL, height=58)
        hdr.pack(fill=X)
        hdr.pack_propagate(False)

        Label(hdr, text="⬡  Duplicate Image Cleaner",
              font=("Courier New", 17, "bold"),
              fg=ACCENT, bg=BG_PANEL).pack(side=LEFT, padx=22, pady=12)

        Label(hdr, text="Perceptual Hash · Smart Dedup · Safe Delete",
              font=("Courier New", 9), fg=TEXT_SEC, bg=BG_PANEL).pack(side=LEFT)

        # Version badge
        Label(hdr, text="v1.0", font=("Courier New", 8),
              fg=BG_PANEL, bg=ACCENT, padx=6, pady=2).pack(side=RIGHT, padx=18, pady=16)

    # ── Toolbar ───────────────────────────────────────────
    def _build_toolbar(self):
        bar = Frame(self, bg=BG_DARK, pady=10)
        bar.pack(fill=X, padx=18)

        # Folder path entry
        self.folder_var = StringVar()
        entry = Entry(bar, textvariable=self.folder_var, width=62,
                      bg=BG_CARD, fg=TEXT_PRI, insertbackground=ACCENT,
                      relief=FLAT, font=("Courier New", 10),
                      highlightthickness=1, highlightbackground=BORDER,
                      highlightcolor=ACCENT)
        entry.pack(side=LEFT, ipady=7, padx=(0, 8))

        self._btn(bar, "📁  Browse", self._browse_folder, ACCENT).pack(side=LEFT, padx=(0, 8))
        self._btn(bar, "🔍  Scan",   self._start_scan,   GREEN).pack(side=LEFT, padx=(0, 8))
        self._btn(bar, "⛔  Stop",   self._stop_scan,    YELLOW).pack(side=LEFT, padx=(0, 20))

        # Mark / Unmark all
        self._btn(bar, "☑  Mark All",   self._mark_all,   BG_HOVER).pack(side=LEFT, padx=(0, 6))
        self._btn(bar, "☐  Unmark All", self._unmark_all, BG_HOVER).pack(side=LEFT, padx=(0, 20))

        # Delete selected
        self._btn(bar, "🗑  Delete Selected", self._delete_selected, ACCENT2).pack(side=RIGHT)

    def _btn(self, parent, text, cmd, color):
        """Helper to create a flat styled button."""
        b = Button(parent, text=text, command=cmd,
                   bg=color, fg=TEXT_PRI, relief=FLAT,
                   font=("Courier New", 9, "bold"),
                   activebackground=BG_HOVER, activeforeground=TEXT_PRI,
                   cursor="hand2", padx=10, pady=6)
        return b

    # ── Progress bar ──────────────────────────────────────
    def _build_progress_bar(self):
        pf = Frame(self, bg=BG_DARK)
        pf.pack(fill=X, padx=18, pady=(0, 4))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Teal.Horizontal.TProgressbar",
                        troughcolor=BG_CARD,
                        background=ACCENT,
                        bordercolor=BORDER,
                        lightcolor=ACCENT,
                        darkcolor=ACCENT)

        self.progress_var = DoubleVar()
        self.progress_bar = ttk.Progressbar(pf, variable=self.progress_var,
                                             maximum=100,
                                             style="Teal.Horizontal.TProgressbar",
                                             length=900)
        self.progress_bar.pack(side=LEFT, fill=X, expand=True)

        self.progress_label = Label(pf, text="0 / 0", fg=TEXT_SEC,
                                    bg=BG_DARK, font=("Courier New", 9), width=12)
        self.progress_label.pack(side=LEFT, padx=8)

    # ── Body (duplicate grid + pagination) ───────────────
    def _build_body(self):
        body = Frame(self, bg=BG_DARK)
        body.pack(fill=BOTH, expand=True, padx=18, pady=4)

        # ── Canvas + scrollbar for duplicate cards ─────────
        self.canvas = Canvas(body, bg=BG_DARK, highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient=VERTICAL, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=RIGHT, fill=Y)
        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)

        self.cards_frame = Frame(self.canvas, bg=BG_DARK)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")

        self.cards_frame.bind("<Configure>", self._on_frame_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>",   self._on_mousewheel)
        self.canvas.bind_all("<Button-5>",   self._on_mousewheel)

        # ── Pagination bar ──────────────────────────────────
        pag = Frame(self, bg=BG_PANEL, height=42)
        pag.pack(fill=X)
        pag.pack_propagate(False)

        self.prev_btn = self._btn(pag, "◀  Prev 200", self._prev_page, BG_HOVER)
        self.prev_btn.pack(side=LEFT, padx=14, pady=8)

        self.page_label = Label(pag, text="Page — / —",
                                fg=TEXT_SEC, bg=BG_PANEL,
                                font=("Courier New", 9))
        self.page_label.pack(side=LEFT, padx=10)

        self.next_btn = self._btn(pag, "Next 200  ▶", self._next_page, BG_HOVER)
        self.next_btn.pack(side=LEFT, padx=4, pady=8)

        self.group_count_lbl = Label(pag, text="",
                                     fg=ACCENT, bg=BG_PANEL,
                                     font=("Courier New", 9, "bold"))
        self.group_count_lbl.pack(side=RIGHT, padx=18)

    # ── Status bar ────────────────────────────────────────
    def _build_status_bar(self):
        sb = Frame(self, bg=BG_PANEL, height=28)
        sb.pack(fill=X, side=BOTTOM)
        sb.pack_propagate(False)

        self.status_var = StringVar(value="Ready — select a folder and click Scan.")
        Label(sb, textvariable=self.status_var,
              fg=TEXT_SEC, bg=BG_PANEL,
              font=("Courier New", 9), anchor=W).pack(fill=X, padx=12, pady=5)

    # ──────────────────────────────────────────────────────
    # CANVAS SCROLL HELPERS
    # ──────────────────────────────────────────────────────
    def _on_frame_configure(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def _on_mousewheel(self, event):
        if event.num == 4:
            self.canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self.canvas.yview_scroll(1, "units")
        else:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ──────────────────────────────────────────────────────
    # ACTIONS
    # ──────────────────────────────────────────────────────
    def _browse_folder(self):
        folder = filedialog.askdirectory(title="Select folder to scan")
        if folder:
            self.folder_var.set(folder)

    def _start_scan(self):
        folder = self.folder_var.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Error", "Please select a valid folder first.")
            return

        # Reset state
        self.all_groups  = []
        self.page_index  = 0
        self.check_vars  = {}
        self.thumb_cache = {}
        self._clear_cards()
        self.progress_var.set(0)
        self.progress_label.config(text="0 / 0")
        self.page_label.config(text="Page — / —")
        self.group_count_lbl.config(text="")

        self.scanner = ImageScanner(
            folder,
            progress_cb=self._update_progress,
            status_cb=self._update_status,
            done_cb=self._on_scan_done,
        )
        self._scan_thread = threading.Thread(target=self.scanner.scan, daemon=True)
        self._scan_thread.start()

    def _stop_scan(self):
        if self.scanner:
            self.scanner.stop()
            self._update_status("⛔  Scan stopped by user.")

    # ──────────────────────────────────────────────────────
    # CALLBACKS from scanner thread (thread-safe via `after`)
    # ──────────────────────────────────────────────────────
    def _update_progress(self, current, total):
        pct = (current / total) * 100 if total else 0
        self.after(0, lambda: self.progress_var.set(pct))
        self.after(0, lambda: self.progress_label.config(text=f"{current} / {total}"))

    def _update_status(self, msg):
        self.after(0, lambda: self.status_var.set(msg))

    def _on_scan_done(self, groups):
        self.after(0, lambda: self._handle_scan_done(groups))

    def _handle_scan_done(self, groups):
        self.all_groups = groups
        total_dups = sum(len(g) - 1 for g in groups)
        self.group_count_lbl.config(
            text=f"  {len(groups)} groups · {total_dups} duplicates found  "
        )
        self.progress_var.set(100)
        self._render_page()

    # ──────────────────────────────────────────────────────
    # PAGINATION
    # ──────────────────────────────────────────────────────
    def _render_page(self):
        """Render the current page of duplicate groups."""
        self._clear_cards()
        if not self.all_groups:
            self._show_empty()
            return

        total_pages = max(1, (len(self.all_groups) + PAGE_SIZE - 1) // PAGE_SIZE)
        start = self.page_index * PAGE_SIZE
        end   = start + PAGE_SIZE
        self.page_groups = self.all_groups[start:end]

        self.page_label.config(text=f"Page {self.page_index+1} / {total_pages}")
        self.prev_btn.config(state=NORMAL if self.page_index > 0 else DISABLED)
        self.next_btn.config(state=NORMAL if end < len(self.all_groups) else DISABLED)

        for gi, group in enumerate(self.page_groups):
            self._build_group_card(gi, group)

        # Scroll to top
        self.canvas.yview_moveto(0)

    def _prev_page(self):
        if self.page_index > 0:
            self.page_index -= 1
            self._render_page()

    def _next_page(self):
        total_pages = (len(self.all_groups) + PAGE_SIZE - 1) // PAGE_SIZE
        if self.page_index < total_pages - 1:
            self.page_index += 1
            self._render_page()

    # ──────────────────────────────────────────────────────
    # CARD RENDERING
    # ──────────────────────────────────────────────────────
    def _build_group_card(self, group_idx, group):
        """Build one card per duplicate group."""
        outer = Frame(self.cards_frame, bg=BG_CARD,
                      highlightthickness=1, highlightbackground=BORDER)
        outer.pack(fill=X, padx=6, pady=5)

        # ── Group header ──────────────────────────────────
        hdr = Frame(outer, bg=BG_PANEL)
        hdr.pack(fill=X)

        Label(hdr, text=f"  Group {self.page_index*PAGE_SIZE + group_idx + 1}",
              fg=ACCENT, bg=BG_PANEL,
              font=("Courier New", 9, "bold")).pack(side=LEFT, pady=4)

        Label(hdr, text=f"{len(group)} images",
              fg=TEXT_SEC, bg=BG_PANEL,
              font=("Courier New", 8)).pack(side=LEFT, padx=8)

        # Mark / Unmark duplicates only (not the best)
        def mark_dups(g=group):
            for i, img in enumerate(g):
                if i > 0 and img["path"] in self.check_vars:
                    self.check_vars[img["path"]].set(True)

        def unmark_dups(g=group):
            for img in g:
                if img["path"] in self.check_vars:
                    self.check_vars[img["path"]].set(False)

        self._btn(hdr, "✓ Mark Dups",   mark_dups,   BG_HOVER).pack(side=RIGHT, padx=4, pady=3)
        self._btn(hdr, "✗ Unmark All",  unmark_dups, BG_HOVER).pack(side=RIGHT, padx=4, pady=3)

        # ── Images row ────────────────────────────────────
        row = Frame(outer, bg=BG_CARD)
        row.pack(fill=X, padx=6, pady=6)

        for img_idx, img_info in enumerate(group):
            self._build_image_cell(row, img_info, is_best=(img_idx == 0))

    def _build_image_cell(self, parent, img_info: dict, is_best: bool):
        """Build one cell (thumbnail + info + checkbox) for an image."""
        path = img_info["path"]

        # Outer cell frame
        cell = Frame(parent, bg=BG_CARD, padx=6, pady=4)
        cell.pack(side=LEFT, anchor=N)

        # ── Best-quality badge ────────────────────────────
        if is_best:
            Label(cell, text=" ★ KEEP ", fg=BG_DARK, bg=GREEN,
                  font=("Courier New", 7, "bold")).pack()
        else:
            Label(cell, text=" DUPLICATE ", fg=BG_DARK, bg=ACCENT2,
                  font=("Courier New", 7, "bold")).pack()

        # ── Thumbnail ────────────────────────────────────
        thumb_label = Label(cell, bg=BG_CARD, cursor="hand2")
        thumb_label.pack(pady=4)
        self._load_thumb(thumb_label, path)
        thumb_label.bind("<Button-1>", lambda e, p=path: self._preview_image(p))

        # ── File info ────────────────────────────────────
        name  = os.path.basename(path)
        size  = self._human_size(img_info["size"])
        res   = f"{img_info['width']}×{img_info['height']}"
        short = name if len(name) <= 20 else name[:17] + "…"

        Label(cell, text=short, fg=TEXT_PRI, bg=BG_CARD,
              font=("Courier New", 8, "bold"), width=18).pack()
        Label(cell, text=f"{res}  {size}", fg=TEXT_SEC, bg=BG_CARD,
              font=("Courier New", 7)).pack()

        # ── Checkbox (only on duplicates, not the best) ──
        if not is_best:
            var = BooleanVar(value=False)
            self.check_vars[path] = var
            cb = Checkbutton(cell, variable=var,
                             bg=BG_CARD, activebackground=BG_CARD,
                             fg=ACCENT2, selectcolor=BG_DARK,
                             text="Select to delete",
                             font=("Courier New", 7))
            cb.pack()
        else:
            # Greyed-out placeholder so columns align
            Label(cell, text="(best quality)", fg=TEXT_SEC, bg=BG_CARD,
                  font=("Courier New", 7)).pack()

    # ──────────────────────────────────────────────────────
    # THUMBNAIL LOADING
    # ──────────────────────────────────────────────────────
    def _load_thumb(self, label: Label, path: str):
        """Load or retrieve cached thumbnail and apply to label."""
        if path in self.thumb_cache:
            label.config(image=self.thumb_cache[path])
            return

        try:
            img = Image.open(path)
            img.thumbnail(THUMB_SIZE, Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self.thumb_cache[path] = photo
            label.config(image=photo)
        except Exception:
            # Show error placeholder
            label.config(text="⚠ Error", fg=ACCENT2, bg=BG_CARD, width=16, height=8)

    # ──────────────────────────────────────────────────────
    # PREVIEW WINDOW
    # ──────────────────────────────────────────────────────
    def _preview_image(self, path: str):
        """Open a simple full-size preview window."""
        win = Toplevel(self)
        win.title(f"Preview — {os.path.basename(path)}")
        win.configure(bg=BG_DARK)

        try:
            img   = Image.open(path)
            # Scale to fit 900×700 while keeping aspect ratio
            img.thumbnail((900, 700), Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            Label(win, image=photo, bg=BG_DARK).pack(padx=12, pady=12)
            win._photo = photo   # prevent GC
        except Exception as e:
            Label(win, text=f"Cannot open image:\n{e}",
                  fg=ACCENT2, bg=BG_DARK, font=("Courier New", 10)).pack(padx=30, pady=30)

        Label(win, text=path, fg=TEXT_SEC, bg=BG_DARK,
              font=("Courier New", 8)).pack(pady=(0, 8))

        Button(win, text="Close", command=win.destroy,
               bg=BG_HOVER, fg=TEXT_PRI, relief=FLAT,
               font=("Courier New", 9), padx=16, pady=6).pack(pady=(0, 12))

    # ──────────────────────────────────────────────────────
    # MARK / UNMARK ALL
    # ──────────────────────────────────────────────────────
    def _mark_all(self):
        for var in self.check_vars.values():
            var.set(True)

    def _unmark_all(self):
        for var in self.check_vars.values():
            var.set(False)

    # ──────────────────────────────────────────────────────
    # DELETION
    # ──────────────────────────────────────────────────────
    def _delete_selected(self):
        """Gather checked paths, confirm, then delete with a progress dialog."""
        to_delete = [p for p, v in self.check_vars.items() if v.get()]

        if not to_delete:
            messagebox.showinfo("Nothing selected",
                                "Please check at least one image to delete.")
            return

        if not messagebox.askyesno(
            "Confirm Deletion",
            f"You are about to permanently delete {len(to_delete)} file(s).\n\n"
            "This cannot be undone. Proceed?",
            icon="warning"
        ):
            return

        # Run deletion in a modal progress dialog
        self._run_deletion(to_delete)

    def _run_deletion(self, paths: list):
        """Show a modal progress dialog while deleting files."""
        dlg = Toplevel(self)
        dlg.title("Deleting…")
        dlg.geometry("480x200")
        dlg.configure(bg=BG_DARK)
        dlg.resizable(False, False)
        dlg.grab_set()                       # modal

        Label(dlg, text="Deleting selected files…",
              fg=TEXT_PRI, bg=BG_DARK,
              font=("Courier New", 11, "bold")).pack(pady=(18, 6))

        prog_var = DoubleVar()
        prog_bar = ttk.Progressbar(dlg, variable=prog_var,
                                   maximum=100, length=400,
                                   style="Teal.Horizontal.TProgressbar")
        prog_bar.pack(pady=6)

        info_var = StringVar(value="Starting…")
        Label(dlg, textvariable=info_var, fg=TEXT_SEC, bg=BG_DARK,
              font=("Courier New", 9)).pack(pady=4)

        elapsed_var = StringVar(value="Elapsed: 0s")
        Label(dlg, textvariable=elapsed_var, fg=ACCENT, bg=BG_DARK,
              font=("Courier New", 8)).pack()

        deleted = []
        failed  = []
        start_t = time.time()

        def do_delete():
            total = len(paths)
            for i, path in enumerate(paths):
                if not dlg.winfo_exists():
                    return
                try:
                    os.remove(path)
                    deleted.append(path)
                except Exception as e:
                    failed.append((path, str(e)))

                pct = ((i + 1) / total) * 100
                elapsed = int(time.time() - start_t)
                dlg.after(0, lambda p=pct, ii=i+1, e=elapsed:
                           (prog_var.set(p),
                            info_var.set(f"Deleted {ii} / {total}"),
                            elapsed_var.set(f"Elapsed: {e}s")))

            dlg.after(0, lambda: finish())

        def finish():
            if dlg.winfo_exists():
                dlg.destroy()
            # Remove deleted entries from groups
            self._remove_deleted(set(deleted))
            msg = f"✅  Deleted {len(deleted)} file(s)."
            if failed:
                msg += f"\n⚠  Failed to delete {len(failed)} file(s)."
                for p, err in failed:
                    msg += f"\n  • {os.path.basename(p)}: {err}"
            messagebox.showinfo("Done", msg)
            self._update_status(f"Deleted {len(deleted)} files.")
            self._render_page()

        threading.Thread(target=do_delete, daemon=True).start()

    def _remove_deleted(self, deleted_paths: set):
        """Remove deleted images from our group data."""
        new_groups = []
        for group in self.all_groups:
            remaining = [img for img in group if img["path"] not in deleted_paths]
            if len(remaining) > 1:
                new_groups.append(remaining)
        self.all_groups = new_groups
        # Clear checkbox state for deleted items
        for p in deleted_paths:
            self.check_vars.pop(p, None)
            self.thumb_cache.pop(p, None)
        total_dups = sum(len(g) - 1 for g in self.all_groups)
        self.group_count_lbl.config(
            text=f"  {len(self.all_groups)} groups · {total_dups} duplicates found  "
        )

    # ──────────────────────────────────────────────────────
    # HELPERS
    # ──────────────────────────────────────────────────────
    def _clear_cards(self):
        for child in self.cards_frame.winfo_children():
            child.destroy()

    def _show_empty(self):
        Label(self.cards_frame,
              text="No duplicates found 🎉\nYour folder is clean.",
              fg=TEXT_SEC, bg=BG_DARK,
              font=("Courier New", 14)).pack(pady=60)

    @staticmethod
    def _human_size(n: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if n < 1024:
                return f"{n:.0f} {unit}"
            n /= 1024
        return f"{n:.1f} TB"


# ══════════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = DuplicateImageCleaner()
    app.mainloop()
