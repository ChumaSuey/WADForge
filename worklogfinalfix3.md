# WADForge — Final Fix Worklog 3

**Date:** 2026-12-01
**Version:** 0.9.0
**Status:** ✅ Linux zoom wording clarified + cross-platform zoom parity fix, all tests green
**Related:** [`worklogfinalfix2.md`](worklogfinalfix2.md) — icon worklog · [`worklogfinalfix.md`](worklogfinalfix.md) — main pre-release fix worklog

This third worklog documents a small UX/wording pass on the preview **wheel zoom**,
triggered by the question: *"Why is zoom in/out different on Linux vs Windows?"*

---

## 1. The finding

It isn't different — the user-facing gesture is already identical on both
platforms: **hold Ctrl and scroll the wheel** over the preview canvas.

Tk simply names the wheel differently per platform:

| Platform | How the wheel is delivered | Binding used (`GUI.py`) |
|---|---|---|
| **Windows** | Tk synthesizes `<Control-MouseWheel>` with `event.delta` (±120/notch) | `_on_mousewheel_zoom` → `zoom_in()` / `zoom_out()` |
| **Linux/X11** | There is **no** `<MouseWheel>` event; the X server reports each wheel notch as a button press: **Button-4 = wheel up, Button-5 = wheel down** | `<Control-Button-4>` / `<Control-Button-5>` → `zoom_in()` / `zoom_out()` |

So "Ctrl + Button4/5" on Linux **is** Ctrl + wheel — Button-4/5 are the wheel
under X11, not physical side buttons. The problem was purely **wording**: the docs
and the in-app Hotkeys dialog presented it as a *separate Linux shortcut*, which
made the feature look platform-specific when it isn't.

One real (minor) inconsistency was also found: the Windows path guarded against
zooming with no image loaded (`_on_mousewheel_zoom` checks `current_preview_image`),
while the Linux lambdas did not, so Ctrl+wheel on Linux with no image selected
would still nudge `zoom_level` and flip the "Fit" label to a percentage.

## 2. What was changed

### 2.1 `GUI.py` — zoom event bindings (preview canvas setup)

The Linux lambdas now carry the same **no-image guard** as the Windows path, plus
an explanatory comment so the Button-4/5 naming confusion doesn't come back:

```python
# Before
self.preview_canvas.bind("<Control-Button-4>", lambda e: self.zoom_in())
self.preview_canvas.bind("<Control-Button-5>", lambda e: self.zoom_out())

# After
# Wheel zoom: Windows delivers <Control-MouseWheel> (with event.delta);
# on Linux/X11 the wheel arrives as Button-4/Button-5 press events.
# Both paths are the same user gesture (Ctrl + wheel), so the Linux
# lambdas carry the same no-image guard as _on_mousewheel_zoom.
self.preview_canvas.bind("<Control-Button-4>",
                         lambda e: self.zoom_in() if self.current_preview_image else None)
self.preview_canvas.bind("<Control-Button-5>",
                         lambda e: self.zoom_out() if self.current_preview_image else None)
```

**Behavioral effect:** exact parity — on Linux, Ctrl+wheel with no image loaded no
longer changes the zoom level or the "Fit" label, matching the Windows behavior.
Zooming with an image loaded is unchanged (×1.25 per step, 8× max, 12.5% min).

### 2.2 `GUI.py` — Hotkeys dialog

Merged the two zoom entries into one, since the gesture is the same everywhere:

```python
# Before
("Ctrl + MouseWheel", "Zoom preview in/out"),
("Ctrl + Button4 / Button5", "Zoom preview in/out (Linux)"),

# After
("Ctrl + MouseWheel", "Zoom preview in/out (Windows & Linux)"),
```

### 2.3 `Documentation.md` — Tips section

Replaced the two platform-specific bullets with one:

```markdown
# Before
- **Ctrl + Mouse Wheel** zooms the preview canvas in/out.
- **Ctrl + Button4 / Button5** zooms on Linux.

# After
- **Ctrl + Mouse Wheel** zooms the preview canvas in/out — the same gesture on
  Windows and Linux. (On Linux/X11 the wheel arrives as Button-4/Button-5 press
  events, which WADForge binds as well, so nothing extra is required.)
```

## 3. What was NOT changed (and why)

- **The wheel bindings themselves** — `<Control-MouseWheel>` plus
  `<Control-Button-4/5>` is the standard cross-platform Tk recipe and was
  already correct.
- **Zoom math** (`zoom_in` / `zoom_out` / `zoom_1to1` / `zoom_fit`) — untouched.
- **The `.bak` backup mechanism** — verified in the same session
  (`backend.py:280-323`: atomic temp-file + `os.replace` save, previous version
  kept as `<name>.wad.bak` via `shutil.copy2`, covered by
  `test_save_is_atomic_and_keeps_backup`). Working as designed; no changes needed.

## 4. Verification

- `python -m pytest tests -q` → **30 passed, 37 subtests passed** (3.33s), all
  green after the changes.
- No functional regressions: the guard only suppresses zooming when no image is
  previewed, which was already the Windows behavior. The wording edits are
  display-only (help dialog + docs).
