"""Ark's animation scripts for walking, running and skidding.

Two kinds of scripts, all in fixed slots of ARK_SCRIPT_SLOT bytes from
ARK_SCRIPT_BASE (builder data; the addresses do not depend on Terranigma data):

1. Script copies (slots 0..47: set * 8 + {walk 0, run 1} * 4 + dir):
   the boy's own walk/run scripts of every weapon set and direction, byte for
   byte, with two changes:
     - every frame opcode $22-$2B -> $2B + Ark metasprite (bank hook $90:841A),
       mapped as in the boy's patched scripts (ark_convert frame_map)
     - after the prefix (52 4D xx xx) the shadow opcode 2C ptr24 of the boy's
       stand script of the same set and direction is inserted (the boy's walk
       and run tiles contain his shadow; Ark's Terranigma frames do not)
   Hold times, steps ($42) and the cycle end ($53) stay the boy's, so movement
   driven by scripts ("walk to" in cutscenes, AI when the dog is controlled) is
   exactly the original. The animation table $C4:0000 points the boy's walk/run
   entries to these copies.

2. Display scripts (slots 48..: 48 + (set * 3 + {walk, run, skid}) * 4 + dir):
   no step opcodes (the player's movement is done by the patch's state machine,
   src/main.asm), Terranigma's image cadence and all images:
     prefix 52 4D 04 00 2C ptr24 reset, walk flags, shadow (stand script)
     image 2B lo hi n A1 Ark metasprite, hold n frames ($21 = no-op, + yield)
     suffix 21 D3 21 2D last frame: cycle end ($53), loop ($2D)
   Not $41 as in the boy's scripts: $41 ($90:86A9) moves the entity with step 0
   (terrain pushes such as the desert's sand currents, sprite-system-soe.md
   section 14); the state machine already moves Ark once per frame through the
   same movement code, so $41 would push him twice.
   The suffix takes one frame, so the last image holds one frame less.

4. Combat hold scripts (slots HOLD_SLOT_BASE + set * 4 + dir): prefix, the
   stand shadow, waits and the loop, no frame opcode; src/combat.asm writes Ark's
   metasprite pointer (+$06..+$08) itself every frame (stab, rushing).

3. Combat copies (slots from COMBAT_SLOT_BASE, tools/ark_combat.py):
   the boy's attack and dodge scripts that start with $52 (which clears the
   shadow sprite), copied like 1. with Ark's images and the stand shadow; the
   animation table entries point to them.

Opcodes and lengths: sections 3, 12, 13, 15.
"""
import re
from pathlib import Path

import ark_combat
import ark_poses
import soe_boy_anims

REPO = Path(__file__).resolve().parent.parent
CONSTANTS = REPO / "src" / "constants.asm"
COPY_KINDS = ("walk", "run")
DISPLAY_KINDS = ("walk", "run", "skid")
OP_FRAME, OP_SHADOW, OP_STEP, OP_NOP_YIELD, OP_END, OP_NOP, OP_LOOP = 0x2B, 0x2C, 0x42, 0x41, 0x53, 0x21, 0x2D
YIELD = 0x80
DISPLAY_PREFIX = bytes([0x52, 0x4D, 0x04, 0x00])
COMBAT_SLOT_BASE = 120  # after the display scripts (48 + 6 sets x 3 kinds x 4 directions)
# the first 48 combat copies in the second region from this slot (slots 0..31: the charged attacks, 32:
# ARK_FALL_SCRIPT)
COMBAT2_MOVED_SLOT = 33
# combat hold scripts (6 sets x 4 directions), after the 48 combat copies; = ARK_HOLD_SLOT_BASE in src/constants.asm
# (checked in build_scripts)
HOLD_SLOT_BASE = 168
HOLD_WAITS = 56         # waits of 31 frames + yield before the loop (about 30 s, fills the slot)


def constants():
    """ARK_* = value lines of src/constants.asm ($hex or decimal)."""
    out = {}
    for line in CONSTANTS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*(ARK_\w+)\s*=\s*(\$[0-9A-Fa-f]+|\d+)", line)
        if m:
            v = m.group(2)
            out[m.group(1)] = int(v[1:], 16) if v.startswith("$") else int(v)
    return out


def stand_shadow(rom, set_no, d):
    """Operand of the shadow opcode $2C in the boy's stand script (24-bit pointer)."""
    sc = soe_boy_anims.scripts(rom, soe_boy_anims.SETS[set_no][0])[soe_boy_anims.DIRS.index(d)]
    a = sc
    for _ in range(40):
        b = rom[soe_boy_anims.f(a)]
        if b & 0x7F == OP_SHADOW:
            return soe_boy_anims.r24(rom, a + 1)
        a += soe_boy_anims.OPLEN[b & 0x7F]
    raise SystemExit(f"no shadow opcode in stand script {sc:06X}")


