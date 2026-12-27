"""The boy's script poses shown as Ark, by tile recipe.

The poses are animation ids that event scripts play on the boy (script command $78; ids below $8000 go through the
word table $C4:3C92 + id to an animation index, $8C:E13C). Every frame opcode of their scripts becomes $2B + an Ark
metasprite (in place, as tools/ark_combat.py does for the combat scripts); timing, steps and control opcodes stay the
boy's. Images are named by Terranigma's sprite set / animation.

  LOOT ($415E, 4 dirs; also the stoop before an interaction)   Terranigma's crouch 0/20, 0/23, 0/25 (squat_<dir>:
  image 0 going down, image 1 crouched)
  RAISE_AXE/BONE/SPEAR/SWORD ($3E9A/$3E9E/$3EA2/$3EAA)         Terranigma's own "raise the spear" (item use), its held
  end image
  FALL_1 ($41AA, 4 dirs)                                       the jump's descent image (arms spread); facing down the
  image after the somersault, 3/49
  FALL_2 ($41BE)                                               the somersault 3/48, images 1-5 spread over the 4
  frames
  LANDING ($419A, 4 dirs)                                      the jump's crouch
  SWIRL_ENTER ($417A)                                          the vortex 2/0, images 0-3 (Ark turns into a whirl)
  SWIRL_EXIT ($418A, 4 dirs; the rise out of the sandpit)      the somersault 3/48, images 1-5 in turn
  SLEEP_UP/SLEEP_DOWN/SLEEP_WATER ($417E/$41BA/$41C6)          lying diagonally on the back, 5/16
  KNEEL ($41C2)                                                the crouch 0/20, image 1
  STICK_THROWING ($4172), STICK_HOLDING ($416E)                Terranigma's throw of a jar 3/17 and holding it over
  the head 0/5
  idle / yawn ($3EAE, $3EBE/$3ECE/$3EDE per weapon set)        Terranigma's idle images (front only): spear onto the
  shoulder, rest pose, yawning
TELEPORT_IN: Ark stands. Not changed: DRAGGED (no frame opcode), INVISIBLE/INVISIBLE_FADE (no image).
"""
import soe_boy_anims as sba

# pose: (id or None, fixed index or None, recipe)
POSES = (
    ("loot", 0x18, None, "squat"),
    ("raise_axe", 0x176, None, "raise"), ("raise_bone", 0x178, None, "raise"),
    ("raise_spear", 0x17A, None, "raise"), ("raise_sword", 0x17E, None, "raise"),
    ("fall_1", 0x26, None, "fall"), ("fall_2", 0x188, None, "salto"), ("landing", 0x24, None, "land"),
    ("swirl_enter", 0x20, None, "vortex"), ("swirl_exit", 0x22, None, "salto_loop"),
    ("sleep_up", 0x1A, None, "sleep"), ("sleep_down", 0x28, None, "sleep"), ("sleep_water", 0x2C, None, "sleep"),
    ("kneel", 0x2A, None, "squat_hold"),
    ("stick_throwing", 0x14, None, "stick_throw"), ("stick_holding", 0x16, None, "stick_hold"),
    ("idle", None, 0x3EAE, "idle"), ("idle_set1", None, 0x3EBE, "idle"), ("idle_set2", None, 0x3ECE, "idle"),
    ("idle_set3", None, 0x3EDE, "idle"),
    # the figure of the weapon list (menu entity $06A3, set by $8D:9A32 / $8D:9746) runs copies of the boy's idle per
    # weapon set: stand with the weapon (32 ticks, then random) and the yawn. Bone crusher, sword, axe, spear
    # ($C4:598A-$5996; $5986 shows another character, bank $CD, left alone)
    ("menu_idle_bone", None, 0x598A, "menu_idle"), ("menu_idle_sword", None, 0x598E, "menu_idle"),
    ("menu_idle_axe", None, 0x5992, "menu_idle"), ("menu_idle_spear", None, 0x5996, "menu_idle"),
    # two more poses of the boy that scripts outside the field still show (found by scanning every script of the
    # animation table for frames of bank $CA): $3EA6, raising the spear -> Ark's raise image; $2BC4, arms up with a
    # weapon, the wind-up before the east attack the script runs on into -> stab east image 0
    ("sit", None, 0x3EA6, "raise"), ("windup", None, 0x2BC4, "hold"),
)
DIRS4 = ("N", "E", "S", "W")


def index_of(rom, pid, idx):
    return sba.r16(rom, 0xC43C92 + pid) if pid is not None else idx


