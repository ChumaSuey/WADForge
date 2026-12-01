# WADForge — Documentation

**Version:** V2.0 (build 2.0.0)

## Overview

WADForge is a GUI tool for managing texture archives for GoldSrc (Half-Life) and idTech 2 (Quake) engines. It lets you pack images into WAD files, extract textures from existing WADs, and perform operations like renaming, deleting, replacing, and format conversion.

---

## Installation

### Requirements

- Python 3.9 or newer
- Pillow 9.1+ (`pip install -r requirements.txt`)
- send2trash (`pip install -r requirements.txt`)
- tkinter (included with Python on Windows; `python3-tk` on Linux)

### Running

```bash
pip install -r requirements.txt
python main.py
```

Or run the prebuilt `WADForge.exe` (no Python required).

Settings are stored in `%APPDATA%\WADForge\config.json` (on Linux/macOS: `~/WADForge/config.json`). The file is created on the
first save; on first launch an older `config.json` next to the executable (if any) is
migrated automatically. See `templateconfig.json` for the expected format. Set the
`WADFORGE_CONFIG_DIR` environment variable to use a portable config folder.

### Testing

```bash
python -m pytest tests -q
```

---

## Interface Layout

```
┌──────────────────────────────────────────────────────────────────┐
│ WADForge V2.0   [⌨ Hotkeys] [↔ Convert] [☰ Console] [⚙ Settings]│
├──────────────────────────────────────────────────────────────────┤
│ Workspace Folder: [_____________] [Browse]                       │
│ Target WAD File:  [_____________] [Select] [New] [Clear] [⚡]    │
│ WAD Format: [WAD2 ▼]  (WAD2=Quake, WAD3=Half-Life)  [Refresh (F5)]│
├────────────────┬────────────────────┬────────────────────────────┤
│Workspace Images│ Target WAD Textures│     Texture Preview        │
│ ┌────────────┐ │ [Filter: ______]   │  ┌───────────────────────┐ │
│ │ file1.bmp  │ │ ┌────────────────┐ │  │                       │ │
│ │ file2.png  │ │ │ TEX_NAME       │ │  │   Preview +           │ │
│ │ ...        │ │ │ WALL01         │ │  │   zoom controls       │ │
│ └────────────┘ │ │ ...            │ │  └───────────────────────┘ │
│[Select] [Clear]│ └────────────────┘ │ [−] [Fit] [+] [1:1]  info │
│                │                    │ Name / Resolution / Source │
│                │                    │ [Rename] [Duplicate]       │
│                │                    │ [Delete] [Export] [Replace]│
├────────────────┴────────────────────┴────────────────────────────┤
│ [Pack Selected Textures]  ████████████████░░░░░░░░░░ 60%         │
├──────────────────────────────────────────────────────────────────┤
│ ☰ Console — Execution Log / Warnings                   [Clear]   │
└──────────────────────────────────────────────────────────────────┘
```

The action buttons in the preview panel are **context-aware** — only buttons that apply to your current selection are shown. The always-visible context label above them says whether they act on disk or inside the open WAD. The **Convert Format** button lives in the header bar.

---

## Panels

### Workspace Images (left panel)

Shows all supported image files in your workspace folder. Columns: filename, texture name, resolution, format, and validation status.

