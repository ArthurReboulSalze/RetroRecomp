"""PSXRecomp, the engine of the PlayStation's second core: its pin, its tools, a player's BIOS as C.

PSXRecomp (RetroPortingToolKit, mstan) translates a disc's boot program and a BIOS to C ahead of time and links them with a PlayStation
runtime of its own (GPU, SPU, CD-ROM, MDEC, GTE). It is under the PolyForm Noncommercial License 1.0.0 with the additional permissions of
its PERMISSIONS.md (licenses/psxrecomp.md). A game is made by one core: our Beetle PSX core (GPL-2.0) is never built into a game of this
one, and `check_link_inputs` refuses the comparison front ends the engine carries (they are named after their emulators).

At the pin, the engine's own docs/PROVENANCE.md names code of its runtime that follows the source of Beetle PSX (one routine of spu.c « ported verbatim », the
cycle and instruction-cache model, mdec.c, cdrom.c): our games hold it, credited. What it says follows DuckStation (CC BY-NC-ND) is taken out of them (psxr_parts.py).
Whether a game may be published is psxr_gate.py's to say (`publication_bar`).

The engine is a git checkout at the pin, never written: none of its files is in this repository. Two files of ours follow its text and are under its
terms, with its author's permission: psxr_rows.h and psxr_precision.h (licenses/psxrecomp.md says what each follows). Our builds read a copy of it under
.build with `FIXES` applied, corrections to its code that are ours until upstream has them (docs/UPSTREAMS.md). What our portable tools need
besides is given from outside: the C++ standard headers it takes through others (`STD_HEADERS`, libc++ is stricter), two
SDL2 names (`SDL2_NAMES`), our static SDL2 and a static zlib. Its own dependencies (libchdr in its tree; libwebp's decoder) are fetched by
its build from the addresses and SHA-256 of its `third_party/deps.manifest`.

While machine_cores.py says that the core is developer only, `offered` is true only where a developer names a checkout (RETRO_RECOMP_PSXRECOMP).
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import threading
import time
from pathlib import Path

from . import psxr_parts
from .core import ConversionError
from .paths import ROOT

PSXRECOMP_REV = 'a7a8041eb18f6962dadd0dc36c76561c0d74777d'
DOWNLOAD_MB = 40                        # what a player's PC fetches of that revision, with its submodules and zlib (measured on 29 December 2026: 39)
PSXRECOMP_URL = 'https://github.com/RetroPortingToolKit/psxrecomp.git'
CHECKOUT = 'RETRO_RECOMP_PSXRECOMP'
# The submodules a game's build reads. The netplay ones (lib/recomp-net, lib/retcomm-rbengine) are switched off and never fetched.
SUBMODULES = 'external/shared-cores'
SUBMODULE_UPDATE = ('submodule', 'update', '--init', '--depth', '1', '--jobs', '8', SUBMODULES)        # nine small repositories, side by side
ZLIB = 'psx_zlib'                       # its row in the engine's own list of archives

# The engine's BIOS profile for each BIOS it knows, by the SHA-256 the profile pins: the 3.0 BIOS of each region, which are also this
# machine's preferred ones (psx_bios.PREFERRED). Another BIOS has no profile, so this core refuses it. The free OpenBIOS is `OPEN_BIOS`.
BIOS_PROFILES = {'9c0421858e217805f4abe18698afea8d5aa36ff0727eb8484944e00eb5e7eadb': 'SCPH5500',      # Japan
                 '11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef': 'SCPH5501',      # North America
                 '1faaa18fa820a0225e488d9f086296b8e6c46df739666093987ff7d8fd352c09': 'SCPH5552'}      # Europe (the SCPH-5502's image)
OPEN_BIOS = 'OpenBIOS'

STD_HEADERS = ('algorithm', 'array', 'atomic', 'cmath', 'condition_variable', 'cstdarg', 'cstdint', 'cstdio', 'cstdlib', 'cstring',
               'exception', 'functional', 'iomanip', 'iterator', 'limits', 'memory', 'mutex', 'optional', 'sstream', 'stdexcept',
               'string', 'system_error', 'thread', 'utility', 'vector')
SDL2_NAMES = {'SDL_LockSpinlock': 'SDL_AtomicLock', 'SDL_UnlockSpinlock': 'SDL_AtomicUnlock'}     # gl_postfx.inc says SDL3's names


def _by_rows(draw: str, when: str = '1', first: str = '', y: str = 'y', end: str = 'ex') -> str:
    """In a loop over the rows of a primitive, before the engine's loop over the points of one: the row drawn by ours, and the next one."""
    return ('#ifndef RR_REFERENCE\n' f'        if ({when}) {{\n' + (f'            {first}\n' if first else '')
            + f'            if (rr_row_limits(t, {y}, &sx, &{end})) {draw}\n            continue;\n        }}\n#endif\n')


def _whole(shade: str, light: str = '') -> str:
    """Before the engine's loop over the rows of a textured triangle, its vertices sorted: the triangle drawn whole by ours, when it can be."""
    vertices = ',\n            '.join(f'{{(float)u{i}, (float)v{i}, q{i}, (float)u{i} * q{i}, (float)v{i} * q{i}{light.format(i=i)}}}' for i in range(3))
    return ('#ifndef RR_REFERENCE\n    {\n        const RowTriangle in = {x0, y0, x1, y1, x2, y2, {\n            ' + vertices + '},\n            clut_x, clut_y, texpage};\n'
            f'        if (rr_triangle(t, &in, perspective, {shade})) return;\n    }}\n#endif\n')


# A branch of the card's shader beside the engine's nearest and bilinear: the 3-point filter of the other core's row, from its public description (the
# Nintendo 64's: the three texels of the triangle the point is in, weighed by its place in it). tools/psxr_card_selftest.py.
THREE_POINT = ''.join(f'    "{line}\\n"\n' for line in (
    '  } else if (fmode == 4) {      /* 3-point: the triangle of texels the point is in, not their square */',
    '    uv += vec2(u_shift);',
    '    ivec2 own = ivec2(floor(uv));',
    '    int is = fetch_texel(own.x, own.y);',
    '    if (is == 0) discard;',
    '    vec2 q = uv - vec2(0.5), f = fract(q); ivec2 a = ivec2(floor(q));',
    '    bool upper = f.x + f.y > 1.0;',
    '    int t0 = neighbour_texel(own, upper ? a + ivec2(1, 1) : a), t1 = neighbour_texel(own, a + ivec2(1, 0)), t2 = neighbour_texel(own, a + ivec2(0, 1));',
    '    vec3 w = upper ? vec3(f.x + f.y - 1.0, 1.0 - f.y, 1.0 - f.x) : vec3(1.0 - f.x - f.y, f.x, f.y);',
    "    w *= vec3(t0 != 0 ? 1.0 : 0.0, t1 != 0 ? 1.0 : 0.0, t2 != 0 ? 1.0 : 0.0);        /* a hole gives no colour, as in the engine's bilinear */",
    '    float whole = w.x + w.y + w.z;',
    '    rgb = whole > 0.0 ? (col5(t0) * w.x + col5(t1) * w.y + col5(t2) * w.z) / whole : col5(is);',
    '    stp = whole > 0.0 ? (dot(w, vec3(float((t0 >> 15) & 1), float((t1 >> 15) & 1), float((t2 >> 15) & 1))) * 2.0 >= whole ? 1 : 0) : (is >> 15) & 1;'))


