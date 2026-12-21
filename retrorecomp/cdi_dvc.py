"""The Digital Video cartridge of a CD-i game whose disc holds MPEG video or sound (Retro-Recomp's own code, MIT).

The cartridge's model and its MPEG-1 decoders are the pinned engine's own (cdiPC, MIT; written from ISO/IEC 11172); its CD-RTOS drivers are
in the player's own cartridge ROM. A game built with it compiles these files instead of cdi_dvc_absent.c; every other game is built
without them. The edits make Windows and Linux compute the same pictures and samples (no cos or pow at run time) and append each file's
state functions (quick states, matches).
"""
from __future__ import annotations

from pathlib import Path

from .conversion_common import replace_counted, write_if_changed
from .core import ASSETS, ConversionError

# The engine's files, below its src/ (dvc.h is among the machine's headers already).
SOURCES = ('dvc.c', 'mpeg1v.c', 'mpeg1a.c')
HEADERS = ('mpeg1v.h', 'mpeg1a.h')
# Ours, below native/cdi_machine/.
OWN_HEADERS = ('cdi_dvc_state.h', 'cdi_dvc_idct.inc', 'cdi_dvc_audio_tables.inc', 'cdi_dvc_state.inc', 'cdi_dvc_state_video.inc',
               'cdi_dvc_state_audio.inc')
ROM_RESOURCE = 104

# (file, text of the engine, text of the copy, occurrences).
EDITS = (
    # The decoders' tables as constants.
    ('mpeg1v.c', '#include "mpeg1v.h"\n', '#include "mpeg1v.h"\n#include "cdi_dvc_idct.inc"\n', 1),
    ('mpeg1v.c', 'idct_c[u][x] = (float)((u ? 0.5 : 0.5 / sqrt(2.0)) * cos((2 * x + 1) * u * 3.14159265358979323846 / 16));',
     'idct_c[u][x] = rr_idct_basis[u][x];', 1),
    ('mpeg1a.c', '#include "mpeg1a.h"\n', '#include "mpeg1a.h"\n#include "cdi_dvc_audio_tables.inc"\n', 1),
    ('mpeg1a.c', 'matrix[i][k] = (float)cos((16 + i) * (2 * k + 1) * 3.14159265358979323846 / 64);', 'matrix[i][k] = rr_matrix[i][k];', 1),
    ('mpeg1a.c', 'scale[i] = (float)pow(2.0, 1.0 - i / 3.0);', 'scale[i] = rr_scale[i];', 1),
    # The cartridge's mix: the CD player's own table of gains (cdi_engine.py gives it to cdic.c), integers only.
    ('dvc.c', '#include <math.h>\n', '#include "cdi_machine.h"\n', 1),
    ('dvc.c', '\tdouble g[4];\n\tconst double vol = d->volume / (double)0x400000;\n', '\tint64_t g[4];\n', 1),
    ('dvc.c', 'g[i] = d->atten[i] >= 0x80 ? 0.0 : pow(10.0, -d->atten[i] / 20.0) * vol;',
     'g[i] = d->atten[i] >= 0x80 ? 0 : (int64_t)rr_cdi_gain[d->atten[i]] * d->volume / 0x400000;', 1),
    ('dvc.c', 'const double mix[2] = { f[0] * g[0] + f[1] * g[3], f[0] * g[1] + f[1] * g[2] };',
     'const int64_t mix[2] = { (f[0] * g[0] + f[1] * g[3]) / 32768, (f[0] * g[1] + f[1] * g[2]) / 32768 };', 1),
    # A play after a stop starts without the pictures decoded and never shown. The engine kept them: with the queue full the decoder took nothing more, the
    # driver stopped feeding the cartridge and the CD play ended after a second (Playboy's Complete Massage starts each film, stops it and starts it again).
    ('dvc.c', '\t\td->vplay = 1;\n\t\td->vpause = 0;\n', '\t\td->vplay = 1;\n\t\tif (d->vpause)\n\t\t\td->queued = 0;\n\t\td->vpause = 0;\n', 1),
)
APPENDS = {'dvc.c': '\n#include "cdi_dvc_state.inc"\n', 'mpeg1v.c': '\n#include "cdi_dvc_state_video.inc"\n',
           'mpeg1a.c': '\n#include "cdi_dvc_state_audio.inc"\n'}


def adapted(checkout: Path) -> dict[str, str]:
    """The cartridge's files as a game that needs it compiles them."""
    texts = {name: (Path(checkout) / 'src' / name).read_text(encoding='utf-8') for name in (*SOURCES, *HEADERS)}
    for name, old, new, count in EDITS:
        texts[name] = replace_counted(texts[name], old, new, count=count, error=lambda lost, name=name: ConversionError(
            f'The pinned CD-i engine changed: {name} no longer holds {lost.strip()[:80]!r}.'))
    for name, more in APPENDS.items():
        texts[name] += more
    return texts


def stage(checkout: Path, target: Path) -> None:
    """Write the cartridge's files to `target`, beside the machine's (a file is only written when its text changes)."""
    for name, text in adapted(checkout).items():
        write_if_changed(Path(target) / name, text.encode('utf-8'))
    for name in OWN_HEADERS:
        write_if_changed(Path(target) / name, (ASSETS / 'native/cdi_machine' / name).read_text(encoding='utf-8').encode('utf-8'))
