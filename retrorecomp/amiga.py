"""Commodore Amiga input: a WHDLoad install, as an archive (`.lha` holding one `.Slave`) or as a hard-disk image (`.hdf`, one
AmigaDOS volume holding the install), read without changing it (MIT).

The game's identity is the SHA-256 of the file the player gave: the report's rom.sha256, the export's marker, the library
key. The file is read with `amiga_media` (which chooses `amiga_lha` or `amiga_hdf` from its bytes: member names, then the slave
and the data files) and described with `amiga_whdload.install`; nothing in it is run here.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
import posixpath
import re
from pathlib import Path

from . import amiga_edition, amiga_rows, one_reading, recovered
from .core import ConversionError
from .paths import ASSETS

# An install bigger than this is not a floppy game (the whole archive is read in memory).
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
TOO_LARGE = '{name} is larger than an Amiga floppy install ({size} bytes).'


def converter_available() -> bool:
    """True when this installation carries the Amiga converter's own native files (the profile is offered only then).
    Native files only: a frozen converter keeps its Python modules inside the executable, never as .py files."""
    return all((ASSETS / name).is_file() for name in (
        'native/amiga_machine/CMakeLists.txt', 'native/amiga_whdload/rr_resload.c',
        'native/hostkit/adapters/rrhk_amiga.inc'))


class _Archive:
    """An install's file as it is read: its bytes once, and each thing worked out from them at its first use. A scan asks its questions
    of one (`_archive`); it is thrown away with the scan of that file (one_reading.py)."""

    def __init__(self, path: Path):
        self.path, self.info = path, path.stat()
        self.size = self.info.st_size
        self._extracted, self._installs = {}, {}

    @cached_property
    def blob(self) -> bytes:
        return self.path.read_bytes()

    @cached_property
    def sha256(self) -> str:
        return hashlib.sha256(self.blob).hexdigest()

    @cached_property
    def members(self) -> list:
        from . import amiga_media
        return amiga_media.members(self.blob)

    @property
    def slaves(self) -> list:
        return [m for m in self.members if m.name.lower().endswith('.slave')]

    def extract(self, member) -> bytes:
        from . import amiga_media
        if member not in self._extracted:
            self._extracted[member] = amiga_media.extract(self.blob, member)
        return self._extracted[member]

    def install(self, choose: str | None = None):
        from . import amiga_whdload
        if choose not in self._installs:
            self._installs[choose] = amiga_whdload.install(self.blob, choose=choose, opened=self)
        return self._installs[choose]


def _archive(path) -> _Archive:
    return one_reading.once(path, 'amiga archive', lambda: _Archive(Path(path)))


def _slaves(path: Path) -> list:
    """The archive's WHDLoad slaves, as listed members (empty: none, or not an LHA archive)."""
    try:
        # Asked of every .hdf a scan meets: a whole hard disk (gigabytes) is refused by its size, never read into memory.
        archive = _archive(path)
        return [] if archive.size > MAX_ARCHIVE_BYTES else archive.slaves
    except (OSError, ValueError):
        return []


def slave_members(path: Path) -> list[str]:
    """The member names of the archive's WHDLoad slaves (empty: none, or not an LHA archive)."""
    return [m.name for m in _slaves(path)]


def slave_member(path: Path) -> str | None:
    """The member name of the install's slave, chosen as the conversion chooses it (`amiga_whdload.slave_choice`: a lone
    slave, or the one named as the install's folder beside its intro, editor or helper), or None (no slave, a collection
    of several games, not an LHA archive)."""
    from . import amiga_whdload
    chosen = amiga_whdload.slave_choice(_slaves(path))
    return chosen[0].name if len(chosen) == 1 else None


def variant_identity(archive_sha256: str, slave: str) -> str:
    """One game of an archive of several (`variants`): the SHA-256 of « <archive SHA-256>:<slave member name> », the contract of
    docs/ARCHITECTURE.md (« Variants »). An archive of one game keeps the archive's own SHA-256."""
    return hashlib.sha256(f'{archive_sha256}:{slave}'.encode('utf-8')).hexdigest()


def variants(path: Path) -> list[tuple[str, str]]:
    """The games of an archive of several (« Bloodwych&ExtendedLevels.lha »: two slaves, two games), as (slave member name, title),
    in the archive's order; empty when the archive is one install (`slave_member` chooses its slave) or holds fewer than two slaves.
    Each slave of such an archive is one game: its own identity (`variant_identity`), report, library entry and export. Titles
    are the slaves' own names (ws_name), made distinct by the slave's file name when two are alike."""
    from . import amiga_whdload
    try:
        archive = _archive(path)
        if archive.size > MAX_ARCHIVE_BYTES:
            return []
        slaves = _game_slaves(archive)
        if not slaves:
            return []
        names = []
        for member in slaves:
            slave = amiga_whdload.slave_header(amiga_whdload.hunks(archive.extract(member)))
            names.append((slave.name.split('\n', 1)[0].strip() or Path(member.name).stem)[:160])
    except (OSError, ValueError):
        return []
    return list(zip((member.name for member in slaves), _distinct_titles(names, [member.name for member in slaves])))


