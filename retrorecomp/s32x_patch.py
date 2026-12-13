"""Joins the adapter to the Mega Drive's staged runtime: anchored edits of one project's files (docs/SEGA_32X.md, section 4).

The files edited are the copies `s32x_build.stage` has just had written for this game, never the Mega Drive's own: no Mega Drive stamp knows of them. Each
anchor must be found the expected number of times, else the conversion stops.
"""
from __future__ import annotations

import os
from pathlib import Path

from .conversion_common import replace_counted
from .core import ConversionError

BUS = (('gbus_read16', 2, 'read'), ('gbus_read8', 1, 'read'), ('gbus_peek16', 2, 'peek'), ('gbus_peek8', 1, 'peek'), ('gbus_write16', 2, 'write'), ('gbus_write8', 1, 'write'))


def replace_once(text: str, old: str, new: str) -> str:
    return replace_counted(text, old, new, count=1, error=lambda what: ConversionError(f'The Mega Drive runtime moved, the 32X cannot be joined: {what.strip()[:70]!r}.'))


def bus(text: str) -> str:
    """The adapter answers first: its registers, the frame buffer, the windows on the cartridge and, once it is on, the 68000's vectors."""
    for name, size, kind in BUS:
        start = text.index('\n{\n    a &= 0xFFFFFFu;\n', text.index(f'{name}(', text.index('/* ---- 68K bus')))
        at = start + len('\n{\n    a &= 0xFFFFFFu;\n')
        if text[text.index(f'{name}(', text.index('/* ---- 68K bus')):start].count('\n'):
            raise ConversionError(f'The Mega Drive runtime moved, the 32X cannot be joined: {name}.')
        cast = f'(uint{8 * size}_t)'
        if kind == 'write':
            line = f'    {{ unsigned s32x = v; if (rr_s32x_access(true, a, {size}, &s32x)) return; }}\n'
        elif kind == 'peek':
            line = f'    {{ unsigned s32x = 0; if (rr_s32x_peek(a, {size}, &s32x)) return {cast}s32x; }}\n'
        else:
            line = f'    {{ unsigned s32x = 0; if (rr_s32x_access(false, a, {size}, &s32x)) return {cast}s32x; }}\n'
        text = text[:at] + line + text[at:]
    text = replace_once(text, '        gbus_write8(b, a68, val);\n', '        if (a68 >= 0xE00000u) rr_s32x_main_wake();\n        gbus_write8(b, a68, val);\n')
    return '#include "s32x_md.h"\n' + text


def interpreter(text: str) -> str:
    """Instructions may be fetched from the windows and from the adapter's vector ROM."""
    text = replace_once(text, '    if (addr < ROM_SIZE)   return g_rom[addr];\n    return 0xFFu;\n',
                           '    { unsigned s32x = 0; if (rr_s32x_peek(addr, 1, &s32x)) return (uint8_t)s32x; }\n    if (addr < ROM_SIZE)   return g_rom[addr];\n    return 0xFFu;\n')
    text = replace_once(text, '    return pc < ROM_SIZE || pc >= 0xE00000u;\n', '    return pc < ROM_SIZE || pc >= 0xE00000u || rr_s32x_place(pc) != UINT32_MAX;\n')
    text = replace_once(text, 'static void cov_mark(uint32_t pc) {\n', 'static void cov_mark(uint32_t pc) {\n    rr_s32x_main_busy();\n')
    # A step runs at the window's address while its translation carries the cartridge's: the moved copy depends on the step and the address alone, so it is kept.
    text = replace_once(text, 'static const M68KInstr *rr_md_decode_view(', 'static struct { const RrMdNativeStep *op; M68KInstr ins; } rr_s32x_moved[4096];\nstatic const M68KInstr *rr_md_decode_view(')
    text = replace_once(text, '                *scratch=*ins;rr_md_relocate_instruction(scratch,pc);ins=scratch;\n',
                           '                M68KInstr *moved=&rr_s32x_moved[pc>>1&4095].ins;\n                if(rr_s32x_moved[pc>>1&4095].op!=op || moved->addr!=pc) {\n'
                           '                    *moved=*ins;rr_md_relocate_instruction(moved,pc);rr_s32x_moved[pc>>1&4095].op=op;\n                }\n                ins=moved;\n')
    return '#include "s32x_md.h"\n' + text


