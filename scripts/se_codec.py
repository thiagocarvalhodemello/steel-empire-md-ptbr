"""
Compression and decompression codecs for Steel Empire (USA) (Mega Drive).
- Tile codec ($002522 / $002678)
- Tilemap RLE codec ($00C850 / $00CA5E)
"""
import struct

VERT_ORDER = [
    0, 4, 8, 12, 16, 20, 24, 28,
    1, 5, 9, 13, 17, 21, 25, 29,
    2, 6, 10, 14, 18, 22, 26, 30,
    3, 7, 11, 15, 19, 23, 27, 31,
]


def _decode_one_tile(data: bytes, pos: int, buf: bytearray) -> int:
    op = data[pos]
    pos += 1
    if op == 0x00:
        buf[:] = data[pos:pos + 32]
        pos += 32
    elif op == 0x01:
        val = data[pos]
        pos += 1
        for i in range(32):
            buf[i] = val
    elif op == 0x02:
        rem = 32
        idx = 0
        while rem > 0:
            cnt = data[pos]
            val = data[pos + 1]
            pos += 2
            rem -= cnt
            for _ in range(cnt):
                buf[idx] = val
                idx += 1
    elif op == 0x03:
        rem = 32
        idx = 0
        while rem > 0:
            cnt = data[pos]
            val = data[pos + 1]
            pos += 2
            rem -= cnt
            for _ in range(cnt):
                buf[VERT_ORDER[idx]] = val
                idx += 1
    elif (op & 0xF0) == 0x10:
        n = op & 0x0F
        nib_bytes = (n + 1) // 2
        nib_pos = pos
        val_pos = pos + nib_bytes
        idx = 0
        for i in range(n):
            b = data[nib_pos + (i // 2)]
            cnt = (b >> 4) if (i % 2 == 0) else (b & 0x0F)
            val = data[val_pos]
            val_pos += 1
            for _ in range(cnt):
                buf[idx] = val
                idx += 1
        pos = val_pos
    elif (op & 0xF0) == 0x20:
        n = op & 0x0F
        nib_bytes = (n + 1) // 2
        nib_pos = pos
        val_pos = pos + nib_bytes
        idx = 0
        for i in range(n):
            b = data[nib_pos + (i // 2)]
            cnt = (b >> 4) if (i % 2 == 0) else (b & 0x0F)
            val = data[val_pos]
            val_pos += 1
            for _ in range(cnt):
                buf[VERT_ORDER[idx]] = val
                idx += 1
        pos = val_pos
    elif (op & 0xF0) == 0x40:
        layers = op & 0x0F
        for _ in range(layers):
            val = data[pos]
            pos += 1
            idx = 0
            for _ in range(4):
                mask = data[pos]
                pos += 1
                for bit in range(8):
                    if mask & (1 << bit):
                        buf[idx] = val
                    idx += 1
    else:
        raise ValueError(f"Unknown tile opcode 0x{op:02X} at 0x{pos - 1:06X}")
    return pos


def decompress_tiles(data: bytes, offset: int, count: int, skip: int = 0) -> tuple[bytes, int]:
    """Decompress `count` tiles (after skipping `skip` tiles) from ROM `offset`.
    Returns (raw_4bpp_bytes, end_offset)."""
    pos = offset
    buf = bytearray(32)
    for _ in range(skip):
        pos = _decode_one_tile(data, pos, buf)
    out = bytearray()
    for _ in range(count):
        pos = _decode_one_tile(data, pos, buf)
        out.extend(buf)
    return bytes(out), pos


def compress_tiles(raw_4bpp: bytes) -> bytes:
    """Compress 4bpp tiles (multiple of 32 bytes) into $002522 format.
    Uses compact opcode 0x01 for solid tiles, 0x02 for good RLE, or 0x00 raw."""
    assert len(raw_4bpp) % 32 == 0
    out = bytearray()
    for off in range(0, len(raw_4bpp), 32):
        tile = raw_4bpp[off:off + 32]
        if len(set(tile)) == 1:
            out.append(0x01)
            out.append(tile[0])
            continue
        # Try horizontal RLE (op 0x02)
        runs = []
        i = 0
        while i < 32:
            b = tile[i]
            j = i + 1
            while j < 32 and tile[j] == b:
                j += 1
            runs.append((j - i, b))
            i = j
        if 1 + len(runs) * 2 < 33:
            out.append(0x02)
            for cnt, b in runs:
                out.append(cnt)
                out.append(b)
        else:
            out.append(0x00)
            out.extend(tile)
    return bytes(out)


def _decode_rle_stream(data: bytes, pos: int, total: int) -> tuple[list[int], int]:
    """Decode one byte stream (low or high) from $00CA5E RLE format."""
    out = []
    while len(out) < total:
        val = data[pos]
        pos += 1
        esc = (~val) & 0xFF
        if pos < len(data) and data[pos] == esc:
            pos += 1  # consume escape byte
            cnt = data[pos]
            pos += 1
            if cnt == 0:
                # Emit val, then literal esc
                out.append(val)
                if len(out) < total:
                    out.append(esc)
            elif (cnt & 0x80) == 0:
                # Repeat val cnt times
                for _ in range(cnt):
                    out.append(val)
                    if len(out) >= total:
                        break
            elif (cnt & 0x40) == 0:
                # Incrementing run of (cnt & 0x3F) values starting at val
                n = cnt & 0x3F
                cur = val
                for _ in range(n):
                    out.append(cur)
                    cur = (cur + 1) & 0xFFFF
                    if len(out) >= total:
                        break
            else:
                # Decrementing run of (cnt & 0x3F) values starting at val
                n = cnt & 0x3F
                cur = val
                for _ in range(n):
                    out.append(cur)
                    cur = (cur - 1) & 0xFFFF
                    if len(out) >= total:
                        break
        else:
            out.append(val)
    return out, pos


def _encode_rle_stream(vals: list[int]) -> bytes:
    """Encode a list of bytes (0..255) into $00CA5E RLE format."""
    out = bytearray()
    n = len(vals)
    i = 0
    while i < n:
        v = vals[i]
        esc = (~v) & 0xFF
        # Check repeat run
        rep = 1
        while i + rep < n and vals[i + rep] == v and rep < 127:
            rep += 1
        # Check incrementing run (only valid if no wrap past 255 for high byte; low byte adds to word)
        inc = 1
        while i + inc < n and vals[i + inc] == v + inc and inc < 63 and v + inc <= 255:
            inc += 1
        # Check decrementing run
        dec = 1
        while i + dec < n and vals[i + dec] == v - dec and dec < 63 and v - dec >= 0:
            dec += 1

        if rep >= 4:
            out.append(v)
            out.append(esc)
            out.append(rep)
            i += rep
        elif inc >= 4:
            out.append(v)
            out.append(esc)
            out.append(0x80 | inc)
            i += inc
        elif dec >= 4:
            out.append(v)
            out.append(esc)
            out.append(0xC0 | dec)
            i += dec
        else:
            # Literal v; check if next byte equals esc!
            if i + 1 < n and vals[i + 1] == esc:
                out.append(v)
                out.append(esc)
                out.append(0x00)
                i += 2
            else:
                out.append(v)
                i += 1
    return bytes(out)


def decompress_tilemap(data: bytes, offset: int, extra_base: int = 0) -> tuple[list[int], int, int]:
    """Decompress $00CA5E RLE tilemap starting at `offset`.
    Returns (list_of_16bit_words, tile_base, end_offset)."""
    hdr_base, low_size, total = struct.unpack('>HHH', data[offset:offset + 6])
    base = (hdr_base + extra_base) & 0xFFFF
    low_start = offset + 6
    low_vals, low_end = _decode_rle_stream(data, low_start, total)
    high_start = low_start + low_size
    high_vals, high_end = _decode_rle_stream(data, high_start, total)
    words = [((low_vals[i] + base) & 0xFFFF) | ((high_vals[i] & 0xFF) << 8) for i in range(total)]
    return words, hdr_base, high_end


def compress_tilemap(words: list[int], tile_base: int = 0) -> bytes:
    """Compress a list of 16-bit VDP nametable words into $00CA5E RLE format.
    Note: tile_base is added to low bytes before ORing with (high_byte << 8).
    To guarantee exact round-trip for any tile index 0..0x7FF, keep tile_base=0 and
    put low byte in low_vals and high byte in high_vals (works when low_val + base < 0x100)."""
    low_vals = [(w - tile_base) & 0xFF for w in words]
    high_vals = [(((w - tile_base) >> 8) & 0xFF) for w in words]
    # Verify exact reconstruction formula ((low + tile_base) | (high << 8)) == w
    for i, w in enumerate(words):
        recon = ((low_vals[i] + tile_base) & 0xFFFF) | (high_vals[i] << 8)
        if recon != w:
            raise ValueError(f"Word 0x{w:04X} at {i} cannot be encoded with tile_base=0x{tile_base:04X}")
    low_stream = _encode_rle_stream(low_vals)
    high_stream = _encode_rle_stream(high_vals)
    hdr = struct.pack('>HHH', tile_base, len(low_stream), len(words))
    return hdr + low_stream + high_stream


if __name__ == '__main__':
    rom = open('Steel Empire (USA).md', 'rb').read()
    # Test tile decompression & round-trip on 0x095284 (512 tiles)
    raw, end_off = decompress_tiles(rom, 0x095284, 0x200)
    recomp = compress_tiles(raw)
    raw2, _ = decompress_tiles(recomp, 0, 0x200)
    assert raw == raw2, "Tile round-trip failed!"
    print(f"Tile codec OK! 0x095284 (512 tiles): orig={end_off - 0x095284}B, recomp={len(recomp)}B")

    # Test tilemap decompression & round-trip on all 5 USA intro + 8 credits maps
    for name, off in [
        ("Intro 1", 0x0A5716), ("Intro 2", 0x0A57F8), ("Intro 3", 0x0A58BE),
        ("Intro 4", 0x0A5920), ("Intro 5", 0x0A59BA),
        ("Cred 1", 0x0A4FDC), ("Cred 2", 0x0A5058), ("Cred 3", 0x0A50EE),
        ("Cred 4", 0x0A51B2), ("Cred 5", 0x0A52A0), ("Cred 6", 0x0A534C),
        ("Cred 7", 0x0A5416), ("Cred 8", 0x0A54E2),
    ]:
        words, base, end = decompress_tilemap(rom, off)
        recomp_tm = compress_tilemap(words, 0)
        words2, _, _ = decompress_tilemap(recomp_tm, 0)
        assert words == words2, f"Tilemap round-trip failed for {name}!"
        print(f"  {name:8s} @ 0x{off:06X}: {len(words)} words, base=0x{base:04X}, orig={end - off}B, recomp={len(recomp_tm)}B")
