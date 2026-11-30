# WADForge — Final Fix Worklog

**Status:** Open — fixes not yet applied
**Scope:** Pre-release checkup for publishing WADForge on Slipseer
**Repo:** `C:\Users\luism\PycharmProjects\WADForge`
**Files:** `main.py`, `GUI.py` (~1,998 lines), `backend.py` (659 lines), `README.md`, `Documentation.md`, `build_linux.sh`, `templateconfig.json`
**Stack:** Python 3.9+ syntax, tkinter/ttk, Pillow 12.1.0, send2trash — Windows-first
**Build state:** `build_output/WADForge.exe` is bytecode-identical to the current source (verified) — but it contains every bug below, so it must be rebuilt after the fixes.

---

## 0. Index of fixes

### P0 — Release blockers (fix before publishing)

| ID | Fix | Primary file(s) | State |
|----|-----|-----------------|-------|
| P0-1 | Preview crashes on RGB/CMYK images (`bad transparency mask`) | `GUI.py:1453-1461` | ☐ |
| P0-2 | WAD3 packing fails for 1-bit / LA / I;16 / CMYK while listed as "Ready" | `backend.py:566-618`, `287-320` | ☐ |
| P0-3 | Action buttons get zero size / are clipped at common window sizes | `GUI.py:404-518` | ☐ |
| P0-4 | Packing can destroy a non-WAD file or mix WAD2/WAD3 lumps | `backend.py:620-657` | ☐ |
| P0-5 | Column sorting raises `TypeError` on mixed values | `GUI.py:1981-1998` | ☐ |
| P0-6 | `config.json` is read/written in the process CWD | `backend.py:17,23-25` | ☐ |

### P1 — Should fix in the same release

| ID | Fix | Primary file(s) | State |
|----|-----|-----------------|-------|
| P1-7 | Auto-refresh wipes selection and preview | `GUI.py:937-982` | ☐ |
| P1-8 | Non-atomic saves; no backup; possible truncated config | `backend.py:207-232, 99-100` | ☐ |
| P1-9 | WAD2↔WAD3 conversion colours are misleading/gray (docs claim lossless) | `backend.py:541-564` | ☐ |
| P1-10 | Malformed/hostile WAD can freeze or blow memory; export path traversal | `backend.py:181, 367-390, 502-512` | ☐ |
| P1-11 | GIF advertised but not supported | `README.md:26`, `Documentation.md:261`, `backend.py:260`, `GUI.py:1792` | ☐ |
| P1-12 | Delete key fires while focus is in a combobox/entry | `GUI.py:1645-1651` | ☐ |
| P1-13 | Workspace "move to end" ordering doesn't survive refresh | `GUI.py:950-982` | ☐ |
| P1-14 | Docs drift + repo hygiene (LICENSE, requirements, tracked `__pycache__`) | multiple | ☐ |

### P2 — Optional / post-release

| ID | Improvement |
|----|-------------|
| P2-15 | GoldSrc alpha: index 255 transparency, `{` prefix |
| P2-16 | Custom Quake palette loading |
| P2-17 | Power-of-two warning; clearer >512 px handling |
| P2-18 | Preserve lump-name case for GoldSrc tools (verify first) |
| P2-19 | Preserve duplicate lump names from Wally-made WADs |
| P2-20 | Bulk-export overwrite confirmation; missing `parent=` on pack dialogs |
| P2-21 | Cache the loaded WAD for preview; clamp 8× zoom memory |

### Release engineering (R)

| ID | Task | State |
|----|------|-------|
| R-1 | Add `LICENSE` (MIT), `requirements.txt`, `CHANGELOG` | ☐ |
| R-2 | Untrack `__pycache__`; ignore `build_output/`, `build_temp/`, `*.spec` | ☐ |
| R-3 | Add `__version__` + show in title/About; icon + Windows version resource | ☐ |
| R-4 | Add `build_windows.ps1`; keep `build_linux.sh` | ☐ |
| R-5 | Rebuild exe from fixed source and clean-room test | ☐ |
| R-6 | Release zip contains exe + README + LICENSE + changelog — **no `config.json`** | ☐ |

