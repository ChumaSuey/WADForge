# WADForge — Final Fix Worklog 2

**Date:** 2026-11-30
**Version:** 0.9.0
**Status:** ✅ Window/taskbar icon added, verified, and release rebuilt
**Related:** [`worklogfinalfix.md`](worklogfinalfix.md) — the main pre-release fix worklog

This second worklog covers the application icon work done after the 0.9.0 release pass,
plus the final release record (artifacts, hashes and verification) so the whole state of
the project is documented in one place.

---

## 1. The icon problem

The executable already had a custom **file** icon, because `build_windows.ps1` passes
`--icon assets\wadforge.ico` to PyInstaller. That flag only embeds an icon in the `.exe`
resource table; it does **not** set the icon of the Tk window.

Tk draws its own default window icon unless the application calls `iconbitmap` /
`iconphoto`, so the title bar (and taskbar button) showed Tk's default red circular icon
instead of the WADForge mark — exactly what the screenshot in the report showed.

## 2. What was implemented

### 2.1 `main.py`

Three small helpers were added (all optional and fail-safe):

- **`_asset_path(relative)`**
  Resolves bundled assets in both modes:
  - source run → folder containing `main.py` (`assets/…`);
  - PyInstaller one-file exe → `sys._MEIPASS` extraction folder (`assets/…`).

- **`set_app_icon(root)`**
  Applies the icon in this order:
  1. `root.iconphoto(True, PhotoImage(file="assets/wadforge.png"))` — cross-platform
     (Tk 8.6+), also used by Linux. The `PhotoImage` is stored on the root
     (`root._wadforge_icon`) so Tk cannot garbage-collect it.
  2. `root.iconbitmap(ico_path)` — Windows per-window icon, using the multi-size ICO
     (16–256 px) for the sharpest title-bar/taskbar rendering.
  3. `root.iconbitmap(default=ico_path)` — makes the Settings and Hotkeys dialogs inherit
     the same icon.

  Every call is wrapped in `try/except`, so a missing asset or an unsupported platform
  simply leaves Tk's default icon in place. Nothing else in the app is affected.

- **`set_windows_app_id()`**
  Calls `SetCurrentProcessExplicitAppUserModelID("Chuma.WADForge")` on Windows only
  (guarded by `os.name == "nt"` and `try/except`). This gives the source run a stable
  taskbar identity instead of being grouped under `python.exe`.

### 2.2 Build scripts

- **`build_windows.ps1`**
  Added the runtime assets to the bundle:

  ```powershell
  --add-data "$Root\assets\wadforge.ico;assets"
  --add-data "$Root\assets\wadforge.png;assets"
  ```

  Without these, the frozen exe would start correctly but the title bar would still be
  blank because the `.ico`/`.png` would not exist inside the one-file archive.

- **`build_linux.sh`**
  Bundles the PNG (and ICO) with `--add-data "assets/wadforge.png:assets"` and now
  `cd`s to its own directory first, so the build works no matter where it is launched
  from.

### 2.3 Changelog

`CHANGELOG.md` now says the application icon covers the **window, taskbar and
executable**, not just the exe file.

## 3. Verification (how we know it is really the new icon)

The default Tk icon and our icon are both non-null `HICON` handles, so "an icon is set"
is not enough. We extracted the actual window icon through Win32 and rendered it:

1. Start the app (source and frozen exe).
2. Read `WM_GETICON` / `GCLP_HICON` from the real top-level window handle.
3. Draw the returned `HICON` into a 32-bit DIB with `DrawIconEx`.
4. Save the pixels as PNG and inspect them.

Results:

- **Source run (`python main.py`):** window icon extracted successfully; the rendered
  image is the dark rounded-square WADForge mark (purple "W", blue underline,
  checkerboard strip) — not Tk's red default icon.
- **Frozen exe:** both `assets\wadforge.ico` and `assets\wadforge.png` are present inside
  the PyInstaller archive; the extracted window icon is the same WADForge mark; window
  title is `WADForge 0.9.0 - Quake/HL Texture Manager`.
- Dominant colours in the extracted icon match the artwork background `(30, 30, 46)`,
  confirming it is our image.
- Clean-room launch from an empty folder still writes **no `config.json`** to the working
  directory (settings remain in `%APPDATA%\WADForge`).

