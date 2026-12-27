"""Ark's head as SoE's HUD portrait (tile recipe).

SoE draws the HUD portrait of the boy as a metasprite of one 16x16 entry: $CC:37AC (flags $11, tile id $07AB; the
boy's entity holds the pointer at $4E89 + $6E, set at $CF:810E), at OAM (8, 201), with the OBJ palette of the
character (6: Ark's palette). The dog's portrait is $CC:3C8E (tile id $07D3), unchanged. The HUD goes through the
metasprite renderer $80:9040 (call at $80:96E3), the tile comes through the tile cache like every sprite tile; tile id
$07AB is used by no other metasprite.

Recipe: the builder takes one of Ark's 16x16 Terranigma head tiles (the top 16x16 entry of a frame, 4 sheet tiles),
optionally mirrored, with the converter's colour mapping (palette 0, body colour 10 -> 2, indices 1/15 swapped), and
points the 16x16 tile table entry of id $07AB ($EC:0000 + 3 * id) at it (raw 128 bytes, like Ark's other tiles).
CANDIDATES lists the heads to choose from; CHOICE is the default.

Usage: python tools/hud_portrait.py   writes a picture of the candidates (developers only, needs Pillow and
screenshots)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ark_convert  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PORTRAIT_ID = 0x07AB          # 16x16 tile id of the boy's HUD portrait
PORTRAIT_META = 0xCC37AC      # its metasprite (one entry)
DOG_META = 0xCC3C8E           # the dog's portrait (unchanged)
# name: (Terranigma frame whose top 16x16 entry is the head, mirror horizontally)
CANDIDATES = {"A": ("stand_down", False),       # standing, front (also idle, raise)
              "B": ("townidle_down_0", False),  # town idle / cast, front, head a little lower
              "C": ("idle_down_3", False),      # idle, eyes closed (blink)
              "D": ("walk_down_0", False),      # walking, front
              "E": ("stand_side", False),       # standing, profile to the right
              "F": ("guard_down_0", False),     # guard, front
              "G": ("raise_down_1", False),     # looking up (raise, hit)
              "H": ("stab_down_0", False)}      # stab, front
CHOICE = "A"
PY = 208  # top line of the portrait in the screenshot (OAM y 201; the screenshot is 7 lines lower)


def head_tiles(frames, name):
    """The 4 sheet tile numbers and attribute of the top 16x16 palette-0 entry of a Terranigma frame."""
    ents = [e for e in frames[name]["entries"] if e["size16"] and e["attr"] & 7 == 0]
    top = min(ents, key=lambda e: (e["y"], e["x"]))
    return top["tiles"], top["attr"]


OUTLINE_INDEX = 15   # Ark's darkest colour after the converter's index swap (palette slot 15 = $1063)


def outline(tile128, index=OUTLINE_INDEX):
    """the builder's outline rule for Ark's portraits. Every transparent
    pixel of the 16x16 tile next to (left, right, above, below) a pixel of the head becomes the darkest colour, so the
    head stands out against any background. A rule of the builder, applied to the tile recipe; the patch holds no
    pixels."""
    px = pixels(tile128)
    out = [row[:] for row in px]
    for y in range(16):
        for x in range(16):
            if px[y][x]:
                continue
            if any(0 <= y + dy < 16 and 0 <= x + dx < 16 and px[y + dy][x + dx]
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                out[y][x] = index
    return b"".join(ark_convert.encode_tile([out[qy * 8 + y][qx * 8 + x] for y in range(8) for x in range(8)])
                    for qy, qx in ((0, 0), (0, 1), (1, 0), (1, 1)))


def portrait_tile(frames, raw, choice=CHOICE, with_outline=True):
    """128 bytes (SoE 16x16 tile order: top-left, top-right, bottom-left, bottom-right, 32 bytes each), Ark's colours;
    with the outline rule unless with_outline is False."""
    if with_outline:
        return outline(portrait_tile(frames, raw, choice, False))
    name, mirror = CANDIDATES[choice]
    tiles, attr = head_tiles(frames, name)
    t = [ark_convert.swap_indices(ark_convert.remap_indices(raw[32 * i:32 * i + 32], ark_convert.body_remap()),
                                  *ark_convert.INDEX_SWAP) for i in tiles]
    if bool(attr & 0x20) != mirror:   # mirrored entry or mirrored choice: swap the halves and flip every tile
        t = [flip(t[1]), flip(t[0]), flip(t[3]), flip(t[2])]
    if attr & 0x40:
        t = [vflip(t[2]), vflip(t[3]), vflip(t[0]), vflip(t[1])]
    return b"".join(t)


def flip(t):
    out = bytearray(32)
    for y in range(8):
        for p in (2 * y, 2 * y + 1, 16 + 2 * y, 17 + 2 * y):
            out[p] = int(f"{t[p]:08b}"[::-1], 2)
    return bytes(out)


def vflip(t):
    out = bytearray(32)
    for y in range(8):
        for k in (0, 1):
            out[2 * y + k] = t[2 * (7 - y) + k]
            out[16 + 2 * y + k] = t[16 + 2 * (7 - y) + k]
    return bytes(out)


def pixels(tile128):
    """16x16 colour indices of a SoE 16x16 tile."""
    return [[ark_convert.tile_px(tile128[32 * ((y // 8) * 2 + x // 8):][:32], x % 8, y % 8) for x in range(16)]
            for y in range(16)]


def main():
    from pngio import read_png, write_png
    import ark_spear
    frames = json.loads((REPO / "assets" / "ark" / "frames.json").read_text(encoding="utf-8"))["frames"]
    raw = (REPO / "assets" / "ark" / "tiles.bin").read_bytes()
    pal = (REPO / "assets" / "ark" / "palette.bin").read_bytes()
    pal = [pal[2 * i] | (pal[2 * i + 1] << 8) for i in range(16)]
    a, b = ark_convert.INDEX_SWAP
    pal[a], pal[b] = pal[b], pal[a]
    rgb = [ark_spear.rgb888(c) for c in pal]
    shot = REPO / "build" / "compare" / "portrait" / "hud_original.png"
    w, h, scr = read_png(str(shot))
    boy = [row[8:24] for row in scr[PY:PY + 16]]
    dog = [row[232:248] for row in scr[PY:PY + 16]]
    S, GAP, BG = 4, 8, (40, 40, 48)
    cells = [("boy (SoE)", boy), ("dog (SoE)", dog)]
    for k, (name, _) in CANDIDATES.items():
        px = pixels(portrait_tile(frames, raw, k))
        cells.append((k, [[rgb[c] if c else BG for c in row] for row in px]))
    W = len(cells) * (16 * S + GAP) + GAP
    W = max(W, GAP + 4 * (96 * 3 + GAP))
    H = 16 * S + 2 * GAP + 2 * (32 * 3 + GAP)
    out = [[(255, 255, 255)] * W for _ in range(H)]
    for n, (_, img) in enumerate(cells):
        x0 = GAP + n * (16 * S + GAP)
        for y in range(16):
            for x in range(16):
                c = img[y][x]
                for dy in range(S):
                    for dx in range(S):
                        out[GAP + y * S + dy][x0 + x * S + dx] = tuple(c[:3])
    # HUD mock-up: the HUD's left part of the original screen (x 0-95, lines 195-222, x3) with the boy's portrait
    # replaced by the candidate (the 16x16 square cleared to the background colour first)
    y0 = 16 * S + 2 * GAP
    MW, MH, MS = 96, 32, 3
    for n, k in enumerate(CANDIDATES):
        px = pixels(portrait_tile(frames, raw, k))
        mock = [list(row[:MW]) for row in scr[195:195 + MH]]
        for y in range(16):
            for x in range(16):
                mock[PY - 195 + y][8 + x] = rgb[px[y][x]] if px[y][x] else BG
        col, row = n % 4, n // 4
        for y in range(MH):
            for x in range(MW):
                for dy in range(MS):
                    for dx in range(MS):
                        oy, ox = y0 + row * (MH * MS + GAP) + y * MS + dy, GAP + col * (MW * MS + GAP) + x * MS + dx
                        out[oy][ox] = tuple(mock[y][x][:3])
    dest = REPO / "build" / "compare" / "portrait" / "portrait_candidates.png"
    write_png(str(dest), W, H, out)
    print("portrait candidates:", ", ".join(f"{k} = {v[0]}" for k, v in CANDIDATES.items()), "->", dest)


if __name__ == "__main__":
    main()
