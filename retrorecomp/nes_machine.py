"""Stage private machine adapters; never modify the pinned NES checkout."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from .core import replace_once, ConversionError
from .nes_codegen import patched_cart_header
from .paths import ASSETS
from . import nes_state_layout


def _write(path: Path, data: bytes) -> None:
    if not path.is_file() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _pal_ticks() -> str:
    """run_tick(1) through run_tick(15) of a PAL cycle with the deferred PPU clock.

    A dot falls on the ticks where (cycles * 16 + align + k) % 5 is 0 and a half dot where it is 2; since 16 % 5 is 1 the
    phase of a cycle is (cycles + align) % 5, and the ticks repeat with it. The edges are only counted, in the three runs
    the two samples cut them into (the NMI sample at tick 6 and the IRQ sample at tick 9 come before the edge of their
    own tick, as in run_tick), so what the CPU, the APU and the cartridge see is the same as tick by tick."""
    groups = ((1, 5), (6, 8), (9, 15))
    tables = [', '.join(str(sum(1 for k in range(first, last + 1) if (phase + k) % 5 in (0, 2)))
                        for phase in range(5)) for first, last in groups]
    return ('static void run_ticks_1_to_15_pal(void)\n{\n'
            f'    static const uint8_t before_nmi[5] = {{ {tables[0]} }};\n'
            f'    static const uint8_t before_irq[5] = {{ {tables[1]} }};\n'
            f'    static const uint8_t to_end[5] = {{ {tables[2]} }};\n'
            '    unsigned phase = (unsigned)((hw.cycles + hw.pal_bus_pending + hw.align) % 5);\n'
            '    rr_ppu_edges(before_nmi[phase]); sample_nmi();      /* 6 */\n'
            '    rr_ppu_edges(before_irq[phase]); apu_sample_irq();  /* 9 */\n'
            '    rr_ppu_edges(to_end[phase]);\n'
            '}\n')


def _machine(source: str, *, fast_ppu: bool = True, fast_apu: bool = True) -> str:
    source = replace_once(source, '#include "hw_internal.h"',
                          '#include "hw_internal.h"\n#include "retro_nes.h"')
    source = replace_once(source, 'if (k == 4) sample_nmi();',
                          'if (k == (RR_NES_PAL ? 6u : 4u)) sample_nmi();')
    source = replace_once(source, 'else if (k == 7) apu_sample_irq();',
                          'else if (k == (RR_NES_PAL ? 9u : 7u)) apu_sample_irq();')
    source = replace_once(source, 'unsigned q = (hw.align + k) & 3;',
                          'unsigned q = RR_NES_PAL ? (unsigned)(((hw.cycles + hw.pal_bus_pending) * 16 + hw.align + k) % 5) : (hw.align + k) & 3;')
    # PPU register accesses can clock part of the *new* CPU cycle before
    # hw_cycle_finish increments hw.cycles. Preserve the same PAL phase on
    # both sides of that increment (16 master ticks is not divisible by 5).
    source = replace_once(source, '        hw.tick = 0;', '        hw.tick = 0;\n        hw.pal_bus_pending = 1;')
    source = source.replace('hw.cycles++;', 'hw.cycles++; hw.pal_bus_pending = 0;')
    source = replace_once(source, 'static inline void run_tick_0(void)\n{',
                          'static inline void run_tick_0(void)\n{\n    if (RR_NES_PAL) { run_tick(0); return; }')
    # PAL has no unrolled tick sequence; with the deferred clock (below) it has a counted one.
    source = replace_once(source, 'if (hw.tick == 1) run_ticks_1_to_11();',
                          'if (RR_NES_PAL ? (hw.tick == 1 && rr_ppu_lazy) : hw.tick == 1) {\n'
                          '            if (RR_NES_PAL) run_ticks_1_to_15_pal(); else run_ticks_1_to_11();\n'
                          '        }' if fast_ppu else
                          'if (!RR_NES_PAL && hw.tick == 1) run_ticks_1_to_11();')
    source = replace_once(source, 'while (hw.tick < 12)', 'while (hw.tick < RR_CPU_DIV)')
    if fast_apu:
        # The APU's cycles are counted and run together (nes_apu_batch.inc); an access runs them first.
        source = replace_once(source, 'static void clock_cpu_devices(void)\n{\n    apu_cycle();\n}',
            'extern unsigned rr_apu_pend, rr_apu_room;\nvoid rr_apu_run(void);\n'
            'static inline void clock_cpu_devices(void)\n{\n    if (++rr_apu_pend < rr_apu_room) return;\n    rr_apu_run();\n}')
    source = replace_once(source, '    apu_power_on();',
                          '    apu_power_on();\n    rr_nes_zapper_reset();')
    source = replace_once(source, '        !nes_cart_variant_supported(&info)) return false;',
        '        !nes_cart_variant_supported(&info)) return false;\n'
        '#ifdef RR_NES_STATIC_MAPPER\n'
        '    if (info.mapper != RR_NES_STATIC_MAPPER) return false;\n'
        '#endif')
    source = replace_once(source, 'apu_read_controller((int)reg - 0x16) | (hw.data_bus & 0xE0)',
                          'apu_read_controller((int)reg - 0x16) | rr_nes_zapper_read((int)reg - 0x16) | (hw.data_bus & 0xE0)')
    if fast_ppu:
        # Pair only adjacent PPU edges with no CPU/APU/NMI event between them.
        # Partial register cycles and the rational PAL path retain run_tick.
        pairs = (
            ('        ppu_dot();\n        ppu_half_dot();   /* 6 */', '        rr_ppu_dot_half(); /* 4, 6 */'),
            ('        ppu_dot();        /* 8 */\n        ppu_half_dot();   /* 10 */', '        rr_ppu_dot_half(); /* 8, 10 */'),
            ('        ppu_half_dot();   /* 1 */\n        ppu_dot();        /* 3 */', '        rr_ppu_half_dot(); /* 1, 3 */'),
            ('        ppu_dot();\n        ppu_half_dot();   /* 9 */', '        rr_ppu_dot_half(); /* 7, 9 */'),
            ('        ppu_half_dot();\n        ppu_dot();        /* 6 */', '        rr_ppu_half_dot(); /* 4, 6 */'),
            ('        ppu_half_dot();   /* 8 */\n        ppu_dot();        /* 10 */', '        rr_ppu_half_dot(); /* 8, 10 */'),
            ('        ppu_dot();        /* 1 */\n        ppu_half_dot();   /* 3 */', '        rr_ppu_dot_half(); /* 1, 3 */'),
            ('        ppu_dot();        /* 9 */\n        ppu_half_dot();   /* 11 */', '        rr_ppu_dot_half(); /* 9, 11 */'),
        )
        for old, new in pairs:
            source = replace_once(source, old, new)
        # Deferred PPU edges (nes_ppu_lazy.inc): counted here, run in order
        # before anything can observe them. NMI sampling keeps its tick.
        source = replace_once(source, '    if (q == 0) ppu_dot();\n    else if (q == 2) ppu_half_dot();',
            '    if (rr_ppu_lazy) { if (q == 0 || q == 2) rr_ppu_edges(1); }\n'
            '    else if (q == 0) ppu_dot();\n    else if (q == 2) ppu_half_dot();')
        source = replace_once(source, 'static void run_ticks_1_to_11(void)\n{\n',
            _pal_ticks() +
            'static void run_ticks_1_to_11(void)\n{\n'
            '    if (rr_ppu_lazy) {\n'
            '        unsigned odd = hw.align & 1;\n'
            '        rr_ppu_edges(1 + odd); sample_nmi();      /* 4 */\n'
            '        rr_ppu_edges(2 - odd); apu_sample_irq();  /* 7 */\n'
            '        rr_ppu_edges(2 + odd);\n'
            '        return;\n'
            '    }\n')
        source = replace_once(source, '    if (hw.align == 0) ppu_dot();\n    else if (hw.align == 2) ppu_half_dot();\n    clock_cpu_devices();',
            '    if (rr_ppu_lazy) { if (!(hw.align & 1)) rr_ppu_edges(1); }\n'
            '    else if (hw.align == 0) ppu_dot();\n    else if (hw.align == 2) ppu_half_dot();\n    clock_cpu_devices();')
        # Cartridge accesses can change what the PPU fetches.
        source = replace_once(source, 'uint8_t hw_bus_read(uint16_t addr)\n{\n',
            'uint8_t hw_bus_read(uint16_t addr)\n{\n    if (addr >= 0x4020 && addr < 0x8000) rr_ppu_sync();\n')
        source = replace_once(source, 'void hw_bus_write(uint16_t addr, uint8_t value)\n{\n',
            'void hw_bus_write(uint16_t addr, uint8_t value)\n{\n    if (addr >= 0x4020) rr_ppu_sync();\n')
        # A mapper write can arm, reload or acknowledge the MMC3 IRQ counter: the
        # room and the deadline follow it (rr_ppu_room_update reads the mapper with
        # every pending dot already run, which the sync above saw to).
        source = replace_once(source,
            '    /* $4018-$401F: the 2A03\'s test registers, not connected on a console. */\n'
            '    hw.data_bus = value;\n    hw.internal_bus = value;\n}',
            '    /* $4018-$401F: the 2A03\'s test registers, not connected on a console. */\n'
            '    hw.data_bus = value;\n    hw.internal_bus = value;\n'
            '    if (RR_NES_MAPPER == 4 && addr >= 0x4020 && rr_ppu_lazy) rr_ppu_room_update();\n}')
        source = replace_once(source, '    hw.tick = 1;\n}\n', '    hw.tick = 1;\n    rr_ppu_lazy_reset();\n}\n')
        for signature in ('const uint16_t *cyc_frame_index(void) {', 'const uint32_t *cyc_frame_argb(void)\n{',
                          'uint64_t cyc_mem_state_hash(void)\n{', 'void cyc_mem_state_dump(void *file)\n{',
                          'uint64_t cyc_hw_state_hash(void)\n{', 'void cyc_hw_state_dump(void *file)\n{'):
            source = replace_once(source, signature, signature + '\n    rr_ppu_sync();')
        # The usual cycle of an NTSC board on the deferred clock takes a short path: its edges stay below the room the PPU may wait, so
        # the three runs of edges and the two samples of run_ticks_1_to_11 (a flush is the only thing between them) become one count and
        # the two samples; a DMA, a flush, a PAL board or the eager clock take the whole loop, unchanged, out of line.
        source = replace_once(source,
            'void hw_cycle_start(uint16_t addr, HwCycleKind kind)\n{\n    hw.cpu_addr = addr;\n    hw.cpu_reading = kind == HW_READ;\n'
            '    hw_dma_stalls = 0;\n    for (;;) {\n        if (RR_NES_PAL ? (hw.tick == 1 && rr_ppu_lazy) : hw.tick == 1) {',
            'static void hw_cycle_start_loop(uint16_t addr, HwCycleKind kind, bool ticks_done);\n'
            'void hw_cycle_start(uint16_t addr, HwCycleKind kind)\n{\n'
            '    if (!RR_NES_PAL && hw.tick == 1 && rr_ppu_lazy && rr_ppu_due + 6u < rr_ppu_room &&\n'
            '        (RR_NES_MAPPER != 4 || hw.cycles < rr_ppu_deadline)) {\n'
            '        hw.cpu_addr = addr;\n        hw.cpu_reading = kind == HW_READ;\n        hw_dma_stalls = 0;\n'
            '        if (RR_NES_MAPPER == 4) rr_ppu_edges(5u + (hw.align & 1u));   /* (1 + odd) + (2 - odd) + (2 + odd) edges */\n'
            '        else rr_ppu_due += 5u + (hw.align & 1u);\n'
            '        sample_nmi();\n        apu_sample_irq();\n        hw.tick = 0;\n        hw.pal_bus_pending = 1;\n'
            '        if (!dma_wants_cycle()) return;\n        hw_cycle_start_loop(addr, kind, true);\n        return;\n    }\n'
            '    hw_cycle_start_loop(addr, kind, false);\n}\n\n'
            '#if defined(__GNUC__) || defined(__clang__)\n__attribute__((noinline))\n#endif\n'
            'static void hw_cycle_start_loop(uint16_t addr, HwCycleKind kind, bool ticks_done)\n{\n'
            '    hw.cpu_addr = addr;\n    hw.cpu_reading = kind == HW_READ;\n    hw_dma_stalls = 0;\n    for (;;) {\n'
            '        if (ticks_done) ticks_done = false;\n'
            '        else if (RR_NES_PAL ? (hw.tick == 1 && rr_ppu_lazy) : hw.tick == 1) {')
    # The run-time switch of the reference machine (host option --exact, native/retro_nes.h): defined once, here.
    return source + '\nbool rr_nes_exact;\n#include "nes_machine_state.inc"\n'


def _ppu(source: str, *, fast_ppu: bool = True) -> str:
    source = replace_once(source, '#include "hw_internal.h"',
                          '#include "hw_internal.h"\n#include "retro_nes.h"')
    # Scanline constants are code values, not the positions of the visible
    # viewport. Output remains 256x240 for both television systems.
    source = re.sub(r'\b261\b', 'RR_PRERENDER', source)
    source = replace_once(source, 'ppu.scanline == 260 && ppu.dot == 340',
                          'ppu.scanline == RR_PRERENDER - 1 && ppu.dot == 340')
    source = replace_once(source, 'if (ppu.odd_frame && rendering() && sl == 0)',
                          'if (!RR_NES_PAL && ppu.odd_frame && rendering() && sl == 0)')
    source = source.replace('hw_clock_run_ticks(7);', 'hw_clock_run_ticks(RR_READ_TICKS);')
    source = replace_once(source, 'hw_clock_run_ticks(2);',
                          'hw_clock_run_ticks(RR_NES_PAL ? 3 : 2);')
    source = replace_once(source,
        'if (!rendering() || (ppu.scanline >= 240 && ppu.scanline < RR_PRERENDER)) {',
        'if ((!rendering() || (ppu.scanline >= 240 && ppu.scanline < RR_PRERENDER)) &&\n'
        '            !(RR_NES_PAL && ppu.scanline >= 265 && ppu.scanline < RR_PRERENDER)) {')
    output = 'hw_frame_index[sl * 256 + dot - 4] = (uint16_t)(c | ppu.emphasis << 6);'
    if source.count(output) != 2:
        raise ConversionError('NES pixel output changed; Zapper adapter needs updating.')
    source = source.replace(output, output + '\n'
        '        if (RR_NES_ZAPPER) rr_nes_zapper_pixel(dot - 4, sl, (uint16_t)(c | ppu.emphasis << 6));')
    if fast_ppu:
        source = replace_once(source, '''static void shift_sprites(void)
{
    if (sprite_units_idle()) return;
    for (int i = 0; i < 8; i++) {
        if (ppu.spr_x[i] > 0 && !ppu.skipped_dot) {
            ppu.spr_x[i]--;
        } else if (rendering()) {
            ppu.spr_lo[i] <<= 1;
            ppu.spr_hi[i] <<= 1;
        }
    }
}''', '''#include "nes_sprite_shift.h"
static void shift_sprites(void)
{
    rr_nes_sprite_shift(ppu.spr_x,ppu.spr_lo,ppu.spr_hi,ppu.skipped_dot!=0,rendering());
}''')
        # The previous fast path computed an eligible-unit mask, then repeated
        # the eight-unit scalar search. Reuse the first set bit directly while
        # leaving composition, priority and sprite-zero-hit handling intact.
        source = replace_once(source, '''    if (ppu.show_spr && (ppu.dot > 8 || ppu.show_spr8) && !sprite_units_idle()) {
        int i;
        uint8_t sc = 0;
        for (i = 0; i < 8; i++) {
            if (ppu.spr_x[i] != 0 && !ppu.skipped_dot) continue;
            sc = (uint8_t)((ppu.spr_lo[i] >> 7) | ((ppu.spr_hi[i] >> 7) << 1));
            if (sc) break;
        }''', '''    unsigned i = ppu.show_spr && (ppu.dot > 8 || ppu.show_spr8)
        ? rr_nes_sprite_first(ppu.spr_x,ppu.spr_lo,ppu.spr_hi,ppu.skipped_dot!=0) : 8u;
    if (i < 8) {
        uint8_t sc = (uint8_t)((ppu.spr_lo[i] >> 7) | ((ppu.spr_hi[i] >> 7) << 1));''')
        # Host-only extra sprite units (F5): prepared after the original units
        # were loaded for the next scanline, composed only behind them.
        source = replace_once(source, 'static void eval_load(void)\n{',
            '#include "nes_sprite_extra.inc"\nstatic void eval_load(void)\n{')
        source = replace_once(source, '''    if (ppu.ale && !ppu.rd) ppu.octal_latch = (uint8_t)ppu.vbus;
}

static void sprite_evaluation(void)''', '''    if (ppu.ale && !ppu.rd) ppu.octal_latch = (uint8_t)ppu.vbus;
    if (ppu.dot == 320) rr_xs_prepare();
}

static void sprite_evaluation(void)''')
        source = replace_once(source, '''            pal = (uint8_t)((ppu.spr_attr[i] & 3) | 4);
        }
    }
    uint8_t addr;''', '''            pal = (uint8_t)((ppu.spr_attr[i] & 3) | 4);
        }
    } else if (rr_xs.count) rr_xs_pixel(&color, &pal);
    uint8_t addr;''')
        source = replace_once(source, 'void ppu_dot(void)\n{',
            '#include "nes_ppu_fast.inc"\nHW_ALWAYS_INLINE void rr_step_dot(void)\n{')
        source = replace_once(source, 'void ppu_half_dot(void)\n{',
            'HW_ALWAYS_INLINE void rr_step_half(void)\n{')
        classify = '    if (dot_kind == DOT_UNKNOWN) dot_kind = is_blank() ? DOT_BLANK : DOT_GENERAL;'
        if source.count(classify) != 2:
            raise ConversionError('NES PPU clock classification changed; review the settled-latch path.')
        source = source.replace(classify, '''    if (dot_kind == DOT_UNKNOWN) {
        dot_kind = is_blank() ? DOT_BLANK : DOT_GENERAL;
        rr_ppu_steady = dot_kind == DOT_GENERAL && rr_ppu_can_steady();
    }''')
        for general, steady in (('general_dot', 'rr_ppu_steady_dot'), ('general_half_dot', 'rr_ppu_steady_half')):
            source = replace_once(source,
                '    } else {\n        ' + general + '();\n        if (!rendering()) dot_kind = DOT_UNKNOWN;',
                '    } else if (rr_ppu_steady) {\n        ' + steady + '();\n    } else {\n        ' +
                general + '();\n        if (!rendering()) dot_kind = DOT_UNKNOWN;\n'
                '        else rr_ppu_steady = rr_ppu_can_steady();')
        source = replace_once(source, '/* ---- registers ---- */',
                              '#include "nes_ppu_lazy.inc"\n\n/* ---- registers ---- */')
        for name, call in (('uint8_t ppu_read(uint16_t addr)', 'uint8_t value = read_register(addr);'),
                           ('void ppu_write(uint16_t addr, uint8_t value)', 'write_register(addr, value);')):
            source = replace_once(source,
                f'{name}\n{{\n    dot_kind = DOT_UNKNOWN;\n    {call}\n    dot_kind = DOT_UNKNOWN;\n',
                f'{name}\n{{\n    rr_ppu_access_begin();\n    dot_kind = DOT_UNKNOWN;\n    {call}\n'
                '    dot_kind = DOT_UNKNOWN;\n    rr_ppu_access_end();\n')
        source = replace_once(source, '    memset(&ppu, 0, sizeof(ppu));\n    sm_rest = false;',
                              '    rr_ppu_lazy_stop();\n    memset(&ppu, 0, sizeof(ppu));\n    sm_rest = false;')
        source += '''
void ppu_dot(void) { rr_step_dot(); }
void ppu_half_dot(void) { rr_step_half(); }
void rr_ppu_dot_half(void)
{
    /* Eager boards also take the visible-scanline pair when it applies. */
    if (dot_kind == DOT_GENERAL && rr_ppu_steady && ppu.scanline < 240 && ppu.dot != 340) {
        rr_ppu_visible_pair();
        return;
    }
    rr_step_dot();
    rr_step_half();
}
void rr_ppu_half_dot(void) { rr_step_half(); rr_step_dot(); }
'''
    source += '''
void rr_nes_ppu_aux_save(uint8_t *b) { b[0] = sm_rest; b[1] = dot_kind; }
void rr_nes_ppu_aux_load(const uint8_t *b) { sm_rest = b[0] != 0; dot_kind = b[1]; }
'''
    if fast_ppu:
        source = source.replace('dot_kind = b[1]; }',
            'dot_kind = b[1]; rr_ppu_steady = dot_kind == DOT_GENERAL && rr_ppu_can_steady(); rr_ppu_lazy_reset(); }')
    else:
        # The player shell's option "extra sprites" (F5, nes_sprite_extra.inc) is a display feature of the fast machine, not engine
        # code: the reference machine has none, and the option does nothing there (the shell still links against the call).
        source += '\nvoid rr_nes_extra_sprites(bool enabled) { (void)enabled; }\n'
    return source


def _four_score(source: str) -> str:
    """The NES Four Score (players 3 and 4), a serial register 24 bits long per port instead of 8 (nesdev wiki, "Four Score").

    $4016 returns player 1's eight buttons, then player 3's, then the signature 00010000; $4017 the same for players 2 and 4
    with the signature 00100000. The engine's register keeps its first byte; the other sixteen bits shift in behind it. A game
    built without the Four Score (RR_NES_FOUR_SCORE 0) loads ones there, which is what the single byte shifted in before: its
    reads are unchanged. The two extra pads travel as controller ports 2 and 3 of cyc_set_controller."""
    source = replace_once(source, 'static HwApu apu;', '''static HwApu apu;

/* Four Score: the extra pads and the other sixteen bits of each port's register (a named type: its serialiser is generated). */
typedef struct {
    uint8_t  pad[2];
    uint16_t shift[2];
} RrFourScore;
static RrFourScore four;''')
    source = replace_once(source, 'apu.shift[port] = (uint8_t)(apu.shift[port] << 1 | 1);',
        '{\n                uint8_t next = (uint8_t)(four.shift[port] >> 15);\n'
        '                four.shift[port] = (uint16_t)(four.shift[port] << 1 | 1);\n'
        '                apu.shift[port] = (uint8_t)(apu.shift[port] << 1 | next);\n            }')
    source = replace_once(source, 'apu.shift[1] = apu.buttons[1];',
        'apu.shift[1] = apu.buttons[1];\n'
        '                four.shift[0] = RR_NES_FOUR_SCORE ? (uint16_t)(four.pad[0] << 8 | 0x10) : 0xFFFF;\n'
        '                four.shift[1] = RR_NES_FOUR_SCORE ? (uint16_t)(four.pad[1] << 8 | 0x20) : 0xFFFF;')
    source = replace_once(source, '    apu.buttons[port & 1] = buttons;',
        '    if (port & 2) four.pad[port & 1] = buttons;\n    else apu.buttons[port & 1] = buttons;')
    source = replace_once(source, '    apu.dmc_timer = 1022;',
        '    apu.dmc_timer = 1022;\n    memset(&four, 0, sizeof(four));\n    four.shift[0] = four.shift[1] = 0xFFFF;')
    return source


def _apu_batch(source: str) -> str:
    """Deferred APU cycles (nes_apu_batch.inc): the cycles where nothing can happen run together, up to the next event.

    The machine counts apu_cycle() calls (hw_machine.c) and runs them in bulk before anything looks at or changes the APU,
    so the state at every access is the one the cycle-by-cycle machine has there."""
    source = replace_once(source, 'enum { CH_PULSE1, CH_PULSE2, CH_TRIANGLE, CH_NOISE };',
        'enum { CH_PULSE1, CH_PULSE2, CH_TRIANGLE, CH_NOISE };\n\n'
        '/* Deferred cycles (nes_apu_batch.inc). */\n'
        'unsigned rr_apu_pend, rr_apu_room = 1;\n'
        'void rr_apu_flush_sync(void);\nvoid rr_apu_run(void);\nvoid rr_apu_reset(void);\nvoid rr_apu_touch(void);')
    source = replace_once(source, '/* The IRQ output is the frame interrupt OR the DMC interrupt, so acknowledging',
        '#include "nes_apu_batch.inc"\n\n/* The IRQ output is the frame interrupt OR the DMC interrupt, so acknowledging')
    # What looks at the APU, or changes it, from outside apu_cycle(): the pending cycles run first.
    for signature in ('size_t apu_audio_read(int16_t *out, size_t max)', 'uint8_t apu_read_status(void)',
                      'uint8_t apu_read_controller(int port)', 'void apu_debug_set_noise(uint16_t lfsr, uint16_t timer)',
                      'void apu_debug_dmc(ApuDmcView *v)', 'uint64_t apu_state_hash(uint64_t h)',
                      'void apu_state_dump(void *file)'):
        source = replace_once(source, signature + '\n{', signature + '\n{\n    rr_apu_touch();')
    for old, new in (('bool apu_irq_output(void) { return', 'bool apu_irq_output(void) { rr_apu_touch(); return'),
                     ('uint16_t apu_noise_lfsr(void) { return', 'uint16_t apu_noise_lfsr(void) { rr_apu_touch(); return'),
                     ('void apu_debug_set_dmc_timer(uint16_t cycles) { apu.dmc_timer', 'void apu_debug_set_dmc_timer(uint16_t cycles) { rr_apu_touch(); apu.dmc_timer')):
        source = replace_once(source, old, new)
    source = replace_once(source, 'void dma_cycle(void)\n{', 'void dma_cycle(void)\n{\n    rr_apu_touch();')
    # The sound switch changes how the pending cycles run: they run first. A write may change what the next ones do.
    for signature in ('void apu_audio_enable(bool on, int sample_rate)', 'void apu_write(uint16_t addr, uint8_t value)'):
        source = replace_once(source, signature + '\n{\n    rr_mix_dirty = true;',
                              signature + '\n{\n    rr_apu_touch();\n    rr_mix_dirty = true;')
    source = replace_once(source, 'void apu_power_on(void)\n{\n    rr_mix_dirty = true;',
                          'void apu_power_on(void)\n{\n    rr_apu_reset();\n    rr_mix_dirty = true;')
    source = replace_once(source, 'void rr_nes_apu_save(uint8_t *b) {', 'void rr_nes_apu_save(uint8_t *b) {\n    rr_apu_touch();')
    source = replace_once(source, 'void rr_nes_apu_load(const uint8_t *b) {\n    rr_mix_dirty = true;',
                          'void rr_nes_apu_load(const uint8_t *b) {\n    rr_apu_reset();\n    rr_mix_dirty = true;')
    return source


def _apu(source: str, *, fast_audio: bool = True, fast_apu: bool = True) -> str:
    source = replace_once(source, '#include "hw_internal.h"',
                          '#include "hw_internal.h"\n#include "retro_nes.h"')
    source = replace_once(source, '21477272.0 / 12.0', 'RR_CPU_HZ')
    source = replace_once(source, 'apu.dmc_rate = 428;', 'apu.dmc_rate = dmc_rate_table[0];')
    source = replace_once(source,
        '    428, 380, 340, 320, 286, 254, 226, 214, 190, 160, 142, 128, 106, 84, 72, 54,',
        '#if RR_NES_PAL\n    398, 354, 316, 298, 276, 236, 210, 198, 176, 148, 132, 118, 98, 78, 66, 50,\n#else\n'
        '    428, 380, 340, 320, 286, 254, 226, 214, 190, 160, 142, 128, 106, 84, 72, 54,\n#endif')
    source = replace_once(source,
        '    4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068,',
        '#if RR_NES_PAL\n    4, 8, 14, 30, 60, 88, 118, 148, 188, 236, 354, 472, 708, 944, 1890, 3778,\n#else\n'
        '    4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068,\n#endif')
    for ntsc, pal in ((7457, 8313), (14913, 16627), (22371, 24939), (37281, 41565),
                      (37282, 41566), (29828, 33252), (29829, 33253), (29830, 33254)):
        source = re.sub(rf'\b{ntsc}\b', f'(RR_NES_PAL ? {pal} : {ntsc})', source)
    # PAL fixes the extra controller reads caused by DMC halt cycles.
    source = replace_once(source, '    hw_bus_read(hw.cpu_addr);',
        '    if (!RR_NES_PAL || hw.cpu_addr < 0x4016 || hw.cpu_addr > 0x4017 || apu.oam_dma)\n'
        '        hw_bus_read(hw.cpu_addr);')
    source = _four_score(source)
    # The audio state becomes a named type so that its serialiser can be written from its definition.
    source = replace_once(source, 'static struct {\n    bool     on;', 'typedef struct {\n    bool     on;')
    source = replace_once(source, '} audio;', '} RrAudio;\nstatic RrAudio audio;')
    source += '''
#include "nes_state_apu.inc"
size_t rr_nes_apu_size(void) { return rr_size_HwApu() + rr_size_RrAudio() + rr_size_RrFourScore(); }
void rr_nes_apu_save(uint8_t *b) {
    b = rr_ser_HwApu(b, &apu); b = rr_ser_RrAudio(b, &audio); rr_ser_RrFourScore(b, &four);
}
void rr_nes_apu_load(const uint8_t *b) {
    b = rr_de_HwApu(b, &apu); b = rr_de_RrAudio(b, &audio); rr_de_RrFourScore(b, &four);
    /* Queued host audio belongs to the discarded timeline. */
    audio.head = audio.tail = 0;
}
'''
    if fast_audio:
        # Cache only the base DAC level. Timers, DMA, IRQs, expansion sound and
        # the floating-point accumulation still advance on every CPU cycle.
        source = replace_once(source, 'void apu_audio_enable(bool on, int sample_rate)',
            '''static bool rr_mix_dirty = true;
static double rr_mix_level;
void apu_audio_enable(bool on, int sample_rate)''')
        for signature in (
            'void apu_audio_enable(bool on, int sample_rate)',
            'static void audio_quarter_frame(void)',
            'static void audio_half_frame(void)',
            'static void clock_length_counters(void)',
            'void apu_debug_set_noise(uint16_t lfsr, uint16_t timer)',
            'void apu_write(uint16_t addr, uint8_t value)',
            'void apu_power_on(void)',
        ):
            source = replace_once(source, signature + '\n{',
                                  signature + '\n{\n    rr_mix_dirty = true;')
        source = replace_once(source, 'void rr_nes_apu_load(const uint8_t *b) {',
                              'void rr_nes_apu_load(const uint8_t *b) {\n    rr_mix_dirty = true;')
        source = replace_once(source, '                p->step = (p->step + 1) & 7;',
            '                p->step = (p->step + 1) & 7;\n'
            '                if (apu.len[ch].count) rr_mix_dirty = true;')
        source = replace_once(source, '        apu.noise_timer = (uint16_t)(apu.noise_period - 1);',
            '        if (apu.len[CH_NOISE].count) rr_mix_dirty = true;\n'
            '        apu.noise_timer = (uint16_t)(apu.noise_period - 1);')
        source = replace_once(source, '            if (!apu.dmc_out_silent) {',
            '            if (!apu.dmc_out_silent) {\n                rr_mix_dirty = true;')
        source = replace_once(source,
            '    if (apu.tri_period >= 2) apu.tri_out = (uint8_t)(apu.tri_step < 16 ? 15 - apu.tri_step : apu.tri_step - 16);',
            '''    if (apu.tri_period >= 2) {
        uint8_t next = (uint8_t)(apu.tri_step < 16 ? 15 - apu.tri_step : apu.tri_step - 16);
        if (next != apu.tri_out) rr_mix_dirty = true;
        apu.tri_out = next;
    }''')
        source = replace_once(source,
            '    uint8_t out[5];\n    apu_channel_levels(out);\n'
            '    double level = audio.pulse_mix[out[0] + out[1]] + audio.tnd_mix[3 * out[2] + 2 * out[3] + out[4]];',
            '''    if (rr_mix_dirty || rr_nes_exact) {
        uint8_t out[5];
        apu_channel_levels(out);
        /* Preserve the original float sum before conversion to double. */
        rr_mix_level = audio.pulse_mix[out[0] + out[1]] + audio.tnd_mix[3 * out[2] + 2 * out[3] + out[4]];
        rr_mix_dirty = false;
    }
    double level = rr_mix_level;''')
        if fast_apu:
            source = _apu_batch(source)
    return source


def _interpreter(source: str) -> str:
    source = replace_once(source,
        'void cpu_interp_step(void) {\n    uint16_t pc = cpu.pc;\n'
        '    uint8_t opcode, b1 = 0, b2 = 0;\n'
        '    if (cpu_fetch(pc, &opcode)) { cpu_interrupt(false); return; }',
        'void cpu_interp_fetched(uint8_t opcode) {\n    uint16_t pc = cpu.pc;\n'
        '    uint8_t b1 = 0, b2 = 0;')
    return source + '''
void cpu_interp_step(void) {
    uint16_t pc = cpu.pc; uint8_t opcode;
    if (cpu_fetch(pc, &opcode)) { cpu_interrupt(false); return; }
    rr_nes_feedback(pc, opcode);
    rr_nes_note_ram(pc, opcode);
    cpu_interp_fetched(opcode);
}
'''


def _run(source: str) -> str:
    source = '#include "runtime_feedback.h"\n' + source
    source = replace_once(source,
        '            cyc_native_run();\n            cyc_run_native_cycles += cyc_cycle_count() - before;',
        '            uint64_t interpreted = cyc_run_interp_rom_cycles + cyc_run_interp_ram_cycles + cyc_run_interp_other_cycles;\n'
        '            cyc_native_run();\n'
        '            interpreted = cyc_run_interp_rom_cycles + cyc_run_interp_ram_cycles + cyc_run_interp_other_cycles - interpreted;\n'
        '            cyc_run_native_cycles += cyc_cycle_count() - before - interpreted;')
    return source + '''
void rr_nes_interp_fetched(uint16_t pc, uint8_t op, uint64_t before, bool rom, unsigned bank) {
    rr_nes_feedback(pc, op);
    /* The pinned seed format has only $8000-$FFFF slots. A lower ROM alias
     * is covered densely; never mislabel it as a seed at $E000/$F000. */
    if (rom && pc >= 0x8000 && cyc_run_miss && bank < hw_cart.prg_slots) {
        unsigned index = ((bank * 8 + ((pc >> 12) & 7)) << 12) | (pc & 0xFFF);
        cyc_run_miss[index]++;
    }
    cpu_interp_fetched(op);
    uint64_t took = cyc_cycle_count() - before;
    if (pc < 0x2000) cyc_run_interp_ram_cycles += took;
    else if (rom) cyc_run_interp_rom_cycles += took;
    else cyc_run_interp_other_cycles += took;
}
'''


def _mmc1_a12(source: str) -> str:
    """MMC1: a PPU A12 change rebuilds the bank tables only when it can change them.

    A12 picks CHR register 0 or 1 for the board's CPU-side signals (SxROM: the outer 256 KiB PRG
    bank, the work RAM bank and its enable), which `mmc1_apply` derives from bits 2 to 4 of that
    register only; the PRG and CHR windows always use their own registers, and in 8 KiB CHR mode
    register 0 serves both phases. Where those bits are equal the rebuild produces the tables it
    already holds, so it is skipped; the pin is still recorded for the next CPU write. This is the
    condition of the upstream's later change (nesrecomp 67691b9), carried here without moving the pin."""
    return replace_once(source,
        '        if (hw_cart.m.a12!=a12) { hw_cart.m.a12=(uint8_t)a12; mmc1_apply(); }',
        '        if (hw_cart.m.a12!=a12) {\n'
        '            hw_cart.m.a12=(uint8_t)a12;\n'
        '            if (rr_nes_exact || ((hw_cart.m.ctrl & MMC1_CTRL_CHR_4K) && ((hw_cart.m.chr0 ^ hw_cart.m.chr1) & 0x1C))) mmc1_apply();\n'
        '        }')