def entries(rom, idx):
    """[(dir or None, script)] of an animation table entry: 4 directions if flag bit 14 ($90:8124),
    else one script."""
    w = sba.r16(rom, 0xC40000 + idx + 2)
    if (w >> 8) & 0x40:
        return [(DIRS4[k], sba.r24(rom, 0xC40000 + idx + 4 * k)) for k in range(4)]
    return [(None, sba.r24(rom, 0xC40000 + idx))]


def images(recipe, d, n):
    """[(kind, dir, image)] for n frames."""
    d = d or "S"
    if recipe == "stand":
        return [("stand", d, 0)] * n
    if recipe == "crouch":
        return [("jump", d, 0)] * n
    if recipe == "squat":  # going down, crouched, crouched, going down (rising), going down
        seq = [0, 1, 1, 0, 0]
        return [("squat", d, seq[i] if i < len(seq) else 0) for i in range(n)]
    if recipe == "squat_hold":
        return [("squat", "S", 1)] * n
    if recipe == "salto":  # the 5 somersault images spread over n frames, first and last kept
        return [("salto", "S", round(i * 4 / (n - 1)) if n > 1 else 0) for i in range(n)]
    if recipe == "salto_loop":  # backwards (SALTO_SPIT_BACKWARD), the images in reverse order
        return [("salto", "S", salto_spit(i % 5)) for i in range(n)]
    if recipe == "vortex":
        return [("vortex", "S", i % 4) for i in range(n)]
    if recipe == "idle":  # Terranigma's idle images in order (shoulder 0, 1, rest 2, yawning 3/4), then rest
        seq = [0, 1, 2, 2, 3, 4, 3, 4, 2, 2]
        return [("idle", "S", seq[i] if i < len(seq) else 2) for i in range(n)]
    if recipe == "menu_idle":  # Ark standing (front), then Terranigma's idle images as "idle"
        return [("stand", "S", 0)] + images("idle", d, n - 1) if n > 1 else [("stand", "S", 0)]
    if recipe == "raise":
        return [("raise", "S", 2)] * n
    if recipe == "kneel":
        return [("death", "S", 5)] * n
    if recipe in ("hit", "hit_down"):
        dd = "S" if recipe == "hit_down" else d
        return [("hit", dd, min(i, 2)) for i in range(n)]
    if recipe == "fall":
        return [("salto", "S", 5)] * n if d == "S" else [("jump", d, 3)] * n
    if recipe == "land":
        return [("jump", d, 0)] * n
    if recipe == "swirl":
        return [("stand", DIRS4[i % 4], 0) for i in range(n)]
    if recipe == "swirl_end":
        return [("stand", DIRS4[i % 4], 0) for i in range(n - 1)] + [("stand", d, 0)]
    if recipe == "lie":
        return [("death", "S", 7)] * n
    if recipe == "sleep":  # all three on the diagonal back 5/16 (lie_0)
        return [("lie", "S", 0)] * n
    if recipe == "stick_hold":  # Terranigma holding a jar over the head (catalog 0/5)
        return [("hoist", "E", 0)] * n
    if recipe == "stick_throw":  # Terranigma's throw 3/17 on SoE's frames (STICK_TOSS)
        return [("toss", "E", STICK_TOSS[i] if i < len(STICK_TOSS) else STICK_TOSS[-1]) for i in range(n)]
    if recipe == "throw":
        return [("stab", "E", min(i, 4)) for i in range(n)]
    if recipe == "hold":
        return [("stab", "E", 0)] * n
    raise ValueError(recipe)


# SoE's STICK_THROWING ($C7:3233) has five frame opcodes, shown 0 / 6 / 6 / 6 / 5 frames; the second spawns the bone.
# Terranigma's throw 3/17 (hold bytes of its animation list): wind-up over the head 7, release 9, a swirl 3,
# follow-through 7 frames. On SoE's time line (0, 0-5, 6-11, 12-17, 18-22) the image Terranigma shows for most of each
# stretch: wind-up, wind-up, release (with the bone leaving, Terranigma's release starts at frame 7), release,
# follow-through (toss images 0, 1, 2 = catalog 3/17 images 0, 1, 3)
STICK_TOSS = (0, 0, 1, 1, 2)


# the sandpit's somersaults run backwards. Terranigma's 3/48 (running jump facing down, images 1-5 = salto 0-4) turns
# forwards; the same images in reverse order turn the head away from the facing direction: a backward somersault. 3/50
# (the same jump facing up) shows Ark from behind and does not fit.
SALTO_SPIT_BACKWARD = True


