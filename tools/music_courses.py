"""Courses inside a note (vibrato, volume ramps, trills) for SoE's sound driver, the builder's side.

The code for the sound CPU is our own small extension (its assembly source is not in this repository). This module
keeps its assembled bytes (BLOB, assembled for sound RAM address 0) with the list of the words that hold an address of
the block (RELOC) and the places of the address the block jumps on to after its `unhook` (NEXT_LO, NEXT_HI): the
user's builder needs no assembler. The list of a music group whose recipe has `courses = ...` (tools/m6_boss.py)
uploads block(base, next) and writes hooks(base).

  python tools/music_courses.py make    developers only: assemble the source and print BLOB, RELOC, NEXT_LO, NEXT_HI,
  CMD, UNHOOK
  python tools/music_courses.py check   developers only: the stored bytes are what the source assembles to, at three
  addresses

Track commands: E8 00 d s t (vibrato), E8 00 n $80|p f (trill), E8 01 w n lo hi (ramp from the full level), E8 02 a w
n lo hi. No course moves while Ark's effect player is busy ($2B90/$2B91).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src" / "courses_spc.asm"
ASAR = Path.home() / ".local" / "bin" / "asar.exe"

PASS_MS = 20.0                  # SoE's voice loop (timer 0)
FULL = 0xFE                     # the volume factor the code writes at a keyed note start ($FF is SoE's "a note began")
# the hooks in SoE's driver and what the base list leaves there
HOOK_TICK = 0x0746              # operand of $0745 CALL $0811 -> the block's first byte
HOOK_CMD = 0x1C83               # table entry of command $E8 ($0000 in SoE) -> the block's cmd
HOOK_LOAD = 0x0787              # operand of $0786 CALL (Ark's vm_load in the game, $0D01 in SoE) -> the block's unhook
SOE_VOICES = 0x0811
# the smarter voice choice for Ark's tones. The list of a group whose piece has it (tools/m6_boss.py ALLOC_MUSIC)
# uploads alloc_block(...) into the group's free sound RAM and writes the hooks of alloc_records(...)
HOOK_ALLOC = 0x0D81             # operand of SoE's effect start $0D80 CALL $0E37 -> the allocator
ALLOC_SRC = REPO / "src" / "voice_alloc_spc.asm"
FIXED = (0x24BE, 50)            # a part of the state: bytes no list writes and SoE's driver never addresses; the group's list clears them
ARK_ACT = 0x2B90                # Ark's effect player busy, 2 bytes (src/constants.asm ARK_SPC_VARS, the base list's record of the player):
                                # the block halts while one is set, so a group with courses must keep them (tools/m6_boss.py checks)
TRILL = 0x80                    # bit 7 of the phase step: the trill form of E8 00 (the vibrato's step stays 1-127)
# the block's own state, its last bytes (src/courses_spc.asm rFrac, rWait, rCount, rLo, rHi: 8 each; tPitch, aMask,
# tMask): the list uploads them as 0 and the tick writes them while the piece plays. `check` asserts that they are 0
# in BLOB.
STATE_TAIL = 5 * 8 + 3


def state_ranges(base):
    """[(start, end)] of the sound RAM bytes the block at `base` writes while it runs: FIXED and the block's state tail"""
    return [(FIXED[0], FIXED[0] + FIXED[1]), (base + len(BLOB) - STATE_TAIL, base + len(BLOB))]

