"""Read-only ROM lookup by the console reader's exact content identity.

Names only order candidates. This private index is never compilation knowledge.
"""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import os
import re
from threading import Event

from .compiled_games import read_json, linked, MAX_GAMES, SKIP
from .library import atomic_json
from . import data_places
from .paths import data_directory, export_directory
from .systems import UnsupportedConsoleError, get_profile, profile_for_path
from .x68000_media import DISK_EXTENSIONS


# Multi-disk games named "(Disk 1 of 2)", "(Disk 2)" or "(Disk B)", of every machine that reads disks (the X68000's since 1.1.9,
# the MSX2+'s since 1.7.4). Grouping only arranges the player's own files: the console reader still hashes every disk, and a
# set keeps the identity of the equivalent M3U. It lives here, outside the fingerprinted compiler modules, so it never
# changes an exported game's stamp.
DISK_TAG = re.compile(r'\(\s*dis[kc]\s+(\d{1,2}|[a-z])(?:\s+of\s+(\d{1,2}))?\s*\)', re.I)
# A file named by its number alone (« Maniac Mansion/Disk 1.d64 »), read as a set member only for a machine whose profile says so
# (`disk_set_by_folder`): its folder then names the game.
BARE_DISK = re.compile(r'(?:dis[kc]|side)[\s_-]*(\d{1,2}|[a-z])(?:\s+of\s+(\d{1,2}))?', re.I)
MAX_SET_DISKS = 10
# A floppy numbered at the end of its name without brackets (« Game Disk 1 », « Game_Disk2 of 3 »), read only for a machine that can tell whether
# such files are one game (`disk_set_unbracketed`): a series of disks that each hold their own programs is named the same way.
UNBRACKETED_DISK = re.compile(r'(?<=[\s_.-])dis[kc][\s_.-]*(\d{1,2}|[a-h])(?:[\s_]*of[\s_]*(\d{1,2}))?$', re.I)
UNBRACKETED = '\0'          # their dump flags: never mixed with bracketed ones
# A CD's number as players and other dumpers also write it, for the kinds of CD only (a kind with `claims`: what the discs hold decides,
# never the name alone): « (CD 2) », « (Disque 2) », « (Disco 2) », « (CD 2 of 3) », « (2 of 3) », or at the end of the name without
# brackets (« Game - Disc 2 », « Game CD2 »).
DISC_TAG = re.compile(r'\(\s*(?:dis[kc]|disque|disco|cd)\s*(\d{1,2})(?:\s*(?:of|sur|de|di|von|/)\s*(\d{1,2}))?\s*\)'
                      r'|\(\s*(\d{1,2})\s*(?:of|sur|/)\s*(\d{1,2})\s*\)', re.I)
TRAILING_DISC = re.compile(r'(?:^|[\s_.-])(?:dis[kc]|disque|disco|cd)[\s_-]*(\d{1,2})(?:\s*(?:of|sur|/)\s*(\d{1,2}))?$', re.I)
# The line a generated M3U carries when its disks are another machine's than the X68000's (whose M3U, the first kind, keeps
# the bytes it always had and is recognised by its extension).
PLAYLIST_MARKER = '# Retro-Recomp system: '


@dataclass(frozen=True)
class DiskSetKind:
    """The disks of one machine: their suffixes, the folder under datas where their generated M3U go, and the marker that
    names the machine in them (None: the X68000's, recognised by the extension as before)."""
    profile: str
    suffixes: tuple
    folder: str
    marked: bool
    by_folder: bool = False     # files named by their number alone are a set too, under their folder's name
    # For suffixes several machines share (a CUE sheet, a CHD): given the files of a set, whether they are this machine's.
    claims: object = None
    # The square brackets after the number describe each disk (TOSEC's « [bootable] »): only a dump code there tells another copy of the set.
    described: bool = False
    most: int = MAX_SET_DISKS   # the disks its player holds
    # Given the files of a whole set numbered without brackets, whether they can only be one game; None: such names are no set.
    unbracketed: object = None


