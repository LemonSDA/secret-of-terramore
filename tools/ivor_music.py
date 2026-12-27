"""The music of Ivor Tower: Terranigma's castle piece ("Royalty", music table entry 15) with SoE instruments.

The lead is on SoE's singing voice 121 with Terranigma's own echo of the lead, the bass on the plucked bass 118 (dry),
the three inner voices on the strings 68 of SoE's own Ivor piece, the flourishes on its harp 75. The original's
beginning (Terranigma ticks 2-386, 5.8 s) plays once and the loop begins behind it, as in Terranigma.

Builder rule, as tools/thraxx_music.py. Nothing of Terranigma is stored here or in the patch: the notes are read from
the user's Terranigma ROM at build time (tools/tn_music.py) and written as track bytes of SoE's driver. The recipe
below holds positions and choices only.

Where SoE's piece plays (music $34): the town maps of Ivor Tower ($4E, $7B, $7C, $7D) and, after the towns swap their
pieces in the story, Ebon Keep's ($5D and the same interiors).

Level: ARK_IVOR_VOLUME (src/constants.asm) is the recipe's `volume` (SoE's track volume on every track).

Writes (region names of tools/builder_manifest.json):
  ivor_music            the new load list (SoE's own records of the list that the recipe keeps, Ark's sounds of the
  group, the borrowed instruments as SoE's own ROM bytes), the header and track bytes, the table entries (bank $F6,
  behind thraxx_music)
  sound_group_pointers  the list pointer of the group of music $34
"""
import configparser
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tn_music  # noqa: E402
import tn_sfx  # noqa: E402

SOE_MUSIC = 0x34                  # SoE's piece of Ivor Tower
KEY = "ivor37_A2i"
# `volume` comes from ARK_IVOR_VOLUME
RECIPE = """
[piece]
way = A
title = ivor37_A2i
terranigma = 15
target = 34
body = 386-4994
intro = 2-386
sections = 386 A
tn_tempo = 34
sixteenth = 8
tempo = 227
volume = B6
keep = 75, 68, 77
dynamics = volume
kind = gebiet
tuning = measured
lead = 1

[voice 1]
program = 121
velocity = 70
pan = 0
priority = 250

[voice 7]
program = 121
velocity = 21
pan = 30

[voice 0]
program = 118
velocity = 53
pan = 0
echo = off
gate = source

[voice 2]
program = 68
velocity = 127
pan = 25

[voice 3]
program = 68
velocity = 127
pan = -25

[voice 5]
program = 68
velocity = 127
pan = 0

[voice 4]
program = 75
velocity = 62
pan = -30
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
    """[(CPU address, bytes)] for the ROM after the other builder rules (the load lists of tools/tn_sfx.py and the region
    thraxx_music must be in `rom`, the region ivor_music still free). The recipe is compiled into a copy of `rom`,
    with its list at the region; what was written there is handed back."""
    import music_recipe as MB
    import m6_mashup as M
    import soe_music
    region, room = consts["ARK_IVOR_LIST"], consts["ARK_IVOR_LIST_LEN"]
    cfg = recipe(consts.get("ARK_IVOR_VOLUME"))
    MB.TN_BYTES = tn
    old_bank, M.NEW_BANK = M.NEW_BANK, region
    try:
        built, music, loop_ticks, tick_s, rep, way = MB.compile_recipe(cfg, bytes(rom), KEY)
    finally:
        MB.TN_BYTES = None
        M.NEW_BANK = old_bank
    assert music == SOE_MUSIC and way == "A"
    n = rep["rom_bytes_written"]
    if n > room:
        raise SystemExit(f"ivor_music: {n} bytes, region {room}")
    group = soe_music.group_of(rom, SOE_MUSIC)
    o, t = f(region), f(tn_sfx.PTR_TABLE) + 3 * group
    data, ptr = built[o:o + n], built[t:t + 3]
    if ptr != region.to_bytes(3, "little"):
        raise SystemExit("ivor_music: the list pointer of the group does not point at the region")
    # nothing else may differ (the header checksum is the build's own business)
    other = [i for i in range(len(rom)) if built[i] != rom[i] and not (o <= i < o + n) and not (t <= i < t + 3) and not (0xFFDC <= i < 0xFFE0)]
    if other:
        raise SystemExit(f"ivor_music: the workbench changed {len(other)} bytes outside the region, first at ${other[0]:06X}")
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
