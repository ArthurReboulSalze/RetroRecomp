"""The parts of PSXRecomp that our games do not hold: taken out, or written again by us (29 December 2026, on the maintainer's word).

The engine's authors say that some passages of their runtime follow the source of another emulator, DuckStation, whose licence allows no modified copy, and that they are to
be replaced (their docs/PROVENANCE.md, their issue 443). A game of ours is built without them. The engine's checkout is never changed: our copy of it, in the build folder, gets a
`#if 0` before each of these passages and an `#endif` after it, with our own lines behind (psxr_engine.FIXES does the insertion). Nothing of the passages is here, only their place.

Two kinds. **Not needed:** no game of ours ran them: a drawing function that nothing calls, and what PGXP can do beyond placing the points (a cache by position, a depth buffer with its
seams, culling by the precise place), all switched off in our builds. **Written again:** `native/psxr_machine/clean/`, six headers under Retro-Recomp's licence (MIT), each made from a
contract and the public hardware documentation (PSX-SPX) by a writer who saw neither the old passage nor any emulator's source. What each rests on is in its first lines, and
tools/psxr_clean_selftest.py runs their tests. What follows Beetle PSX's source, by the same page, stays as its authors made it: licenses/psxrecomp.md says so."""
from __future__ import annotations

CLEAN = {'runtime/src/psxr_edges.h': 'native/psxr_machine/clean/psxr_edges.h', 'runtime/include/psxr_scanout.h': 'native/psxr_machine/clean/psxr_scanout.h',
         'runtime/src/psxr_drive.h': 'native/psxr_machine/clean/psxr_drive.h', 'runtime/src/psxr_notice.h': 'native/psxr_machine/clean/psxr_notice.h',
         'runtime/src/psxr_voice.h': 'native/psxr_machine/clean/psxr_voice.h',
         'runtime/src/psxr_polyline.h': 'native/psxr_machine/clean/psxr_polyline.h'}

