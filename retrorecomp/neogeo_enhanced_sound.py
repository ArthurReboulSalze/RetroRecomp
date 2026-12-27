"""Enhanced mode keeps the time between two sound commands as the original 68000 left it. Neo Geo only.

Enhanced mode doubles the 68000 clock, so the code between two writes of the sound command (REG_SOUND) takes half the time the Z80
sound driver was written for. In Street Hoop the pair 22, 2 came 38 us apart instead of 75: the driver never answered and the game
stopped sending sound for the rest of the run (report 18). Blazing Star lost its music the same way, with 1.7 ms between its
commands 7 and 47 instead of 3.4. When a write follows another of the same frame by less than 12 ms (code between the writes, not a
wait for the frame), the Z80 and the YM2610 are first run until the command is twice as far from the previous one as the 68000 left
it, counted on the Z80's own clock from the previous delivery, so that a whole burst keeps the spacing it has at the original clock.
Nothing is kept from one frame to the next (the history is cleared when a frame starts: a state, a rollback and a replay see the
same; the clocks it moves are part of the saved state), and nothing changes at the original clock.

The Z80 is never more than one frame ahead, and the engine's buffer holds the sound of two frames: Geolith's own (one frame and 9 %)
overflowed on a long burst, which overwrote the sample count beside it and closed the game (Blazing Star, 27 December 2026).

The engine copy is staged by `neogeo_build.prepare_project`, which the machines that share the Geolith sources also hash. So the
patch is not in that file: the Neo Geo conversion wraps `prepare_project` from here (as `neogeo_conversion` names its steps without
editing `neogeo_build`), and only the Neo Geo stamp holds this text. Original work: MIT; the engine keeps its own terms."""
from __future__ import annotations

import functools
from pathlib import Path

MARK = 'rr_ng_sound_write_hook'
SOUND_BUFFER = 4096     # 16-bit words of one frame's sound, left and right: two frames are 3,755; native/neogeo_main.c's `audio` is as long

HOOK = '''/* Enhanced mode only (retrorecomp/neogeo_enhanced_sound.py): see there. Called at each write of REG_SOUND, before the latch. */
void rr_ng_sound_write_hook(void) {
    if (!oc) return;
    const uint64_t gap = rr_ng_sound_clock - rr_ng_sound_last;     /* 68000 clocks at 24 MHz = master clocks */
    const unsigned first = !rr_ng_sound_seen;
    rr_ng_sound_seen = 1;
    rr_ng_sound_last = rr_ng_sound_clock;
    if (!first && gap && gap < 288000u) {                           /* closer than 12 ms: code between the writes, not a frame wait */
        /* The Z80 sees this command 2 x gap after the previous one (the original 68000 took twice the master clocks over the same
         * code), counted from where the Z80 was when the previous one was delivered, so a burst keeps its whole spacing. */
        uint32_t target = rr_ng_sound_z + 2u * (uint32_t)gap;
        /* At most one frame ahead of the board: past it, the frame's sound would not fit its buffer (SOUND_BUFFER) and the carry to the
         * next frame (zcycs % MCYC_PER_FRAME) would lose time. The margin holds one Z80 instruction. */
        if (target > 2u * MCYC_PER_FRAME - 1024u) target = 2u * MCYC_PER_FRAME - 1024u;
        while (zcycs < target) {
            size_t scycs = geo_z80_run(1);
            zcycs += scycs * DIV_Z80;
            ymcycs += scycs;
            if (ymcycs >= DIV_YM2610) {
                ymcycs -= DIV_YM2610;
                ymsamps += geo_ymfm_exec();
            }
        }
    }
    rr_ng_sound_z = zcycs > mcycs ? zcycs : mcycs;
}

'''


def _replace(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f'Pinned Neo Geo source changed at {old[:65]!r}.')
    return source.replace(old, new, 1)


def patch_engine(engine: Path) -> None:
    """The hook in `geo.c`, its two call sites in `geo_m68k.c` and the sound buffer of `geo_ymfm.c`, in a staged engine copy (written
    again by every staging)."""
    from .pinned_text import write_changed
    geo = (engine / 'geo.c').read_text(encoding='utf-8')
    if MARK not in geo:
        geo = _replace(geo, 'static unsigned rr_ng_master_step(unsigned cpu_clocks) {',
                       'static uint64_t rr_ng_sound_clock, rr_ng_sound_last;\nstatic uint32_t rr_ng_sound_z;\nstatic unsigned rr_ng_sound_seen;\n\n'
                       'static unsigned rr_ng_master_step(unsigned cpu_clocks) {')
        geo = _replace(geo, '    mcycs += master;\n', '    mcycs += master;\n    rr_ng_sound_clock += cpu_clocks;\n')
        geo = _replace(geo, 'void geo_exec(void) {\n    while (mcycs < MCYC_PER_FRAME) {',
                       HOOK + 'void geo_exec(void) {\n    rr_ng_sound_seen = 0;\n    while (mcycs < MCYC_PER_FRAME) {')
        write_changed(engine / 'geo.c', geo)
    m68k = (engine / 'geo_m68k.c').read_text(encoding='utf-8')
    if MARK not in m68k:
        m68k = _replace(m68k, '#include "neogeo_reference.h"', '#include "neogeo_reference.h"\nvoid rr_ng_sound_write_hook(void);')
        m68k = _replace(m68k, '                ngsys.sound_code = value & 0xff;',
                        '                rr_ng_sound_write_hook();\n                ngsys.sound_code = value & 0xff;')
        m68k = _replace(m68k, '                ngsys.sound_code = (value >> 8) & 0xff; // Use the upper byte',
                        '                rr_ng_sound_write_hook();\n                ngsys.sound_code = (value >> 8) & 0xff; // Use the upper byte')
        write_changed(engine / 'geo_m68k.c', m68k)
    ymfm = (engine / 'geo_ymfm.c').read_text(encoding='utf-8')
    if (size := f'#define SIZE_YMBUF {SOUND_BUFFER}\n') not in ymfm:
        write_changed(engine / 'geo_ymfm.c', _replace(ymfm, '#define SIZE_YMBUF 2048\n', size))


def install(neogeo_build) -> None:
    """Wrap `neogeo_build.prepare_project` once per process: every Neo Geo staging gets the patch. No other machine calls it."""
    original = neogeo_build.prepare_project
    if getattr(original, '_enhanced_sound', False):
        return

    @functools.wraps(original)
    def staged(project, *args, **kwargs):
        original(project, *args, **kwargs)
        patch_engine(Path(project) / 'engine')

    staged._enhanced_sound = True
    neogeo_build.prepare_project = staged
