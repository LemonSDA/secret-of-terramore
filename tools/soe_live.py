"""Which bytes of the sound RAM a music group can read while it is loaded, and which records of its load list write none
of them ("dead"). Used by the builder for the recipe key `drop_records` (tools/m6_boss.py): a record may be left out
of the list only if nothing that can run while the group is loaded reaches a byte it writes; after the build every
reachable byte in the room of the dropped records must be written by a record of ours, and every pointer it is reached
through as well (drop_check).

Mark from the roots:
  roots   the song table entry of the group's music and its sequence (soe_music.sequence_bytes, follows F6 calls),
  every effect table entry the lists write (any effect number could be requested while the group is loaded), the echo
  set table entries and their sets.
  edges   sequence -> programs (F5, the program lists of F6); effect record -> the programs of its layers; program ->
  its table entry and record, volume / pitch / pan envelope (table entry and first byte: SoE writes every envelope as
  one record of its own, so the record that holds the start holds the envelope), sample envelope, directory entry ->
  sample (from start - 3, the tuning word, to the end block).

  python tools/soe_live.py ROM MUSIC     list the group's records (live / dead / ours) of MUSIC (hex) in ROM
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soe_music  # noqa: E402

w16 = soe_music.w16
PB = soe_music.PTR_BLOCK


def _tbl(a, off):
    return w16(a, PB + off)


def piece_programs(img):
    progs = set()
    for _span, (lines, _stop) in soe_music.regions(img).items():
        for _p, b, _text in lines:
            if b[0] == 0xF5:
                progs.add(b[1])
            if b[0] == 0xF6:
                progs |= {x for x in b[11:] if x != 0xFF}
    return progs


def writers(img):
    """per sound RAM address the last record that writes it: ("base" | "group", index) or None"""
    own = [None] * 0x10000
    for name, recs in (("base", img.base), ("group", img.records)):
        for i, (ln, _src, dst) in enumerate(recs):
            if dst < 0x100:
                continue
            for x in range(dst, min(0x10000, dst + ln)):
                own[x] = (name, i)
    return own


def _sample_end(a, start):
    x = start
    while x < 0x10000 - 9:
        if a[x] & 1:
            return x + 9
        x += 9
    return x


def program_refs(img, p, pointers=False):
    """[(kind, start, end)] of everything program p reads; pointers: [(kind, start, end, address of the pointer it is reached
    through or None for a table of the driver at a fixed place)]"""
    a = img.aram
    ent = _tbl(a, 2) + 2 * p
    at = w16(a, ent)
    out = [("program_entry", ent, ent + 2, None), ("program", at, at + 6, ent)]
    b = a[at:at + 6]
    if b[0] & 0x01:
        e_ = _tbl(a, 4) + 2 * b[1]
        out += [("volume_env_entry", e_, e_ + 2, None), ("volume_env", w16(a, e_), w16(a, e_) + 1, e_)]
    if b[0] & 0x02:
        e_ = _tbl(a, 10) + 2 * b[2]
        e = w16(a, e_)
        out += [("sample_env_entry", e_, e_ + 2, None), ("sample_env", e, e + 9, e_)]
        srcn = a[e + 8]
    else:
        srcn = b[2]
    if b[0] & 0x04:
        e_ = _tbl(a, 6) + 2 * b[3]
        out += [("pitch_env_entry", e_, e_ + 2, None), ("pitch_env", w16(a, e_), w16(a, e_) + 1, e_)]
    if b[0] & 0x08:
        e_ = _tbl(a, 8) + 2 * b[4]
        out += [("pan_env_entry", e_, e_ + 2, None), ("pan_env", w16(a, e_), w16(a, e_) + 1, e_)]
    d = 0x1F00 + 4 * srcn
    s = w16(a, d)
    out += [("dir", d, d + 4, None)]
    if s >= 3:
        out += [("sample", s - 3, _sample_end(a, s), d)]
    return out if pointers else [r[:3] for r in out]


def live(img, music, via=None):
    """{sound RAM address: set of reasons} of everything the group of `music` can read. via (a dict, optional): filled with
    {address: set of the addresses of the pointers it is reached through} (None: a table of the driver itself, at a fixed place;
    the song's bytes count as reached through the song table entry)"""
    a = img.aram
    own = writers(img)
    out = defaultdict(set)

    def mark(s, e, why, ptr):
        for x in range(s, min(e, 0x10000)):
            out[x].add(why)
            if via is not None:
                via.setdefault(x, set()).add(ptr)
    st = _tbl(a, 26)
    mark(st + 2 * music, st + 2 * music + 2, "song entry", None)
    for x in soe_music.sequence_bytes(img):
        mark(x, x + 1, f"song {music:02X}", st + 2 * music)
    progs = {p: {"song"} for p in piece_programs(img)}
    et = _tbl(a, 14)
    for i in range(101):
        ent = et + 2 * i
        if own[ent] is None:
            continue
        at = w16(a, ent)
        n = a[at]
        if at < 0x100:
            continue
        mark(ent, ent + 2, f"fx{i:02X} entry", None)
        mark(at, at + 1, f"fx{i:02X}", ent)      # the driver reads the count byte whatever lies there
        if not 0 < n <= 8:
            continue
        mark(at, at + 1 + 8 * n, f"fx{i:02X}", ent)
        for k in range(n):
            progs.setdefault(a[at + 1 + 8 * k], set()).add(f"fx{i:02X}")
    ec = _tbl(a, 12)
    for k in range(2):
        mark(ec + 2 * k, ec + 2 * k + 2, f"echo set {k} entry", None)
        e = w16(a, ec + 2 * k)
        mark(e, e + 12, f"echo set {k}", ec + 2 * k)
    for p, why in sorted(progs.items()):
        for kind, s, e, ptr in program_refs(img, p, pointers=True):
            mark(s, e, f"p{p} {kind}", ptr)
    return out


def drop_check(img, music, dropped):
    """what the group of `music` can read in the room of the dropped records [(length, src, dst)] must come from records
    of ours (source bank >= $F0: the builder's own data), and every pointer it is reached through as well (a pointer
    of SoE's that still leads into the room reads whatever lies there now). [(address, reasons, why)] of the bytes
    that break it."""
    own = writers(img)
    via = {}
    lv = live(img, music, via)
    recs = {"base": img.base, "group": img.records}

    def ours(x):
        w = own[x]
        return w is not None and (recs[w[0]][w[1]][1] >> 16) >= 0xF0
    room = sorted({x for ln, _s, dst in dropped for x in range(dst, dst + ln)})
    bad = []
    for x in room:
        if not lv.get(x):
            continue
        if not ours(x):
            bad.append((x, sorted(lv[x]), "written by no record of ours"))
            continue
        for p in sorted(q for q in via.get(x, ()) if q is not None):
            if not (ours(p) and ours(p + 1)):
                bad.append((x, sorted(lv[x]), f"reached through ${p:04X}, which no record of ours writes"))
                break
    return bad


def records(img, music):
    """[{"i", "dst", "len", "src", "ours", "left" (bytes the record still holds in the final image), "dead", "reached_by"}]"""
    own = writers(img)
    lv = live(img, music)
    rows = []
    for i, (ln, src, dst) in enumerate(img.records):
        if dst < 0x100:
            continue
        mine = [x for x in range(dst, min(0x10000, dst + ln)) if own[x] == ("group", i)]
        hits = sorted({r for x in mine for r in lv.get(x, ())})
        ours = (src >> 16) >= 0xF0
        rows.append({"i": i, "dst": dst, "len": ln, "src": src, "ours": ours, "left": len(mine),
                     "dead": (not ours) and bool(mine) and not hits, "reached_by": hits})
    return rows


def main():
    rom = Path(sys.argv[1]).read_bytes()
    music = int(sys.argv[2], 16)
    img = soe_music.Image(rom, music)
    rows = records(img, music)
    for r in rows:
        mark = "dead" if r["dead"] else ("ours" if r["ours"] else "live")
        print(f"#{r['i']:3d} ${r['dst']:04X}-${r['dst'] + r['len'] - 1:04X} {r['len']:5d} src ${r['src']:06X} {mark} {r['reached_by'][:3]}")
    dead = [r for r in rows if r["dead"]]
    print(f"music ${music:02X} group ${img.group:02X}: {len(rows)} records, {len(dead)} dead ({sum(r['left'] for r in dead)} bytes):",
          ", ".join(f"{r['dst']:04X}" for r in dead))


if __name__ == "__main__":
    main()
