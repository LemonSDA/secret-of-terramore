"""The film title on the cinema's marquee (map $32, "Bijou") becomes "THE BOX ARK SHOULDN'T OPEN" instead of "THE LOST
ADVENTURES OF VEXX". Builder rule: no SoE or Terranigma pixels in the patch.

The title is BG2 graphics, row 3 of 16x16 tiles, columns 7-10 (VRAM tiles $046, $048, $026, $028, palette 1), not a
text. They come from SoE's 16x16 BG tiles, global ids $FF3, $FF4, $FF0, $FF1: pointer table $EE:0000, 3 bytes per id =
SNES address (word + bank, read at $8C:C898). Each tile is one compressed block (the data block starts at the block
address + (control byte & $7F)): 128 bytes, 8x8 tiles top left, top right, bottom left, bottom right, 4 bit per pixel.
The title: a 3x5 font in colour 2 on colour $B, line 1 in pixel rows 4-8, line 2 in rows 10-14, letters 1-3 px wide
with 1 px between.

Rule (from the user's SoE ROM): decompress the four tiles, cut the letters at the empty columns of each line, set the
new lines centred with SoE's letters T H E O X A R S U L D N plus own letters B, K, P and the apostrophe (OWN, new
pixel work in SoE's style), and store the four tiles uncompressed (control byte $3F = 64 words) in ARK_TITLE. Every
map that shows these tiles shows the new title.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PTR = 0x2E0000            # file offset of $EE:0000
IDS = (0xFF3, 0xFF4, 0xFF0, 0xFF1)   # left to right on the marquee
LINES = ((4, "THE LOST", "THE BOX ARK"), (10, "ADVENTURES OF VEXX", "SHOULDN'T OPEN"))
BG = 0xB
SPACE = 3                 # px between words (SoE: 2-3 empty columns)
OWN = {"B": ["22B", "2B2", "22B", "2B2", "22B"],
       "K": ["2B2", "2B2", "22B", "2B2", "2B2"],
       "P": ["22B", "2B2", "22B", "2BB", "2BB"],
       "'": ["2", "2", "B", "B", "B"]}


def ptr(rom, i):
    o = PTR + 3 * i
    a = rom[o] | rom[o + 1] << 8 | rom[o + 2] << 16
    return a & 0x3FFFFF


def decomp(rom, a):
    """one 16x16 BG tile (128 bytes)"""
    ctl = rom[a]
    if not ctl & 0x80:
        words = [rom[a + 1 + 2 * k:a + 3 + 2 * k] for k in range((ctl & 0x7F) + 1)]
        while len(words) < 64:
            words.append(words[-1])
        return b"".join(words[:64])
    cmd, dp, nib, prev, out = a + 1, [a + (ctl & 0x7F)], [0], [0, 0], bytearray()

    def rn():
        b = rom[cmd + nib[0] // 2]
        v = (b >> 4) if nib[0] % 2 == 0 else (b & 15)
        nib[0] += 1
        return v

    def rb():
        v = rom[dp[0]]
        dp[0] += 1
        return v
    while len(out) < 128:
        g = rb()
        for bit in range(7, -1, -1):
            if len(out) >= 128:
                break
            if not g >> bit & 1:
                prev = [rb(), rb()]
                out += bytes(prev)
                continue
            t = rn()
            if t in (9, 10, 11, 12):
                for _ in range(t - 8 if t < 12 else 4 + rn()):
                    out += bytes(prev)
                continue
            w = {0: lambda: [0, 0], 1: lambda: [0xFF, 0], 2: lambda: [0, 0xFF], 3: lambda: [0xFF, 0xFF],
                 4: lambda: [rb(), 0], 5: lambda: [rb(), 0xFF], 6: lambda: [0, rb()], 7: lambda: [0xFF, rb()],
                 13: lambda: [prev[0], rb()], 14: lambda: [rb(), prev[1]]}.get(t)
            if w:
                w = w()
            elif t == 8:
                # one byte, written twice. The four marquee tiles do not use this type, the 37 tiles of the title logo
                # do
                x = rb()
                w = [x, x]
            else:
                x = rb()
                w = [x, x ^ 0xFF]
            prev = w
            out += bytes(w)
    return bytes(out[:128])


def to_px(d):
    img = [[0] * 16 for _ in range(16)]
    for q in range(4):
        t, ox, oy = d[q * 32:q * 32 + 32], (q & 1) * 8, (q >> 1) * 8
        for y in range(8):
            b0, b1, b2, b3 = t[2 * y], t[2 * y + 1], t[16 + 2 * y], t[17 + 2 * y]
            for x in range(8):
                s = 7 - x
                img[oy + y][ox + x] = (b0 >> s & 1) | (b1 >> s & 1) << 1 | (b2 >> s & 1) << 2 | (b3 >> s & 1) << 3
    return img


def to_tile(img):
    out = bytearray()
    for q in range(4):
        ox, oy = (q & 1) * 8, (q >> 1) * 8
        lo, hi = bytearray(), bytearray()
        for y in range(8):
            p = [0, 0, 0, 0]
            for x in range(8):
                v = img[oy + y][ox + x]
                for k in range(4):
                    p[k] |= (v >> k & 1) << (7 - x)
            lo += bytes([p[0], p[1]])
            hi += bytes([p[2], p[3]])
        out += lo + hi
    return bytes(out)


def strip(rom):
    s = [[0] * 64 for _ in range(16)]
    for k, i in enumerate(IDS):
        t = to_px(decomp(rom, ptr(rom, i)))
        for y in range(16):
            s[y][16 * k:16 * k + 16] = t[y]
    return s


def segments(s, y0):
    cols = [any(s[y0 + r][x] != BG for r in range(5)) for x in range(64)]
    segs, x = [], 0
    while x < 64:
        if cols[x]:
            a = x
            while x < 64 and cols[x]:
                x += 1
            segs.append((a, x))
        else:
            x += 1
    return segs


def glyphs(s):
    g = {}
    for y0, old, _ in LINES:
        letters = old.replace(" ", "")
        segs = segments(s, y0)
        if len(segs) != len(letters):
            raise ValueError(f"title line {y0}: {len(segs)} letters cut, {len(letters)} expected (not SoE (USA)?)")
        for ch, (a, b) in zip(letters, segs):
            g.setdefault(ch, [s[y0 + r][a:b] for r in range(5)])
    for ch, rows in OWN.items():
        g[ch] = [[int(c, 16) for c in r] for r in rows]
    return g


def compose(rom):
    s = strip(rom)
    g = glyphs(s)
    new = [row[:] for row in s]
    for y0, _, text in LINES:
        cols = []
        for k, ch in enumerate(text):
            if ch == " ":
                cols += [[BG] * 5] * (SPACE - 1)
                continue
            if cols and text[k - 1] != " ":
                cols.append([BG] * 5)
            cols += [[g[ch][r][x] for r in range(5)] for x in range(len(g[ch][0]))]
        if len(cols) > 64:
            raise ValueError(f"title line too wide: {text!r} {len(cols)} px")
        x0 = (64 - len(cols)) // 2
        for r in range(5):
            new[y0 + r] = [BG] * 64
            for i, c in enumerate(cols):
                new[y0 + r][x0 + i] = c[r]
    return s, new


def builder_data(rom, base):
    """(cpu address, bytes) of the four tiles, uncompressed ($3F + 128 bytes each), from ARK_TITLE on"""
    _, new = compose(rom)
    out = []
    for k in range(4):
        t = [row[16 * k:16 * k + 16] for row in new]
        out.append((base + 129 * k, bytes([0x3F]) + to_tile(t)))
    return out


if __name__ == "__main__":
    REPO = Path(__file__).resolve().parent.parent
    rom = (REPO / "roms" / "soe_u.sfc").read_bytes()
    old, new = compose(rom)
    for img in (old, new):
        for y in range(16):
            print("".join("0123456789ABCDEF"[v] for v in img[y]))
        print()
    # round trip of the tile encoding
    assert all(to_tile(to_px(decomp(rom, ptr(rom, i)))) == decomp(rom, ptr(rom, i)) for i in IDS)
    print("ok")
