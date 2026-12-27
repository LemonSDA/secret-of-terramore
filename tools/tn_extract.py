"""Extract Ark's graphics from the user's Terranigma ROM (deterministic).

Reads only the offsets listed in tools/tn_versions.json for the version whose SHA-256 matches the ROM. Writes to
assets/ark/ (on the user's PC, inside the build folder; never part of this repository):
  frames.json  - per frame: sprite entries as in the ROM (size, x normal, x flipped, y normal, y flipped, sheet index,
  attribute bits) plus the measured pivot from tn_versions.json; "animations": frame order per move
  tiles.bin    - 4bpp 8x8 tiles (32 bytes each) in the order of frames.json "tiles"
  palette.bin  - Ark's OBJ palette 0, 16 colours BGR555 (32 bytes)
  spear.bin    - colours 2-7 of OBJ palette 1 (spear and its effects; colours 1 and 15 equal Ark's), 6 colours BGR555
  (12 bytes)
  spear_palettes.bin - the 8 spear palettes of all weapons, 6 colours each (96 bytes)

Format (Terranigma (J)):
  frame record: +$0C count n, then n entries of 7 bytes at ptr + $0C + 7k: +1 size (bit 0: 16x16), +2 x, +3 x when
  flipped, +4 y, +5 y when flipped, +6/+7 word: bits 0-8 sheet index, bits 9-15 OAM attribute bits (vhppccc)
  sheet: base from table $80:A252 (6 bytes per set: addr16, bank); tile t is at base + 32 * t, rows of 16 tiles (a
  16x16 sprite at index i uses t = i, i+1, i+16, i+17)

Usage: python tools/tn_extract.py [--rom PATH] [--out DIR]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VERSIONS = REPO / "tools" / "tn_versions.json"


def hirom(cpu):
    return cpu & 0x3FFFFF


def load(rom_path):
    data = Path(rom_path).read_bytes()
    sha = hashlib.sha256(data).hexdigest().upper()
    versions = json.loads(VERSIONS.read_text(encoding="utf-8"))
    for key, v in versions.items():
        if key.startswith("_"):
            continue
        if v["sha256"] == sha:
            return data, key, v
    raise SystemExit(f"unsupported Terranigma ROM (SHA-256 {sha})")


def sheet_base(rom, v, set_no):
    t = int(v["sheet_table"], 16) + set_no * v["sheet_table_entry_size"]
    addr = rom[t] | (rom[t + 1] << 8)
    bank = rom[t + 2]
    return hirom((bank << 16) | addr)


def frame_entries(rom, ptr):
    n = rom[ptr + 0x0C]
    out = []
    for k in range(n):
        b = ptr + 0x0C + 7 * k
        word = rom[b + 6] | (rom[b + 7] << 8)
        out.append({"size16": rom[b + 1] & 1, "x": rom[b + 2], "x_flip": rom[b + 3], "y": rom[b + 4],
                    "y_flip": rom[b + 5], "index": word & 0x1FF, "attr": word >> 9})
    return out


def extract(rom, v):
    frames, tiles, order = {}, [], {}
    for name, fr in v["frames"].items():
        ptr = int(fr["ptr"], 16)
        base = sheet_base(rom, v, fr["sheet_set"])
        ents = frame_entries(rom, ptr)
        for e in ents:
            parts = [e["index"], e["index"] + 1, e["index"] + 16, e["index"] + 17] if e["size16"] else [e["index"]]
            e["tiles"] = []
            for t in parts:
                key = (base, t)
                if key not in order:
                    order[key] = len(tiles)
                    tiles.append(rom[base + 32 * t: base + 32 * t + 32])
                e["tiles"].append(order[key])
        frames[name] = {"ptr": fr["ptr"], "sheet_base": f"0x{base:06X}", "pivot": fr.get("pivot"), "entries": ents}
    pal = rom[int(v["palette_ark"], 16): int(v["palette_ark"], 16) + 32]
    return frames, b"".join(tiles), pal


def spear_colors(rom, v):
    a = int(v["spear_colors"], 16)
    return rom[a:a + 12]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rom", default=str(REPO / "roms" / "terranigma_j.sfc"))
    ap.add_argument("--out", default=str(REPO / "assets" / "ark"))
    a = ap.parse_args()
    rom, key, v = load(a.rom)
    frames, tiles, pal = extract(rom, v)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "frames.json").write_text(json.dumps({"version": key, "frames": frames,
                                                 "animations": v.get("animations", {})}, indent=1), encoding="utf-8")
    (out / "tiles.bin").write_bytes(tiles)
    (out / "palette.bin").write_bytes(pal)
    (out / "spear.bin").write_bytes(spear_colors(rom, v))
    a = int(v["spear_palettes"], 16)
    (out / "spear_palettes.bin").write_bytes(rom[a:a + 12 * v["spear_palette_count"]])
    print(f"Terranigma ({key}): {len(frames)} frames, {len(tiles) // 32} tiles -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