def shadow_op(ptr):
    return bytes([OP_SHADOW, ptr & 0xFF, (ptr >> 8) & 0xFF, ptr >> 16])


def copy_script(rom, script, shadow, meta_for_frame):
    """Boy script with Ark frames and the shadow opcode after the 4-byte prefix."""
    out = bytearray()
    a, n = script, 0
    for _ in range(400):
        b = rom[soe_boy_anims.f(a)]
        op = b & 0x7F
        length = soe_boy_anims.OPLEN.get(op, 1)
        if op == soe_boy_anims.GOTO:
            raise SystemExit(f"script {script:06X}: goto $3B cannot be copied")
        if 0x22 <= op <= 0x2B:
            meta = meta_for_frame(n)
            out += bytes([OP_FRAME | (b & YIELD), meta & 0xFF, (meta >> 8) & 0xFF])
            n += 1
        else:
            out += rom[soe_boy_anims.f(a):soe_boy_anims.f(a) + length]
        if op == 0x4D and a - script == 1:  # after the prefix 52 4D xx xx
            out += shadow_op(shadow)
        if op == OP_LOOP:
            return bytes(out)
        a += length
    raise SystemExit(f"no loop in script {script:06X}")


def display_script(metas, hold, shadow):
    out = bytearray(DISPLAY_PREFIX + shadow_op(shadow))
    for i, meta in enumerate(metas):
        n = hold - 1 if i == len(metas) - 1 else hold
        out += bytes([OP_FRAME, meta & 0xFF, (meta >> 8) & 0xFF])
        if n:
            out += bytes([n, OP_NOP | YIELD])
    out += bytes([OP_NOP, OP_END | YIELD, OP_NOP, OP_LOOP])
    return bytes(out)


def hold_script(shadow, first):
    """combat hold script: prefix, shadow (stand script), stab image 0 (the reset $52
    clears the metasprite pointer in the frame the script starts), then only waits and the loop:
    the patch's combat code (src/combat.asm) sets Ark's metasprite itself every frame."""
    out = bytearray(DISPLAY_PREFIX + shadow_op(shadow))
    out += bytes([OP_FRAME, first & 0xFF, (first >> 8) & 0xFF])
    out += bytes([0x1F, OP_NOP | YIELD]) * HOLD_WAITS
    out += bytes([OP_NOP, OP_END | YIELD, OP_NOP, OP_LOOP])
    return bytes(out)


def hold_slot(set_no, d):
    return HOLD_SLOT_BASE + set_no * 4 + soe_boy_anims.DIRS.index(d)


def frame_opcodes(data, whole=False):
    """Offsets of the $2B frame opcodes in a generated script (linear scan up to the first loop; whole: over all
    parts of a script whose parts each end with a loop, tools/ark_poses.py fall_spit_script)."""
    a, out = 0, []
    while a < len(data):
        op = data[a] & 0x7F
        if op == OP_LOOP and not whole:
            break
        if op == OP_FRAME:
            out.append(a)
        a += 1 if op == OP_LOOP else soe_boy_anims.OPLEN[op]
    return out


def display_slot(set_no, kind, d):
    return 48 + (set_no * len(DISPLAY_KINDS) + DISPLAY_KINDS.index(kind)) * 4 + soe_boy_anims.DIRS.index(d)


