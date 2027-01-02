"""One game of the collection made once more, for the Android app.

A phone's game is a second product of the ordinary conversion: the same C, from the same dump, core, firmware and video standard as the game
of the PC, compiled by the same tools for Android (android_kit). The conversion runs whole in a folder of its own, `.build/android/<game>`,
and what it publishes stays there and goes: the PC's game, its report and its receipt are never written. « PC and Android » makes both from one
conversion (`make_beside`). What is left is a folder with three files for the phone: the game, `card.json` (what the app shows and compares) and `cover.png`,
and what the machine's profile adds (`phone_files`: an LCD handheld's `console.png`);
android_copies keeps it.

An interface module: no game of the PC is built with it, so it is in no stamp of theirs. A phone's game carries its own mark, `made`.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

from . import android_kit
from .paths import ASSETS, ROOT

CONTRACT = 1                # what the app and a game ask of each other (start.c, rr_android.c): the app refuses a game of a later one. A machine may ask for more (`contract`)
HERE = ASSETS / 'assets/android'
# The machines whose games were built and compared on a phone, one or more games each (arm64/README.md).
MACHINES = ('sms', 'gg', 'sg1000', 'coleco', 'zxs', 'cpc', 'msx', 'msx2', 'gb', 'gbc', 'nes', 'pce', 'gnw')
_LINE = re.compile(r'^\s*(\d+)\s+RCDATA\s+"(.+)"\s*$')
_INCLUDE = re.compile(r'^#include\s+"(.+)"\s*$')
_SETTING = re.compile(r'^(?!CMAKE_|SDL2_|FETCHCONTENT_|BUILD_TESTING)([A-Za-z_][A-Za-z0-9_]*):(UNINITIALIZED|BOOL|STRING|FILEPATH|PATH)=(.*)$')


class NotForPhone(RuntimeError):
    """Said to the player: why this game cannot be made for the phone."""


def folder_of(system: str, identity: str) -> Path:
    return ROOT / '.build/android' / f'{system}-{identity[:12]}'


def clean(root: Path | None = None) -> None:
    """At the converter's start, before anything is made: what a converter closed in the middle left behind. Its name is freed at once, its files go meanwhile."""
    root = root or ROOT / '.build/android'
    aside = root.with_name(f'{root.name}-{os.getpid()}.old')
    with contextlib.suppress(OSError):
        os.replace(root, aside)
    left = list(root.parent.glob(root.name + '-*.old')) if root.parent.is_dir() else []
    if left:
        threading.Thread(target=lambda: [shutil.rmtree(folder, ignore_errors=True) for folder in left], daemon=True, name='retro-recomp-phone-clean').start()


def file_name(executable) -> str:
    """The game's name on the phone: the PC's, without `.exe` (custom settings follow the file's name)."""
    name = Path(executable).name
    return name[:-4] if name.lower().endswith('.exe') else name


def contract(system: str) -> int:
    """What a game of this machine asks of the app: its profile's `phone_contract` when the apps already out would show it wrong, so that they alone refuse it."""
    from .systems import get_profile
    return getattr(get_profile(system), 'phone_contract', CONTRACT)


def _of_the_machine(system: str, unit: str) -> str:
    """What every game of a machine has in its mark: its stamps, and what turns its C into a game of the app."""
    from .compilation_inputs import role_stamps
    digest = hashlib.sha256(json.dumps([contract(system), android_kit.KIT, role_stamps(system, unit)], sort_keys=True).encode())
    for path in sorted(HERE.rglob('*')):
        if path.is_file():
            digest.update(path.relative_to(HERE).as_posix().encode() + b'\0' + path.read_bytes().replace(b'\r\n', b'\n') + b'\0')
    return digest.hexdigest()


def made(system: str, report: dict, kept: dict | None = None) -> str:
    """The mark of a phone's game: another one means that a newer game can be made. The machine's stamps, what turns its C into a game of
    the app, and what the PC's game computes (its simulation identity). `kept`: the machines' part, for a list of thousands."""
    from .machine_cores import cores, unit_of_report
    from .simulation_identity import REPORT_KEY
    unit = unit_of_report(system, report) if cores(system) else ''
    kept = {} if kept is None else kept
    if (system, unit) not in kept:
        kept[system, unit] = _of_the_machine(system, unit)
    return hashlib.sha256(f"{kept[system, unit]}:{(report.get(REPORT_KEY) or {}).get('identity')}".encode()).hexdigest()[:32]


def beside(report: dict) -> str:
    """Which PC game a phone's version was made beside: what that game was made with (its receipt's game and host parts) and what it computes. Another value
    once the PC's game was made again with something that changes the phone's version; an update of the converter alone, or a newer date, changes nothing."""
    from .simulation_identity import REPORT_KEY
    receipt = report.get('export_receipt') if isinstance(report.get('export_receipt'), dict) else {}
    return hashlib.sha256(json.dumps([receipt.get('game'), receipt.get('host'), (report.get(REPORT_KEY) or {}).get('identity')]).encode()).hexdigest()[:32]


