"""Terranigma's sound effects for Ark 1:1, builder rule.

Nothing of Terranigma or SoE is in the patch; everything comes from the user's ROMs at build time:
  * Terranigma's effect sequences, instruments, samples and the tables of its driver (pitch, pan, quantisation, velocity).
  * SoE's load lists (copied to the builder region ARK_SFX; pointer table $81:9903 points to the copies).
The player (src/sfx_spc.asm, our own SPC700 code in the patch) runs inside SoE's driver:
  jump table at ARK_SPC_BASE: vm_poll, vm_start, vm_voice (3 bytes each).
SoE's driver gets three operand patches in the patch
(src/sfx.asm) and two moved tables: the effect table
(so that new dummy effects $5A.. fit) and the small per-group table of pointer entry +26 ($2EB8, 71 words, which sits between the
two free windows): the free ARAM becomes one block $2354-$3ABF.

Layout (ARAM): $2070 (old effect table, free since the move) second code block; $2354 moved group table; $23E2 effect table with new entries; $24B6 dummy effect records; ARK_SPC_BASE code;
ARK_SPC_VARS..T_PITCH tables (fixed addresses, src/constants.asm); then instruments, directory, sequences, samples.

A dummy effect holds SoE's voice for the player: SoE allocates a voice by its own priority rules, sets $011B+voice = effect id, the
player takes it over, removes SoE's key-on, writes the voice itself and frees it when the effect is over.
"""
import re
from pathlib import Path

PTR_TABLE, GROUPS = 0x819903, 71
ARAM_FREE, ARAM_END = 0x2354, 0x3AC0
GROUP_TABLE_OLD, GROUP_TABLE_NEW, GROUP_TABLE_N = 0x2EB8, 0x2354, 71
EFF_OLD, EFFECTS = 0x2070, 90
EFF_NEW = GROUP_TABLE_NEW + GROUP_TABLE_N * 2     # $23E2
EFF_SLOTS = 101                                    # 90 + 8 + 3 gated
DUMMY_AT = EFF_NEW + EFF_SLOTS * 2                 # 9 bytes: one record for all effects (the id is SoE's $74), the next one the silent short record
DUMMY_PRIORITY = 0x55                              # as the prototype; the voice is SoE's choice by this number
DUMMY_LENGTH = 0x00FF                              # SoE's own timer for the effect (the player frees the voice earlier)
# the volume of the dummy's own note (was $20, "as the prototype"). SoE's driver can key that note on by itself
# (src/sfx_spc.asm ch_tick; the silent short record has no voice of the player that could hide it): at volume 0 it is
# silent on every path
DUMMY_VOLUME = 0x00

