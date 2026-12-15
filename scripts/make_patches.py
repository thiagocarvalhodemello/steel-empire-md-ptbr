"""
Generate and verify .xdelta, .bps, and .ips patches for Steel Empire (USA) -> PT-BR.
Verifies 100% byte-for-byte SHA256 match after applying each patch to the original ROM.
"""
import hashlib
import os
import struct
import subprocess
import zlib

ORIG_ROM = 'Steel Empire (USA).md'
PATCHED_ROM = 'build/Steel Empire (PT-BR).md'
RELEASE_DIR = 'release'
WORK_DIR = 'work'
BASE_NAME = 'Steel_Empire_PTBR_v1'


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest().upper()


# =============================================================================
# IPS Encoder & Decoder (standard 24-bit offset, up to 16 MB)
# =============================================================================
def create_ips(src: bytes, dst: bytes) -> bytes:
    assert len(dst) <= 0xFFFFFF, "IPS max size is 16MB"
    out = bytearray(b'PATCH')
    n = len(dst)
    i = 0
    while i < n:
        sb = src[i] if i < len(src) else None
        if sb == dst[i]:
            i += 1
            continue
        start = i
        # Collect contiguous changed hunk (bridge tiny <= 4-byte identical gaps to reduce hunks)
        while i < n and (i - start) < 0xFF00:
            sb = src[i] if i < len(src) else None
            if sb != dst[i]:
                i += 1
            else:
                # Look ahead up to 5 bytes
                gap = 0
                while i + gap < n and gap < 6:
                    s2 = src[i + gap] if (i + gap) < len(src) else None
                    if s2 != dst[i + gap]:
                        break
                    gap += 1
                if gap < 6 and (i + gap) < n and (i + gap - start) < 0xFF00:
                    i += gap
                else:
                    break
        # Avoid magic EOF offset 0x454F46 ('EOF')
        if start == 0x454F46:
            start -= 1
        chunk = dst[start:i]
        # Use IPS RLE record if chunk is >= 16 bytes of a single repeated byte (e.g. 0xFF ROM expansion padding!)
        if len(chunk) >= 16 and len(set(chunk)) == 1:
            pos = start
            rem = len(chunk)
            val = chunk[0]
            while rem > 0:
                run = min(rem, 0xFFFF)
                if pos == 0x454F46:
                    pos -= 1
                    run = min(rem + 1, 0xFFFF)
                out.extend(struct.pack('>I', pos)[1:])
                out.extend(struct.pack('>HHB', 0, run, val))
                pos += run
                rem = (start + len(chunk)) - pos
        else:
            out.extend(struct.pack('>I', start)[1:])
            out.extend(struct.pack('>H', len(chunk)))
            out.extend(chunk)
    out.extend(b'EOF')
    return bytes(out)


def apply_ips(src: bytes, patch: bytes) -> bytes:
    assert patch[:5] == b'PATCH'
    out = bytearray(src)
    p = 5
    while True:
        if patch[p : p + 3] == b'EOF':
            break
        off = (patch[p] << 16) | (patch[p + 1] << 8) | patch[p + 2]
        size = struct.unpack('>H', patch[p + 3 : p + 5])[0]
        p += 5
        if size == 0:
            rle_len = struct.unpack('>H', patch[p : p + 2])[0]
            val = patch[p + 2]
            p += 3
            if off + rle_len > len(out):
                out.extend(b'\x00' * (off + rle_len - len(out)))
            out[off : off + rle_len] = bytes([val]) * rle_len
        else:
            data = patch[p : p + size]
            p += size
            if off + size > len(out):
                out.extend(b'\x00' * (off + size - len(out)))
            out[off : off + size] = data
    return bytes(out)


# =============================================================================
# BPS v1 Encoder & Decoder (official byuu/Flips BPS specification)
# =============================================================================
def _bps_varint(n: int) -> bytes:
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            break
        out.append(x)
        n -= 1
    return bytes(out)


def _bps_read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    data = 0
    shift = 1
    while True:
        x = buf[pos]
        pos += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            break
        shift <<= 7
        data += shift
    return data, pos


def create_bps(src: bytes, dst: bytes) -> bytes:
    """Create a valid, compact BPS v1 patch (SourceRead + TargetRead + TargetCopy for RLE)."""
    out = bytearray(b'BPS1')
    out.extend(_bps_varint(len(src)))
    out.extend(_bps_varint(len(dst)))
    out.extend(_bps_varint(0))  # metadata size = 0

    n = len(dst)
    i = 0
    target_rel_off = 0
    while i < n:
        # 1. Check SourceRead run (identical bytes at same offset in src)
        sr = 0
        while i + sr < n and i + sr < len(src) and src[i + sr] == dst[i + sr]:
            sr += 1
        if sr >= 1:
            out.extend(_bps_varint(((sr - 1) << 2) | 0))  # Action 0: SourceRead
            i += sr
            continue

        # 2. Check TargetCopy RLE run (repeated single byte >= 8 bytes, e.g. 0xFF expansion!)
        if i > 0 and dst[i] == dst[i - 1]:
            rep = 0
            while i + rep < n and dst[i + rep] == dst[i - 1]:
                rep += 1
            if rep >= 8:
                out.extend(_bps_varint(((rep - 1) << 2) | 3))  # Action 3: TargetCopy
                delta = (i - 1) - target_rel_off
                enc = (abs(delta) << 1) | (1 if delta < 0 else 0)
                out.extend(_bps_varint(enc))
                target_rel_off = (i - 1) + rep
                i += rep
                continue

        # 3. TargetRead until next SourceRead (>= 4 matching bytes) or RLE (>= 12 repeated bytes)
        start = i
        i += 1
        while i < n:
            # Stop if >= 4 bytes match src
            if i + 4 <= len(src) and i + 4 <= n and src[i : i + 4] == dst[i : i + 4]:
                break
            # Stop if >= 12 repeated bytes (for TargetCopy RLE)
            if dst[i] == dst[i - 1]:
                rep = 0
                while i + rep < n and dst[i + rep] == dst[i - 1] and rep < 12:
                    rep += 1
                if rep >= 12:
                    break
            i += 1
        chunk = dst[start:i]
        out.extend(_bps_varint(((len(chunk) - 1) << 2) | 1))  # Action 1: TargetRead
        out.extend(chunk)

    src_crc = zlib.crc32(src) & 0xFFFFFFFF
    dst_crc = zlib.crc32(dst) & 0xFFFFFFFF
    out.extend(struct.pack('<II', src_crc, dst_crc))
    patch_crc = zlib.crc32(out) & 0xFFFFFFFF
    out.extend(struct.pack('<I', patch_crc))
    return bytes(out)


