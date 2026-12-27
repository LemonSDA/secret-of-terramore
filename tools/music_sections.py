"""Section mix: SoE's piece stays as it is (tempo, loop, accompaniment); its lead alternates in sections between SoE's
own melody ("S") and a voice of Terranigma's piece ("T"), each song counting its own bars. Used for Horace's camp. The
notes come from the two ROMs when the recipe is built; the recipe and this file hold numbers only.

Recipe (the rule's own numbers must agree with the recipe's, else the build stops):
  [mix]
  rule = horace_sections
  layout = S 1 1 16, T 17 1 15, S 32 16 1, S 33 17 16 tied, T 49 1 15, S 64 16 1
           one section per entry: song, first bar of the mix, first own bar of the song, number of bars (bars counted
           from 1), `tied` for an S section whose notes sound on until the next onset (rule "legato_cap")
The rule (RULES) names per piece pair: the Terranigma voice and its ticks, the grid, the sounding transposition, the
scale and the weights of the friction measure, SoE's accompaniment tracks, the three tracks that carry the lead (lead,
guitar in unison, echo) and the voice numbers under which the recipe's [track] sections find their lines.

What it does:
  S section  SoE's lead notes of these bars; SoE's guitar notes of the same bars with SoE's velocities
  T section  the Terranigma voice on SoE's sixteenths (an ornament on the same sixteenth a 32nd behind), after its own
  length its own loop again and again; a note of a quarter or longer that rubs against SoE's accompaniment (minor
  second, major seventh, half weight tritone) over more than half its length moves to the nearest scale tone that rubs
  clearly less; the guitar in unison at SoE's guitar velocity of the half
  a note is cut at its section's end; the echo is the lead, `echo_delay` ticks later
music_recipe.compile_recipe calls select() for every recipe; for a recipe without [mix] nothing changes (CURRENT is
None). While a mix is selected, m6_mashup.tn_piece gives the Terranigma piece with the lead's voice replaced and the
two further voices added, and music_recipe.compile_b takes the guitar's velocity per note from velocities().
"""
import copy

import m6_mashup as M
import soe_music

RULES = {
    # Horace's camp: SoE's camp piece $0F (32 bars of 96 ticks) with Terranigma's piece 47, voice 2
    "horace_sections": {
        "target": 0x0F, "terranigma": 47, "voice": 2,
        "tn_first": 2, "tn_end": 4418,        # Terranigma ticks of one pass of the voice (23 bars of 192)
        "tn_loop": 3458,                      # its own loop point (the start of its bar 19)
        "tn_late": 2,                         # the voice's mean lateness against its own 12-tick grid
        "bar": 96, "soe_period": 3072,        # SoE ticks: a bar, the loop of SoE's accompaniment
        "sounding": 7,                        # the Terranigma voice sounds 7 semitones higher (C minor -> SoE's G minor)
        "scale": (7, 9, 10, 0, 2, 3, 5, 6),   # G minor, natural and harmonic (sounding pitch classes)
        "rub": {1: 1.0, 11: 1.0, 6: 0.5},     # friction weights per interval class against the accompaniment
        "accompaniment": (0, 4, 5),           # SoE's tracks the friction is measured against
        "lead": (6, 121), "guitar": (3, 117), "echo": (7, 121),      # (track, program)
        "echo_delay": 24, "echo_velocity": 18,
        "guitar_velocity": (21, 35), "guitar_half": 32,              # in a T section: before / from this mix bar (0-based)
        "legato_cap": 36,                     # a tied note sounds at most this long
        "voices": {"lead": 2, "guitar": 97, "echo": 99},             # the voice numbers of the recipe's [track] sections
        "tuning": "measured",
    },
}
NAMES = "C C# D D# E F F# G G# A A# H".split()
CURRENT = None            # the mix of the recipe selected last (None: no [mix])
_PLAIN_TN = None          # m6_mashup.tn_piece as it was before this module wrapped it