def salto_spit(i):
    """somersault image of the spit-out at step i (0-4)"""
    return 4 - i if SALTO_SPIT_BACKWARD else i


FALL_INDEX_ID = 0x26   # FALL_1 (animation id, word table $C4:3C92)
FALL_SPIT_PART2 = 25   # = ARK_FALL_PART2 in src/constants.asm
FALL_SPIT_PLAIN = 39   # = ARK_FALL_PLAIN


def fall_spit_script(meta):
    """Ark's own FALL_1 script facing down, meta(key) -> metasprite
    address. The sandpit's rise (SWIRL_EXIT) shows two somersaults; the third runs on into the fall at the rise's
    cadence, then 3/49. SoE's cycle end $53 ($D3 = + yield) restarts a script at its start ($52 entity reset, first
    frame opcode) every 19 frames as in the original (7 + 6 + 5 + 1), so the script has three parts of 19 frames
    each; at every restart src/spin.asm ark_fall_salto moves the pointer to the part to show:
      part 1 (offset 0): somersault 0-3 (5, 4, 5, 4 + the cycle end frame) - first cycle right after the rise
      part 2 (FALL_SPIT_PART2): somersault 4 (5), 3/49 (13 + 1) - second cycle after the rise
      plain (FALL_SPIT_PLAIN): 3/49 with the original cadence 7, 6, 5 + 1 - later, and every other use of FALL_1
    Each part ends like the original with $41 $D3 $21 $2D."""
    def fr(m, hold):  # frame opcode $2B + metasprite, hold n frames, $41 + yield (as the original: $23.. $C1)
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])
    tail = bytes([0x41, 0xD3, 0x21, 0x2D])
    s = [meta(("salto", "S", salto_spit(i))) for i in range(5)]  # in spit-out order
    f = meta(("salto", "S", 5))
    b = bytes([0x52]) + fr(s[0], 5) + fr(s[1], 4) + fr(s[2], 5) + fr(s[3], 4) + tail
    assert len(b) == FALL_SPIT_PART2, len(b)
    b += fr(s[4], 5) + fr(f, 13) + tail
    assert len(b) == FALL_SPIT_PLAIN, len(b)
    return b + fr(f, 7) + fr(f, 6) + fr(f, 5) + tail


TURN_HOLD = 6  # 6 frames per stand image
TURN_ORDER = "SENW"       # a full turn


def turn_script(meta):
    """the fall into the machine on map $46: Ark turns over the stand images
    instead of the somersaults (src/victory.asm sets it for SWIRL_EXIT, FALL_2 and FALL_1 on that map only, so the
    sandpit's spit-out keeps its backward somersaults). Format as victory_script; the cycle end restarts it."""
    def fr(m, hold):
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])
    b = bytes([0x52]) + b"".join(fr(meta(("stand", d, 0)), TURN_HOLD) for d in TURN_ORDER)
    return b + bytes([0x41, 0xD3, 0x21, 0x2D])


FLIP_HOLD = 4  # frames per somersault image; SoE's cycle end restarts the script


def flip_script(meta):
    """the plate on map $69 throws Ark up with
    SWIRL_EXIT or FALL_2; there the somersault runs forwards (catalog order of 3/48, images 1-5), the sandpit keeps its backward ones
    (src/victory.asm selects this script on that map only). Format as turn_script."""
    def fr(m, hold):
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])
    b = bytes([0x52]) + b"".join(fr(meta(("salto", "S", i)), FLIP_HOLD) for i in range(5))
    return b + bytes([0x41, 0xD3, 0x21, 0x2D])


VICTORY_HOLDS = (3, 7)   # wind-up images 1 and 2 of catalog 2/32 (Terranigma's hold bytes); here victory images 0, 1
VICTORY_FIST = (30, 9)   # the fist (image 3): 9 frames of 30 = 270 frames, longer than SoE's pose after a boss (about 240);
                         # 30 is the longest hold ($1F is a 3-byte opcode)


def victory_script(meta):
    """the victory pose after boss fights, wind-up then the fist in the air
    (catalog 2/32 images 1, 2, 3; src/victory.asm sets it instead of SoE's RAISE pose while the boss fanfare plays).
    Format as fall_spit_script: $52, frames $2B + metasprite + hold + $C1, end $41 $D3 $21 $2D (the loop back to the
    wind-up comes only after the fist frames, beyond the pose's time)."""
    def fr(m, hold):
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])
    b = bytes([0x52]) + fr(meta(("victory", "S", 0)), VICTORY_HOLDS[0]) + fr(meta(("victory", "S", 1)), VICTORY_HOLDS[1])
    b += fr(meta(("victory", "S", 2)), VICTORY_FIST[0]) * VICTORY_FIST[1]
    return b + bytes([0x41, 0xD3, 0x21, 0x2D])


