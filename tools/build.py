"""Build the patched ROM: Secret of Evermore (USA) + Ark from the user's Terranigma ROM.

The user's builder calls it with --from-bps. Then the steps are:
 1. check SoE (USA) and Terranigma (J) by SHA-256
 2. extract Ark (tools/tn_extract.py) and convert him (tools/ark_convert.py)
 3. take tile ids from the boy's replaced animations (tools/soe_boy_anims.py) and make Ark's scripts
 (tools/ark_motion.py) in fixed slots
 4. intermediate ROM: SoE + patch/evernigma.bps (contains no Terranigma data)
 5. manifest check: every region of tools/builder_manifest.json is unchanged (kind 'original') or $FF (kind 'fill') in
 the intermediate ROM
 6. builder step: write Ark's data, sounds and music into the intermediate ROM, checksum -> build/evernigma.sfc

Without --from-bps (the developer build) the intermediate ROM is assembled from the hack's source and the BPS is made
from it. That part needs files that are not in this repository (the assembly source, asar, Flips and some developer
tools).
Usage: python tools/build.py --soe PATH --tn PATH --from-bps patch/evernigma.bps [--release]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ark_area_palettes  # noqa: E402
import ark_clone_palette  # noqa: E402
import ark_combat  # noqa: E402
import ark_poses  # noqa: E402
import ark_spear  # noqa: E402
import soe_title  # noqa: E402
import soe_logo  # noqa: E402
import tn_icons  # noqa: E402
import thraxx_music  # noqa: E402
import ivor_music  # noqa: E402
import area_music  # noqa: E402
import fx_guard  # noqa: E402
import tn_sfx  # noqa: E402
import ark_convert  # noqa: E402
import ark_dust  # noqa: E402
import ark_motion  # noqa: E402
import soe_boy_anims  # noqa: E402
import tn_extract  # noqa: E402
import hud_portrait  # noqa: E402
import ark_weapons  # noqa: E402
# The developer part (testenv, ark_menus, rom_space, west_mirror_check, safe_delete) is imported only by the developer
# build, never by the user's (--from-bps); these modules are not in this repository.
if "--from-bps" not in sys.argv:
    import testenv  # noqa: E402,F401

REPO = Path(__file__).resolve().parent.parent
BUILD = REPO / "build"
GEN = BUILD / "gen"
ASAR = Path.home() / ".local" / "bin" / "asar.exe"
FLIPS = Path.home() / ".local" / "bin" / "flips.exe"
MANIFEST = REPO / "tools" / "builder_manifest.json"
SOE_SHA256 = "17C864A76D498FEB6479EEE8E7D6807B951C66225033228622BB66754BAAB1DB"
SIZE = 4 * 1024 * 1024

PROGRESS_TRIES, PROGRESS_WAIT_S = 2, 0.05   # a marker that cannot be written is tried once more, then left out


def progress(percent, step=""):
    """The build's real steps in percent for the progress bar of the Windows program (builder/terramore_gui.py), when
    TERRAMORE_PROGRESS is set (only the program sets it).

    Every step is a NEW marker file "<path>.<percent>": nothing is replaced or renamed (on Windows a rename fails
    while any process has the target open, a virus scanner for example), the window only lists the folder and opens no
    file. The progress never stops the build: a marker that cannot be written is tried once more and then left out,
    the error goes to stderr."""
    path = os.environ.get("TERRAMORE_PROGRESS")
    if not path:
        return
    marker = f"{path}.{max(0, min(int(percent), 100)):03d}"
    err = None
    for _ in range(PROGRESS_TRIES):
        try:
            with open(marker, "w", encoding="utf-8") as f:
                f.write(step)
            return
        except OSError as e:
            err = e
            time.sleep(PROGRESS_WAIT_S)
    try:
        print(f"progress {percent} % ({step}) not written, the build goes on: {err!r}", file=sys.stderr)
    except Exception:       # not even the log may stop the build
        pass


META_LIMIT = 0x4000  # bytes reserved for Ark metasprites (tools/builder_manifest.json, src/constants.asm)
TILE8_SIZE, TILE16_SIZE = 34, 128  # 8x8: mask 0 + 16 bytes, twice; 16x16: raw 128 bytes


def f(cpu):
    return cpu & 0x3FFFFF


def sha256(b):
    return hashlib.sha256(b).hexdigest().upper()


def fix_checksum(rom):
    rom[0xFFDC:0xFFE0] = b"\xFF\xFF\x00\x00"
    s = sum(rom) & 0xFFFF
    rom[0xFFDC:0xFFE0] = bytes([(s ^ 0xFFFF) & 0xFF, (s ^ 0xFFFF) >> 8, s & 0xFF, s >> 8])


def all_frame_ops(soe):
    """Frame opcodes of the replaced boy animations: [(kind, set, dir, frame, address, yield)]."""
    return [(kind, s, d, n, a, y) for kind in soe_boy_anims.KINDS
            for s, d, n, a, y, _ in soe_boy_anims.frame_ops(soe, kind)]


def layout(conv, meta_base, tile_base, tile2=None):
    """Addresses of Ark's metasprites and tiles (deterministic order). tile2 = (base, size,
    keep): a 16x16 tile that would end within `keep` bytes of the end of bank $F1 goes to the second tile bank (the
    order stays; earlier tiles keep their addresses). Returns the bytes used in bank $F1 and in the second bank."""
    meta_addr, off = {}, 0
    for key in sorted(conv["metasprites"], key=lambda k: (ark_convert.KINDS.index(k[0]), "NESW".index(k[1]), k[2])):
        meta_addr[key] = meta_base + off
        off += len(conv["metasprites"][key])
    if off > META_LIMIT:
        raise SystemExit(f"Ark metasprites need {off} bytes, {META_LIMIT} reserved")
    tile_addr, a = {}, tile_base
    for i, _ in conv["tiles8"]:
        tile_addr[(0, i)] = a
        a += TILE8_SIZE
    if a > tile_base + 0x10000 - (tile2[2] if tile2 else 0):
        raise SystemExit("Ark 8x8 tiles do not fit into bank $F1 (the second tile bank takes 16x16 tiles only)")
    used1, b = a - tile_base, None
    for i, _ in conv["tiles16"]:
        if b is None and tile2 and a + TILE16_SIZE > tile_base + 0x10000 - tile2[2]:
            used1, b = a - tile_base, tile2[0]
        if b is None:
            tile_addr[(1, i)] = a
            a += TILE16_SIZE
        else:
            tile_addr[(1, i)] = b
            b += TILE16_SIZE
    if b is None:
        used1 = a - tile_base
    # 8x8 tiles for the second bank (the skid dust, conv["tiles8_bank2"]) after its 16x16 tiles; bank $F1 stays as it
    # was (its 8x8 path takes any bank: source table bank byte = bank - $51 >= $80)
    for i, _ in conv.get("tiles8_bank2", []):
        if b is None:
            b = tile2[0]
        tile_addr[(0, i)] = b
        b += TILE8_SIZE
    used2 = (b - tile2[0]) if b is not None else 0
    if tile2 and used2 > tile2[1]:
        raise SystemExit(f"Ark tiles need {used2} bytes in the second tile bank, {tile2[1]} reserved")
    return meta_addr, tile_addr, used1, used2


def script_frame_ops(scripts):
    """Addresses of the $2B opcodes in Ark's own scripts."""
    # Ark's own FALL_1 script has three parts, each ending with a loop opcode
    return sorted({addr + off for (typ, *_), (addr, data, _) in scripts.items()
                   for off in ark_motion.frame_opcodes(data, whole=typ == "pose")})


