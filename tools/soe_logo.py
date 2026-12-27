"""The title screen shows "SECRET of TERRAMORE" instead of "SECRET of EVERMORE" and, between the logo and the copyright
line / "Press START", the version of the hack. Builder rule: no SoE or Terranigma pixels in the patch.

How SoE's title works:
  - The title is a map scene. The logo is BG2, three rows of 16x16 tiles (map cells x 2-14, y 2-4; 12, 12 and 13
  cells), global BG tile ids $16BC-$16F4 (LOGO below), palette 1. The tiles come from SoE's 16x16 BG tiles (pointer
  table $EE:0000, compressed blocks at $EC:4237-$EC:50F8, loader $8C:C88C), decoded by tools/soe_title.py decomp.
  - The copyright lines and "Press START" are sprites of one object at (128, 112): metasprites $D0:4066 (18 tiles of
  16x16, sprite tile ids $12A9-$12BA) and $D0:40C6 (4 tiles, $12BB-$12BE), set by the animation script at $C9:5DF7 /
  $C9:5DFC (opcode $28 = metasprite in bank $D0).

Logo: the letters are cut out of the decoded logo of the user's ROM at fixed columns (BOX; the letters touch, there
are no empty columns) and set anew: "SECRET of" stays, then T (from SECRET), E, R, R, A, M, O, R, E. The A does not
exist in the logo: it is SoE's V turned upside down with a bar of our own. LAYOUTS holds the candidates;
ARK_LOGO_LAYOUT in src/constants.asm chooses. The 37 tiles are stored uncompressed (control byte $3F, 129 bytes each)
in ARK_LOGO; the patch points the 37 pointers there.

Version: the text of src/version.txt in our own letters (FONT: own pixel work in the style of the title's small font)
on 16x16 sprite tiles (raw, ids VERSION_IDS: ids of the boy's animation pools that no image uses, reserve()). SoE's
two metasprites are copied from the user's ROM into the end of Ark's metasprite bank (ARK_TITLE_META) with the
version's entries added; the patch points the two script frames there (opcode $2B = Ark's metasprite bank). So SoE's
own renderer draws the version with both texts: no code, no RAM.

Usage: python tools/soe_logo.py [LAYOUT]    prints the new logo and the version line as text
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soe_title as ST  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
# global BG tile ids of the logo's cells, row by row (measured, the loader $8C:C88C)
LOGO = ((0x16D0, 0x16D1, 0x16BE, 0x16C6, 0x16C1, 0x16D6, 0x16D7, 0x16E7, 0x16E8, 0x16EC, 0x16ED, 0x16C9),
        (0x16D2, 0x16D3, 0x16BF, 0x16CA, 0x16C2, 0x16D9, 0x16DA, 0x16EA, 0x16EB, 0x16F0, 0x16F1, 0x16CB),
        (0x16D4, 0x16D5, 0x16C0, 0x16CC, 0x16BC, 0x16DC, 0x16DD, 0x16EE, 0x16EF, 0x16F3, 0x16F4, 0x16CF, 0x16BD))
TAIL = 0x16F2              # BG1 cell (10, 5) below the logo: the end of the tail of EVERMORE's first R (seven rows); its letters' pixels go
W, H = 208, 48
BG = 1                     # the logo's background colour index (palette 1); the letters use 2-15
ROWS = (0, 43)             # rows of the letters (below: the tail of EVERMORE's first R)
# columns of the letters in SoE's logo (inclusive), measured on the decoded logo (ink per column, full-height stems)
BOX = {"SECRET of": (0, 88), "S": (0, 10), "E": (11, 21), "C": (22, 32), "R1": (33, 45), "E2": (46, 56), "T": (57, 68), "of": (70, 88),
       "V": (104, 114), "M": (139, 154), "O": (155, 168), "R": (169, 181), "E3": (182, 191),
       # EVERMORE's FIRST R, whose right leg goes on below the base line (rows 44-47 here, rows 48-54 in the tile TAIL
       # below the logo); with those rows
       "Rt": (126, 138)}
RT_ROWS = (0, 47)          # rows of the tailed R: the letter and its leg below the base line inside the logo's cells
STEMS = (12, 34, 47, 60, 92, 116, 170, 183)      # columns with a stem over the full letter height: the check of the user's ROM
# candidates: (items of the first word, start x and items of the second word); an item is (glyph, overlap with the glyph before)
LAYOUTS = {
    # 1: small T as SoE's other letters, serifs overlapping by one or two pixels
    1: {"first": [("SECRET of", 0)], "x": 89,
        "second": [("T", 0), ("E3", 1), ("R", 1), ("R", 1), ("A", 2), ("M", 2), ("O", 1), ("R", 1), ("E3", 1)]},
    # 2: a big T as the big S and E of the original (own work from SoE's small T)
    2: {"first": [("SECRET of", 0)], "x": 89,
        "second": [("bigT", 0), ("E3", 1), ("R", 1), ("R", 1), ("A", 2), ("M", 2), ("O", 1), ("R", 1), ("E3", 1)]},
    # 3: big T, "SECRET of" moved together by one pixel per letter, the room given to TERRAMORE
    3: {"first": [("S", 0), ("E", 1), ("C", 1), ("R1", 1), ("E2", 1), ("T", 1), ("of", 0)], "x": 84,
        "second": [("bigT", 0), ("E3", 0), ("R", 1), ("R", 1), ("A", 1), ("M", 1), ("O", 0), ("R", 1), ("E3", 1)]},
    # 4: as 3, the second R of TERRAMORE is EVERMORE's tailed R one pixel further right (x 118: its tail lands in the
    # cell of the tile TAIL, logo x 128-143, as in the original), and where two letters overlap the darker pixel wins
    # (the dark edge where SoE's letters touch stays; 3 kept the brighter one)
    4: {"first": [("S", 0), ("E", 1), ("C", 1), ("R1", 1), ("E2", 1), ("T", 1), ("of", 0)], "x": 84, "merge": "seam",
        "second": [("bigT", 0), ("E3", 0), ("R", 1), ("Rt", 0), ("A", 0), ("M", 1), ("O", 0), ("R", 1), ("E3", 1)]},
    # 5-7: both R of TERRA plain, the A with the tail ("At": the leg of EVERMORE's tailed R below the base line and
    # SoE's tail tile at its right leg), a gap between A and M (4: A and M overlapped by one pixel). The tail tile's
    # cell is fixed (logo x 128-143), so the A starts at x 129 at most; the room comes from the letters before it (the
    # last E ends at 191, the upper cells' edge). 5: the A two pixels into the R before it, one pixel between A and M
    5: {"first": [("S", 0), ("E", 1), ("C", 1), ("R1", 1), ("E2", 1), ("T", 1), ("of", 0)], "x": 84, "merge": "seam",
        "second": [("bigT", 0), ("E3", 0), ("R", 1), ("R", 0), ("At", 2), ("M", -1), ("O", 0), ("R", 1), ("E3", 1)]},
    # 6: TERR one pixel closer, the A one pixel into the R, one pixel between A and M
    6: {"first": [("S", 0), ("E", 1), ("C", 1), ("R1", 1), ("E2", 1), ("T", 1), ("of", 0)], "x": 84, "merge": "seam",
        "second": [("bigT", 0), ("E3", 1), ("R", 1), ("R", 0), ("At", 1), ("M", -1), ("O", 0), ("R", 1), ("E3", 1)]},
    # 7: TERR two pixels closer, the A one pixel into the R, two pixels between A and M
    7: {"first": [("S", 0), ("E", 1), ("C", 1), ("R1", 1), ("E2", 1), ("T", 1), ("of", 0)], "x": 84, "merge": "seam",
        "second": [("bigT", 0), ("E3", 1), ("R", 2), ("R", 0), ("At", 1), ("M", -2), ("O", 0), ("R", 1), ("E3", 1)]},
}
AT_DX = -1                 # the tailed R's leg below the base line, moved onto the A's right leg (measured: rows 41-42 one column left)
AT_LEG = (43, 47, 8)       # rows and first column (in the tailed R) of the leg piece the A takes
A_VARIANTS = (1, 2, 3)  # ARK_LOGO_A in src/constants.asm (layouts 1-3 keep variant 0)
# seven tiles for the version line. $374-$376 are of the dodge pool too, used by no image of Ark's nor by another pool
VERSION_IDS = (0x374, 0x375, 0x376, 0x378, 0x379, 0x37A, 0x37B)   # 16x16 sprite tile ids of the boy's pools, used by no image (reserve())
VERSION_N = len(VERSION_IDS)
VERSION_X, VERSION_Y = -56, -29                  # the seven tiles against the object at (128, 112): x 72-183, y 83-98
VERSION_CENTRE = 126 - 72                        # the text's centre in the 112 px of the tiles (screen x 126, between both texts' centres)
VERSION_TOP = 3                                  # row of the capitals' top line in the tiles (screen y 86; baseline 92)
VERSION_COLOURS = (13, 14)  # soft edge, letter: colours 13/14 of OBJ palette 5 (src/logo.asm)
TEXT_PALETTE = 0xD0BEED                          # colour 1 (soft edge) and 2 (letter) of SoE's title text palette: the base colours
# the fader shows on the title (measured: base 39CE/77BD, shown fully faded in 2D6B/5EF7: every channel x 0.8,
# rounded)
TEXT_SHOWN = (4, 5)                              # shown share of the base colour (4/5)
META = {"copyright": (0xD04066, 18), "press": (0xD040C6, 4)}     # SoE's metasprites: address, entries
FRAMES = {"copyright": 0xC95DF7, "press": 0xC95DFC}              # the script's frame opcodes ($28 lo hi)
# our own letters (OWN pixel work): rows from the capitals' top line down; o = letter colour (2), + = soft edge (1)
FONT = {
    "A": [".+o+.", ".o+o.", "+o.o+", "+o.o+", "ooooo", "o+.+o", "o+.+o"],
    "B": ["ooo+", "o+.o", "o+.o", "ooo+", "o+.o", "o+.o", "ooo+"],
    "l": ["+o", "+o", "+o", "+o", "+o", "+o", "+o"],
    "p": ["", "", "ooo+", "o+.o", "o+.o", "o+.o", "ooo+", "o+..", "o+.."],
    "h": ["o+..", "o+..", "ooo+", "o+.o", "o+.o", "o+.o", "o+.o"],
    "a": ["", "", "+oo+", "..+o", "+ooo", "o+.o", "+ooo"],
    "e": ["", "", "+oo+", "o+.o", "oooo", "o+..", "+oo+"],
    "t": [".o.", "ooo", ".o.", ".o.", ".o.", ".o+", "..o"],
    "v": ["", "", "o+.+o", "o+.+o", "+o.o+", ".o+o.", ".+o+."],
    "0": ["+oo+", "o+.o", "o+.o", "o+.o", "o+.o", "o+.o", "+oo+"],
    "1": [".+o", "+oo", ".+o", ".+o", ".+o", ".+o", "ooo"],
    "2": ["+oo+", "o+.o", "..+o", ".+o+", "+o+.", "o+..", "oooo"],
    "3": ["+oo+", "o+.o", "..+o", ".oo+", "..+o", "o+.o", "+oo+"],
    "4": ["..+o", ".+oo", "+o.o", "o+.o", "oooo", "...o", "...o"],
    "5": ["oooo", "o+..", "ooo+", "..+o", "...o", "o+.o", "+oo+"],
    "6": [".+oo", "+o+.", "o+..", "ooo+", "o+.o", "o+.o", "+oo+"],
    "7": ["oooo", "..+o", "..o+", ".+o.", ".o+.", ".o+.", ".o+."],
    "8": ["+oo+", "o+.o", "o+.o", "+oo+", "o+.o", "o+.o", "+oo+"],
    "9": ["+oo+", "o+.o", "o+.o", "+ooo", "..+o", ".+o+", "oo+."],
    ".": ["", "", "", "", "", "", "o"],
    # the letters of "-dev (XXXX)" (OWN pixel work in the same style)
    "-": ["", "", "", "+oo+", "", "", ""],
    "d": ["..+o", "..+o", "+ooo", "o+.o", "o+.o", "o+.o", "+ooo"],
    "(": [".+o", "+o+", "o+.", "o..", "o+.", "+o+", ".+o"],
    ")": ["o+.", "+o+", ".+o", "..o", ".+o", "+o+", "o+."],
    "C": ["+oo+", "o+.o", "o+..", "o+..", "o+..", "o+.o", "+oo+"],
    "D": ["ooo+", "o+.o", "o+.o", "o+.o", "o+.o", "o+.o", "ooo+"],
    "E": ["oooo", "o+..", "o+..", "ooo+", "o+..", "o+..", "oooo"],
    "F": ["oooo", "o+..", "o+..", "ooo+", "o+..", "o+..", "o+.."],
}
SPACE = 3


def version_text():
    """src/version.txt: phase and target version only (e.g. "Alpha 0.7.0")"""
    return (REPO / "src" / "version.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()


def checksum(rom):
    """SoE's header checksum (as tools/build.py fix_checksum), in place"""
    rom[0xFFDC:0xFFE0] = b"\xFF\xFF\x00\x00"
    s = sum(rom) & 0xFFFF
    rom[0xFFDC:0xFFE0] = bytes([(s ^ 0xFFFF) & 0xFF, (s ^ 0xFFFF) >> 8, s & 0xFF, s >> 8])


