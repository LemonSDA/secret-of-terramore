"""Terranigma's music as notes, for the builder.

Terranigma's sound driver is a descendant of Nintendo's N-SPC; its music uses the same track bytes as its sound
effects. Nothing of Terranigma is stored here: every table, sequence and instrument is read from the user's ROM at run
time.

In the ROM a piece is a chain of transfer blocks (word length, word sound RAM address, data), found by content:
  instruments   6 bytes each at $1000 + 6 * number (the piece's own ones from $1048 on): SRCN, ADSR1, ADSR2, GAIN,
  tuning hi.lo
  $0FE8         8 note-length factors and 16 velocities (the two nibbles of the optional byte behind a length)
  sequence      at the address stored in $10FC: word = address of the pattern list; the list: pattern addresses, $00FF
  + address = jump (endless loop), $00nn + address = repeat, $0000 = end; a pattern = 8 track addresses (0 = voice
  unused)
  $0F00..       sample directory entries of the piece's samples
  $10FC         the address of the sequence;  $10FE  from where the sound RAM is cleared at the start of the piece
  $FFAB         the piece's instrument map: instrument byte k of the tracks -> instrument number $FFAB[k]
  length 0      end of the chain; behind it a count and the numbers of the samples the game loads for the piece
Track bytes: 01-7F length in ticks, optionally followed by 00-7F (length factor in bits 4-6, velocity in bits 0-3);
80-C7 note, C8 tie, C9 rest, CA-DF percussion (instrument = byte - $CA + base, note $A4); E0-FA commands with the
parameter counts of the driver's table $09E9, and FF a b c (ADSR of the voice: ADSR1 = a | $80, ADSR2 from b and c;
handler $0C10; FB-FE have no handler); 00 ends the pattern, or returns from a call (EF address count).
One tick lasts 512 / tempo ms (timer 2 = 2 ms, tempo from E7; $20 until the first E7).

Usage
  python tools/tn_music.py list                 the pieces found in the ROM
  python tools/tn_music.py decode N             piece N (index of `list`) as JSON, text listing and MIDI file
The commands with --verify and `capture` compare with an emulator recording and need developer tools that are not in
this repository.
"""
import argparse
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tn_sfx  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
AGENT = Path.home() / ".local" / "bin" / "mesen-agent"
TN = REPO / "roms" / "terranigma_j.sfc"
OUT = REPO / "build" / "q20" / "music"
SPC_HZ = 2048000.0
STEP_MS = 2.0                # timer 2: $FC = $80
NOTE_BASE = 24               # note index 0 (byte $80) as a MIDI note number (measured: index 48 sounds 25-50 cents below C5)
PARAMS = b""                 # parameter counts of the commands E0-FA: the driver's own table, read from the ROM in Song()
NAMES = ("instrument", "pan", "pan_fade", "vibrato", "vibrato_off", "master_volume", "master_volume_fade", "tempo", "tempo_fade",
         "transpose_all", "transpose", "tremolo", "tremolo_off", "volume", "volume_fade", "call", "vibrato_fade", "pitch_env_to",
         "pitch_env_from", "pitch_env_off", "tuning", "echo_on", "echo_off", "echo_setup", "echo_volume_fade", "slide", "percussion_base")
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def w16(m, a):
    return m[a] | m[a + 1] << 8


def s8(v):
    return v - 256 if v & 0x80 else v


def note_name(n):
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


def note_of(table, base):
    """(note index, cents above it) of a table pitch: the driver only ever adds a fraction upwards (F4), so the note is the entry below"""
    i = max((k for k in range(len(table) - 1) if table[k] <= base + 0.5), default=0)
    step = table[i + 1] - table[i]
    return i, round(100 * (base - table[i]) / step, 1) if step else 0.0


def scan(tn):
    """every piece of the ROM: the block that writes the sequence address to $10FC, and the chain around it"""
    songs, i = [], tn.find(b"\x02\x00\xfc\x10")
    while i >= 0:
        ptr = w16(tn, i + 4)

        def valid(ln, ad):
            return 0 < ln <= 0x7000 and (ad == ptr or (0x0F00 <= ad and ad + ln <= 0x0FE8) or (ad == 0x0FE8 and ln == 0x18)
                                         or (0x1000 <= ad and ad + ln <= 0x10FC and ln % 6 == 0))
        chain, end = [], i
        while True:
            found = None
            for s in range(end - 5, max(0, end - 0x7100), -1):
                ln, ad = struct.unpack_from("<HH", tn, s)
                if s + 4 + ln == end and valid(ln, ad):
                    found = (s, ln, ad)
                    break
            if not found:
                break
            chain.insert(0, found)
            end = found[0]
        p = i
        while True:
            ln, ad = struct.unpack_from("<HH", tn, p)
            chain.append((p, ln, ad))
            if not ln or len(chain) > 16:
                break
            p += 4 + ln
        count = tn[p + 4]
        if any(ad == ptr for _, _, ad in chain) and not chain[-1][1]:
            songs.append({"index": len(songs), "rom": chain[0][0], "pointer_block": i, "sequence": ptr, "blocks": chain,
                          "samples": list(tn[p + 5:p + 5 + count])})
        i = tn.find(b"\x02\x00\xfc\x10", i + 1)
    # the ROM's table of the chains: 4 bytes per entry (address of the chain with bank | $80, one more byte), found by content.
    # Its index is most likely the game's music number (the 65816 code that reads it was not traced).
    by = {x["rom"]: x for x in songs}

    def entry(o):
        return (tn[o + 2] & 0x3F) << 16 | tn[o + 1] << 8 | tn[o]
    for x in songs:
        o = tn.find(bytes([x["rom"] & 0xFF, (x["rom"] >> 8) & 0xFF, (x["rom"] >> 16) | 0x80]))
        while o >= 0:
            base = o
            while entry(base - 4) in by:
                base -= 4
            n = 0
            while entry(base + 4 * n) in by:
                n += 1
            if n >= len(songs) // 2:
                for k in range(n):
                    by[entry(base + 4 * k)].setdefault("table_index", k)
                    by[entry(base + 4 * k)].setdefault("table_byte", tn[base + 4 * k + 3])
                for y in songs:
                    y["table_at"] = base
                return songs
            o = tn.find(bytes([x["rom"] & 0xFF, (x["rom"] >> 8) & 0xFF, (x["rom"] >> 16) | 0x80]), o + 1)
    return songs


