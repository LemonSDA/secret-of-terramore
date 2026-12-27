"""Terranigma pieces rebuilt with SoE instruments: the arranger.

A recipe names voices and tick ranges of a piece in the user's Terranigma ROM and says which SoE instrument plays
them, how they are transposed, how loud they are and where they stand in the stereo image. This module turns that into
track bytes of SoE's sound driver (format: tools/soe_music.py). It started with the boss fight against Thraxx
(Terranigma's music table entry 4, "Fight Against Powerful Enemies"); the variants of that time are still here as
Python recipes, the newer pieces are text recipes read by tools/music_recipe.py.

Nothing of Terranigma is stored here: the notes are read from the user's ROM (tools/tn_music.py) and written into a
copy of the ROM being built (tools/m6_mashup.py inject: the piece's load list copied with a new header and tracks in
the free sound RAM; SoE's samples, echo and effect data stay untouched). Sections that repeat are written once per
track and played again through SoE's call command F6 (record: target, end, count 1, transpose 0, velocity scale 1.0,
no programs).

Usage
  python tools/m6_boss.py list
  python tools/m6_boss.py build KEY [--rom ROM]          writes build/m6/<KEY>.sfc and .json
  python tools/m6_boss.py show KEY                       tracks, programs, bytes, sound RAM
"""
import json
import math
import sys
from pathlib import Path


def find_repo():
    for d in Path(__file__).resolve().parents:
        if (d / "tools" / "soe_music.py").exists():  # soe_music.py is in the builder package, testenv.py not
            return d
    raise SystemExit("m6_boss: no checkout with tools/ above this file")


REPO = find_repo()
sys.path.insert(0, str(REPO / "tools"))
import m6_mashup as M  # noqa: E402
import music_courses  # noqa: E402
import soe_live  # noqa: E402
import soe_music  # noqa: E402
import tn_music  # noqa: E402
import tn_sfx  # noqa: E402

OUT = M.OUT
TN_TABLE = 4                      # "Fight Against Powerful Enemies" (Terranigma wiki, page "Music"; the regular boss theme)
BODY = (74, 8762)                 # one loop of the theme in Terranigma's ticks: the pattern list jumps back to its second entry (tick 74)
SECTIONS = [(74, "A"), (842, "Br"), (1130, "A"), (1898, "B"), (5066, "A"), (5834, "Br"), (6122, "C")]
SIXTEENTH = 5                     # SoE ticks per sixteenth: 150 BPM
TN_SIXTEENTH = 12                 # Terranigma ticks per sixteenth at its tempo 66 (161 BPM)
TN_TEMPO = 66  # the Terranigma tempo value that maps to SIXTEENTH SoE ticks per sixteenth (other pieces set it)
BAR = 16 * SIXTEENTH              # SoE ticks per 4/4 bar


def tn_ms(events_tempo):
    """Terranigma tick -> ms from the piece's start, with its tempo changes (tick = 512 / tempo ms)"""
    ch = sorted((e["tick"], e["value"]) for e in events_tempo)

    def ms(t):
        out, last_t, last_v = 0.0, 0, TN_TEMPO
        for tick, v in ch:
            if tick >= t:
                break
            out += (tick - last_t) * 512.0 / last_v
            last_t, last_v = tick, v
        return out + (t - last_t) * 512.0 / last_v
    return ms


SECTION_CUT = True  # music_bench sets it per recipe (`section_cut = off`)
# per recipe (`slides = target`): a note Terranigma slides to another tone and rests on for most of its time gets that
# tone (tn_music.settled_midi); "": the written note, as before `slides = glide`: the written note, and Terranigma's
# slide commands as SoE's slide script EB behind it (glide_bytes; lean tracks only)
SLIDES = ""
GLIDES = {}              # with `slides = glide`: Terranigma voice -> {SoE tick of a note's start: [(first tick of the slide after
                         # the start, its last tick, the pitch it reaches in 1/20 semitones against the written note)]}
# courses inside a note through our extension of SoE's driver (src/courses_spc.asm, tools/music_courses.py). Recipe
# key `courses = vibrato, volume` (lean tracks only); without it nothing here is used and every recipe builds as
# before.
GAIN_SPANS = []  # per recipe (`gain_spans`): [(Terranigma tick from, to, dB)] on every voice's notes
COURSES = frozenset()    # "vibrato": Terranigma's vibrato settings as command E8 00; "volume": a volume fade inside a note as a ramp
COURSES_MIN_DB = 1.5     # `courses_min_db`: a note gets a ramp if its level moves by at least this much while it sounds
COURSES_TICK_MS = None   # one sequencer tick of the piece in ms (build_variant, from the recipe's `tempo`)
INTRO_COURSES = False  # (`intro_courses = on`): slides and courses in a piece with an intro too (lean_intro_track)
WRITTEN = {"vibrato_commands": 0, "ramps": 0, "glides": 0}  # what lean_track wrote (build_variant's report)
# the smarter voice choice for Ark's tones in the groups of these music numbers: the desert $0A
ALLOC_MUSIC = (0x0A,)
# only the ROM's build switches it on (tools/area_music.py and tools/thraxx_music.py builder_data)
ALLOC_ON = False
# per music number: (the voices of the piece's melody and bass, never Ark's; the other voices in the order a free one
# is preferred: unused voices first, then the tracks with the fewest notes, ties the higher voice)
ALLOC_PLAN = {0x0A: ((1, 3), (0, 7, 5, 6, 2, 4)), 0x01: ((2, 3, 4), (7, 1, 6, 5, 0))}
VIBS = {}                # Terranigma voice -> {SoE tick of a note's start: (d, s, t) of music_courses.vibrato}
RAMPS = {}  # Terranigma voice -> {SoE tick of a note's start: {"bytes": the ramp command,...}}
# `drop_records = 1F44, BF25,...` (sound RAM addresses where SoE's records of the group's list begin): those records
# are left out of the list. The build refuses it unless everything the group can read in their room is written by
# records of ours and reached only through pointers of ours (tools/soe_live.py, drop_check). `track_at = 5:BFED`: the
# piece's track 5 at this address (in the room of dropped records) instead of behind the other tracks.
DROP_RECORDS = ()
TRACK_AT = {}


def trill_course(e, start, end, tl):
    """a note Terranigma writes with a trill (more slide
    commands than STEP_MAX_SLIDES, alternating between a tone 1-3 semitones above the note and the note itself, the first one up) as
    the trill form of the vibrato command, (d, s, t) of music_courses.trill; the note itself is written plain. Only the changes that
    fall inside the note's sounding length count. None: no such trill (the note is written as before)."""
    sl = e.get("slides") or []
    if len(sl) <= STEP_MAX_SLIDES:
        return None
    m = e["midi"]
    up = int(round(sl[0]["to_midi"] - m))
    if not 1 <= up <= 3:
        return None
    for k, s in enumerate(sl):
        if abs(s["to_midi"] - (m + up if k % 2 == 0 else m)) > 1e-6:
            return None
    mids = []
    for s in sl:
        a = tl(e["tick"] + s.get("at", 0) + s["delay"]) - start
        b = tl(e["tick"] + s.get("at", 0) + s["delay"] + max(1, s["ticks"])) - start
        mids.append((a + b) / 2.0 * COURSES_TICK_MS)               # ms after the note's start, as step_bytes cuts a slide
    mids = [x for x in mids if x < (end - start) * COURSES_TICK_MS]
    if len(mids) < 3:
        return None
    passes = int(round((mids[-1] - mids[0]) / (len(mids) - 1) / music_courses.PASS_MS))
    if not 1 <= passes < music_courses.TRILL or abs(mids[0] - passes * music_courses.PASS_MS) > music_courses.PASS_MS:
        return None                                              # the driver's first change comes `passes` after the key-on
    return music_courses.trill(len(mids), passes, up)


def note_ramp(e, sound_ms, amp, aref, velocity):
    """the volume ramp of a note whose voice volume moves while it sounds (Terranigma: a fade running at
    the key-on or begun behind a tie). None, or {"dv": the note's velocity offset (its loudest level instead of the mean that
    `dynamics = original` writes), "bytes": the ramp command, "db": the level change, "wait"/"passes": in 20 ms passes}.
    One straight ramp of the volume factor from the first to the last tick the volume moves; the driver squares the volume, so
    the level between the ends is up to 2.7 dB (for a fall of 24 dB) above the original's curve."""
    tick_ms = 512.0 / TN_TEMPO
    course = tn_music.volume_course(e)
    slot = len(course) - 1
    sound = max(1, slot - (e.get("length", slot) - e.get("gate", e.get("length", slot))))
    sound = min(sound, int(sound_ms / tick_ms))
    if sound < 2:
        return None
    course = course[:sound + 1]
    vmax = max(course)
    moving = [k for k in range(sound) if abs(course[k + 1] - course[k]) > 1e-6]
    if vmax <= 0 or not moving:
        return None
    k0, k1 = moving[0], moving[-1] + 1
    f0, f1 = (course[k0] / vmax) ** 2, (course[k1] / vmax) ** 2
    floor = 10 ** (-48 / 20.0)
    db = 20 * math.log10(max(f1, floor) / max(f0, floor))
    if abs(db) < COURSES_MIN_DB:
        return None
    wait = int(round(k0 * tick_ms / music_courses.PASS_MS))
    passes = max(1, int(round((k1 - k0) * tick_ms / music_courses.PASS_MS)))
    if wait > 255 or passes > 255:
        return None
    vol, end = tn_music.note_volume_span(e)
    eff2 = (vol * vol + vol * end + end * end) / 3.0
    if eff2 <= 0:                              # the mean the note's amplitude was computed with: no level to scale from
        return None
    peak = amp * vmax * vmax / eff2
    step = int(round(20 * math.log10(max(min(peak / aref, 1.4), 1e-3))))
    vel = max(1, min(127, int(round(velocity * 10 ** (step / 20.0)))))
    written = vel / float(velocity)            # the level the note is written with, against the voice's loud level
    a = max(1, min(music_courses.FULL, int(round(music_courses.FULL * peak * f0 / aref / written))))
    z = max(1, min(music_courses.FULL, int(round(music_courses.FULL * peak * f1 / aref / written))))
    if a == z:
        return None
    data, last = music_courses.ramp(a, z, wait, passes)
    return {"dv": vel - velocity, "bytes": data, "db": round(db, 1), "wait": wait, "passes": passes, "from": a, "to": last}


class Timeline:
    """Terranigma ticks -> SoE ticks of the body (the boss theme's own time line, scaled: 12 Terranigma ticks at tempo 66 = 5 SoE ticks)"""
    def __init__(self, piece):
        self.ms = tn_ms(piece["tempo"])
        self.t0 = self.ms(BODY[0])
        self.k = SIXTEENTH / (TN_SIXTEENTH * 512.0 / TN_TEMPO)

    def __call__(self, t):
        return int(round((self.ms(t) - self.t0) * self.k))

    @property
    def length(self):
        return self(BODY[1])


