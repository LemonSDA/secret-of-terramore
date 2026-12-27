"""Terranigma melodies woven into SoE's music, and the code that puts new tracks into a load list (inject).

No note of Terranigma is stored here: a variant names where a melody stands in the user's Terranigma ROM (entry of the
ROM's music table, voice, ticks), how it is transposed and laid on SoE's grid, and where it goes in SoE's piece. The
notes are read from the ROM at build time (tools/tn_music.py) and written as track bytes of SoE's driver (format:
tools/soe_music.py).

How new tracks get into the ROM
  * the piece's upload list (the one tools/tn_sfx.py wrote) is copied to a free bank and gets two more records: a new
  header with the changed and added tracks (into the free sound RAM between the piece's data and Ark's samples) and
  the 2-byte entry of the song table that points to it
  * the list pointer at $81:9903 + 3 * list is the only byte range of the ROM that changes; SoE's own track data,
  samples, echo and effect data stay where they are and as they are
  * "insert": notes are written into a stretch where an original track only waits (its own voice, no further voice
  needed); every original note of that track keeps its bytes. "cycles": the track is written out that many times
  before it restarts, so that its rounds can differ. "add": a further track (index >= the piece's track count, voice =
  its index).
  * per phrase: "transpose", "edits" (fragment, single lengths), "dynamics" (our own velocity offsets per note),
  "articulation" (Terranigma's own gate times), "detune" (against the comb of SoE's echo), "delay" (ticks behind SoE's
  percussion)
  * "borrow": an instrument of another piece of SoE (program record, volume envelope, sample: SoE's own bytes, read by
  the game's loader from where they stand in SoE's ROM) is added to the list and goes into the free sound RAM behind
  the tracks; only the three table entries that point to it are new bytes

Usage
  python m6_mashup.py list                        the variants
  python m6_mashup.py build VARIANT [--rom ROM]    writes build/m6/<VARIANT>.sfc and <VARIANT>.json
  python m6_mashup.py show VARIANT                 the notes of the variant on SoE's grid (bars, beats), read from the
  user's ROMs
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path


def find_repo():
    for d in Path(__file__).resolve().parents:
        if (d / "tools" / "soe_music.py").exists():  # soe_music.py is in the builder package, testenv.py not
            return d
    raise SystemExit("m6_mashup: no checkout with tools/ above this file")


REPO = find_repo()
sys.path.insert(0, str(REPO / "tools"))
import soe_music  # noqa: E402
import tn_music  # noqa: E402
import tn_sfx  # noqa: E402

OUT = (REPO.parent.parent if REPO.parent.name == "build" else REPO) / "build" / "m6"
MUSIC = 0x01  # the Thraxx fight
BAR, CYCLE = 96, 1536        # ticks of 20 ms: a 4/4 bar at 125 BPM, the 16 bars of the structural cycle
NEW_BANK = 0xF60000          # free in the built ROM ($FF from $F6:0000 to the end)
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# --- the melodies, as places in the user's Terranigma ROM. table: entry of the music table of the ROM; voice of the
# piece; the notes whose start tick t has first <= t < last (decoder ticks, 48 per quarter); origin = the tick of the
# phrase's bar line.
SOURCES = {
    # "Light Side Field" (the overworld), the melody's first phrase and its varied repeat, 4 bars each
    "overworld_a": {"table": 6, "voice": 1, "first": 794, "last": 1538, "origin": 770, "per_quarter": 48},
    "overworld_a2": {"table": 6, "voice": 1, "first": 1562, "last": 2306, "origin": 1538, "per_quarter": 48},
    # "Dark Side Field" (the underworld), the head of its melody: two notes of upbeat, then four; origin = its downbeat
    "underworld_head": {"table": 1, "voice": 2, "first": 336, "last": 720, "origin": 386, "per_quarter": 48},
}

# --- the variants ---------------------------------------------------------------------------------------------------------------------
# insert: track of SoE's piece, phrases laid into it. A phrase: source, transpose (semitones), at (tick of the phrase's bar line in the
# 1 536-tick cycle), program (SoE instrument), velocity, and optional edits (list of dicts, see apply_edits).
VARIANTS = {}


def name(n):
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


# --- Terranigma side ------------------------------------------------------------------------------------------------------------------
_TN_CACHE = {}


def tn_piece(tn, table):
    if table not in _TN_CACHE:
        song = next((s for s in tn_music.scan(tn) if s.get("table_index") == table), None)
        if song is None:
            raise SystemExit(f"m6_mashup: no piece with table index {table} in the Terranigma ROM")
        s, pl = tn_music.decode(tn, song)
        _TN_CACHE[table] = tn_music.describe(s, pl)
    return _TN_CACHE[table]


def phrase(tn, key, ticks_per_quarter=24, articulation="legato"):
    """[(start, midi, length)] on SoE's grid (ticks from the phrase's bar line), straight from the ROM.
    articulation "legato": a note lasts until the next one of the phrase starts (or as long as the decoder says, if that is shorter);
    "source": it sounds as long as Terranigma's own gate time says (the small gaps between the notes of the original performance)"""
    src = SOURCES[key]
    data = tn_piece(tn, src["table"])
    voice = next(v for v in data["voices"] if v["voice"] == src["voice"])
    ev = [e for e in voice["events"] if src["first"] <= e["tick"] < src["last"] and not e.get("percussion")]
    scale = ticks_per_quarter / src["per_quarter"]
    out = []
    for i, e in enumerate(ev):
        start = (e["tick"] - src["origin"]) * scale
        end = min(e["tick"] + e["ticks"], ev[i + 1]["tick"] if i + 1 < len(ev) else src["last"])
        length = (end - e["tick"]) * scale
        if abs(start - round(start)) > 1e-6 or abs(length - round(length)) > 1e-6:
            raise SystemExit(f"m6_mashup: {key}: note {i} does not fall on a whole SoE tick ({start}, {length})")
        length = int(round(length))
        if articulation == "source":
            sounding = (e["ticks"] - (e["length"] - e["gate"])) * scale
            length = max(1, min(length, int(sounding + 0.5)))
        out.append((int(round(start)), e["midi"], length))
    return out


