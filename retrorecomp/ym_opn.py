"""The sources of the YM3438 module (native/ym_opn) for a board's project: the wrapper and the pinned ymfm (BSD-3-Clause, Aaron Giles).

ymfm is copied into the project, never edited in its checkout. Its save and restore get the same two corrections as the YM2151 of the CPS-1
(`cps1_build.ymfm_source`), so that a restored chip goes on exactly like the saved one; the CPS-1 keeps its own text, so that no game moves.
"""
from __future__ import annotations

from pathlib import Path

from .conversion_common import replace_counted, write_if_changed
from .paths import ASSETS

REPOSITORY = 'https://github.com/aaronsgiles/ymfm.git'
REVISION = '81aec25ccbb98f4873a255f7551ac4dadac59b4a'      # the CPS-1's pin (cps1_build.YMFM_REVISION): moved together, a test compares them
YMFM_FILES = ('ymfm.h', 'ymfm_fm.h', 'ymfm_fm.ipp', 'ymfm_opn.h', 'ymfm_opn.cpp', 'ymfm_ssg.h', 'ymfm_ssg.cpp', 'ymfm_adpcm.h', 'ymfm_adpcm.cpp')
NATIVE_FILES = ('ym_opn.h', 'ym_opn.cpp')


def ymfm_text(name: str, text: str) -> str:
    """`ymfm_fm.ipp`: a restore keeps the prepare cadence and the channel masks instead of invalidating the caches, and each operator
    rebuilds its cache, a pure function of the registers restored before it. Every other file as it is."""
    if name != 'ymfm_fm.ipp':
        return text

    def once(old: str, new: str) -> None:
        nonlocal text
        text = replace_counted(text, old, new, count=1, error=lambda missing: ValueError('Pinned ymfm engine state changed; the YM3438 is refused.'))
    once('\t// invalidate any caches\n\tinvalidate_caches();\n}',
         '\t// Retro-Recomp: keep the prepare cadence and channel masks\n\tstate.save_restore(m_active_channels);\n'
         '\tstate.save_restore(m_modified_channels);\n\tstate.save_restore(m_prepare_count);\n}')
    once('\tstate.save_restore(m_keyon_live);\n}',
         '\tstate.save_restore(m_keyon_live);\n\tif (!state.saving())\n\t\tm_regs.cache_operator_data(m_choffs, m_opoffs, m_cache);\n}')
    return text


def stage(project: Path, ymfm: Path) -> None:
    """Write the module and its ymfm files in `project` (`ym_opn/`, `ymfm/`)."""
    for name in NATIVE_FILES:
        target = Path(project) / 'ym_opn' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native/ym_opn' / name).read_bytes())
    for name in YMFM_FILES:
        target = Path(project) / 'ymfm' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, ymfm_text(name, (Path(ymfm) / 'src' / name).read_text(encoding='utf-8')).encode('utf-8'))


def cmake() -> str:
    """The library `ym_opn` (C++14)."""
    return '''add_library(ym_opn STATIC ym_opn/ym_opn.cpp ymfm/ymfm_opn.cpp ymfm/ymfm_ssg.cpp ymfm/ymfm_adpcm.cpp)
target_include_directories(ym_opn PUBLIC ym_opn PRIVATE ymfm)
'''