def put_version(rom, consts, text):
    """the version line's tiles for `text` into the ROM (bytearray, HiROM file offsets), checksum fixed"""
    img = version_image(text)
    base = consts["ARK_LOGO_VERSION"] & 0x3FFFFF
    for k in range(VERSION_N):
        rom[base + 128 * k:base + 128 * (k + 1)] = raw16(img, k)
    checksum(rom)


def dev_id(rom, consts):
    """the four hex characters of an internal build: the first four of the SHA-256 of the finished ROM with an
    empty version line (all its tiles transparent, checksum fixed). Without a circle (the id is not in what it is made from), the same
    for the same content (also in the user's builder), and unlike a commit id it also tells two builds of an uncommitted tree apart."""
    import hashlib
    blank = bytearray(rom)
    put_version(blank, consts, "")
    return hashlib.sha256(bytes(blank)).hexdigest()[:4].upper()


def line_text(version, release, ident=None):
    """the text of the version line: the release ("Alpha 0.7.0") or an internal build ("Alpha 0.7.0-dev (6F89)")"""
    return version if release else f"{version}-dev ({ident})"


def text_in_rom(rom, consts):
    """the version line a ROM shows ((text, release) or (None, None)): its tiles compared with the release text of src/version.txt
    and with the internal build's text of this ROM's own id"""
    base = consts["ARK_LOGO_VERSION"] & 0x3FFFFF
    have = bytes(rom[base:base + 128 * VERSION_N])
    v = version_text()
    for release, text in ((True, line_text(v, True)), (False, line_text(v, False, dev_id(rom, consts)))):
        img = version_image(text)
        if have == b"".join(raw16(img, k) for k in range(VERSION_N)):
            return text, release
    return None, None


