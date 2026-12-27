"""The music of Thraxx' room: Terranigma's boss theme ("Fight Against Powerful Enemies", music table entry 4) with SoE
instruments.

The figure is on Thraxx' flute 71 with Terranigma's own octave double on SoE's singing voice 121, the bass on wood,
Terranigma's sixteenth percussion on toms running through the pitches of SoE's own tom figure, the accents on the big
drum, the inner lines on the wood; Terranigma's own volume per voice, its own tempo (161 BPM).

Builder rule. Nothing of Terranigma is stored here or in the patch: the notes are read from the user's Terranigma ROM
at build time (tools/tn_music.py) and written as track bytes of SoE's driver. The recipe below holds positions and
choices only.

Where SoE's piece plays: music $01 is started only by the event script of map $18 (Thraxx' room), at $93:D2C5 (the
Thraxx fight) and $93:D322 (the Coleoptera fight in the same room). Both fights play this piece.

Level: ARK_THRAXX_VOLUME (src/constants.asm) is the recipe's `volume` (SoE's track volume on every track).

Writes (region names of tools/builder_manifest.json):
  thraxx_music          the new load list (SoE's own records of the Thraxx list that the recipe keeps, Ark's sounds of
  the group, the borrowed singing voice as SoE's own ROM bytes), the header and track bytes, the table entries (bank
  $F6)
  sound_group_pointers  the list pointer of group $02
"""
import configparser
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tn_music  # noqa: E402
import tn_sfx  # noqa: E402

SOE_MUSIC = 0x01                  # SoE's Thraxx piece (load list $02)
KEY = "thraxx56_A4_zielton_verlaeufe_67"
# with the courses of the driver extension (lean, vibrato, volume ramps, trills, slides = glide). `volume` comes from
# ARK_THRAXX_VOLUME; `effects = 48:36` keeps the toaster dog's effect.
RECIPE = """
[piece]
way = A
title = thraxx56_A4
terranigma = 4
target = 01
body = 74-8762
sections = 74 A, 842 Br, 1130 A, 1898 B, 5066 A, 5834 Br, 6122 C
tn_tempo = 66
sixteenth = 4
tempo = 220
volume = 6C
keep = 65, 69, 70, 71
tail = on
dynamics = volume
echo_on = 70
echo_set = 5, 127, 127, -57, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0
kind = kampf
lead = 2, 7
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
effects = 48:36

[voice 0]
program = 69
velocity = 100
percussion = 45
pattern = 01:0:1
pan = -9

[voice 4]
program = 65
velocity = 127
percussion = 69
pan = 29

[voice 1]
program = 70
dry = on
velocity = 118
pan = 0
gate = source

[voice 2]
program = 71
velocity = 124
pan = original
priority = 250

[voice 7]
program = 121
velocity = 116
pan = original
priority = 245

[voice 3]
program = 70
velocity = 116
pan = -23

[voice 5]
program = 70
velocity = 108
pan = 9
"""


def f(a):
    return a & 0x3FFFFF


def recipe(volume=None):
    cfg = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    cfg.read_string(RECIPE)
    if volume:
        cfg["piece"]["volume"] = f"{volume:02X}"
    return cfg


def builder_data(rom, tn, consts):
    """[(CPU address, bytes)] for the ROM after the other builder rules (the load lists of tools/tn_sfx.py must be in
    `rom`, the region thraxx_music still free). The recipe is compiled into a copy of `rom`; what was written there is
    handed back."""
    import music_recipe as MB
    import m6_mashup as M
    import soe_music
    region, room = consts["ARK_THRAXX_LIST"], consts["ARK_THRAXX_LIST_LEN"]
    if M.NEW_BANK != region:
        raise SystemExit(f"thraxx_music: the workbench writes its list at ${M.NEW_BANK:06X}, the region is ${region:06X}")
    cfg = recipe(consts.get("ARK_THRAXX_VOLUME"))
    import m6_boss
    MB.TN_BYTES = tn
    m6_boss.ALLOC_ON = True  # the smarter voice for Ark's tones in the ROM's build only (m6_boss.ALLOC_MUSIC)
    try:
        built, music, loop_ticks, tick_s, rep, way = MB.compile_recipe(cfg, bytes(rom), KEY)
    finally:
        MB.TN_BYTES = None
        m6_boss.ALLOC_ON = False
    assert music == SOE_MUSIC and way == "A"
    n = rep["rom_bytes_written"]
    if n > room:
        raise SystemExit(f"thraxx_music: {n} bytes, region {room}")
    group = soe_music.group_of(rom, SOE_MUSIC)
    o, t = f(region), f(tn_sfx.PTR_TABLE) + 3 * group
    data, ptr = built[o:o + n], built[t:t + 3]
    if ptr != region.to_bytes(3, "little"):
        raise SystemExit("thraxx_music: the list pointer of the group does not point at the region")
    # nothing else may differ (the header checksum is the build's own business)
    other = [i for i in range(len(rom)) if built[i] != rom[i] and not (o <= i < o + n) and not (t <= i < t + 3) and not (0xFFDC <= i < 0xFFE0)]
    if other:
        raise SystemExit(f"thraxx_music: the workbench changed {len(other)} bytes outside the region, first at ${other[0]:06X}")
    return [(region, data), (tn_sfx.PTR_TABLE + 3 * group, ptr)], \
        {"music": SOE_MUSIC, "group": group, "recipe": KEY, "volume": cfg["piece"]["volume"], "list_at": f"${region:06X}", "rom_bytes": n,
         "header_at": rep.get("header_at"), "blob_bytes": rep.get("blob_bytes"), "tracks": rep.get("tracks_after"),
         "sound_ram_bytes": rep.get("sound_ram_bytes"), "sound_ram_free_after": rep.get("sound_ram_free_after"),
         "loop_ticks": loop_ticks, "tick_seconds": tick_s, "loop_seconds": round(loop_ticks * tick_s, 2),
         "borrowed": [(b_["program"], b_.get("from_piece")) for b_ in rep.get("borrowed", [])]}


if __name__ == "__main__":
    import json
    import ark_motion
    rom = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "build" / "evernigma.sfc").read_bytes()
    _, rep_ = builder_data(rom, tn_music.TN.read_bytes(), ark_motion.constants())
    print(json.dumps(rep_, indent=1))