def _mmc3_dot_cycle(source: str) -> str:
    """MMC3: the A12 filter measures the deferred dot's own CPU cycle.

    On the deferred clock the dots run at flush time, so hw.cycles would stamp
    them with the flush's cycle; rr_ppu_dot_cycle (nes_ppu_lazy.inc) carries the
    cycle each flushed dot belongs to, and the eager clock keeps hw.cycles. The
    room bound of the deferred clock (rr_ppu_mmc3_deadline) derives the smallest
    distance between two filtered rises from the filter constant, so the two are
    pinned together."""
    source = replace_once(source,
        'enum { MMC3_A12_FILTER_CYCLES = 3 };\n',
        'enum { MMC3_A12_FILTER_CYCLES = 3 };\n\n'
        '/* The deferred PPU clock (nes_ppu_lazy.inc) runs each dot at flush time; the filter must measure the CPU\n'
        ' * cycle the dot belongs to, not the flush\'s. The eager clock keeps hw.cycles. */\n'
        'static inline uint64_t rr_mmc3_now(void) { return rr_ppu_lazy ? rr_ppu_dot_cycle : hw.cycles; }\n'
        'typedef char rr_mmc3_filter_pinned[(MMC3_A12_FILTER_CYCLES == 3) ? 1 : -1];\n')
    # Self-test builds only (RR_NES_MMC3_CHECKS): the IRQ must not rise on a dot before the cycle the clock had to catch up by.
    source = replace_once(source,
        'static void mmc3_clock_irq(void)\n',
        '#ifdef RR_NES_MMC3_CHECKS\n'
        '#include <stdio.h>\n'
        '#include <stdlib.h>\n'
        'static void rr_mmc3_check_rise(void)\n'
        '{\n'
        '    if (rr_ppu_lazy && !hw_cart.m.irq_out && rr_ppu_deadline != UINT64_MAX && rr_ppu_dot_cycle < rr_ppu_deadline) {\n'
        '        fprintf(stderr, "MMC3 deadline broken: the IRQ rose at cycle %llu, before %llu\\n",\n'
        '                (unsigned long long)rr_ppu_dot_cycle, (unsigned long long)rr_ppu_deadline);\n'
        '        exit(70);\n'
        '    }\n'
        '}\n'
        '#define RR_MMC3_CHECK_RISE() rr_mmc3_check_rise()\n'
        '#else\n'
        '#define RR_MMC3_CHECK_RISE() ((void)0)\n'
        '#endif\n'
        'static void mmc3_clock_irq(void)\n')
    source = replace_once(source,
        '        if (hw_cart.mapper != 48) hw_cart.m.irq_out = 1;\n',
        '        if (hw_cart.mapper != 48) { RR_MMC3_CHECK_RISE(); hw_cart.m.irq_out = 1; }\n')
    source = replace_once(source,
        '            hw_cart.m.a12_low_cycle = hw.cycles;\n',
        '            hw_cart.m.a12_low_cycle = rr_mmc3_now();\n')
    return replace_once(source,
        'if (hw.cycles - hw_cart.m.a12_low_cycle >= MMC3_A12_FILTER_CYCLES) mmc3_clock_irq();',
        'if (rr_mmc3_now() - hw_cart.m.a12_low_cycle >= MMC3_A12_FILTER_CYCLES) mmc3_clock_irq();')