- **Filter**: Type in the filter box to search by filename or texture name.
- **Select All / Clear Selection**: Quick-select or deselect all workspace entries.
- **Browse** button auto-saves your workspace path to your settings file.
- **Validation status** is color-coded and centered (see [Status Messages](#status-messages)).

### Target WAD Textures (middle panel)

Shows all texture entries inside the currently loaded WAD file. Columns: texture name, resolution, and byte size.

- **Filter**: Type in the filter box to search by texture name in real-time.
- Click a column header to sort by that column.
- The loaded WAD format and texture count is shown in the panel title (e.g., "Target WAD Textures — WAD2 loaded (5 textures)").
- Convert format is now in the header bar (**↔ Convert**).

### Texture Preview (right panel)

Displays the selected texture with:
- **Checkerboard background** to visualize transparency.
- **Zoom controls**: `−` / `Fit` / `+` / `1:1` — the Fit button is clickable to re-fit at any time.
- **Ctrl + Mouse Wheel** zooms in/out (hint shown in the zoom bar when an image is loaded).
- **Pixel info**: X, Y coordinates and RGBA/index values under the cursor.

---

## Action Buttons

The five buttons below the preview are **context-aware**. They appear or hide based on what you have selected; their short labels act on the item described by the context label above them.

### Single Workspace File Selected

| Button     | Action |
|------------|--------|
| Rename | Renames the file on disk (preserves extension) |
| Duplicate | Copies the file to a new filename (auto-suggests "X - Copy.ext" or "X - Copy (2).ext") |
| Delete | Deletes the file from the workspace folder (with confirmation) |

### Multiple Workspace Files Selected

| Button     | Action |
|------------|--------|
| Delete | Deletes all selected files from the workspace (with confirmation) |

### Single WAD Texture Selected

| Button         | Action |
|----------------|--------|
| Rename | Renames the texture entry inside the WAD (max 15 characters) |
| Delete | Removes the texture lump from the WAD (with confirmation) |
| Export | Saves the decoded texture as BMP or PNG to a chosen location |
| Replace | Opens a file dialog; replaces the texture's pixel data with an external image (must have the exact same dimensions — the dialog title shows the required size) |

### Multiple WAD Textures Selected

| Button         | Action |
|----------------|--------|
| Delete | Removes multiple texture lumps from the WAD (with confirmation) |
| Export | Bulk-exports all selected textures to a chosen folder in your default format |

### No Selection

All buttons are hidden. A label shows "Select an image to get started".

---

## Status Messages

The workspace panel's **Status** column validates each image before packing:

| Status | Meaning |
|--------|---------|
| `Ready` | Valid, no issues |
| `Ready (Liquid Anim)` | Valid, detected as animated liquid texture |
| `WARN: Name truncated.` | Filename exceeded 15 chars, texname was trimmed |
| `WARN: Texture over 512px.` | Dimensions > 512px (may impact performance) |
| `CONFLICT: Duplicate of '{texname}'` | Two files resolve to the same 15-char texture name slot |
| `ERR: Texture exceeds 4096px.` | Dimensions above the 4096 px safety limit |
| `ERR: Dimensions not divisible by 16.` | Width or height not a multiple of 16 |
| `ERR: Empty alpha key name.` | Filename filtered down to empty string |
| `ERR: {message}` | Corrupted or unreadable image |

Warnings (yellow) don't block packing. Errors (red) and conflicts (yellow, blocked) do.

---

## Packing Textures

1. Set your **workspace folder** to a directory containing your source images (Browse auto-saves).
2. Open or create a **target WAD file**.
3. Choose the desired **WAD Format** (WAD2 or WAD3).
4. Select images in the workspace panel (multi-select with Ctrl/Cmd+click or Shift+click).
5. Click **Pack Selected Textures**.
6. The progress bar shows compilation status. Each image is compiled into a 4-level mipmapped MipTex lump with proper palette handling.

If a selected texture's name already exists in the WAD, a dialog asks how to proceed: **Overwrite All** (replace the existing texture's data), **Skip Existing** (leave those textures untouched), or **Cancel** (abort the pack). The log distinguishes **"Added new texture"** from **"Updated existing texture"**.

**Target safety.** WADForge never overwrites a file that is not a WAD. If the target
exists but is corrupt/foreign, packing aborts with an error. If its real format differs
from the dropdown, the dropdown is switched to match the file before packing. Every
successful save writes atomically and keeps the previous file as `<name>.wad.bak`.

---

## Exporting Textures

### Single Export

Select one WAD texture and click **Export**. A file dialog lets you choose the location and format (BMP or PNG).

### Bulk Export

Select multiple WAD textures and click **Export**. Choose a destination folder — all textures are saved there in your default format (set in Settings). File names are sanitised (path separators are replaced) and existing files in the folder are overwritten.

---

## Replacing Textures

1. Select a WAD texture and click **Replace**.
2. The file dialog title shows the required dimensions (e.g., "must be 256x256").
3. Choose a replacement image file.
4. A confirmation prompt appears — confirm to proceed.
5. If the image dimensions match the texture, the pixel data is swapped in-place.

**Important**: The replacement image must have the **exact same width and height** as the texture being replaced. The file dialog title tells you the expected size before you pick a file.

---

## Renaming / Deleting

- **Workspace side**: Rename, Duplicate, and Delete operate on physical files on disk. Deleted files are **moved to the Recycle Bin** rather than permanently erased. Previewing a file does **not** lock it — the preview loads an in-memory copy, so you can rename/delete it (or edit it externally) while it is selected.
- **WAD side**: Rename and Delete operate on texture entries inside the loaded WAD archive. **WAD deletions are permanent** — confirmation dialogs make this clear. A `.bak` copy of the previous WAD is kept next to it after every save.
- **WAD inline rename**: Press **F2** or **double-click** a texture row in the Target WAD list to rename it in place (or use the **Rename** button). **F2** on a workspace file opens the Rename File dialog.
- All destructive operations show a confirmation dialog.
- The context label above the buttons states whether they act on disk or inside the WAD.
- **Delete key** triggers deletion for the currently selected texture, but never while the focus is in a text field, combobox or list box.

---

## Settings

Click **⚙ Settings** in the header bar to open the settings dialog.

### Export Format

Choose **BMP** or **PNG** as the default format for:
- **Bulk exports** — always uses this format
- **Single exports** — the file dialog defaults to this format (you can still change it per-export)

### Default WAD Format

Choose **WAD2** or **WAD3** as the default format used when creating **new** WAD files (and the initial format shown when no WAD is loaded). Files you open are detected automatically, and the format dropdown always matches the loaded file's magic.

### List Ordering

Two dropdowns control how the texture lists are ordered after a rename:

| Setting | Option | Effect |
|---------|--------|--------|
| Renamed workspace files at the end of the List | No — keep alphabetical | Workspace files are always sorted by name; renamed files slot into alphabetical position |
| Renamed workspace files at the end of the List | Yes — move to end (Wally) | After renaming a workspace file, it is moved to the end of the list |
| Renamed WAD textures at the end of the List | No — keep alphabetical | The WAD texture list is always sorted by name; renamed textures slot into alphabetical position |
| Renamed WAD textures at the end of the List | Yes — move to end (Wally) | Renamed textures jump to the end of the list (Quake/GoldSrc lump order is meaningless, so this is safe) |

Ordering is a display preference for the workspace list; the "move to end" placement is
remembered for the session and survives refreshes. Renaming a WAD texture also moves that
lump to the end of the file's directory table when it is saved, which is harmless because
Quake/GoldSrc lump order is not significant.

### Workspace

Browse auto-saves your workspace folder path. The Settings dialog provides a **Restore Default Workspace** button to reset it to the application directory.

### Quick WAD Loading

The **⚡ Quick Load** button in the WAD row remembers the last WAD you opened or created and reloads it instantly. The Settings dialog provides a **Clear Quick WAD Loading** button to erase the stored path. Useful for clearing stale or moved files.

Settings are persisted to `%APPDATA%\WADForge\config.json` (atomically) and survive restarts. Save failures are logged to the console. Set `WADFORGE_CONFIG_DIR` to use a portable folder instead.

---

## Console Log

The console log is hidden by default for a cleaner interface. Click **☰ Console** in the header bar to show/hide it.

- Log entries are color-coded: white (info), yellow (warning), red (error), green (success).
- Click **Clear Log** to reset the console.
- The log accumulates messages even when hidden.
- Configuration save failures are logged here.

---

## WAD Format Conversion

The **↔ Convert** button in the header bar toggles between WAD2 and WAD3 for the loaded WAD:

- **WAD2 → WAD3**: Each texture keeps its Quake palette indices and gets the standard Quake 256-colour palette embedded, so colours render correctly in GoldSrc.
- **WAD3 → WAD2**: Each texture is decoded with its embedded palette, re-quantised to the Quake hardware palette, and rebuilt with fresh mipmaps. Some colour precision is lost because the Quake palette is smaller than a per-texture palette.
- The conversion is **palette-correct, not byte-identical**: a WAD2 → WAD3 → WAD2 round-trip produces a valid, visually equivalent WAD but not the exact same bytes.
- A confirmation dialog asks before saving, as the WAD file is overwritten (a `.bak` is kept).
- If no WAD is loaded, a warning dialog reminds you to open one.

---

## Supported Image Formats

### Import (Pack)
- BMP, PNG, TGA, PCX, JPEG, GIF

### Export
- BMP, PNG

---

## WAD2 vs WAD3

| | WAD2 | WAD3 |
|---|---|---|
| **Engine** | Quake (idTech 2) | Half-Life (GoldSrc) |
| **Palette** | Global Quake hardware palette | Per-texture embedded palette |
| **Type byte** | `0x44` | `0x43` |
| **Magic** | `WAD2` | `WAD3` |

When packing textures in WAD2 mode, colors are automatically remapped to the Quake hardware palette. WAD3 mode preserves custom palettes (embedded directly in each lump).

---

## Configuration File

`config.json` stores your preferences in `%APPDATA%\WADForge\config.json` (on Linux/macOS:
`~/WADForge/config.json`; created on the first save). See `templateconfig.json` for a clean
reference. Each user has their own; the file is git-ignored. Set `WADFORGE_CONFIG_DIR` to
keep the config in a custom folder (for example next to the executable for a portable
install). An older `config.json` next to the executable is migrated automatically on first
launch.

```json
{
    "workspace_dir": ".",
    "export_format": "bmp",
    "last_wad_path": "",
    "wad_texture_order": "alphabetical",
    "workspace_order": "alphabetical",
    "wad_format": "WAD2"
}
```

- **workspace_dir**: Default workspace folder path (auto-saved on Browse).
- **export_format**: `"bmp"` or `"png"` — default export format.
- **last_wad_path**: Path of the most recently opened or created WAD, used by the ⚡ Quick Load button.
- **wad_texture_order**: `"alphabetical"` or `"end"` — how renamed WAD textures are ordered in the list (see List Ordering).
- **workspace_order**: `"alphabetical"` or `"end"` — how renamed workspace files are ordered in the list (see List Ordering).
- **wad_format**: `"WAD2"` or `"WAD3"` — default format for new WAD files (see Default WAD Format).

If the file is missing or corrupted, sensible defaults are used and the app runs normally.

---

## Known Limitations

- WAD2 textures always use the standard Quake palette; loading a custom palette file is not supported yet.
- GoldSrc transparency (`{` textures / palette index 255) and source alpha channels are not written; alpha is flattened on import.
- Power-of-two dimensions are not enforced (16-alignment is); textures above 512 px pack with a warning, up to 4096 px.
- WADs containing duplicate lump names (some Wally output) are collapsed to one entry when loaded and re-saved.
- One instance at a time is recommended; there is no file locking between concurrent instances.

---

## Tips

- **Hover over any action button** to see a tooltip explaining what it does.
- **F5** refreshes all panels (workspace, WAD contents, and preview).
- **F2** renames the selected item (opens the inline editor for WAD textures, the Rename File dialog for workspace files).
- **Delete key** deletes the currently selected texture/entry (not when focused on a text field).
- **Ctrl + Mouse Wheel** zooms the preview canvas in/out — the same gesture on Windows and Linux. (On Linux/X11 the wheel arrives as Button-4/Button-5 press events, which WADForge binds as well, so nothing extra is required.)
- **Double-click** a workspace image to open it in your system image viewer.
- **⌨ Hotkeys** button in the header bar displays all keyboard shortcuts in a reference dialog.
- **⚡ Quick Load** reloads the last WAD you worked on in one click; clear stale paths via Settings.
- **Click the Fit button** in the zoom bar to re-fit the texture to the canvas at any time.
- The **status column** warns you about naming conflicts, truncation, or resolution issues before packing.
- WAD loaded status is shown in the **Target WAD Textures** title bar — e.g., "WAD2 loaded (12 textures)".
- Use the **filter bar** in both panels to quickly find specific images or textures.
- The previous version of a WAD is saved as `<name>.wad.bak`; rename it back if you need to undo a destructive operation.
