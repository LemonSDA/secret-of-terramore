"""Ark's palette in SoE's areas that have a boy palette of their own (builder rule, no pixels in the patch).

SoE's weapon equip routine ($8F:8246-$8F:8255) sets the player's palette pointer $0A2F to the weapon's palette (record
+$04, for Ark the weapon palettes of src/spearcolor.asm) unless the area value $23CD is not zero: then $0A2F = $23CD +
$A7CB, an own boy palette of the area in bank $D0. Measured over all maps $00-$7F: $23CD = $60 in the maps $44, $45,
$47, $49, $5F (Wall Face's corridors and arena, palette $D0:A82B, dark) and $A0 in map $48 ($D0:A86B).

Rule: per colour channel a linear map, fitted (least squares over colours 1-14) from the boy's palette ($D0:AD6B, the
one SoE loads for him with the spear) to the area's boy palette, applied to Ark's base palette (colours 1-15); the
builder writes the result over the area's boy palette. The dog's area palettes ($23CD + $A7EB) stay SoE's. Two models,
per area the one with the smaller residual over the boy's colours 1-14:
  channel    out_c = a_c * in_c + b_c                 ($60: residual 254 against 485 for luminance)
  luminance  out_c = a_c * L + b_c, L = 0.299 R + 0.587 G + 0.114 B of the input colour ($A0, map $48: residual 382
  against 842; SoE turns the boy there into a pale pink-grey by brightness, dark colours stay dark)
"""
BOY = 0xD0AD6B
AREAS = {0x60: 0xD0A82B, 0xA0: 0xD0A86B}


def _f(cpu):
    return cpu - 0xC00000


def _pal(rom, cpu):
    o = _f(cpu)
    return [rom[o + 2 * i] | rom[o + 2 * i + 1] << 8 for i in range(16)]


def _rgb(c):
    return [c & 31, (c >> 5) & 31, (c >> 10) & 31]


def _lum(c):
    r, g, b = _rgb(c)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _lsq(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs) or 1
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    b = my - a * mx
    return a, b, sum((a * x + b - y) ** 2 for x, y in zip(xs, ys))


def fit(soe, area_cpu):
    """(model, [(a, b)] per channel R, G, B, residual) with the model of the smaller residual."""
    boy, var = _pal(soe, BOY), _pal(soe, area_cpu)
    best = None
    for model in ("channel", "luminance"):
        co, res = [], 0.0
        for ch in range(3):
            xs = [_rgb(boy[i])[ch] if model == "channel" else _lum(boy[i]) for i in range(1, 15)]
            a, b, r = _lsq(xs, [_rgb(var[i])[ch] for i in range(1, 15)])
            co.append((a, b))
            res += r
        if best is None or res < best[2]:
            best = (model, co, res)
    return best


def apply(fitted, c):
    model, co = fitted[0], fitted[1]
    xs = _rgb(c) if model == "channel" else [_lum(c)] * 3
    v = [max(0, min(31, round(a * x + b))) for (a, b), x in zip(co, xs)]
    return v[0] | v[1] << 5 | v[2] << 10


# Ark always shows his normal colours. The patch no longer loads the area palettes for the player (src/spearcolor.asm,
# ARK_AREA_PAL_NORMAL); the builder still overwrites the two area boy palettes with Ark's normal colours 1-15, so that
# no path (e.g. SoE's script command $8C:E8A0 with $23CB) can ever put the boy's colours on Ark. The fitted rule above
# (fit, apply: 10/11) is kept for reference only.
FITTED = False


def derive(soe, ark_palette):
    """[(cpu address, 30 bytes)]: Ark's palette (colours 1-15, 30 bytes) for every area palette."""
    cols = [ark_palette[2 * i] | ark_palette[2 * i + 1] << 8 for i in range(15)]
    out = []
    for _, cpu in sorted(AREAS.items()):
        if FITTED:
            co = fit(soe, cpu)
            out.append((cpu + 2, b"".join(apply(co, c).to_bytes(2, "little") for c in cols)))
        else:
            out.append((cpu + 2, b"".join(c.to_bytes(2, "little") for c in cols)))
    return out
