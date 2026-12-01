"""
backend.py — Core WAD data structures, image compilation, and business-logic operations.

All functions here are pure logic — no tkinter imports, no GUI calls.
Functions return values or raise exceptions; the GUI layer handles display.
"""

import struct
import os
import sys
import json
import re
import shutil
from PIL import Image
from send2trash import send2trash

VERSION = "2.0.0"
__version__ = VERSION
CONFIG_FILE = "config.json"
APP_DIR_NAME = "WADForge"

# Hard limits used to defend against corrupt/crafted WAD files and images.
MAX_LUMPS = 65536
MAX_TEXTURE_DIM = 4096

# Image types accepted by the workspace scanner (GIF uses its first frame).
SUPPORTED_IMAGE_EXTENSIONS = ('.bmp', '.png', '.tga', '.pcx', '.jpg', '.jpeg', '.gif')

DEFAULT_WAD_TEXTURE_ORDER = "alphabetical"
DEFAULT_WORKSPACE_ORDER = "alphabetical"
DEFAULT_WAD_FORMAT = "WAD2"

# ----------------------------------------------------------------------
# Settings and Configuration Sub-Engine
# ----------------------------------------------------------------------

def get_executable_dir():
    """Returns the absolute directory path where this script/executable resides."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

def get_config_path():
    """
    Returns the per-user config path, creating its folder if needed.
    Falls back to the application directory when the user profile is unavailable.
    Set WADFORGE_CONFIG_DIR to use an explicit folder (portable mode / tests).
    """
    override = os.environ.get("WADFORGE_CONFIG_DIR")
    if override:
        try:
            os.makedirs(override, exist_ok=True)
        except OSError:
            pass
        return os.path.join(override, CONFIG_FILE)

    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, APP_DIR_NAME)
    try:
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, CONFIG_FILE)
    except OSError:
        return os.path.join(get_executable_dir(), CONFIG_FILE)

def _migrate_legacy_config(config_path):
    """Copies a legacy config.json (next to the exe/script or in the old CWD)
    into the per-user location, once."""
    if os.environ.get("WADFORGE_CONFIG_DIR"):
        return
    if os.path.exists(config_path):
        return
    candidates = [os.path.join(get_executable_dir(), CONFIG_FILE),
                  os.path.join(os.getcwd(), CONFIG_FILE)]
    for legacy in candidates:
        try:
            if (os.path.exists(legacy)
                    and os.path.abspath(legacy) != os.path.abspath(config_path)):
                shutil.copy2(legacy, config_path)
                return
        except OSError:
            continue

def load_settings():
    """
    Loads config.json profile records from the per-user config location.
    If corrupted or not found, falls back safely to executable directory by default.
    """
    default_dir = get_executable_dir()
    default_settings = {
        "workspace_dir": default_dir,
        "export_format": "bmp",
        "last_wad_path": "",
        "wad_texture_order": DEFAULT_WAD_TEXTURE_ORDER,
        "workspace_order": DEFAULT_WORKSPACE_ORDER,
        "wad_format": DEFAULT_WAD_FORMAT
    }

    config_path = get_config_path()
    _migrate_legacy_config(config_path)

    if not os.path.exists(config_path):
        return default_settings

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "workspace_dir" not in data or not data["workspace_dir"]:
                data["workspace_dir"] = default_dir
            else:
                data["workspace_dir"] = os.path.normpath(data["workspace_dir"])
            if "export_format" not in data:
                data["export_format"] = "bmp"
            if "last_wad_path" not in data:
                data["last_wad_path"] = ""
            if "wad_texture_order" not in data:
                data["wad_texture_order"] = DEFAULT_WAD_TEXTURE_ORDER
            if "workspace_order" not in data:
                data["workspace_order"] = DEFAULT_WORKSPACE_ORDER
            if "wad_format" not in data:
                data["wad_format"] = DEFAULT_WAD_FORMAT
            return data
    except Exception:
        return default_settings

def save_settings(workspace_dir, export_format="bmp", last_wad_path=None,
                  wad_texture_order=None, workspace_order=None, wad_format=None):
    """Saves preferences atomically into the per-user config.json.
    Unspecified optional keys are preserved from the existing file."""
    try:
        config_path = get_config_path()
        existing = {}
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            except Exception:
                existing = {}

        if last_wad_path is None:
            last_wad_path = existing.get("last_wad_path", "")
        if wad_texture_order is None:
            wad_texture_order = existing.get("wad_texture_order", DEFAULT_WAD_TEXTURE_ORDER)
        if workspace_order is None:
            workspace_order = existing.get("workspace_order", DEFAULT_WORKSPACE_ORDER)
        if wad_format is None:
            wad_format = existing.get("wad_format", DEFAULT_WAD_FORMAT)

        data = {
            "workspace_dir": os.path.normpath(workspace_dir),
            "export_format": export_format,
            "last_wad_path": last_wad_path or "",
            "wad_texture_order": wad_texture_order,
            "workspace_order": workspace_order,
            "wad_format": wad_format
        }
        tmp_path = config_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, config_path)
        return True
    except Exception:
        return False

def restore_default_settings():
    """Drops the active configurations and reverts settings safely back to defaults."""
    default_dir = get_executable_dir()
    save_settings(default_dir, "bmp", last_wad_path="",
                  wad_texture_order=DEFAULT_WAD_TEXTURE_ORDER,
                  workspace_order=DEFAULT_WORKSPACE_ORDER,
                  wad_format=DEFAULT_WAD_FORMAT)
    return default_dir

# ----------------------------------------------------------------------
# Core WAD Data Structures
# ----------------------------------------------------------------------

class WadEntry:
    def __init__(self, name, data, type_byte=0x44, cmprs=0):
        # Textures are strictly clamped to a maximum of 15 characters plus null terminator
        self.name = name.lower()[:15]
        self.data = data
        self.type_byte = type_byte
        self.cmprs = cmprs

class WadFile:
    def __init__(self, magic=b'WAD2'):
        self.magic = magic
        self.entries = {}

    def add_entry(self, entry):
        self.entries[entry.name] = entry

    def delete_entry(self, name):
        name = name.lower()[:15]
        if name in self.entries:
            del self.entries[name]
            return True
        return False

    def rename_entry(self, old_name, new_name):
        old_name = old_name.lower()[:15]
        new_name = new_name.lower()[:15]
        if old_name in self.entries and old_name != new_name:
            entry = self.entries.pop(old_name)
            entry.name = new_name
            
            # Synchronize internal Miptex header texture name string safely (first 16 bytes)
            if len(entry.data) >= 16:
                name_bytes = new_name.encode('ascii', errors='ignore')[:15].ljust(16, b'\x00')
                entry.data = name_bytes + entry.data[16:]
            self.entries[new_name] = entry
            return True
        return False

    @classmethod
    def load(cls, filepath):
        """Unpacks and loads a binary .WAD structure completely into instance space."""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Target WAD structure archive not found at path: {filepath}")

        file_size = os.path.getsize(filepath)
        if file_size < 12:
            return cls(b'WAD2')

        with open(filepath, 'rb') as f:
            header = f.read(12)
            if len(header) < 12:
                return cls(b'WAD2')

            try:
                magic, num_lumps, infotable_offset = struct.unpack('<4sII', header)
            except struct.error:
                return cls(b'WAD2')

            if magic not in (b'WAD2', b'WAD3'):
                raise ValueError(f"Unsupported WAD type identifier: {magic.decode('ascii', errors='ignore')}")

            if num_lumps > MAX_LUMPS:
                raise ValueError(
                    f"WAD declares {num_lumps} lumps (limit {MAX_LUMPS}); the file looks corrupt."
                )
            if infotable_offset < 12 or infotable_offset > file_size:
                raise ValueError("WAD directory offset is outside the file; the file looks corrupt.")
            if infotable_offset + num_lumps * 32 > file_size:
                raise ValueError("WAD directory table is truncated; the file looks corrupt.")

            wad = cls(magic)

            f.seek(infotable_offset)
            directory_data = f.read(num_lumps * 32)

            lump_info_list = []
            for i in range(num_lumps):
                lump_bytes = directory_data[i * 32 : (i + 1) * 32]

                if len(lump_bytes) < 32:
                    break

                try:
                    filepos, disksize, size, type_byte, cmprs, pad, name_raw = struct.unpack('<IIIbB2s16s', lump_bytes)
                except struct.error:
                    break

                name = name_raw.split(b'\x00')[0].decode('ascii', errors='ignore').lower()
                if filepos > file_size:
                    continue
                # Never read past the end of the file (crafted/truncated WADs).
                disksize = min(disksize, file_size - filepos)
                lump_info_list.append((name, filepos, disksize, type_byte, cmprs))

            # Extract independent data streams into unique object references
            for name, filepos, disksize, type_byte, cmprs in lump_info_list:
                f.seek(filepos)
                data = f.read(disksize)
                wad.add_entry(WadEntry(name, data, type_byte, cmprs))

            return wad

    def save(self, filepath, backup=True):
        """Serializes the WAD atomically (temp file + replace) and keeps a .bak copy
        of the previous file when one exists."""
        tmp_path = filepath + ".tmp"
        try:
            with open(tmp_path, 'wb') as f:
                # Write structured placeholder info table parameters sequentially
                f.write(struct.pack('<4sII', self.magic, len(self.entries), 0))

                directory_records = []
                for name, entry in self.entries.items():
                    current_pos = f.tell()
                    f.write(entry.data)
                    disk_size = len(entry.data)

                    # Structure the core directory map tuple object
                    directory_records.append((current_pos, disk_size, disk_size, entry.type_byte, entry.cmprs, name))

                infotable_offset = f.tell()

                # Serialize the continuous directory indexing block entries (32 bytes per lump)
                for filepos, disksize, size, type_byte, cmprs, name in directory_records:
                    name_bytes = name.encode('ascii', errors='ignore')[:15].ljust(16, b'\x00')
                    f.write(struct.pack('<IIIbB2s16s', filepos, disksize, size, type_byte, cmprs, b'\x00\x00', name_bytes))

                # Seek back to correct the true directory table offset entry
                f.seek(4)
                f.write(struct.pack('<II', len(self.entries), infotable_offset))
                f.flush()
                os.fsync(f.fileno())

            if backup and os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                try:
                    shutil.copy2(filepath, filepath + ".bak")
                except OSError:
                    pass

            os.replace(tmp_path, filepath)
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass

# ----------------------------------------------------------------------
# Business-Logic and Image Manipulation Subsystem
# ----------------------------------------------------------------------

def analyze_liquid_texture_name(name):
    """
    Validates classic engine texture string schemas.
    Identifies custom animated sequence prefixes (*water, *slime, *lava).
    """
    cleaned_name = name.lower().strip()
    if not cleaned_name.startswith("*"):
        return None
        
    if cleaned_name.startswith("*slime"):
        return "Slime Liquid (Hazardous)"
    elif cleaned_name.startswith("*lava"):
        return "Lava Liquid (Lethal)"
    else:
        return "Water Liquid (Swimmable)"

def scan_workspace_images(folder, sort_alpha=False):
    """
    Scans workspace for compatible image files (BMP, PNG, TGA, PCX, JPEG, GIF) and
    evaluates eligibility for texture packing. Checks resolution boundaries
    and validates name patterns.
    """
    if not os.path.exists(folder):
        raise FileNotFoundError(f"Target folder configuration mapping invalid: '{folder}'")

    detected = []
    warnings = []
    seen_texnames = {}

    files = [f for f in os.listdir(folder)
             if f.lower().endswith(SUPPORTED_IMAGE_EXTENSIONS)
             and not f.startswith('.')]
    
    for fname in files:
        fpath = os.path.join(folder, fname)
        base_name, _ = os.path.splitext(fname)
        
        # Safe translation filter mapping for classic texture indexing standard parameters
        cleaned = re.sub(r'[^a-zA-Z0-9_\-*{}#=+\[\]]', '', base_name).lower()
        texname = cleaned[:15]
        name_truncated = len(cleaned) > 15
        
        if not texname:
            detected.append({"filename": fname, "texname": "unnamed", "path": fpath, "res": "0x0", "format": "Unknown", "valid": False, "status": "ERR: Empty alpha key name."})
            continue
            
        try:
            with Image.open(fpath) as img:
                w, h = img.size
                img_format = "Indexed (8-bit)" if img.mode == 'P' else img.mode
                
            res_str = f"{w}x{h}"
            status = "Ready"
            valid = True
            
            # Quake/GoldSrc requirement: Dimensions must be divisible by 16
            if w > MAX_TEXTURE_DIM or h > MAX_TEXTURE_DIM:
                status = f"ERR: Texture exceeds {MAX_TEXTURE_DIM}px."
                valid = False
            elif w % 16 != 0 or h % 16 != 0:
                status = "ERR: Dimensions not divisible by 16."
                valid = False
            elif w > 512 or h > 512:
                status = "WARN: Texture over 512px."
                warnings.append(("warning", f"Asset image '{fname}' dimensions exceed optimal real-time bounds ({res_str})."))
                
            # Scan and track classic liquid sequence groups
            liquid_type = analyze_liquid_texture_name(texname)
            if liquid_type and valid:
                status = "Ready (Liquid Anim)"
            
            # Warn on texture name truncation (WAD limit is 15 characters)
            if name_truncated and valid:
                status = "WARN: Name truncated."
                warnings.append(("warning", f"Asset image '{fname}' name truncated to 15 chars for WAD compatibility."))
                
            # Duplicate detection inside workspace tracking
            if texname in seen_texnames:
                status = f"CONFLICT: Duplicate of '{texname}'"
                valid = False
            else:
                seen_texnames[texname] = fname
                
            detected.append({"filename": fname, "texname": texname, "path": fpath, "res": res_str, "format": img_format, "valid": valid, "status": status})
            
        except Exception as e:
            detected.append({"filename": fname, "texname": texname, "path": fpath, "res": "0x0", "format": "Corrupted", "valid": False, "status": f"ERR: {str(e)[:60]}"})
            
    if sort_alpha:
        detected.sort(key=lambda d: d["filename"].lower())
    return detected, warnings

# ----------------------------------------------------------------------
# Standard Quake 1 Palette (256 colours × 3 bytes RGB)
# Used to display WAD2 textures which store only palette indices, not colours.
# ----------------------------------------------------------------------

QUAKE_PALETTE_HEX = (
    "0000000f0f0f1f1f1f2f2f2f3f3f3f4b4b4b5b5b5b6b6b6b7b7b7b8b8b8b9b9b9b"
    "abababbbbbbbcbcbcbdbdbdbebebeb0f0b07170f0b1f170b271b0f2f2313372b17"
    "3f2f174b371b533b1b5b431f634b1f6b531f73571f7b5f238367238f6f230b0b0f"
    "13131b1b1b272727332f2f3f37374b3f3f574747674f4f735b5b7f63638b6b6b97"
    "7373a37b7baf8383bb8b8bcb0000000707000b0b001313001b1b002323002b2b07"
    "2f2f073737073f3f074747074b4b0b53530b5b5b0b63630b6b6b0f0700000f0000"
    "1700001f00002700002f00003700003f00004700004f00005700005f0000670000"
    "6f00007700007f00001313001b1b002323002f2b00372f004337004b3b07574307"
    "5f47076b4b0b77530f8357138b5b13975f1ba3631faf67232313072f170b3b1f0f"
    "4b2313572b17632f1f7337237f3b2b8f43339f4f33af632fbf772fcf8f2bdfab27"
    "efcb1ffff31b0b07001b13002b230f372b1347331b533723633f2b6f47337f533f"
    "8b5f479b6b53a77b5fb7876bc3937bd3a38be3b397ab8ba39f7f979373878b677b"
    "7f5b6f7753636b4b575f3f4b5737434b2f3743272f371f232b171b231313170b0b"
    "0f0707bb739faf6b8fa35f839757778b4f6b7f4b5f7343536b3b4b5f333f532b37"
    "47232b3b1f232f171b231313170b0b0f0707dbc3bbcbb3a7bfa39baf978ba3877b"
    "977b6f876f5f7b63536b57475f4b3b533f33433327372b1f271f171b130f0f0b07"
    "6f837b677b6f5f7367576b5f4f6357475b4f3f5347374b3f2f43372b3b2f233327"
    "1f2b1f1723170f1b130b130b070b07fff31befdf17dbcb13cbb70fbba70fab970b"
    "9b83078b73077b63076b53005b47004b37003b2b002b1f001b0f000b07000000ff"
    "0b0bef1313df1b1bcf2323bf2b2baf2f2f9f2f2f8f2f2f7f2f2f6f2f2f5f2b2b4f"
    "23233f1b1b2f13131f0b0b0f2b00003b00004b07005f07006f0f007f1707931f07"
    "a3270bb7330fc34b1bcf632bdb7f3be3974fe7ab5fefbf77f7d38ba77b3bb79b37"
    "c7c337e7e3577fbfffabe7ffd7ffff6700008b0000b30000d70000ff0000fff393"
    "fff7c7ffffff9f5b53"
)
QUAKE_PALETTE = bytes.fromhex(QUAKE_PALETTE_HEX)

def _miptex_sizes(width, height):
    """Returns the 4 mip level sizes (bytes) for a texture."""
    return (width * height,
            (width // 2) * (height // 2),
            (width // 4) * (height // 4),
            (width // 8) * (height // 8))

def _parse_miptex(lump_data):
    """
    Validates a miptex header and returns (width, height, offsets, sizes).
    Raises ValueError for corrupt/crafted lumps instead of allocating huge images.
    """
    if len(lump_data) < 40:
        raise ValueError("Lump data truncated; unable to process texture header.")

    _, width, height, m1, m2, m3, m4 = struct.unpack('<16sIIIIII', lump_data[:40])

    if not (1 <= width <= MAX_TEXTURE_DIM and 1 <= height <= MAX_TEXTURE_DIM):
        raise ValueError(f"Invalid texture dimensions {width}x{height}.")

    offsets = (m1, m2, m3, m4)
    sizes = _miptex_sizes(width, height)
    for off, size in zip(offsets, sizes):
        if off < 40 or off + size > len(lump_data):
            raise ValueError("Texture mip data is truncated or out of bounds.")
    return width, height, offsets, sizes

def _miptex_dimensions(lump_data):
    """Returns just the validated (width, height) of a miptex lump."""
    width, height, _, _ = _parse_miptex(lump_data)
    return width, height

def _safe_texture_filename(name):
    """Sanitises a lump name so it can never escape the export folder."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name or '').strip(' .')
    return cleaned or "texture"