# With several samples a point (MSAA, psxr_card.h) the engine's half-point shift is gone. A point takes the texel of its corner (a sixty-fourth inside it, as the engine
# does), like the console, when the triangle covers that corner; else the texel of a place that it covers: outside, the texture is another picture's. All the samples of a
# point may be covered and its corner not: thin black dashes in the background of Tekken 3 until 29 December 2026. `v_part` is the place of the point in its triangle,
# by its three vertices. No tolerance: the corner is never on an edge, and two hundredths of a point were enough for a dark one.
CORNER = ''.join(f'    "{line}\\n"\n' for line in (
    '  if (u_corner != 0.0) {',
    '    vec3 corner = v_part - (dFdx(v_part) + dFdy(v_part)) * u_corner;',
    '    if (any(lessThan(corner, vec3(-0.000001)))) uv = v_persp != 0 ? v_uv_in_p : v_uv_in;',
    '    else if (fmode == 0) uv -= (dx + dy) * u_corner;',
    '  }'))


# Our corrections to the engine: (its file, the SHA-256 of that file at the pin with LF line ends, ((a line number of it, our lines, which go
# after that line), ...)), one row per file. Our lines only: nothing of the engine's text is here. A file that is not the pin's stops the build, so that a new
# pin is looked at again. In order: the interpreter gave `ra` back to a load over the link of the `jal` that follows it. The shell of the
# SCPH-5501 and 5502 does that at 0x80047268 (`beq; lw ra; jal`), so its introduction lost 40 bytes of stack and stopped (22 December 2026).
# GetlocP said track 1, index 1 wherever the drive was when it was not playing: Tomb Raider II seeks into the gap before a track of music and
# waits for that track and index 0 before it plays it, so it stayed on a black screen (26 December 2026).
# BREAK in translated code was nothing but a comment: F1 2000, whose handler answers it, went into nowhere (1 January 2027). The last line of the interpreter takes in ours
# (native/psxr_machine/psxr_break.h), which runs that handler. The engine counts and logs such a BREAK since its #1268, after our pin, and still passes over it: the day it runs the
# handler itself, this line, that file and RR_OWN_BREAK (psxr_translated.h) go.
# The CPU picture's rows (native/psxr_machine/psxr_rows.h, one of `OURS`): only quicker, the same points (tools/psxr_speed_selftest.py).
# The count of translated instructions: only quicker, translated code keeps its own sum (psxr_translated.h).
# With the CPU and the card both drawing, a veil over a picture just sent was drawn twice by the card: it was given that picture after the CPU had
# drawn the veil in it (the review of 28 December 2026; tools/psxr_card_selftest.py). The last line of that file takes in ours, which gives our window the
# picture the card drew (native/psxr_machine/psxr_card.h); so does the last of gpu.c, for where the picture stands on the screen (psxr_display.h).
# PGXP asked inside translated code (native/psxr_machine/psxr_precision.h): only quicker, the same places (tools/psxr_speed/precision.c). The engine's file
# shows it its slots and says when it may. When its arithmetic mode comes on, all that was noted before is forgotten: that mode tells a slot without a place from
# a dead one, which ours do not. No game of ours turns it on.
PRECISION_MODE = '''#ifndef RR_REFERENCE
#undef pgxp_set_cpu_mode
extern "C" void pgxp_set_cpu_mode(int enabled) {
    const int before = s_cpu_mode;
    rr_engine_cpu_mode(enabled);
    if (s_cpu_mode && !before) pgxp_invalidate_all();
    rr_pgxp_follow();
}
#endif
'''
PRECISION_END = '''#ifndef RR_REFERENCE
#include <cstddef>
static_assert(sizeof(RrPlace) == sizeof(PGXPValue) && offsetof(RrPlace, y16) == offsetof(PGXPValue, y16) && offsetof(RrPlace, z) == offsetof(PGXPValue, z) &&
              offsetof(RrPlace, flags) == offsetof(PGXPValue, flags) && offsetof(RrPlace, value) == offsetof(PGXPValue, value) &&
              offsetof(RrPlace, gen) == offsetof(PGXPValue, gen) && PGXP_F_VX == 1 && PGXP_F_VY == 2, "psxr_precision.h");
extern "C" {
RrPgxp rr_pgxp;
RrPlace *const rr_places = (RrPlace *)s_gpr, *const rr_gte_places = (RrPlace *)s_gte, *const rr_control_places = (RrPlace *)s_gtc, *const rr_scratch_places = (RrPlace *)s_scratch;
}
static void rr_pgxp_follow(void) {
    rr_pgxp.gen = s_gen;
    rr_pgxp.ram = (RrPlace *)s_ram;
    rr_pgxp.quick = g_pgxp_active && s_ram && !s_cpu_mode && !s_source_tracking && !s_ck_depth;
}
#endif
'''
# In a match the memory card is the host's, in memory: the engine wrote its file after every save and made one where there was none.
# Before the line where the end of a seek forgets the place that was asked for (cdrom.c). With our rule for second answers (clean/psxr_drive.h) that end is still told when a Setloc
# came meanwhile, and that Setloc is for the next command.
KEPT_SETLOC = '        if (s_setloc_lba == drive_head_lba)         /* a Setloc sent during the seek stays, for the next command (Retro-Recomp) */\n'
# An answer of the drive is seen when its interrupt comes, and not before (cdrom.c). The engine fills the flags and holds the interrupt for CDROM_IRQ_PRESENT_DELAY: what a game read or
# acknowledged in between never had its interrupt. Resident Evil 2 empties the drive (PsyQ's CdFlush) at that moment and stayed black, its library waiting for the answer it had thrown away.
# On a console the flags are the interrupt's; of the rest PSX-SPX (cdromdrive.md) says: the response is there first, the busy bit ends, « the response can be read immediately », and the
# interrupt comes « 1000-6000 cycles later ». Ours is the careful choice, not the console's order: until the interrupt is due the flags, the response and the bit that says there is one
# show nothing, the command of a first answer is still busy, and an acknowledge leaves it all. Whatever a game waits for, it then finds the answer whole. No interrupt moves.
TOLD_TOGETHER = (
    (3180, '/* Retro-Recomp: an answer whose interrupt is not due yet: the game cannot see it. */\n'
           'static int rr_not_told(void) { return irq_flag && psx_cycle_count < cdrom_irq_present_due; }\n\n'),
    (3194, '        if (rr_not_told()) s &= (uint8_t)~(1 << 5);         /* seen with its interrupt, not before (Retro-Recomp) */\n'),
    (3199, '        if (rr_not_told() && (irq_flag == CDIRQ_ACK || irq_flag == CDIRQ_ERROR)) s |= (1 << 7);      /* busy until then: a game may read the response as soon as it is not (Retro-Recomp) */\n'),
    (3204, '        if (rr_not_told()) break;\n'),
    (3216, '        if (rr_not_told() && (index_reg & 1)) { ret = 0xE0; break; }\n'),
    (3287, '            if (rr_not_told()) val &= (uint8_t)~0x1Fu;      /* what was not seen is not acknowledged (Retro-Recomp) */\n'))