class Song:
    """the parts of the sound RAM a piece needs, from the ROM alone"""

    def __init__(self, tn, song):
        self.info = song
        a = self.aram = bytearray(0x10000)
        self.origin = [-1] * 0x10000
        a[0x1000:0x1048] = tn[tn_sfx.TN_INS:tn_sfx.TN_INS + 0x48]            # the base instruments (always in the sound RAM)
        for off, ln, ad in song["blocks"]:
            if ln:
                a[ad:ad + ln] = tn[off + 4:off + 4 + ln]
                self.origin[ad:ad + ln] = range(off + 4, off + 4 + ln)
        self.pitch = [w16(tn, tn_sfx.TN_PITCH + 2 * i) for i in range(0x60)]
        self.lengths, self.velocities = a[0x0FE8:0x0FF0], a[0x0FF0:0x1000]
        self.map = a[0xFFAB:0xFFAB + 32]
        global PARAMS
        PARAMS = bytes(tn[tn_sfx.TN_LEN:tn_sfx.TN_LEN + 27])
        self.sequence = song["sequence"]
        self.size = next(ln for _, ln, ad in song["blocks"] if ad == self.sequence)

    def instrument(self, number):
        e = self.aram[0x1000 + 6 * number:0x1006 + 6 * number]
        return {"number": number, "srcn": e[0] & 0x7F if not e[0] & 0x80 else None, "noise": bool(e[0] & 0x80), "adsr": e[1] | e[2] << 8,
                "gain": e[3], "tuning": e[4] << 8 | e[5]}

    def dsp_pitch(self, note, frac, tuning):
        """$071F: table with the fraction (only the low byte of the step is used), times the instrument's tuning"""
        n = note & 0xFF
        if n + 1 >= len(self.pitch):
            return None
        p = self.pitch[n] + ((((self.pitch[n + 1] - self.pitch[n]) & 0xFF) * frac) >> 8)
        return ((p * tuning) >> 8) & 0xFFFF


class Channel:
    def __init__(self, index):
        self.index = index
        self.ptr = 0
        self.count = 0           # $50: ticks until the next byte is read
        self.length, self.factor, self.velocity = 1, 0xFF, 0xFF
        self.instrument = None   # raw byte of E0 / percussion
        self.calls = 0
        self.ret = self.sub = 0
        self.transpose = 0
        self.tuning = 0
        self.volume, self.pan = 0xFF, 0x0A
        self.env = None          # (to, delay, length, semitones)
        self.percussion = 0
        self.open = None
        # the expression commands the note model did not follow (new fields of the note events only; the old fields
        # "volume" and "pan" stay what the last ED / E1 set, so every existing recipe builds the same bytes)
        self.vol_f, self.vfade = 255.0, None      # volume with its fades (EE: ticks, target)
        self.pan_f, self.pfade = 10.0, None       # pan with its fades (E2)
        self.vib = self.trem = None               # E3 / EB: (delay, rate, depth)
        self.last = None                          # the voice's last note event (F9 slides it)
        self.at = 0  # tick at which the voice's last note, tie or rest began


