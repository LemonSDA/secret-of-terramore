"""Shared by the music modules: SoE's instruments as they sound (BRR sample -> fundamental), and a piece of SoE as
sounding notes. Nothing is stored: everything is read from the ROM given.

A program of SoE's driver plays a BRR sample at a DSP pitch; the note number in the track is not the sounding pitch
(the tom of the Thraxx piece is written three octaves above what one hears). The sounding pitch is measured: the
period of the sample's steady part (autocorrelation) gives its fundamental at DSP pitch $1000 (32 000 Hz), times the
DSP pitch of the note (tools/soe_music.py).
"""
import math
import sys
from pathlib import Path


def find_repo():
    for d in Path(__file__).resolve().parents:
        if (d / "tools" / "soe_music.py").exists():  # soe_music.py is in the builder package, testenv.py not
            return d
    raise SystemExit("no checkout with tools/ above this file")


REPO = find_repo()
sys.path.insert(0, str(REPO / "tools"))
import soe_music  # noqa: E402

NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
BAR, BEAT, SIX = 96, 24, 6


def name(m):
    m = int(round(m))
    return f"{NAMES[m % 12]}{m // 12 - 1}"


def pos(t):
    """T<bar>:<beat> with the beat as 1, 1.25... (a sixteenth = 0.25)"""
    bar, r = divmod(int(t), BAR)
    return f"T{bar + 1}:{r / BEAT + 1:g}"