def _mcacc(source: str) -> str:
    """MC-ACC (NES 2.0 mapper 4 submapper 3, Acclaim's MMC3): only the interrupt counter differs.

    It counts the falling edges of PPU A12, without the MMC3's low-time filter, through a divide-by-8 pulse counter that
    a write to $C001 restarts; the scanline counter is clocked on the first of every eight falls (krikzz's measurements,
    NESdev forum; the same model as Mesen2's). The pulse counter lives in m.latch, which mapper 4 does not use, so the
    machine state keeps its layout. MC-ACC games stay on the eager PPU clock (nes_ppu_lazy.inc)."""
    source = replace_once(source,
        'static void mmc3_ppu_addr(uint16_t vbus)\n{\n',
        'static void mcacc_ppu_addr(uint16_t vbus)\n'
        '{\n'
        '    const uint8_t a12 = (vbus >> 12) & 1;\n'
        '    if (hw_cart.m.a12 && !a12) {\n'
        '        if (!hw_cart.m.latch) mmc3_clock_irq();\n'
        '        hw_cart.m.latch = (hw_cart.m.latch + 1) & 7;\n'
        '    }\n'
        '    hw_cart.m.a12 = a12;\n'
        '}\n'
        '\n'
        'static void mmc3_ppu_addr(uint16_t vbus)\n{\n'
        '    if (hw_cart.mapper == 4 && hw_cart.info.submapper == 3) { mcacc_ppu_addr(vbus); return; }\n')
    return replace_once(source,
        '        hw_cart.m.irq_counter = 0;\n        hw_cart.m.irq_reload = 1;\n',
        '        hw_cart.m.irq_counter = 0;\n        hw_cart.m.irq_reload = 1;\n'
        '        if (hw_cart.mapper == 4 && hw_cart.info.submapper == 3) hw_cart.m.latch = 0;\n')