def decode_miptex_to_image(lump_data, wad_format):
    """
    Parses a binary Miptex texture lump from a WAD and reconstructs a standard PIL Image object.
    Supports both WAD2 (Quake, external palette) and WAD3 (Half-Life, embedded palette).
    """
    width, height, offsets, sizes = _parse_miptex(lump_data)
    mip1_off, _, _, mip4_off = offsets

    mip1_size = sizes[0]
    mip1_pixels = lump_data[mip1_off : mip1_off + mip1_size]

    img = Image.frombytes("P", (width, height), mip1_pixels)

    if wad_format == "WAD3":
        # WAD3 features an embedded palette structure layout located immediately after mip data
        palette_header_offset = mip4_off + sizes[3]
        if len(lump_data) >= palette_header_offset + 2 + 768:
            num_colors = struct.unpack('<H', lump_data[palette_header_offset : palette_header_offset + 2])[0]
            if num_colors == 256:
                palette_bytes = lump_data[palette_header_offset + 2 : palette_header_offset + 2 + 768]
                img.putpalette(palette_bytes)
                return img

    # Fallback for WAD2: apply the standard Quake hardware palette
    img.putpalette(QUAKE_PALETTE)
    return img

def read_wad_contents(wad_path, sort_alpha=False):
    """Reads texture records from a target WAD file container archive map structure."""
    wad = WadFile.load(wad_path)
    entries_list = []
    wad_format_str = wad.magic.decode('ascii', errors='ignore')

    for name, entry in wad.entries.items():
        res_str = "Unknown"
        if len(entry.data) >= 40:
            try:
                w, h = _miptex_dimensions(entry.data)
                res_str = f"{w}x{h}"
            except ValueError:
                res_str = "Invalid"

        entries_list.append({"name": name, "res": res_str, "size": str(len(entry.data))})

    if sort_alpha:
        entries_list.sort(key=lambda e: e["name"].lower())
    return wad_format_str, entries_list

