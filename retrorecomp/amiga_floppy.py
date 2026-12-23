"""An Amiga game given as the images of its floppy disks: what the conversion asks of them (MIT).

A WHDLoad install brings a slave that loads the game; a floppy game starts as on the real machine: the player's Kickstart boots from
the disk in df0 (native/amiga_machine/amiga_session.cpp, open_floppy). The disks are read by `amiga_disk`, whatever their container, and the
machine gets their sectors, or an IPF as it is. This module reads the input, picks the Kickstart, writes what the reference player needs and finds when the
game waits for another disk (`plan_changes`); the conversion itself (`amiga_conversion`) is the installs' own.

What is taken today: games of double-density disks, on the Amiga 1200 when a file name says AGA (`is_aga`), else on the Amiga 500: one disk alone (`.adf`, `.adz`, `.dms`, `.ipf`), or all the disks of a game in a
`.zip` or an `.m3u`, whose lines may also name one `.zip` for each disk (the queue writes one for the numbered disks of a folder, `rom_sources.disk_sets`). They become one game whichever way they
came. A game with a disk missing is refused with that reason: nothing is converted that could not play.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import lzma
from pathlib import Path
import re
from types import SimpleNamespace
import zipfile
import zlib

from . import amiga_disk, amiga_ipf
from .core import ConversionError

EXTENSIONS = ('.adf', '.adz', '.dms')
IPF = '.ipf'                  # the Atari ST's too: the file says which machine it is for (`is_amiga_ipf`)
CONTAINERS = ('.zip', '.m3u')
TEXTS = ('.txt', '.nfo', '.diz', '.htm', '.html', '.pdf', '.jpg', '.png')      # what an archive of disks may hold beside them (`.md` is a Mega Drive cartridge)
PACKED = '.adf.gz'            # an ADZ under its other name: taken in a container only, a loose `.gz` may be anything
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_PLAYLIST_BYTES = 32768
MAX_DISKS = 16                # RR_AMIGA_MAX_DISKS
# A floppy game reads its disk at the drive's own speed: the Kickstart starts it after some seconds, and most need one minute or more to
# reach a title. The routes are this long at least.
MINIMUM_FRAMES = 9000
MINIMUM_FRAMES_SET = 12000     # a game of several disks loads from the second one within it
SCRIPT_PERIOD = 3000

_SEVERAL = re.compile(r'(?<!\d)(\d{1,2})\s*of\s*(\d{1,2})(?!\d)', re.I)


@dataclass(frozen=True)
class FloppyInput:
    """The game, in the words the conversion uses for an install (`amiga.AmigaInput`): no slave, no Kickstart emulation."""
    path: Path
    sha256: str                   # the game's identity, from its disks' sectors (`amiga_disk.DiskSet`)
    size: int
    title: str
    disks: tuple[amiga_disk.Disk, ...]
    start: int = 0                # the disk the machine is switched on with
    slave_path: str = ''
    archive_sha256: str = ''
    variant: str = ''
    content_sha256: str = ''
    floppy = True

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def disk(self) -> amiga_disk.Disk:
        return self.disks[0]

    def data(self) -> bytes:
        """The bytes of the file, when the disks are still the ones that were read."""
        blob = self.path.read_bytes()
        files = [hashlib.sha256(data).hexdigest() for _, data in _files(self.path)[0]]
        if sorted(files) != sorted(disk.file_sha256 for disk in self.disks):
            raise ConversionError(f'{self.path.name} changed during the conversion.')
        return blob

    def metadata(self) -> dict:
        kinds = {disk.format for disk in self.disks}
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': 'floppy-' + (kinds.pop() if len(kinds) == 1 else 'mixed'), 'disks': len(self.disks)}


def is_floppy(path) -> bool:
    """Whether the Amiga reads the file as floppy disks: a disk image by its name, a container by what it holds."""
    path = Path(path)
    suffix = path.suffix.lower()
    return suffix in EXTENSIONS or suffix == IPF and is_amiga_ipf(path) or suffix == '.zip' and zip_members(path) is not None or suffix == '.m3u' and bool(playlist(path))


def _is_image(name) -> bool:
    """Whether a name is a disk image's; an IPF's needs a look inside as well."""
    return Path(name).suffix.lower() in (*EXTENSIONS, IPF) or str(name).lower().endswith(PACKED)


def is_amiga_ipf(path) -> bool:
    """Whether the file is an IPF that names the Amiga and not the Atari ST."""
    try:
        with open(path, 'rb') as stream:
            return amiga_ipf.is_amiga(stream.read(amiga_ipf.HEAD))
    except OSError:
        return False


def _amiga_member(bundle: zipfile.ZipFile, name: str) -> bool:
    if Path(name).suffix.lower() != IPF or bundle.getinfo(name).compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        return True                         # `_member` refuses the other compressions
    with bundle.open(name) as stream:
        return amiga_ipf.is_amiga(stream.read(amiga_ipf.HEAD))


def zip_members(path) -> list[str] | None:
    """The disk images of a ZIP that holds disks of the Amiga and, beside them, at most texts and pictures; None for any other ZIP."""
    try:
        with zipfile.ZipFile(path) as bundle:
            names = [info.filename for info in bundle.infolist() if not info.is_dir()]
            disks = [name for name in names if _is_image(name)]
            if not all(_amiga_member(bundle, name) for name in disks):
                return None                 # the Atari ST's
    except (OSError, ValueError, EOFError, zipfile.BadZipFile, RuntimeError, zlib.error, lzma.LZMAError):
        return None
    others = [name for name in names if name not in disks and Path(name).suffix.lower() not in TEXTS]
    return disks if disks and not others else None


def playlist(path) -> list[Path] | None:
    """The files an M3U lists when every one is named as a disk image of the Amiga or is a ZIP of one, else None."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_PLAYLIST_BYTES:
            return None
        lines = [line.strip() for line in path.read_text(encoding='utf-8-sig').splitlines()]
    except (OSError, ValueError):
        return None
    lines = [line for line in lines if line and not line.startswith('#')]
    if not lines or any('\x00' in line or '://' in line or not (_is_image(line) or Path(line).suffix.lower() == '.zip') for line in lines):
        return None
    files = [Path(line) if Path(line).is_absolute() else path.parent / line for line in lines]
    listed = [file for file in files if file.suffix.lower() == IPF]
    if any(file.is_file() and not is_amiga_ipf(file) for file in listed) or len(listed) == len(files) and not any(file.is_file() for file in listed):
        return None                     # the Atari ST's, or nothing says whose they are
    return files if all(_is_image(file.name) or _one_disk(file) for file in files) else None


