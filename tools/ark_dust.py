"""Terranigma's dust clouds when Ark skids.

Measured in Terranigma (J): Ark's skid animation (also after a running jump's landing and when reversing into a skid)
leaves small dust clouds, OBJ palette 2, four 8x8 images of 3 frames each (VRAM tiles $0A0, $0A1, $03B, $0A2), the
first cloud in skid frame 1, then every 8 frames, at most two at once; each stays where it appeared and plays to its
end after the skid.

Recipe: the builder unpacks the effect tiles from the user's Terranigma ROM (LZ block dust_lz_cpu of
tools/tn_versions.json, tools/tn_lz.py; tile t at t * 32 of the block), takes the four tiles dust_tiles and maps their
colour indices onto Ark's palette (OBJ palette 6) with COLOURS: Ark's palette has no grey, the default keeps the white
core and the light grey and puts the mid grey on Ark's light lavender (colour 14). The tiles get the boy's free 8x8
ids DUST_IDS (used by no other metasprite and not by Ark's images: reserve() takes them out of the pools before the
converter allocates).

Usage: python tools/ark_dust.py   writes a picture of the colour candidates (COLOUR_CANDIDATES, needs Pillow)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pngio  # noqa: E402
import tn_lz  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DUST_IDS = (0x42, 0x43, 0x44, 0x45)  # src/constants.asm ARK_DUST_ID0.. +3
# Terranigma colour index (OBJ palette 2: 1 white $7BDE, $B light grey $6758, $A mid grey $4250) -> Ark's colour index
# (final, after the converter's 1/15 swap: 1 = white $7BDE, 14 = $6A57, 13 = $5572, 2 = $46FE, 8 = $1A18)
COLOUR_CANDIDATES = {
    "A": {1: 1, 0xB: 1, 0xA: 14},            # white core, lavender rim (default: nearest to the grey at 1x)
    "B": {1: 1, 0xB: 14, 0xA: 13},           # nearest colour each (lavender, purple)
    "C": {1: 1, 0xB: 2, 0xA: 8},             # warm: skin tone and brown
}
CHOICE = "A"
COLOURS = COLOUR_CANDIDATES[CHOICE]


def tile_px(t, x, y):
    return (((t[2 * y] >> (7 - x)) & 1) | (((t[2 * y + 1] >> (7 - x)) & 1) << 1)
            | (((t[16 + 2 * y] >> (7 - x)) & 1) << 2) | (((t[17 + 2 * y] >> (7 - x)) & 1) << 3))


def encode(px):
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = px[8 * y + x]
            for plane in range(4):
                if (c >> plane) & 1:
                    out[(16 if plane >= 2 else 0) + 2 * y + (plane & 1)] |= 1 << (7 - x)
    return bytes(out)


def source_tiles(tn, tn_v):
    block = tn_lz.decompress(tn, int(tn_v["dust_lz_cpu"], 16))
    return [block[32 * t:32 * t + 32] for t in tn_v["dust_tiles"]]


def dust_tiles(tn, tn_v, colours=None):
    """[(id, 32 bytes 4bpp)] for conv["tiles8"]"""
    colours = colours or COLOURS
    out = []
    for i, t in zip(DUST_IDS, source_tiles(tn, tn_v)):
        px = [tile_px(t, x, y) for y in range(8) for x in range(8)]
        missing = {c for c in px if c and c not in colours}
        if missing:
            raise SystemExit(f"dust tile colour(s) {sorted(missing)} without a mapping (tools/ark_dust.py COLOURS)")
        out.append((i, encode([colours.get(c, 0) for c in px])))
    return out


def reserve(pools):
    """the pools without DUST_IDS (the converter must not give them to Ark's images)"""
    return {k: ([i for i in v[0] if i not in DUST_IDS], list(v[1])) for k, v in pools.items()}


def preview():
    import tn_extract
    tn, _, tn_v = tn_extract.load(REPO / "roms" / "terranigma_j.sfc")
    pal = bytearray((REPO / "assets" / "ark" / "palette.bin").read_bytes())
    pal[2:4], pal[30:32] = pal[30:32], pal[2:4]        # the converter's 1/15 swap (ark_convert.INDEX_SWAP)
    ark = [pal[2 * i] | (pal[2 * i + 1] << 8) for i in range(16)]
    tn_pal = {1: 0x7BDE, 0xA: 0x4250, 0xB: 0x6758}     # Terranigma's OBJ palette 2 (CGRAM, state tn_ark_control)
    rgb = lambda v: ((v & 31) * 8, ((v >> 5) & 31) * 8, ((v >> 10) & 31) * 8)  # noqa: E731
    rows = [("Terranigma", None)] + [(k, v) for k, v in COLOUR_CANDIDATES.items()]
    grounds = [(56, 120, 40), (160, 128, 88), (96, 96, 104)]
    src = source_tiles(tn, tn_v)
    s, cell = 4, 40
    w, h = 4 * cell, len(grounds) * len(rows) * cell
    img = [[(0, 0, 0)] * w for _ in range(h)]
    for gi, g in enumerate(grounds):
        for ri, (_, m) in enumerate(rows):
            y0 = (gi * len(rows) + ri) * cell
            for ti, t in enumerate(src):
                for yy in range(cell):
                    for xx in range(cell):
                        r, c = (yy - 4) // s, (xx - 4) // s
                        v = tile_px(t, c, r) if 0 <= r < 8 and 0 <= c < 8 else 0
                        img[y0 + yy][ti * cell + xx] = g if v == 0 else (rgb(tn_pal[v]) if m is None else rgb(ark[m[v]]))
    out = REPO / "build" / "compare" / "dust" / "dust_colours.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    pngio.write_png(out, w, h, img)
    print(out, "rows per ground:", [r[0] for r in rows])


if __name__ == "__main__":
    preview()