# ---- the project of a conversion, built for Android

def resources(project: Path, name: str = 'content.rc') -> dict[int, Path]:
    """The files a project written on Windows names in its .rc files, by the numbers under which Linux links them as bytes."""
    path = project / name
    if not path.is_file():
        return resources(project, 'game_resources.rc') if name == 'content.rc' and (project / 'game_resources.rc').is_file() else {}
    found = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if match := _LINE.match(line):
            found[int(match[1])] = project / match[2].replace('\\\\', '\\')
        elif match := _INCLUDE.match(line):
            found.update(resources(project, match[1]))
    return found


def embed(project: Path, source: Path) -> None:
    """What Windows takes from .rc files, as the bytes a project written on Linux has already. They are in the game's project or in its CMake folder, by machine."""
    from .resources import write_embedding
    if 'embedded_resources' not in (source / 'CMakeLists.txt').read_text(encoding='utf-8'):
        return
    for place in dict.fromkeys((project, source)):
        if (place / 'embedded_resources.S').is_file():
            return
        if found := resources(place):
            write_embedding(place, found)
            return


def recorded(cache: Path) -> tuple[Path, list[str]]:
    """What the PC's build of this game was configured with: its CMake folder and the project's own settings, never the compiler's."""
    lines = cache.read_text(encoding='utf-8').splitlines()
    home = next(line.split('=', 1)[1] for line in lines if line.startswith('CMAKE_HOME_DIRECTORY:'))
    return Path(home), [f'-D{match[1]}={match[3]}' for line in lines if (match := _SETTING.match(line)) and match[3]]