class Player:
    """the driver's $058E-$06B6 as far as it decides when which note starts"""

    def __init__(self, song, tempo_adjust=0):
        self.song, self.a = song, song.aram
        self.ch = [Channel(i) for i in range(8)]
        self.tempo, self.tempo_frac, self.adjust = 0x20, 0, tempo_adjust
        self.fade = None
        self.transpose = 0
        self.list = w16(self.a, song.sequence)
        self.repeat = 0
        self.delay = 2           # $1E
        self.playing = True
        self.ticks = 0
        self.ms = 0.0
        self.acc = 0
        self.events = [[] for _ in range(8)]
        self.tempo_events = []
        self.patterns = []
        self.unknown = []
        self.loop_at = None
        self.seen = {}
        self.master_f, self.mfade = 192.0, None  # E5 / E6

    # --- time: 2 ms steps of timer 2, a tick whenever the tempo sum overflows ---------------------------------------------
    def run_ms(self, ms):
        while self.ms < ms and self.playing:
            self.acc += (self.tempo + self.adjust) & 0xFF
            self.ms += STEP_MS
            if self.acc > 0xFF:
                self.acc &= 0xFF
                self.tick()
        return self

    def run_ticks(self, ticks):
        while self.ticks < ticks and self.playing:
            self.acc += (self.tempo + self.adjust) & 0xFF
            self.ms += STEP_MS
            if self.acc > 0xFF:
                self.acc &= 0xFF
                self.tick()
        return self

    def read(self, c):
        b = self.a[c.ptr]
        c.ptr = (c.ptr + 1) & 0xFFFF
        return b

    def next_pattern(self):                # $05A0
        a = self.a
        while True:
            v = w16(a, self.list)
            self.list += 2
            if v >> 8:
                break
            if not v:
                self.playing = False
                return False
            self.repeat = (self.repeat - 1) & 0xFF
            if self.repeat & 0x80:
                self.repeat = v
            target = w16(a, self.list)
            self.list += 2
            if self.repeat:
                if v == 0xFF and self.loop_at is None:
                    self.loop_at = (self.ticks, self.ms, target)
                self.list = target
        self.patterns.append({"tick": self.ticks, "ms": round(self.ms, 1), "at": v, "list": self.list - 2})
        for c in self.ch:
            c.ptr = w16(a, v + 2 * c.index)
            if c.ptr:
                if c.instrument is None:
                    c.instrument = 0
                c.calls = 0
                c.count = 1
        return True

    def tick(self):
        self.ticks += 1
        if self.delay:
            self.delay -= 1
            if self.delay:
                return
            if not self.next_pattern():
                return
        restart = True
        while restart:
            restart = False
            for c in self.ch:
                if not c.ptr:
                    continue
                c.count = (c.count - 1) & 0xFF
                if c.count:
                    continue
                if self.track(c) == "pattern":
                    for x in self.ch:
                        self.close(x)
                    if not self.next_pattern():
                        return
                    restart = True
                    break
        for c in self.ch:  # volume and pan fades move once per tick
            for name, fade in (("vol_f", "vfade"), ("pan_f", "pfade")):
                f = getattr(c, fade)
                if f:
                    f[0] -= 1
                    setattr(c, name, f[1] if f[0] <= 0 else getattr(c, name) + f[2])
                    if f[0] <= 0:
                        setattr(c, fade, None)
        if self.mfade:
            self.mfade[0] -= 1
            self.master_f = self.mfade[1] if self.mfade[0] <= 0 else self.master_f + self.mfade[2]
            if self.mfade[0] <= 0:
                self.mfade = None
        if self.fade:
            self.fade[0] -= 1
            if self.fade[0]:
                v = (self.tempo << 8 | self.tempo_frac) + self.fade[2]
                self.tempo, self.tempo_frac = (v >> 8) & 0xFF, v & 0xFF
            else:
                self.tempo, self.tempo_frac, self.fade = self.fade[1], 0, None
            self.tempo_events.append((self.ticks, round(self.ms, 1), self.tempo))

    def close(self, c):
        if c.open is not None and "ticks" not in c.open:
            c.open["ticks"] = self.ticks - c.open["tick"]
            c.open["ms_length"] = round(self.ms - c.open["ms"], 1)
            c.open["volume_end"] = round(c.vol_f, 1)
        c.open = None

    def track(self, c):
        a = self.a
        while True:
            b = self.read(c)
            if b == 0:
                if not c.calls:
                    return "pattern"
                c.calls -= 1
                c.ptr = c.sub if c.calls else c.ret
                continue
            if b < 0x80:
                c.length = b
                b = self.read(c)
                if b < 0x80:
                    c.factor = self.song.lengths[(b >> 4) & 7]
                    c.velocity = self.song.velocities[b & 15]
                    b = self.read(c)
            if b >= 0xE0:
                self.command(c, b)
                continue
            self.note(c, b)
            c.count = c.length
            return None

    def command(self, c, b):
        if b == 0xFF:                                  # ADSR of the voice
            c.adsr = [self.read(c) for _ in range(3)]
            return
        if b > 0xFA:
            self.unknown.append((c.index, c.ptr - 1, b))
            return
        p = [self.read(c) for _ in range(PARAMS[b - 0xE0])]
        if b == 0xE0:                                  # $0A0B: a value from $80 on names a percussion instrument (value - $CA + base)
            c.instrument = p[0] if p[0] < 0x80 else (p[0] - 0xCA + c.percussion) & 0xFF
        elif b == 0xE1:
            c.pan = p[0]
            c.pan_f, c.pfade = float(p[0] & 0x1F), None
        elif b == 0xE2:                                # pan fade: ticks, target
            c.pfade = [p[0], float(p[1] & 0x1F), ((p[1] & 0x1F) - c.pan_f) / p[0]] if p[0] else None
        elif b == 0xE3:
            c.vib = tuple(p)
        elif b == 0xE4:
            c.vib = None
        elif b == 0xE5:
            self.master_f, self.mfade = float(p[0]), None
        elif b == 0xE6:
            self.mfade = [p[0], float(p[1]), (p[1] - self.master_f) / p[0]] if p[0] else None
        elif b == 0xEB:
            c.trem = tuple(p)
        elif b == 0xEC:
            c.trem = None
        elif b == 0xEE:                                # volume fade: ticks, target
            c.vfade = [p[0], float(p[1]), (p[1] - c.vol_f) / p[0]] if p[0] else None
            if c.open is not None:  # a fade that begins while a note sounds (behind a tie)
                c.open.setdefault("volume_moves", []).append((self.ticks - c.open["tick"], p[0], p[1]))
        elif b == 0xF9:                                # pitch slide of the sounding note: delay, ticks, target note
            if c.last is not None:
                # "at": ticks after the note's key-on at which the slide's delay begins. The command stands behind a
                # note or a tie and acts when that note or tie begins (measured on the sound chip), not when this
                # parser reads it (with the next note)
                c.last.setdefault("slides", []).append({"delay": p[0], "ticks": p[1], "to_midi": ((p[2] & 0x7F) + self.transpose + c.transpose) % 256 + NOTE_BASE,
                                                        "at": c.at - c.last["tick"]})
        elif b == 0xE7:
            self.tempo, self.tempo_frac, self.fade = p[0], 0, self.fade
            self.tempo_events.append((self.ticks, round(self.ms, 1), self.tempo))
        elif b == 0xE8:
            if p[0]:
                self.fade = [p[0], p[1], int(((p[1] - self.tempo) << 8) / p[0])]
        elif b == 0xE9:
            self.transpose = s8(p[0])
        elif b == 0xEA:
            c.transpose = s8(p[0])
        elif b == 0xED:
            c.volume = p[0]
            c.vol_f, c.vfade = float(p[0]), None
            if c.open is not None:
                c.open.setdefault("volume_moves", []).append((self.ticks - c.open["tick"], 0, p[0]))
        elif b == 0xEF:
            c.sub, c.calls, c.ret = p[0] | p[1] << 8, p[2], c.ptr
            c.ptr = c.sub
        elif b in (0xF1, 0xF2):
            c.env = (b == 0xF1, p[0], p[1], s8(p[2]))
        elif b == 0xF3:
            c.env = None
        elif b == 0xF4:
            c.tuning = p[0]
        elif b == 0xFA:
            for x in self.ch:
                x.percussion = p[0]

    def instrument_of(self, c, b):
        k = c.instrument
        if b >= 0xCA:
            k = (b - 0xCA + c.percussion) & 0xFF
            c.instrument = k
        return self.song.map[k] if k < len(self.song.map) else 0

    def note(self, c, b):
        c.at = self.ticks
        if b == 0xC8:
            if c.open is not None:
                c.open["tied"] = c.open.get("tied", 0) + c.length
            return
        self.close(c)
        if b == 0xC9:
            return
        number = self.instrument_of(c, b)
        ins = self.song.instrument(number)
        key = 0x24 if b >= 0xCA else b & 0x7F
        note = (key + self.transpose + c.transpose) & 0xFF
        start = note
        if c.env and c.env[2] and not c.env[0]:
            start = (note - c.env[3]) & 0xFF          # F2: the note starts that many semitones away and slides to its pitch
        ev = {"tick": self.ticks, "ms": round(self.ms, 1), "voice": c.index, "note": note, "midi": note + NOTE_BASE, "name": note_name(note + NOTE_BASE),
              "length": c.length, "gate": max(1, (c.length * c.factor) >> 8), "velocity": c.velocity, "volume": c.volume, "pan": c.pan & 0x1F,
              "instrument": number, "srcn": ins["srcn"], "percussion": b >= 0xCA, "tuning": c.tuning,
              "dsp_pitch": self.song.dsp_pitch(start, c.tuning, ins["tuning"]), "slide_from": start if start != note else None,
              "at": (c.ptr - 1) & 0xFFFF,
              "volume_f": round(c.vol_f, 1), "pan_f": round(c.pan_f, 1), "master": round(self.master_f, 1),
              # the two top bits of the pan byte invert the phase of a side (bit 7 left, bit 6 right; checked against
              # the volume registers of the sound test recordings: "Royalty" voice 2 plays -18 / +6)
              "pan_phase": (c.pan >> 6) & 3}
        if c.vib:
            ev["vibrato"] = c.vib
        if c.trem:
            ev["tremolo"] = c.trem
        if c.vfade:  # a fade already running at the key-on (ticks left, target)
            ev["volume_fade"] = (c.vfade[0], c.vfade[1])
        self.events[c.index].append(ev)
        c.open = c.last = ev


