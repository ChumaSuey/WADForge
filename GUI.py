"""
GUI.py — All tkinter/ttk widget code for WADForge.

The WADForgeApp class builds the entire UI and delegates all
business logic to functions in backend.py.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import os
import sys
import re
import math
import subprocess
from PIL import Image, ImageTk

import backend

# Maximum pixels rendered in the preview canvas (prevents huge zoom allocations).
MAX_PREVIEW_PIXELS = 16_000_000

# List ordering preferences: config token -> user-facing combobox label
ORDER_OPTIONS = {
    "alphabetical": "No — keep alphabetical",
    "end": "Yes — move to end (Wally)",
}


class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        self._enter_id = None
        widget.bind('<Enter>', self._schedule)
        widget.bind('<Leave>', self._hide)
        widget.bind('<ButtonPress>', self._hide)

    def _schedule(self, event=None):
        self._hide()
        self._enter_id = self.widget.after(500, self._show)

    def _show(self):
        self._enter_id = None
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        label = tk.Label(
            tw, text=self.text, background="#ffffc8", foreground="#1e1e2e",
            relief="solid", borderwidth=1, font=("Segoe UI", 9),
            padx=6, pady=3, justify=tk.LEFT
        )
        label.pack()
        tw.update_idletasks()
        tip_w = tw.winfo_reqwidth()
        screen_w = self.widget.winfo_screenwidth()
        if x + tip_w > screen_w:
            x = self.widget.winfo_rootx() + self.widget.winfo_width() - tip_w - 5
        if x < 0:
            x = 5
        tw.wm_geometry(f"+{x}+{y}")

    def _hide(self, event=None):
        if self._enter_id:
            self.widget.after_cancel(self._enter_id)
            self._enter_id = None
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None


# ----------------------------------------------------------------------
# GUI Application
# ----------------------------------------------------------------------

class WADForgeApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"WADForge {backend.VERSION} - Quake/HL Texture Manager")
        self.root.geometry("1100x700")
        self.root.minsize(950, 600)
        
        # Load settings from the persistent JSON file via backend
        settings = backend.load_settings()
        
        # State Variables
        self.workspace_dir = tk.StringVar(value=settings["workspace_dir"])
        self.target_wad_path = tk.StringVar()
        self.wad_format = tk.StringVar(value=settings.get("wad_format", "WAD2"))
        self.wad_format_default = tk.StringVar(value=settings.get("wad_format", "WAD2"))
        self.search_query = tk.StringVar()
        self.wad_search_query = tk.StringVar()
        self.export_format = tk.StringVar(value=settings.get("export_format", "bmp"))
        self.last_wad_path = tk.StringVar(value=settings.get("last_wad_path", ""))
        self.wad_texture_order = tk.StringVar(value=settings.get("wad_texture_order", "alphabetical"))
        self.workspace_order = tk.StringVar(value=settings.get("workspace_order", "alphabetical"))
        
        # Internal caching
        self.detected_images = [] # List of dicts representing files
        self.wad_entries = []       # Cached WAD entry list for filtering
        self.wad_contents = []  # List of dicts representing lumps

        # Files renamed while "move to end" ordering is active (session order)
        self._workspace_tail = []

        # Auto-refresh change detection state
        self._folder_snapshot = None
        self._wad_snapshot = None
        
        # Preview state variables
        self.current_preview_image = None
        self.current_preview_source = None
        self.current_preview_name = None
        self.updating_selection = False
        self.zoom_level = 1.0
        self.zoom_fit_enabled = True
        self.canvas_image_id = None
        self._checkerboard_cache = None
        
        # Set Up Styles
        self.setup_styles()
        
        # Build UI
        self.build_ui()
        
        # Initial Scan
        self.refresh_all()

        # Start auto-refresh polling
        self._auto_refresh_id = self.root.after(2000, self._auto_refresh_tick)

    def setup_styles(self):
        # Catppuccin Mocha-inspired theme
        self.colors = {
            "bg": "#1e1e2e",
            "card": "#252538",
            "overlay": "#313244",
            "text": "#cdd6f4",
            "subtext": "#a6adc8",
            "accent": "#cba6f7",
            "primary": "#89b4fa",
            "success": "#a6e3a1",
            "warning": "#f9e2af",
            "error": "#f38ba8",
            "border": "#45475a",
            "highlight": "#45475a"
        }
        
        self.root.configure(bg=self.colors["bg"])
        
        self.style = ttk.Style()
        self.style.theme_use("clam")
        
        # Configure frames
        self.style.configure("TFrame", background=self.colors["bg"])
        self.style.configure("Card.TFrame", background=self.colors["card"], bordercolor=self.colors["border"], relief="solid", borderwidth=1)
        self.style.configure("Header.TFrame", background=self.colors["card"])
        
        # Configure Labels
        self.style.configure("TLabel", background=self.colors["bg"], foreground=self.colors["text"], font=("Segoe UI", 10))
        self.style.configure("Card.TLabel", background=self.colors["card"], foreground=self.colors["text"], font=("Segoe UI", 10))
        self.style.configure("Title.TLabel", background=self.colors["bg"], foreground=self.colors["accent"], font=("Segoe UI", 16, "bold"))
        self.style.configure("Header.TLabel", background=self.colors["card"], foreground=self.colors["accent"], font=("Segoe UI", 11, "bold"))
        self.style.configure("Sub.TLabel", background=self.colors["bg"], foreground=self.colors["subtext"], font=("Segoe UI", 9, "italic"))
        
        # Configure buttons
        self.style.configure("TButton",
                             background=self.colors["overlay"],
                             foreground=self.colors["text"],
                             bordercolor=self.colors["border"],
                             lightcolor=self.colors["overlay"],
                             darkcolor=self.colors["overlay"],
                             font=("Segoe UI", 9, "bold"))
        self.style.map("TButton",
                       background=[("active", self.colors["highlight"]), ("disabled", self.colors["bg"])],
                       foreground=[("active", "#ffffff"), ("disabled", self.colors["subtext"])])
                       
        self.style.configure("Primary.TButton",
                             background=self.colors["primary"],
                             foreground="#11111b",
                             bordercolor=self.colors["primary"],
                             lightcolor=self.colors["primary"],
                             darkcolor=self.colors["primary"],
                             font=("Segoe UI", 10, "bold"))
        self.style.map("Primary.TButton",
                       background=[("active", "#b4befe"), ("disabled", self.colors["overlay"])],
                       foreground=[("active", "#11111b"), ("disabled", self.colors["subtext"])])
                       
        # Configure entries & dropdowns
        self.style.configure("TEntry", fieldbackground=self.colors["overlay"], foreground=self.colors["text"], bordercolor=self.colors["border"])
        self.style.configure("TCombobox", fieldbackground=self.colors["overlay"], background=self.colors["overlay"], foreground=self.colors["text"], bordercolor=self.colors["border"])
        self.style.map("TCombobox", fieldbackground=[("readonly", self.colors["overlay"])], selectbackground=[("readonly", self.colors["highlight"])])

        # Configure Treeview
        self.style.configure("Treeview",
                             background=self.colors["card"],
                             foreground=self.colors["text"],
                             fieldbackground=self.colors["card"],
                             bordercolor=self.colors["border"],
                             lightcolor=self.colors["card"],
                             darkcolor=self.colors["card"],
                             rowheight=25,
                             font=("Segoe UI", 9))
        self.style.map("Treeview", 
                       background=[("selected", self.colors["highlight"])], 
                       foreground=[("selected", "#ffffff")])
                       
        self.style.configure("Treeview.Heading",
                             background=self.colors["overlay"],
                             foreground=self.colors["accent"],
                             bordercolor=self.colors["border"],
                             lightcolor=self.colors["overlay"],
                             darkcolor=self.colors["overlay"],
                             font=("Segoe UI", 9, "bold"))
        self.style.map("Treeview.Heading", background=[("active", self.colors["highlight"])])

    def build_ui(self):
        # Main Layout Grid
        # Header
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=15, pady=(10, 5))
        
        title_label = ttk.Label(header_frame, text="WADForge - Quake/HL Texture Manager", style="Title.TLabel")
        title_label.pack(side=tk.LEFT)
        
        subtitle = ttk.Label(header_frame, text="Texture packer & WAD editor for GoldSrc & idTech games", style="Sub.TLabel")
        subtitle.pack(side=tk.LEFT, padx=15, pady=(6, 0))

        self.settings_btn = ttk.Button(header_frame, text="⚙ Settings", command=self.open_settings)
        self.settings_btn.pack(side=tk.RIGHT, padx=2)

        self.console_btn = ttk.Button(header_frame, text="☰ Console", command=self.toggle_console)
        self.console_btn.pack(side=tk.RIGHT, padx=2)

        self.convert_wad_btn = ttk.Button(header_frame, text="↔ Convert", command=self.convert_wad_format)
        self.convert_wad_btn.pack(side=tk.RIGHT, padx=2)

        self.hotkeys_btn = ttk.Button(header_frame, text="⌨ Hotkeys", command=self.show_hotkeys)
        self.hotkeys_btn.pack(side=tk.RIGHT, padx=2)

        # ----------------- Selection Card (Paths & Configuration) -----------------
        paths_card = ttk.Frame(self.root, style="Card.TFrame")
        paths_card.pack(fill=tk.X, padx=15, pady=5)
        
        # Workspace Path Row
        ws_label = ttk.Label(paths_card, text="Workspace Folder:", style="Card.TLabel")
        ws_label.grid(row=0, column=0, padx=10, pady=8, sticky="w")
        
        self.ws_entry = ttk.Entry(paths_card, textvariable=self.workspace_dir, width=80)
        self.ws_entry.grid(row=0, column=1, padx=5, pady=8, sticky="ew")
        
        ws_btn_frame = ttk.Frame(paths_card, style="Card.TFrame")
        ws_btn_frame.grid(row=0, column=2, padx=10, pady=8, sticky="ew")
        
        ws_browse = ttk.Button(ws_btn_frame, text="Browse...", command=self.browse_workspace)
        ws_browse.pack(side=tk.LEFT, padx=(0, 2))
        
        # Target WAD Path Row
        wad_label = ttk.Label(paths_card, text="Target WAD File:", style="Card.TLabel")
        wad_label.grid(row=1, column=0, padx=10, pady=8, sticky="w")
        
        self.wad_path_entry = ttk.Entry(paths_card, textvariable=self.target_wad_path, width=80)
        self.wad_path_entry.grid(row=1, column=1, padx=5, pady=8, sticky="ew")
        
        wad_btn_frame = ttk.Frame(paths_card)
        wad_btn_frame.configure(style="Card.TFrame")
        wad_btn_frame.grid(row=1, column=2, padx=10, pady=8, sticky="ew")
        
        wad_browse = ttk.Button(wad_btn_frame, text="Select...", command=self.browse_wad)
        wad_browse.pack(side=tk.LEFT, padx=(0, 5))
        
        wad_new = ttk.Button(wad_btn_frame, text="New...", command=self.create_new_wad)
        wad_new.pack(side=tk.LEFT, padx=(0, 5))
        
        wad_clear = ttk.Button(wad_btn_frame, text="Clear", command=self.clear_wad)
        wad_clear.pack(side=tk.LEFT)

        self.wad_quickload_btn = ttk.Button(wad_btn_frame, text="⚡", command=self.quick_load_wad)
        self.wad_quickload_btn.pack(side=tk.LEFT, padx=(5, 0))
        ToolTip(self.wad_quickload_btn, "Quick load the last WAD you worked on")
        if not self.last_wad_path.get():
            self.wad_quickload_btn.config(state="disabled")
        
        # Format Selector & Refresh
        cfg_frame = ttk.Frame(paths_card)
        cfg_frame.configure(style="Card.TFrame")
        cfg_frame.grid(row=2, column=0, columnspan=3, padx=10, pady=8, sticky="ew")
        
        fmt_label = ttk.Label(cfg_frame, text="WAD Format Target:", style="Card.TLabel")
        fmt_label.pack(side=tk.LEFT, padx=(0, 5))
        
        fmt_combo = ttk.Combobox(cfg_frame, textvariable=self.wad_format, values=["WAD2", "WAD3"], width=10, state="readonly")
        fmt_combo.pack(side=tk.LEFT, padx=5)
        fmt_combo.bind("<<ComboboxSelected>>", self.on_format_changed)
        
        info_label = ttk.Label(cfg_frame, text="(WAD2 = Quake 1, WAD3 = Half-Life)", style="Sub.TLabel")
        info_label.pack(side=tk.LEFT, padx=10)
        
        refresh_btn = ttk.Button(cfg_frame, text="Refresh Lists (F5)", command=self.refresh_all)
        refresh_btn.pack(side=tk.RIGHT, padx=5)
        
        paths_card.columnconfigure(1, weight=1)

        # ----------------- Paned Window for Lists -----------------
        self.list_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.list_pane.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)
        
        # Left Panel (Workspace Images)
        image_panel = ttk.Frame(self.list_pane, style="Card.TFrame")
        self.list_pane.add(image_panel, weight=35)
        
        image_header = ttk.Frame(image_panel, style="Header.TFrame")
        image_header.pack(fill=tk.X, padx=5, pady=5)
        
        image_title = ttk.Label(image_header, text="Workspace Images", style="Header.TLabel")
        image_title.pack(side=tk.LEFT, pady=5)
        
        # Search Box
        search_label = ttk.Label(image_header, text="Filter:", style="Card.TLabel")
        search_label.pack(side=tk.RIGHT, padx=5)
        
        self.search_entry = ttk.Entry(image_header, textvariable=self.search_query, width=20)
        self.search_entry.pack(side=tk.RIGHT, padx=5)
        self.search_query.trace_add("write", lambda *args: self.filter_images())
        
        # Image Treeview
        tree_frame_images = ttk.Frame(image_panel)
        tree_frame_images.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.tree_images = ttk.Treeview(tree_frame_images, columns=("filename", "texname", "res", "format", "status"), show="headings", selectmode="extended")
        self.tree_images.heading("filename", text="File Name", command=lambda: self.sort_tree(self.tree_images, "filename", False))
        self.tree_images.heading("texname", text="Texture Name", command=lambda: self.sort_tree(self.tree_images, "texname", False))
        self.tree_images.heading("res", text="Resolution", command=lambda: self.sort_tree(self.tree_images, "res", False))
        self.tree_images.heading("format", text="Format", command=lambda: self.sort_tree(self.tree_images, "format", False))
        self.tree_images.heading("status", text="Status", command=lambda: self.sort_tree(self.tree_images, "status", False))
        
        self.tree_images.column("filename", width=140)
        self.tree_images.column("texname", width=110)
        self.tree_images.column("res", width=80, anchor="center")
        self.tree_images.column("format", width=120, anchor="center")
        self.tree_images.column("status", width=240, anchor="center")
        
        image_scroll_y = ttk.Scrollbar(tree_frame_images, orient=tk.VERTICAL, command=self.tree_images.yview)
        self.tree_images.configure(yscrollcommand=image_scroll_y.set)
        
        self.tree_images.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        image_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.tree_images.bind("<Double-1>", self.on_image_double_click)
        self.tree_images.bind("<<TreeviewSelect>>", self.on_image_selection_changed)
        self.tree_images.bind("<F2>", lambda e: self.on_op_rename())
        
        # Selection tools
        image_ctrls = ttk.Frame(image_panel, style="Card.TFrame")
        image_ctrls.pack(fill=tk.X, padx=5, pady=5)
        
        sel_all_btn = ttk.Button(image_ctrls, text="Select All", command=self.select_all_images)
        sel_all_btn.pack(side=tk.LEFT, padx=5, pady=2)
        
        sel_none_btn = ttk.Button(image_ctrls, text="Clear Selection", command=self.clear_image_selection)
        sel_none_btn.pack(side=tk.LEFT, padx=5, pady=2)
        
        self.selection_lbl = ttk.Label(image_ctrls, text="0 / 0 selected (0 valid)", style="Card.TLabel")
        self.selection_lbl.pack(side=tk.RIGHT, padx=10)
        
        # Middle Panel (WAD Contents)
        wad_panel = ttk.Frame(self.list_pane, style="Card.TFrame")
        self.list_pane.add(wad_panel, weight=35)
        
        wad_header = ttk.Frame(wad_panel, style="Header.TFrame")
        wad_header.pack(fill=tk.X, padx=5, pady=5)
        
        self.wad_title = ttk.Label(wad_header, text="Target WAD Textures", style="Header.TLabel")
        self.wad_title.pack(side=tk.LEFT, pady=5)

        wad_search_label = ttk.Label(wad_header, text="Filter:", style="Card.TLabel")
        wad_search_label.pack(side=tk.RIGHT, padx=5)

        self.wad_search_entry = ttk.Entry(wad_header, textvariable=self.wad_search_query, width=18)
        self.wad_search_entry.pack(side=tk.RIGHT, padx=5)
        self.wad_search_query.trace_add("write", lambda *args: self.filter_wad())


        
        # WAD Treeview
        tree_frame_wad = ttk.Frame(wad_panel)
        tree_frame_wad.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.tree_wad = ttk.Treeview(tree_frame_wad, columns=("name", "res", "size"), show="headings", selectmode="extended")
        self.tree_wad.heading("name", text="Texture Name", command=lambda: self.sort_tree(self.tree_wad, "name", False))
        self.tree_wad.heading("res", text="Resolution", command=lambda: self.sort_tree(self.tree_wad, "res", False))
        self.tree_wad.heading("size", text="Size (Bytes)", command=lambda: self.sort_tree(self.tree_wad, "size", False))
        
        self.tree_wad.column("name", width=120)
        self.tree_wad.column("res", width=90, anchor="center")
        self.tree_wad.column("size", width=100, anchor="e")
        
        wad_scroll_y = ttk.Scrollbar(tree_frame_wad, orient=tk.VERTICAL, command=self.tree_wad.yview)
        self.tree_wad.configure(yscrollcommand=wad_scroll_y.set)
        
        self.tree_wad.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        wad_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.tree_wad.bind("<<TreeviewSelect>>", self.on_wad_selection_changed)
        self.tree_wad.bind("<Double-1>", self.on_wad_inline_rename)
        self.tree_wad.bind("<F2>", self.on_wad_inline_rename)
        
        # Right Panel (Preview & Action Controls)
        preview_panel = ttk.Frame(self.list_pane, style="Card.TFrame", width=380)
        self.list_pane.add(preview_panel, weight=40)

        preview_header = ttk.Frame(preview_panel, style="Header.TFrame")
        preview_header.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)

        preview_title = ttk.Label(preview_header, text="Texture Preview", style="Header.TLabel")
        preview_title.pack(side=tk.LEFT, pady=5)

        # Fixed controls are packed from the BOTTOM first, so the expanding
        # preview canvas can never starve them of space on short windows.
        self.ops_frame = ttk.Frame(preview_panel, style="Card.TFrame")
        self.ops_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5)

        self.source_context_label = ttk.Label(
            self.ops_frame, text="Select an image to get started",
            style="Card.TLabel", font=("Segoe UI", 8, "italic")
        )
        self.source_context_label.pack(anchor="w", padx=5, pady=(4, 2))

        # Two compact rows of context-aware action buttons.
        self.btn_row1 = ttk.Frame(self.ops_frame, style="Card.TFrame")
        self.btn_row1.pack(fill=tk.X, padx=2, pady=(0, 2))
        self.btn_row2 = ttk.Frame(self.ops_frame, style="Card.TFrame")
        self.btn_row2.pack(fill=tk.X, padx=2, pady=(0, 4))

        self.op_btn_rename = ttk.Button(self.btn_row1, text="Rename", command=self.on_op_rename, width=1)
        ToolTip(self.op_btn_rename, "Rename the selected item")

        self.op_btn_duplicate = ttk.Button(self.btn_row1, text="Duplicate", command=self.on_op_duplicate, width=1)
        ToolTip(self.op_btn_duplicate, "Duplicate a workspace file to a new filename")

        self.op_btn_delete = ttk.Button(self.btn_row2, text="Delete", command=self.on_op_delete, width=1)
        ToolTip(self.op_btn_delete, "Delete the selected item(s) from disk or WAD")

        self.op_btn_export = ttk.Button(self.btn_row1, text="Export", command=self.on_op_export, width=1)
        ToolTip(self.op_btn_export, "Export selected WAD texture(s) to BMP/PNG")

        self.op_btn_replace = ttk.Button(self.btn_row2, text="Replace", command=self.on_op_replace, width=1)
        ToolTip(self.op_btn_replace, "Replace a WAD texture's pixel data with an external image (must match dimensions)")

        # Metadata Frame
        meta_frame = ttk.Frame(preview_panel, style="Card.TFrame")
        meta_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=(5, 0))

        self.meta_name_lbl = ttk.Label(meta_frame, text="Name: -", font=("Segoe UI", 9, "bold"), style="Card.TLabel")
        self.meta_name_lbl.pack(anchor="w", padx=5, pady=1)

        self.meta_res_lbl = ttk.Label(meta_frame, text="Resolution: -", style="Card.TLabel")
        self.meta_res_lbl.pack(anchor="w", padx=5, pady=1)

        self.meta_src_lbl = ttk.Label(meta_frame, text="Source: -", style="Card.TLabel")
        self.meta_src_lbl.pack(anchor="w", padx=5, pady=1)

        self.meta_info_lbl = ttk.Label(meta_frame, text="Format: -", style="Card.TLabel")
        self.meta_info_lbl.pack(anchor="w", padx=5, pady=1)

        # Zoom controls
        zoom_frame = ttk.Frame(preview_panel, style="Card.TFrame")
        zoom_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=(2, 0))

        self.zoom_out_btn = ttk.Button(zoom_frame, text="−", width=3,
                                        command=self.zoom_out, state=tk.DISABLED)
        self.zoom_out_btn.pack(side=tk.LEFT, padx=1)

        self.zoom_label = ttk.Button(zoom_frame, text="Fit", width=5,
                                      command=self.zoom_fit, state=tk.DISABLED)
        self.zoom_label.pack(side=tk.LEFT, padx=1)

        self.zoom_in_btn = ttk.Button(zoom_frame, text="+", width=3,
                                       command=self.zoom_in, state=tk.DISABLED)
        self.zoom_in_btn.pack(side=tk.LEFT, padx=1)

        self.zoom_fit_btn = ttk.Button(zoom_frame, text="1:1", width=3,
                                        command=self.zoom_1to1, state=tk.DISABLED)
        self.zoom_fit_btn.pack(side=tk.LEFT, padx=1)

        self.pixel_info_lbl = ttk.Label(zoom_frame, text="", style="Card.TLabel",
                                         font=("Segoe UI", 8))
        self.pixel_info_lbl.pack(side=tk.RIGHT, padx=5)

        self.zoom_hint_lbl = ttk.Label(zoom_frame, text="Ctrl+Wheel to zoom",
                                        style="Card.TLabel", font=("Segoe UI", 8))
        self.zoom_hint_lbl.pack(side=tk.RIGHT, padx=5)
        self.zoom_hint_lbl.pack_forget()

        # Preview canvas (expands into whatever space is left)
        self.preview_frame = ttk.Frame(preview_panel, style="Card.TFrame")
        self.preview_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(5, 0))

        self.preview_canvas = tk.Canvas(
            self.preview_frame, bg="#181825", highlightthickness=0,
            bd=0, cursor="crosshair"
        )
        self.preview_canvas.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        self.preview_canvas.bind("<Configure>", self.on_preview_frame_resize)
        self.preview_canvas.bind("<Motion>", self.on_preview_motion)
        # Wheel zoom: Windows delivers <Control-MouseWheel> (with event.delta);
        # on Linux/X11 the wheel arrives as Button-4/Button-5 press events.
        # Both paths are the same user gesture (Ctrl + wheel), so the Linux
        # lambdas carry the same no-image guard as _on_mousewheel_zoom.
        self.preview_canvas.bind("<Control-MouseWheel>", self._on_mousewheel_zoom)
        self.preview_canvas.bind("<Control-Button-4>",
                                 lambda e: self.zoom_in() if self.current_preview_image else None)
        self.preview_canvas.bind("<Control-Button-5>",
                                 lambda e: self.zoom_out() if self.current_preview_image else None)
        self.root.bind("<F5>", lambda e: self.refresh_all())
        self.root.bind("<Delete>", self._on_delete_key)

        self._canvas_placeholder = self.preview_canvas.create_text(
            200, 100, text="Select an image\nto preview",
            fill=self.colors["subtext"],
            font=("Segoe UI", 10),
            anchor="center",
            tags=("placeholder",)
        )

        self._disable_all_op_buttons()

        # ----------------- Actions Panel -----------------
        act_panel = ttk.Frame(self.root, style="Card.TFrame")
        act_panel.pack(fill=tk.X, padx=15, pady=5)

        act_inner = ttk.Frame(act_panel, style="Card.TFrame")
        act_inner.pack(fill=tk.X, padx=20, pady=10)

        self.pack_status_lbl = ttk.Label(
            act_inner, text="Select textures from the workspace to begin",
            style="Card.TLabel", anchor="center", font=("Segoe UI", 9)
        )
        self.pack_status_lbl.pack(fill=tk.X, pady=(0, 6))

        btn_container = ttk.Frame(act_inner, style="Card.TFrame")
        btn_container.pack(fill=tk.X)
        self.pack_btn = ttk.Button(
            btn_container, text="Pack Selected Textures",
            style="Primary.TButton", command=self.pack_textures
        )
        self.pack_btn.pack(expand=True, ipadx=30, ipady=6)

        self.progress = ttk.Progressbar(act_inner, orient=tk.HORIZONTAL, mode='determinate')
        self.progress.pack(fill=tk.X, pady=(8, 0))

        # ----------------- Console Log Pane -----------------
        self.log_panel = ttk.Frame(self.root, style="Card.TFrame", height=120)
        self.log_panel.pack_forget()
        
        log_title_frame = ttk.Frame(self.log_panel, style="Header.TFrame")
        log_title_frame.pack(fill=tk.X, padx=5, pady=2)
        
        log_title = ttk.Label(log_title_frame, text="Execution Log / Warnings", style="Header.TLabel")
        log_title.pack(side=tk.LEFT)
        
        clear_log_btn = ttk.Button(log_title_frame, text="Clear Log", command=self.clear_log)
        clear_log_btn.pack(side=tk.RIGHT)
        
        self.log_text = ScrolledText(self.log_panel, height=4, background="#11111b", foreground=self.colors["text"], insertbackground=self.colors["text"], font=("Consolas", 9), state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Tags for colored logs
        self.log_text.tag_config("log_info", foreground=self.colors["text"])
        self.log_text.tag_config("log_warning", foreground=self.colors["warning"])
        self.log_text.tag_config("log_error", foreground=self.colors["error"])
        self.log_text.tag_config("log_success", foreground=self.colors["success"])

    # ----------------------------------------------------------------------
    # UI Control Handlers
    # ----------------------------------------------------------------------

    def log(self, message, level="info"):
        self.log_text.config(state=tk.NORMAL)
        tag = f"log_{level}"
        self.log_text.insert(tk.END, f"[{level.upper()}] {message}\n", tag)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def clear_log(self):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)

    def toggle_console(self):
        if self.log_panel.winfo_ismapped():
            self.log_panel.pack_forget()
            self.console_btn.config(text="☰ Console")
        else:
            self.log_panel.pack(fill=tk.BOTH, expand=False, padx=15, pady=(5, 15), after=self.list_pane)
            self.log_text.config(height=8)
            self.console_btn.config(text="☰ Console ▲")

    def open_settings(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Settings")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg=self.colors["card"])

        content = ttk.Frame(dialog, style="Card.TFrame")
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=12)

        ttk.Label(content, text="Default Export Format:", style="Card.TLabel",
                   font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

        fmt_combo = ttk.Combobox(content, textvariable=self.export_format,
                                  values=["bmp", "png"], state="readonly", width=10)
        fmt_combo.pack(anchor="w")

        ttk.Label(content, text="Applied to bulk exports.\nSingle exports let you choose per file.",
                   style="Card.TLabel", font=("Segoe UI", 8)).pack(anchor="w", pady=(8, 0))

        ttk.Label(content, text="Default WAD Format:", style="Card.TLabel",
                   font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(12, 4))

        wad_fmt_combo = ttk.Combobox(content, textvariable=self.wad_format_default,
                                     values=["WAD2", "WAD3"], state="readonly", width=10)
        wad_fmt_combo.pack(anchor="w")

        ttk.Label(content, text="Used as the default for new WAD files.\nOpen files are detected automatically.",
                   style="Card.TLabel", font=("Segoe UI", 8)).pack(anchor="w", pady=(8, 0))

        sep = tk.Frame(content, height=1, bg=self.colors["border"])
        sep.pack(fill=tk.X, pady=(14, 10))

        ttk.Label(content, text="List Ordering:", style="Card.TLabel",
                   font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

        ttk.Label(content, text="Renamed workspace files at the end of the List:", style="Card.TLabel").pack(anchor="w")
        ws_order_combo = ttk.Combobox(content, values=list(ORDER_OPTIONS.values()), state="readonly", width=32)
        ws_order_combo.set(self._order_label_from_token(self.workspace_order.get()))
        ws_order_combo.pack(anchor="w")
        ws_order_combo.bind("<<ComboboxSelected>>",
                            lambda e: self._on_order_selected(self.workspace_order, ws_order_combo))

        ttk.Label(content, text="Renamed WAD textures at the end of the List:", style="Card.TLabel").pack(anchor="w", pady=(8, 0))
        wad_order_combo = ttk.Combobox(content, values=list(ORDER_OPTIONS.values()), state="readonly", width=32)
        wad_order_combo.set(self._order_label_from_token(self.wad_texture_order.get()))
        wad_order_combo.pack(anchor="w")
        wad_order_combo.bind("<<ComboboxSelected>>",
                             lambda e: self._on_order_selected(self.wad_texture_order, wad_order_combo))

        ttk.Label(content, text="Alphabetical keeps lists sorted by name.\nMove to end places renamed items last (Wally's internal handling of duplicated lump files).",
                   style="Card.TLabel", font=("Segoe UI", 8)).pack(anchor="w", pady=(8, 0))

        ttk.Label(content, text="Workspace:", style="Card.TLabel",
                   font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

        ttk.Label(content, text="Browse auto-saves your workspace folder.\nRestore defaults to the app directory.",
                   style="Card.TLabel", font=("Segoe UI", 8)).pack(anchor="w")

        ttk.Button(content, text="Restore Default Workspace",
                   command=self.restore_workspace_default).pack(anchor="center", pady=(8, 0))

        sep2 = tk.Frame(content, height=1, bg=self.colors["border"])
        sep2.pack(fill=tk.X, pady=(14, 10))

        ttk.Label(content, text="Quick WAD Loading:", style="Card.TLabel",
                   font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

        ttk.Label(content, text="Remembers your last loaded WAD for the ⚡ button.\nClearing removes the stored path.",
                   style="Card.TLabel", font=("Segoe UI", 8)).pack(anchor="w")

        clear_qwl_btn = ttk.Button(content, text="Clear Quick WAD Loading",
                                    command=self.clear_quickload)
        clear_qwl_btn.pack(anchor="center", pady=(8, 0))
        if not self.last_wad_path.get():
            clear_qwl_btn.config(state="disabled")
        self._qwl_clear_btn = clear_qwl_btn

        btn_row = ttk.Frame(content, style="Card.TFrame")
        btn_row.pack(pady=(16, 0))

        ttk.Button(btn_row, text="Close", style="Primary.TButton",
                   command=lambda: self._close_settings(dialog)).pack()

        dialog.update_idletasks()
        w = dialog.winfo_reqwidth()
        h = dialog.winfo_reqheight()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dialog.geometry(f"+{px}+{py}")

    def _order_label_from_token(self, token):
        return ORDER_OPTIONS.get(token, ORDER_OPTIONS["alphabetical"])

    def _on_order_selected(self, var, combo):
        label = combo.get()
        for token, lbl in ORDER_OPTIONS.items():
            if lbl == label:
                var.set(token)
                break

    def _close_settings(self, dialog):
        if not backend.save_settings(self.workspace_dir.get(), self.export_format.get(),
                                     wad_texture_order=self.wad_texture_order.get(),
                                     workspace_order=self.workspace_order.get(),
                                     wad_format=self.wad_format_default.get()):
            self.log("Failed to save settings to config.json", "warning")
        dialog.destroy()

    def show_hotkeys(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Keyboard Shortcuts")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg=self.colors["card"])

        content = ttk.Frame(dialog, style="Card.TFrame")
        content.pack(fill=tk.BOTH, expand=True, padx=24, pady=28)

        hotkeys = [
            ("F5", "Refresh all panels"),
            ("F2", "Rename selected item\n(workspace file or WAD texture)"),
            ("Delete", "Delete selected texture\n(when focus not in a text field)"),
            ("Ctrl + MouseWheel", "Zoom preview in/out (Windows & Linux)"),
            ("Double-click", "Open image in system viewer (workspace) /\nrename texture in place (WAD)"),
        ]

        for i, (key, desc) in enumerate(hotkeys):
            row = ttk.Frame(content, style="Card.TFrame")
            row.pack(fill=tk.X, pady=(0, 12) if i < len(hotkeys) - 1 else (0, 0))

            key_lbl = ttk.Label(row, text=key, style="Card.TLabel",
                                font=("Segoe UI", 10, "bold"),
                                foreground=self.colors["accent"])
            key_lbl.pack(side=tk.LEFT, padx=(0, 14))

            desc_lbl = ttk.Label(row, text=desc, style="Card.TLabel",
                                 font=("Segoe UI", 10),
                                 anchor="w", justify=tk.LEFT)
            desc_lbl.pack(side=tk.LEFT)

        btn_row = ttk.Frame(content, style="Card.TFrame")
        btn_row.pack(pady=(20, 0))

        ttk.Button(btn_row, text="Close", style="Primary.TButton",
                   command=dialog.destroy).pack()

        dialog.update_idletasks()
        w = dialog.winfo_reqwidth()
        h = dialog.winfo_reqheight()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dialog.geometry(f"+{px}+{py}")

    def browse_workspace(self):
        dir_path = filedialog.askdirectory(initialdir=self.workspace_dir.get(), title="Select Workspace Folder")
        if dir_path:
            self.workspace_dir.set(dir_path)
            if not backend.save_settings(dir_path, self.export_format.get()):
                self.log("Failed to persist workspace path to config.json", "warning")
            self.refresh_all()

    def save_workspace_settings(self):
        folder = self.workspace_dir.get()
        if backend.save_settings(folder, self.export_format.get()):
            self.log(f"Workspace path default successfully stored to config.json", "success")
            messagebox.showinfo("Settings Saved", "Current folder path saved as your default workspace!", parent=self.root)
        else:
            self.log("Failed to write configurations to config.json", "error")

    def restore_workspace_default(self):
        default_dir = backend.restore_default_settings()
        self.workspace_dir.set(default_dir)
        self.export_format.set("bmp")
        self.wad_texture_order.set("alphabetical")
        self.workspace_order.set("alphabetical")
        self.wad_format_default.set("WAD2")
        self.wad_format.set("WAD2")
        self.log(f"Workspace reset to executable directory default.", "info")
        self.refresh_all()

    def clear_quickload(self):
        self.last_wad_path.set("")
        backend.save_settings(self.workspace_dir.get(), self.export_format.get(), last_wad_path="")
        self.wad_quickload_btn.config(state="disabled")
        self.log("Quick WAD Loading path cleared.", "info")

    def browse_wad(self):
        file_path = filedialog.askopenfilename(
            initialdir=self.workspace_dir.get(),
            title="Select WAD File",
            filetypes=[("Quake/HL WAD Files", "*.wad"), ("All Files", "*.*")]
        )
        if file_path:
            self.target_wad_path.set(file_path)
            self._save_last_wad_path(file_path)
            self.refresh_wad()

    def create_new_wad(self):
        file_path = filedialog.asksaveasfilename(
            initialdir=self.workspace_dir.get(),
            title="Create New WAD",
            defaultextension=".wad",
            filetypes=[("Quake/HL WAD Files", "*.wad")]
        )
        if file_path:
            self.target_wad_path.set(file_path)
            self._save_last_wad_path(file_path)
            magic_bytes = self.wad_format.get().encode('ascii')
            wad = backend.WadFile(magic_bytes)
            try:
                wad.save(file_path)
                self.log(f"Created new empty {self.wad_format.get()} file: {os.path.basename(file_path)}", "success")
            except Exception as e:
                self.log(f"Failed to create new WAD: {str(e)}", "error")
            self.refresh_wad()

    def clear_wad(self):
        if not self.target_wad_path.get():
            return
        confirm = messagebox.askyesno(
            "Clear WAD",
            "This will unload the current WAD file and clear its texture list.\n\nProceed?",
            parent=self.root
        )
        if not confirm:
            return
        self.target_wad_path.set("")
        self.current_preview_image = None
        self.current_preview_source = None
        self.current_preview_name = None
        self.preview_canvas.delete("all")
        self.canvas_image_id = None
        self.wad_format.set(self.wad_format_default.get())
        self.refresh_wad()
        self.log("WAD file unloaded.", "info")

    def _save_last_wad_path(self, path):
        self.last_wad_path.set(path)
        backend.save_settings(self.workspace_dir.get(), self.export_format.get(), last_wad_path=path)
        self.wad_quickload_btn.config(state="normal")

    def quick_load_wad(self):
        path = self.last_wad_path.get()
        if not path:
            return
        if not os.path.exists(path):
            messagebox.showwarning("Quick Load", f"Last WAD not found:\n{path}", parent=self.root)
            return
        self.target_wad_path.set(path)
        self.refresh_wad()

    def on_format_changed(self, event=None):
        target = self.target_wad_path.get()
        reverted = False
        if target and os.path.exists(target):
            try:
                with open(target, 'rb') as f:
                    magic = f.read(4)
                sel_magic = self.wad_format.get().encode('ascii')
                if magic in (b'WAD2', b'WAD3') and magic != sel_magic:
                    self.log(f"Target file has magic {magic.decode('ascii')}, but dropdown is {self.wad_format.get()}. Changing dropdown to match file.", "warning")
                    self.wad_format.set(magic.decode('ascii'))
                    reverted = True
            except Exception:
                pass
        # Only adopt the dropdown as the default when it actually stuck (no loaded file with a different magic)
        if not reverted:
            self.wad_format_default.set(self.wad_format.get())
            backend.save_settings(self.workspace_dir.get(), self.export_format.get(),
                                  wad_format=self.wad_format_default.get())

    def select_all_images(self):
        self.tree_images.selection_set(self.tree_images.get_children())
        self.on_image_selection_changed()

    def clear_image_selection(self):
        self.tree_images.selection_remove(self.tree_images.get_children())
        self.on_image_selection_changed()

    def on_image_double_click(self, event):
        item = self.tree_images.focus()
        if not item:
            return
        vals = self.tree_images.item(item, "values")
        if vals:
            filename = vals[0]
            full_path = os.path.join(self.workspace_dir.get(), filename)
            if os.path.exists(full_path):
                self.log(f"Opening {filename} in system viewer...", "info")
                try:
                    if os.name == 'nt':
                        os.startfile(full_path)
                    elif sys.platform == 'darwin':
                        subprocess.call(('open', full_path))
                    else:
                        subprocess.call(('xdg-open', full_path))
                except Exception as e:
                    self.log(f"Could not open file: {str(e)}", "error")

    # ----------------------------------------------------------------------
    # Core Scan & Refresh (delegates to backend)
    # ----------------------------------------------------------------------

    def refresh_all(self):
        self.clear_log()
        self.log("Refreshing lists...", "info")
        self.refresh_images()
        self.refresh_wad()

    # ----------------------------------------------------------------------
    # Auto-Refresh (lightweight polling of folder & WAD snapshots)
    # ----------------------------------------------------------------------

    def _compute_folder_snapshot(self):
        """Returns {filename: (mtime_ns, size)} for supported image files, or None if the folder is missing."""
        folder = self.workspace_dir.get()
        if not os.path.isdir(folder):
            return None
        snapshot = {}
        try:
            for fname in os.listdir(folder):
                if fname.lower().endswith(backend.SUPPORTED_IMAGE_EXTENSIONS):
                    try:
                        st = os.stat(os.path.join(folder, fname))
                        snapshot[fname] = (st.st_mtime_ns, st.st_size)
                    except OSError:
                        continue
        except OSError:
            return None
        return snapshot

    def _compute_wad_snapshot(self):
        """Returns (path, mtime_ns, size) for the target WAD, or None if none is loaded/exists."""
        target = self.target_wad_path.get()
        if not target or not os.path.exists(target):
            return None
        try:
            st = os.stat(target)
            return (target, st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _auto_refresh_tick(self):
        if getattr(self, "_inline_edit_entry", None) is None:
            try:
                folder_snapshot = self._compute_folder_snapshot()
                if folder_snapshot != self._folder_snapshot:
                    self.refresh_images()
                wad_snapshot = self._compute_wad_snapshot()
                if wad_snapshot != self._wad_snapshot:
                    self.refresh_wad(quiet=True, preserve_search=True)
            except Exception:
                pass
        self._auto_refresh_id = self.root.after(2000, self._auto_refresh_tick)

    def refresh_images(self):
        saved_selection = self._selected_filenames()

        # Clear list
        for item in self.tree_images.get_children():
            self.tree_images.delete(item)

        self.detected_images = []
        folder = self.workspace_dir.get()

        try:
            result = backend.scan_workspace_images(folder, sort_alpha=(self.workspace_order.get() == "alphabetical"))
        except FileNotFoundError as e:
            self.log(str(e), "error")
            self._folder_snapshot = self._compute_folder_snapshot()
            return
        except Exception as e:
            self.log(f"Failed to scan directory: {str(e)}", "error")
            self._folder_snapshot = self._compute_folder_snapshot()
            return

        self.detected_images, warnings = result
        self._apply_workspace_tail_order()

        # Log any warnings from the scan
        for level, msg in warnings:
            self.log(msg, level)

        self.filter_images()
        self._restore_image_selection(saved_selection)
        self._folder_snapshot = self._compute_folder_snapshot()

    def _selected_filenames(self):
        names = []
        for item in self.tree_images.selection():
            vals = self.tree_images.item(item, "values")
            if vals:
                names.append(vals[0])
        return names

    def _selected_wad_names(self):
        names = []
        for item in self.tree_wad.selection():
            vals = self.tree_wad.item(item, "values")
            if vals:
                names.append(vals[0])
        return names

    def _restore_image_selection(self, names):
        if not names:
            return
        wanted = set(names)
        restored = [item for item in self.tree_images.get_children()
                    if (self.tree_images.item(item, "values") or [None])[0] in wanted]
        if restored:
            self.tree_images.selection_set(restored)
            self.tree_images.see(restored[0])
            self.on_image_selection_changed()

    def _restore_wad_selection(self, names):
        if not names:
            return
        wanted = set(names)
        restored = [item for item in self.tree_wad.get_children()
                    if (self.tree_wad.item(item, "values") or [None])[0] in wanted]
        if restored:
            self.tree_wad.selection_set(restored)
            self.tree_wad.see(restored[0])
            self.update_preview_from_selection()
            self._update_pack_status()

    def _select_image_by_filename(self, filename):
        for item in self.tree_images.get_children():
            vals = self.tree_images.item(item, "values")
            if vals and vals[0] == filename:
                self.tree_images.selection_set(item)
                self.tree_images.see(item)
                self.on_image_selection_changed()
                return

    def _select_wad_by_name(self, name):
        for item in self.tree_wad.get_children():
            vals = self.tree_wad.item(item, "values")
            if vals and vals[0] == name:
                self.tree_wad.selection_set(item)
                self.tree_wad.see(item)
                self.on_wad_selection_changed()
                return

    def _mark_workspace_tail(self, filename, old_name=None):
        if old_name:
            self._workspace_tail = [n for n in self._workspace_tail if n != old_name]
        self._workspace_tail = [n for n in self._workspace_tail if n != filename]
        self._workspace_tail.append(filename)

    def _apply_workspace_tail_order(self):
        """With 'move to end' ordering, keep renamed files at the end of the list
        (the scanner otherwise falls back to arbitrary filesystem order)."""
        if self.workspace_order.get() != "end":
            self._workspace_tail = []
            return
        present = {d["filename"] for d in self.detected_images}
        self._workspace_tail = [n for n in self._workspace_tail if n in present]
        rank = {n: i for i, n in enumerate(self._workspace_tail)}
        self.detected_images.sort(
            key=lambda d: (1, rank[d["filename"]], "") if d["filename"] in rank
            else (0, 0, d["filename"].lower())
        )

    def filter_images(self):
        # Repopulate Treeview based on filter
        for item in self.tree_images.get_children():
            self.tree_images.delete(item)
            
        query = self.search_query.get().lower().strip()
        
        for info in self.detected_images:
            if query and query not in info["filename"].lower() and query not in info["texname"].lower():
                continue
                
            item_id = self.tree_images.insert("", tk.END, values=(
                info["filename"],
                info["texname"],
                info["res"],
                info["format"],
                info["status"]
            ))
            
            # Tags for row color formatting
            status = info["status"]
            if status.startswith("ERR:") or status.startswith("Error"):
                self.tree_images.item(item_id, tags=("error",))
            elif status.startswith("WARN:"):
                self.tree_images.item(item_id, tags=("warning",))
            elif status.startswith("CONFLICT:"):
                self.tree_images.item(item_id, tags=("conflict",))
            elif status.startswith("DUP:"):
                self.tree_images.item(item_id, tags=("duplicate",))
            else:
                self.tree_images.item(item_id, tags=("ok",))
                
        # Configure tags colors in Treeview
        self.tree_images.tag_configure("error", foreground=self.colors["error"])
        self.tree_images.tag_configure("warning", foreground=self.colors["warning"])
        self.tree_images.tag_configure("conflict", foreground=self.colors["warning"])
        self.tree_images.tag_configure("duplicate", foreground=self.colors["subtext"])
        self.tree_images.tag_configure("ok", foreground=self.colors["text"])
        
        self.on_image_selection_changed()

    def _update_pack_status(self):
        valid = sum(1 for b in self.detected_images if b["valid"])
        selected = len(self.tree_images.selection())
        if selected > 0:
            valid_in_sel = 0
            for item in self.tree_images.selection():
                vals = self.tree_images.item(item, "values")
                if vals:
                    for info in self.detected_images:
                        if info["filename"] == vals[0] and info["valid"]:
                            valid_in_sel += 1
                            break
            self.pack_status_lbl.config(
                text=f"{valid_in_sel} valid of {selected} selected  —  ready to pack"
            )
        elif valid > 0:
            self.pack_status_lbl.config(
                text=f"{valid} valid textures available  —  select specific files or pack all"
            )
        else:
            self.pack_status_lbl.config(
                text="No valid textures found in the workspace"
            )

    def refresh_wad(self, quiet=False, preserve_search=False):
        saved_query = self.wad_search_query.get() if preserve_search else ""
        saved_selection = self._selected_wad_names()
        for item in self.tree_wad.get_children():
            self.tree_wad.delete(item)
        self.wad_entries = []
        self.wad_search_query.set(saved_query)

        target = self.target_wad_path.get()
        if not target:
            self.wad_title.config(text="Target WAD Textures — No WAD Loaded")
            self._wad_snapshot = self._compute_wad_snapshot()
            return

        if not os.path.exists(target):
            self.wad_title.config(text="Target WAD Textures — File Not Found")
            self._wad_snapshot = self._compute_wad_snapshot()
            return

        if not quiet:
            self.log(f"Reading target WAD file: {os.path.basename(target)}", "info")
        try:
            loaded_format, entries_list = backend.read_wad_contents(target, sort_alpha=(self.wad_texture_order.get() == "alphabetical"))

            self.wad_format.set(loaded_format)
            self.wad_title.config(text=f"Target WAD Textures — {loaded_format} loaded ({len(entries_list)} textures)")
            self.wad_entries = entries_list
            self.filter_wad()
            self._restore_wad_selection(saved_selection)

        except Exception as e:
            self.wad_title.config(text="Target WAD Textures — Error Reading File")
            self.log(f"Error loading target WAD: {str(e)}", "error")
        finally:
            self._wad_snapshot = self._compute_wad_snapshot()

    def filter_wad(self):
        for item in self.tree_wad.get_children():
            self.tree_wad.delete(item)

        query = self.wad_search_query.get().lower().strip()

        for entry in self.wad_entries:
            if query and query not in entry["name"].lower():
                continue
            self.tree_wad.insert("", tk.END, values=(
                entry["name"],
                entry["res"],
                entry["size"]
            ))

    # ----------------------------------------------------------------------
    # Preview helpers
    # ----------------------------------------------------------------------

    def _pack_btn(self, btn):
        btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

    def _hide_all_op_buttons(self):
        for btn in (self.op_btn_rename, self.op_btn_duplicate, self.op_btn_delete,
                     self.op_btn_export, self.op_btn_replace):
            btn.pack_forget()

    def _disable_all_op_buttons(self):
        self._hide_all_op_buttons()
        self.op_btn_rename.config(text="Rename")
        self.op_btn_duplicate.config(text="Duplicate")
        self.op_btn_delete.config(text="Delete")
        self.op_btn_export.config(text="Export")
        self.op_btn_replace.config(text="Replace")

    def _update_op_context(self, source, count=1):
        colors = self.colors
        plural = "s" if count > 1 else ""
        self._hide_all_op_buttons()

        if source == "workspace":
            self.source_context_label.config(
                text=f"▸ Workspace file{plural} selected — Rename, Duplicate & Delete operate on disk",
                foreground=colors["primary"]
            )
            self.op_btn_rename.config(text="Rename")
            self._pack_btn(self.op_btn_rename)
            self.op_btn_duplicate.config(text="Duplicate")
            self._pack_btn(self.op_btn_duplicate)
            self.op_btn_delete.config(text="Delete")
            self._pack_btn(self.op_btn_delete)
        elif source == "workspace_bulk":
            self.source_context_label.config(
                text=f"▸ {count} Workspace files selected — bulk delete only",
                foreground=colors["primary"]
            )
            self.op_btn_delete.config(text="Delete")
            self._pack_btn(self.op_btn_delete)
        elif source == "wad":
            self.source_context_label.config(
                text="▸ WAD texture selected — operates inside the open WAD",
                foreground=colors["accent"]
            )
            self.op_btn_rename.config(text="Rename")
            self._pack_btn(self.op_btn_rename)
            self.op_btn_delete.config(text="Delete")
            self._pack_btn(self.op_btn_delete)
            self.op_btn_export.config(text="Export")
            self._pack_btn(self.op_btn_export)
            self.op_btn_replace.config(text="Replace")
            self._pack_btn(self.op_btn_replace)
        elif source == "wad_bulk":
            self.source_context_label.config(
                text=f"▸ {count} WAD textures selected — bulk export/delete inside WAD",
                foreground=colors["accent"]
            )
            self.op_btn_delete.config(text="Delete")
            self._pack_btn(self.op_btn_delete)
            self.op_btn_export.config(text="Export")
            self._pack_btn(self.op_btn_export)
        else:
            self.source_context_label.config(
                text="Select an image to get started",
                foreground=colors["subtext"]
            )

    def _make_checkerboard(self, w, h, cell=10):
        key = (w, h, cell)
        if self._checkerboard_cache and self._checkerboard_cache[0] == key:
            return self._checkerboard_cache[1]

        tile = Image.new("RGB", (cell * 2, cell * 2), (24, 24, 37))
        light = (40, 40, 56)
        for y in range(cell):
            for x in range(cell):
                tile.putpixel((cell + x, y), light)
                tile.putpixel((x, cell + y), light)

        cb = Image.new("RGB", (w, h))
        for y in range(0, h, cell * 2):
            for x in range(0, w, cell * 2):
                cb.paste(tile, (x, y))
        self._checkerboard_cache = (key, cb)
        return cb

    def on_preview_motion(self, event):
        if not self.current_preview_image:
            self.pixel_info_lbl.config(text="")
            return
        img = self.current_preview_image
        cw = self.preview_canvas.winfo_width()
        ch = self.preview_canvas.winfo_height()

        if self.canvas_image_id:
            coords = self.preview_canvas.coords(self.canvas_image_id)
            if not coords:
                self.pixel_info_lbl.config(text="")
                return
            cx, cy = coords
            scaled_w = img.size[0] * self.zoom_level
            scaled_h = img.size[1] * self.zoom_level
            ix = event.x - cx + scaled_w // 2
            iy = event.y - cy + scaled_h // 2
            px = int(ix / self.zoom_level)
            py = int(iy / self.zoom_level)

            if 0 <= px < img.size[0] and 0 <= py < img.size[1]:
                pixel = img.getpixel((px, py))
                if isinstance(pixel, int):
                    self.pixel_info_lbl.config(text=f"X:{px} Y:{py}  idx:{pixel}")
                else:
                    r, g, b = pixel[:3]
                    self.pixel_info_lbl.config(text=f"X:{px} Y:{py}  R:{r} G:{g} B:{b}")
                return
        self.pixel_info_lbl.config(text="")

    def zoom_in(self):
        self.zoom_level = min(8.0, self.zoom_level * 1.25)
        self.zoom_fit_enabled = False
        self._update_zoom_label()
        self.update_preview_display()

    def zoom_out(self):
        self.zoom_level = max(0.125, self.zoom_level / 1.25)
        self.zoom_fit_enabled = False
        self._update_zoom_label()
        self.update_preview_display()

    def zoom_1to1(self):
        self.zoom_level = 1.0
        self.zoom_fit_enabled = False
        self._update_zoom_label()
        self.update_preview_display()

    def zoom_fit(self):
        self.zoom_fit_enabled = True
        self._update_zoom_label()
        self.update_preview_display()

    def _on_mousewheel_zoom(self, event):
        if self.current_preview_image:
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()

    def _update_zoom_label(self):
        if self.zoom_fit_enabled:
            self.zoom_label.config(text="Fit")
        else:
            self.zoom_label.config(text=f"{int(self.zoom_level * 100)}%")

    def _enable_zoom_controls(self, enable):
        state = tk.NORMAL if enable else tk.DISABLED
        self.zoom_out_btn.config(state=state)
        self.zoom_in_btn.config(state=state)
        self.zoom_fit_btn.config(state=state)
        self.zoom_label.config(state=state)
        if enable:
            if not self.zoom_hint_lbl.winfo_ismapped():
                self.zoom_hint_lbl.pack(side=tk.RIGHT, padx=5, before=self.pixel_info_lbl)
        else:
            self.zoom_hint_lbl.pack_forget()

    # ----------------------------------------------------------------------
    # Selection & Preview Handlers
    # ----------------------------------------------------------------------

    def on_image_selection_changed(self, event=None):
        if getattr(self, 'updating_selection', False):
            return
            
        selected_items = self.tree_images.selection()
        total_selected = len(selected_items)
        valid_selected = 0
        
        for item in selected_items:
            vals = self.tree_images.item(item, "values")
            if vals:
                filename = vals[0]
                for info in self.detected_images:
                    if info["filename"] == filename and info["valid"]:
                        valid_selected += 1
                        break
                        
        self.selection_lbl.config(text=f"{total_selected} / {len(self.detected_images)} selected ({valid_selected} valid)")
        
        # Clear WAD tree selection quietly
        if total_selected > 0:
            self.clear_tree_selection(self.tree_wad)
            
        self.update_preview_from_selection()
        self._update_pack_status()
        
    def on_wad_selection_changed(self, event=None):
        if getattr(self, 'updating_selection', False):
            return
            
        selected_items = self.tree_wad.selection()
        total_selected = len(selected_items)
        
        # Clear BMP tree selection quietly
        if total_selected > 0:
            self.clear_tree_selection(self.tree_images)
            
        self.update_preview_from_selection()

    def clear_tree_selection(self, tree):
        self.updating_selection = True
        tree.selection_remove(tree.selection())
        self.updating_selection = False

    def update_preview_from_selection(self):
        image_sel = self.tree_images.selection()
        wad_sel = self.tree_wad.selection()

        self.current_preview_image = None
        self.current_preview_source = None
        self.current_preview_name = None

        self.preview_canvas.delete("all")
        self.canvas_image_id = None

        if len(image_sel) == 1:
            vals = self.tree_images.item(image_sel[0], "values")
            if vals:
                filename = vals[0]
                full_path = os.path.join(self.workspace_dir.get(), filename)
                if os.path.exists(full_path):
                    try:
                        with Image.open(full_path) as img:
                            if img.size[0] * img.size[1] > 64_000_000:
                                raise ValueError("Image is too large to preview.")
                            img.load()
                            # Store an in-memory copy so the file handle is released
                            # (otherwise Windows locks the file while it is previewed).
                            preview = img.copy()
                        self.current_preview_image = preview
                        self.current_preview_source = "workspace"
                        self.current_preview_name = filename

                        self.meta_name_lbl.config(text=f"Name: {filename}")
                        self.meta_res_lbl.config(text=f"Resolution: {img.size[0]}x{img.size[1]}")
                        self.meta_src_lbl.config(text="Source: Workspace Image")
                        self.meta_info_lbl.config(text=f"Format: {img.mode}")
                    except Exception as e:
                        self._draw_placeholder(f"Error:\n{str(e)[:40]}")
                        self.meta_name_lbl.config(text=f"Name: {filename}")
                        self.meta_res_lbl.config(text="Resolution: Unknown")
                        self.meta_src_lbl.config(text="Source: Workspace Image")
                        self.meta_info_lbl.config(text="Format: Unknown")

        elif len(image_sel) > 1:
            self.current_preview_source = "workspace_bulk"
            count = len(image_sel)
            self._draw_placeholder(f"{count} files\nselected")
            self.meta_name_lbl.config(text=f"Multiple Files ({count})")
            self.meta_res_lbl.config(text="-")
            self.meta_src_lbl.config(text="Source: Workspace Images")
            self.meta_info_lbl.config(text="-")

        elif len(wad_sel) == 1:
            vals = self.tree_wad.item(wad_sel[0], "values")
            if vals:
                entry_name = vals[0]
                # Selection is actionable (rename/delete/export/replace) regardless of
                # whether the lump can be decoded for preview.
                self.current_preview_source = "wad"
                self.current_preview_name = entry_name
                target = self.target_wad_path.get()
                if target and os.path.exists(target):
                    try:
                        wad = backend.WadFile.load(target)
                        if entry_name in wad.entries:
                            entry = wad.entries[entry_name]
                            img = backend.decode_miptex_to_image(entry.data, self.wad_format.get())
                            self.current_preview_image = img

                            self.meta_name_lbl.config(text=f"Name: {entry_name}")
                            self.meta_res_lbl.config(text=f"Resolution: {img.size[0]}x{img.size[1]}")
                            self.meta_src_lbl.config(text="Source: WAD Texture")
                            self.meta_info_lbl.config(text=f"Format: {self.wad_format.get()} Lump")
                    except Exception as e:
                        self._draw_placeholder(f"Decode error:\n{str(e)[:40]}")
                        self.meta_name_lbl.config(text=f"Name: {entry_name}")
                        self.meta_res_lbl.config(text="Resolution: Unknown")
                        self.meta_src_lbl.config(text="Source: WAD Texture")
                        self.meta_info_lbl.config(text="Format: Unknown")

        elif len(wad_sel) > 1:
            self.current_preview_source = "wad_bulk"
            count = len(wad_sel)
            self._draw_placeholder(f"{count} textures\nselected")
            self.meta_name_lbl.config(text=f"Multiple Textures ({count})")
            self.meta_res_lbl.config(text="-")
            self.meta_src_lbl.config(text="Source: WAD Textures")
            self.meta_info_lbl.config(text="-")

        else:
            self._draw_placeholder("Select an image\nto preview")
            self.meta_name_lbl.config(text="Name: -")
            self.meta_res_lbl.config(text="Resolution: -")
            self.meta_src_lbl.config(text="Source: -")
            self.meta_info_lbl.config(text="Format: -")

        self._update_op_context(
            self.current_preview_source,
            len(image_sel) if self.current_preview_source in ("workspace", "workspace_bulk") else len(wad_sel)
        )

        if self.current_preview_source in ("workspace", "wad"):
            self.zoom_fit_enabled = True
            self._update_zoom_label()
            self._enable_zoom_controls(True)
        else:
            self._enable_zoom_controls(False)

        self.update_preview_display()

    def _draw_placeholder(self, text):
        self.preview_canvas.delete("all")
        self.canvas_image_id = None
        cw = max(60, self.preview_canvas.winfo_width())
        ch = max(60, self.preview_canvas.winfo_height())
        self.preview_canvas.create_text(
            cw // 2, ch // 2,
            text=text, fill=self.colors["subtext"],
            font=("Segoe UI", 10), anchor="center"
        )

    def update_preview_display(self):
        self.preview_canvas.delete("all")
        self.canvas_image_id = None

        if not self.current_preview_image:
            self._draw_placeholder("Select an image\nto preview")
            return

        img = self.current_preview_image
        orig_w, orig_h = img.size
        cw = max(60, self.preview_canvas.winfo_width())
        ch = max(60, self.preview_canvas.winfo_height())

        if self.zoom_fit_enabled:
            self.zoom_level = min(cw / orig_w, ch / orig_h)
            self._update_zoom_label()
        elif self.zoom_level > 0:
            # Clamp huge zooms so the preview canvas cannot allocate enormous images.
            max_zoom = math.sqrt(MAX_PREVIEW_PIXELS / float(orig_w * orig_h))
            if self.zoom_level > max_zoom:
                self.zoom_level = max(0.125, max_zoom)
                self._update_zoom_label()

        scaled_w = int(orig_w * self.zoom_level)
        scaled_h = int(orig_h * self.zoom_level)

        if scaled_w < 1 or scaled_h < 1:
            return

        # Normalise every source mode (RGB, CMYK, 1, I;16, ...) to RGBA so it can be
        # used as a paste mask; Pillow rejects RGB/CMYK masks with "bad transparency mask".
        display_img = img if img.mode == "RGBA" else img.convert("RGBA")

        resample = Image.Resampling.NEAREST if self.zoom_level >= 1.0 else Image.Resampling.BILINEAR
        scaled_img = display_img.resize((scaled_w, scaled_h), resample)

        cb = self._make_checkerboard(scaled_w, scaled_h, cell=max(6, int(8 * self.zoom_level)))
        cb.paste(scaled_img, (0, 0), scaled_img)

        self._preview_photo = ImageTk.PhotoImage(cb)
        x = cw // 2
        y = ch // 2
        self.canvas_image_id = self.preview_canvas.create_image(
            x, y, image=self._preview_photo, anchor="center"
        )

    def on_preview_frame_resize(self, event=None):
        if self.current_preview_image and self.zoom_fit_enabled:
            self.zoom_level = 0
        self.update_preview_display()

    # ----------------------------------------------------------------------
    # Operation Handlers (delegate to backend, handle UI feedback)
    # ----------------------------------------------------------------------

    def on_op_rename(self):
        source = self.current_preview_source
        name = self.current_preview_name
        
        if source == "workspace":
            new_name = simpledialog.askstring("Rename Workspace File", "Enter new filename:", initialvalue=name, parent=self.root)
            if new_name:
                try:
                    final_name = backend.rename_workspace_file(self.workspace_dir.get(), name, new_name)
                    self.log(f"Renamed file '{name}' to '{final_name}'", "success")
                    if self.workspace_order.get() == "end":
                        self._mark_workspace_tail(final_name, old_name=name)
                    self.refresh_images()
                    self._select_image_by_filename(final_name)
                except FileNotFoundError:
                    return
                except FileExistsError as e:
                    messagebox.showerror("Error", str(e), parent=self.root)
                except Exception as e:
                    self.log(f"Failed to rename file: {str(e)}", "error")
                    msg = f"Failed to rename file:\n{str(e)}"
                    if "WinError 32" in str(e) or "being used by another process" in str(e):
                        msg += "\n\nThe file may be open in another program (image viewer/editor).\nClose it and try again."
                    messagebox.showerror("Error", msg, parent=self.root)
                    
        elif source == "wad":
            new_name = simpledialog.askstring("Rename WAD Texture", "Enter new texture name (max 15 chars):", initialvalue=name, parent=self.root)
            if new_name:
                self._do_rename_wad_texture(name, new_name)

    def on_op_duplicate(self):
        if self.current_preview_source != "workspace":
            return
        name = self.current_preview_name
        if not name:
            return
        folder = self.workspace_dir.get()
        base, ext = os.path.splitext(name)
        candidate = f"{base} - Copy{ext}"
        counter = 2
        while os.path.exists(os.path.join(folder, candidate)):
            candidate = f"{base} - Copy ({counter}){ext}"
            counter += 1
        new_name = simpledialog.askstring("Duplicate Workspace File", "New filename:", initialvalue=candidate, parent=self.root)
        if not new_name:
            return
        try:
            final_name = backend.duplicate_workspace_file(folder, name, new_name)
            self.log(f"Duplicated '{name}' to '{final_name}'", "success")
            if self.workspace_order.get() == "end":
                self._mark_workspace_tail(final_name)
            self.refresh_images()
            self._select_image_by_filename(final_name)
        except FileExistsError as e:
            messagebox.showerror("Error", str(e), parent=self.root)
        except Exception as e:
            self.log(f"Failed to duplicate file: {str(e)}", "error")
            msg = f"Failed to duplicate file:\n{str(e)}"
            if "WinError 32" in str(e) or "being used by another process" in str(e):
                msg += "\n\nThe file may be open in another program (image viewer/editor).\nClose it and try again."
            messagebox.showerror("Error", msg, parent=self.root)

    def _do_rename_wad_texture(self, old_name, new_name):
        """Shared WAD texture rename commit used by the dialog and inline editor."""
        target_path = self.target_wad_path.get()
        if not target_path or not os.path.exists(target_path):
            return
        try:
            final_name = backend.rename_wad_entry(target_path, old_name, new_name)
        except ValueError as e:
            messagebox.showerror("Error", str(e), parent=self.root)
            return False
        except KeyError as e:
            messagebox.showerror("Error", str(e), parent=self.root)
            return False
        except Exception as e:
            self.log(f"Failed to rename WAD texture: {str(e)}", "error")
            messagebox.showerror("Error", f"Failed to rename WAD texture:\n{str(e)}", parent=self.root)
            return False

        if final_name == old_name:
            return False
        self.log(f"Renamed WAD texture '{old_name}' to '{final_name}'", "success")
        self.refresh_wad()
        self._select_wad_by_name(final_name)
        return True

    def on_wad_inline_rename(self, event=None):
        """In-place inline rename of the WAD texture under the cursor / focus (F2 / double-click)."""
        item = self.tree_wad.focus()
        if not item:
            return
        vals = self.tree_wad.item(item, "values")
        if not vals:
            return
        current_name = vals[0]

        bbox = self.tree_wad.bbox(item, "name")
        if not bbox:
            return
        x, y, w, h = bbox

        self._inline_edit_entry = ttk.Entry(self.tree_wad)
        self._inline_edit_entry.place(x=x, y=y, width=w, height=h)
        self._inline_edit_entry.insert(0, current_name)
        self._inline_edit_entry.select_range(0, tk.END)
        self._inline_edit_entry.icursor(tk.END)
        self._inline_edit_entry.focus_set()
        self._inline_rename_target = (item, current_name)

        self._inline_edit_entry.bind("<Return>", self._commit_inline_rename)
        self._inline_edit_entry.bind("<Escape>", self._cancel_inline_rename)
        self._inline_edit_entry.bind("<FocusOut>", self._cancel_inline_rename)

    def _commit_inline_rename(self, event=None):
        entry = getattr(self, "_inline_edit_entry", None)
        if entry is None:
            return "break"
        new_name = entry.get()
        target = getattr(self, "_inline_rename_target", None)
        self._cancel_inline_rename()
        if target:
            item, current_name = target
            if new_name and new_name.strip():
                self._do_rename_wad_texture(current_name, new_name)
            else:
                self.tree_wad.selection_set(item)
                self.tree_wad.see(item)
        return "break"

    def _cancel_inline_rename(self, event=None):
        entry = getattr(self, "_inline_edit_entry", None)
        if entry is None:
            return
        entry.destroy()
        self._inline_edit_entry = None
        self._inline_rename_target = None

    def _on_delete_key(self, event):
        focused = self.root.focus_get()
        if focused is not None:
            try:
                widget_class = focused.winfo_class()
            except tk.TclError:
                widget_class = ""
            # Never delete a texture while the user is typing in a field.
            if widget_class in ("Entry", "TEntry", "Text", "TCombobox", "Combobox",
                                "Spinbox", "TSpinbox", "Listbox"):
                return
        if getattr(self, "_inline_edit_entry", None) is not None:
            return
        self.on_op_delete()

    def on_op_delete(self):
        source = self.current_preview_source
        
        if source == "workspace":
            name = self.current_preview_name
            if messagebox.askyesno("Delete File", f"Delete '{name}' from the workspace?\n\nIt will be moved to the Recycle Bin.", parent=self.root):
                success, errors = backend.delete_workspace_files(self.workspace_dir.get(), [name])
                if errors:
                    for fname, err in errors:
                        self.log(f"Failed to delete '{fname}': {err}", "error")
                    messagebox.showerror("Error", f"Failed to delete file:\n{errors[0][1]}", parent=self.root)
                else:
                    self.log(f"Deleted file '{name}'", "success")
                self.refresh_images()
                    
        elif source == "workspace_bulk":
            sel = self.tree_images.selection()
            filenames = []
            for item in sel:
                vals = self.tree_images.item(item, "values")
                if vals:
                    filenames.append(vals[0])
            if not filenames:
                return
            if messagebox.askyesno("Delete Files", f"Delete these {len(filenames)} files from the workspace?\n\nThey will be moved to the Recycle Bin.", parent=self.root):
                success, errors = backend.delete_workspace_files(self.workspace_dir.get(), filenames)
                for fname, err in errors:
                    self.log(f"Failed to delete '{fname}': {err}", "error")
                self.log(f"Deleted {success} of {len(filenames)} files", "success" if success == len(filenames) else "warning")
                self.refresh_images()
                
        elif source == "wad":
            name = self.current_preview_name
            target_path = self.target_wad_path.get()
            if not target_path or not os.path.exists(target_path):
                return
            if messagebox.askyesno("Delete Texture", f"Delete texture '{name}' from the WAD?\n\nThis action is permanent and cannot be undone.", parent=self.root):
                try:
                    count = backend.delete_wad_entries(target_path, [name])
                    if count > 0:
                        self.log(f"Deleted texture '{name}' from WAD", "success")
                    else:
                        self.log(f"Failed to delete texture: Entry '{name}' not found", "error")
                    self.refresh_wad()
                except Exception as e:
                    self.log(f"Failed to delete texture: {str(e)}", "error")
                    messagebox.showerror("Error", f"Failed to delete texture:\n{str(e)}", parent=self.root)
                    
        elif source == "wad_bulk":
            sel = self.tree_wad.selection()
            names = []
            for item in sel:
                vals = self.tree_wad.item(item, "values")
                if vals:
                    names.append(vals[0])
            if not names:
                return
            target_path = self.target_wad_path.get()
            if not target_path or not os.path.exists(target_path):
                return
            if messagebox.askyesno("Delete Textures", f"Delete these {len(names)} textures from the WAD?\n\nThis action is permanent and cannot be undone.", parent=self.root):
                try:
                    count = backend.delete_wad_entries(target_path, names)
                    self.log(f"Deleted {count} of {len(names)} textures from WAD", "success")
                    self.refresh_wad()
                except Exception as e:
                    self.log(f"Failed to delete textures: {str(e)}", "error")
                    messagebox.showerror("Error", f"Failed to delete textures:\n{str(e)}", parent=self.root)

    def on_op_export(self):
        source = self.current_preview_source
        ext = self.export_format.get()

        if source == "wad":
            name = self.current_preview_name
            target_path = self.target_wad_path.get()
            if not target_path or not os.path.exists(target_path):
                return
            filename = filedialog.asksaveasfilename(
                initialdir=self.workspace_dir.get(),
                initialfile=f"{backend._safe_texture_filename(name)}.{ext}",
                defaultextension=f".{ext}",
                filetypes=[("BMP Files", "*.bmp"), ("PNG Files", "*.png"), ("All Files", "*.*")],
                title="Export Texture",
                parent=self.root
            )
            if filename:
                try:
                    backend.export_wad_entry(target_path, name, filename, self.wad_format.get())
                    self.log(f"Exported texture '{name}' to '{filename}'", "success")
                    messagebox.showinfo("Export Successful", f"Successfully exported texture '{name}' to {os.path.basename(filename)}", parent=self.root)
                except KeyError as e:
                    self.log(f"Failed to export: {str(e)}", "error")
                except Exception as e:
                    self.log(f"Failed to export texture: {str(e)}", "error")
                    messagebox.showerror("Export Error", f"Failed to export texture:\n{str(e)}", parent=self.root)
                    
        elif source == "wad_bulk":
            sel = self.tree_wad.selection()
            names = []
            for item in sel:
                vals = self.tree_wad.item(item, "values")
                if vals:
                    names.append(vals[0])
            if not names:
                return
            target_path = self.target_wad_path.get()
            if not target_path or not os.path.exists(target_path):
                return
            export_dir = filedialog.askdirectory(
                initialdir=self.workspace_dir.get(),
                title=f"Export {len(names)} Textures to Folder ({ext.upper()})",
                parent=self.root
            )
            if export_dir:
                try:
                    count = backend.export_wad_entries_bulk(target_path, names, export_dir, self.wad_format.get(), ext=ext)
                    self.log(f"Exported {count} of {len(names)} textures to '{export_dir}'", "success")
                    messagebox.showinfo("Export Complete", f"Successfully exported {count} textures to:\n{export_dir}", parent=self.root)
                except Exception as e:
                    self.log(f"Failed bulk export: {str(e)}", "error")
                    messagebox.showerror("Export Error", f"Failed bulk export:\n{str(e)}", parent=self.root)

    def on_op_replace(self):
        source = self.current_preview_source
        name = self.current_preview_name
        target_path = self.target_wad_path.get()
        
        if source == "wad" and target_path and os.path.exists(target_path):
            try:
                exp_w, exp_h = backend.get_wad_entry_dimensions(target_path, name)
            except Exception:
                exp_w, exp_h = None, None

            dims_hint = f" (must be {exp_w}x{exp_h})" if exp_w else ""
            image_path = filedialog.askopenfilename(
                initialdir=self.workspace_dir.get(),
                title=f"Replace texture '{name}'{dims_hint} — select replacement image",
                filetypes=[
                    ("All Supported Images", "*.bmp;*.png;*.tga;*.pcx;*.jpg;*.jpeg;*.gif"),
                    ("BMP Files", "*.bmp"), 
                    ("PNG Files", "*.png"), 
                    ("TGA Files", "*.tga"),
                    ("PCX Files", "*.pcx"),
                    ("JPEG Files", "*.jpg;*.jpeg"),
                    ("All Files", "*.*")
                ],
                parent=self.root
            )
            if image_path:
                if not messagebox.askyesno(
                    "Confirm Replace",
                    f"Replace texture '{name}' pixel data with '{os.path.basename(image_path)}'?\n\n"
                    f"This will overwrite the texture data inside the WAD.",
                    parent=self.root
                ):
                    return
                try:
                    backend.replace_wad_entry(target_path, name, image_path, self.wad_format.get())
                    self.log(f"Replaced texture '{name}' inside WAD with '{os.path.basename(image_path)}'", "success")
                    self.refresh_wad()
                    self._select_wad_by_name(name)
                except ValueError as e:
                    messagebox.showerror("Invalid Size", str(e), parent=self.root)
                except Exception as e:
                    self.log(f"Failed to replace texture: {str(e)}", "error")
                    messagebox.showerror("Replacement Error", f"Failed to replace texture:\n{str(e)}", parent=self.root)

    def convert_wad_format(self):
        target_path = self.target_wad_path.get()
        if not target_path or not os.path.exists(target_path):
            messagebox.showwarning("No WAD", "Please load a WAD file first.", parent=self.root)
            return
            
        current_format = self.wad_format.get()
        target_format = "WAD3" if current_format == "WAD2" else "WAD2"
        
        if messagebox.askyesno("Convert WAD Format", f"Are you sure you want to convert the open WAD from {current_format} to {target_format}?\n\nColours are converted between the Quake palette and each texture's embedded palette. The WAD file is rewritten.", parent=self.root):
            try:
                modified = backend.convert_wad_format_file(target_path, current_format, target_format)
                self.wad_format.set(target_format)
                self.log(f"Converted WAD format to {target_format}. Modified {modified} entries.", "success")
                self.refresh_wad()
            except Exception as e:
                self.log(f"Failed to convert WAD format: {str(e)}", "error")
                messagebox.showerror("Conversion Error", f"Failed to convert WAD format:\n{str(e)}", parent=self.root)

    # ----------------------------------------------------------------------
    # Textures Packing Execution
    # ----------------------------------------------------------------------

    def _confirm_overwrite(self, collisions):
        """Custom dialog asking how to handle textures whose names already exist in the WAD."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Existing Textures")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg=self.colors["card"])

        content = ttk.Frame(dialog, style="Card.TFrame")
        content.pack(fill=tk.BOTH, expand=True, padx=20, pady=18)

        ttk.Label(content, text=f"{len(collisions)} of the selected textures already exist in the WAD",
                  style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(content, text="and will be OVERWRITTEN by the new image:",
                  style="Card.TLabel").pack(anchor="w", pady=(0, 6))
        ttk.Label(content, text=", ".join(collisions), style="Card.TLabel", font=("Segoe UI", 9, "italic"),
                  wraplength=420, justify=tk.LEFT, anchor="w").pack(anchor="w", pady=(0, 12))

        result = {"value": None}

        def choose(val):
            result["value"] = val
            dialog.destroy()

        btn_row = ttk.Frame(content, style="Card.TFrame")
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="Overwrite All", style="Primary.TButton",
                   command=lambda: choose("overwrite")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        ttk.Button(btn_row, text="Skip Existing",
                   command=lambda: choose("skip")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        ttk.Button(btn_row, text="Cancel",
                   command=lambda: choose("cancel")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))

        dialog.update_idletasks()
        w = dialog.winfo_reqwidth()
        h = dialog.winfo_reqheight()
        px = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        py = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dialog.geometry(f"+{px}+{py}")
        dialog.wait_window()
        return result["value"]

    def pack_textures(self):
        target_path = self.target_wad_path.get()
        if not target_path:
            messagebox.showwarning("No WAD Selected", "Please select or create a WAD file before packing.", parent=self.root)
            return

        # Never let a stale dropdown corrupt an existing WAD: align with the file's real magic.
        if os.path.exists(target_path) and os.path.getsize(target_path) > 0:
            try:
                with open(target_path, "rb") as f:
                    magic = f.read(4)
            except OSError as e:
                messagebox.showerror("Cannot Open Target", f"Could not read the target file:\n{e}", parent=self.root)
                return
            if magic not in (b"WAD2", b"WAD3"):
                messagebox.showerror(
                    "Invalid Target",
                    "The target file is not a WAD2/WAD3 file.\n\n"
                    "Choose an existing WAD or create a new one; WADForge will not overwrite other files.",
                    parent=self.root,
                )
                return
            file_format = magic.decode("ascii")
            if file_format != self.wad_format.get():
                self.wad_format.set(file_format)
                self.log(f"Target WAD is {file_format}; switched the format dropdown to match.", "warning")

        selected_items = self.tree_images.selection()

        # If nothing is selected, prompt to pack all valid files
        if not selected_items:
            valid_images = [b for b in self.detected_images if b["valid"]]
            if not valid_images:
                messagebox.showerror("No Textures to Pack", "No valid image files were found in the workspace folder.", parent=self.root)
                return
            reply = messagebox.askyesno("Pack All Textures?", f"No specific textures selected. Do you want to pack all {len(valid_images)} valid textures?", parent=self.root)
            if not reply:
                return
            to_pack = valid_images
        else:
            to_pack = []
            for item in selected_items:
                vals = self.tree_images.item(item, "values")
                if vals:
                    filename = vals[0]
                    for info in self.detected_images:
                        if info["filename"] == filename:
                            if info["valid"]:
                                to_pack.append(info)
                            else:
                                self.log(f"Skipping invalid file '{filename}': {info['status']}", "warning")
                            break
                            
        if not to_pack:
            self.log("No valid textures selected for packing.", "error")
            return

        # Detect textures whose names already exist in the WAD and ask before overwriting
        try:
            existing_names = backend.wad_entry_names(target_path)
        except Exception:
            existing_names = set()
        collisions = []
        seen = set()
        for info in to_pack:
            if info["texname"] in existing_names and info["texname"] not in seen:
                seen.add(info["texname"])
                collisions.append(info["texname"])
        if collisions:
            decision = self._confirm_overwrite(collisions)
            if decision == "cancel":
                return
            if decision == "skip":
                skip_set = set(collisions)
                to_pack = [info for info in to_pack if info["texname"] not in skip_set]
                self.log(f"Skipped {len(collisions)} texture(s) already present in the WAD: {', '.join(collisions)}", "warning")
                if not to_pack:
                    self.log("Nothing to pack — all selected textures already exist in the WAD.", "warning")
                    return

        self.log(f"Starting compilation of {len(to_pack)} textures...", "info")
        self.pack_status_lbl.config(text=f"Packing {len(to_pack)} textures...")
        self.progress["maximum"] = len(to_pack)
        self.progress["value"] = 0
        
        def progress_cb(current, total, message, level):
            self.log(message, level)
            self.progress["value"] = current
            if current > 0:
                self.pack_status_lbl.config(text=f"Packing... {current} / {total}")
            self.root.update_idletasks()
        
        try:
            success_count = backend.pack_textures_to_wad(
                target_path, to_pack, self.wad_format.get(), progress_cb
            )
        except Exception as e:
            self.progress["value"] = 0
            self.pack_status_lbl.config(text="Packing failed")
            self.log(f"Packing failed: {str(e)}", "error")
            messagebox.showerror("Packing Failed", f"Could not pack textures:\n{str(e)}", parent=self.root)
            return

        if success_count > 0:
            self.log(f"WAD successfully packed! Added/Updated {success_count} textures.", "success")
            messagebox.showinfo("Packing Complete", f"Successfully packed {success_count} textures to {os.path.basename(target_path)}", parent=self.root)
        else:
            self.log("No textures were successfully compiled.", "error")
            messagebox.showwarning("Packing Failed", "No textures were compiled.", parent=self.root)
            
        self.progress["value"] = 0
        self.pack_status_lbl.config(text=f"Done  —  {success_count} textures packed")
        self.refresh_all()

    # ----------------------------------------------------------------------
    # Treeview Column Sorting Utility
    # ----------------------------------------------------------------------

    def sort_tree(self, tree, col, reverse):
        l = [(tree.set(k, col), k) for k in tree.get_children('')]
        
        def get_sort_key(item):
            val = str(item[0])
            if val.isdigit():
                return (0, int(val), "")
            match = re.match(r'^(\d+)x(\d+)$', val)
            if match:
                return (0, int(match.group(1)) * int(match.group(2)), val)
            return (1, 0, val.lower())
            
        l.sort(key=get_sort_key, reverse=reverse)
        
        for index, (val, k) in enumerate(l):
            tree.move(k, '', index)
            
        tree.heading(col, command=lambda: self.sort_tree(tree, col, not reverse))