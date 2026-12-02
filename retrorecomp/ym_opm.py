"""The sources of the YM2151 wrapper (native/cps1_opm) for a board's project, over the pinned ymfm (BSD-3-Clause, Aaron Giles), and the two corrections of the
text of ymfm that every board's FM chip shares.

ymfm is copied into the project, never edited in its checkout. The corrections are the CPS-1's (`cps1_build.ymfm_source`), so that a restored chip goes on exactly like
the saved one; the CPS-1 keeps its own text, so that no game moves, and a test compares the two.
"""
from __future__ import annotations

from pathlib import Path

from .conversion_common import replace_counted, write_if_changed
from .paths import ASSETS

REPOSITORY = 'https://github.com/aaronsgiles/ymfm.git'
REVISION = '81aec25ccbb98f4873a255f7551ac4dadac59b4a'      # the CPS-1's pin (cps1_build.YMFM_REVISION): moved together, a test compares them
YMFM_FILES = ('ymfm.h', 'ymfm_fm.h', 'ymfm_fm.ipp', 'ymfm_opm.h', 'ymfm_opm.cpp')
NATIVE_FILES = ('cps1_opm.h', 'cps1_opm.cpp')


def ymfm_text(name: str, text: str) -> str:
    """`ymfm_fm.ipp`: a restore keeps the prepare cadence and the channel masks instead of invalidating the caches, and each operator
    rebuilds its cache, a pure function of the registers restored before it. `ymfm_opm.cpp`: the noise LFO's waveform, which fills as the noise runs, is saved with
    the registers. Every other file as it is."""
    if name not in ('ymfm_fm.ipp', 'ymfm_opm.cpp'):
        return text

    def once(old: str, new: str) -> None:
        nonlocal text
        text = replace_counted(text, old, new, count=1, error=lambda missing: ValueError('Pinned ymfm engine state changed; the chip is refused.'))
    if name == 'ymfm_opm.cpp':
        once('\tstate.save_restore(m_regdata);\n}',
             '\tstate.save_restore(m_regdata);\n\t// Retro-Recomp: the noise LFO waveform is running state\n\tstate.save_restore(m_lfo_waveform[3]);\n}')
        return text
    once('\t// invalidate any caches\n\tinvalidate_caches();\n}',
         '\t// Retro-Recomp: keep the prepare cadence and channel masks\n\tstate.save_restore(m_active_channels);\n'
         '\tstate.save_restore(m_modified_channels);\n\tstate.save_restore(m_prepare_count);\n}')
    once('\tstate.save_restore(m_keyon_live);\n}',
         '\tstate.save_restore(m_keyon_live);\n\tif (!state.saving())\n\t\tm_regs.cache_operator_data(m_choffs, m_opoffs, m_cache);\n}')
    return text


def stage(project: Path, ymfm: Path) -> None:
    """The CPS-1's wrapper as it is, and its ymfm files in `project/ymfm`. A board compiles cps1_opm.cpp and ymfm/ymfm_opm.cpp."""
    for name in NATIVE_FILES:
        write_if_changed(Path(project) / name, (ASSETS / 'native' / name).read_bytes())
    for name in YMFM_FILES:
        target = Path(project) / 'ymfm' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, ymfm_text(name, (Path(ymfm) / 'src' / name).read_text(encoding='utf-8')).encode('utf-8'))