def tone_shares(e):
    """({semitones against the note's written pitch: ticks}, sounding ticks): how long a note rests on each tone while it sounds,
    when slide commands (F9) move it. The time inside a slide counts for no tone; a slide the note's end cuts off reaches none."""
    total = max(1, e.get("ticks", e["length"]) - (e["length"] - e["gate"]))
    held, cur, t = {}, 0, 0
    for s in e.get("slides") or ():
        a = min(total, s.get("at", 0) + s["delay"])
        if cur is not None and a > t:
            held[cur] = held.get(cur, 0) + a - t
        done = a + max(1, s["ticks"])
        cur = s["to_midi"] - e["midi"] if done <= total else None
        t = max(t, min(total, done))
    if cur is not None and total > t:
        held[cur] = held.get(cur, 0) + total - t
    return held, total


def settled_midi(e):
    """the midi note a note sounds on (recipe key `slides = target`): the tone its slide commands take
    it to, if it rests there for more than half of its sounding time; else the written note (no slide, a run of equal steps, a
    trill, a fall at the note's end). Terranigma writes a portamento as the tone of the note before plus a slide to the note's
    own tone; the written note alone is the tone before."""
    held, total = tone_shares(e)
    tone, ticks = max(held.items(), key=lambda kv: kv[1]) if held else (0, 0)
    return e["midi"] + tone if tone and 2 * ticks > total else e["midi"]


def note_volume_span(e):
    """(the voice volume at the note's key-on, at the end of its sounding time): volume_end is the volume when the note's slot ends
    (the next note or rest); the note sounds for its gate time, so the fade is read off at that share of the slot"""
    vol = e.get("volume_f", e.get("volume", 255))
    end = e.get("volume_end", vol)
    slot = e.get("ticks", e.get("length", 1)) or 1
    sound = max(1, slot - (e.get("length", slot) - e.get("gate", e.get("length", slot))))
    return vol, vol + (end - vol) * min(1.0, sound / slot)


def volume_course(e):
    """the voice volume after every tick of a note's slot, [slot + 1 values] from its key-on: the fade
    running at the key-on (volume_fade), then the volume and fade commands behind ties (volume_moves). A fade moves once per
    tick after the tick's commands; a command read with the next note (offset = the slot) is not the note's."""
    slot = max(1, e.get("ticks", e.get("length", 1)))
    v = float(e.get("volume_f", e.get("volume", 255)))
    fade = None
    if e.get("volume_fade"):
        n, target = e["volume_fade"]
        fade = [n, float(target), (target - v) / n]
    moves = {}
    for at, n, target in e.get("volume_moves") or ():
        if 0 < at < slot:
            moves.setdefault(at, []).append((n, target))
    out = [v]
    for k in range(slot):
        for n, target in moves.get(k, ()):
            if n:
                fade = [n, float(target), (target - v) / n]
            else:
                v, fade = float(target), None
        if fade:
            fade[0] -= 1
            v = fade[1] if fade[0] <= 0 else v + fade[2]
            if fade[0] <= 0:
                fade = None
        out.append(v)
    return out


def note_amplitude(e):
    """(amplitude, silent) of a decoded note as Terranigma's driver sets its volume registers: ((velocity x voice volume
    >> 8) x master volume >> 8) squared >> 8, then the pan table (not applied here: left + right changes by about 1 dB
    over the pan range). The voice volume is the one with its fades (volume_f). silent: the driver's own rounding
    leaves both registers at 0 for every pan."""
    vol, master = e.get("volume_f", e.get("volume", 255)), e.get("master", 192.0)
    # a note whose voice volume fades while it sounds (volume_f at its start, volume_end at its end; "The Gaia Stone":
    # the lead's long notes swell from volume 50 to 200, Grecliff's intro line starts at 0). SoE sets a note's volume
    # only at its key-on, so the note gets the mean of the register amplitude over a linear ramp of the volume (the
    # amplitude goes with the volume squared: mean = (a*a + a*b + b*b) / 3); the level at the start alone played such
    # notes up to 24 dB too soft or left them out. silent: the registers stay at 0 at both ends.
    vol, end = note_volume_span(e)
    eff = math.sqrt((vol * vol + vol * end + end * end) / 3.0)
    lin = e.get("velocity", 200) * eff / 256.0 * master / 256.0

    def reg(x):
        v = (e.get("velocity", 200) * int(round(x))) >> 8
        v = (v * int(round(master))) >> 8
        return ((v * v) >> 8) * 127 >> 8

    return lin * lin / 256.0, reg(vol) == 0 and reg(end) == 0