def wad_entry_names(wad_path):
    """Returns the set of lump/entry names currently stored inside a WAD file."""
    wad = WadFile.load(wad_path)
    return set(wad.entries.keys())

def rename_workspace_file(folder, old_name, new_name):
    """Renames an image file inside the target workspace directory, preserving its extension."""
    folder = os.path.normpath(folder)
    old_ext = os.path.splitext(old_name)[1]
    if not new_name.lower().endswith(old_ext.lower()):
        new_name += old_ext
    old_path = os.path.join(folder, old_name)
    new_path = os.path.join(folder, new_name)
    if not os.path.exists(old_path):
        raise FileNotFoundError("Source filesystem element target reference unavailable.")
    if os.path.exists(new_path):
        raise FileExistsError(f"An asset with target moniker identity '{new_name}' is already active.")
    os.rename(old_path, new_path)
    return new_name

def duplicate_workspace_file(folder, source_name, new_name):
    """Copies an image file inside the target workspace directory to a new name, preserving its extension."""
    folder = os.path.normpath(folder)
    old_ext = os.path.splitext(source_name)[1]
    if not new_name.lower().endswith(old_ext.lower()):
        new_name += old_ext
    old_path = os.path.join(folder, source_name)
    new_path = os.path.join(folder, new_name)
    if not os.path.exists(old_path):
        raise FileNotFoundError("Source filesystem element target reference unavailable.")
    if os.path.exists(new_path):
        raise FileExistsError(f"An asset with target moniker identity '{new_name}' is already active.")
    shutil.copy2(old_path, new_path)
    return new_name