def cartridge(text: str) -> str:
    text = replace_once(text, '    if(pc>=0x400000u)return UINT32_MAX;\n    return RR_MD_SEGA_MAPPER?((uint32_t)rr_cart.pages[pc>>19]<<19)|(pc&0x7ffffu):pc;\n',
                           '    return rr_s32x_place(pc);\n')
    return '#include "s32x_md.h"\n' + text


def step_index(text: str) -> str:
    """The steps are keyed by their place in the cartridge, wherever the 68000 runs them."""
    return replace_once(text, '    if(pc>=0x400000u)return NULL;\n    uint32_t offset=rr_md_cart_rom_offset(pc);\n',
                           '    uint32_t offset=rr_md_cart_rom_offset(pc);\n    if(offset==UINT32_MAX)return NULL;\n')


def glue(text: str) -> str:
    """The waits of the 68000 are jumped: s32x_wait68.inc sees each bus cycle, internal clock and end of instruction, and answers the budgets of a program that sleeps."""
    for old, new in (
        ('static void interp_drive_mainloop(uint32_t entry_pc) {\n', 'static void w68_head(void);\nstatic bool w68_end(void), w68_runs_again(void), w68_chunk(void);\nstatic void interp_drive_mainloop(uint32_t entry_pc) {\n    uint32_t came = 0;\n'),
        ('        rr_step_running = RR_MD_STEP_AOT;\n        if(RR_MD_STEP_AOT)rr_md_poll_vdp_irq();\n',
         '        if (g_cpu.PC < came && came - g_cpu.PC <= 64 && !w68_runs_again()) w68_head();\n        came = g_cpu.PC;\n'
         '        rr_step_running = RR_MD_STEP_AOT;\n        if(RR_MD_STEP_AOT && !w68_runs_again())rr_md_poll_vdp_irq();\n'),
        ('        check_cycle_budget();\n        /* NOTE: legacy function-AOT', '        if (!w68_end()) check_cycle_budget();\n        /* NOTE: legacy function-AOT'),
        ('    /* A sound-CPU checkpoint can run this same scheduler call directly.\n', '    if (w68_chunk()) { s_interleave_active = 0; return; }\n    /* A sound-CPU checkpoint can run this same scheduler call directly.\n'),
        ('static unsigned rr_cpu_bus_cycles;\n', 'static unsigned rr_cpu_bus_cycles;\nstatic int rr_cpu_bus_locked;\n#include "s32x_wait68.inc"\n'),
        ('    if(!RR_MD_STEP_AOT || !rr_step_running)return;\n    while(gvdp_dma_blocks_cpu', '    if(!RR_MD_STEP_AOT || !rr_step_running)return;\n    if (w68_again(W68_BUS, 4)) return;\n    while(gvdp_dma_blocks_cpu'),
        ('    g_audio_cycle_counter+=4;g_cycle_accumulator+=4;rr_cpu_bus_cycles+=4;\n', '    g_audio_cycle_counter+=4;g_cycle_accumulator+=4;rr_cpu_bus_cycles+=4;\n    w68_note(W68_BUS, 4);\n'),
        ('    if(!rr_md_prefetch_active())return;\n    while(clocks) {\n', '    if(!rr_md_prefetch_active() || !clocks)return;\n    if (w68_again(W68_IDLE, clocks)) return;\n    w68_note(W68_IDLE, clocks);\n    clocks = w68_rest_of(clocks);\n    while(clocks) {\n'),
        ('    return cycles>paid?cycles-paid:0;\n', '    w68_note(W68_END, cycles>paid?cycles-paid:0);\n    return cycles>paid?cycles-paid:0;\n'),
        ('void rr_md_cpu_iack(unsigned level) {\n', 'void rr_md_cpu_iack(unsigned level) {\n    rr_s32x_main_busy();\n'),
    ):
        text = replace_once(text, old, new)
    text = replace_counted(text, '    watchdog_check(byte_addr, 0, 0);\n', '    watchdog_check(byte_addr, 0, 0);\n    w68_read(byte_addr);\n', count=3, error=lambda what: ConversionError('The Mega Drive runtime moved, the 32X cannot be joined: reads.'))
    text += ('\nbool rr_s32x_in_a_stack(const void *half, size_t at)\n{\n    const uint8_t *b = half;\n    size_t p = 8;\n    for (unsigned part = 0; part <= RR_MD_SNAP_BUS; ++part) {\n        uint32_t n;\n'
             '        memcpy(&n, b + p, 4); p += 4;\n        if (at >= p && at < p + n) return part == RR_MD_SNAP_EXEC || (part == RR_MD_SNAP_BUS && at >= p + rr_s32x_bus_stack(b + p));\n        p += n;\n    }\n    return false;\n}\n')
    return replace_counted(text, '    watchdog_check(byte_addr, 1, ', '    rr_s32x_main_busy();\n    watchdog_check(byte_addr, 1, ', count=3, error=lambda what: ConversionError('The Mega Drive runtime moved, the 32X cannot be joined: writes.'))