def parse_layout(text):
    """'S 1 1 16, S 33 17 16 tied' -> [(song, first mix bar, first own bar, bars, tied)], bars 0-based"""
    seg = []
    for part in text.replace("\n", " ").split(","):
        w = part.split()
        if not w:
            continue
        if w[0] not in ("S", "T") or len(w) not in (4, 5) or (len(w) == 5 and w[4] != "tied"):
            raise SystemExit(f"music_sections: layout entry '{part.strip()}' is not 'S|T mix_bar own_bar bars [tied]'")
        seg.append((w[0], int(w[1]) - 1, int(w[2]) - 1, int(w[3]), len(w) == 5))
    at = 0
    for _song, mb, _ob, n, _tie in seg:
        if mb != at or n < 1:
            raise SystemExit(f"music_sections: the layout's sections do not follow each other without a gap (mix bar {mb + 1})")
        at += n
    return seg, at


def _clean(line):
    """no overlap: a note ends where the next begins"""
    line = sorted(line)
    for i in range(len(line) - 1):
        if line[i][0] + line[i][2] > line[i + 1][0]:
            line[i] = (line[i][0], line[i][1], line[i + 1][0] - line[i][0]) + tuple(line[i][3:])
    return [x for x in line if x[2] > 0]


def _quantised(ev, lo, hi, late):
    """the notes of Terranigma ticks lo..hi [(SoE tick from lo, midi, length)], onsets on SoE's sixteenths"""
    part = [e for e in ev if lo <= e["tick"] < hi]
    on = []
    for e in part:
        q = 6 * round((e["tick"] - lo - late) / 12.0)
        if on and q <= on[-1]:
            q = on[-1] + 3                             # an ornament on the same sixteenth: a 32nd behind
        on.append(max(0, q))
    end_all = (hi - lo) // 2
    out = []
    for i, e in enumerate(part):
        end = 6 * round((e["tick"] + e.get("ticks", e["length"]) - lo - late) / 12.0)
        nxt = on[i + 1] if i + 1 < len(on) else end_all
        end = min(max(end, on[i] + 3), nxt, end_all)
        if end > on[i]:
            out.append((on[i], e["midi"], end - on[i]))
    return out


