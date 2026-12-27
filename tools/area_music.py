"""The music of single places: Terranigma pieces, arranged for the instruments of Secret of Evermore (SoE).

PLACES names per place SoE's music number, the recipe and the constant that switches it on. Built the same way as
tools/ivor_music.py:

  market     SoE music $14, the market of Nobilia: Terranigma's "Europe" (music table entry 9)
  flight     SoE music $0C, the flight with the windwalker
  act4       SoE music $1F, Omnitopia's Metroplex tunnels: "Beruga's Lab" (entry 21)
  volcano    SoE music $06, the volcano rooms 1 and 2: "Grecliff" (entry 10)
  race       SoE music $41, the dog's pig race in Ivor Tower: "Race in Mushroom" (entry 37), SoE's own fanfare before
  it stays
  amerika    SoE music $37, Ebon Keep: Tinker's room and the fire pit: "American town" (entry 43)
  schiff     SoE music $13, Crustacia: the beach and the pirate ship: Terranigma's ship piece (entry 14)
  schlafen   SoE music $1A, the jingle of a night at an inn: Terranigma's sleep jingle (entry 22)
  horace     SoE music $0F, Horace's camp: SoE's piece stays, its lead alternates in sections with a Terranigma melody
  (entry 47, tools/music_sections.py)
  amazonas   SoE music $09, Bugmuck: "Under the Amazon" (entry 12)
  jungle     SoE music $07, the swamp and the jungle paths: Terranigma's jungle theme (entry 7)
  fund       SoE music $3C, the fanfare for a find: Terranigma's item jingle (entry 51)

Nothing of Terranigma is stored here or in the patch: the recipes hold positions and choices only. The notes are read
from the user's Terranigma ROM at build time (tools/tn_music.py) and written as track bytes of SoE's sound driver
(tools/music_recipe.py, tools/m6_boss.py, tools/m6_mashup.py).

Level: ARK_<PLACE>_VOLUME (src/constants.asm) is the recipe's `volume` (SoE's track volume on every track).

Writes (region names of tools/builder_manifest.json): the regions <place>_music (load list with the SoE records the
recipe keeps, Ark's sounds, the borrowed instruments as SoE's own bytes from the user's ROM, header and track bytes,
table entries) and sound_group_pointers (the list pointer of the group of each music).
"""
import configparser
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tn_music  # noqa: E402
import tn_sfx  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
# place: (SoE music, recipe key, constants prefix)
PLACES = {
    "market": (0x14, "markt44_A4", "ARK_MARKET"),
    # with the courses of the driver extension for the flight and act 4
    "flight": (0x0C, "flug41_K8_stereo_verlaeufe_67", "ARK_FLIGHT"),
    "act4": (0x1F, "akt444_A3_verlaeufe_67", "ARK_ACT4"),
    # the courses of the driver extension; Ark's guard sound gives its room in group $07 (tools/tn_sfx.py GROUP_DROP)
    "volcano": (0x06, "vulkan56_A2_verlaeufe_67", "ARK_VOLCANO"),
    "carltron_p1": (0x10, "p156_A4_laut_leiser", "ARK_CARLTRON_P1"),
    "bossrush": (0x44, "x256_A2", "ARK_BOSSRUSH"),
    "race": (0x41, "rennen43_A1", "ARK_RACE"),
    # the Desert of Doom and Magmar's room; the jungles of Prehistoria and Omnitopia's lit greenhouse
    "desert": (0x0A, "wueste47_A3w_leise_stellen_triller", "ARK_DESERT"),
    # Ebon Keep's Tinker's room $14 and fire pit $39 play Terranigma's "American town" (music table entry 43) with SoE
    # instruments and the courses, under SoE's music $37 (group $38)
    "amerika": (0x37, "t43_amerika_C1_70", "ARK_AMERIKA"),
    # Crustacia's beach $68 after getting up and the pirate ship inside $30 play Terranigma's ship piece (music table
    # entry 14) under SoE's music $13
    "schiff": (0x13, "t14_schiff_C3_70", "ARK_SCHIFF"),
    # the jingle of every night at an inn plays Terranigma's sleep jingle (music table entry 22) under SoE's music $1A
    # (its own group $1B)
    "schlafen": (0x1A, "t22_schlafen_C2_70", "ARK_SCHLAFEN"),
    # Horace's camp $2F: SoE's camp piece $0F (group $10) with its lead in sections of SoE's own melody and of a
    # Terranigma melody (music table entry 47); the recipe's [mix], see tools/music_sections.py
    "horace": (0x0F, "t47_camp_I2_71", "ARK_HORACE"),
    # Bugmuck outside $67, the BBM $16 and bug room 2 $17: Terranigma's "Under the Amazon" (music table entry 12)
    # under SoE's music $09 (group $0A)
    "amazonas": (0x09, "t12_amazonas_H2_75", "ARK_AMAZONAS"),
    # the fanfare for a find (SoE's music $3C, its own group $3D): Terranigma's item jingle (music table entry 51)
    "fund": (0x3C, "t51_fund_G4_74", "ARK_FUND"),
    # Ivor Tower's east part (SoE's music $3E, group $3F): $70 bridges and balconies, $71 east room and kitchen, $72
    # east upper floor
    "lonelyhalls": (0x3E, "lonely_halls_V5b_75", "ARK_LONELY"),
    # the jungle's piece, Terranigma's jungle theme (music table entry 7), under music $07 (group $08: the swamp $66,
    # $65, $01, and with src/jungleswamp.asm the maps $69, $5B, $41). The group keeps the samples of its effects $44
    # and $47, defines the jungle group's $45 and $46 (`effects`) and loads Ark's slider (`ark_add`). Music $08 stays
    # SoE's.
    "jungle": (0x07, "t07_dschungel_J3_78", "ARK_JUNGLE"),
}
# the way of a place's recipe (every other place: A). A way B recipe has no `volume` (SoE's piece keeps its own track
# volumes) and so no ARK_<PLACE>_VOLUME.
WAY = {"horace": "B", "lonelyhalls": "N"}  # way N (the notes in the recipe's [code]), no `volume` either
# Places whose piece is parked. The builder does not build them: their music plays SoE's own piece from the group's
# list that tools/tn_sfx.py writes, their region stays empty ($FF) and reserved.
PARKED = {
    # Ivor Tower's west square $62 and the trailers $63: SoE's music $3B stays
    "akkordeon": (0x3B, "t26_akkordeon_C2_70", "ARK_AKKORDEON"),
}
# places whose list is NOT entered in SoE's table: carltron_p1 is loaded for group $11 only on map $4A
# (src/musicload.asm reads ARK_CARLTRON_P1_LIST); every other use of music $10 keeps SoE's list
ALT_LIST = {"carltron_p1"}
# keys of [piece] that exist in only one of the two copies of a recipe: WORKBENCH_ONLY in the recipe file of the
# arranging tool, BUILD_ONLY in this build rule (no effect on the notes: SoE's unused records)
WORKBENCH_ONLY = {"vulkan56_A2_verlaeufe_67": ("drop_ark",)}
BUILD_ONLY = {"vulkan56_A2_verlaeufe_67": ("drop_records",),
              # `effects = 43:1B` (tools/music_recipe.py effect_records): the list of group $14 defines SoE's effect
              # $43 itself, with SoE's own bytes of group $1C (music $1B, the outskirts of Crustacia). Two scripts of
              # the ship's hall $30 request $43 while $13 plays; SoE's list of group $14 does not define it, there it
              # is only a left-over of group $1C, which our larger piece would overwrite. No effect on the notes.
              "t14_schiff_C3_70": ("effects",),
              # `once = on` (tools/m6_boss.py once_end): every track of the fanfare for a find ends with SoE's F0
              # after its one pass, as SoE's own $3C does. Otherwise it would repeat in Megataur's room $2A, where no
              # music follows the jingle.
              "t51_fund_G4_74": ("once",)}


