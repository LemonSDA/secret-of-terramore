"""A spear colour per SoE weapon.

Terranigma (J) gives every weapon one of 8 spear palettes (6 colours = OBJ palette 1 colours 2-7, table at the file
offset "spear_palettes" of tools/tn_versions.json, 12 bytes each). Measured per weapon: TN_WEAPON_PALETTE.

SoE draws Ark with one OBJ palette (6). The converter (tools/ark_convert.py) frees colour 10 (Ark's body pixels of
colour 10 use colour 2, the nearest colour) and puts the spear's middle tones (Terranigma's palette-1 colours 3, 4, 5)
on colour 10. Every SoE weapon gets its own palette in ARK_WPAL (builder region ark_weapon_palettes): Ark's palette
with colour 10 = the weapon's colour SOE_COLOUR (soe_colour): 13 strong colours, Terranigma's 8 spear colours at full
brightness plus 5 of our own; the spear tiles use the bright tones (SPEAR_MID, SPEAR_GLINT). The weapon records'
palette pointers (+$04) point there.
"""
SPEAR_SLOT = 10   # Ark palette index that shows the spear colour (freed: body colour 10 -> 2)
BODY_MERGE = (10, 2)
# Terranigma palette-1 indices drawn with SPEAR_SLOT: the bright tones 4-6 (was 3-5: the bright tone 6 was Ark's
# lilac, the spear looked dull)
SPEAR_MID = (4, 5, 6)
# Terranigma's lightest tone 7 (nearly white, its glint) -> Ark's white 15 (Terranigma's palette-0 numbering; was the
# lilac 14)
SPEAR_GLINT = (7, 15)
SPEAR_TONE = 5  # the tone of TN_WEAPON_PALETTE used by weapon_colour (the Terranigma model)

# Terranigma weapon id -> spear palette index (0-7), measured (all 25 weapons)
TN_WEAPON_PALETTE = {0x80: 0, 0x81: 3, 0x82: 0, 0x83: 5, 0x84: 2, 0x85: 3, 0x86: 3, 0x88: 3, 0x89: 6, 0x8B: 5,
                     0x8C: 1, 0x8D: 4, 0x8E: 7, 0x8F: 6, 0x90: 5, 0x91: 0, 0x92: 7, 0x93: 1, 0x94: 6, 0x95: 0,
                     0x96: 4, 0x9C: 1, 0x9D: 3, 0x9E: 3, 0x9F: 2}
TN_NAMES = {0x80: "Hex Rod", 0x81: "CrySpear", 0x82: "Ra Spear", 0x83: "RocSpear", 0x84: "Sticker", 0x85: "Neo Fang",
            0x86: "Icepick", 0x88: "BrnzPike", 0x89: "LightRod", 0x8B: "SlvrPike", 0x8C: "FirePike", 0x8D: "Trident",
            0x8E: "SoulWand", 0x8F: "ThunPike", 0x90: "SeaSpear", 0x91: "GeoStaff", 0x92: "DrgnPike",
            0x93: "3PartRod", 0x94: "LghtPike", 0x95: "Fauchard", 0x96: "X-Spear", 0x9C: "HeroPike",
            0x9D: "EnbuPike", 0x9E: "AlphaRod", 0x9F: "BlockRod"}
# SoE weapon id -> (SoE name, Terranigma weapon id). Proposal: within each SoE class the four weapons get four
# different colours; theme and order of the game where possible (Bronze Axe breaks rocks like the RocSpear, Bronze
# Spear = BrnzPike, the strongest spear = HeroPike, the bazooka's Thunder Ball = ThunPike).
SOE_TO_TN = {0x02: ("Bone Crusher", 0x80), 0x04: ("Gladiator Sword", 0x8C), 0x06: ("Crusader Sword", 0x89),
             0x08: ("Neutron Blade", 0x9E), 0x0A: ("Spider Claw", 0x84), 0x0C: ("Bronze Axe", 0x83),
             0x0E: ("Knight Basher", 0x8D), 0x10: ("Atom Smasher", 0x91), 0x12: ("Horn Spear", 0x82),
             0x14: ("Bronze Spear", 0x88), 0x16: ("Lance", 0x92), 0x18: ("Laser Lance", 0x9C),
             0x1A: ("Bazooka", 0x8F)}