def apply_edits(notes, edits):
    """Edits on a phrase:
      {"note": i, "shift": ticks}    start later (the end stays)        {"note": i, "length": ticks}   new length
      {"note": i, "pitch": semitones} pitch change of one note          {"note": i, "drop": True}      leave the note
      out
      {"keep": [first, last]}        only the notes first..last (fragment)"""
    notes = [list(n) for n in notes]
    drop = set()
    for e in edits or ():
        if "keep" in e:
            lo, hi = e["keep"]
            drop |= {i for i in range(len(notes)) if not lo <= i <= hi}
            continue
        n = notes[e["note"]]
        if e.get("drop"):
            drop.add(e["note"])
        if "shift" in e:
            n[0] += e["shift"]
            n[2] -= e["shift"]
        if "length" in e:
            n[2] = e["length"]
        if "pitch" in e:
            n[1] += e["pitch"]
    return [tuple(n) for i, n in enumerate(notes) if i not in drop]


def lay_out(tn, ph):
    """the notes of one phrase of a variant in the cycle: [(tick, midi, length, velocity offset)].
    "level": offset of the whole phrase against the stretch's velocity; "dynamics": one offset per note used (our own phrasing)"""
    notes = apply_edits(phrase(tn, ph["source"], articulation=ph.get("articulation", "legato")), ph.get("edits"))
    scale = ph.get("stretch", 1)                      # augmentation (2) keeps the ratios
    dyn = ph.get("dynamics") or [0] * len(notes)
    if len(dyn) != len(notes):
        raise SystemExit(f"m6_mashup: {ph['source']}: {len(dyn)} dynamics for {len(notes)} notes")
    # "delay": every note starts that many ticks later and is that much shorter (its end stays). SoE's percussion keys
    # on at multiples of 6 ticks, and on those ticks the driver is close to its limit of 20 ms per pass: a motif note
    # one tick behind the percussion is worked off in a pass that has room.
    delay = ph.get("delay", 0)
    return [(ph["at"] + start * scale + delay, midi + ph.get("transpose", 0), max(1, length * scale - delay), ph.get("level", 0) + dv)
            for (start, midi, length), dv in zip(notes, dyn)]


# --- SoE side: track bytes ------------------------------------------------------------------------------------------------------------
def rests(ticks, released):
    """silence: the first byte releases the key (C0-DF, 1-32 ticks); behind it plain waits (F8 FD FE FF = 32 64 128 256) and rests"""
    out = bytearray()
    while ticks > 0:
        if not released or ticks < 32:
            n = min(ticks, 32)
            out.append(0xBF + n)
            released = True
        else:
            n, b = next((n, b) for n, b in ((256, 0xFF), (128, 0xFE), (64, 0xFD), (32, 0xF8)) if n <= ticks)
            out.append(b)
        ticks -= n
    return bytes(out)


def note_bytes(midi, length):
    """one note with its length spelled out (no relative form: it would depend on the note before)"""
    out = bytearray()
    first = True
    while length > 0:
        n = min(length, 255)
        if not first:
            out.append(0xF4)                           # tie: the next note only goes on (lengths over 255 ticks)
        out += bytes([0x60 + midi, n]) if 0x20 <= midi <= 0x5F else bytes([0xEF, midi, n])
        length -= n
        first = False
    return bytes(out)


def stretch_bytes(events, start, end, velocity=None, commands=()):
    """the notes [(tick, midi, length, velocity offset)] between `start` and `end` (ticks), silence around them; the key is released
    at the start. velocity: the stretch's velocity, already set in front; a note with another offset gets its own F2 command.
    commands: [(tick, bytes)] track commands written in front of the first note at or after that tick (a phrase's own detune)"""
    out, t, released, cur = bytearray(), start, False, 0
    events = sorted(events)
    cmds = sorted(commands)
    for tick, midi, length, dv in events:
        if tick < t or tick + length > end:
            raise SystemExit(f"m6_mashup: note at tick {tick} (+{length}) does not fit between {t} and {end}")
        out += rests(tick - t, released)
        while cmds and cmds[0][0] <= tick:
            out += cmds.pop(0)[1]
        if dv != cur:
            if velocity is None:
                raise SystemExit("m6_mashup: dynamics need the stretch's velocity")
            out += bytes([0xF2, max(1, min(127, velocity + dv))])
            cur = dv
        out += note_bytes(midi, length)
        t = tick + length
        released = False
    out += rests(end - t, released)
    return bytes(out)


def scan_track(a, start):
    """the items of a track without calls: [(tick, kind, address, length in bytes, duration)]; kind note / rest / wait / command / end"""
    out, p, t = [], start, 0
    while True:
        b = a[p]
        if b < 0x80:
            out.append((t, "note", p, 1, (b & 7) + 1))
        elif b < 0xC0:
            out.append((t, "note", p, 2, a[p + 1] or 256))
        elif b < 0xE0:
            out.append((t, "rest", p, 1, b - 0xBF))
        elif b in (0xF8, 0xFD, 0xFE, 0xFF):
            out.append((t, "wait", p, 1, {0xF8: 32, 0xFD: 64, 0xFE: 128, 0xFF: 256}[b]))
        elif b == 0xEF:
            out.append((t, "note", p, 3, a[p + 2] or 256))
        elif b in (0xF0, 0xF9):
            out.append((t, "end", p, 1, 0))
            return out
        elif b == 0xF6:
            raise SystemExit("m6_mashup: the track uses calls (F6); insert is written for plain tracks only")
        else:
            out.append((t, "command", p, 1 + soe_music.PARAMS[b], 0))
        p += out[-1][3]
        t += out[-1][4]