def _mmc6_and_wired_mirroring(source: str) -> str:
    """Mapper 4 submappers 1 (MMC6) and 2 (MMC3C with the mirroring wired on the board).

    MMC6 (StarTropics, StarTropics II): 1 KiB of work RAM at $7000-$73FF, mirrored up to $7FFF, in two halves of 512 bytes.
    $8000 bit 5 is the master enable; $A001 bit 5/4 enable the read/write of the first half ($7000-$71FF), bit 7/6 those of
    the second ($7200-$73FF); a write needs its half readable. A $8000 write that clears bit 5 clears $A001. Neither half
    readable: the bus is open; one readable: the other half reads zero (nesdev wiki, MMC6). $6000-$6FFF has no RAM. The
    interrupt counter is the MMC3C's. Submapper 2: $A000 does not switch the mirroring, the header's wiring stays."""
    source = replace_once(source, 'static void mmc3_write(uint16_t addr, uint8_t value)\n{\n',
        'static bool mmc6_board(void) { return hw_cart.mapper == 4 && hw_cart.info.submapper == 1; }\n'
        '/* -1: the bus is open; 0: reads zero; 1: reads the RAM. *write: whether a write lands. */\n'
        'static int mmc6_ram(uint16_t addr, bool *write)\n'
        '{\n'
        '    const unsigned p = hw_cart.m.ram_protect, half = (addr >> 9) & 1;\n'
        '    const bool read = (p & (half ? 0x80u : 0x20u)) != 0, any = (p & 0xA0u) != 0;\n'
        '    if (write) *write = (hw_cart.m.bank_select & 0x20) && read && (p & (half ? 0x40u : 0x10u));\n'
        '    if (!(hw_cart.m.bank_select & 0x20) || !any) return -1;\n'
        '    return read ? 1 : 0;\n'
        '}\n\n'
        'static void mmc3_write(uint16_t addr, uint8_t value)\n{\n')
    source = replace_once(source, '        hw_cart.m.bank_select = value;\n        mmc3_apply();\n',
        '        hw_cart.m.bank_select = value;\n'
        '        if (mmc6_board() && !(value & 0x20)) hw_cart.m.ram_protect = 0;\n'
        '        mmc3_apply();\n')
    source = replace_once(source, '        if (hw_cart.mapper != 118)\n',
        '        if (hw_cart.mapper != 118 && !(hw_cart.mapper == 4 && hw_cart.info.submapper == 2))\n')
    source = replace_once(source, '    mmc3_apply();\n    hw_cart.mirroring = HW_MIRROR_VERTICAL;\n}',
        '    mmc3_apply();\n    hw_cart.mirroring = hw_cart.mapper == 4 && hw_cart.info.submapper == 2 ?\n'
        '        (hw_cart.info.vertical ? HW_MIRROR_VERTICAL : HW_MIRROR_HORIZONTAL) : HW_MIRROR_VERTICAL;\n}')
    source = replace_once(source,
        '    if (addr >= 0x6000 && addr < 0x8000) {\n        if (hw_cart.has_wram && hw_cart.wram_writable)',
        '    if (mmc6_board() && addr >= 0x6000 && addr < 0x8000) {\n'
        '        bool lands = false;\n'
        '        if (addr >= 0x7000) { mmc6_ram(addr, &lands); if (lands) hw_cart.wram[addr & 0x3FF] = value; }\n'
        '        return;\n'
        '    }\n'
        '    if (addr >= 0x6000 && addr < 0x8000) {\n        if (hw_cart.has_wram && hw_cart.wram_writable)')
    return replace_once(source,
        '    if (addr >= 0x6000 && addr < 0x8000 && hw_cart.has_wram && hw_cart.wram_readable) {',
        '    if (mmc6_board() && addr >= 0x6000 && addr < 0x8000) {\n'
        '        const int state = addr >= 0x7000 ? mmc6_ram(addr, NULL) : -1;\n'
        '        if (state < 0) return false;\n'
        '        *value = state ? hw_cart.wram[addr & 0x3FF] : 0;\n'
        '        return true;\n'
        '    }\n'
        '    if (addr >= 0x6000 && addr < 0x8000 && hw_cart.has_wram && hw_cart.wram_readable) {')