# The instruction right after a load still has the old value of the register, on the console and in the engine's interpreter (recompiler/src/code_generator.cpp). The translator holds
# back the loads it finds simple, and wrote the others at once: before a branch or a jump, before a second load of the same register, two such pairs in a row, LWL and LWR, the
# stack pointer. Tekken 3's drawing tests a value of the GTE that way, from the slot of the branch before (0x800374FC, 0x80037728). Here those of a block are held as well: the new
# value waits in rr_new_0 or rr_new_1 (two can wait at once, never two of one kind of address) while the next instruction runs.
AFTER_A_LOAD = (
    (77, '/* Retro-Recomp: LWL or LWR that completes the register just loaded: the console gives it the new value. */\n'
         'static bool rr_forwarded(uint32_t w, uint32_t r) { const uint32_t op = w >> 26; return (op == 0x22u || op == 0x26u) && ((w >> 16) & 31u) == r && ((w >> 21) & 31u) != r; }\n'
         '/* The register a load writes, LWL and LWR too; -1: no load. */\n'
         'static int rr_loaded(uint32_t w) { const uint32_t op = w >> 26, rt = (w >> 16) & 31u; return op == 0x22u || op == 0x26u ? (rt ? static_cast<int>(rt) : -1) : delayed_gpr_dest(w); }\n'
         '/* Whether the instruction after a load of r would see, or hand on, the difference. */\n'
         'static bool rr_minds(uint32_t w, uint32_t r) { return !rr_forwarded(w, r) && (insn_reads_gpr_cg(w, r) || rr_loaded(w) == static_cast<int>(r)); }\n'
         'static thread_local std::string rr_early;       /* the loads in a branch\'s slot that stay read too early */\n'),
    (2881, '    uint32_t rr_held = 0u, rr_held_dest = 0u;       /* Retro-Recomp: the load just before, whose value waits */\n'
           '    uint32_t rr_half = 0u;                          /* the first of LWL and LWR, just before: the register as it was is kept */\n'),
    (3083, '            const uint32_t rr_before = rr_held, rr_before_dest = rr_held_dest;\n'
           '            const bool rr_second = rr_half != 0u && rr_half + 4u == addr;\n'
           '            rr_held = 0u; rr_half = 0u;\n'
           '            {\n'
           '                const int rr_dest = rr_loaded(instr);\n'
           '                const auto rr_next = exe_.read_word(addr + 4u);\n'
           '                if (rr_dest > 0 && rr_next.has_value() && !(delayed_load_active && delayed_load_addr == addr) && rr_minds(*rr_next, static_cast<uint32_t>(rr_dest))) {\n'
           '                    if ((addr + 4u == exit_branch_addr || addr + 4u <= block.end_addr) && !extra_labels_.count(addr + 4u)) {\n'
           '                        rr_held = addr; rr_held_dest = static_cast<uint32_t>(rr_dest);\n'
           '                        if (precision_region_body_) ss << region_flush();\n'
           '                        precision_span.barrier();\n'
           '                        emitted = fmt::format("    {{ const uint32_t rr_was = cpu->gpr[{}];     /* a load the next instruction does not see yet */\\n", rr_dest) + emitted +\n'
           '                            fmt::format("\\n    rr_new_{} = cpu->gpr[{}]; cpu->gpr[{}] = {}; }}", (addr >> 2) & 1u, rr_dest, rr_dest,\n'
           '                                rr_second ? fmt::format("rr_new_{}", ((addr >> 2) & 1u) ^ 1u) : std::string("rr_was"));\n'
           '                    } else if (insn_reads_gpr_cg(*rr_next, static_cast<uint32_t>(rr_dest)) || insn_reads_gpr_cg(exe_.read_word(addr + 8u).value_or(0u), static_cast<uint32_t>(rr_dest))) {\n'
           '                        /* a label between the two: written in the C, where the conversion counts it (a second load of the register counts when it is read at once) */\n'
           '                        emitted += fmt::format("  /* Retro-Recomp: read too early: 0x{:08X} */", addr);\n'
           '                    }\n'
           '                } else if (rr_dest > 0 && rr_next.has_value() && !(delayed_load_active && delayed_load_addr == addr) && rr_forwarded(*rr_next, static_cast<uint32_t>(rr_dest)) &&\n'
           '                           addr + 4u <= block.end_addr && !extra_labels_.count(addr + 4u)) {\n'
           '                    rr_half = addr;\n'
           '                    emitted = fmt::format("    rr_new_{} = {};     /* the register before the first half of an unaligned load */\\n", (addr >> 2) & 1u,\n'
           '                        rr_second ? fmt::format("rr_new_{}", ((addr >> 2) & 1u) ^ 1u) : fmt::format("cpu->gpr[{}]", rr_dest)) + emitted;\n'
           '                }\n'
           '            }\n'),
    (3084, '            if (rr_before != 0u && rr_before + 4u == addr && !writes_gpr(instr, rr_before_dest))\n'
           '                ss << config_.indent << fmt::format("cpu->gpr[{}] = rr_new_{};  /* load-delay writeback */\\n", rr_before_dest, (rr_before >> 2) & 1u);\n'),
    (3182, '                const bool rr_slot_load = addr == block.start_addr && dsl_flush_at_.count(addr) != 0;      /* Retro-Recomp: a load in the slot of the branch before */\n'
           '                if (rr_slot_load) {\n'
           '                    if (precision_region_body_) ss << region_flush();\n'
           '                    ss << config_.indent << fmt::format("psx_dsl_cookie = dirty_ram_ld_delay_begin(cpu, 0x{:08X}u, 0x{:08X}u);\\n", runtime_pc(addr), instr);\n'
           '                }\n'),
    (3228, '                if (rr_slot_load)\n'
           '                    ss << config_.indent << fmt::format("dirty_ram_ld_delay_end(cpu, psx_dsl_cookie, 0x{:08X}u);\\n", instr);\n'
           '                if (rr_held != 0u && rr_held + 4u == addr && !writes_gpr(instr, rr_held_dest))      /* the link of a call wins */\n'
           '                    ss << config_.indent << fmt::format("cpu->gpr[{}] = rr_new_{};  /* load-delay writeback */\\n", rr_held_dest, (rr_held >> 2) & 1u);\n'
           '                rr_held = 0u;\n'),
    (4263, '    rr_early.clear();\n'),
    (4266, '        if (ex.type == ControlFlowType::JumpLink) {      /* the function called begins by reading what the slot loads: named, not held back */\n'
           '            const auto rr_slot = exe_.read_word(ex.address + 4u), rr_first = exe_.read_word(ex.target);\n'
           '            const int rr_dest = rr_slot.has_value() ? rr_loaded(*rr_slot) : -1;\n'
           '            if (rr_dest > 0 && rr_first.has_value() && insn_reads_gpr_cg(*rr_first, static_cast<uint32_t>(rr_dest)) && !rr_forwarded(*rr_first, static_cast<uint32_t>(rr_dest)))\n'
           '                rr_early += fmt::format("    /* Retro-Recomp: read too early: 0x{:08X} */\\n", ex.address + 4u);\n'
           '        }\n'),
    (4290, '                if (!rr_forwarded(*sw, site.rt) && (insn_reads_gpr_cg(*sw, site.rt) || insn_reads_gpr_cg(exe_.read_word(succ + 4u).value_or(0u), site.rt))) rr_early += fmt::format("    /* Retro-Recomp: read too early: 0x{:08X} */\\n", ds);\n'),
    (4307, '    out += rr_early;\n'
           '    out += "    uint32_t rr_new_0 = 0, rr_new_1 = 0; (void)rr_new_0; (void)rr_new_1;\\n";\n'),
    # a load in a branch's slot: LWL and LWR too, and a next instruction that is a branch or loads the same register
    *psxr_parts.lines(((4271, 4271, '        const int rt = rr_loaded(*dw);\n'), (4280, 4280, '            if (!sw.has_value() || !rr_minds(*sw, site.rt)) continue;\n'),
                       (4283, 4284, '                !(sop >= 0x14u && sop <= 0x17u) &&       /* a branch too: see rr_slot_load */\n'))))