def disk_set_kinds() -> tuple:
    """The X68000's (kept here, so its game stamp does not move), then every profile that declares `disk_set`
    (suffixes, folder)."""
    from .systems import ALL_PROFILES
    kinds = [DiskSetKind('x68', tuple(DISK_EXTENSIONS), 'x68000-sets', False)]
    for profile in ALL_PROFILES:
        declared = getattr(profile, 'disk_set', None)
        if declared:
            kinds.append(DiskSetKind(profile.id, tuple(declared[0]), declared[1], True, bool(getattr(profile, 'disk_set_by_folder', False)),
                                     getattr(profile, 'disk_set_claims', None), bool(getattr(profile, 'disk_set_described', False)),
                                     getattr(profile, 'disk_set_most', MAX_SET_DISKS), getattr(profile, 'disk_set_unbracketed', None)))
    return tuple(kinds)


def disk_kind(path):
    """The kind of a disk file by its suffix, None for a file that is no machine's disk. A ``.dsk`` that carries the
    CPCEMU signature is an Amstrad CPC disk, not a raw MSX one: the CPC converts one disk per game and has no disk set,
    so its disks are never grouped into an MSX2+ playlist (each one is queued, and identified, on its own). A suffix several
    machines' CDs share (a CUE sheet: the CD-i's and the PlayStation's) gives the first of them: `claiming_kinds` gives them all."""
    suffix = Path(path).suffix.casefold()
    kind = next((kind for kind in disk_set_kinds() if suffix in kind.suffixes), None)
    if kind is not None and suffix == '.dsk':
        from .cpc_disk import looks_like_cpc
        if looks_like_cpc(Path(path)):
            return None
    return kind


DISC_GROUP = '\0disc'      # the group of the numbered CDs of one name, whichever machine's: their content names it (claiming_kinds)


def claiming_kinds(files) -> tuple:
    """The kinds that claim sets by content (`claims`) and take every one of these files' suffixes, in the order of the profiles."""
    suffixes = {Path(file).suffix.casefold() for file in files}
    return tuple(kind for kind in disk_set_kinds() if kind.claims and suffixes <= set(kind.suffixes))


def playlist_owner(path):
    """The profile an M3U belongs to when it is not the X68000's: its marker line, or else the one machine whose disk
    suffix every listed file has. None: the X68000's, or unknown."""
    try:
        if Path(path).stat().st_size > 32768:
            return None
        lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    except (OSError, ValueError):
        return None
    owners = set()
    for line in lines:
        line = line.strip()
        if line.startswith(PLAYLIST_MARKER):
            return line[len(PLAYLIST_MARKER):].strip() or None
        if not line or line.startswith('#'):
            continue
        kind = disk_kind(line)
        owners.add(kind.profile if kind and not kind.claims else None)   # a shared suffix names no machine without the marker
    if len(owners) == 1:
        owner = owners.pop()
        return owner if owner and owner != 'x68' else None
    return None


@dataclass
class DiskSets:
    paths: list
    grouped: int = 0
    # (title, missing disk numbers, total) for sets named with gaps.
    incomplete: list = field(default_factory=list)
    # (machine, title, discs, left out) for the sets of a machine that claims them by content, for what the queue says of them;
    # `left out`: (number, name, why) of the discs its game will not hold.
    claimed: list = field(default_factory=list)


# A group naming the disc itself (« (Game Disc) », « (Music Disc) », TOSEC's media label): it tells the discs of one edition apart.
DISC_LABEL = re.compile(r'\([^)]*\b(?:Disc|Disk)\)', re.IGNORECASE)
# The dump codes of a name in square brackets ([a], [a2], [b], [h Group], [T+Fre]): the only groups after a CD's number that make
# another copy of it. TOSEC also describes each disc there ([The Game], [CD-Audio], [DVC], a serial), and marks a verified one [!].
DUMP_CODE = re.compile(r'\[(?:(?:a|b|c|cr|f|h|m|o|p|t|tr|u|v)\d*(?:[ +-][^\]]*)?|T[+-][^\]]*)\]')


