"""
main.py — Application entry point.

Creates the Tk root window, enables High DPI awareness,
maximizes the window while keeping the taskbar visible, and launches the GUI.
"""

import tkinter as tk
import os
import sys
from GUI import WADForgeApp


def _asset_path(relative):
    """Resolves a bundled asset for both source runs and PyInstaller one-file builds."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def enable_high_dpi_awareness():
    """
    Enables Windows High DPI awareness so text and UI elements 
    render sharply instead of blurry on high-resolution displays.
    """
    if os.name == 'nt':  # Only applies to Windows platforms
        try:
            import ctypes
            # Try to use Per-Monitor DPI Awareness V2 or V1 (Windows 8.1 / 10 / 11)
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2) # 2 = PROCESS_PER_MONITOR_DPI_AWARE
            except Exception:
                try:
                    ctypes.windll.shcore.SetProcessDpiAwareness(1) # 1 = PROCESS_SYSTEM_DPI_AWARE
                except Exception:
                    # Fallback for older Windows versions (Windows Vista / 7)
                    ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass # Fail gracefully if ctypes isn't supported or fails


def set_windows_app_id():
    """Gives Windows a stable app identity so the taskbar uses the WADForge icon
    (and groups the window under the app rather than under python.exe)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Chuma.WADForge")
    except Exception:
        pass


def set_app_icon(root):
    """Applies the WADForge icon to the main window, taskbar and all dialogs.

    The PNG path works on every platform (Tk 8.6+); the multi-size ICO is applied
    afterwards on Windows for the sharpest title-bar rendering. All calls are
    optional: a missing asset simply leaves Tk's default icon in place.
    """
    ico_path = _asset_path(os.path.join("assets", "wadforge.ico"))

    try:
        icon = tk.PhotoImage(file=_asset_path(os.path.join("assets", "wadforge.png")))
        root.iconphoto(True, icon)
        root._wadforge_icon = icon  # keep a reference; Tk does not own the image
    except Exception:
        pass

    # Windows: the per-window ICO gives the crispest title-bar/taskbar rendering,
    # and "default" makes the Settings/Hotkeys dialogs inherit the same icon.
    try:
        root.iconbitmap(ico_path)
    except Exception:
        pass
    try:
        root.iconbitmap(default=ico_path)
    except Exception:
        pass


def main():
    # 1. Enable proper crisp High DPI resolution scaling
    enable_high_dpi_awareness()
    set_windows_app_id()

    root = tk.Tk()
    set_app_icon(root)

    # 2. Open the window in a maximized state (takes the whole screen, taskbar stays visible!)
    #    We try 'zoomed' first (standard for modern Tcl/Tk), then fallback to standard platform methods.
    try:
        root.state('zoomed')
    except tk.TclError:
        try:
            if os.name == 'nt':
                root.state('maximized')
            else:
                root.attributes('-zoomed', True)
        except Exception:
            pass # Fallback completely if standard window dimensions are required

    # Initialize the app layout
    app = WADForgeApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