# What AFTER_A_LOAD writes in the C where a load is still read too early (its address).
READ_TOO_EARLY = re.compile(r'/\* Retro-Recomp: read too early: 0x([0-9A-F]{8}) \*/')
FIXES = (
    ('recompiler/src/code_generator.cpp', '161091986a137fba26b82dc8194a906b4366da67a4ed2723e0674638601c75fb', AFTER_A_LOAD),
    ('runtime/src/dirty_ram_interp.c', '420fe7994c9942f385abebb3b905376319c0f7e38eaeec8795c50a8760a4d6d8', (
        (422, 'static int ld_instruction_writes(uint32_t, uint32_t);\n'),
        (472, '        /* A call that links into rt: its write comes after the load and wins. The load lands when the call\'s own delay slot\n'
              '         * starts, so it lands the link. */\n'
              '        const int links = op == 3u || (op == 0u && fn == 9u) || (op == 1u && ((insn >> 16) & 0x1eu) == 0x10u);\n'
              '        if (links && ld_instruction_writes(insn, s_ld_pend_rt)) s_ld_pend_val = pc + 8u;\n'),
        (4855, '#include "psxr_break.h"\n'))),
    ('runtime/src/cdrom.c', 'b49be7dca28819f4f1c5b8e0f899a2dde81479a0c0e03419d101619015cbd1fa', (
        (2577, '        /* Past the data track, sub-channel Q names the track under the pickup, playing or not, and its gap: index 0, with a time\n'
               '         * that runs down to the start of the track. */\n'
               '        if (!subq_replacements_active && lba > 0 && cdda_track_for_lba((uint32_t)lba) > 1) {\n'
               '            int part[6];\n'
               '            track = cdda_track_for_lba((uint32_t)lba);\n'
               '            track_lba = (int)iso_cdda_track_start_lba(iso_handle, track);\n'
               '            lba_to_msf(lba < track_lba ? track_lba - lba : lba - track_lba, 0, &part[0], &part[1], &part[2]);\n'
               '            lba_to_msf(lba, 150, &part[3], &part[4], &part[5]);\n'
               '            response_push(bin_to_bcd(track));\n'
               '            response_push(lba >= track_lba);\n'
               '            for (int i = 0; i < 6; ++i) response_push(bin_to_bcd(part[i]));\n'
               '            set_irq(CDIRQ_ACK);\n'
               '            break;\n'
               '        }\n'),
        (2860, KEPT_SETLOC),
        *TOLD_TOGETHER,
        # A sector that arrives in the small delay after an acknowledge waits for its end, as one that was there before: told at once, it took the place of the sector the game was
        # about to copy, or passed before the one that waited.
        *psxr_parts.lines(((3005, 3005, '        if (irq_flag == 0 && !pending_present_due) {\n'), (3013, 3013, '        } else if (irq_flag != 0 && dma_cdrom_transfer_active()) {\n'))))),
    ('runtime/src/traps.c', '1a45ae75612d5e77b91e4f602b1055f0e32b514accb933508d9bfd29c8d8d6a0', (
        (1051, '                /* The run that was saved took this check one call deep, where a switch of threads asked by the handler waits for the end\n'
               '                 * of the block. A game entry makes the check itself, at that depth; for any other code it is made here as if there. */\n'
               '                extern int psx_game_text_native_ok(uint32_t addr);\n'
               '                g_psx_dispatch_depth = 1;\n'
               '                if (!psx_game_text_native_ok(run_pc))\n'),
        (1055, '                g_psx_dispatch_depth = 0;\n'))),
    ('runtime/src/debug_server.c', '2f40155a4a69f37c04be08f031684030e0ade1bcf86ace716856260f218c709a', (      # a hidden run waits at its first frame, however fast the PC
        (10609, '        s_paused = s_pause_enabled && e[1] == \'h\';\n'),)),
    ('runtime/src/gpu_sw_renderer.c', 'e382ff0fbc0e9f27aedff576bdb3a7ce71fcf48b079d5a0ae2ac587c4483a799', (
        (777, '#ifndef RR_REFERENCE\n#include "psxr_rows.h"\n#endif\n'),
        (803, _by_rows('rr_plain_row(t, y, sx, ex, NULL, color);')),
        (910, _by_rows('rr_shaded_row(t, y, sx, ex, xa, span, ra, rb, ga, gb, ba, bb);', 'span > 0')),
        (989, _whole('g_raw_texture ? 0 : 1')),
        (1044, _by_rows('rr_row_for(texpage, perspective, g_raw_texture ? 0 : 1)(t, y, sx, ex, &in, clut_x, clut_y, texpage);', '!g_texture_filter',
                        'const RowIn in = {xa, span, ua, ub, va, vb, qa, qb, uqa, uqb, vqa, vqb, 0, 0, 0, 0, 0, 0};')),
        (1156, _whole('raw_texture ? 0 : 2', ', (float)r{i}, (float)g{i}, (float)b{i}')),
        (1223, _by_rows('rr_row_for(texpage, perspective, raw_texture ? 0 : 2)(t, y, sx, ex, &in, clut_x, clut_y, texpage);', '!g_texture_filter',
                        'const RowIn in = {xa, span, ua, ub, va, vb, qa, qb, uqa, uqb, vqa, vqb, ra, rb, ga, gb, ba, bb};')),
        (1322, _by_rows('rr_plain_row(t, py, sx, end, NULL, color);', '1', 'int end = ex + 1;', 'py', 'end')),
        (1378, _by_rows('rr_rect_row(t, py, sx, ex, x, u, tv, clut_x, clut_y, texpage);', '!g_texture_filter && s == 1',
                        'int sx = max_i(x, t->cx1), ex = min_i(x + w, t->cx2 + 1);', 'py')))),
    ('runtime/src/memcard.c', '53c51c4d7a08021c190e0f6ef1a602fd709c9417e942b53d0682d8d3d0480991', (
        (55, 'int rr_card_held;                        /* a match: the card stays in memory, its file is neither made nor written (psxr_match.inc) */\n'),
        (290, '            if (rr_card_held) { cards[i].present = 1; continue; }\n'),
        (383, '    if (rr_card_held) return;\n'))),
    ('runtime/include/psx_cyc.h', 'b39c927ad788d425d1e051ea2d40a3fdd401efaec5621b1de2f4cc9a15826566', (
        (95, '#ifdef RR_HELD_CHARGE                    /* read a second time by psxr_translated.h, for code that holds its sum back */\n#define RR_HELD_CHARGED\n'
               '    RR_HELD_CHARGE(cycles);\n    return;\n#endif\n'),)),
    ('runtime/src/execution_counts.c', 'b52783c66155a6c8598b59db56c7365fc58b2f5c3008abf580ee7ef599989301', (
        (6, '_Atomic(uint64_t) rr_native_instructions;       /* what translated code counted itself (psxr_translated.h) */\n'),
        (28, '    if (native_count) *native_count += atomic_load_explicit(&rr_native_instructions, memory_order_relaxed);\n'))),
    ('runtime/src/gpu_gl_renderer.c', 'b0fbd60bd045bd60d00d0380dfa373d62392b5059f424b2e5af7d444a12796a1', (
        (807, 'static int rr_card_samples;              /* more than 1: s_hr_fbo is ours, of that many samples, and s_hr_tex is what it gives (psxr_card.h) */\n'
              'static void rr_card_resolve(int x, int y, int w, int h);\nstatic void rr_card_line(int on);\n'),
        (2101, '    "noperspective centroid out vec2 v_uv_in; smooth centroid out vec2 v_uv_in_p; noperspective out vec3 v_part;\\n"\n'),
        (2113, '    "  v_uv_in = a_uv; v_uv_in_p = a_uv; int own = gl_VertexID % 3; v_part = vec3(own == 0, own == 1, own == 2);\\n"\n'),
        (2154, '    "noperspective centroid in vec2 v_uv_in; smooth centroid in vec2 v_uv_in_p; noperspective in vec3 v_part;\\n"\n'),
        (2179, '    "uniform float u_corner;\\n"\n'),
        (2370, CORNER),
        (2426, THREE_POINT),
        (3441, '    if (rr_card_samples > 1) rr_card_resolve(x, y, w, h);\n'),
        (5110, '        if (rr_card_samples > 1 && draw_mode == GL_LINES) rr_card_line(1);\n'),
        (5115, '        if (rr_card_samples > 1) rr_card_line(0);\n'),
        (5764, 'static int rr_cpu_drawn;                    /* triangles to come whose points the CPU has already drawn (rr_quad_for_cpu, psxr_card.h) */\n'),
        (5766, '    if (s_cpu_auth_dual) flush_cpu_upload();       /* the card is given a picture sent before this draw as it was before it */\n'
               '    if (rr_cpu_drawn) return 0;\n'),
        (5899, '    if (rr_cpu_drawn) --rr_cpu_drawn;\n'),
        (12805, '#include "psxr_card.h"\n'))),
    ('runtime/src/pgxp.cpp', '0fe37a86aab67f19beb06191d5565f3f142a1d012bf68a4372b872d8fb950a30', (
        (142, '#ifndef RR_REFERENCE\n#include "psxr_precision.h"\nstatic void rr_pgxp_follow(void);\n#else\n#define rr_pgxp_follow() ((void)0)\n#endif\n'),
        (214, '    rr_pgxp_follow();\n'),
        (244, '    rr_pgxp_follow();\n'),
        (269, '#ifndef RR_REFERENCE\n#define pgxp_set_cpu_mode rr_engine_cpu_mode\n#endif\n'),
        (270, PRECISION_MODE),
        (621, '#ifndef RR_REFERENCE\n    rr_pgxp.quick = 0;                         /* a pass notes what it changes: the engine\'s own way */\n#endif\n'),
        (2630, PRECISION_END))),
    ('runtime/src/gpu.c', '8d2a37b00917d536366c694836e0eded90525edb0482348fdb527af69d154404', (
        (6529, '            {   /* the CPU draws the rectangle that it draws without PGXP: the console\'s memory follows no option (psxr_card.h) */\n'
               '                extern void rr_quad_for_cpu(const int32_t vx[4], const int32_t vy[4], const int u[4], const int v[4], uint16_t cx, uint16_t cy, uint16_t page, int triangles);\n'
               '                rr_quad_for_cpu(vx, vy, u, v, clut_x, clut_y, tpage, !rej_a + !rej_b);\n            }\n'),
        (9641, '#include "psxr_display.h"\n'))),
    ('runtime/src/sio.c', '512666cecba09e6c8d330ec4e88740f94aefa971afa84f5d0e31e091407f2c3b', (
        (3861, '/* What a port answers the console with, for our check of a light gun (psxr_gun.inc). */\nvoid rr_port_answer(int slot, uint8_t out[8]) { pad_fill_status8(slot, out); }\n'),)),
)
FIXES = psxr_parts.joined(FIXES)                  # and what is taken out or written again
# Files of ours put beside the engine's in the copy our builds read: three its sources include, one given before each file of translated code.
TRANSLATED = 'runtime/include/psxr_translated.h'
OURS = {'runtime/src/psxr_rows.h': 'native/psxr_machine/psxr_rows.h', 'runtime/src/psxr_card.h': 'native/psxr_machine/psxr_card.h',
        'runtime/src/psxr_display.h': 'native/psxr_machine/psxr_display.h', 'runtime/src/psxr_break.h': 'native/psxr_machine/psxr_break.h',
        'runtime/include/psxr_precision.h': 'native/psxr_machine/psxr_precision.h', TRANSLATED: 'native/psxr_machine/psxr_translated.h', **psxr_parts.CLEAN}