def _one_disk(path: Path) -> str | None:
    """The disk image of a ZIP that holds one, else None."""
    names = zip_members(path) or []
    return names[0] if len(names) == 1 else None


def _names(path: Path) -> list[str]:
    """The file names of the game's disks, wherever they are."""
    if path.suffix.lower() == '.zip':
        found = zip_members(path) or []
    elif path.suffix.lower() == '.m3u':
        found = [file.name if _is_image(file.name) else _one_disk(file) for file in playlist(path) or []]
    else:
        found = [path.name]
    return [Path(name).name for name in found]


def title_of(stem: str) -> str:
    """The game's name in a dump's file name: « North & South (1989)(Infogrames)(M5) », « Gods v1.00 (1991-03-28)(Renegade) »."""
    text = re.split(r'[(\[]', stem.replace('_', ' '), maxsplit=1)[0]
    text = re.sub(r'\s+v\d+(?:\.\d+)*[a-z]?\s*$', '', text, flags=re.I)
    return ' '.join(text.split())[:160] or stem[:160]


def disks_named(name: str) -> int:
    """How many disks the file name says the game has (« Disk 1 of 3 »: 3); 1 when it says nothing."""
    found = _SEVERAL.search(name.replace('_', ' '))
    return max(1, int(found.group(2))) if found else 1


# Why a disk is not taken, as interface sentences after the file's name (i18n.LOG_SENTENCES translates them where they are shown).
SEVERAL = 'is not a whole game: it has {log} disks, and each one must be there once. Put them all in one folder, a .zip or an .m3u.'
UNREAD = 'is not an Amiga floppy disk that can be converted: {log}.'
TOO_MANY = f'{{}} disks, and {MAX_DISKS} at most are read'


def _unread(path: Path, reason) -> ConversionError:
    return ConversionError(f'{path.name} ' + UNREAD.format(log=str(reason).removeprefix(f'{path.name}: ')))


# What `zipfile` raises for an archive that is cut, changed, locked or packed in a way it does not know (NotImplementedError is a RuntimeError).
_DAMAGED = (OSError, ValueError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error, lzma.LZMAError)


