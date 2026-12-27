"""Ark's combat animations as a skin over the boy's scripts.

Replaced boy animations (tools/soe_boy_anims.py COMBAT): attack ($0A5E, and $0A60 = the normal blow with a full charge
bar), dodge ($0A6E), hit ($0A66) and cast ($413E attack formulas, $414E = $0A6C healing). Only the frame opcodes
change: every frame opcode of these scripts becomes $2B + an Ark metasprite (bank hook $90:841A). Hit boxes ($47),
steps ($42), hold times, sounds and all control opcodes stay the boy's, so the timing and the logic of the fight are
unchanged.

Which Ark image a boy frame shows (one image per frame opcode, the boy's timing):
  attack -> Ark's stab (images 0 wind-up, 1 thrust, 2 extended, 3 fading, 4 drawing back), aligned at the hit frame
  (the first frame with a hit box; the bazooka's full-charge shot has none, there the frame that spawns the shot):
  frames before it -> image 0, hit-box frames -> images 1 and 2, frames after -> the remaining images in order, the
  last frame always the last image (smooth return to the stand pose)
  hit    -> Ark's hit per direction: first frame (the knock-back) image 0, then the remaining images by the same rule
  (0, 1, 2, 2)
  dodge  -> Ark's guard: image 1 (body only, without the flash that Terranigma alternates with it), all frames
  cast   -> Terranigma's arms over the head, seen from the front (cast_overhead_images)

Shadow: scripts that start with $52 (reset, clears the entity's shadow sprite +$09..+$0B) get copies with the shadow
opcode $2C of the boy's stand script of the same set and direction inserted after the prefix (52 4D xx xx); the
animation table entries point to the copies. The boy's own scripts are patched in place as well (frame opcodes only)
for other references.
"""
import soe_boy_anims as sba

# casting shows Terranigma's arms over the head (catalog 0/30, kind "overhead", only from the front) instead of the
# ring-magic pose; CAST_POSE = "cast" brings the old pose back
CAST_POSE = "overhead"
ARK_KIND = {"attack": "stab", "attack_full": "stab", "attack_charged": "stab", "dodge": "guard", "hit": "hit", "cast": CAST_POSE}
N_IMAGES = {"stab": 5, "guard": 2, "hit": 3, "spinner": 5}
# the charged attacks ($0A62/$0A64) of sword and axe show Terranigma's spinner instead of the stab; their SoE
# mechanics (sword whirl, axe double blow) stay (weapon sets: tools/soe_boy_anims.SET_NAMES)


def spin_sets():
    return {i for i, n in enumerate(sba.SET_NAMES) if n in ("sword", "axe")}


def ark_kind(kind, s):
    """Ark image kind for a boy combat kind in weapon set s."""
    if kind == "attack_charged" and s in spin_sets():
        return "spinner"
    return ARK_KIND[kind]
GUARD_BODY = 1
# cast: Terranigma's ring-magic pose: image 0 hand to the forehead, then the cycle base, A, base, B
CAST_CYCLE = (1, 2, 1, 3)
BAZOOKA_HOLD = 2  # the stab's image 2 (spear extended) held while the bazooka fires


def cast_overhead_images(n):
    """the arms over the head on the boy's cast script of n frames (measured in the original:
    9 frames of 4-7 frames, 51 frames in all, then the stand): Terranigma's order, image 0 (hands to the head), 1, then
    2 and 3 alternating (arms up, Terranigma 7 / 7 frames), the last frame image 3 (arms up held)."""
    seq = [0, 1] + [2 + (i % 2) for i in range(max(0, n - 2))]
    seq = seq[:n]
    if n > 2:
        seq[-1] = 3
    return seq


def ark_dir(kind, d):
    if kind == "cast" and CAST_POSE == "overhead":
        return "S"   # Terranigma's arms over the head exists only from the front
    return d  # every kind per direction (the hit too)


def after(n_frames, remaining):
    """Images for n_frames frames from the list `remaining`, in order, last frame -> last image."""
    if n_frames <= 0:
        return []
    if n_frames >= len(remaining):
        return remaining + [remaining[-1]] * (n_frames - len(remaining))
    return remaining[:n_frames - 1] + [remaining[-1]]


