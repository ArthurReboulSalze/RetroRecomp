"""The conversion of one LCD handheld game: the player's .mgw file, packed with the engine that runs it into one program. MIT, Retro-Recomp.

Emulated, 0 % native, as Adventure (ScummVM): a .mgw is a simulation written in Lua, which the engine (gw-libretro) interprets; no processor of the
console is in it, so there is nothing to recompile, and the report claims neither processor nor hardware fidelity (docs/GAME_AND_WATCH.md).

The program is checked before it is delivered, with no window and no sound, its clock fixed: the script starts, shows a console, and every button it
declares is pressed in turn; the file delivered (compressed when the option is on) must give the same pictures and the same sound as the build.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from .core import ConversionError

CHECK_FRAMES = 1800                 # thirty seconds of the game
PRESS, HOLD = 30, 6                 # a button every half second, held a tenth of one
KEYS = ('up', 'down', 'left', 'right', 'a', 'b', 'x', 'y', 'l1', 'r1', 'l2', 'r2')
COMPARED = ('frames', 'width', 'height', 'clear_pixels', 'picture_changes', 'audible_frames', 'picture_fnv', 'sound_fnv', 'stored')


def button_script(controls: list[dict], frames: int = CHECK_FRAMES) -> str:
    """Every button in turn, round after round: through its drawing when it has one, else by its key."""
    lines = []
    works = [control for control in controls if control['place'][2] > 0 or max(control['keys']) >= 0]
    for index, at in enumerate(range(PRESS, frames - HOLD, PRESS)):
        if not works:
            break
        control = works[index % len(works)]
        x, y, w, h = control['place']
        if w > 0:
            action = f'mouse {x + w // 2} {y + h // 2}'
        else:
            player = 0 if control['keys'][0] >= 0 else 1
            action = f'key {player} {KEYS[control["keys"][player]]}'
        lines += [f'{at} {action} 1', f'{at + HOLD} {action} 0']
    return ''.join(line + '\n' for line in lines)


def read_report(path: Path) -> dict:
    """The player's report. A label of an old file may be in another code than UTF-8: its letter is lost, not the report."""
    return json.loads(path.read_text(encoding='utf-8', errors='replace'))


