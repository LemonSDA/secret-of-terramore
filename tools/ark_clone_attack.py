"""The Ark clone's running jump attack (slider) and slicer: SoE animation scripts with Ark's images and Terranigma's
path.

The path, boxes and images come from the tables of Ark's own moves, measured in Terranigma (J): ark_run_steps,
ark_slide_box, ark_slide_c_img, ark_slide_c_step, ark_skid_steps, ark_slicer_image, ark_slicer_move, ark_slicer_box,
ARK_RJUMP_*, ARK_SLIDE_*, ARK_RUN_HOLD. The height of the running jump (ark_rjump_z) is set by the patch code into the
clone's +$1E (SoE's draw code lifts a body by +$1E / 16 px) from the script's frame counter +$0E.

Script format (SoE's animation interpreter):
  $52                       reset
  $4D lo hi                 +$16 = $2210 (as the boy's attacks)
  $2C shadow (3 bytes)      the stand shadow of the facing
  $5B                       the attacker's position for the hit (as the boy's attacks)
  per frame: $2B lo hi (Ark's metasprite, bank ARK_META_BANK), [$47 dx dy w h: box, centre and size, relative to the
  clone], $48 (SoE's per-frame interruption check, e.g. a hit), $01 (hold 1 frame), $C2 s (step s/4 px along +$22,
  SoE's collision) or $C1 (no step)
  end: $41 $4E (charge 0, as at the end of SoE's attacks) $D3 (cycle end: SoE's AI goes on) $21 $2D
Phases (frames = logic ticks):
  slider  stop (stand image, CLONE_STOP), run-up (run images 6 frames each, run steps 3, 2, 2, CLONE_RUNUP), running
  jump t = 0..ARK_SLIDE_FROM-1 (runjump image 0, run steps; height), slider phase A (image 0, ARK_SLIDE_A, 2 px),
  phase B (images 1-3, until jump tick ARK_SLIDE_C_TICK, 2 px), phase C (ark_slide_c_img / _step, 16), landing-run
  (runland 0 x4, 1 x3, run steps), skid (ARK_SKID_FRAMES, ark_skid_steps); boxes in phases A-C (ark_slide_box per
  image)
  slicer  stop, run-up, the slicer's 25 frames (ark_slicer_image / _move), boxes in frames 0-18 (ark_slicer_box)
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = Path(__file__).resolve().parent.parent
DIRS = ("N", "E", "S", "W")
CLONE_STOP = 12  # frames standing still and facing Ark before each attack
CLONE_RUNUP = 12         # frames running towards Ark before the jump / the slicer
SLIDER_SLOTS = 4         # script slots (256 bytes each) per facing
SLICER_SLOTS = 2
STAND_SHADOW = {"N": 0xCA1081, "E": 0xCA10B1, "S": 0xCA2C4E, "W": 0xCA1111}   # the boy's stand scripts' shadows ($2C), N E S W


# the user's builder has src/constants.asm only, not the other src/*.asm. The tables below are the values of Ark's
# tables in src/ (measured frame data that the patch holds as code tables); in a checkout with src/ the generator
# reads src/ and asserts that both are equal, in the builder's package it uses these.
TABLES = {
    'ark_run_steps': [3, 2, 2],
    'ark_slide_box': [-5, 5, -21, -11, -16, 16, -40, -16, -16, 16, -40, -16, -16, 16, -40, -16, -8, 8, -31, -15, -8, 8, -31, -15, -8, 8, -31, -15, -8, 8, -31, -15, -4, 7, -22, -12, -1, 19, -21, 3, -1, 19, -21, 3, -2, 21, -24, 4, 5, 21, -16, 0, 5, 21, -16, 0, 5, 21, -16, 0, 5, 21, -16, 0, -5, 5, -14, -4, -11, 12, -11, 15, -14, 15, -12, 16, -16, 16, -12, 16, -8, 8, -11, 5, -8, 8, -11, 5, -8, 8, -11, 5, -8, 8, -11, 5, -7, 4, -22, -12, -19, 1, -21, 3, -19, 1, -21, 3, -21, 2, -24, 4, -21, -5, -16, 0, -21, -5, -16, 0, -21, -5, -16, 0, -21, -5, -16, 0],
    'ark_slide_c_img': [4, 4, 5, 5, 6, 7, 4, 4, 5, 5, 6, 7, 4, 4, 5, 5, 4, 4, 5, 5, 6, 6, 7, 7, 4, 4, 5, 5, 6, 6, 7, 7, 4, 4, 5, 5, 6, 6, 7, 7, 4, 4, 5, 5, 6, 6, 7, 7, 4, 4, 5, 5, 6, 6, 7, 7, 4, 4, 5, 5, 6, 6, 7, 7],
    'ark_slide_c_step': [3, 2, 2, 3, 2, 2, 3, 2, 2, 3, 2, 2, 3, 2, 2, 3, 3, 2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3, 2, 3, 2, 2, 3, 2, 2, 3, 2],
    'ark_slide_land_ph': [1, 2, 2, 2],
    'ark_slicer_image': [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 2, 2, 6, 6, 0, 0, 7, 7, 7, 7, 7, 7, 7],
    'ark_slicer_move': [3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 1, 2, 1, 2, 1, 2, 1],
    'ark_slicer_box': [-9, 10, -43, -19, -9, 10, -43, -19, -9, 12, -44, -18, -9, 12, -44, -18, -9, 10, -46, -19, -9, 10, -46, -19, -10, 11, -46, -20, -10, 11, -46, -20, -8, 9, -47, -23, -8, 9, -47, -23, -9, 10, -45, -21, -9, 10, -45, -21, -9, 10, -46, -19, -9, 10, -46, -19, -9, 11, -45, -20, -9, 11, -45, -20, -9, 10, -43, -19, -9, 10, -43, -19, -8, 8, -8, 8, 7, 28, -22, -3, 7, 28, -22, -3, 8, 32, -23, -2, 8, 32, -23, -2, 8, 32, -24, -2, 8, 32, -24, -2, 8, 32, -25, -3, 8, 32, -25, -3, 8, 32, -24, -2, 8, 32, -24, -2, 8, 32, -26, -3, 8, 32, -26, -3, 8, 32, -24, -2, 8, 32, -24, -2, 8, 32, -26, -3, 8, 32, -26, -3, 7, 28, -22, -3, 7, 28, -22, -3, -8, 8, -8, 8, -8, 9, -11, 13, -8, 9, -11, 13, -9, 11, -10, 14, -9, 11, -10, 14, -8, 10, -10, 13, -8, 10, -10, 13, -9, 10, -11, 13, -9, 10, -11, 13, -7, 9, -12, 12, -7, 9, -12, 12, -9, 11, -14, 11, -9, 11, -14, 11, -8, 10, -10, 13, -8, 10, -10, 13, -8, 10, -11, 12, -8, 10, -11, 12, -8, 9, -11, 13, -8, 9, -11, 13, -8, 8, -8, 8, -28, -7, -22, -3, -28, -7, -22, -3, -32, -8, -23, -2, -32, -8, -23, -2, -32, -8, -24, -2, -32, -8, -24, -2, -32, -8, -25, -3, -32, -8, -25, -3, -32, -8, -24, -2, -32, -8, -24, -2, -32, -8, -26, -3, -32, -8, -26, -3, -32, -8, -24, -2, -32, -8, -24, -2, -32, -8, -26, -3, -32, -8, -26, -3, -28, -7, -22, -3, -28, -7, -22, -3, -8, 8, -8, 8],
    '!ark_skid_steps': [2, 2, 1, 2, 1, 2, 1, 2, 1, 0, 0, 1, 0, 0, 0, 0],
}


def _src_text():
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted((REPO / "src").glob("*.asm")))


def _consts():
    import ark_motion
    return ark_motion.constants()


def table(label):
    """the values of the db / dw lines after `label:` in src/*.asm (symbols resolved with src/constants.asm)"""
    text = _src_text()
    m = re.search(r"^" + re.escape(label) + r":[ \t]*(;.*)?$", text, re.M)
    if not m:
        return list(TABLES[label])                     # the builder's package (no src/*.asm but constants.asm)
    c = _consts()
    vals = []
    for line in text[m.end():].splitlines():
        s = line.split(";")[0].strip()
        if not s:
            continue
        mm = re.match(r"(db|dw)\s+(.*)$", s)
        if not mm:
            if vals:
                break
            continue
        for v in mm.group(2).split(","):
            v = v.strip()
            if v.startswith("!"):
                raise SystemExit(f"{label}: define {v}")
            vals.append(c[v] if v in c else int(v.replace("$", "0x"), 0))
    assert vals == TABLES[label], f"{label} in src/ differs from TABLES in tools/ark_clone_attack.py"
    return vals


def define(name):
    m = re.search(r"^" + re.escape(name) + r"\s*=\s*(.*)$", _src_text(), re.M)
    if not m:
        return list(TABLES[name])
    vals = [int(x) for x in m.group(1).split(";")[0].split(",")]
    assert vals == TABLES[name], f"{name} in src/ differs from TABLES in tools/ark_clone_attack.py"
    return vals


def box(b, box_dy=8):
    """Ark's box (x1, x2, y1, y2 relative to him) -> SoE's $47 (centre dx, dy, width, height), the same conversion as Ark's own hit test
    (src/combat.asm ark_hit_test: centre y + ARK_BOX_DY, then SoE's $8F:B5E6). Measured: without the 8 px the clone's slicer never hit
    Ark standing in its row (6 slicers in 3 runs), the larger slider boxes did"""
    x1, x2, y1, y2 = b
    return ((x1 + x2) // 2, (y1 + y2) // 2 + box_dy, x2 - x1, y2 - y1)


def frames_slider(d):
    """[(image key, step px, box or None, running jump tick or None)] for the slider facing d"""
    c = _consts()
    di = DIRS.index(d)
    run = table("ark_run_steps")                       # 3, 2, 2
    out = [(("stand", d, 0), 0, None, None)] * CLONE_STOP
    k = 0
    for i in range(CLONE_RUNUP):
        out.append((("run", d, (i // c["ARK_RUN_HOLD"]) % 6), run[k % 3], None, None))
        k += 1
    sbox = table("ark_slide_box")
    t = 0
    for t in range(c["ARK_SLIDE_FROM"]):               # the running jump before the A press
        img = 0 if t < c["ARK_RJUMP_IMG1"] else 1
        out.append((("runjump", d, img), run[k % 3], None, t))
        k += 1
    t = c["ARK_SLIDE_FROM"]
    for i in range(c["ARK_SLIDE_A"]):                  # phase A: image 0
        out.append((("slider", d, 0), c["ARK_SLIDE_GLIDE"], sbox[(di * 8) * 4:(di * 8) * 4 + 4], t))
        t += 1
    nb = max(c["ARK_SLIDE_B_MIN"], c["ARK_SLIDE_C_TICK"] - t)
    for i in range(nb):                                # phase B: images 1-3 in a cycle
        img = 1 + i % 3
        out.append((("slider", d, img), c["ARK_SLIDE_GLIDE"], sbox[(di * 8 + img) * 4:(di * 8 + img) * 4 + 4], t))
        t += 1
    cimg, cstep = table("ark_slide_c_img"), table("ark_slide_c_step")
    for i in range(c["ARK_SLIDE_C"]):                  # phase C
        img = cimg[di * 16 + i]
        out.append((("slider", d, img), cstep[di * 16 + i], sbox[(di * 8 + img) * 4:(di * 8 + img) * 4 + 4], t))
        t += 1
    ph = table("ark_slide_land_ph")[di]                # the landing-run continues the run's step phase
    for i in range(c["ARK_RJUMP_LAND"]):
        img = 0 if i < c["ARK_RJUMP_LAND_IMG1"] else 1
        out.append((("runland", d, img), run[(ph + i) % 3], None, t))
        t += 1
    for s in define("!ark_skid_steps")[:c["ARK_SKID_FRAMES"]]:
        out.append((("skid", d, 0), s, None, None))
    return out


def frames_slicer(d):
    c = _consts()
    di = DIRS.index(d)
    run = table("ark_run_steps")
    out = [(("stand", d, 0), 0, None, None)] * CLONE_STOP
    for i in range(CLONE_RUNUP):
        out.append((("run", d, (i // c["ARK_RUN_HOLD"]) % 6), run[i % 3], None, None))
    img, mv, bx = table("ark_slicer_image"), table("ark_slicer_move"), table("ark_slicer_box")
    for t in range(c["ARK_SLICER_LEN"]):
        b = bx[(di * 19 + t) * 4:(di * 19 + t) * 4 + 4] if t <= c["ARK_SLICER_LUNGE"] else None
        out.append((("slicer", d, img[t]), mv[t], b, None))
    return out


def jump_start(kind):
    """frame of the slider script where the running jump (t = 0) starts: the hook's height table index (src/clone.asm)"""
    return CLONE_STOP + CLONE_RUNUP if kind == "slider" else None


SOE_SWING = bytes([0x2E, 0x10])  # script sound: SoE's table $8C:8362 entry $10, the clone's own attack sound (its script $F23B00)


def script(frames, d, meta, extra=None):
    """bytes of the SoE animation script for the frames (meta: image key -> Ark metasprite address in ARK_META_BANK); extra:
    {frame index: bytes} put before that frame's hold (a script sound)"""
    extra = extra or {}
    sh = STAND_SHADOW[d]
    b = bytes([0x52, 0x4D, 0x10, 0x22, 0x2C, sh & 0xFF, (sh >> 8) & 0xFF, sh >> 16, 0x5B])
    i = 0
    while i < len(frames):
        key, step, bx, _t = frames[i]
        n = 1
        while bx is None and step == 0 and i + n < len(frames) and frames[i + n][:3] == (key, 0, None) and n < 0x1F and i + n not in extra:
            n += 1                                     # still frames with the same image: one hold
        m = meta(key)
        b += bytes([0x2B, m & 0xFF, (m >> 8) & 0xFF])
        if bx is not None:
            # a frame with a box: the step first ($42 once, at once), then the box (relative to the moved position),
            # then hold 1 with $C1. With the repeated step $C2 after the box the clone does not move in these frames.
            dx, dy, w, h = box(bx, _consts()["ARK_BOX_DY"])
            b += (bytes([0x42, (4 * step) & 0xFF]) if step else b"") + bytes([0x47, dx & 0xFF, dy & 0xFF, w, h])
            b += extra.get(i, b"") + bytes([0x48, n, 0xC1])
        else:
            b += extra.get(i, b"") + bytes([0x48, n]) + (bytes([0xC2, (4 * step) & 0xFF]) if step else bytes([0xC1]))
        i += n
    return b + bytes([0x41, 0x4E, 0xD3, 0x21, 0x2D])


def scripts(meta, c=None):
    """{(kind, d): (address, bytes)} for the slider and slicer of the clone (ARK_CLONE_SLIDER / ARK_CLONE_SLICER)"""
    c = c or _consts()
    assert c["ARK_CLONE_JUMP_AT"] == jump_start("slider") == CLONE_STOP + CLONE_RUNUP, "ARK_CLONE_JUMP_AT"
    assert c["ARK_CLONE_SLIDE_AT"] == c["ARK_CLONE_JUMP_AT"] + c["ARK_SLIDE_FROM"], "ARK_CLONE_SLIDE_AT"
    assert c["ARK_CLONE_LUNGE_AT"] == CLONE_STOP + CLONE_RUNUP, "ARK_CLONE_LUNGE_AT"
    assert c["ARK_CLONE_SLICER"] == c["ARK_CLONE_SLIDER"] + 4 * SLIDER_SLOTS * c["ARK_SCRIPT2_SLOT"], "ARK_CLONE_SLICER"
    # the slider's own sound (Terranigma $03, ARK_SFX_SLIDER_DELAY ticks after the A press) has no room in the clone's music group:
    # SoE's swing in the script instead; the jumps' and the slicer's Terranigma sounds come from src/clone.asm
    swing = {"slider": {c["ARK_CLONE_SLIDE_AT"] + c["ARK_SFX_SLIDER_DELAY"]: SOE_SWING}, "slicer": {}}
    out = {}
    for kind, base, slots, fr in (("slider", c["ARK_CLONE_SLIDER"], SLIDER_SLOTS, frames_slider),
                                  ("slicer", c["ARK_CLONE_SLICER"], SLICER_SLOTS, frames_slicer)):
        for i, d in enumerate(DIRS):
            data = script(fr(d), d, meta, swing[kind])
            size = slots * c["ARK_SCRIPT2_SLOT"]
            if len(data) > size:
                raise SystemExit(f"clone {kind} {d}: {len(data)} bytes > {size}")
            out[(kind, d)] = (base + i * size, data)
    return out


if __name__ == "__main__":
    c = _consts()
    for kind, fr in (("slider", frames_slider), ("slicer", frames_slicer)):
        for d in DIRS:
            f = fr(d)
            px = sum(x[1] for x in f)
            print(kind, d, "frames", len(f), "px", px, "box frames", sum(1 for x in f if x[2]),
                  "bytes", len(script(f, d, lambda k: 0x1234)))