FIND_HOLDS = (8, 6, 7, 7)  # Terranigma's "arms over the head" (item 0B):
FIND_SWAPS = 4              # images 0 and 1 (the crouch), then 2 / 3 four times, 3 held
FIND_HELD = (30, 7)         # 7 * 30 = 210 frames held: with the 70 before longer than SoE's pose (about 240)


def find_script(meta):
    """Pose B for important finds, Terranigma's arms over the head
    (catalog 0/30 = kind "overhead", images 0-3) with Terranigma's hold frames; src/victory.asm sets it instead of SoE's
    RAISE pose after the item fanfare (music $78) and for the Diamond Eyes. Format as victory_script."""
    def fr(m, hold):
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])
    o = [meta(("overhead", "S", i)) for i in range(4)]
    b = bytes([0x52]) + fr(o[0], FIND_HOLDS[0]) + fr(o[1], FIND_HOLDS[1])
    b += (fr(o[2], FIND_HOLDS[2]) + fr(o[3], FIND_HOLDS[3])) * FIND_SWAPS
    b += fr(o[3], FIND_HELD[0]) * FIND_HELD[1]
    return b + bytes([0x41, 0xD3, 0x21, 0x2D])


# Ark's death as in Terranigma (catalog 0/15, kind "death" images 0-7). SoE freezes every entity script from the tick
# after the fatal hit (the main loop body skips the entity update while $143C = $FFFF, $8E:E44E) and fades to black;
# src/death.asm shows images 0-6 in that fade by frame count and sets the lying part at the game over. This script
# only replaces the boy's hit script for the fatal hit: SoE's own start of the hit script facing S ($3F2E, $C7:1163)
# up to its first frame (death check $4F: $143C for the boy, the One Up revival is decided before it in src/hit.asm;
# $54, reset $52, $4D, $2E, the hit shadow $2C), then image 0 held.
DEATH_HIT_PREFIX = bytes.fromhex("4F 54 75 00 52 4D 05 00 2E 16 2C 12 0E CA")
DEATH_HIT_SCRIPT_S = 0xC71163
DEATH_LIE_OFFSET = 23          # = ARK_DEATH_LIE - ARK_DEATH_SCRIPT
# $54 ($90:8C09) goes on at its 16-bit operand in the script's own bank when the attacker (+$80) eats (+$10 bit $0100
# and +$16 bit $0040: Carniflower's bite). SoE's operand $0075 is the boy's "eaten" reaction at $C7:0075; copied into
# bank $F2 it read $FF there and ran the CPU into data at $90:BB80. Ark's death does not need that reaction (from the
# next tick on SoE freezes all scripts and src/death.asm shows Ark's images), so the jump goes on at the next opcode
# of his own script: both ways the same death.
DEATH_JUMP_AT = 1              # offset of $54 in DEATH_HIT_PREFIX; its operand follows
DEATH_JUMP_NEXT = 4            # offset of the opcode after $54 and its operand ($52)


def death_prefix(base):
    """DEATH_HIT_PREFIX with the in-bank target of $54 moved into Ark's own script (base + DEATH_JUMP_NEXT)."""
    b = bytearray(DEATH_HIT_PREFIX)
    assert b[DEATH_JUMP_AT] == 0x54 and DEATH_JUMP_NEXT == DEATH_JUMP_AT + 3
    t = (base + DEATH_JUMP_NEXT) & 0xFFFF
    b[DEATH_JUMP_AT + 1:DEATH_JUMP_AT + 3] = bytes([t & 0xFF, t >> 8])
    return bytes(b)


def death_script(meta, base):
    """[SoE's hit start, image 0 held] then at DEATH_LIE_OFFSET [reset $52, image 7 held]; each image is held 255 frames
    ($20) and then shown again (goto $3B in the script's bank), so the script never restarts. Every jump target lies
    inside this script."""
    def held(at, m):
        return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, 0x20, 0xFF, 0xC1, 0x3B, at & 0xFF, (at >> 8) & 0xFF])
    b = death_prefix(base) + held(base + len(DEATH_HIT_PREFIX), meta(("death", "S", 0)))
    assert len(b) == DEATH_LIE_OFFSET, len(b)
    return b + bytes([0x52]) + held(base + DEATH_LIE_OFFSET + 1, meta(("death", "S", 7)))