WEAPON_RECORDS = 0xC43874   # SoE: word table weapon id -> record in bank $C4; record +$04 = palette pointer (bank $90)

# Colour SPEAR_SLOT per SoE weapon. ("tn", spear palette, tone): the tone (5 or 6, the bright ones) of one of
# Terranigma's 8 spear palettes, read from the user's ROM by the builder; ("own", (r, g, b)): our own value (no
# Terranigma data). Chosen so that the smallest CIELAB distance between any two of the 13 colours and to Ark's lilac
# is as large as possible; every weapon class gets four different colours.
SOE_COLOUR = {0x02: ("tn", 0, 5),          # Bone Crusher: gold (Hex Rod)
              0x04: ("tn", 1, 6),          # Gladiator Sword: orange red (FirePike)
              0x06: ("tn", 6, 6),          # Crusader Sword: yellow (LightRod)
              0x08: ("tn", 3, 6),          # Neutron Blade: cyan (AlphaRod)
              0x0A: ("tn", 2, 5),          # Spider Claw: green (Sticker)
              0x0C: ("tn", 5, 6),          # Bronze Axe: silver (RocSpear)
              0x0E: ("tn", 4, 6),          # Knight Basher: magenta (Trident)
              0x10: ("own", (156, 66, 255)),   # Atom Smasher: violet
              0x12: ("own", (173, 255, 0)),    # Horn Spear: lime
              0x14: ("own", (66, 165, 255)),   # Bronze Spear: sky blue (Terranigma's BrnzPike is blue)
              0x16: ("tn", 7, 5),          # Lance: olive (DrgnPike)
              0x18: ("own", (255, 41, 140)),   # Laser Lance: pink
              0x1A: ("own", (140, 255, 200))}  # Bazooka: mint
COLOUR_NAMES = {0x02: "gold", 0x04: "orange red", 0x06: "yellow", 0x08: "cyan", 0x0A: "green", 0x0C: "silver",
                0x0E: "magenta", 0x10: "violet", 0x12: "lime", 0x14: "sky blue", 0x16: "olive", 0x18: "pink",
                0x1A: "mint"}


def bgr555(rgb):
    r, g, b = rgb
    return (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)


def rgb888(c):
    e = lambda v: (v << 3) | (v >> 2)  # noqa: E731
    return e(c & 31), e((c >> 5) & 31), e((c >> 10) & 31)


def soe_colour(blob, wid):
    """BGR555 colour SPEAR_SLOT of a SoE weapon."""
    src = SOE_COLOUR[wid]
    if src[0] == "own":
        return bgr555(src[1])
    return spear_palettes(blob)[src[1]][src[2] - 2]


def spear_palettes(blob):
    """8 spear palettes (6 BGR555 words each) from the extracted bytes."""
    return [[blob[12 * k + 2 * i] | (blob[12 * k + 2 * i + 1] << 8) for i in range(6)] for k in range(len(blob) // 12)]


def weapon_colour(blob, tn_id):
    """Colour SPEAR_TONE of the Terranigma model's spear palette (an earlier scheme, replaced by soe_colour)."""
    return spear_palettes(blob)[TN_WEAPON_PALETTE[tn_id]][SPEAR_TONE - 2]


def weapon_palettes(ark_palette, blob):
    """{soe weapon id: 32 bytes} - colour 0 (unused by the loader) 0, colours 1-15 = Ark's palette (ark_palette:
    the 30 bytes the builder writes for colours 1-15) with colour SPEAR_SLOT replaced."""
    out = {}
    for wid in SOE_TO_TN:
        pal = bytearray(b"\x00\x00" + ark_palette)
        c = soe_colour(blob, wid)  # (was weapon_colour of the Terranigma model)
        pal[2 * SPEAR_SLOT:2 * SPEAR_SLOT + 2] = bytes([c & 0xFF, c >> 8])
        out[wid] = bytes(pal)
    return out


def slot(wid):
    """Palette slot in ARK_WPAL (32 bytes each) of a SoE weapon id."""
    return wid // 2
