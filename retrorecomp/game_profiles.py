"""Custom settings per game, the converter's half (docs/HOST_KIT.md decision D36).

A game may run on its own settings file, a **profile**, `<exe folder>/datas/profiles/<name>`, instead of its console folder's
base file `datas/Retro-Recomp.ini`. Only Retro-Recomp applies one: it starts the game with `RETRO_RECOMP_SETTINGS=<name>` in
the child's environment (`launch_environment`), and never for a multiplayer session. The native side (`rrhk_settings_path`,
`native/hostkit/shell/rrhk_input.c`) reads that name, refuses a name that is not a bare file name, and then reads and writes
the profile for everything except the base-only keys.

What lives here:

* `profile_name_ok`: the same test as the native `rrhk_profile_name_ok`, so a name the converter writes is never refused by
  the game (`tests/test_game_profiles.py` runs the vectors of `tools/hostkit_profiles/checks.c` through it);
* `profile_file_name`: the file name of a game's profile, from its executable's name;
* `create_profile`: the first copy of the machine's settings, without the base-only keys, under a header section the game
  ignores (`[Retro-Recomp.Profile]`); the same function re-copies it for « Reset custom settings »;
* `supported`: an export built by converter 1.10.0 or before predates D36 and ignores the variable;
* `launch_environment`: the environment of a launch by Retro-Recomp.

Whether the line is ticked is the key `enabled` of the profile's header, which the game's F2 row writes too (D36, 3 December
2026: `header_enabled`, `set_enabled`, `enabled`); the library's tick (`compiled-games.json`, `Game.custom_settings`) is a copy
for converter 1.12.1, read only for a profile of 1.12.1 that has no such key. The profile is a setting of the game, not an input of any stamp: this module is an interface module.
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path

from . import __version__
from .updater import parse_version

ENV = 'RETRO_RECOMP_SETTINGS'
# A launch that asks for the console's settings whatever the game's switch says (`RetroRecomp.py play --no-profile`): the game
# then neither reads its own profile nor offers to switch for that run's start (D36, 3 December 2026).
SHARED_ENV = 'RETRO_RECOMP_SETTINGS_SHARED'
SCHEMA = 1
HEADER_SECTION = 'Retro-Recomp.Profile'
MAX_NAME = 200
# A converter built at this version or before made the export with a host that ignores the variable.
LAST_WITHOUT_PROFILES = (1, 10, 0)
# Consoles whose runtime does not read the variable: the LCD handhelds' player keeps each game's few settings in the game's own folder already
# (native/gamewatch_player). ScummVM reads it since patch 0005.
NOT_OFFERED: frozenset = frozenset({'gnw'})
# A machine's former preferences file, beside the executable, read while datas holds no Retro-Recomp.ini
# (RrhkMachine.legacy_ini; `tests/test_game_profiles.py` compares this table with the adapters).
LEGACY_INI = {'sms': 'SMSRecomp.ini', 'gg': 'SMSRecomp.ini'}

_FORBIDDEN = '/\\:*?"<>|'
_DEVICES = ('CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$')
_NUMBERED = ('COM', 'LPT')


def _length(name: str) -> int:
    """The length the native check counts: wide characters (16 bits on Windows, 32 elsewhere)."""
    return len(name.encode('utf-16-le')) // 2 if os.name == 'nt' else len(name)


def _ascii_upper(text: str) -> str:
    return ''.join(c.upper() if c < '\x80' else c for c in text)


def profile_name_ok(name) -> bool:
    """`rrhk_profile_name_ok` of native/hostkit/shell/rrhk_input.c, character for character: a bare file name, no
    separator, drive or stream colon, no wildcard or control character, not '.' or '..', no trailing dot or space, no Windows
    device name (with or without an extension), at most 200 characters; other scripts are fine."""
    if not isinstance(name, str) or not name:
        return False
    try:
        name.encode('utf-8')                # the game reads it as UTF-8 off Windows
        length = _length(name)
    except UnicodeEncodeError:
        return False
    if length > MAX_NAME:
        return False
    if any(ord(c) < 32 or ord(c) == 127 or c in _FORBIDDEN for c in name):
        return False
    if name in ('.', '..') or name[-1] in '. ':
        return False
    stem = name.split('.', 1)[0].rstrip(' ')
    upper = _ascii_upper(stem)
    if upper in _DEVICES:
        return False
    return not (len(upper) == 4 and upper[:3] in _NUMBERED and upper[3] in '0123456789')


def _executable_stem(executable) -> str:
    name = Path(executable).name
    return name[:-4] if name.lower().endswith('.exe') else name


def profile_file_name(executable) -> str:
    """The profile's file name: the executable's name without a final '.exe' (never Path.stem: a Linux game called
    'Super Mario Bros. 3' has no extension) and '.ini'. A name the native check would refuse (an executable called CON, a
    name of 300 characters) gets a safe name that is the same every time: the unusable characters replaced, cut, and a
    short hash of the executable's own name so that two such games of one folder never share a profile."""
    stem = _executable_stem(executable)
    plain = stem + '.ini'
    if profile_name_ok(plain):
        return plain
    cleaned = ''.join('_' if (ord(c) < 32 or ord(c) == 127 or c in _FORBIDDEN or 0xd800 <= ord(c) <= 0xdfff) else c
                      for c in stem).strip(' .') or 'game'
    digest = hashlib.sha256(stem.encode('utf-8', 'surrogatepass')).hexdigest()[:8]
    while cleaned:
        candidate = f'{cleaned}-{digest}.ini'
        if profile_name_ok(candidate):
            return candidate
        cleaned = cleaned[:-1]
    return f'game-{digest}.ini'