# A developer's switch: the game is made with the engine's own way of everything we made quicker (each such change is left out under RR_REFERENCE).
REFERENCE = 'RETRO_RECOMP_PSXR_REFERENCE'


def checkout() -> Path:
    """The engine's checkout: the one RETRO_RECOMP_PSXRECOMP names (used as it is, never fetched), else `.deps/psxrecomp`."""
    return Path(os.environ.get(CHECKOUT) or ROOT / '.deps' / 'psxrecomp')


def _developer_only() -> bool:
    from .machine_cores import cores
    return next(core for core in cores('psx') if core.available == f'{__name__}:offered').developer_only


def unavailable() -> str:
    """Why this installation cannot make a game of this core, a sentence for the player; '' when it can. The two halves of the switch are asked together: a core offered while no
    game of it may be published would give a player a whole conversion and nothing at its end."""
    import platform
    from .paths import ASSETS
    if os.name != 'nt' or platform.machine().upper() not in ('AMD64', 'X86_64'):
        return 'PSXRecomp makes games on Windows (64-bit Intel or AMD) only for now: here, PlayStation games use Beetle PSX.'
    if not (ASSETS / 'native' / 'psxr_machine' / 'psxr_main.c').is_file():
        return "PSXRecomp's files are missing from this installation: PlayStation games use Beetle PSX."
    return '' if _developer_only() else publication_bar()