def insert_track(img, index, inserts, cycles=1):
    """the bytes of track `index` with notes laid into stretches where it only waits. inserts: [(start, end, setup bytes, events,
    restore bytes)]. Every original note and command keeps its bytes; only rests and waits inside the stretches are rewritten.
    cycles > 1: the track's own bytes are written out that many times before it restarts (the stretches count ticks from the first
    round on), so that the rounds can differ: a phrase in one round, its continuation in the next, nothing in the third."""
    a = img.aram
    base = scan_track(a, img.tracks[index])
    period = base[-1][0]
    items = [(tick + k * period, kind, p, ln, dur) for k in range(cycles) for tick, kind, p, ln, dur in base[:-1]]
    items.append((cycles * period, "end", base[-1][2], 1, 0))
    total = items[-1][0]
    out, t, released = bytearray(), 0, False
    pending = sorted(inserts)
    i = 0
    while i < len(items):
        tick, kind, p, ln, dur = items[i]
        if pending and pending[0][0] <= tick + dur and kind in ("rest", "wait") and pending[0][0] >= tick:
            start, end, setup, events, restore, velocity, commands = pending.pop(0)
            if end > total:
                raise SystemExit("m6_mashup: insert past the end of the track")
            # the silence up to the stretch: the original's own bytes when it ends there, else rewritten
            head = start - tick
            if kind == "rest" and head:
                out += rests(head, False)
            elif head:
                out += rests(head, True) if released else rests(head, False)
            # the track's own state is set again as soon as the last note of the stretch is over, not at the stretch's end: the end is
            # often a bar line, where the driver has the most to do
            last = max((t_ + ln_ for t_, m_, ln_, dv_ in events), default=start)
            out += setup + stretch_bytes(events, start, last, velocity, commands) + restore + rests(end - last, False)
            # skip the original's silence up to `end`; a note or command inside it is an error
            j, tt = i, tick
            while tt + items[j][4] <= end and items[j][1] in ("rest", "wait"):
                tt += items[j][4]
                j += 1
                if tt == end:
                    break
            if tt < end:
                if items[j][1] not in ("rest", "wait"):
                    raise SystemExit(f"m6_mashup: track {index} plays at tick {items[j][0]}, inside the stretch {start}-{end}")
                out += rests(tt + items[j][4] - end, True)          # the rest of an original wait that reaches past the stretch
                j += 1
            released = True
            i = j
            continue
        out += bytes(a[p:p + ln])
        if kind == "note":
            released = False
        elif kind == "rest":
            released = True
        elif kind == "end":
            break
        i += 1
    if pending:
        raise SystemExit(f"m6_mashup: no silence of track {index} found for the stretch starting at {pending[0][0]}")
    return bytes(out)


def new_track(events, program, velocity, volume=None, priority=None, pan_offset=None, detune=None):
    """a further track over the whole cycle. Its commands stand two ticks behind the start of the cycle: on the first
    tick of a bar the driver has the most to do"""
    lead_in = 2
    out = bytearray(rests(lead_in, True))
    out += bytes([0xF2, velocity & 0x7F, 0xF5, program])
    if detune:
        out += bytes([0xE0, detune & 0xFF, (detune & 0xFFFF) >> 8])
    if volume is not None:
        out += bytes([0xED, volume])
    if priority is not None:
        out += bytes([0xF3, priority])
    if pan_offset is not None:
        out += bytes([0xFB, pan_offset & 0xFF])
    out += stretch_bytes(events, lead_in, CYCLE, velocity)
    out.append(0xF9)
    return bytes(out)


# --- the ROM copy ---------------------------------------------------------------------------------------------------------------------
def free_gap(img):
    """(first free address, end) of the sound RAM between the piece's own data and whatever lies above it (Ark's gated samples, echo)"""
    used = bytearray(0x10000)
    for ln, src, dst in img.base + img.records:
        e = min(0x10000, dst + ln)
        used[dst:e] = b"\x01" * (e - dst)
    top = max(max(soe_music.sequence_bytes(img)) + 1, img.header + 1 + 2 * len(img.tracks))
    while used[top]:
        top += 1
    end = top
    while end < soe_music.ECHO_START and not used[end]:
        end += 1
    return top, end


def fix_checksum(rom):
    """the header checksum of a 4 MiB HiROM image (as tools/build.py)"""
    rom[0xFFDC:0xFFE0] = b"\xff\xff\x00\x00"
    s = sum(rom) & 0xFFFF
    rom[0xFFDE:0xFFE0] = s.to_bytes(2, "little")
    rom[0xFFDC:0xFFDE] = (s ^ 0xFFFF).to_bytes(2, "little")