---

## 1. How this was verified (evidence base)

All testing ran against the real code with **no repo modifications**:

- Test scripts were piped to `python -` from `%TEMP%\wadforge_check` with `PYTHONDONTWRITEBYTECODE=1`, so no `.pyc` and no repo `config.json` writes.
- ~60 backend checks: pack→save→load→export round-trips for WAD2/WAD3, mip offset/size math, palette fidelity, conversion, rename/delete, duplicate names, malformed files, image modes, config handling, performance.
- Real Tk tests: app constructed through the same startup path (`main.enable_high_dpi_awareness()`), window mapped off-screen, dialogs monkeypatched, geometry measured at 1100/1366/1440/1600/1920 px.
- The shipped exe was inspected via PyInstaller archive readers: it bundles **Python 3.13 + Pillow 12.1.0**, and its `GUI`/`backend` bytecode matches the current source exactly.

Aggregate result: **52 passed, 4 failed, 4 warnings** on the backend suite (2 of the 4 failures were test artifacts and were re-verified as correct), plus GUI findings listed below.

### Verified baseline — do not regress

- WAD2/WAD3 magic, 32-byte directory records, type bytes `0x44`/`0x43`.
- Mip1–4 offsets and exact lump sizes; WAD3 = mips + 2-byte colour count + 768-byte palette.
- WAD2 output is **100% inside the Quake palette** (identical to an ideal palette quantise).
- WAD3 embedded-palette round-trip mean error 5.0 (max 13.3).
- `WAD2 → WAD3 → WAD2` is currently byte-identical.
- Rename truncates to 15 chars, updates the in-lump name, rejects duplicates.
- 512×512 compile ≈ 52 ms; 150-lump WAD load ≈ 1–13 ms.
- End-to-end GUI flows work: pack (all/overwrite/skip/cancel), single+bulk export, replace (with dimension check), WAD delete, inline rename, convert.

---

## 2. P0 — Release blockers

### P0-1 — Preview crashes on RGB/CMYK images

**Symptom.** Selecting a workspace image that is RGB, CMYK or another non-RGBA mode blanks the preview and raises:

```
ValueError: bad transparency mask
  GUI.py:1461  cb.paste(scaled_img, (0, 0), scaled_img)
```

**Repro.** Save an image as RGB PNG / RGB BMP / JPEG / RGB TGA / CMYK JPEG, select it in the workspace panel. Indexed (P-mode) images work, which is why the author's Aseprite pixel-art workflow masked it.

**Root cause.** `update_preview_display()` converts only `P` and `L` display images to RGBA (`GUI.py:1454-1455`). Everything else stays in its native mode, and Pillow's `paste()` accepts masks only in `1`, `L`, `LA`, `RGBA`, `RGBa` — an `RGB` or `CMYK` mask raises.

**Fix.** Always normalise the display image to RGBA before scaling/pasting (or paste without a mask when the source is opaque), preserving transparency for P/RGBA sources. Add a size guard (see P1-10) so a huge texture cannot allocate unbounded memory when converted.

**Acceptance.** Preview draws without exceptions for `P`, `L`, `LA`, `RGBA`, `RGB`, `CMYK`, `1`, `I;16` images; indexed transparency still honours `tRNS`.

**Note.** The shipped exe bundles Pillow 12.1.0, so it has this bug too.

---

### P0-2 — WAD3 packing fails for valid image modes

**Symptom.** Packing 1-bit BMP/PNG, LA, `I;16` or CMYK images into a **WAD3** WAD logs `Failed to compile texture lump ...: image has wrong mode`, yet the workspace list shows the file as **Ready**.

**Repro.**
```python
Image.new("1", (32, 32), 1).save("one.bmp")
backend.compile_image_to_miptex("one.bmp", "m", "WAD3")   # ValueError
backend.scan_workspace_images(folder)                     # files listed as Ready
```

**Root cause.** In `compile_image_to_miptex`, the non-WAD2 branch calls `img.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)` (`backend.py:584`). Pillow only allows RGB/L sources for adaptive palette conversion. WAD2 works because it converts to RGB first.

