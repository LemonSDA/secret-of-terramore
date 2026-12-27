"""SoE's track language as text, both ways.

Every command SoE's 70 pieces use (and the ones the driver has besides) can be written in a recipe and read back from
SoE's own data:

  text  -> bytes   parse() + assemble(): statements, one per line (or separated by "|"), labels for calls and track
  starts
  bytes -> text    from_image(): the sequence bytes of a piece as SoE's ROM has them (tracks and what they call), with
  labels

Statements (numbers decimal, $hex allowed)
  @name                 label (a track start, a call target, a call end)
  n NOTE LEN            note NOTE (written note number, 0-255) for LEN ticks (1-256); the short form 80-BF where it
  fits, else EF
  N NOTE LEN            the same, always in the long form EF
  d STEP LEN            note relative to the last one: STEP -8..7 semitones, LEN 1-8 ticks (SoE's one-byte form)
  r LEN                 rest with key release (any length; 1-32 per byte)
  w LEN                 wait, a sounding note goes on (sums of 32, 64, 128, 256)
  p N                   program (F5)
  v N                   velocity (F2)
  vs LO HI              velocity scale HI.LO (F1)
  vol N                 track volume (ED)
  prio N                priority (F3)
  pan N                 pan offset, signed (FB; + = left)
  det N                 detune in DSP pitch units, signed (E0)
  tempo N               tempo (FA, global)
  sfx N                 voices the effects may take (E9)
  tie, leg, rel         F4, FC, EA
  es K N                envelope time scale N/32: K = v volume, a pan, s sample, p pitch (E1-E4)
  voices A B C          voice allocation mode, first voice, mask (E5);  voices0 default (E6);  reset (E7)
  po N                  pitch offset F7 (no effect on keyed notes)
  slide B B ...         slide script (EB) with its raw bytes up to the 00 end byte;  rslide B B ...  the same with key
  release (EC)
  call A B COUNT TR LO HI [P ...]   F6: play @A..@B COUNT times (0 = forever), transposed TR/20 semitones, velocity
  scale HI.LO, with the program list P ... (replaces the F5 commands inside the call, $FF keeps one)
  raw HH HH ...         bytes as they are (hex)
  restart  (F9)         end  (F0)

from_image(..., vocabulary=VOCAB_BASIC) fails on every command outside a smaller vocabulary (a check of the round
trip).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soe_music as S  # noqa: E402

WAITS = {0xF8: 32, 0xFD: 64, 0xFE: 128, 0xFF: 256}
SIMPLE = {"p": 0xF5, "v": 0xF2, "vol": 0xED, "prio": 0xF3, "tempo": 0xFA, "sfx": 0xE9}
PLAIN = {"tie": 0xF4, "leg": 0xFC, "rel": 0xEA, "voices0": 0xE6, "reset": 0xE7, "restart": 0xF9, "end": 0xF0}
ENV = {"v": 0xE1, "a": 0xE2, "s": 0xE3, "p": 0xE4}
# the smaller vocabulary: notes (the relative one-byte form and waits are only other spellings of notes and time),
# rests, program, velocity, track volume, pan offset, detune, tempo, calls without transpose / velocity scale /
# program list, restart, end
VOCAB_BASIC = {"n", "N", "d", "w", "r", "p", "v", "vol", "pan", "det", "tempo", "call0", "restart", "end", "@"}


def _num(x):
    x = x.strip()
    return int(x[1:], 16) if x.startswith("$") else int(x, 0)


def statements(text):
    for line in text.replace("|", "\n").splitlines():
        line = line.split("//")[0].strip()
        if line:
            yield line.split()


def parse(text):
    """items: ("label", name) | ("bytes", b) | ("call", a, b, count, tr, lo, hi, [programs])"""
    out = []
    for st in statements(text):
        k, a = st[0], st[1:]
        if k.startswith("@"):
            out.append(("label", k[1:]))
        elif k in ("n", "N"):
            note, ln = _num(a[0]), _num(a[1])
            if not 1 <= ln <= 256 or not 0 <= note <= 255:
                raise ValueError(f"soe_score: note {st}")
            out.append(("bytes", bytes([0x60 + note, ln & 0xFF]) if (k == "n" and 0x20 <= note <= 0x5F) else bytes([0xEF, note, ln & 0xFF])))
        elif k == "d":
            step, ln = _num(a[0]), _num(a[1])
            if not -8 <= step <= 7 or not 1 <= ln <= 8:
                raise ValueError(f"soe_score: relative note {st}")
            out.append(("bytes", bytes([(step + 8) << 3 | (ln - 1)])))
        elif k == "r":
            ln, b = _num(a[0]), bytearray()
            while ln > 0:
                n = min(ln, 32)
                b.append(0xBF + n)
                ln -= n
            out.append(("bytes", bytes(b)))
        elif k == "w":
            ln, b = _num(a[0]), bytearray()
            if ln % 32:
                raise ValueError(f"soe_score: a wait is a sum of 32, 64, 128, 256 ({st})")
            while ln > 0:
                n, c = next((n, c) for n, c in ((256, 0xFF), (128, 0xFE), (64, 0xFD), (32, 0xF8)) if n <= ln)
                b.append(c)
                ln -= n
            out.append(("bytes", bytes(b)))
        elif k in SIMPLE:
            out.append(("bytes", bytes([SIMPLE[k], _num(a[0]) & 0xFF])))
        elif k in PLAIN:
            out.append(("bytes", bytes([PLAIN[k]])))
        elif k == "pan":
            out.append(("bytes", bytes([0xFB, _num(a[0]) & 0xFF])))
        elif k in ("det", "po"):
            v = _num(a[0]) & 0xFFFF
            out.append(("bytes", bytes([0xE0 if k == "det" else 0xF7, v & 0xFF, v >> 8])))
        elif k == "vs":
            out.append(("bytes", bytes([0xF1, _num(a[0]), _num(a[1])])))
        elif k == "es":
            out.append(("bytes", bytes([ENV[a[0]], _num(a[1])])))
        elif k == "voices":
            out.append(("bytes", bytes([0xE5] + [_num(x) for x in a[:3]])))
        elif k in ("slide", "rslide"):
            out.append(("bytes", bytes([0xEB if k == "slide" else 0xEC] + [int(x, 16) for x in a])))
        elif k == "raw":
            out.append(("bytes", bytes(int(x, 16) for x in a)))
        elif k == "call":
            out.append(("call", a[0].lstrip("@"), a[1].lstrip("@"), _num(a[2]), _num(a[3]) if len(a) > 3 else 0,
                        _num(a[4]) if len(a) > 4 else 0, _num(a[5]) if len(a) > 5 else 1, [_num(x) for x in a[6:]]))
        else:
            raise ValueError(f"soe_score: unknown statement {st}")
    return out


def assemble(items, base):
    """(bytes, {label: sound RAM address}) of the items laid out from `base`"""
    labels, at = {}, base
    for it in items:
        if it[0] == "label":
            if it[1] in labels:
                raise ValueError(f"soe_score: label {it[1]} twice")
            labels[it[1]] = at
        elif it[0] == "bytes":
            at += len(it[1])
        else:
            at += 11 + len(it[7])
    out = bytearray()
    for it in items:
        if it[0] == "bytes":
            out += it[1]
        elif it[0] == "call":
            _, a, b, count, tr, lo, hi, progs = it
            if a not in labels or b not in labels:
                raise ValueError(f"soe_score: call to an unknown label ({a}, {b})")
            out += bytes([0xF6]) + labels[a].to_bytes(2, "little") + labels[b].to_bytes(2, "little") + bytes([count & 0xFF]) + \
                (tr & 0xFFFF).to_bytes(2, "little") + bytes([lo & 0xFF, hi & 0xFF, len(progs)] + [p & 0xFF for p in progs])
    return bytes(out), labels


# --- bytes -> text --------------------------------------------------------------------------------------------------------------------
def _walk(a, start, stop, seen):
    """decode items from `start` to a terminator (or `stop`); seen: {address: (length, statement, kind)}; returns the calls found"""
    calls, p = [], start
    while (stop is None or p < stop) and p not in seen:
        b = a[p]
        if b < 0x80:
            it = (1, f"d {(b >> 3) - 8} {(b & 7) + 1}", "d")
        elif b < 0xC0:
            it = (2, f"n {b - 0x60} {a[p + 1] or 256}", "n")
        elif b < 0xE0:
            it = (1, f"r {b - 0xBF}", "r")
        elif b in WAITS:
            it = (1, f"w {WAITS[b]}", "w")
        elif b == 0xEF:
            it = (3, f"{'N' if 0x20 <= a[p + 1] <= 0x5F else 'n'} {a[p + 1]} {a[p + 2] or 256}", "n")
        elif b == 0xF6:
            k = a[p + 10]
            rec = a[p + 1:p + 11 + k]
            target, end, count = S.w16(rec, 0), S.w16(rec, 2), rec[4]
            tr, lo, hi = S.s16(S.w16(rec, 5)), rec[7], rec[8]
            calls.append((target, end))
            plain = tr == 0 and (lo, hi) == (0, 1) and k == 0
            it = (11 + k, f"call @L{target:04X} @L{end:04X} {count} {tr} {lo} {hi}" + "".join(f" {x}" for x in rec[10:10 + k]),
                  "call0" if plain else "call")
            seen[p] = it
            p += it[0]
            if not count and stop is None:
                break
            continue
        elif b in (0xEB, 0xEC):
            q = p + 1
            while True:                       # the slide script up to its 00 end byte
                x = a[q]
                q += 2 if (x >> 4 == 0 and x not in (0, 2)) else 1
                if x == 0:
                    break
            it = (q - p, ("slide " if b == 0xEB else "rslide ") + " ".join(f"{x:02X}" for x in a[p + 1:q]), "slide")
        elif b in S.PARAMS:
            n = S.PARAMS[b]
            arg = a[p + 1:p + 1 + n]
            name = {v: k for k, v in SIMPLE.items()}.get(b) or {v: k for k, v in PLAIN.items()}.get(b)
            if name:
                it = (1 + n, name + "".join(f" {x}" for x in arg), name)
            elif b == 0xFB:
                it = (2, f"pan {S.s8(arg[0])}", "pan")
            elif b in (0xE0, 0xF7):
                it = (3, f"{'det' if b == 0xE0 else 'po'} {S.s16(S.w16(arg, 0))}", "det" if b == 0xE0 else "po")
            elif b == 0xF1:
                it = (3, f"vs {arg[0]} {arg[1]}", "vs")
            elif b in ENV.values():
                it = (2, f"es {'vasp'[b - 0xE1]} {arg[0]}", "es")
            elif b == 0xE5:
                it = (4, f"voices {arg[0]} {arg[1]} {arg[2]}", "voices")
            else:
                it = (1 + n, "raw " + " ".join(f"{x:02X}" for x in a[p:p + 1 + n]), "raw")
        else:
            raise ValueError(f"soe_score: byte ${b:02X} at ${p:04X} is no track command")
        seen[p] = it
        p += it[0]
        if b in (0xF9, 0xF0) and stop is None:
            break
    return calls


def from_image(img, vocabulary=None):
    """(text, [track labels]) of a piece's sequence bytes as they stand in the sound RAM image: the tracks and everything
    they call, in address order, with labels L<address> at track starts and call bounds. vocabulary: a set of
    statement kinds; anything else raises ValueError naming what is missing."""
    a, seen = img.aram, {}
    work = [(t, None) for t in img.tracks]
    labels = set(img.tracks)
    while work:
        start, stop = work.pop(0)
        for target, end in _walk(a, start, stop, seen):
            labels |= {target, end}
            work.append((target, end))
    ends = {p + it[0] for p, it in seen.items()}
    for lab in labels:
        if lab not in seen and lab not in ends:
            raise ValueError(f"soe_score: label ${lab:04X} is not on a command boundary")
    if vocabulary is not None:
        missing = {}
        for p, (ln, text, kind) in seen.items():
            if kind not in vocabulary:
                missing[kind] = missing.get(kind, 0) + 1
        if missing:
            raise ValueError("soe_score: not in the vocabulary: " + ", ".join(f"{k} x{v}" for k, v in sorted(missing.items())))
    lines, last = [], None
    for p in sorted(seen):
        if last is not None and p != last and last in labels:
            lines.append(f"@L{last:04X}")              # a label at the end of a run (a call's end address)
        if last is not None and last < p <= last + 8:
            # a few bytes no track reaches (an F0 behind a call that never returns): kept as they are, so the layout stays the original's
            lines.append("raw " + " ".join(f"{x:02X}" for x in a[last:p]))
        if p in labels:
            lines.append(f"@L{p:04X}")
        lines.append(seen[p][1])
        last = p + seen[p][0]
    if last in labels:
        lines.append(f"@L{last:04X}")
    return "\n".join(lines), [f"L{t:04X}" for t in img.tracks]


def census(img):
    """{statement kind: count} and {command byte: count} of a piece's sequence bytes"""
    a, seen = img.aram, {}
    work = [(t, None) for t in img.tracks]
    while work:
        start, stop = work.pop(0)
        work += _walk(a, start, stop, seen)
    kinds, raw = {}, {}
    for p, (ln, text, kind) in seen.items():
        kinds[kind] = kinds.get(kind, 0) + 1
        b = a[p]
        key = "note" if b < 0xC0 or b == 0xEF else "rest" if b < 0xE0 else "wait" if b in WAITS else f"{b:02X}"
        raw[key] = raw.get(key, 0) + 1
    return kinds, raw, seen
