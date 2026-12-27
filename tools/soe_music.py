"""Secret of Evermore's music, decoded straight from the ROM.

The driver (SPC700, image at $81:80DC, in sound RAM $0700-$1EDF) plays a piece as up to 20 tracks; every note takes a
DSP voice through the same allocator the sound effects use. All addresses and rules below were read from the driver's
code and checked against DSP recordings.

Where a piece lives
  music id m (0..69) -> upload list m + 1 (table behind the list pointers at $81:9903) -> sound RAM image = driver +
  list 0 + list m + 1
  song table: word at sound RAM $1EFA (= $2EB8), entry m -> header: track count n, n words = absolute sound RAM
  address of each track
  started by the 65816 with command 6 (Y = music id) through $8C:81FD, see $8C:828F

Track bytes (one sequencer tick = 20 ms while the tempo byte is 0, else tempo/256 ticks per 20 ms)
  00-7F        note relative to the last one: pitch += (b >> 3) - 8, length (b & 7) + 1 ticks
  80-BF ll     note b - $60 ($20-$5F), length ll (0 = 256)
  C0-DF        rest with key release, length b - $BF (1-32)
  E0 lo hi     detune in DSP pitch units (added after the conversion)
  E1/E2/E3/E4  time scale (x/32) of the volume / pan / sample / pitch envelope of the program (0 = as stored)
  E5 a b c     voice allocation: mode a, first voice b, allowed voice mask c;  E6 default (mode 8: voice = track
  index)
  E7           reset the track's parameters
  E9 xx        mask of the voices sound effects may take (global; $FF at every track start)
  EA           key release;  EB slide script;  EC key release + slide script
  ED xx        track volume (0-255);  F2 xx velocity (0-127);  F1 lo hi velocity *= hi.lo (clamped to 127)
  EF nn ll     note nn (any), length ll
  F0           end of the track
  F3 xx        priority (voice stealing, order of the tracks)
  F4           tie: the next note only changes the pitch;  FC legato: the next note keeps the voice and is not keyed
  on
  F5 xx        program (instrument); inside a call the call's program list replaces it
  F6 ...       call / loop: target (2), end address (2), count (1, 0 = forever), transpose (2, 1/20 semitone),
  velocity scale (2, 8.8), k (1), k programs; runs target..end `count` times, then goes on behind the record
  F7 lo hi     meant as a pitch offset in 1/20 semitones, but without effect on a keyed note (the driver drops the
  sum, $19B7)
  F8 FD FE FF  wait 32 / 64 / 128 / 256 ticks (a sounding note goes on)
  F9           restart the track (how a piece loops); resets the parameters, not the program
  FA xx        tempo (global)
  FB xx        pan offset (signed, pan runs 0-100)
  slide script (after EB / EC): byte hl: h != 0 -> pitch += h - 8 (1/20 semitones), then wait l ticks (0 = next byte
  at once); 00 end, 01 ll wait ll, 02 key release, 03-0F dd pitch += dd (signed)
  E8, EE       not used by any piece (E8 has no handler)

Usage
  python tools/soe_music.py list             every piece: group, tracks, sequence bytes, free sound RAM
  python tools/soe_music.py decode MUSIC     JSON, text listing and MIDI file
  python tools/soe_music.py space            numbers for the space calculation
MUSIC is the music id (hex with 0x or $, or decimal). The commands with --verify compare with an emulator recording
and need developer tools that are not in this repository. Nothing here contains ROM data; everything is read from the
user's ROM.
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
SOE = REPO / "roms" / "soe_u.sfc"
DRIVER_BLOCK = 0x8180DC      # word length, word sound RAM address, data: uploaded at boot ($8C:801F)
LIST_COUNT, MUSIC_COUNT = 0x819900, 0x819901
PTR_BLOCK = 0x1EE0           # sound RAM: 16 words (base list). +2 programs, +4 volume env., +6 pitch env., +8 pan env.,
#                              +10 sample env., +12 echo sets, +14 effects, +26 songs, +28 ticks to run at the start of a piece
PITCH_LO, PITCH_HI = 0x14E5, 0x15D5   # 240 entries each: one octave in 1/20 semitones, $2000-$3FD1
ECHO_START = 0xD400
TICK_MS = 20.0               # timer 1 target $A0 * 125 us (measured: 40 959.7 SPC cycles of 2.048 MHz per tick)
SPC_HZ = 2048000.0           # Mesen's spc.cycle
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
MAX_TRACKS = 20


def w16(m, a):
    return m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def s8(v):
    v &= 0xFF
    return v - 0x100 if v & 0x80 else v


def note_name(n):
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


def rom_offsets(off, ln):
    """the file offsets of a record's bytes as SoE's loader reads them ($8C:819E: INY / BNE / INC $9E / LDY #$8000): behind the last
    byte of a 64 KiB bank it goes on at offset $8000 of the next bank"""
    if (off & 0xFFFF) + ln <= 0x10000:
        return range(off, off + ln)
    out = []
    for _ in range(ln):
        out.append(off)
        off += 1
        if not off & 0xFFFF:
            off |= 0x8000
    return out


def rom_bytes(soe, off, ln):
    r = rom_offsets(off, ln)
    return soe[off:off + ln] if isinstance(r, range) else bytes(soe[o] for o in r)


def group_of(soe, music):
    n = soe[tn_sfx.f(LIST_COUNT)]
    return soe[tn_sfx.f(tn_sfx.PTR_TABLE) + 3 * (n + 1) + music]


def music_ids(soe):
    return range(soe[tn_sfx.f(MUSIC_COUNT)])


class Image:
    """the sound RAM as the game builds it for one piece, with the ROM offset every byte came from"""

    def __init__(self, soe, music):
        self.soe, self.music, self.group = soe, music, group_of(soe, music)
        self.aram = bytearray(0x10000)
        self.origin = [-1] * 0x10000
        o = tn_sfx.f(DRIVER_BLOCK)
        ln, dst = struct.unpack_from("<HH", soe, o)
        self._place(dst, o + 4, ln)
        self.base = tn_sfx.group_list(soe, 0)
        self.records = tn_sfx.group_list(soe, self.group)
        for ln, src, dst in self.base + self.records:
            if dst >= 0x100:  # list $3A has one record aimed at the I/O page
                self._place(dst, tn_sfx.f(src), ln)
        a = self.aram
        self.song_table = w16(a, PTR_BLOCK + 26)
        self.header = w16(a, self.song_table + 2 * music)
        self.tracks = [w16(a, self.header + 1 + 2 * i) for i in range(a[self.header])] if self.header else []
        self.pitch = [a[PITCH_LO + i] | a[PITCH_HI + i] << 8 for i in range(240)]

    def _place(self, dst, off, ln):
        ln = min(ln, 0x10000 - dst)
        self.aram[dst:dst + ln] = rom_bytes(self.soe, off, ln)
        self.origin[dst:dst + ln] = rom_offsets(off, ln)

    # --- instruments -------------------------------------------------------------------------------------------------
    def program(self, p):
        """the 6 bytes of a program and what they select at the start of a note"""
        a = self.aram
        ptr = w16(a, w16(a, PTR_BLOCK + 2) + 2 * p)
        b = a[ptr:ptr + 6]
        flags = b[0]
        info = {"program": p, "at": ptr, "bytes": b.hex(), "flags": flags, "echo": bool(flags & 0x10), "noise": bool(flags & 0x20),
                "raw_pitch": bool(flags & 0x40)}
        env = lambda block, idx: w16(a, w16(a, PTR_BLOCK + block) + 2 * idx)
        if flags & 0x01:
            info["volume_env"] = b[1]
        else:
            info["volume"] = b[1]
        if flags & 0x02:
            e = env(10, b[2])
            info["sample_env"] = b[2]
            info["sample"] = a[e + 8]
        else:
            info["sample"] = b[2]
        if flags & 0x04:
            e = env(6, b[3])
            info["pitch_env"] = b[3]
            info["pitch_env_first"] = w16(a, e + 8) - 1200
            n = a[e + 5]
            pts = [w16(a, e + 8 + 2 * i) - 1200 for i in range(min(n, 128))]
            info["pitch_env_range"] = [min(pts), max(pts)] if pts else [0, 0]
        if flags & 0x08:
            info["pan_env"] = b[4]
        else:
            info["pan"] = b[4]
        if flags & 0x10:
            info["echo_set"] = b[5]
        s = self.sample(info["sample"])
        info.update({"sample_start": s["start"], "sample_loop": s["loop"], "tuning": s["tuning"], "sample_flags": s["flags"]})
        return info

    def sample(self, n):
        a = self.aram
        e = 0x1F00 + 4 * n
        start, loop = w16(a, e), w16(a, e + 2)
        return {"start": start, "loop": loop, "tuning": s16(w16(a, start - 3)) if start >= 3 else 0, "flags": a[start - 1] if start else 0}

    def dsp_pitch(self, units):
        """the driver's $1491: 1/20 semitones -> DSP pitch"""
        p = (units + 1440) & 0xFFFF
        if p < 0x0A50:
            return self.pitch[p % 240] >> (10 - p // 240)
        if p >= 0x8000:
            return self.pitch[((p + 0xDF20) & 0xFFFF) % 240] >> 10
        return self.pitch[p % 240]

    def note_pitch(self, units, prog, detune=0):
        """DSP pitch register at the key-on of a note with sequencer pitch `units` on program `prog`"""
        total = units + prog["tuning"] + prog.get("pitch_env_first", 0)
        if prog["raw_pitch"]:
            return (total + detune) & 0xFFFF
        return (self.dsp_pitch(total) + detune) & 0x3FFF

    def echo_sets(self):
        a = self.aram
        tbl = w16(a, PTR_BLOCK + 12)
        p = w16(a, tbl)
        b = a[p:p + 12]
        return {"EDL": b[0], "EVOLL": b[1], "EVOLR": b[2], "EFB": b[3], "FIR": b[4:12].hex(), "at": p}


class Track:
    def __init__(self, index, start):
        self.index, self.start = index, start
        self.ptr, self.state, self.dur = start, 4, 0
        self.loops = []
        self.program = 0
        self.restarts = 0
        self.ended = False
        self.voice = None
        self.reset()

    def reset(self):                       # $1D1F
        self.mode, self.first, self.mask = 8, self.index, 0
        self.note = 0
        self.slide = self.loop_tr = self.offset = self.detune = 0
        self.env_scale = [0, 0, 0, 0]
        self.pan = 0
        self.voice = None
        self.volume, self.priority, self.velocity = 0xFF, 0x40, 0x7F

    def units(self, tied=False):
        """the pitch the sequencer hands to the voice. The F7 offset is added at $19B7 into a sum whose low byte is dropped again:
        a keyed note does not get it at all (measured), a tied or sliding note only gets its effect on the high byte ($19C5)."""
        base = (self.note * 20 - 900 + self.slide + self.loop_tr) & 0xFFFF
        if tied:
            return s16((base & 0xFF) | ((base + self.offset) & 0xFF00))
        return s16(base)


class Sequencer:
    """the driver's $1705 with everything that decides when which note starts; time base is the 20 ms timer tick"""

    def __init__(self, img, tempo=0, pitch_offset=0):
        self.img, self.a = img, img.aram
        self.pitch_offset = pitch_offset   # $5D, set by the 65816 with command $2C
        self.tracks = [Track(i, p) for i, p in enumerate(img.tracks)]
        self.tempo, self.tempo_set, self.acc = tempo, False, 0xFF
        self.sfx_mask = 0xFF
        self.tie = self.legato = False
        self.resort = True
        self.order = list(range(len(self.tracks)))
        self.timer = self.ticks = 0
        self.owner = [None] * 8            # $D1: which track took the voice last
        self.vprio = [0] * 8
        self.events = [[] for _ in self.tracks]
        self.open = [None] * len(self.tracks)
        self.tempo_events = []
        self.reads = [set() for _ in self.tracks]
        self.unknown = []
        self.steps = 0

    # --- time ----------------------------------------------------------------------------------------------------------
    def timer_tick(self):
        fire = self.tempo == 0
        if not fire:
            self.acc += self.tempo
            if self.acc > 0xFF:
                self.acc &= 0xFF
                fire = True
        if fire:
            self.tick()
        self.timer += 1

    def run(self, timer_ticks):
        for _ in range(timer_ticks):
            self.timer_tick()
        return self

    def tick(self):
        self.ticks += 1
        if self.resort:
            self.resort = False
            self.order = sorted(range(len(self.tracks)), key=lambda i: (-self.tracks[i].priority, i))
        if not any(t.state for t in self.tracks):
            return
        for i in list(self.order):
            t = self.tracks[i]
            if t.state == 2:
                t.dur = (t.dur - 1) & 0xFF
                if not t.dur:
                    t.state = 4
                    self.commands(t)
            elif t.state == 4:
                self.commands(t)
            elif t.state == 8:
                t.dur = (t.dur - 1) & 0xFF
                if not t.dur:
                    t.state = 6
                    self.slide_script(t)
            elif t.state == 6:
                self.slide_script(t)

    # --- bytes ---------------------------------------------------------------------------------------------------------
    def read(self, t):
        b = self.a[t.ptr]
        self.reads[t.index].add(t.ptr)
        t.ptr = (t.ptr + 1) & 0xFFFF
        return b

    def commands(self, t):
        a = self.a
        while True:
            self.steps += 1
            if self.steps > 4000000:
                raise RuntimeError("sequencer does not come to rest")
            if t.loops:
                lp = t.loops[-1]
                rec = lp["rec"]
                if w16(a, rec + 2) == t.ptr:          # $1B6E
                    lp["iter"] = (lp["iter"] + 1) & 0xFF
                    count = a[rec + 4]
                    if count and count == lp["iter"]:
                        t.loop_tr = (t.loop_tr - w16(a, rec + 5)) & 0xFFFF
                        t.velocity = lp["velocity"]
                        t.ptr = (rec + 10 + a[rec + 9]) & 0xFFFF
                        t.loops.pop()
                        continue
                    t.ptr = w16(a, rec)
            b = self.read(t)
            if b >= 0xE0:
                r = self.command(t, b)
                if r == "wait":
                    return
                if r == "slide":
                    return self.slide_script(t)
                continue
            if b >= 0xC0:
                self.release(t)
                t.dur, t.state = b - 0xBF, 2
                return
            if b >= 0x80:
                note = b - 0x60
                dur = self.read(t)
            else:
                note = ((b >> 3) - 8 + t.note) & 0xFF
                dur = (b & 7) + 1
            return self.note(t, note, dur)

    def command(self, t, b):
        a, rd = self.a, lambda: self.read(t)
        if b == 0xE0:
            lo = rd()
            t.detune = s16(lo | rd() << 8)
        elif b in (0xE1, 0xE2, 0xE3, 0xE4):
            t.env_scale[b - 0xE1] = rd()
        elif b == 0xE5:
            t.mode, t.first, t.mask = rd(), rd(), rd()
        elif b == 0xE6:
            t.mode, t.first = 8, t.index
        elif b == 0xE7:
            t.reset()
        elif b == 0xE9:
            self.sfx_mask = rd()
        elif b == 0xEA:
            self.release(t)
        elif b in (0xEB, 0xEC):
            if b == 0xEC:
                self.release(t)
            t.slide = 0
            t.state = 6
            return "slide"
        elif b == 0xED:
            t.volume = rd()
        elif b == 0xEF:
            note = rd()
            self.note(t, note, rd())
            return "wait"
        elif b == 0xF0:
            self.release(t)
            t.state, t.ended = 0, True
            return "wait"
        elif b == 0xF1:
            lo = rd()
            hi = rd()
            t.velocity = self.scale(t.velocity, lo, hi)
        elif b == 0xF2:
            t.velocity = rd()
        elif b == 0xF3:
            t.priority = rd()
            self.resort = True
        elif b == 0xF4:
            self.tie = True
        elif b == 0xF5:
            t.program = rd()
            if t.loops:                               # the call's program list
                lp = t.loops[-1]
                rec = lp["rec"]
                k = lp["program"]
                if k >= a[rec + 9]:
                    k = 0
                k += 1
                lp["program"] = k
                if a[(rec + 9 + k) & 0xFFFF] != 0xFF:
                    t.program = a[(rec + 9 + k) & 0xFFFF]
        elif b == 0xF6:
            if len(t.loops) >= 5:
                self.unknown.append((t.index, t.ptr - 1, "call deeper than 5"))
            rec = t.ptr
            for i in range(10 + a[(rec + 9) & 0xFFFF]):
                self.reads[t.index].add((rec + i) & 0xFFFF)
            t.loop_tr = (t.loop_tr + w16(a, rec + 5)) & 0xFFFF
            t.loops.append({"rec": rec, "iter": 0, "program": 0, "velocity": t.velocity})
            t.velocity = self.scale(t.velocity, a[rec + 7], a[rec + 8])
            t.ptr = w16(a, rec)
        elif b == 0xF7:
            lo = rd()
            t.offset = lo | rd() << 8
        elif b in (0xF8, 0xFD, 0xFE, 0xFF):
            t.dur, t.state = {0xF8: 0x20, 0xFD: 0x40, 0xFE: 0x80, 0xFF: 0}[b], 2
            return "wait"
        elif b == 0xF9:                               # $1D00
            self.close(t, "restart")
            t.restarts += 1
            if t.restarts == 1:
                t.period = self.timer
            t.ptr, t.loops, t.state = t.start, [], 4
            self.acc, self.sfx_mask = 0xFF, 0xFF
            t.reset()
            self.tie = self.legato = False
            self.resort = True
        elif b == 0xFA:
            self.tempo, self.tempo_set = rd(), True
            self.tempo_events.append((self.timer, self.tempo, t.index))
        elif b == 0xFB:
            t.pan = s8(rd())
        elif b == 0xFC:
            self.legato = True
        elif b == 0xE8:
            # our own command (src/courses_spc.asm; SoE's table entry of $E8 is empty and no piece of SoE has the
            # byte): E8 00 d s t vibrato, E8 01 w n lo hi / E8 02 a w n lo hi a ramp of the next keyed note. Neither
            # moves the sequencer: no note, no time.
            sub = rd()
            if sub > 2:
                self.unknown.append((t.index, t.ptr - 2, f"command E8 {sub:02X}"))
                t.state, t.ended = 0, True
                return "wait"
            for _ in range(3 + sub):
                rd()
        else:                                         # EE
            self.unknown.append((t.index, t.ptr - 1, f"command {b:02X}"))
            t.state, t.ended = 0, True
            return "wait"
        return None

    @staticmethod
    def scale(v, lo, hi):                  # $1A8D
        r = v * hi + ((v * lo + 0x80) >> 8)
        return 0x7F if r > 0x7F else r

    def slide_script(self, t):             # $17F7
        while True:
            b = self.read(t)
            lo, hi = b & 15, b >> 4
            if hi:
                t.slide = (t.slide + hi - 8) & 0xFFFF
                self.start(t, 0)
                if not lo:
                    continue
                t.dur, t.state = lo, 8
                return
            if b == 0:
                t.state = 4
                return self.commands(t)
            if b == 1:
                t.dur, t.state = self.read(t), 8
                return
            if b == 2:
                self.release(t)
                continue
            old = t.dur
            t.slide = (t.slide + s8(self.read(t))) & 0xFFFF
            self.start(t, 0)
            if old:
                t.dur, t.state = old, 8
                return

    # --- notes ---------------------------------------------------------------------------------------------------------
    def owns(self, t):
        return t.voice is not None and self.owner[t.voice] == t.index

    def release(self, t):                  # $17BF
        if self.owns(t):
            self.vprio[t.voice] >>= 1
            self.close(t, "release")

    def close(self, t, why):
        ev = self.open[t.index]
        if ev is not None and "gate" not in ev:
            ev["gate"] = self.timer - ev["t"]
            ev["end"] = why

    def note(self, t, note, dur):          # $18D4
        t.slide, t.note = 0, note
        tie, self.tie = self.tie, False
        t.dur, t.state = dur, 2
        self.start(t, 0 if tie else 1)

    def allocate(self, t):                 # $0E3A, without the state the driver keeps per voice (when a voice falls silent)
        m = t.mode
        if m & 0x10:
            return None
        if m & 0x08:
            return t.first if t.first < 8 else None
        v = t.first & 7
        for _ in range(8):
            if t.mask >> v & 1 and (self.owner[v] is None or (not m & 1 and t.priority >= self.vprio[v])):
                return v
            v = (v + 1) & 7 if m & 4 else (v - 1) & 7
        return None

    def start(self, t, keyed):             # $18F7
        if keyed:
            self.release(t)
        if (not keyed or self.legato) and self.owns(t):
            voice = t.voice
            if not keyed:                              # tie or slide: only the pitch moves
                ev = self.open[t.index]
                if ev is not None:
                    ev.setdefault("bends", []).append({"dt": self.timer - ev["t"], "note": t.note, "units": s16(t.units(True) + self.pitch_offset)})
                self.legato = False
                return
            kind = "legato"
        else:
            self.legato = False
            voice = self.allocate(t)
            kind = "note"
            if voice is None:
                kind = "no_voice"
        self.legato = False
        self.close(t, "next")
        if voice is not None:
            t.voice = voice
            self.owner[voice] = t.index
            self.vprio[voice] = t.priority
        units = s16(t.units() + self.pitch_offset)
        ev = {"t": self.timer, "tick": self.ticks, "kind": kind, "note": t.note, "units": units, "length": t.dur or 256,
              "program": t.program, "velocity": t.velocity, "volume": t.volume, "level": (t.velocity * t.volume) >> 8,
              "pan_offset": t.pan, "detune": t.detune, "voice": voice, "fixed_voice": bool(t.mode & 8), "priority": t.priority,
              "at": (t.ptr - 1) & 0xFFFF}
        self.events[t.index].append(ev)
        self.open[t.index] = ev


# --- static view of the bytes (listing, sizes) ------------------------------------------------------------------------
PARAMS = {0xE0: 2, 0xE1: 1, 0xE2: 1, 0xE3: 1, 0xE4: 1, 0xE5: 3, 0xE6: 0, 0xE7: 0, 0xE9: 1, 0xEA: 0, 0xEB: 0, 0xEC: 0, 0xED: 1, 0xEF: 2, 0xF0: 0,
          0xF1: 2, 0xF2: 1, 0xF3: 1, 0xF4: 0, 0xF5: 1, 0xF7: 2, 0xF8: 0, 0xF9: 0, 0xFA: 1, 0xFB: 1, 0xFC: 0, 0xFD: 0, 0xFE: 0, 0xFF: 0}
NAMES = {0xE0: "detune", 0xE1: "vol_env_scale", 0xE2: "pan_env_scale", 0xE3: "sample_env_scale", 0xE4: "pitch_env_scale", 0xE5: "voices",
         0xE6: "voices_default", 0xE7: "reset", 0xE9: "sfx_mask", 0xEA: "release", 0xEB: "slide", 0xEC: "release_slide", 0xED: "volume",
         0xEF: "note", 0xF0: "end", 0xF1: "velocity_scale", 0xF2: "velocity", 0xF3: "priority", 0xF4: "tie", 0xF5: "program", 0xF6: "call",
         0xF7: "pitch_offset", 0xF8: "wait 32", 0xF9: "restart", 0xFA: "tempo", 0xFB: "pan_offset", 0xFC: "legato", 0xFD: "wait 64",
         0xFE: "wait 128", 0xFF: "wait 256"}


def disassemble(a, start, end=None):
    """[(address, bytes, text)] of one run of track bytes from `start` to F9 / F0 (or to `end`); the calls it makes"""
    out, calls, p, slide = [], [], start, False
    while (end is None or p < end) and p < 0xFFF0:
        b = a[p]
        if slide:
            if b >> 4:
                out.append((p, a[p:p + 1], f"  slide {(b >> 4) - 8:+d}" + (f", wait {b & 15}" if b & 15 else "")))
                p += 1
            elif b == 0:
                out.append((p, a[p:p + 1], "  slide end"))
                p, slide = p + 1, False
            elif b == 1:
                out.append((p, a[p:p + 2], f"  slide wait {a[p + 1]}"))
                p += 2
            elif b == 2:
                out.append((p, a[p:p + 1], "  slide release"))
                p += 1
            else:
                out.append((p, a[p:p + 2], f"  slide {s8(a[p + 1]):+d}"))
                p += 2
            continue
        if b < 0x80:
            out.append((p, a[p:p + 1], f"note {(b >> 3) - 8:+d} length {(b & 7) + 1}"))
            p += 1
        elif b < 0xC0:
            out.append((p, a[p:p + 2], f"note {note_name(b - 0x60)} ({b - 0x60}) length {a[p + 1] or 256}"))
            p += 2
        elif b < 0xE0:
            out.append((p, a[p:p + 1], f"rest {b - 0xBF}"))
            p += 1
        elif b == 0xF6:
            k = a[p + 10]
            rec = a[p + 1:p + 11 + k]
            target, stop = w16(rec, 0), w16(rec, 2)
            calls.append((target, stop))
            out.append((p, a[p:p + 11 + k], f"call ${target:04X}-${stop:04X} x{rec[4] or 'forever'} transpose {s16(w16(rec, 5)) / 20:+g} "
                        f"velocity x{rec[8] + rec[7] / 256:.3f} programs {list(rec[10:10 + k])}"))
            p += 11 + k
            if not rec[4] and end is None:            # a call that never returns: nothing behind it is played
                break
        elif b == 0xE8 and a[p + 1] <= 2:  # our own command (src/courses_spc.asm)
            n = 4 + a[p + 1]
            arg = a[p + 2:p + 1 + n]
            if a[p + 1] == 0:
                text = f"courses: vibrato delay {arg[0]} step {arg[1]} depth {arg[2]}"
            else:
                st = s16(w16(arg, len(arg) - 2))
                text = f"courses: ramp from {arg[0] if a[p + 1] == 2 else 254} wait {arg[-4]} passes {arg[-3]} step {st / 256:+.3f}"
            out.append((p, a[p:p + 1 + n], text))
            p += 1 + n
        elif b in PARAMS:
            n = PARAMS[b]
            arg = a[p + 1:p + 1 + n]
            text = NAMES[b]
            if b == 0xF7:
                text = "pitch_offset (no effect on keyed notes)"
            if b == 0xEF:
                text = f"note {note_name(arg[0])} ({arg[0]}) length {arg[1] or 256}"
            elif b in (0xE0, 0xF7):
                text += f" {s16(w16(arg, 0)):+d}"
            elif b == 0xFB:
                text += f" {s8(arg[0]):+d}"
            elif n:
                text += " " + " ".join(f"{x}" for x in arg)
            out.append((p, a[p:p + 1 + n], text))
            p += 1 + n
            if b in (0xEB, 0xEC):
                slide = True
            if b in (0xF9, 0xF0) and end is None:
                break
        else:
            out.append((p, a[p:p + 1], f"?? {b:02X}"))
            break
    return out, calls, p


def regions(img):
    """every run of sequence bytes of the piece: {(start, end): lines}; the tracks first, then what they call"""
    a = img.aram
    done, work = {}, [(t, None) for t in img.tracks]
    while work:
        start, end = work.pop(0)
        if (start, end) in done:
            continue
        lines, calls, stop = disassemble(a, start, end)
        done[(start, end)] = (lines, stop)
        work += calls
    return done


def sequence_bytes(img):
    used = set(range(img.header, img.header + 1 + 2 * len(img.tracks)))
    for (start, _), (_, stop) in regions(img).items():
        used |= set(range(start, stop))
    return used


def free_below_echo(img):
    """as tools/tn_sfx.py build(): the gap between the highest byte base list and group list write and the echo buffer"""
    used = bytearray(0x10000)
    for ln, src, dst in img.base + img.records:
        if dst < ECHO_START:
            e = min(ECHO_START, dst + ln)
            used[dst:e] = b"\x01" * (e - dst)
    top = ECHO_START
    while top > 0 and not used[top - 1]:
        top -= 1
    return ECHO_START - top, top


# --- output -----------------------------------------------------------------------------------------------------------
def decode(soe, music, timer_ticks=None, limit=30000):
    """the piece as notes. Without timer_ticks: until every track has restarted or ended once (at most `limit` ticks)."""
    img = Image(soe, music)
    seq = Sequencer(img)
    if timer_ticks is None:
        while seq.timer < limit and not all(t.restarts or t.ended for t in seq.tracks):
            seq.timer_tick()
        for t in seq.tracks:
            seq.close(t, "cut")
    else:
        seq.run(timer_ticks)
    return img, seq


def describe(img, seq, one_pass=True):
    programs = {}
    tracks = []
    for t in seq.tracks:
        period = getattr(t, "period", None)
        evs = []
        for ev in seq.events[t.index]:
            if one_pass and period is not None and ev["t"] >= period:
                break
            p = programs.setdefault(ev["program"], img.program(ev["program"]))
            e = dict(ev)
            midi = (ev["units"] + 900) / 20
            n = int(math.floor(midi + 0.5))
            e.update({"ms": round(ev["t"] * TICK_MS, 1), "midi": n, "cents": round((midi - n) * 100, 1), "name": note_name(n),
                      "gate": ev.get("gate"), "sample": p["sample"], "dsp_pitch": img.note_pitch(ev["units"], p, ev["detune"]),
                      "pan": (p.get("pan", 50) + ev["pan_offset"]) if "pan" in p else None})
            evs.append(e)
        tracks.append({"track": t.index, "start": t.start, "period_ticks": period, "ended": t.ended, "bytes": len(seq.reads[t.index]),
                       "events": evs})
    return {"music": img.music, "group": img.group, "header": img.header, "tick_ms": TICK_MS,
            "tempo": {"initial": "inherited from the piece before (not reset by the driver)" if not any(e[0] == 0 for e in seq.tempo_events) else "set at tick 0",
                      "events": [{"t": e[0], "value": e[1], "track": e[2]} for e in seq.tempo_events]},
            "echo": img.echo_sets(), "programs": {str(k): v for k, v in sorted(programs.items())}, "tracks": tracks,
            "unknown": [{"track": u[0], "at": u[1], "what": u[2]} for u in seq.unknown]}


def listing(img, seq, data):
    out = [f"music ${img.music:02X} (upload list ${img.group:02X}): header ${img.header:04X}, {len(img.tracks)} tracks, "
           f"{len(sequence_bytes(img))} sequence bytes, tick {TICK_MS:g} ms", f"tempo: {data['tempo']}", f"echo set: {data['echo']}", ""]
    out.append("programs used:")
    for k, p in data["programs"].items():
        out.append(f"  {int(k):3d}: {p['bytes']}  sample {p['sample']:02X} at ${p['sample_start']:04X} tuning {p['tuning']:+d}/20 semitones"
                   f"{' echo' if p['echo'] else ''}{' noise' if p['noise'] else ''}"
                   f"{' pitch env %+d first, range %s' % (p['pitch_env_first'], p['pitch_env_range']) if 'pitch_env' in p else ''}"
                   f"{' volume env %d' % p['volume_env'] if 'volume_env' in p else ' volume %d' % p['volume']}"
                   f"{' pan env %d' % p['pan_env'] if 'pan_env' in p else ' pan %d' % p['pan']}")
    out.append("")
    out.append("track bytes:")
    for (start, end), (lines, stop) in sorted(regions(img).items()):
        who = [f"track {i}" for i, t in enumerate(img.tracks) if t == start] or ["called"]
        out.append(f"  ${start:04X}-${stop - 1:04X} ({stop - start} bytes, {', '.join(who)}, ROM ${img.origin[start]:06X})")
        for p, b, text in lines:
            out.append(f"    {p:04X}  {bytes(b).hex():<28s} {text}")
    out.append("")
    out.append("notes (one pass per track; t in 20 ms ticks):")
    for tr in data["tracks"]:
        out.append(f"  track {tr['track']} at ${tr['start']:04X}: period {tr['period_ticks']} ticks"
                   f"{' (%.1f s)' % (tr['period_ticks'] * TICK_MS / 1000) if tr['period_ticks'] else ''}, {len(tr['events'])} notes")
        for e in tr["events"]:
            bends = "".join(f" ~{b['dt']}:{(b['units'] + 900) / 20:g}" for b in e.get("bends", []))
            out.append(f"    t {e['t']:6d} {e['ms']:9.0f} ms  {e['name']:<4s} {e['midi']:3d}{e['cents']:+6.1f}c  len {e['length']:3d} gate {str(e['gate']):>5s}"
                       f"  prog {e['program']:3d} vel {e['velocity']:3d} vol {e['volume']:3d} pan {str(e['pan']):>4s} voice {e['voice']}"
                       f" {e['kind'] if e['kind'] != 'note' else ''}{bends}")
    if data["unknown"]:
        out.append(f"unknown: {data['unknown']}")
    return "\n".join(out) + "\n"


def vlq(n):
    b = [n & 0x7F]
    n >>= 7
    while n:
        b.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(b))


def midi_file(data):
    """format 1, 25 ticks per quarter at 120 bpm: one MIDI tick = one 20 ms timer tick"""
    chunks = [b"\x00\xff\x51\x03\x07\xa1\x20\x00\xff\x2f\x00"]
    for tr in data["tracks"]:
        ch = tr["track"] % 16
        msgs = []
        for e in tr["events"]:
            if e["kind"] == "no_voice":
                continue
            n = max(0, min(127, e["midi"]))
            msgs.append((e["t"], 0, bytes([0xC0 | ch, e["program"] & 0x7F])))
            msgs.append((e["t"], 1, bytes([0x90 | ch, n, max(1, min(127, e["level"]))])))
            msgs.append((e["t"] + max(1, e["gate"] or e["length"]), -1, bytes([0x80 | ch, n, 0])))
        msgs.sort(key=lambda m: (m[0], m[1]))
        body, last = bytearray(), 0
        for t, _, m in msgs:
            body += vlq(t - last) + m
            last = t
        body += b"\x00\xff\x2f\x00"
        chunks.append(bytes(body))
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), 25)
    for c in chunks:
        out += b"MTrk" + struct.pack(">I", len(c)) + c
    return out