def _game_slaves(archive: _Archive) -> list:
    """The slaves of an archive of several games, each one game (`variants`); empty when the archive is one install or not one."""
    from . import amiga_whdload
    slaves = archive.slaves
    if len(slaves) < 2 or len(amiga_whdload.slave_choice(slaves)) == 1:
        return []
    return slaves


def _distinct_titles(names: list[str], members: list[str]) -> list[str]:
    """The slaves' names, each one shared by several slaves followed by what sets them apart: the slave's file name, else its folder
    (« Game (NTSC) »), else its whole member name."""
    titles = list(names)
    for name in {n.casefold() for n in names if sum(o.casefold() == n.casefold() for o in names) > 1}:
        same = [i for i, n in enumerate(names) if n.casefold() == name]
        for part in (lambda m: posixpath.splitext(posixpath.basename(m))[0], lambda m: posixpath.basename(posixpath.dirname(m)),
                     lambda m: m):
            marks = [part(members[i]) for i in same]
            if all(marks) and len({mark.casefold() for mark in marks}) == len(marks):
                break
        for i, mark in zip(same, marks):
            titles[i] = f'{names[i]} ({mark})'
    return titles


# The sentence of an archive that holds several slaves (interface string `amiga_several_slaves`, translated at display time).
SEVERAL_SLAVES = 'holds several WHDLoad slaves ({log}): one install per archive is expected.'


def no_install_reason(path: Path) -> str:
    """Why an .lha or an .hdf that slave_member refused is no Amiga install: a hard-disk image the reader refuses (its reason:
    another file system, a partitioned disk, a damaged block), no slave at all, or several of which none is the install's own
    (a collection of games: one install per archive)."""
    from . import amiga_hdf, amiga_media
    try:
        archive = _archive(path)
        if archive.size > MAX_ARCHIVE_BYTES:
            return TOO_LARGE.format(name=Path(path).name, size=archive.size)
        if amiga_media.kind(archive.blob) == 'hdf':
            amiga_hdf.members(archive.blob)
    except amiga_hdf.HdfError as error:
        return f'{Path(path).name}: {error}.'
    except OSError:
        pass
    slaves = slave_members(path)
    if len(slaves) > 1:
        names = ', '.join(Path(name).name for name in slaves[:3]) + (', …' if len(slaves) > 3 else '')
        return f'{Path(path).name} ' + SEVERAL_SLAVES.format(log=names)
    return f'{Path(path).name} holds no WHDLoad slave (.Slave): not an Amiga WHDLoad install.'


SLAVES_FOR_A_68020 = amiga_rows.SLAVES_FOR_A_68020


def slave_named_aga(name: str, member: str) -> bool:
    """Whether a slave is named as an AGA game's, by its own name (ws_name: « Body Blows AGA », « Primal Rage (AGA) ») or by its file's
    (« TrollsAGA.Slave », « AceBallAGAPl.Slave »). A name that says ECS or OCS too tells nothing (one name for both editions: the file
    tells them apart), nor does a longer word (« Galaga », « Puffy's Saga »), nor a file name all in capitals, where no word ends."""
    first = (name or '').split('\n', 1)[0]
    stem = posixpath.splitext(posixpath.basename(member))[0]
    said = re.search(r'\bAGA\b', first, re.I) and not re.search(r'\b[EO]CS\b', first, re.I)
    return bool(said or (stem != stem.upper() and re.search(r'(?<!S)AGA(?![a-z]|[A-Z]{2})', stem)))


def slave_wants_a1200(path: Path, slave: str | None = None) -> bool:
    """True when the install's slave (`slave`, else the one `slave_member` chooses) asks for a 68020 or for AGA (its WHDLF_Req68020
    or WHDLF_ReqAGA flag), is named as an AGA game's (`slave_named_aga`: many slaves of the first versions never set the flag), accepts
    only Kickstart images built for a 68020, or is one of SLAVES_FOR_A_68020: it is an Amiga 1200's. A slave
    that tests the machine itself without any of them is told by the folder or the player's choice instead."""
    from . import amiga_kickstart
    try:
        archive = _archive(path)
        if archive.size > MAX_ARCHIVE_BYTES:
            return False
        install = archive.install(slave)
        if {'Req68020', 'ReqAGA'} & set(install.slave.flag_names) or slave_named_aga(install.slave.name, install.slave_path):
            return True
        content = archive.extract(next(m for m in archive.members if m.name == install.slave_path))
        if hashlib.sha256(content).hexdigest() in SLAVES_FOR_A_68020:
            return True
        request = amiga_kickstart.request_of_slave(content)
    except (OSError, ValueError, StopIteration):
        return False
    return amiga_kickstart.needs_68020(request if request.mode else None)