# Terranigma (J): where its tables are in the ROM, found by content
TN_INS, TN_SEQPTR = 0x62195, 0x621FD                # ARAM $1000, $1100 of the effect block
TN_SEQ_DELTA = 0x610FD                              # ROM - ARAM in that block
TN_PITCH, TN_PAN, TN_LEN, TN_DUR = 0x6B79D, 0x6B760, 0x6B353, 0x621E1   # $0E33, $0DF6, $09E9, $0FE8 (8 + 16 bytes)
TN_SAMPLES = {0: 0x388002, 1: 0x388BB9, 2: 0x389770, 3: 0x389F2E, 4: 0x38A5E7}
TN_LOOP_OFF = {1: 45, 3: 0, 4: 27}
# effects of the player: (name, Terranigma's effect, loop offset (0 = none) of the instrument's sample is taken from the sequence)
EFFECTS_NEW = [("jump", 0x0E), ("stab", 0x01), ("slicer", 0x06), ("land", 0x0F), ("rush", 0x04), ("spin", 0x05), ("brake", 0x0D), ("wall", 0x4F)]
FIRST_ID = EFFECTS
# loaded with the music group under the echo buffer, in this order, as many as fit
EFFECTS_GATED = [("slider", 0x03), ("hit", None), ("guard", 0x09)]
# Ark's hit sound (Terranigma's effect $07) is retired: the game never asked for it, but its sample took 1 719 bytes
# in every group that had room. Its place in the lists stays reserved (None above): effect number $63 and bit 1 of
# ARK_SPC_CAP are never used, so the guard keeps its number $64 and its bit 2 and the player's code stays byte for
# byte the same. The table entry of $63 points at SoE's own record $2A in every group. Which groups load the slider
# and the guard is decided WITH the retired sound's size (HIT_RETIRED_BYTES); the report lists under
# "group_caps_possible" what would fit now.
HIT_RETIRED_BYTES = 1719  # 191 BRR blocks
HIT_RETIRED_SRCN = 3                               # its sample number in the player's directory
ECHO_START = 0xD400
# SoE's effect where the group has no room. The slider (running jump attack) has none: there it stays mute (its table
# entry points to the silent short record, src/sfx_spc.asm vm_go takes its key-on back).
SOE_FALLBACK = {"hit": 0x2A, "guard": 0x16}
# MARKED: gated sounds of Ark a music group does NOT load although they would fit, so that the group's piece gets
# their room. The group is then built as the groups without room for them: its bit of ARK_SPC_CAP clear, its table
# entry SoE's fallback effect (SOE_FALLBACK), no sample, no directory entry. The other sounds keep their places (the
# slider stays at the echo buffer). Only group $07 (music $06, the volcano rooms $3B and $3C).
GROUP_DROP = {0x07: ("guard",)}
SUPPORTED = {0xE0, 0xE1, 0xE2, 0xE3, 0xE7, 0xED, 0xEE, 0xF9, 0xFA}      # what src/sfx_spc.asm plays
TOP_NOTE = 0x50                                    # highest note of the copied pitch table (with the vibrato, see build)
PITCH_BYTES = 0xA0                                 # table bytes copied (80 notes, asserted against the sequences)
TICK_MS = 8


def f(a):
    return a & 0x3FFFFF


def r24(rom, a):
    o = f(a)
    return rom[o] | rom[o + 1] << 8 | rom[o + 2] << 16


def group_list(soe, g):
    """the records of a load list as SoE's loader $8C:805B walks it: 7 bytes each; when a record's end passes the end of its 64 KiB bank the next record starts in the next
    bank at offset + $8000 (ADC #7 / INC $A2 / ORA #$8000). before, group $3A (music $39), whose list crosses a bank, was read as junk from record 54 on."""
    o = f(r24(soe, PTR_TABLE + 3 * g))
    bank, y = o & 0xFF0000, o & 0xFFFF
    n = soe[bank + y] | soe[bank + y + 1] << 8
    y += 2
    recs = []
    for _ in range(n):
        p = bank + y
        recs.append((soe[p] | soe[p + 1] << 8, soe[p + 2] | soe[p + 3] << 8 | soe[p + 4] << 16, soe[p + 5] | soe[p + 6] << 8))
        y += 7
        if y > 0xFFFF:
            bank += 0x10000
            y = (y & 0xFFFF) | 0x8000
    return recs


def simulate(soe, recs):
    aram = bytearray(0x10000)
    for ln, src, dst in recs:
        aram[dst:dst + ln] = soe[f(src):f(src) + ln]
    return aram


def redirect(rec):
    ln, src, dst = rec
    for old, n, new in ((EFF_OLD, EFFECTS * 2, EFF_NEW), (GROUP_TABLE_OLD, GROUP_TABLE_N * 2, GROUP_TABLE_NEW)):
        if old <= dst < old + n:
            if dst + ln > old + n:
                raise ValueError(f"record ${dst:04X}+{ln} crosses the table end")
            return ln, src, new + dst - old
    return rec


def pack(recs):
    return len(recs).to_bytes(2, "little") + b"".join(
        ln.to_bytes(2, "little") + src.to_bytes(3, "little") + dst.to_bytes(2, "little") for ln, src, dst in recs)


def tn_lens(tn):
    return tn[TN_LEN:TN_LEN + 27]