## 4. Linux / macOS behaviour

- **Linux (X11):** `iconbitmap` with an ICO raises `TclError` and is silently skipped;
  `iconphoto` with the PNG sets `_NET_WM_ICON`, so KDE, XFCE, MATE, Cinnamon, i3 and
  similar window managers show the icon in the title bar and taskbar.
- **GNOME / Wayland:** the icon property is still set, but GNOME identifies applications
  by `.desktop` file/AppID, so the Dash may show a generic icon. A native `.desktop` file
  with `Icon=wadforge` would be needed for that; it is a packaging step, not an app bug.
- **macOS:** a plain `python main.py` process keeps the Python Dock icon; a proper `.app`
  bundle with `Info.plist` would be required. Not relevant for the Windows-first
  Slipseer release.

## 5. Risk assessment

- **Cosmetic only.** No WAD parsing, packing, export, conversion, config or file I/O logic
  was touched.
- Every icon call is optional; a missing/invalid asset degrades to today's behaviour.
- The only behavioural side effect is the Windows AppUserModelID, which changes taskbar
  grouping. It is Windows-only, guarded, and can be removed without affecting the icon.
- The bundle grows by ~27 KB (the two asset files).

## 6. Release artifacts

| File | Size | SHA-256 |
|---|---|---|
| `build_output\WADForge.exe` | 29,243,030 B | `9479EBE44620C14CE294CC3120AF7F8144B7768077C3B63650E09D2FAA5B874B` |
| `release\WADForge-0.9.0-win64.zip` | 28,970,238 B | `D17C1BBC71B9E3D4D6DFED1349DCC27C7857411C4CC54392BFD10179028950E0` |

Executable metadata: `FileVersion 0.9.0`, `ProductVersion 0.9.0`,
`FileDescription "WADForge - Quake/HL Texture Manager"`, `CompanyName "Chuma"`.

Release zip contents (and nothing else):

- `WADForge.exe`
- `README.md`
- `LICENSE`
- `CHANGELOG.md`

No `config.json`, no `__pycache__`, no test WADs, no personal workspace paths.

## 7. Complete 0.9.0 state (summary of `worklogfinalfix.md`)

Everything from the first worklog is implemented and verified:

- Preview no longer crashes on RGB/JPEG/TGA/CMYK images.
- WAD3 packs 1-bit, LA, `I;16` and CMYK inputs.
- All five action buttons remain visible from 950×600 to 1920×1080.
- Packing refuses non-WAD and format-mismatch targets; atomic saves with `.bak`.
- Sorting mixed name/resolution values no longer raises.
- Config lives in `%APPDATA%\WADForge` with migration and `WADFORGE_CONFIG_DIR`.
- Auto-refresh preserves selection/preview; "move to end" survives refreshes.
- Palette-correct WAD2↔WAD3 conversion.
- Corrupt-WAD guards and export name sanitising.
- GIF import, Delete-key context guard.
- Docs, MIT `LICENSE`, `requirements.txt`, `CHANGELOG.md`, version metadata, icon,
  `build_windows.ps1`, and a test suite.

Test status: **30 tests + 37 subtests passed** (`python -m pytest tests -q`).
Build status: **exit code 0**, bytecode in the exe matches the fixed source.

## 8. Still on the roadmap (P2, not blockers)

- GoldSrc transparency: `{` textures / palette index 255, source alpha preservation.
- Custom Quake palette loading for WAD2 mods.
- Power-of-two dimension warnings/enforcement.
- Preserving duplicate lump names from Wally-generated WADs.
- Single-instance lock to prevent two editors writing the same WAD.
- Code signing to reduce Windows SmartScreen warnings.

## 9. Notes for the repository

- `build_output/`, `release/`, `build_temp/`, `*.spec`, `config.json`, `*.wad` and
  `__pycache__` are ignored; the tracked `__pycache__/*.pyc` files were removed from the
  index.
- The icon artwork lives in `assets/wadforge.ico` (16–256 px) and
  `assets/wadforge.png` (256 px).
- Window icon: `main.set_app_icon()`; executable icon: `--icon` in `build_windows.ps1`.

---

*Release 0.9.0 is ready for a Slipseer upload. The only external caveat is that the exe
is unsigned, so Windows SmartScreen may ask for "More info → Run anyway" on first launch.*
