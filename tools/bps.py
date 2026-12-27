"""BPS patch format: apply a patch (the builder needs no external tool).

Format: "BPS1", varints source size, target size, metadata size, metadata, actions, three CRC32 (source, target, patch).
"""
import zlib


def _read(data, pos):
    value, shift = 0, 1
    while True:
        b = data[pos]
        pos += 1
        value += (b & 0x7F) * shift
        if b & 0x80:
            return value, pos
        shift <<= 7
        value += shift


def apply(patch, source):
    if patch[:4] != b"BPS1":
        raise ValueError("not a BPS patch")
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], "little"):
        raise ValueError("BPS patch is damaged (checksum)")
    if zlib.crc32(source) != int.from_bytes(patch[-12:-8], "little"):
        raise ValueError("BPS patch does not fit this source file")
    pos = 4
    src_size, pos = _read(patch, pos)
    dst_size, pos = _read(patch, pos)
    meta, pos = _read(patch, pos)
    pos += meta
    if src_size != len(source):
        raise ValueError("source size differs")
    out = bytearray(dst_size)
    end, o, src_rel, dst_rel = len(patch) - 12, 0, 0, 0
    while pos < end:
        word, pos = _read(patch, pos)
        mode, length = word & 3, (word >> 2) + 1
        if mode == 0:                # source read
            out[o:o + length] = source[o:o + length]
            o += length
        elif mode == 1:              # target read
            out[o:o + length] = patch[pos:pos + length]
            pos += length
            o += length
        else:
            delta, pos = _read(patch, pos)
            delta = -(delta >> 1) if delta & 1 else delta >> 1
            if mode == 2:            # source copy
                src_rel += delta
                out[o:o + length] = source[src_rel:src_rel + length]
                src_rel += length
                o += length
            else:                    # target copy (may overlap: byte by byte)
                dst_rel += delta
                for _ in range(length):
                    out[o] = out[dst_rel]
                    o += 1
                    dst_rel += 1
    if o != dst_size or zlib.crc32(bytes(out)) != int.from_bytes(patch[-8:-4], "little"):
        raise ValueError("BPS result does not match its checksum")
    return bytes(out)