def parse_sequence(tn, tn_id):
    """the bytes of effect tn_id, the instruments it uses and its notes as [(length, note, delay, slide length, target)] (with
    the instrument of each note). Raises on what the player lacks."""
    ptr = tn[TN_SEQPTR + 2 * tn_id] | tn[TN_SEQPTR + 2 * tn_id + 1] << 8
    a = ptr + TN_SEQ_DELTA
    lens = tn_lens(tn)
    start = a
    ins, events, default, cur = set(), [], 0, None
    while True:
        b = tn[a]
        a += 1
        if b == 0:
            break
        if b < 0x80:
            default = b
            b = tn[a]
            a += 1
            if b < 0x80:
                b = tn[a]
                a += 1
        if b >= 0xE0:
            if b not in SUPPORTED:
                raise ValueError(f"effect {tn_id:02X}: command {b:02X} not supported")
            n = lens[b - 0xE0]
            params = tn[a:a + n]
            if b == 0xE0:
                cur = params[0]
                ins.add(cur)
            if b == 0xF9 and events:
                events[-1][2:5] = [params[0], params[1], params[2] & 0x7F]
            a += n
            continue
        if b >= 0xCA:
            raise ValueError(f"effect {tn_id:02X}: percussion note {b:02X} not supported")
        if b < 0xC8:
            events.append([default, b & 0x7F, 0, 0, 0, cur])
        elif events:                                    # a tie or a rest lengthens the last note as far as the sample goes
            events[-1][0] += default
    return bytes(tn[start:a]), sorted(ins), events


def blocks_played(tn, events):
    """per sample the BRR blocks a note of the sequence can read: every key-on starts the sample again, so the longest note counts.
    256 output samples per tick (8 ms at 32 kHz), pitch / 4096 source samples each, 16 source samples per block; the slide interpolated."""
    use = {}
    for length, note, delay, slide, target, inst in events:
        r = tn[TN_INS + 6 * inst:TN_INS + 6 * inst + 6]
        tune = r[4] << 8 | r[5]
        total = 0
        for t in range(length):
            n = note
            if slide and t > delay:
                n = note + (target - note) * min(t - delay, slide) / slide
            n0 = int(n)
            p = pitch_word(tn, n0, tune)
            q = pitch_word(tn, n0 + 1, tune)
            total += (p + (q - p) * (n - n0)) / 16
        use[r[0]] = max(use.get(r[0], 0), total / 16)
    return use


def brr_blocks(tn, off):
    n = 0
    while True:
        n += 1
        if tn[off + 9 * (n - 1)] & 1:
            return n


def pitch_word(tn, note, tune):
    p = tn[TN_PITCH + 2 * note] | tn[TN_PITCH + 2 * note + 1] << 8
    return min(0x3FFF, (p * tune) >> 8)