def disassemble(song):
    """the bytes of every pattern's tracks and of what they call, as text"""
    a, out, done = song.aram, [], set()
    p = w16(a, song.sequence)
    out.append(f"sequence ${song.sequence:04X}, {song.size} bytes; pattern list at ${p:04X}")
    patterns, work = [], []
    while True:
        v = w16(a, p)
        if v >> 8:
            out.append(f"  {p:04X}  pattern ${v:04X}")
            patterns.append(v)
            p += 2
        elif v:
            out.append(f"  {p:04X}  {'jump' if v == 0xFF else 'repeat %d' % v} -> ${w16(a, p + 2):04X}")
            p += 4
            if v == 0xFF:
                break
        else:
            out.append(f"  {p:04X}  end")
            break
    for pat in patterns:
        tr = [w16(a, pat + 2 * i) for i in range(8)]
        out.append(f"pattern ${pat:04X}: " + " ".join(f"{t:04X}" for t in tr))
        work += [(t, f"voice {i}") for i, t in enumerate(tr) if t]
    while work:
        start, who = work.pop(0)
        if start in done:
            continue
        done.add(start)
        out.append(f"  ${start:04X} ({who}):")
        p = start
        while True:
            b = a[p]
            if b == 0:
                out.append(f"    {p:04X}  00            end")
                break
            if b < 0x80:
                if a[p + 1] < 0x80:
                    out.append(f"    {p:04X}  {a[p:p + 2].hex():<12s}  length {b}, factor {(a[p + 1] >> 4) & 7}, velocity {a[p + 1] & 15}")
                    p += 2
                else:
                    out.append(f"    {p:04X}  {b:02x}            length {b}")
                    p += 1
            elif b < 0xC8:
                out.append(f"    {p:04X}  {b:02x}            note {note_name((b & 0x7F) + NOTE_BASE)} ({b & 0x7F})")
                p += 1
            elif b < 0xCA:
                out.append(f"    {p:04X}  {b:02x}            {'tie' if b == 0xC8 else 'rest'}")
                p += 1
            elif b < 0xE0:
                out.append(f"    {p:04X}  {b:02x}            percussion {b - 0xCA}")
                p += 1
            elif b <= 0xFA:
                n = PARAMS[b - 0xE0]
                arg = a[p + 1:p + 1 + n]
                out.append(f"    {p:04X}  {a[p:p + 1 + n].hex():<12s}  {NAMES[b - 0xE0]} {' '.join(str(x) for x in arg)}")
                if b == 0xEF:
                    work.append((arg[0] | arg[1] << 8, f"called from ${p:04X}"))
                p += 1 + n
            elif b == 0xFF:
                out.append(f"    {p:04X}  {a[p:p + 4].hex():<12s}  adsr {a[p + 1]} {a[p + 2]} {a[p + 3]}")
                p += 4
            else:
                out.append(f"    {p:04X}  {b:02x}            ??")
                break
    return out


def decode(tn, song, ms=None):
    s = Song(tn, song)
    pl = Player(s)
    if ms is None:                          # one pass: until the pattern list has jumped back once and that pattern has ended
        guard = 0
        while pl.playing and guard < 400000:
            pl.run_ticks(pl.ticks + 1)
            guard += 1
            if pl.loop_at is not None and len(pl.patterns) and pl.ticks > pl.loop_at[0] and pl.patterns[-1]["tick"] > pl.loop_at[0]:
                break
    else:
        pl.run_ms(ms)
    return s, pl


def describe(s, pl):
    return {"song": s.info["index"], "table_index": s.info.get("table_index"), "rom": s.info["rom"], "sequence": s.sequence, "bytes": s.size, "samples": s.info["samples"],
            "instrument_map": list(s.map[:len(s.info["samples"])]), "tick_ms": "512 / tempo", "tempo": [{"tick": t, "ms": m, "value": v} for t, m, v in pl.tempo_events],
            "patterns": pl.patterns, "loop": {"tick": pl.loop_at[0], "ms": round(pl.loop_at[1], 1)} if pl.loop_at else None,
            "note_base": NOTE_BASE, "voices": [{"voice": i, "events": evs} for i, evs in enumerate(pl.events) if evs],
            "unknown": pl.unknown}


def vlq(n):
    b = [n & 0x7F]
    n >>= 7
    while n:
        b.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(b))


def midi_file(data):
    """format 1; 1 MIDI tick = 1 ms (500 ticks per quarter at 120 bpm)"""
    chunks = [b"\x00\xff\x51\x03\x07\xa1\x20\x00\xff\x2f\x00"]
    for v in data["voices"]:
        ch = v["voice"] if v["voice"] < 9 else v["voice"] + 1
        msgs = []
        for e in v["events"]:
            t = int(e["ms"])
            n = max(0, min(127, e["midi"]))
            msgs.append((t, 0, bytes([0xC0 | ch, e["instrument"] & 0x7F])))
            msgs.append((t, 1, bytes([0x90 | ch, n, max(1, e["velocity"] >> 1)])))
            msgs.append((t + max(1, int(e.get("ms_length", 10))), -1, bytes([0x80 | ch, n, 0])))
        msgs.sort(key=lambda m: (m[0], m[1]))
        body, last = bytearray(), 0
        for t, _, m in msgs:
            body += vlq(t - last) + m
            last = t
        chunks.append(bytes(body) + b"\x00\xff\x2f\x00")
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), 500)
    for c in chunks:
        out += b"MTrk" + struct.pack(">I", len(c)) + c
    return out


