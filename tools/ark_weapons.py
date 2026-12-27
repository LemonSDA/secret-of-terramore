"""SoE's weapons with Terranigma names and attack values.

Assignment SoE weapon -> Terranigma spear (WEAPONS): by SoE's progression (attack in SoE's records), so that the
Terranigma attack never falls along SoE's order, and where possible the spear colour (tools/ark_spear.py SOE_COLOUR)
fits the Terranigma spear's palette.
Attack (record +$00): linear from Terranigma's range of the used spears (TN_LO..TN_HI = Hex Rod 4 .. HeroPike 80) onto
SoE's melee range (SOE_LO..SOE_HI = 10..50).
Names: our own English spellings of the Terranigma names (no ROM data in the patch). The bazooka and its ammunition
keep their names.

Where SoE shows weapon names:
  - weapon records $C4:3874 + id -> record, +$02 = 16-bit pointer to the 0-terminated ASCII name in bank $C4
  ($C4:60D0-$C4:6195): weapon list, ring menu. The string of the Lance ($C4:6156) is also the name of the alchemy
  formula Lance (alchemy name pointer #19 at $C4:5D2F), so it stays; the new names are packed into $C4:60D0-$C4:6155
  (the old melee names) and the records point there.
  - ring menu item descriptors $8E:81E0 + 8 * k (k = 0..15: weapons and bazooka ammunition), +4 = name pointer, read
  by $8E:A463-$A486; set to the new names.
  - weapon list (status page "Swords / Axes / Spears", $8D:8C40 ...): the name pointer is an immediate in the code
  (LDA #ptr / STA $22 / LDA #$00C4 / STA $24 / JSL $8C:9E03), one per melee weapon; patched.
  - dialogues (compressed, tools/soe_text.py): 13 texts name a weapon. Re-encoded in place when the new text fits,
  else moved compressed to ARK_TEXT ($F4:0000) and the text pointer set there (third byte $80 | $1A: bank $C0 + 2 *
  $1A). The texts themselves are not part of the builder.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soe_text  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RECORDS = 0xC43874
NAME_AREA = (0xC460D0, 0xC46156)     # old melee names up to (excl.) the shared "Lance" string
RING_ITEMS = (0x8E81E0, 16)   # $8E:81E0, 8 bytes per ring item (weapons and ammunition), +4 name pointer
ARK_TEXT = 0xF40000
TEXT_BANK_BYTE = 0x80 | ((0xF4 - 0xC0) // 2)   # compressed, bank $F4
TN_LO, TN_HI, SOE_LO, SOE_HI = 4, 80, 10, 50
# SoE id: (SoE name, Terranigma id, Terranigma name (ours), Terranigma attack (J))
WEAPONS = {0x02: ("Bone Crusher", 0x80, "Hex Rod", 4),
           0x0A: ("Spider's Claw", 0x84, "Sticker", 9),
           0x12: ("Horn Spear", 0x85, "Neo Fang", 12),
           0x04: ("Gladiator Sword", 0x8C, "Fire Pike", 14),
           0x0C: ("Bronze Axe", 0x8B, "Silver Pike", 22),
           0x14: ("Bronze Spear", 0x86, "Icepick", 25),
           0x06: ("Crusader Sword", 0x8F, "Thunder Pike", 35),
           0x0E: ("Knight Basher", 0x96, "X-Spear", 40),
           0x16: ("Lance", 0x92, "Dragon Pike", 40),
           0x08: ("Neutron Blade", 0x9E, "Alpha Rod", 53),
           0x10: ("Atom Smasher", 0x95, "Fauchard", 58),
           0x18: ("Laser Lance", 0x9C, "Hero Pike", 80)}
# SoE's four spear symbols for all melee weapons. Ring item descriptors ($8E:81E0 + 8k, +6) and the weapon list point
# at animation entries $C4:57B6 + 4 * (id / 2 - 1) (3-byte pointer to the symbol's script in bank $C8 + $00); the
# swords' and axes' entries get the spear entry of the same tier in their class (tier 1 Horn Spear... tier 4 Laser
# Lance); the spears and the bazooka keep theirs.
ICON_TABLE = 0xC457B6
ICON_TIERS = {}  # every weapon keeps its own symbol entry again, with Terranigma's symbol (tools/tn_icons.py) # axes


def icon_entry(wid):
    return ICON_TABLE + 4 * (wid // 2 - 1)


def icons(rom):
    """[(cpu, 4 bytes)]: the symbol entries of the swords and axes as their spear of the same tier."""
    return [(icon_entry(w), rom[f(icon_entry(s)):f(icon_entry(s)) + 4]) for w, s in sorted(ICON_TIERS.items())]


# printed-text replacements in dialogues (longest first; articles where the new name needs another one)
TEXT_REPLACE = [(b"a Spider's Claw", b"a Sticker"), (b"a Bronze Spear", b"an Icepick")] + \
    sorted(((v[0].encode(), v[2].encode()) for v in WEAPONS.values()), key=lambda r: -len(r[0]))


# the weapon list's descriptions (plain text, pointer table $C4:59FA, index = weapon id / 2 - 1) without a class
# (sword, axe, claw, bone), written in place, no longer than SoE's text (padded with 0); our own texts
DESC_TABLE = 0xC459FA
# the dialogue texts are in a file of their own that is not part of the builder; ark_weapons.DESCRIPTIONS still works
# in a developer checkout (module __getattr__)
def __getattr__(name):
    if name == "DESCRIPTIONS":
        from ark_weapons_text import DESCRIPTIONS
        return DESCRIPTIONS
    raise AttributeError(name)


def descriptions(rom):
    """[(weapon id, cpu address, old text, new text)] of the weapon list's descriptions."""
    out = []
    from ark_weapons_text import DESCRIPTIONS
    for wid, new in sorted(DESCRIPTIONS.items()):
        ptr = rom[f(DESC_TABLE) + wid - 2] | (rom[f(DESC_TABLE) + wid - 1] << 8)
        cpu = 0xC40000 | ptr
        old = rom[f(cpu):].split(b"\0")[0]
        out.append((wid, cpu, old, new))
    return out