def build(soe, tn, base, c):
    """[(cpu address, bytes)] from `base` on and the pointer table; report"""
    seqs = {}
    ins_used, sample_use, max_note, min_note = set(), {}, 0, 0x7F
    for name, tid in EFFECTS_NEW:
        data, ins, events = parse_sequence(tn, tid)
        max_note = max([max_note] + [max(e[1], e[4]) for e in events])
        min_note = min([min_note] + [e[1] for e in events] + [e[4] for e in events if e[3]])
        seqs[name] = (tid, data)
        ins_used |= set(ins)
        for srcn, blocks in blocks_played(tn, events).items():
            # 10 blocks more than the longest note can read (the key-off release): the rest of the sample is
            # never reached, so what the DSP plays is the same as with the whole sample (the vibrato stays within the margin)
            sample_use[srcn] = max(sample_use.get(srcn, 0), int(blocks) + 4)
    gated = []
    for name, tid in EFFECTS_GATED:
        if tid is None:  # a retired sound: its place in the lists only
            gated.append({"name": name, "retired": True, "seq": b"", "srcn": None, "brr": b"", "blocks": 0, "full": 0})
            continue
        data, ins, events = parse_sequence(tn, tid)
        max_note = max([max_note] + [max(e[1], e[4]) for e in events])
        min_note = min([min_note] + [e[1] for e in events] + [e[4] for e in events if e[3]])
        ins_used |= set(ins)
        srcn = tn[TN_INS + 6 * ins[0]]
        use = blocks_played(tn, events)[srcn]
        full = brr_blocks(tn, TN_SAMPLES[srcn])
        blocks = min(full, int(use) + 4)
        brr = bytearray(tn[TN_SAMPLES[srcn]:TN_SAMPLES[srcn] + 9 * blocks])
        if blocks < full:
            brr[-9] |= 0x01                          # the end flag on the last kept block: never reached in play
        gated.append({"name": name, "seq": data, "srcn": srcn, "brr": bytes(brr), "blocks": blocks, "full": full})
    # the sequences of the gated effects stand in the free tail of the second code block (always loaded), so a group
    # only needs room for the sample; the samples are placed per group (below), each where it fits. Before: sequence
    # and sample together at one fixed address under the echo buffer, in the order slider, hit, guard, and nothing
    # behind the first one that did not fit.
    cur = c["ARK_SPC_SEQ2"]
    for g in gated:
        g["seq_at"] = cur
        cur += len(g["seq"])
        g["size"] = len(g["brr"])
    assert cur <= c["ARK_SPC_BASE2"] + c["ARK_SPC_SIZE2"], "the gated sequences do not fit behind the second code block"
    n_ins = max(ins_used) + 1
    # the slider's vibrato (e3 00 c8 fd) swings about an octave above its highest note ($43; Terranigma's pitch
    # reaches $21D3 = between notes $4F and $50); notes past the table would read the instruments
    first_note, top_note = c["ARK_SPC_FIRST_NOTE"], max(max_note, TOP_NOTE)
    assert min_note >= first_note, f"note {min_note:02X} below ARK_SPC_FIRST_NOTE"
    assert c["ARK_SPC_T_PITCH"] + 2 * (top_note + 2 - first_note) <= c["ARK_SPC_T_INS"], "pitch table overflow"
    instruments = bytes(tn[TN_INS:TN_INS + 6 * n_ins])
    srcns = sorted(sample_use)
    # layout after the fixed tables
    ins_at, dir_at = c["ARK_SPC_T_INS"], c["ARK_SPC_T_DIR"]
    n_srcn = max(srcns + [g["srcn"] for g in gated if not g.get("retired")]) + 1
    seq_at = dir_at + 4 * n_srcn
    assert seq_at > dir_at and ins_at + 6 * n_ins <= dir_at, "instruments overflow"
    seq_ptrs, seq_blob = bytearray(), bytearray()
    at = seq_at
    for name, _ in EFFECTS_NEW:
        seq_ptrs += at.to_bytes(2, "little")
        seq_blob += seqs[name][1]
        at += len(seqs[name][1])
    for g in gated:
        seq_ptrs += g["seq_at"].to_bytes(2, "little")
    assert len(seq_ptrs) <= c["ARK_SPC_T_PITCH"] - c["ARK_SPC_T_SEQ"]
    dirs = bytearray(4 * n_srcn)
    samples, sample_recs = bytearray(), []
    sample_at = at
    report_samples = {}
    for s in srcns:
        full = brr_blocks(tn, TN_SAMPLES[s])
        blocks = min(full, sample_use[s])
        brr = bytearray(tn[TN_SAMPLES[s]:TN_SAMPLES[s] + 9 * blocks])
        brr[-9] |= 0x01                              # the end flag on the last kept block: never reached in play
        dirs[4 * s:4 * s + 4] = sample_at.to_bytes(2, "little") * 2
        report_samples[s] = {"blocks_full": full, "blocks_kept": blocks}
        sample_recs.append((bytes(brr), sample_at))
        sample_at += len(brr)
    for g in gated:                                  # the slider's sample 1 is the short copy of the base list until the group's full copy is loaded (below);
        if g.get("retired"):
            continue
        if g["srcn"] != 1:                           # the others have no sample until a group loads one and writes the entry (never played before: the caps bit)
            dirs[4 * g["srcn"]:4 * g["srcn"] + 4] = dirs[0:4]
    if HIT_RETIRED_SRCN < n_srcn and HIT_RETIRED_SRCN not in srcns:  # the retired hit's sample number keeps the
        dirs[4 * HIT_RETIRED_SRCN:4 * HIT_RETIRED_SRCN + 4] = dirs[0:4]  # valid entry it had in the base list (no group writes it any more)
    if sample_at > ARAM_END:
        raise SystemExit(f"tn_sfx: sound RAM overflow: ${sample_at:04X} > ${ARAM_END:04X}")
    # new effect records: one dummy (holds a voice), one silent and short for a slider without its sound
    def soe_effect(i):
        return bytes(base0[EFF_OLD + 2 * i:EFF_OLD + 2 * i + 2])
    base0 = simulate(soe, group_list(soe, 0))
    silent_at = DUMMY_AT + 9
    dummy = DUMMY_AT.to_bytes(2, "little")
    eff_ptrs = bytearray(dummy * len(EFFECTS_NEW))
    defaults = {"slider": silent_at.to_bytes(2, "little"), **{k: soe_effect(v) for k, v in SOE_FALLBACK.items()}}
    eff_ptrs += b"".join(defaults[g["name"]] for g in gated)
    # a record: count of entries (1), then per entry SoE's sound number (0), volume, length (word), a word of 0, priority, the voices allowed ($0D5A)
    dummies = bytes([0x01, 0x00, DUMMY_VOLUME, DUMMY_LENGTH & 0xFF, DUMMY_LENGTH >> 8, 0x00, 0x00, DUMMY_PRIORITY, 0xFF]) + bytes([0x01, 0x00, DUMMY_VOLUME, 0x01, 0x00, 0x00, 0x00, DUMMY_PRIORITY, 0xFF])
    zeros = bytes(c["ARK_SPC_T_DUR"] - c["ARK_SPC_VARS"])  # the player's variables start as zero
    blocks = [
        (zeros, c["ARK_SPC_VARS"]),
        (bytes(tn[TN_DUR:TN_DUR + 24]), c["ARK_SPC_T_DUR"]),
        (bytes(tn[TN_PAN:TN_PAN + 22]), c["ARK_SPC_T_PAN"]),
        (bytes(seq_ptrs), c["ARK_SPC_T_SEQ"]),
        (bytes(tn[TN_PITCH + 2 * first_note:TN_PITCH + 2 * (top_note + 2)]), c["ARK_SPC_T_PITCH"]),
        (instruments, ins_at),
        (bytes(dirs), dir_at),
        (bytes(seq_blob), seq_at),
        *sample_recs,
        (bytes(eff_ptrs), EFF_NEW + 2 * EFFECTS),
        (bytes(dummies), DUMMY_AT),
        (EFF_NEW.to_bytes(2, "little"), 0x1EEE),
        (GROUP_TABLE_NEW.to_bytes(2, "little"), 0x1EFA),
    ]
    lists = {g: [redirect(r) for r in group_list(soe, g)] for g in range(GROUPS)}
    # the list of group $3A has a record whose target's high byte lies behind its bank: SoE's loader reads WRAM $0000
    # there (0) and writes 6 bytes to the sound CPU's I/O ports $F3-$F8 during the IPL upload. The original survives
    # it by the timing of the handshake, our longer list does not: the record is dropped (no sound data is lost, it
    # never reached its place)
    lists[0x3A] = [r for r in lists[0x3A] if r[2] >= 0x100]
    out, at, new_recs = [], base, []
    for b, dst in blocks:
        out.append((at, b))
        new_recs.append((len(b), at, dst))
        at += len(b)
    # the player's code: uploaded from the patch
    new_recs.insert(0, (c["ARK_SPC_SIZE"], c["ARK_SPC_ROM"], c["ARK_SPC_BASE"]))
    # second code block in the old place of the effect table
    new_recs.insert(1, (c["ARK_SPC_SIZE2"], c["ARK_SPC_ROM2"], c["ARK_SPC_BASE2"]))
    assert c["ARK_SPC_BASE2"] == EFF_OLD and c["ARK_SPC_SIZE2"] <= EFFECTS * 2
    # the driver's calls into the player, uploaded with it (the driver image in the ROM stays SoE's: it runs before
    # the upload)
    p = c["ARK_SPC_BASE"]
    for dst, b in ((0x072A, p.to_bytes(2, "little")),                                    # CALL $074A -> vm_poll
                   (0x0E07, (p + 3).to_bytes(2, "little")),                              # CALL $0EAC -> vm_start
                   (0x09AF, (p + 6).to_bytes(2, "little")),                              # CALL $0B7D at $09AE -> vm_voice
                   (0x08BD, bytes([0x3F]) + (p + 12).to_bytes(2, "little") + bytes([0])),  # CALL vm_mask (AND A,$56 / OR A,$57, the player's voices masked)
                   # $0B7D -> JMP vm_fast is not uploaded: the player writes it while it has a voice (hook_set) and
                   # SoE's own BBC $08.3,$0BA4 stands there while it is idle
                   # CALL $0B7D at $0828 -> vm_inst (SoE's instrument loop leaves the directory entry of the player's
                   # voices alone)
                   (0x0829, (p + 15).to_bytes(2, "little")),
                   # CALL $0D01 at $0786 (SoE's command $0E, "load a music group": GAIN fade of all voices, then the
                   # IPL) -> vm_load: the player's voices go back to SoE first (their ADSR made the DSP ignore the
                   # GAIN fade; with one on voice 0 the driver's init after the upload waited for its envelope for
                   # ever, src/sfx_spc.asm vm_load)
                   (0x0787, (p + 18).to_bytes(2, "little"))):
        out.append((at, b))
        new_recs.append((len(b), at, dst))
        at += len(b)
    lists[0] = lists[0] + new_recs
    for g in gated:                                  # the gated sequences: written into the tail of the second code block's ROM image (its record of the base list carries them)
        if g["seq"]:
            out.append((c["ARK_SPC_ROM2"] + g["seq_at"] - c["ARK_SPC_BASE2"], g["seq"]))
    # per music group the gated effects that fit under the echo buffer, in order; the bits, the table entries and
    # (slider) the directory entry of sample 1 are written with every group, so a group never keeps those of the one
    # before
    blobs = {}
    def blob(b):
        nonlocal at
        if b not in blobs:
            blobs[b] = at
            out.append((at, b))
            at += len(b)
        return blobs[b]
    free, caps, possible = {}, {}, {}
    tbl = EFF_NEW + 2 * (FIRST_ID + len(EFFECTS_NEW))
    base0 = simulate(soe, group_list(soe, 0))
    echo_tbl = base0[0x1EE0 + 12] | base0[0x1EE0 + 13] << 8       # the table of echo sets (pointer block of the base list, word 6)
    echo0 = bytes(base0[echo_tbl:echo_tbl + 2])                    # SoE's own entry of set 0
    assert echo_tbl == 0x2350 and echo0 == bytes([0x82, 0x67]), f"echo set table ${echo_tbl:04X}, entry {echo0.hex()}: not SoE (USA)'s"
    for g_ in range(1, GROUPS):                                    # no list of SoE writes the entry: only our record does
        assert not any(dst <= echo_tbl + 1 and dst + ln > echo_tbl for ln, src, dst in group_list(soe, g_)), f"group {g_} writes the echo table"
    for g in range(1, GROUPS):
        used = bytearray(0x10000)
        for ln, src, dst in group_list(soe, 0) + group_list(soe, g):
            if dst < ECHO_START:
                e = min(ECHO_START, dst + ln)
                used[dst:e] = b"\x01" * (e - dst)
        top = ECHO_START
        while top > 0 and not used[top - 1]:
            top -= 1
        free[g] = ECHO_START - top
        cap, cur, place = 0, ECHO_START, {}
        for i, item in enumerate(gated):             # in the order slider, hit, guard: each one that still fits, from the echo buffer down
            size = HIT_RETIRED_BYTES if item.get("retired") else item["size"]
            if cur - size >= top:                    # decided as before the hit was retired (see EFFECTS_GATED)
                cur -= size
                if not item.get("retired"):
                    cap |= 1 << i
        for nm in GROUP_DROP.get(g, ()):  # given to the group's piece
            i = [x["name"] for x in gated].index(nm)
            assert i == len(gated) - 1 and cap >> i & 1, f"GROUP_DROP {g:#04x} {nm}: only the last gated sound, and only where it is loaded"
            cap &= ~(1 << i)
        cur = ECHO_START                             # placed without the retired sound: the freed room joins the gap under the sounds
        for i, item in enumerate(gated):
            if cap >> i & 1:
                cur -= item["size"]
                place[i] = cur
        caps[g] = cap
        pos, cur = 0, ECHO_START                     # what would fit now (listed only)
        for i, item in enumerate(gated):
            if not item.get("retired") and cur - item["size"] >= top:
                cur -= item["size"]
                pos |= 1 << i
        possible[g] = pos
        recs = [(1, blob(bytes([cap])), c["ARK_SPC_CAP"])]
        entries = b"".join(dummy if cap >> i & 1 else defaults[item["name"]] for i, item in enumerate(gated))
        recs.append((len(entries), blob(entries), tbl))
        for i, item in enumerate(gated):
            if cap >> i & 1:
                recs.append((len(item["brr"]), blob(item["brr"]), place[i]))
                d = place[i].to_bytes(2, "little") + (place[i] + TN_LOOP_OFF[item["srcn"]]).to_bytes(2, "little")
                recs.append((4, blob(d), dir_at + 4 * item["srcn"]))      # every group that loads a sample writes its directory entry: the place differs per group
            elif item["srcn"] == 1:                  # the directory stays between groups: back to the short copy of the base list (land, spinner and wall use sample 1 everywhere)
                recs.append((4, blob(bytes(dirs[4:8])), dir_at + 4))
        # SoE's own entry of echo set 0 with every group. A piece with an echo set of its own (tools/m6_mashup.py
        # inject, `echo_slot = 0`) points table place 0 at its own 12 bytes; the base list is loaded only at power-on,
        # so without this record the next group would keep an entry that points into overwritten data (a wrong echo
        # delay). SoE's lists never write the entry themselves (checked below).
        recs.append((2, blob(echo0), echo_tbl))
        lists[g] = lists[g] + recs
    ptrs = bytearray()
    for g in range(GROUPS):
        data = pack(lists[g])
        if (at & 0xFFFF) + len(data) > 0x10000:
            at = (at | 0xFFFF) + 1
        out.append((at, data))
        ptrs += at.to_bytes(3, "little")
        at += len(data)
    out.append((PTR_TABLE, bytes(ptrs)))
    return out, {"size": at - base, "aram_end": sample_at, "samples": report_samples,
                 "effects": {n: FIRST_ID + k for k, (n, t_) in enumerate(EFFECTS_NEW + EFFECTS_GATED) if t_ is not None},
                 "instruments": n_ins, "srcns": srcns,
                 "gated": [{k: g[k] for k in ("name", "srcn", "blocks", "full", "size", "seq_at")} for g in gated], "group_free": free, "group_caps": caps,
                 "group_caps_possible": possible, "retired": [g["name"] for g in gated if g.get("retired")],
                 "group_drop": {f"{g_:02X}": list(v_) for g_, v_ in GROUP_DROP.items()}}


def builder_data(soe, tn, base, c):
    return build(soe, tn, base, c)[0]


if __name__ == "__main__":
    import ark_motion
    REPO = Path(__file__).resolve().parent.parent
    soe = (REPO / "roms" / "soe_u.sfc").read_bytes()
    tn = (REPO / "roms" / "terranigma_j.sfc").read_bytes()
    print(build(soe, tn, 0xF50000, ark_motion.constants())[1])
