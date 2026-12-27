"""The effect guard's table, a builder rule (the patch code reads it).

SoE's sound driver plays an effect $3E-$59 from whatever record its table entry points at; a music group's list writes
the entries and records of its own effects only, the others stay from the group loaded before. If a later list lays
other data over such a record (Ark's samples, a replaced piece), the driver would read sample bytes as an effect,
write junk into the DSP and stop the sound CPU, and the game would wait for it for ever.

The table, per list (groups 1-70 at their number, Carltron's own list at ARK_FX_ALT_INDEX, the list of Magmar's room
at ARK_MAGMAR_GROUP), 128 bytes:
  +0           not used
  +4 + 3 * k   effect $3E + k: record start (word), length (byte): 0 = the list does not write the entry; $FE = it
  writes an entry without a record (no record from now on); else the record's length (1 + 8 * entries)
  +88          number of ranges (at most ARK_FX_RANGES)
  +89 + 4 * i  range i: [low, high) of sound RAM that this list writes and SoE's own list of the group does not (Ark's
  samples, a replaced piece's data); the player's block $2000-$3ABF is left out (ours in every group, never SoE's
  effect data)
At every group load the 65816 notes for each effect the list writes its record; an effect the list does not write
whose remembered record lies inside one of the list's ranges is marked overwritten. A request of a marked effect is
dropped: silence instead of a crash. Effects whose records still stand play exactly as before.
Nothing of a ROM is copied: addresses and lengths only.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tn_sfx  # noqa: E402

FIRST, N = 0x3E, 0x5A - 0x3E
ENTRY = 128
PLAYER_LO, PLAYER_HI = 0x2000, 0x3AC0
ARK_FIRST_FREE_INDEX = tn_sfx.GROUPS   # the entries behind the real groups: Carltron's (ARK_FX_ALT_INDEX), Magmar's room's (ARK_MAGMAR_GROUP)


def f(a):
    return a & 0x3FFFFF


def list_at(rom, cpu):
    """the records of a load list at a CPU address (as tn_sfx.group_list, for a list that SoE's table does not name)"""
    o = f(cpu)
    bank, y = o & 0xFF0000, o & 0xFFFF
    n = rom[bank + y] | rom[bank + y + 1] << 8
    y += 2
    recs = []
    for _ in range(n):
        p = bank + y
        recs.append((rom[p] | rom[p + 1] << 8, rom[p + 2] | rom[p + 3] << 8 | rom[p + 4] << 16, rom[p + 5] | rom[p + 6] << 8))
        y += 7
        if y > 0xFFFF:
            bank += 0x10000
            y = (y & 0xFFFF) | 0x8000
    return recs


def coverage(recs):
    c = bytearray(0x10000)
    for ln, src, dst in recs:
        e = min(0x10000, dst + ln)
        c[dst:e] = b"\x01" * (e - dst)
    return c


def entry(rom, soe, base, fin, org):
    """the table entry (bytes) and a report for one list"""
    aram = tn_sfx.simulate(rom, base + fin)
    out = bytearray(ENTRY)
    written = {}
    lo_t, hi_t = tn_sfx.EFF_NEW + 2 * FIRST, tn_sfx.EFF_NEW + 2 * (FIRST + N)
    for ln, src, dst in fin:
        for a in range(max(dst, lo_t), min(dst + ln, hi_t)):
            k = (a - tn_sfx.EFF_NEW) // 2 - FIRST
            p = aram[tn_sfx.EFF_NEW + 2 * (FIRST + k)] | aram[tn_sfx.EFF_NEW + 2 * (FIRST + k) + 1] << 8
            n = aram[p] if p else 0
            written[k] = (p, 1 + 8 * n) if p and 0 < n < 16 else (p, 0xFE)
    for k, (p, ln) in written.items():
        out[4 + 3 * k:4 + 3 * k + 3] = bytes([p & 0xFF, p >> 8, ln])
    cf, co = coverage(fin), coverage(org)
    ranges, s = [], None
    for a in range(0x10001):
        ours = a < 0x10000 and cf[a] and not co[a] and not (PLAYER_LO <= a < PLAYER_HI)
        if ours and s is None:
            s = a
        if not ours and s is not None:
            ranges.append((s, min(a, 0xFFFF)))
            s = None
    if len(ranges) > (ENTRY - 89) // 4:
        raise SystemExit(f"fx_guard: {len(ranges)} ranges, room for {(ENTRY - 89) // 4}")
    out[88] = len(ranges)
    for i, (a, b) in enumerate(ranges):
        out[89 + 4 * i:93 + 4 * i] = a.to_bytes(2, "little") + b.to_bytes(2, "little")
    return bytes(out), {"written": {"%02X" % (FIRST + k): "%04X+%d" % (p, ln) for k, (p, ln) in sorted(written.items())},
                        "ranges": ["%04X-%04X" % r for r in ranges]}


def builder_data(rom, soe, consts):
    """[(CPU address, bytes)], report: the table for the ROM with every other builder rule applied"""
    table, groups = consts["ARK_FX_TABLE"], consts["ARK_FX_GROUPS"]
    size = groups * ENTRY
    if rom[f(table):f(table) + size] != b"\xFF" * size:
        raise SystemExit(f"fx_guard: the table's place ${table:06X} (+{size}) is not free")
    base = tn_sfx.group_list(rom, 0)
    data = bytearray(size)
    report = {}
    for g in range(1, tn_sfx.GROUPS):
        e, rep = entry(rom, soe, base, tn_sfx.group_list(rom, g), tn_sfx.group_list(soe, g))
        data[g * ENTRY:(g + 1) * ENTRY] = e
        if rep["ranges"]:
            report[g] = rep
    alt = consts.get("ARK_CARLTRON_P1_LIST")
    if consts.get("ARK_CARLTRON_MUSIC", 0) and alt:
        i = consts["ARK_FX_ALT_INDEX"]
        e, rep = entry(rom, soe, base, list_at(rom, alt), tn_sfx.group_list(soe, consts["ARK_CARLTRON_GROUP"]))
        data[i * ENTRY:(i + 1) * ENTRY] = e
        report["carltron"] = rep
    mag = consts.get("ARK_MAGMAR_LIST")
    if consts.get("ARK_MAGMAR_MUSIC", 0) and mag:
        # Magmar's room's list (SoE's list of the desert's group, src/spcwait.asm), marked ARK_MAGMAR_GROUP
        i = consts["ARK_MAGMAR_GROUP"]
        if not ARK_FIRST_FREE_INDEX <= i < groups or i == consts.get("ARK_FX_ALT_INDEX"):
            raise SystemExit(f"fx_guard: ARK_MAGMAR_GROUP {i} is not a free entry of the table ({groups} entries)")
        e, rep = entry(rom, soe, base, list_at(rom, mag), tn_sfx.group_list(soe, consts["ARK_DESERT_GROUP"]))
        data[i * ENTRY:(i + 1) * ENTRY] = e
        report["magmar"] = rep
    return [(table, bytes(data))], {"table": f"${table:06X}", "lists_with_ranges": len(report), "groups": report}