def reserve(pools):
    """the pools without VERSION_IDS (the converter must not give them to Ark's images)"""
    return {k: (list(v[0]), [i for i in v[1] if i not in VERSION_IDS]) for k, v in pools.items()}


# --- the logo ------------------------------------------------------------------------------------------------------------------------
def bg_tile(rom, i):
    o = ST.PTR + 3 * i
    return ST.decomp(rom, (rom[o] | rom[o + 1] << 8 | rom[o + 2] << 16) & 0x3FFFFF)


def logo_image(rom):
    """SoE's logo as 48 rows of 208 colour indices (None where the logo has no cell)"""
    img = [[None] * W for _ in range(H)]
    for cy, row in enumerate(LOGO):
        for cx, i in enumerate(row):
            px = ST.to_px(bg_tile(rom, i))
            for y in range(16):
                img[cy * 16 + y][cx * 16:cx * 16 + 16] = px[y]
    ink = [sum(1 for y in range(H) if img[y][x] not in (BG, None)) for x in range(W)]
    if any(ink[x] < 35 for x in STEMS) or ink[69] or ink[89]:
        raise SystemExit("soe_logo: the logo of this ROM is not SoE (USA)'s (the letters' stems are not where they were measured)")
    return img


def largest_part(g):
    """the largest 8-connected part of a glyph {(x, y): colour}"""
    left, parts = set(g), []
    while left:
        stack, part = [left.pop()], set()
        while stack:
            p = stack.pop()
            part.add(p)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (p[0] + dx, p[1] + dy)
                    if q in left:
                        left.discard(q)
                        stack.append(q)
        parts.append(part)
    keep = max(parts, key=len)
    return {p: g[p] for p in keep}