def voice_notes(piece, voice, tl, transpose=0, percussion=None, gate=None, dynamics=None, velocity=100):
    """[(soe tick, sounding midi, soe length, velocity offset)] of a Terranigma voice in the body; percussion: True only percussion notes,
    False only pitched notes, None both. A note never runs into the next one or over the end of its section.
    gate: None = every note lasts its whole value (legato, as before); "source" = as long as Terranigma's own
    gate time lets it sound (the final battle's bass: 46 % of an eighth, a dry staccato with silence between the notes); a number
    0 < g <= 1 = that share of the note value. The rest of the value is silence (the key is released)."""
    v = next(x for x in piece["voices"] if x["voice"] == voice)
    ev = [e for e in v["events"] if e.get("note") is not None and BODY[0] <= e["tick"] < BODY[1]
          and (percussion is None or bool(e.get("percussion")) == percussion)]
    bounds = [s for s, _ in SECTIONS] + [BODY[1]]
    vel = [e.get("velocity", 200) for e in ev]
    mid = sorted(vel)[len(vel) // 2] if vel else 200
    # dynamics "source": Terranigma sets a volume per voice over the piece besides the velocity of each note (the boss
    # theme's counter voice 5 runs from 0 to 200, its drums from 35 to 230): the level of every note against the
    # voice's loud level (90th percentile of velocity x volume) scales the track's velocity (in steps of 4, at least
    # 0.3 of it); a note at volume 0 is left out "volume": only the voice's volume (it changes with the sections, so
    # few velocity commands and repeated bars stay equal), on top of the small accents from the note velocities that
    # way A always wrote (not for percussion)
    lv = [(e.get("velocity", 200) if dynamics == "source" else 1) * e.get("volume", 255) for e in ev]
    ref = (sorted(lv)[int(0.9 * (len(lv) - 1))] or 1) if lv else 1
    # dynamics "original": the level of every note as Terranigma's driver sets it (tn_music.note_amplitude: velocity,
    # the voice's volume with its fades, the master volume, squared), against the voice's loud level (90th
    # percentile), as SoE's velocity (SoE's volume registers follow velocity x track volume linearly, measured), in
    # steps of 1 dB. A note the original plays with its volume registers at 0 is left out. "volume" and "source" scale
    # linearly and stop at 0.3 of the level: they halve the original's range in dB (a figure that fades from note to
    # note stays almost level).
    amp = [tn_music.note_amplitude(e) for e in ev] if dynamics == "original" else []
    aref = (sorted(a_ for a_, _s in amp)[int(0.9 * (len(amp) - 1))] or 1.0) if amp else 1.0
    out = []
    for i, e in enumerate(ev):
        if dynamics in ("source", "volume") and not e.get("volume", 255):
            continue
        if dynamics == "original" and amp[i][1]:
            continue
        start = tl(e["tick"])
        # (`section_cut = off`): a note may sound across the end of its section (Europe: the chord, the lead and the
        # bass enter 4 to 8 ticks before the bar line the recipe names as a section; cut there they lasted 60 to 100
        # ms instead of 1.2 s)
        sec_end = next(b for b in bounds if b > e["tick"]) if SECTION_CUT else BODY[1]
        value = e.get("ticks", e["length"])
        end_tn = min(e["tick"] + value, sec_end, ev[i + 1]["tick"] if i + 1 < len(ev) else BODY[1])
        if gate == "source":
            end_tn = min(end_tn, e["tick"] + max(1, value - (e["length"] - e["gate"])))
        elif gate:
            end_tn = min(end_tn, e["tick"] + max(1, int(round(value * float(gate)))))
        end = tl(end_tn)
        if end <= start:
            continue
        dv = int(round((e.get("velocity", mid) - mid) / 255.0 * 40))
        if dynamics in ("source", "volume"):
            ratio = max(0.3, min(1.15, lv[i] / ref))
            accent = dv if (dynamics == "volume" and not percussion) else 0
            dv = max(1, min(127, int(round(velocity * ratio / 4.0)) * 4 + accent)) - velocity
        elif dynamics == "original":
            step = int(round(20 * math.log10(max(min(amp[i][0] / aref, 1.4), 1e-3))))
            dv = max(1, min(127, int(round(velocity * 10 ** (step / 20.0))))) - velocity
        trill = trill_course(e, start, end, tl) if "trill" in COURSES and not e.get("percussion") else None
        if trill:  # the trill takes the note's vibrato command
            VIBS.setdefault(voice, {})[start] = trill
        elif "vibrato" in COURSES and e.get("vibrato") and not e.get("percussion"):
            vb = music_courses.vibrato(e["vibrato"][0], e["vibrato"][1], e["vibrato"][2], 512.0 / TN_TEMPO)
            if vb:
                VIBS.setdefault(voice, {})[start] = vb
        if "volume" in COURSES and dynamics == "original" and not e.get("percussion"):
            rp = note_ramp(e, (end - start) * COURSES_TICK_MS, amp[i][0], aref, velocity)
            if rp:
                dv = rp["dv"]
                RAMPS.setdefault(voice, {})[start] = rp
        if SLIDES in ("glide", "step") and e.get("slides") and not trill:
            GLIDES.setdefault(voice, {})[start] = [
                (tl(e["tick"] + s.get("at", 0) + s["delay"]) - start, tl(e["tick"] + s.get("at", 0) + s["delay"] + max(1, s["ticks"])) - start,
                 20 * (s["to_midi"] - e["midi"])) for s in e["slides"]]
        out.append((start, (tn_music.settled_midi(e) if SLIDES == "target" else e["midi"]) + transpose, end - start, dv))
    # no overlaps after rounding
    clean = []
    for n in out:
        if clean and clean[-1][0] + clean[-1][2] > n[0]:
            p = clean[-1]
            clean[-1] = (p[0], p[1], max(1, n[0] - p[0]), p[3])
        if not clean or clean[-1][0] < n[0]:
            clean.append(n)
    return clean


def voice_instruments(piece, voice, tl):
    """{soe tick: Terranigma instrument number} of a voice's notes in the body"""
    v = next(x for x in piece["voices"] if x["voice"] == voice)
    return {tl(e["tick"]): e.get("instrument") for e in v["events"] if e.get("note") is not None and BODY[0] <= e["tick"] < BODY[1]}


SURROUND_CENTRE = None  # `surround_centre = 25`: see voice_places


def voice_places(piece, voice, tl, tn):
    """[(soe tick, SoE pan offset)] of a voice in the body, one entry per change: every note at the place Terranigma
    gives it. Terranigma: left = table[pan], right = table[20 - pan] (the driver's pan table, the pan with its fades
    at the note's start); SoE: left share = 0.5 + offset / 100, so offset = 50 x (left - right) / (left + right),
    positive = left. The phase bits of Terranigma's pan byte (one side inverted) have no counterpart in SoE's driver:
    such a note keeps the place of its two volumes.

    `surround_centre = N` in [piece]: a note the original plays with one side inverted (surround) sounds wide there,
    on both ears, not at a side. With the key such a note goes to the middle when its place is further out than N (SoE
    pan offset, 50 = all on one side); the notes without inverted phase keep their place."""
    table = tn[tn_sfx.TN_PAN:tn_sfx.TN_PAN + 21]
    v = next(x for x in piece["voices"] if x["voice"] == voice)
    out = []
    for e in v["events"]:
        if e.get("note") is None or not BODY[0] <= e["tick"] < BODY[1]:
            continue
        p_ = int(round(e.get("pan_f", e.get("pan", 10)))) % 21
        left, right = table[p_], table[20 - p_]
        off = int(round(50.0 * (left - right) / max(left + right, 1)))
        if SURROUND_CENTRE is not None and e.get("pan_phase", 0) in (1, 2) and abs(off) > SURROUND_CENTRE:
            off = 0
        t = tl(e["tick"])
        if not out or out[-1][1] != off:
            if out and out[-1][0] == t:
                out[-1] = (t, off)
            else:
                out.append((t, off))
    return out


def thraxx_events(rom, track):
    """SoE's own Thraxx track (music $01) as [(tick, written note, length)] of one period, retimed from 6 to SIXTEENTH ticks per sixteenth"""
    img, seq = soe_music.decode(rom, M.MUSIC)
    d = soe_music.describe(img, seq)
    tr = d["tracks"][track]
    ev = [(e["t"] * SIXTEENTH // 6, e["note"], max(1, e["length"] * SIXTEENTH // 6), e["velocity"]) for e in tr["events"] if e["kind"] == "note"]
    return ev, tr["period_ticks"] * SIXTEENTH // 6, tr["events"][0]["program"] if tr["events"] else None


def lay_ostinato(pattern, period, tl, restart="section", bar_only=False):
    """an ostinato of SoE's piece along the boss theme's form: it starts again at every section's first bar (sections of the boss theme have
    whole and half bars: 4, 1.5, 4, 16.5, 4, 1.5, 13.75), cut at the section's end. bar_only: the pattern is one hit per bar (the bass drum)"""
    out = []
    bounds = [(tl(s), name) for s, name in SECTIONS] + [(tl.length, None)]
    for (s, _), (e, _) in zip(bounds, bounds[1:]):
        t = s
        while t < e:
            for (pt, note, ln, vel) in pattern:
                a = t + pt
                if a >= e:
                    break
                out.append((a, note, min(ln, e - a), vel))
            t += period
    return out


# --- writing tracks: sections, repeats through F6 -------------------------------------------------------------------------------------
def section_spans(tl):
    b = [(tl(s), name) for s, name in SECTIONS] + [(tl.length, None)]
    return [(s, e, name) for (s, name), (e, _) in zip(b, b[1:])]


def units(events, spans):
    """the track cut into units: the bars of every section (from the section's first beat; the last one may be shorter), merged where a
    note sounds across a bar line (a unit's notes always start and end inside it)"""
    bounds = []
    for s, e, _ in spans:
        b = s
        while b < e:
            bounds.append(b)
            b += BAR
    end = spans[-1][1]
    keep = [b for b in bounds if not any(t < b < t + ln for t, m, ln, dv in events)]
    keep = sorted(set(keep + [spans[0][0]]))
    return list(zip(keep, keep[1:] + [end]))


def track_parts(events, spans, velocity, changes=None, pans=None):
    """the track's byte parts: per unit (bar) either bytes, the first time its events occur, or a call of the earlier unit with the same
    events; consecutive calls of one unit become one call with a count. Every unit ends with the track's base velocity again (a note
    with its own offset sets F2; the next unit must not inherit it). events: written notes [(tick, written midi, length, dv)].
    changes (Terranigma's instrument changes inside a voice): [(tick, program)] sorted; every unit then sets
    its program at its start (F5) and at each change inside it, and the program belongs to the unit's identity (a call replays it).
    pans (SoE changes the pan inside a track 204 times): [(tick, pan offset)] sorted, written the same way (FB)"""
    parts, seen = [], {}
    for s, e in units(events, spans):
        rel = tuple((t - s, m, ln, dv) for t, m, ln, dv in events if s <= t < e)
        cmds = []
        notes_rel = rel
        if changes:
            start_prog = next((p for t, p in reversed(changes) if t <= s), changes[0][1])
            inner = tuple((t - s, p) for t, p in changes if s < t < e)
            rel = (start_prog, inner, rel)
            cmds = [(s, bytes([0xF5, start_prog]))] + [(t + s, bytes([0xF5, p])) for t, p in inner]
        if pans:
            start_pan = next((p for t, p in reversed(pans) if t <= s), pans[0][1])
            inner_p = tuple((t - s, p) for t, p in pans if s < t < e)
            rel = ("pan", start_pan, inner_p, rel)
            cmds = sorted(cmds + [(s, bytes([0xFB, start_pan & 0xFF]))] + [(t + s, bytes([0xFB, p & 0xFF])) for t, p in inner_p],
                          key=lambda c: c[0])
        key = (e - s, rel)
        if key in seen:
            target = seen[key]
            if parts and parts[-1][0] == "call" and parts[-1][1] == target and parts[-1][2] < 255:
                parts[-1] = ("call", target, parts[-1][2] + 1)
            else:
                parts.append(("call", target, 1))
            continue
        notes_ = notes_rel
        b = bytearray(M.stretch_bytes([(t + s, m, ln, dv) for t, m, ln, dv in notes_], s, e, velocity, cmds))
        if cmds and not notes_:
            b = bytearray(b"".join(c for t, c in cmds if t == s)) + b   # a unit without notes still sets its program / pan (the next call may rely on it)
        if any(dv for *_, dv in notes_):
            b += bytes([0xF2, velocity & 0x7F])
        seen[key] = len(parts)
        parts.append(("bytes", bytes(b), len(notes_)))
    return parts


def assemble(parts, base, head, plist=False):
    """bytes of a track at sound RAM address base: head (setup commands), the parts, F9. A call = F6 target end count 0000 0001 00.
    plist: the call carries the program list [FF], as every call of SoE's own pieces does. Inside a call the
    driver takes the program of an F5 from the call's list ($FF = keep the F5's own); without a list it reads the byte behind the
    record as a program (found with the desert's pulse voice: a repeated bar that sets its program played programs 245 and 246 and the
    driver stopped). Needed whenever the called bars hold program changes (`instruments`)."""
    out = bytearray(head)
    starts = {}
    for i, part in enumerate(parts):
        if part[0] == "bytes":
            starts[i] = (base + len(out), base + len(out) + len(part[1]))
            out += part[1]
        elif plist:
            a, b = starts[part[1]]
            out += bytes([0xF6, a & 0xFF, a >> 8, b & 0xFF, b >> 8, part[2], 0x00, 0x00, 0x00, 0x01, 0x01, 0xFF])
        else:
            a, b = starts[part[1]]
            out += bytes([0xF6, a & 0xFF, a >> 8, b & 0xFF, b >> 8, part[2], 0x00, 0x00, 0x00, 0x01, 0x00])
    out.append(0xF9)
    return bytes(out)


def part_spans(events, spans):
    """the (start, end) ticks each part of track_parts(events, spans,...) covers (a merged call covers its units)"""
    out, seen, last = [], {}, None
    for s, e in units(events, spans):
        rel = tuple((t - s, m, ln, dv) for t, m, ln, dv in events if s <= t < e)
        key = (e - s, rel)
        if key in seen:
            if last is not None and last[0] == "call" and last[1] == seen[key] and out[-1][2] < 255:
                out[-1] = (out[-1][0], e, out[-1][2] + 1)
                continue
            out.append((s, e, 1))
            last = ("call", seen[key])
            continue
        seen[key] = len(out)
        out.append((s, e, 1))
        last = ("bytes", None)
    return [(s, e) for s, e, _ in out]


def part_addresses(parts, base, head_len):
    """sound RAM (start, end) of every 'bytes' part of a track assembled at `base` with a head of head_len bytes"""
    starts, at = {}, base + head_len
    for i, part in enumerate(parts):
        if part[0] == "bytes":
            starts[i] = (at, at + len(part[1]))
            at += len(part[1])
        else:
            at += 11
    return starts


def copy_track(src_parts, src_spans, src_starts, head, allowed, transpose=0, delay=0):
    """a track that plays another track's bars again through SoE's call command F6 (its own program, volume,
    detune from `head`), where allowed(start tick) is true, and rests elsewhere. transpose in semitones (F6: 1/20 semitone).
    delay: ticks of rest in front; the last part must then be a rest of at least `delay` ticks (the loop keeps its length)."""
    out = bytearray(head)
    if delay:
        out += rests(delay, False)
    tr = (int(round(transpose * 20)) & 0xFFFF).to_bytes(2, "little")
    n = len(src_parts)
    run = None                      # a run of consecutive 'bytes' parts that lie one after the other in the sound RAM: one call

    def flush():
        nonlocal run
        if run:
            out.extend(bytes([0xF6, run[0] & 0xFF, run[0] >> 8, run[1] & 0xFF, run[1] >> 8, 1]) + tr + bytes([0x00, 0x01, 0x00]))
        run = None
    for i, (part, (s, e)) in enumerate(zip(src_parts, src_spans)):
        dur = e - s - (delay if i == n - 1 else 0)
        if allowed(s):
            if i == n - 1 and delay:
                raise SystemExit("m6_boss: a delayed copy must rest in the last part")
            if part[0] == "bytes":
                a, b = src_starts[i]
                if run and run[1] == a:
                    run = (run[0], b)
                else:
                    flush()
                    run = (a, b)
                continue
            flush()
            a, b = src_starts[part[1]]
            out += bytes([0xF6, a & 0xFF, a >> 8, b & 0xFF, b >> 8, part[2]]) + tr + bytes([0x00, 0x01, 0x00])
        else:
            flush()
            out += rests(dur, False)
    flush()
    out.append(0xF9)
    return bytes(out)


def rests(ticks, released):
    return M.rests(ticks, released)


def tick_seconds(key):
    """seconds per sequencer tick of a variant: 20 ms, or 20 ms * 256 / tempo with SoE's tempo command"""
    t = VARIANTS[key].get("tempo") if key in VARIANTS else None
    return soe_music.TICK_MS / 1000.0 * (256.0 / t if t else 1.0)


def glide_bytes(midi, length, segs):
    """(`slides = glide`, step 0 of the driver extension, E3): a note whose pitch glides as Terranigma's
    slide commands say, written with SoE's own slide script: the note up to the first step, EB, then per sequencer tick of a slide
    one step (hl: pitch += h - 8 twentieths of a semitone, then wait l ticks; 03 dd: pitch += dd; 01 ll: wait), 00 ends the script
    when the note's length is over. segs: [(first tick, last tick, pitch reached)] after the note's start; a slide moves in a
    straight line and arrives at its last tick, a slide of no length is one step. What lies behind the note's end is cut off, as
    in the original. No slide inside the note: the plain note."""
    steps, frm = {}, 0
    for a, b, to in segs:
        n = b - a
        if n <= 0:
            steps[max(a, 1)] = to
        else:
            for k in range(1, n + 1):
                steps[a + k] = int(round(frm + (to - frm) * k / float(n)))
        frm = to
    ev = [(t, x) for t, x in sorted(steps.items()) if 1 <= t < length]
    if not ev:
        return M.note_bytes(midi, length)
    out, cur = bytearray(M.note_bytes(midi, ev[0][0])) + b"\xEB", 0
    for i, (t, x) in enumerate(ev):
        gap = (ev[i + 1][0] if i + 1 < len(ev) else length) - t
        d = x - cur
        cur = x
        if -7 <= d <= 7:
            out.append(((d + 8) << 4) | min(gap, 15))
            gap -= min(gap, 15)
        else:
            while d:
                s = max(-128, min(127, d))
                out += bytes([0x03, s & 0xFF])
                d -= s
            if gap <= 15:
                out.append(0x80 | gap)
                gap = 0
        while gap > 0:
            out += bytes([0x01, min(gap, 255)])
            gap -= min(gap, 255)
    out.append(0x00)
    return bytes(out)


STEP_MAX_SLIDES = 2      # `slides = step`: a note with more slide commands than this (a written trill) stays as written


def step_bytes(midi, length, segs):
    """(`slides = step`, the short form of `slides = glide`): the note on its written tone, then for every
    slide of Terranigma one tied note (SoE's command F4: the next note only changes the pitch, no key-on) on the tone the slide
    reaches, from the middle of the slide on. 3 bytes per slide instead of 8 to 11 of the slide script; the tone moves in one
    step where the script moved in one step per sequencer tick (the original's slides here last one to two ticks)."""
    cuts, tone = [], 0
    for a, b, to in segs:
        at = max(1, (a + b + 1) // 2)
        if cuts and at <= cuts[-1][0]:
            at = cuts[-1][0] + 1
        if at >= length or to % 20:
            break
        cuts.append((at, to // 20))
    if not cuts or len(segs) > STEP_MAX_SLIDES:
        return M.note_bytes(midi, length)
    out, t0 = bytearray(), 0
    for at, to in cuts:
        out += (b"\xF4" if t0 else b"") + M.note_bytes(midi + tone, at - t0)
        t0, tone = at, to
    return bytes(out + b"\xF4" + M.note_bytes(midi + tone, length - t0))


def lean_intro_track(events, intro, end, velocity, pans, changes, head, head_pan, head_prog, base, glides, courses):
    """(recipe key `intro_courses = on`): a track of a piece with an intro, written straight
    through as lean_track writes it, with the slides and courses: [head][intro, once][body][F6: the body again, forever], as the
    intro branch of build_variant lays it out. The body starts with every state command written (program, pan, velocity, vibrato):
    it is reached from the intro's end and from its own end."""
    ev_i = [x for x in events if x[0] < intro]
    ev_b = [(t - intro, m, ln, dv) for t, m, ln, dv in events if t >= intro]
    sh = lambda xs: [(t - intro, x) for t, x in (xs or [])]  # noqa: E731
    shd = lambda d: {t - intro: x for t, x in (d or {}).items() if t >= intro}  # noqa: E731
    g_i = {t: x for t, x in (glides or {}).items() if t < intro} if glides else None
    c_i = ({"vibs": {t: x for t, x in courses["vibs"].items() if t < intro}, "ramps": {t: x for t, x in courses["ramps"].items() if t < intro}}
           if courses else None)
    blk = bytearray(lean_track(ev_i, intro, velocity, pans, changes, head, head_pan, head_prog, base, False, g_i, c_i)[:-1])   # no F9
    b0 = base + len(blk)
    c_b = {"vibs": shd(courses["vibs"]), "ramps": shd(courses["ramps"])} if courses else None
    blk += lean_track(ev_b, end - intro, velocity, sh(pans), sh(changes), b"", head_pan, head_prog, b0, True, shd(glides) if glides else None,
                      c_b, start_unknown=True)
    return bytes(blk)


def lean_track(events, end, velocity, pans, changes, head, head_pan, head_prog, base, endless, glides=None, courses=None, start_unknown=False):
    """A track written straight through, without calls of earlier bars, and with a command only where its value changes
    against the state the track already has. track_parts sets the pan (FB) at the start of every bar and the base
    velocity (F2) at its end, because a bar may be called again; on a bar line all eight tracks do that together with
    their calls (F6), the driver's heaviest ticks. Same notes, same values.
    endless: the head once, then the body through an endless call (as an intro does) instead of SoE's restart F9
    (which runs the head again at every loop)."""
    def at_tick(xs, t, dflt):
        v_ = dflt
        for t_, x in xs or ():
            if t_ <= t:
                v_ = x
            else:
                break
        return v_
    ev = sorted(events)
    pans = sorted(pans or [])
    changes = sorted(changes or [])
    vel_of = lambda dv: max(1, min(127, velocity + dv))  # noqa: E731
    head_state = {"F2": velocity & 0x7F, "FB": None if head_pan is None else head_pan & 0xFF, "F5": head_prog}
    if endless and ev:
        t, m, ln, dv = ev[-1]
        end_state = {"F2": vel_of(dv), "FB": None if not pans else at_tick(pans, t, head_pan) & 0xFF,
                     "F5": at_tick(changes, t, head_prog)}
        cur = {k: (head_state[k] if head_state[k] == end_state[k] else "?") for k in head_state}
    else:
        cur = dict(head_state)
    if start_unknown:  # a body reached from an intro and from its own end
        cur = {k: "?" for k in head_state}
    out, t_now, released = bytearray(), 0, False
    # (`courses`): {"vibs": {tick: (d, s, t)}, "ramps": {tick: command bytes}}. The vibrato setting is written where
    # it changes (a note without one: off) and always at the first note (a restart of the piece without a load of its
    # group keeps the driver's state); a ramp stands directly in front of its note.
    vibs, ramps = (courses or {}).get("vibs") or {}, (courses or {}).get("ramps") or {}
    vib_now = "?"
    for t, m, ln, dv in ev:
        if t < t_now or t + ln > end:
            raise SystemExit(f"lean_track: note at tick {t} (+{ln}) does not fit between {t_now} and {end}")
        out += M.rests(t - t_now, released)
        want = {"F5": at_tick(changes, t, head_prog) if changes else head_prog,
                "FB": (at_tick(pans, t, head_pan) & 0xFF) if pans else cur["FB"],
                "F2": vel_of(dv)}
        for k in ("F5", "FB", "F2"):
            if want[k] is not None and want[k] != cur[k]:
                out += bytes([int(k, 16), want[k] & 0xFF])
                cur[k] = want[k]
        if vibs and vibs.get(t) != vib_now:
            vib_now = vibs.get(t)
            out += music_courses.vibrato_bytes(vib_now)
            WRITTEN["vibrato_commands"] += 1
        if t in ramps:
            out += ramps[t]
            WRITTEN["ramps"] += 1
        if glides and t in glides:
            out += step_bytes(m, ln, glides[t]) if SLIDES == "step" else glide_bytes(m, ln, glides[t])
            WRITTEN["glides"] += 1
        else:
            out += M.note_bytes(m, ln)
        t_now = t + ln
        released = False
    out += M.rests(end - t_now, released)
    data = bytearray(head)
    b0 = base + len(data)
    data += out
    if endless:
        rec = base + len(data)
        data += bytes([0xF6, b0 & 0xFF, b0 >> 8, rec & 0xFF, rec >> 8, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0xFF, 0xF0])
    else:
        data.append(0xF9)
    return bytes(data)


def head_bytes(program, velocity, volume=None, pan_offset=None, detune=None, priority=None, voices=None, env_scale=None):
    out = bytearray([0xF2, velocity & 0x7F, 0xF5, program])
    if env_scale:  # (E1: time scale of the volume envelope, N/32)
        out += bytes([0xE1, env_scale & 0xFF])
    if voices:  # (E5: the track's voice rule; a track beyond the eighth needs one)
        out += bytes([0xE5, voices[0], voices[1], voices[2]])
    if detune:
        out += bytes([0xE0, detune & 0xFF, (detune & 0xFFFF) >> 8])
    if volume is not None:
        out += bytes([0xED, volume])
    if pan_offset is not None:
        out += bytes([0xFB, pan_offset & 0xFF])
    if priority is not None:  # (F3: SoE's main voices have 240-255, Ark's sounds 85, a track without it 64)
        out += bytes([0xF3, priority & 0xFF])
    return bytes(out)


# --- the attempts ---------------------------------------------------------------------------------------------------------------------
# A track: ("tn", voice, program, velocity, options) or ("thraxx", SoE track, options).
#   tn options: transpose, percussion, volume, pan_offset, detune, note (fixed written note for percussion), octave (sounding octave shift)
VARIANTS = {
    "boss_a1": {
        "title": "A: Terranigma's boss melody (figure on SoE's flute, middle line on SoE's singing voice) over Thraxx' drums, "
                 "bass on SoE's low voice after Terranigma's bass, A minor, 150 BPM",
        "borrow": [(12, 121)],
        "tracks": [
            ("thraxx", 0, {}),                                    # toms (the stumbling 11-sixteenth figure)
            ("thraxx", 1, {}),                                    # bass drum on every bar line
            ("thraxx", 2, {"velocity": 40}),                      # wood, quieter than in Thraxx (57): background
            ("tn", 2, 71, 70, {"transpose": -1}),                 # the boss figure (the melody players know) on SoE's flute
            ("tn", 1, 67, 100, {"transpose": -1}),                # Terranigma's bass line on SoE's low voice
            ("tn", 3, 121, 70, {"transpose": -1}),                # the slow middle line / long tones of the B and C parts, SoE's singing lead
        ],
    },
    "boss_b1": {
        "title": "B: Terranigma's whole boss theme with SoE instruments (B flat minor, 150 BPM)",
        "borrow": [(12, 121)],
        "tracks": [
            ("tn", 0, 69, 57, {"percussion": True, "note": 45}),  # Terranigma's driving percussion voice -> SoE's toms on one pitch
            ("tn", 4, 65, 110, {"percussion": True, "note": 69}), # its accents -> SoE's bass drum
            ("tn", 2, 71, 70, {}),                                # the figure -> SoE's flute
            ("tn", 1, 67, 100, {}),                               # the bass -> SoE's low voice
            ("tn", 3, 121, 70, {}),                               # the middle line / melody of B and C -> SoE's singing lead
            ("tn", 5, 67, 60, {"octave": 0}),                     # the counter line -> SoE's low voice, quieter
        ],
    },
}


# five tracks instead of six: the driver lost 17 (A) and 23 (B) ticks in two loops with six dense tracks at 5 ticks per sixteenth
# (SoE's own piece: 0.05)
VARIANTS["boss_a2"] = {**VARIANTS["boss_a1"], "title": VARIANTS["boss_a1"]["title"] + "; without Thraxx' wood",
                       "tracks": [t for t in VARIANTS["boss_a1"]["tracks"] if not (t[0] == "thraxx" and t[1] == 2)]}
VARIANTS["boss_b2"] = {**VARIANTS["boss_b1"], "title": VARIANTS["boss_b1"]["title"] + "; without the counter line",
                       "tracks": [t for t in VARIANTS["boss_b1"]["tracks"] if not (t[0] == "tn" and t[1] == 5)]}


def _delayed(tracks):
    return [(t[0], t[1], t[2], t[3], {**t[4], "delay": 1}) if t[0] == "tn" and not t[4].get("percussion") else t for t in tracks]


VARIANTS["boss_a3"] = {**VARIANTS["boss_a2"], "title": VARIANTS["boss_a2"]["title"] + "; melody tracks one tick behind the drums",
                       "tracks": _delayed(VARIANTS["boss_a2"]["tracks"])}
VARIANTS["boss_b3"] = {**VARIANTS["boss_b2"], "title": VARIANTS["boss_b2"]["title"] + "; melody tracks one tick behind the drums",
                       "tracks": _delayed(VARIANTS["boss_b2"]["tracks"])}


VARIANTS["boss_b4"] = {**VARIANTS["boss_b2"], "title": VARIANTS["boss_b2"]["title"] + "; figure one, bass and melody two ticks behind the drums",
                       "tracks": [(t[0], t[1], t[2], t[3], {**t[4], "delay": 1 if t[1] == 2 else 2}) if t[0] == "tn" and not t[4].get("percussion") else t
                                  for t in VARIANTS["boss_b2"]["tracks"]]}


# the melody must lead over the accompaniment: louder melody (figure 110, singing lead 95), quieter accompaniment
# (bass 75, drums 45, bass drum 100)
LEVELS = {("tn", 2): 110, ("tn", 3): 95, ("tn", 1): 75, ("thraxx", 0): 45, ("thraxx", 1): 100, ("tn", 0): 45, ("tn", 4): 100}


def _relevel(tracks):
    out = []
    for t in tracks:
        lv = LEVELS.get((t[0], t[1]))
        if lv is None:
            out.append(t)
        elif t[0] == "thraxx":
            out.append((t[0], t[1], {**t[2], "velocity": lv}))
        else:
            out.append((t[0], t[1], t[2], lv, t[4]))
    return out


VARIANTS["boss_a4"] = {**VARIANTS["boss_a3"], "title": VARIANTS["boss_a3"]["title"] + "; melody louder, accompaniment quieter",
                       "tracks": _relevel(VARIANTS["boss_a3"]["tracks"])}
VARIANTS["boss_b5"] = {**VARIANTS["boss_b4"], "title": VARIANTS["boss_b4"]["title"] + "; melody louder, accompaniment quieter",
                       "tracks": _relevel(VARIANTS["boss_b4"]["tracks"])}

# --- B livelier, fuller, more powerful: basis boss_b5 (tracks 0 toms, 1 bass drum, 2 figure on the flute, 3 bass on
# the low voice, 4 middle line on the singing lead), every level a little lower (its peak was at full scale); the
# added layers cost little sound RAM: copies through F6 calls of the figure / middle line, Thraxx' own wood (program
# 70, already in the Thraxx list), a second loop that calls the first.
LEVELS_C = {2: 96, 3: 66, 4: 84, 0: 40, 1: 88}
# the base nearly at b5's levels again (the layers must add), only the bass drum lower (its hits on top of the figure
# made the peaks in section C); copies: figure $80, singing $90, echo $80
LEVELS_C = {2: 104, 3: 72, 4: 92, 0: 42, 1: 76}


def _relevel_c(tracks):
    return [(t[0], t[1], t[2], LEVELS_C.get(i, t[3]), t[4]) if t[0] == "tn" else t for i, t in enumerate(tracks)]


_B5 = _relevel_c(VARIANTS["boss_b5"]["tracks"])
WOOD = ("tn", 4, 70, 70, {"percussion": False, "delay": 1, "sections": {"B", "C"}})   # Terranigma's accents (voice 4, pitched) on Thraxx' wood
VARIANTS["boss_c1"] = {**VARIANTS["boss_b5"], "title": "B fuller: figure doubled an octave lower in part C, singing voice in B and C doubled slightly detuned "
                       "(width), Terranigma's accents on Thraxx' wood",
                       "tracks": _B5 + [("copy", 2, 71, 96, {"transpose": -12, "volume": 0x68, "sections": {"C"}}),
                                        ("copy", 4, 121, 84, {"detune": 3, "volume": 0xA0, "sections": {"B", "C"}}),
                                        (*WOOD[:4], {**WOOD[4], "sections": {"C"}})]}
VARIANTS["boss_c2"] = {**VARIANTS["boss_b5"], "loops": 2,
                       "title": "B epic: two loops, the first as b5, the second builds up: figure in B and C doubled an octave lower, "
                                "singing voice in B and C doubled slightly detuned",
                       "tracks": _B5 + [("copy", 2, 71, 96, {"transpose": -12, "volume": 0x80, "loops": {2}, "sections": {"B", "C"}}),
                                        ("copy", 4, 121, 84, {"detune": 3, "volume": 0x90, "loops": {2}, "sections": {"B", "C"}})]}
# b5's own levels except the bass drum (the echo and the wood add on top of b5)
_B5_C3 = [(t[0], t[1], t[2], {2: 110, 3: 75, 4: 95, 0: 45, 1: 76}.get(i, t[3]), t[4]) if t[0] == "tn" else t
          for i, t in enumerate(VARIANTS["boss_b5"]["tracks"])]
_B5_DRIVE = [(t[0], t[1], t[2], t[3], {**t[4], "bass_leaps": True}) if t[0] == "tn" and t[1] == 1 else t for t in _B5_C3]
VARIANTS["boss_c3"] = {**VARIANTS["boss_b5"],
                       "title": "B with drive: bass with octave leaps, echo of the figure a sixteenth later (quieter), Terranigma's accents on "
                                "Thraxx' wood",
                       "tracks": _B5_DRIVE + [("copy", 2, 71, 96, {"volume": 0x80, "detune": 2, "copy_delay": SIXTEENTH, "sections": {"A", "Br", "B"}}),
                                              WOOD]}

# --- five variants on boss_c2 with other background instruments. Common to all: c2's form, its copies in loop 2 (B
# and C) on the opposite side of their source, SoE's panorama (melody and bass near the middle, the background wide),
# the level of SoE's Thraxx piece. SoE's pan offset (command FB): a positive offset moves the voice LEFT, a negative
# one right.
PANS_D = {0: 15, 1: -15, 2: 10, 3: 0, 4: -10}          # toms, bass drum, figure (flute), bass (low voice), middle line (singing)


def _pan_d(tracks):
    return [(t[0], t[1], t[2], t[3], {**t[4], "pan_offset": PANS_D[i]}) for i, t in enumerate(tracks)]


_C2 = _pan_d(_B5)
# the flute copy two octaves below the figure (F#3; one octave lay in the register of the singing middle line and on
# its side), the singing copy on the side opposite the middle line (a stereo double)
FLUTE_COPY = {"transpose": -24, "volume": 0x80, "loops": {2}, "sections": {"B", "C"}, "pan_offset": -25}
SING_COPY = {"detune": 3, "volume": 0x90, "loops": {2}, "sections": {"B", "C"}, "pan_offset": 25}


def _d(title, fill5, fill6, volume, **kw):
    return {**VARIANTS["boss_b5"], "loops": 2, "title": title, "volume": volume,
            "tracks": _C2 + [("mixed", 2, 71, 96, FLUTE_COPY, fill5), ("mixed", 4, 121, 84, SING_COPY, fill6)], **kw}


PAD67 = {"kind": "pad", "program": 67, "velocity": 60, "transpose": 12}
BORROW = VARIANTS["boss_b5"]["borrow"]
# within the room the Thraxx fight has (Ark's sounds stay): Thraxx' own low voice (loaded anyway) and the place of Thraxx' wood
# (program 70, 1 992 bytes, not played by boss_b5 / boss_c2), that the variant gives to borrowed samples
VARIANTS["boss_d1"] = _d("D1 pad: Thraxx' low voice as held notes left and right in turn, not a byte more",
                         {**PAD67, "alt": 0, "pan_offset": 60}, {**PAD67, "alt": 1, "pan_offset": -60}, 0xB4)
VARIANTS["boss_d2"] = _d("D2 high and low pad: SoE's high pad of the pyramid (154) left, the low pad of piece $0B (118) "
                         "right, both in the place of Thraxx' wood",
                         {"kind": "pad", "program": 154, "velocity": 45, "transpose": 24, "alt": None, "pan_offset": 50},
                         {"kind": "pad", "program": 118, "velocity": 60, "transpose": 12, "alt": None, "pan_offset": -50}, 0xA4,
                         borrow=BORROW + [(0x21, 154), (0x0B, 118)], swap={"drop": 70, "into": [(0x21, 154), (0x0B, 118)]})
VARIANTS["boss_d3"] = _d("D3 chord pulse and pad: SoE's high pad of the pyramid (154) as a pulse in chord notes around A#4 (half notes, in B and C) "
                         "left, Thraxx' low voice as a pad right; "
                         "the high pad stands in the place of Thraxx' wood",
                         {"kind": "arp", "program": 154, "velocity": 55, "centre": 70, "alt": None, "step": 8 * SIXTEENTH,
                          "sections": {"B", "C"}, "pan_offset": 45},
                         {**PAD67, "alt": None, "pan_offset": -45}, 0xAC,
                         borrow=BORROW + [(0x21, 154)], swap={"drop": 70, "into": [(0x21, 154)]})
# with the room of Ark's gated sounds in this group (slider, hit, guard: 7 398 bytes; the group then is one without
# room)
VARIANTS["boss_d4"] = _d("D4 swamp and depth (place of Ark's sounds): SoE's noise pad of the swamp (101) left, the low pad "
                         "of piece $0B (118) right",
                         {"kind": "drone", "program": 101, "velocity": 90, "note": 60, "every": 4 * BAR, "pan_offset": 70},
                         {"kind": "pad", "program": 118, "velocity": 60, "transpose": 12, "alt": None, "pan_offset": -60}, 0xA6,
                         borrow=BORROW + [(0x07, 101), (0x0B, 118)], free_ark=True)
VARIANTS["boss_d5"] = _d("D5 SoE pad (place of Ark's sounds): SoE's most frequent held instrument (68, in 23 pieces) as the high pad "
                         "left, the low pad of piece $0B (118) right",
                         {"kind": "pad", "program": 68, "velocity": 45, "transpose": 24, "alt": None, "pan_offset": 50},
                         {"kind": "pad", "program": 118, "velocity": 60, "transpose": 12, "alt": None, "pan_offset": -50}, 0xA2,
                         borrow=BORROW + [(0x00, 68), (0x0B, 118)], free_ark=True)
# boss_c2 at the loudness of SoE's Thraxx piece: c2 itself, every track's volume lower
VARIANTS["boss_c2q"] = {**VARIANTS["boss_c2"], "title": VARIANTS["boss_c2"]["title"] + "; quieter (as loud as SoE's Thraxx piece)", "volume": 0xBE}

# level parts: the melody tracks alone and the accompaniment alone
for _k, _mel in (("boss_a3", (2, 4)), ("boss_b4", (2, 4)), ("boss_a4", (2, 4)), ("boss_b5", (2, 4))):
    VARIANTS[f"{_k}_mel"] = {**VARIANTS[_k], "title": "melody only", "mute": [i for i in range(len(VARIANTS[_k]["tracks"])) if i not in _mel]}
    VARIANTS[f"{_k}_acc"] = {**VARIANTS[_k], "title": "accompaniment only", "mute": list(_mel)}


# --- SoE's sound signature in the background ---
# A "mixed" track plays the copies of boss_c2 where they are on (loop 2, sections B and C) and a fill of SoE's own
# kind everywhere else, so a variant keeps c2's seven tracks (one voice stays for the effects) and gets a background
# layer that is always there. Fill kinds:
#   "pad"   long tones on Terranigma's bass root (voice 1) per two bars, the two fill tracks alternate as SoE's boss
# piece does with its low voice (tracks 3/4 of music $10: each note two bars, the other track starts between them)
#   "wood"  SoE's own Thraxx wood ostinato (music $01 track 2, program 70) along the form
#   "drone" one written note again every `every` ticks (SoE's ambient samples: the Raptor fight's pair 85/86, the boss
# piece's 116)
#   "arp"   the chord tones of each bar (Terranigma's pitched voices 1, 3, 5 sounding in it) one by one in eighths
# around `centre`
def bar_starts(tl, loops=1):
    """the first tick of every bar of every section (sections may end with a shorter bar)"""
    out = []
    for s, e, name in section_spans_loops(tl, loops):
        b = s
        while b < e:
            out.append((b, min(e, b + BAR), name))
            b += BAR
    return out


def sounding_at(notes, t):
    """the sounding midi of the note that sounds at tick t (or the next one in the bar)"""
    for a, m, ln, dv in notes:
        if a <= t < a + ln:
            return m
    later = [n for n in notes if t <= n[0] < t + BAR]
    return later[0][1] if later else None


def fill_events(kind, opt, piece, tl, rom, home):
    """[(tick, written note, length, dv)] of one loop of the theme for a fill of the given kind"""
    if kind == "wood":
        pat, period, program = thraxx_events(rom, 2)
        return [(t, n, ln, 0) for t, n, ln, _ in lay_ostinato([(t, n, ln, opt.get("velocity", 40)) for t, n, ln, _ in pat], period, tl)]
    if kind == "drone":
        every, out = opt["every"], []
        for s, e, name in section_spans(tl):
            t = s
            while t < e:
                out.append((t, opt["note"], min(every, e - t), 0))
                t += every
        return out
    bass = voice_notes(piece, 1, tl)
    if kind == "pad":
        off = M.sounding_offset(rom, opt["program"], home.get(opt["program"], M.MUSIC))
        out, bars = [], bar_starts(tl)
        for i in range(0, len(bars), 2):
            if opt["alt"] is not None and (i // 2) % 2 != opt["alt"]:
                continue
            s, _, name = bars[i]
            sec_end = next(e for a, e, n in section_spans(tl) if a <= s < e)
            m = sounding_at(bass, s)
            if m is None:
                continue
            ln = min(2 * BAR, sec_end - s)
            out.append((s, int(round(m + opt.get("transpose", 12) - off)), ln, 0))
        return out
    if kind == "arp":
        off = M.sounding_offset(rom, opt["program"], home.get(opt["program"], M.MUSIC))
        voices = [voice_notes(piece, v, tl, percussion=False) for v in (1, 3, 5)]
        out = []
        step = opt.get("step", 2 * SIXTEENTH)
        for s, e, name in bar_starts(tl):
            dur = {}
            for vn in voices:
                for a, m, ln, dv in vn:
                    ov = min(e, a + ln) - max(s, a)
                    if ov > 0:
                        dur[m % 12] = dur.get(m % 12, 0) + ov
            pcs = [pc for pc, _ in sorted(dur.items(), key=lambda kv: -kv[1])[:3]]
            if not pcs:
                continue
            c = opt.get("centre", 79)
            tones = sorted(c - 6 + ((pc - (c - 6)) % 12) for pc in pcs)
            k = 0
            first, every = (s, step) if opt["alt"] is None else (s + opt["alt"] * step, 2 * step)
            for t in range(first, e, every):
                m = tones[k % len(tones)]
                k += 1
                out.append((t, int(round(m - off)), min(step, e - t), 0))
        return out
    raise SystemExit(f"m6_boss: fill kind {kind}")


def mixed_track(src_parts, src_spans, src_starts, copy_head, allowed, transpose, fill_head, fill_ev, fill_vel, base):
    """copy_track with a fill: where the copy is off, the fill's notes (clipped to each stretch without the copy) instead of rests. The
    fill is cut into bars (merged where a note sounds across a bar line); a bar the track already has is called again (F6), as
    track_parts does. base: the track's address in the sound RAM"""
    out = bytearray()
    seen = {}
    mode = None
    tr = (int(round(transpose * 20)) & 0xFFFF).to_bytes(2, "little")
    run, region = None, None

    def flush_run():
        nonlocal run
        if run:
            out.extend(bytes([0xF6, run[0] & 0xFF, run[0] >> 8, run[1] & 0xFF, run[1] >> 8, 1]) + tr + bytes([0x00, 0x01, 0x00]))
        run = None

    def flush_region():
        nonlocal region, mode
        if region:
            rs, re_ = region
            if mode != "fill":
                out.extend(fill_head)
                mode = "fill"
            ev = [(t, m, min(ln, re_ - t), dv) for t, m, ln, dv in fill_ev if rs <= t < re_]
            direct = bytearray(M.stretch_bytes(ev, rs, re_, fill_vel))
            if any(dv for *_, dv in ev):
                direct += bytes([0xF2, fill_vel & 0x7F])
            # the same stretch cut into bars, a bar the track already has called again (F6, 11 bytes): taken when shorter
            tmp, new_seen, lc = bytearray(), {}, None
            start = base + len(out)
            for us, ue in units(ev, [(rs, re_, None)]):
                rel = tuple((t - us, m, ln, dv) for t, m, ln, dv in ev if us <= t < ue)
                key = (ue - us, rel)
                unit = bytearray(M.stretch_bytes([(t + us, m, ln, dv) for t, m, ln, dv in rel], us, ue, fill_vel))
                if any(dv for *_, dv in rel):
                    unit += bytes([0xF2, fill_vel & 0x7F])
                known = seen.get(key) or new_seen.get(key)
                if known and len(unit) > 11:
                    if lc is not None and lc[0] == key and tmp[lc[1]] < 255 and lc[2] == len(tmp):
                        tmp[lc[1]] += 1
                    else:
                        tmp.extend(bytes([0xF6, known[0] & 0xFF, known[0] >> 8, known[1] & 0xFF, known[1] >> 8, 1, 0x00, 0x00, 0x00, 0x01, 0x00]))
                        lc = (key, len(tmp) - 6, len(tmp))
                    continue
                ua = start + len(tmp)
                tmp.extend(unit)
                new_seen.setdefault(key, (ua, start + len(tmp)))
                lc = None
            if len(tmp) < len(direct):
                out.extend(tmp)
                for k_, v_ in new_seen.items():
                    seen.setdefault(k_, v_)
            else:
                out.extend(direct)
        region = None
    for i, (part, (s, e)) in enumerate(zip(src_parts, src_spans)):
        if allowed(s):
            flush_region()
            if mode != "copy":
                out.extend(copy_head)
                mode = "copy"
            if part[0] == "bytes":
                a, b = src_starts[i]
                if run and run[1] == a:
                    run = (run[0], b)
                else:
                    flush_run()
                    run = (a, b)
                continue
            flush_run()
            a, b = src_starts[part[1]]
            out += bytes([0xF6, a & 0xFF, a >> 8, b & 0xFF, b >> 8, part[2]]) + tr + bytes([0x00, 0x01, 0x00])
        else:
            flush_run()
            region = (region[0], e) if region else (s, e)
    flush_run()
    flush_region()
    out.append(0xF9)
    return bytes(out)


def once_end(data, idx):
    """`once = on`, the fanfare for a find $3C: the track plays its written span once and ends with SoE's end command F0,
    as every track of SoE's own jingles $3C and $1A does. Without it the piece loops, and in a room where no music
    follows the jingle would repeat until the player leaves it. The same length as before (the addresses of the tracks
    behind it stay): the last F9 (restart) becomes F0, and in the layout [head][body][F6 body forever][F0] the endless
    call's F6 becomes F0."""
    if data and data[-1] == 0xF9:
        return bytes(data[:-1]) + b"\xF0"
    if len(data) >= 13 and data[-13] == 0xF6 and data[-1] == 0xF0 and data[-8] == 0x00 and data[-4:-1] == b"\x01\x01\xFF":
        return bytes(data[:-13]) + b"\xF0" + bytes(data[-12:])
    raise SystemExit(f"m6_boss: once = on: track {idx} ends neither with F9 nor with an endless call ({bytes(data[-13:]).hex()})")


def soe_track(img, idx):
    """the bytes of the target piece's own track idx, to stand at another place of the sound RAM: only for tracks without a call
    (F6 holds addresses); the global tempo command (FA) is left out (the piece sets its own tempo)"""
    out = bytearray()
    for _ptr, b, _text in soe_music.disassemble(img.aram, int(img.tracks[idx]))[0]:
        b = bytes(b)
        if b[0] == 0xF6:
            raise SystemExit(f"m6_boss: SoE's track {idx} holds a call (F6): it cannot be moved byte for byte")
        if b[0] == 0xFA:
            continue
        out += b
    if not out or out[-1] not in (0xF9, 0xF0):
        raise SystemExit(f"m6_boss: SoE's track {idx} does not end with F9 / F0")
    return bytes(out)


def free_ark(rom):
    """records_hook: the Thraxx list without Ark's gated sounds (slider, hit, guard): Ark's records of the list (ROM bank $F5) replaced by
    those of a group without room for them (group 4: capacity byte 0, the fallback table, sample 1's short directory entry), exactly as
    tools/tn_sfx.py writes the 12 groups without room (the slider mute, hit and guard SoE's sounds)"""
    import tn_sfx
    g0 = [r for r in tn_sfx.group_list(rom, 4) if (r[1] >> 16) == 0xF5]
    assert len(g0) == 3 and rom[tn_sfx.f(g0[0][1])] == 0, "group 4 is no longer a group without room"

    def hook(img):
        img.records = [r for r in img.records if (r[1] >> 16) != 0xF5] + g0
    return hook


def drop_sample(program):
    """records_hook part: drop the record of this list's sample of `program` (a sample the variant does not play); returns (hook, address)"""
    def make(rom):
        img = soe_music.Image(rom, M.MUSIC)
        at = img.program(program)["sample_start"] - 3
        rec = next(r for r in img.records if r[2] == at)

        def hook(img2):
            img2.records = [r for r in img2.records if r != rec]
        return hook, at, rec[0]
    return make


def section_spans_loops(tl, loops):
    """the sections of `loops` loops of the theme, one after the other (the second loop may differ)"""
    one = section_spans(tl)
    return [(s + k * tl.length, e + k * tl.length, name) for k in range(loops) for s, e, name in one]


def in_sections(spans, names, loops_on, loop_len):
    """allowed(tick): the tick lies in a section named in `names` (None: all) of a loop in `loops_on` (1-based; None: all)"""
    def allowed(t):
        k = t // loop_len + 1
        if loops_on is not None and k not in loops_on:
            return False
        name = next((n for s, e, n in spans if s <= t < e), None)
        return names is None or name in names
    return allowed


def list_changes(rom, v, img):
    """the changes a variant makes to the piece's load list besides its tracks (the same for the variant
    and for its reference, build_reference): Ark's gated sounds out (free_ark), borrowed samples in the place of a dropped one (swap),
    the piece's own music samples packed (repack). Returns (records hooks, sample places, generated records)."""
    hooks, sample_at, extra_gen = [], {}, []
    if v.get("free_ark"):
        hooks.append(free_ark(rom))
    if v.get("swap"):            # borrowed samples one after the other in the place of a sample of this list the variant does not play
        hook, at_, ln_ = drop_sample(v["swap"]["drop"])(rom)
        hooks.append(hook)
        cur = at_
        for piece_, prog_ in v["swap"]["into"]:
            bp = M.borrow_program(rom, img, piece_, prog_)
            ln = bp["sound_ram_bytes"]
            if cur + ln > at_ + ln_:
                raise SystemExit(f"m6_boss: the samples for the place of program {v['swap']['drop']} need more than its {ln_} bytes")
            sample_at[(piece_, prog_)] = cur
            cur += ln
    if v.get("repack"):  # the piece's own music samples packed (only the kept ones), tracks behind them
        hook, gen_, _ = v["repack"](rom)
        hooks.append(hook)
        extra_gen += gen_
    if DROP_RECORDS:  # SoE's records nothing reads (checked after the build, build_variant)
        hooks.append(drop_records_hook(DROP_RECORDS))
    return hooks, sample_at, extra_gen


def drop_records_hook(starts):
    """a records hook that leaves SoE's records of the group's list beginning at `starts`
    (sound RAM addresses) out of the list. Every start must name exactly one of SoE's own records (not one of ours, bank >= $F0)."""
    def hook(img):
        keep, gone = [], []
        for r in img.records:
            (gone if r[2] in starts and (r[1] >> 16) < 0xF0 else keep).append(r)
        if sorted(r[2] for r in gone) != sorted(starts):
            missing = sorted(set(starts) - {r[2] for r in gone})
            raise SystemExit(f"m6_boss: drop_records: {', '.join(f'{x:04X}' for x in missing) or 'a start'} names no single record "
                             f"of SoE's in this group's list")
        img.records = keep
        DROPPED[:] = gone
    return hook


DROPPED = []                     # the records the last drop_records_hook left out: (length, ROM address, sound RAM address)


def build_variant(rom, tn, key):
    v = VARIANTS[key]
    piece = M.tn_piece(tn, TN_TABLE)
    tl = Timeline(piece)
    loops = v.get("loops", 1)
    GLIDES.clear()
    VIBS.clear()
    RAMPS.clear()
    for k_ in WRITTEN:
        WRITTEN[k_] = 0
    global COURSES_TICK_MS
    if COURSES:
        if not v.get("lean") or not v.get("tempo"):
            raise SystemExit(f"m6_boss: {key}: courses needs lean = on and the recipe's own tempo")
        COURSES_TICK_MS = music_courses.PASS_MS * 256.0 / v["tempo"]
    if SLIDES in ("glide", "step") and not v.get("lean"):
        raise SystemExit(f"m6_boss: {key}: slides = {SLIDES} needs lean = on (the slide script is written into straight tracks only)")
    spans = section_spans_loops(tl, loops)
    img = soe_music.Image(rom, M.MUSIC)
    home = {p: piece_ for piece_, p in v.get("borrow", ())}
    tracks, report = [], []
    for ti, spec in enumerate(v["tracks"]):
        if ti in v.get("mute", ()):  # a level part: the track keeps its voice, plays nothing
            tracks.append({"program": 0x41, "velocity": 1, "events": [], "what": f"muted {spec[0]} {spec[1]}"})
            continue
        if spec[0] == "soe":  # one of the target piece's own tracks, byte for byte (the desert's wind)
            tracks.append({"program": 0x41, "velocity": 1, "events": [], "what": f"SoE's own track {spec[1]}", "soe": spec[1], "opt": spec[2]})
            continue
        if spec[0] == "thraxx":
            _, idx, opt = spec
            pat, period, program = thraxx_events(rom, idx)
            vel = opt.get("velocity", pat[0][3] if pat else 64)
            if idx == 1:          # the bass drum: one hit on every bar line of the boss theme's form
                ev = lay_ostinato([(0, pat[0][1], BAR, vel)], BAR, tl)
            else:
                ev = lay_ostinato([(t, n, ln, vel) for t, n, ln, _ in pat], period, tl)
            written = [(t, n, ln, 0) for t, n, ln, _ in ev]
            written = repeat_loops(written, loops, tl.length, lambda t: True)
            tracks.append({"program": program, "velocity": vel, "events": written, "what": f"Thraxx track {idx}", "opt": opt})
        elif spec[0] == "copy":  # another track's bars again through F6 (its own program, volume, detune)
            _, src, program, vel, opt = spec
            tracks.append({"program": program, "velocity": vel, "events": [], "what": f"copy of track {src}", "opt": opt, "copy": src})
        elif spec[0] == "fill":  # a track that only plays a fill of SoE's kind (a layer that is always there)
            _, fill = spec
            fev = repeat_loops(fill_events(fill["kind"], fill, piece, tl, rom, home), loops, tl.length,
                               in_sections(spans, fill.get("sections"), None, tl.length))
            if fill.get("mute"):  # (music editor): every note at the fill's velocity (1)
                fev = [(t, m, ln, 0) for t, m, ln, dv in fev]
            fdem = None
            if fill["kind"] in ("pad", "arp"):  # a fill with pitch asks for written note + the offset the builder took
                foff = int(round(M.sounding_offset(rom, fill["program"], home.get(fill["program"], M.MUSIC))))
                fdem = [(t, m + foff) for t, m, ln, dv in fev]
            tracks.append({"program": fill["program"], "velocity": fill["velocity"], "events": fev, "what": f"fill {fill['kind']}", "demand": fdem,
                           "opt": {k: fill[k] for k in ("pan_offset", "volume") if k in fill}})
        elif spec[0] == "mixed":  # the copy where it is on, a fill of SoE's kind elsewhere
            _, src, program, vel, opt, fill = spec
            fev = repeat_loops(fill_events(fill["kind"], fill, piece, tl, rom, home), loops, tl.length,
                               in_sections(spans, fill.get("sections"), None, tl.length))
            tracks.append({"program": program, "velocity": vel, "events": [], "what": f"copy of track {src} / {fill['kind']} on {fill['program']}",
                           "opt": opt, "copy": src, "fill": fill, "fill_events": fev})
        else:
            _, voice, program, vel, opt = spec
            notes = voice_notes(piece, voice, tl, opt.get("transpose", 0) + 12 * opt.get("octave", 0), opt.get("percussion"), opt.get("gate"),
                                opt.get("dynamics"), vel)
            if (opt.get("ceiling") is not None or opt.get("floor") is not None) and not opt.get("percussion") and opt.get("hits") is None:
                # notes above `ceiling` (sounding MIDI number) an octave lower, notes below `floor` an octave higher,
                # until they fit: an instrument's register in which it sounds (the pitch check found 40 notes of
                # gaia_x2's inner voices above the wooden knock's range; music/pitch_table.json says where an
                # instrument sounds)
                hi_, lo_ = opt.get("ceiling"), opt.get("floor")

                def fold(m_):
                    while hi_ is not None and m_ > hi_:
                        m_ -= 12
                    while lo_ is not None and m_ < lo_:
                        m_ += 12
                    return m_
                notes = [(t, fold(m), ln, dv) for t, m, ln, dv in notes]
            if opt.get("max_s"):
                # no note longer than max_s seconds. A SoE instrument that holds its tone stands for a Terranigma
                # instrument that dies away (the desert's gong rings 2.3 s in the original; the held bell pad 154
                # sounded 4.9 s, the whole note value)
                cap = max(1, int(round(opt["max_s"] / tick_seconds(key))))
                notes = [(t, m, min(ln, cap), dv) for t, m, ln, dv in notes]
            changes = None
            # the sounding pitch the recipe asks for, note by note, before any instrument offset is applied. It goes
            # through the same later steps as the written notes (delay, leaps, sections, loops).
            dem = None if (opt.get("percussion") or opt.get("hits") is not None) else list(notes)
            sec_prog = opt.get("programs") if opt.get("hits") is None else None
            if (opt.get("instruments") or sec_prog) and not opt.get("percussion"):
                # Terranigma's instrument of every note mapped to a SoE program (unmapped: the track's program); the
                # written note per program (each sample has its own pitch), a program change where the instrument
                # changes. (music editor): `programs` = the program per section of the piece; inside such a section it
                # stands for every note of the track (the instrument map does not apply there)
                inst_at = voice_instruments(piece, voice, tl) if opt.get("instruments") else {}
                imap_ = opt.get("instruments") or {}
                if sec_prog:
                    sp0_ = section_spans(tl)
                    progs = []
                    for t, m, ln, dv in notes:
                        n_ = next((n for s_, e_, n in sp0_ if s_ <= t < e_), None)
                        progs.append(sec_prog[n_] if n_ in sec_prog else imap_.get(inst_at.get(t), program))
                else:
                    progs = [imap_.get(inst_at.get(t), program) for t, m, ln, dv in notes]
                written = []
                for (t, m, ln, dv), p in zip(notes, progs):
                    written.append((t, m - int(round(M.sounding_offset(rom, p, home.get(p, M.MUSIC)))), ln, dv))
                changes = [(t, p) for k, ((t, *_), p) in enumerate(zip(notes, progs)) if k == 0 or progs[k - 1] != p]
                program = progs[0] if progs else program
            elif opt.get("percussion"):     # one velocity: SoE's drum samples carry their own accent; it keeps repeated bars equal (F6, sound RAM)
                # pattern_notes: the hits run through the written notes of a SoE percussion figure (Thraxx' toms: the
                # pitches of SoE's own tom figure in the rhythm of Terranigma's percussion) instead of one note
                pat = opt.get("pattern_notes")
                written = [(t, pat[k % len(pat)] if pat else opt["note"], ln, dv if opt.get("dynamics") else 0)
                           for k, (t, m, ln, dv) in enumerate(notes)]
                if opt.get("drums"):
                    # `drums = 16:65:60, 17:90:60`: Terranigma's percussion instrument -> SoE program and written note
                    # (Grecliff's hand drums are a low and a high drum; one program on one note played both alike)
                    inst_at = voice_instruments(piece, voice, tl)
                    dm = opt["drums"]
                    pick = [dm.get(inst_at.get(t), (program, opt["note"])) for t, *_ in notes]
                    written = [(t, pk[1], ln, dv if opt.get("dynamics") else 0) for (t, m, ln, dv), pk in zip(notes, pick)]
                    progs = [pk[0] for pk in pick]
                    changes = [(t, p_) for k, ((t, *_), p_) in enumerate(zip(notes, progs)) if k == 0 or progs[k - 1] != p_]
                    program = progs[0] if progs else program
            elif opt.get("hits") is not None:  # the voice's rhythm (pitched notes too) on one note of a sound without pitch
                written = [(t, opt["hits"], ln, 0) for t, m, ln, dv in notes]
            else:
                off = M.sounding_offset(rom, program, home.get(program, M.MUSIC))
                shift = int(round(off))
                written = [(t, m - shift, ln, dv) for t, m, ln, dv in notes]
            if opt.get("delay"):  # one tick behind the percussion (R16: the driver's heaviest ticks are the drums')
                d = opt["delay"]
                written = [(t + d, m, max(1, ln - d), dv) for t, m, ln, dv in written]
                if dem:
                    dem = [(t + d, m, max(1, ln - d), dv) for t, m, ln, dv in dem]
                if changes:
                    changes = [(t + d, p) for t, p in changes]
            if opt.get("bass_leaps"):  # (11b, "large leaps in the bass line"): every second note of
                # a run of equal notes an octave higher (the bass keeps its rhythm and its notes, it gets a leaping drive)
                lp, out_ = None, []
                for k, (t, m, ln, dv) in enumerate(written):
                    up = lp is not None and lp[1] == m and lp[4] % 2 == 0
                    run = (lp[4] + 1) if (lp is not None and lp[1] == m) else 0
                    out_.append((t, m + 12 if up else m, ln, dv))
                    lp = (t, m, ln, dv, run)
                if dem:
                    dem = [(t, s_ + (m2 - m1), ln, dv) for (t, s_, ln, dv), (_, m1, _, _), (_, m2, _, _) in zip(dem, written, out_)]
                written = out_
            pans_ = None
            if opt.get("levels") or opt.get("pans"):
                # a level (velocity) and a pan per section of the piece, as SoE's own tracks change them
                sp_ = section_spans(tl)
                sec_of = lambda t_: next((n_ for s_, e_, n_ in sp_ if s_ <= t_ < e_), None)  # noqa: E731
                if opt.get("levels"):
                    written = [(t, m, ln, dv + opt["levels"].get(sec_of(t), vel) - vel) for t, m, ln, dv in written]
                if opt.get("pans"):
                    pans_ = [(s_ + k * tl.length, opt["pans"].get(n_, opt.get("pan_offset") or 0)) for k in range(loops) for s_, e_, n_ in sp_]
            if opt.get("gains") or (GAIN_SPANS and not opt.get("mute")):
                # `gains = B:-4, C:-4.5`: a gain in dB per section on the level each note has (`levels` adds an offset
                # and bends the profile of `dynamics = original`); `gain_spans`: dB for spans of Terranigma ticks,
                # added to the section's gain, by the note's start
                spg_ = section_spans(tl)
                gs_ = [(tl(a_), tl(b_), d_) for a_, b_, d_ in GAIN_SPANS]
                # noqa: E731
                gain_ = lambda t_: 10 ** (((opt.get("gains") or {}).get(next((n_ for s_, e_, n_ in spg_ if s_ <= t_ < e_), None), 0.0)
                                           + sum(d_ for a_, b_, d_ in gs_ if a_ <= t_ < b_)) / 20.0)
                written = [(t, m, ln, max(1, min(127, int(round((vel + dv) * gain_(t))))) - vel) for t, m, ln, dv in written]
            if opt.get("pan_original"):
                # (`pan = original`): the place of every note as in Terranigma, written as pan commands (FB) where it
                # changes; the first place is the track's own
                pl_ = voice_places(piece, voice, tl, tn)
                d_ = opt.get("delay") or 0
                pans_ = [(t + d_ + k * tl.length, p_) for k in range(loops) for t, p_ in pl_] or None
                if pl_:
                    opt = {**opt, "pan_offset": pl_[0][1]}
            if opt.get("mute"):  # (music editor): every note at the track's velocity (1), no accents on top
                written = [(t, m, ln, 0) for t, m, ln, dv in written]
            allowed_ = in_sections(spans, opt.get("sections"), opt.get("loops"), tl.length)
            written = repeat_loops(written, loops, tl.length, allowed_)
            if changes:
                changes = [(t + k * tl.length, p) for k in range(loops) for t, p in changes]
            glides_ = None
            if SLIDES in ("glide", "step") and GLIDES.get(voice) and not opt.get("percussion") and opt.get("hits") is None:
                # the slides of this voice's notes, at the ticks the written notes have (delay, loops)
                d_ = opt.get("delay") or 0
                glides_ = {t + d_ + k * tl.length: g for k in range(loops) for t, g in GLIDES[voice].items()}
            courses_ = None
            if COURSES and not opt.get("percussion") and opt.get("hits") is None and (VIBS.get(voice) or RAMPS.get(voice)):
                # this voice's vibrato settings and ramps at the ticks the written notes have
                d_ = opt.get("delay") or 0
                courses_ = {"vibs": {t + d_ + k * tl.length: x for k in range(loops) for t, x in VIBS.get(voice, {}).items()},
                            "ramps": {t + d_ + k * tl.length: x["bytes"] for k in range(loops) for t, x in RAMPS.get(voice, {}).items()}}
            tracks.append({"program": program, "velocity": vel, "events": written, "what": f"Terranigma voice {voice}",
                           "opt": opt, "changes": changes, "pans": pans_, "glides": glides_, "courses": courses_, "voice": voice,
                           "demand": dem and [(t, m) for t, m, ln, dv in repeat_loops(dem, loops, tl.length, allowed_)]})
    if v.get("loop_release"):
        # SoE's restart command F9 gives a track's voice up without a key-off. A track whose last note reaches the end
        # of the loop and that begins the loop with silence would keep that note sounding until its next note. With
        # the key the last note ends one tick earlier and a rest with release stands in front of the restart.
        for tr in tracks:
            ev = tr.get("events")
            if not ev or "copy" in tr or min(t for t, m, ln, dv in ev) == 0:
                continue
            ev = tr["events"] = list(ev)
            for lp in range(loops):               # the same in every written loop, so that equal loops stay one call
                idx = [i for i in range(len(ev)) if lp * tl.length <= ev[i][0] < (lp + 1) * tl.length]
                if not idx:
                    continue
                k = max(idx, key=lambda i: ev[i][0] + ev[i][2])
                t, m, ln, dv = ev[k]
                if t + ln >= (lp + 1) * tl.length and ln >= 2:
                    ev[k] = (t, m, ln - 1, dv)
                    tr["loop_release"] = True
    # a part that plays once in front of the loop. The piece's time line then begins with the intro (compile_a puts
    # the section "Intro" in front of the body); every track is [head][intro][body][F6: the body again, forever].
    # SoE's own pieces do the same ($0E: 56 notes of track 0 before a call with count 0; $02, $1C, $3D). The
    # call carries the program list [FF] (a program change inside the body keeps its own program, as in every call of
    # SoE's pieces)
    intro = tl(v["intro_tn"]) if v.get("intro_tn") else 0
    for tr in tracks:
        if "soe" in tr:
            tr["soe_bytes"] = soe_track(img, tr["soe"])
    if intro and (loops != 1 or any("copy" in tr for tr in tracks)):
        raise SystemExit("m6_boss: an intro needs loops = 1 and no copy / mixed tracks")
    # layout: the piece's tracks 0..n-1 replaced, the rest added (as m6_mashup.inject places them)
    n_old = len(img.tracks)
    replaced, added = {}, []
    top, _ = M.free_gap(img)
    total = max(n_old, len(tracks))
    at = top + 1 + 2 * total
    parts_all = []
    mv = v.get("volume")  # the variant's level as SoE's track volume on every track
    no_detune = bytes([0xE0, 0x00, 0x00])

    def vol(x):
        return x if mv is None else int(round((0xFF if x is None else x) * mv / 255))
    first_built = next((i for i, tr in enumerate(tracks) if "soe" not in tr), 0)
    placed = {}  # (`track_at`): {track: (sound RAM address, bytes)}
    for k_ in TRACK_AT:
        if not 0 <= k_ < min(n_old, len(tracks)) or "soe" in tracks[k_]:
            raise SystemExit(f"m6_boss: {key}: track_at = {k_}: only one of the piece's own new tracks 0-{min(n_old, len(tracks)) - 1}")
    for i, tr in enumerate(tracks):
        o = tr.get("opt", {})
        if i in TRACK_AT:                     # built for its own address; the tracks behind it stay where they were
            at_behind, at = at, TRACK_AT[i]
        if "soe" in tr:
            # the track as SoE wrote it (it restarts by itself, with its own period: the wind's five tracks drift against each other and
            # against the piece), in front of it the piece's level as the track's volume
            lv = vol(o.get("volume"))
            data = (bytes([0xED, lv]) if lv is not None else b"") + tr["soe_bytes"]
            if data[-1] == 0xF9:
                # the track's own restart (F9) resets the driver's tempo counter ($1D00): every restart of a wind track moved the whole
                # piece up to one tick ahead (measured on the first draft of desert37_A1: 0.12 s over one loop against Terranigma's
                # time, in steps at the wind's restarts). The track loops through an endless call of itself instead (as an intro does)
                rec = at + len(data) - 1
                data = data[:-1] + bytes([0xF6, at & 0xFF, at >> 8, rec & 0xFF, rec >> 8, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0xFF, 0xF0])
            tr["base"], tr["head_len"], tr["pspans"], tr["plen"] = at, 0, [], 0
            parts_all.append([])
            if i < n_old:
                replaced[i] = data
            else:
                added.append(data)
            report.append({"track": i, "what": tr["what"], "program": None, "velocity": None, "notes": 0, "bytes": len(data), "calls": 0})
            at += len(data)
            continue
        head = head_bytes(tr["program"], tr["velocity"], vol(o.get("volume")), o.get("pan_offset"), o.get("detune"), o.get("priority"),
                          o.get("voices"), o.get("env_scale"))
        if i >= 8 and not o.get("voices"):
            raise SystemExit(f"m6_boss: track {i} is beyond the eighth and needs a voice rule (voices = any)")
        if i == first_built and v.get("tempo"):  # Terranigma's own tempo through SoE's global tempo command (FA xx: xx/256 ticks
            head = bytes([0xFA, v["tempo"]]) + head   # per 20 ms timer step); the data stay on the 5-tick sixteenth, repeated bars stay equal (F6)
        if tr.get("fill"):                    # both heads set everything the other one changes (detune, pan, volume, program)
            f = tr["fill"]
            head = head_bytes(tr["program"], tr["velocity"], vol(o.get("volume")), o.get("pan_offset", 0), o.get("detune")) +                 (b"" if o.get("detune") else no_detune)
            fill_head = head_bytes(f["program"], f["velocity"], vol(f.get("volume")), f.get("pan_offset", 0)) + no_detune
        one = section_spans_loops(tl, 1)
        if "copy" in tr:
            s = tracks[tr["copy"]]
            starts = part_addresses(parts_all[tr["copy"]], s["base"], s["head_len"])
            # the source's parts cover one loop (its other loops repeat it) or the whole period
            reps = loops if s["plen"] == tl.length else 1
            src_parts = parts_all[tr["copy"]] * reps
            src_sp = [(a + k * s["plen"], b + k * s["plen"]) for k in range(reps) for a, b in s["pspans"]]
            starts_rep = {i + k * len(parts_all[tr["copy"]]): v_ for k in range(reps) for i, v_ in starts.items()}
            src_parts = [(p if p[0] != "call" else ("call", p[1], p[2])) for p in src_parts]
            if tr.get("fill"):
                data = mixed_track(src_parts, src_sp, starts_rep, head, in_sections(spans, o.get("sections"), o.get("loops"), tl.length),
                                   o.get("transpose", 0), fill_head, tr["fill_events"], tr["fill"]["velocity"], at)
                tr["events"] = tr["fill_events"]
            else:
                data = copy_track(src_parts, src_sp, starts_rep, head,
                                  in_sections(spans, o.get("sections"), o.get("loops"), tl.length), o.get("transpose", 0), o.get("copy_delay", 0))
            parts = []
            tr["pspans"], tr["plen"] = [], tl.length * loops
        else:
            ev = tr["events"]
            per_loop = [sorted((t - k * tl.length, m, ln, dv) for t, m, ln, dv in ev if k * tl.length <= t < (k + 1) * tl.length)
                        for k in range(loops)]
            if loops > 1 and all(p == per_loop[0] for p in per_loop[1:]):
                # the same in every loop: one loop's parts, then one F6 call of all of them (nested calls)
                parts = track_parts(per_loop[0], one, tr["velocity"], tr.get("changes") and [c for c in tr["changes"] if c[0] < tl.length],
                                    tr.get("pans") and [c for c in tr["pans"] if c[0] < tl.length])
                body = assemble(parts, at, head)[:-1]           # without F9
                first = at + len(head)
                body += bytes([0xF6, first & 0xFF, first >> 8, (at + len(body)) & 0xFF, (at + len(body)) >> 8, loops - 1,
                               0x00, 0x00, 0x00, 0x01, 0x00]) + b"\xF9"
                data = bytes(body)
                tr["pspans"], tr["plen"] = part_spans(per_loop[0], one), tl.length
            elif intro and INTRO_COURSES:
                # the intro's layout ([head][intro][body][F6 body forever]) written straight, with the slides and
                # courses (needs lean = on, checked above)
                if not v.get("lean"):
                    raise SystemExit(f"m6_boss: {key}: intro_courses = on needs lean = on (the slides and courses go into straight tracks)")
                data = lean_intro_track(ev, intro, tl.length, tr["velocity"], tr.get("pans"), tr.get("changes"), head, o.get("pan_offset"),
                                        tr["program"], at, tr.get("glides"), tr.get("courses"))
                if tr.get("courses") and i >= 8:
                    raise SystemExit(f"m6_boss: track {i} has courses; the extension keeps state for the tracks 0-7 only")
                parts = []
                tr["pspans"], tr["plen"] = [], tl.length
            elif intro:
                sp_i = [x for x in spans if x[1] <= intro]
                sp_b = [x for x in spans if x[0] >= intro]
                assert sp_i and sp_b and sp_i[-1][1] == intro == sp_b[0][0], (intro, spans)
                p_i = track_parts([x for x in ev if x[0] < intro], sp_i, tr["velocity"], tr.get("changes"), tr.get("pans"))
                p_b = track_parts([x for x in ev if x[0] >= intro], sp_b, tr["velocity"], tr.get("changes"), tr.get("pans"))
                pl = bool(tr.get("changes"))
                blk = bytearray(assemble(p_i, at, head, plist=pl)[:-1])                 # without F9
                b0 = at + len(blk)
                blk += assemble(p_b, b0, b"", plist=pl)[:-1]
                rec = at + len(blk)
                blk += bytes([0xF6, b0 & 0xFF, b0 >> 8, rec & 0xFF, rec >> 8, 0x00, 0x00, 0x00, 0x00, 0x01, 0x01, 0xFF, 0xF0])
                data, parts = bytes(blk), p_i + p_b
                tr["pspans"], tr["plen"] = [], tl.length
            elif v.get("lean"):
                data = lean_track(ev, tl.length * loops, tr["velocity"], tr.get("pans"), tr.get("changes"), head, o.get("pan_offset"),
                                  tr["program"], at, v["lean"] == "loop", tr.get("glides"), tr.get("courses"))
                if tr.get("courses") and i >= 8:
                    raise SystemExit(f"m6_boss: track {i} has courses; the extension keeps state for the tracks 0-7 only")
                parts = []
                tr["pspans"], tr["plen"] = [], tl.length * loops
            else:
                parts = track_parts(ev, spans, tr["velocity"], tr.get("changes"), tr.get("pans"))
                # the program list only where a called bar holds notes behind its program command (a called empty bar that sets its
                # program did no harm: gaia_ub3 / ub4 keep their bytes)
                called = {p[1] for p in parts if p[0] == "call"}
                data = assemble(parts, at, head, plist=bool(tr.get("changes")) and any(parts[k][2] for k in called))
                tr["pspans"], tr["plen"] = part_spans(ev, spans), tl.length * loops
        if v.get("once"):
            data = once_end(data, i)
        tr["base"], tr["head_len"] = at, len(head)
        parts_all.append(parts)
        report.append({"track": i, "what": tr["what"], "program": tr["program"], "velocity": tr["velocity"], "notes": len(tr["events"]),
                       "bytes": len(data), "calls": sum(1 for p in parts if p[0] == "call")})
        if i in TRACK_AT:
            placed[i] = (at, data)
            report[-1]["at"] = f"${at:04X}"
            at = at_behind
            continue
        if i < n_old:
            replaced[i] = data
        else:
            added.append(data)
        at += len(data)
    for i in range(len(tracks), n_old):       # unused tracks of SoE's piece end at once
        replaced[i] = b"\xF0"
    # replaced tracks are laid out in index order before the added ones: the same order as the loop above (all indices < n_old first)
    hooks, sample_at, extra_gen = list_changes(rom, v, img)
    courses_rep = None
    if COURSES:
        # the extension's block at the end of the group's free sound RAM (behind the piece's tracks), the cleared
        # fixed bytes and the three hooks, all as generated bytes of this group's list. The block's `unhook` jumps on
        # to whatever the base list of this ROM calls at $0786 (Ark's vm_load in the game).
        img_c = soe_music.Image(rom, M.MUSIC)
        for h in hooks:
            h(img_c)
        _top, end_c = M.free_gap(img_c)
        blk = len(music_courses.BLOB)
        base_c = end_c - blk
        if at > base_c:
            raise SystemExit(f"m6_boss: {key}: the tracks end at ${at:04X}, the courses block ({blk} bytes) needs ${base_c:04X}-${end_c:04X} "
                             f"({at - base_c} bytes too many)")
        fx0, fxn = music_courses.FIXED
        if any(dst < fx0 + fxn and dst + ln_ > fx0 for ln_, _src, dst in img_c.base + img_c.records):
            raise SystemExit(f"m6_boss: {key}: a list of this group writes into the fixed bytes of the courses' state")
        # the block halts while Ark's player is busy; its two flags must be the player's (written by our record of the
        # base list, bank >= $F0) and no record of this group may write over them
        ak = music_courses.ARK_ACT
        if not any(dst <= ak and ak + 2 <= dst + ln_ and (src_ >> 16) >= 0xF0 for ln_, src_, dst in img_c.base) or \
                any(dst < ak + 2 and ak < dst + ln_ for ln_, _src, dst in img_c.records):
            raise SystemExit(f"m6_boss: {key}: the courses halt on Ark's player (${ak:04X}), but this group's sound RAM does not keep "
                             f"the player's variables there")
        nxt = img_c.aram[music_courses.HOOK_LOAD] | img_c.aram[music_courses.HOOK_LOAD + 1] << 8
        if (img_c.aram[music_courses.HOOK_TICK] | img_c.aram[music_courses.HOOK_TICK + 1] << 8) != music_courses.SOE_VOICES \
                or img_c.aram[music_courses.HOOK_CMD] or img_c.aram[music_courses.HOOK_CMD + 1]:
            raise SystemExit(f"m6_boss: {key}: SoE's driver in this ROM is not as the courses' hooks expect it")
        extra_gen = list(extra_gen) + music_courses.records(base_c, nxt)
        courses_rep = {"keys": sorted(COURSES), "block_at": f"${base_c:04X}", "block_bytes": blk, "next": f"${nxt:04X}",
                       "free_between_tracks_and_block": base_c - at,
                       "vibrato_notes": {vo: len(x) for vo, x in VIBS.items()},
                       "trills": [(vo, t, d_[0], d_[1] & 0x7F, d_[2]) for vo, d in sorted(VIBS.items()) for t, d_ in sorted(d.items())
                                  if d_[1] & music_courses.TRILL],
                       "vibrato_settings": sorted({x for d in VIBS.values() for x in d.values()}),
                       "ramps": {vo: len(x) for vo, x in RAMPS.items()},
                       "ramp_bytes": sum(len(x["bytes"]) for d in RAMPS.values() for x in d.values()),
                       "ramp_list": [(vo, t, x["db"], x["wait"], x["passes"], x["from"], x["to"]) for vo, d in sorted(RAMPS.items())
                                     for t, x in sorted(d.items())]}
    alloc_rep = None
    if ALLOC_ON and M.MUSIC in ALLOC_MUSIC:
        # the allocator at the end of the group's free sound RAM (below the courses block when the group has one), its
        # hooks as generated records; the mask and the order from ALLOC_PLAN
        if len(tracks) > 8 or any(t_.get("opt", {}).get("voices") is not None for t_ in tracks):
            raise SystemExit(f"m6_boss: {key}: the allocator needs every track on its own voice (at most 8 tracks, no `voices`)")
        img_a = soe_music.Image(rom, M.MUSIC)
        for h in hooks:
            h(img_a)
        if (img_a.aram[music_courses.HOOK_ALLOC] | img_a.aram[music_courses.HOOK_ALLOC + 1] << 8) != 0x0E37:
            raise SystemExit(f"m6_boss: {key}: SoE's effect start in this ROM does not call $0E37 at $0D80")
        if courses_rep:
            top_a = int(courses_rep["block_at"][1:], 16)
            nxt_a = top_a + music_courses.UNHOOK          # the courses' unhook runs after the allocator's and sets $0787 back
            own = ((top_a + music_courses.UNHOOK).to_bytes(2, "little"), music_courses.HOOK_LOAD)
            n_ = len(extra_gen)
            extra_gen = [r_ for r_ in extra_gen if tuple(r_) != own]
            if len(extra_gen) != n_ - 1:
                raise SystemExit(f"m6_boss: {key}: the courses' hook of $0787 is not in the list as expected")
        else:
            top_a = M.free_gap(img_a)[1]
            nxt_a = img_a.aram[music_courses.HOOK_LOAD] | img_a.aram[music_courses.HOOK_LOAD + 1] << 8
        gap_a = music_courses.ALLOC_GAP.get(M.MUSIC)
        end_a = None
        if gap_a is None:          # both parts together at the end of the main gap
            alloc_at = top_a - len(music_courses.ALLOC_BLOB)
            at_b, in_gap = None, len(music_courses.ALLOC_BLOB)
            spans_a = [(alloc_at, top_a)]
        else:                      # part A in its own gap (padded to its end), part B (unhook) at the end of the main gap
            alloc_at, end_a = gap_a
            in_gap = len(music_courses.ALLOC_BLOB) - music_courses.ALLOC_UNHOOK
            at_b = top_a - in_gap
            spans_a = [(alloc_at, end_a), (at_b, top_a)]
        if at > top_a - in_gap:
            raise SystemExit(f"m6_boss: {key}: the tracks end at ${at:04X}, the allocator needs ${top_a - in_gap:04X}-${top_a:04X}")
        for lo_, hi_ in spans_a:
            if any(dst < hi_ and lo_ < dst + ln_ for ln_, _src, dst in img_a.base + img_a.records):
                raise SystemExit(f"m6_boss: {key}: a record of this group writes into the allocator's place ${lo_:04X}-${hi_:04X}")
        prot, pref = ALLOC_PLAN[M.MUSIC]
        order = tuple(pref) + tuple(prot)            # of the free voices the first in this order wins (the protected never pass the mask)
        allow = 0xFF & ~sum(1 << vo for vo in prot)
        extra_gen = list(extra_gen) + music_courses.alloc_records(alloc_at, at_b, nxt_a, allow, order, end_a)
        alloc_rep = {"at": f"${alloc_at:04X}", "unhook_at": f"${(at_b if at_b is not None else alloc_at + music_courses.ALLOC_UNHOOK):04X}",
                     "bytes": in_gap, "next": f"${nxt_a:04X}"}
    if v.get("echo_edl") is not None:
        # echo set 0 lives in the base list ($81:C11E -> $6782, uploaded at power-on only); a recording from a state
        # of another ROM keeps that ROM's EDL (measured: the upper bounds played 80 ms). The piece's own list writes
        # the EDL byte again when it starts (the ROM byte below stays patched for a real power-on)
        extra_gen = list(extra_gen) + [(bytes([v["echo_edl"]]), img.echo_sets()["at"])]
    for k_, at_ in v.get("place", {}).items():  # (upper bound only): borrowed samples at a fixed place (e.g. echo room freed)
        sample_at[k_] = at_
    out, rep = M.inject(rom, M.MUSIC, replaced, added, v.get("borrow", ()),
                        records_hook=(lambda img_: [h(img_) for h in hooks]) if hooks else None, sample_at=sample_at or None,
                        extra_gen=extra_gen, no_echo=v.get("no_echo", ()), effects=v.get("effects", ()),
                        echo_set=v.get("echo_set"), echo_on=v.get("echo_on", ()), echo_programs=v.get("echo_programs", ()),
                        voice_rules=len(tracks) > 8, placed=placed)
    rep["no_echo"] = sorted(v.get("no_echo", ()))
    if DROP_RECORDS:
        # what the group can read in the room of the dropped records must be written by records of ours, and reached
        # only through pointers of ours (soe_live.drop_check)
        img_d = soe_music.Image(out, M.MUSIC)
        bad = soe_live.drop_check(img_d, M.MUSIC, DROPPED)
        if bad:
            raise SystemExit(f"m6_boss: {key}: drop_records: the group reads ${bad[0][0]:04X} ({bad[0][1][:3]}): {bad[0][2]} "
                             f"({len(bad)} such bytes)")
        rep["drop_records"] = {"records": len(DROPPED), "bytes": sum(r[0] for r in DROPPED),
                               "at": [f"${r[2]:04X}-${r[2] + r[0] - 1:04X}" for r in sorted(DROPPED, key=lambda r: r[2])]}
    if courses_rep:
        # the piece's tracks and borrowed programs grow upward from the gap's start, the block lies at its end
        free_c = rep["sound_ram_free_after"] - courses_rep["block_bytes"]
        if free_c < 0:
            raise SystemExit(f"m6_boss: {key}: the piece and the courses block need {-free_c} bytes more than the group has free")
        courses_rep["free_after_block"] = free_c
        rep["courses"] = courses_rep
        rep["sound_ram_free_after"] = free_c
    if alloc_rep is not None:
        # the allocator's bytes in the group's free sound RAM (the mask and the order: ALLOC_PLAN)
        free_a = rep["sound_ram_free_after"] - alloc_rep["bytes"]
        if free_a < 0:
            raise SystemExit(f"m6_boss: {key}: the piece and the allocator need {-free_a} bytes more than the group has free")
        rep["sound_ram_free_after"] = free_a
        alloc_rep.update({"protected_voices": list(ALLOC_PLAN[M.MUSIC][0]), "free_voice_order": list(ALLOC_PLAN[M.MUSIC][1])})
        rep["voice_alloc"] = alloc_rep
    if v.get("echo_edl") is not None:  # upper bound for tests only: echo set 0's delay
        es = img.echo_sets()                    # (global for every piece!) shortened; the buffer at $D400 ends earlier, the room behind it is free
        rec = next((ln_, src_, dst_) for ln_, src_, dst_ in img.base if dst_ <= es["at"] < dst_ + ln_)
        o_ = M.tn_sfx.f(rec[1]) + (es["at"] - rec[2])
        out = bytearray(out)
        assert out[o_] == es["EDL"], (out[o_], es)
        out[o_] = v["echo_edl"]
        M.fix_checksum(out)
        out = bytes(out)
        rep["echo_edl"] = {"from": es["EDL"], "to": v["echo_edl"], "rom_offset": f"${o_:06X}", "freed": f"${0xD400 + v['echo_edl'] * 0x800:04X}-${0xD400 + es['EDL'] * 0x800 - 1:04X}",
                           "bytes": (es["EDL"] - v["echo_edl"]) * 0x800}
    mel = [(t, ln) for tr in tracks if tr["what"].startswith("Terranigma") and not tr.get("opt", {}).get("percussion")
           for t, m, ln, dv in tr["events"]]
    lt, ll = max(mel, key=lambda x: x[1]) if mel else (0, 1)
    rep.update({"longest_note": {"tick": lt, "length": ll}})
    rep["pitch_demand"] = {"way": "A", "period": tl.length * loops, "clones": dict(M.CLONES),
                           "tracks": {str(i): tr["demand"] for i, tr in enumerate(tracks) if tr.get("demand")}}
    rep.update({"variant": key, "title": v["title"], "tracks": report, "loop_ticks": tl.length * loops - intro, "bar_ticks": BAR,
                "loop_seconds": round((tl.length * loops - intro) * tick_seconds(key), 2), "sections": spans, "theme_loops": loops,
                "tempo": v.get("tempo", 0), "tick_seconds": tick_seconds(key)})
    if intro:
        rep["intro_ticks"] = intro
    if COURSES or SLIDES in ("glide", "step"):
        # what the tracks hold, against what the original asks for (a piece with an intro wrote none before)
        rep["courses_written"] = {**WRITTEN, "planned_vibrato_notes": sum(len(x) for x in VIBS.values()),
                                  "planned_ramps": sum(len(x) for x in RAMPS.values()),
                                  "planned_glides": sum(len(x) for x in GLIDES.values()), "intro": bool(intro),
                                  "intro_courses": bool(intro and INTRO_COURSES)}
    return out, rep


def repeat_loops(events, loops, length, allowed):
    """one loop's events over `loops` loops, kept where allowed(tick)"""
    return [(t + k * length, m, ln, dv) for k in range(loops) for t, m, ln, dv in events if allowed(t + k * length)]


def build_reference(rom, key):
    """SoE's own piece loaded exactly like the variant (the same upload size, the borrowed instrument): for the fight comparison"""
    _, rep = build_variant(rom, tn_music.TN.read_bytes(), key)
    v = VARIANTS[key]
    hooks, sample_at, extra_gen = list_changes(rom, v, soe_music.Image(rom, M.MUSIC))
    return M.inject(rom, M.MUSIC, {}, [], v.get("borrow", ()), pad_to=rep["blob_bytes"],
                    records_hook=(lambda img_: [h(img_) for h in hooks]) if hooks else None, sample_at=sample_at or None,
                    extra_gen=extra_gen)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("list", "build", "show"))
    ap.add_argument("key", nargs="?")
    ap.add_argument("--rom", default=str(REPO / "build" / "evernigma.sfc"))
    a = ap.parse_args()
    if a.cmd == "list":
        for k, v in VARIANTS.items():
            print(k, "-", v["title"])
        return 0
    rom = Path(a.rom).read_bytes()
    tn = tn_music.TN.read_bytes()
    out, rep = build_variant(rom, tn, a.key)
    if a.cmd == "build":
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{a.key}.sfc").write_bytes(out)
        (OUT / f"{a.key}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("variant", "tracks", "sound_ram_bytes", "sound_ram_free_after", "loop_ticks", "loop_seconds",
                                           "borrowed")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