def fibers(text: str) -> str:
    """Both a save and a load leave the paused stacks the same below what they hold (s32x_md.h)."""
    anchor = '/* A snapshot may name a fiber only if it is kept (NULL is fine). */\n'
    return replace_once(text, anchor, 'void rr_s32x_stacks_clean(void)\n{\n    for (unsigned i = 0; i < rr_fiber_kept_count; ++i) {\n        fiber_impl *f = rr_fiber_kept[i];\n        uintptr_t lo;\n'
                                      '        if (snap_span(f, &lo) != 0) continue;\n        const size_t below = (size_t)(lo - f->stack_lo) < 16384 ? (size_t)(lo - f->stack_lo) : 16384;\n'
                                      '        FIBER_ASAN_UNPOISON((void *)(lo - below), below);\n        memset((void *)(lo - below), 0, below);\n    }\n}\n' + anchor)


def machine(text: str) -> str:
    """The raster driver tells the board each line, and mixes the two pictures."""
    text = replace_once(text, '        rr16_md_gun_line(line);\n', '        rr16_md_gun_line(line);\n        rr_s32x_line_begin((unsigned)line, (unsigned)active_h);\n')
    text = replace_once(text, '        if (line < active_h) {\n            int dbl', '        rr_s32x_line_end();\n        if (line < active_h) {\n            int dbl')
    text = replace_once(text, '                sink(user, row, rowbuf, n);\n',
                           '                n = rr_s32x_row(line, rowbuf, rr_s32x_backdrop, n);\n                sink(user, row, rowbuf, n);\n')
    text += ('\nsize_t rr_s32x_bus_stack(const uint8_t *part)\n{\n    unsigned used[3];\n    memcpy(used, part, sizeof used);\n'
             '    return RR_MD_BUS_LIVE(RR_MD_LIVE_SIZE) used[0] * sizeof *rr_lazy_point + used[1] * sizeof *rr_lazy_instruction + used[2] * sizeof *rr_lazy_undo + 4;\n}\n')
    return '#include "s32x_md.h"\nextern uint8_t rr_s32x_backdrop[];\n' + text


# The address bits of the window's and the sprites' tables in each width, as the Mega Drive's own runtime writes them (megadrive_video.table_bases, checked there
# on authored tables). The 32X takes that text as it is; another one stops the conversion.
TABLES = ('(uint16_t)((REG_WINDOW_NT(v) & 0x3C) << 10)', '(uint16_t)((REG_WINDOW_NT(v) & 0x3E) << 10)',
          '(uint16_t)((REG_SPRITE_NT(v) & (MODE4_H40(v) ? 0x7E : 0x7F)) << 9)')


def check_tables(text: str) -> None:
    for wanted in TABLES:
        if text.count(wanted) != 1:
            raise ConversionError(f'The Mega Drive picture chip is not the one the 32X expects: {wanted}.')