WFALL_HOLD = 2  # frames per image of 0/19 (Terranigma's hold bytes 2 + 2)
WFALL_HOLDS = (2,) * 8 + (1, 1)   # images 0, 1 in turn: 18 frames + the cycle end frame = 19, the pass of SoE's FALL_1 facing S
                                  # (7 + 6 + 5 + 1); the last image (1) shows 2 frames with that frame, then the restart shows 0
                                  # (measured: with 21-frame passes the waterfall's fall lasted 3 frames longer)
KNEEL_FRAMES = 20       # SoE's KNEEL $C7:33BF: 7 + 8 + 5 frames; the beach's event script waits for the pass
WSIT_IMAGES = 6         # beach: 6 x 2 frames sitting (0/21), then WUP_IMAGES x 2 frames standing up (0/22) = KNEEL_FRAMES
WUP_IMAGES = 4
LAND_CROUCH = (5, 10)  # slide landing: 0/20 image 0 (Terranigma's hold byte 5), then the low crouch (4 frames)
# after the landing SoE's cycle end comes after the whole landing (LAND_FRAMES instead of the stand's 9), so the event
# script's walk starts LAND_FRAMES - 9 = 54 frames later. After the first ground contact only ground poses:
# Terranigma's sitting image 0/21 looks like falling and is not used.
LAND_SIT = 0  # images of 0/21 (2 frames each); 23/24: 16 (32 frames)
# 0/22 (one leg drawn up, toe pointed, arm raised, shown in turn every 2 frames like the fall 0/19) is an airborne
# pose, not getting up; it was the only image after the sitting that is neither standing nor walking. Ark now gets up
# as after sleeping: the low crouch 0/20 image 1, rising through 0/20 image 0 (the order of the boy's bend down, hold,
# rise), then standing; the landing keeps its 63 frames (+54)
LAND_RISE = (6, 4)      # 0/20 image 1, then image 0 (frames)
LAND_STAND = 6          # the stand image before the cycle end (SoE's boy stands 9 frames before his walk)
LAND_FRAMES = sum(LAND_CROUCH) + 2 * LAND_SIT + sum(LAND_RISE) + LAND_STAND
SOE_STAND_FRAMES = 9    # SoE's stand script $C7:11EA after the slide: image 9 frames, then the cycle end
WLAND_LOOP = 5 + 5 * (2 + LAND_SIT + 2 + 1) + 2   # = ARK_WLAND_LOOP - ARK_WLAND_SCRIPT: the part after the cycle end signal
STAND_SHADOW = 0xCA10EB  # the boy's stand shadow (src/shadow.asm ARK_POSE_SHADOW_PTR)


def _fr(m, hold):
    return bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF, hold, 0xC1])


def wfall_script(meta):
    """FALL_1 on the waterfall map $6A and Thraxx' slide $16 shows
    Terranigma's fall with the arms up, catalog 0/19 images 0 and 1 in turn, 2 frames each (src/victory.asm). The scenes do
    not wait for its passes (measured: the slide lasts 239 frames with passes of 19, 21 and 33 frames). No shadow, as SoE's
    FALL_1. Format as turn_script: $52, frames, end $41 $D3 $21 $2D (restart)."""
    imgs = b"".join(_fr(meta(("wfall", "S", i % 2)), h) for i, h in enumerate(WFALL_HOLDS))
    return bytes([0x52]) + imgs + bytes([0x41, 0xD3, 0x21, 0x2D])


def wsit_script(meta):
    """the beach after the waterfall, SoE's KNEEL ($41C2) when the boy wakes up (the event script waits for
    its pass, KNEEL_FRAMES): Ark sits (0/21) and stands up with the arm raised (0/22). Shadow by the pose rule (build.py
    SHADOW_POSE_KINDS). Format as wfall_script."""
    imgs = b"".join(_fr(meta(("wsit", "S", i % 2)), 2) for i in range(WSIT_IMAGES))
    imgs += b"".join(_fr(meta(("wup", "S", i % 2)), 2) for i in range(WUP_IMAGES))
    assert 2 * (WSIT_IMAGES + WUP_IMAGES) == KNEEL_FRAMES
    return bytes([0x52]) + imgs + bytes([0x41, 0xD3, 0x21, 0x2D])