def write_all(img, seq, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = describe(img, seq)
    stem = out_dir / f"soe_music_{img.music:02X}"
    stem.with_suffix(".json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    stem.with_suffix(".txt").write_text(listing(img, seq, data), encoding="utf-8")
    stem.with_suffix(".mid").write_bytes(midi_file(data))
    return data, stem


# --- verification against the DSP -------------------------------------------------------------------------------------
VERIFY_LUA = r"""
local S, M, D = emu.memType.spcRam, emu.memType.spcMemory, emu.memType.spcDspRegisters
local out = io.open("@OUT@", "w")
local buf, frame = {}, 0
local MUTE = @MUTE@
local FORCE = "@BLOB@"
local PV, lastp = @PITCHVOICE@, -1
local function cyc() return emu.getState()["spc.cycle"] end
local function enqueue(cmd, a, y)        -- as the driver's $0BEE files a command of the 65816
  local x = emu.read(0xEA, S)
  emu.write(0x1043 + x, cmd, S); emu.write(0x1053 + x, a, S); emu.write(0x1063 + x, y, S)
  emu.write(0xEA, (x + 1) & 15, S)
  emu.write(0xE9, emu.read(0xE9, S) + 1, S)
end
emu.addMemoryCallback(function() buf[#buf + 1] = string.format("START %d %d %d", cyc(), frame, emu.getState()["spc.a"]) end,
  emu.callbackType.exec, 0x1CCC, 0x1CCC, emu.cpuType.spc, M)
emu.addMemoryCallback(function() buf[#buf + 1] = string.format("STOP %d %d", cyc(), frame) end,
  emu.callbackType.exec, 0x0CFF, 0x0CFF, emu.cpuType.spc, M)
emu.addMemoryCallback(function(addr, value)
  local r = emu.read(0xF2, S)
  if r == 0x4C and value ~= 0 then
    local c = cyc()
    for v = 0, 7 do
      if (value >> v) & 1 == 1 then
        local d = (emu.read(0x5D, D) << 8) + 4 * emu.read((v << 4) | 4, D)
        buf[#buf + 1] = string.format("KON %d %d %d %d %d %d %d", c, frame, v, emu.read((v << 4) | 2, D) | (emu.read((v << 4) | 3, D) << 8),
          emu.read(d, S) | (emu.read(d + 1, S) << 8), emu.read(v << 4, D), emu.read((v << 4) | 1, D))
      end
    end
  elseif PV >= 0 and (r == ((PV << 4) | 2) or r == ((PV << 4) | 3)) then
    -- every change of the pitch register of one voice (ties, legato and slides do not key on)
    local lo = (r & 15) == 2 and value or emu.read((PV << 4) | 2, D)
    local hi = (r & 15) == 3 and value or emu.read((PV << 4) | 3, D)
    local pv = lo | (hi << 8)
    if pv ~= lastp then lastp = pv; buf[#buf + 1] = string.format("PIT %d %d %d", cyc(), PV, pv) end
  end
end, emu.callbackType.write, 0xF3, 0xF3, emu.cpuType.spc, M)
if MUTE then
  -- the 65816's "play effect" commands (4, 8, $26) reach the driver as a command number it ignores ($0B6E: codes from $47 on):
  -- the recording is the music alone. The driver reads the code from port $F7 ($0B90).
  emu.addMemoryCallback(function(addr, value)
    if frame >= @RESTART@ and (value == 0x04 or value == 0x08 or value == 0x26) then return 0x48 end
  end, emu.callbackType.read, 0xF7, 0xF7, emu.cpuType.spc, M)
end
emu.addEventCallback(function()
  frame = frame + 1
  if FORCE ~= "" and frame == @RESTART@ - 3 then
    enqueue(0x1C, 0x80, 0x80); enqueue(0x1A, 0, 0)     -- stop the piece that plays, as $8C:828F does before it loads a list
  end
  if FORCE ~= "" and frame == @RESTART@ - 1 then
    -- another piece than the state's: its upload list written into the sound RAM (the game does this through the IPL)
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
  if frame == @RESTART@ then
    -- the piece from its first tick: command 6 (start music) into the driver's own command queue, as the 65816 sends it
    local mus = @MUSIC@
    if mus < 0 then mus = emu.read(0x0E4D, emu.memType.snesWorkRam) end
    enqueue(0x06, mus, 0)
    buf[#buf + 1] = string.format("POKE %d %d %d %d %d %d", cyc(), frame, mus, emu.read(0x0E4B, emu.memType.snesWorkRam), emu.read(0xCB, S),
      emu.read(0x5D, S) | (emu.read(0x5E, S) << 8))
  end
  if #buf >= 200 then out:write(table.concat(buf, "\n") .. "\n"); buf = {} end
end, emu.eventType.endFrame)
emu.addEventCallback(function() out:write(table.concat(buf, "\n") .. "\n"); out:close() end, emu.eventType.scriptEnded)
"""


def record(rom, state, frames, work, tag, music=-1, mute=True, restart=3, wav=None, extra=(), force=None, natural=False, pitch_voice=-1):
    """runs `rom` from `state`, restarts the piece at frame `restart` and returns (music id, start cycle, [key-ons], cycle at
    which the game itself stopped or replaced the piece, or None)"""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    log = work / f"{tag}.log"
    lua = work / f"{tag}.lua"
    blob = ""
    if force is not None:                  # the records of the piece's upload list: word target, word length, bytes
        data = bytearray()
        for ln, src, dst in force.records:
            if 0x100 <= dst and dst + ln <= ECHO_START:
                data += struct.pack("<HH", dst, ln) + rom_bytes(force.soe, tn_sfx.f(src), ln)
        (work / f"{tag}.blob").write_bytes(data)
        blob = (work / f"{tag}.blob").as_posix()
    # natural: nothing is poked; the recording starts when the game itself starts piece `music` (its own loader and command 6)
    lua.write_text(VERIFY_LUA.replace("@OUT@", log.as_posix()).replace("@MUTE@", "true" if mute else "false")
                   .replace("@RESTART@", str(-9 if natural else restart)).replace("@MUSIC@", str(music)).replace("@BLOB@", blob)
                   .replace("@PITCHVOICE@", str(pitch_voice)), encoding="utf-8")
    cmd = [str(AGENT), str(rom), "--home", str(work / f"home_{tag}"), "--load-state", str(state), "--frames", str(frames),
           "--timeout", "900", "--lua-timeout", "30", "--lua", str(lua), "--lua-allow-io", *extra]
    if wav:
        cmd += ["--audio", str(wav)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    if '"ok":true' not in p.stdout:
        raise SystemExit(f"soe_music: emulator run failed: {p.stdout[-400:]} {p.stderr[-400:]}")
    played, start, kons, cut, tempo, offset, start_frame, pitches = (music if natural else None), None, [], None, 0, 0, restart, []
    for line in log.read_text(encoding="utf-8").splitlines():
        x = line.split()
        if not x:
            continue
        if x[0] == "POKE":
            played, tempo, offset = int(x[3]), int(x[5]), int(x[6])
        elif x[0] == "START" and played is not None and start is None and (not natural or int(x[3]) == music):
            start, start_frame = int(x[1]), int(x[2])
        elif x[0] in ("START", "STOP") and start is not None and int(x[1]) > start + 4096 and cut is None:
            cut = int(x[1])                            # the game's own "stop music" / "start music" later in the run
        elif x[0] == "PIT" and start is not None:
            pitches.append((int(x[1]), int(x[3])))
        elif x[0] == "KON" and start is not None:
            kons.append({"cycle": int(x[1]), "frame": int(x[2]), "voice": int(x[3]), "pitch": int(x[4]), "sample": int(x[5]),
                         "voll": int(x[6]), "volr": int(x[7])})
    if start is None:
        raise SystemExit("soe_music: the piece did not restart (no call of $1CCC)")
    return {"music": played, "start": start, "kons": kons, "cut": cut, "tempo": tempo, "pitch_offset": offset, "start_frame": start_frame,
            "pitches": pitches}


def match(img, seq, start, kons, frames, restart=3, pitch_tolerance=2, time_tolerance=1.6, cut=None):
    """every predicted key-on against the recording: same sample, same DSP pitch (exact, or within `pitch_tolerance` 1/20
    semitones where the program has a pitch envelope), within `time_tolerance` timer ticks after one common offset. The driver
    loses a tick when its main loop takes longer than 20 ms (it reads the timer's counter and runs one tick, whatever the count),
    so the offset follows the matches slowly: `drift_ticks` in the result is how far the recording fell behind."""
    horizon = (frames - restart - 4) * (SPC_HZ / 60.0988) / (TICK_MS * SPC_HZ / 1000)
    if cut is not None:
        horizon = min(horizon, (cut - start) / (TICK_MS * SPC_HZ / 1000) - 3)
    pred = []
    programs = {}
    for t in seq.tracks:
        for ev in seq.events[t.index]:
            if ev["kind"] != "note" or ev["t"] >= horizon:
                continue
            p = programs.setdefault(ev["program"], img.program(ev["program"]))
            pred.append({"track": t.index, "t": ev["t"], "pitch": img.note_pitch(ev["units"], p, ev["detune"]), "sample": p["sample_start"],
                         "voice": ev["voice"], "fixed": ev["fixed_voice"], "env": "pitch_env" in p, "units": ev["units"] + p["tuning"] + p.get("pitch_env_first", 0),
                         "note": ev["note"]})
    tick = TICK_MS * SPC_HZ / 1000
    for k in kons:
        k["tt"] = (k["cycle"] - start) / tick
        k["used"] = False

    def near(p, k):
        if k["sample"] != p["sample"]:
            return None
        if k["pitch"] == p["pitch"]:
            return 0
        if p["env"]:
            lo, hi = sorted((img.dsp_pitch(p["units"] - pitch_tolerance), img.dsp_pitch(p["units"] + pitch_tolerance)))
            if lo <= k["pitch"] <= hi:
                return 1
        return None
    # the common offset between the start command and the first tick: the median over exact candidates
    offs = []
    for p in pred:
        c = [k["tt"] - p["t"] for k in kons if near(p, k) == 0 and abs(k["tt"] - p["t"] - 1.5) < 4]
        if c:
            offs.append(min(c, key=lambda d: abs(d - 1.5)))
    offs.sort()
    offset = offs[len(offs) // 2] if offs else 1.5
    result = {"compared_ticks": int(horizon), "piece_replaced_by_the_game": cut is not None, "offset_ticks": round(offset, 2), "predicted": len(pred), "matched": 0, "exact_pitch": 0, "same_voice": 0, "time_error_ticks": [],
              "per_track": {}, "missing": []}
    drift = 0.0
    for p in sorted(pred, key=lambda p: p["t"]):
        best = None
        for k in kons:
            if k["used"]:
                continue
            d = k["tt"] - p["t"] - offset - drift
            if abs(d) > time_tolerance:
                continue
            q = near(p, k)
            if q is None:
                continue
            key = (k["voice"] != p["voice"], q, abs(d))
            if best is None or key < best[0]:
                best = (key, k, d, q)
        tr = result["per_track"].setdefault(p["track"], {"predicted": 0, "matched": 0, "voices": {}})
        tr["predicted"] += 1
        if best:
            _, k, d, q = best
            k["used"] = True
            result["matched"] += 1
            result["exact_pitch"] += q == 0
            result["same_voice"] += k["voice"] == p["voice"]
            result["time_error_ticks"].append(d)
            drift += 0.25 * d
            tr["matched"] += 1
            tr["voices"][k["voice"]] = tr["voices"].get(k["voice"], 0) + 1
        else:
            result["missing"].append({"track": p["track"], "t": p["t"], "note": p["note"], "pitch": p["pitch"], "sample": p["sample"]})
    extra = [k for k in kons if not k["used"] and k["tt"] - offset < horizon - 2 and k["tt"] > offset - 2]
    result["recorded"] = len([k for k in kons if k["tt"] - offset < horizon - 2])
    result["unexplained"] = [{"t": round(k["tt"] - offset, 1), "voice": k["voice"], "pitch": k["pitch"], "sample": k["sample"]} for k in extra]
    e = result.pop("time_error_ticks")
    result["time_error_ms"] = {"mean": round(sum(e) / len(e) * TICK_MS, 2), "max_abs": round(max(abs(x) for x in e) * TICK_MS, 2)} if e else None
    result["drift_ticks"] = round(drift, 2)
    result["match_rate"] = round(result["matched"] / result["predicted"], 4) if pred else None
    return result


def verify(soe, state, frames, music=None, mute=True, work=None, rom=SOE, quiet=False, force=False, wav=None, natural=False, tag=None,
           pitch_voice=-1):
    """force: `music` is not the piece of the state; its upload list is written into the sound RAM first"""
    work = Path(work or (REPO / "build" / "q20" / "music" / "verify"))
    tag = tag or (Path(state).stem + ("" if mute else "_sfx") + (f"_m{music:02X}" if force else ""))
    restart = 8 if force else 3
    rec = record(rom, state, frames, work, tag, -1 if music is None else music, mute, restart=restart, force=Image(soe, music) if force else None,
                 wav=wav, natural=natural, pitch_voice=pitch_voice)
    restart = rec["start_frame"]
    played, start, kons, cut = rec["music"], rec["start"], rec["kons"], rec["cut"]
    img = Image(soe, played)
    ticks = int(frames * (1000 / 60.0988) / TICK_MS) + 4
    seq = Sequencer(img, rec["tempo"], rec["pitch_offset"]).run(ticks)
    res = match(img, seq, start, kons, frames, restart=restart, cut=cut)
    res["recording"] = rec
    res.update({"music": played, "group": img.group, "state": str(state), "frames": frames, "sound_effects": "muted" if mute else "as played",
                "forced_upload": bool(force), "tempo_at_start": rec["tempo"], "tempo_set_by_piece_at_tick_0": any(e[0] == 0 for e in seq.tempo_events),
                "pitch_offset_5D": rec["pitch_offset"], "tracks": len(img.tracks),
                "kinds": {k: sum(1 for evs in seq.events for e in evs if e["kind"] == k) for k in ("note", "legato", "no_voice")},
                "bends": sum(len(e.get("bends", [])) for evs in seq.events for e in evs)})
    if not quiet:
        short = {k: v for k, v in res.items() if k != "recording"}
        short["missing"] = short["missing"][:12]
        short["unexplained"] = short["unexplained"][:12]
        print(json.dumps(short, indent=1))
        print(f"music ${played:02X}, {res['compared_ticks']} ticks: {res['matched']}/{res['predicted']} predicted key-ons found in the recording "
              f"({100 * (res['match_rate'] or 0):.1f} %), {res['exact_pitch']} with the exact DSP pitch, {res['same_voice']} on the predicted voice; "
              f"{len(res['unexplained'])} of {res['recorded']} recorded key-ons not predicted")
    return res


# --- reports ----------------------------------------------------------------------------------------------------------
def survey(soe):
    rows = []
    for m in music_ids(soe):
        img = Image(soe, m)
        if not img.header:
            rows.append({"music": m, "group": img.group, "tracks": 0})
            continue
        free, top = free_below_echo(img)
        used = sequence_bytes(img)
        recs = [r for r in img.records if any(r[2] <= a < r[2] + r[0] for a in [img.header] + img.tracks)]
        cmds = {}
        for (_, _), (lines, _) in regions(img).items():
            for _, b, _ in lines:
                if b[0] >= 0xE0:
                    cmds[b[0]] = cmds.get(b[0], 0) + 1
        rows.append({"music": m, "group": img.group, "header": img.header, "tracks": len(img.tracks), "sequence_bytes": len(used),
                     "record_bytes": sum(r[0] for r in recs), "free_below_echo": free, "data_top": top, "commands": cmds})
    return rows


def verify_all(soe, state, frames, out, workers=3, only=None):
    """every piece from one state (forced upload), at most `workers` emulators at once"""
    from concurrent.futures import ThreadPoolExecutor
    ids = [m for m in music_ids(soe) if Image(soe, m).tracks and (only is None or m in only)]

    def one(m):
        try:
            r = verify(soe, state, frames, m, quiet=True, force=True)
            r.pop("recording", None)
            return r
        except SystemExit as e:
            return {"music": m, "error": str(e)}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(one, ids))
    Path(out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    tot = [0, 0, 0, 0]
    for r in rows:
        if "error" in r:
            print(f"music ${r['music']:02X}: {r['error']}")
            continue
        tot = [tot[0] + r["predicted"], tot[1] + r["matched"], tot[2] + r["exact_pitch"], tot[3] + len(r["unexplained"])]
        print(f"music ${r['music']:02X} {r['compared_ticks']:5d} ticks: {r['matched']:5d}/{r['predicted']:5d} = {100 * (r['match_rate'] or 0):6.2f} %  exact pitch {r['exact_pitch']:5d}  "
              f"same voice {r['same_voice']:5d}  unexplained {len(r['unexplained']):3d}  drift {r['drift_ticks']:+.2f} ticks  legato {r['kinds']['legato']} bends {r['bends']} no_voice {r['kinds']['no_voice']}")
    print(f"total: {tot[1]}/{tot[0]} predicted key-ons matched ({100 * tot[1] / max(1, tot[0]):.2f} %), {tot[2]} with the exact pitch, {tot[3]} recorded key-ons not predicted")
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("list", "decode", "space", "verify-all"))
    ap.add_argument("music", nargs="?")
    ap.add_argument("--out", default=str(REPO / "build" / "q20" / "music" / "decoded"))
    ap.add_argument("--ticks", type=int)
    ap.add_argument("--verify", metavar="STATE")
    ap.add_argument("--frames", type=int, default=3600)
    ap.add_argument("--keep-sfx", action="store_true", help="verify with the game's sound effects playing")
    ap.add_argument("--force", action="store_true", help="verify MUSIC from a state that plays another piece (its upload list is written into the sound RAM)")
    ap.add_argument("--only", help="verify-all: comma separated music ids")
    ap.add_argument("--workers", type=int, default=3, help="verify-all: emulators at once")
    ap.add_argument("--rom", default=str(SOE))
    a = ap.parse_args()
    soe = Path(a.rom).read_bytes()
    num = lambda s: int(s.replace("$", "0x"), 0)
    if a.cmd == "list":
        for r in survey(soe):
            if not r["tracks"]:
                print(f"music ${r['music']:02X} list ${r['group']:02X}: no piece")
                continue
            print(f"music ${r['music']:02X} list ${r['group']:02X} header ${r['header']:04X} tracks {r['tracks']:2d} sequence {r['sequence_bytes']:5d} bytes "
                  f"free below echo {r['free_below_echo']:5d}")
    elif a.cmd == "space":
        rows = survey(soe)
        print(json.dumps(rows, indent=1))
    elif a.cmd == "verify-all":
        verify_all(soe, a.verify, a.frames, Path(a.out).parent / "verify_all.json", a.workers, [num(x) for x in a.only.split(",")] if a.only else None)
    elif a.verify:
        res = verify(soe, a.verify, a.frames, num(a.music) if a.music else None, not a.keep_sfx, rom=a.rom, force=a.force)
        img, seq = decode(soe, res["music"], a.ticks)
        _, stem = write_all(img, seq, a.out)
        res.pop("recording", None)
        Path(str(stem) + "_verify.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(f"written: {stem}.json .txt .mid _verify.json")
    else:
        if a.music is None:
            ap.error("decode needs MUSIC or --verify STATE")
        img, seq = decode(soe, num(a.music), a.ticks)
        data, stem = write_all(img, seq, a.out)
        print(f"music ${img.music:02X}: {len(img.tracks)} tracks, {sum(len(t['events']) for t in data['tracks'])} notes in one pass, "
              f"{len(sequence_bytes(img))} sequence bytes; written {stem}.json .txt .mid")
        if data["unknown"]:
            print("unknown:", data["unknown"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