def video(text: str) -> str:
    """Which points of the line no plane and no sprite covers."""
    check_tables(text)
    text = replace_once(text, '    if (!gvdp_display_enabled(v)) {\n        if (pillar > 0)', '    memset(rr_s32x_backdrop, 1, sizeof rr_s32x_backdrop);\n    if (!gvdp_display_enabled(v)) {\n        if (pillar > 0)')
    text = replace_once(text, '    int composed=content_start;\n',
                           '    for (int xo = content_start; xo < content_end; ++xo)\n'
                           '        rr_s32x_backdrop[xo] = !((plane_a[xo] | plane_b[xo]) & 0x40) && !s_spr_op[xo];\n    int composed=content_start;\n')
    return replace_once(text, 'int gvdp_render_scanline_latched(GVDP *v, int line, uint8_t *out,\n                                 uint16_t line_vs_a, uint16_t line_vs_b)\n{\n',
                           'uint8_t rr_s32x_backdrop[GVDP_MAX_WIDTH];\n'
                           'int gvdp_render_scanline_latched(GVDP *v, int line, uint8_t *out,\n                                 uint16_t line_vs_a, uint16_t line_vs_b)\n{\n')


def backend(text: str) -> str:
    """The host side: power, the counts of the 68000's code in the windows, the sound, the width and the report."""
    for old, new in (
        ('    machine_init(); rr16_md_ym_reset();', '    rr_s32x_power(rom,RR_MD_ROM_BYTES);\n    machine_init(); rr16_md_ym_reset();'),
        ('    reset_ok = cold_length && genesis_rb_load(cold_state, cold_length);\n',
         '    rr_s32x_power(feedback_rom,RR_MD_ROM_BYTES);\n    reset_ok = cold_length && genesis_rb_load(cold_state, cold_length);\n'),
        ('    if (pc < 0x400000u && (RR_MD_SEGA_MAPPER || pc < RR_MD_ROM_BYTES)) {\n', '    if (pc < 0xe00000u) {\n'),
        ('    int ok = genesis_sim_step(&in, &audio, &hooks);\n', '    int ok = genesis_sim_step(&in, &audio, &hooks);\n    rr_s32x_sound(fm,fn);\n'),
        ('int rr16_visible_width(void) { return (g_machine.vdp.reg[12] & 1) ? 320 : 256; }', 'int rr16_visible_width(void) { return rr_s32x_wide() || (g_machine.vdp.reg[12] & 1) ? 320 : 256; }'),
        ('    *size=4+core+sizeof(RrMdYmTimers)+gun+sizeof(RrMdCartState);\n', '    *size=4+core+sizeof(RrMdYmTimers)+gun+sizeof(RrMdCartState)+rr_s32x_state_size();\n'),
        ('    memcpy(data+4+core+sizeof(RrMdYmTimers)+gun,rr_md_cart_state(),sizeof(RrMdCartState));\n',
         '    memcpy(data+4+core+sizeof(RrMdYmTimers)+gun,rr_md_cart_state(),sizeof(RrMdCartState));\n    rr_s32x_state_save(data+*size-rr_s32x_state_size());\n'),
        ('    if (!data || size<4) return false;\n    uint32_t core; memcpy(&core,data,4);\n',
         '    if (!data || size<4+rr_s32x_state_size()) return false;\n    size-=rr_s32x_state_size();\n    if(!rr_s32x_state_valid(data+size))return false;\n    uint32_t core; memcpy(&core,data,4);\n'),
        ('    reset_ok=true; execution_fault=false;\n', '    rr_s32x_state_load(data+size);\n    reset_ok=true; execution_fault=false;\n'),
        ('    if (rr_feedback_enabled()) {\n', '    if (false) {\n'),                   # its rows are the Mega Drive's: a 32X game records none yet
        ('        if(rr_feedback_enabled() && rr_md_rom_fetch_offset', '        if(false && rr_md_rom_fetch_offset'),
        ('void rr16_report_details(FILE *file) {\n', 'void rr16_report_details(FILE *file) {\n    rr_s32x_report(file);\n'),
    ):
        text = replace_once(text, old, new)
    return '#include "s32x_md.h"\n' + text


def sound_processor(text: str) -> str:
    return replace_once(text, '    rr_feedback_note(RR_FB_MD_Z80,pc,mask,bytes,4);\n', '')