def profiles_folder(executable) -> Path:
    return Path(executable).parent / 'datas' / 'profiles'


def profile_path(executable) -> Path:
    return profiles_folder(executable) / profile_file_name(executable)


def has_profile(executable) -> bool:
    try:
        return profile_path(executable).is_file()
    except OSError:
        return False


def offered(game) -> bool:
    """Custom settings exist for this game's console."""
    return game.system not in NOT_OFFERED


def supported(game) -> bool:
    """The export was built by a converter after 1.10.0, whose host reads the variable: its version, or the newest version
    that would leave it as it is (`compatible`), is above 1.10.0. A development build or an unknown version is not."""
    if not offered(game):
        return False
    for text in (game.version, getattr(game, 'compatible', '')):
        found = parse_version(text)
        if found is not None and found > LAST_WITHOUT_PROFILES:
            return True
    return False


# ---- the copy -------------------------------------------------------------------------------------------------------

_SECTION = re.compile(r'^\s*\[([^\]]*)\]')
_ENTRY = re.compile(r'^\s*([^=;#\s][^=]*?)\s*=')
_OPTIONS = re.compile(r'[^.]+\.options')
_FRAME = re.compile(r'[^.]+\.frame')
_GAMEPAD = re.compile(r'[^.]+\.gamepad\.player\d+')


def is_base_only(section: str, key: str) -> bool:
    """The keys that never leave the base file (D36): the interface language, which gamepad is which player, this PC's audio
    output, the Neo Geo's AES/MVS key, the pads' light (D61), the F12 recording section and each game's framing ([<Console>.Frame], D68: it is
    keyed by the game already). Sections and keys compare without case, as the game's reader does."""
    section, key = section.strip().lower(), key.strip().lower()
    if section == 'interface':
        return key == 'language'
    if section in ('fallbackrecording', 'mice', 'lightgun') or section.startswith('wheel.'):      # [Mice], [LightGun], [Wheel.<device>]: this PC's two mice, gun border, wheels
        return True
    if section == 'neogeo.runtime':
        return key == 'aes'
    if section == 'manettes':
        return key == 'pad_light'          # HOST_KIT D61: this PC's pads, never a game's own
    if _FRAME.fullmatch(section):
        return True
    if _OPTIONS.fullmatch(section):
        return key == 'audio_device'
    return bool(_GAMEPAD.fullmatch(section)) and key in ('device', 'name')


