"""
Clean, self-verifying Motorola 68000 machine code emitter for Steel Empire PT-BR hooks
and Runtime 68000 VWF Briefing Engine. Every emitted routine is verified via Capstone.
"""
import struct
from capstone import Cs, CS_ARCH_M68K, CS_MODE_M68K_000


class Asm68k:
    """Minimal structured 68000 assembler with label resolution & Capstone verification."""

    def __init__(self, base_addr: int):
        self.base = base_addr
        self.buf = bytearray()
        self.labels: dict[str, int] = {}
        self.fixups: list[tuple[int, str, str]] = []  # (offset_in_buf, label, kind)

    @property
    def pc(self) -> int:
        return self.base + len(self.buf)

    def label(self, name: str):
        assert name not in self.labels, f"Duplicate label {name}"
        self.labels[name] = self.pc

    def w(self, *words: int):
        for x in words:
            self.buf.extend(struct.pack('>H', x & 0xFFFF))

    def l(self, *longs: int):
        for x in longs:
            self.buf.extend(struct.pack('>I', x & 0xFFFFFFFF))

    def raw(self, data: bytes):
        self.buf.extend(data)

    # --- Basic 68k instructions ---
    def rts(self):
        self.w(0x4E75)

    def nop(self):
        self.w(0x4E71)

    def jsr_abs(self, addr: int):
        self.w(0x4EB9)
        self.l(addr)

    def jsr_lbl(self, name: str):
        self.w(0x4EB9)
        self.fixups.append((len(self.buf), name, 'abs32'))
        self.l(0)

    def jmp_abs(self, addr: int):
        self.w(0x4EF9)
        self.l(addr)

    def jmp_lbl(self, name: str):
        self.w(0x4EF9)
        self.fixups.append((len(self.buf), name, 'abs32'))
        self.l(0)

    def bsr_w(self, name: str):
        self.w(0x6100)
        self.fixups.append((len(self.buf), name, 'rel16'))
        self.w(0)

    def bra_w(self, name: str):
        self.w(0x6000)
        self.fixups.append((len(self.buf), name, 'rel16'))
        self.w(0)

    def bcc_w(self, cc: str, name: str):
        cc_map = {
            'hi': 0x6200, 'ls': 0x6300, 'cc': 0x6400, 'cs': 0x6500,
            'ne': 0x6600, 'eq': 0x6700, 'vc': 0x6800, 'vs': 0x6900,
            'pl': 0x6A00, 'mi': 0x6B00, 'ge': 0x6C00, 'lt': 0x6D00,
            'gt': 0x6E00, 'le': 0x6F00,
        }
        self.w(cc_map[cc])
        self.fixups.append((len(self.buf), name, 'rel16'))
        self.w(0)

    def dbra(self, dn: int, name: str):
        self.w(0x51C8 | (dn & 7))
        self.fixups.append((len(self.buf), name, 'rel16'))
        self.w(0)

    # MOVEM.L reglist, -(a7) / (a7)+
    # Note: for -(a7) predecrement mask, bit 15=d0..bit 8=d7, bit 7=a0..bit 0=a7
    # For (a7)+ postincrement mask, bit 0=d0..bit 7=d7, bit 8=a0..bit 15=a7
    @staticmethod
    def _reg_mask_post(regs: list[str]) -> int:
        m = 0
        for r in regs:
            if r.startswith('d'):
                m |= 1 << int(r[1])
            elif r.startswith('a'):
                m |= 1 << (8 + int(r[1]))
        return m

    @staticmethod
    def _reg_mask_pre(regs: list[str]) -> int:
        m = 0
        for r in regs:
            if r.startswith('d'):
                m |= 1 << (15 - int(r[1]))
            elif r.startswith('a'):
                m |= 1 << (7 - int(r[1]))
        return m

    def push_l(self, regs: list[str]):
        self.w(0x48E7, self._reg_mask_pre(regs))

    def pop_l(self, regs: list[str]):
        self.w(0x4CDF, self._reg_mask_post(regs))

    # Common moves & ALU ops
    def moveq(self, imm8: int, dn: int):
        self.w(0x7000 | ((dn & 7) << 9) | (imm8 & 0xFF))

    def move_w_imm_dn(self, imm16: int, dn: int):
        self.w(0x303C | ((dn & 7) << 9), imm16)

    def move_l_imm_dn(self, imm32: int, dn: int):
        self.w(0x203C | ((dn & 7) << 9))
        self.l(imm32)

    def move_l_imm_an(self, imm32: int, an: int):
        self.w(0x207C | ((an & 7) << 9))
        self.l(imm32)

    def lea_abs(self, addr: int, an: int):
        self.w(0x41F9 | ((an & 7) << 9))
        self.l(addr)

    def lea_lbl(self, name: str, an: int):
        self.w(0x41F9 | ((an & 7) << 9))
        self.fixups.append((len(self.buf), name, 'abs32'))
        self.l(0)

    def move_w_imm_abs(self, imm16: int, addr: int):
        self.w(0x33FC, imm16)
        self.l(addr)

    def move_l_imm_abs(self, imm32: int, addr: int):
        self.w(0x23FC)
        self.l(imm32)
        self.l(addr)

    def move_w_dn_abs(self, dn: int, addr: int):
        self.w(0x33C0 | (dn & 7))
        self.l(addr)

    def move_l_dn_abs(self, dn: int, addr: int):
        self.w(0x23C0 | (dn & 7))
        self.l(addr)

    def move_w_abs_dn(self, addr: int, dn: int):
        self.w(0x3039 | ((dn & 7) << 9))
        self.l(addr)

    def move_l_abs_an(self, addr: int, an: int):
        self.w(0x2079 | ((an & 7) << 9))
        self.l(addr)

    def move_l_an_abs(self, an: int, addr: int):
        self.w(0x23C8 | (an & 7))
        self.l(addr)

    def move_b_post_dn(self, an: int, dn: int):
        # move.b (An)+, Dn
        self.w(0x1018 | ((dn & 7) << 9) | (an & 7))

    def move_w_post_dn(self, an: int, dn: int):
        # move.w (An)+, Dn
        self.w(0x3018 | ((dn & 7) << 9) | (an & 7))

    def move_l_post_dn(self, an: int, dn: int):
        # move.l (An)+, Dn
        self.w(0x2018 | ((dn & 7) << 9) | (an & 7))

    def move_l_post_an(self, src_an: int, dst_an: int):
        # movea.l (SrcAn)+, DstAn
        self.w(0x2058 | ((dst_an & 7) << 9) | (src_an & 7))

    def move_l_post_abs(self, an: int, addr: int):
        # move.l (An)+, addr.l
        self.w(0x23D8 | (an & 7))
        self.l(addr)

    def move_w_post_abs(self, an: int, addr: int):
        # move.w (An)+, addr.l
        self.w(0x33D8 | (an & 7))
        self.l(addr)

    def move_l_post_post(self, src_an: int, dst_an: int):
        # move.l (SrcAn)+, (DstAn)+
        self.w(0x20D8 | ((dst_an & 7) << 9) | (src_an & 7))

    def move_w_dn_dn(self, src: int, dst: int):
        self.w(0x3000 | ((dst & 7) << 9) | (src & 7))

    def move_l_dn_dn(self, src: int, dst: int):
        self.w(0x2000 | ((dst & 7) << 9) | (src & 7))

    def clr_w_dn(self, dn: int):
        self.w(0x4240 | (dn & 7))

    def clr_l_dn(self, dn: int):
        self.w(0x4280 | (dn & 7))

    def clr_w_abs(self, addr: int):
        self.w(0x4279)
        self.l(addr)

    def clr_l_post(self, an: int):
        # clr.l (An)+
        self.w(0x4298 | (an & 7))

    def cmpi_w(self, imm16: int, dn: int):
        self.w(0x0C40 | (dn & 7), imm16)

    def cmpi_b(self, imm8: int, dn: int):
        self.w(0x0C00 | (dn & 7), imm8 & 0xFF)

    def andi_w(self, imm16: int, dn: int):
        self.w(0x0240 | (dn & 7), imm16)

    def andi_l(self, imm32: int, dn: int):
        self.w(0x0280 | (dn & 7))
        self.l(imm32)

    def ori_w(self, imm16: int, dn: int):
        self.w(0x0040 | (dn & 7), imm16)

    def ori_l(self, imm32: int, dn: int):
        self.w(0x0080 | (dn & 7))
        self.l(imm32)

    def or_l_dn_ind(self, dn: int, an: int):
        # or.l Dn, (An)
        self.w(0x8190 | ((dn & 7) << 9) | (an & 7))

    def move_l_dn_post(self, dn: int, an: int):
        # move.l Dn, (An)+
        self.w(0x20C0 | ((an & 7) << 9) | (dn & 7))

    def addq_w_dn(self, imm: int, dn: int):
        q = 0 if imm == 8 else imm
        self.w(0x5040 | ((q & 7) << 9) | (dn & 7))

    def addq_l_dn(self, imm: int, dn: int):
        q = 0 if imm == 8 else imm
        self.w(0x5080 | ((q & 7) << 9) | (dn & 7))

    def addq_l_an(self, imm: int, an: int):
        q = 0 if imm == 8 else imm
        self.w(0x5088 | ((q & 7) << 9) | (an & 7))

    def addq_w_abs(self, imm: int, addr: int):
        q = 0 if imm == 8 else imm
        self.w(0x5079 | ((q & 7) << 9))
        self.l(addr)

    def subq_w_dn(self, imm: int, dn: int):
        q = 0 if imm == 8 else imm
        self.w(0x5140 | ((q & 7) << 9) | (dn & 7))

    def addi_w_dn(self, imm16: int, dn: int):
        self.w(0x0640 | (dn & 7), imm16)

    def add_w_dn_dn(self, src: int, dst: int):
        self.w(0xD040 | ((dst & 7) << 9) | (src & 7))

    def add_w_dn_abs(self, dn: int, addr: int):
        # add.w Dn, addr.l
        self.w(0xD179 | ((dn & 7) << 9))
        self.l(addr)

    def adda_w_dn(self, dn: int, an: int):
        self.w(0xD0C0 | ((an & 7) << 9) | (dn & 7))

    def adda_l_dn(self, dn: int, an: int):
        self.w(0xD1C0 | ((an & 7) << 9) | (dn & 7))

    def mulu_w_imm(self, imm16: int, dn: int):
        self.w(0xC0FC | ((dn & 7) << 9), imm16)

    def lsl_w_imm(self, cnt: int, dn: int):
        c = 0 if cnt == 8 else cnt
        self.w(0xE148 | ((c & 7) << 9) | (dn & 7))

    def lsl_l_imm(self, cnt: int, dn: int):
        c = 0 if cnt == 8 else cnt
        self.w(0xE188 | ((c & 7) << 9) | (dn & 7))

    def lsr_w_imm(self, cnt: int, dn: int):
        c = 0 if cnt == 8 else cnt
        self.w(0xE048 | ((c & 7) << 9) | (dn & 7))

    def lsr_l_imm(self, cnt: int, dn: int):
        c = 0 if cnt == 8 else cnt
        self.w(0xE088 | ((c & 7) << 9) | (dn & 7))

    def lsr_w_dn(self, shift_dn: int, target_dn: int):
        # lsr.w Dshift, Dtarget
        self.w(0xE068 | ((shift_dn & 7) << 9) | (target_dn & 7))

    def lsl_w_dn(self, shift_dn: int, target_dn: int):
        # lsl.w Dshift, Dtarget
        self.w(0xE168 | ((shift_dn & 7) << 9) | (target_dn & 7))

    def swap(self, dn: int):
        self.w(0x4840 | (dn & 7))

    def tst_w_dn(self, dn: int):
        self.w(0x4A40 | (dn & 7))

    def btst_imm_dn(self, bit: int, dn: int):
        self.w(0x0800 | (dn & 7), bit & 0x1F)

    def sub_w_dn_dn(self, src: int, dst: int):
        # sub.w src, dst
        self.w(0x9040 | ((dst & 7) << 9) | (src & 7))

    def move_b_idx_dn(self, an: int, idx_dn: int, dst_dn: int):
        # move.b (0, An, idx_dn.w), dst_dn
        self.w(0x1030 | ((dst_dn & 7) << 9) | (an & 7), ((idx_dn & 7) << 12) | 0x0000)

    def finalize(self) -> bytes:
        for off, name, kind in self.fixups:
            assert name in self.labels, f"Undefined label {name}"
            target = self.labels[name]
            if kind == 'abs32':
                self.buf[off:off + 4] = struct.pack('>I', target)
            elif kind == 'rel16':
                disp = target - (self.base + off)
                assert -32768 <= disp <= 32767, f"rel16 overflow for {name}: {disp}"
                self.buf[off:off + 2] = struct.pack('>h', disp)
            else:
                raise ValueError(kind)
        return bytes(self.buf)

    def verify_capstone(self, code_ranges: list[tuple[int, int]] | None = None) -> list[str]:
        """Disassemble assembled code ranges with Capstone to verify 0 decode errors."""
        data = self.finalize()
        md = Cs(CS_ARCH_M68K, CS_MODE_M68K_000)
        lines = []
        if code_ranges is None:
            code_ranges = [(0, len(data))]
        for start, end in code_ranges:
            pos = start
            for insn in md.disasm(data[start:end], self.base + start):
                lines.append(f"{insn.address:06X}: {insn.mnemonic:8s} {insn.op_str}")
                pos = (insn.address - self.base) + insn.size
            assert pos == end, f"Capstone stopped early at 0x{self.base + pos:06X} (expected 0x{self.base + end:06X})!"
        return lines