def rename_wad_entry(wad_path, old_name, new_name):
    """Renames an existing texture lump inside an active WAD archive container."""
    new_cleaned = re.sub(r'[^a-zA-Z0-9_\-*{}#=+\[\]]', '', new_name).lower()[:15]
    old_cleaned = old_name.lower()[:15]
    if not new_cleaned:
        raise ValueError("The provided texture name string resolved down to an empty key format.")
    if new_cleaned == old_cleaned:
        return new_cleaned
    wad = WadFile.load(wad_path)
    if new_cleaned in wad.entries:
        raise ValueError(f"A texture labeled '{new_cleaned}' already occupies a slot inside this WAD container.")
        
    if wad.rename_entry(old_name, new_cleaned):
        wad.save(wad_path)
        return new_cleaned
    raise KeyError("The requested transaction reference index could not be located inside this WAD.")

def delete_workspace_files(folder, filenames):
    """Deletes one or more files from the active workspace directory path."""
    success_count = 0
    errors = []
    for fname in filenames:
        # Normalize separators: the legacy send2trash backend (GetShortPathNameW with the
        # \\?\ prefix) fails on forward-slash paths with errno 3 (ERROR_PATH_NOT_FOUND).
        fpath = os.path.normpath(os.path.join(folder, fname))
        try:
            if os.path.exists(fpath):
                send2trash(fpath)
                success_count += 1
        except Exception as e:
            errors.append((fname, str(e)))
    return success_count, errors

