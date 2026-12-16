"""
Builds all translated 4bpp graphics, VWF tile strips, redrawn pixel-art textures,
and RLE/raw tilemaps for Steel Empire (USA) -> PT-BR.
"""
import csv
import struct
from se_codec import decompress_tiles, compress_tiles, decompress_tilemap, compress_tilemap
from vwf_font import render_vwf_strip, render_stencil_16x16, get_glyph_1bpp, RAW_GLYPHS, measure_text


def load_tsv(path: str = 'tables/translation_ptbr.tsv') -> dict[str, dict[str, str]]:
    rows = {}
    with open(path, 'r', encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            rows[row['id']] = row
    return rows


# =============================================================================
# 1. Redrawn In-Game Graphic Overlays: PAUSE -> PAUSA, WARNIG! -> ALERTA!
# =============================================================================
def build_pause_graphic(rom: bytes) -> bytes:
    """Redraw 6-tile PAUSE (0x020BCE) -> PAUSA in identical 8-color metallic pixel art.
    Only the final letter 'E' (x=40..47) is redrawn into 'A' matching the exact 'A' at x=16..23!"""
    raw = bytearray(decompress_tiles(rom, 0x020BCE, 6)[0])

    def get_px(x, y):
        t = x // 8
        lx = x % 8
        b = raw[t * 32 + y * 4 + (lx // 2)]
        return (b >> 4) if (lx % 2 == 0) else (b & 0xF)

    def set_px(x, y, col):
        t = x // 8
        lx = x % 8
        idx = t * 32 + y * 4 + (lx // 2)
        b = raw[idx]
        if lx % 2 == 0:
            raw[idx] = ((col & 0xF) << 4) | (b & 0xF)
        else:
            raw[idx] = (b & 0xF0) | (col & 0xF)

    # Copy exact pixel art of original 'A' (x=16..23) onto the 'E' slot (x=40..47)!
    # Original 'A' sits at x=16..23 (tile 2) — pixel-perfect match for the final 'A' of PAUSA!
    for y in range(8):
        for lx in range(8):
            col = get_px(16 + lx, y)
            set_px(40 + lx, y, col)

    return compress_tiles(bytes(raw))


def build_warning_graphic(rom: bytes) -> bytes:
    """Redraw WARNIG! (tiles 17..24 inside 0x07FCB8) -> ALERTA! in identical style
    (color 2 dark lettering on color E bright amber/yellow bar, 5px tall rows 2..6)."""
    raw = bytearray(decompress_tiles(rom, 0x07FCB8, 28)[0])

    # Crisp 5px-tall bold arcade uppercase bitmaps matching original WARNIG! style
    letters_5px = {
        'A': [
            ".####.",
            "##..##",
            "######",
            "##..##",
            "##..##",
        ],
        'L': [
            "##....",
            "##....",
            "##....",
            "##....",
            "######",
        ],
        'E': [
            "######",
            "##....",
            "#####.",
            "##....",
            "######",
        ],
        'R': [
            "#####.",
            "##..##",
            "#####.",
            "##.##.",
            "##..##",
        ],
        'T': [
            "######",
            "..##..",
            "..##..",
            "..##..",
            "..##..",
        ],
        '!': [
            ".##.",
            ".##.",
            ".##.",
            "....",
            ".##.",
        ],
    }

    def set_px(x, y, col):
        t = 16 + (x // 8)
        lx = x % 8
        idx = t * 32 + y * 4 + (lx // 2)
        b = raw[idx]
        if lx % 2 == 0:
            raw[idx] = ((col & 0xF) << 4) | (b & 0xF)
        else:
            raw[idx] = (b & 0xF0) | (col & 0xF)

    # Clear text interior (x=17..71, rows 2..6) to color 0xE (amber background)
    # Keep left solid square at x=8..15 (tile 17) and borders rows 0, 1, 7 untouched!
    for y in range(2, 7):
        for x in range(17, 71):
            set_px(x, y, 0xE)

    # Draw "ALERTA!" centered inside x=17..70 (54 px wide)
    word = "ALERTA!"
    total_w = sum(len(letters_5px[c][0]) + 2 for c in word) - 2
    pen_x = 17 + (54 - total_w) // 2
    for ch in word:
        bmp = letters_5px[ch]
        w = len(bmp[0])
        for dy in range(5):
            for dx in range(w):
                if bmp[dy][dx] == '#':
                    set_px(pen_x + dx, 2 + dy, 0x2)
        pen_x += w + 2

    return compress_tiles(bytes(raw))


# =============================================================================
# 2. Continue & Game Over (Raw 4bpp tiles + Raw 32x32 tilemaps)
# =============================================================================
def build_continue_gameover(rom: bytes, tsv: dict) -> tuple[bytes, bytes, bytes]:
    """Build expanded raw 4bpp tileset + raw 32x32 Continue map + raw 32x32 Game Over map.
    Preserves original tiles 0x00..0x03 (blank, button frame) and 0x3E..0x47 (digits 0..9)!"""
    orig_tiles = bytearray(rom[0x06C8C6 : 0x06C8C6 + 0x48 * 32])

    # Replace tiles 0x04..0x06 (YES) with "SIM" and tiles 0x07..0x09 (NO) with "NÃO"
    # Original YES/NO button interior uses color 15 (white text) on color 2 (dark interior)?
    # Let's sample exact background color of tile 0x04 (YES) from orig_tiles:
    # Actually let's check corners of tile 0x04:
    bg_col = orig_tiles[0x04 * 32] >> 4
    # Render "SIM" (3 tiles = 24px) and "NÃO" (3 tiles = 24px) centered inside the 24x8 button interior!
    sim_tiles = render_vwf_strip("SIM", 3, style='flat', align='center', bg=bg_col, fg=15)
    nao_tiles = render_vwf_strip("NÃO", 3, style='flat', align='center', bg=bg_col, fg=15)
    orig_tiles[0x04 * 32 : 0x07 * 32] = sim_tiles
    orig_tiles[0x07 * 32 : 0x0A * 32] = nao_tiles

    # Append new tiles starting at tile index 0x48:
    extra = bytearray()
    next_tid = 0x48

    # 1) "CONTINUAR" 16x16 stencil banner (20 tiles wide x 2 rows = 40 tiles)
    cont_banner, cont_cnt = render_stencil_16x16(tsv['CONT_01']['translation_ptbr'], 20, align='center')
    cont_base = next_tid
    extra.extend(cont_banner)
    next_tid += cont_cnt

    # 2) "FIM DE JOGO" 16x16 stencil banner (22 tiles wide x 2 rows = 44 tiles)
    go_banner, go_cnt = render_stencil_16x16(tsv['GAMEOVER_01']['translation_ptbr'], 22, align='center')
    go_base = next_tid
    extra.extend(go_banner)
    next_tid += go_cnt

    # 3) "CRÉDITOS" (8 tiles wide x 1 row = 8 tiles, metallic/white matching original CREDIT)
    cred_lbl = render_vwf_strip(tsv['CONT_04']['translation_ptbr'], 8, style='flat', align='center', bg=0, fg=15)
    cred_base = next_tid
    extra.extend(cred_lbl)
    next_tid += 8

    all_tiles = bytes(orig_tiles + extra)
    assert next_tid <= 0x100

    # Rebuild Continue 32x32 raw tilemap (start from original so buttons, borders, digits stay exact!)
    cont_map = bytearray(rom[0x06C0C6 : 0x06C0C6 + 32 * 32 * 2])

    def set_word(m: bytearray, x: int, y: int, val: int):
        off = (y * 32 + x) * 2
        m[off:off + 2] = struct.pack('>H', val & 0xFFFF)

    # Clear old CONTINUE at y=8..9, x=0..31 and place CONTINUAR at x=6..25
    for y in (8, 9):
        for x in range(32):
            set_word(cont_map, x, y, 0x0000)
    for ty in range(2):
        for tx in range(20):
            set_word(cont_map, 6 + tx, 8 + ty, cont_base + ty * 20 + tx)

    # Ensure NO button uses all 3 tiles 0x2007, 0x2008, 0x2009 at y=15, x=19..21
    set_word(cont_map, 19, 15, 0x2007)
    set_word(cont_map, 20, 15, 0x2008)
    set_word(cont_map, 21, 15, 0x2009)

    # Clear old CREDIT at y=21, x=10..22 and place CRÉDITOS at x=12..19
    for x in range(10, 22):
        set_word(cont_map, x, 21, 0x0000)
    for tx in range(8):
        set_word(cont_map, 12 + tx, 21, cred_base + tx)

    # Rebuild Game Over 32x32 raw tilemap
    go_map = bytearray(32 * 32 * 2)
    for ty in range(2):
        for tx in range(22):
            set_word(go_map, 5 + tx, 14 + ty, go_base + ty * 22 + tx)

    return all_tiles, bytes(cont_map), bytes(go_map)


# =============================================================================
# 3. Title Screen VWF Tiles (VRAM 0x500+)
# =============================================================================
def build_title_vwf(tsv: dict) -> tuple[bytes, dict[str, int]]:
    """Render Title Screen VWF tiles (flat fg=15 matching Title Font2) at VRAM 0x500+."""
    buf = bytearray()
    meta = {}

    def add(key, text, ntiles, align='center'):
        off = len(buf) // 32
        buf.extend(render_vwf_strip(text, ntiles, style='flat', align=align, bg=0, fg=15))
        meta[f'{key}_off'] = off
        meta[f'{key}_len'] = ntiles

    add('title_push', tsv['TITLE_01']['translation_ptbr'], 12, 'center')
    add('title_start', tsv['TITLE_02']['translation_ptbr'], 5, 'left')
    add('title_opt', tsv['TITLE_03']['translation_ptbr'], 6, 'left')
    add('title_cred', tsv['TITLE_04']['translation_ptbr'], 16, 'center')
    meta['title_tiles_cnt'] = len(buf) // 32
    assert meta['title_tiles_cnt'] <= 64, f"Title VRAM overflow (>64 tiles before HScroll 0x540): {meta['title_tiles_cnt']}"
    return bytes(buf), meta


# =============================================================================
# 3b. Copyright Boot Screen (VRAM 0x390..0x3FF, max 112 tiles, flat fg=15)
# =============================================================================
def build_copyright_screen(tsv: dict) -> tuple[bytes, bytes]:
    """Build flat VWF 4bpp tiles (VRAM 0x390+) and $026BA8 record stream for the 8-line
    copyright/license screen. Shares the 'Acclaim Entertainment, Inc.' strip between
    COPY_02 and COPY_08 so total tiles stay safely <= 112 (0x0390..0x03FF)."""
    vram_base = 0x0390
    tile_buf = bytearray()

    def alloc_strip(text: str, align: str = 'center') -> tuple[int, int]:
        ntiles = max(1, (measure_text(text) + 7) // 8)
        off = len(tile_buf) // 32
        tile_buf.extend(render_vwf_strip(text, ntiles, style='flat', align=align, bg=0, fg=15))
        return off, ntiles

    # Pre-allocate shared 'Acclaim Entertainment, Inc.' strip (align='left' so COPY_02 joins seamlessly)
    acclaim_text = tsv['COPY_08']['translation_ptbr']
    acclaim_off, acclaim_cnt = alloc_strip(acclaim_text, align='left')

    records = bytearray()

    def emit_line(y: int, tile_offsets: list[int]):
        cnt = len(tile_offsets)
        x = max(0, (32 - cnt) // 2)
        records.extend(struct.pack('>HHH', x, y, cnt))
        for t_off in tile_offsets:
            # $026BDE executes: addq.w #2, d0; ori.w #$8000, d0 -> produces 0xE390 + t_off (Pal 3, Pri 1)
            records.extend(struct.pack('>H', (0x6000 + vram_base + t_off - 2) & 0xFFFF))

    for idx in range(1, 9):
        y = 7 + idx  # original rows y = 8..15
        text = tsv[f'COPY_{idx:02d}']['translation_ptbr']
        if idx == 8:
            emit_line(y, [acclaim_off + i for i in range(acclaim_cnt)])
        elif idx == 2 and text.endswith(acclaim_text):
            prefix = text[: -len(acclaim_text)]
            pref_off, pref_cnt = alloc_strip(prefix, align='right')
            emit_line(
                y,
                [pref_off + i for i in range(pref_cnt)]
                + [acclaim_off + i for i in range(acclaim_cnt)],
            )
        else:
            off, cnt = alloc_strip(text, align='center')
            emit_line(y, [off + i for i in range(cnt)])

    records.extend(struct.pack('>H', 0xFFFF))
    total_tiles = len(tile_buf) // 32
    assert total_tiles <= 112, f"Copyright screen exceeded 112-tile budget (0x390..0x3FF): {total_tiles}"
    return bytes(tile_buf), bytes(records)


# =============================================================================
# 3c. Stage Start Overlay ("FASE X INÍCIO / BOA SORTE !", VRAM 0x300+, Palette 2 green)
# =============================================================================
def build_stage_start(rom: bytes, tsv: dict) -> tuple[bytes, bytes]:
    """Build expanded raw 4bpp green stencil tileset (DMA to VRAM 0x300) and
    raw 40x32 word tilemap for Stage Start ('FASE X INÍCIO' / 'BOA SORTE !').
    Preserves original tiles 0x00..0x89 so all 7 stage digits (0x0196DA) remain exact."""
    orig_tiles = bytearray(rom[0x08C8C0 : 0x08C8C0 + 0x8A * 32])
    green_colors = (15, 14, 12, 11)  # Palette 2: F=white hi, E=bright green, C=mid green, B=dark green

    extra = bytearray()
    next_tid = 0x8A

    fase_tiles, fase_cnt = render_stencil_16x16(
        tsv['STGSTART_01']['translation_ptbr'], 8, align='right', colors=green_colors
    )
    fase_base = next_tid
    extra.extend(fase_tiles)
    next_tid += fase_cnt

    inicio_tiles, inicio_cnt = render_stencil_16x16(
        tsv['STGSTART_02']['translation_ptbr'], 12, align='left', colors=green_colors
    )
    inicio_base = next_tid
    extra.extend(inicio_tiles)
    next_tid += inicio_cnt

    luck_tiles, luck_cnt = render_stencil_16x16(
        tsv['STGSTART_03']['translation_ptbr'], 20, align='center', colors=green_colors
    )
    luck_base = next_tid
    extra.extend(luck_tiles)
    next_tid += luck_cnt

    all_tiles = bytes(orig_tiles + extra)
    assert next_tid <= 0x200, f"Stage Start tiles overflow: {next_tid}"

    # Build raw 40x32 word tilemap (2560 bytes), initialized to blank tile 0x0300
    # ($C850 adds base_add=0xC000 -> Palette 2 + Priority 1)
    words = [0x0300] * (40 * 32)

    def place_banner(x0: int, y0: int, base_tid: int, width_tiles: int):
        for ty in range(2):
            for tx in range(width_tiles):
                words[(y0 + ty) * 40 + (x0 + tx)] = 0x0300 + base_tid + ty * width_tiles + tx

    # Row 8..9: FASE (x=9..16), space (x=17), stage digit (x=18..19 via $FF1864), space (x=20), INÍCIO (x=21..32)
    place_banner(9, 8, fase_base, 8)
    place_banner(21, 8, inicio_base, 12)
    # Row 12..13: BOA SORTE ! (x=10..29, centered on 40-col screen)
    place_banner(10, 12, luck_base, 20)

    tilemap_bytes = b''.join(struct.pack('>H', w) for w in words)
    return all_tiles, tilemap_bytes


# =============================================================================
# 4. Options Menu VWF Tiles & In-Place Escaped Strings (VRAM 0x200+)
# =============================================================================
def build_options_vwf(tsv: dict) -> tuple[bytes, dict[str, tuple[int, int]]]:
    """Build VWF metallic tiles for all Options labels, difficulties, and control actions.
    Returns (raw_4bpp_tiles, {key: (vram_tile_id, tile_count)})."""
    buf = bytearray()
    entries = {}
    base_vram = 0x0200

    def add(key: str, text: str, ntiles: int, align: str = 'left'):
        tid = base_vram + (len(buf) // 32)
        buf.extend(render_vwf_strip(text, ntiles, style='metallic', align=align, bg=0, fg=15))
        entries[key] = (tid, ntiles)

    # Main labels
    add('OPTIONS', tsv['OPT_01']['translation_ptbr'], 7, 'center')
    add('DIFFICULTY', tsv['OPT_02']['translation_ptbr'], 12, 'left')
    add('SHIPS', tsv['OPT_03']['translation_ptbr'], 12, 'left')
    add('SOUND_TEST', tsv['OPT_04']['translation_ptbr'], 12, 'left')
    add('CONTROL', tsv['OPT_05']['translation_ptbr'], 12, 'left')
    add('CONTINUES', tsv['OPT_06']['translation_ptbr'], 12, 'left')
    add('EXIT', tsv['OPT_07']['translation_ptbr'], 6, 'left')
    add('ROUND', tsv['OPT_08']['translation_ptbr'], 12, 'left')

    # Difficulty values (exact 6 tiles each so switching clears cleanly!)
    add('EASY', tsv['OPT_09']['translation_ptbr'], 6, 'left')
    add('NORMAL', tsv['OPT_10']['translation_ptbr'], 6, 'left')
    add('HARD', tsv['OPT_11']['translation_ptbr'], 6, 'left')

    # Control actions (with button prefix A/B/C, exact 13 tiles each!)
    actions = {
        'SUPER BOMB': tsv['OPT_12']['translation_ptbr'],
        'LEFT  SHOT': tsv['OPT_13']['translation_ptbr'],
        'RIGHT SHOT': tsv['OPT_14']['translation_ptbr'],
        'SHOT      ': tsv['OPT_15']['translation_ptbr'],
        'REVERSE   ': tsv['OPT_16']['translation_ptbr'],
    }
    for btn in ('A', 'B', 'C'):
        for en_act, pt_act in actions.items():
            add(f'{btn}  {en_act}', f'{btn}  {pt_act}', 13, 'left')

    return bytes(buf), entries


def make_opt_esc(tid: int, cnt: int, exact_len: int | None = None) -> bytes:
    """Encode 0xF0 <hi> <lo> <cnt> (+ 0xF2 pad bytes + 0xFF if exact_len specified)."""
    b = bytes([0xF0, (tid >> 8) & 0xFF, tid & 0xFF, cnt & 0xFF])
    if exact_len is not None:
        pad_needed = exact_len - len(b) - 1  # -1 for 0xFF terminator
        assert pad_needed >= 0, f"opt_esc too long for exact_len={exact_len}"
        b += bytes([0xF2] * pad_needed) + b'\xFF'
    return b


# =============================================================================
# 5. USA Intro Cutscene (5 Screens, VRAM 0x390+, Metallic VWF + RLE Tilemaps)
# =============================================================================
def build_intro_screens(rom: bytes, tsv: dict) -> list[tuple[bytes, bytes]]:
    """Build 5 (raw_4bpp_tiles, compressed_rle_tilemap) pairs for USA Intro screens 0..4.
    Preserves top/bottom border rows from original intro maps and renders centered PT-BR VWF lines!"""
    screens_lines = [
        [tsv[f'INTRO_01_L{i}']['translation_ptbr'] for i in range(1, 8)],
        [tsv[f'INTRO_02_L{i}']['translation_ptbr'] for i in range(1, 7)],
        [tsv[f'INTRO_03_L{i}']['translation_ptbr'] for i in range(1, 3)],
        [tsv[f'INTRO_04_L{i}']['translation_ptbr'] for i in range(1, 5)],
        [tsv[f'INTRO_05_L{i}']['translation_ptbr'] for i in range(1, 5)],
    ]
    orig_addrs = [0x0A5716, 0x0A57F8, 0x0A58BE, 0x0A5920, 0x0A59BA]
    results = []

    for idx, (orig_off, lines) in enumerate(zip(orig_addrs, screens_lines)):
        # Decode original 32x28 map WITH original extra_base=0x8002 so top/bottom letterbox bars match hardware VRAM!
        orig_words, _, _ = decompress_tilemap(rom, orig_off, 0x8002)
        # Keep rows 0..3 and 20..27 from original (cinema letterbox bars), clear text area rows 4..19!
        words = list(orig_words)
        for y in range(4, 20):
            for x in range(32):
                words[y * 32 + x] = 0xC002  # blank tile 0x002 (0x095284[0]), palette 2, high priority!

        # Render each line as VWF metallic strip (28 tiles wide, centered at x=2..29)
        tile_buf = bytearray()
        vram_base = 0x0390
        # Vertically center lines inside rows 6..18 (2-row spacing for readability)
        n_lines = len(lines)
        start_y = 6 if n_lines >= 6 else (8 if n_lines >= 4 else 11)
        for li, text in enumerate(lines):
            # Only allocate exact tiles needed (trimmed to non-empty span) to stay well under 240 tiles!
            w_tiles = 28
            strip = render_vwf_strip(text, w_tiles, style='metallic', align='center', bg=0, fg=15)
            y = start_y + li * 2
            for tx in range(w_tiles):
                tbytes = strip[tx * 32 : (tx + 1) * 32]
                if any(tbytes):
                    tid = vram_base + (len(tile_buf) // 32)
                    tile_buf.extend(tbytes)
                    # High priority (0x8000) + palette 2 (0x4000) = 0xC000!
                    words[y * 32 + (2 + tx)] = 0xC000 | tid

        ntiles = len(tile_buf) // 32
        assert ntiles <= 238, f"Intro {idx} exceeded VRAM gap: {ntiles} tiles!"
        if ntiles == 0:
            tile_buf.extend(bytes(32))
        rle_map = compress_tilemap(words, tile_base=0)
        results.append((bytes(tile_buf), rle_map))

    return results


# =============================================================================
# 6. Vehicle Select VWF Tiles & 16-bit Tile Records (VRAM 0x200+)
# =============================================================================
def build_vehicle_select(tsv: dict) -> tuple[bytes, bytes, bytes, bytes]:
    """Build Vehicle Select VWF tiles (VRAM 0x200+) and the 3 record tables:
    STRIKER ($2C18A), ZEP-01 ($2C194), and LABELS ($2C1BC)."""
    buf = bytearray()
    base = 0x0200

    def add_rec(text: str, x: int, y: int, ntiles: int, align: str = 'left') -> bytes:
        tid = base + (len(buf) // 32)
        buf.extend(render_vwf_strip(text, ntiles, style='flat', align=align, bg=0, fg=15))
        rec = bytearray(struct.pack('>HHH', ntiles, x, y))
        for i in range(ntiles):
            rec.extend(struct.pack('>H', tid + i))
        return bytes(rec)

    rec_striker = add_rec(tsv['VEH_01']['translation_ptbr'], 9, 9, 7, 'left') + struct.pack('>H', 0xFF)
    rec_zep = add_rec(tsv['VEH_02']['translation_ptbr'], 9, 22, 6, 'left') + struct.pack('>H', 0xFF)

    labels = bytearray()
    labels.extend(add_rec(tsv['VEH_03']['translation_ptbr'], 17, 5, 13, 'left'))
    labels.extend(add_rec(tsv['VEH_04']['translation_ptbr'], 17, 18, 13, 'left'))
    labels.extend(add_rec(tsv['VEH_05']['translation_ptbr'], 17, 7, 13, 'left'))
    labels.extend(add_rec(tsv['VEH_06']['translation_ptbr'], 17, 20, 13, 'left'))
    labels.extend(add_rec(tsv['VEH_07']['translation_ptbr'], 17, 9, 10, 'left'))
    labels.extend(add_rec(tsv['VEH_07']['translation_ptbr'], 17, 22, 10, 'left'))
    labels.extend(add_rec(tsv['VEH_08']['translation_ptbr'], 11, 13, 18, 'center'))
    labels.extend(struct.pack('>H', 0xFF))

    return bytes(buf), rec_striker, rec_zep, bytes(labels)


# =============================================================================
# 7. Stage Clear / Bonus VWF + 16x16 Stencil Banners (VRAM 0x200+)
# =============================================================================
def build_stage_clear(tsv: dict) -> tuple[bytes, dict]:
    """Build Stage Clear VWF labels (metallic) + 16x16 stencil banners (FASE   VENCIDA! / COMPLETO!).
    VRAM 0x200..0x3FF (512 tiles free)."""
    buf = bytearray()
    base = 0x0200
    data = {}

    def add_vwf(key: str, text: str, ntiles: int, align: str = 'left') -> list[int]:
        tid = base + (len(buf) // 32)
        buf.extend(render_vwf_strip(text, ntiles, style='metallic', align=align, bg=0, fg=15))
        return [tid + i for i in range(ntiles)]

    # 6 Bonus strings (max 19 tiles wide so numbers at x=23 don't collide! Note: x=6 + 17 = 23!)
    # Check original: bonus number is drawn at x = 6 + 17 = 23 ($02B3B8: x=6, addi #$11 -> x=23)!
    # Wait: let's keep bonus labels <= 17 tiles (136px!) — with VWF, "Bônus Sem Super Bomba" is only ~108px = 14 tiles!!
    bonus_keys = ['STGCLR_03', 'STGCLR_04', 'STGCLR_05', 'STGCLR_06', 'STGCLR_07', 'STGCLR_08']
    data['bonuses'] = []
    for k in bonus_keys:
        tids = add_vwf(k, tsv[k]['translation_ptbr'], 17, 'left')
        data['bonuses'].append(tids)

    # YOUR SCORE (original 10 tiles at x=10, y=9, followed by 1 blank word + score digits)
    data['your_score'] = add_vwf('STGCLR_09', tsv['STGCLR_09']['translation_ptbr'], 10, 'left')

    # STAGE + digit + space + TOTAL BONUS (drawn at x=6, y=16!)
    data['stage_lbl'] = add_vwf('STGCLR_10', tsv['STGCLR_10']['translation_ptbr'], 4, 'left')
    data['total_bonus'] = add_vwf('STGCLR_11', tsv['STGCLR_11']['translation_ptbr'], 11, 'left')

    # Big 16x16 stencil banner 1: "FASE     VENCIDA!" (28 tiles wide x 2 rows, drawn at x=6, y=3)
    # Note: original digit is drawn at x=18 ($12), y=3..4 (2x2 tiles = x=18..19)!
    # Since banner starts at x=6, x=18..19 is columns 12..13 inside the 28-tile banner!
    # Put "FASE" in cols 0..10 (right-aligned) and "VENCIDA!" in cols 15..27 (left-aligned)!
    fase_raw, _ = render_stencil_16x16("FASE", 11, align='right')
    venc_raw, _ = render_stencil_16x16("VENCIDA!", 13, align='left')
    banner1_words = [[0] * 28 for _ in range(2)]
    # Place non-empty tiles of FASE
    for ty in range(2):
        for tx in range(11):
            tbytes = fase_raw[(ty * 11 + tx) * 32 : (ty * 11 + tx + 1) * 32]
            if any(tbytes):
                tid = base + (len(buf) // 32)
                buf.extend(tbytes)
                banner1_words[ty][tx] = tid
    # Place non-empty tiles of VENCIDA! at cols 15..27 (leaving cols 11..14 clear for stage digit at x=18..19!)
    for ty in range(2):
        for tx in range(13):
            tbytes = venc_raw[(ty * 13 + tx) * 32 : (ty * 13 + tx + 1) * 32]
            if any(tbytes):
                tid = base + (len(buf) // 32)
                buf.extend(tbytes)
                banner1_words[ty][15 + tx] = tid

    b1 = bytearray(struct.pack('>HH', 2, 28))
    for ty in range(2):
        for tx in range(28):
            b1.extend(struct.pack('>H', banner1_words[ty][tx]))
    data['banner_clear'] = bytes(b1)

    # Big 16x16 stencil banner 2: "COMPLETO!" (24 tiles wide x 2 rows, drawn at x=6, y=3)
    comp_raw, _ = render_stencil_16x16(tsv['STGCLR_02']['translation_ptbr'], 24, align='center')
    b2 = bytearray(struct.pack('>HH', 2, 24))
    for ty in range(2):
        for tx in range(24):
            tbytes = comp_raw[(ty * 24 + tx) * 32 : (ty * 24 + tx + 1) * 32]
            if any(tbytes):
                tid = base + (len(buf) // 32)
                buf.extend(tbytes)
                b2.extend(struct.pack('>H', tid))
            else:
                b2.extend(struct.pack('>H', 0))
    data['banner_complete'] = bytes(b2)

    data['tiles_cnt'] = len(buf) // 32
    assert data['tiles_cnt'] <= 500
    return bytes(buf), data


# =============================================================================
# 8. Best Players High Score Screen (VRAM 0x200+ & RLE Tilemap 0x0535BA)
# =============================================================================
def build_best_players(rom: bytes, tsv: dict) -> tuple[bytes, bytes]:
    """Build Best Players VWF + 16x16 stencil tiles (VRAM 0x200+) and recompressed RLE tilemap."""
    words, _, _ = decompress_tilemap(rom, 0x0535BA)
    words = list(words)
    buf = bytearray()
    base = 0x0200

    # Replace y=2..3, x=4..27 (24 tiles) with "MELHORES JOGADORES" in 16x16 stencil (scale_x=1.5? use 1x2 compact stencil!)
    # "MELHORES JOGADORES" is 18 chars -> at 1px scale_x (or 2x on 24 tiles = 192px):
    # Wait: 18 chars * ~6px = ~108px at 1x, or ~185px at char_scale_x=1 (narrow) — let's use char_scale_x=1, char_scale_y=2 so it fits cleanly in 24 tiles with generous spacing!
    banner_raw, _ = render_stencil_16x16(
        tsv['REC_01']['translation_ptbr'], 24, align='center', char_scale_x=1, char_scale_y=2, stencil_cut=False
    )
    for ty in range(2):
        for tx in range(24):
            tbytes = banner_raw[(ty * 24 + tx) * 32 : (ty * 24 + tx + 1) * 32]
            if any(tbytes):
                tid = base + (len(buf) // 32)
                buf.extend(tbytes)
                words[(2 + ty) * 32 + (4 + tx)] = tid
            else:
                words[(2 + ty) * 32 + (4 + tx)] = 0x0000

    # Replace column headers at y=6: PONTOS (x=9..14), NV (x=19..20), FASE (x=23..27)
    def put_vwf(text: str, x: int, y: int, ntiles: int, align: str = 'left'):
        strip = render_vwf_strip(text, ntiles, style='flat', align=align, bg=0, fg=15)
        for tx in range(ntiles):
            tbytes = strip[tx * 32 : (tx + 1) * 32]
            if any(tbytes):
                tid = base + (len(buf) // 32)
                buf.extend(tbytes)
                words[y * 32 + (x + tx)] = tid
            else:
                words[y * 32 + (x + tx)] = 0x0000

    # Clear y=6 between borders (x=4..28)
    for x in range(4, 29):
        words[6 * 32 + x] = 0x0000
    put_vwf(tsv['REC_02']['translation_ptbr'], 9, 6, 6, 'left')
    put_vwf(tsv['REC_03']['translation_ptbr'], 19, 6, 3, 'left')
    put_vwf(tsv['REC_04']['translation_ptbr'], 23, 6, 5, 'left')

    # Replace 1ST, 2ND, 3RD, 4TH at y=9, 13, 17, 21 (x=4..6)
    for key, y in [('REC_05', 9), ('REC_06', 13), ('REC_07', 17), ('REC_08', 21)]:
        for x in range(4, 7):
            words[y * 32 + x] = 0x0000
        put_vwf(tsv[key]['translation_ptbr'], 4, y, 3, 'center')

    rle_map = compress_tilemap(words, tile_base=0)
    return bytes(buf), rle_map


# =============================================================================
# 9. Ending Credits (8 Screens, VRAM 0x050..0x0EF over unused Kana, RLE Maps)
# =============================================================================
def build_credits_screens(rom: bytes, tsv: dict) -> list[tuple[bytes, bytes]]:
    """Build 8 (raw_4bpp_tiles, compressed_rle_tilemap) pairs for Ending Credits 0..7.
    Each screen uploads its VWF tiles into VRAM 0x050..0x0EF (160 free unused-Kana slots!)."""
    # Exact layout matching original 8 screens (y_row, text, palette_word_hi)
    # Note: original credits use palette 2 (0x4000) for roles and palette 3 (0x6000) for names!
    # Wait: let's check original palette flags: role lines = 0x4000 (or 0x6000), name lines = 0x6000 (or 0x4000)!
    # In our earlier hex dump: 0x40 = palette 2 (blue/gold/white), 0x60 = palette 3 (yellow/white)!
    # Specifically, original had 0x4000 for blank & role titles and 0x6000 for staff names!
    ROLE = 0x4000
    NAME = 0x6000

    screens_spec = [
        # Cred 0
        [
            (6, tsv['CRED_01']['translation_ptbr'], ROLE),
            (9, "N. Yamaguchi", NAME),
            (16, tsv['CRED_02']['translation_ptbr'], ROLE),
            (19, "Y. Satake", NAME),
            (25, tsv['CRED_03']['translation_ptbr'], ROLE),
        ],
        # Cred 1
        [
            (0, "A. Tomonaga", NAME),
            (7, tsv['CRED_04']['translation_ptbr'], ROLE),
            (10, "J. Kuriyama", NAME),
            (17, tsv['CRED_05']['translation_ptbr'], ROLE),
            (20, "K. Asai", NAME),
            (26, tsv['CRED_06']['translation_ptbr'], ROLE),
        ],
        # Cred 2
        [
            (0, "CUBE Co., Ltd.", NAME),
            (6, tsv['CRED_07']['translation_ptbr'], ROLE),
            (9, "I. Mizoguchi", NAME),
            (13, "Y. Kubotera", NAME),
            (15, "N. Iwadare", NAME),
            (21, tsv['CRED_08']['translation_ptbr'], ROLE),
            (24, "M. Hikichi", NAME),
        ],
        # Cred 3
        [
            (2, tsv['CRED_09']['translation_ptbr'], ROLE),
            (5, "Dougen Sibuya", NAME),
            (10, tsv['CRED_10']['translation_ptbr'], ROLE),
            (13, "A. Tomonaga", NAME),
            (18, tsv['CRED_11']['translation_ptbr'], ROLE),
            (21, "Y. Hirasawa", NAME),
            (23, "T. Suzuki", NAME),
            (25, "Diretor de Fotografia", ROLE),
            (27, "em Locação", ROLE),
        ],
        # Cred 4
        [
            (1, "K. Endoh", NAME),
            (6, tsv['CRED_13']['translation_ptbr'], ROLE),
            (9, "Kemono I.", NAME),
            (15, tsv['CRED_14']['translation_ptbr'], ROLE),
            (18, "S. Hatsuya", NAME),
            (23, tsv['CRED_15']['translation_ptbr'], ROLE),
            (26, "K. Nishi", NAME),
        ],
        # Cred 5
        [
            (2, tsv['CRED_16']['translation_ptbr'], ROLE),
            (5, "V. Bestie", NAME),
            (10, tsv['CRED_17']['translation_ptbr'], ROLE),
            (13, "S. Riot H.", NAME),
            (18, tsv['CRED_18']['translation_ptbr'], ROLE),
            (21, "M. Yorozuya", NAME),
            (26, tsv['CRED_19']['translation_ptbr'], ROLE),
        ],
        # Cred 6 (includes PT-BR translation credit!)
        [
            (1, "N. Yamaguchi", NAME),
            (5, tsv['CRED_20']['translation_ptbr'], ROLE),
            (8, "K. Suganuma", NAME),
            (10, "N. Nakane", NAME),
            (12, "A. Tomonaga", NAME),
            (17, tsv['CRED_21']['translation_ptbr'], ROLE),
            (20, "Sarah Y.", NAME),
            (24, "Tradução PT-BR", ROLE),
            (26, "TheNobre", NAME),
        ],
    ]

    results = []
    vram_base = 0x0050
    for idx, lines in enumerate(screens_spec):
        words = [0x4000] * (32 * 28)
        tile_buf = bytearray()
        for y, text, attr in lines:
            w_tiles = 28
            strip = render_vwf_strip(text, w_tiles, style='flat', align='center', bg=0, fg=15)
            for tx in range(w_tiles):
                tbytes = strip[tx * 32 : (tx + 1) * 32]
                if any(tbytes):
                    tid = vram_base + (len(tile_buf) // 32)
                    tile_buf.extend(tbytes)
                    words[y * 32 + (2 + tx)] = attr | tid
        ntiles = len(tile_buf) // 32
        assert ntiles <= 160, f"Cred {idx} exceeded 160-tile budget: {ntiles}"
        rle_map = compress_tilemap(words, tile_base=0)
        results.append((bytes(tile_buf), rle_map))

    # Cred 7 (0x0A54E2): Keep the iconic film reel / globe / CUBE STEREO graphic intact!
    # Clear bottom 4 tiny-text rows (y=24..27) cleanly and place PT-BR tagline!
    orig7, _, _ = decompress_tilemap(rom, 0x0A54E2)
    words7 = list(orig7)
    for y in range(24, 28):
        for x in range(32):
            words7[y * 32 + x] = 0x4000
    tile_buf7 = bytearray()
    for y, text, attr in [
        (24, "Tradução PT-BR: TheNobre", NAME),
        (26, "Nos Melhores Cinemas", ROLE),
    ]:
        strip = render_vwf_strip(text, 28, style='flat', align='center', bg=0, fg=15)
        for tx in range(28):
            tbytes = strip[tx * 32 : (tx + 1) * 32]
            if any(tbytes):
                tid = vram_base + (len(tile_buf7) // 32)
                tile_buf7.extend(tbytes)
                words7[y * 32 + (2 + tx)] = attr | tid
    rle7 = compress_tilemap(words7, tile_base=0)
    results.append((bytes(tile_buf7), rle7))

    return results


if __name__ == '__main__':
    rom = open('Steel Empire (USA).md', 'rb').read()
    tsv = load_tsv()
    p = build_pause_graphic(rom)
    w = build_warning_graphic(rom)
    ct, cm, gm = build_continue_gameover(rom, tsv)
    tt, tm = build_title_vwf(tsv)
    ot, oe = build_options_vwf(tsv)
    intros = build_intro_screens(rom, tsv)
    vt, rs, rz, rl = build_vehicle_select(tsv)
    st, sd = build_stage_clear(tsv)
    bt, bm = build_best_players(rom, tsv)
    creds = build_credits_screens(rom, tsv)
    print(f"PAUSA={len(p)}B, ALERTA={len(w)}B, Cont/GO={len(ct)//32}t")
    print(f"Title={tm['title_tiles_cnt']}t, Options={len(ot)//32}t, Veh={len(vt)//32}t, StgClr={sd['tiles_cnt']}t, Best={len(bt)//32}t")
    print("Intros tiles:", [len(t)//32 for t, _ in intros])
    print("Creds tiles:", [len(t)//32 for t, _ in creds])
