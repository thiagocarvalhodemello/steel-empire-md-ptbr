"""
Proportional VWF 8x8 Pixel Font + 16x16 Stencil Banner Generator for Steel Empire PT-BR.
Includes full uppercase, lowercase, digits, punctuation, and all PT-BR diacritics:
  á à â ã é ê í ó ô õ ú ç  /  Á À Â Ã É Ê Í Ó Ô Õ Ú Ç  /  º ª
"""
from PIL import Image

# Custom 1-byte PT-BR encoding for runtime 68000 VWF (Briefings) and Options:
# 0x20..0x7D = standard ASCII (0x7E='~' and 0x7F reserved)
# 0x80..0x9F = PT-BR accented letters & symbols
PTBR_EXTRA_CHARS = (
    "áàâãéêíóôõúç"  # 0x80..0x8B
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"  # 0x8C..0x97
    "ºª–—«»üÜ"      # 0x98..0x9F
)

CHAR_TO_CODE = {chr(c): c for c in range(0x20, 0x7E)}
for idx, ch in enumerate(PTBR_EXTRA_CHARS):
    CHAR_TO_CODE[ch] = 0x80 + idx
CODE_TO_CHAR = {v: k for k, v in CHAR_TO_CODE.items()}


def encode_ptbr(text: str) -> bytes:
    """Encode PT-BR text into custom 1-byte encoding (preserving \\n -> 0x0D)."""
    out = bytearray()
    for ch in text:
        if ch == '\n':
            out.append(0x0D)
        elif ch in CHAR_TO_CODE:
            out.append(CHAR_TO_CODE[ch])
        else:
            raise ValueError(f"Unsupported character {ch!r} (U+{ord(ch):04X}) in {text!r}")
    return bytes(out)


