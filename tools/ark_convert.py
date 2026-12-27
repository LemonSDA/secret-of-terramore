"""Convert Ark's images (from tools/tn_extract.py) into SoE's sprite format.

Tile recipe: every Terranigma sprite keeps its size. A 16x16 sprite becomes a SoE 16x16 entry (flags bit 0) whose tile
id lives in the 16x16 namespace (source table $EC:0000, raw 128 bytes: top-left, top-right, bottom-left,
bottom-right); an 8x8 sprite becomes a SoE 8x8 entry (source table $D8:0000). Fully transparent sprites are dropped,
identical tiles share one id. West is the east image mirrored pixel for pixel about the entity's screen x (p -> -p:
dx_W = 1 - size - dx_E, H-flip toggled), as both games do it.

Placement (measured): both games draw a shadow under the character whose reference point is the character's pivot. The
pivot of a Terranigma frame (anchor - shadow reference) comes from tn_versions.json; the boy's shadow lies at
SOE_PIVOT relative to the entity screen position. So SoE dx/dy = entry x/y + frame pivot + SOE_PIVOT.

Frame mapping for the boy's own (patched) scripts: SoE frame k of n is shown as Terranigma frame round(k * m / n) of m
(walk 6 -> 6, run 4 -> 6, stand 1 -> 1). Metasprites are made for every Terranigma frame (Ark's own walk/run scripts,
tools/ark_motion.py, use all 6 run images).

Tile ids: each Ark animation takes ids from the pool of the boy animation it replaces (tools/soe_boy_anims.py); when a
pool runs out, ids left over in the pools of animations converted before are used.

Palettes: the spear and its effects use Terranigma's OBJ palette 1. SoE draws the boy with one palette (6) and Ark's
body already uses all 15 colours, so every palette-1 colour is mapped to the nearest of Ark's colours (RGB555
distance; colours 1 and 15 are equal in both).

Output (dict, used by tools/build.py):
  metasprites {(kind, dir, tn_index): bytes}   SoE metasprite records
  frame_map   {(kind, dir, soe_frame): (kind, dir, tn_index)}
  tiles8      [(id, 32 bytes)]   tiles16 [(id, 128 bytes)]
  palette     15 colours (bytes 2..31 of a SoE palette block)
"""
import json
import os
from pathlib import Path

import ark_spear  # spear colour slot

REPO = Path(__file__).resolve().parent.parent
ASSETS = REPO / "assets" / "ark"

KINDS = ("stand", "walk", "run", "skid", "stab", "guard", "hit", "cast", "rush",  # skid: Terranigma's run stop
         "slicer", "spinner",  # slicer (A while running), spinner (sword/axe charged attacks)
         "throw",  # the stab without the spear (palette-1 entries): throw pose
         "jump", "runjump", "runland",  # standing jump, running jump, landing-run
         # Terranigma's own poses (front only): idle, raise the spear, arms over the head, death; script poses
         # (tools/ark_poses.py) and the idle
         "idle", "raise", "overhead", "death",
         "slider", "spinnerland",  # slider images 0-7, spinner landing images 0-1
         "guardflash",  # guard image 0 (body with the X-guard flash) for Ark's guard
         "townidle", "lie",  # town idle (no spear) and lying (front only)
         # Terranigma's crouch (4 directions; LOOT, KNEEL), the somersault and the vortex (front only; FALL_2,
         # SWIRL_EXIT, FALL_1, SWIRL_ENTER)
         "squat", "salto", "vortex",
         "victory", "vomit",
         "wfall", "wsit", "wup",
         # holding over the head (catalog 0/5), the throw (3/17 images 0, 1, 3), side only: fall, sitting, standing up
         # (catalog 0/19, 0/21, 0/22): being sick (catalog 2/33, front only): the victory pose after boss fights
         # (catalog 2/32, front only)
         "hoist", "toss")
