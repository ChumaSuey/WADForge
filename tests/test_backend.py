"""Regression tests for WADForge's backend.

Run with:  python -m pytest tests -q
"""
import os
import struct
import sys
import tempfile
import shutil
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

# Keep tests away from the real user profile and from the repo's config.json.
TEST_ROOT = tempfile.mkdtemp(prefix="wadforge_tests_")
os.environ["WADFORGE_CONFIG_DIR"] = os.path.join(TEST_ROOT, "config")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

import backend
from PIL import Image

WAD2 = "WAD2"
WAD3 = "WAD3"


def make_image(path, mode, size=(64, 64), color=None):
    img = Image.new(mode, size, color)
    if mode == "RGB" and color is None:
        for y in range(size[1]):
            for x in range(size[0]):
                img.putpixel((x, y), (x * 4 % 256, y * 4 % 256, (x + y) % 256))
    img.save(path)
    return path


def pack_info(path, name, res="64x64"):
    return {"filename": os.path.basename(path), "texname": name, "path": path, "res": res, "valid": True}


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="wadforge_case_")
        self.old_cwd = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.old_cwd)
        shutil.rmtree(self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    # ---------------------------------------------------------------- packing
    def test_wad2_roundtrip_and_mip_structure(self):
        img = make_image(self.path("grad.png"), "RGB")
        wad_path = self.path("t.wad")
        self.assertEqual(backend.pack_textures_to_wad(wad_path, [pack_info(img, "grad")], WAD2), 1)

        fmt, entries = backend.read_wad_contents(wad_path)
        self.assertEqual(fmt, "WAD2")
        self.assertEqual([e["name"] for e in entries], ["grad"])
        self.assertEqual(entries[0]["res"], "64x64")

        wad = backend.WadFile.load(wad_path)
        lump = wad.entries["grad"].data
        _, w, h, m1, m2, m3, m4 = struct.unpack("<16sIIIIII", lump[:40])
        self.assertEqual((w, h), (64, 64))
        self.assertEqual(m1, 40)
        self.assertEqual(m2, 40 + w * h)
        self.assertEqual(m3, m2 + (w // 2) * (h // 2))
        self.assertEqual(m4, m3 + (w // 4) * (h // 4))
        self.assertEqual(len(lump), 40 + w * h + (w // 2) * (h // 2) + (w // 4) * (h // 4) + (w // 8) * (h // 8))

        out = self.path("out.png")
        backend.export_wad_entry(wad_path, "grad", out, WAD2)
        exported = Image.open(out).convert("RGB")
        palette = {tuple(backend.QUAKE_PALETTE[i * 3:i * 3 + 3]) for i in range(256)}
        for y in range(0, 64, 8):
            for x in range(0, 64, 8):
                self.assertIn(exported.getpixel((x, y)), palette)

    def test_wad3_roundtrip_and_palette(self):
        img = make_image(self.path("grad.png"), "RGB")
        wad_path = self.path("t3.wad")
        self.assertEqual(backend.pack_textures_to_wad(wad_path, [pack_info(img, "grad")], WAD3), 1)

        wad = backend.WadFile.load(wad_path)
        self.assertEqual(wad.magic, b"WAD3")
        self.assertEqual(wad.entries["grad"].type_byte, 0x43)

        lump = wad.entries["grad"].data
        _, w, h, _, _, _, m4 = struct.unpack("<16sIIIIII", lump[:40])
        expected = 40 + w * h + (w // 2) * (h // 2) + (w // 4) * (h // 4) + (w // 8) * (h // 8) + 2 + 768
        self.assertEqual(len(lump), expected)
        num_colors = struct.unpack("<H", lump[m4 + (w // 8) * (h // 8):m4 + (w // 8) * (h // 8) + 2])[0]
        self.assertEqual(num_colors, 256)

    def test_every_supported_image_mode_compiles_in_both_formats(self):
        cases = {
            "p.png": ("P", 3),
            "l.png": ("L", 64),
            "la.png": ("LA", (10, 128)),
            "rgba.png": ("RGBA", (10, 20, 30, 255)),
            "rgb.png": ("RGB", (10, 20, 30)),
            "cmyk.jpg": ("CMYK", (0, 0, 0, 0)),
            "one.bmp": ("1", 1),
            "i16.png": ("I;16", 1000),
            "anim.gif": ("P", 5),
        }
        for name, (mode, color) in cases.items():
            p = make_image(self.path(name), mode, (32, 32), color)
            for fmt in (WAD2, WAD3):
                with self.subTest(name=name, fmt=fmt):
                    lump = backend.compile_image_to_miptex(p, "m", fmt)
                    self.assertGreater(len(lump), 40)
                    img = backend.decode_miptex_to_image(lump, fmt)
                    self.assertEqual(img.size, (32, 32))

    def test_pack_overwrites_same_texture_name(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("t.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "same")], WAD2)
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "same")], WAD2)
        self.assertEqual(len(backend.read_wad_contents(wad_path)[1]), 1)

    def test_pack_does_not_destroy_non_wad_file(self):
        target = self.path("notes.wad")
        original = b"important user data\n" * 50
        open(target, "wb").write(original)
        img = make_image(self.path("a.png"), "RGB")
        with self.assertRaises(ValueError):
            backend.pack_textures_to_wad(target, [pack_info(img, "a")], WAD2)
        self.assertEqual(open(target, "rb").read(), original)

    def test_pack_refuses_format_mismatch(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("t3.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "a")], WAD3)
        with self.assertRaises(ValueError):
            backend.pack_textures_to_wad(wad_path, [pack_info(img, "b")], WAD2)
        self.assertEqual(open(wad_path, "rb").read(4), b"WAD3")
        self.assertNotIn("b", backend.wad_entry_names(wad_path))

    def test_pack_into_missing_file_creates_wad(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("new.wad")
        self.assertEqual(backend.pack_textures_to_wad(wad_path, [pack_info(img, "a")], WAD3), 1)
        self.assertEqual(open(wad_path, "rb").read(4), b"WAD3")

    def test_save_is_atomic_and_keeps_backup(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("t.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "a")], WAD2)
        self.assertTrue(os.path.exists(wad_path))
        self.assertFalse(os.path.exists(wad_path + ".tmp"))
        self.assertFalse(os.path.exists(wad_path + ".bak"))
        # A second save keeps the previous version as a backup.
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "b")], WAD2)
        self.assertTrue(os.path.exists(wad_path + ".bak"))
        self.assertFalse(os.path.exists(wad_path + ".tmp"))

    # ---------------------------------------------------------------- conversion
    def test_wad2_to_wad3_embeds_quake_palette(self):
        img = make_image(self.path("grad.png"), "RGB")
        wad_path = self.path("t.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "grad")], WAD2)
        backend.convert_wad_format_file(wad_path, WAD2, WAD3)
        self.assertEqual(open(wad_path, "rb").read(4), b"WAD3")
        lump = backend.WadFile.load(wad_path).entries["grad"].data
        self.assertTrue(lump.endswith(backend.QUAKE_PALETTE))

        backend.export_wad_entry(wad_path, "grad", self.path("out.png"), WAD3)
        converted = Image.open(self.path("out.png")).convert("RGB")
        self.assertEqual(converted.size, (64, 64))

    def test_wad3_to_wad2_requantises_to_quake_palette(self):
        img = make_image(self.path("solid.png"), "RGB", color=(200, 30, 30))
        wad_path = self.path("t3.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "solid")], WAD3)
        backend.convert_wad_format_file(wad_path, WAD3, WAD2)
        self.assertEqual(open(wad_path, "rb").read(4), b"WAD2")
        out = self.path("out.png")
        backend.export_wad_entry(wad_path, "solid", out, WAD2)
        px = Image.open(out).convert("RGB").getpixel((10, 10))
        palette = {tuple(backend.QUAKE_PALETTE[i * 3:i * 3 + 3]) for i in range(256)}
        self.assertIn(px, palette)

    # ---------------------------------------------------------------- file ops
    def test_rename_truncates_and_updates_header(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("t.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "a")], WAD2)
        new_name = backend.rename_wad_entry(wad_path, "a", "this_name_is_way_too_long")
        self.assertEqual(new_name, "this_name_is_wa")
        lump = backend.WadFile.load(wad_path).entries[new_name].data
        self.assertEqual(lump[:15], new_name.encode())

    def test_rename_duplicate_rejected(self):
        img = make_image(self.path("a.png"), "RGB")
        wad_path = self.path("t.wad")
        backend.pack_textures_to_wad(wad_path, [pack_info(img, "a"), pack_info(img, "b")], WAD2)
        with self.assertRaises(ValueError):
            backend.rename_wad_entry(wad_path, "a", "b")

    def test_export_sanitises_lump_names(self):
        img = make_image(self.path("a.png"), "RGB")
        wad = backend.WadFile(b"WAD2")
        lump = backend.compile_image_to_miptex(img, "a", WAD2)
        wad.add_entry(backend.WadEntry("..\\evil", lump))
        wad_path = self.path("t.wad")
        wad.save(wad_path)
        out_dir = self.path("out")
        os.makedirs(out_dir)
        count = backend.export_wad_entries_bulk(wad_path, ["..\\evil"], out_dir, WAD2, "bmp")
        self.assertEqual(count, 1)
        files = os.listdir(out_dir)
        self.assertEqual(len(files), 1)
        # The path separator must be sanitised and the file must stay inside out_dir.
        self.assertNotIn("\\", files[0])
        self.assertNotIn("/", files[0])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "evil.bmp")))

    # ---------------------------------------------------------------- robustness
    def test_malformed_wads_are_rejected(self):
        cases = {
            "badmagic.wad": b"WAD1" + struct.pack("<II", 0, 12),
            "badoffset.wad": b"WAD2" + struct.pack("<II", 5, 999999),
            "hugelumps.wad": b"WAD2" + struct.pack("<II", 0xFFFFFFFF, 12),
            "truncdir.wad": b"WAD2" + struct.pack("<II", 5, 12) + b"\x00" * 40,
        }
        for name, data in cases.items():
            p = self.path(name)
            open(p, "wb").write(data)
            with self.subTest(name=name), self.assertRaises(ValueError):
                backend.read_wad_contents(p)

    def test_corrupt_lump_dimensions_rejected(self):
        for w, h in ((0, 0), (100000, 100000), (4097, 64)):
            lump = struct.pack("<16sIIIIII", b"bad", w, h, 40, 40, 40, 40)
            with self.subTest(w=w, h=h), self.assertRaises(ValueError):
                backend.decode_miptex_to_image(lump, "WAD2")

    def test_truncated_mip_data_rejected(self):
        lump = struct.pack("<16sIIIIII", b"bad", 64, 64, 40, 40, 40, 40) + b"\x00" * 10
        with self.assertRaises(ValueError):
            backend.decode_miptex_to_image(lump, "WAD2")

    def test_empty_wad_is_valid(self):
        p = self.path("empty.wad")
        backend.WadFile(b"WAD2").save(p)
        self.assertEqual(backend.read_wad_contents(p), ("WAD2", []))

    # ---------------------------------------------------------------- scanner
    def test_scanner_supports_gif_and_flags_conflicts(self):
        make_image(self.path("anim.gif"), "P", (16, 16), 3)
        make_image(self.path("dup.png"), "RGB", (16, 16), (1, 2, 3))
        make_image(self.path("dup.bmp"), "RGB", (16, 16), (1, 2, 3))
        make_image(self.path("long_name_texture.bmp"), "RGB", (16, 16), (1, 2, 3))
        make_image(self.path("odd.png"), "RGB", (24, 24), (1, 2, 3))
        make_image(self.path("huge.png"), "RGB", (4097, 16), (1, 2, 3))
        detected, warnings = backend.scan_workspace_images(self.dir)
        by_name = {d["filename"]: d for d in detected}
        self.assertIn("anim.gif", by_name)
        self.assertTrue(by_name["anim.gif"]["valid"])
        self.assertTrue(any(d["status"].startswith("CONFLICT") for d in detected))
        self.assertTrue(by_name["long_name_texture.bmp"]["status"].startswith("WARN"))
        self.assertFalse(by_name["odd.png"]["valid"])
        self.assertFalse(by_name["huge.png"]["valid"])

    # ---------------------------------------------------------------- config
    def test_config_lives_in_override_dir(self):
        self.assertTrue(backend.save_settings(self.dir, "png", last_wad_path="x.wad"))
        cfg = backend.get_config_path()
        self.assertEqual(cfg, os.path.join(os.environ["WADFORGE_CONFIG_DIR"], "config.json"))
        self.assertTrue(os.path.exists(cfg))
        self.assertFalse(os.path.exists(os.path.join(os.getcwd(), "config.json")))
        settings = backend.load_settings()
        self.assertEqual(settings["export_format"], "png")
        self.assertEqual(settings["last_wad_path"], "x.wad")

    def test_corrupt_config_falls_back(self):
        cfg = backend.get_config_path()
        open(cfg, "w").write("{ broken json")
        settings = backend.load_settings()
        self.assertEqual(settings["wad_format"], "WAD2")
        self.assertEqual(settings["export_format"], "bmp")

    def test_config_defaults_do_not_write_file(self):
        cfg = backend.get_config_path()
        if os.path.exists(cfg):
            os.remove(cfg)
        settings = backend.load_settings()
        self.assertEqual(settings["workspace_dir"], backend.get_executable_dir())
        self.assertFalse(os.path.exists(cfg))


if __name__ == "__main__":
    unittest.main()