def offered() -> bool:
    """Whether this installation may show the core. While machine_cores.py declares it developer only, a developer has to name a checkout of the engine."""
    if _developer_only() and not (Path(os.environ.get(CHECKOUT) or '-') / 'runtime' / 'runtime.cmake').is_file():
        return False
    return not unavailable()


def download(path: Path, log: Path, emit=print) -> None:
    """The engine at its pin, without its history (a whole clone is 106 MB): made beside `path`, which appears whole or not at all, so a line cut in the middle leaves
    nothing half made. What has come so far is said every few seconds."""
    import shutil

    from .core import run
    from .updater import _make_writable
    made = path.with_name(path.name + '.part')
    if made.exists():
        shutil.rmtree(made, onexc=_make_writable)
    emit(f'PlayStation (PSXRecomp): downloading its engine, once: about {DOWNLOAD_MB} MB.')
    done = threading.Event()

    def tell():
        said = 0
        while not done.wait(5):
            size = 0
            for file in made.rglob('*'):
                try:
                    size += file.stat().st_size if '.git' in file.parts and file.is_file() else 0
                except OSError:                 # git renames its pack when it is whole
                    pass
            if size >> 20 > said:
                said = size >> 20
                emit(f'PlayStation (PSXRecomp): its engine, {min(said, DOWNLOAD_MB)} of about {DOWNLOAD_MB} MB.')
    teller = threading.Thread(target=tell, daemon=True, name='psxrecomp-download')
    teller.start()
    try:
        run(['git', 'init', '-q', made], log=log)
        for step in (('remote', 'add', 'origin', PSXRECOMP_URL), ('fetch', '--depth', '1', 'origin', PSXRECOMP_REV), ('checkout', '-q', '--detach', PSXRECOMP_REV), SUBMODULE_UPDATE):
            run(['git', '-C', made, *step], log=log, timeout=3600)
    finally:
        done.set()
        teller.join()
    for attempt in range(10):
        try:
            made.rename(path)
            return
        except PermissionError:         # an antivirus or the indexer still reads a file just written
            if attempt == 9:
                raise
            time.sleep(0.5)


def fetch(emit=print) -> Path:
    """The checkout at the pin with the submodules a game needs; one that RETRO_RECOMP_PSXRECOMP names must be at the pin already."""
    from .core import follow_pin, run, serialized_setup
    path = checkout()
    if os.environ.get(CHECKOUT):
        if not (path / 'runtime' / 'runtime.cmake').is_file():
            raise ConversionError(f'{path} ({CHECKOUT}) holds no PSXRecomp checkout.')
        head = run(['git', '-C', path, 'rev-parse', 'HEAD']).strip()
        if head != PSXRECOMP_REV:
            raise ConversionError(f'The PSXRecomp checkout {path} is at {head[:8]}, not at the pinned {PSXRECOMP_REV[:8]}.')
        return path

    def get():
        (ROOT / '.deps').mkdir(exist_ok=True)
        log = ROOT / '.deps' / 'setup.log'
        if not path.exists():
            download(path, log, emit)
        follow_pin(path, PSXRECOMP_URL, PSXRECOMP_REV, log, emit)
        run(['git', '-C', path, *SUBMODULE_UPDATE], log=log)
    serialized_setup(get)()
    return path


def archives(engine: Path) -> dict[str, tuple[str, str, str]]:
    """The engine's own list of the archives it may fetch: name -> (file, SHA-256, address)."""
    rows = {}
    for line in (engine / 'third_party' / 'deps.manifest').read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name, file, digest, url = line.split()
            rows[name] = (file, digest, url)
    return rows


def build_target(cmake, folder: Path, *targets: str, log: Path, timeout: int = 600) -> None:
    """`cmake --build`. CMake writes a long step as a .bat in UTF-8, and Windows reads it in the code page of the console: in a folder whose name has an
    accent, the engine's build did not find its own files (tried on 29 December 2026). There, it is started from a console set to UTF-8."""
    from .core import run
    from .platforms import build_jobs
    command = [str(part) for part in (cmake, '--build', folder, '--config', 'Release', '--target', *targets, '--parallel', build_jobs())]
    if os.name == 'nt' and not ''.join(command).isascii():
        started = Path(folder) / 'rr-build.cmd'
        words = ' '.join('"' + part.replace('%', '%%') + '"' for part in command)
        started.write_bytes(f'@chcp 65001 >nul\r\n@{words}\r\n'.encode('utf-8'))
        command = [str(started)]
    run(command, log=log, timeout=timeout)


def cache() -> Path:
    """What every game of this core shares: the engine's tools, zlib, the BIOS as C, the archives its build fetches."""
    from . import toolchain
    return ROOT / '.build' / 'psxr' / f'engine-{PSXRECOMP_REV[:12]}{toolchain.suffix()}'


def revision() -> str:
    """What our builds of the engine are made from: the pin, our corrections, our files beside its own and the headers we force."""
    ours = [(name, hashlib.sha256(_ours(file)).hexdigest()) for name, file in sorted(OURS.items())]
    return f'{PSXRECOMP_REV}-{hashlib.sha256(repr((FIXES, STD_HEADERS, ours)).encode()).hexdigest()[:12]}'


def _ours(file: str) -> bytes:
    from .paths import ASSETS
    return (ASSETS / file).read_bytes()


def corrected(name: str, text: str) -> str:
    """One file of the engine with our corrections to it."""
    for file, digest, added in FIXES:
        if file == name:
            if hashlib.sha256(text.encode('utf-8')).hexdigest() != digest:
                raise ConversionError(f'PSXRecomp: {name} is not the file of the pin {PSXRECOMP_REV[:8]} that our correction to it was written for.')
            lines = text.splitlines(keepends=True)
            for line, ours in sorted(added, reverse=True):
                lines.insert(line, ours)
            text = ''.join(lines)
    return text