# written by `make` (do not edit by hand)
BLOB = bytes.fromhex("e5902b05912bd005e54802d0035f1108c54902cd070c4902904ff527063032fdf6d100750f02d029f6920368ffd043e800d5d624d5de24f5e6249cd00ff51f02d69203e800d51f02e8022f07e8fed69203e800d5e624f5e62415be24d00bf5170248ff254802c548021de54902d0a65f1108f5e6246802d02af52702f0069cd527022f1f60f51f02953702d51f02f69203953f02d69203f52f029cd52f02d003d5e624f5be24f0aef5c6243066f5d62475ce24b006bcd5d6242faeccee2460f5de2495c624d5de241c100248ffc5ef24f5be24fde5ef24cfccef243f8801e5ef24cfccef243f8201f5de24301160f5ee0285ef24d65b01f5020388002f0f80f5ee02a5ef24d65b01f50203a800d65c015f6900f5d624bc088075c624287f9054f5de2475ce24b052bcd5de24ccee243f8201f5ee02d65b01f50203d65c01f5de245c902e6d3f8801f5be24cfc5ef24cc47024c47026cef244c47026cef24ee60f65b0185ef24d65b01f65c01854702d65c01e800d5d6245f6900e800d5be245f6900e5ee241cfd6fecee24f63b01c54702f633011c2c47021c2c4702ec47026f3f351afdd0203f351ad5ce243f351ad5c6243f351ad5be24f009f51702054802c548025f6218e8fedcf0033f351ad51f023f351ad527023f351ad52f023f351ad537023f351ad53f02e801d5e6242fcae811c54607e808c54707e800c5831cc5841ce800c58707e800c588075f00008081828384858687010204081020408000000000000000000000000000000000000000000000000000000000000000000000000000000000000000")
RELOC = (9, 17, 22, 36, 62, 70, 95, 100, 103, 107, 122, 128, 134, 137, 140, 146, 152, 156, 220, 230, 273, 304, 326, 336, 339, 345, 365, 376, 384, 399, 406, 410, 413, 443, 446, 449, 463, 469, 475, 481, 487)
NEXT_LO = (515, 525)
NEXT_HI = (520, 526)
CMD = 416
UNHOOK = 496
ALLOC_BLOB = bytes.fromhex("e474685a9022e44f28ffc44f8d07f640005df5f507244ff006f46cd00ed851dc10ecf8511010cd075f370e10f2f51b01685ab0e92fe9f5f507c451e450d4116f0001020304050607e837c5810de80ec5820de800c58707e800c588075f0000")
ALLOC_RELOC = (15,)
ALLOC_NEXT_LO = (83, 93)
ALLOC_NEXT_HI = (88, 94)
ALLOC_ALLOW_AT = 9
ALLOC_UNHOOK = 72
ALLOC_ORDER = 64
ALLOC_GAP = {0x0A: (0xC7FE, 0xC84B)}  # part A where the group's main gap has no room: the desert's 77 bytes $C7FE-$C84A