def disk_tag(name, by_folder=False, disc=False, described=False, most=MAX_SET_DISKS, unbracketed=False):
    """(prefix, dump flags, number, total) of a disk named as part of a set; `by_folder`: of one named by its number alone too.
    `disc`: of a CD (a kind with `claims`), named as Redump or TOSEC do: every group in parentheses after the number tells an edition
    apart (a region, a revision), so two editions are never one set; in square brackets only a dump code does; and « I » is a Roman
    numeral, not a ninth disc. `described`: the brackets of such a floppy count the same way. `unbracketed`: a number at
    the end of the name without brackets is one too, its flags being UNBRACKETED."""
    stem = Path(name).stem
    match = DISK_TAG.search(stem) or (BARE_DISK.fullmatch(stem) if by_folder else None)
    trailing = False
    if match:
        value, of = match.group(1), match.group(2)
    elif disc and (match := DISC_TAG.search(stem) or TRAILING_DISC.search(stem)):
        value, of = next((match.group(i), match.group(i + 1)) for i in range(1, match.re.groups, 2) if match.group(i))
        trailing = match.re is TRAILING_DISC
    elif unbracketed and (match := UNBRACKETED_DISK.search(stem)):
        value, of = match.groups()
        trailing = True
    else:
        return None
    if disc and value.casefold() == 'i':
        return None
    number = int(value) if value.isdigit() else ord(value.casefold()) - ord('a') + 1
    total = int(of) if of else None
    if number < 1 or (total is not None and not number <= total <= most):
        return None
    # "[a]" alternate dumps form their own set, never mixed with the originals.
    rest = stem[match.end():]
    if disc:
        flags = ''.join(' ' + group for group in re.findall(r'\[[^\]]*\]|\([^)]*\)', rest)
                        if group.startswith('(') and not DISC_LABEL.fullmatch(group) or DUMP_CODE.fullmatch(group))
    else:
        flags = ''.join(group for group in re.findall(r'\[[^\]]*\]', rest) if not described or DUMP_CODE.fullmatch(group))
    if match.re is UNBRACKETED_DISK:
        flags = UNBRACKETED
    prefix = stem[:match.start()]
    return (prefix.rstrip(' -_.') if trailing else prefix.rstrip()), flags, number, total


def tag_for(path, kind):
    """`disk_tag` of a file of that kind."""
    return disk_tag(Path(path).name, kind.by_folder, bool(kind.claims), kind.described, kind.most, kind.unbracketed is not None)


def _normalized(path):
    # No resolve(): on a network share it would open every disk of the folder.
    return os.path.normcase(os.path.abspath(path))


def playlist_disks(path):
    """Disks a player's own M3U names, in its order, resolved like the console reader."""
    try:
        if path.stat().st_size > 32768:
            return []
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except (OSError, ValueError):
        return []
    disks = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or '\x00' in line or '://' in line:
            continue
        value = Path(line)
        disks[_normalized(value if value.is_absolute() else path.parent / value)] = None
    return list(disks)


def grouped_files(path):
    """The player's own files behind a playlist this module wrote under datas (disk_sets), as they are named; empty for any other file."""
    path = Path(path)
    if path.suffix.casefold() != '.m3u':
        return []
    try:
        lines = path.read_text(encoding='utf-8').splitlines() if path.stat().st_size <= 32768 else []
    except (OSError, ValueError):
        return []
    return [line for line in lines[1:] if line and not line.startswith('#')] if lines[:1] == [GROUPED] else []


def _remembered_machine(path):
    """The machine an earlier scan named a disc file or a playlist for, its files unchanged since (disc_digests); None when no scan did.
    Nothing of a disc is read."""
    from . import disc_digests
    path = Path(path)
    known = disc_digests.known_identity(path)
    if known is None and path.is_file() and path.resolve() != path:     # the window queues resolved paths (a mapped drive)
        known = disc_digests.known_identity(path.resolve())
    return known['system'] if known else None