def _member(bundle: zipfile.ZipFile, name: str) -> bytes:
    """A disk image of a ZIP. Its bytes say how long they are: never read past the size its directory gives (which `_files` bounds first).
    bzip2 and LZMA members are not read, since `zipfile` unpacks them without a bound."""
    info = bundle.getinfo(name)
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise NotImplementedError('its compression is not read')
    with bundle.open(info) as stream:
        return stream.read(info.file_size + 1)          # one more: the end, where the CRC is checked


def _files(path: Path) -> tuple[list[tuple[str, bytes]], bool]:
    """((name, bytes) of every disk of the game, whether their order is the file's own), or ConversionError."""
    suffix = path.suffix.lower()
    if suffix == '.m3u':
        listed = playlist(path) or []
        for member in listed:
            if not member.is_file():
                raise _unread(path, f'{member.name} is not there')
        zipped = [None if _is_image(member.name) else _files(member)[0][0] for member in listed]       # a disk in its own ZIP, checked there
        sizes = [(disk[0], len(disk[1])) if disk else (member.name, member.stat().st_size) for member, disk in zip(listed, zipped)]
        read = lambda: [disk or (member.name, member.read_bytes()) for member, disk in zip(listed, zipped)]
    elif suffix == '.zip':
        names = zip_members(path) or []

        def members(take):
            try:
                with zipfile.ZipFile(path) as bundle:
                    return [take(bundle, name) for name in names]
            except _DAMAGED as error:
                raise _unread(path, f'the archive is damaged or locked ({error})') from None
        sizes = members(lambda bundle, name: (name, bundle.getinfo(name).file_size))
        read = lambda: members(lambda bundle, name: (name.split('/')[-1], _member(bundle, name)))
    else:
        sizes, read = [(path.name, path.stat().st_size)], lambda: [(path.name, path.read_bytes())]
    if not 1 <= len(sizes) <= MAX_DISKS:
        raise _unread(path, TOO_MANY.format(len(sizes)))
    for name, size in sizes:
        if size > MAX_FILE_BYTES:
            raise _unread(path, f'{name}: {size} bytes is too large for a disk image')
    return read(), suffix == '.m3u'


def _start(disks) -> int | None:
    """The disk the machine is switched on with: the one its name marks (« [bootable] », where disk 1 only tells the story), else the first
    a Kickstart starts; None when it starts none."""
    boots = [n for n, disk in enumerate(disks) if disk.bootable]
    return next((n for n in boots if '[bootable]' in disks[n].name.lower()), boots[0] if boots else None)


def one_game(files) -> bool:
    """Whether these disks, the first one first, can be nothing but one game: only the first one starts, so none of the others is a game."""
    try:
        starts = [Path(file).stat().st_size <= MAX_FILE_BYTES and amiga_disk.read_disk(Path(file).read_bytes(), Path(file).name).bootable for file in files]
    except (OSError, amiga_disk.DiskError):
        return False
    return starts[0] and not any(starts[1:])


def folders(path) -> set[str]:
    """The names, in lower case, of the folders the game's disks are in: a playlist may be anywhere (the queue writes its own under datas)."""
    path = Path(path)
    listed = playlist(path) if path.suffix.lower() == '.m3u' else None
    return {path.parent.name.lower()} | {file.parent.name.lower() for file in listed or ()}


def is_aga(path) -> bool:
    """Whether the name of the game, or of one of its disks, says it is an Amiga 1200 game (« (AGA) », as the dumps are named)."""
    path = Path(path)
    return any(re.search(r'[(\[]AGA[)\]]', name, re.I) for name in (path.name, *_names(path)))


def _read(path: Path):
    """(the disks in their order, the one that starts), or ConversionError with the reason the game is not taken."""
    names = _names(path)
    total = max((disks_named(Path(name).stem) for name in names), default=1)
    if len(names) > 1 and amiga_disk.missing_number(names) is not None:
        total = max(total, *map(amiga_disk.disk_number, names))
    elif total <= len(names):
        total = 0
    if total > MAX_DISKS:
        raise _unread(path, TOO_MANY.format(total))
    if total:
        raise ConversionError(f'{path.name} ' + SEVERAL.format(log=total))
    files, ordered = _files(path)
    if len(files) > 1 and not ordered and any(amiga_disk.disk_number(name) is None for name, _ in files):
        raise _unread(path, 'its disks are not numbered')
    try:
        disks = amiga_disk.disk_set(files, ordered).disks
    except amiga_disk.DiskError as error:
        raise _unread(path, error) from None
    if any(disk.density != 'DD' for disk in disks):
        raise _unread(path, 'a high-density disk is not read')
    start = _start(disks)
    if start is None:
        raise _unread(path, 'it does not start by itself (no boot block)')
    return disks, start