POSE_KINDS = ("idle", "raise", "overhead", "death", "townidle", "lie",  # sleep -> townidle, lie
              "salto", "vortex", "victory", "vomit", "wfall", "wsit", "wup")
# boy animations whose tile id pools an Ark kind uses (tools/soe_boy_anims.py); skid: run pool
POOLS = {"stand": ("stand",), "walk": ("walk",), "run": ("run",), "skid": ("run",),
         "stab": ("attack", "attack_full", "attack_charged"),
         "guard": ("dodge",), "hit": ("hit",), "cast": ("cast",),
         "rush": ("attack", "attack_full", "attack_charged"),  # Terranigma's rushing, shown by the patch's combat code
         # the slicer (patch's combat code) and the spinner (charged attacks of sword and axe, SoE scripts) use the
         # attack pools, overflow into earlier kinds (IdAllocator)
         "slicer": ("attack", "attack_full", "attack_charged"),
         "spinner": ("attack", "attack_full", "attack_charged"),
         "throw": ("attack", "attack_full", "attack_charged"),
         "jump": ("attack", "attack_full", "attack_charged"),
         "runjump": ("attack", "attack_full", "attack_charged"),
         "runland": ("run",),
         **{k: ("attack", "attack_full", "attack_charged") for k in ("idle", "raise", "overhead", "death",
                                                                 "slider", "spinnerland", "guardflash", "townidle",
                                                                 "lie", "squat", "salto", "vortex", "victory", "vomit",
                                                                 "wfall", "wsit", "wup", "hoist", "toss")}}
KIND_DIRS = {k: ("S",) for k in ("idle", "raise", "overhead", "death", "townidle", "lie", "salto", "vortex", "victory", "vomit",
                                  "wfall", "wsit", "wup")}  # front only (Terranigma draws them so)
KIND_DIRS.update({"hoist": ("E",), "toss": ("E",)})  # SoE's stick scripts have one direction (side)
# (all other kinds in 4 directions: the hit has up/down/side records too) images actually shown (tools/ark_combat.py);
# the others are not converted (guard image 0 is the body with Terranigma's X-guard flash, which a single SoE frame
# cannot alternate)
USED = {"guard": (1,)}
# kinds whose images are recomposed into non-overlapping tiles (fewer OBJ slices per line)
RETILE = () if os.environ.get("EVERNIGMA_RETILE") == "0" else ("stab", "rush", "throw")  # "0": comparison build
DIRS = ("N", "E", "S", "W")
TN_DIR = {"N": "up", "E": "side", "S": "down", "W": "side"}
SOE_FRAMES = {"stand": 1, "walk": 6, "run": 4}  # frame opcodes per boy script (tools/soe_boy_anims.py)
SOE_PIVOT = (-1, -2)
# SoE draws the boy's shadow with colour 15 of palette 6 (boy: $14A5, dark).
# Ark uses all 15 colours; his index 15 is near white. Recipe "palette": swap
# indices 1 and 15 in tiles and palette, so slot 15 holds Ark's darkest colour
# ($1063, close to the boy's shadow colour). Ark's own pixels keep their colour.
INDEX_SWAP = (1, 15)
FLAG_BIG, FLAG_HFLIP, FLAG_VFLIP = 0x01, 0x40, 0x80


def tile_px(t, x, y):
    bit = 7 - x
    return ((t[2 * y] >> bit) & 1) | (((t[2 * y + 1] >> bit) & 1) << 1) | \
        (((t[16 + 2 * y] >> bit) & 1) << 2) | (((t[17 + 2 * y] >> bit) & 1) << 3)


def swap_indices(t, a, b):
    """Return tile t with colour indices a and b exchanged (4bpp planar)."""
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = tile_px(t, x, y)
            c = b if c == a else a if c == b else c
            bit = 7 - x
            for plane in range(4):
                if (c >> plane) & 1:
                    off = (16 if plane >= 2 else 0) + 2 * y + (plane & 1)
                    out[off] |= 1 << bit
    return bytes(out)


