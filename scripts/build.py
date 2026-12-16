"""
Deterministic ROM builder & verifier for Steel Empire (USA) -> PT-BR.
Reads:
  - Steel Empire (USA).md (original 1MB ROM, untouched)
  - tables/translation_ptbr.tsv
Produces:
  - build/Steel Empire (PT-BR).md (expanded 2MB ROM with fixed header & checksum)
  - work/preview/*.png (visual previews of every translated screen & graphic)
"""
import os
import struct
import zlib
import hashlib
from PIL import Image, ImageDraw
from capstone import Cs, CS_ARCH_M68K, CS_MODE_M68K_000

from se_codec import decompress_tiles, decompress_tilemap
from vwf_font import encode_ptbr, build_runtime_vwf_tables, measure_text, get_glyph_1bpp
from graphics_builder import (
    load_tsv,
    build_pause_graphic,
    build_warning_graphic,
    build_continue_gameover,
    build_title_vwf,
    build_copyright_screen,
    build_stage_start,
    build_options_vwf,
    make_opt_esc,
    build_intro_screens,
    build_vehicle_select,
    build_stage_clear,
    build_best_players,
    build_credits_screens,
)
from m68k_asm import emit_all_hooks

ORIG_ROM_PATH = 'Steel Empire (USA).md'
OUT_ROM_PATH = 'build/Steel Empire (PT-BR).md'
ORIG_CRC32 = 0xD0E7A0B6
EXPANDED_SIZE = 0x200000  # 2 MB


