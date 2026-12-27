"""SoE (USA) dialogue texts: decoder, encoder, finder (weapon names in dialogues).

Format (Data Crystal "Secret of Evermore/ROM map" for the tables; the rest from SoE's code):
  Pointer tables (file offsets $11D000-$11F32D, read by the text loader $8C:CCF5 through $91:D000 + 3 * text number),
  3 bytes per text: word W = offset (bit 15 of the offset and the third byte B together give the bank):
  address = bank ($C0 + 2 * (B & $7F) + (W >> 15)): (W & $7FFF); B bit 7 set = compressed, decompressed by
  $8C:CD84 into $7F:D81E; clear = the text is stored as it is printed (e.g. the credits).
  Compressed codes ($8C:CD84-$CE28):
    $00-$3F one character of table $91:F3AE; character 0 ends the text
    $40-$7F (code & $3F) literal bytes follow (e.g. $41 'J'); a literal 0 as the last one ends the text
    $80-$BF two characters of table $91:F32E (2 * (code - $80)); a 0 as the second character ends the text
    $C1-$FF word (code - $C1) of dictionary 1 (word offsets $91:F3EE, words from $91:F66C, 0-terminated)
    $C0 XX word XX of dictionary 2 (word offsets $91:F46C, words from $91:F7D5)
  The printed form is the decompressed bytes: ASCII plus control bytes ($0A, $80, $86, $96,...), ended by 0.
  Several pointers point into the same text (a text that is the end of another one).
Usage: python tools/soe_text.py [WORD...] every text (table index) whose printed form contains one of the words
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PTR_START, PTR_END = 0x11D000, 0x11F32E
SINGLE, PAIRS = 0x11F3AE, 0x11F32E
D1_IDX, D1_WORDS, D2_IDX, D2_WORDS = 0x11F3EE, 0x11F66C, 0x11F46C, 0x11F7D5


def file_off(cpu):
    return cpu & 0x3FFFFF


class Codec:
    def __init__(self, rom):
        self.rom = rom
        self.single = rom[SINGLE:SINGLE + 0x40]
        self.pairs = rom[PAIRS:PAIRS + 0x80]
        self.d1 = [self._word(D1_IDX, k, D1_WORDS) for k in range(0x3F)]
        self.d2 = [self._word(D2_IDX, k, D2_WORDS) for k in range(0x100)]

    def _word(self, idx, k, base):
        o = self.rom[idx + 2 * k] | (self.rom[idx + 2 * k + 1] << 8)
        return self.rom[base + o:base + o + 64].split(b"\0")[0]

    def pointers(self):
        """[(table index, pointer file offset, text cpu address, compressed?)]"""
        out = []
        for n, p in enumerate(range(PTR_START, PTR_END - 2, 3)):
            w, b = self.rom[p] | (self.rom[p + 1] << 8), self.rom[p + 2]
            bank = 0xC0 + 2 * (b & 0x7F) + (w >> 15)
            out.append((n, p, (bank << 16) | (w & 0x7FFF), bool(b & 0x80)))
        return out

    def decode(self, cpu, compressed=True):
        """(printed bytes without the final 0, compressed length incl. the end, [(compressed offset, printed offset)])"""
        rom, i = self.rom, file_off(cpu)
        start = i
        if not compressed:
            end = rom.index(b"\0", i)
            return rom[i:end], end + 1 - i, [(k, k) for k in range(end - i + 1)]
        out, marks = bytearray(), []
        while True:
            marks.append((i - start, len(out)))
            c = rom[i]
            i += 1
            if c < 0x40:
                ch = self.single[c]
                if ch == 0:
                    break
                out.append(ch)
            elif c < 0x80:
                lit = rom[i:i + (c & 0x3F)]
                i += c & 0x3F
                out += lit
                if lit and lit[-1] == 0:
                    out.pop()
                    break
            elif c < 0xC0:
                a, b = self.pairs[2 * (c - 0x80)], self.pairs[2 * (c - 0x80) + 1]
                out.append(a)
                if b == 0:
                    break
                out.append(b)
            elif c == 0xC0:
                out += self.d2[rom[i]]
                i += 1
            else:
                out += self.d1[c - 0xC1]
        return bytes(out), i - start, marks

    def encode(self, text):
        """Shortest compressed form of the printed bytes `text` (ends with the end code), dynamic programming over
        single characters, pairs, both dictionaries and literals."""
        single = {ch: k for k, ch in enumerate(self.single) if ch}
        pairs = {}
        for k in range(0x40):
            a, b = self.pairs[2 * k], self.pairs[2 * k + 1]
            if b:
                pairs.setdefault(bytes([a, b]), 0x80 + k)
        words = [(w, bytes([0xC1 + k])) for k, w in enumerate(self.d1) if w] + \
                [(w, bytes([0xC0, k])) for k, w in enumerate(self.d2) if w]
        n = len(text)
        INF = 1 << 30
        best = [INF] * (n + 1)
        how = [None] * (n + 1)
        best[n] = 0
        for i in range(n - 1, -1, -1):
            cands = []
            ch = text[i]
            if ch in single:
                cands.append((1, bytes([single[ch]])))
            else:
                cands.append((1, bytes([0x41, ch])))
            if text[i:i + 2] in pairs:
                cands.append((2, bytes([pairs[text[i:i + 2]]])))
            for w, code in words:
                if text.startswith(w, i):
                    cands.append((len(w), code))
            for length, code in cands:
                c = len(code) + best[i + length]
                if c < best[i]:
                    best[i], how[i] = c, (length, code)
        out, i = bytearray(), 0
        while i < n:
            length, code = how[i]
            out += code
            i += length
        end = [k for k, ch in enumerate(self.single) if ch == 0][0]
        return bytes(out) + bytes([end])


def main():
    rom = (REPO / "roms" / "soe_u.sfc").read_bytes()
    codec = Codec(rom)
    want = [w.lower().encode("latin-1") for w in sys.argv[1:]]
    for n, p, cpu, comp in codec.pointers():
        s, length, _ = codec.decode(cpu, comp)
        if not want or any(w in s.lower() for w in want):
            print(f"#{n} ${cpu:06X} {'c' if comp else 'raw'} len {length}: {s.decode('latin-1')!r}")


if __name__ == "__main__":
    main()