def run_check(game: Path, folder: Path, name: str, script: str, frames: int) -> dict:
    """One checked run of a built game; its report."""
    from .conversion_common import probe_environment, spawn
    folder.mkdir(parents=True, exist_ok=True)
    report, steps = folder / f'{name}.json', folder / f'{name}.txt'
    report.unlink(missing_ok=True)
    steps.write_text(script, encoding='ascii', newline='\n')
    result = spawn([game, '--headless', '--frames', frames, '--script', steps.name, '--report', report.name], cwd=folder, timeout=300,
                   env=probe_environment(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy'), phase='checks')
    try:
        return read_report(report)
    except (OSError, ValueError):
        raise ConversionError(f'The built game gave no report (exit code {result.returncode}).') from None


def other_console(picture: str, name: str) -> bool:
    """The picture's name and the file's both say their console (« (Coleco) », « (Nintendo, Multi Screen) »), and not the same one: Donkey Kong is three
    consoles in one collection. One that says less than the other (« (Nintendo) ») is no other."""
    def console(text: str) -> set[str]:
        found = re.search(r'\(([^)]*)\)', text)
        return set(re.findall(r'[^\W_]+', found[1].casefold())) - {'and'} if found else set()
    shown, own = console(picture), console(name)
    return bool(shown and own) and not (shown <= own or own <= shown)


def own_cover(artwork: dict, rom_path: Path, title: str, cache: Path, prepare, emit=print) -> dict:
    """The shared search takes a namesake's picture from the covers already downloaded before it asks for this game's own (2 January 2027: four of 54).
    Then this console's own is asked for by its name; when there is none, no cover: the machine's icon, not the picture of another console."""
    from . import artwork as covers
    mistaken = lambda found: bool(found.get('image')) and found.get('source') != 'explicit' and other_console(Path(found['image']).name, rom_path.stem)
    if not mistaken(artwork):
        return artwork
    key = covers._rom_key(rom_path)
    if artwork.get('online_enabled'):
        try:
            path, url = covers._download(rom_path.stem, title, cache, emit, 'gnw', extra_titles=covers.profile_cover_titles('gnw', rom_path))
            if not other_console(path.name, rom_path.stem):
                covers._remember_cover({'path': path, 'data': path.read_bytes(), 'source': 'libretro', 'url': url, 'style': 'front',
                                        'source_page': f"https://github.com/{covers.REPOSITORIES['gnw']}"}, cache, key, 'gnw', False)
                artwork = prepare(True)
        except (covers.ArtworkError, OSError, ValueError, subprocess.SubprocessError) as error:
            emit(f'Box art: this console\'s own picture could not be had ({error}).')
    if mistaken(artwork):
        emit('Box art: only the picture of another console of that name was found; the game takes the machine\'s icon.')
        for kept in ('front', 'box3d'):
            (cache / 'Saved' / f'{key}-{kept}.json').unlink(missing_ok=True)
        artwork = prepare(False)
    return artwork


def prepare_game(work: Path, simulation, title: str, start, engine: Path, emit=print, *, presentation: dict | None = None) -> dict:
    """The game's project: the engine, the player, the .mgw file (resource 103), the start script (104), the notices (203), the identity (205), the
    icon from its cover and the Windows details."""
    from .conversion_common import export_identity_marker, write_if_changed as write
    from .core import ROOT, executable_name
    from .gamewatch_build import game_header, stage_engine, stage_player, start_text
    from .metadata import write_game_metadata
    from .notices import notice_text
    from .resources import embed_resources
    stage_engine(work, engine)
    stage_player(work)
    write(work / 'game.mgw', simulation.data)
    write(work / 'start.lua', start_text(engine, start))
    write(work / 'notices.txt', notice_text('gnw').encode('utf-8'))
    write(work / 'export-identity.bin', export_identity_marker(simulation.sha256))
    write(work / 'gw_game.h', game_header(title, simulation.sha256).encode('ascii'))
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .paths import boxart_cache_directory
        cache = boxart_cache_directory('gnw')

        def prepare(enabled):
            return prepare_icon(work, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt',
                                explicit=presentation.get('cover'), online=presentation.get('online_cover', True), enabled=enabled,
                                cache_directory=cache, system_id='gnw', emit=emit)
        artwork = own_cover(prepare(presentation.get('use_cover', True)), Path(presentation['rom_path']), title, cache, prepare, emit)
    metadata = write_game_metadata(work, title, executable_name(title), light_phaser=False, icon=bool(artwork['embedded']), system_id='gnw')
    write(work / 'content.rc', ('#pragma code_page(65001)\n103 RCDATA "game.mgw"\n104 RCDATA "start.lua"\n203 RCDATA "notices.txt"\n'
                                '205 RCDATA "export-identity.bin"\n#include "game_resources.rc"\n').encode('utf-8'))
    embed_resources(work, {103: work / 'game.mgw', 104: work / 'start.lua', 203: work / 'notices.txt', 205: work / 'export-identity.bin'})
    return {'artwork': artwork, 'windows_metadata': metadata}


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, emit=print, **unused) -> Path:
    """Convert the .mgw at `path`. The program is returned; the report is `output/conversion-report.json`. Nothing is written to `output` when a
    check refuses the game."""
    from . import __version__
    from .core import ROOT, executable_name
    from .delivery_evidence import deliver_packed, replay_packed
    from .gamewatch_build import ENGINE_REV, ENGINE_URL, GamewatchBuildError, build, prepare_tools
    from .gamewatch_rom import read_simulation
    from .gamewatch_start import start_of
    from .library import entry_lock
    from .notices import notice_files
    from .report_schema import write_report
    from .toolchain import describe as toolchain_description
    started = time.perf_counter()
    try:
        simulation = read_simulation(path)
    except (OSError, ValueError) as error:
        raise ConversionError(str(error)) from None
    title = title or Path(path).stem
    if any(ord(sign) < 32 for sign in title) or len(title) > 160:
        raise ConversionError('Invalid game title.')
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id='gnw') / 'datas/reports' / simulation.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    work = ROOT / '.build' / 'gnw' / simulation.sha256[:12]
    work.mkdir(parents=True, exist_ok=True)
    start = start_of(simulation.script_sha256)
    try:
        with entry_lock(work, timeout=1800):
            engine = prepare_tools(emit)
            emit(f'LCD handhelds: {title}: {simulation.pictures} pictures, {simulation.sounds} sounds; building the game.')
            presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover,
                            'online_cover': online_cover, 'boxart_dir': boxart_dir}
            prepared = prepare_game(work, simulation, title, start, engine, emit, presentation=presentation)
            executable = build(work, emit)
            emit('LCD handhelds: playing it without a window, every button in turn.')
            checks = work / 'checks'
            first = run_check(executable, checks, 'start', '', 120)
            if not first['ok']:
                raise ConversionError(f'{title}: the game does not start ({first["error"].strip() or "no reason given"}).')
            script = button_script(first['controls'])
            played = run_check(executable, checks, 'buttons', script, CHECK_FRAMES)
            if not played['ok']:
                raise ConversionError(f'{title}: the game stops while it is played ({played["error"].strip() or "no reason given"}).')
            failure = ' '.join(played['error'].strip(' =-\n').split())
            if failure:                 # the step is lost and the game goes on, as in the program delivered: said, not refused
                emit(f'LCD handhelds: {title}: a step of the game\'s own script failed while it was played, and the game went on ({failure[:300]}).')
            if not played['picture_changes']:
                raise ConversionError(f'{title}: the picture never changes; nothing was written.')
            delivered = deliver_packed(executable, work / ('packed-' + executable.name), 'LCD handhelds', emit)
            replay_packed(delivered, ('buttons',), lambda name: run_check(delivered.path, checks, 'delivered', script, CHECK_FRAMES),
                          same=lambda name, again: all(again.get(field) == played.get(field) for field in COMPARED),
                          mismatch=lambda name: ConversionError(
                              f'{title}: the delivered program does not play as the build does; nothing was written.'))
    except GamewatchBuildError as error:
        raise ConversionError(f'LCD handhelds: {error}') from None
    check = {'name': 'every button in turn', 'scenario': 'buttons', 'frames': played['frames'], 'picture_changes': played['picture_changes'],
             'audible_frames': played['audible_frames'], 'image_hash': played['picture_fnv'], 'pcm_hash': played['sound_fnv'],
             'same_in_delivered_file': True}
    report = {'tool': 'Retro-Recomp', 'version': __version__, 'system': {'id': 'gnw', 'name': 'LCD handhelds (Game & Watch)'},
              'rom': simulation.metadata(), 'converted': True, 'final_checks': [check],
              'gamewatch': {'start_script': start.identity() or 'its own', 'console': [played['width'], played['height']],
                            'clear_pixels': played['clear_pixels'], 'buttons': [control['label'] for control in played['controls']],
                            'script_failure': failure or None},
              'engine': {'name': 'gw-libretro', 'url': ENGINE_URL, 'revision': ENGINE_REV, 'engine': 'Lua 5.3, interpreted',
                         'description': 'a simulation of the console, not its program'},
              'native_coverage': 'emulated: a simulation in Lua, interpreted (0 % native code)',
              'native_validation': {'passed': True, 'reference_kind': 'none: no processor of the console is in the file', **delivered.validation_fields()},
              **delivered.report_fields(), 'delivered_file': delivered.kind,
              'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False,
              'game_states': {'supported': False, 'note': "the game's own scores, in datas/games"},
              'notices': {'files': list(notice_files('gnw')), 'embedded_resource': 203},
              'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'],
              'executable': executable_name(title), 'build_executable': str(executable), 'toolchain': toolchain_description(),
              'build_directory': str(work), 'conversion_wall_seconds': round(time.perf_counter() - started, 3)}
    write_report(output / 'conversion-report.json', report)
    file = output / executable_name(title)
    shutil.copy2(delivered.path, file)
    emit(f'LCD handhelds: {title} ready (emulated, 0 % native).')
    return file