def attack(tn_atk):
    return int(SOE_LO + (tn_atk - TN_LO) * (SOE_HI - SOE_LO) / (TN_HI - TN_LO) + 0.5)


def f(cpu):
    return cpu & 0x3FFFFF


def record(rom, wid):
    return 0xC40000 | rom[f(RECORDS + wid)] | (rom[f(RECORDS + wid) + 1] << 8)


def old_name_ptr(rom, wid):
    r = f(record(rom, wid))
    return rom[r + 2] | (rom[r + 3] << 8)


def replace_names(text):
    for a, b in TEXT_REPLACE:
        # whole words only: "Lance" must not touch "Laser Lance" (handled first) or the Lance of the dialogues
        text = text.replace(a, b)
    return text


def text_changes(rom):
    """[(table index, pointer file offset, cpu, old text, new text, old length, encoded new, in place?)]"""
    codec = soe_text.Codec(rom)
    out = []
    for n, p, cpu, comp in codec.pointers():
        if not comp:
            continue
        s, length, _ = codec.decode(cpu, comp)
        new = s
        for a, b in TEXT_REPLACE:
            if a == b"Lance" and b"Received Lance" not in s:
                continue   # the Lance of the dialogues is a person (Lance the treasure hunter), not the weapon
            new = new.replace(a, b)
        if new != s:
            enc = codec.encode(new)
            out.append((n, p, cpu, s, new, length, enc, len(enc) <= length))
    return out