def delete_wad_entries(wad_path, names):
    """Removes selected texture entry lumps completely from a WAD archive container."""
    wad = WadFile.load(wad_path)
    count = 0
    for name in names:
        if wad.delete_entry(name):
            count += 1
    if count > 0:
        wad.save(wad_path)
    return count

def export_wad_entry(wad_path, entry_name, output_path, wad_format):
    """
    Decodes a binary Miptex entry from a WAD and outputs it to disk.
    PIL dynamically resolves the targeted image format (.png, .bmp, .jpg) via extension.
    """
    wad = WadFile.load(wad_path)
    if entry_name not in wad.entries:
        raise KeyError(f"Texture asset '{entry_name}' not found within active WAD directory matrix.")
        
    entry = wad.entries[entry_name]
    img = decode_miptex_to_image(entry.data, wad_format)
    img.save(output_path)

def export_wad_entries_bulk(wad_path, names, output_dir, wad_format, ext="bmp"):
    """Exports multiple texture lumps from a WAD container to a targeted directory path."""
    wad = WadFile.load(wad_path)
    count = 0
    for name in names:
        if name in wad.entries:
            out_file = os.path.join(output_dir, f"{_safe_texture_filename(name)}.{ext}")
            img = decode_miptex_to_image(wad.entries[name].data, wad_format)
            img.save(out_file)
            count += 1
    return count