def _mmc1_ram_bank(source: str) -> str:
    """MMC1: with CHR ROM, the CHR register bits are that ROM's address lines, not the work RAM bank.

    The engine took bit 4 as the RAM bank whenever more than 8 KiB of CHR and 16 KiB of RAM were declared, and an old
    iNES 1.0 header declares 32 KiB for every MMC1 board: with more than 64 KiB of CHR ROM (SKROM and the like, one 8 KiB
    chip) the work RAM split in two as the game switched graphics (seen on Zelda II). Only CHR ROM up to 64 KiB leaves bit 4
    free for a second chip (SZROM). CHR RAM boards (SOROM, SXROM) keep their own bits."""
    return replace_once(source,
        '    unsigned bank=hw_cart.chr_pages>8 && hw_cart.wram_len>=16384 ? (chr>>4)&1 :\n'
        '        hw_cart.wram_len==32768 ? (chr>>2)&3 : hw_cart.wram_len==16384 ? (chr>>3)&1 : 0;\n',
        '    unsigned bank=hw_cart.chr_pages>8 ? (hw_cart.chr_pages<=64 && hw_cart.wram_len>=16384 ? (chr>>4)&1 : 0) :\n'
        '        hw_cart.wram_len==32768 ? (chr>>2)&3 : hw_cart.wram_len==16384 ? (chr>>3)&1 : 0;\n')