def a_letter(v, w, variant):
    """An A made from SoE's V (OWN work). v: the V {(x, y): colour}, rows 5-43, width w. Variants:
      0  the V turned upside down only
      1  the V turned by 180 degrees: the thick stroke is the right leg, as in a serif A
      2  both legs thick: the V's thick stroke upside down and its mirror image
      3  the shape of variant 0, shading set right
    1 to 3: the bottom row dark as the other letters' (index 3), the point's top row of medium tone (9) as their top
    serifs, and a cross bar of their own between the legs."""
    top, bot = 5, 43
    if variant == 1:
        g = {(w - 1 - x, top + bot - y): c for (x, y), c in v.items()}
    elif variant == 2:
        flip = {(x, top + bot - y): c for (x, y), c in v.items()}
        half = (w - 1) // 2
        g = {(x, y): c for (x, y), c in flip.items() if x <= half}
        g.update({(w - 1 - x, y): c for (x, y), c in flip.items() if x < half})
    else:
        g = {(x, top + bot - y): c for (x, y), c in v.items()}
    # SoE's V box (columns 104-114) holds two pixels of the logo that are not the V (column 113, rows 42-43, colours 7
    # and 9, not connected to it); turned by 180 degrees they stood alone above the A's point (logo x 132, rows 5-6).
    # Only the V's largest 8-connected part is kept.
    g = largest_part(g)
    for (x, y) in list(g):
        if y == bot:
            g[(x, y)] = 3                          # the shadow row under the feet
    first = min(y for _, y in g)
    for (x, y) in list(g):
        if y == first:
            g[(x, y)] = 9                          # the point's top edge
    for y, c in ((29, 15), (30, 15), (31, 12)):    # the cross bar
        xs = sorted(x for (x, yy) in g if yy == y)
        for x in range(xs[0], xs[-1] + 1):
            g.setdefault((x, y), c)
    return g