def source(engine: Path, emit=print) -> Path:
    """The copy of the checkout our builds read, with our corrections, made once for the pin and them."""
    import shutil
    held = cache() / 'source'
    if not _built(held / 'rr-built.txt', revision()):
        emit('PlayStation (PSXRecomp): copying the engine, with our corrections to it, once.')
        shutil.rmtree(held, ignore_errors=True)
        shutil.copytree(engine, held, ignore=lambda folder, names: {'.git'} & set(names))
        for name in sorted(file for file, _, _ in FIXES):
            text = (engine / name).read_bytes().decode('utf-8').replace('\r\n', '\n')
            (held / name).write_text(corrected(name, text), encoding='utf-8', newline='\n')
        for name, file in OURS.items():
            (held / name).parent.mkdir(parents=True, exist_ok=True)
            (held / name).write_bytes(_ours(file))
        (held / 'rr-built.txt').write_text(revision() + '\n', encoding='ascii')
    return held


def headers_file(folder: Path) -> Path:
    """The forced C++ include of our builds."""
    from .conversion_common import write_if_changed
    target = folder / 'rr_std.h'
    folder.mkdir(parents=True, exist_ok=True)
    write_if_changed(target, ('#pragma once\n/* The standard headers PSXRecomp takes through others; libc++ does not include them there. */\n'
                              + ''.join(f'#include <{name}>\n' for name in STD_HEADERS)).encode('ascii'))
    return target


def cmake_values(folder: Path) -> list[str]:
    """What each of our builds of the engine is configured with: our compiler, the forced headers, the static zlib, the shared archives."""
    from .platforms import cmake_target_args
    held = cache()
    return [*cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_TESTING=OFF',
            f'-DCMAKE_CXX_FLAGS=-include "{headers_file(folder).as_posix()}"',
            f'-DZLIB_INCLUDE_DIR={(held / "zlib" / "include").as_posix()}', f'-DZLIB_LIBRARY={(held / "zlib" / "lib" / "libz.a").as_posix()}',
            f'-DZLIB_ROOT={(held / "zlib").as_posix()}']


def _built(marker: Path, key: str) -> bool:
    try:
        return marker.read_text(encoding='ascii').strip() == key
    except OSError:
        return False


