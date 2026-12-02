"""The sources of the YM3438 module (native/ym_opn) for a board's project: the wrapper and the pinned ymfm (BSD-3-Clause, Aaron Giles).

ymfm is copied into the project, never edited in its checkout. Its corrections are those of `ym_opm.ymfm_text`.
"""
from __future__ import annotations

from pathlib import Path

from .conversion_common import write_if_changed
from .paths import ASSETS
from .ym_opm import ymfm_text

REPOSITORY = 'https://github.com/aaronsgiles/ymfm.git'
REVISION = '81aec25ccbb98f4873a255f7551ac4dadac59b4a'      # the CPS-1's pin (cps1_build.YMFM_REVISION): moved together, a test compares them
YMFM_FILES = ('ymfm.h', 'ymfm_fm.h', 'ymfm_fm.ipp', 'ymfm_opn.h', 'ymfm_opn.cpp', 'ymfm_ssg.h', 'ymfm_ssg.cpp', 'ymfm_adpcm.h', 'ymfm_adpcm.cpp')
NATIVE_FILES = ('ym_opn.h', 'ym_opn.cpp')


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