def carltron_hook(rom):
    """which hook of src/musicload.asm the ROM has in SoE's group loader: 2 = the one without a cost in time (
    SoE's own bytes at $8C:823E, CMP #$0011 / BNE / JML at $8C:8246), 1 = the first one (JSL at $8C:823E), 0 = none"""
    if len(rom) <= 0x300000:
        return 0
    o = tn_sfx.f(0x8C823E)
    if rom[o:o + 8] == bytes([0x29, 0xFF, 0x00, 0xCD, 0x4B, 0x0E, 0xF0, 0x48]) and rom[o + 8:o + 14] == bytes([0xC9, 0x11, 0x00, 0xD0, 0x04, 0x5C]):
        return 2
    return 1 if rom[o] == 0x22 else 0


# The recipes. `volume` comes from the constants.
RECIPES = {
    "markt44_A4": """
[piece]
way = A
title = markt44_A4
terranigma = 9
target = 14
body = 578-8642
intro = 2-578
loop_release = on
sections = 578 A, 2858 B, 6386 C
section_cut = off
tn_tempo = 61
sixteenth = 5
tempo = 254
volume = 9D
keep = 70, 131, 132
dynamics = original
no_echo = 71, 75, 77, 154
kind = gebiet
tuning = measured
lead = 2

[voice 2]
program = 77
gains = B:-5.0, C:-5.0
velocity = 90
pan = 0
priority = 250

[voice 9]
voice = 2
program = 71
gains = B:-5.0, C:-5.0
velocity = 45
pan = 0

[voice 1]
program = 70
velocity = 45
pan = original

[voice 4]
program = 75
velocity = 58
pan = original

[voice 5]
program = 75
velocity = 58
pan = original

[fill]
kind = drone
program = 132
velocity = 90
note = 55
every = 34
pan = 0

[voice 3]
program = 75
instruments = 16:154
velocity = 48
pan = original

[voice 6]
program = 75
velocity = 16
pan = original
""",
    "markt37_A3": """
[piece]
way = A
title = markt37_A3
terranigma = 9
target = 14
body = 578-8642
intro = 2-578
loop_release = on
sections = 578 A, 2890 B, 6418 C
tn_tempo = 61
sixteenth = 5
tempo = 254
volume = 65
keep = 70, 131, 132
dynamics = volume
kind = gebiet
tuning = measured
lead = 2

[voice 2]
program = 77
velocity = 90
pan = 0
priority = 250

[voice 0]
program = 71
velocity = 45
pan = 0

[voice 1]
program = 70
velocity = 45
pan = 0

[voice 4]
program = 75
velocity = 58
pan = 20

[voice 5]
program = 75
velocity = 58
pan = -20

[fill]
kind = drone
program = 132
velocity = 90
note = 55
every = 34
pan = 0

[voice 3]
program = 75
instruments = 16:154
velocity = 48
pan = 10

[voice 6]
program = 75
velocity = 16
sections = B, C
pan = -10
""",
    # flug41_K8_stereo with the courses of the driver extension (vibrato, volume ramps, trills) and the glides
    "flug41_K8_stereo_verlaeufe_67": """
[piece]
way = A
title = flug41_K8_stereo_verlaeufe_67
terranigma = 17
target = 0C
body = 2-4610
sections = 2 A, 1106 B, 2306 A2, 3410 C
tn_tempo = 44
sixteenth = 6
tempo = 220
volume = B0
keep = 75, 118, 68, 121, 77
tail = on
dynamics = volume
kind = gebiet
tuning = measured
lead = 2
loop_release = on
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250

[voice 6]
program = 121
velocity = 27
pan = original

[voice 1]
program = 118
velocity = 97
pan = original
echo = off
gate = source

[voice 3]
program = 75
velocity = 37
pan = original
levels = A2:52

[voice 8]
voice = 3
program = 68
velocity = 127
pan = original
sections = A2

[voice 4]
program = 77
velocity = 44
pan = original
dynamics = off
levels = A:34, B:20, A2:66, C:18

[voice 5]
program = 68
velocity = 127
pan = original
dynamics = off
levels = B:76

[voice 0]
program = 90
velocity = 34
percussion = 66
pan = original
""",
    "flug41_K8_stereo": """
[piece]
way = A
title = flug41_K8_stereo
lean = on
terranigma = 17
target = 0C
body = 2-4610
sections = 2 A, 1106 B, 2306 A2, 3410 C
tn_tempo = 44
sixteenth = 6
tempo = 220
volume = B0
keep = 75, 118, 68, 121, 77
tail = on
dynamics = volume
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250

[voice 6]
program = 121
velocity = 27
pan = original

[voice 1]
program = 118
velocity = 97
pan = original
echo = off
gate = source

[voice 3]
program = 75
velocity = 37
pan = original
levels = A2:52

[voice 8]
voice = 3
program = 68
velocity = 127
pan = original
sections = A2

[voice 4]
program = 77
velocity = 44
pan = original
dynamics = off
levels = A:34, B:20, A2:66, C:18

[voice 5]
program = 68
velocity = 127
pan = original
dynamics = off
levels = B:76

[voice 0]
program = 90
velocity = 34
percussion = 66
pan = original
""",
    "flug41_K8": """
[piece]
way = A
title = flug41_K8
terranigma = 17
target = 0C
body = 2-4610
sections = 2 A, 1106 B, 2306 A2, 3410 C
tn_tempo = 44
sixteenth = 6
tempo = 220
volume = B0
keep = 75, 118, 68, 121, 77
tail = on
dynamics = volume
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 121
velocity = 100
pan = 0
priority = 250

[voice 6]
program = 121
velocity = 27
pan = 30

[voice 1]
program = 118
velocity = 97
pan = 0
echo = off
gate = source

[voice 3]
program = 75
velocity = 37
pan = -25
levels = A2:52

[voice 8]
voice = 3
program = 68
velocity = 127
pan = -25
sections = A2

[voice 4]
program = 77
velocity = 44
pan = 20
dynamics = off
levels = A:34, B:20, A2:66, C:18

[voice 5]
program = 68
velocity = 127
pan = -20
dynamics = off
levels = B:76

[voice 0]
program = 90
velocity = 34
percussion = 66
pan = 0
""",
    # akt444_A3 with the courses of the driver extension and the glides
    "akt444_A3_verlaeufe_67": """
[piece]
way = A
title = akt444_A3_verlaeufe_67
terranigma = 21
target = 1F
body = 2-6914
sections = 2 A, 2306 B, 6338 C
tn_tempo = 42
sixteenth = 6
tempo = 210
volume = 9E
dynamics = original
echo_set = 5, 54, 54, -93, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide

[voice 2]
program = 121
velocity = 50
pan = original
priority = 250

[voice 1]
program = 118
velocity = 87
pan = original
echo = off
gate = source

[voice 3]
program = 93
velocity = 114
pan = original

[voice 4]
program = 93
velocity = 127
pan = original

[voice 5]
program = 93
velocity = 127
pan = original
gate = 0.85

[voice 6]
velocity = 100
program = 83
instruments = 13:93
levels = A:127, B:100, C:100
pan = original

[voice 0]
program = 90
velocity = 110
percussion = 60
pan = original

[voice 7]
program = 125
velocity = 28
percussion = 28
pan = original
""",
    "akt444_A3": """
[piece]
way = A
title = akt444_A3
terranigma = 21
target = 1F
body = 2-6914
sections = 2 A, 2306 B, 6338 C
tn_tempo = 42
sixteenth = 6
tempo = 210
volume = 9E
dynamics = original
echo_set = 5, 54, 54, -93, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on
lean = on

[voice 2]
program = 121
velocity = 50
pan = original
priority = 250

[voice 1]
program = 118
velocity = 87
pan = original
echo = off
gate = source

[voice 3]
program = 93
velocity = 114
pan = original

[voice 4]
program = 93
velocity = 127
pan = original

[voice 5]
program = 93
velocity = 127
pan = original
gate = 0.85

[voice 6]
velocity = 100
program = 83
instruments = 13:93
levels = A:127, B:100, C:100
pan = original

[voice 0]
program = 90
velocity = 110
percussion = 60
pan = original

[voice 7]
program = 125
velocity = 28
percussion = 28
pan = original
""",
    "akt437_A3": """
[piece]
way = A
title = akt437_A3
terranigma = 21
target = 1F
body = 2-6914
sections = 2 A, 2306 B, 6338 C
tn_tempo = 42
sixteenth = 6
tempo = 210
volume = 9E
dynamics = volume
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 121
velocity = 50
pan = 0
priority = 250

[voice 1]
program = 118
velocity = 87
pan = 0
echo = off
gate = source

[voice 3]
program = 93
velocity = 114
pan = 25

[voice 4]
program = 93
velocity = 127
pan = -25

[voice 5]
program = 93
velocity = 127
pan = 0
gate = 0.85

[voice 6]
velocity = 100
program = 83
instruments = 13:93
levels = A:127, B:100, C:100
pans = A:-12, B:0, C:0

[voice 0]
program = 90
velocity = 110
percussion = 60
pan = 0

[voice 7]
program = 125
velocity = 28
percussion = 28
pan = 20
""",
    # from gaia44_P1_A2: louder earlier (gains), the melody doubled an octave lower from part B on as a ninth track
    # with the voice rule (`voices = any`), the flute and the harp figure hold longer (`env_scale`, driver command E1)
    "p156_A4": """
[piece]
way = A
title = p156_A4
terranigma = 20
target = 10
body = 2-12098
sections = 2 A, 4802 B, 9026 C
tn_tempo = 41
sixteenth = 7
tempo = 239
volume = FF
keep = 71, 90, 70, 116
no_echo = 70
echo_set = 5, 84, 84, -95, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
dynamics = original
kind = kampf
tuning = measured
lead = 1
loop_release = on

[voice 1]
program = 121
velocity = 120
pan = original
priority = 250
ceiling = 83
gains = A:+1.5, B:+3.0

[voice 7]
voice = 1
program = 71
velocity = 60
pan = original
gains = B:+7.0, C:+4.0, A:+1.5
env_scale = 128

[voice 4]
program = 162
velocity = 12
pan = original
env_scale = 128

[voice 6]
program = 118
velocity = 95
pan = original
echo = off
gains = B:+0.0, C:-3.0, A:+1.5

[voice 3]
program = 70
velocity = 45
pan = original
gains = A:+1.5, B:+3.0

[voice 2]
program = 77
velocity = 55
pan = original
gains = A:+1.5, B:+3.0

[voice 5]
program = 77
velocity = 55
pan = original
gains = C:-8.0, A:+1.5, B:+3.0

[fill]
kind = drone
program = 116
note = 60
every = 384
velocity = 30

[voice 8]
voice = 1
program = 121
velocity = 50
pan = original
octave = -1
voices = any
priority = 1
sections = B, C
""",
    # p156_A4 key for key with one key more, `gain_spans`: the two loud stretches of every pass (Terranigma ticks
    # 2882-4418 and 6338-9026) 2.5 dB quieter
    "p156_A4_laut_leiser": """
[piece]
way = A
title = p156_A4_laut_leiser
terranigma = 20
target = 10
body = 2-12098
sections = 2 A, 4802 B, 9026 C
tn_tempo = 41
sixteenth = 7
tempo = 239
volume = FF
keep = 71, 90, 70, 116
no_echo = 70
echo_set = 5, 84, 84, -95, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
dynamics = original
kind = kampf
tuning = measured
lead = 1
loop_release = on
gain_spans = 2882-4418:-2.5, 6338-9026:-2.5

[voice 1]
program = 121
velocity = 120
pan = original
priority = 250
ceiling = 83
gains = A:+1.5, B:+3.0

[voice 7]
voice = 1
program = 71
velocity = 60
pan = original
gains = B:+7.0, C:+4.0, A:+1.5
env_scale = 128

[voice 4]
program = 162
velocity = 12
pan = original
env_scale = 128

[voice 6]
program = 118
velocity = 95
pan = original
echo = off
gains = B:+0.0, C:-3.0, A:+1.5

[voice 3]
program = 70
velocity = 45
pan = original
gains = A:+1.5, B:+3.0

[voice 2]
program = 77
velocity = 55
pan = original
gains = A:+1.5, B:+3.0

[voice 5]
program = 77
velocity = 55
pan = original
gains = C:-8.0, A:+1.5, B:+3.0

[fill]
kind = drone
program = 116
note = 60
every = 384
velocity = 30

[voice 8]
voice = 1
program = 121
velocity = 50
pan = original
octave = -1
voices = any
priority = 1
sections = B, C
""",
    # from gaia44_X2_einbau: Terranigma's low voice 7 on the wood 70 as a fixed track, the quiet second harp (voice 6)
    # as the ninth track with the voice rule
    "x256_A2": """
[piece]
way = A
title = x256_A2
terranigma = 19
target = 44
body = 1346-15098
sections = 1346 A, 6314 B, 7850 C, 8906 D, 9674 E, 11642 F, 12314 G, 12410 F, 13082 H, 13178 I, 13562 J, 13946 I, 14330 K
tn_tempo = 57
sixteenth = 5
tempo = 237
volume = BA
keep = 71, 90, 70
no_echo = 70
dynamics = original
surround_centre = 12

[voice 0]
program = 90
velocity = 84
percussion = 60
pan = original

[voice 1]
program = 70
velocity = 71
pan = original

[voice 2]
program = 121
velocity = 90
pan = original

[voice 3]
program = 70
velocity = 56
pan = 14
ceiling = 78

[voice 4]
program = 70
velocity = 56
pan = -14
ceiling = 78

[voice 5]
program = 162
velocity = 58
pan = original
octave = -1

[voice 7]
voice = 2
program = 71
velocity = 71
pan = original

[voice 8]
voice = 7
program = 70
velocity = 90
pan = original

[voice 6]
program = 162
velocity = 33
pan = original
octave = -1
voices = any
priority = 1
""",
    "gaia44_P1_A2": """
[piece]
way = A
title = gaia44_P1_A2
terranigma = 20
target = 10
body = 2-12098
sections = 2 A, 4802 B, 9026 C
tn_tempo = 41
sixteenth = 7
tempo = 239
volume = FF
keep = 71, 90, 70, 116
no_echo = 70
echo_set = 5, 84, 84, -95, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
dynamics = original
kind = kampf
tuning = measured
lead = 1
loop_release = on

[voice 1]
program = 121
velocity = 120
pan = original
priority = 250
ceiling = 83

[voice 7]
voice = 1
program = 71
velocity = 60
pan = original
gains = B:4.0, C:4.0

[voice 4]
program = 162
velocity = 12
pan = original

[voice 6]
program = 118
velocity = 95
pan = original
echo = off
gains = B:-3.0, C:-3.0

[voice 3]
program = 70
velocity = 45
pan = original

[voice 2]
program = 77
velocity = 55
pan = original

[voice 5]
program = 77
velocity = 55
pan = original
gains = C:-8.0

[fill]
kind = drone
program = 116
note = 60
every = 384
velocity = 30
""",
    "gaia_P1_A4": """
[piece]
way = A
title = gaia_P1_A4
terranigma = 20
target = 10
body = 2-12098
sections = 2 A, 4802 B, 9026 C
tn_tempo = 41
sixteenth = 7
tempo = 239
volume = E6
keep = 71, 90, 70, 116
no_echo = 70
dynamics = volume
kind = kampf
tuning = measured
lead = 1
loop_release = on

[voice 1]
program = 121
velocity = 120
pan = 0
priority = 250
ceiling = 83

[voice 7]
voice = 1
program = 71
velocity = 60
pan = 0

[voice 4]
program = 162
velocity = 38
pan = -30

[voice 6]
program = 118
velocity = 95
pan = 0
echo = off

[voice 3]
program = 70
velocity = 45
pan = 30

[voice 2]
program = 77
velocity = 55
pan = 20

[voice 5]
program = 77
velocity = 55
pan = -20

[fill]
kind = drone
program = 116
note = 60
every = 384
velocity = 30
""",
    "gaia44_X2_einbau": """
[piece]
way = A
title = gaia44_X2_einbau
terranigma = 19
target = 44
body = 1346-15098
sections = 1346 A, 6314 B, 7850 C, 8906 D, 9674 E, 11642 F, 12314 G, 12410 F, 13082 H, 13178 I, 13562 J, 13946 I, 14330 K
tn_tempo = 57
sixteenth = 5
tempo = 237
volume = C8
keep = 71, 90, 70
no_echo = 70
dynamics = original
surround_centre = 12

[voice 0]
program = 90
velocity = 84
percussion = 60
pan = original

[voice 1]
program = 70
velocity = 71
pan = original

[voice 2]
program = 121
velocity = 90
pan = original

[voice 3]
program = 70
velocity = 56
pan = 14
ceiling = 78

[voice 4]
program = 70
velocity = 56
pan = -14
ceiling = 78

[voice 5]
program = 162
velocity = 58
pan = original
octave = -1

[voice 6]
program = 162
velocity = 33
pan = original
octave = -1

[voice 7]
voice = 2
program = 71
velocity = 71
pan = original
""",
    "gaia_X2_A1": """
[piece]
way = A
title = gaia_X2_A1
terranigma = 19
target = 44
body = 1346-15098
sections = 1346 A, 6314 B, 7850 C, 8906 D, 9674 E, 11642 F, 12314 G, 12410 F, 13082 H, 13178 I, 13562 J, 13946 I, 14330 K
tn_tempo = 57
sixteenth = 5
tempo = 237
volume = A1
keep = 71, 90, 70
no_echo = 70

[voice 0]
program = 90
velocity = 76
percussion = 60
pan = -10

[voice 1]
program = 70
velocity = 100
pan = 0

[voice 2]
program = 121
velocity = 127
pan = 0

[voice 3]
program = 70
velocity = 50
pan = -30
ceiling = 78

[voice 4]
program = 70
velocity = 50
pan = 30
ceiling = 78

[voice 5]
program = 162
velocity = 46
pan = -40
octave = -1

[voice 6]
program = 162
velocity = 46
pan = 40
octave = -1

[voice 7]
voice = 2
program = 71
velocity = 100
pan = 0
""",
    "vulkan43_A3": """
[piece]
way = A
title = vulkan43_A3
terranigma = 10
target = 06
body = 1562-8474
intro = 2-1562
loop_release = on
sections = 1562 A, 2330 B, 3098 C, 4250 D, 4826 E, 5402 F, 6938 G
tn_tempo = 49
sixteenth = 6
tempo = 245
volume = B3
keep = 71
dynamics = original
kind = gebiet
tuning = measured
lead = 3
echo_on = 70
echo_set = 5, 60, 60, -84, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0

[voice 3]
program = 121
velocity = 100
pan = 0
priority = 250

[voice 9]
voice = 3
program = 71
velocity = 76
pan = 0
priority = 245

[voice 2]
program = 121
velocity = 102
pan = 28

[voice 4]
program = 121
velocity = 56
pan = -28

[voice 1]
program = 70
dry = on
instruments = 13:71, 14:71
velocity = 66
levels = F:47, G:83
pan = 0

[voice 5]
program = 71
instruments = 11:70, 14:71
velocity = 62
levels = G:60
pan = 15

[voice 6]
program = 70
instruments = 14:121, 18:121
dynamics =
velocity = 72
levels = Intro:60
pan = -10

[voice 0]
program = 90
velocity = 120
percussion = 60
drums = 16:90:36, 17:90:60, 18:90:60
pan = -20
""",
    # the volcano with the low line of the entrance on the singing voice 121 (`programs = Intro:121`), with the
    # courses (vibrato, volume ramps, trills). `drop_records`: 14 of SoE's records of this list that are never read in
    # the game.
    "vulkan56_A2_verlaeufe_67": """
[piece]
way = A
title = vulkan56_A2_verlaeufe_67
terranigma = 10
target = 06
body = 1562-8474
intro = 2-1562
loop_release = on
sections = 1562 A, 2330 B, 3098 C, 4250 D, 4826 E, 5402 F, 6938 G
tn_tempo = 49
sixteenth = 6
tempo = 245
volume = B3
keep = 71
dynamics = original
kind = gebiet
tuning = measured
lead = 3
echo_on = 70
echo_set = 5, 60, 60, -84, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
tail = on
drop_records = 1F5C, 1F60, 1F70, 21C0, 21DC, 21DE, 22C2, 22D6, 233A, B1E3, B1E9, B1F5, B225, B299

[voice 3]
program = 121
velocity = 100
pan = 0
priority = 250

[voice 9]
voice = 3
program = 71
velocity = 76
pan = 0
priority = 245

[voice 2]
program = 121
velocity = 102
pan = 28

[voice 4]
program = 121
velocity = 56
pan = -28

[voice 1]
program = 70
dry = on
instruments = 13:71, 14:71
programs = Intro:121
velocity = 66
levels = F:47, G:83
pan = 0

[voice 5]
program = 71
instruments = 11:70, 14:71
velocity = 62
levels = G:60
pan = 15

[voice 6]
program = 70
instruments = 14:121, 18:121
dynamics =
velocity = 72
levels = Intro:60
pan = -10

[voice 0]
program = 90
velocity = 120
percussion = 60
drums = 16:90:36, 17:90:60, 18:90:60
pan = -20
""",
    "vulkan56_A2": """
[piece]
way = A
title = vulkan56_A2
terranigma = 10
target = 06
body = 1562-8474
intro = 2-1562
loop_release = on
sections = 1562 A, 2330 B, 3098 C, 4250 D, 4826 E, 5402 F, 6938 G
tn_tempo = 49
sixteenth = 6
tempo = 245
volume = B3
keep = 71
dynamics = original
kind = gebiet
tuning = measured
lead = 3
echo_on = 70
echo_set = 5, 60, 60, -84, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0

[voice 3]
program = 121
velocity = 100
pan = 0
priority = 250

[voice 9]
voice = 3
program = 71
velocity = 76
pan = 0
priority = 245

[voice 2]
program = 121
velocity = 102
pan = 28

[voice 4]
program = 121
velocity = 56
pan = -28

[voice 1]
program = 70
dry = on
instruments = 13:71, 14:71
programs = Intro:121
velocity = 66
levels = F:47, G:83
pan = 0

[voice 5]
program = 71
instruments = 11:70, 14:71
velocity = 62
levels = G:60
pan = 15

[voice 6]
program = 70
instruments = 14:121, 18:121
dynamics =
velocity = 72
levels = Intro:60
pan = -10

[voice 0]
program = 90
velocity = 120
percussion = 60
drums = 16:90:36, 17:90:60, 18:90:60
pan = -20
""",
    "vulkan37_A2": """
[piece]
way = A
title = vulkan37_A2
terranigma = 10
target = 06
body = 1562-8474
intro = 2-1562
loop_release = on
sections = 1562 A, 2330 B, 3098 C, 4250 D, 4826 E, 5402 F, 6938 G
tn_tempo = 49
sixteenth = 6
tempo = 245
volume = BC
keep = 71
dynamics = volume
kind = gebiet
tuning = measured
lead = 3

[voice 3]
program = 121
velocity = 100
pan = 0
priority = 250

[voice 9]
voice = 3
program = 71
velocity = 76
pan = 0
priority = 245

[voice 2]
program = 121
velocity = 102
pan = 28

[voice 4]
program = 121
velocity = 56
pan = -28

[voice 1]
program = 70
instruments = 13:71, 14:71
velocity = 66
levels = F:47, G:83
pan = 0

[voice 5]
program = 71
instruments = 11:70, 14:71
velocity = 62
levels = G:60
pan = 15

[voice 6]
program = 70
instruments = 14:121, 18:121
dynamics =
velocity = 72
levels = Intro:60
pan = -10

[voice 0]
program = 90
velocity = 87
percussion = 60
pan = -20
""",
    "wueste47_A3w": """
[piece]
way = A
lean = on
title = wueste47_A3w
terranigma = 18
target = 0A
body = 2-6434
sections = 2 E, 386 A, 1538 A2, 2690 B, 4226 C, 4802 D
section_cut = off
surround_centre = 17
tn_tempo = 40
sixteenth = 7
tempo = 233
volume = E9
keep = 84
cut = 84:542
gap = 90, 118
dynamics = original
kind = kulisse
tuning = measured
lead = 2
loop_release = on
echo_set = 5, 96, 96, -82, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0

[soe 0]
volume = 255

[voice 2]
program = 76
instruments = 15:121
velocity = 64
pan = original
priority = 250

[voice 3]
program = 76
instruments = 14:76, 15:121
velocity = 84
pan = original
gains = C:-3

[voice 1]
program = 118
dry = on
echo = off
velocity = 90
pan = original
gate = source

[voice 0]
program = 90
instruments = 12:118
velocity = 127
pan = original
gate = source
gains = A:-3, A2:-3, B:-1.5, C:-2

[voice 4]
program = 121
dry = on
velocity = 75
pan = original

[voice 5]
program = 121
dry = on
velocity = 100
pan = original

[voice 6]
program = 121
velocity = 40
pan = original
max_s = 2.3
""",
    # the desert with its entrance raised (`gains`) and `slides = target`: a note that Terranigma writes as the tone
    # of the note before plus a slide plays the tone the slide ends on
    "wueste47_A3w_leise_stellen_zielton": """
[piece]
way = A
lean = on
title = wueste47_A3w_leise_stellen_zielton
terranigma = 18
target = 0A
body = 2-6434
sections = 2 E, 386 A, 1538 A2, 2690 B, 4226 C, 4802 D
section_cut = off
surround_centre = 17
tn_tempo = 40
sixteenth = 7
tempo = 233
volume = E9
keep = 84
cut = 84:542
gap = 90, 118
dynamics = original
kind = kulisse
tuning = measured
lead = 2
loop_release = on
echo_set = 5, 96, 96, -82, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0
slides = target

[soe 0]
volume = 255

[voice 2]
gains = E:+3.0, A:+0.3
program = 76
instruments = 15:121
velocity = 64
pan = original
priority = 250

[voice 3]
program = 76
instruments = 14:76, 15:121
velocity = 84
pan = original
gains = C:-3.0, E:+3.0, A:+0.3

[voice 1]
gains = E:+3.0, A:+0.3
program = 118
dry = on
echo = off
velocity = 90
pan = original
gate = source

[voice 0]
program = 90
instruments = 12:118
velocity = 127
pan = original
gate = source
gains = A:-2.7, A2:-3.0, B:-1.5, C:-2.0, E:+3.0

[voice 4]
gains = E:+3.0, A:+0.3
program = 121
dry = on
velocity = 75
pan = original

[voice 5]
gains = E:+3.0, A:+0.3
program = 121
dry = on
velocity = 100
pan = original

[voice 6]
gains = E:+3.0, A:+0.3
program = 121
velocity = 40
pan = original
max_s = 2.3
""",
    # the courses (ramps, masks and halts) with the trill, the glides in their short form (`slides = step`), SoE's
    # dead records of the list left out and one track in their room
    "wueste47_A3w_leise_stellen_triller": """
[piece]
way = A
lean = on
title = wueste47_A3w_leise_stellen_triller
terranigma = 18
target = 0A
body = 2-6434
sections = 2 E, 386 A, 1538 A2, 2690 B, 4226 C, 4802 D
section_cut = off
surround_centre = 17
tn_tempo = 40
sixteenth = 7
tempo = 233
volume = E9
keep = 84
cut = 84:542
gap = 90, 118
dynamics = original
kind = kulisse
tuning = measured
lead = 2
loop_release = on
echo_set = 5, 96, 96, -82, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = step
drop_records = 1F44, 1F60, 1F70, 21AA, 2202, 220C, 22C2, 22DE, BF25, BF2B, BF31, BFED, C077, C1FB, C20C, C218, C228, C23A, C249, C266, C272, C283
track_at = 5:BFED

[soe 0]
volume = 255

[voice 2]
gains = E:+3.0, A:+0.3
program = 76
instruments = 15:121
velocity = 64
pan = original
priority = 250

[voice 3]
program = 76
instruments = 14:76, 15:121
velocity = 84
pan = original
gains = C:-3.0, E:+3.0, A:+0.3

[voice 1]
gains = E:+3.0, A:+0.3
program = 118
dry = on
echo = off
velocity = 90
pan = original
gate = source

[voice 0]
program = 90
instruments = 12:118
velocity = 127
pan = original
gate = source
gains = A:-2.7, A2:-3.0, B:-1.5, C:-2.0, E:+3.0

[voice 4]
gains = E:+3.0, A:+0.3
program = 121
dry = on
velocity = 75
pan = original

[voice 5]
gains = E:+3.0, A:+0.3
program = 121
dry = on
velocity = 100
pan = original

[voice 6]
gains = E:+3.0, A:+0.3
program = 121
velocity = 40
pan = original
max_s = 2.3
""",
    # dschungel46_A1 at volume 6F (4D before, +3.2 dB); the notes and everything else are dschungel46_A1's
    "dschungel46_A1_plus2": """
[piece]
way = A
title = dschungel46_A1_plus2
terranigma = 7
target = 08
body = 146-7346
intro = 2-146
sections = 146 A, 2688 B, 3936 C, 5880 D
section_cut = off
tn_tempo = 59
sixteenth = 5
tempo = 246
volume = 6F
keep = 95
dynamics = original
echo_set = 5, 62, 62, -60, 52, 51, 0, -39, -27, 1, -4, -21
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250
gains = B:7

[voice 12]
voice = 2
program = 71
velocity = 70
pan = original
priority = 245
gains = B:7

[voice 6]
program = 121
velocity = 53
pan = original
gains = B:7

[voice 1]
program = 70
velocity = 95
pan = original

[voice 0]
program = 90
velocity = 120
pan = original
hits = 36

[voice 5]
program = 90
velocity = 40
percussion = 84
pan = 0

[voice 3]
program = 70
velocity = 42
pan = original

[voice 4]
program = 71
dry = on
velocity = 24
pan = original
""",
    "dschungel46_A1": """
[piece]
way = A
title = dschungel46_A1
terranigma = 7
target = 08
body = 146-7346
intro = 2-146
sections = 146 A, 2688 B, 3936 C, 5880 D
section_cut = off
tn_tempo = 59
sixteenth = 5
tempo = 246
volume = 4D
keep = 95
dynamics = original
echo_set = 5, 62, 62, -60, 52, 51, 0, -39, -27, 1, -4, -21
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250
gains = B:7

[voice 12]
voice = 2
program = 71
velocity = 70
pan = original
priority = 245
gains = B:7

[voice 6]
program = 121
velocity = 53
pan = original
gains = B:7

[voice 1]
program = 70
velocity = 95
pan = original

[voice 0]
program = 90
velocity = 120
pan = original
hits = 36

[voice 5]
program = 90
velocity = 40
percussion = 84
pan = 0

[voice 3]
program = 70
velocity = 42
pan = original

[voice 4]
program = 71
dry = on
velocity = 24
pan = original
""",
    "rennen43_A1": """
[piece]
way = A
title = rennen43_A1
terranigma = 37
target = 41
body = 148-3220
sections = 148 A, 1684 B
tn_tempo = 77
sixteenth = 4
tempo = 255
volume = 61
dynamics = volume
kind = gebiet
tuning = measured
lead = 2
loop_release = on

[voice 2]
program = 71
velocity = 127
pan = 0
gate = source
sections = A, B
priority = 250

[voice 1]
program = 118
velocity = 60
pan = 0
echo = off
gate = source

[voice 3]
program = 75
velocity = 30
pan = 30

[voice 4]
program = 75
velocity = 30
pan = 30

[voice 5]
program = 71
velocity = 20
pan = -10
gate = source

[voice 0]
program = 90
velocity = 92
pan = 0
percussion = 78
dynamics = source
sections = A, B
""",
    "t43_amerika_C1_70": """
[piece]
way = A
title = t43_amerika_C1_70
terranigma = 43
target = 37
body = 2-6338
loop_release = on
section_cut = off
sections = 2 A
tn_tempo = 45
sixteenth = 6
tempo = 225
volume = A4
keep =
dynamics = original
kind = gebiet
tuning = measured
lead = 3
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
echo_set = 5, 39, 39, -58, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
echo_on = 155

[voice 3]
program = 77
velocity = 97
pan = original
gate = source
priority = 250

[voice 1]
program = 162
velocity = 97
pan = original
gate = source
dry = on

[voice 2]
program = 162
velocity = 127
pan = original
gate = source

[voice 0]
program = 155
velocity = 77
pan = original
gate = source
""",
    "t14_schiff_C3_70": """
[piece]
way = A
title = t14_schiff_C3_70
terranigma = 14
target = 13
body = 2-4610
loop_release = on
section_cut = off
sections = 2 A, 1154 B, 2306 C
tn_tempo = 32
sixteenth = 9
tempo = 240
volume = 8B
keep =
dynamics = original
kind = gebiet
tuning = measured
lead = 2
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
tail = on
echo_set = 5, 39, 39, -93, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0
effects = 43:1B

[voice 2]
program = 83
velocity = 124
pan = original
gate = source
priority = 250
from = 25

[voice 0]
program = 155
velocity = 80
pan = original
gate = source
gains = B:-3

[voice 6]
program = 127
velocity = 30
pan = original
gate = source
max_s = 1.6

[voice 3]
program = 154
velocity = 59
pan = original
gate = source
gains = B:-5

[voice 1]
program = 75
velocity = 31
pan = original
gate = source
from = 25
gains = B:-5

[voice 4]
program = 154
velocity = 35
pan = original
gate = source
gains = B:-5

[voice 5]
program = 75
velocity = 14
pan = original
gate = source
from = 25
""",
    "t26_akkordeon_C2_70": """
[piece]
way = A
title = t26_akkordeon_C2_70
terranigma = 26
target = 3B
body = 2-1154
loop_release = on
section_cut = off
sections = 2 A
tn_tempo = 39
sixteenth = 7
tempo = 228
volume = AF
keep = 75
dynamics = original
kind = gebiet
tuning = measured
lead = 1
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
tail = on
echo_set = 5, 39, 39, 50, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0
echo_on = 155

[voice 1]
program = 77
velocity = 112
pan = original
gate = source
priority = 250
env_scale = 64

[voice 4]
program = 83
velocity = 96
pan = original
gate = source
detune = 18

[voice 0]
program = 154
velocity = 127
pan = original
gate = source
max_s = 0.5

[voice 2]
program = 155
velocity = 52
pan = original
gate = source

[voice 3]
program = 155
velocity = 49
pan = original
gate = source
""",
    "t22_schlafen_C2_70": """
[piece]
way = A
title = t22_schlafen_C2_70
terranigma = 22
target = 1A
body = 2-494
loop_release = on
section_cut = off
sections = 2 A
tn_tempo = 29
sixteenth = 10
tempo = 242
volume = 7D
keep =
dynamics = original
kind = gebiet
tuning = measured
lead = 1
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
tail = on
echo_set = 5, 19, 19, -109, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0

[voice 1]
program = 75
velocity = 127
pan = original
gate = source
priority = 250

[voice 0]
program = 162
velocity = 105
pan = original
gate = source

[voice 5]
program = 162
velocity = 107
pan = original
gate = source

[voice 7]
program = 162
velocity = 26
pan = original
gate = source
max_s = 1.69

[voice 3]
program = 162
velocity = 85
pan = original
gate = source

[voice 4]
program = 75
velocity = 35
pan = original
gate = source

[voice 2]
program = 75
velocity = 76
pan = original
gate = source
""",
    "t47_camp_I2_71": """
[piece]
way = B
title = t47_camp_I2_71
target = 0F
terranigma = 47
tn_voice = 2
tn_ticks = 2-12290
soe_per_tn = 1/2
transpose = 0
period = 6144
tuning = measured
kind = gebiet

[track 3]
mode = melody
tn_voice = 97
program = 117
velocity = 35
transpose = 7

[track 6]
mode = melody
program = 121
velocity = 45
transpose = -5

[track 7]
mode = melody
tn_voice = 99
program = 121
velocity = 18
transpose = -5

[mix]
rule = horace_sections
layout = S 1 1 16, T 17 1 15, S 32 16 1, S 33 17 16 tied, T 49 1 15, S 64 16 1
""",
    "t12_amazonas_F2_73": """
[piece]
gap = 155, 75, 70
way = A
title = t12_amazonas_F2_73
terranigma = 12
target = 09
body = 770-6530
intro = 2-770
loop_release = on
section_cut = off
sections = 770 A, 2000 B, 3540 D, 4930 C
tn_tempo = 40
sixteenth = 7
tempo = 233
volume = 8F
keep =
dynamics = original
kind = gebiet
tuning = measured
lead = 2
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
intro_courses = on
tail = off
echo_set = 5, 79, 79, -22, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0

[voice 2]
program = 154
velocity = 57
pan = original
gate = source
priority = 250

[voice 1]
program = 155
velocity = 112
pan = original
gate = source

[voice 0]
program = 70
velocity = 73
pan = 0
gate = source
octave = -2

[voice 4]
program = 157
velocity = 82
pan = original
gate = source
instruments = 18:121

[voice 5]
program = 75
velocity = 127
pan = original
gate = source

[voice 3]
program = 155
velocity = 52
pan = original
gate = source
instruments = 18:121

[voice 6]
program = 75
velocity = 68
pan = original
gate = source
gains = B:-10, D:-4
instruments = 21:75
""",
    "t12_amazonas_H2_75": """
[piece]
gap = 155, 75, 70
way = A
title = t12_amazonas_H2_75
terranigma = 12
target = 09
body = 770-6530
intro = 2-770
loop_release = on
section_cut = off
sections = 770 A, 2000 B, 3540 D, 4930 C
tn_tempo = 40
sixteenth = 7
tempo = 233
volume = 9D
keep =
dynamics = original
kind = gebiet
tuning = measured
lead = 2
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
intro_courses = on
tail = off
echo_set = 5, 79, 79, -22, 12, 33, 43, 43, 19, -2, -13, -7
echo_slot = 0

[voice 2]
program = 154
velocity = 57
pan = original
gate = source
priority = 250

[voice 1]
program = 155
velocity = 112
pan = original
gate = source

[voice 0]
program = 70
velocity = 37
pan = 0
gate = source
octave = -2

[voice 4]
program = 157
velocity = 82
pan = original
gate = source
instruments = 18:121

[voice 5]
program = 75
velocity = 127
pan = original
gate = source

[voice 3]
program = 155
velocity = 52
pan = original
gate = source
instruments = 18:121

[voice 6]
program = 75
velocity = 68
pan = original
gate = source
gains = B:-10, D:-4
instruments = 21:75
""",
    "t07_dschungel_H2_77": """
[piece]
way = A
title = t07_dschungel_H2_77
terranigma = 7
target = 07
body = 146-7346
intro = 2-146
sections = 146 A, 2688 B, 3936 C, 5880 D
section_cut = off
tn_tempo = 59
sixteenth = 5
tempo = 246
volume = 76
keep = 94, 107
effects = 45:08, 46:08
ark_add = slider
dynamics = original
echo_set = 5, 62, 62, -60, 52, 51, 0, -39, -27, 1, -4, -21
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on
lean = on
courses = vibrato, volume
courses_min_db = 1.5
slides = glide
intro_courses = on

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250
gains = B:7

[voice 12]
voice = 2
program = 71
velocity = 70
pan = original
priority = 245
env_scale = 128
gains = B:7

[voice 6]
program = 121
velocity = 53
pan = original
gains = B:7

[voice 1]
program = 70
velocity = 95
pan = original
gate = source

[voice 0]
program = 69
velocity = 67
pan = original
hits = 54

[voice 5]
program = 90
velocity = 40
percussion = 84
pan = 0

[voice 3]
program = 70
velocity = 42
pan = original

[voice 4]
program = 71
dry = on
velocity = 24
pan = original
""",
    "t07_dschungel_J3_78": """
[piece]
way = A
title = t07_dschungel_J3_78
terranigma = 7
target = 07
body = 146-7346
intro = 2-146
sections = 146 A, 2688 B, 3936 C, 5880 D
section_cut = off
tn_tempo = 59
sixteenth = 5
tempo = 246
volume = 75
keep = 94, 107
effects = 45:08, 46:08
ark_add = slider
dynamics = original
echo_set = 5, 62, 62, -60, 52, 51, 0, -39, -27, 1, -4, -21
echo_slot = 0
kind = gebiet
tuning = measured
lead = 2
loop_release = on
lean = on
courses = vibrato, volume
courses_min_db = 1.5
slides = glide
intro_courses = on

[voice 2]
program = 121
velocity = 100
pan = original
priority = 250
gains = B:7

[voice 12]
voice = 2
program = 71
velocity = 70
pan = original
priority = 245
env_scale = 128
gains = B:7

[voice 6]
program = 121
velocity = 53
pan = original
gains = B:7

[voice 1]
program = 70
velocity = 73
pan = original
gate = source
floor = 33

[voice 0]
program = 90
velocity = 79
pan = original
hits = 42

[voice 5]
program = 90
velocity = 40
percussion = 84
pan = 0

[voice 3]
program = 70
velocity = 42
pan = original

[voice 4]
program = 71
dry = on
velocity = 24
pan = original
""",
    # `once = on` (build only, BUILD_ONLY above): the jingle plays once and ends, as SoE's
    "t51_fund_G4_74": """
[piece]
once = on
way = A
title = t51_fund_G4_74
terranigma = 51
target = 3C
body = 2-446
loop_release = on
section_cut = off
sections = 2 A, 194 E
tn_tempo = 55
sixteenth = 5
tempo = 229
volume = E3
keep = 68, 75, 118
dynamics = original
kind = gebiet
tuning = measured
lead = 2
surround_centre = 12
lean = on
courses = vibrato, volume, trill
courses_min_db = 1.5
slides = glide
echo_set = 5, 39, 39, -30, 127, 0, 0, 0, 0, 0, 0, 0
echo_slot = 0

[voice 2]
program = 83
velocity = 127
pan = original
gate = source
priority = 250
programs = A:75
levels = A:70

[voice 1]
program = 122
velocity = 127
pan = original
gate = source
sections = E

[voice 0]
program = 71
velocity = 26
pan = original
gate = source
dry = on
sections = E

[voice 5]
program = 162
velocity = 46
pan = original
gate = source
programs = A:68
levels = A:127

[voice 3]
program = 162
velocity = 22
pan = original
gate = source
programs = A:68
levels = A:127

[voice 4]
program = 75
velocity = 21
pan = original
gate = source
programs = A:68
levels = A:119

[voice 6]
program = 71
velocity = 8
pan = original
gate = source
programs = A:68
levels = A:42

[voice 11]
voice = 1
program = 118
velocity = 75
pan = original
gate = source
sections = A
dry = on
voices = 8, 1, 2
max_s = 0.6
""",
    # Lonely Halls V5b (the notes as numbers, only SoE's instruments)
    "lonely_halls_V5b_75": """
[piece]
way = N
target = 3E
tracks = T0, T1, T2, T3, T4, T5, T6, T7
loop_ticks = 3200
free = BB57-C194

[code]
text =
    @T0
    tempo 0
    p 82 | v 85
    n 36 64 | w 256 | n 31 160 | n 41 160 | n 36 160 | n 32 160 | n 31 160 | n 43 160 | n 51 160 | n 50 160 | n 48 160 | v 127 | n 49 160 | v 85 | n 46 160 | n 45 160 | n 43 160 | n 38 160 | n 48 160 | n 47 160 | n 45 160 | n 43 160
    restart
    @T1
    p 82
    v 127 | n 55 32 | w 256 | w 256 | w 256 | w 256 | w 128 | w 64 | w 32 | v 0 | n 55 1 | r 79 | v 127 | n 67 80 | n 70 160 | r 80
    v 56 | n 63 80 | v 76 | n 65 160 | v 127 | n 74 120 | n 58 40 | n 57 160 | v 0 | n 57 1 | r 39 | v 127 | n 58 120 | v 46 | n 60 160 | r 80 | v 81
    n 65 80 | v 126 | n 64 80 | r 80 | v 50 | n 77 160 | v 127 | n 67 160
    restart
    @T2
    p 82
    v 127 | n 58 160 | n 51 160 | n 58 160 | n 57 160 | n 58 160 | v 116 | n 56 160 | v 127 | n 58 160 | v 126 | n 59 160 | v 0 | n 59 1 | r 159 | v 100
    n 67 160 | v 0 | n 67 1 | r 79 | v 127 | n 67 240 | v 0 | n 67 1 | r 79 | v 127 | n 62 240 | r 80 | n 62 240 | v 0 | n 62 1 | r 119
    v 127 | n 69 120 | r 120 | v 80 | n 69 120 | v 127 | n 69 80 | n 71 80
    restart
    @T3
    p 82
    v 74 | n 60 32 | w 256 | w 256 | w 256 | w 256 | w 64 | v 127 | n 62 160 | v 0 | n 62 1 | r 79 | v 110 | n 63 80 | v 50 | n 74 160
    v 0 | n 74 1 | r 159 | v 127 | n 70 80 | r 160 | n 76 80 | v 110 | n 69 160 | v 0 | n 69 1 | r 159 | v 82 | n 65 160 | v 0 | n 65 1
    r 79 | v 60 | n 81 80 | v 45 | n 84 16 | w 256 | w 128 | v 60 | n 86 80
    restart
    @T4
    p 162 | v 36
    n 36 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20 | n 43 20 | n 46 40 | n 36 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20 | n 43 20 | n 46 20
    v 72 | n 39 20 | v 36 | n 31 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20 | n 43 20 | n 46 40 | n 29 20 | n 43 20 | n 50 20 | n 45 20 | n 48 20 | n 43 20
    n 45 20 | n 39 20 | n 36 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20 | n 43 20 | n 46 40 | n 32 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20
    n 43 20 | n 46 20 | n 39 20 | n 31 20 | n 43 20 | n 50 20 | n 46 20 | n 48 20 | n 43 20 | n 46 40 | n 31 20 | n 43 20 | n 50 20 | n 47 20
    n 48 20 | n 43 20 | n 47 20 | n 50 20 | n 27 20 | n 34 20 | n 43 20 | n 51 20 | n 55 20 | n 57 20 | n 63 20 | n 51 20 | n 62 20 | n 55 20
    n 58 20 | n 50 20 | n 55 20 | n 46 20 | n 50 20 | n 43 20 | n 24 20 | n 31 20 | n 43 20 | n 51 20 | n 58 20 | n 62 20 | n 67 20 | n 60 20
    n 65 20 | n 58 20 | n 63 20 | n 55 20 | n 62 20 | n 53 20 | n 58 20 | n 51 20 | n 34 20 | n 41 20 | n 50 20 | n 58 20 | n 62 20 | n 64 20
    n 70 20 | n 58 20 | n 69 20 | n 62 20 | n 65 20 | n 57 20 | n 62 20 | n 53 20 | n 57 20 | n 50 20 | n 31 20 | n 38 20 | n 50 20 | n 58 20
    n 65 20 | n 69 20 | n 74 20 | n 67 20 | n 72 20 | n 65 20 | n 70 20 | n 62 20 | n 69 20 | n 60 20 | n 65 20 | n 58 20 | n 29 20 | n 36 20
    n 45 20 | n 53 20 | n 57 20 | n 59 20 | n 65 20 | n 53 20 | n 64 20 | n 57 20 | n 60 20 | n 52 20 | n 57 20 | n 48 20 | n 52 20 | n 45 20
    n 26 20 | n 33 20 | n 45 20 | n 53 20 | n 60 20 | n 64 20 | n 69 20 | n 62 20 | n 67 20 | n 60 20 | n 65 20 | n 57 20 | n 62 20 | n 59 20
    n 55 20 | n 50 20
    restart
    @T5
    p 77 | v 46
    @MEL
    n 72 80 | n 74 60 | n 75 10 | n 77 10 | n 75 80 | n 67 80 | n 72 60 | n 74 20 | n 75 20 | n 67 20 | n 75 20 | n 79 20
    n 77 80 | n 79 80 | n 72 60 | n 74 20 | n 75 20 | n 72 20 | n 79 20 | n 75 20 | n 84 80 | n 72 40 | n 75 20 | n 74 10
    n 72 10 | n 79 60 | n 75 10 | n 72 10 | n 67 64 | w 256 | n 69 18 | slide 03 D8 83 03 28 86 03 D8 84 03 28 01 1D 00 | n 70 10 | n 72 10 | n 70 80 | n 62 50
    n 70 30 | n 74 40 | n 72 40 | n 74 40 | n 75 40 | n 77 80 | n 70 120 | n 74 20 | n 70 20 | n 76 60
    n 77 10 | n 79 10 | n 76 5 | slide 03 14 85 03 EC 85 03 14 01 41 00 | n 69 40 | n 77 40 | n 74 80 | n 72 80 | n 77 160 | n 69 80 | n 71 60 | n 72 10
    n 74 10 | n 71 10 | n 72 70 | n 64 40 | n 72 40 | n 74 20 | n 72 20 | n 65 40 | n 69 40 | n 72 120 | n 74 80
    @MELEND
    restart
    @T6
    p 77 | v 13
    r 40
    @T6A
    call @MEL @MELEND 1 0 0 1 255
    @T6B
    call @T6A @T6B 0 0 0 1 255
    @T7
    p 77 | v 9
    r 80
    @T7A
    call @MEL @MELEND 1 0 0 1 255
    @T7B
    call @T7A @T7B 0 0 0 1 255
""",
}