def opaque(data):
    return any(data)  # colour 0 everywhere <=> all bit planes zero


def tn_frames(anims, kind, d):
    if kind in ("stand", "skid"):
        return [f"{kind}_{TN_DIR[d]}"]
    if kind == "slicer":  # images 0-6 of the lunge (first appearance), image 7 = the end (phases 2/3)
        return list(dict.fromkeys(anims[f"slicer_{TN_DIR[d]}"]["frames"])) + [f"slicer_{TN_DIR[d]}_end"]
    if kind == "throw":  # the stab's records; the palette-1 entries are left out in convert()
        return anims[f"stab_{TN_DIR[d]}"]["frames"]
    if kind in ("jump", "runjump", "runland", "slider", "spinnerland"):  # images in order of first appearance
        return list(dict.fromkeys(anims[f"{kind}_{TN_DIR[d]}"]["frames"]))
    if kind in POSE_KINDS:  # images in order of first appearance over the kind's animations (idle: start, loop)
        return list(dict.fromkeys(f for a, v in anims.items() if a.startswith(kind + "_") and a.endswith("_down")
                                  for f in v["frames"]))
    if kind == "guardflash":  # guard image 0 (Terranigma alternates it 2/1 with image 1, the body)
        return [anims[f"guard_{TN_DIR[d]}"]["frames"][0]]
    if kind == "spinner":  # images 0-4 of the spin (ground pivots)
        return list(dict.fromkeys(anims[f"spinner_{TN_DIR[d]}"]["frames"]))
    return anims[f"{kind}_{TN_DIR[d]}"]["frames"]


def bgr555(c):
    return (c & 31, (c >> 5) & 31, (c >> 10) & 31)


def spear_remap(pal, spear):
    """Palette-1 colour index -> Ark colour index (nearest colour; 1 and 15 equal in both).
    the middle tones (ark_spear.SPEAR_MID) go to ark_spear.SPEAR_SLOT, the colour of the weapon's palette; the nearest
    colour is searched without that slot (it is the spear's own colour now)."""
    ark = {i: bgr555(pal[2 * i] | (pal[2 * i + 1] << 8)) for i in range(1, 16) if i != ark_spear.SPEAR_SLOT}
    out = {i: i for i in range(16)}
    for k in range(6):
        c = bgr555(spear[2 * k] | (spear[2 * k + 1] << 8))
        out[2 + k] = min(ark, key=lambda i: (sum((x - y) ** 2 for x, y in zip(ark[i], c)), i))
    for i in ark_spear.SPEAR_MID:
        out[i] = ark_spear.SPEAR_SLOT
    out[ark_spear.SPEAR_GLINT[0]] = ark_spear.SPEAR_GLINT[1]  # the glint on Ark's white
    return out


def body_remap():
    """Palette-0 colour index -> Ark colour index before the 1/15 swap: frees colour 10 for the
    spear (body pixels of colour 10 use colour 2)."""
    out = {i: i for i in range(16)}
    out[ark_spear.BODY_MERGE[0]] = ark_spear.BODY_MERGE[1]
    return out


def remap_indices(t, table):
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = table[tile_px(t, x, y)]
            for plane in range(4):
                if (c >> plane) & 1:
                    out[(16 if plane >= 2 else 0) + 2 * y + (plane & 1)] |= 1 << (7 - x)
    return bytes(out)


def encode_tile(px):
    """px: 64 colour indices (row-major) -> 4bpp planar SNES tile."""
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = px[8 * y + x]
            for plane in range(4):
                if (c >> plane) & 1:
                    out[(16 if plane >= 2 else 0) + 2 * y + (plane & 1)] |= 1 << (7 - x)
    return bytes(out)


