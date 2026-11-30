"""GUI smoke tests for WADForge (tkinter).

These tests create a real window (positioned off-screen where possible) and drive the
application through its normal handlers. Run with:

    python -m pytest tests -q
"""
import os
import sys
import tempfile
import shutil
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import tkinter as tk
from PIL import Image

import backend
import GUI


class GuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config_dir = tempfile.mkdtemp(prefix="wadforge_gui_cfg_")
        os.environ["WADFORGE_CONFIG_DIR"] = cls.config_dir
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - headless environments
            raise unittest.SkipTest(f"Tk unavailable: {exc}")
        cls.root.geometry("1100x700+0+0")
        cls.app = GUI.WADForgeApp(cls.root)
        cls.app.root.after_cancel(cls.app._auto_refresh_id)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        shutil.rmtree(cls.config_dir, ignore_errors=True)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="wadforge_gui_case_")
        self.app.workspace_dir.set(self.dir)
        self.app.target_wad_path.set("")
        self.app.wad_format.set("WAD2")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    # ---------------------------------------------------------------- helpers
    def make_image(self, name, mode="RGB", size=(64, 64), color=(30, 90, 200)):
        p = os.path.join(self.dir, name)
        Image.new(mode, size, color).save(p)
        return p

    def make_wad(self, name="target.wad", entries=("abc",), fmt="WAD3"):
        wad = backend.WadFile(fmt.encode())
        lump = backend.compile_image_to_miptex(self.make_image("_src.png", "P", (64, 64), 5), "x", fmt)
        for entry_name in entries:
            wad.add_entry(backend.WadEntry(entry_name, lump))
        path = os.path.join(self.dir, name)
        wad.save(path)
        return path

    def select_image(self, filename):
        for item in self.app.tree_images.get_children():
            vals = self.app.tree_images.item(item, "values")
            if vals and vals[0] == filename:
                self.app.tree_images.selection_set(item)
                self.app.tree_images.focus(item)
                self.app.on_image_selection_changed()
                return
        raise AssertionError(f"{filename} not in workspace list")

    def dialog_patches(self):
        self.calls = []
        GUI.messagebox.askyesno = lambda *a, **k: (self.calls.append(("askyesno", a)), True)[1]
        GUI.messagebox.showinfo = lambda *a, **k: self.calls.append(("showinfo", a))
        GUI.messagebox.showwarning = lambda *a, **k: self.calls.append(("showwarning", a))
        GUI.messagebox.showerror = lambda *a, **k: self.calls.append(("showerror", a))

    # ---------------------------------------------------------------- tests
    def test_preview_supports_all_workspace_modes(self):
        self.make_image("indexed.png", "P", (64, 64), 5)
        self.make_image("rgb.png", "RGB")
        self.make_image("rgb.jpg", "RGB")
        self.make_image("gray.png", "L", (64, 64), 120)
        self.app.refresh_images()
        self.root.update()
        for name in ("indexed.png", "rgb.png", "rgb.jpg", "gray.png"):
            with self.subTest(name=name):
                self.select_image(name)
                self.root.update()
                self.assertEqual(self.app.current_preview_source, "workspace")
                self.assertIsNotNone(self.app.canvas_image_id)

    def test_action_buttons_visible_at_common_sizes(self):
        self.make_wad(entries=("abc",))
        self.app.target_wad_path.set(os.path.join(self.dir, "target.wad"))
        self.app.wad_format.set("WAD3")
        self.app.refresh_wad()
        self.root.update()

        for geometry in ("1100x700", "1366x730", "1440x800", "1600x900", "1920x991"):
            with self.subTest(geometry=geometry):
                self.root.geometry(geometry + "+0+0")
                self.root.update()
                self.app.tree_wad.selection_set(self.app.tree_wad.get_children()[0])
                self.app.on_wad_selection_changed()
                self.root.update()
                for btn in (self.app.op_btn_rename, self.app.op_btn_delete,
                            self.app.op_btn_export, self.app.op_btn_replace):
                    self.assertTrue(btn.winfo_ismapped(), f"{btn.cget('text')} hidden at {geometry}")
                    self.assertGreater(btn.winfo_width(), 30, f"{btn.cget('text')} too narrow at {geometry}")

    def test_sorting_mixed_values_does_not_raise(self):
        self.make_wad(entries=("123", "abc"))
        wad = backend.WadFile.load(os.path.join(self.dir, "target.wad"))
        wad.add_entry(backend.WadEntry("broken", b"short"))
        wad.save(os.path.join(self.dir, "target.wad"))
        self.app.target_wad_path.set(os.path.join(self.dir, "target.wad"))
        self.app.refresh_wad()
        self.root.update()
        for col in ("name", "res", "size"):
            with self.subTest(col=col):
                self.app.sort_tree(self.app.tree_wad, col, False)
                self.app.sort_tree(self.app.tree_wad, col, True)

    def test_refresh_preserves_selection_and_preview(self):
        self.make_wad(entries=("abc", "def"))
        self.app.target_wad_path.set(os.path.join(self.dir, "target.wad"))
        self.app.refresh_wad()
        self.root.update()
        self.app.tree_wad.selection_set(self.app.tree_wad.get_children()[1])
        self.app.on_wad_selection_changed()
        self.root.update()
        selected_name = self.app.current_preview_name

        self.app.refresh_wad(quiet=True, preserve_search=True)
        self.root.update()
        self.assertTrue(self.app.tree_wad.selection())
        self.assertEqual(self.app.current_preview_name, selected_name)
        self.assertEqual(self.app.current_preview_source, "wad")

    def test_refresh_images_preserves_selection(self):
        self.make_image("a.png")
        self.make_image("b.png")
        self.app.refresh_images()
        self.root.update()
        self.select_image("b.png")
        self.app.refresh_images()
        self.root.update()
        selected = [self.app.tree_images.item(i, "values")[0] for i in self.app.tree_images.selection()]
        self.assertEqual(selected, ["b.png"])

    def test_delete_key_ignores_text_focus(self):
        self.make_wad(entries=("abc",))
        self.app.target_wad_path.set(os.path.join(self.dir, "target.wad"))
        self.app.refresh_wad()
        self.root.update()
        self.app.tree_wad.selection_set(self.app.tree_wad.get_children()[0])
        self.app.on_wad_selection_changed()
        self.root.update()

        calls = []
        original = self.app.on_op_delete
        self.app.on_op_delete = lambda: calls.append(1)
        try:
            self.app.ws_entry.focus_set()
            self.root.update()
            self.app._on_delete_key(None)
            self.assertEqual(calls, [])
            self.app.tree_wad.focus_set()
            self.root.update()
            self.app._on_delete_key(None)
            self.assertEqual(len(calls), 1)
        finally:
            self.app.on_op_delete = original

    def test_pack_aligns_dropdown_with_existing_wad(self):
        self.dialog_patches()
        self.make_image("newtex.png")
        wad_path = self.make_wad(entries=("abc",), fmt="WAD3")
        self.app.target_wad_path.set(wad_path)
        self.app.wad_format.set("WAD2")   # stale dropdown
        self.app.refresh_images()
        self.select_image("newtex.png")
        self.app.pack_textures()
        self.assertEqual(open(wad_path, "rb").read(4), b"WAD3")
        self.assertEqual(self.app.wad_format.get(), "WAD3")
        self.assertIn("newtex", backend.wad_entry_names(wad_path))

    def test_pack_refuses_non_wad_target(self):
        self.dialog_patches()
        self.make_image("newtex.png")
        target = os.path.join(self.dir, "notawad.wad")
        open(target, "wb").write(b"user data" * 20)
        before = open(target, "rb").read()
        self.app.target_wad_path.set(target)
        self.app.refresh_images()
        self.select_image("newtex.png")
        self.app.pack_textures()
        self.assertEqual(open(target, "rb").read(), before)
        self.assertTrue(any(kind == "showerror" for kind, _ in self.calls))

    def test_workspace_end_ordering_survives_refresh(self):
        for name in ("a.png", "b.png", "c.png"):
            self.make_image(name)
        self.app.workspace_order.set("end")
        self.app.refresh_images()
        self.root.update()
        self.app._mark_workspace_tail("c.png")
        self.app.refresh_images()
        self.root.update()
        rows = [self.app.tree_images.item(i, "values")[0] for i in self.app.tree_images.get_children()]
        self.assertEqual(rows[-1], "c.png")


if __name__ == "__main__":
    unittest.main()