def f(a):
    return a & 0x3FFFFF


# Programs whose samples SoE's own sound effects of the group need (for example the market's effect $50, program 139,
# sample 67). Kept on top of the recipe's `keep`: the piece's notes do not change, only that sample stays in the sound
# RAM.
EFFECT_KEEP = {"market": (139,)}


def recipe(place, volume=None, effects=True):
    _, key, _ = PLACES[place]
    cfg = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    cfg.read_string(RECIPES[key])
    if volume:
        cfg["piece"]["volume"] = f"{volume:02X}"
    if effects and EFFECT_KEEP.get(place):
        have = [x.strip() for x in cfg["piece"].get("keep", "").split(",") if x.strip()]
        cfg["piece"]["keep"] = ", ".join(have + [str(p) for p in EFFECT_KEEP[place] if str(p) not in have])
    return cfg


def recipe_file(place):
    """a recipe file from disk (only used while arranging), parsed the same way"""
    _, key, _ = PLACES[place]
    cfg = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    cfg.read(REPO / "music" / "recipes" / f"{key}.recipe", encoding="utf-8")
    return cfg


# a room of the place's music that keeps SoE's own piece. The place's rule copies the group's list that SoE's table
# names before it (tools/tn_sfx.py: SoE's records and Ark's sounds) to the constant <pre>_LIST; src/spcwait.asm
# (ark_sw_8273) loads it on <pre>_MAP. Only addresses and lengths are copied (the records point at SoE's and Ark's
# data as before).
SOE_ROOM_LIST = {"desert": "ARK_MAGMAR"}