def cut(img, name, a_variant=0):
    """a letter as {(x, y): colour} with x from 0, from SoE's logo or made from it"""
    def box(a, b, rows=ROWS):
        return {(x - a, y): img[y][x] for y in range(rows[0], rows[1] + 1) for x in range(a, b + 1) if img[y][x] not in (BG, None)}
    if name == "SECRET of":
        return box(*BOX[name]), BOX[name][1] - BOX[name][0] + 1
    if name == "Rt":
        # the leg below the base line reaches one column further right (x 139, row 47) than the letter, where above the base line
        # the M begins
        a, b = BOX[name]
        g = box(a, b, rows=RT_ROWS)
        g.update({(b + 1 - a, y): c for (_x, y), c in box(b + 1, b + 1, rows=(ROWS[1] + 1, RT_ROWS[1])).items()})
        return g, b - a + 1
    if name == "At":
        # the A whose right leg runs on into the tail (tile recipe: the leg of EVERMORE's tailed R below the base
        # line, rows AT_LEG, moved by AT_DX; the rows below the logo come from the tile TAIL, tail_shift)
        a, b = BOX["V"]
        g = a_letter(box(a, b), b - a + 1, a_variant or 1)
        r0, r1, c0 = AT_LEG
        ra, rb = BOX["Rt"]
        leg = {(x, y): c for (x, y), c in box(ra, rb + 1, rows=(r0, r1)).items() if x >= c0}
        for (x, y), c in leg.items():
            g[(x + AT_DX, y)] = c
        return g, b - a + 1
    if name == "A" and a_variant:
        a, b = BOX["V"]
        return a_letter(box(a, b), b - a + 1, a_variant), b - a + 1
    if name == "A":
        # OWN: SoE's V upside down (rows 5-43 mirrored), with a bar of our own between the legs
        a, b = BOX["V"]
        v = box(a, b)
        top, bot = 5, 43
        g = {(x, top + bot - y): c for (x, y), c in v.items()}
        for y, c in ((29, 15), (30, 15), (31, 12)):
            xs = sorted(x for (x, yy) in g if yy == y)
            for x in range(xs[0], xs[-1] + 1):
                g.setdefault((x, y), c)
        return g, b - a + 1
    if name == "bigT":
        # OWN: SoE's small T five rows higher (the height of the big S and E), the stem made longer with its own rows
        a, b = BOX["T"]
        t = box(a, b)
        g = {}
        for (x, y), c in t.items():
            if y <= 33:
                g[(x, y - 5)] = c                # bar and upper stem move up
            if 29 <= y <= 33:
                g[(x, y)] = c                    # the stem's rows once more
            if y >= 34:
                g[(x, y)] = c                    # lower stem and foot stay
        return g, b - a + 1
    a, b = BOX[name]
    return box(a, b), b - a + 1