def borrow_program(rom, target, piece, program):
    """An instrument of another piece of SoE for this piece's list: where SoE's own bytes of the program record, its volume envelope and
    its sample stand in the ROM (the list of `piece` loads them), with the numbers the record itself uses. The pitch envelope of the
    program must already be in the target's sound RAM (the vibrato of SoE's lead instruments is part of the base list)."""
    import m6_common as C
    src = soe_music.Image(rom, piece)
    a = src.aram
    pr = src.program(program)
    b = bytes(a[pr["at"]:pr["at"] + 6])
    w = soe_music.w16
    t = target.aram
    ptab, vtab, pitab = w(t, soe_music.PTR_BLOCK + 2), w(t, soe_music.PTR_BLOCK + 4), w(t, soe_music.PTR_BLOCK + 6)
    # every program can be borrowed into every group. Program, sample and envelope numbers are global in SoE (one
    # content per number over all 71 lists), so a number the target already loads is the same thing and is shared
    # (verified byte for byte), and what the target lacks is loaded with it: the volume envelope, the pitch envelope,
    # the pan envelope. A program with a fixed level (flags bit 0 clear: wood 70, mallet 90, the boss piece's texture
    # 64, the toms 69) needs no envelope.
    patab = w(t, soe_music.PTR_BLOCK + 8)
    if b[0] & 0x02:
        raise SystemExit(f"m6_mashup: program {program} uses a sample envelope (not written; no piece plays such a program)")
    if target.origin[ptab + 2 * program] >= 0:
        raise SystemExit(f"m6_mashup: the program number of program {program} is in use in the target piece")
    pcm, blocks, loops = C.brr_decode(a, pr["sample_start"], 4000)
    want = [("program", pr["at"], 6, ptab + 2 * program)]
    if b[0] & 0x01:
        e = w(a, w(a, soe_music.PTR_BLOCK + 4) + 2 * b[1])
        want.append(("volume envelope", e, 8 + a[e + 5], vtab + 2 * b[1]))
    want.append(("sample", pr["sample_start"] - 3, 3 + 9 * blocks, 0x1F00 + 4 * b[2]))
    if b[0] & 0x04:
        e = w(a, w(a, soe_music.PTR_BLOCK + 6) + 2 * b[3])
        want.append(("pitch envelope", e, 8 + 2 * a[e + 5], pitab + 2 * b[3]))
    if b[0] & 0x08:
        e = w(a, w(a, soe_music.PTR_BLOCK + 8) + 2 * b[4])
        want.append(("pan envelope", e, 8 + a[e + 5] * max(1, a[e + 6]), patab + 2 * b[4]))
    record_gen = False
    if pr.get("echo") and pr.get("echo_set", 0) != 0:
        # program 171 of piece $40 switches the driver to its echo set 1, which the target's list does not have; the
        # echo buffer then ran over the driver and the samples. Only programs on echo set 0 (the one every piece's
        # list has) or without echo are borrowed: with ECHO_SET_ZERO the program comes as a generated record on echo
        # set 0 (it then sounds in SoE's common echo)
        if not ECHO_SET_ZERO:
            raise SystemExit(f"m6_mashup: program {program} of piece ${piece:02X} uses echo set {pr['echo_set']} (only set 0 is in every list)")
        b = b[:5] + b"\x00"
        record_gen = True
    live = {r[2] for r in target.base + target.records}       # what the list (after its hooks) still loads
    chunks, tables, shared = [], {}, []
    for what, at, ln, entry in want:
        if what != "program" and target.origin[entry] >= 0:
            # the number is loaded in the target: the same content (global numbers). A sample whose record the version dropped (keep /
            # repack) is loaded again; anything else must be byte for byte the source's
            t_at = (w(t, entry) - 3) if what == "sample" else w(t, entry)
            if what == "sample" and t_at not in live:
                pass
            elif bytes(t[t_at:t_at + ln]) == bytes(a[at:at + ln]):
                shared.append(what)
                continue
            else:
                raise SystemExit(f"m6_mashup: the {what} number of program {program} is in use in the target piece")
        if what == "program" and record_gen:
            chunks.append((what, None, ln))
            tables[what] = entry
            continue
        off = src.origin[at]
        if off < 0 or list(src.origin[at:at + ln]) != list(soe_music.rom_offsets(off, ln)):
            raise SystemExit(f"m6_mashup: the {what} of program {program} is not one run of ROM bytes")
        chunks.append((what, off, ln))
        tables[what] = entry
    return {"program": program, "piece": piece, "bytes": b, "chunks": chunks, "loop_offset": pr["sample_loop"] - pr["sample_start"],
            "tables": tables, "shared_venv": "volume envelope" in shared, "shared": shared,
            "sound_ram_bytes": sum(ln for _, _, ln in chunks)}


# True = a program on another echo set than 0 is borrowed as a generated record on echo set 0 (experiments only)
ECHO_SET_ZERO = False
# (start, end) in the sound RAM for the borrowed programs' records, envelopes and samples, apart from the header and
# tracks (`tail = on`: the tracks go behind the piece, the samples into the piece's packed sample run). None: both one
# after the other in the free gap.
SAMPLE_REGION = None
ECHO_SLOT = 1  # table place of a piece's own echo set (`echo_slot`, set per recipe; inject)
# {new program number: program} dry copies (no echo bit) made by inject (`dry = on`)
CLONES = {}