def build_scripts(rom, meta_addr, frame_map, c=None):
    """{("copy"|"display", kind, set, dir): (address, bytes, table entry address or None)}."""
    c = c or constants()
    base, slot_size = c["ARK_SCRIPT_BASE"], c["ARK_SCRIPT_SLOT"]
    hold = {"walk": c["ARK_WALK_HOLD"], "run": c["ARK_RUN_HOLD"], "skid": c["ARK_SKID_HOLD"]}
    out = {}
    for s, idx in enumerate(soe_boy_anims.SETS):
        for k, kind in enumerate(COPY_KINDS):
            index = idx[soe_boy_anims.KINDS.index(kind)]
            for di, (d, sc) in enumerate(zip(soe_boy_anims.DIRS, soe_boy_anims.scripts(rom, index))):
                data = copy_script(rom, sc, stand_shadow(rom, s, d),
                                   lambda n, kind=kind, d=d: meta_addr[frame_map[(kind, d, n)]])
                slot = s * 8 + k * 4 + di
                out[("copy", kind, s, d)] = (base + slot * slot_size, data, 0xC40000 + index + 4 * di)
        for kind in DISPLAY_KINDS:
            for d in soe_boy_anims.DIRS:
                metas = [meta_addr[key] for key in sorted(k2 for k2 in meta_addr if k2[0] == kind and k2[1] == d)]
                data = display_script(metas, hold[kind], stand_shadow(rom, s, d))
                out[("display", kind, s, d)] = (base + display_slot(s, kind, d) * slot_size, data, None)
    assert c["ARK_HOLD_SLOT_BASE"] == HOLD_SLOT_BASE, "ARK_HOLD_SLOT_BASE differs from tools/ark_motion.py"
    for s in range(len(soe_boy_anims.SETS)):
        for d in soe_boy_anims.DIRS:
            out[("hold", "combat", s, d)] = (base + hold_slot(s, d) * slot_size, hold_script(stand_shadow(rom, s, d), meta_addr[("stab", d, 0)]), None)
    base2 = c["ARK_SCRIPT2_BASE"]
    for i, (kind, s, d, sc, entry) in enumerate(ark_combat.copies(rom)):
        fd = soe_boy_anims.frames_detail(rom, sc)
        imgs = ark_combat.images(kind, fd, s)
        kinds = ark_combat.frame_kinds(kind, fd, s)  # throw pose after the spear spawn
        dd = ark_combat.ark_dir(kind, d)
        data = copy_script(rom, sc, stand_shadow(rom, s, d),
                           lambda n, imgs=imgs, kinds=kinds, dd=dd: meta_addr[(kinds[n], dd, imgs[n])])
        # the region in bank $F0 is full after 48 copies; further copies (the charged attacks) go to the second region
        # ARK_SCRIPT2_BASE, ARK_SCRIPT2_SLOT bytes per slot. the first 48 copies moved from slots 120..167 of the
        # first region to slots COMBAT2_MOVED_SLOT.. of the second region (enlarged to 32 KiB); SoE reaches them only
        # through the animation table entries, so their address is free. Slots 120..167 of the first region stay free
        # for scripts the patch's code addresses in bank $F0.
        n_first = HOLD_SLOT_BASE - COMBAT_SLOT_BASE
        slot2 = COMBAT2_MOVED_SLOT + i if i < n_first else i - n_first
        addr = base2 + slot2 * c["ARK_SCRIPT2_SLOT"]
        out[("combat", kind, s, d, f"{entry:06X}")] = (addr, data, entry)
    # FALL_1 facing down -> Ark's own script (third somersault of the sandpit's spit-out), slot 32 of the second
    # region
    assert c["ARK_FALL_SCRIPT"] == base2 + 32 * c["ARK_SCRIPT2_SLOT"], "ARK_FALL_SCRIPT is not slot 32"
    assert (c["ARK_FALL_PART2"], c["ARK_FALL_PLAIN"]) == (ark_poses.FALL_SPIT_PART2, ark_poses.FALL_SPIT_PLAIN),         "ARK_FALL_PART2 / ARK_FALL_PLAIN differ from tools/ark_poses.py"
    fall = ark_poses.index_of(rom, ark_poses.FALL_INDEX_ID, None)
    out[("pose", "fall_1_spit", 0, "S")] = (c["ARK_FALL_SCRIPT"],
                                             ark_poses.fall_spit_script(lambda k: meta_addr[k]),
                                             0xC40000 + fall + 4 * soe_boy_anims.DIRS.index("S"))
    # the victory pose after boss fights, slot 81 of the second region (src/victory.asm)
    assert c["ARK_VICTORY_SCRIPT"] == base2 + 81 * c["ARK_SCRIPT2_SLOT"], "ARK_VICTORY_SCRIPT is not slot 81"
    out[("pose", "victory", 0, "S")] = (c["ARK_VICTORY_SCRIPT"], ark_poses.victory_script(lambda k: meta_addr[k]), None)
    # Pose B for important finds, slot 82 of the second region (src/victory.asm)
    assert c["ARK_FIND_SCRIPT"] == base2 + 82 * c["ARK_SCRIPT2_SLOT"], "ARK_FIND_SCRIPT is not slot 82"
    out[("pose", "find", 0, "S")] = (c["ARK_FIND_SCRIPT"], ark_poses.find_script(lambda k: meta_addr[k]), None)
    # turning on the stand images on map $46, slot 83 (src/victory.asm)
    assert c["ARK_TURN_SCRIPT"] == base2 + 83 * c["ARK_SCRIPT2_SLOT"], "ARK_TURN_SCRIPT is not slot 83"
    out[("pose", "turn", 0, "S")] = (c["ARK_TURN_SCRIPT"], ark_poses.turn_script(lambda k: meta_addr[k]), None)
    # forward somersaults on the plate of map $69, slot 84 (src/victory.asm)
    assert c["ARK_FLIP_SCRIPT"] == base2 + 84 * c["ARK_SCRIPT2_SLOT"], "ARK_FLIP_SCRIPT is not slot 84"
    out[("pose", "flip", 0, "S")] = (c["ARK_FLIP_SCRIPT"], ark_poses.flip_script(lambda k: meta_addr[k]), None)
    # Ark's death as in Terranigma, slot 85 of the second region (src/death.asm)
    assert c["ARK_DEATH_SCRIPT"] == base2 + 85 * c["ARK_SCRIPT2_SLOT"], "ARK_DEATH_SCRIPT is not slot 85"
    assert c["ARK_DEATH_LIE"] == c["ARK_DEATH_SCRIPT"] + ark_poses.DEATH_LIE_OFFSET, "ARK_DEATH_LIE differs from tools/ark_poses.py"
    hit_s = soe_boy_anims.r24(rom, 0xC40000 + 0x3F2E + 4 * soe_boy_anims.DIRS.index("S"))
    pre = ark_poses.DEATH_HIT_PREFIX
    assert hit_s == ark_poses.DEATH_HIT_SCRIPT_S and rom[soe_boy_anims.f(hit_s):soe_boy_anims.f(hit_s) + len(pre)] == pre, \
        "the boy's hit script facing S does not start with DEATH_HIT_PREFIX"
    out[("pose", "death", 0, "S")] = (c["ARK_DEATH_SCRIPT"], ark_poses.death_script(lambda k: meta_addr[k], c["ARK_DEATH_SCRIPT"]), None)
    # the fall on the waterfall and the slide, slot 86 of the second region (src/victory.asm, src/fall.asm)
    assert c["ARK_WFALL_SCRIPT"] == base2 + 86 * c["ARK_SCRIPT2_SLOT"], "ARK_WFALL_SCRIPT is not slot 86"
    out[("pose", "wfall", 0, "S")] = (c["ARK_WFALL_SCRIPT"], ark_poses.wfall_script(lambda k: meta_addr[k]), None)
    assert c["ARK_WSIT_SCRIPT"] == base2 + 87 * c["ARK_SCRIPT2_SLOT"], "ARK_WSIT_SCRIPT is not slot 87"
    out[("pose", "wsit", 0, "S")] = (c["ARK_WSIT_SCRIPT"], ark_poses.wsit_script(lambda k: meta_addr[k]), None)
    assert c["ARK_WLAND_SCRIPT"] == base2 + 88 * c["ARK_SCRIPT2_SLOT"], "ARK_WLAND_SCRIPT is not slot 88"
    assert c["ARK_WLAND_LOOP"] == c["ARK_WLAND_SCRIPT"] + ark_poses.WLAND_LOOP, "ARK_WLAND_LOOP differs from tools/ark_poses.py"
    out[("pose", "wland", 0, "S")] = (c["ARK_WLAND_SCRIPT"], ark_poses.wland_script(lambda k: meta_addr[k], c["ARK_WLAND_SCRIPT"]), None)
    # the clone's slider and slicer, slots 89-112 of the second region, several slots each (src/clone.asm addresses
    # them; tools/ark_clone_attack.py)
    import ark_clone_attack
    assert c["ARK_CLONE_SLIDER"] == base2 + 89 * c["ARK_SCRIPT2_SLOT"], "ARK_CLONE_SLIDER is not slot 89"
    multi = {}
    for (kind, d), (addr, data) in ark_clone_attack.scripts(lambda k: meta_addr[k], c).items():
        out[("clone", kind, 0, d)] = (addr, data, None)
        multi[("clone", kind, 0, d)] = (ark_clone_attack.SLIDER_SLOTS if kind == "slider" else ark_clone_attack.SLICER_SLOTS) * c["ARK_SCRIPT2_SLOT"]
    for key, (addr, data, _) in out.items():
        size = multi.get(key) or (c["ARK_SCRIPT2_SLOT"] if addr >= base2 else slot_size)
        if len(data) > size:
            raise SystemExit(f"script {key}: {len(data)} bytes > slot")
        in1 = base <= addr and addr + slot_size <= base + c["ARK_SCRIPT_SIZE"]
        in2 = base2 <= addr and addr + size <= base2 + c["ARK_SCRIPT2_SIZE"]
        if not (in1 or in2):
            raise SystemExit("script region too small")
    return out