_MACHINE_STRUCTS = {'Cpu6502', 'HwMachine', 'HwCart', 'HwPpu', 'HwVrc6Audio', 'HwNamco', 'HwRambo', 'HwJaleco',
                    'HwFme7', 'Hw5B', 'NesCartInfo', 'NesEeprom', 'NesBarcode', 'Mmc5State', 'Mmc5Pulse',
                    'RrZapper', 'RrStateHeader', 'RrMachineState'}
_APU_STRUCTS = {'LengthCounter', 'Envelope', 'Pulse', 'HwApu', 'RrAudio', 'RrFourScore'}
_VRC7_STRUCTS = {'OPLL_PATCH', 'OPLL_SLOT', 'OPLL'}


def _state_sets(text) -> dict[str, tuple[dict, list[str]]]:
    """{serialiser file: (the structs read from the sources, the roots written)}; `text(name)` reads a staged source."""
    machine, apu, vrc7 = {}, {}, {}
    for name in ('runner/cyc/hw_internal.h', 'runner/cyc/cpu6502.h', 'runner/cyc/mmc5_state.h', 'common/nes_cart.h',
                 'common/nes_eeprom.h', 'common/nes_barcode.h'):
        machine.update(nes_state_layout.parse(text(name), _MACHINE_STRUCTS))
    machine.update(nes_state_layout.parse((ASSETS / 'native/nes_machine_state.inc').read_text(encoding='utf-8'),
                                          _MACHINE_STRUCTS))
    apu.update(nes_state_layout.parse(text('runner/cyc/hw_apu.c'), _APU_STRUCTS))
    vrc7.update(nes_state_layout.parse(text('runner/cyc/vendor/emu2413/emu2413.h'), _VRC7_STRUCTS))
    return {'runner/cyc/nes_state_main.inc': (machine, ['RrStateHeader', 'RrMachineState']),
            'runner/cyc/nes_state_apu.inc': (apu, ['HwApu', 'RrAudio', 'RrFourScore']),
            'runner/cyc/nes_state_vrc7.inc': (vrc7, ['OPLL'])}