def refusal(path) -> str:
    """The reason the disk at `path` is not converted; '' for a game that is."""
    try:
        _read(Path(path))
    except ConversionError as error:
        return str(error)
    return ''


def read_floppy(path) -> FloppyInput:
    """The game at `path`, or ConversionError with the reason it is not taken."""
    from . import recovered
    path = Path(path)
    disks, start = _read(path)
    blob = path.read_bytes()
    claim = recovered.claimed(path, hashlib.sha256(blob).hexdigest())
    identity = claim.identity if claim else amiga_disk.DiskSet(disks).sha256
    return FloppyInput(path, identity, len(blob), title_of(path.stem), disks, start)


# ---- the Kickstart ---------------------------------------------------------------------------------------------------------
# The Amiga 500's own images, in the order they are tried: 1.3 (34.005) is what the games of these machines were made for.
# The Amiga 1200 starts from a 3.x alone: its own 3.1 (40.068) first, then the A500's 3.1, whose graphics library knows AGA too.
_PREFERRED = ('34.005', '33.180', '40.063')
_PREFERRED_A1200 = ('40.068', '40.063')


def kickstart(option, title: str, a1200: bool = False):
    """The player's Kickstart that starts the disk (Options, the machine's own page), or ConversionError when there is none the machine runs."""
    from . import amiga_kickstart
    from .paths import selected_bios_path
    chosen = selected_bios_path(option)
    records = []
    if chosen is not None:
        try:
            records = amiga_kickstart.identify(chosen)
        except OSError:
            records = []
    if a1200:
        usable = [r for r in records if r.version and r.version.get('version') in _PREFERRED_A1200 and r.version.get('model') != 'A4000']
    else:
        usable = [r for r in records if r.version and amiga_kickstart.runs_on_68000(r)]
    order = {version: place for place, version in enumerate(_PREFERRED_A1200 if a1200 else _PREFERRED)}
    usable.sort(key=lambda r: order.get(r.version.get('version'), len(order)))
    if usable:
        return usable[0]
    if a1200:
        raise ConversionError(f'{title} starts from a floppy disk and needs the Kickstart 3.1 of an Amiga 1200: choose yours in '
                              'Options > Commodore Amiga 1200.')
    raise ConversionError(f'{title} starts from a floppy disk and needs the Kickstart of an Amiga 500 (1.3 is the usual one): choose yours in '
                          'Options > Commodore Amiga.')


# ---- the conversion's work folder and routes ----------------------------------------------------------------------------------
def extract(source: FloppyInput, folder: Path, ntsc: bool, model: int = 500) -> dict:
    """The disks in `folder`, as sectors or as the IPF they are, with the `install.txt` the reference player reads (as `amiga_conversion.extract_install`)."""
    import shutil
    source.data()                       # the files are still the ones that were read
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    images = [folder / f"disk{n}.{'ipf' if disk.format == 'ipf' else 'adf'}" for n, disk in enumerate(source.disks, 1)]
    for image, disk in zip(images, source.disks):
        image.write_bytes(disk.media)
    (folder / 'install.txt').write_text(''.join(f'disk {image.name}\n' for image in images) + (f'start {source.start}\n' if source.start else '')
                                        + (f'model {model}\n' if model != 500 else '') + f'ntsc {int(ntsc)}\n', encoding='utf-8')
    slave = SimpleNamespace(exp_mem=0, base_mem=0, key_exit=-1, version=0, flag_names=())
    return {'install': SimpleNamespace(slave=slave, other_slaves=()), 'slave': b'', 'files': {}, 'custom': (), 'disks': images}


def repeated(route, frames: int) -> list:
    """A route of `SCRIPT_PERIOD` frames played again and again: a game that loads for a minute meets the whole script once it is there."""
    return sorted((begin + start, end + start, kind, code, value) for start in range(0, frames, SCRIPT_PERIOD)
                  for begin, end, kind, code, value in route(min(SCRIPT_PERIOD, frames - start)))


