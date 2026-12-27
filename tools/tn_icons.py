"""Terranigma's weapon symbols in place of SoE's (builder rule: tiles and colours come from the user's Terranigma ROM).

SoE (measured): one 16x16 sprite per weapon, tile ids $07E4..$07EF (tile_of; metasprites $CC:3D05 ...: count 1, flags
$11), OBJ palette 0 of the ring and menu, an outline of colour 15 (near black) around every drawn pixel. Terranigma:
item symbol = set 9 animation <item id> (table $A8:8000, sheet $A2:8000, one 16x16 entry); in its weapon menu they are
BG tiles with one of six palettes (PALETTE below; colours 1-7 at file $31DEFA + 32 * (p - 1) + 2 * i, colours 8-15 at
$2FE44B + 32 * (p - 1) + 2 * i).

The colours become the nearest of SoE's OBJ palette 0 (file offset SOE_OBJ0). Variant B (the one in the ROM): SoE's
outline added around the symbol. Variant A: Terranigma's shape as it is.

Usage: python tools/tn_icons.py   writes a picture of the variants (developers only, needs Pillow)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ark_weapons  # noqa: E402
import tn_extract  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
MAIN = REPO.parent.parent if REPO.parent.name == "build" else REPO
ANIM_TABLE, SHEET = 0xA88000, 0xA28000
LOW_COLOURS, HIGH_COLOURS = 0x31DEFA, 0x2FE44B
SOE_OBJ0 = 0x10A94D                  # file offset of colour 1 of SoE's OBJ palette 0 (15 colours)
OUTLINE = 15
# Terranigma's item id -> palette of its weapon menu (measured: every symbol matched at its menu slot)
PALETTE = {0x80: 3, 0x84: 1, 0x85: 2, 0x8C: 3, 0x8B: 2, 0x86: 6, 0x8F: 5, 0x96: 4, 0x92: 4, 0x9E: 6, 0x95: 1, 0x9C: 3}


def glyph(tn, item):
    """16 x 16 colour indices of the item's symbol"""
    table = tn_extract.hirom(ANIM_TABLE)
    lst = table + (tn[table + 2 * item] | tn[table + 2 * item + 1] << 8)
    rec = table + (tn[lst + 2] | tn[lst + 3] << 8) + 4
    e = tn_extract.frame_entries(tn, rec)
    assert len(e) == 1 and e[0]["size16"], item
    idx, sheet = e[0]["index"], tn_extract.hirom(SHEET)
    g = [[0] * 16 for _ in range(16)]
    for y in range(16):
        for x in range(16):
            t = tn[sheet + 32 * (idx + (y // 8) * 16 + x // 8):][:32]
            bit, r = 7 - x % 8, y % 8
            g[y][x] = (t[2 * r] >> bit & 1) | (t[2 * r + 1] >> bit & 1) << 1 | (t[16 + 2 * r] >> bit & 1) << 2 | (t[17 + 2 * r] >> bit & 1) << 3
    return g


def tn_colour(tn, pal, i):
    if i == 1:                       # Terranigma's menu shows colour 1 of these palettes as black (measured in CGRAM; the table holds other values)
        return 0
    a = (LOW_COLOURS if i < 8 else HIGH_COLOURS) + 32 * (pal - 1) + 2 * i
    return tn[a] | tn[a + 1] << 8


def rgb(w):
    return w & 31, w >> 5 & 31, w >> 10 & 31


def soe_palette(soe):
    return {i: rgb(soe[SOE_OBJ0 + 2 * (i - 1)] | soe[SOE_OBJ0 + 2 * (i - 1) + 1] << 8) for i in range(1, 16)}


def nearest(c, pal):
    return min(pal, key=lambda i: sum((a - b) ** 2 for a, b in zip(c, pal[i])))


def recolour(soe, tn, item):
    g, pal, p = glyph(tn, item), soe_palette(soe), PALETTE[item]
    m = {v: nearest(rgb(tn_colour(tn, p, v)), pal) for row in g for v in row if v}
    return [[m[v] if v else 0 for v in row] for row in g]


def with_outline(g):
    o = [row[:] for row in g]
    for y in range(16):
        for x in range(16):
            if g[y][x] == 0 and any(0 <= y + b < 16 and 0 <= x + a < 16 and g[y + b][x + a] for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                o[y][x] = OUTLINE
    return o


def tile128(g):
    """SoE's 16x16 tile order: top-left, top-right, bottom-left, bottom-right, 32 bytes each"""
    out = bytearray()
    for oy, ox in ((0, 0), (0, 8), (8, 0), (8, 8)):
        t = bytearray(32)
        for y in range(8):
            for x in range(8):
                v, b = g[oy + y][ox + x], 7 - x
                t[2 * y] |= (v & 1) << b
                t[2 * y + 1] |= (v >> 1 & 1) << b
                t[16 + 2 * y] |= (v >> 2 & 1) << b
                t[17 + 2 * y] |= (v >> 3 & 1) << b
        out += t
    return bytes(out)


def tile_of(soe, wid):
    """the 16x16 tile id of the weapon's symbol as SoE finds it: ring descriptor $8E:81E0 + 8k (k = id / 2 - 1), +6 -> symbol entry in bank $C4 -> script in bank $C8 (frame opcode $22..$2B)
    -> metasprite (count 1, one entry at +2: flags dx dy id16). The swords' entries are not in id order (Bone Crusher: the 4th, id $07E7), so never compute it from the id."""
    f = lambda c: c & 0x3FFFFF
    d = f(0x8E81E0 + 8 * (wid // 2 - 1))
    e = f(0xC40000 | soe[d + 6] | soe[d + 7] << 8)
    s = f(soe[e] | soe[e + 1] << 8 | soe[e + 2] << 16)
    assert 0x22 <= soe[s] <= 0x2B, hex(wid)
    m = f((soe[s] + 0xA8) << 16 | soe[s + 1] | soe[s + 2] << 8)
    return soe[m + 5] | soe[m + 6] << 8


def tiles(soe, tn, border=True):
    """[(tile id, 128 bytes)] for the twelve melee weapons"""
    out = []
    for wid, w in sorted(ark_weapons.WEAPONS.items()):
        g = recolour(soe, tn, w[1])
        out.append((tile_of(soe, wid), tile128(with_outline(g) if border else g)))
    return out


def main():
    from pngio import write_png
    soe = (REPO / "roms" / "soe_u.sfc").read_bytes()
    tn = tn_extract.load(REPO / "roms" / "terranigma_j.sfc")[0]
    pal = {i: tuple(v << 3 for v in c) for i, c in soe_palette(soe).items()}
    bg, scale = (64, 96, 80), 4
    items = [w[1] for _, w in sorted(ark_weapons.WEAPONS.items())]
    rows = []
    for variant in ("tn", "a", "b"):
        band = [[bg] * (18 * len(items)) for _ in range(18)]
        for n, item in enumerate(items):
            if variant == "tn":
                g = glyph(tn, item)
                cols = {v: tuple(c << 3 for c in rgb(tn_colour(tn, PALETTE[item], v))) for row in g for v in row if v}
            else:
                g = recolour(soe, tn, item)
                if variant == "b":
                    g = with_outline(g)
                cols = {**pal, OUTLINE: (0, 8, 8)}
            for y in range(16):
                for x in range(16):
                    if g[y][x]:
                        band[y + 1][18 * n + x + 1] = cols[g[y][x]]
        rows += band
    big = [[p for p in r for _ in range(scale)] for r in rows for _ in range(scale)]
    out = MAIN / "build" / "compare" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    write_png(out / "candidates.png", len(big[0]), len(big), big)
    print(out / "candidates.png")


if __name__ == "__main__":
    main()