**Fix.** Normalise every non-P image to `RGB` (or `RGBA` if alpha is implemented later) before palettising, for both formats. Keep P-mode pass-through for WAD3. Optionally have `scan_workspace_images` probe decodability so a file is never "Ready" if it cannot compile.

**Acceptance.** Every mode above compiles in both WAD2 and WAD3, and the decoded result matches the source dimensions.

---

### P0-3 — Action buttons get zero size / are clipped

**Symptom.** The preview panel's action buttons become invisible or unusable depending on window size.

**Measurements** (DPI-aware, Tk scaling 1.668):

| Window | Preview pane | Ops frame | Buttons |
|--------|--------------|-----------|---------|
| 1100×700 | 248 px | 1×1 | all five unmapped |
| 1366×730 | 335 px | 1×1 | all five unmapped |
| 1440×800 | 365 px | 355 px | all five unmapped |
| 1600×900 | 398 px | 388 px | Replace unmapped |
| 1920×991 | 508 px | 498 px | all fit; Replace 94 px (row needs 507 px) |

**Root cause.** Two independent problems:
1. `preview_frame` (expanding canvas) is packed **before** the fixed zoom/meta/ops rows, so when the panel is short the fixed rows are starved to 0 px (classic Tk pack ordering issue).
2. A single row of five long-labelled buttons needs ~507 px; the preview pane is ~250–400 px below 1920 px width.

**Fix.** Restructure the preview panel so fixed sections always get space (grid with row weights, or pack the bottom sections with `side=BOTTOM` before the expanding canvas). Use a two-row button layout (Rename/Duplicate/Delete, then Export/Replace) or shorter labels, and give the preview pane a sensible minimum width. Re-check the zoom row and metadata labels for the same starvation.

**Acceptance.** All applicable buttons are visible, the correct labels, and clickable at 1100×700, 1366×768, 1440×900, 1600×900 and 1920×1080, at 100% and 125% scaling, for workspace single/bulk and WAD single/bulk selections.

---

### P0-4 — Packing can destroy or corrupt the target

**Symptom A — silent destructive overwrite.** `pack_textures_to_wad()` wraps `WadFile.load()` in `try/except` and starts a fresh WAD on any failure, then saves over the target. Pointing at a text file replaces it with a WAD.

**Symptom B — mixed/corrupt format.** Packing into an existing WAD3 file while the dropdown says WAD2 rewrites the magic to `WAD2` but leaves existing lumps at type `0x43`; new lumps get `0x44`. Reverse case likewise. This happens when a path is typed into the editable Target WAD entry without refreshing.

**Root cause.** `backend.py:623-628` swallows load errors, and `backend.py:625` unconditionally sets `wad.magic = wad_format` without checking the file's real format.

**Fix.**
- Never swallow load errors. If the target exists and is non-empty:
  - it must have WAD2/WAD3 magic, otherwise abort with a clear error and leave the file untouched;
  - if its magic differs from the selected format, abort or convert explicitly (with confirmation); never silently rewrite magic;
  - use the existing file's magic/type byte for new entries unless a conversion was confirmed.
- Create a new WAD only when the path does not exist or is a 0-byte file.

**Acceptance.** Text file / random bytes / empty file / missing file / mismatched WAD2↔WAD3 targets are all handled without data loss; a normal repack still works; a WAD3 file stays WAD3.

---

### P0-5 — Column sorting raises `TypeError`

**Symptom.** Clicking the Texture Name header with `123` + `abc`, or Resolution with `Unknown` + `64x64`, raises a Tk callback exception and the sort does nothing:

```
TypeError: '<' not supported between instances of 'str' and 'int'
```

In the windowed exe there is no console, so it fails silently.

**Repro.** WAD containing a lump named `123`, one named `abc`, and one short/corrupt lump (resolution `Unknown`); call `sort_tree(tree, "name"/"res", False)`.

**Root cause.** `get_sort_key()` returns a bare `int` for digit strings and `WxH` values and a bare `str` otherwise, so mixed rows cannot be compared.