def composite(entries):
    """Pixels {(x, y): colour} of a metasprite; the first entry lies on top (OAM order)."""
    img = {}
    for flags, dx, dy, t, big in reversed(entries):
        size = 16 if big else 8
        for q in range(4 if big else 1):
            for y in range(8):
                for x in range(8):
                    c = tile_px(t[32 * q:32 * q + 32], x, y)
                    if c:
                        px, py = (q % 2) * 8 + x, (q // 2) * 8 + y
                        if flags & FLAG_HFLIP:
                            px = size - 1 - px
                        if flags & FLAG_VFLIP:
                            py = size - 1 - py
                        img[(dx + px, dy + py)] = c
    return img


def line_slices(entries):
    """Max OBJ slices (8-pixel slivers) the entries put on one scan line."""
    lines = {}
    for flags, dx, dy, t, big in entries:
        size = 16 if big else 8
        for y in range(dy, dy + size):
            lines[y] = lines.get(y, 0) + size // 8
    return max(lines.values()) if lines else 0


def retile(entries):
    """Recipe "combine" (flicker): the flattened image of overlapping Terranigma
    sprites cut into a grid of non-overlapping 8x8 tiles; a fully covered 2x2 block becomes
    one 16x16 entry. Pixel-identical to the original composition. The grid offset (0..7 in x
    and y) is the one with the fewest slices per line, then the fewest entries."""
    img = composite(entries)
    best = None
    for oy in range(8):
        for ox in range(8):
            cells = sorted({((x - ox) // 8, (y - oy) // 8) for x, y in img})
            free, out = set(cells), []
            for cx, cy in cells:
                blk = [(cx + a, cy + b) for b in (0, 1) for a in (0, 1)]
                if all(q in free for q in blk):
                    free -= set(blk)
                    out.append((cx, cy, True))
            out += [(cx, cy, False) for cx, cy in cells if (cx, cy) in free]
            res = []
            for cx, cy, big in sorted(out, key=lambda q: (q[1], q[0])):
                x0, y0 = cx * 8 + ox, cy * 8 + oy
                quads = [(0, 0), (8, 0), (0, 8), (8, 8)] if big else [(0, 0)]
                t = b"".join(encode_tile([img.get((x0 + qx + x, y0 + qy + y), 0) for y in range(8) for x in range(8)])
                             for qx, qy in quads)
                res.append((FLAG_BIG if big else 0, x0, y0, t, big))
            key = (line_slices(res), len(res))
            if best is None or key < best[0]:
                best = (key, res)
    assert composite(best[1]) == img
    return best[1]


def tn_index(kind, k, m):
    n = SOE_FRAMES[kind]
    return min(m - 1, int(k * m / n + 0.5))


class IdAllocator:
    """Pools per kind; ids already given out are not reused; overflow from earlier kinds."""

    def __init__(self, pools):
        self.pools = pools
        self.used = set()
        self.done = []

    def take(self, kind, ns):
        for k in list(POOLS[kind]) + self.done[::-1]:
            for i in self.pools.get(k, ([], []))[ns]:
                if (ns, i) not in self.used:
                    self.used.add((ns, i))
                    return i
        raise SystemExit(f"tile id pools exhausted ({'16x16' if ns else '8x8'}, {kind})")

    def finish(self, kind):
        self.done += [k for k in POOLS[kind] if k not in self.done]


def convert(pools):
    """pools: {kind: (ids8, ids16)} from soe_boy_anims.pools()."""
    data = json.loads((ASSETS / "frames.json").read_text(encoding="utf-8"))
    frames, anims = data["frames"], data["animations"]
    raw = (ASSETS / "tiles.bin").read_bytes()
    pal = bytearray((ASSETS / "palette.bin").read_bytes())
    remap = spear_remap(pal, (ASSETS / "spear.bin").read_bytes())
    raw_tiles = [raw[i:i + 32] for i in range(0, len(raw), 32)]
    tiles = [swap_indices(remap_indices(t, body_remap()), *INDEX_SWAP) for t in raw_tiles]
    tiles1 = [swap_indices(remap_indices(t, remap), *INDEX_SWAP) for t in raw_tiles]  # palette-1 sprites
    a, b = INDEX_SWAP
    pal[2 * a:2 * a + 2], pal[2 * b:2 * b + 2] = pal[2 * b:2 * b + 2], pal[2 * a:2 * a + 2]
    alloc = IdAllocator({k: (list(v[0]), list(v[1])) for k, v in pools.items()})
    ids = ({}, {})  # namespace 0 (8x8) / 1 (16x16): tile bytes -> id
    metas, frame_map = {}, {}
    for kind in KINDS:
        for d in KIND_DIRS.get(kind, DIRS):
            names = tn_frames(anims, kind, d)
            for k in range(SOE_FRAMES.get(kind, 0)):
                frame_map[(kind, d, k)] = (kind, d, tn_index(kind, k, len(names)))
            for ti, name in enumerate(names):
                if ti not in USED.get(kind, (ti,)):
                    continue
                fr = frames[name]
                ox = fr["pivot"][0] + SOE_PIVOT[0]
                oy = fr["pivot"][1] + SOE_PIVOT[1]
                raw_entries, box = [], []  # (flags, dx, dy, tile bytes, big) before the west mirror
                for e in fr["entries"]:
                    x, attr = e["x"], e["attr"]  # west: mirrored below
                    big = e["size16"]
                    assert e["attr"] & 7 in (0, 1), name
                    if kind == "throw" and e["attr"] & 7 == 1:
                        continue  # throw pose: Terranigma's spear is its own palette-1 sprite
                    src = tiles1 if e["attr"] & 7 == 1 else tiles
                    t = b"".join(src[i] for i in e["tiles"]) if big else src[e["tiles"][0]]
                    if not opaque(t):
                        continue
                    flags = (FLAG_BIG if big else 0) | (FLAG_HFLIP if attr & 0x20 else 0) |                         (FLAG_VFLIP if attr & 0x40 else 0)
                    raw_entries.append((flags, x + ox, e["y"] + oy, t, big))
                for flags, dx, dy, t, big in raw_entries:  # header box: Terranigma's sprites (unchanged by retiling)
                    size = 16 if big else 8
                    if d == "W":
                        dx = 1 - size - dx
                    box.append((dx, dy, dx + size, dy + size))
                if kind in RETILE:
                    raw_entries = retile(raw_entries)
                entries = []
                for flags, dx, dy, t, big in raw_entries:
                    if t not in ids[big]:
                        ids[big][t] = alloc.take(kind, big)
                    tid = ids[big][t]
                    size = 16 if big else 8
                    if d == "W":  # pixel mirror of the east image about the entity x (p -> -p)
                        dx, flags = 1 - size - dx, flags ^ FLAG_HFLIP
                    entries.append(bytes([flags, dx & 0xFF, dy & 0xFF, tid & 0xFF, tid >> 8]))
                x0, y0 = min(q[0] for q in box), min(q[1] for q in box)
                x1, y1 = max(q[2] for q in box), max(q[3] for q in box)
                head = bytes([len(entries), 6, x0 & 0xFF, y0 & 0xFF, x1 - x0, y1 - y0])
                metas[(kind, d, ti)] = head + b"".join(entries)
        alloc.finish(kind)
    return {"metasprites": metas, "frame_map": frame_map,
            "tiles8": [(i, t) for t, i in ids[0].items()], "tiles16": [(i, t) for t, i in ids[1].items()],
            "palette": bytes(pal[2:32]), "spear_remap": remap}


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import soe_boy_anims
    rom = (REPO / "roms" / "soe_u.sfc").read_bytes()
    r = convert(soe_boy_anims.pools(rom)[0])
    print("metasprites", len(r["metasprites"]), "bytes", sum(len(m) for m in r["metasprites"].values()),
          "tiles8", len(r["tiles8"]), "tiles16", len(r["tiles16"]),
          "entries", sorted({m[0] for m in r["metasprites"].values()}))
