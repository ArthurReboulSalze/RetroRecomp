"""The Amiga's own label of an edition (editions.py): language, chipset, video and platform of a WHDLoad install (MIT).

Read from the install's name as WHDLoad archives are named (« ATrain_v1.0_De_0123 », « Lotus2_v1.2_AGA_NTSC »), from a
language glued to the end of a name (« ATrainDe », « ATrain.Pl »), and from the slave's own flags (ReqAGA: an AGA game).
The slave is read through amiga_whdload.install, never member by member, so a container another reader opens is read the same
way. Nothing here is a proof of the game's timing or language: it only tells editions of one game apart.

A judge module: it names files, it puts nothing into a game (stamp_inputs.JUDGE_MODULES).
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import struct

# Language codes and words of WHDLoad and TOSEC names -> the label shown.
LANGUAGES = {
    'en': 'En', 'de': 'De', 'fr': 'Fr', 'it': 'It', 'es': 'Es', 'pl': 'Pl', 'cz': 'Cz', 'cs': 'Cz', 'dk': 'Dk', 'da': 'Dk',
    'fi': 'Fi', 'se': 'Se', 'sv': 'Se', 'nl': 'Nl', 'pt': 'Pt', 'hu': 'Hu', 'gr': 'Gr', 'no': 'No', 'ru': 'Ru', 'tr': 'Tr',
    'english': 'En', 'german': 'De', 'deutsch': 'De', 'french': 'Fr', 'francais': 'Fr', 'italian': 'It', 'italiano': 'It',
    'spanish': 'Es', 'espanol': 'Es', 'polish': 'Pl', 'polski': 'Pl', 'czech': 'Cz', 'danish': 'Dk', 'finnish': 'Fi',
    'swedish': 'Se', 'dutch': 'Nl', 'portuguese': 'Pt', 'hungarian': 'Hu', 'greek': 'Gr', 'norwegian': 'No',
}
CHIPSETS = {'aga': 'AGA', 'ecs': 'ECS', 'ocs': 'OCS'}
VIDEOS = {'ntsc': 'NTSC', 'pal': 'PAL'}
PLATFORMS = {'cd32': 'CD32', 'cdtv': 'CDTV'}
# A language glued to the end of a name: a capital and a small letter after a small letter or a digit (« ATrainDe »).
_GLUED = re.compile(r'(?<=[a-z0-9])([A-Z][a-z])$')


def _tokens(stem: str) -> list[str]:
    return [token for token in re.split(r'[\s_.,;+\-()\[\]]+', stem) if token]


# (path, variant, size, modification time) -> the slave's flags, for the process: the whole archive is read for them, and the
# queue's labels are asked again at each change of the queue. A file that is no install is kept too; one out of reach is not.
_FLAGS: dict[tuple, frozenset] = {}


def remember(path, variant: str, info: os.stat_result, flags) -> None:
    """The slave's flags of a file just read by a scan (amiga.read_input), `info` taken before it: the label of an edition then opens nothing."""
    _FLAGS[str(path), variant, info.st_size, info.st_mtime_ns] = frozenset(flags)


def _slave_flags(path: Path, variant: str) -> frozenset:
    from . import amiga_whdload
    try:
        info = os.stat(path)
        key = (str(path), variant, info.st_size, info.st_mtime_ns)
        if key not in _FLAGS:
            blob = Path(path).read_bytes()
            try:
                _FLAGS[key] = frozenset(amiga_whdload.install(blob, choose=variant or None).slave.flag_names)
            except (ValueError, struct.error):          # no install, or one cut short
                _FLAGS[key] = frozenset()
        return _FLAGS[key]
    except OSError:
        return frozenset()


def edition_parts(path, variant: str = '', read: bool = True) -> tuple[str, str, str, str]:
    """(language, chipset, video, platform) of the install at `path` (one game of several: `variant`); '' for a part not
    known. The chipset is OCS when nothing says otherwise: an AGA edition beside it is told apart. Without `read` the name
    alone is asked, the file never opened: a chipset it does not say is ''."""
    stem = Path(path).stem
    tokens = _tokens(stem)
    language = chipset = video = platform = ''
    for position, token in enumerate(tokens):
        word = token.casefold()
        # A two-letter code is a language only after the name's first word (« It_Came_From... » is a title).
        if word in LANGUAGES and (len(word) > 2 or position > 0) and not language:
            language = LANGUAGES[word]
        chipset = chipset or CHIPSETS.get(word, '')
        video = video or VIDEOS.get(word, '')
        platform = platform or PLATFORMS.get(word, '')
    if not language and tokens:
        glued = _GLUED.search(tokens[-1] if len(tokens) == 1 else tokens[0])
        if glued and glued.group(1).casefold() in LANGUAGES:
            language = LANGUAGES[glued.group(1).casefold()]
    if not chipset and read:
        chipset = 'AGA' if 'ReqAGA' in _slave_flags(path, variant) else 'OCS'
    return language, chipset, video, platform