def _state_layouts(transformed: dict[str, bytes]) -> dict[str, str]:
    """The quick-state serialisers, written from the struct definitions of the staged sources."""
    sets = _state_sets(lambda name: transformed[name].decode('utf-8'))
    return {name: nes_state_layout.generate(known, roots) for name, (known, roots) in sets.items()}


def state_audit(text) -> list[dict]:
    """Every member of the saved structures, written or left out with its reason (see `nes_state_layout.audit`)."""
    return [row for known, roots in _state_sets(text).values() for row in nes_state_layout.audit(known, roots)]


def _open_by_utf8(name: str, data: bytes) -> bytes:
    """The two files the machine's sources open on the command line's word (the RAM trace of a miss log, a picture), by their UTF-8 path
    (native/nes_open.h). Written after the quick states' key was taken: how a file is opened is no part of a state."""
    if name == 'runner/cyc/hw_mapper.c':      # with native/nes_ram.inc at its end: the header after everything of the mappers
        before, opened = 'void rr_nes_ram_trace_merge(const char *path) {', 'FILE *file = fopen(path, "r");'
    elif name == 'runner/cyc/cyc_png.c':
        before, opened = 'bool cyc_write_png(', 'FILE *f = fopen(path, "wb");'
    else:
        return data
    text = replace_once(data.decode('utf-8'), before, '#include "nes_open.h"\n' + before)
    return replace_once(text, opened, opened.replace('fopen(', 'rr_nes_fopen(')).encode('utf-8')