# (the engine's file, its SHA-256 at the pin with LF line ends, ((first line taken out, last one, what we put in its place), or (a line, what goes after it), ...)).
TAKEN_OUT = (
    ('runtime/src/gpu.c', '8d2a37b00917d536366c694836e0eded90525edb0482348fdb527af69d154404', (
        (13, '#include "psxr_polyline.h"\n'), (5891, 5901, ''), (5993, 6074, ''),                     # a triangle drawn by nobody: gpu_sw_renderer.c draws them all
        (8866, 8866, '        if (rr_polyline_ends((uint32_t)polyline_has_prev, val)) {\n'),
        (8906, 8906, '            if (rr_polyline_ends(polyline_has_prev == 3 ? 2u : 1u, val)) {\n'))),
    ('runtime/src/gpu_sw_edges.h', 'd4cb2dc0709d0ab9f2767916ad07ec5976493daa8e0953dca5de40a444188fdc', (
        (6, 41, '#include "psxr_edges.h"\n'
                'static inline void psx_triangle_edges_at_y(int x0, int y0, int x1, int y1, int x2, int y2, int y, int *along, int *beside) {\n'
                '    int32_t a, b;\n    rr_triangle_row(x0, y0, x1, y1, x2, y2, y, &a, &b);\n    *along = a;\n    *beside = b;\n}\n'),)),
    ('runtime/include/display_scanout.h', '97ff1c4042e918dd9816d8eecbfc1d34ffa0ef7f8f5860ff0c1d140075db4e40', (
        (61, 93, '#include "psxr_scanout.h"\n'
                 'static inline PsxDisplayVerticalLayout psx_display_vertical_layout(int pal, uint32_t raw_y1, uint32_t raw_y2) {\n'
                 '    const RrScanout shown = rr_scanout_lines(pal, raw_y1, raw_y2);\n    PsxDisplayVerticalLayout out;\n'
                 '    out.canvas_height = shown.canvas_height;\n    out.canvas_origin_y = shown.canvas_origin_y;\n    out.source_skip_y = shown.source_skip_y;\n'
                 '    out.source_height = shown.source_height;\n    out.offset_y = shown.offset_y;\n    out.range_set = shown.range_set;\n    out.valid = shown.valid;\n    return out;\n}\n'),)),
    ('runtime/src/cdrom.c', 'b49be7dca28819f4f1c5b8e0f899a2dde81479a0c0e03419d101619015cbd1fa', (
        (1627, 1627, '#include "psxr_drive.h"\n#include "psxr_notice.h"\n#define CDROM_PEND_PRESENT_DELAY rr_drive_next_sector_delay()\n'),
        (1666, 1669, '    if (!rr_drive_read_goes_on(reading, setloc_pending, s_setloc_lba, msf_to_lba(read_min, read_sec, read_sect) - (pending_dataready != 0))) return 0;       /* a sector still to be told comes first */\n'),
        (2317, 2320, '    if (pending.pending && rr_drive_drops_answer((uint8_t)pending.cmd, cmd)) pending.pending = 0;\n'),
        (3304, 3305, '            if (had_active_irq) rr_notice_acknowledged(&pending_present_due, psx_cycle_count, CDROM_PEND_PRESENT_DELAY, 1, irq_flag != 0);       /* a write that acknowledges nothing leaves the delay as it is; also for a sector that comes meanwhile */\n'),
        (3351, 3354, '    { const uint32_t d = rr_notice_wait(pending_present_due, psx_cycle_count); if (d < best) best = d; }\n'),
        (3376, 3380, '    { const uint32_t d = rr_notice_wait(pending_present_due, psx_cycle_count); if (d < best) best = d ? d : 1u; }\n'),
        (3419, 3423, '    if (psx_cycle_count >= pending_present_due && rr_notice_due(&pending_present_due, psx_cycle_count, pending_dataready, irq_flag != 0)) present_pending_dataready();\n'))),
    ('runtime/src/spu.c', '5f8e53cf4fbf1abe1024ccfa393f906ec1330178d327492fbef16de3686722fa', (
        (33, '#include "psxr_voice.h"\n'),
        (1069, 1070, '        v->cur_addr = rr_voice_block((uint16_t)voice_reg(i, 3));\n        v->repeat_addr = rr_voice_block((uint16_t)voice_reg(i, 7));\n'),
        (1108, 1109, '    v->cur_addr = rr_voice_block(regs[3]);\n    v->repeat_addr = rr_voice_block(regs[7]);\n'),
        (1799, 1801, '                voices[v].repeat_addr = rr_voice_block((uint16_t)value);\n'))),
    ('runtime/src/gte.cpp', '577d43c91bd53098943bf90893449b30f3acd88f1cdc458d1c2e391a10455db6', (      # PGXP's cache by position, and its culling
        (224, 242, 'struct GeomVertex { uint32_t none; };         /* the cache is never made: s_geom_cache stays null */\n#define GEOM_CACHE_SIZE 8u\n'),
        (333, 341, ''), (351, 355, ''),
        (380, 404, 'static int gte_geometry_correction_lookup_impl(uint32_t, int32_t *, int32_t *, int) { return 0; }\n'),
        (489, 514, 'static inline void geom_note(uint32_t, int64_t, int64_t) {}\n'),
        (1473, 1494, ''), (2893, 2910, ''))),
    ('runtime/src/pgxp.cpp', '0fe37a86aab67f19beb06191d5565f3f142a1d012bf68a4372b872d8fb950a30', (
        (2250, 2273, 'extern "C" int pgxp_gte_nclip_precise(const uint32_t *, int64_t *) { return 0; }\n'),)),
    ('runtime/src/gpu_gl_renderer.c', 'b0fbd60bd045bd60d00d0380dfa373d62392b5059f424b2e5af7d444a12796a1', (        # PGXP's depth buffer and seams
        (862, 862, 'static float   s_pgxp_depth_threshold;\n'),
        (4791, 4808, 'static int pgxp_tri_depth_mode(int semi) { (void)semi; return 0; }\n'),
        (4831, 4870, 'static void depth_before_tri(void) {}\n'), (4872, 4974, ''), (5183, 5192, ''), (5363, 5379, ''),
        (5752, 5753, ''), (5866, 5866, ''), (8182, 8184, ''))),
)


def lines(passages) -> tuple:
    """The lines to insert for the passages of one file, as psxr_engine.FIXES has them: (after which line, ours)."""
    return tuple(line for passage in passages for line in (
        (passage,) if len(passage) == 2 else ((passage[0] - 1, '#if 0     /* not in our games: Retro-Recomp, psxr_parts.py */\n'), (passage[1], '#endif\n' + passage[2]))))


def joined(fixes: tuple) -> tuple:
    """`fixes` with these, one row a file."""
    rows = {name: (digest, added) for name, digest, added in fixes}
    for name, digest, passages in TAKEN_OUT:
        before, added = rows.get(name, (digest, ()))
        if before != digest:
            raise ValueError(f'{name}: two pins')
        rows[name] = (digest, (*added, *lines(passages)))
    return tuple((name, digest, added) for name, (digest, added) in rows.items())