def _kept_by(playlist):
    """(the files a player's own M3U keeps out of the queue, the discs it names that are no claiming machine's). A suffix several
    machines share (a CUE sheet, a CHD) is kept out only when that machine claims those discs: another machine may read no playlist at
    all, and its discs are queued as they were. What a scan remembers of the playlist is asked before any disc is opened."""
    kept, refused, shared = set(), set(), []
    for disk in playlist_disks(playlist):
        kind = disk_kind(disk)
        if kind and kind.claims:
            shared.append(disk)
        else:
            kept.add(disk)
    if shared:
        owner = _remembered_machine(playlist)
        kinds = claiming_kinds(shared)
        if (owner in {kind.profile for kind in kinds}
                or owner is None and any(_claims(kind, [Path(disk) for disk in shared]) for kind in kinds)):
            kept.update(shared)
        else:
            refused.update(shared)
    return kept, refused


LEFT_OUT = '# retrorecomp-left-out\t'      # a playlist the queue writes: the discs of the set its game will not hold


def _claims(kind, files, ask=None):
    """The machine's answer (`ask`: to another question than `claims`); a disc its reader fails on (a damaged sheet) costs its set, never the import."""
    try:
        return (ask or kind.claims)(files)
    except Exception:
        return False


def _claim(kind, files, target):
    """What the machine says of a set of its shared suffix: False, or true with the discs left out. A scan's memory comes first: a set
    another machine is known to read, or one already identified for this machine, costs no disc."""
    if any(_remembered_machine(file) not in (None, kind.profile) for file in files):
        return False
    if target.is_file() and _remembered_machine(target) == kind.profile:
        try:
            lines = target.read_text(encoding='utf-8').splitlines()
        except (OSError, ValueError):
            lines = []
        return True, tuple((int(number), name, why) for number, name, why in
                           (line[len(LEFT_OUT):].split('\t', 2) for line in lines if line.startswith(LEFT_OUT)))
    claim = _claims(kind, files)
    return (True, tuple(claim) if isinstance(claim, tuple) else ()) if claim else False


def _playlist_path(directory, name, disks):
    digest = hashlib.sha256('\0'.join(os.path.normcase(str(path)) for path in disks).encode('utf-8', 'surrogateescape')).hexdigest()[:16]
    return directory / digest / (name + '.m3u')


GROUPED = '# Retro-Recomp: disks grouped by name; the originals stay in place.'


def _write_playlist(directory, name, disks, marker=None, left_out=()):
    lines = [str(path) for path in disks]
    target = _playlist_path(directory, name, disks)
    text = (GROUPED + '\n'
            + (PLAYLIST_MARKER + marker + '\n' if marker else '')
            + ''.join(f'{LEFT_OUT}{number}\t{disk}\t{why}\n' for number, disk, why in left_out) + '\n'.join(lines) + '\n')
    try:
        if target.read_text(encoding='utf-8') == text:
            return target
    except (OSError, ValueError):
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(text, encoding='utf-8', newline='\n')
    os.replace(temporary, target)
    return target


SHEETS = ('.cue', '.ccd')


def _one_per_disc(disks):
    """The members of a set, one per disc: an image that a sheet of the same name beside it describes (« (Disc 1).cue » and
    « (Disc 1).img », a CloneCD set) is that sheet's, not a disc of its own."""
    disks = list(disks)
    sheets = {(os.path.normcase(str(Path(disk[4]).parent)), Path(disk[4]).stem.casefold()) for disk in disks
              if Path(disk[4]).suffix.casefold() in SHEETS}
    return [disk for disk in disks if Path(disk[4]).suffix.casefold() in SHEETS
            or (os.path.normcase(str(Path(disk[4]).parent)), Path(disk[4]).stem.casefold()) not in sheets]


def _complete_described(groups, membership):
    """The sets of a machine whose dump codes sit on single disks (« (Disk 1 of 2)[cr X] » beside a plain « (Disk 2 of 2) »: only the first was
    changed): a set with disks missing takes each from the other sets of its title, when one alone has it. Two sets that complete each
    other become one."""
    def missing(group):
        numbers = {disk[2] for disk in group.values()}
        return set(range(1, max((disk[3] or disk[2] for disk in group.values()), default=0) + 1)) - numbers

    for key in list(groups):
        if key not in groups or not missing(groups[key]):
            continue
        others = [other for other in groups if other != key and (other[:2], other[3]) == (key[:2], key[3])]
        found = {}
        for number in missing(groups[key]):
            having = [(other, name, disk) for other in others for name, disk in groups[other].items() if disk[2] == number]
            if len(having) != 1:
                break
            found[number] = having[0]
        else:
            groups[key].update({name: disk for _, name, disk in found.values()})
            for other in {other for other, _, _ in found.values()}:
                if missing(groups[other]) and set(groups[other]) <= set(groups[key]):      # wholly in this set: no game of its own
                    del groups[other]
                    membership.update({name: key for name, old in membership.items() if old == other})