def generate_guard(soe, scripts, combat):
    """Developer build only: a runtime check script with the whitelist of $2B opcodes (patched boy scripts + Ark's own
    scripts)."""
    addrs = [a for *_, a, _ in all_frame_ops(soe)] + [c[4] for c in combat] + script_frame_ops(scripts)
    # the two frames of SoE's title script that show the copyright lines and "Press START" with the version line
    # (tools/soe_logo.py FRAMES: opcode $2B, the metasprites in bank $F0)
    if ark_motion.constants().get("ARK_TITLE_LOGO", 0):
        addrs += sorted(soe_logo.FRAMES.values())
    head = "ARK_GUARD_WHITELIST = {" + ", ".join(f"0x{a:06X}" for a in addrs) + "}\n"
    GEN.mkdir(parents=True, exist_ok=True)
    (GEN / "ark_guard.lua").write_text(head + (REPO / "tools" / "lua" / "ark_guard.lua").read_text(encoding="utf-8"),
                                       encoding="utf-8")


def generate_asm(soe, conv, meta_addr, tile_addr, scripts, combat):
    lines = ["; generated by tools/build.py - do not edit", ""]
    lines.append("; animation table $C4:0000: the boy's walk/run entries -> copies of his scripts with Ark frames")
    for (typ, kind, s, d, *_), (addr, _, entry) in sorted(scripts.items(), key=lambda kv: kv[1][0]):
        if entry is not None:
            lines.append(f"org ${entry:06X} : dl ${addr:06X}   ; {kind} set {s} {d}")
    lines.append("")
    lines.append("; boy stand/walk/run scripts of all weapon sets: frame opcode -> $2B (bank hook), Ark metasprite")
    for kind, s, d, n, addr, yield_bit in all_frame_ops(soe):
        meta = meta_addr[conv["frame_map"][(kind, d, n)]]
        lines.append(f"org ${addr:06X} : db ${0x2B | yield_bit:02X} : dw ${meta & 0xFFFF:04X}   ; {kind} set {s} {d} {n}")
    lines.append("")
    lines.append("; boy attack/dodge/hit/cast scripts (tools/ark_combat.py): frame opcode -> $2B, Ark metasprite")
    for kind, s, d, n, addr, yield_bit, meta in combat:
        lines.append(f"org ${addr:06X} : db ${0x2B | yield_bit:02X} : dw ${meta & 0xFFFF:04X}   ; {kind} set {s} {d} {n}")
    lines.append("")
    lines.append("; 8x8 tile source table $D8:0000 (3 bytes per id), raw tiles, bank byte = bank - $51")
    for (ns, tid), ptr in sorted(tile_addr.items()):
        if ns == 0:
            lines.append(f"org ${0xD80000 + 3 * tid:06X} : dw ${ptr & 0xFFFF:04X} : db ${(ptr >> 16) - 0x51:02X}   ; id {tid:#x}")
    lines.append("")
    lines.append("; 16x16 tile source table $EC:0000 (3 bytes per id), raw 128 bytes, bank byte = bank - $D9 (< $80)")
    for (ns, tid), ptr in sorted(tile_addr.items()):
        if ns == 1:
            bank = (ptr >> 16) - 0xD9
            assert 0 <= bank < 0x80
            lines.append(f"org ${0xEC0000 + 3 * tid:06X} : dw ${ptr & 0xFFFF:04X} : db ${bank:02X}   ; id {tid:#x}")
    lines.append("")
    lines.append("; Ark's combat images for src/combat.asm (metasprite addresses in ARK_META_BANK),")
    lines.append("; per direction N, E, S, W: stab images 0-4, rushing images 0-7; hit images 0-2")
    lines.append("org ARK_TABLES")
    # slicer images 0-6 (lunge) and 7 (end); spinner images 0-4; jump images 0-3, running jump 0-2, landing-run 0-1
    for kind, n in (("stab", 5), ("rush", 8), ("hit", 3), ("slicer", 8), ("spinner", 5), ("jump", 4), ("runjump", 3),
                    ("runland", 2)):
        lines.append(f"ark_ms_{kind}:")
        for d in "NESW":
            lines.append("    dw " + ", ".join(f"${meta_addr[(kind, d, i)] & 0xFFFF:04X}" for i in range(n)) + f"   ; {d}")
    # slider images 0-7 and spinner landing images 0-1 per direction (src/spin.asm)
    for kind, n, label in (("slider", 8, "slider"), ("spinnerland", 2, "spinland")):
        lines.append(f"ark_ms_{label}:")
        for d in "NESW":
            lines.append("    dw " + ", ".join(f"${meta_addr[(kind, d, i)] & 0xFFFF:04X}" for i in range(n)) + f"   ; {d}")
    # guard per direction: image 0 (with the X flash), image 1 (body) (src/guard.asm)
    lines.append("ark_ms_guard:")
    for d in "NESW":
        lines.append(f"    dw ${meta_addr[('guardflash', d, 0)] & 0xFFFF:04X}, ${meta_addr[('guard', d, 1)] & 0xFFFF:04X}   ; {d}")
    # Terranigma's idle images 0-4 (front only) for the controlled Ark (src/motion.asm)
    lines.append("ark_ms_idle:")
    lines.append("    dw " + ", ".join(f"${meta_addr[('idle', 'S', i)] & 0xFFFF:04X}" for i in range(5)))
    # Terranigma's town idle images 0-4 (rest, breathing 2, blinking 2; src/motion.asm)
    lines.append("ark_ms_townidle:")
    lines.append("    dw " + ", ".join(f"${meta_addr[('townidle', 'S', i)] & 0xFFFF:04X}" for i in range(5)))
    lines.append("ark_ms_vomit:")  # being sick, 2 images (src/motion.asm ark_idle)
    lines.append("    dw " + ", ".join(f"${meta_addr[('vomit', 'S', i)] & 0xFFFF:04X}" for i in range(2)))
    lines.append("ark_ms_death:")  # Terranigma's death, images 0-7 (catalog 0/15; src/death.asm)
    lines.append("    dw " + ", ".join(f"${meta_addr[('death', 'S', i)] & 0xFFFF:04X}" for i in range(8)))
    # Ark standing, front, for the menu figures drawn from a fixed pointer (src/portraits.asm)
    lines.insert(0, f"ARK_MS_STAND_S = ${meta_addr[('stand', 'S', 0)]:06X}   ; Ark standing, front (src/portraits.asm)")
    # address ranges (start, end exclusive) of the west images per kind, for the choice of Ark's mirrored shadow by
    # the image shown (src/hit.asm ark_shadow_attr)
    lines.append("ark_west_ranges:")
    west = []
    for kind in ark_convert.KINDS:
        keys = sorted((a, key) for key, a in meta_addr.items() if key[0] == kind and key[1] == "W")
        if keys:
            last_a, last_key = keys[-1]
            west.append((keys[0][0] & 0xFFFF, (last_a + len(conv['metasprites'][last_key])) & 0xFFFF, kind))
    # src/hit.asm scans the ranges upwards and stops at the first one above the image; that needs them sorted and
    # disjoint (the layout gives that order already)
    west.sort()
    for (lo, hi, kind), nxt in zip(west, west[1:] + [None]):
        if not lo < hi or (nxt and hi > nxt[0]):
            raise SystemExit(f"west image ranges not sorted and disjoint at {kind} (${lo:04X}..${hi:04X})")
        lines.append(f"    dw ${lo:04X}, ${hi:04X}   ; {kind} W")
    n_west = len(west)
    # per 256-byte page of image addresses: the first range ending above the page start (index * 4); src/hit.asm starts
    # its scan there, every range before it ends at or below every image address of the page
    pages = [next((i * 4 for i, (_, hi, _) in enumerate(west) if hi > p * 256), n_west * 4)
             for p in range((west[-1][1] + 255) // 256)]
    # check: for every metasprite address of Ark the scan from the page start gives the full scan's answer
    for a in sorted({v & 0xFFFF for v in meta_addr.values()}):
        full = any(lo <= a < hi for lo, hi, _ in west)
        p = a >> 8
        part = p < len(pages) and any(lo <= a < hi for lo, hi, _ in west[pages[p] // 4:])
        if full != part:
            raise SystemExit(f"ark_west_page gives another answer than the full scan for ${a:04X}")
    lines.append("ark_west_page:")
    for i in range(0, len(pages), 16):
        lines.append("    db " + ", ".join(f"${v:02X}" for v in pages[i:i + 16]))
    lines.append(f"ARK_WEST_PAGES = {len(pages)}")
    # address ranges (start, end exclusive) of the standing script poses per kind and direction, for Ark's stand
    # shadow where a pose script sets none (src/shadow.asm)
    lines.append("ark_shadow_ranges:")
    n_shadow = 0
    for kind in SHADOW_POSE_KINDS:
        for d in ("N", "E", "S", "W", "-"):
            keys = sorted((a, key) for key, a in meta_addr.items() if key[0] == kind and key[1] == d)
            if keys:
                last_a, last_key = keys[-1]
                lines.append(f"    dw ${keys[0][0] & 0xFFFF:04X}, ${(last_a + len(conv['metasprites'][last_key])) & 0xFFFF:04X}"
                             f"   ; {kind} {d}")
                n_shadow += 1
    lines.append(f"ARK_SHADOW_RANGES = {n_shadow}")
    lines.append("assert pc() <= ARK_WPAL   ; the weapon palettes follow the tables")
    lines.append("assert pc() <= ARK_TITLE_META   ; the title metasprites stand in the tables region")
    lines.append(f"ARK_WEST_RANGES = {n_west}")
    GEN.mkdir(parents=True, exist_ok=True)
    (GEN / "generated.asm").write_text("\n".join(lines) + "\n", encoding="utf-8")


# Ark's standing script poses that get the stand shadow where their script sets none (the boy's images there carry a
# painted shadow): the victory pose, holding up, crouching, the stick, pose B, casting, the idles
SHADOW_POSE_KINDS = ("victory", "raise", "squat", "throw", "overhead", "cast", "idle", "townidle", "vomit", "wsit", "wup",
                     "hoist", "toss")  # the stick held over the head and thrown (Terranigma's jar)


def builder_data(conv, meta_addr, tile_addr, scripts, soe, tn=None, version_line=None):
    """(cpu address, bytes) pairs the builder writes."""
    out = [(meta_addr[k], m) for k, m in conv["metasprites"].items()]
    out += [(addr, data) for addr, data, _ in scripts.values()]
    for i, t in conv["tiles8"] + conv.get("tiles8_bank2", []):
        out.append((tile_addr[(0, i)], b"\x00" + t[:16] + b"\x00" + t[16:]))
    for i, t in conv["tiles16"]:
        out.append((tile_addr[(1, i)], t))
    for k in range(8):
        out.append((0xD0AD0D + 0x20 * k, conv["palette"]))
    # the area palettes of the boy ($23CD != 0: Wall Face's maps, map $48) as Ark's colours
    out += ark_area_palettes.derive(soe, conv["palette"])
    # a palette per SoE weapon (Ark's colours, colour 10 = the spear colour of its Terranigma weapon), region
    # ark_weapon_palettes (ARK_WPAL); the weapon records point there (src/spearcolor.asm)
    wpal = ark_motion.constants()["ARK_WPAL"]
    blob = (REPO / "assets" / "ark" / "spear_palettes.bin").read_bytes()
    for wid, pal in ark_spear.weapon_palettes(conv["palette"], blob).items():
        out.append((wpal + 0x20 * ark_spear.slot(wid), pal))
    # the palette of Ark's clone, SoE's clone colouring applied to Ark's colours (src/clone.asm)
    if ark_motion.constants().get("ARK_CLONE", 0):
        out.append((ark_motion.constants()["ARK_CLONE_PAL"], ark_clone_palette.derive(soe, conv["palette"])))
    # the film title's four marquee tiles from SoE's letters (tools/soe_title.py)
    consts = ark_motion.constants()
    if consts.get("ARK_FILM_TITLE", 0):
        out += soe_title.builder_data(soe, consts["ARK_TITLE"])
    # "SECRET of TERRAMORE" and the version line on the title screen (tools/soe_logo.py, src/logo.asm)
    if consts.get("ARK_TITLE_LOGO", 0):
        out += soe_logo.builder_data(soe, consts, version_line)
    # Terranigma's jump, stab and slicer sounds (sound lists, samples; tools/tn_sfx.py)
    if consts.get("ARK_TN_SFX", 0) and tn is not None:
        out += tn_sfx.builder_data(soe, tn, consts["ARK_SFX"], consts)
    return out


def check_manifest(base, soe, manifest):
    problems = []
    for r in manifest["regions"]:
        a, n = f(int(r["address"], 16)), r["length"]
        chunk = base[a:a + n]
        if r["kind"] == "fill" and chunk != b"\xFF" * n:
            problems.append(r["name"])
        if r["kind"] == "original" and chunk != soe[a:a + n]:
            problems.append(r["name"])
    return problems


def tn_windows_in(data, blobs, size=16, ignore=b"", span=None):
    """16-byte windows of Terranigma-derived data found in data. Windows of one
    repeated byte and windows that also occur in `ignore` (the SoE original:
    coincidental low-entropy matches) do not count. span (p0, p1): progress() from p0 to p1 percent over the bytes checked."""
    hits = 0
    total, done = max(1, sum(len(b) for b in blobs)), 0
    for b in blobs:
        for i in range(0, len(b) - size + 1):
            if span and i % 8192 == 0:
                progress(span[0] + (span[1] - span[0]) * (done + i) // total, "checking the result")
            w = b[i:i + size]
            if len(set(w)) > 1 and w in data and w not in ignore:
                hits += 1
        done += len(b)
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--soe", default=str(REPO / "roms" / "soe_u.sfc"))
    ap.add_argument("--tn", default=str(REPO / "roms" / "terranigma_j.sfc"))
    ap.add_argument("--from-bps", help="the user's builder: the intermediate ROM from this BPS, no assembler")
    ap.add_argument("--release", action="store_true", help="a release: the title shows src/version.txt alone; without it an internal build: \"<version>-dev (XXXX)\", XXXX from the ROM with an empty version line (tools/soe_logo.py dev_id)")
    a = ap.parse_args()
    report = {}
    # developer build only: no control characters in the text files
    if not a.from_bps:
        ctrl = subprocess.run([sys.executable, str(REPO / "tools" / "ctrl_char_check.py")], capture_output=True, text=True)
        if ctrl.returncode:
            raise SystemExit("control characters in text files: " + ctrl.stdout)
    BUILD.mkdir(parents=True, exist_ok=True)
    soe = Path(a.soe).read_bytes()
    if sha256(soe) != SOE_SHA256:
        raise SystemExit("unsupported SoE ROM")
    progress(2, "Secret of Evermore checked")
    tn, tn_key, tn_v = tn_extract.load(a.tn)
    frames, tiles, pal = tn_extract.extract(tn, tn_v)
    progress(5, "Ark's images from Terranigma")
    out = REPO / "assets" / "ark"
    out.mkdir(parents=True, exist_ok=True)
    (out / "frames.json").write_text(json.dumps({"version": tn_key, "frames": frames,
                                                 "animations": tn_v.get("animations", {})}, indent=1), encoding="utf-8")
    (out / "tiles.bin").write_bytes(tiles)
    (out / "palette.bin").write_bytes(pal)
    (out / "spear.bin").write_bytes(tn_extract.spear_colors(tn, tn_v))
    sp = int(tn_v["spear_palettes"], 16)  # the 8 spear palettes of all weapons
    (out / "spear_palettes.bin").write_bytes(tn[sp:sp + 12 * tn_v["spear_palette_count"]])
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    pools, _, _, _ = soe_boy_anims.pools(soe)
    pools = ark_dust.reserve(pools)  # the dust tiles' ids stay free for them
    pools = soe_logo.reserve(pools)  # the four tiles of the version line on the title screen
    conv = ark_convert.convert(pools)
    progress(19, "Ark's tiles converted")
    # Terranigma's skid dust (tools/ark_dust.py, tile recipe, src/dust.asm), in tile bank $F3
    conv["tiles8_bank2"] = ark_dust.dust_tiles(tn, tn_v)
    # Ark's head as the HUD portrait (tools/hud_portrait.py): the 16x16 tile id of the boy's portrait ($07AB, used
    # only by the portrait metasprite $CC:37AC) points at a raw tile in ark_tiles
    conv["tiles16"].append((hud_portrait.PORTRAIT_ID, hud_portrait.portrait_tile(frames, tiles)))
    conv["tiles16"] += tn_icons.tiles(soe, tn)  # Terranigma's weapon symbols, builder rule
    region = {r["name"]: r for r in manifest["regions"]}
    meta_base = int(region["ark_metasprites"]["address"], 16)
    tile_base = int(region["ark_tiles"]["address"], 16)
    keep = ark_motion.constants()["ARK_TILE_KEEP"]  # the reserve of bank $F1 stays free
    tile2 = (int(region["ark_tiles2"]["address"], 16), region["ark_tiles2"]["length"], keep)
    meta_addr, tile_addr, tile_bytes, tile2_bytes = layout(conv, meta_base, tile_base, tile2)
    report["tiles2_bytes"] = tile2_bytes
    if tile_bytes > region["ark_tiles"]["length"]:
        raise SystemExit(f"Ark tiles need {tile_bytes} bytes, {region['ark_tiles']['length']} reserved")
    scripts = ark_motion.build_scripts(soe, meta_addr, conv["frame_map"])
    combat = ark_combat.in_place(soe, meta_addr)
    # the boy's script poses (loot, raise, fall, swirl, sleep, idle...)
    combat += ark_poses.in_place(soe, meta_addr, skip={c[4] for c in combat})
    progress(27, "Ark's animations")
    if not a.from_bps:
        generate_asm(soe, conv, meta_addr, tile_addr, scripts, combat)
        # Terranigma names and attack values, dialogue texts (tools/ark_weapons.py)
        (GEN / "weapons.asm").write_text("\n".join(ark_weapons.asm_lines(soe)) + "\n", encoding="utf-8")
        # key texts and Control Prefs for Ark's fixed layout (tools/ark_menus.py)
        import ark_menus
        (GEN / "menus.asm").write_text("\n".join(ark_menus.asm_lines(soe)) + "\n", encoding="utf-8")
        # the pointers of the title logo's tiles, the version tiles and the two script frames (tools/soe_logo.py)
        (GEN / "logo.asm").write_text("\n".join(soe_logo.asm_lines(soe, ark_motion.constants())) + "\n", encoding="utf-8")
        generate_guard(soe, scripts, combat)
        # ids and regions for the developers' runtime checks
        (GEN / "ark_ids.json").write_text(json.dumps({
            "ids8": sorted(i for i, _ in conv["tiles8"] + conv["tiles8_bank2"]), "ids16": sorted(i for i, _ in conv["tiles16"]),
            "metasprites": [meta_base, meta_base + META_LIMIT],
            "metasprite_map": {f"{addr:06X}": list(key) for key, addr in meta_addr.items()},
            "scripts": {f"{v[0]:06X}": list(k) for k, v in scripts.items()},
            "pools": {k: {"ids8": len(v[0]), "ids16": len(v[1])} for k, v in pools.items()}}, indent=1),
            encoding="utf-8")
    # 4. intermediate ROM (for the user's builder from the BPS, no assembler)
    base_path = BUILD / "evernigma_base.sfc"
    if a.from_bps:
        import bps as bps_tool
        base = bytearray(bps_tool.apply(Path(a.from_bps).read_bytes(), soe))
    else:
        base_path.write_bytes(soe + b"\xFF" * (SIZE - len(soe)))
        r = subprocess.run([str(ASAR), "--fix-checksum=off", "--symbols=wla",
                            f"--symbols-path={BUILD / 'gen' / 'evernigma.sym'}", str(REPO / "src" / "main.asm"),
                            str(base_path)], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("asar failed:\n" + r.stdout + r.stderr)
        base = bytearray(base_path.read_bytes())
        assert len(base) == SIZE, len(base)
        fix_checksum(base)
        base_path.write_bytes(base)
    progress(28, "patch applied")
    # 5. manifest
    problems = check_manifest(base, soe, manifest)
    report["manifest_problems"] = problems
    if problems:
        raise SystemExit(f"manifest check failed: {problems}")
    # 6. BPS
    if a.from_bps:
        bps = Path(a.from_bps)
        report["bps_roundtrip_equal"] = True
    else:
        bps = BUILD / "evernigma.bps"
        import safe_delete  # developer part only (the one way our tools delete)
        if bps.exists():
            safe_delete.unlink(bps)
        r = subprocess.run([str(FLIPS), "--create", "--bps", a.soe, str(base_path), str(bps)], capture_output=True, text=True)
        if r.returncode != 0 or not bps.exists():
            raise SystemExit("flips create failed:\n" + r.stdout + r.stderr)
        check = BUILD / "evernigma_base_check.sfc"
        r = subprocess.run([str(FLIPS), "--apply", str(bps), a.soe, str(check)], capture_output=True, text=True)
        report["bps_roundtrip_equal"] = check.read_bytes() == bytes(base)
        safe_delete.unlink(check)
    # an internal build first gets an empty version line (its id is taken from the finished ROM below)
    data = builder_data(conv, meta_addr, tile_addr, scripts, soe, tn, None if a.release else "")
    progress(29, "graphics and sounds placed")
    # the music of Thraxx' room, thraxx_A, from Terranigma's boss theme (tools/thraxx_music.py); it copies the Thraxx
    # load list that tools/tn_sfx.py wrote, so it runs on the ROM with the other builder data
    consts_b = ark_motion.constants()
    # every music rule builds on the ROM before the first of them (`before_music`): a piece that borrows a program
    # from another music's list reads SoE's own list there, not the one a rule before it wrote
    before_music = bytearray(base)
    for addr, b in data:
        before_music[f(addr):f(addr) + len(b)] = b
    before_music = bytes(before_music)
    # a build product for arranging music; it holds Terranigma's data and stays below build/
    if tn is not None and not a.release:
        (REPO / "build" / "before_music.sfc").write_bytes(before_music)
    if consts_b.get("ARK_THRAXX_A", 0) and tn is not None:
        tm_data, report["thraxx_music"] = thraxx_music.builder_data(before_music, tn, consts_b)
        data += tm_data
    progress(41, "music: Thraxx")
    # the music of Ivor Tower, ivor_A2, from Terranigma's castle piece (tools/ivor_music.py), the same way, into its
    # own region behind thraxx_music
    if consts_b.get("ARK_IVOR_A2", 0) and tn is not None:
        im_data, report["ivor_music"] = ivor_music.builder_data(before_music, tn, consts_b)
        data += im_data
    progress(46, "music: Ivor Tower")
    # the market of Nobilia ($14), the flight with the windwalker ($0C) and Omnitopia's tunnels ($1F)
    # (tools/area_music.py), the same way, each into its own region behind ivor_music
    if consts_b.get("ARK_AREA_MUSIC", 0) and tn is not None:
        for i, place in enumerate(area_music.PLACES):
            am_data, report[f"{place}_music"] = area_music.builder_data(place, before_music, tn, consts_b)
            data += am_data
            progress(46 + 48 * (i + 1) // len(area_music.PLACES), f"music: {place}")
    # the effect guard's table from the final load lists (every rule above applied; tools/fx_guard.py)
    if consts_b.get("ARK_FX_GUARD", 0) and consts_b.get("ARK_TN_SFX", 0) and tn is not None:
        after_music = bytearray(base)
        for addr, b in data:
            after_music[f(addr):f(addr) + len(b)] = b
        fg_data, report["fx_guard"] = fx_guard.builder_data(bytes(after_music), soe, consts_b)
        data += fg_data
    progress(96, "sound guard")
    # Terranigma-derived builder data for the window check; the script copies (walk/run, combat) are SoE script bytes
    # plus Ark metasprite addresses that also stand in the boy's patched scripts (asar); so is Ark's own FALL_1 script
    # (script opcodes and the somersault addresses of the patched SWIRL_EXIT)
    copies = {sc_data for (typ, *_), (_, sc_data, _) in scripts.items() if typ in ("copy", "combat", "pose")}
    # the four tiles of the version line (tools/soe_logo.py FONT) are our own pixel work, no Terranigma byte; a tile
    # with only one drawn line can match a run of zeros elsewhere by chance. Every other builder block (Ark's tiles
    # and palette, the music, the logo's tiles) stays in the check.
    lv = consts_b.get("ARK_LOGO_VERSION") if consts_b.get("ARK_TITLE_LOGO", 0) else None
    own = (lambda a_: lv <= a_ < lv + soe_logo.VERSION_N * 128) if lv is not None else (lambda a_: False)
    blobs = [tiles, pal[2:], *[b for a_, b in data if b not in copies and not own(a_)]]
    # the checks "no Terranigma data in the BPS / the intermediate ROM" run where the BPS is made (the developer
    # build); the user's result is checked against package.json's SHA-256
    if not a.from_bps:
        report["bps_tn_windows"] = tn_windows_in(bps.read_bytes(), blobs)
        report["base_tn_windows_not_in_soe"] = tn_windows_in(bytes(base), blobs, ignore=soe)
        if not report["bps_roundtrip_equal"] or report["bps_tn_windows"] or report["base_tn_windows_not_in_soe"]:
            raise SystemExit(f"BPS check failed: {report}")
    progress(98, "checks done")
    # 7. builder step
    rom = bytearray(base)
    for addr, b in data:
        rom[f(addr):f(addr) + len(b)] = b
    fix_checksum(rom)
    # the version line of an internal build, "<version>-dev (XXXX)"
    version = soe_logo.version_text()
    if consts_b.get("ARK_TITLE_LOGO", 0):
        if a.release:
            report["version_line"] = soe_logo.line_text(version, True)
        else:
            report["version_line"] = soe_logo.line_text(version, False, soe_logo.dev_id(rom, consts_b))
            soe_logo.put_version(rom, consts_b, report["version_line"])
    report["version"], report["release"] = version, bool(a.release)
    # every west image is the mirrored east image about the entity x (developer build only; the user's result is the
    # same ROM, checked by its SHA-256)
    if not a.from_bps:
        import west_mirror_check
        west_problems, west_n = west_mirror_check.static_problems(
            bytes(rom), {f"{addr:06X}": list(key) for key, addr in meta_addr.items()})
        report["west_mirror"] = {"west_images": west_n, "problems": west_problems}
        if west_problems or not west_n:
            raise SystemExit(f"west mirror check failed: {west_problems}")
    final = BUILD / "evernigma.sfc"
    final.write_bytes(rom)
    report.update({"terranigma": tn_key, "tiles8": len(conv["tiles8"]), "tiles8_bank2": len(conv["tiles8_bank2"]), "tiles16": len(conv["tiles16"]),
                   "metasprites": len(conv["metasprites"]), "metasprite_bytes": sum(map(len, conv["metasprites"].values())),
                   "tile_bytes": tile_bytes, "patched_frame_ops": len(all_frame_ops(soe)) + len(combat),
                   "base_sha256": sha256(bytes(base)),
                   "bps_sha256": sha256(bps.read_bytes()), "bps_size": bps.stat().st_size,
                   "scripts": len(scripts), "script_frame_ops": len(script_frame_ops(scripts)),
                   "rom_sha256": sha256(bytes(rom)), "rom": str(final.relative_to(REPO))})
    # free bytes per patch region against a fixed reserve (warning only)
    if not a.from_bps:
        import rom_space  # developer part only
        space_warnings, space_rows = rom_space.check(final, BUILD / "gen" / "evernigma.sym")
    else:
        space_warnings, space_rows = [], []
    report["rom_space"] = {r["name"]: {"size": r["size"], "used": r["used"], "free": r["free"]} for r in space_rows}
    report["rom_space_warnings"] = space_warnings
    (BUILD / "build_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    progress(100, "done")
    print(json.dumps(report, indent=1))
    for w in space_warnings:
        print("WARNING", w, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
