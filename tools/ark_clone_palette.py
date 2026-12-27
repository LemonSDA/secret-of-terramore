"""the palette of Ark's clone.

SoE: the Shape Lifters take the boy's form as the NPC record $8E:C73C, drawn with its palette pointer $B7EB (bank $D0, the map's
Shape Lifter / spider palette): the boy's colour indices in those colours are SoE's clone colouring. Ark's images use other
colour indices, so with the same palette the clone came out grey-blue with lavender hair.
Builder rule (as tools/ark_area_palettes.py, no pixels and no Terranigma data in the patch): per colour channel a linear map
fitted (least squares over colours 1-14, channel or luminance model, the smaller residual) from the boy's palette ($D0:AD6B,
with the spear) to the clone palette ($D0:B7EB), applied to Ark's base palette (colours 1-15). The result goes to
ARK_CLONE_PAL (slot 15 of ARK_WPAL), the record points there (src/clone.asm). Measured fit: luminance model.
"""
import ark_area_palettes as ap

CLONE = 0xD0B7EB      # SoE's palette of the boy's clone (NPC record $8E:C73C +$09)


def fit(soe):
    return ap.fit(soe, CLONE)


def derive(soe, ark_palette):
    """32 bytes: colour 0 (unused, 0) and Ark's colours 1-15 in the clone colouring."""
    co = fit(soe)
    cols = [ark_palette[2 * i] | ark_palette[2 * i + 1] << 8 for i in range(15)]
    return b"\x00\x00" + b"".join(ap.apply(co, c).to_bytes(2, "little") for c in cols)
