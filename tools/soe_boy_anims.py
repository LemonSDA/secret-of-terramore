"""SoE (USA): the boy's animation scripts, their frame opcodes and tile id pools.

Animation sets (stand, walk, run) per weapon set: unarmed from code $8F:92FD; the others from the weapon datasets
($C4:3874 + id, fields +$08/+$0A/+$0C). Each index has 4 direction entries (+0/4/8/12 = N/E/S/W) in the animation
table $C4:0000. Script opcodes and their lengths (including the opcode byte) were measured (interpreter dispatch
$90:80EC/$90:80FC); $2D jumps (end of a linear scan). Frame opcodes $22-$2B (+$80 = yield) set the metasprite.

Combat animations: COMBAT below, (weapon set, index) per kind. Indices from the weapon datasets via $8F:81C9 (+$0E ->
$0A5E, +$10 -> $0A60, +$16 -> $0A6E, +$18 -> $0A66). $90:82D8 picks the attack by the charge +$2E: < 100 % $0A5E, 100
% $0A60 (a normal blow with a full bar), above that $0A62/$0A64 (charged attacks). Dodge $0A6E (+$12 bit $40,
$8F:C1BB); the unarmed set has none. Hit $3F2E for all sets (+$12 bit $08, $8F:C1F0). Cast: $413E for attack formulas
($91:CEFE) and $414E = $0A6C for Heal ($91:CEE9). Set 4 stands for "all sets" where the index is shared. Several
entries share scripts (cast: E/S/W one script); frame_ops() lists every script once (first set and direction). Further
opcode lengths (handlers of the jump table $90:8000): $1F 3 (hold = b + random * a), $3B 3 (goto lo hi in the script's
bank, ends a linear scan like $2D), $43/$44/$51 1, $45/$46 3, $4C 6 (spawn an object: word, dx, dy, dz).

Tile id pools: an Ark animation takes the ids of the boy animation it replaces: all ids in the metasprites of that
animation in all weapon sets and directions, split by namespace (8x8: flags bit 0 clear, source table $D8:0000; 16x16:
bit 0 set, source table $EC:0000). Ids that also occur in a metasprite of a boy animation that is not replaced are
left out.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# (stand, walk, run) animation indices of all weapon sets
SETS = [(0x3EFE, 0x3F0E, 0x3F1E), (0x3F3E, 0x3F4E, 0x3F5E), (0x3FBE, 0x3FCE, 0x3FDE),
        (0x403E, 0x404E, 0x405E), (0x40BE, 0x40CE, 0x40DE), (0x422A, 0x421A, 0x420A)]
KINDS = ("stand", "walk", "run")
# weapon set per index (combat indices below: bone crusher $3F9E, sword $401E, axe $409E, spear $411E,
# bazooka $3EEE; set 0 has no combat animation: no weapon)
SET_NAMES = ("none", "bone", "sword", "axe", "spear", "bazooka")
# combat animations per weapon set (None: the set has no such animation)
COMBAT = {"attack": ((1, 0x3F7E), (2, 0x3FFE), (3, 0x407E), (4, 0x40FE), (5, 0x3EEE)),
          "attack_full": ((1, 0x3F8E), (2, 0x400E), (3, 0x408E), (4, 0x410E), (5, 0x41CA), (5, 0x41DA),
                          (5, 0x41EA)),
          "dodge": ((1, 0x3F6E), (2, 0x3FEE), (3, 0x406E), (4, 0x40EE), (5, 0x41FA)),
          "hit": ((4, 0x3F2E),),
          "cast": ((4, 0x413E), (4, 0x414E)),
          # the charged attacks over 100 % (weapon dataset +$12/+$14, $0A62/$0A64; bone crusher, sword, axe, spear;
          # the bazooka has none of its own). Last in this dict: the script copies of the kinds above keep their slots
          # (tools/ark_motion.py)
          "attack_charged": ((1, 0x3F9E), (1, 0x3FAE), (2, 0x401E), (2, 0x402E), (3, 0x409E), (3, 0x40AE),
                             (4, 0x411E), (4, 0x412E))}
ALL_KINDS = KINDS + tuple(COMBAT)
DIRS = ("N", "E", "S", "W")
# fixed indices used by the boy besides the weapon datasets ($8F:92FD)
EXTRA_INDICES = (0x3F2E, 0x414E, 0x3EAE)
OPLEN = {**{o: 1 for o in range(0x1F)}, 0x1F: 3, 0x20: 2, 0x21: 1, **{o: 3 for o in range(0x22, 0x2C)}, 0x2C: 4,
         0x2E: 2, 0x2F: 2, 0x3F: 3, 0x40: 3, 0x41: 1, 0x42: 2, 0x47: 5, 0x48: 1, 0x4B: 3, 0x4D: 3, 0x4E: 1,
         0x4F: 1, 0x52: 1, 0x53: 1, 0x54: 3, 0x5B: 1,
         0x3B: 3, 0x43: 1, 0x44: 1, 0x45: 3, 0x46: 3, 0x4C: 6, 0x51: 1}
JUMP = 0x2D
GOTO = 0x3B
OP_HITBOX = 0x47
OP_SPAWN = 0x4C


def f(cpu):
    return cpu & 0x3FFFFF


def r16(rom, a):
    return rom[f(a)] | (rom[f(a) + 1] << 8)


def r24(rom, a):
    return r16(rom, a) | (rom[f(a) + 2] << 16)


def scan(rom, script, strict=True):
    """Frame opcodes of a script up to the first jump: [(address, yield bit, metasprite)].
    strict: unknown opcode -> error; otherwise stop there."""
    a, out = script, []
    for _ in range(400):
        b = rom[f(a)]
        op = b & 0x7F
        if op in (JUMP, GOTO):
            return out
        if op not in OPLEN:
            if strict:
                raise ValueError(f"unknown opcode ${b:02X} at ${a:06X} (script ${script:06X})")
            return out
        if 0x22 <= op <= 0x2B:
            out.append((a, b & 0x80, ((op + 0xA8) << 16) | r16(rom, a + 1)))
        a += OPLEN[op]
    raise ValueError(f"no jump in script ${script:06X}")


def scripts(rom, index):
    return [r24(rom, 0xC40000 + index + 4 * k) for k in range(4)]


def kind_scripts(kind, rom):
    """[(set no, dir, script)] of one animation kind; a script shared by several entries once."""
    out, seen = [], set()
    for s, idx in kind_indices(kind):
        for d, sc in zip(DIRS, scripts(rom, idx)):
            if sc not in seen:
                seen.add(sc)
                out.append((s, d, sc))
    return out


def entries(kind, rom):
    """[(set no, dir, script, table entry address)] for every (set, direction) of a kind,
    shared scripts repeated (one per animation table entry)."""
    out = []
    for s, idx in kind_indices(kind):
        out += [(s, d, sc, 0xC40000 + idx + 4 * k) for k, (d, sc) in enumerate(zip(DIRS, scripts(rom, idx)))]
    return out


def kind_indices(kind):
    """[(set no, animation index)] of a kind."""
    if kind in KINDS:
        return [(s, idx[KINDS.index(kind)]) for s, idx in enumerate(SETS)]
    return list(COMBAT[kind])


def frames_detail(rom, script):
    """Frame opcodes of a script with their logic: [{addr, yield, meta, hitbox, spawn}];
    hitbox / spawn = a $47 hit box / $4C object spawn (e.g. the bazooka's shot) follows
    this frame opcode before the next one."""
    a, out = script, []
    for _ in range(400):
        b = rom[f(a)]
        op = b & 0x7F
        if op in (JUMP, GOTO):
            return out
        if op not in OPLEN:
            raise ValueError(f"unknown opcode ${b:02X} at ${a:06X} (script ${script:06X})")
        if 0x22 <= op <= 0x2B:
            out.append({"addr": a, "yield": b & 0x80, "meta": ((op + 0xA8) << 16) | r16(rom, a + 1),
                        "hitbox": False, "spawn": False})
        if op == OP_HITBOX and out:
            out[-1]["hitbox"] = True
        if op == OP_SPAWN and out:
            out[-1]["spawn"] = True
        a += OPLEN[op]
    raise ValueError(f"no jump in script ${script:06X}")


def frame_ops(rom, kind):
    """All frame opcodes of one animation kind: [(set no, dir, frame no, address, yield, metasprite)];
    shared scripts once."""
    out = []
    for s, d, sc in kind_scripts(kind, rom):
        for n, (a, y, ms) in enumerate(scan(rom, sc)):
            out.append((s, d, n, a, y, ms))
    return out


def other_indices(rom):
    idx = set(EXTRA_INDICES)
    for wid in range(0, 0x40, 2):
        p = 0xC40000 | r16(rom, 0xC43874 + wid)
        if 0x3E00 <= r16(rom, p + 8) < 0x4400:
            idx |= {r16(rom, p + k) for k in range(8, 0x1A, 2)}
    replaced = {i for s in SETS for i in s} | {i for v in COMBAT.values() for _, i in v}
    return sorted(i for i in idx - replaced if 0x3E00 <= i < 0x4400)


def metasprite_ids(rom, ms):
    o = f(ms)
    n, first = rom[o], rom[o + 1]
    return [(rom[o + first + 5 * k] & 1, rom[o + first + 5 * k + 3] | (rom[o + first + 5 * k + 4] << 8))
            for k in range(n)]


def pools(rom):
    """{kind: (ids8, ids16)} sorted lists, ids used by not replaced boy animations removed;
    also returns the excluded ids and the number of other metasprites seen."""
    other_ms = set()
    for i in other_indices(rom):
        for sc in scripts(rom, i):
            if 0xC0 <= sc >> 16 <= 0xFF:
                other_ms |= {ms for _, _, ms in scan(rom, sc, strict=False)}
    other8, other16 = set(), set()
    for ms in other_ms:
        for big, i in metasprite_ids(rom, ms):
            (other16 if big else other8).add(i)
    out = {}
    for kind in ALL_KINDS:
        p8, p16 = set(), set()
        for *_, ms in frame_ops(rom, kind):
            for big, i in metasprite_ids(rom, ms):
                (p16 if big else p8).add(i)
        out[kind] = (sorted(p8 - other8), sorted(p16 - other16))
    return out, other8, other16, len(other_ms)


if __name__ == "__main__":
    import json
    rom = (REPO / "roms" / "soe_u.sfc").read_bytes()
    p, o8, o16, n = pools(rom)
    print(json.dumps({k: {"ids8": len(v[0]), "ids16": len(v[1])} for k, v in p.items()}),
          "other boy metasprites", n)