# 8x8 crisp proportional bitmap glyphs (each row is 8-bit MSB-first, pixels left-aligned at bit 7)
# Stored as list of 8 strings of '.' and '#' (width is auto-measured + 1px inter-char spacing).
RAW_GLYPHS = {
    ' ': [
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
    ],
    '!': [
        ".#",
        ".#",
        ".#",
        ".#",
        ".#",
        "..",
        ".#",
        "..",
    ],
    '"': [
        "#.#",
        "#.#",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
    ],
    "'": [
        "#",
        "#",
        ".",
        ".",
        ".",
        ".",
        ".",
        ".",
    ],
    '(': [
        ".#",
        "#.",
        "#.",
        "#.",
        "#.",
        "#.",
        ".#",
        "..",
    ],
    ')': [
        "#.",
        ".#",
        ".#",
        ".#",
        ".#",
        ".#",
        "#.",
        "..",
    ],
    '+': [
        ".....",
        "..#..",
        "..#..",
        "#####",
        "..#..",
        "..#..",
        ".....",
        ".....",
    ],
    ',': [
        "..",
        "..",
        "..",
        "..",
        "..",
        ".#",
        ".#",
        "#.",
    ],
    '-': [
        "....",
        "....",
        "....",
        "####",
        "....",
        "....",
        "....",
        "....",
    ],
    '.': [
        ".",
        ".",
        ".",
        ".",
        ".",
        ".",
        "#",
        ".",
    ],
    '/': [
        "...#",
        "...#",
        "..#.",
        ".#..",
        ".#..",
        "#...",
        "#...",
        "....",
    ],
    ':': [
        ".",
        ".",
        "#",
        ".",
        ".",
        "#",
        ".",
        ".",
    ],
    ';': [
        "..",
        "..",
        ".#",
        "..",
        "..",
        ".#",
        ".#",
        "#.",
    ],
    '?': [
        ".###.",
        "#...#",
        "....#",
        "..##.",
        "..#..",
        ".....",
        "..#..",
        ".....",
    ],
    '0': [
        ".###.",
        "#..##",
        "#.#.#",
        "#.#.#",
        "##..#",
        "#...#",
        ".###.",
        ".....",
    ],
    '1': [
        ".#.",
        "##.",
        ".#.",
        ".#.",
        ".#.",
        ".#.",
        "###",
        "...",
    ],
    '2': [
        ".###.",
        "#...#",
        "....#",
        "..##.",
        ".#...",
        "#....",
        "#####",
        ".....",
    ],
    '3': [
        ".###.",
        "#...#",
        "....#",
        "..##.",
        "....#",
        "#...#",
        ".###.",
        ".....",
    ],
    '4': [
        "...#.",
        "..##.",
        ".#.#.",
        "#..#.",
        "#####",
        "...#.",
        "...#.",
        ".....",
    ],
    '5': [
        "#####",
        "#....",
        "####.",
        "....#",
        "....#",
        "#...#",
        ".###.",
        ".....",
    ],
    '6': [
        ".###.",
        "#....",
        "####.",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    '7': [
        "#####",
        "....#",
        "...#.",
        "..#..",
        ".#...",
        ".#...",
        ".#...",
        ".....",
    ],
    '8': [
        ".###.",
        "#...#",
        "#...#",
        ".###.",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    '9': [
        ".###.",
        "#...#",
        "#...#",
        ".####",
        "....#",
        "...#.",
        ".##..",
        ".....",
    ],
    # Uppercase A-Z (y=1..6 or y=0..6 for clean readability)
    'A': [
        "..#..",
        ".#.#.",
        "#...#",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
    ],
    'B': [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#...#",
        "#...#",
        "####.",
        ".....",
    ],
    'C': [
        ".###.",
        "#...#",
        "#....",
        "#....",
        "#....",
        "#...#",
        ".###.",
        ".....",
    ],
    'D': [
        "####.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "####.",
        ".....",
    ],
    'E': [
        "#####",
        "#....",
        "#....",
        "####.",
        "#....",
        "#....",
        "#####",
        ".....",
    ],
    'F': [
        "#####",
        "#....",
        "#....",
        "####.",
        "#....",
        "#....",
        "#....",
        ".....",
    ],
    'G': [
        ".###.",
        "#...#",
        "#....",
        "#..##",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'H': [
        "#...#",
        "#...#",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        "#...#",
        ".....",
    ],
    'I': [
        "###",
        ".#.",
        ".#.",
        ".#.",
        ".#.",
        ".#.",
        "###",
        "...",
    ],
    'J': [
        "..###",
        "...#.",
        "...#.",
        "...#.",
        "#..#.",
        "#..#.",
        ".##..",
        ".....",
    ],
    'K': [
        "#...#",
        "#..#.",
        "#.#..",
        "##...",
        "#.#..",
        "#..#.",
        "#...#",
        ".....",
    ],
    'L': [
        "#....",
        "#....",
        "#....",
        "#....",
        "#....",
        "#....",
        "#####",
        ".....",
    ],
    'M': [
        "#...#",
        "##.##",
        "#.#.#",
        "#.#.#",
        "#...#",
        "#...#",
        "#...#",
        ".....",
    ],
    'N': [
        "#...#",
        "##..#",
        "#.#.#",
        "#..##",
        "#...#",
        "#...#",
        "#...#",
        ".....",
    ],
    'O': [
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'P': [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#....",
        "#....",
        "#....",
        ".....",
    ],
    'Q': [
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#.#.#",
        "#..#.",
        ".##.#",
        ".....",
    ],
    'R': [
        "####.",
        "#...#",
        "#...#",
        "####.",
        "#.#..",
        "#..#.",
        "#...#",
        ".....",
    ],
    'S': [
        ".####",
        "#....",
        "#....",
        ".###.",
        "....#",
        "....#",
        "####.",
        ".....",
    ],
    'T': [
        "#####",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        ".....",
    ],
    'U': [
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'V': [
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".#.#.",
        ".#.#.",
        "..#..",
        ".....",
    ],
    'W': [
        "#...#",
        "#...#",
        "#...#",
        "#.#.#",
        "#.#.#",
        "##.##",
        "#...#",
        ".....",
    ],
    'X': [
        "#...#",
        "#...#",
        ".#.#.",
        "..#..",
        ".#.#.",
        "#...#",
        "#...#",
        ".....",
    ],
    'Y': [
        "#...#",
        "#...#",
        ".#.#.",
        "..#..",
        "..#..",
        "..#..",
        "..#..",
        ".....",
    ],
    'Z': [
        "#####",
        "....#",
        "...#.",
        "..#..",
        ".#...",
        "#....",
        "#####",
        ".....",
    ],
    # Lowercase a-z (x-height y=2..6, ascenders y=0..6, descenders y=2..7)
    'a': [
        "....",
        "....",
        ".###",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
    ],
    'b': [
        "#...",
        "#...",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "###.",
        "....",
    ],
    'c': [
        "....",
        "....",
        ".###",
        "#...",
        "#...",
        "#...",
        ".###",
        "....",
    ],
    'd': [
        "...#",
        "...#",
        ".###",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
    ],
    'e': [
        "....",
        "....",
        ".##.",
        "#..#",
        "####",
        "#...",
        ".###",
        "....",
    ],
    'f': [
        "..##",
        ".#..",
        "###.",
        ".#..",
        ".#..",
        ".#..",
        ".#..",
        "....",
    ],
    'g': [
        "....",
        "....",
        ".###",
        "#..#",
        "#..#",
        ".###",
        "...#",
        ".##.",
    ],
    'h': [
        "#...",
        "#...",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        "....",
    ],
    'i': [
        "#",
        ".",
        "#",
        "#",
        "#",
        "#",
        "#",
        ".",
    ],
    'j': [
        "..#",
        "...",
        "..#",
        "..#",
        "..#",
        "..#",
        "#.#",
        ".#.",
    ],
    'k': [
        "#...",
        "#...",
        "#..#",
        "#.#.",
        "##..",
        "#.#.",
        "#..#",
        "....",
    ],
    'l': [
        "#",
        "#",
        "#",
        "#",
        "#",
        "#",
        "#",
        ".",
    ],
    'm': [
        ".....",
        ".....",
        "##.#.",
        "#.#.#",
        "#.#.#",
        "#.#.#",
        "#...#",
        ".....",
    ],
    'n': [
        "....",
        "....",
        "###.",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        "....",
    ],
    'o': [
        "....",
        "....",
        ".##.",
        "#..#",
        "#..#",
        "#..#",
        ".##.",
        "....",
    ],
    'p': [
        "....",
        "....",
        "###.",
        "#..#",
        "#..#",
        "###.",
        "#...",
        "#...",
    ],
    'q': [
        "....",
        "....",
        ".###",
        "#..#",
        "#..#",
        ".###",
        "...#",
        "...#",
    ],
    'r': [
        "...",
        "...",
        "#.#",
        "##.",
        "#..",
        "#..",
        "#..",
        "...",
    ],
    's': [
        "....",
        "....",
        ".###",
        "#...",
        ".##.",
        "...#",
        "###.",
        "....",
    ],
    't': [
        ".#.",
        ".#.",
        "###",
        ".#.",
        ".#.",
        ".#.",
        "..#",
        "...",
    ],
    'u': [
        "....",
        "....",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
    ],
    'v': [
        ".....",
        ".....",
        "#...#",
        "#...#",
        ".#.#.",
        ".#.#.",
        "..#..",
        ".....",
    ],
    'w': [
        ".....",
        ".....",
        "#...#",
        "#.#.#",
        "#.#.#",
        "#.#.#",
        ".#.#.",
        ".....",
    ],
    'x': [
        "....",
        "....",
        "#..#",
        ".##.",
        ".##.",
        "#..#",
        "#..#",
        "....",
    ],
    'y': [
        "....",
        "....",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "...#",
        ".##.",
    ],
    'z': [
        "....",
        "....",
        "####",
        "..#.",
        ".#..",
        "#...",
        "####",
        "....",
    ],
    # PT-BR lowercase accented letters & ç
    'á': [
        "..#.",
        ".#..",
        ".###",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
    ],
    'à': [
        ".#..",
        "..#.",
        ".###",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
    ],
    'â': [
        "..#.",
        ".#.#",
        ".###",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
    ],
    'ã': [
        ".#.#",
        "#.#.",
        ".###",
        "...#",
        ".###",
        "#..#",
        ".###",
        "....",
    ],
    'é': [
        "..#.",
        ".#..",
        ".##.",
        "#..#",
        "####",
        "#...",
        ".###",
        "....",
    ],
    'ê': [
        "..#.",
        ".#.#",
        ".##.",
        "#..#",
        "####",
        "#...",
        ".###",
        "....",
    ],
    'í': [
        ".#",
        "#.",
        "..",
        "#.",
        "#.",
        "#.",
        "#.",
        "..",
    ],
    'ó': [
        "..#.",
        ".#..",
        ".##.",
        "#..#",
        "#..#",
        "#..#",
        ".##.",
        "....",
    ],
    'ô': [
        "..#.",
        ".#.#",
        ".##.",
        "#..#",
        "#..#",
        "#..#",
        ".##.",
        "....",
    ],
    'õ': [
        ".#.#",
        "#.#.",
        ".##.",
        "#..#",
        "#..#",
        "#..#",
        ".##.",
        "....",
    ],
    'ú': [
        "..#.",
        ".#..",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
    ],
    'ç': [
        "....",
        "....",
        ".###",
        "#...",
        "#...",
        "#...",
        ".###",
        "..#.",
    ],
    # PT-BR uppercase accented letters & Ç
    'Á': [
        "...#.",
        "..#..",
        ".#.#.",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
    ],
    'À': [
        ".#...",
        "..#..",
        ".#.#.",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
    ],
    'Â': [
        "..#..",
        ".#.#.",
        ".#.#.",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
    ],
    'Ã': [
        ".#.#.",
        "#.#..",
        ".#.#.",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
    ],
    'É': [
        "...#.",
        "..#..",
        "#####",
        "#....",
        "####.",
        "#....",
        "#####",
        ".....",
    ],
    'Ê': [
        "..#..",
        ".#.#.",
        "#####",
        "#....",
        "####.",
        "#....",
        "#####",
        ".....",
    ],
    'Í': [
        "..#",
        ".#.",
        "###",
        ".#.",
        ".#.",
        ".#.",
        "###",
        "...",
    ],
    'Ó': [
        "...#.",
        "..#..",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'Ô': [
        "..#..",
        ".#.#.",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'Õ': [
        ".#.#.",
        "#.#..",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'Ú': [
        "...#.",
        "..#..",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    'Ç': [
        ".###.",
        "#...#",
        "#....",
        "#....",
        "#....",
        "#...#",
        ".###.",
        "..#..",
    ],
    'º': [
        ".#.",
        "#.#",
        ".#.",
        "###",
        "...",
        "...",
        "...",
        "...",
    ],
    'ª': [
        ".##",
        "#.#",
        ".##",
        "###",
        "...",
        "...",
        "...",
        "...",
    ],
    '–': [
        ".....",
        ".....",
        ".....",
        "#####",
        ".....",
        ".....",
        ".....",
        ".....",
    ],
    '—': [
        "......",
        "......",
        "......",
        "######",
        "......",
        "......",
        "......",
        "......",
    ],
    '«': [
        ".....",
        ".#..#",
        "#..#.",
        ".#..#",
        ".....",
        ".....",
        ".....",
        ".....",
    ],
    '»': [
        ".....",
        "#..#.",
        ".#..#",
        "#..#.",
        ".....",
        ".....",
        ".....",
        ".....",
    ],
    'ü': [
        "....",
        "#..#",
        "....",
        "#..#",
        "#..#",
        "#..#",
        ".###",
        "....",
    ],
    'Ü': [
        "#...#",
        ".....",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
    ],
    '©': [
        ".#####.",
        "#.....#",
        "#..##.#",
        "#.#...#",
        "#..##.#",
        "#.....#",
        ".#####.",
        ".......",
    ],
}


def get_glyph_1bpp(ch: str) -> tuple[list[int], int]:
    """Return (8-byte 1bpp bitmap MSB-aligned, advance_width_in_px)."""
    if ch not in RAW_GLYPHS:
        raise KeyError(f"Missing glyph for {ch!r}")
    rows = RAW_GLYPHS[ch]
    assert len(rows) == 8
    w = len(rows[0])
    adv = w if ch == ' ' else (w + 1)
    bits = []
    for r in rows:
        b = 0
        for x, c in enumerate(r):
            if c == '#':
                b |= (0x80 >> x)
        bits.append(b)
    return bits, adv


def measure_text(text: str) -> int:
    """Return total pixel width of a VWF string."""
    total = 0
    for ch in text:
        _, adv = get_glyph_1bpp(ch)
        total += adv
    return max(0, total - 1) if text and text[-1] != ' ' else total


def build_runtime_vwf_tables() -> tuple[bytes, bytes]:
    """Build (1bpp_glyphs_table, widths_table) for codes 0x00..0x9F (160 entries).
    glyph_table: 160 * 8 = 1280 bytes.
    width_table: 160 bytes (advance width in pixels, 1..8)."""
    glyphs = bytearray(160 * 8)
    widths = bytearray(160)
    for code in range(160):
        ch = CODE_TO_CHAR.get(code)
        if ch and ch in RAW_GLYPHS:
            bits, adv = get_glyph_1bpp(ch)
            glyphs[code * 8 : (code + 1) * 8] = bytes(bits)
            widths[code] = adv
        else:
            widths[code] = 3
    return bytes(glyphs), bytes(widths)


def render_vwf_strip(
    text: str,
    width_tiles: int,
    style: str = 'flat',
    align: str = 'left',
    bg: int = 0,
    fg: int = 15,
) -> bytes:
    """Render a single-line VWF PT-BR string into `width_tiles` 4bpp Mega Drive tiles (32 bytes each).
    Styles:
      - 'flat': solid fg color (default 15) on bg (0)
      - 'metallic': Steel Empire shaded metallic font (rows 0-1: 15, rows 2-4: 7, rows 5-7: 6)
      - 'bright_metallic': rows 0-2: 15, rows 3-5: 7, rows 6-7: 6
      - 'outline': fg=15 with 1px drop shadow color 6 (or 1)
    """
    px_w = width_tiles * 8
    buf = [[bg] * px_w for _ in range(8)]
    tw = measure_text(text)
    if align == 'center':
        pen_x = max(0, (px_w - tw) // 2)
    elif align == 'right':
        pen_x = max(0, px_w - tw)
    else:
        pen_x = 0

    for ch in text:
        bits, adv = get_glyph_1bpp(ch)
        for y in range(8):
            row = bits[y]
            for gx in range(8):
                if row & (0x80 >> gx):
                    xx = pen_x + gx
                    if 0 <= xx < px_w:
                        if style == 'metallic':
                            col = 15 if y <= 2 else (7 if y <= 4 else 6)
                        elif style == 'bright_metallic':
                            col = 15 if y <= 3 else (7 if y <= 5 else 6)
                        else:
                            col = fg
                        buf[y][xx] = col
        pen_x += adv

    # Pack into Mega Drive 4bpp tiles (32 bytes per 8x8 tile)
    out = bytearray(width_tiles * 32)
    for t in range(width_tiles):
        for y in range(8):
            for x in range(0, 8, 2):
                p0 = buf[y][t * 8 + x] & 0xF
                p1 = buf[y][t * 8 + x + 1] & 0xF
                out[t * 32 + y * 4 + (x // 2)] = (p0 << 4) | p1
    return bytes(out)


def render_stencil_16x16(
    text: str,
    width_tiles: int,
    align: str = 'center',
    char_scale_x: int = 2,
    char_scale_y: int = 2,
    stencil_cut: bool = True,
    colors: tuple[int, int, int, int] = (15, 14, 11, 12),
) -> tuple[bytes, int]:
    """Render bold 16px-tall metallic stencil banner matching 0x0991EC / 0x06C8C6 / 0x08C8C0 style!
    Colors: (top_hi, upper_mid, lower_mid, bottom) on bg 0.
    Returns (raw_4bpp_tiles_row_major_2_rows_x_width_tiles, total_tiles)."""
    px_w = width_tiles * 8
    px_h = 16
    buf = [[0] * px_w for _ in range(px_h)]

    # Measure total width
    glyphs = []
    tot_w = 0
    for ch in text:
        bits, adv = get_glyph_1bpp(ch)
        w = len(RAW_GLYPHS[ch][0])
        gw = w * char_scale_x
        gap = 2 if ch != ' ' else 0
        glyphs.append((ch, bits, w, gw, gap))
        tot_w += gw + gap
    if glyphs and glyphs[-1][0] != ' ':
        tot_w -= 2

    if align == 'center':
        pen_x = max(0, (px_w - tot_w) // 2)
    elif align == 'right':
        pen_x = max(0, px_w - tot_w)
    else:
        pen_x = 0

    for ch, bits, w, gw, gap in glyphs:
        if ch != ' ':
            # Build 2x scaled bitmap
            for sy in range(8):
                row = bits[sy]
                for sx in range(w):
                    if row & (0x80 >> sx):
                        for dy in range(char_scale_y):
                            yy = sy * char_scale_y + dy
                            if yy >= px_h:
                                continue
                            # Metallic vertical gradient matching Steel Empire stencil
                            if yy <= 3:
                                col = colors[0]
                            elif yy <= 6:
                                col = colors[1]
                            elif yy <= 10:
                                col = colors[2]
                            else:
                                col = colors[3]
                            for dx in range(char_scale_x):
                                xx = pen_x + sx * char_scale_x + dx
                                if 0 <= xx < px_w:
                                    buf[yy][xx] = col
            # Add classic stencil vertical gap cut in middle of wide letters for authentic look
            if stencil_cut and w >= 4 and ch.isalpha():
                mid_x = pen_x + (gw // 2)
                for yy in range(2, 13):
                    if 0 <= mid_x < px_w:
                        # Only cut top/bottom bars lightly (keep horizontal strokes intact)
                        if yy in (2, 3, 11, 12):
                            buf[yy][mid_x] = 0
        pen_x += gw + gap

    # Pack into 2 rows x width_tiles tiles
    out = bytearray(2 * width_tiles * 32)
    for ty in range(2):
        for tx in range(width_tiles):
            t_idx = ty * width_tiles + tx
            for y in range(8):
                for x in range(0, 8, 2):
                    p0 = buf[ty * 8 + y][tx * 8 + x] & 0xF
                    p1 = buf[ty * 8 + y][tx * 8 + x + 1] & 0xF
                    out[t_idx * 32 + y * 4 + (x // 2)] = (p0 << 4) | p1
    return bytes(out), 2 * width_tiles


if __name__ == '__main__':
    # Self-test: render a sample sheet showing all PT-BR characters & accents!
    sample_lines = [
        "Traduções: TheNobre",
        "Aperte Start  Iniciar  Opções",
        "á à â ã é ê í ó ô õ ú ç",
        "Á À Â Ã É Ê Í Ó Ô Õ Ú Ç 1º 2ª",
        "O Império Motorhead nunca falhou!",
        "Bônus Sem Super Bomba — Dificuldade: Difícil",
    ]
    PAL = [(i * 17, i * 17, i * 17) for i in range(16)]
    PAL[0] = (16, 16, 48)
    w_tiles = 32
    img = Image.new('RGB', (w_tiles * 8, len(sample_lines) * 12 + 40), PAL[0])
    px = img.load()
    for li, line in enumerate(sample_lines):
        style = 'metallic' if li in (1, 5) else 'flat'
        raw = render_vwf_strip(line, w_tiles, style=style, align='center')
        for t in range(w_tiles):
            tile = raw[t * 32 : (t + 1) * 32]
            for y in range(8):
                for x in range(8):
                    b = tile[y * 4 + x // 2]
                    c = (b >> 4) if (x % 2 == 0) else (b & 0xF)
                    px[t * 8 + x, li * 12 + 2 + y] = PAL[c]
    # Also test 16x16 stencil banner
    st_raw, _ = render_stencil_16x16("FIM DE JOGO", 24, align='center')
    y0 = len(sample_lines) * 12 + 8
    for ty in range(2):
        for tx in range(24):
            tile = st_raw[(ty * 24 + tx) * 32 : (ty * 24 + tx + 1) * 32]
            for y in range(8):
                for x in range(8):
                    b = tile[y * 4 + x // 2]
                    c = (b >> 4) if (x % 2 == 0) else (b & 0xF)
                    px[32 + tx * 8 + x, y0 + ty * 8 + y] = PAL[c]
    img.resize((img.width * 2, img.height * 2), Image.NEAREST).save('work/test_vwf_font.png')
    g, w = build_runtime_vwf_tables()
    print(f"VWF font OK! Runtime tables: glyphs={len(g)}B, widths={len(w)}B. Saved work/test_vwf_font.png")