def inject(rom, music, replaced, added, borrow=(), pad_to=None, records_hook=None, sample_at=None, extra_gen=(), no_echo=(), code=None,
           effects=(), echo_set=None, echo_on=(), echo_programs=(), voice_rules=False, placed=None):
    """replaced: {track index: bytes}, added: [bytes], borrow: [(piece, program)] instruments of other pieces of SoE.
    Returns (ROM bytes, report).
    pad_to: the header-and-tracks record is filled with zeros up to this many bytes.
    records_hook(img): changes img.records before the free gap is measured (e.g. a list without Ark's sounds).
    sample_at: {(piece, program): sound RAM address}: the borrowed program's record, envelope and sample go there one
    after the other instead of into the gap (the place of a sample of this list that the variant drops; the hook
    removes its record).
    effects: [(effect number, record bytes)] sound effects of other groups that this list defines too: the record goes
    behind the borrowed programs, the effect table's entry points at it (the record's programs must be loaded: by the
    target itself or as borrowed programs).
    echo_on: programs that get the echo bit (flags $10). echo_set: 12 bytes (EDL, EVOL L, EVOL R, EFB, FIR C0-C7) = an
    echo set of this piece's own under number 1 (the driver's echo set table has two entries; SoE's common set 0 from
    the base list stays as it is). echo_programs: the programs the piece plays; those with the echo bit get echo set 1
    (byte 5 of their record). The driver writes a program's echo set to the sound chip at every key-on of a program
    with echo ($0F2B-$0F6B).
    placed: {track index: (sound RAM address, bytes)}, a replaced track built for an address of its own (in the room
    of records a records_hook dropped) instead of behind the header; no record of the lists may write there."""
    img = soe_music.Image(rom, music)
    if records_hook:
        records_hook(img)
    n = len(img.tracks)
    top, end = free_gap(img)
    ptrs = list(img.tracks) + [0] * len(added)
    placed = dict(placed or {})
    for index, (addr, data) in sorted(placed.items()):
        if index in replaced or not 0 <= index < n:
            raise SystemExit(f"m6_mashup: placed track {index} is also replaced, or not a track of the piece")
        hit = [(ln, dst) for ln, _src, dst in img.base + img.records if dst < addr + len(data) and addr < dst + ln]
        if hit or (addr < end and top < addr + len(data)):
            raise SystemExit(f"m6_mashup: placed track {index} (${addr:04X}, {len(data)} bytes) overlaps "
                             f"{'the record at $%04X' % hit[0][1] if hit else 'the free gap of the header and tracks'}")
        ptrs[index] = addr
    header_len = 1 + 2 * len(ptrs)
    blob, at = bytearray(), top + header_len
    for index, data in sorted(replaced.items()):
        ptrs[index] = at + len(blob)
        blob += data
    for k, data in enumerate(added):
        ptrs[n + k] = at + len(blob)
        blob += data
    if code is not None:
        # (tools/soe_score.py): the sequence bytes as one block assembled for the address behind the header (top + 1 +
        # 2 * tracks), with the offset of every track's first byte in it (tracks may call into each other)
        data_, offs_ = code
        ptrs = [top + 1 + 2 * len(offs_) + o_ for o_ in offs_]
        blob = data_
    blob = bytes([len(ptrs)]) + b"".join(p.to_bytes(2, "little") for p in ptrs) + bytes(blob)
    if pad_to is not None:
        if pad_to < len(blob):
            raise SystemExit(f"m6_mashup: cannot pad {len(blob)} bytes to {pad_to}")
        blob += bytes(pad_to - len(blob))
    if len(ptrs) > 8 and not voice_rules:  # voice_rules = the caller wrote E5 on every track beyond the eighth
        raise SystemExit("m6_mashup: more than 8 tracks need a voice rule of their own (not written)")
    if len(ptrs) > 20:
        raise SystemExit("m6_mashup: the driver plays at most 20 tracks")
    # generated bytes (they stand in bank $F6 behind the list): (bytes, target in the sound RAM); SoE's own bytes: (length, ROM address, target)
    gen = [(blob, top), (top.to_bytes(2, "little"), img.song_table + 2 * music)] + list(extra_gen)  # extra_gen: 7
    gen += [(data, addr) for _i, (addr, data) in sorted(placed.items())]
    own = []
    ram = top + len(blob)
    split = None
    used_over, over_spans = 0, []
    if SAMPLE_REGION:
        if ram > end:
            raise SystemExit(f"m6_mashup: header and tracks ({len(blob)} bytes) do not fit into the {end - top} free bytes at ${top:04X}")
        split = end - ram                       # what the track region keeps free
        end_tracks = end
        ram, end = SAMPLE_REGION
        s_top = ram
    borrowed = []
    shared = {}  # two programs of one piece on the same sample (an L/R pair) load it once
    dry = {}
    for piece, program in borrow:
        bp = borrow_program(rom, img, piece, program)
        places = {}
        key = (piece, bp["bytes"][2])
        if key in shared:
            bp = {**bp, "chunks": [c for c in bp["chunks"] if c[0] != "sample"]}
            places["sample"] = shared[key]
        cur = sample_at.get((piece, program)) if sample_at else None
        if cur is None and split is not None:
            # (t14_schiff_C3_70 with `effects = 43:1B`): with a sample region (`tail = on`) a borrowed program that
            # the region can no longer hold goes behind the tracks instead, all its chunks one after the other in the
            # track region's free bytes. Before, such a list ended the build ("the borrowed programs do not fit into
            # the sample region") even with thousands of bytes free behind the tracks; a list that built before never
            # comes here (its programs all fit in turn). `split` is the one count of what is still free behind the
            # tracks (the dry copies below take from it as well).
            need = sum(ln for _what, _off, ln in bp["chunks"])
            if ram + need > end:
                if need > split:
                    raise SystemExit(f"m6_mashup: the borrowed program {program} ({need} bytes) fits neither into the sample region at "
                                     f"${s_top:04X} ({end - ram} bytes free) nor behind the tracks ({split} bytes free)")
                cur = end_tracks - split
                over_spans.append(f"${cur:04X}-${cur + need:04X}")
                split -= need
                used_over += need
        for what, off, ln in bp["chunks"]:
            if cur is not None:              # all chunks of this program in the given place (one after the other)
                at_c, cur = cur, cur + ln
            else:
                at_c, ram = ram, ram + ln
            places[what] = at_c
            if off is None:  # a generated program record (echo set 0)
                gen.append((bp["bytes"], at_c))
            else:
                own.append((ln, 0xC00000 | off, at_c))
        gen.append((places["program"].to_bytes(2, "little"), bp["tables"]["program"]))
        if "volume envelope" in bp["tables"]:  # a shared envelope keeps the target's own pointer
            gen.append((places["volume envelope"].to_bytes(2, "little"), bp["tables"]["volume envelope"]))
        if key not in shared and "sample" in places:  # a sample the target already loads keeps its directory entry
            start = places["sample"] + 3
            gen.append((start.to_bytes(2, "little") + (start + bp["loop_offset"]).to_bytes(2, "little"), bp["tables"]["sample"]))
            shared[key] = places["sample"]
        for what in ("pitch envelope", "pan envelope"):  # envelopes the target lacks come with the program
            if what in bp["tables"]:
                gen.append((places[what].to_bytes(2, "little"), bp["tables"][what]))
        borrowed.append({"program": program, "from_piece": piece, "record": bp["bytes"].hex(), "sound_ram_bytes": bp["sound_ram_bytes"],
                         "at": {k: f"${v:04X}" for k, v in places.items()}})
        if program in no_echo:
            dry[program] = (places["program"], bp["bytes"][0])
    # programs without echo. SoE's echo is a bit of the program record (flags $10); one generated byte after the
    # uploads writes the record's flags without it (the borrowed record at its new place, a program of the piece
    # itself at its own place)
    for program in no_echo:
        if program not in dry:
            pr = img.program(program)
            dry[program] = (pr["at"], pr["flags"])
        at_, flags_ = dry[program]
        gen.append((bytes([flags_ & ~0x10 & 0xFF]), at_))
    # dry copies (CLONES {new number: program}): the 6-byte record of a program (of the piece or borrowed) without its
    # echo bit, under a program number the target does not load, as generated bytes; the same envelope and sample (the
    # bass of a version on SoE's deep voice 67 without echo, the lead on 67 with it). SoE's own records stay
    # unchanged.
    ptab_ = soe_music.w16(img.aram, soe_music.PTR_BLOCK + 2)
    for new_no, program in sorted(CLONES.items()):
        if img.origin[ptab_ + 2 * new_no] >= 0 or any(b["program"] == new_no for b in borrowed):
            raise SystemExit(f"m6_mashup: program number {new_no} for the dry copy of {program} is in use in the target piece")
        bb = next((bytes.fromhex(b["record"]) for b in borrowed if b["program"] == program), None)
        rec = bytearray(bb if bb is not None else bytes(img.aram[img.program(program)["at"]:img.program(program)["at"] + 6]))
        rec[0] &= ~0x10 & 0xFF
        if split is not None and split >= 6:     # with tracks behind the piece: the copy behind the tracks while there is room
            at_ = end_tracks - split
            split -= 6
        else:
            at_ = ram
            ram += 6
        gen.append((bytes(rec), at_))
        gen.append((at_.to_bytes(2, "little"), ptab_ + 2 * new_no))
        borrowed.append({"program": new_no, "dry_copy_of": program, "record": bytes(rec).hex(), "sound_ram_bytes": 6, "at": {"program": f"${at_:04X}"}})
    echo_rep = None
    if echo_on or echo_set is not None:
        def place_(program):               # (address of the record, its flags byte as this list leaves it)
            if program in dry:
                return dry[program][0], dry[program][1] & ~0x10 & 0xFF
            bb_ = next((b_ for b_ in borrowed if b_["program"] == program), None)
            if bb_ is not None:
                return int(bb_["at"]["program"][1:], 16), bytes.fromhex(bb_["record"])[0]
            pr_ = img.program(program)
            return pr_["at"], pr_["flags"]
        flags_of = {}
        for program in sorted(set(echo_on)):
            if program in no_echo:
                raise SystemExit(f"m6_mashup: program {program} is in echo_on and in no_echo")
            at_, fl_ = place_(program)
            flags_of[program] = fl_ | 0x10
            gen.append((bytes([fl_ | 0x10]), at_))
        echo_rep = {"echo_on": sorted(set(echo_on))}
        if echo_set is not None:
            es_ = bytes(x & 0xFF for x in echo_set)
            if len(es_) != 12 or not 0 <= es_[0] <= img.echo_sets()["EDL"]:
                raise SystemExit(f"m6_mashup: echo_set needs 12 values, and its delay may not be longer than SoE's ({img.echo_sets()['EDL']}): "
                                 "the echo buffer of the group has no more room")
            etbl_ = soe_music.w16(img.aram, soe_music.PTR_BLOCK + 12)
            gen.append((es_, ram))
            # (`echo_slot = 0`): the piece's set takes table place 0, the place every program with echo names (music
            # and effects alike). Measured in the game: with place 1 every effect with echo wrote SoE's set 0 back for
            # some frames (the driver writes the set of the keyed program, $0F2B-$0F6B) and the feedback swept through
            # its extremes on the way there and back. With place 0 nothing switches. The table entry stays in the
            # sound RAM when another group is loaded: tools/tn_sfx.py writes SoE's own entry with every group's list.
            gen.append((ram.to_bytes(2, "little"), etbl_ + 2 * ECHO_SLOT))
            on_set = []
            for program in sorted(set(echo_programs) | set(echo_on)) if ECHO_SLOT else ():
                at_, fl_ = place_(program)
                if flags_of.get(program, fl_) & 0x10:
                    gen.append((bytes([1]), at_ + 5))
                    on_set.append(program)
            echo_rep.update({"echo_set_1": es_.hex(), "at": f"${ram:04X}", "table_entry": f"${etbl_ + 2 * ECHO_SLOT:04X}", "programs": on_set,
                             "slot": ECHO_SLOT})
            ram += 12
    effect_places = []
    etab_ = soe_music.w16(img.aram, soe_music.PTR_BLOCK + 14)
    for number, rec in effects:
        gen.append((bytes(rec), ram))
        gen.append((ram.to_bytes(2, "little"), etab_ + 2 * number))
        effect_places.append({"effect": number, "record": bytes(rec).hex(), "at": f"${ram:04X}", "table_entry": f"${etab_ + 2 * number:04X}"})
        ram += len(rec)
    if ram > end:
        if split is not None:
            raise SystemExit(f"m6_mashup: the borrowed programs ({ram - s_top} bytes) do not fit into the {end - s_top} free bytes of the sample "
                             f"region at ${s_top:04X}")
        raise SystemExit(f"m6_mashup: {ram - top} bytes do not fit into the {end - top} free bytes of the sound RAM at ${top:04X}")
    for index, (addr, data) in sorted(placed.items()):  # nothing else of this list lands on it
        others = [dst for b_, dst in gen if b_ is not data and dst < addr + len(data) and addr < dst + len(b_)] + \
                 [dst for ln_, _s, dst in own if dst < addr + len(data) and addr < dst + ln_]
        if others:
            raise SystemExit(f"m6_mashup: placed track {index} (${addr:04X}) overlaps generated bytes at ${others[0]:04X}")
    out = bytearray(rom)
    o = tn_sfx.f(NEW_BANK)
    records = list(img.records)
    list_len = 2 + 7 * (len(records) + len(own) + len(gen))
    gen_len = sum(len(b) for b, _ in gen)
    if any(b != 0xFF for b in out[o:o + list_len + gen_len]):
        raise SystemExit(f"m6_mashup: ROM at ${NEW_BANK:06X} is not free")
    data_at = NEW_BANK + list_len
    tail = bytearray()
    records += own
    for b, dst in gen:
        records.append((len(b), data_at + len(tail), dst))
        tail += b
    data = tn_sfx.pack(records) + bytes(tail)
    assert len(data) == list_len + gen_len
    out[o:o + len(data)] = data
    t = tn_sfx.f(tn_sfx.PTR_TABLE) + 3 * img.group
    old = bytes(out[t:t + 3])
    out[t:t + 3] = NEW_BANK.to_bytes(3, "little")
    fix_checksum(out)
    changed = [i for i in range(len(rom)) if out[i] != rom[i]]
    outside = [i for i in changed if not (o <= i < o + len(data)) and not (t <= i < t + 3) and not (0xFFDC <= i < 0xFFE0)]
    room = ({"sound_ram_bytes": ram - top, "sound_ram_free_before": end - top, "sound_ram_free_after": end - ram} if split is None else
            {"sound_ram_bytes": len(blob) + ram - s_top + used_over, "sound_ram_free_after": split + end - ram, "free_tracks": split,
             "free_samples": end - ram, "sample_region": f"${s_top:04X}-${end:04X}",
             **({"behind_tracks": over_spans} if used_over else {})})  # (0 bytes for every older list)
    return bytes(out), {"music": music, "list": img.group, "tracks_before": n, "tracks_after": len(ptrs), "replaced": sorted(replaced), "added": len(added),
                        "header_at": f"${top:04X}", "blob_bytes": len(blob), **room,
                        "borrowed": borrowed, **({"effects": effect_places} if effect_places else {}),
                        **({"echo": echo_rep} if echo_rep else {}),
                        "list_pointer": [old.hex(), NEW_BANK.to_bytes(3, "little").hex()], "rom_bytes_written": len(data),
                        "rom_bytes_changed_elsewhere": len(outside), "track_bytes": {**{f"replaced {k}": len(v) for k, v in replaced.items()},
                                                                                      **{f"added {n + k}": len(v) for k, v in enumerate(added)}}}