def strip_base_only(text: str) -> str:
    """`text` of an ini file without the base-only keys; a section left with nothing but what was taken out goes with it.
    Comments, blank lines, line endings and every other key stay as they are."""
    blocks = [[None, []]]                              # [section name, its lines]; the first block is before any section
    for line in text.splitlines(keepends=True):
        found = _SECTION.match(line)
        if found:
            blocks.append([found.group(1), [line]])
        else:
            blocks[-1][1].append(line)
    kept = []
    for section, lines in blocks:
        if section is None:
            kept.extend(lines)
            continue
        body, dropped, keys = [lines[0]], False, False
        for line in lines[1:]:
            entry = _ENTRY.match(line)
            if entry and is_base_only(section, entry.group(1)):
                dropped = True
                continue
            keys |= bool(entry)
            body.append(line)
        if dropped and not keys:
            continue
        kept.extend(body)
    return ''.join(kept)


def _decode(data: bytes) -> tuple[str, str]:
    """An ini file as the game's reader sees it: UTF-16 with a byte-order mark (Windows may write one), else UTF-8 (a mark
    kept), bytes that are not text carried through unchanged."""
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16'), 'utf-16'
    if data[:3] == b'\xef\xbb\xbf':
        return data[3:].decode('utf-8', 'surrogateescape'), 'utf-8-sig'
    return data.decode('utf-8', 'surrogateescape'), 'utf-8'


def base_source(executable, system: str) -> Path | None:
    """The file a profile starts from, as the game reads the machine's settings: `datas/Retro-Recomp.ini`, else (Master
    System and Game Gear only) the former `SMSRecomp.ini` beside the executable while no base file exists. None: the
    machine has no settings file yet, the profile then starts empty and the game uses its defaults."""
    folder = Path(executable).parent
    for candidate in (folder / 'datas' / 'Retro-Recomp.ini',
                      folder / LEGACY_INI[system] if system in LEGACY_INI else None):
        if candidate is not None and candidate.is_file():
            return candidate
    return None


def profile_text(game, *, version: str = __version__, enabled: bool = True) -> bytes:
    """The bytes of a new profile for `game`: its header (with `enabled`, the switch the game and both windows share), then the
    machine's settings without the base-only keys."""
    source = base_source(game.executable, game.system)
    text, encoding = '', 'utf-8'
    if source is not None:
        text, encoding = _decode(source.read_bytes())
    newline = '\r\n' if '\r\n' in text or (not text and os.name == 'nt') else '\n'
    header = newline.join((f'[{HEADER_SECTION}]', f'schema={SCHEMA}', f'enabled={int(bool(enabled))}', f'system={game.system}',
                           f'identity={game.identity}', f'created_with={version}', '')) + newline
    body = strip_base_only(text)
    return (header + body).encode(encoding, 'strict' if encoding == 'utf-16' else 'surrogateescape')


def create_profile(game, *, replace: bool = False, version: str = __version__) -> Path:
    """Make the game's profile from the machine's settings; the file as it was when `replace` is False and it exists.
    Written beside its place and moved over it, so a game never reads half a file. The caller makes sure the game is not
    running (the game itself never creates `datas/profiles`, and a profile deleted while it runs is not created again)."""
    target = profile_path(game.executable)
    if target.is_file() and not replace:
        return target
    data = profile_text(game, version=version, enabled=enabled(game) if target.is_file() else True)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='profile.', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return target


# ---- a launch ---------------------------------------------------------------------------------------------------------

# ---- the switch: one key of the header (D36, 3 December 2026) -----------------------------------------------------------
# `enabled` (1 or 0) in [Retro-Recomp.Profile] is the only state of « Custom settings ». The game's F2 row « Settings: Shared /
# This game » writes it, and so do the front-end's and Compiled Games' line and `RetroRecomp.py profile`; all of them read it, so
# every place shows the same thing. A game started without the variable (double-click, a launcher) follows it too. A profile made
# by converter 1.12.1 has no such key: its tick in compiled-games.json stands for it until the switch is first written. That tick
# is still written for converter 1.12.1 (one version back), never read when the header says.

_HEADER_LINE = re.compile(r'^\s*\[\s*' + re.escape(HEADER_SECTION) + r'\s*\]', re.IGNORECASE)
_ENABLED_LINE = re.compile(r'^\s*enabled\s*=\s*(\S*)', re.IGNORECASE)


def _header_lines(text: str) -> tuple[list[str], int, int]:
    """The lines of `text` (ends kept), the index of the header section's line (-1: none) and of its `enabled` line (-1: none)."""
    lines = text.splitlines(keepends=True)
    header = enabled_line = -1
    for index, line in enumerate(lines):
        if header < 0:
            if _HEADER_LINE.match(line):
                header = index
            continue
        if _SECTION.match(line):
            break
        if _ENABLED_LINE.match(line):
            enabled_line = index
            break
    return lines, header, enabled_line