def write_all(s, pl, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = describe(s, pl)
    stem = out_dir / f"tn_music_{s.info['index']:02d}"
    stem.with_suffix(".json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    lines = disassemble(s)
    lines.append("")
    lines.append("notes (one pass):")
    for v in data["voices"]:
        lines.append(f"  voice {v['voice']}: {len(v['events'])} notes")
        for e in v["events"]:
            lines.append(f"    tick {e['tick']:6d} {e['ms']:9.0f} ms  {e['name']:<4s} {e['midi']:3d}  length {e['length']:3d} gate {e['gate']:3d}"
                         f"{' +tie %d' % e['tied'] if 'tied' in e else ''}  instrument {e['instrument']:2d} velocity {e['velocity']:3d} volume {e['volume']:3d}"
                         f"{' percussion' if e['percussion'] else ''}")
    stem.with_suffix(".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    stem.with_suffix(".mid").write_bytes(midi_file(data))
    return data, stem


# --- the DSP recording ------------------------------------------------------------------------------------------------
CAPTURE_LUA = r"""
local S, M, D = emu.memType.spcRam, emu.memType.spcMemory, emu.memType.spcDspRegisters
local out = io.open("@OUT@", "w")
local buf, frame = {}, 0
local FORCE = "@BLOB@"
local ECHO_ESA, ECHO_EDL = @ESA@, @EDL@
local function cyc() return emu.getState()["spc.cycle"] end
emu.addMemoryCallback(function(addr, value)
  local r = emu.read(0xF2, S)
  if r == 0x4C and value ~= 0 then
    local c = cyc()
    for v = 0, 7 do
      if (value >> v) & 1 == 1 then
        buf[#buf + 1] = string.format("KON %d %d %d %d %d %d %d", c, frame, v, emu.read((v << 4) | 2, D) | (emu.read((v << 4) | 3, D) << 8),
          emu.read((v << 4) | 4, D), emu.read(v << 4, D), emu.read((v << 4) | 1, D))
      end
    end
  elseif r == 0x5C and value ~= 0 then
    buf[#buf + 1] = string.format("KOF %d %d %d", cyc(), frame, value)
  end
end, emu.callbackType.write, 0xF3, 0xF3, emu.cpuType.spc, M)
emu.addEventCallback(function()
  frame = frame + 1
  if FORCE ~= "" and frame == @RESTART@ - 1 then
    -- another piece than the state's: the blocks of its chain written into the sound RAM (the game sends them through the driver's
    -- transfer routine). With samples the blob holds them too.
    -- The echo as the game's loader leaves it (ESA = $FF00 - EDL * $800 behind the samples, EDL of the piece's
    -- echo_setup). EDL was shortened 14 frames before (see below), so the echo's index has wrapped to the new length; only now the
    -- buffer moves (moved at once, the old 16 KiB index would run from the new start past $FFFF into the driver: the driver stopped).
    emu.write(0x06, 0x00, S)
    local f = io.open(FORCE, "rb")
    local data = f:read("a")
    f:close()
    local p = 1
    while p <= #data do
      local a = data:byte(p) + data:byte(p + 1) * 256
      local n = data:byte(p + 2) + data:byte(p + 3) * 256
      p = p + 4
      for i = 0, n - 1 do emu.write(a + i, data:byte(p + i), S) end
      p = p + n
    end
  end
  if ECHO_ESA >= 0 and frame == @RESTART@ - 15 then
    emu.write(0x7D, ECHO_EDL, D)       -- the new length first; the old buffer (e.g. 16 KiB, 128 ms) wraps within 8 frames
  end
  if ECHO_ESA >= 0 and frame == @RESTART@ - 2 then
    emu.write(0x6D, ECHO_ESA, D)       -- then the buffer behind the samples, a frame before they are written (no write lands on them)
  end
  if frame == @RESTART@ then
    -- the piece from its first tick: "start the loaded piece" ($F4) as the driver takes it from port 0 ($0D38 -> $08, handler $0518)
    emu.write(0x08, 0xF4, S)
    emu.write(0x09, 0x00, S)
    buf[#buf + 1] = string.format("POKE %d %d %d %d", cyc(), frame, emu.read(0x0D, S), emu.read(0x3A, S))
  end
  if #buf >= 200 then out:write(table.concat(buf, "\n") .. "\n"); buf = {} end
end, emu.eventType.endFrame)
emu.addEventCallback(function() out:write(table.concat(buf, "\n") .. "\n"); out:close() end, emu.eventType.scriptEnded)
"""


SAMPLE_BANK = 0x388000  # the music samples, one after the other from here (file offset)


def rom_read(tn, off, n):
    """N bytes from file offset OFF; at the end of a 64 KiB bank the data go on at $8000 of the next bank (the samples' layout)"""
    out = bytearray()
    while n > 0:
        end = (off | 0xFFFF) + 1
        take = min(n, end - off)
        out += tn[off:off + take]
        n -= take
        off = end + 0x8000 if off + take == end else off + take
    return bytes(out)


def rom_advance(off, n):
    while n > 0:
        end = (off | 0xFFFF) + 1
        take = min(n, end - off)
        n -= take
        off = end + 0x8000 if off + take == end else off + take
    return off


def sample_bank(tn, count=64):
    """Sample number -> (file offset of its BRR data, length). The game's sample numbers (the list behind a piece's
    chain) count the samples stored one after the other from SAMPLE_BANK, each as a word length and its BRR data,
    continued at $8000 of the next bank at a bank's end."""
    out, off = {}, SAMPLE_BANK
    for num in range(count):
        h = rom_read(tn, off, 2)
        ln = h[0] | h[1] << 8
        if not ln or ln > 0x8000:
            break
        data = rom_advance(off, 2)
        out[num] = (data, ln)
        off = rom_advance(data, ln)
    return out


def piece_samples(tn, song):
    """[(sound RAM address, BRR bytes)] of the samples the game loads with a piece: the k-th number of its list goes to the start
    address of the k-th entry its chain writes into the sample directory ($0F00 + 4 * srcn)"""
    bank = sample_bank(tn)
    dirs = [(off, ln, ad) for off, ln, ad in song["blocks"] if ln and 0x0F00 <= ad < 0x0FE8]
    if not dirs:
        return []
    off, ln, ad = dirs[0]
    out = []
    for k, num in enumerate(song["samples"]):
        if 4 * k + 2 > ln or num not in bank:
            break
        start = w16(tn, off + 4 + 4 * k)
        data, n = bank[num]
        out.append((start, rom_read(tn, data, n)))
    return out


def piece_echo(tn, song):
    """EDL of the piece's first echo_setup (F7 edl efb fir), or None. In the game the echo buffer then lies at ESA = $FF00 - EDL * $800,
    behind the samples (measured in the sound test: piece 7 EDL 2 -> $EF00, piece 11 EDL 3 -> $E700)."""
    for line in disassemble(Song(tn, song)):
        if "echo_setup" in str(line):
            parts = str(line).split("echo_setup", 1)[1].split()
            return int(parts[0])
    return None


def record(state, frames, tag, restart=3, rom=TN, wav=None, force=None, reuse=False, samples=True):
    """force = (ROM bytes, piece of scan()): that piece instead of the state's. reuse: read the log of an earlier run again.
    samples: with force, also write the piece's own samples, as the game's loader does; before, only the chain
    was written and the voices played whatever samples the state's sound RAM held (samples=False keeps that old way)."""
    work = OUT / "tn_capture"
    work.mkdir(parents=True, exist_ok=True)
    log, lua, dump = work / f"{tag}.log", work / f"{tag}.lua", work / f"{tag}_aram.bin"
    if reuse and log.exists() and dump.exists():
        return parse_log(log, dump)
    blob = ""
    if force is not None:
        tn, song = force
        data = bytearray()
        for off, ln, ad in song["blocks"]:
            if ln:
                data += struct.pack("<HH", ad, ln) + tn[off + 4:off + 4 + ln]
        if samples:
            for ad, brr in piece_samples(tn, song):
                if ad + len(brr) <= 0x10000:
                    data += struct.pack("<HH", ad, len(brr)) + brr
        (work / f"{tag}.blob").write_bytes(data)
        blob = (work / f"{tag}.blob").as_posix()
    esa, edl = -1, 0
    if force is not None and samples:
        echo = piece_echo(*force)
        if echo is not None:
            edl = echo
            esa = (0xFF00 - edl * 0x800) >> 8
            restart = max(restart, 20)         # room for the echo change 15 frames before the start
    lua.write_text(CAPTURE_LUA.replace("@OUT@", log.as_posix()).replace("@RESTART@", str(restart if restart else -1)).replace("@BLOB@", blob)
                   .replace("@ESA@", str(esa)).replace("@EDL@", str(edl)), encoding="utf-8")
    cmd = [str(AGENT), str(rom), "--home", str(work / f"home_{tag}"), "--load-state", str(state), "--frames", str(frames), "--timeout", "900",
           "--lua-timeout", "30", "--lua", str(lua), "--lua-allow-io", "--dump-memory", f"SpcRam:0:65536={dump}"]
    if wav:
        cmd += ["--audio", str(wav)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    if '"ok":true' not in p.stdout:
        raise SystemExit(f"tn_music: emulator run failed: {p.stdout[-400:]} {p.stderr[-400:]}")
    return parse_log(log, dump)


def parse_log(log, dump):
    start, adjust, kons, kofs = None, 0, [], []
    for line in log.read_text(encoding="utf-8").splitlines():
        x = line.split()
        if not x:
            continue
        if x[0] == "POKE":
            start, adjust = int(x[1]), int(x[3])
        elif x[0] == "KON":
            kons.append({"cycle": int(x[1]), "frame": int(x[2]), "voice": int(x[3]), "pitch": int(x[4]), "srcn": int(x[5]), "voll": int(x[6]), "volr": int(x[7])})
        elif x[0] == "KOF":
            kofs.append((int(x[1]), int(x[3])))
    return {"start": start, "tempo_adjust": adjust, "kons": kons, "kofs": kofs, "aram": dump.read_bytes()}


def capture(state, frames, restart=0):
    """notes from the recording alone: per voice the key-ons with the note the pitch stands for, the time to the key-off and the sample"""
    rec = record(state, frames, Path(state).stem + "_cap", restart)
    a = rec["aram"]
    table = [w16(a, 0x0E33 + 2 * i) for i in range(0x60)]
    tuning = {}
    for i in range(0x2A):                              # instrument of a SRCN: the first entry that names it
        e = a[0x1000 + 6 * i:0x1006 + 6 * i]
        if not e[0] & 0x80 and e[0] not in tuning and (e[4] or e[5]):
            tuning[e[0]] = (i, e[4] << 8 | e[5])
    t0 = rec["start"] if rec["start"] is not None else (rec["kons"][0]["cycle"] if rec["kons"] else 0)
    voices = {}
    for k in rec["kons"]:
        if rec["start"] is not None and k["cycle"] < rec["start"]:
            continue
        ins, tune = tuning.get(k["srcn"], (None, 0x100))
        n, cents = note_of(table, k["pitch"] * 256 / tune)
        off = next((c for c, mask in rec["kofs"] if c > k["cycle"] and mask >> k["voice"] & 1), None)
        nxt = next((x["cycle"] for x in rec["kons"] if x["voice"] == k["voice"] and x["cycle"] > k["cycle"]), None)
        end = min(x for x in (off, nxt, k["cycle"] + int(SPC_HZ * 10)) if x is not None)
        voices.setdefault(k["voice"], []).append({"ms": round((k["cycle"] - t0) * 1000 / SPC_HZ, 1), "length_ms": round((end - k["cycle"]) * 1000 / SPC_HZ, 1),
                                                  "midi": n + NOTE_BASE, "name": note_name(n + NOTE_BASE), "cents": round(cents, 1), "dsp_pitch": k["pitch"],
                                                  "srcn": k["srcn"], "instrument": ins, "voll": k["voll"], "volr": k["volr"]})
    return {"state": str(state), "frames": frames, "restarted": bool(restart), "voices": [{"voice": v, "events": e} for v, e in sorted(voices.items())]}, rec


def songs_have_table(tn):
    return "table_at" in scan(tn)[0]


def identify(tn, aram):
    """which piece of the ROM is in this sound RAM: same sequence address and the same bytes there"""
    ptr = w16(aram, 0x10FC)
    for song in scan(tn):
        if song["sequence"] != ptr:
            continue
        off, ln, _ = next(b for b in song["blocks"] if b[2] == ptr)
        if aram[ptr:ptr + ln] == tn[off + 4:off + 4 + ln]:
            return song
    return None


def verify(tn, state, frames, restart=3, time_tolerance_ms=24.0, force=None, reuse=False):
    """force: a piece of scan() that the state does not play (its chain is written into the sound RAM by Lua)"""
    if force is not None:
        restart = 6
    rec = record(state, frames, Path(state).stem + (f"_p{force['index']:02d}" if force else ""), restart, force=(tn, force) if force else None, reuse=reuse)
    song = force or identify(tn, rec["aram"])
    if song is None:
        raise SystemExit("tn_music: the sequence in the sound RAM is none of the ROM's pieces")
    s = Song(tn, song)
    horizon = (frames - restart - 6) * 1000 / 60.0988
    pl = Player(s).run_ms(horizon + 200)              # the start of a piece sets the tempo offset $0D to 0 ($0585)
    pred = [e for evs in pl.events for e in evs if e["ms"] < horizon - 800]    # the start command itself takes 260 to 580 ms
    kons = [dict(k, ms=(k["cycle"] - rec["start"]) * 1000 / SPC_HZ, used=False) for k in rec["kons"] if k["cycle"] >= rec["start"]]
    # one common offset: the start command first clears the sound RAM above the piece's samples ($0D99: a quarter of a second, more
    # than half a second for the pieces that lie low in the sound RAM), then waits two ticks. The distance between a prediction and a
    # recorded key-on of the same voice and pitch that occurs most often (window of 16 ms).
    offs = sorted(k["ms"] - p["ms"] for p in pred for k in kons if k["voice"] == p["voice"] and k["pitch"] == p["dsp_pitch"] and 0 <= k["ms"] - p["ms"] < 1500)
    best, j = (0, 0, 0), 0
    for i in range(len(offs)):
        while offs[i] - offs[j] > 16:
            j += 1
        if i - j + 1 > best[0]:
            best = (i - j + 1, j, i)
    offset = offs[(best[1] + best[2]) // 2] if offs else 0.0
    res = {"song": song["index"], "rom": song["rom"], "state": str(state), "frames": frames, "compared_ms": round(horizon), "offset_ms": round(offset, 1),
           "forced": force is not None, "ended": not pl.playing,
           "predicted": len(pred), "matched": 0, "exact_pitch": 0, "same_note": 0, "per_voice": {}, "missing": []}
    errs = []
    table = s.pitch
    for p in sorted(pred, key=lambda e: e["ms"]):
        best = None
        for k in kons:
            if k["used"] or k["voice"] != p["voice"]:
                continue
            d = k["ms"] - p["ms"] - offset
            if abs(d) > time_tolerance_ms:
                continue
            exact = k["pitch"] == p["dsp_pitch"]
            if best is None or (not exact, abs(d)) < best[0]:
                best = ((not exact, abs(d)), k, d, exact)
        v = res["per_voice"].setdefault(p["voice"], {"predicted": 0, "matched": 0, "exact_pitch": 0})
        v["predicted"] += 1
        if best:
            _, k, d, exact = best
            k["used"] = True
            res["matched"] += 1
            v["matched"] += 1
            res["exact_pitch"] += exact
            v["exact_pitch"] += exact
            tune = s.instrument(p["instrument"])["tuning"] or 0x100
            res["same_note"] += note_of(table, k["pitch"] * 256 / tune)[0] == (p["slide_from"] if p["slide_from"] is not None else p["note"])
            errs.append(d)
        else:
            res["missing"].append({"voice": p["voice"], "ms": p["ms"], "note": p["note"], "pitch": p["dsp_pitch"]})
    extra = [k for k in kons if not k["used"] and k["ms"] - offset < horizon - 840]
    res["recorded"] = len([k for k in kons if k["ms"] - offset < horizon - 840])
    res["unexplained"] = [{"ms": round(k["ms"] - offset, 1), "voice": k["voice"], "pitch": k["pitch"], "srcn": k["srcn"]} for k in extra]
    res["time_error_ms"] = {"mean": round(sum(errs) / len(errs), 2), "max_abs": round(max(abs(x) for x in errs), 2)} if errs else None
    res["match_rate"] = round(res["matched"] / len(pred), 4) if pred else None
    return res, s, pl


def verify_all(tn, state, frames, out, reuse=False):
    """every piece of the ROM from one state, one emulator at a time"""
    rows, tot = [], [0, 0, 0, 0]
    for song in scan(tn):
        try:
            res, _, _ = verify(tn, state, frames, force=song, reuse=reuse)
        except SystemExit as e:
            print(f"piece {song['index']:2d}: {e}")
            continue
        rows.append(res)
        tot = [tot[0] + res["predicted"], tot[1] + res["matched"], tot[2] + res["exact_pitch"], tot[3] + len(res["unexplained"])]
        print(f"piece {song['index']:2d} {res['compared_ms'] / 1000:5.1f} s: {res['matched']:5d}/{res['predicted']:5d} = {100 * (res['match_rate'] or 0):6.2f} %  "
              f"exact pitch {res['exact_pitch']:5d}  unexplained {len(res['unexplained']):3d}  time error {res['time_error_ms']}", flush=True)
        Path(out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"total: {tot[1]}/{tot[0]} predicted key-ons matched ({100 * tot[1] / max(1, tot[0]):.2f} %), {tot[2]} with the exact pitch, {tot[3]} recorded key-ons not predicted")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("list", "decode", "capture", "verify-all"))
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--out", default=str(OUT / "tn_decoded"))
    ap.add_argument("--verify", metavar="STATE")
    ap.add_argument("--frames", type=int, default=3600)
    ap.add_argument("--no-restart", action="store_true", help="capture: record the piece where the state is, without starting it again")
    ap.add_argument("--reuse", action="store_true", help="verify-all: compare again with the logs of an earlier run, without the emulator")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if OUT.resolve() not in [out, *out.parents]:
        raise SystemExit("tn_music: output only below the build folder (extracted Terranigma data must not reach the repository)")
    tn = TN.read_bytes()
    if a.cmd == "list":
        for s in scan(tn):
            seq = next(ln for _, ln, ad in s["blocks"] if ad == s["sequence"])
            print(f"piece {s['index']:2d}: ROM ${s['rom']:06X} sequence ${s['sequence']:04X} {seq:5d} bytes, table entry {s.get('table_index')} "
                  f"(byte {s.get('table_byte')}), samples {s['samples']}")
        if songs_have_table(tn):
            print(f"table of the chains at file offset ${scan(tn)[0]['table_at']:06X}; its index is probably the game's music number (not traced)")
    elif a.cmd == "verify-all":
        out.mkdir(parents=True, exist_ok=True)
        verify_all(tn, a.verify, a.frames, out / "tn_verify_all.json", a.reuse)
    elif a.cmd == "decode" and a.arg == "all":
        bad = 0
        for song in scan(tn):
            s, pl = decode(tn, song)
            data, _ = write_all(s, pl, out)
            bad += bool(data["unknown"])
            print(f"piece {song['index']:2d}: {sum(len(v['events']) for v in data['voices']):5d} notes, voices {[v['voice'] for v in data['voices']]}, "
                  f"loop {data['loop']}, unknown bytes {len(data['unknown'])}")
        print(f"{bad} pieces with unknown bytes")
    elif a.cmd == "capture":
        data, _ = capture(a.arg, a.frames, 0 if a.no_restart else 3)
        out.mkdir(parents=True, exist_ok=True)
        p = out / f"tn_capture_{Path(a.arg).stem}.json"
        p.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"{sum(len(v['events']) for v in data['voices'])} key-ons on voices {[v['voice'] for v in data['voices']]}; written {p}")
    elif a.verify:
        res, s, pl = verify(tn, a.verify, a.frames)
        s2, pl2 = decode(tn, s.info)
        _, stem = write_all(s2, pl2, out)
        Path(str(stem) + "_verify.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        short = dict(res, missing=res["missing"][:10], unexplained=res["unexplained"][:10])
        print(json.dumps(short, indent=1))
        print(f"piece {res['song']}: {res['matched']}/{res['predicted']} predicted key-ons found on their voice ({100 * (res['match_rate'] or 0):.1f} %), "
              f"{res['exact_pitch']} with the exact DSP pitch, {res['same_note']} with the same note; {len(res['unexplained'])} of {res['recorded']} recorded key-ons not predicted")
        print(f"written: {stem}.json .txt .mid _verify.json")
    else:
        songs = scan(tn)
        s, pl = decode(tn, songs[int(a.arg)])
        data, stem = write_all(s, pl, out)
        print(f"piece {a.arg}: {sum(len(v['events']) for v in data['voices'])} notes in one pass on voices {[v['voice'] for v in data['voices']]}, "
              f"loop {data['loop']}; written {stem}.json .txt .mid")
        if data["unknown"]:
            print("unknown bytes:", data["unknown"][:10])
    return 0


if __name__ == "__main__":
    sys.exit(main())