def solo_track(stretches, cycles=1):
    """only the notes laid into a track, the rest of the cycle(s) silent (to measure the motif's level alone)"""
    out, t = bytearray([0xFA, 0x00]), 0
    for start, end, setup, events, _, velocity, commands in sorted(stretches, key=lambda s: s[0]):
        out += rests(start - t, True) + setup + stretch_bytes(events, start, end, velocity, commands)
        t = end
    out += rests(cycles * CYCLE - t, True) + b"\xF9"
    return bytes(out)


_OFFSET = {}
TUNING = ""  # "measured": sounding_offset takes the measured offsets (music/pitch_table.json)
_MEASURED = {}


def sounding_offset(rom, program, piece):
    """semitones (with fraction) by which a note of `program` sounds above its note number: SoE's note numbers set the playback rate of
    the sample, each sample has its own pitch and tuning (the piece's flute sounds as written, SoE's lead an octave above, the low
    voice an octave below). Measured from the sample (tools/m6_common.py Sound)."""
    if TUNING == "measured":
        # the offset measured on the instrument (music/pitch_table.json) instead of the estimate from the sample's
        # period. The estimate is wrong for some programs, e.g. 76 (10.4 instead of 12: a lead on it sounds two
        # semitones high) and 106 (16.5 instead of 28.2); a recipe asks for the table with `tuning = measured`.
        if not _MEASURED:
            p_ = REPO / "music" / "pitch_table.json"
            _MEASURED.update(json.loads(p_.read_text(encoding="utf-8"))["programs"] if p_.exists() else {"-": None})
        t_ = _MEASURED.get(str(CLONES.get(program, program)))
        if t_ and t_.get("offset") is not None and t_.get("follows"):
            return t_["offset"]
        if t_:
            raise SystemExit(f"m6_mashup: program {program} has no pitch that follows the note number (music/pitch_table.json): no pitched line on it")
    if (program, piece) not in _OFFSET:
        import m6_common as C
        img = soe_music.Image(rom, piece)
        m = C.Sound(img).midi(60 * 20 - 900, img.program(program))
        if m is None:
            raise SystemExit(f"m6_mashup: program {program} has no pitch")
        _OFFSET[(program, piece)] = m - 60
    return _OFFSET[(program, piece)]