PLACES = {}                # glyph name -> x of its last placement by compose_logo (the tail tile follows the tailed R)
PLACED = []  # (glyph name, x, width) of every placement of compose_logo's last call, in order


def compose_logo(rom, layout, a_variant=0):
    """(SoE's logo, the new logo): rows of colour indices. a_variant: the A of a_letter (0: A)"""
    old = logo_image(rom)
    lay = LAYOUTS[layout]
    new = [[(BG if c is not None else None) for c in row] for row in old]
    seam = lay.get("merge") == "seam"
    PLACES.clear()
    PLACED.clear()

    def put(items, x):
        for name, overlap in items:
            g, w = cut(old, name, a_variant)
            x -= overlap
            PLACES[name] = x
            PLACED.append((name, x, w))
            for (gx, gy), c in g.items():
                if not 0 <= x + gx < W or new[gy][x + gx] is None:
                    raise SystemExit(f"soe_logo: layout {layout}: {name} leaves the logo's cells at x {x + gx}, y {gy}")
                cur = new[gy][x + gx]
                if cur == BG or (c < cur if seam else c > cur):
                    new[gy][x + gx] = c
            x += w
        return x
    end = put(lay["first"], 0)
    if end > lay["x"] + 1:
        raise SystemExit(f"soe_logo: layout {layout}: the first word ends at {end}, the second starts at {lay['x']}")
    put(lay["second"], lay["x"])
    return old, new


def logo_tiles(new):
    """[(global tile id, 129 bytes)]: the new logo's cells uncompressed"""
    out = []
    for cy, row in enumerate(LOGO):
        for cx, i in enumerate(row):
            t = [new[cy * 16 + y][cx * 16:cx * 16 + 16] for y in range(16)]
            out.append((i, bytes([0x3F]) + ST.to_tile(t)))
    return out


TAIL_CELL_X = 128          # logo x of the tile TAIL's cell (BG1 cell 10/5; the logo's cells begin at cell 2)


def tail_tile(rom, shift=None):
    """the tile below the logo. shift None: without the R's tail (its background pixels stay, the letter's pixels become background).
    shift n: SoE's tail moved by n pixels within the tile (the tailed R stands n pixels from where it stood
    in EVERMORE); a tail pixel that would leave the tile stops the build"""
    px = ST.to_px(bg_tile(rom, TAIL))
    if not any(c > BG for r in px[:7] for c in r) or any(c for r in px[7:] for c in r):
        raise SystemExit("soe_logo: tile $16F2 of this ROM is not the tail of SoE (USA)'s logo")
    out = [[BG if c else 0 for c in r] for r in px]
    if shift is not None:
        for y, row in enumerate(px):
            for x, c in enumerate(row):
                if c > BG:
                    if not 0 <= x + shift < 16:
                        raise SystemExit(f"soe_logo: the tail moved by {shift} leaves the tile below the logo")
                    out[y][x + shift] = c
    return bytes([0x3F]) + ST.to_tile(out)