def zlib(engine: Path, emit=print) -> Path:
    """The static zlib of the engine's own pin, built once from its archive (SHA-256 checked)."""
    import shutil
    import urllib.request
    import tarfile
    from .core import run, toolchain
    from .platforms import cmake_target_args
    held = cache()
    target = held / 'zlib'
    file, digest, url = archives(engine)[ZLIB]
    if _built(target / 'rr-built.txt', digest):
        return target
    archive = engine / 'third_party' / file
    if not archive.is_file():
        archive = held / file
    held.mkdir(parents=True, exist_ok=True)
    if not archive.is_file():
        emit(f'PlayStation (PSXRecomp): fetching {file}.')
        with urllib.request.urlopen(url, timeout=120) as response:
            archive.write_bytes(response.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        if archive.parent == held:
            archive.unlink()            # ours: a cut transfer is fetched again at the next run
        raise ConversionError(f'{archive.name} is not the archive PSXRecomp pins.')
    source, build = held / 'zlib-source', held / 'zlib-build'
    for folder in (source, build, target):
        shutil.rmtree(folder, ignore_errors=True)
    with tarfile.open(archive) as packed:
        packed.extractall(source, filter='data')
    cmake, generator = toolchain()
    log = held / 'zlib.log'
    run([cmake, '-S', next(source.iterdir()), '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release',
         f'-DCMAKE_INSTALL_PREFIX={target.as_posix()}'], log=log)
    build_target(cmake, build, 'install', log=log)
    static = next((path for path in (target / 'lib' / 'libzlibstatic.a', target / 'lib' / 'libz.a') if path.is_file()), None)
    if static is None:
        raise ConversionError('zlib was built without its static library.')
    if static.name != 'libz.a':
        shutil.copyfile(static, target / 'lib' / 'libz.a')
    (target / 'rr-built.txt').write_text(digest + '\n', encoding='ascii')
    return target


def tools(emit=print) -> tuple[Path, Path]:
    """(our copy of the engine, the build folder of its two translators, psxrecomp-game and psxrecomp-bios), made once for the compiler."""
    from .core import run, toolchain
    from .library import entry_lock
    engine = fetch(emit)
    held = cache()
    build, key = held / 'tools', revision()
    with entry_lock(held, timeout=3600):
        engine = source(engine, emit)
        zlib(engine, emit)
        if not _built(build / 'rr-built.txt', key):
            emit('PlayStation (PSXRecomp): building the translators of the engine, once.')
            cmake, generator = toolchain()
            log = held / 'tools.log'
            run([cmake, '-S', engine / 'recompiler', '-B', build, '-G', generator, *cmake_values(held)], log=log, timeout=1200)
            build_target(cmake, build, 'psxrecomp-game', 'psxrecomp-bios', log=log, timeout=3600)
            (build / 'rr-built.txt').write_text(key + '\n', encoding='ascii')
    return engine, build


def tool(build: Path, name: str) -> Path:
    from .platforms import build_executable
    return build_executable(build, name)


def bios_profile(bios) -> str:
    """The engine's profile of the player's BIOS (`psx_bios.Bios`; None is the free one: `psx_bios.choose` returns
    retail images only). A BIOS without a profile is refused by name."""
    if bios is None:
        return OPEN_BIOS
    name = BIOS_PROFILES.get(bios.sha256)
    if name is None:
        raise ConversionError(f'PSXRecomp cannot use the BIOS {bios.path.name} ({bios.model} v{bios.version}): it knows SCPH-5500, SCPH-5501 and '
                              'SCPH-5502 (version 3.0), and the free OpenBIOS (no BIOS option).')
    return name


def bios_code(engine: Path, build: Path, bios, emit=print) -> Path:
    """The folder of the BIOS translated to C, with the free one beside it (the engine's runtime names it first), made once per BIOS. The
    player's file is read where it is. The engine's own fingerprint is written beside, so that its build takes the files as they are."""
    from .core import run, toolchain
    from .library import entry_lock
    held = cache()
    name = bios_profile(bios)
    folder = held / f'bios-{name}'
    stems = [OPEN_BIOS] if name == OPEN_BIOS else [OPEN_BIOS, name]
    with entry_lock(held / 'bios', timeout=1200):
        if _built(folder / 'rr-built.txt', revision()):
            return folder
        folder.mkdir(parents=True, exist_ok=True)
        cmake, _ = toolchain()
        log = held / 'bios.log'
        for stem in stems:
            profile = engine / 'bios' / f'{stem}.toml'
            image = engine / 'bios' / 'openbios.bin' if stem == OPEN_BIOS else bios.path
            emit(f'PlayStation (PSXRecomp): translating the BIOS ({"OpenBIOS" if stem == OPEN_BIOS else bios.model}) to C.')
            run([tool(build, 'psxrecomp-bios'), '--config', profile, '--rom', image, '--out-dir', folder], cwd=engine, log=log)
            stamp = run([cmake, f'-DROOT={engine.as_posix()}', f'-DPROFILE={profile.as_posix()}',
                         f'-DRECOMP_SHARED_CORE_ROOT={(engine / SUBMODULES).as_posix()}', '-P',
                         engine / 'tools' / 'bios_emitter_fingerprint.cmake'], cwd=engine, log=log)
            (folder / f'{stem}.emitter.sha').write_text(stamp.strip() + '\n', encoding='ascii', newline='\n')
        (folder / 'rr-built.txt').write_text(revision() + '\n', encoding='ascii')
    return folder


def publication_bar() -> str:
    """Why no game of this core may be published, whatever it can do; '' when nothing in its licences stands in the way."""
    from . import psxr_gate
    if psxr_gate.PROVENANCE_CLEARED == PSXRECOMP_REV:
        return ''
    return ('PSXRecomp\'s own docs/PROVENANCE.md names parts of its runtime that follow another emulator\'s source: no game of this core is published before that is settled '
            'for this revision.')


def link_inputs(ninja: str, target: str) -> set[str]:
    """Every file the build of `target` is made from, through its objects and libraries, as the Ninja file `ninja` (its text) names them."""
    made = {}
    for line in ninja.replace('$\n', ' ').splitlines():
        if line.startswith('build '):
            outputs, _, inputs = line[6:].replace('$:', '\0').partition(':')
            words = [[word.replace('\0', ':').replace('\1', ' ') for word in part.replace('$ ', '\1').split()] for part in (outputs, inputs)]
            used = words[1][1:]                                             # after the rule
            used = used[:used.index('||')] if '||' in used else used          # what only has to be there first is not in the result
            for output in words[0]:
                made[output] = [word for word in used if word != '|']
    found, left = set(), [target]
    while left:
        for name in made.get(left.pop(), ()):
            if name not in found:
                found.add(name)
                left.append(name)
    return found


def check_link_inputs(ninja: Path, target: str) -> None:
    """Refuse a build of `target` with a file or a folder named after an emulator the engine is compared with (its front ends for Beetle PSX
    and DuckStation are in its tree), or that names none of the engine's files. It reads names only: code that follows an emulator's source
    inside a file of the engine's own is `publication_bar`'s matter."""
    names = link_inputs(ninja.read_text(encoding='utf-8', errors='replace'), target)
    if not names:
        raise ConversionError(f'PSXRecomp: {ninja} does not say what {target} is made from.')
    root = ROOT.as_posix().casefold()
    foreign = set()
    for name in names:
        inside = name.replace('\\', '/').casefold().replace(root, '').replace(root.replace(':', '_', 1), '')
        if any(word in part and not part.startswith('duckstation_texture_pack.')            # its own reader of a file format
               for part in inside.split('/') for word in ('beetle', 'mednafen', 'duckstation')):
            foreign.add(name.rsplit('/', 1)[-1])
    if foreign:
        raise ConversionError('PSXRecomp: a comparison emulator is among the sources of the game: ' + ', '.join(sorted(foreign)))


def check_player_build(ninja: Path) -> None:
    """Refuse a build for a player that has the engine's debug server or its diagnostic rings, or that does not say: read in what the
    compiler is given, since the engine ignores the words of a target in every mode but `release` (runtime/psx_diagnostics_policy.cmake)."""
    text = ninja.read_text(encoding='utf-8', errors='replace')
    for name in ('PSX_HAS_TCP_DEBUG', 'PSX_HAS_DIAGNOSTIC_RINGS'):
        if set(re.findall(rf'-D{name}=(\w+)', text)) != {'0'}:
            raise ConversionError(f"PSXRecomp: the game a player opens would have the engine's diagnostics ({name} is not 0 everywhere).")


# What a game of this core says about its parts, in order: (title, file of the engine). Its own terms first, then those of the parts its build
# links (the shared cores that are only MIT follow one text), read at the pin: a file that is no longer there stops the build.
LICENCES = (
    ('PSXRecomp: PolyForm Noncommercial License 1.0.0', 'LICENSE'),
    ('PSXRecomp: additional permissions', 'PERMISSIONS.md'),
    ('PSXRecomp: third-party attribution', 'THIRD_PARTY_ATTRIBUTION.md'),
    ('recomp-image-core', 'external/shared-cores/recomp-image-core/LICENSE'),
    ('recomp-image-core: whose terms cover what', 'external/shared-cores/recomp-image-core/LICENSE-SCOPE.md'),
    ('recomp-presentation-core', 'external/shared-cores/recomp-presentation-core/LICENSE'),
    ('recomp-audio-core; also mips-, input-, persistence-, diagnostics- and mod-core', 'external/shared-cores/recomp-audio-core/LICENSE'),
    ('OpenBIOS', 'bios/OpenBIOS.LICENSE'),
    ('libchdr, with Zstandard, LZMA and miniz', 'runtime/licenses/libchdr-NOTICES.txt'),
    ('bzip2', 'runtime/licenses/bzip2-NOTICES.txt'),
    ('libwebp', 'runtime/licenses/libwebp-NOTICES.txt'),
    ('stb_image', 'runtime/licenses/stb_image-NOTICES.txt'),
    ('json11', 'runtime/licenses/json11-LICENSE.txt'),
    ('toml11', 'runtime/licenses/toml11-NOTICES.txt'),
    ('xxHash', 'runtime/licenses/xxhash-NOTICES.txt'),
    ('FidelityFX FSR 1', 'runtime/licenses/FidelityFX-FSR1-LICENSE.txt'),
    ('font8x8', 'tools/release/licenses/static/font8x8-NOTICE.txt'),
    ('fmt', 'tools/release/licenses/static/fmt-LICENSE.rst'))
GAME_PAGE = 'licenses/psxrecomp-game.md'                                                 # what a player reads first
# What our build adds to the engine's: its libraries, then the host kit's filters, screen looks and font (MIT, CC0 or public domain, all of them).
OUR_PARTS = ('licenses/zlib.md', 'licenses/SDL2.md', 'licenses/llvm-mingw.md', 'licenses/xbr.md', 'licenses/crt-lottes.md', 'licenses/misc-fixed.md')
NOTICE_RESOURCE = 203                                                                    # where every machine's game keeps this text


def notices(engine: Path) -> str:
    """The whole notice text of a game of this core. It is not the machine's (`notices.notice_text`): that one names Beetle PSX, which a game
    of this core does not hold."""
    from .notices import HEADER, OWN_LICENCE
    from .paths import ASSETS

    def section(title, path):
        try:
            return f'## {title}\n\n' + path.read_text(encoding='utf-8').strip()
        except OSError as error:
            raise ConversionError(f'PSXRecomp: the licence text {path} is missing, no game is built without it.') from error
    return '\n\n'.join((HEADER.format(name='Sony PlayStation, PSXRecomp core'), (ASSETS / GAME_PAGE).read_text(encoding='utf-8').strip(),
                        *(section(title, engine / name) for title, name in LICENCES),
                        section('Retro-Recomp', ASSETS / OWN_LICENCE),
                        *(section(name.removeprefix('licenses/').removesuffix('.md'), ASSETS / name) for name in OUR_PARTS))) + '\n'