def build_variant(rom, tn, key, solo=False):
    """solo: the same notes, but every original note of the piece silent (the original tracks end at once).
    The pitches of a recipe are sounding pitches; the note numbers written into the track are corrected per program (sounding_offset)."""
    v = VARIANTS[key]
    img = soe_music.Image(rom, MUSIC)
    replaced, added, notes = {}, [], []
    home = {b["program"]: b["piece"] for b in v.get("borrow", ())}
    tuning = {}

    def written(events, program):
        off = sounding_offset(rom, program, home.get(program, MUSIC))
        shift = int(round(off))
        tuning[program] = {"sounds_above_note_number": shift, "off_pitch_cents": round((off - shift) * 100, 1)}
        return [(t, m - shift, ln, dv) for t, m, ln, dv in events]

    if solo:
        replaced = {i: b"\xF0" for i in range(len(img.tracks))}
    rounds = 1
    for ins in v.get("insert", ()):
        index = ins["track"]
        cycles = ins.get("cycles", 1)
        rounds = max(rounds, cycles)
        items = scan_track(img.aram, img.tracks[index])
        period = items[-1][0]
        stretches = []
        for st in ins["stretches"]:
            events, commands = [], []
            for ph in st["phrases"]:
                snd = lay_out(tn, ph)
                ev = written(snd, st["program"])
                events += ev
                if "detune" in ph:                  # a phrase's own detune inside a stretch (from its first note on)
                    d = ph["detune"] & 0xFFFF
                    commands.append((min(t for t, m, ln, dv in ev), bytes([0xE0, d & 0xFF, d >> 8])))
                notes += [{"track": index, "tick": t, "midi": m, "sounding": s[1], "length": ln, "program": st["program"], "velocity": st["velocity"] + dv,
                           "phrase": ph["source"]} for (t, m, ln, dv), s in zip(ev, snd)]
            # the state the original track has at the end of the stretch (program, velocity), set again behind it
            # (with several rounds: the same place of the track's own period)
            end_c = st["end"] - (st["end"] - 1) // period * period
            prog = vel = None
            for tick, kind, p, ln, dur in items:
                if tick >= end_c and kind != "command":
                    break
                if kind == "command" and img.aram[p] == 0xF5:
                    prog = img.aram[p + 1]
                if kind == "command" and img.aram[p] == 0xF2:
                    vel = img.aram[p + 1]
            restore = b"" if end_c >= period else bytes([0xF5, prog, 0xF2, vel])
            setup = bytes([0xF5, st["program"], 0xF2, st["velocity"]])
            if st.get("detune") or commands:
                # E0: an offset on the DSP pitch (units of 0.12 Hz for SoE's lead: the same shift in Hz for every
                # note). It moves the melody against the comb of SoE's echo (80 ms, inverted: a held tone is up to 5
                # dB weaker or stronger by its exact frequency). Taken back at the end of the stretch, also at the
                # track's end (a restart keeps the track's state).
                d = st.get("detune", 0) & 0xFFFF
                setup += bytes([0xE0, d & 0xFF, d >> 8])
                restore = bytes([0xE0, 0, 0]) + restore
            stretches.append((st["start"], st["end"], setup, events, restore, st["velocity"], commands))
        replaced[index] = solo_track(stretches, cycles) if solo else insert_track(img, index, stretches, cycles)
    for tr in v.get("add", ()):
        events = []
        for ph in tr["phrases"]:
            snd = lay_out(tn, ph)
            ev = written(snd, tr["program"])
            events += ev
            notes += [{"track": len(img.tracks) + len(added), "tick": t, "midi": m, "sounding": s[1], "length": ln, "program": tr["program"],
                       "velocity": tr["velocity"] + dv, "phrase": ph["source"]} for (t, m, ln, dv), s in zip(ev, snd)]
        added.append(new_track(events, tr["program"], tr["velocity"], tr.get("volume"), tr.get("priority"), tr.get("pan_offset"), tr.get("detune")))
    out, report = inject(rom, MUSIC, replaced, added, [(b["piece"], b["program"]) for b in v.get("borrow", ())])
    report["variant"] = key
    report["title"] = v["title"]
    report["notes"] = len(notes)
    report["instruments"] = tuning
    report["motif_ticks"] = sum(n["length"] for n in notes)
    report["motif_period_cycles"] = rounds
    report["motif_share_of_cycle"] = round(sum(n["length"] for n in notes) / (rounds * CYCLE), 3)
    return out, report, notes