def wland_script(meta, base):
    """The end of Thraxx' slide on map $16. SoE: the event script starts the stand (script command $78, stand image 9
    frames, then the cycle end $53 calls its callback), walks the boy to the right by itself and then gives control
    back.

    Ark lands with Terranigma's landing: 0/20 image 0 for 5 frames, then the low crouch; he gets up as after sleeping
    (0/20 image 1, image 0: LAND_RISE) and stands (LAND_STAND), then the cycle end $41 $D3. SoE's event script waits
    for it, so its walk comes LAND_FRAMES - 9 frames later than after SoE's stand; then the stand image is held (goto
    $3B; the loop address +$03 is set to it) until SoE's walk replaces it. The stand shadow is there from the start."""
    b = bytes([0x52, 0x2C, STAND_SHADOW & 0xFF, (STAND_SHADOW >> 8) & 0xFF, STAND_SHADOW >> 16])
    b += _fr(meta(("squat", "S", 0)), LAND_CROUCH[0]) + _fr(meta(("squat", "S", 1)), LAND_CROUCH[1])
    b += b"".join(_fr(meta(("wsit", "S", i % 2)), 2) for i in range(LAND_SIT))
    b += _fr(meta(("squat", "S", 1)), LAND_RISE[0]) + _fr(meta(("squat", "S", 0)), LAND_RISE[1])
    b += _fr(meta(("stand", "S", 0)), LAND_STAND)
    assert LAND_FRAMES == 31, LAND_FRAMES  # crouch 5 + 10, getting up 6 + 4, standing 6 (+22 frames, before +54)
    b += bytes([0x41, 0xD3])
    assert len(b) == WLAND_LOOP, len(b)
    at = base + len(b)
    st = meta(("stand", "S", 0))
    out = b + bytes([0x2B, st & 0xFF, (st >> 8) & 0xFF, 0x20, 0xFF, 0xC1, 0x3B, at & 0xFF, (at >> 8) & 0xFF])
    assert len(out) <= 0x100, "the landing does not fit its script slot"
    return out


# the range covers the first two parts only: the third part $C9:5D34-$C9:5D63 (frames $D0:3474-$D0:34B9) belongs to
# Vigor's arena, not to the boy, and must keep SoE's images
TELEPORT_SCRIPT = (0xC95CDB, 0xC95D34)     # the boy's TELEPORT_IN ($C9:5CDB) and the boy's second part ($C9:5D08), not Vigor's


def teleport_frames(rom):
    """addresses of the frame opcodes $28 of TELEPORT_IN (metasprites $D0:3432..$D0:351E)"""
    a, e = TELEPORT_SCRIPT
    out = []
    while a < e:
        o = a & 0x3FFFFF
        if rom[o] == 0x28 and rom[o + 2] in (0x34, 0x35):
            out.append(a)
            a += 3
        else:
            a += 1
    return out


def in_place(rom, meta_addr, skip=()):
    """[(pose, 0, dir, frame no, address, yield bit, metasprite address)] like ark_combat.in_place;
    addresses in `skip` (already patched) and scripts outside bank $C7 are left out."""
    out, seen = [], set(skip)
    for pose, pid, idx, recipe in POSES:
        for d, sc in entries(rom, index_of(rom, pid, idx)):
            if sc >> 16 != 0xC7:
                continue
            ops = sba.scan(rom, sc, strict=False)
            for n, ((a, y, _ms), (k, dd, img)) in enumerate(zip(ops, images(recipe, d, len(ops)))):
                if a in seen:
                    continue
                seen.add(a)
                out.append((pose, 0, d or "-", n, a, y, meta_addr[(k, dd, img)]))
    # TELEPORT_IN ($2E, only the boy's id table points here, script $C9:5CDB, not in bank $C7): its frames (opcode
    # $28, bank $D0) are the boy; Ark stands
    for n, a in enumerate(teleport_frames(rom)):
        if a not in seen:
            seen.add(a)
            out.append(("teleport_in", 0, "-", n, a, 0, meta_addr[("stand", "S", 0)]))
    return out


def inventory(rom):
    """[(pose, index, dirs, scripts, frames)] for the documentation."""
    rows = []
    for pose, pid, idx, recipe in POSES:
        i = index_of(rom, pid, idx)
        es = entries(rom, i)
        rows.append((pose, i, len(es), [f"${sc:06X}" for _, sc in es],
                     [len(sba.scan(rom, sc, strict=False)) for _, sc in es], recipe))
    return rows