def adapter(text: str) -> str:
    """The host kit's table: the machine's own name and preferences, the snapshot and the digest with the adapter's, and the SH-2 in what the title and the menu call interpreted."""
    text = replace_once(text, '.ini_section = RR16_SECTION, .console_name = RR16_CONSOLE,', '.ini_section = L"Sega32X", .console_name = "Sega 32X",')
    text = replace_once(text, '.interpreted = rr16_interpreted,', '.interpreted = rr_s32x_interpreted,')
    text = replace_once(text, '.digest = rr16_md_digest,', '.digest = rr_s32x_digest,')
    text = replace_once(text, '.rewind = true,', '.rewind = false,')     # HOST_KIT D53: not offered on the 32X yet
    # The Mega Drive's late-join image is its half alone (no SH-2): the 32X gives none, the kit falls back to its snapshot.
    text = replace_once(text, '            .image_bound = rr16_md_image_bound, .image_save = rr16_md_image_save, .image_load = rr16_md_image_load,\n', '')
    # Precision (HOST_KIT G10) switches the Mega Drive's exact paths only: the row says so, never « everything exact ».
    text = replace_once(text, '.precision = precision,',
                        '.precision = precision, .precision_note = "Exact paths on the Mega Drive side; the SH-2 unchanged.",')
    return '#include "s32x_md.h"\n' + replace_once(
        text, '.snap_bound = rr16_md_snap_bound, .snap_save = rr16_md_snap_save,\n            .snap_load = rr16_md_snap_load,',
        '.snap_bound = rr_s32x_snap_bound, .snap_save = rr_s32x_snap_save,\n            .snap_load = rr_s32x_snap_load,')


def probe(text: str) -> str:
    """`--rollback-check`: every half second of a run without a window, some frames are taken back and replayed."""
    text = replace_once(text, '        else if (!strcmp(argv[i], "--reset-check")) reset_check = true;\n',
                        '        else if (!strcmp(argv[i], "--reset-check")) reset_check = true;\n        else if (!strcmp(argv[i], "--rollback-check")) rollback_check = true;\n')
    text = replace_once(text, '    bool ignore_load_error = false;\n', '    bool ignore_load_error = false, rollback_check = false;\n')
    text = replace_once(text, '        if (!rr16_frame(input, script_p2)) break;\n',
                        '        if (rollback_check && completed % 30 == 7 && !rr_s32x_rollback(input, script_p2)) { fprintf(stderr, "rollback: not the same at frame %u", completed); return 11; }\n'
                        '        if (!rr16_frame(input, script_p2)) break;\n')
    return '#include "s32x_md.h"\n' + text


def cmake(text: str, runs: list[str]) -> str:
    """The 32X's sources, before the block that gives the sources listed so far their cross-file optimization and their profile (console16_optimization): the translated SH-2 code
    is called from the runtime and calls it at every memory access, so it takes both; the 68000's and the Z80's translations do not."""
    sources = ['s32x_board.c', 's32x_md.c', 'sh2_runtime.c', 'sh2_onchip.c', *runs]
    turns = os.environ.get('RETRO_RECOMP_S32X_TURNS', '')              # a developer's way back to the order by turns (s32x_board.h)
    if turns.isdigit():
        text += f'\ntarget_compile_definitions(game PRIVATE RR_S32X_TURNS={int(turns)})\n'
    mark = '# Keep large cartridge translations in ordinary objects.'
    return replace_once(text, mark, 'file(GLOB SH2_CORE CONFIGURE_DEPENDS "sh2core/src/*.c")\ntarget_sources(game PRIVATE ' + ' '.join(sources) + ' ${SH2_CORE})\n'
                                    'target_include_directories(game PRIVATE sh2core/include sh2core/src)\n' + mark)


EDITS = (('native/genesis_bus.c', bus), ('native/glue.c', glue), ('engine/runner/fiber_compat.c', fibers), ('native/m68k_interp.c', interpreter), ('md_cart.inc', cartridge), ('steps/md_step_index.c', step_index),
         ('native/genesis_machine.c', machine), ('native/genesis_vdp.c', video), ('md_backend.c', backend), ('md_z80_runtime.c', sound_processor),
         ('hostkit/adapters/rrhk_md.c', adapter), ('console16_main.c', probe))


def apply(project: Path, runs: list[str] = ()) -> None:
    for name, edit in EDITS:
        path = project / name
        path.write_text(edit(path.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
    path = project / 'CMakeLists.txt'
    path.write_text(cmake(path.read_text(encoding='utf-8'), list(runs)), encoding='utf-8', newline='\n')