def disk_sets(paths, directory=None):
    """Queue each multi-disk set once, as an ordered playlist.

    Disks named by a player's own M3U in the list stay inside it. Other disks
    of one folder that share a title, dump flags and machine (by suffix,
    disk_set_kinds) become one generated M3U under datas, in the machine's
    folder (or `directory` when given); nothing is written beside the ROMs.
    The other disks of an explicitly added one join it. A set that repeats a
    disk number, disagrees on its size or exceeds the disks its machine takes
    (`DiskSetKind.most`, ten for most) is left as separate files.
    """
    paths = [Path(path) for path in paths]
    covered, refused = set(), set()
    for path in paths:
        if path.suffix.casefold() == '.m3u' and path.is_file():
            kept, passed = _kept_by(path)
            covered |= kept
            refused |= passed
    groups, membership, listed, folders = {}, {}, set(), {}
    kinds = disk_set_kinds()
    suffixes = {suffix for kind in kinds for suffix in kind.suffixes}
    for path in paths:
        kind = disk_kind(path)
        tag = tag_for(path, kind) if kind else None
        if not tag or not path.is_file():
            continue
        name = _normalized(path)
        if name in covered:
            continue
        parent = os.path.normcase(os.path.abspath(path.parent))
        key = (parent, tag[0].casefold(), tag[1].casefold(), DISC_GROUP if kind.claims else kind.profile)
        if parent not in folders:
            try:
                folders[parent] = [Path(entry.path) for entry in os.scandir(path.parent)
                                   if Path(entry.name).suffix.casefold() in suffixes and entry.is_file()]
            except OSError:
                folders[parent] = []
        if key not in groups:
            groups[key] = {}
            for sibling in [path, *folders[parent]]:
                same = disk_kind(sibling)
                other = tag_for(sibling, same) if same else None
                if (other and (DISC_GROUP if same.claims else same.profile) == key[3]
                        and (other[0].casefold(), other[1].casefold()) == key[1:3]
                        and _normalized(sibling) not in covered):
                    groups[key].setdefault(_normalized(sibling), (*other, sibling))
        membership[name] = key
        listed.add(name)
    described = {kind.profile for kind in kinds if kind.described}
    if any(key[3] in described for key in groups):
        loose = {key: group for key, group in groups.items() if key[3] in described and key[2] != UNBRACKETED}
        whole = set(loose)
        _complete_described(loose, membership)
        for key in whole - set(loose):
            del groups[key]
    result, emitted, left = [], set(), set()
    grouped, incomplete, claimed = 0, [], []
    by_profile = {kind.profile: kind for kind in kinds}
    for path in paths:
        name = _normalized(path) if path.suffix.casefold() in suffixes else None
        if name in covered:
            continue
        key = membership.get(name)
        if key is None or key in left:
            result.append(path)
            continue
        if key in emitted:
            continue
        emitted.add(key)
        disks = sorted(_one_per_disc(groups[key].values()), key=lambda disk: disk[2])
        # Absolute: the generated playlist lives elsewhere than the disks.
        files = [Path(os.path.abspath(disk[4])) for disk in disks]
        numbers = [disk[2] for disk in disks]
        totals = {disk[3] for disk in disks if disk[3]}
        total = max(totals or numbers)
        kind = by_profile.get(key[3])
        clash = len(set(numbers)) != len(numbers) or len(totals) > 1 or total > (kind.most if kind else MAX_SET_DISKS)
        prefix, flags = disks[0][0], disks[0][1].replace(UNBRACKETED, '')
        name = (prefix + flags).strip()
        missing = sorted(set(range(1, total + 1)) - set(numbers))
        title = name or (kind is not None and kind.by_folder and files[0].parent.name) or 'Disks'
        left_out = ()
        if key[2] == UNBRACKETED and (clash or missing or len(files) < 2
                                      or not all(disk[3] for disk in disks) and not _claims(kind, files, kind.unbracketed)):
            left.add(key)                 # each file stays where it was in the queue
            result.append(path)
            continue
        if kind is None:
            # Numbered CDs: the first machine whose content check takes them (the CD-i, the PlayStation). A lone disc with nothing
            # missing is queued as it is, whatever it holds; a set a playlist of the player already showed to be another machine's is
            # not judged twice.
            claim = False
            if not clash and (len(files) > 1 or missing) and not any(_normalized(file) in refused for file in files):
                for kind in claiming_kinds(files):
                    claim = _claim(kind, files, _playlist_path(directory or data_directory() / kind.folder, title, files))
                    if claim:
                        break
            if not claim:
                left.add(key)             # no machine's set: each of its files stays where it was in the queue
                result.append(path)
                continue
            left_out = claim[1]
        folder = directory or data_directory() / kind.folder
        if clash:
            result.extend(file for file in files if _normalized(file) in listed)
            continue
        if missing:
            # Full name: an alternate dump's flags tell it from a complete set.
            incomplete.append((name or files[0].stem, missing, total))
        if len(files) == 1:
            result.append(files[0])
            continue
        try:
            result.append(_write_playlist(folder, title, files, kind.profile if kind.marked else None, left_out))
            grouped += 1
            if kind.claims:
                claimed.append((kind.profile, prefix, len(files), left_out))
        except (OSError, ValueError):       # ValueError: a name that is not UTF-8
            result.extend(files)
    return DiskSets(result, grouped, incomplete, claimed)