def apply_bps(src: bytes, patch: bytes) -> bytes:
    assert patch[:4] == b'BPS1'
    expected_patch_crc = struct.unpack('<I', patch[-4:])[0]
    assert (zlib.crc32(patch[:-4]) & 0xFFFFFFFF) == expected_patch_crc, "BPS patch CRC mismatch!"
    src_crc, dst_crc = struct.unpack('<II', patch[-12:-4])
    assert (zlib.crc32(src) & 0xFFFFFFFF) == src_crc, "BPS source ROM CRC mismatch!"

    pos = 4
    src_len, pos = _bps_read_varint(patch, pos)
    dst_len, pos = _bps_read_varint(patch, pos)
    meta_len, pos = _bps_read_varint(patch, pos)
    pos += meta_len
    assert src_len == len(src)

    out = bytearray(dst_len)
    out_pos = 0
    src_rel = 0
    dst_rel = 0
    end_pos = len(patch) - 12

    while pos < end_pos:
        data, pos = _bps_read_varint(patch, pos)
        cmd = data & 3
        length = (data >> 2) + 1
        if cmd == 0:  # SourceRead
            out[out_pos : out_pos + length] = src[out_pos : out_pos + length]
            out_pos += length
        elif cmd == 1:  # TargetRead
            out[out_pos : out_pos + length] = patch[pos : pos + length]
            pos += length
            out_pos += length
        elif cmd == 2:  # SourceCopy
            d, pos = _bps_read_varint(patch, pos)
            src_rel += -(d >> 1) if (d & 1) else (d >> 1)
            for _ in range(length):
                out[out_pos] = src[src_rel]
                out_pos += 1
                src_rel += 1
        elif cmd == 3:  # TargetCopy
            d, pos = _bps_read_varint(patch, pos)
            dst_rel += -(d >> 1) if (d & 1) else (d >> 1)
            for _ in range(length):
                out[out_pos] = out[dst_rel]
                out_pos += 1
                dst_rel += 1

    assert out_pos == dst_len
    assert (zlib.crc32(out) & 0xFFFFFFFF) == dst_crc, "BPS target CRC mismatch!"
    return bytes(out)


def main():
    os.makedirs(RELEASE_DIR, exist_ok=True)
    os.makedirs(WORK_DIR, exist_ok=True)

    src = open(ORIG_ROM, 'rb').read()
    dst = open(PATCHED_ROM, 'rb').read()
    expected_sha = sha256_bytes(dst)
    print(f"Original ROM : {len(src)}B, CRC32={zlib.crc32(src)&0xFFFFFFFF:08X}")
    print(f"Patched  ROM : {len(dst)}B, CRC32={zlib.crc32(dst)&0xFFFFFFFF:08X}, SHA256={expected_sha}")

    # 1. XDELTA3
    xdelta_path = os.path.join(RELEASE_DIR, f'{BASE_NAME}.xdelta')
    if os.path.exists(xdelta_path):
        os.remove(xdelta_path)
    subprocess.run(['xdelta3', '-e', '-f', '-s', ORIG_ROM, PATCHED_ROM, xdelta_path], check=True)
    verify_xd = os.path.join(WORK_DIR, 'verify_xdelta.md')
    if os.path.exists(verify_xd):
        os.remove(verify_xd)
    subprocess.run(['xdelta3', '-d', '-f', '-s', ORIG_ROM, xdelta_path, verify_xd], check=True)
    xd_sha = sha256_bytes(open(verify_xd, 'rb').read())
    assert xd_sha == expected_sha, f"xdelta verify failed! {xd_sha} != {expected_sha}"
    print(f"  [OK] {xdelta_path} ({os.path.getsize(xdelta_path)} bytes) -> SHA256 MATCH!")

    # 2. BPS
    bps_path = os.path.join(RELEASE_DIR, f'{BASE_NAME}.bps')
    bps_data = create_bps(src, dst)
    open(bps_path, 'wb').write(bps_data)
    bps_out = apply_bps(src, bps_data)
    assert sha256_bytes(bps_out) == expected_sha, "BPS verify failed!"
    print(f"  [OK] {bps_path} ({len(bps_data)} bytes) -> SHA256 MATCH!")

    # 3. IPS
    ips_path = os.path.join(RELEASE_DIR, f'{BASE_NAME}.ips')
    ips_data = create_ips(src, dst)
    open(ips_path, 'wb').write(ips_data)
    ips_out = apply_ips(src, ips_data)
    assert sha256_bytes(ips_out) == expected_sha, "IPS verify failed!"
    print(f"  [OK] {ips_path} ({len(ips_data)} bytes) -> SHA256 MATCH!")


if __name__ == '__main__':
    main()
