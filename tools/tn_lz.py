"""Terranigma (J) LZ decompressor, rebuilt from the game's routine $86:84E1. Used by the builder to take Terranigma's
dust tiles from the user's ROM (no Terranigma data in the patch).

Stream at the source address (HiROM):
  byte   chunk count C (the routine keeps it in $AF; after a chunk's end marker it goes on while C > 1, decrementing)
  word   VRAM destination (little endian; not needed for the data)
  per chunk: one literal byte (the routine starts in its literal branch), then flag bits MSB first, a new flag byte
  every 8 bits (the first one read at the first flag):
    1          a literal byte
    0 0 L L    a short copy: offset byte o, distance 256 - o, length L + 2
    0 1        a long copy: big-endian word w, distance $2000 - (w >> 3), n = w & 7; n != 0: length n + 2, else an
    extra byte e: e != 0: length e + 1, e = 0: the chunk's end (the next chunk starts 2 bytes after this byte;
    $86:85F5..)
  The copies read from the output written so far (the routine's ring buffer $7E:5000-$6FFF of $2000 bytes holds the
  same; distances are at most $2000).
decompress(rom, cpu_address) -> bytes. Checked against the VRAM contents after boot.
"""
import sys
from pathlib import Path


def hirom(cpu):
    return cpu & 0x3FFFFF


def decompress(rom: bytes, cpu: int, limit: int = 0x40000) -> bytes:
    p = hirom(cpu)
    chunks = rom[p]
    p += 3                       # count, VRAM destination word
    out = bytearray()
    while True:
        flags, nbits = 0, 0
        y = 0

        def bit():
            nonlocal flags, nbits, y
            if nbits == 0:
                flags = rom[p + y]
                y += 1
                nbits = 8
            nbits -= 1
            b = (flags >> 7) & 1
            flags = (flags << 1) & 0xFF
            return b
        end = False
        out.append(rom[p + y])   # the routine enters at the literal branch ($86:853D): the first byte has no flag bit
        y += 1
        while len(out) < limit:
            if bit():
                out.append(rom[p + y])
                y += 1
                continue
            if bit() == 0:
                ln = (bit() << 1) | bit()
                o = rom[p + y]
                y += 1
                dist, length = 0x100 - o, ln + 2
            else:
                w = (rom[p + y] << 8) | rom[p + y + 1]
                y += 2
                dist, n = 0x2000 - (w >> 3), w & 7
                if n:
                    length = n + 2
                else:
                    e = rom[p + y]
                    y += 1
                    if e == 0:
                        end = True
                        break
                    length = e + 1   # BNE $86859C skips the INC $B3: MVN copies e + 1 bytes
            for _ in range(length):
                out.append(out[-dist] if dist <= len(out) else 0)
        if not end or chunks <= 1:
            break
        chunks -= 1
        p += y + 2
    return bytes(out)


if __name__ == "__main__":
    rom = Path(sys.argv[1]).read_bytes()
    data = decompress(rom, int(sys.argv[2], 16))
    print(len(data), data[:64].hex())