class RomAllocator:
    """Linear allocator in expanded ROM (0x100000..0x1FFFFF) with 128KB DMA boundary safety."""

    def __init__(self, rom: bytearray, start: int = 0x101000):
        self.rom = rom
        self.pos = start

    def alloc(self, data: bytes, align: int = 4, dma_safe: bool = False) -> int:
        # Align
        if self.pos % align != 0:
            self.pos += align - (self.pos % align)
        # Ensure VDP DMA block never crosses a 128KB (0x20000) boundary!
        if dma_safe and len(data) > 0:
            end = self.pos + len(data)
            if (self.pos // 0x20000) != ((end - 1) // 0x20000):
                self.pos = ((self.pos // 0x20000) + 1) * 0x20000
        addr = self.pos
        assert addr + len(data) <= len(self.rom), "Expanded ROM overflow!"
        self.rom[addr : addr + len(data)] = data
        self.pos = addr + len(data)
        return addr


def build_briefing_blobs(tsv: dict) -> list[bytes]:
    """Encode all 5 PT-BR briefings for the Runtime 68000 VWF Briefing Engine.
    Verifies every single line fits within 28 tiles (224 pixels)!"""
    specs = [
        ['BRIEF_01_P1', 'BRIEF_01_P2', 'BRIEF_01_P3', 'BRIEF_01_P4'],
        ['BRIEF_02_P1', 'BRIEF_02_P2', 'BRIEF_02_P3'],
        ['BRIEF_03_P1', 'BRIEF_03_P2'],
        ['BRIEF_04_P1', 'BRIEF_04_P2', 'BRIEF_04_P3'],
        ['BRIEF_05_P1', 'BRIEF_05_P2', 'BRIEF_05_P3'],
    ]
    blobs = []
    for m_idx, keys in enumerate(specs, 1):
        out = bytearray(struct.pack('>H', len(keys)))
        for k in keys:
            txt = tsv[k]['translation_ptbr'].replace('\\n', '\n')
            lines = txt.split('\n')
            assert len(lines) <= 3, f"{k} has {len(lines)} lines (max 3)!"
            for li, line in enumerate(lines):
                px_w = measure_text(line)
                assert px_w <= 220, f"{k} line {li+1} too wide ({px_w}px > 220px): {line!r}"
            out.extend(encode_ptbr(txt))
            out.append(0xFF)
        out.append(0x00)
        blobs.append(bytes(out))
    return blobs


def patch_options_strings(rom: bytearray, opt_entries: dict[str, tuple[int, int]]):
    """Patch Options Menu strings in-place (preserving exact original offsets & strides!)."""
    def write_at(off: int, data: bytes, expected_len: int):
        assert len(data) == expected_len, f"Options @0x{off:06X}: got {len(data)}B, expected {expected_len}B"
        rom[off : off + expected_len] = data

    def row_str(x: int, y: int, prefix: bytes, body: bytes, total_len: int) -> bytes:
        raw = prefix + bytes([x, y]) + body
        pad = total_len - len(raw) - 1
        assert pad >= 0, f"Row ({x},{y}) overflow: {len(raw)+1} > {total_len}"
        return raw + bytes([0xF2] * pad) + b'\xFF'

    # 1. Main Options Menu ($024D0A..$024DC7)
    write_at(0x024D0A, row_str(0x0C, 0x03, b'', make_opt_esc(*opt_entries['OPTIONS']), 10), 10)
    write_at(0x024D14, row_str(0x06, 0x07, b'', make_opt_esc(*opt_entries['DIFFICULTY']) + make_opt_esc(*opt_entries['NORMAL']), 21), 21)
    write_at(0x024D29, row_str(0x06, 0x09, b'', make_opt_esc(*opt_entries['SHIPS']) + b'3', 16), 16)
    write_at(0x024D39, row_str(0x06, 0x11, b'', make_opt_esc(*opt_entries['SOUND_TEST']) + b'1 ', 17), 17)
    write_at(0x024D4A, row_str(0x06, 0x0D, b'', make_opt_esc(*opt_entries['CONTROL']) + make_opt_esc(*opt_entries['A  SUPER BOMB']), 28), 28)
    write_at(0x024D66, row_str(0x06, 0x0E, b'', b' ' * 12 + make_opt_esc(*opt_entries['B  LEFT  SHOT']), 28), 28)
    write_at(0x024D82, row_str(0x06, 0x0F, b'', b' ' * 12 + make_opt_esc(*opt_entries['C  RIGHT SHOT']), 28), 28)
    write_at(0x024D9E, row_str(0x06, 0x0B, b'', make_opt_esc(*opt_entries['CONTINUES']) + b'2', 16), 16)
    write_at(0x024DAE, row_str(0x06, 0x13, b'', make_opt_esc(*opt_entries['EXIT']), 7), 7)
    # 0x024DB5: \xFE\xFE then 0x024DB7: \x06\x15 ROUND... (exact 18 bytes!)
    write_at(0x024DB5, row_str(0x06, 0x15, b'\xFE\xFE', make_opt_esc(*opt_entries['ROUND']) + b'1', 18), 18)

    # 2. Difficulties ($024E50..$024E64: 3 * 7 bytes)
    write_at(0x024E50, make_opt_esc(*opt_entries['EASY'], exact_len=7), 7)
    write_at(0x024E57, make_opt_esc(*opt_entries['NORMAL'], exact_len=7), 7)
    write_at(0x024E5E, make_opt_esc(*opt_entries['HARD'], exact_len=7), 7)

    # 3. All 12 Control Presets ($024F95..$02518C: 36 lines * 14 bytes)
    p = 0x024F95
    for _ in range(36):
        orig = rom[p : p + 13].decode('ascii')
        assert rom[p + 13] == 0xFF and orig in opt_entries, f"Unexpected control string at 0x{p:06X}: {orig!r}"
        write_at(p, make_opt_esc(*opt_entries[orig], exact_len=14), 14)
        p += 14


def fix_md_header_and_checksum(rom: bytearray) -> int:
    """Update ROM End at 0x1A4 and Mega Drive 16-bit checksum at 0x18E."""
    rom[0x1A4:0x1A8] = struct.pack('>I', len(rom) - 1)
    words = struct.unpack(f'>{(len(rom) - 0x200) // 2}H', rom[0x200:])
    csum = sum(words) & 0xFFFF
    rom[0x18E:0x190] = struct.pack('>H', csum)
    return csum


def render_previews(orig_rom: bytes, patched_rom: bytearray, tsv: dict, addrs: dict):
    """Render visual PNG verification previews of EVERY translated screen & graphic."""
    os.makedirs('work/preview', exist_ok=True)
    PAL = [(i * 17, i * 17, i * 17) for i in range(16)]
    PAL[0] = (16, 16, 48)
    PAL_WARN = list(PAL)
    PAL_WARN[0xE] = (240, 200, 40)
    PAL_WARN[0x2] = (24, 16, 16)

    def render_tiles_grid(raw: bytes, cols: int, pal=PAL) -> Image.Image:
        n = len(raw) // 32
        rows = max(1, (n + cols - 1) // cols)
        im = Image.new('RGB', (cols * 8, rows * 8), pal[0])
        px = im.load()
        for t in range(n):
            tx, ty = (t % cols) * 8, (t // cols) * 8
            tile = raw[t * 32 : (t + 1) * 32]
            for y in range(8):
                for x in range(8):
                    b = tile[y * 4 + x // 2]
                    c = (b >> 4) if (x % 2 == 0) else (b & 0xF)
                    px[tx + x, ty + y] = pal[c]
        return im

    def render_tilemap_img(words: list[int], w: int, h: int, vram: dict[int, bytes], pal=PAL) -> Image.Image:
        im = Image.new('RGB', (w * 8, h * 8), pal[0])
        px = im.load()
        for y in range(h):
            for x in range(w):
                word = words[y * w + x]
                tid = word & 0x7FF
                hf = bool(word & 0x0800)
                vf = bool(word & 0x1000)
                if tid in vram:
                    tile = vram[tid]
                    for py in range(8):
                        sy = (7 - py) if vf else py
                        for px_i in range(8):
                            sx = (7 - px_i) if hf else px_i
                            b = tile[sy * 4 + sx // 2]
                            c = (b >> 4) if (sx % 2 == 0) else (b & 0xF)
                            px[x * 8 + px_i, y * 8 + py] = pal[c]
        return im

    def mk_vram(*chunks):
        v = {}
        for base, raw in chunks:
            for i in range(len(raw) // 32):
                v[base + i] = raw[i * 32 : (i + 1) * 32]
        return v

    # 1. PAUSA & ALERTA!
    pausa_off = struct.unpack('>I', patched_rom[0x020A8A:0x020A8E])[0]
    pausa_raw, _ = decompress_tiles(bytes(patched_rom), pausa_off, 6)
    warn_off = struct.unpack('>I', patched_rom[0x002EF2:0x002EF6])[0]
    warn_raw, _ = decompress_tiles(bytes(patched_rom), warn_off, 28)

    im_pausa = render_tiles_grid(pausa_raw, 6)
    im_warn = render_tiles_grid(warn_raw[16 * 32 : 28 * 32], 12, pal=PAL_WARN)

    # 2. Continue & Game Over
    cg_cnt = struct.unpack('>H', patched_rom[0x019442:0x019444])[0]
    cg_src = struct.unpack('>I', patched_rom[0x019446:0x01944A])[0]
    cg_vram = mk_vram((0, bytes(patched_rom[cg_src : cg_src + cg_cnt * 32])))
    cont_src = struct.unpack('>I', patched_rom[0x019458:0x01945C])[0]
    go_src = struct.unpack('>I', patched_rom[0x01960A:0x01960E])[0]
    cont_w = [struct.unpack('>H', patched_rom[cont_src + k * 2 : cont_src + k * 2 + 2])[0] for k in range(32 * 28)]
    go_w = [struct.unpack('>H', patched_rom[go_src + k * 2 : go_src + k * 2 + 2])[0] for k in range(32 * 28)]
    im_cont = render_tilemap_img(cont_w, 32, 28, cg_vram)
    im_go = render_tilemap_img(go_w, 32, 28, cg_vram)

    # 3. Best Players
    t_991ec, _ = decompress_tiles(orig_rom, 0x0991EC, 0x9D)
    t_9e3f0, _ = decompress_tiles(orig_rom, 0x09E3F0, 0xFF)
    bp_tiles = bytes(patched_rom[addrs['best_tiles'] : addrs['best_tiles'] + addrs['best_tiles_cnt'] * 32])
    bp_vram = mk_vram((0, t_991ec), (0x100, t_9e3f0), (0x200, bp_tiles))
    bp_map_src = struct.unpack('>I', patched_rom[0x02559C:0x0255A0])[0]
    bp_w, _, _ = decompress_tilemap(bytes(patched_rom), bp_map_src)
    im_bp = render_tilemap_img(bp_w, 32, 28, bp_vram)

    # 4. Title Screen text mockup (verifying patched sprite tables $02649E/$0264AA + credit at Y=26)
    title_raw = bytes(patched_rom[addrs['title_tiles'] : addrs['title_tiles'] + addrs['title_tiles_cnt'] * 32])
    title_vram = mk_vram((0x500, title_raw))
    tw = [0] * (32 * 28)
    for i in range(addrs['title_push_len']):
        tw[16 * 32 + 10 + i] = 0x500 + addrs['title_push_off'] + i
    # Decode actual patched sprite words at $02649E (Iniciar) and $0264AA (Opções) with +2 as in $02646E
    for idx_row, tbl_off in ((18, 0x02649E), (19, 0x0264AA)):
        p = tbl_off
        col = 13
        while True:
            w = struct.unpack('>H', patched_rom[p : p + 2])[0]
            p += 2
            if w == 0xFFFF:
                break
            tw[idx_row * 32 + col] = (w + 2) & 0x7FF
            col += 1
    for i in range(addrs['title_cred_len']):
        tw[26 * 32 + 8 + i] = 0x500 + addrs['title_cred_off'] + i
    im_title = render_tilemap_img(tw, 32, 28, title_vram)

    # 4b. Simulate Boot Copyright Screen directly from patched ROM records & tiles!
    copy_raw = bytes(patched_rom[addrs['copy_tiles'] : addrs['copy_tiles'] + addrs['copy_tiles_cnt'] * 32])
    copy_vram = mk_vram((0x390, copy_raw))
    copy_w = [0] * (32 * 28)
    p = addrs['copy_records']
    while True:
        cx = struct.unpack('>H', patched_rom[p : p + 2])[0]
        if cx == 0xFFFF:
            break
        cy, ccnt = struct.unpack('>HH', patched_rom[p + 2 : p + 6])
        p += 6
        for i in range(ccnt):
            w = struct.unpack('>H', patched_rom[p : p + 2])[0]
            p += 2
            tid = (w + 2) & 0x7FF
            if 0 <= cx + i < 32 and 0 <= cy < 28:
                copy_w[cy * 32 + cx + i] = tid
    PAL_COPY = list(PAL)
    PAL_COPY[0] = (72, 72, 32)  # olive copyright screen background
    im_copy = render_tilemap_img(copy_w, 32, 28, copy_vram, pal=PAL_COPY)

    # 4c. Simulate Stage Start ("FASE 1 INÍCIO / BOA SORTE !") from patched ROM with real Palette 2 green!
    ss_cnt = struct.unpack('>H', patched_rom[0x0182B6:0x0182B8])[0]
    ss_src = struct.unpack('>I', patched_rom[0x0182BA:0x0182BE])[0]
    ss_vram = mk_vram((0x300, bytes(patched_rom[ss_src : ss_src + ss_cnt * 32])))
    ss_map_ptr = struct.unpack('>I', patched_rom[0x018290:0x018294])[0]
    ss_w = [struct.unpack('>H', patched_rom[ss_map_ptr + k * 2 : ss_map_ptr + k * 2 + 2])[0] for k in range(40 * 28)]
    # Overlay dynamic Stage 1 digit at the exact patched RAM target ($017FB4)
    dig_ram = struct.unpack('>I', patched_rom[0x017FB4:0x017FB8])[0]
    dig_off = dig_ram - 0x00FF1040
    dig_y, dig_x = dig_off // 0x100, (dig_off % 0x100) // 2
    d_words = struct.unpack('>4H', patched_rom[0x0196DA:0x0196E2])
    ss_w[dig_y * 40 + dig_x] = (d_words[0] + 0x300) & 0xFFFF
    ss_w[dig_y * 40 + dig_x + 1] = (d_words[1] + 0x300) & 0xFFFF
    ss_w[(dig_y + 1) * 40 + dig_x] = (d_words[2] + 0x300) & 0xFFFF
    ss_w[(dig_y + 1) * 40 + dig_x + 1] = (d_words[3] + 0x300) & 0xFFFF
    # Convert Mega Drive CRAM Palette 2 (0x0184D0 + 64) to RGB
    md_pal2 = struct.unpack('>16H', orig_rom[0x0184D0 + 64 : 0x0184D0 + 96])
    PAL_STG = [(((c >> 1) & 7) * 36, ((c >> 5) & 7) * 36, ((c >> 9) & 7) * 36) for c in md_pal2]
    PAL_STG[0] = (96, 72, 80)  # muted sky bg for contrast
    im_stgstart = render_tilemap_img(ss_w, 40, 28, ss_vram, pal=PAL_STG)

    # 5. Simulate Options Menu from actual patched ROM bytes!
    t_95284, _ = decompress_tiles(orig_rom, 0x095284, 0x200)
    opt_raw = bytes(patched_rom[addrs['opt_tiles'] : addrs['opt_tiles'] + addrs['opt_tiles_cnt'] * 32])
    opt_vram = mk_vram((0, t_95284), (0x200, opt_raw))
    ow = [0] * (32 * 28)
    p = 0x024D0A
    while True:
        b0 = patched_rom[p]
        if b0 == 0xFF:
            break
        if b0 == 0xFE:
            p += 2
            continue
        x, y = patched_rom[p], patched_rom[p + 1]
        p += 2
        cx = x
        while True:
            ch = patched_rom[p]
            p += 1
            if ch == 0xFF:
                break
            elif ch == 0xF2:
                continue
            elif ch == 0xF0:
                tid = (patched_rom[p] << 8) | patched_rom[p + 1]
                cnt = patched_rom[p + 2]
                p += 3
                for k in range(cnt):
                    if 0 <= cx < 32 and 0 <= y < 28:
                        ow[y * 32 + cx] = tid + k
                    cx += 1
            elif ch == 0x20:
                cx += 1
            elif 0x30 <= ch <= 0x39:
                ow[y * 32 + cx] = ch + 0x80
                cx += 1
            else:
                ow[y * 32 + cx] = ch + 0x4F
                cx += 1
    im_opt = render_tilemap_img(ow, 32, 28, opt_vram)

    # 6. Simulate Stage Clear screen from patched ROM!
    sc_raw = bytes(patched_rom[addrs['stgclr_tiles'] : addrs['stgclr_tiles'] + addrs['stgclr_tiles_cnt'] * 32])
    sc_vram = mk_vram((0x100, t_991ec), (0x200, sc_raw))
    scw = [0] * (32 * 28)
    b1_ptr = struct.unpack('>I', patched_rom[0x02B816:0x02B81A])[0]
    bh, bw = struct.unpack('>HH', patched_rom[b1_ptr : b1_ptr + 4])
    for ty in range(bh):
        for tx in range(bw):
            if 2 + tx < 32:
                scw[(3 + ty) * 32 + (2 + tx)] = struct.unpack('>H', patched_rom[b1_ptr + 4 + (ty * bw + tx) * 2 : b1_ptr + 6 + (ty * bw + tx) * 2])[0]
    ys_ptr = struct.unpack('>I', patched_rom[0x02B644:0x02B648])[0]
    for i in range(10):
        scw[9 * 32 + 6 + i] = struct.unpack('>H', patched_rom[ys_ptr + i * 2 : ys_ptr + i * 2 + 2])[0]
    bt_ptr = struct.unpack('>I', patched_rom[0x02B3D4:0x02B3D8])[0]
    for bi in range(6):
        sptr = struct.unpack('>I', patched_rom[bt_ptr + bi * 4 : bt_ptr + bi * 4 + 4])[0]
        slen = struct.unpack('>H', patched_rom[sptr : sptr + 2])[0]
        for i in range(slen):
            scw[(13 + bi * 2) * 32 + 4 + i] = struct.unpack('>H', patched_rom[sptr + 2 + i * 2 : sptr + 4 + i * 2])[0]
    im_sc = render_tilemap_img(scw, 32, 28, sc_vram)

    # 7. Simulate Vehicle Select from patched ROM!
    veh_raw = bytes(patched_rom[addrs['veh_tiles'] : addrs['veh_tiles'] + addrs['veh_tiles_cnt'] * 32])
    veh_vram = mk_vram((0x200, veh_raw))
    vw = [0] * (32 * 28)
    for ptr_off in (0x02C18C, 0x02C196, 0x02C1BE):
        p = struct.unpack('>I', patched_rom[ptr_off : ptr_off + 4])[0]
        while True:
            cnt = struct.unpack('>H', patched_rom[p : p + 2])[0]
            if cnt == 0xFF:
                break
            rx, ry = struct.unpack('>HH', patched_rom[p + 2 : p + 6])
            for i in range(cnt):
                if rx + i < 32 and ry < 28:
                    vw[ry * 32 + rx + i] = struct.unpack('>H', patched_rom[p + 6 + i * 2 : p + 8 + i * 2])[0]
            p += 6 + cnt * 2
    im_veh = render_tilemap_img(vw, 32, 28, veh_vram)

    # 8. Simulate Intro 0..4 from patched ROM!
    intro_imgs = []
    for i in range(5):
        ent = addrs['intro_table'] + i * 12
        t_ptr, n_t, _, d_ptr = struct.unpack('>IHHI', patched_rom[ent : ent + 12])
        t_raw = bytes(patched_rom[t_ptr : t_ptr + n_t * 32])
        # Parse $C850 descriptor at d_ptr: 6000 0000 00FFD000 8020 001C <rle_ptr>
        rle_ptr = struct.unpack('>I', patched_rom[d_ptr + 12 : d_ptr + 16])[0]
        iw, _, _ = decompress_tilemap(bytes(patched_rom), rle_ptr)
        ivram = mk_vram((2, t_95284), (0x390, t_raw))
        intro_imgs.append((f"Intro {i+1}", render_tilemap_img(iw, 32, 28, ivram)))

    # 9. Simulate Credits 0..7 from patched ROM!
    t_a31fe, _ = decompress_tiles(orig_rom, 0x0A31FE, 0x100)
    cred_imgs = []
    for i in range(8):
        ent = addrs['cred_table'] + i * 12
        t_ptr, n_t, _, d_ptr = struct.unpack('>IHHI', patched_rom[ent : ent + 12])
        t_raw = bytes(patched_rom[t_ptr : t_ptr + n_t * 32])
        rle_ptr = struct.unpack('>I', patched_rom[d_ptr + 10 : d_ptr + 14])[0]
        cw, _, _ = decompress_tilemap(bytes(patched_rom), rle_ptr)
        cvram = mk_vram((0, t_9e3f0), (0x050, t_raw), (0x100, t_a31fe))
        cred_imgs.append((f"Credits {i+1}", render_tilemap_img(cw, 32, 28, cvram)))

    # 10. Simulate Runtime VWF Briefing (Mission 1 Page 3 & Mission 5 Page 3) directly from ROM!
    im_brief = Image.new('RGB', (256, 224), PAL[0])
    bpx = im_brief.load()
    sample_briefs = [
        tsv['BRIEF_01_P1']['translation_ptbr'].replace('\\n', '\n'),
        tsv['BRIEF_01_P3']['translation_ptbr'].replace('\\n', '\n'),
        tsv['BRIEF_05_P2']['translation_ptbr'].replace('\\n', '\n'),
        tsv['BRIEF_05_P3']['translation_ptbr'].replace('\\n', '\n'),
    ]
    g_tbl = bytes(patched_rom[addrs['vwf_glyphs'] : addrs['vwf_glyphs'] + 160 * 8])
    w_tbl = bytes(patched_rom[addrs['vwf_widths'] : addrs['vwf_widths'] + 160])
    cur_y = 8
    for blk in sample_briefs:
        for line in blk.split('\n'):
            px_x = 12
            for b in encode_ptbr(line):
                adv = w_tbl[b]
                for gy in range(8):
                    row = g_tbl[b * 8 + gy]
                    for gx in range(8):
                        if row & (0x80 >> gx):
                            if px_x + gx < 256 and cur_y + gy < 224:
                                bpx[px_x + gx, cur_y + gy] = PAL[15]
                px_x += adv
            cur_y += 14
        cur_y += 8

    # Stitch 2 clean verification sheets!
    def make_sheet(items, out_path, cols=4):
        w = max(im.width for _, im in items) + 12
        h = max(im.height for _, im in items) + 20
        rows = (len(items) + cols - 1) // cols
        sh = Image.new('RGB', (w * cols, h * rows), (32, 32, 32))
        dr = ImageDraw.Draw(sh)
        for idx, (lbl, im) in enumerate(items):
            r, c = divmod(idx, cols)
            dr.text((c * w + 6, r * h + 2), lbl, fill=(255, 255, 100))
            sh.paste(im, (c * w + 6, r * h + 16))
        sh.save(out_path)

    # Sheet 1: Menus, Title, Briefings, Vehicle Select, Stage Clear, Best Players, Continue, Game Over, PAUSA/ALERTA
    ov = Image.new('RGB', (256, 224), (24, 24, 48))
    odr = ImageDraw.Draw(ov)
    odr.text((8, 12), "PAUSA (3x):", fill=(255, 255, 100))
    ov.paste(im_pausa.resize((im_pausa.width * 3, im_pausa.height * 3), Image.NEAREST), (8, 30))
    odr.text((8, 80), "ALERTA! (2x):", fill=(255, 255, 100))
    ov.paste(im_warn.resize((im_warn.width * 2, im_warn.height * 2), Image.NEAREST), (8, 98))

    make_sheet([
        ("Title VWF + Credit", im_title),
        ("Copyright Screen VWF", im_copy),
        ("Stage Start (Green Stencil)", im_stgstart),
        ("Options Menu VWF", im_opt),
        ("Briefings Runtime VWF", im_brief),
        ("Vehicle Select VWF", im_veh),
        ("Stage Clear VWF", im_sc),
        ("Best Players", im_bp),
        ("Continue", im_cont),
        ("Game Over", im_go),
        ("PAUSA & ALERTA!", ov),
    ], 'work/preview/sheet1_menus_ui.png', cols=3)

    # Also save dedicated 2x preview of the 3 v2 fixes for crisp inspection!
    make_sheet([
        ("Title Menu + Credit (Y=26)", im_title.resize((im_title.width * 2, im_title.height * 2), Image.NEAREST)),
        ("Copyright Screen PT-BR", im_copy.resize((im_copy.width * 2, im_copy.height * 2), Image.NEAREST)),
        ("Stage 1 Start / Boa Sorte!", im_stgstart.resize((im_stgstart.width * 2, im_stgstart.height * 2), Image.NEAREST)),
    ], 'work/preview/v2_ajustes_preview.png', cols=2)

    make_sheet(intro_imgs + cred_imgs, 'work/preview/sheet2_intro_credits.png', cols=4)
    print("Saved verification previews: work/preview/sheet1_menus_ui.png, sheet2_intro_credits.png & v2_ajustes_preview.png")


def main():
    assert os.path.exists(ORIG_ROM_PATH), f"Missing {ORIG_ROM_PATH}"
    orig_rom = open(ORIG_ROM_PATH, 'rb').read()
    crc = zlib.crc32(orig_rom) & 0xFFFFFFFF
    assert crc == ORIG_CRC32, f"Unexpected ROM CRC32: {crc:08X} (expected {ORIG_CRC32:08X})"

    tsv = load_tsv()
    os.makedirs('build', exist_ok=True)

    # Expand ROM to 2MB
    rom = bytearray(orig_rom) + bytearray([0xFF] * (EXPANDED_SIZE - len(orig_rom)))
    alloc = RomAllocator(rom, start=0x101000)
    addrs: dict[str, int] = {}

    # 1. Runtime VWF tables (Briefings)
    vwf_glyphs, vwf_widths = build_runtime_vwf_tables()
    addrs['vwf_widths'] = alloc.alloc(vwf_widths, align=4)
    addrs['vwf_glyphs'] = alloc.alloc(vwf_glyphs, align=4)

    # 2. Briefings (5 PT-BR missions)
    brief_blobs = build_briefing_blobs(tsv)
    brief_ptrs = [alloc.alloc(b, align=2) for b in brief_blobs]
    for i, ptr in enumerate(brief_ptrs):
        rom[0x029ECE + i * 4 : 0x029ED2 + i * 4] = struct.pack('>I', ptr)

    # 3. Title Screen VWF tiles & in-place sprite tables ($02649E START -> Iniciar, $0264AA OPTION -> Opções)
    title_tiles, title_meta = build_title_vwf(tsv)
    addrs['title_tiles'] = alloc.alloc(title_tiles, align=4)
    addrs.update(title_meta)

    orig_start_spr = struct.unpack('>6H', orig_rom[0x02649E:0x0264AA])
    assert orig_start_spr == (0xE0D2, 0xE0D3, 0xE0C0, 0xE0D1, 0xE0D3, 0xFFFF), f"Unexpected START table: {orig_start_spr}"
    new_start_spr = [0xE500 + title_meta['title_start_off'] - 2 + i for i in range(5)] + [0xFFFF]
    rom[0x02649E:0x0264AA] = struct.pack('>6H', *new_start_spr)

    orig_opt_spr = struct.unpack('>7H', orig_rom[0x0264AA:0x0264B8])
    assert orig_opt_spr == (0xE0CE, 0xE0CF, 0xE0D3, 0xE0C8, 0xE0CE, 0xE0CD, 0xFFFF), f"Unexpected OPTION table: {orig_opt_spr}"
    new_opt_spr = [0xE500 + title_meta['title_opt_off'] - 2 + i for i in range(6)] + [0xFFFF]
    rom[0x0264AA:0x0264B8] = struct.pack('>7H', *new_opt_spr)

    # 3b. Boot Copyright Screen VWF tiles & $026BA8 record list
    copy_tiles, copy_records = build_copyright_screen(tsv)
    addrs['copy_tiles'] = alloc.alloc(copy_tiles, align=4)
    addrs['copy_tiles_cnt'] = len(copy_tiles) // 32
    addrs['copy_records'] = alloc.alloc(copy_records, align=2)

    # 3c. Stage Start Overlay ("FASE X INÍCIO / BOA SORTE !", DMA-safe!)
    stgstart_tiles, stgstart_map = build_stage_start(orig_rom, tsv)
    p_stgstart_tiles = alloc.alloc(stgstart_tiles, align=4, dma_safe=True)
    p_stgstart_map = alloc.alloc(stgstart_map, align=2)
    assert struct.unpack('>HHI', orig_rom[0x0182B6:0x0182BE]) == (0x008A, 0x0300, 0x0008C8C0), "Unexpected Stage Start DMA entry 4!"
    rom[0x0182B6:0x0182B8] = struct.pack('>H', len(stgstart_tiles) // 32)
    rom[0x0182BA:0x0182BE] = struct.pack('>I', p_stgstart_tiles)
    assert struct.unpack('>I', orig_rom[0x018290:0x018294])[0] == 0x0006B69E, "Unexpected Stage Start map ptr!"
    rom[0x018290:0x018294] = struct.pack('>I', p_stgstart_map)
    assert struct.unpack('>I', orig_rom[0x017FB4:0x017FB8])[0] == 0x00FF1866, "Unexpected Stage Start digit RAM ptr!"
    rom[0x017FB4:0x017FB8] = struct.pack('>I', 0x00FF1864)  # row 8, col 18..19 between FASE and INÍCIO

    # 4. Options Menu VWF tiles & in-place escaped strings
    opt_tiles, opt_entries = build_options_vwf(tsv)
    addrs['opt_tiles'] = alloc.alloc(opt_tiles, align=4)
    addrs['opt_tiles_cnt'] = len(opt_tiles) // 32
    patch_options_strings(rom, opt_entries)

    # 5. USA Intro Cutscene (5 screens)
    intro_screens = build_intro_screens(orig_rom, tsv)
    intro_table = bytearray()
    for t_raw, rle_map in intro_screens:
        t_ptr = alloc.alloc(t_raw, align=4)
        rle_ptr = alloc.alloc(rle_map, align=2)
        # $C850 descriptor matching original 0x027CDE:
        # flags=0x6000 (has base_add & dest), base_add=0x0000, dest=0x00FFD000, w=0x8020 (comp, 32), h=0x001C (28), src=rle_ptr
        desc = struct.pack('>HHIHHI', 0x6000, 0x0000, 0x00FFD000, 0x8020, 0x001C, rle_ptr)
        d_ptr = alloc.alloc(desc, align=2)
        intro_table.extend(struct.pack('>IHHI', t_ptr, len(t_raw) // 32, 0, d_ptr))
    addrs['intro_table'] = alloc.alloc(bytes(intro_table), align=4)

    # 6. Vehicle Select VWF tiles & records
    veh_tiles, rec_striker, rec_zep, rec_labels = build_vehicle_select(tsv)
    addrs['veh_tiles'] = alloc.alloc(veh_tiles, align=4)
    addrs['veh_tiles_cnt'] = len(veh_tiles) // 32
    p_striker = alloc.alloc(rec_striker, align=2)
    p_zep = alloc.alloc(rec_zep, align=2)
    p_vlabels = alloc.alloc(rec_labels, align=2)
    rom[0x02C18C:0x02C190] = struct.pack('>I', p_striker)
    rom[0x02C196:0x02C19A] = struct.pack('>I', p_zep)
    rom[0x02C1BE:0x02C1C2] = struct.pack('>I', p_vlabels)

    # 7. Stage Clear VWF + 16x16 stencil banners
    sc_tiles, sc_data = build_stage_clear(tsv)
    addrs['stgclr_tiles'] = alloc.alloc(sc_tiles, align=4)
    addrs['stgclr_tiles_cnt'] = sc_data['tiles_cnt']
    bonus_ptrs = bytearray()
    for tids in sc_data['bonuses']:
        rec = struct.pack('>H', len(tids)) + b''.join(struct.pack('>H', t) for t in tids)
        bonus_ptrs.extend(struct.pack('>I', alloc.alloc(rec, align=2)))
    p_bonus_tbl = alloc.alloc(bytes(bonus_ptrs), align=4)
    p_your_score = alloc.alloc(b''.join(struct.pack('>H', t) for t in sc_data['your_score']), align=2)
    stg_tot_rec = (
        struct.pack('>H', len(sc_data['stage_lbl']))
        + b''.join(struct.pack('>H', t) for t in sc_data['stage_lbl'])
        + struct.pack('>H', len(sc_data['total_bonus']))
        + b''.join(struct.pack('>H', t) for t in sc_data['total_bonus'])
    )
    p_stg_tot = alloc.alloc(stg_tot_rec, align=2)
    p_b1 = alloc.alloc(sc_data['banner_clear'], align=2)
    p_b2 = alloc.alloc(sc_data['banner_complete'], align=2)
    rom[0x02B3D4:0x02B3D8] = struct.pack('>I', p_bonus_tbl)
    rom[0x02B644:0x02B648] = struct.pack('>I', p_your_score)
    rom[0x02B66A:0x02B66E] = struct.pack('>I', p_stg_tot)
    rom[0x02B816:0x02B81A] = struct.pack('>I', p_b1)
    rom[0x02B822:0x02B826] = struct.pack('>I', p_b2)

    # 8. Best Players high score screen
    bp_tiles, bp_rle = build_best_players(orig_rom, tsv)
    addrs['best_tiles'] = alloc.alloc(bp_tiles, align=4)
    addrs['best_tiles_cnt'] = len(bp_tiles) // 32
    p_bp_rle = alloc.alloc(bp_rle, align=2)
    rom[0x02559C:0x0255A0] = struct.pack('>I', p_bp_rle)

    # 9. Continue & Game Over (raw DMA — MUST be DMA-safe!)
    cg_tiles, cont_map, go_map = build_continue_gameover(orig_rom, tsv)
    p_cg_tiles = alloc.alloc(cg_tiles, align=4, dma_safe=True)
    p_cont_map = alloc.alloc(cont_map, align=2)
    p_go_map = alloc.alloc(go_map, align=2)
    # Patch $019440 ($C7F0 descriptor): cnt(w)=1, ntiles(w), vtile(w)=0, src(l)
    rom[0x019442:0x019444] = struct.pack('>H', len(cg_tiles) // 32)
    rom[0x019446:0x01944A] = struct.pack('>I', p_cg_tiles)
    # Patch $019452 (Continue map) and $019604 (Game Over map)
    rom[0x019458:0x01945C] = struct.pack('>I', p_cont_map)
    rom[0x01960A:0x01960E] = struct.pack('>I', p_go_map)

    # 10. Ending Credits (8 screens)
    cred_screens = build_credits_screens(orig_rom, tsv)
    cred_table = bytearray()
    for t_raw, rle_map in cred_screens:
        t_ptr = alloc.alloc(t_raw, align=4)
        rle_ptr = alloc.alloc(rle_map, align=2)
        # $C850 descriptor matching original 0x02CF64 (14 bytes: flags=0x4000? Wait: let's copy exact header bytes from 0x02CF64!)
        orig_desc_hdr = bytes(orig_rom[0x02CF64 : 0x02CF64 + 10])
        desc = orig_desc_hdr + struct.pack('>I', rle_ptr)
        d_ptr = alloc.alloc(desc, align=2)
        cred_table.extend(struct.pack('>IHHI', t_ptr, len(t_raw) // 32, 0, d_ptr))
    addrs['cred_table'] = alloc.alloc(bytes(cred_table), align=4)

    # 11. In-Game Graphics: PAUSE -> PAUSA, WARNIG! -> ALERTA!
    pausa_comp = build_pause_graphic(orig_rom)
    p_pausa = alloc.alloc(pausa_comp, align=2)
    rom[0x020A8A:0x020A8E] = struct.pack('>I', p_pausa)

    warn_comp = build_warning_graphic(orig_rom)
    p_warn = alloc.alloc(warn_comp, align=2)
    for ref in (0x002EF2, 0x002F3C, 0x002F56, 0x02BCA0, 0x02C526):
        assert struct.unpack('>I', orig_rom[ref : ref + 4])[0] == 0x07FCB8
        rom[ref : ref + 4] = struct.pack('>I', p_warn)

    # 12. Assemble all 68000 hooks & Runtime Briefing VWF Engine at 0x100000
    code_bytes, labels = emit_all_hooks(0x100000, addrs)
    assert len(code_bytes) <= 0x1000, f"Code block too large: {len(code_bytes)}"
    rom[0x100000 : 0x100000 + len(code_bytes)] = code_bytes

    # 13. Install all 68000 hooks (verified exact byte sizes!)
    def patch_jsr(addr: int, target: int):
        rom[addr : addr + 6] = b'\x4E\xB9' + struct.pack('>I', target)

    def patch_jmp(addr: int, target: int):
        rom[addr : addr + 6] = b'\x4E\xF9' + struct.pack('>I', target)

    # Options VRAM load ($02458A: jsr $2522.l = 6 bytes)
    assert orig_rom[0x02458A:0x024590] == b'\x4E\xB9\x00\x00\x25\x22'
    patch_jsr(0x02458A, labels['hook_options_vram_load'])

    # Options text draw ($024A9A: move.b (a6)+, d4; cmpi.w #$20, d4 = 6 bytes)
    assert orig_rom[0x024A9A:0x024AA0] == b'\x18\x1E\x0C\x44\x00\x20'
    patch_jmp(0x024A9A, labels['hook_options_draw'])

    # Title VRAM load ($026E4C: jsr $2522.l = 6 bytes)
    assert orig_rom[0x026E4C:0x026E52] == b'\x4E\xB9\x00\x00\x25\x22'
    patch_jsr(0x026E4C, labels['hook_title_vram_load'])

    # Title persistent credit ($0267A2: bsr.w $2aa58; rts = 6 bytes, called in BOTH title paths!)
    assert orig_rom[0x0267A2:0x0267A8] == b'\x61\x00\x42\xB4\x4E\x75'
    patch_jmp(0x0267A2, labels['hook_title_credit'])

    # Title PUSH START / Blink eraser
    patch_jmp(0x026636, labels['hook_title_push_start'])
    patch_jmp(0x02664E, labels['hook_title_erase_push'])

    # Boot Copyright Screen ($026BA8: lea.l $2713c.l, a0 = 6 bytes)
    assert orig_rom[0x026BA8:0x026BAE] == b'\x41\xF9\x00\x02\x71\x3C'
    patch_jmp(0x026BA8, labels['hook_copyright_screen'])

    # USA Intro loader ($027CC0)
    patch_jmp(0x027CC0, labels['hook_intro_load'])

    # Stage Briefings Runtime VWF hooks ($0292B6, $029530, $0293EE)
    assert orig_rom[0x0292B6:0x0292BE] == b'\x42\x79\x00\xFF\xBD\x5E\x4E\x75'
    patch_jmp(0x0292B6, labels['hook_briefing_init'])
    rom[0x0292BC:0x0292BE] = b'\x4E\x71'

    assert orig_rom[0x029530:0x029538] == b'\x33\xFC\x00\x01\x00\xFF\xBD\x66'
    patch_jsr(0x029530, labels['hook_briefing_pagebreak'])
    rom[0x029536:0x029538] = b'\x4E\x71'

    patch_jmp(0x0293EE, labels['hook_briefing_vwf_draw'])

    # Vehicle Select VRAM load ($02C49A: jsr $2522.l = 6 bytes)
    assert orig_rom[0x02C49A:0x02C4A0] == b'\x4E\xB9\x00\x00\x25\x22'
    patch_jsr(0x02C49A, labels['hook_veh_vram_load'])

    # Stage Clear VRAM load ($02BC6C: jsr $2522.l = 6 bytes)
    assert orig_rom[0x02BC6C:0x02BC72] == b'\x4E\xB9\x00\x00\x25\x22'
    patch_jsr(0x02BC6C, labels['hook_stageclear_vram_load'])

    # Best Players VRAM load ($025774: jsr $2522.l = 6 bytes)
    assert orig_rom[0x025774:0x02577A] == b'\x4E\xB9\x00\x00\x25\x22'
    patch_jsr(0x025774, labels['hook_bestplayers_vram_load'])

    # Ending Credits loader ($02CC0C)
    patch_jmp(0x02CC0C, labels['hook_credits_load'])

    # 14. Update header ROM End & Checksum
    csum = fix_md_header_and_checksum(rom)

    with open(OUT_ROM_PATH, 'wb') as f:
        f.write(rom)

    # 15. Verify Capstone disassembly at every patched hook site!
    md = Cs(CS_ARCH_M68K, CS_MODE_M68K_000)
    for h_addr in (0x02458A, 0x024A9A, 0x026E4C, 0x0267A2, 0x026636, 0x02664E, 0x026BA8,
                   0x027CC0, 0x0292B6, 0x029530, 0x0293EE, 0x02C49A, 0x02BC6C, 0x025774, 0x02CC0C):
        insns = list(md.disasm(bytes(rom[h_addr : h_addr + 6]), h_addr))
        assert len(insns) == 1 and insns[0].mnemonic in ('jsr', 'jmp'), f"Bad hook at 0x{h_addr:06X}"

    # Verify checksum independently
    verify_csum = sum(struct.unpack(f'>{(len(rom) - 0x200) // 2}H', rom[0x200:])) & 0xFFFF
    assert verify_csum == csum == struct.unpack('>H', rom[0x18E:0x190])[0]

    print(f"BUILD SUCCESS! {OUT_ROM_PATH}")
    print(f"  Size       : {len(rom)} bytes (0x{len(rom):06X})")
    print(f"  Expanded   : used 0x100000..0x{alloc.pos:06X} ({alloc.pos - 0x100000} bytes)")
    print(f"  Checksum   : 0x{csum:04X} (verified OK)")
    print(f"  CRC32      : {zlib.crc32(rom) & 0xFFFFFFFF:08X}")
    print(f"  SHA256     : {hashlib.sha256(rom).hexdigest().upper()}")

    # 16. Render full PNG previews
    render_previews(orig_rom, rom, tsv, addrs)


if __name__ == '__main__':
    main()