def prepare_machine(project: Path, engine: Path, *, fast_ppu: bool = True,
                    fast_audio: bool = True, fast_mmc1: bool = True, fast_apu: bool = True) -> Path:
    from .feedback import stage
    project.mkdir(parents=True, exist_ok=True)
    stage(project, 'nes', '0'*64, cmake=False)
    root = project / 'machine'
    transformed = {}
    identity_inputs = {}
    for relative in ('runner/cyc', 'common'):
        for path in (engine / relative).rglob('*'):
            if not path.is_file():
                continue
            name = path.relative_to(engine).as_posix()
            data = path.read_bytes()
            if path.suffix in ('.c', '.h', '.inc', '.cmake'):
                data = data.replace(b'\r\n', b'\n')
            if name == 'runner/cyc/hw_machine.c':
                data = _machine(data.decode('utf-8'), fast_ppu=fast_ppu, fast_apu=fast_apu and fast_audio).encode('utf-8')
            elif name == 'runner/cyc/hw_ppu.c':
                data = _ppu(data.decode('utf-8'), fast_ppu=fast_ppu).encode('utf-8')
            elif name == 'common/nes_cart.h':
                # PAL NES 2.0 headers are accepted (see nes_codegen.patched_cart_header). The quick-state layout does not change,
                # so the state key keeps hashing the engine's own header.
                identity_inputs[name] = data
                data = patched_cart_header(data.decode('utf-8')).encode('utf-8')
            elif name == 'runner/cyc/hw_internal.h':
                text = replace_once(data.decode('utf-8'), '    uint8_t  tick;',
                    '    uint8_t  pal_bus_pending; /* New bus cycle before cycle-count commit. */\n    uint8_t  tick;')
                data = text.encode('utf-8')
                data += b'\n/* Host option --exact: the reference machine (see retro_nes.h). */\nextern bool rr_nes_exact;\n'
                if fast_ppu:
                    data += b'''
void rr_ppu_dot_half(void);
void rr_ppu_half_dot(void);
/* Deferred PPU edges (nes_ppu_lazy.inc). */
extern unsigned rr_ppu_due, rr_ppu_room;
extern bool rr_ppu_lazy;
void rr_ppu_flush(void);
void rr_ppu_lazy_reset(void);
void rr_ppu_room_update(void);
/* Every pending edge keeps the CPU cycle it belongs to (the ring holds the
 * room and one CPU cycle of edges more); the mapper's A12 filter (MMC3) must
 * see the dot's own cycle, and the CPU must not run past a cycle where a
 * deferred dot raises its IRQ, so the count also watches rr_ppu_deadline. */
#define RR_PPU_EDGE_RING 512u
extern uint64_t rr_ppu_edge_cycle[RR_PPU_EDGE_RING];
extern unsigned rr_ppu_edge_head, rr_ppu_edge_n;
extern uint64_t rr_ppu_dot_cycle, rr_ppu_deadline;
static inline void rr_ppu_edges(unsigned n) {
    if (RR_NES_MAPPER == 4) {
        if (rr_ppu_edge_n + n > RR_PPU_EDGE_RING) rr_ppu_flush();
        for (unsigned i = 0; i < n; i++)
            rr_ppu_edge_cycle[(rr_ppu_edge_head + rr_ppu_edge_n++) & (RR_PPU_EDGE_RING - 1u)] = hw.cycles;
    }
    rr_ppu_due += n;
    if (rr_ppu_due >= rr_ppu_room || (RR_NES_MAPPER == 4 && hw.cycles >= rr_ppu_deadline)) rr_ppu_flush();
}
static inline void rr_ppu_sync(void) { if (rr_ppu_due) rr_ppu_flush(); }
'''
                else:
                    data += b'\nstatic inline void rr_ppu_sync(void) {}\n'
            elif name == 'runner/cyc/hw_apu.c':
                data = _apu(data.decode('utf-8'), fast_audio=fast_audio, fast_apu=fast_apu).encode('utf-8')
            elif name == 'runner/cyc/hw_palette.c':
                text = data.decode('utf-8').replace('#include "hw_internal.h"', '#include "hw_internal.h"\n#include "retro_nes.h"')
                text = replace_once(text, '        if (hue > 13) level = 1;',
                    '        if (RR_NES_PAL) emphasis = (emphasis & 4) | ((emphasis & 1) << 1) | ((emphasis & 2) >> 1);\n'
                    '        if (hue > 13) level = 1;')
                data = text.encode('utf-8')
            elif name == 'runner/cyc/hw_mapper.c':
                data = _mmc6_and_wired_mirroring(_mcacc(_mmc1_ram_bank(data.decode('utf-8')))).encode('utf-8')
                if fast_mmc1:
                    data = _mmc1_a12(data.decode('utf-8')).encode('utf-8')
                if fast_ppu:
                    data = _mmc3_dot_cycle(data.decode('utf-8')).encode('utf-8')
                data +=b'\n#include "nes_mapper_state.inc"\n' + (ASSETS / 'native/nes_ram.inc').read_bytes().replace(b'\r\n', b'\n')
            elif name == 'runner/cyc/hw.h':
                text = data.decode('utf-8')
                text = replace_once(text, 'bool hw_prg_is_rom(uint16_t addr);', '''bool hw_prg_is_rom(uint16_t addr);
bool rr_nes_rom_bank4(uint16_t pc, unsigned *bank);
bool rr_nes_ram_peek(uint16_t pc, uint8_t *value);
void rr_nes_feedback(uint16_t pc, uint8_t op);
void rr_nes_note_ram(uint16_t pc, uint8_t op);
void rr_nes_ram_trace_enable(void);
void rr_nes_ram_trace_merge(const char *path);
void rr_nes_ram_trace_write(void *file);
void rr_nes_interp_fetched(uint16_t pc, uint8_t op, uint64_t before, bool rom, unsigned bank);''')
                data = text.encode('utf-8')
            elif name == 'runner/cyc/cpu6502.h':
                data = replace_once(data.decode('utf-8'), 'void cpu_interp_step(void);',
                                    'void cpu_interp_step(void);\nvoid cpu_interp_fetched(uint8_t opcode);').encode('utf-8')
            elif name == 'runner/cyc/cpu6502_interp.c':
                data = _interpreter(data.decode('utf-8')).encode('utf-8')
            elif name == 'runner/cyc/cyc_run.c':
                data = _run(data.decode('utf-8')).encode('utf-8')
                # The host observes the whole machine between frames.
                data = replace_once(data.decode('utf-8'),
                    '            else cyc_run_interp_other_cycles += took;\n        }\n    }\n}',
                    '            else cyc_run_interp_other_cycles += took;\n        }\n    }\n    rr_ppu_sync();\n}').encode('utf-8')
            elif name == 'runner/cyc/vendor/emu2413/emu2413.c':
                data += b'''
unsigned rr_opll_wave_index(const OPLL_SLOT *slot) {
    return slot->wave_table == wave_table_map[1] ? 1u : 0u;
}
void rr_opll_restore_wave(OPLL_SLOT *slot, unsigned index) {
    slot->wave_table = wave_table_map[index & 1];
}
'''
            if name == 'runner/cyc/cyc.cmake':
                # The key must not depend on where the project is: hash the engine's own file.
                identity_inputs[name] = data
                data += ('\nlist(APPEND NESRECOMP_CYC_SOURCES "' + (project/'runtime_feedback.c').as_posix() + '")\n'
                         'list(APPEND NESRECOMP_CYC_INCLUDE_DIRS "' + project.as_posix() + '")\n').encode('utf-8')
            if path.suffix in ('.c', '.h', '.inc'):
                # The cartridge's mapper identity is immutable. Preserve its
                # stored metadata and every assignment; only reads may fold.
                text = re.sub(r'\bhw_cart\.mapper\b(?!\s*=(?!=))', 'RR_NES_MAPPER', data.decode('utf-8'))
                if name == 'runner/cyc/hw_internal.h':
                    text = replace_once(text, 'HW_ALWAYS_INLINE uint8_t hw_cart_prg_read',
                        '#ifdef RR_NES_STATIC_MAPPER\n#define RR_NES_MAPPER RR_NES_STATIC_MAPPER\n'
                        '#else\n#define RR_NES_MAPPER hw_cart.mapper\n#endif\n\n'
                        'HW_ALWAYS_INLINE uint8_t hw_cart_prg_read')
                data = text.encode('utf-8')
            transformed[name] = data
            identity_inputs.setdefault(name, data)
            _write(root / name, _open_by_utf8(name, data))
    layouts = _state_layouts(transformed)
    for name, text in layouts.items():
        data = text.encode('utf-8')
        identity_inputs[name] = data
        _write(root / name, data)
    identity = hashlib.sha256()
    for name, data in sorted(identity_inputs.items()):
        identity.update(name.encode('utf-8')); identity.update(data)
    for name in ('retro_nes.h', 'nes_machine_state.inc', 'nes_mapper_state.inc', 'nes_state.c', 'nes_ppu_fast.inc', 'nes_ppu_lazy.inc', 'nes_apu_batch.inc', 'nes_sprite_extra.inc', 'nes_sprite_shift.h'):
        # As with the engine's files above: the key names the text, not the line ends of the checkout it was read from.
        identity.update((ASSETS / 'native' / name).read_bytes().replace(b'\r\n', b'\n'))
    _write(root / 'runner/cyc/nes_state_abi.h',
           f'#define RR_NES_STATE_ABI "{identity.hexdigest()}"\n'.encode('ascii'))
    return root / 'runner/cyc'