def replace_wad_entry(wad_path, entry_name, import_image_path, wad_format):
    """Replaces a texture inside a WAD with an updated asset file image sequence link."""
    wad = WadFile.load(wad_path)
    if entry_name not in wad.entries:
        raise KeyError("Target WAD container address pointer index reference invalid.")

    with Image.open(import_image_path) as img:
        w, h = img.size

    # Retain the exact dimensions from the internal header entry block structure
    old_w, old_h = _miptex_dimensions(wad.entries[entry_name].data)
    if w != old_w or h != old_h:
        raise ValueError(f"Dimension mismatch error. Replacement file bounds must measure exactly: {old_w}x{old_h}")

    lump_data = compile_image_to_miptex(import_image_path, entry_name, wad_format)
    wad.entries[entry_name].data = lump_data
    wad.save(wad_path)


def get_wad_entry_dimensions(wad_path, entry_name):
    wad = WadFile.load(wad_path)
    if entry_name not in wad.entries:
        raise KeyError("Entry not found")
    return _miptex_dimensions(wad.entries[entry_name].data)


def _assemble_miptex(name, width, height, mips, palette_bytes, wad_format):
    """Assembles a miptex lump from four already-built mip byte strings."""
    o1 = 40
    o2 = o1 + len(mips[0])
    o3 = o2 + len(mips[1])
    o4 = o3 + len(mips[2])

    name_bytes = (name or "").encode('ascii', errors='ignore')[:15].ljust(16, b'\x00')
    header = struct.pack('<16sIIIIII', name_bytes, width, height, o1, o2, o3, o4)
    lump_data = header + b"".join(mips)

    if wad_format == "WAD3":
        palette = bytes(palette_bytes or b"")[:768].ljust(768, b'\x00')
        lump_data += struct.pack('<H', 256) + palette

    return lump_data