@dataclass(frozen=True)
class AmigaInput:
    path: Path
    sha256: str                   # the game's identity: the archive's SHA-256, or `variant_identity` for one game of several
    size: int
    title: str
    slave_path: str
    slave_version: int
    kickemu: bool
    base_mem: int
    exp_mem: int
    archive_sha256: str = ''      # the archive's own SHA-256 ('' = the identity itself)
    variant: str = ''             # the slave chosen in an archive of several games ('' = the install's only game)
    content_sha256: str = ''      # the file's own digest when it was rebuilt from the game's export
    media: str = 'lha'            # what the file is: an LHA archive ('lha') or a hard-disk image ('hdf'), told by its bytes

    @property
    def game_key(self) -> str:
        return self.sha256

    def data(self) -> bytes:
        """The archive's bytes, checked again against the archive's SHA-256 read at the start."""
        blob = self.path.read_bytes()
        if hashlib.sha256(blob).hexdigest() != (self.content_sha256 or self.archive_sha256 or self.sha256):
            raise ConversionError(f'{self.path.name} changed during the conversion.')
        return blob

    def metadata(self) -> dict:
        found = {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                 'format': 'whdload-' + self.media, 'slave': self.slave_path, 'slave_version': self.slave_version,
                 'kickemu': self.kickemu}
        if self.variant:
            # What finds the game again in its archive (reconversion, upgrades, the ROM lookup): docs/ARCHITECTURE.md, « Variants ».
            found.update(variant=self.variant, archive_sha256=self.archive_sha256)
        return found


def cover_title(name: str) -> str:
    """A slave's ws_name as a name to look its box up with: the frame around it dropped (`--> Pinball Dreams <--`,
    `-* ... *-`), letters spaced one by one joined again (`S P E E D B A L L  2`: words two spaces apart)."""
    text = re.sub(r'^[^0-9A-Za-z]+|[^0-9A-Za-z)]+$', '', (name or '').split('\n', 1)[0]).strip()
    words = re.split(r' {2,}', text)
    if len(text) > 4 and all(len(letter) == 1 for word in words for letter in word.split(' ')):
        text = ' '.join(word.replace(' ', '') for word in words)
    return text if len(text) < 120 else ''


def archive_title(stem: str) -> str:
    """A WHDLoad archive's name as a title (`ChaosEngine_v1.2_AGA_1324`, `Zool2_v1.0_AGA_0415`, `Turrican2_v1.4`): the version,
    the chipset and the number dropped, the joined words split (`Chaos Engine`, `Zool 2`). '' for a name of another shape."""
    if not (re.fullmatch(r'[A-Za-z0-9&!\'+-]+(?:_[A-Za-z0-9.&+-]+)*_\d{3,5}', stem or '')
            or re.fullmatch(r'[A-Za-z0-9&!\'+-]+_v\d+(?:\.\d+)*[a-z]?(?:_[A-Za-z0-9.&+-]+)*', stem or '')):
        return ''
    words = re.sub(r'(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Z][a-z])', ' ', stem.split('_', 1)[0])
    return words.strip() if len(words) < 120 else ''


def read_input(path, variant: str = '') -> AmigaInput:
    """The install at `path`; `variant` names the slave of one game in an archive of several (`variants`), whose identity is then
    `variant_identity`. Without it, an archive of several games is refused as before (`amiga_whdload.install`)."""
    from . import amiga_floppy, amiga_media
    path = Path(path)
    if amiga_floppy.is_floppy(path):
        return amiga_floppy.read_floppy(path)
    archive = _archive(path)
    size = archive.size
    if size > MAX_ARCHIVE_BYTES:
        raise ConversionError(TOO_LARGE.format(name=path.name, size=size))
    claim = recovered.claimed(path, archive.sha256)
    if claim is not None:       # an archive rebuilt from the game's export keeps the game's identity and its slave
        install = archive.install(claim.slave)
        slave = install.slave
        return AmigaInput(path, claim.identity, size, (slave.name.split('\n', 1)[0].strip() or path.stem)[:160], install.slave_path,
                          slave.version, slave.kickemu, slave.base_mem, slave.exp_mem, archive_sha256=claim.archive_sha256,
                          variant=claim.variant, content_sha256=claim.content_sha256)
    media = amiga_media.kind(archive.blob)
    if variant and variant not in {m.name for m in _game_slaves(archive)}:
        raise ConversionError(f'{path.name} holds no game {variant!r} among several.')
    try:
        install = archive.install(variant or None)
    except ValueError as error:
        raise ConversionError(f'{path.name}: {error}') from None
    slave = install.slave
    amiga_edition.remember(path, variant, archive.info, slave.flag_names)
    title = (slave.name.split('\n', 1)[0].strip() or path.stem)[:160]
    if not variant:
        return AmigaInput(path, archive.sha256, size, title, install.slave_path, slave.version, slave.kickemu, slave.base_mem, slave.exp_mem,
                          media=media)
    return AmigaInput(path, variant_identity(archive.sha256, variant), size, title, install.slave_path, slave.version, slave.kickemu,
                      slave.base_mem, slave.exp_mem, archive_sha256=archive.sha256, variant=variant, media=media)