def header_enabled(executable) -> bool | None:
    """The switch as the profile's header holds it: True, False, or None (no profile, or a profile of converter 1.12.1 without
    the key). A value other than 1 is off, as the game reads it."""
    try:
        text, _ = _decode(profile_path(executable).read_bytes())
    except OSError:
        return None
    lines, header, line = _header_lines(text)
    if header < 0 or line < 0:
        return None
    return _ENABLED_LINE.match(lines[line]).group(1).strip() == '1'


def set_enabled(executable, value: bool) -> None:
    """Write the switch in the profile's header, every other byte as it was (the file's encoding and line ends kept); written
    beside its place and moved over it. OSError when the profile is missing or cannot be written."""
    target = profile_path(executable)
    text, encoding = _decode(target.read_bytes())
    lines, header, line = _header_lines(text)
    newline = '\r\n' if '\r\n' in text else '\n'
    entry = f'enabled={int(bool(value))}'
    if line >= 0:
        old = lines[line]
        lines[line] = entry + old[len(old.rstrip('\r\n')):]
    elif header >= 0:
        lines.insert(header + 1, entry + newline)
        if not lines[header].endswith(('\n', '\r')):
            lines[header] += newline
    else:
        lines[:0] = [f'[{HEADER_SECTION}]{newline}', entry + newline]
    data = ''.join(lines).encode(encoding, 'strict' if encoding == 'utf-16' else 'surrogateescape')
    descriptor, temporary = tempfile.mkstemp(prefix='profile.', suffix='.tmp', dir=target.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def enabled(game) -> bool:
    """The switch of `game`: its header's, or, for a profile of converter 1.12.1 without the key, its tick in the library."""
    value = header_enabled(game.executable)
    return bool(getattr(game, 'custom_settings', False)) if value is None else value


# ---- a launch ---------------------------------------------------------------------------------------------------------

def active(game) -> bool:
    """The switch is on and the profile is there: the launch passes it, and the line shows ticked."""
    return supported(game) and has_profile(game.executable) and enabled(game)


def launch_environment(game, *, session: bool = False, profile: bool | None = None) -> dict:
    """The environment of a game started by Retro-Recomp: the converter's own, with RETRO_RECOMP_SETTINGS set to the profile's
    name when the game's switch is on and its profile exists, and never otherwise (a value inherited from the converter's own
    environment does not pass). Never in a multiplayer session: every seat keeps the machine's settings. A profile of converter
    1.12.1 ticked in the library gets the key now (the game is not running yet), so a start by double-click follows it too.
    `profile` (the command line's --profile / --no-profile): True passes the profile whatever its switch, False asks the game
    for the console's settings (SHARED_ENV); None follows the switch."""
    environment = dict(os.environ)
    environment.pop(ENV, None)
    environment.pop(SHARED_ENV, None)
    if session:
        return environment
    if profile is False:
        environment[SHARED_ENV] = '1'
        return environment
    if profile and supported(game) and has_profile(game.executable):
        environment[ENV] = profile_file_name(game.executable)
        return environment
    if active(game):
        if header_enabled(game.executable) is None:
            try:
                set_enabled(game.executable, True)
            except OSError:
                pass                       # the variable still carries it for this start
        environment[ENV] = profile_file_name(game.executable)
    return environment


# ---- the line of the games list, as the window and the command line tick it ------------------------------------------------

def tick(game, inventory) -> bool:
    """Tick « Custom settings » for `game` (the first time, the machine's settings are copied into its profile; an existing
    profile stays as it is): the header's switch on. False when the console's export cannot use one (`supported`); OSError
    when the profile cannot be written. The window's line and `RetroRecomp.py profile enable` both come here."""
    if not supported(game):
        return False
    create_profile(game)
    set_enabled(game.executable, True)
    inventory.set_custom_settings(game, True)
    return True


def untick(game, inventory) -> None:
    """Untick the line: the header's switch off; the profile stays, and ticking again uses it as it was."""
    if has_profile(game.executable):
        set_enabled(game.executable, False)
    inventory.set_custom_settings(game, False)