def brr_decode(aram, start, max_blocks=4000):
    """(PCM, blocks, loop flag of the end block) of the BRR sample at `start`"""
    out, p1, p2, a = [], 0, 0, start
    for blocks in range(1, max_blocks + 1):
        head = aram[a]
        shift, filt = head >> 4, (head >> 2) & 3
        for i in range(16):
            b = aram[a + 1 + i // 2]
            nib = (b >> 4) if i % 2 == 0 else (b & 15)
            if nib >= 8:
                nib -= 16
            s = (nib << shift) >> 1 if shift <= 12 else (-2048 if nib < 0 else 0)
            if filt == 1:
                s += p1 - (p1 >> 4)
            elif filt == 2:
                s += (p1 << 1) - ((p1 * 3) >> 5) - p2 + (p2 >> 4)
            elif filt == 3:
                s += (p1 << 1) - ((p1 * 13) >> 6) - p2 + ((p2 * 3) >> 4)
            s = max(-32768, min(32767, s))
            s = (s << 1) & 0xFFFF
            if s >= 0x8000:
                s -= 0x10000
            s >>= 1
            p2, p1 = p1, s
            out.append(s)
        if head & 1:
            return out, blocks, bool(head & 2)
        a += 9
    return out, max_blocks, False


def period(pcm, lo=8, hi=1200):
    """(period in samples, strength 0..1): the first clear peak of the normalised autocorrelation of 4 096 samples from the first quarter on"""
    n = len(pcm)
    seg = pcm[n // 4: n // 4 + 4096]
    if len(seg) < 3 * lo:
        return None, 0.0
    m = sum(seg) / len(seg)
    seg = [v - m for v in seg]
    hi = min(hi, len(seg) // 2)
    acs = []
    for lag in range(lo, hi):
        x, y = seg[:len(seg) - lag], seg[lag:]
        den = math.sqrt(sum(v * v for v in x) * sum(v * v for v in y))
        acs.append(sum(p * q for p, q in zip(x, y)) / den if den else 0.0)
    top = max(acs) if acs else 0.0
    for i in range(1, len(acs) - 1):
        if acs[i] > acs[i - 1] and acs[i] >= acs[i + 1] and acs[i] >= 0.9 * top and acs[i] > 0.5:
            return lo + i, round(acs[i], 3)
    return None, 0.0


class Sound:
    """the instruments of one piece as they sound"""

    def __init__(self, img):
        self.img, self._s = img, {}

    def sample(self, prog):
        key = prog["sample_start"]
        if key not in self._s:
            pcm, blocks, loops = brr_decode(self.img.aram, key)
            per, strength = period(pcm)
            self._s[key] = {"f0": 32000.0 / per if per else None, "strength": strength, "loops": loops, "seconds": len(pcm) / 32000.0,
                            "pitched": bool(per and strength >= 0.8)}
        return self._s[key]

    def midi(self, units, prog, detune=0):
        """sounding pitch as a MIDI number with fraction, or None for a sample without a pitch"""
        s = self.sample(prog)
        if not s["f0"]:
            return None
        f = s["f0"] * self.img.note_pitch(units, prog, detune) / 4096.0
        return 69 + 12 * math.log2(f / 440.0)

    def rings(self, units, prog):
        """seconds a keyed note of a sample without a loop can sound at most (its length at the note's playback rate)"""
        s = self.sample(prog)
        if s["loops"]:
            return None
        return s["seconds"] * 4096.0 / max(1, self.img.note_pitch(units, prog))


def goertzel_power(x, rate, freq):
    """power of one frequency in the samples x (Hann window), by Goertzel's recurrence"""
    n = len(x)
    if n < 8:
        return 0.0
    w = 2 * math.pi * freq / rate
    c = 2 * math.cos(w)
    s1 = s2 = 0.0
    for i, v in enumerate(x):
        s0 = v * (0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1))) + c * s1 - s2
        s2, s1 = s1, s0
    return (s1 * s1 + s2 * s2 - c * s1 * s2) / (n * n / 4.0)


def band_db(x, rate, midi, harmonics=2, width=0.5):
    """Level in dB (full scale = 0) of the tone `midi` in x: its fundamental and overtones, each as the strongest of
    three test frequencies within +-width semitones (the instruments are not tuned to the cent)."""
    total = 0.0
    # in frames of 40 ms, averaged: one long window is so narrow (2 Hz at 480 ms) that a tone a few cents off, or one
    # with vibrato, all but vanishes
    frame = max(64, int(rate * 0.04))
    frames = [x[i:i + frame] for i in range(0, max(1, len(x) - frame + 1), frame)] or [x]
    for h in range(1, harmonics + 1):
        f = 440.0 * 2 ** ((midi - 69) / 12.0) * h
        if f > rate / 2 - 200:
            break
        total += sum(max(goertzel_power(fr, rate, f * 2 ** (d / 12.0)) for d in (-width, 0.0, width)) for fr in frames) / len(frames)
    return 10 * math.log10(total / (32768.0 ** 2) + 1e-12)


def level_curve(x, rate, start_s, seconds, step=0.04):
    """RMS level in dBFS of x from start_s on, one value per `step` seconds"""
    out = []
    for k in range(int(seconds / step)):
        seg = x[int((start_s + k * step) * rate):int((start_s + (k + 1) * step) * rate)]
        if not seg:
            break
        out.append(round(20 * math.log10(math.sqrt(sum(v * v for v in seg) / len(seg)) / 32768.0 + 1e-9), 1))
    return out


def sounding(rom, music, cycles=1, cycle=1536):
    """(img, [{track, t, length, midi (sounding, float or None), nominal, program, level, kind: sustained / struck / noise, echo}]) for
    `cycles` structural cycles of the piece"""
    img = soe_music.Image(rom, music)
    seq = soe_music.Sequencer(img).run(cycles * cycle + 2)
    snd = Sound(img)
    out, programs = [], {}
    for t in seq.tracks:
        for ev in seq.events[t.index]:
            if ev["kind"] not in ("note", "legato") or ev["t"] >= cycles * cycle:
                continue
            p = programs.setdefault(ev["program"], img.program(ev["program"]))
            s = snd.sample(p)
            m = snd.midi(ev["units"], p, ev["detune"])
            kind = "noise" if m is None or not s["pitched"] and s["strength"] < 0.5 else ("sustained" if s["loops"] else "struck")
            out.append({"track": t.index, "t": ev["t"], "length": ev["length"], "midi": m, "nominal": ev["note"], "program": ev["program"],
                        "level": ev["level"], "kind": kind, "echo": p["echo"], "pitch_strength": s["strength"], "rings_s": snd.rings(ev["units"], p)})
    return img, sorted(out, key=lambda e: (e["t"], e["track"]))