# ---- the disk changes of a route ------------------------------------------------------------------------------------------------
# The player changes the disk by itself when a game polls the drive for another one (native/amiga_machine/amiga_disk_wait.h). A game that only
# waits for fire tells it nothing: here the route's own reference run does. The drive says where the game waits (no cylinder read for a
# while), each other disk is tried there, and the one the game loads from is the right one. How the machine looked just then, a loop of the
# CPU or a picture seen nowhere else, is the game's request (`cues_at`): the player is given it, and changes the disk at once, in the routes
# as in a player's hands. A change that no cue brings back stays in the route, at its fixed frame.
IDLE_FRAMES = 500            # so long without loading: the game may wait for something; a script's fire soon answers it, right disk or not
FIRST_CHANGE = 2000          # the Kickstart and a boot take longer than that
TRY_FRAMES = 3000            # how long a disk has to show that the game reads it
LOADED = 10                  # cylinders: more than the few AmigaDOS reads of any disk put in
MOST_TRIES = 6
LAST_CHANGE = 1500           # before the route's end: the quick state is taken and proved there


def idle_since(cylinders, block: int, first: int) -> int | None:
    """The first frame, from `first` on, of a wait of IDLE_FRAMES in a run's report of its drive."""
    need = IDLE_FRAMES // block
    for start in range(-(-first // block), len(cylinders) - need + 1):
        if all(count <= 2 for count in cylinders[start:start + need]):
            return start * block
    return None


def plan_changes(run, disks: int, start: int, frames: int) -> list[tuple[int, int, str, int, int]]:
    """The disk changes of a route, as its events. `run([(changes, frames), ...])` plays the route with each list of changes and gives the
    `drive` of each report (the cylinders reached in each block of frames)."""
    changes: list = []
    current, after = start, FIRST_CHANGE
    drive = run([(changes, frames)])[0]
    for _ in range(MOST_TRIES):
        block = drive['block']
        idle = idle_since(drive['cylinders'], block, after)
        if drive.get('changed') and not changes:       # the player already does it by itself: an idle drive is then the game being played
            break
        if idle is None or idle + IDLE_FRAMES // 2 > frames - LAST_CHANGE:
            break
        frame = idle + IDLE_FRAMES // 2
        others = [(current + step) % disks for step in range(1, disks)]
        until = min(frames, frame + TRY_FRAMES)
        window = slice(frame // block, until // block)
        tried = run([(changes + [(frame, frame + 1, 'disk', disk, 1)], until) for disk in others])
        stayed = sum(drive['cylinders'][window])
        scores = [sum(result['cylinders'][window]) - stayed for result in tried]
        best = max(range(len(others)), key=lambda n: (scores[n], -n))
        if scores[best] < LOADED:
            after = frame + 1500          # a title, a menu, the game itself: later perhaps
            continue
        current = others[best]
        changes = changes + [(frame, frame + 1, 'disk', current, 1)]
        after = frame + 2 * IDLE_FRAMES
        drive = tried[best] if until == frames else run([(changes, frames)])[0]
    return changes


CUE_FRAMES = 50              # the frames before a change in which the request is looked for, as many as the player watches
CUE_NEAR = (1500, 600)       # around the change, the frames that may belong to the same request
CUE_ELSEWHERE = 20           # the frames of the rest of the route that may look the same
CUE_LATE = 300               # a change with the cues comes no later than that after the one without them
MOST_CUES = 8                # RR_AMIGA_MAX_DISK_CUES


def cues_at(rows, frame: int, disk: int, press: bool) -> list[tuple[str, int, int, int]]:
    """How the game's request before a change at `frame` looks, as cues of the player: (`loop` or `picture`, the address or the digest, the
    disk, fire). `rows`: the (picture digest, CPU address) of each frame of the run. Only what the rest of the run does not show."""
    window = rows[max(0, frame - CUE_FRAMES):frame]
    near = range(frame - CUE_NEAR[0], frame + CUE_NEAR[1])
    found = []
    for kind, column, least in (('loop', 1, 45), ('picture', 0, 20)):
        if not window:
            break
        value, count = Counter(row[column] for row in window).most_common(1)[0]
        if count < least or kind == 'loop' and value >= 0xF80000:      # the Kickstart's own idle loop is every wait
            continue
        if sum(row[column] == value for n, row in enumerate(rows) if n not in near) <= CUE_ELSEWHERE:
            found.append((kind, value, disk, int(press)))
    return found


def cues_hold(before, after) -> bool:
    """Whether a run with the cues made the changes the run without them did (each a list of (frame, disk)), none late, and the cues were
    not wrong more often than right."""
    made = [(change[0], change[1]) for change in after.get('changed', ())]
    return after.get('refused', (0, 0))[1] <= len(made) and len(made) >= len(before) and all(
        disk == wanted and frame <= limit + CUE_LATE for (frame, disk), (limit, wanted) in zip(made, before))