def build_reference(rom, tn, key):
    """SoE's own piece, loaded exactly like variant `key`: the same upload list (records, lengths, targets, the borrowed
    instrument), but the header points to SoE's own tracks, and where the variant's tracks stand there are zeros that
    nothing reads. The game's loader takes the same time for both ROM copies, so a fight with the same keys and random
    numbers runs alike frame by frame."""
    _, report, _ = build_variant(rom, tn, key)
    v = VARIANTS[key]
    out, rep = inject(rom, MUSIC, {}, [], [(b["piece"], b["program"]) for b in v.get("borrow", ())], pad_to=report["blob_bytes"])
    rep["reference_for"] = key
    return out, rep


def pos(t):
    bar, r = divmod(t, BAR)
    beat = r / 24 + 1
    return f"T{bar + 1}:{beat:g}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("list", "build", "show"))
    ap.add_argument("variant", nargs="?")
    ap.add_argument("--rom", default=str(REPO / "build" / "evernigma.sfc"))
    a = ap.parse_args()
    if a.cmd == "list":
        for k, v in VARIANTS.items():
            print(f"{k}: {v['title']}")
        return 0
    rom = Path(a.rom).read_bytes()
    tn = tn_music.TN.read_bytes()
    out, report, notes = build_variant(rom, tn, a.variant)
    report["base_rom_sha256"] = hashlib.sha256(rom).hexdigest().upper()
    report["rom_sha256"] = hashlib.sha256(out).hexdigest().upper()
    if a.cmd == "show":
        for n in notes:
            print(f"track {n['track']} {pos(n['tick']):>9s} sounds {name(n['sounding']):<4s} (written {name(n['midi'])}) {n['length']:3d} ticks  "
                  f"program {n['program']} velocity {n['velocity']}  ({n['phrase']})")
        print(json.dumps(report, indent=1))
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.variant}.sfc").write_bytes(out)
    # the report holds numbers only (no notes): what was built, where, how big
    (OUT / f"{a.variant}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