**Fix.** Return `(type_rank, value)` keys (e.g. numeric rows `(0, int)` first, text rows `(1, lowercase_string)`), preserving numeric and area-based resolution sorting. Toggle direction as before.

**Acceptance.** Toggling every column on both trees never raises, including mixed and `Unknown` values.

---

### P0-6 — Config lives in the process CWD

**Symptom.** Settings are written to `os.getcwd()`, so they are lost (or silently unwritable) when the exe is launched from a shortcut, terminal, Program Files, a Linux `.desktop` file, etc. "Restore Default Workspace" also sets the workspace to the CWD.

**Evidence.** `backend.CONFIG_FILE = "config.json"` (`backend.py:17`) and `get_executable_dir()` returns `os.getcwd()` (`backend.py:23-25`); `build_output/config.json` existed next to the exe with the author's personal paths.

**Fix.** Use `%APPDATA%\WADForge\config.json` (create the folder), with an exe-dir fallback when APPDATA is unavailable; support frozen builds via `sys.frozen`/`sys.executable`. Migrate an existing `config.json` from the exe/CWD directory on first run. Keep `templateconfig.json` as the reference.

**Acceptance.** Config is created and read from APPDATA regardless of CWD; a read-only CWD still saves; existing settings migrate once; no personal paths ship.

---

## 3. P1 — Should fix in the same release

### P1-7 — Auto-refresh wipes selection and preview

Every 2 s `_auto_refresh_tick()` compares folder/WAD snapshots and calls `refresh_images()` / `refresh_wad(quiet=True, preserve_search=True)` when they change. Both rebuild the trees, which clears the selection and blank/restores the preview. This breaks the "save in Aseprite → see the change" loop.

**Fix.** Capture the selected filenames/names before rebuilding and restore them (and the preview) afterwards; keep the `_inline_edit_entry` guard. Avoid clearing the log.

**Acceptance.** With a file selected, touching the folder/WAD does not change the selection or preview.

---

### P1-8 — Non-atomic saves and no backup

`WadFile.save()` and `save_settings()` write directly to the destination. A crash or power loss mid-write corrupts the WAD/config.

**Fix.** Write to a temp file in the same directory, flush/fsync, `os.replace`. Keep a `.bak` (or timestamped backup) before destructive WAD operations (pack/rename/delete/convert). Ensure config saves never leave truncated JSON.

**Acceptance.** Simulated interruption leaves the original file intact; `.bak` exists after a destructive write.

---

### P1-9 — WAD2↔WAD3 conversion is misleading

- `WAD2 → WAD3` appends a **gray ramp** palette, so HL renders the texture grayscale.
- `WAD3 → WAD2` strips the palette without re-quantising; measured mean RGB error **165** (max 375).
- Docs claim "pixel data is untouched" and "`WAD2 → WAD3 → WAD2` is lossless".

**Fix (preferred).** Palette-correct conversion:
- `WAD2 → WAD3`: use the Quake palette as the embedded palette.
- `WAD3 → WAD2`: decode using the embedded palette, then re-quantise to the Quake palette and recompile.

If that is not implemented, gate both directions behind an explicit warning that colours are not converted, and update the docs. Note that making conversion palette-correct breaks the current byte-identical round-trip; adjust tests and docs accordingly.

**Acceptance.** Converted textures render with correct colours (within palette limits) or the user is explicitly warned; docs match actual behaviour.

---

### P1-10 — Malformed/hostile WAD robustness