def rom_folders(preferences):
    saved = preferences.get('rom_paths', {})
    if not isinstance(saved, dict):return {}
    result = {}
    for system, raw in saved.items():
        try:
            get_profile(system)
            if not isinstance(raw, str) or not raw.strip():continue
            path = Path(raw.strip()).expanduser()
            result[system] = path if path.is_absolute() else export_directory()/path
        except (ValueError, OSError):pass
    return result


def real_place(path) -> str:
    """Where a path really is once its links are followed: two paths of one folder have the same."""
    return os.path.normcase(os.path.realpath(path))


def walk_files(root, extensions, cancel=None) -> list:
    """The files of `root` and its folders with these suffixes: the front-ends' artwork folders and depths past 12 are left out, at
    most MAX_GAMES. A folder that is a link is entered like another, each real folder once, and never one that holds `root`."""
    root, files = Path(root), []
    top = real_place(root)
    places, seen = {root: top}, {top}

    def new(path) -> bool:
        place = real_place(path) if linked(path) else os.path.join(places[path.parent], os.path.normcase(path.name))
        if place in seen or top.startswith(os.path.join(place, '')):
            return False
        places[path] = place
        seen.add(place)
        return True
    for base, dirs, names in os.walk(root, followlinks=True):
        if (cancel is not None and cancel.is_set()) or len(files) >= MAX_GAMES:break
        folder = Path(base)
        if len(folder.relative_to(root).parts) >= 12:dirs[:] = []
        dirs[:] = [d for d in dirs if d.casefold() not in SKIP and new(folder/d)]
        files.extend(folder/n for n in names if Path(n).suffix.casefold() in extensions)
    return files[:MAX_GAMES]


def search_folders(preferences, system) -> list:
    """Where to look for a machine's ROMs: the folder saved in `rom_paths` first, then the folders of the ROM root's mapping
    (rom_folder_map), each once, those that exist."""
    from .rom_folder_map import mapped_folders
    folders = []
    saved = rom_folders(preferences).get(system)
    for folder in ([saved] if saved else []) + mapped_folders(preferences, system):
        if folder.is_dir() and all(real_place(folder) != real_place(other) for other in folders):
            folders.append(folder)
    return folders