def soe_room_list(place, rom, consts, group, region_end):
    """(CPU address, bytes), report: SoE's list of the group as the ROM before the place's rule names it, for SOE_ROOM_LIST"""
    import fx_guard
    pre = SOE_ROOM_LIST[place]
    at, room = consts[f"{pre}_LIST"], consts[f"{pre}_LIST_LEN"]
    old = tn_sfx.r24(rom, tn_sfx.PTR_TABLE + 3 * group) & 0xFFFFFF
    recs = fx_guard.list_at(rom, old)
    blob = len(recs).to_bytes(2, "little") + b"".join(ln.to_bytes(2, "little") + src.to_bytes(3, "little") + dst.to_bytes(2, "little")
                                                      for ln, src, dst in recs)
    if consts.get(f"{pre}_GROUP") is None or at < region_end or len(blob) > room:
        raise SystemExit(f"area_music {place}: {pre}_LIST ${at:06X} (+{room}) does not hold the list ({len(blob)} bytes) behind the region")
    if rom[f(at):f(at) + len(blob)] != b"\xFF" * len(blob):
        raise SystemExit(f"area_music {place}: {pre}_LIST ${at:06X} is not free")
    return (at, blob), {f"{pre.lower()[4:]}_list": {"at": f"${at:06X}", "from": f"${old:06X}", "records": len(recs), "bytes": len(blob)}}