- `num_lumps = 0xFFFFFFFF` triggers `MemoryError` (`backend.py:181`).
- A crafted lump with width/height 100000 allocates a 100000×100000 image (`backend.py:367-390`).
- Export joins the lump name into the output path, so a crafted name containing `..\` can escape the chosen folder (`backend.py:502-512`).

**Fix.** Cap `num_lumps` (e.g. 65,536), validate dimensions (e.g. 1…4096) and that all mip offsets/sizes fit inside the lump before decoding, and sanitise exported names (strip path separators). Show an error row/placeholder instead of freezing the UI.

**Acceptance.** All crafted files fail gracefully with a clear message; no huge allocations; export cannot write outside the target folder.

---

### P1-11 — GIF claim vs reality

README and Documentation list GIF import, but `SUPPORTED_EXTENSIONS` (`backend.py:260`) and `_compute_folder_snapshot()` omit `.gif`, while the Replace dialog accepts it (`GUI.py:1792`).

**Fix.** Add `.gif` to the scanner and snapshot lists (animated GIFs use the first frame) and test it — or remove GIF from the docs and the Replace filter. Prefer adding support.

**Acceptance.** A `.gif` in the workspace appears, validates, packs and previews; docs agree.

---

### P1-12 — Delete key fires in the wrong context

`_on_delete_key()` skips only four hard-coded entry widgets, so pressing Delete with the WAD-format combobox (or other text widget) focused deletes the selected texture.

**Fix.** Detect the focused widget by class (`TEntry`, `TCombobox`, `Text`, etc.) and return early.

**Acceptance.** Delete works from the trees; it never deletes while focus is in any text/combobox widget.

---

### P1-13 — Workspace "move to end" ordering doesn't persist

With `workspace_order = "end"`, `refresh_images()` calls the scanner with `sort_alpha=False`, which uses arbitrary `os.listdir` order; the rename-time "move to end" placement is lost on the next refresh (auto or F5).

**Fix.** Implement a stable session tail order (or persist it in config), or remove the option and its documentation. Also note that WAD rename physically moves the lump to the end (see P1-14 docs).

**Acceptance.** With the setting enabled, a renamed file stays at the end across refreshes; with it disabled, alphabetical order is stable.

---

### P1-14 — Docs drift and repo hygiene

**Docs to correct:**
- "`config.json` is created automatically on first launch" — it is only created on the first save (`Documentation.md:25,283`).
- Status colours: `CONFLICT` rows are yellow (`GUI.py:1019`), docs say red (`Documentation.md:144`).
- Interface diagram shows two button rows; the code has one (and the new layout must be documented).
- "Physical lump layout is never reordered" — `rename_entry()` pops/re-adds, so `save()` moves the renamed lump to the end (`backend.py:141-154`; `Documentation.md:221`).
- Conversion claims (see P1-9).
- README feature list and screenshot vs current UI.

**Repo hygiene:**
- `git rm -r --cached __pycache__` (the `.pyc` files are tracked despite `.gitignore`).
- Add `build_output/`, `build_temp/`, `*.spec` to `.gitignore`; add `LICENSE` (MIT), `requirements.txt` (pin Pillow/send2trash), and a changelog.
- Remove unused imports (`hashlib` in `backend.py`, `struct` in `GUI.py`, `sys` in `main.py`) and the dead `if not result:` branch in `refresh_images` (`GUI.py:969-973`).

---

## 4. P2 — Optional / post-release

| ID | Item | Notes |
|----|------|-------|
| P2-15 | GoldSrc alpha | index 255 transparency, `{` prefix, binary palette handling; currently alpha is dropped on pack |
| P2-16 | Custom Quake palette | load/apply a palette file for WAD2 mods (biggest Quake-specific gap) |
| P2-17 | Power-of-two | currently only 16-divisibility is enforced; 80×48 passes as "Ready"; >512 px is a warning but still packs |
| P2-18 | Name case | names are lowercased (`backend.py:121`); verify against GoldSrc tools before changing |
| P2-19 | Duplicate lumps | loading into a dict collapses duplicates, so Wally-style duplicates are lost on save |
| P2-20 | Dialogs | bulk export overwrites silently; some pack dialogs lack `parent=self.root` |
| P2-21 | Performance | preview reloads the whole WAD on every selection (`GUI.py:1372`); 8× zoom on 512 ≈ 245 ms / ~67 MB, on 1024 ≈ 268 MB |

---

## 5. Release engineering

### R-1 — Licence and dependencies
- Add `LICENSE` with MIT text (README already claims MIT).
- Add `requirements.txt`: `Pillow` (pin the tested version) and `send2trash`.
- Add `CHANGELOG.md`.

### R-2 — Git hygiene
- `git rm -r --cached __pycache__`
- `.gitignore`: `build_output/`, `build_temp/`, `*.spec`, `config.json`, `*.wad` (already), `__pycache__/`, `*.pyc`.

### R-3 — Version and metadata
- Add `__version__` (suggest `0.9.0` for the first public build, `1.0.0` after the P0/P1 pass) and show it in the window title or an About dialog.
- Add an icon and a Windows version resource (PyInstaller `--icon`, `--version-file`).

### R-4 — Build scripts
- Add `build_windows.ps1` mirroring `build_linux.sh` (`--onefile`, `--collect-all send2trash`, icon/version, `--distpath build_output`).
- Keep `build_linux.sh`.

### R-5 — Clean-room test
Copy only the exe + README + LICENSE + changelog into an empty folder on a machine without Python (or a clean VM), with no `config.json`, and run:
1. Pack a workspace with indexed PNG, RGB PNG, JPEG, 1-bit BMP, PCX/TGA into WAD2 and WAD3.
2. Preview each type; export single + bulk; replace; rename inline (F2); delete; convert.
3. Resize to 1366×768 and 1920×1080; confirm all buttons.
4. Launch from a different working directory and confirm settings persist.

### R-6 — Release zip
Contents: `WADForge.exe`, `README.md`, `LICENSE`, `CHANGELOG.md`.
**Must not contain:** `config.json` (it currently holds the author's OneDrive workspace and `testcreate4.wad`), `__pycache__`, `testcreate*.wad`, build intermediates.

---

## 6. Test plan

### Backend (`tests/test_backend.py`)
- WAD2/WAD3 pack→load→export round-trip; mip offsets/sizes; palette membership (WAD2 100% in palette, WAD3 exact).
- Format conversion (both directions) with the chosen semantics.
- Rename (15-char truncation, header name sync, duplicate rejection), delete, empty WAD.
- Malformed inputs: empty, short, bad magic, bad directory offset, huge lump count, truncated directory, zero/huge dimensions.
- Image modes × two formats: `P`, `L`, `LA`, `RGBA`, `RGB`, `CMYK`, `1`, `I;16`.
- Scanner: long names, duplicates, non-ASCII, uppercase extensions, GIF, subdirectory named `*.png`, corrupt file, 80×48.
- Config: defaults, corrupt file, round-trip, APPDATA location, read-only CWD.
- Pack safety: non-WAD target, mismatched magic, empty target, missing target.
- Atomic save: interrupted write leaves the original; `.bak` created.

### GUI (`tests/test_gui_smoke.py`)
- Construct through the real startup path; window mapped off-screen; dialogs monkeypatched.
- Preview for every mode (no exception, canvas image created).
- Selection → context buttons/labels for workspace single/bulk and WAD single/bulk.
- Inline rename commit/cancel; F2/Delete guards.
- Pack all / collision overwrite / skip / cancel; export single+bulk; replace matching/mismatching; delete; convert.
- Sort every column with mixed values.
- Geometry at 1100×700, 1366×768, 1440×900, 1600×900, 1920×1080: ops frame visible, all buttons mapped and wide enough to read.
- Auto-refresh preserves selection and preview.

### Manual matrix (before upload)
Windows 10/11; 100% and 125% scaling; 1366×768 and 1920×1080; run from a different CWD; run the clean-room exe; verify Quake (Ironwail/vkQuake/QuakeSpasm) loads a produced WAD2, and that a produced WAD3 is readable by HL tools.

---

## 7. Definition of done

1. Every P0 has a regression test that failed before the fix and passes after.
2. Preview works for `P/L/LA/RGBA/RGB/CMYK/1/I;16`; WAD3 packing works for all of them.
3. All five buttons are visible and usable at 1100×700, 1366×768, 1440×900, 1600×900 and 1920×1080 (100% and 125%).
4. Packing a non-WAD file aborts without modifying it; WAD2/WAD3 mismatch is refused or converted explicitly; normal repack works.
5. Sorting name/res/size never raises on mixed values (both trees).
6. Config is created/read from APPDATA; CWD-independent; read-only CWD still saves.
7. Selection and preview survive auto-refresh.
8. WAD saves are atomic; `.bak` exists after a destructive write.
9. Docs match actual behaviour; no unsupported claims.
10. Tests pass from a clean checkout; exe rebuilt, versioned and clean-room tested; zip contents verified.

---

## 8. Suggested work order

1. **Repro first:** write the failing tests for P0-1…P0-6 in `%TEMP%` (or `tests/`) and confirm each failure.
2. **P0-1 + P0-2** (image modes/preview) — smallest, highest user impact.
3. **P0-3** (layout) — measure with `winfo_*` at the five sizes.
4. **P0-4 + P0-5 + P0-6** — packing safety, sort keys, APPDATA config.
5. **P1-7…P1-13** — robustness and behaviour.
6. **P1-14 + R-1…R-4** — docs, repo hygiene, version/build scripts.
7. **R-5/R-6** — rebuild, clean-room test, package.
8. Report: files changed, evidence per fix, test results, remaining limitations, zip contents.

---

## 9. Notes for the next session

- Start by reproducing each P0 in `%TEMP%` with `PYTHONDONTWRITEBYTECODE=1` and CWD outside the repo; show the failure before changing code.
- Do not touch `testcreate*.wad` (local ignored fixtures) or the author's `config.json`.
- The exe in `build_output/` is **feature-current with the source** (bytecode hash match) but contains all of the above bugs; rebuild only after the fixes.
- If time is short, ship P0 + P1-7/8/9/10 as the release minimum and list the P2 items as known limitations.


---

## 10. Completion record (2026-11-30)

All P0 and P1 fixes plus the release-engineering tasks in this worklog were implemented,
tested and built.

### Code changes

- `backend.py`: `%APPDATA%` config with migration + `WADFORGE_CONFIG_DIR` override; atomic
  config/WAD saves with `.bak`; strict WAD directory validation (`MAX_LUMPS`,
  `MAX_TEXTURE_DIM`, offset/truncation checks); mip validation on decode; image-mode
  normalisation for WAD3; palette-correct WAD2?WAD3 conversion; safe packing (refuses
  non-WAD / format-mismatch targets); GIF support; export filename sanitising; version
  constant.
- `GUI.py`: RGBA preview fix + zoom memory clamp; preview panel rebuilt (bottom-packed fixed
  rows, two button rows, compact labels, min pane width); progress-preserving background
  refresh; selection-preserving `refresh_images`/`refresh_wad`; workspace "move to end"
  ordering; `TypeError`-free sorting; class-based Delete-key guard; pack target validation
  and error dialogs; version in the title; removed dead code and unused imports.
- `main.py`: removed the unused import.
- Docs: README, Documentation.md, CHANGELOG.md, LICENSE, requirements.txt, .gitignore.
- Added `tests/` (30 tests + 37 subtests), `assets/` (icon + version resource),
  `build_windows.ps1`.

### Verification

- `python -m pytest tests -q` ? **30 passed, 37 subtests passed**.
- `build_windows.ps1` ? exit code 0.
- `build_output/WADForge.exe`: 29,215,544 bytes, version **0.9.0** (FileVersion,
  ProductVersion, FileDescription, CompanyName), custom icon embedded.
- Bundled `GUI`/`backend` bytecode hashes match the fixed source exactly.
- Clean-room launch from an empty folder: process starts, window title
  `WADForge 0.9.0 - Quake/HL Texture Manager`, **no `config.json` written to the CWD**.
- Release zip `release/WADForge-0.9.0-win64.zip` contains only:
  `WADForge.exe`, `README.md`, `LICENSE`, `CHANGELOG.md`.
- Layout check: all action buttons visible and usable at 950?600, 1100?700, 1366?730,
  1440?800, 1600?900 and 1920?991.

### Remaining (tracked as P2)

GoldSrc alpha / `{` textures, custom Quake palettes, power-of-two enforcement,
duplicate lump preservation, single-instance locking.