class RomSources:
    path = data_places.Kept()

    def __init__(self, directory=None):
        self.directory = Path(directory or data_directory())
        self.path = data_places.file('rom-index.json', self.directory)
        try:self.records = read_json(self.path).get('files', {})
        except (OSError, ValueError):self.records = {}
        if not isinstance(self.records, dict):self.records = {}

    def identify(self, path, system) -> str:
        """The identity of the game in `path` (the first, for a file that holds several: `identities`)."""
        return next(iter(self.identities(path, system)), '')

    def identities(self, path, system) -> list:
        """The identities of the game(s) in `path`: one, or one per game of a file that holds several (`batch.source_variants`)."""
        from .batch import read_source, source_variants
        path = Path(path).expanduser().resolve()
        stat = path.stat()
        if path.is_dir() and not linked(path) and getattr(get_profile(system), 'accepts_folders', False):
            # A game folder is its own source. Never cached: a folder's own date says nothing of the files inside it.
            return [get_profile(system).read_rom(path).sha256]
        if not path.is_file() or linked(path):return []
        signature = [stat.st_size, stat.st_mtime_ns]
        key = os.path.normcase(str(path))
        old = self.records.get(key, {})
        # Neo Geo sets may depend on parent ZIPs: validate that context afresh.
        if (system != 'ng' and isinstance(old, dict) and old.get('system') == system
                and old.get('stamp') == signature):
            return list(old.get('identities') or [old.get('identity', '')])
        profile = profile_for_path(path, system)
        games = []
        try:
            found = [read_source(profile, path).sha256]
        except UnsupportedConsoleError as refused:
            # Read first, ask for the games only when the reader refused the file as several (as batch.identify_all).
            games = source_variants(profile, path) if getattr(refused, 'refusal', None) else []
            if not games:
                raise
            found = [read_source(profile, path, key).sha256 for key, _ in games]
        self.records[key] = dict(system=system, identity=found[0], stamp=signature, **({'identities': found} if games else {}))
        return found

    def matches(self, path, game):
        try:return game.identity in self.identities(path, game.system)
        except Exception:return False       # whatever a reader raises on a damaged file, only that file is left out

    def candidates(self, preferences, system, cancel) -> list:
        """The ROM files of a machine's folders (search_folders); in a shared arcade folder, its sets only."""
        from .rom_folder_map import keeper
        extensions = {*get_profile(system).extensions, '.zip', '.bin', '.rom', '.sc'}
        files = []
        for folder in search_folders(preferences, system):
            keep = keeper(preferences, system, folder)
            files.extend(path for path in walk_files(folder, extensions, cancel) if keep is None or keep(path))
        if system == 'x68':
            # A multi-disk set has its own identity, never one disk's.
            files = disk_sets(files, self.directory / 'x68000-sets').paths
        return files[:MAX_GAMES]

    def resolve(self, games, preferences, *, known=(), cancel=None, progress=lambda title:None, search=True):
        """Worker-only: bounded recursive lookup, ZIPs included, no writes to ROMs. `search` False: only the paths already known are looked at,
        no folder is walked (what runs by itself, never at the player's word)."""
        cancel = cancel or Event()
        candidates = {}
        resolved = []
        for game in games:
            if cancel.is_set():break
            progress(game.title)
            direct = [game.source, *(g.source for g in known if
                g.system == game.system and g.identity == game.identity)]
            try:
                report = read_json(game.report)
                direct += [report.get('source_rom', ''), report.get('rom', {}).get('path', '')]
            except (OSError, ValueError, TypeError):pass
            source = next((Path(p) for p in dict.fromkeys(direct) if p and self.matches(p, game)), None)
            if source is None and search:
                if game.system not in candidates:
                    candidates[game.system] = self.candidates(preferences, game.system, cancel)
                if candidates[game.system]:
                    from .cover_titles import normalized
                    title = normalized(game.title, base=True)
                    ordered = sorted(candidates[game.system], key=lambda p:(
                        normalized(p.stem, base=True) != title, str(p).casefold()))
                    for path in ordered:
                        if cancel.is_set():break
                        if self.matches(path, game):
                            source = path
                            break
            resolved.append((game, source))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(self.path, {'schema':1, 'files':dict(list(self.records.items())[-MAX_GAMES:])})
        return resolved