def tail_shift(layout):
    """the tail's shift for compose_logo's last call: None if the layout has no tailed R"""
    names = [n for n, _ in LAYOUTS[layout]["second"]]
    if "At" in names:  # the tail at the A (its leg piece is the tailed R's, moved by AT_DX)
        return PLACES["At"] + AT_DX - BOX["Rt"][0]
    if "Rt" not in names:
        return None
    return PLACES["Rt"] - BOX["Rt"][0]


# --- the version line ---------------------------------------------------------------------------------------------------------------
def version_colours(rom):
    """4 bytes: the version line's soft edge and letter colours (BGR555 words), SoE's title text colours 1 and 2 as the title shows
    them (TEXT_SHOWN of each channel, rounded)"""
    o = TEXT_PALETTE & 0x3FFFFF
    out = b""
    for k in range(2):
        c = rom[o + 2 * k] | rom[o + 2 * k + 1] << 8
        ch = [(c >> s) & 31 for s in (0, 5, 10)]
        n, d = TEXT_SHOWN
        v = sum(((x * n * 2 + d) // (2 * d)) << s for x, s in zip(ch, (0, 5, 10)))
        out += bytes([v & 0xFF, v >> 8])
    return out


def version_image(text):
    """16 rows of 16 * VERSION_N colour indices (0 transparent, VERSION_COLOURS[0] soft edge, VERSION_COLOURS[1] letter)"""
    cols = []
    for k, ch in enumerate(text):
        if ch == " ":
            cols += [None] * SPACE
            continue
        if ch not in FONT:
            raise SystemExit(f"soe_logo: no letter {ch!r} for the version text {text!r} (tools/soe_logo.py FONT)")
        g = FONT[ch]
        w = max(len(r) for r in g)
        if cols and cols[-1] is not None:
            cols.append({})                       # one empty column between two letters
        for x in range(w):
            cols.append({y: {"o": VERSION_COLOURS[1], "+": VERSION_COLOURS[0]}[r[x]] for y, r in enumerate(g) if x < len(r) and r[x] in "o+"})
    cols = [c or {} for c in cols]
    if len(cols) > 16 * VERSION_N - 4:
        raise SystemExit(f"soe_logo: the version text {text!r} is {len(cols)} px wide ({16 * VERSION_N - 4} at most)")
    x0 = VERSION_CENTRE - len(cols) // 2
    img = [[0] * (16 * VERSION_N) for _ in range(16)]
    for x, c in enumerate(cols):
        for y, v in c.items():
            img[VERSION_TOP + y][x0 + x] = v
    return img


def raw16(img, k):
    """128 bytes of a 16x16 sprite tile in SoE's raw format: the 8x8 tiles top left, top right, bottom left, bottom right"""
    t = [row[16 * k:16 * k + 16] for row in img]
    return ST.to_tile(t)


def metasprite(rom, which):
    """SoE's metasprite with the VERSION_N tiles of the version line: head (count, offset 6, box x, y, w, h), entries flags dx dy id16"""
    cpu, n = META[which]
    o = cpu & 0x3FFFFF
    head, ents = rom[o:o + 6], rom[o + 6:o + 6 + 5 * n]
    if head[0] != n or head[1] != 6 or any(ents[5 * k] != 0x11 for k in range(n)):
        raise SystemExit(f"soe_logo: the metasprite at ${cpu:06X} is not SoE (USA)'s")
    x0, y0 = head[2] - 256 * (head[2] > 127), head[3] - 256 * (head[3] > 127)
    x1, y1 = x0 + head[4], y0 + head[5]
    nx0, ny0 = min(x0, VERSION_X), min(y0, VERSION_Y)
    nx1, ny1 = max(x1, VERSION_X + 16 * VERSION_N), max(y1, VERSION_Y + 16)
    extra = b"".join(bytes([0x11, (VERSION_X + 16 * k) & 0xFF, VERSION_Y & 0xFF, i & 0xFF, i >> 8]) for k, i in enumerate(VERSION_IDS))
    return bytes([n + VERSION_N, 6, nx0 & 0xFF, ny0 & 0xFF, nx1 - nx0, ny1 - ny0]) + ents + extra


def builder_data(rom, consts, text=None):
    """[(cpu address, bytes)]: the logo's tiles, the version tiles and the two metasprites (src/logo.asm sets the pointers)"""
    out = []
    layout = consts["ARK_LOGO_LAYOUT"]
    _, new = compose_logo(rom, layout, consts.get("ARK_LOGO_A", 0))
    for k, (_i, data) in enumerate(logo_tiles(new)):
        out.append((consts["ARK_LOGO"] + 129 * k, data))
    out.append((consts["ARK_LOGO"] + 129 * 37, tail_tile(rom, tail_shift(layout))))
    img = version_image(version_text() if text is None else text)  # build.py passes "" for an internal build
    for k in range(VERSION_N):
        out.append((consts["ARK_LOGO_VERSION"] + 128 * k, raw16(img, k)))
    at = consts["ARK_TITLE_META"]
    for which in ("copyright", "press"):
        m = metasprite(rom, which)
        out.append((at, m))
        at += len(m)
    if at > consts.get("ARK_LOGO_VERSION_COLOURS", consts["ARK_TITLE_META"] + consts["ARK_TITLE_META_SIZE"]):
        raise SystemExit("soe_logo: the two metasprites do not fit ARK_TITLE_META")
    if "ARK_LOGO_VERSION_COLOURS" in consts:  # read by src/logo.asm ark_title_version_colours
        out.append((consts["ARK_LOGO_VERSION_COLOURS"], version_colours(rom)))
    return out


def asm_lines(rom, consts):
    """the pointers for the assembler (developer build only): 37 BG tile pointers, the sprite tile entries, 2 script
    frames"""
    lines = ["; generated by tools/build.py from tools/soe_logo.py: title logo and version line", ""]
    k = 0
    for row in LOGO:
        for i in row:
            lines.append(f"org $EE0000+(3*${i:04X}) : dl ARK_LOGO+(129*{k})")
            k += 1
    lines.append(f"org $EE0000+(3*${TAIL:04X}) : dl ARK_LOGO+(129*37)       ; the tile below the logo, without the old R's tail")
    for k, i in enumerate(VERSION_IDS):
        lines.append(f"org $EC0000+(3*${i:04X}) : dw (ARK_LOGO_VERSION+(128*{k}))&$FFFF : db ((ARK_LOGO_VERSION+(128*{k}))>>16)-$D9")
    at = consts["ARK_TITLE_META"]
    for which in ("copyright", "press"):
        cpu = FRAMES[which]
        o = cpu & 0x3FFFFF
        old = META[which][0]
        if rom[o:o + 3] != bytes([0x28, old & 0xFF, old >> 8 & 0xFF]):
            raise SystemExit(f"soe_logo: the script frame at ${cpu:06X} is not SoE (USA)'s")
        lines.append(f"org ${cpu:06X} : db ARK_FRAME_OPCODE : dw ${at & 0xFFFF:04X}      ; {which}: the metasprite with the version line")
        at += 6 + 5 * (META[which][1] + VERSION_N)
    return lines


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    rom_ = (REPO / "roms" / "soe_u.sfc").read_bytes()
    lay_ = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    old_, new_ = compose_logo(rom_, lay_)
    for y_ in range(H):
        print("".join(" " if c is None else "." if c == BG else "#" for c in new_[y_]))
    for r_ in version_image(version_text()):
        print("".join(".+o"[c] for c in r_))
    print(version_text())