def assemble(base, nxt):
    """the block assembled by asar for the sound RAM address `base`, jumping on to `nxt` after its unhook"""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "courses.bin"
        r = subprocess.run([str(ASAR), f"-DCOURSES_BASE=${base:04X}", f"-DCOURSES_NEXT=${nxt:04X}", str(SRC), str(out)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not out.exists():
            raise SystemExit("music_courses: asar failed:\n" + r.stdout + r.stderr)
        return out.read_bytes()


def derive():
    """(blob for address 0, relocation offsets, offsets of the next address' low bytes, of its high bytes)"""
    a = assemble(0x4000, 0x1234)
    b = assemble(0x5123, 0x1234)
    c = assemble(0x4000, 0xABCD)
    if not len(a) == len(b) == len(c):
        raise SystemExit("music_courses: the block's length depends on its address")
    reloc, i = [], 0
    while i < len(a):
        if a[i] != b[i]:
            wa, wb = a[i] | a[i + 1] << 8, b[i] | b[i + 1] << 8
            if (wb - wa) & 0xFFFF != 0x1123:
                raise SystemExit(f"music_courses: byte {i} depends on the address, but not as a word")
            reloc.append(i)
            i += 2
        else:
            i += 1
    lo = [i for i in range(len(a)) if a[i] != c[i] and a[i] == 0x34 and c[i] == 0xCD]
    hi = [i for i in range(len(a)) if a[i] != c[i] and a[i] == 0x12 and c[i] == 0xAB]
    if len(lo) + len(hi) != sum(1 for i in range(len(a)) if a[i] != c[i]) or set(lo + hi) & {x for r in reloc for x in (r, r + 1)}:
        raise SystemExit("music_courses: the next address is used in a way the relocation does not know")
    blob = bytearray(a)
    for i in reloc:
        w = ((a[i] | a[i + 1] << 8) - 0x4000) & 0xFFFF
        blob[i], blob[i + 1] = w & 0xFF, w >> 8
    for i in lo + hi:
        blob[i] = 0
    # the last four bytes are the source's directory: the offsets of cmd and unhook
    n = len(blob) - 4
    if any(i >= n - 1 for i in reloc) or any(i >= n for i in lo + hi):
        raise SystemExit("music_courses: the directory depends on an address")
    cmd, unhook = blob[n] | blob[n + 1] << 8, blob[n + 2] | blob[n + 3] << 8
    return bytes(blob[:n]), tuple(reloc), tuple(lo), tuple(hi), cmd, unhook


def block(base, nxt):
    """the bytes of the block for the sound RAM address `base`"""
    if not BLOB:
        raise SystemExit("music_courses: no assembled block (python tools/music_courses.py make)")
    out = bytearray(BLOB)
    for i in RELOC:
        w = ((out[i] | out[i + 1] << 8) + base) & 0xFFFF
        out[i], out[i + 1] = w & 0xFF, w >> 8
    for i in NEXT_LO:
        out[i] = nxt & 0xFF
    for i in NEXT_HI:
        out[i] = nxt >> 8
    return bytes(out)


def alloc_assemble(base, nxt, allow=0xFF):
    """src/voice_alloc_spc.asm assembled by asar for `base`, jumping on to `nxt` after its unhook, with the mask `allow`"""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "alloc.bin"
        r = subprocess.run([str(ASAR), f"-DALLOC_BASE=${base:04X}", f"-DALLOC_NEXT=${nxt:04X}", f"-DALLOC_ALLOW=${allow:02X}",
                            str(ALLOC_SRC), str(out)], capture_output=True, text=True)
        if r.returncode != 0 or not out.exists():
            raise SystemExit("music_courses: asar failed (voice_alloc_spc.asm):\n" + r.stdout + r.stderr)
        return out.read_bytes()


def alloc_derive():
    """(blob for address 0 with mask $FF, relocation offsets, next low, next high, offset of the mask, unhook, order)"""
    a = alloc_assemble(0x4000, 0x1234)
    b = alloc_assemble(0x5123, 0x1234)
    c = alloc_assemble(0x4000, 0xABCD)
    m = alloc_assemble(0x4000, 0x1234, 0x5A)
    if not len(a) == len(b) == len(c) == len(m):
        raise SystemExit("music_courses: the allocator's length depends on its address")
    reloc, i = [], 0
    while i < len(a):
        if a[i] != b[i]:
            if ((b[i] | b[i + 1] << 8) - (a[i] | a[i + 1] << 8)) & 0xFFFF != 0x1123:
                raise SystemExit(f"music_courses: allocator byte {i} depends on the address, but not as a word")
            reloc.append(i)
            i += 2
        else:
            i += 1
    lo = [i for i in range(len(a)) if a[i] != c[i] and a[i] == 0x34 and c[i] == 0xCD]
    hi = [i for i in range(len(a)) if a[i] != c[i] and a[i] == 0x12 and c[i] == 0xAB]
    mk = [i for i in range(len(a)) if a[i] != m[i]]
    if len(lo) + len(hi) != sum(1 for i in range(len(a)) if a[i] != c[i]) or len(mk) != 1 or a[mk[0]] != 0xFF:
        raise SystemExit("music_courses: the allocator uses the next address or the mask in a way this file does not know")
    blob = bytearray(a)
    for i in reloc:
        w = ((a[i] | a[i + 1] << 8) - 0x4000) & 0xFFFF
        blob[i], blob[i + 1] = w & 0xFF, w >> 8
    for i in lo + hi:
        blob[i] = 0
    n = len(blob) - 4
    order, unhook = blob[n] | blob[n + 1] << 8, blob[n + 2] | blob[n + 3] << 8
    # part A = alloc + order (the relocated words), part B = unhook (only the next address): B may lie anywhere
    if any(i >= order - 1 for i in reloc) or order + 8 != unhook or any(i < unhook for i in lo + hi):
        raise SystemExit("music_courses: the allocator's directory is not as this file expects it")
    return bytes(blob[:n]), tuple(reloc), tuple(lo), tuple(hi), mk[0], unhook, order


def alloc_block(base, nxt, allow, order):
    """the allocator's bytes (parts A and B together) for part A at `base`: jumps on to `nxt`, mask `allow` (the voices Ark's
    tones may take), `order` (8 voices; of the free ones the first in this order wins)"""
    if len(order) != 8 or sorted(order) != list(range(8)):
        raise SystemExit(f"music_courses: allocator order {order} is not the eight voices")
    out = bytearray(ALLOC_BLOB)
    for i in ALLOC_RELOC:
        w = ((out[i] | out[i + 1] << 8) + base) & 0xFFFF
        out[i], out[i + 1] = w & 0xFF, w >> 8
    for i in ALLOC_NEXT_LO:
        out[i] = nxt & 0xFF
    for i in ALLOC_NEXT_HI:
        out[i] = nxt >> 8
    out[ALLOC_ALLOW_AT] = allow & 0xFF
    out[ALLOC_ORDER:ALLOC_ORDER + 8] = bytes(order)
    return bytes(out)


def alloc_records(base, base_b, nxt, allow, order, end_a=None):
    """[(bytes, sound RAM address)]: part A at `base`, part B (unhook) at `base_b` (None: right behind A) and the two hooks
    ($0D81 -> alloc, $0787 -> unhook). end_a: part A padded with zeros up to there (its whole gap: the effect guard's ranges of
    the list on both sides then merge, tools/fx_guard.py)"""
    b = alloc_block(base, nxt, allow, order)
    if base_b is None or base_b == base + ALLOC_UNHOOK:
        parts, base_b = [(b, base)], base + ALLOC_UNHOOK
    else:
        a_ = b[:ALLOC_UNHOOK]
        if end_a is not None:
            if end_a < base + len(a_):
                raise SystemExit("music_courses: part A of the allocator does not fit its gap")
            a_ += bytes(end_a - base - len(a_))
        parts = [(a_, base), (b[ALLOC_UNHOOK:], base_b)]
    return parts + [(base.to_bytes(2, "little"), HOOK_ALLOC), (base_b.to_bytes(2, "little"), HOOK_LOAD)]


def records(base, nxt):
    """[(bytes, sound RAM address)] for the group's list: the block, the cleared fixed bytes and the three hooks"""
    out = [(block(base, nxt), base), (bytes(FIXED[1]), FIXED[0])]
    for at, off in ((HOOK_TICK, 0), (HOOK_CMD, CMD), (HOOK_LOAD, UNHOOK)):
        out.append(((base + off).to_bytes(2, "little"), at))
    return out


def vibrato(delay, rate, depth, tn_tick_ms):
    """(d, s, t) of command E8 00 for a vibrato setting of Terranigma (delay in ticks of the piece, rate, depth), by the
    measured law: one swing lasts 256 / rate ticks of the piece, the depth is 0.37 cents per unit. None: a setting the
    extension does not play (depth above 240 = semitones: a drum's fall)"""
    if not rate or not depth or depth > 240:
        return None
    period_ms = 256.0 / rate * tn_tick_ms
    s = max(1, min(TRILL - 1, int(round(256.0 * PASS_MS / period_ms))))  # bit 7 means a trill
    d = max(0, min(255, int(round(delay * tn_tick_ms / PASS_MS))))
    ratio = 2 ** (0.37 * depth / 1200.0) - 1
    t = max(1, min(255, int(round(ratio * (1 << 22) / 127.0))))
    return d, s, t


def trill(changes, passes, semitones):
    """(d, s, t) of command E8 00 for a trill: `changes` changes between the note's tone
    and the tone `semitones` above it, one every `passes` passes of 20 ms (the first one `passes` after the keyed note)"""
    if not 1 <= changes <= 255 or not 1 <= passes < TRILL or not 1 <= semitones <= 3:
        raise SystemExit(f"music_courses: trill of {changes} changes, {passes} passes, {semitones} semitones is outside the command's range")
    return changes, TRILL | passes, int(round((2 ** (semitones / 12.0) - 1) * 256))


def ramp(start, end, wait, count):
    """the bytes of a ramp command: the factor runs from `start` to `end` (1-FULL) over `count` passes after `wait` passes.
    Returns (bytes, the factor the code ends on)"""
    start, end = max(1, min(FULL, int(start))), max(1, min(FULL, int(end)))
    wait, count = max(0, min(255, int(wait))), max(1, min(255, int(count)))
    step = int(((end - start) * 256) / count)                  # towards zero: the ramp never passes its end
    acc = start * 256
    for _ in range(count):
        acc += step
    last = acc >> 8
    if not 1 <= last <= FULL:
        raise SystemExit(f"music_courses: ramp {start} -> {end} in {count} passes ends on {last}")
    tail = bytes([wait, count, step & 0xFF, (step >> 8) & 0xFF])
    return (bytes([0xE8, 0x01]) if start == FULL else bytes([0xE8, 0x02, start])) + tail, last


def vibrato_bytes(dst):
    return bytes([0xE8, 0x00, dst[0], dst[1], dst[2]]) if dst else bytes([0xE8, 0x00, 0, 0, 0])


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("make", "check"):
        raise SystemExit(__doc__)
    blob, reloc, lo, hi, cmd, unhook = derive()
    if sys.argv[1] == "make":
        print(f'BLOB = bytes.fromhex("{blob.hex()}")')
        print(f"RELOC = {reloc}")
        print(f"NEXT_LO = {lo}")
        print(f"NEXT_HI = {hi}")
        print(f"CMD = {cmd}")
        print(f"UNHOOK = {unhook}")
        print(f"# {len(blob)} bytes")
        ab, ar, alo, ahi, amk, aun, aor = alloc_derive()
        print(f'ALLOC_BLOB = bytes.fromhex("{ab.hex()}")')
        print(f"ALLOC_RELOC = {ar}")
        print(f"ALLOC_NEXT_LO = {alo}")
        print(f"ALLOC_NEXT_HI = {ahi}")
        print(f"ALLOC_ALLOW_AT = {amk}")
        print(f"ALLOC_UNHOOK = {aun}")
        print(f"ALLOC_ORDER = {aor}")
        print(f"# allocator {len(ab)} bytes")
        return
    bad = []
    if alloc_derive() != (ALLOC_BLOB, ALLOC_RELOC, ALLOC_NEXT_LO, ALLOC_NEXT_HI, ALLOC_ALLOW_AT, ALLOC_UNHOOK, ALLOC_ORDER):
        bad.append("the stored allocator is not what src/voice_alloc_spc.asm assembles to (run make)")
    else:
        for base, nxt, allow in ((0xC6E0, 0x2502, 0xF5), (0x9001, 0x0D01, 0x6D)):
            ref = bytearray(alloc_assemble(base, nxt, allow)[:-4])
            ref[ALLOC_ORDER:ALLOC_ORDER + 8] = bytes((7, 6, 5, 4, 3, 2, 1, 0))
            if alloc_block(base, nxt, allow, (7, 6, 5, 4, 3, 2, 1, 0)) != bytes(ref):
                bad.append(f"alloc_block({base:04X}, {nxt:04X}) differs from the assembler's")
    if (blob, reloc, lo, hi, cmd, unhook) != (BLOB, tuple(RELOC), tuple(NEXT_LO), tuple(NEXT_HI), CMD, UNHOOK):
        bad.append("the stored block is not what src/courses_spc.asm assembles to (run make)")
    else:
        for base, nxt in ((0xC6E0, 0x2502), (0x9001, 0x0D01), (0x3FFF, 0xFFFE)):
            if block(base, nxt) != assemble(base, nxt)[:-4]:
                bad.append(f"block({base:04X}, {nxt:04X}) differs from the assembler's")
    # STATE_TAIL is the zero tail after the table `bits` (its last entry $80); a changed layout breaks it
    if any(BLOB[-STATE_TAIL:]) or BLOB[-STATE_TAIL - 1] != 0x80:
        bad.append(f"STATE_TAIL {STATE_TAIL} does not match the block's zero state tail after the table `bits`")
    print("CHECK_CASES 5")
    print("music_courses check:", "ok" if not bad else "; ".join(bad), f"({len(BLOB)} bytes, {len(RELOC)} relocated words)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