def emit_all_hooks(
    code_base: int,
    addrs: dict[str, int],
) -> tuple[bytes, dict[str, int]]:
    """Assemble all 68000 hooks + Runtime Briefing VWF Engine at `code_base`.
    `addrs` provides ROM addresses of data tables (glyphs, widths, VWF tile blocks, descriptors).
    Returns (assembled_bytes, label_address_dict)."""
    a = Asm68k(code_base)

    # =========================================================================
    # 1. Helper: vram_copy_cpu
    #    In: a0 = ROM/RAM source (long-aligned), d0.w = VRAM tile index, d7.w = num_tiles (>0)
    #    Copies d7 * 32 bytes safely to VRAM with IRQs off and Z80 halted.
    # =========================================================================
    a.label('vram_copy_cpu')
    a.push_l(['d0', 'd1', 'd2', 'd7', 'a0'])
    a.jsr_abs(0x0014F6)                   # disable IRQs
    a.move_w_imm_abs(0x0100, 0x00A11100)  # halt Z80
    a.move_w_imm_abs(0x8F02, 0x00C00004)  # VDP auto-inc = 2
    # Compute VDP VRAM write command from d0 = tile_idx:
    # byte_addr = (d0 & 0xFFFF) << 5
    # cmd = (((byte_addr & 0x3FFF) | 0x4000) << 16) | (byte_addr >> 14)
    a.andi_l(0x0000FFFF, 0)
    a.lsl_l_imm(5, 0)                     # d0 = byte_addr (0..0xFFE0)
    a.move_l_dn_dn(0, 1)                  # d1 = byte_addr
    a.andi_w(0x3FFF, 0)
    a.ori_w(0x4000, 0)
    a.swap(0)                             # d0 high word = (addr & 0x3FFF) | 0x4000
    a.clr_w_dn(0)
    a.lsr_l_imm(8, 1)
    a.lsr_l_imm(6, 1)                     # d1 = byte_addr >> 14 (0..3)
    a.ori_w(0x0000, 1)
    a.add_w_dn_dn(1, 0)                   # d0 = full 32-bit VDP write cmd
    a.move_l_dn_abs(0, 0x00C00004)
    # Loop count = (num_tiles * 8) - 1 longs
    a.lsl_w_imm(3, 7)
    a.subq_w_dn(1, 7)
    a.label('vram_copy_loop')
    a.move_l_post_abs(0, 0x00C00000)
    a.dbra(7, 'vram_copy_loop')
    a.move_w_imm_abs(0x0000, 0x00A11100)  # resume Z80
    a.jsr_abs(0x0014FC)                   # enable IRQs
    a.pop_l(['d0', 'd1', 'd2', 'd7', 'a0'])
    a.rts()

    # =========================================================================
    # 2. Helper: write_nt_run (write `d7` consecutive tiles starting at `d2.w`
    #    to Plane A at (d0.w = X, d1.w = Y) using game's $02A554 VDP XY calc)
    # =========================================================================
    a.label('write_nt_run')
    a.push_l(['d0', 'd1', 'd2', 'd7'])
    a.jsr_abs(0x0014F6)
    a.move_w_imm_abs(0x0100, 0x00A11100)
    a.jsr_abs(0x02A554)                   # returns VDP cmd in d0.l
    a.move_l_dn_abs(0, 0x00C00004)
    a.subq_w_dn(1, 7)
    a.label('write_nt_run_loop')
    a.move_w_dn_abs(2, 0x00C00000)
    a.addq_w_dn(1, 2)
    a.dbra(7, 'write_nt_run_loop')
    a.move_w_imm_abs(0x0000, 0x00A11100)
    a.jsr_abs(0x0014FC)
    a.pop_l(['d0', 'd1', 'd2', 'd7'])
    a.rts()

    # =========================================================================
    # 3. Options Menu VRAM Load Hook (replaces jsr $2522.l at $02458A)
    # =========================================================================
    a.label('hook_options_vram_load')
    a.jsr_abs(0x002522)
    a.lea_abs(addrs['opt_tiles'], 0)
    a.move_w_imm_dn(0x0200, 0)
    a.move_w_imm_dn(addrs['opt_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.rts()

    # =========================================================================
    # 4. Options Menu Text Draw Hook (replaces 6 bytes at $024A9A)
    #    Supports: 0xF0 <hi> <lo> <cnt> (write cnt consecutive VWF tiles),
    #              0xF2 (no-op pad byte), 0xFF (end), else original ASCII
    # =========================================================================
    a.label('hook_options_draw')
    a.clr_l_dn(4)
    a.move_b_post_dn(6, 4)                # d4 = (a6)+
    a.cmpi_w(0x00F0, 4)
    a.bcc_w('eq', 'opt_esc_strip')
    a.cmpi_w(0x00F2, 4)
    a.bcc_w('eq', 'opt_esc_pad')
    # Fall back to original code at $024AA0 after cmpi.w #$20, d4
    a.cmpi_w(0x0020, 4)
    a.jmp_abs(0x024AA0)

    a.label('opt_esc_pad')
    a.addq_l_dn(1, 5)                     # d5 += 1
    a.bra_w('hook_options_draw')

    a.label('opt_esc_strip')
    # Read hi, lo, cnt -> write cnt consecutive tiles starting at (hi<<8)|lo
    a.clr_l_dn(1)
    a.move_b_post_dn(6, 1)                # d1 = hi
    a.lsl_w_imm(8, 1)
    a.clr_l_dn(4)
    a.move_b_post_dn(6, 4)                # d4 = lo
    a.add_w_dn_dn(4, 1)                   # d1 = 16-bit tile word
    a.clr_l_dn(4)
    a.move_b_post_dn(6, 4)                # d4 = cnt (>0)
    a.subq_w_dn(1, 4)
    a.label('opt_strip_loop')
    a.move_w_dn_abs(1, 0x00C00000)
    a.addq_w_dn(1, 1)
    a.dbra(4, 'opt_strip_loop')
    a.addq_l_dn(4, 5)                     # d5 += 4 bytes consumed
    a.bra_w('hook_options_draw')

    # =========================================================================
    # 5. Title Screen VRAM Load Hook (replaces jsr $2522.l at $026E4C)
    # =========================================================================
    a.label('hook_title_vram_load')
    a.jsr_abs(0x002522)
    a.lea_abs(addrs['title_tiles'], 0)
    a.move_w_imm_dn(0x0500, 0)
    a.move_w_imm_dn(addrs['title_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.rts()

    # =========================================================================
    # 6. Title Screen Persistent Credit ("Traduções: TheNobre")
    #    Replaces $0267A2 (bsr.w $2aa58; rts = 6 bytes, called in BOTH title paths!)
    #    Draws at X=8, Y=26 (below FLYING EDGE rows 21..24, safe from $025B18 clear!)
    # =========================================================================
    a.label('hook_title_credit')
    a.jsr_abs(0x02AA58)                   # draw SEGA emblem (original $0267A2 call)
    a.move_w_imm_dn(8, 0)                 # X = 8 (centered for 16 tiles on 32-col screen)
    a.move_w_imm_dn(26, 1)                # Y = 26 (black bar below FLYING EDGE)
    a.move_w_imm_dn(0xE500 + addrs['title_cred_off'], 2)
    a.move_w_imm_dn(addrs['title_cred_len'], 7)
    a.bsr_w('write_nt_run')
    a.rts()

    # =========================================================================
    # 7. Title Screen "Aperte Start" & Blink Eraser
    #    (START/OPTION sprites are patched directly in-place at $02649E/$0264AA)
    # =========================================================================
    a.label('hook_title_push_start')
    a.move_w_imm_dn(10, 0)                # X = 10
    a.move_w_imm_dn(18, 1)                # Y = 18
    a.move_w_imm_dn(0xE500 + addrs['title_push_off'], 2)
    a.move_w_imm_dn(addrs['title_push_len'], 7)
    a.bsr_w('write_nt_run')
    a.rts()

    a.label('hook_title_erase_push')
    a.push_l(['d0', 'd1', 'd2', 'd7'])
    a.jsr_abs(0x0014F6)
    a.move_w_imm_abs(0x0100, 0x00A11100)
    a.move_w_imm_dn(10, 0)
    a.move_w_imm_dn(18, 1)
    a.jsr_abs(0x02A554)
    a.move_l_dn_abs(0, 0x00C00004)
    a.move_w_imm_dn(addrs['title_push_len'] - 1, 7)
    a.move_w_imm_dn(0xE0F1, 2)            # original blank space tile
    a.label('title_erase_loop')
    a.move_w_dn_abs(2, 0x00C00000)
    a.dbra(7, 'title_erase_loop')
    a.move_w_imm_abs(0x0000, 0x00A11100)
    a.jsr_abs(0x0014FC)
    a.pop_l(['d0', 'd1', 'd2', 'd7'])
    a.rts()

    # =========================================================================
    # 7b. Boot Copyright Screen Hook (replaces lea.l $2713c.l, a0 at $026BA8)
    #     Uploads VWF copyright tiles to free VRAM 0x0390..0x03FF (<= 112 tiles),
    #     points a0 to PT-BR copyright records, and resumes $026BAE loop!
    # =========================================================================
    a.label('hook_copyright_screen')
    a.lea_abs(addrs['copy_tiles'], 0)
    a.move_w_imm_dn(0x0390, 0)
    a.move_w_imm_dn(addrs['copy_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.lea_abs(addrs['copy_records'], 0)
    a.jmp_abs(0x026BAE)

    # =========================================================================
    # 8. USA Intro Cutscene Screen Loader Hook (replaces $027CC0)
    #    Reads $FFBD20 (0..4), uploads that screen's VWF tiles to VRAM 0x390,
    #    then calls $C850 with that screen's RLE tilemap descriptor!
    # =========================================================================
    a.label('hook_intro_load')
    a.push_l(['d0', 'd7', 'a0', 'a1'])
    a.move_w_abs_dn(0x00FFBD20, 0)
    a.mulu_w_imm(12, 0)                   # 12 bytes per entry: tiles_ptr(4), ntiles(2), pad(2), desc_ptr(4)
    a.lea_abs(addrs['intro_table'], 1)
    a.adda_w_dn(0, 1)
    a.move_l_post_an(1, 0)                # a0 = tiles_ptr
    a.move_w_post_dn(1, 7)                # d7 = ntiles
    a.move_w_post_dn(1, 0)                # skip pad word
    a.move_w_imm_dn(0x0390, 0)            # VRAM tile base 0x390 (free gap 0x390..0x47F)
    a.bsr_w('vram_copy_cpu')
    a.move_l_post_an(1, 0)                # a0 = $C850 descriptor
    a.jsr_abs(0x00C850)
    a.pop_l(['d0', 'd7', 'a0', 'a1'])
    a.addq_w_abs(1, 0x00FFBD20)
    a.rts()

    # =========================================================================
    # 9. Vehicle Select VRAM Load Hook (replaces jsr $2522.l at $02C49A)
    # =========================================================================
    a.label('hook_veh_vram_load')
    a.jsr_abs(0x002522)
    a.lea_abs(addrs['veh_tiles'], 0)
    a.move_w_imm_dn(0x0200, 0)
    a.move_w_imm_dn(addrs['veh_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.rts()

    # =========================================================================
    # 10. Stage Clear VRAM Load Hook (replaces jsr $2522.l at $02BC6C)
    # =========================================================================
    a.label('hook_stageclear_vram_load')
    a.jsr_abs(0x002522)
    a.lea_abs(addrs['stgclr_tiles'], 0)
    a.move_w_imm_dn(0x0200, 0)
    a.move_w_imm_dn(addrs['stgclr_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.rts()

    # =========================================================================
    # 11. Best Players VRAM Load Hook (replaces jsr $2522.l at $025774)
    # =========================================================================
    a.label('hook_bestplayers_vram_load')
    a.jsr_abs(0x002522)
    a.lea_abs(addrs['best_tiles'], 0)
    a.move_w_imm_dn(0x0200, 0)
    a.move_w_imm_dn(addrs['best_tiles_cnt'], 7)
    a.bsr_w('vram_copy_cpu')
    a.rts()

    # =========================================================================
    # 12. Ending Credits Screen Loader Hook (replaces $02CC0C)
    #     d0.w = screen index (0..7)
    #     Uploads that screen's VWF tiles to VRAM 0x050 (unused Kana slots!)
    #     then calls $C850 with that screen's RLE tilemap descriptor!
    # =========================================================================
    a.label('hook_credits_load')
    a.push_l(['d0', 'd7', 'a0', 'a1'])
    a.mulu_w_imm(12, 0)
    a.lea_abs(addrs['cred_table'], 1)
    a.adda_w_dn(0, 1)
    a.move_l_post_an(1, 0)                # a0 = tiles_ptr
    a.move_w_post_dn(1, 7)                # d7 = ntiles
    a.move_w_post_dn(1, 0)                # pad
    a.tst_w_dn(7)
    a.bcc_w('eq', 'cred_skip_copy')
    a.move_w_imm_dn(0x0050, 0)            # VRAM tile 0x050..0x0EF (unused Kana!)
    a.bsr_w('vram_copy_cpu')
    a.label('cred_skip_copy')
    a.move_l_post_an(1, 0)                # a0 = $C850 descriptor
    a.jsr_abs(0x00C850)
    a.pop_l(['d0', 'd7', 'a0', 'a1'])
    a.rts()

    # =========================================================================
    # 13. RUNTIME 68000 VWF BRIEFING ENGINE!
    #     Scratch RAM (100% unused):
    #       $FFE800.w = vwf_px_x (0..223)
    #       $FFE802.w = vwf_line_idx (0, 1, 2)
    #       $FFE810..$FFE82F = RAM_TILE_CUR (32 bytes = 8 longs)
    #       $FFE830..$FFE84F = RAM_TILE_NEXT (32 bytes = 8 longs)
    #     VRAM tile allocation: 0x0360 + line_idx * 28 + tile_col (84 tiles max)
    #     Nametable placement: X = 2 + tile_col, Y = $FFBD68 (0x15, 0x17, 0x19)
    # =========================================================================
    a.label('vwf_clear_cur')
    a.push_l(['d7', 'a2'])
    a.lea_abs(0x00FFE810, 2)
    a.moveq(7, 7)
    a.label('vwf_clr_cur_lp')
    a.clr_l_post(2)
    a.dbra(7, 'vwf_clr_cur_lp')
    a.pop_l(['d7', 'a2'])
    a.rts()

    a.label('vwf_reset_page')
    a.clr_w_abs(0x00FFE800)               # vwf_px_x = 0
    a.clr_w_abs(0x00FFE802)               # vwf_line_idx = 0
    a.bsr_w('vwf_clear_cur')
    a.rts()

    # Hooked at $0292B6 (replaces clr.w $ffbd5e.l; rts)
    a.label('hook_briefing_init')
    a.clr_w_abs(0x00FFBD5E)
    a.bsr_w('vwf_reset_page')
    a.rts()

    # Hooked at $029530 (replaces move.w #$1, $ffbd66.l -> 8 bytes!)
    a.label('hook_briefing_pagebreak')
    a.move_w_imm_abs(1, 0x00FFBD66)
    a.bsr_w('vwf_reset_page')
    a.rts()

    # Helper: expand 8-bit 1bpp byte in d3.b (MSB=leftmost pixel) into 32-bit 4bpp long in d4.l (fg=0xF, bg=0x0)
    a.label('vwf_byte_to_4bpp')
    a.clr_l_dn(4)
    a.moveq(7, 5)                         # d5 = bit loop 7..0
    a.label('vwf_b2p_lp')
    a.lsl_l_imm(4, 4)
    a.btst_imm_dn(7, 3)
    a.bcc_w('eq', 'vwf_b2p_zero')
    a.ori_w(0x000F, 4)
    a.label('vwf_b2p_zero')
    a.lsl_w_imm(1, 3)
    a.dbra(5, 'vwf_b2p_lp')
    a.rts()

    # Main Briefing Character Draw Hook (replaces $0293EE via jmp)
    a.label('hook_briefing_vwf_draw')
    a.push_l(['d0', 'd1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a0', 'a1', 'a2', 'a3', 'a4'])
    a.move_l_abs_an(0x00FFBD08, 0)        # a0 = string ptr

    a.label('vwf_next_char')
    a.clr_l_dn(0)
    a.move_b_post_dn(0, 0)                # d0 = next char
    a.cmpi_b(0xFF, 0)
    a.bcc_w('eq', 'vwf_do_pagebreak')
    a.cmpi_b(0x0D, 0)
    a.bcc_w('eq', 'vwf_do_newline')
    a.cmpi_b(0x7E, 0)
    a.bcc_w('eq', 'vwf_do_tilde')
    a.cmpi_b(0x20, 0)
    a.bcc_w('cs', 'vwf_next_char')        # ignore control bytes < 0x20

    # Play original typewriter sound & portrait animation ($029160)
    a.push_l(['d0', 'a0'])
    a.jsr_abs(0x029160)
    a.pop_l(['d0', 'a0'])

    # Save updated string pointer immediately
    a.move_l_an_abs(0, 0x00FFBD08)

    # Look up width in d6.w and glyph ptr in a1
    a.lea_abs(addrs['vwf_widths'], 1)
    a.clr_l_dn(6)
    a.move_b_idx_dn(1, 0, 6)              # d6 = advance width (1..8)
    a.lea_abs(addrs['vwf_glyphs'], 1)
    a.lsl_w_imm(3, 0)                     # d0 = char * 8
    a.adda_w_dn(0, 1)                     # a1 = glyph 8-byte 1bpp ptr

    # Compute tile_col = vwf_px_x >> 3, bit_shift = vwf_px_x & 7
    a.move_w_abs_dn(0x00FFE800, 0)        # d0 = vwf_px_x
    a.move_w_dn_dn(0, 1)
    a.andi_w(7, 1)                        # d1 = bit_shift (0..7)
    a.lsr_w_imm(3, 0)                     # d0 = tile_col (0..27)

    # If bit_shift == 0, clear RAM_TILE_CUR first
    a.tst_w_dn(1)
    a.bcc_w('ne', 'vwf_no_preclear')
    a.bsr_w('vwf_clear_cur')
    a.label('vwf_no_preclear')

    # Blit 8 rows of glyph (a1) shifted right by d1 into RAM_TILE_CUR ($FFE810)
    # and overflow shifted left by (8 - d1) into RAM_TILE_NEXT ($FFE830)
    a.lea_abs(0x00FFE810, 2)              # a2 = RAM_TILE_CUR
    a.lea_abs(0x00FFE830, 3)              # a3 = RAM_TILE_NEXT
    a.moveq(8, 2)
    a.sub_w_dn_dn(1, 2)                   # d2 = 8 - bit_shift (1..8)
    a.moveq(7, 7)                         # d7 = row loop 7..0

    a.label('vwf_row_loop')
    a.clr_l_dn(3)
    a.move_b_post_dn(1, 3)                # d3 = 1bpp glyph row (0..255)
    a.push_l(['d3'])
    # Left part: d3 >> bit_shift (d1)
    a.tst_w_dn(1)
    a.bcc_w('eq', 'vwf_skip_rshift')
    a.lsr_w_dn(1, 3)
    a.label('vwf_skip_rshift')
    a.bsr_w('vwf_byte_to_4bpp')           # d4 = 32-bit 4bpp pixels
    a.or_l_dn_ind(4, 2)                   # OR into RAM_TILE_CUR
    a.addq_l_an(4, 2)
    # Right part: (d3 << (8 - bit_shift)) & 0xFF (if bit_shift > 0, else 0)
    a.pop_l(['d3'])
    a.tst_w_dn(1)
    a.bcc_w('eq', 'vwf_right_zero')
    a.lsl_w_dn(2, 3)
    a.andi_w(0x00FF, 3)
    a.bsr_w('vwf_byte_to_4bpp')           # d4 = 32-bit 4bpp pixels
    a.move_l_dn_post(4, 3)                # write to RAM_TILE_NEXT
    a.bra_w('vwf_row_next')
    a.label('vwf_right_zero')
    a.clr_l_post(3)
    a.label('vwf_row_next')
    a.dbra(7, 'vwf_row_loop')

    # Compute VRAM tile ID = 0x0360 + line_idx * 28 + tile_col (keep in d2.w!)
    a.move_w_abs_dn(0x00FFE802, 2)        # d2 = line_idx
    a.mulu_w_imm(28, 2)
    a.add_w_dn_dn(0, 2)                   # + tile_col
    a.addi_w_dn(0x0360, 2)                # d2 = cur_vram_tile

    # Upload RAM_TILE_CUR (1 tile) to VRAM at d2
    a.push_l(['d0', 'd1', 'd2'])
    a.lea_abs(0x00FFE810, 0)
    a.move_w_dn_dn(2, 0)
    a.moveq(1, 7)
    a.bsr_w('vram_copy_cpu')
    a.pop_l(['d0', 'd1', 'd2'])

    # Write nametable entry `d2` at (X = 2 + tile_col, Y = $FFBD68)
    a.push_l(['d0', 'd1', 'd2'])
    a.addq_w_dn(2, 0)                     # X = 2 + tile_col
    a.move_w_abs_dn(0x00FFBD68, 1)        # Y = $FFBD68
    a.moveq(1, 7)
    a.bsr_w('write_nt_run')
    a.pop_l(['d0', 'd1', 'd2'])

    # Check if bit_shift + width >= 8 (crossed or filled tile boundary!)
    a.move_w_dn_dn(1, 3)
    a.add_w_dn_dn(6, 3)                   # d3 = bit_shift + width
    a.cmpi_w(8, 3)
    a.bcc_w('lt', 'vwf_advance_px')
    a.bcc_w('eq', 'vwf_exact_boundary')

    # Crossed boundary (> 8): upload RAM_TILE_NEXT to d2+1, write nametable at X+1, copy NEXT -> CUR
    a.addq_w_dn(1, 2)                     # d2 = cur_vram_tile + 1
    a.addq_w_dn(1, 0)                     # tile_col + 1
    a.push_l(['d0', 'd2'])
    a.lea_abs(0x00FFE830, 0)
    a.move_w_dn_dn(2, 0)
    a.moveq(1, 7)
    a.bsr_w('vram_copy_cpu')
    a.pop_l(['d0', 'd2'])

    a.push_l(['d0', 'd2'])
    a.addq_w_dn(2, 0)                     # X = 2 + tile_col + 1
    a.move_w_abs_dn(0x00FFBD68, 1)
    a.moveq(1, 7)
    a.bsr_w('write_nt_run')
    a.pop_l(['d0', 'd2'])

    # Copy RAM_TILE_NEXT ($FFE830) -> RAM_TILE_CUR ($FFE810)
    a.lea_abs(0x00FFE830, 2)
    a.lea_abs(0x00FFE810, 3)
    a.moveq(7, 7)
    a.label('vwf_copy_next_lp')
    a.move_l_post_post(2, 3)
    a.dbra(7, 'vwf_copy_next_lp')
    a.bra_w('vwf_advance_px')

    a.label('vwf_exact_boundary')
    a.bsr_w('vwf_clear_cur')

    a.label('vwf_advance_px')
    a.add_w_dn_abs(6, 0x00FFE800)         # vwf_px_x += width
    a.bra_w('vwf_exit_delay')

    a.label('vwf_do_newline')
    a.addq_w_abs(2, 0x00FFBD68)           # Y += 2
    a.addq_w_abs(1, 0x00FFE802)           # vwf_line_idx += 1
    a.clr_w_abs(0x00FFE800)               # vwf_px_x = 0
    a.bsr_w('vwf_clear_cur')
    a.bra_w('vwf_next_char')

    a.label('vwf_do_tilde')
    a.addq_w_abs(4, 0x00FFE800)           # indent +4px
    a.bra_w('vwf_next_char')

    a.label('vwf_do_pagebreak')
    a.move_l_an_abs(0, 0x00FFBD08)        # save string ptr past 0xFF
    a.pop_l(['d0', 'd1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a0', 'a1', 'a2', 'a3', 'a4'])
    # Re-enter original pagebreak at $029522 (which expects d0-d2 on stack and a0 = $FFBD08!)
    # Wait: cleaner to execute pagebreak directly right here and return cleanly!
    # Let's do it cleanly without stack mismatch:
    a.w(0x08F9, 0x0001)                   # bset.b #1, $ffbd5f.l
    a.l(0x00FFBD5F)
    a.jsr_abs(0x029530)                   # original pagebreak (resets Y, timer, calls vwf_reset_page!)
    a.bra_w('vwf_set_delay_only')

    a.label('vwf_exit_delay')
    a.pop_l(['d0', 'd1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a0', 'a1', 'a2', 'a3', 'a4'])

    a.label('vwf_set_delay_only')
    # Exact replica of original $0294D4..$0294F2 (delay 7, or 1 if button pressed)
    a.move_w_imm_abs(7, 0x00FFBD06)
    a.push_l(['d0'])
    a.w(0x1039)                           # move.b $ffe002.l, d0
    a.l(0x00FFE002)
    a.w(0x0200, 0x0070)                   # andi.b #$70, d0
    a.bcc_w('eq', 'vwf_no_fast')
    a.move_w_imm_abs(1, 0x00FFBD06)
    a.label('vwf_no_fast')
    a.pop_l(['d0'])
    a.rts()

    code = a.finalize()
    lines = a.verify_capstone()
    return code, dict(a.labels)


if __name__ == '__main__':
    dummy_addrs = {
        'opt_tiles': 0x102000, 'opt_tiles_cnt': 120,
        'title_tiles': 0x104000, 'title_tiles_cnt': 50,
        'title_cred_off': 0x20, 'title_cred_len': 16,
        'title_push_off': 0x00, 'title_push_len': 12,
        'title_start_off': 0x0C, 'title_start_len': 8,
        'title_opt_off': 0x14, 'title_opt_len': 8,
        'intro_table': 0x106000,
        'veh_tiles': 0x108000, 'veh_tiles_cnt': 60,
        'stgclr_tiles': 0x10A000, 'stgclr_tiles_cnt': 180,
        'best_tiles': 0x10C000, 'best_tiles_cnt': 80,
        'cred_table': 0x10E000,
        'vwf_widths': 0x10F000, 'vwf_glyphs': 0x10F100,
    }
    code, labels = emit_all_hooks(0x100000, dummy_addrs)
    print(f"Assembled & Capstone-verified {len(code)} bytes! {len(labels)} labels:")
    for k, v in labels.items():
        if k.startswith('hook_') or k in ('vram_copy_cpu', 'write_nt_run'):
            print(f"  {k:28s} = 0x{v:06X}")