def builder_data(place, rom, tn, consts):
    """[(CPU address, bytes)] for the ROM after the other builder rules (the load lists of tools/tn_sfx.py and the
    regions of the music before must be in `rom`, this place's region still free). The recipe is compiled into a copy
    of `rom`, with its list at the region; what was written there is handed back."""
    import music_recipe as MB
    import m6_mashup as M
    import soe_music
    soe, key, pre = PLACES[place]
    region, room = consts[f"{pre}_LIST"], consts[f"{pre}_LIST_LEN"]
    cfg = recipe(place, consts.get(f"{pre}_VOLUME"))
    import m6_boss
    MB.TN_BYTES = tn
    old_bank, M.NEW_BANK = M.NEW_BANK, region
    m6_boss.ALLOC_ON = True  # the smarter voice for Ark's tones in the ROM's build only (m6_boss.ALLOC_MUSIC)
    try:
        built, music, loop_ticks, tick_s, rep, way = MB.compile_recipe(cfg, bytes(rom), key)
    finally:
        MB.TN_BYTES = None
        M.NEW_BANK = old_bank
        m6_boss.ALLOC_ON = False
    assert music == soe and way == WAY.get(place, "A"), (music, way)
    n = rep["rom_bytes_written"]
    if n > room:
        raise SystemExit(f"area_music {place}: {n} bytes, region {room}")
    group = soe_music.group_of(rom, soe)
    o, t = f(region), f(tn_sfx.PTR_TABLE) + 3 * group
    data, ptr = built[o:o + n], built[t:t + 3]
    if ptr != region.to_bytes(3, "little"):
        raise SystemExit(f"area_music {place}: the list pointer of the group does not point at the region")
    # nothing else may differ (the header checksum is the build's own business)
    other = [i for i in range(len(rom)) if built[i] != rom[i] and not (o <= i < o + n) and not (t <= i < t + 3) and not (0xFFDC <= i < 0xFFE0)]
    if other:
        raise SystemExit(f"area_music {place}: the workbench changed {len(other)} bytes outside the region, first at ${other[0]:06X}")
    # a list of its own that SoE's table does not name (src/musicload.asm loads it on one map only)
    writes = [(region, data)] if place in ALT_LIST else [(region, data), (tn_sfx.PTR_TABLE + 3 * group, ptr)]
    extra = {}
    if place in SOE_ROOM_LIST and consts.get(f"{SOE_ROOM_LIST[place]}_MUSIC", 0):
        w_, extra = soe_room_list(place, rom, consts, group, region + room)
        writes.append(w_)
    return writes, \
        {**extra, "music": soe, "group": group, "recipe": key, "volume": cfg["piece"].get("volume"), "list_at": f"${region:06X}", "rom_bytes": n,
         "header_at": rep.get("header_at"), "blob_bytes": rep.get("blob_bytes"), "tracks": rep.get("tracks_after"),
         "sound_ram_bytes": rep.get("sound_ram_bytes"), "sound_ram_free_after": rep.get("sound_ram_free_after"),
         "loop_ticks": loop_ticks, "tick_seconds": tick_s, "loop_seconds": round(loop_ticks * tick_s, 2),
         "borrowed": [(b_["program"], b_.get("from_piece")) for b_ in rep.get("borrowed", [])]}


if __name__ == "__main__":
    import json
    import ark_motion
    rom = Path(sys.argv[2] if len(sys.argv) > 2 else REPO / "build" / "evernigma.sfc").read_bytes()
    _, rep_ = builder_data(sys.argv[1], rom, tn_music.TN.read_bytes(), ark_motion.constants())
    print(json.dumps(rep_, indent=1))