class Mix:
    """the lines of one recipe: lead, guitar, echo as [(SoE tick, Terranigma-equivalent midi, length,...)], the moves, the friction"""

    def __init__(self, name, layout_text, rom, tn):
        self.name, self.rule = name, RULES[name]
        self.seg, self.bars = parse_layout(layout_text)
        self.table = self.rule["terranigma"]
        old = M.TUNING
        M.TUNING = self.rule["tuning"]
        try:
            self._lines(rom, tn)
        finally:
            M.TUNING = old

    def _lines(self, rom, tn):
        r = self.rule
        bar, per, music = r["bar"], r["soe_period"], r["target"]
        p2 = self.bars * bar
        off = lambda p: M.sounding_offset(rom, p, music)  # noqa: E731
        tracks = soe_music.describe(*soe_music.decode(rom, music))["tracks"]
        acc = []
        for t in tracks:
            if t["track"] not in r["accompaniment"]:
                continue
            tp = t["period_ticks"]
            for k in range(per // tp):
                for e in t["events"]:
                    if e["kind"] == "note":
                        acc.append(((e["tick"] - 1) + k * tp, e.get("gate") or e["length"], e["midi"] + off(e["program"])))

        def rub(pitch, s, ln):
            f = 0.0
            for s2, ln2, p in acc:
                ov = min(s % per + ln, s2 + ln2) - max(s % per, s2)
                if ov > 0:
                    f += r["rub"].get(int(round(pitch - p)) % 12, 0.0) * ov
            return f

        def soe_notes(ti):
            return [(e["tick"] - 1, e["midi"], e.get("gate") or e["length"], e.get("velocity"), e["program"])
                    for e in tracks[ti]["events"] if e["kind"] == "note"]

        (t_lead, p_lead), (t_gtr, p_gtr), (_t_echo, p_echo) = r["lead"], r["guitar"], r["echo"]
        T = r["sounding"]
        tr_lead, tr_gtr = T - int(round(off(p_lead))), T - int(round(off(p_gtr)))
        o_lead = int(round(off(p_lead)))
        H6, H3 = soe_notes(t_lead), soe_notes(t_gtr)
        # the Terranigma voice on the mix's time line 0..soe_period: its pass, then its own loop again and again
        a, b = r["tn_first"], r["tn_end"]
        v = next(x for x in _PLAIN_TN(tn, self.table)["voices"] if x["voice"] == r["voice"])
        ev = [e for e in v["events"] if e.get("note") is not None and not e.get("percussion") and a <= e["tick"] < b]
        Z = list(_quantised(ev, a, b, r["tn_late"]))
        t, body = (b - a) // 2, _quantised(ev, r["tn_loop"], b, r["tn_late"])
        while t < per:
            Z += [(t + s, m, ln) for s, m, ln in body if t + s < per]
            t += (b - r["tn_loop"]) // 2
        Z = [(s, m, min(ln, per - s)) for s, m, ln in Z]

        def tied(notes, shift):
            """SoE's notes: each sounds until the next onset, at most legato_cap ticks, but only as far as the longer note adds no
            friction against the accompaniment at its place in the mix (own tick + shift); otherwise it keeps SoE's length"""
            notes = sorted(notes)
            out = []
            for i, n in enumerate(notes):
                to = notes[i + 1][0] if i + 1 < len(notes) else n[0] + n[2]
                want = max(n[2], min(to - n[0], r["legato_cap"]))
                base = rub(n[1] + o_lead, n[0] + shift, n[2])
                best = n[2]
                for l2 in range(n[2] + 6, want + 1, 6):
                    if rub(n[1] + o_lead, n[0] + shift, l2) <= base + 1e-9:
                        best = l2
                out.append((n[0], n[1], best) + tuple(n[3:]))
            return out

        l6, l3, moves, fr = [], [], [], {"S": 0.0, "T": 0.0, "T_before_moves": 0.0}
        for src, mb, ob, n, tie in self.seg:
            lo, hi, at = ob * bar, (ob + n) * bar, mb * bar
            if src == "S":
                for t, m, ln, _v, _p in (tied(H6, at - lo) if tie else H6):
                    if lo <= t < hi:
                        s, ln2 = at + t - lo, min(ln, hi - t)
                        l6.append((s, m - tr_lead, ln2))
                        fr["S"] += rub(m + o_lead, s, ln2)
                for t, m, ln, vel, _p in H3:
                    if lo <= t < hi:
                        l3.append((at + t - lo, m - tr_gtr, min(ln, hi - t), vel))
            else:
                for t, m, ln in Z:
                    if lo <= t < hi:
                        s, ln2 = at + t - lo, min(ln, hi - t)
                        p = m + T
                        f0 = rub(p, s, ln2)
                        best = (f0, 0)
                        if ln2 >= 24 and f0 > 0.5 * ln2:
                            for dlt in (-1, 1, -2, 2):
                                if (p + dlt) % 12 in r["scale"]:
                                    f1 = rub(p + dlt, s, ln2)
                                    if f1 < best[0] - 0.4 * ln2:
                                        best = (f1, dlt)
                        fr["T_before_moves"] += f0
                        fr["T"] += best[0]
                        if best[1]:
                            moves.append({"bar": s // bar + 1, "beat": round((s % bar) / 24 + 1, 2),
                                          "from": NAMES[p % 12] + str(p // 12 - 1),
                                          "to": NAMES[(p + best[1]) % 12] + str((p + best[1]) // 12 - 1), "length": ln2,
                                          "rub_s": [round(f0 * 0.02, 2), round(best[0] * 0.02, 2)]})
                        mm = m + best[1]
                        l6.append((s, mm, ln2))
                        l3.append((s, mm, ln2, r["guitar_velocity"][0] if s < r["guitar_half"] * bar else r["guitar_velocity"][1]))
        l6, l3 = _clean(l6), _clean(l3)
        d = r["echo_delay"]
        l7 = _clean([(s + d, m, min(ln, p2 - s - d), r["echo_velocity"], p_echo) for s, m, ln in l6 if s + d < p2])
        self.lead, self.guitar, self.echo = l6, l3, l7
        self.moves, self.friction = moves, {k: round(x * 0.02, 1) for k, x in fr.items()}
        self.ticks = p2
        self.transpose = {t_lead: tr_lead, t_gtr: tr_gtr, r["echo"][0]: tr_lead}
        self.velocity = {t_gtr: {x[0]: x[3] for x in l3 if x[3] is not None}}

    def piece(self, d):
        """Terranigma's decoded piece with the lead's voice replaced by the mix's lead and the guitar's and echo's voices added"""
        a = self.rule["tn_first"]

        def ev(s, m, ln):
            return {"tick": a + 2 * s, "note": m - 24, "midi": m, "length": 2 * ln, "ticks": 2 * ln, "gate": 2 * ln, "percussion": False}
        d = copy.deepcopy(d)
        vs = self.rule["voices"]
        next(x for x in d["voices"] if x["voice"] == vs["lead"])["events"] = [ev(s, m, ln) for s, m, ln in self.lead]
        d["voices"].append({"voice": vs["guitar"], "events": [ev(x[0], x[1], x[2]) for x in self.guitar]})
        d["voices"].append({"voice": vs["echo"], "events": [ev(x[0], x[1], x[2]) for x in self.echo]})
        return d

    def check(self, cfg):
        """the recipe's own keys agree with the rule and the layout (a recipe that says something else must not build silently)"""
        r, pc = self.rule, cfg["piece"]
        a = r["tn_first"]
        want = {"way": "B", "target": f"{r['target']:02X}", "terranigma": str(r["terranigma"]), "tn_voice": str(r["voices"]["lead"]),
                "tn_ticks": f"{a}-{a + 2 * self.ticks}", "soe_per_tn": "1/2", "period": str(self.ticks), "tuning": r["tuning"]}
        bad = [f"{k} = {pc.get(k, '').strip()} (rule: {v})" for k, v in want.items() if pc.get(k, "").strip().upper() != v.upper()]
        if int(pc.get("transpose", "0")):
            bad.append("transpose must be 0")
        for role in ("lead", "guitar", "echo"):
            ti, prog = r[role]
            sec = f"track {ti}"
            if not cfg.has_section(sec):
                bad.append(f"[{sec}] is missing")
                continue
            s = cfg[sec]
            vno = int(s.get("tn_voice", pc.get("tn_voice", "0")))
            if (s.get("mode", "melody").strip(), int(s.get("program", "-1")), int(s.get("transpose", "0")), vno) != \
                    ("melody", prog, self.transpose[ti], r["voices"][role]) or int(s.get("octave", "0")):
                bad.append(f"[{sec}] must be mode melody, program {prog}, transpose {self.transpose[ti]}, voice {r['voices'][role]}")
        if bad:
            raise SystemExit(f"music_sections: the recipe does not agree with the rule {self.name}: " + "; ".join(bad))


def _tn_piece(tn, table):
    d = _PLAIN_TN(tn, table)
    if CURRENT is not None and table == CURRENT.table:
        return CURRENT.piece(d)
    return d


def select(cfg, rom, tn_rom):
    """called for every recipe before it is compiled: the recipe's mix becomes the current one, or none. tn_rom: a function that
    gives Terranigma's ROM bytes (read only when the recipe has a [mix])."""
    global CURRENT, _PLAIN_TN
    CURRENT = None
    if not cfg.has_section("mix"):
        return None
    name = cfg["mix"].get("rule", "").strip()
    if name not in RULES:
        raise SystemExit(f"music_sections: unknown rule '{name}' (known: {', '.join(sorted(RULES))})")
    if _PLAIN_TN is None:
        _PLAIN_TN = M.tn_piece
        M.tn_piece = _tn_piece
    mix = Mix(name, cfg["mix"]["layout"], rom, tn_rom())
    mix.check(cfg)
    CURRENT = mix
    return mix


def velocities(track):
    """{SoE tick: velocity} of the notes of a replaced track that carry their own velocity ({} without a mix)"""
    return CURRENT.velocity.get(track, {}) if CURRENT is not None else {}


def report():
    """what the build report says about the mix (None without one)"""
    if CURRENT is None:
        return None
    c = CURRENT
    return {"rule": c.name, "bars": c.bars, "layout": [(s, mb + 1, ob + 1, n, tie) for s, mb, ob, n, tie in c.seg],
            "notes": {"lead": len(c.lead), "guitar": len(c.guitar), "echo": len(c.echo)}, "moves": c.moves, "friction_s": c.friction}
