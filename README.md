# Duplicate Image Cleaner 🖼️
A desktop Python application that scans any folder (and all subfolders) for
duplicate images using **perceptual hashing**, shows them in a scrollable
thumbnail grid, and lets you safely delete the duplicates while always
protecting the best-quality copy.

---

## Folder Structure
```
duplicate_image_cleaner/
├── main.py           ← Full application (single-file, ~400 lines)
├── requirements.txt  ← Python dependencies
└── README.md         ← This file
```

---

## Requirements
| Software | Minimum version |
|---|---|
| Python | 3.8+ |
| Pillow | 10.0+ |
| ImageHash | 4.3+ |
| Tkinter | Built-in with Python |

---

## Installation (Step-by-step)

### 1 — Clone or download
```bash
# If you have git:
git clone <repo-url>
cd duplicate_image_cleaner

# Or just download and unzip, then open a terminal in the folder.
```

### 2 — (Recommended) Create a virtual environment
```bash
python -m venv venv

# Windows:
venv\Scripts\activate

# macOS / Linux:
source venv/bin/activate
```

### 3 — Install dependencies
```bash
pip install -r requirements.txt
```

### 4 — Run the app
```bash
python main.py
```

---

## How to Use

1. **Browse** — Click "📁 Browse" and pick any folder on your system.
2. **Scan** — Click "🔍 Scan". A progress bar shows hashing progress.
3. **Review** — Duplicate groups appear as cards with thumbnails.
   - The **★ KEEP** badge (green) marks the highest-resolution / largest-file image.
   - All others are labelled **DUPLICATE** (red).
4. **Select** — Tick the checkbox(es) under images you want to delete.
   - "✓ Mark Dups" in each card auto-selects all duplicates in that group.
   - "☑ Mark All" / "☐ Unmark All" in the toolbar operates globally.
5. **Preview** — Click any thumbnail to open a full-size preview window.
6. **Paginate** — If more than 200 groups are found, use **◀ Prev 200** /
   **Next 200 ▶** to page through them.
7. **Delete** — Click "🗑 Delete Selected". A confirmation dialog appears,
   then a deletion progress bar shows elapsed time and file count.

---

## How Duplicate Detection Works

### Perceptual Hashing (pHash)
Unlike MD5/SHA which only match *identical* bytes, perceptual hashing
converts every image to a compact fingerprint of its *visual content*:

```
Image → Resize to 32×32 grey → DCT → Extract top-left 8×8 coefficients
     → Compare each value to the median → 64-bit binary hash
```

Two images are considered **duplicates** if their hash distance ≤ 10
(configurable via `SIMILARITY_THRESHOLD` in `main.py`).

This means it finds duplicates even when:
- Filenames are completely different
- One image is slightly cropped or resized
- JPEG compression levels differ
- One was saved in a different format (e.g., PNG vs JPG)

### "Best Image" Selection
Within each duplicate group, the image ranked **#1** (shown with ★ KEEP) is
the one with the highest `width × height` pixel count. If resolutions tie,
the largest file size wins.

---

## Configuration (edit top of `main.py`)

| Constant | Default | Effect |
|---|---|---|
| `HASH_SIZE` | 8 | Hash precision; higher = stricter matching |
| `SIMILARITY_THRESHOLD` | 10 | Max hash distance; lower = stricter |
| `PAGE_SIZE` | 200 | Duplicate groups shown per page |
| `THUMB_SIZE` | (130, 130) | Thumbnail pixel size in grid |

---

## Performance Tips
- The scanner uses a **background thread** so the UI stays responsive.
- Thumbnails are **cached** in memory — you won't reload the same image twice.
- For 10,000+ images, expect 30–120 seconds for the initial hash scan
  (one-time cost; subsequent runs could be made faster by caching hashes
  to a local SQLite DB — a good next enhancement).
- The fuzzy-merge step (comparing hash pairs) is O(n²) but fast in practice
  because hash comparison is a simple XOR bit-count operation.

---

## Error Handling
| Situation | Behaviour |
|---|---|
| Corrupt / unreadable image | Silently skipped; printed to console |
| Permission denied | Silently skipped |
| Deletion fails (locked file) | Reported in post-deletion summary dialog |
| No images in folder | "No images found" status message |
| No duplicates found | "No duplicates found 🎉" message in grid |

---

## License
MIT — free to use, modify, distribute.
