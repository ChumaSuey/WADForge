# WADForge V2.0 (2.0.0)

Texture packer & WAD editor for Quake 1 (WAD2) and GoldSrc/HL (WAD3).

Made by Chuma ( collab with Nepta... Co-credit my dev team Absolute Quantum AQ special thanks to Dany) 

## Features

- **Load, create, and inspect** WAD files — view all textures, resolutions, and byte sizes
- **Pack textures** from a workspace folder into a WAD, with MipTex mipmap compilation
- **Export** individual or batch textures from a WAD to images (BMP or PNG, configurable default)
- **Replace** a texture inside a WAD in-place with dimension validation and confirmation prompt
- **Rename / Delete** textures — workspace deletions move files to the Recycle Bin; WAD texture deletions are permanent and require confirmation
- **Keyboard shortcuts** — F5 to refresh all panels, Delete key for quick texture removal (when not focused on a text field); ⌨ Hotkeys button for full reference
- **⚡ Quick Load** — one-click reload of the last WAD you worked on; automatically remembers your path
- **Convert** between WAD2 and WAD3 formats with palette-correct colours (header bar button)
- **Texture preview** with zoom (Ctrl+Wheel), 1:1 toggle, clickable Fit, checkerboard alpha grid, and pixel coordinate info
- **Search / filter** workspace images **and WAD textures** by name in real-time
- **Context-aware action buttons** — only applicable buttons are shown based on selection type
- **Hover tooltips** on all action buttons explaining their function
- **Settings panel** for persistent export format preference (BMP/PNG) and workspace defaults
- **Collapsible console log** with color-coded entries and toggle button
- **Status validation** — warns on name truncation, dimension issues, and duplicate conflicts
- Supports BMP, PNG, TGA, PCX, JPEG, GIF imports (indexed, RGB, RGBA, grayscale, 1-bit, 16-bit and CMYK sources)
- Catppuccin Mocha dark theme
- High DPI awareness for crisp rendering on Windows
- Persistent settings in `%APPDATA%\WADForge\config.json` (auto-saved on workspace browse)

## Requirements

- **Python 3.9+**
- **Pillow 9.1+** — `pip install -r requirements.txt`
- **send2trash** — safe workspace deletion
- **tkinter** — bundled with standard Python on Windows; on Linux install `python3-tk`

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

Or run the prebuilt `WADForge.exe` (no Python required).

Settings live in `%APPDATA%\WADForge\config.json`. On first launch an older
`config.json` next to the executable (if any) is migrated automatically. See
`templateconfig.json` for the expected format. Set `WADFORGE_CONFIG_DIR` to use a
portable config folder instead.

## Image of the Script

<img width="1920" height="1020" alt="WADForge main window" src="https://github.com/user-attachments/assets/3632a494-3406-46df-a8e9-47db6948ed4d" />

<img width="1920" height="1020" alt="image" src="https://github.com/user-attachments/assets/a1e407f0-ea05-4e90-a2c5-1636422e8c5d" />

<img width="563" height="802" alt="image" src="https://github.com/user-attachments/assets/20e00f29-c86f-4784-a9e5-3f9e8383af5c" />

<img width="533" height="406" alt="image" src="https://github.com/user-attachments/assets/e3b5254e-3694-4c59-88e2-b098c05ddb83" />



## Usage

1. Set a **workspace folder** where your source images live (Browse auto-saves your choice).
2. **Select** or **Create** a target WAD file.
3. Choose the **WAD Format** (WAD2 for Quake 1, WAD3 for Half-Life). WADForge always matches the format of an existing file and refuses to overwrite a non-WAD target.
4. Select images in the workspace panel and click **Pack Selected Textures** to build them into the WAD.
5. Browse textures in the **WAD panel** — use the filter bar to search, export, replace, rename, or delete as needed.
6. Click **⚡ Quick Load** next to Clear to instantly reopen your last WAD.
7. Use **↔ Convert** in the header bar to swap between WAD2 / WAD3. Colours are converted between the Quake palette and the embedded WAD3 palette.
8. Click **⌨ Hotkeys** to see all keyboard shortcuts.
9. Click **⚙ Settings** to change default export format, restore workspace defaults, or clear the quick-load path.
10. Click **☰ Console** to toggle the log panel.

For full documentation see [Documentation.md](Documentation.md).

## Project Structure

```
WADForge/
├── main.py              # Entry point — DPI awareness & Tk root
├── GUI.py               # All tkinter UI code (WADForgeApp class)
├── backend.py           # Core WAD I/O, mipmap compiler, business logic
├── tests/               # pytest regression suite (backend + GUI smoke)
├── assets/              # Application icon + Windows version resource
├── build_windows.ps1    # Windows PyInstaller build + release zip
├── build_linux.sh       # Linux PyInstaller build script
├── requirements.txt     # Pillow + send2trash
├── templateconfig.json  # Reference for config.json structure
├── CHANGELOG.md
├── LICENSE
├── .gitignore
└── Documentation.md
```

## Testing

```bash
python -m pytest tests -q
```

The suite covers WAD2/WAD3 round-trips, mip layout, every supported image mode,
format conversion, malformed files, config handling and a tkinter smoke test
(preview, layout, sorting, refresh selection, packing safety).

## Supported Games

| Format | Engine    | Games                                      |
|--------|-----------|--------------------------------------------|
| WAD2   | idTech 2  | Quake, Hexen II                            |
| WAD3   | GoldSrc   | Half-Life, Counter-Strike 1.6, Team Fortress Classic, Day of Defeat, Sven Co-op |

## Known limitations

- WAD2 textures use the standard Quake palette (custom palettes are not loaded yet).
- GoldSrc transparency (`{` prefix / index 255) and alpha channels are not written yet.
- PNG/BMP/TGA/PCX/JPEG/GIF imports are supported; exports are BMP/PNG.
- Textures must be at least 16×16 and 16-aligned; over 512 px is allowed with a warning.

## License

MIT — see [LICENSE](LICENSE).

Deepseek V4.1 and GLM 5.3 AI were used as assistants in programming and documentation, work manually verified by Chuma / AQ.

App manually tested with manual workflow test cases by Chuma.