def _watched(ninja, folder: Path, target: str, compiled):
    """While the build runs: how many of its steps are done, by ninja's own list and its own log. Never the build's trouble."""
    over = threading.Event()

    def watch():
        try:
            said = subprocess.run([str(ninja), '-C', str(folder), '-t', 'commands', target], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            total = len(said.stdout.splitlines()) if said.returncode == 0 else 0
            while total and not over.wait(0.4):
                log = folder / '.ninja_log'
                done = len({line.rsplit('\t', 2)[-2] for line in log.read_text(encoding='utf-8', errors='replace').splitlines() if line.count('\t') == 4}) if log.is_file() else 0
                compiled(min(done, total), total)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    threading.Thread(target=watch, daemon=True, name='retro-recomp-android-build').start()
    return over


def build(system: str, report: dict, folder: Path, emit=print, compiled=lambda done, total: None) -> Path:
    """The project a finished conversion names, as a library the app loads. `folder` is emptied and used for the build. `compiled(done, total)`: its steps."""
    from .build_cleanup import report_project
    from .core import run
    from .platforms import build_jobs
    program = Path(report.get('build_executable') or '-')
    cache = next((parent / 'CMakeCache.txt' for parent in program.parents if (parent / 'CMakeCache.txt').is_file()), None)
    project = report_project(system, report)
    if cache is None or project is None:
        raise NotForPhone('The build project of this game was not found.')
    source, settings = recorded(cache)
    embed(project, source)
    target = file_name(program)
    kit, (cmake, ninja) = android_kit.install(), android_kit.cmake()
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    log = folder / 'build.log'
    given = {'CMAKE_MAKE_PROGRAM': ninja, 'CMAKE_BUILD_TYPE': 'Release', 'CMAKE_TOOLCHAIN_FILE': HERE / 'kit.cmake', 'RR_KIT': kit, 'RR_LLVM': android_kit.compiler(),
             'CMAKE_PROJECT_INCLUDE': ASSETS / 'native/cmake/build_common.cmake', 'CMAKE_PROJECT_TOP_LEVEL_INCLUDES': HERE / 'game.cmake',
             'RR_ANDROID_HERE': HERE, 'RR_ANDROID_SDL': kit / 'sdl', 'RR_GAME_TARGET': target}
    emit('Building it for Android.')
    run([cmake, '-S', source, '-B', folder, '-G', 'Ninja', *settings, *(f'-D{name}={value.as_posix() if isinstance(value, Path) else value}' for name, value in given.items())], log=log)
    over = _watched(ninja, folder, target, compiled)
    try:
        run([cmake, '--build', folder, '--config', 'Release', '--parallel', build_jobs(), '--target', target], log=log, timeout=7200)
    finally:
        over.set()
    return next(folder.rglob(target + '.so'))


# ---- a game of the collection

@dataclass
class Made:
    folder: Path            # holds these files, and nothing else
    name: str
    size: int
    sha256: str


def console(game) -> str:
    """The folder of its machine, on the phone as in an installation nobody renamed."""
    from .systems import get_profile
    return get_profile(game.system).export_folder


def other_target(game) -> bool:
    """A game made for another system than this one (a Linux export in a Windows library): it is remade there, not here."""
    from .platforms import target_id
    return bool(game.target) and game.target != target_id()


def supported(game) -> bool:
    """Whether the app plays games of this machine."""
    return game.system in MACHINES


def save_names(title: str) -> list[str]:
    """How the saves of a game converted under this title begin, before `-<dump>`: by machine, the title's plain form or its file name. A phone that gets
    the game again under another title gives its saves the new names (Calls.java)."""
    from .core import executable_name, slug
    return [slug(title), file_name(executable_name(title))]


def card(game, report: dict, gun: bool, language: str = 'en') -> dict:
    """What the app is told of a game; every field but the first two may be missing there."""
    from .game_details import Cards
    from .simulation_identity import REPORT_KEY
    try:
        details = Cards().metadata(game, language)
    except (OSError, ValueError):
        details = {}
    year = str(details.get('release') or '')[:4]
    told = {'system': game.system, 'identity': game.identity, 'title': game.title, 'year': year if year.isdigit() else '', 'developer': str(details.get('developer') or ''),
            'gun': bool(gun), 'contract': contract(game.system), 'made': made(game.system, report), 'simulation': report.get(REPORT_KEY)}
    return {key: value for key, value in told.items() if value not in ('', None)}


def cover(game) -> bytes | None:
    """The game's cover as the app keeps them: a PNG of 512 pixels at most."""
    import io
    from PIL import Image
    from .game_details import Cards
    payload = Cards().cover(game)
    if not payload:
        return None
    with Image.open(io.BytesIO(payload)) as picture:
        picture = picture.convert('RGBA' if 'A' in picture.getbands() else 'RGB')
        picture.thumbnail((512, 512))
        out = io.BytesIO()
        picture.save(out, 'PNG')
    return out.getvalue()


class Progress:
    """What a phone is told while its game is made: the step (0 converted, 1 checked, 2 built for Android; the fourth is the sending) and the lines of
    the log since it was last told. The step comes from the conversion's own recorder and never goes back."""
    STEPS = ('converting', 'checking', 'building')
    PASS = re.compile(r'(?<!of )\b[Pp]asse? (\d+)(?:/(\d+))?')
    CHECKS = ('reference_runs', 'reference_and_native_runs', 'packed_replays', 'state_checks', 'save_checks', 'packing')
    MOST = 12

    def __init__(self):
        self._recorder, self._step, self._lines, self._lock = None, 0, [], threading.Lock()
        self._pass, self._files = (0, 0), (0, 0)

    def line(self, text: str) -> None:
        from . import timings
        self._recorder = timings.current() or self._recorder
        lines = [re.sub(r'^\[\d+/\d+[^]]*\] ', '', line).strip()[:160] for line in str(text).splitlines()]
        for number, passes in self.PASS.findall(str(text)):
            if int(number) > self._pass[0] or number == '1':        # a check names an earlier one again; the level tried next starts over
                self._pass = int(number), int(passes or 0)
        with self._lock:
            self._lines = [*self._lines, *(line for line in lines if line)][-self.MOST:]

    def building(self) -> None:
        self._step = 2

    def compiled(self, done: int, total: int) -> None:
        self._files = done, total

    def _now(self) -> int:
        if self._step < 1 and self._recorder is not None and self._recorder.now() in self.CHECKS:
            self._step = 1
        return self._step

    def work(self) -> dict:
        """For the window (phone_work.py): the step by its name, the pass while it converts, the compiled files while Android's turn lasts."""
        step = self._now()
        out = {'step': self.STEPS[step]}
        if step == 0 and self._pass[0]:
            out.update({'pass': self._pass[0], 'passes': self._pass[1]})
        if step == 2:
            out.update(done=self._files[0], total=self._files[1])
        return out

    def told(self) -> dict:
        """The step, and each line once."""
        self._now()
        with self._lock:
            lines, self._lines = self._lines, []
        return {'step': self._step, 'lines': lines}


def _delivered(game, made_so: Path, finished: dict, title: str, gun: bool, language: str, out: Path, ours: dict | None = None) -> Made:
    """The files of a phone's game, in the empty folder `out`. `finished`: the report of the very conversion this game comes from; `title`: what it was converted under;
    `ours`: the report of the PC's game, whose mark this one takes, when that was another conversion."""
    from .systems import get_profile
    out.mkdir(parents=True)
    name = file_name(game.executable)
    shutil.move(made_so, out / name)
    with (out / name).open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    told = {**card(game, ours or finished, gun, language), 'simulation': finished.get('simulation_identity'), 'file': name, 'console': console(game), 'saves': save_names(title), 'beside': beside(ours or finished), 'converted': int(time.time() * 1000), 'sha256': digest}
    (out / 'card.json').write_text(json.dumps(told, ensure_ascii=False), encoding='utf-8', newline='\n')
    if picture := cover(game):
        (out / 'cover.png').write_bytes(picture)
    if extra := getattr(get_profile(game.system), 'phone_files', None):         # not in hooks.py, which is in every game's stamp
        extra(game, out)
    return Made(out, name, (out / name).stat().st_size, digest)


def make_beside(game, report: dict, title: str, *, gun: bool = False, language: str = 'en', emit=print, compiled=lambda done, total: None) -> Made:
    """`game`, just converted for this computer, built for the phone too from the same project: `also_build` of its conversion."""
    if not supported(game):
        raise NotForPhone('Games of this machine do not run on the phone yet.')
    place = folder_of(game.system, game.identity)
    shutil.rmtree(place, ignore_errors=True)
    try:
        return _delivered(game, build(game.system, report, place / 'build', emit, compiled), report, title, gun, language, place / 'phone')
    except BaseException:
        shutil.rmtree(place, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(place / 'build', ignore_errors=True)


def make(game, source: Path, preferences: dict, *, gun: bool = False, emit=print, building=lambda: None, compiled=lambda done, total: None) -> Made:
    """`game` (compiled_games.Game) made for the phone from `source`, its dump. `building()` is called when the conversion is over and Android's
    turn comes. Raises what stopped it; the PC's game is not touched."""
    from .batch import _Conversion, _convert_in_budget, identify
    from .compiled_games import read_json
    from .core import StopRequested
    from . import firmware_back, freshness, machine_cores
    from .reconvert_run import reconvert_options
    from .simulation_identity import forced_in
    from .systems import get_profile
    if not supported(game):
        raise NotForPhone('Games of this machine do not run on the phone yet.')
    android_kit.install()
    android_kit.compiler(), android_kit.cmake()         # what is missing is said before an hour of conversions
    report = read_json(game.report) if game.report else {}
    profile, target = get_profile(game.system), Path(game.executable)
    item = identify(source, game.system, identity=game.identity)
    if item.error or item.sha256 != game.identity:
        raise NotForPhone(item.error or 'This file is not the original of the game.')
    item.title = game.title
    if (forced := forced_in(report)) in profile.video_modes:
        item.standard_override = forced
    options = {**reconvert_options(preferences)[0], 'force': False}
    core = machine_cores.core_of_report(game.system, report)
    if core is not None:
        options[machine_cores.option_name(game.system)] = core.id
    place = folder_of(game.system, game.identity)
    shutil.rmtree(place, ignore_errors=True)
    world, out = place / 'conversion', place / 'phone'
    world.mkdir(parents=True)
    try:
        with tempfile.TemporaryDirectory(prefix='rr-bios-', ignore_cleanup_errors=True) as scratch:
            options = firmware_back.complete(game, options, scratch, preferences.get('bios_free') or (), report).options
            # As the PC's game would be judged by the queue: nothing new to find means the quick check is enough.
            known = _Conversion('', replace(item), profile, target.parent, Path(game.report).parent if game.report else world, target, [], lambda text: None, options, {})
            known.settle_cover()
            known.resolve_settings()
            learned = known.is_current() or bool(freshness.upgradable(known.item, target, known.report_path, known.parts, lambda text: None))
            library, trouble, last = [], [], {}

            def also(finished, path=None):
                building()
                try:
                    library.append((build(game.system, finished, place / 'build', emit, compiled), finished))
                except StopRequested:
                    raise
                except Exception as error:          # the conversion itself is good: neither tried again nor held against its paths
                    trouble.append(error)
            item.also_build = also
            for level in ('quick', None) if learned else (None,):
                library.clear()
                reports = world / 'datas/reports/game'
                reports.mkdir(parents=True, exist_ok=True)
                last = _convert_in_budget(1, 0, item, 1, profile, world, reports, world / target.name, [], emit, {**options, 'force': True, **({'scan_level': level} if level else {})})
                if library or trouble or last.get('status') == 'stopped':
                    break
        if trouble:
            raise trouble[0]
        if last.get('status') == 'stopped':
            raise StopRequested(last.get('message') or 'Stopped.')
        if not library:
            raise NotForPhone(last.get('message') or 'The conversion did not finish.')
        made_so, finished = library[0]
        return _delivered(game, made_so, finished, item.title, gun, preferences.get('language') or 'en', out, ours=report)
    except BaseException:
        shutil.rmtree(place, ignore_errors=True)
        raise
    finally:
        for left in (world, place / 'build'):
            shutil.rmtree(left, ignore_errors=True)