def frame_kinds(kind, frames, s):
    """Ark image kind per frame: ark_kind(), except the spear's charged attacks (the thrown spear is
    its own object): from the spawning frame on the throw pose without the spear."""
    k = ark_kind(kind, s)
    if kind == "attack_charged" and sba.SET_NAMES[s] == "spear":
        sp = [i for i, fr in enumerate(frames) if fr["spawn"]]
        if sp:
            return [k] * sp[0] + ["throw"] * (len(frames) - sp[0])
    return [k] * len(frames)


def spinner_images(n):
    """Spinner for a boy script of n frames: image 0, then the spin 1, 2, 3, 4 repeated, the last
    frame image 1 (Terranigma: 0, 1, 2, 3, 4, 1, then $A699 with image 1)."""
    if n <= 1:
        return [1] * n
    return [0] + [1 + (i % 4) for i in range(n - 2)] + [1]


def images(kind, frames, s=None):
    """Ark image index for every frame opcode of a boy script (frames: soe_boy_anims.frames_detail)."""
    n = len(frames)
    if s is not None and kind == "attack_charged" and s in spin_sets():
        return spinner_images(n)
    if kind == "attack_full" and s is not None and sba.SET_NAMES[s] == "bazooka":
        # the bazooka's shot (Terranigma has no throw pose): Ark holds the stab's extended spear (image 2) from the
        # frame that spawns the shot, image 4 last
        sp = [i for i, fr in enumerate(frames) if fr["spawn"]][0]
        return [0] * sp + [BAZOOKA_HOLD] * (n - sp - 1) + [N_IMAGES["stab"] - 1]
    if kind in ("attack", "attack_full", "attack_charged"):
        hb = [i for i, fr in enumerate(frames) if fr["hitbox"]] or [i for i, fr in enumerate(frames) if fr["spawn"]]
        if not hb:
            raise SystemExit("attack script without hit box or shot")
        h = hb[0]
        k = h + 1
        while k < n and frames[k]["hitbox"]:
            k += 1
        strike = [min(1 + j, 2) for j in range(k - h)]
        return [0] * h + strike + after(n - k, list(range(strike[-1] + 1, N_IMAGES["stab"])))
    if kind == "hit":
        return [0] + after(n - 1, list(range(1, N_IMAGES["hit"])))
    if kind == "dodge":
        return [GUARD_BODY] * n
    if kind == "cast" and CAST_POSE == "overhead":
        return cast_overhead_images(n)
    if kind == "cast":
        return [0] + [CAST_CYCLE[i % len(CAST_CYCLE)] for i in range(n - 1)]
    raise ValueError(kind)


def in_place(rom, meta_addr):
    """[(kind, set, dir, frame no, address, yield bit, metasprite address)] for the boy's
    combat scripts (shared scripts once)."""
    out = []
    for kind in sba.COMBAT:
        for s, d, sc in sba.kind_scripts(kind, rom):
            frames = sba.frames_detail(rom, sc)
            for n, (fr, img, k) in enumerate(zip(frames, images(kind, frames, s), frame_kinds(kind, frames, s))):
                out.append((kind, s, d, n, fr["addr"], fr["yield"], meta_addr[(k, ark_dir(kind, d), img)]))
    return out


def sets_shadow(rom, script):
    a = script
    for _ in range(400):
        op = rom[sba.f(a)] & 0x7F
        if op in (sba.JUMP, sba.GOTO):
            return False
        if op == 0x2C:
            return True
        a += sba.OPLEN[op]
    return False


def copies(rom):
    """[(kind, set, dir, script, table entry)] to copy: scripts that start with $52 and set
    no shadow of their own (the bazooka's full-charge shots do), and all cast entries."""
    return [(kind, s, d, sc, entry) for kind in sba.COMBAT for s, d, sc, entry in sba.entries(kind, rom)
            if kind == "cast" or rom[sba.f(sc)] == 0x52 and not sets_shadow(rom, sc)]
