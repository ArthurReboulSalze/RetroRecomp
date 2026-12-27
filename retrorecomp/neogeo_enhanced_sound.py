"""Enhanced mode keeps the time between two sound commands as the original 68000 left it. Neo Geo only.

Enhanced mode doubles the 68000 clock, so the code between two writes of the sound command (REG_SOUND) takes half the time the Z80
sound driver was written for. In Street Hoop the pair 22, 2 came 38 us apart instead of 75: the driver never answered and the game
stopped sending sound for the rest of the run (report 18). Blazing Star lost its music the same way, with 1.7 ms between its
commands 7 and 47 instead of 3.4. So a command is delivered twice as far from the previous one as the 68000 left it, up to 12 ms
(SPACING: past it the 68000 waited for the frame, which lasts the same in both modes): the Z80 and the YM2610 are first run that far
ahead of the board. A burst keeps its spacing whole, because the lead of a command is counted from the lead of the one before it; a
longer wait gives the lead back.

Since 1.15.7 this also holds when a frame ends between the two commands. The history used to be cleared there: the second command of
such a pair replaced the first before the Z80, still ahead, had read it (Blazing Star's music with NeoFree BIOS). The history is two
numbers, the 68000 clocks since the last command and the lead that command had; they are part of the saved state
(`rr_ng_board_extra_save`, native/neogeo_code_view.inc), zero when they can no longer matter and at the original clock, so that a quick
state, a rollback and a match see the same. Nothing changes at the original clock.

The Z80 is never more than one frame ahead, and the engine's buffer holds the sound of two frames: Geolith's own (one frame and 9 %)
overflowed on a long burst, which overwrote the sample count beside it and closed the game (Blazing Star, 27 December 2026). A burst that
reaches the bound loses its spacing, not its commands: the Z80 only runs until it has read the one that waits, in the room kept for that
(READ_ROOM). Past that room, about fifty commands further in the same frame, a command can replace one that was not read.

The engine copy is staged by `neogeo_build.prepare_project`, which the machines that share the Geolith sources also hash. So the
patch is not in that file: the Neo Geo conversion wraps `prepare_project` from here (as `neogeo_conversion` names its steps without
editing `neogeo_build`), and only the Neo Geo stamp holds this text. Original work: MIT; the engine keeps its own terms."""
from __future__ import annotations

import functools
from pathlib import Path

MARK = 'rr_ng_sound_write_hook'
SPACING = 288000        # master clocks, 12 ms: the furthest a command is kept from the one before it
READ_ROOM = 32768       # master clocks kept under the bound, where a waiting command is read
SOUND_BUFFER = 4096     # 16-bit words of one frame's sound, left and right: two frames are 3,755; native/neogeo_main.c's `audio` is as long

HISTORY = '''/* The last sound command (retrorecomp/neogeo_enhanced_sound.py): 68000 clocks since it (0: none that matters) and how far ahead of the
 * board the Z80 was when it got it. Kept and saved beside the board's latches (neogeo_code_view.inc). */
extern uint32_t rr_ng_sound_since, rr_ng_sound_lead;
'''
HOOK = f'''/* Enhanced mode only (retrorecomp/neogeo_enhanced_sound.py): see there. */
#define RR_NG_SOUND_SPACING {SPACING}u
#define RR_NG_SOUND_BOUND (2u * MCYC_PER_FRAME - 1024u)             /* one frame ahead; the margin holds one Z80 instruction */
unsigned rr_ng_sound_latch(void);
static void rr_ng_sound_step(void) {{
    size_t scycs = geo_z80_run(1);
    zcycs += scycs * DIV_Z80;
    ymcycs += scycs;
    if (ymcycs >= DIV_YM2610) {{
        ymcycs -= DIV_YM2610;
        ymsamps += geo_ymfm_exec();
    }}
}}
/* A frame starts: a command too old to move the next one is forgotten, so equal machines have equal states. */
static void rr_ng_sound_frame(void) {{
    if (!oc || rr_ng_sound_since > RR_NG_SOUND_SPACING + 2u * MCYC_PER_FRAME) rr_ng_sound_since = rr_ng_sound_lead = 0;
}}
/* Called at each write of REG_SOUND, before the latch. */
void rr_ng_sound_write_hook(void) {{
    if (!oc) return;
    if (rr_ng_sound_since) {{
        const uint32_t gap = rr_ng_sound_since - 1u;                /* 68000 clocks at 24 MHz = master clocks */
        /* min(2 x gap, SPACING) after the previous command, on the Z80's side; the board itself is `gap` after it. */
        const uint32_t spacing = gap < RR_NG_SOUND_SPACING / 2u ? 2u * gap : RR_NG_SOUND_SPACING;
        const uint32_t lead = rr_ng_sound_lead + spacing > gap ? rr_ng_sound_lead + spacing - gap : 0;
        const uint32_t limit = RR_NG_SOUND_BOUND - {READ_ROOM}u, target = mcycs + lead;
        while (zcycs < target && zcycs < limit) rr_ng_sound_step();
        /* At the bound the sound of the frame would no longer fit its buffer (SOUND_BUFFER) and the carry to the next frame
         * (zcycs % MCYC_PER_FRAME) would lose time: only what lets the waiting command be read. */
        if (target > limit) while (rr_ng_sound_latch() && zcycs < RR_NG_SOUND_BOUND) rr_ng_sound_step();
    }}
    rr_ng_sound_lead = zcycs > mcycs ? zcycs - mcycs : 0;
    rr_ng_sound_since = 1;
}}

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
        geo = _replace(geo, 'static uint32_t ymsamps = 0;\n', 'static uint32_t ymsamps = 0;\n' + HISTORY)
        geo = _replace(geo, 'void geo_reset(int hard) {\n', 'void geo_reset(int hard) {\n    rr_ng_sound_since = rr_ng_sound_lead = 0;\n')
        geo = _replace(geo, '    mcycs += master;\n', '    mcycs += master;\n    if (rr_ng_sound_since) rr_ng_sound_since += cpu_clocks;\n')
        geo = _replace(geo, 'void geo_exec(void) {\n    while (mcycs < MCYC_PER_FRAME) {',
                       HOOK + 'void geo_exec(void) {\n    rr_ng_sound_frame();\n    while (mcycs < MCYC_PER_FRAME) {')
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