def asm_lines(rom):
    """Assembly lines for the patch, generated from the user's SoE ROM (developer build only)."""
    lines = ["; generated by tools/build.py from tools/ark_weapons.py: weapon names and attack",
             ""]
    addr, new_ptr = NAME_AREA[0], {}
    for wid, (soe, tn_id, name, tn_atk) in sorted(WEAPONS.items()):
        rec = record(rom, wid)
        lines.append(f"org ${rec:06X} : dw {attack(tn_atk)} : dw ${addr & 0xFFFF:04X}   ; {soe} -> {name} "
                     f"(Terranigma ${tn_id:02X}, ATK {tn_atk})")
        lines.append(f"org ${addr:06X} : db \"{name}\", $00")
        addr += len(name) + 1
        new_ptr[old_name_ptr(rom, wid)] = addr - len(name) - 1
    assert addr <= NAME_AREA[1], hex(addr)
    # the ring menu has its own item descriptors ($8E:A463: LDA $8E8000,X -> descriptor, +4 = name pointer)
    for k in range(RING_ITEMS[1]):
        d = RING_ITEMS[0] + 8 * k
        ptr = rom[f(d) + 4] | (rom[f(d) + 5] << 8)
        if ptr in new_ptr:
            lines.append(f"org ${d + 4:06X} : dw ${new_ptr[ptr] & 0xFFFF:04X}   ; ring item descriptor {k}")
    # the weapon list ($8D:8C40...) prints every name with the pointer as an immediate: LDA #ptr / STA $22 / LDA
    # #$00C4 / STA $24 (one per melee weapon, ROM scan)
    for old, new in sorted(new_ptr.items()):
        pat = bytes([0xA9, old & 0xFF, old >> 8, 0x85, 0x22, 0xA9, 0xC4, 0x00])
        hits = [i for i in range(0x0D0000, 0x0E0000) if rom[i:i + 8] == pat]
        assert len(hits) == 1, (hex(old), hits)
        lines.append(f"org ${0x800000 | (hits[0] + 1):06X} : dw ${new & 0xFFFF:04X}   ; weapon list")
    lines.append(f"org ${addr:06X} : fillbyte $00 : fill ${NAME_AREA[1] - addr:X}   ; rest of the old names")
    for cpu, data in icons(rom):  # spear symbols
        lines.append(f"org ${cpu:06X} : db {', '.join(f'${b:02X}' for b in data)}   ; symbol entry -> spear of the tier")
    lines.append("")
    moved = ARK_TEXT
    for n, p, cpu, old, new, length, enc, in_place in text_changes(rom):
        desc = new.decode("latin-1").encode("ascii", "replace").decode()[:60].replace("\n", " ")
        if in_place:
            lines.append(f"org ${cpu:06X} : db {', '.join(f'${b:02X}' for b in enc)}   ; text #{n} in place: {desc}")
        else:
            ptr = 0xC00000 | p
            lines.append(f"org ${ptr:06X} : dw ${moved & 0x7FFF:04X} : db ${TEXT_BANK_BYTE:02X}   ; text #{n} moved")
            lines.append(f"org ${moved:06X} : db {', '.join(f'${b:02X}' for b in enc)}   ; {desc}")
            moved += len(enc)
    lines.append(f"assert ${moved:06X} <= ARK_TEXT+ARK_TEXT_SIZE")
    for wid, cpu, old, new in descriptions(rom):
        assert len(new) <= len(old), (hex(wid), len(new), len(old))
        data = new + b"\0" * (len(old) + 1 - len(new))
        lines.append(f"org ${cpu:06X} : db {', '.join(f'${b:02X}' for b in data)}   ; description {WEAPONS[wid][2]}: "
                     f"{new.decode()}")
    return lines


def main():
    rom = (REPO / "roms" / "soe_u.sfc").read_bytes()
    for wid, (soe, tn_id, name, tn_atk) in sorted(WEAPONS.items(), key=lambda kv: kv[1][3]):
        rec = record(rom, wid)
        old = rom[f(rec)] | (rom[f(rec) + 1] << 8)
        print(f"${wid:02X} {soe:16} ATK {old:3} -> {name:13} (TN ${tn_id:02X} ATK {tn_atk:2}) ATK {attack(tn_atk)}")
    for n, p, cpu, old, new, length, enc, in_place in text_changes(rom):
        print(f"#{n} ${cpu:06X} {length} -> {len(enc)} {'in place' if in_place else 'moved'}: "
              f"{new.decode('latin-1')[:70]!r}")


if __name__ == "__main__":
    main()