def _build_miptex_lump(name, width, height, indices, palette_bytes, wad_format):
    """Builds a full 4-level miptex lump from raw indexed pixels."""
    if width < 8 or height < 8:
        raise ValueError("Textures must be at least 8x8 pixels to build mipmaps.")

    mip1 = bytes(indices)
    mip2 = bytes([indices[(y * 2) * width + (x * 2)] for y in range(height // 2) for x in range(width // 2)])
    mip3 = bytes([indices[(y * 4) * width + (x * 4)] for y in range(height // 4) for x in range(width // 4)])
    mip4 = bytes([indices[(y * 8) * width + (x * 8)] for y in range(height // 8) for x in range(width // 8)])

    return _assemble_miptex(name, width, height, (mip1, mip2, mip3, mip4), palette_bytes, wad_format)

def convert_wad_format_file(wad_path, current_format, target_format):
    """Converts WAD2 <-> WAD3 with palette-correct colours.

    WAD2 -> WAD3 embeds the Quake palette in every texture.
    WAD3 -> WAD2 decodes with the lump's embedded palette, then re-quantises to the Quake palette.
    """
    if target_format not in ("WAD2", "WAD3"):
        raise ValueError("Target format must be WAD2 or WAD3.")

    wad = WadFile.load(wad_path)
    if wad.magic == target_format.encode('ascii'):
        return 0

    target_type = 0x43 if target_format == "WAD3" else 0x44
    quake_palette_img = Image.new("P", (1, 1))
    quake_palette_img.putpalette(QUAKE_PALETTE)
    success = 0

    for name, entry in wad.entries.items():
        entry.type_byte = target_type
        try:
            width, height, offsets, sizes = _parse_miptex(entry.data)
        except ValueError:
            continue
        if width < 8 or height < 8:
            continue

        try:
            if target_format == "WAD3":
                # Keep the existing (correctly Quake-indexed) mips and embed the Quake palette.
                mips = [entry.data[off:off + size] for off, size in zip(offsets, sizes)]
                entry.data = _assemble_miptex(name, width, height, mips, QUAKE_PALETTE, "WAD3")
            else:
                mip1 = entry.data[offsets[0]:offsets[0] + sizes[0]]
                palette = QUAKE_PALETTE
                palette_offset = offsets[3] + sizes[3]
                if len(entry.data) >= palette_offset + 2 + 768:
                    if struct.unpack('<H', entry.data[palette_offset:palette_offset + 2])[0] == 256:
                        palette = entry.data[palette_offset + 2:palette_offset + 2 + 768]
                pal_img = Image.frombytes("P", (width, height), mip1)
                pal_img.putpalette(palette)
                rgb = pal_img.convert("RGB")
                quantised = rgb.quantize(palette=quake_palette_img)
                entry.data = _build_miptex_lump(
                    name, width, height, quantised.tobytes(), QUAKE_PALETTE, "WAD2"
                )
            success += 1
        except Exception:
            continue

    wad.magic = target_format.encode('ascii')
    wad.save(wad_path)
    return success

def compile_image_to_miptex(image_path, name, wad_format):
    """
    Compiles an external file asset into a full 4-level mipmapped binary Miptex structure.
    For WAD2: remaps colours to the Quake hardware palette so indices match at runtime.
    For WAD3: preserves custom palettes which get embedded directly in the lump.
    """
    with Image.open(image_path) as img:
        width, height = img.size
        if not (8 <= width <= MAX_TEXTURE_DIM and 8 <= height <= MAX_TEXTURE_DIM):
            raise ValueError(
                f"Unsupported texture size {width}x{height}; must be between 8x8 and "
                f"{MAX_TEXTURE_DIM}x{MAX_TEXTURE_DIM}."
            )

        if wad_format == "WAD2":
            palette_img = Image.new('P', (1, 1))
            palette_img.putpalette(QUAKE_PALETTE)
            if img.mode != 'RGB':
                img = img.convert('RGB')
            img_p = img.quantize(palette=palette_img)
        elif img.mode == 'P':
            img_p = img
        else:
            # Normalise every other mode (1/L/LA/RGBA/CMYK/I;16/...) to RGB first:
            # Pillow's adaptive palette conversion only accepts RGB/L sources.
            img_p = img.convert("RGB").convert("P", palette=Image.Palette.ADAPTIVE, colors=256)

        raw_indices = img_p.tobytes()
        palette_bytes = img_p.getpalette()

    if not palette_bytes:
        palette_bytes = [i for i in range(256) for _ in range(3)]
    else:
        palette_bytes = palette_bytes[:768]
        if len(palette_bytes) < 768:
            palette_bytes += [0] * (768 - len(palette_bytes))

    return _build_miptex_lump(name, width, height, raw_indices, palette_bytes, wad_format)

def pack_textures_to_wad(wad_path, to_pack, wad_format, progress_cb=None):
    """Compiles and merges workspace collections safely into binary containers.
    Refuses to touch a non-WAD target or a target whose format differs from `wad_format`.
    Textures whose name already exists in the WAD overwrite the existing entry."""
    if wad_format not in ("WAD2", "WAD3"):
        raise ValueError("WAD format must be WAD2 or WAD3.")

    if os.path.exists(wad_path) and os.path.isdir(wad_path):
        raise ValueError("The target path is a folder, not a WAD file.")

    if os.path.exists(wad_path) and os.path.getsize(wad_path) > 0:
        # Load errors propagate: never silently overwrite a non-WAD/corrupt file.
        wad = WadFile.load(wad_path)
        actual_format = wad.magic.decode('ascii', errors='ignore')
        if actual_format != wad_format:
            raise ValueError(
                f"The target file is {actual_format}, but the selected format is {wad_format}. "
                "Change the WAD Format dropdown to match the file (or convert it) before packing."
            )
    else:
        wad = WadFile(wad_format.encode('ascii'))

    type_byte = 0x43 if wad_format == "WAD3" else 0x44
    success_count = 0
    total = len(to_pack)
    existing_names = set(wad.entries.keys())
    
    for i, info in enumerate(to_pack):
        if progress_cb:
            progress_cb(i, total, f"Compiling '{info['filename']}' -> texture name '{info['texname']}'...", "info")
        try:
            # Check for standard liquid naming profiles during runtime integration
            liquid_type = analyze_liquid_texture_name(info["texname"])
            if liquid_type and progress_cb:
                progress_cb(i, total, f"✨ Animated liquid prefix sequence scanned: Mapped to '{info['texname']}' as {liquid_type}.", "info")
                
            lump_data = compile_image_to_miptex(info["path"], info["texname"], wad_format)
            entry = WadEntry(info["texname"], lump_data, type_byte=type_byte)
            existed = entry.name in existing_names
            wad.add_entry(entry)
            existing_names.add(entry.name)
            success_count += 1
            if progress_cb:
                verb = "Updated existing" if existed else "Added new"
                progress_cb(i + 1, total, f"{verb} texture '{info['texname']}' ({info['res']})", "success")
        except Exception as e:
            if progress_cb:
                progress_cb(i + 1, total, f"Failed to compile texture lump '{info['filename']}': {str(e)}", "error")
                
    if success_count > 0:
        wad.save(wad_path)
        
    return success_count