"""The sources of the YM2413 module (native/ym_opll) for a board's project: the wrapper and the pinned ymfm (BSD-3-Clause, Aaron Giles).

ymfm is copied into the project, never edited in its checkout. Its corrections are those of `ym_opm.ymfm_text`.
"""
from __future__ import annotations

from pathlib import Path

from .conversion_common import write_if_changed
from .paths import ASSETS
from .ym_opm import REPOSITORY, REVISION, ymfm_text

__all__ = ('REPOSITORY', 'REVISION', 'YMFM_FILES', 'NATIVE_FILES', 'SOURCES', 'stage')
# ymfm keeps the OPL family in one file, which names its sample chips too.
YMFM_FILES = ('ymfm.h', 'ymfm_fm.h', 'ymfm_fm.ipp', 'ymfm_opl.h', 'ymfm_opl.cpp', 'ymfm_adpcm.h', 'ymfm_adpcm.cpp', 'ymfm_pcm.h', 'ymfm_pcm.cpp')
NATIVE_FILES = ('ym_opll/ym_opll.h', 'ym_opll/ym_opll.cpp')
SOURCES = ('ym_opll/ym_opll.cpp', 'ymfm/ymfm_opl.cpp', 'ymfm/ymfm_adpcm.cpp', 'ymfm/ymfm_pcm.cpp')        # what a board compiles (C++14)


def stage(project: Path, ymfm: Path) -> None:
    """Write the module and its ymfm files in `project` (`ym_opll/`, `ymfm/`)."""
    for name in NATIVE_FILES:
        target = Path(project) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    for name in YMFM_FILES:
        target = Path(project) / 'ymfm' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, ymfm_text(name, (Path(ymfm) / 'src' / name).read_text(encoding='utf-8')).encode('utf-8'))
