# Changelog

## V2.0 (2.0.0) — 2026-12-01

First stable V2.0 release, consolidating the 0.9.0 fix pass.

### Changed

- **Preview wheel zoom** is identical on Windows and Linux: Ctrl + wheel is the single
  gesture (Linux/X11 delivers it as Button-4/Button-5) and is ignored when no image is
  previewed, matching the Windows behaviour.
- The Hotkeys dialog and `Documentation.md` list one cross-platform zoom shortcut
  instead of separate Windows/Linux entries.

### Notes

- Build metadata (`backend.VERSION`, `__version__` and the Windows version resource)
  reads 2.0.0; the public release is labelled **V2.0**.

## 0.9.0 — first public release

### Fixed

- **Preview crash on RGB/JPEG/TGA images.** All image modes are normalised to RGBA before
  rendering, so previews no longer fail with `bad transparency mask` (Pillow 12).
- **WAD3 packing of 1-bit, LA, 16-bit and CMYK images.** Non-paletted sources are normalised
  to RGB before palettising; every supported mode now compiles in WAD2 and WAD3.
- **Action buttons disappearing.** The preview panel now reserves space for its fixed
  controls and uses two compact button rows; Rename/Duplicate/Delete/Export/Replace stay
  visible at small window sizes.
- **Target-file safety when packing.** WADForge refuses to overwrite non-WAD files and
  refuses to pack a WAD whose real format differs from the selected format, instead of
  silently rewriting the magic byte.
- **Column sorting crash.** Name/Resolution sorting no longer raises `TypeError` when
  numeric and text values are mixed.
- **Settings location.** `config.json` now lives in `%APPDATA%\WADForge`, independent of the
  working directory, with a one-time migration of an older config next to the exe.
- **Auto-refresh** no longer clears the current selection or preview.
- **Format conversion** is palette-correct: WAD2 → WAD3 embeds the Quake palette and
  WAD3 → WAD2 re-quantises to it (previously grayscale / index-shifted).
- **Atomic WAD and settings saves**, with a `.bak` copy of the previous WAD before a write.
- **Robustness against corrupt WADs**: lump-count/dimension/offset validation, export name
  sanitising, and guarded preview allocation.
- **GIF import** is now actually supported (it was documented but rejected).
- **Delete key** no longer deletes a texture while a text field or combobox has focus.
- **"Move to end" ordering** for renamed workspace files now survives refreshes.
- **Docs** corrected (config creation, conversion, button layout, status colours).

### Added

- Version number in the window title, `__version__` metadata, application icon (window,
  taskbar and executable) and Windows version resource.
- `build_windows.ps1`, `requirements.txt`, `LICENSE` (MIT), this changelog.
- Automated tests under `tests/`.

### Notes

- WAD2 texture indices still use the standard Quake palette; custom Palettes and GoldSrc
  alpha/`{` textures remain on the roadmap.
- WAD2/WAD3 format conversion is now palette-aware, so a WAD2 → WAD3 → WAD2 round-trip is no
  longer guaranteed to be byte-identical (it is colour-correct instead).
