"""Sega Saturn conversion (in development).

A disc and the player's own BIOS become a game: the title written from the disc (`saturn_title`), the staged engine (`saturn_engine`), the
engine's own title build with our tools and our player shell (`saturn_build`). The engine runs both SH-2 from native code where its build
found an entry and interprets the rest, counted per processor; the code it knows is the first file, what the preparation run met in RAM and
the disc's other program files at the address each runs at (`saturn_files`), loaded in that run or not; the sound 68000 runs from a guarded catalog of the sound driver's span; the
two DSPs are interpreted. Then the conversion learns: a headless release run names the places where native code was re-entered with no
entry (`native_miss ... no-entry`), those become declared entries and the game is built again, while the number of such places falls (at
most `passes` builds). A last run in a hidden window proves the shell: a picture, and a quick state saved and loaded through the real file
that gives the same picture again.

The game holds the player's BIOS (a resource) and disc (`disc_pack`, after the program); its battery memory is in `datas/saves` beside it. The
delivered file plays the last check run once more from what it holds and must count the same instructions as from the working copy. Nothing of
them is shipped by Retro-Recomp, and nothing leaves the player's PC.

On each check run many stretches of the native code are run again by the interpreter from the same registers and work RAM, with the same answers
from the devices: one difference refuses the conversion (19-native-check.patch).

What is not proven, and reported so: the waits of the memory bus, which neither side charges; the SCU's copies, which take no time in the
game and some in the interpreted machine, and the second SH-2's blanking interrupts, which each takes another number of times (the two drift
apart by some fields); CPU and hardware fidelity against a console, the gameplay and
the latency.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from . import __version__, disc_pack, psx_disc, saturn, saturn_build, saturn_disc, saturn_engine, saturn_files, saturn_guns, saturn_limits, saturn_routes, saturn_title, saturn_words
from . import saturn_bios as bios_check
from .core import ConversionError, executable_name
from .platforms import target_id
from .report_schema import write_report

PASSES = 3
MORE_PASSES = 7                  # a game whose code is still found layer by layer (Sonic R: 59, 72, then 80 % native) goes on up to this
ENOUGH = 0.99                    # ... as long as one of the two SH-2 runs less than this share of its instructions as native code
GAIN = 0.001                     # ... and the last pass gave one of them at least this much more
# Games that pass the converter's own route and cannot be played beyond it: refused by name (the header's product), with the reason, until the engine does it.
NOT_PLAYABLE: dict[str, str] = {}
CHECK_FRAMES = saturn_title.PREPARE_FRAMES     # the preparation's own route: the demo, then play
WINDOW_FRAMES = 900
RESUME_FRAMES = 120           # of the second process, before it takes up the state the first one left
WINDOW_TIMEOUT = 1800
# The engine's processors as its runner names them, and the report's roles (report_schema: main, sub, audio; the DSPs are devices).
MASTER, SLAVE, SOUND = 'master-sh2', 'slave-sh2', 'sound-m68000'
DSPS = (('scu-dsp', 'SCU DSP'), ('scsp-dsp', 'SCSP DSP'))


def _share(shares: dict, name: str) -> tuple[int, int]:
    entry = shares.get(name) or {}
    return int(entry.get('native', 0)), int(entry.get('interpreted', 0))


def compared(result: dict) -> dict:
    """What the check run held against the interpreter, in numbers: of each processor's native instructions, how many ran again. Never the whole
    route on its own: each stretch starts from the native run's own state."""
    rows = {}
    for name in (MASTER, SLAVE, SOUND):
        native, held = _share(result['shares'], name)[0], result['checked'].get(name) or {}
        rows[name] = {'native_instructions': native, 'compared_instructions': held.get('instructions', 0),
                      'compared_percent': round(100 * held.get('instructions', 0) / native, 3) if native else None, 'different': held.get('different', 0),
                      'left_out': held.get('left_out', 0)}
    return {'method': 'stretches of the native code run again by the interpreter, each from the native run\'s own state', 'whole_route': False, 'processors': rows}


COMPARED_NAMES = {MASTER: 'main SH-2', SLAVE: 'second SH-2', SOUND: 'sound 68000'}


def compared_in_words(checks: dict) -> str:
    return 'stretches compared with the interpreter, not the whole route: ' + ', '.join(
        f'{COMPARED_NAMES[name]} ' + ('no native code' if row['compared_percent'] is None else f'{row["compared_percent"]:g} %')
        for name, row in checks['processors'].items())


def check_row(name: str, frames: int, result: dict) -> dict:
    """One final-check row of the report: each processor's counts kept apart (never added together)."""
    shares = result['shares']
    master, slave, sound = _share(shares, MASTER), _share(shares, SLAVE), _share(shares, SOUND)
    total = master[0] + master[1]
    return {'name': name, 'frames': frames,
            'native_entries': master[0], 'interpreted_opcodes': master[1],
            'interpreter_percent': round(100 * master[1] / max(1, total), 6),
            'sub_native_entries': slave[0], 'sub_interpreted_opcodes': slave[1],
            'audio_native_opcodes': sound[0], 'audio_interpreted_opcodes': sound[1],
            'processors': [{'role': 'device', 'name': label, 'emulated': _share(shares, key)[1]}
                           for key, label in DSPS if (shares.get(key) or {}).get('active')],
            'restarts_without_entry': len(result['misses']), 'liveness': result['liveness'],
            # No stretch differs from the interpreter; `checks` says how much of each processor's code that is. The pictures and the sound are
            # the native run's own: they are held against the delivered file, never against the interpreter.
            'reference_match': bool(result['checked']) and not any(entry['different'] for entry in result['checked'].values()),
            'image_hash': result['seen'], 'image_hash_of': f'one picture in {saturn_build.PICTURE_PERIOD}', 'pcm_hash': result['heard'],
            'checks': compared(result), 'hashes_from': 'the native run (not compared with the interpreter)'}


def require_a_picture(seen: dict, not_drawn: int) -> None:
    """A route black from end to end is refused, as on the other machines; still, or black in part, is said (`route_verdict`). A run that ends
    before the game's own first field says nothing. Nor is a game refused when the engine could not draw some of the pictures: those may be the
    lit ones, and the log and the report give the engine's own reason. A lit picture is always the game's own, even at the start of a direct
    start: the five known ones stay black until the game draws, 36 to 97 fields in."""
    if seen['frames'] and not seen['nonblack_frames'] and not not_drawn:
        raise ConversionError('Sega Saturn validation did not produce a usable picture.')


# A capture costs another run of the preparation: not for a processor that interprets less than this much of its work.
CAPTURE_WORTH = 0.001


def worth_a_capture(result: dict) -> list[dict]:
    """The check run's miss rows of the processors that still interpret enough to be worth a capture (`saturn_title.learn_overlays`)."""
    shares = {name: _share(result['shares'], name) for name in (MASTER, SLAVE)}
    return [row for row in result['rows']
            if row['processor'] not in shares or shares[row['processor']][1] >= CAPTURE_WORTH * max(1, sum(shares[row['processor']]))]


def track_list(identity: saturn_disc.DiscIdentity) -> dict:
    """Where the report's track count comes from; for an image without its sheet, whose start is sure and whose is guessed."""
    tracks = identity.geometry['tracks']
    if not identity.rebuilt:
        return {'source': 'the disc image'}
    return {'source': 'worked out from the image, which came without its .cue (saturn_tracks)', 'sure': [track[0] for track in tracks[:2]],
            'guessed': [track[0] for track in tracks[2:]], 'starts': [track[2] for track in tracks]}


def hold_disc(exe: Path, disc_path: Path, project: Path, emit) -> tuple[Path, disc_pack.Pack]:
    """The game to deliver: the built program followed by the player's disc. The working copy the engine's build needed stays in the project."""
    from .library import file_sha256
    from .packing import refuse_compression
    pack = project / 'disc.pack'
    disc = saturn_disc.open_disc(disc_path)
    try:
        held = disc_pack.write_for_game([disc], pack, emit)
    except disc_pack.PackError as error:
        raise ConversionError(f'The Sega Saturn disc cannot be held by the game: {error}') from None
    finally:
        disc.close()
    emit(f'Sega Saturn: {held.describe()}')
    game = project / f'game-with-disc{exe.suffix}'
    disc_pack.attach(exe, pack, game)
    pack.unlink()
    refuse_compression(file_sha256(game), 'A Sega Saturn game carries its disc after the program and is published as built.')
    return game, held


def same_from_its_disc(working: dict, delivered: dict) -> None:
    """The last check run again, on the delivered file: every processor counts what it counted from the working copy of the disc, the pictures
    looked at (one in `PICTURE_PERIOD`) and the whole sound are the same."""
    if not delivered['heard'] or any(delivered[key] != working[key] for key in ('shares', 'misses', 'seen', 'heard')):
        raise ConversionError('The Sega Saturn game does not run the same from the disc it holds; existing export preserved.')


def program_files(item, project: Path, held: dict, roots=()) -> tuple[list, list]:
    """The disc's program files with their addresses, and the entries the program names (`saturn_files`). `held` keeps the files' bytes
    between the passes. What a preparation run executed adds the files it loaded to those whose own calls give their address. `roots`: the
    places earlier passes found without an entry; each goes to the loaded file whose own code the preparation run executed there."""
    header, first = item.identity.header, item.identity.first_file
    if 'files' not in held:
        disc = saturn_disc.open_disc(item.path)
        try:
            held['files'] = saturn_files.candidates(disc, first.start)
            held['first'] = saturn_files.read(disc, first)[:header.first_read_bytes or first.size]
        finally:
            disc.close()
    evidence = saturn_build.execution_evidence(project)
    placed = [found for found in saturn_files.find(evidence, held['files'], held.setdefault('answers', {})) if found.base != saturn_title.IP_BASE]     # the IP has its module
    cut: dict[int, int] = {}
    named = list(saturn_files.entries([(header.first_read_address, held['first']), *((found.base, found.data) for found in placed)], cut, played=(0,)).values())
    held['cut'] = {(placed[index - 1].name if index else 'the first file'): count for index, count in cut.items()}
    words = saturn_files.executed_words(evidence) if evidence and roots else {}
    for index, found in enumerate(placed):
        met = {address for address in roots if found.base <= address < found.end
               and int.from_bytes(found.data[address - found.base:address - found.base + 2], 'big') in words.get(address, ())}
        named[index + 1] = sorted(met.union(named[index + 1]))
    return placed, named


def window_check(exe: Path, folder: Path, frames: int = WINDOW_FRAMES) -> dict:
    """The game in a hidden window (offscreen video, silent audio, a frame limit): the shell's own run, its picture, and a quick state saved
    and loaded through the real state file (RR_SATURN_TEST_CHECK in native/saturn_machine/saturn_host.c), then taken up by a second process."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copy = folder / exe.name             # the game writes its data beside itself: a copy in a scratch folder
    shutil.copy2(exe, copy)
    environment = {**os.environ, 'SDL_VIDEODRIVER': 'offscreen', 'SDL_AUDIODRIVER': 'dummy', 'RETRORECOMP_HOST_TEST_FRAMES': str(frames),
                   'RETRO_RECOMP_TESTING': '1', 'RR_SATURN_TEST_CHECK': str(folder / 'last.ppm')}

    def played(more: dict):
        completed = subprocess.run([str(copy)], cwd=folder, env=environment | more, capture_output=True, timeout=WINDOW_TIMEOUT)
        lines = completed.stderr.decode('utf-8', errors='replace').splitlines()
        return completed, *(next((json.loads(line) for line in lines if line.startswith(start)), None) for start in ('{"saturn_check"', '{"host_frames"'))

    completed, found, host = played({})
    if completed.returncode != 0 or found is None or host is None:
        said = [line for line in completed.stderr.decode('utf-8', errors='replace').splitlines() if line.strip() and not line.startswith(('{', 'native_fallback'))]
        raise ConversionError(f'The Sega Saturn game did not finish its run in a hidden window (exit {completed.returncode}).' + (f' It said: {said[-1][:300]}' if said else ''))
    width, height = (int(value) for value in found['picture'].split('x'))
    if not width or not height:
        raise ConversionError('The Sega Saturn game showed no picture in its hidden-window run.')
    if not (found['saved'] and found['loaded'] and found['same_after_load']):
        raise ConversionError('The Sega Saturn game\'s quick state did not give the same picture back in its hidden-window run.')
    completed, resumed, _host = played({'RETRORECOMP_HOST_TEST_FRAMES': str(RESUME_FRAMES), 'RR_SATURN_TEST_RESUME': '1',
                                          'RR_SATURN_TEST_CHECK': str(folder / 'resumed.ppm')})
    if completed.returncode != 0 or resumed is None or not resumed['loaded'] or resumed['after'] != found['after']:
        raise ConversionError('The Sega Saturn game\'s quick state did not give the same picture back in a second process.')
    return {'frames': host['host_frames'], 'picture': found['picture'], 'state_round_trip': True, 'state_in_a_second_process': True,
            'measured_fps': host.get('measured_fps'), 'target_fps': host.get('target_fps')}


def another_pass(history: list[dict], passes: int) -> bool:
    """Whether the passes already made, `passes` at first, are to be followed by one more; a caller that asks for fewer than the usual gets those."""
    if len(history) < passes:
        return True
    if passes < PASSES or len(history) >= MORE_PASSES:
        return False
    before, last = (_sh2_shares(row) for row in history[-2:])
    return min(last) < ENOUGH and any(now - then >= GAIN for then, now in zip(before, last))


def _sh2_shares(row: dict) -> tuple[float, float]:
    """The share of native instructions of the two SH-2 in a pass; a processor that ran nothing has nothing left to find."""
    return tuple(native / (native + interpreted) if native + interpreted else 1.0 for native, interpreted in
                 ((row['native_entries'], row['interpreted_opcodes']), (row['sub_native_entries'], row['sub_interpreted_opcodes'])))


def convert(path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, passes=PASSES, frames=CHECK_FRAMES,
            saturn_bios=None, work=None, scan_level=None, emit=print, **unused) -> Path:
    """Convert one disc; `work` is the build project's folder (default `.build/saturn/<disc>`, a developer check may give another). The scan
    level is the batch's own (its passes and frames); this machine has one route at every level."""
    from .conversion_common import resolve_scan_level
    from .paths import ROOT, games_directory
    from .systems.sega_saturn import SEGA_SATURN
    from .toolchain import describe as toolchain_description
    started = time.perf_counter()
    level = resolve_scan_level(scan_level)
    item = saturn.read_input(path)
    if (reason := NOT_PLAYABLE.get(item.identity.header.product)) is not None:
        raise ConversionError(reason)
    if not saturn_bios:
        raise ConversionError(f'The Sega Saturn needs your own BIOS: choose it in Options. {bios_check.NEEDED}')
    try:
        bios, bios_name, bios_sha = bios_check.find(saturn_bios, item.identity.header.area)
    except bios_check.SaturnBiosError as error:
        raise ConversionError(str(error)) from None
    header = item.identity.header
    title = title or header.title or header.product or Path(path).stem
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid Sega Saturn game title.')
    name = Path(executable_name(title)).stem
    output = Path(output or games_directory(system_id='saturn') / 'datas/reports' / item.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    project = Path(work) if work else ROOT / '.build' / 'saturn' / item.sha256[:12]
    project.mkdir(parents=True, exist_ok=True)
    check_frames = route_frames(frames)
    from .feedback import ingest
    # The shell stages the common recorder; no record of SH-2 code is written yet, so there is nothing to read back.
    played = {**ingest('saturn', item.sha256, output, emit=emit), 'recording_default': False, 'recording': 'not available on this machine yet'}
    presentation = {'title': title, 'path': item.path, 'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover,
                    'boxart_dir': boxart_dir, 'emit': emit}
    listed = track_list(item.identity)
    if (discs := psx_disc.disc_count(item.path)) > 1:
        emit(f'Sega Saturn: this playlist names {discs} discs; the game holds the first one only.')
    if item.identity.rebuilt:
        emit(f'Sega Saturn: no usable .cue for this disc image: {len(listed["guessed"]) + 1} music track(s) worked out from the silences in it; '
             'only the start of the first is sure.')
    roots: list[int] = []
    overlays: list[dict] = []
    held: dict = {}
    files, entries = program_files(item, project, held)
    own_words = saturn_words.own_words(held['first'])
    route = saturn_routes.own_route(held['first'])
    gun = saturn_guns.describe(header.peripherals, header.product)
    gun_first = saturn_guns.gun_first(header.peripherals, header.product)
    pads = saturn_guns.route() if gun_first and route is None else saturn_routes.pads(route)
    if route is not None:
        emit(f'Sega Saturn: this disc is played with a route of its own: {route.why}.')
    if gun:
        emit('Sega Saturn: this disc takes the light gun: ' + ('a gun in each port' + (', or the pads again (F2)' if saturn_guns.has_choice(header.product) else '')
                                                               + '. The check plays with a gun and a pad.' if gun_first else
                                                               'the pads first, a gun in each port on the player\'s choice (F2). The check plays with the pad.'))
    replaced: list[int] | None = None
    history, timings = [], {}
    exe = result = None
    passes = max(1, min(int(passes or 1), MORE_PASSES))
    for attempt in range(MORE_PASSES):
        phase = time.perf_counter()
        emit(f'Sega Saturn: {len(files)} other program files of the disc placed in memory.')
        for named_file, count in held['cut'].items():
            emit(f'Sega Saturn: {named_file}: {count} places that may start a function are left to the interpreter, more than the generator takes for one file.')
        emit(f'Sega Saturn: building {title} (pass {attempt + 1}; the engine\'s preparation run, then the game).')
        for _ in range(saturn_title.CAPTURES_TOTAL + 1):
            try:
                exe = saturn_build.build(project, item.identity, item.path, item.sha256, bios, roots=roots, overlays=overlays,
                                         files=files, entries=entries, replaced=replaced, name=name, presentation=presentation, own_words=own_words, pads=pads, emit=emit)
                break
            except saturn_build.CaptureNotReached as missed:
                # The preparation run never met that place from that field on (its clock and route differ a little from the release
                # run's): the span keeps its other modules and the capture goes.
                emit(f'Sega Saturn: {missed} Building without that capture.')
                overlays = [{**span, 'captures': [c for c in span['captures'] if c['entry'] not in missed.entries]} for span in overlays]
        else:
            raise ConversionError('The Sega Saturn preparation run kept missing its captures.')
        timings[f'build_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        result = saturn_build.probe(exe, bios, project / 'disc' / 'disc.cue', check_frames, log=project / f'check-{attempt + 1}.log',
                                    first_field=saturn_title.first_game_field(item.identity, bios_sha), pads=pads)
        timings[f'check_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
        row = check_row(f'pass {attempt + 1}', check_frames, result)
        history.append({key: row[key] for key in ('native_entries', 'interpreted_opcodes', 'sub_native_entries', 'sub_interpreted_opcodes',
                                                  'audio_native_opcodes', 'audio_interpreted_opcodes', 'restarts_without_entry')})
        emit(f'Sega Saturn: pass {attempt + 1}: master {_percent(*_share(result["shares"], MASTER))}, slave '
             f'{_percent(*_share(result["shares"], SLAVE))}, sound CPU {_percent(*_share(result["shares"], SOUND))} native; '
             f'{len(result["misses"])} places re-entered without an entry.')
        for used in result['assumptions']:
            emit(f'Sega Saturn: {saturn_limits.assumption_in_words(used)}')
        if result['pictures']['not_drawn']:
            emit(f'Sega Saturn: the engine cannot draw everything in this game: {saturn_limits.pictures_in_words(result["pictures"])}. '
                 'The last picture stays on the screen meanwhile.')
        more = sorted(set(roots) | set(saturn_title.discovered_roots(item.identity, result['misses'])))
        start = header.first_read_address
        after = saturn_build.replaced_first_file(project, start, held['first'], more)
        rows = worth_a_capture(result)
        if after is not None and replaced is None:      # the next pass compiles the code that took the first file's place: no capture there yet
            rows = [row for row in rows if not start <= row['target'] & ~saturn_title.CACHE_THROUGH < start + len(held['first'])]
        spans = saturn_title.learn_overlays(item.identity, rows, overlays, saturn_build.executed_ranges(project))
        pieces, named = program_files(item, project, held, more)
        if (more == roots and spans == overlays and pieces == files and named == entries and after == replaced) or not another_pass(history, passes):
            break
        roots, overlays, files, entries, replaced = more, spans, pieces, named, after
    require_a_picture(result['liveness'], result['pictures']['not_drawn'])
    phase = time.perf_counter()
    exe, held = hold_disc(exe, item.path, project, emit)
    timings['disc'] = round(time.perf_counter() - phase, 3)
    phase = time.perf_counter()
    emit('Sega Saturn: checking the delivered game, with the disc and the BIOS it holds.')
    same_from_its_disc(result, saturn_build.probe(exe, saturn_build.HELD, saturn_build.HELD, check_frames, log=project / 'check-delivered.log',
                                                  first_field=saturn_title.first_game_field(item.identity, bios_sha), pads=pads))
    timings['check_delivered'] = round(time.perf_counter() - phase, 3)
    phase = time.perf_counter()
    window = window_check(exe, project / 'window')
    timings['window_check'] = round(time.perf_counter() - phase, 3)
    final = check_row('final', check_frames, result)
    emit(f'Sega Saturn: no difference found; {compared_in_words(final["checks"])}.')
    native_coverage = not (final['interpreted_opcodes'] or final['sub_interpreted_opcodes'] or final['audio_interpreted_opcodes'])
    report = {
        'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
        'system': {'id': SEGA_SATURN.id, 'name': SEGA_SATURN.name, 'status': SEGA_SATURN.status}, 'target': target_id(),
        'rom': item.metadata(), 'converted': True, 'title': title, 'scan_level': level,
        'disc': {'product': header.product, 'title': header.title, 'tracks': len(item.identity.geometry['tracks']), 'track_list': listed,
                 'carried': 'appended to the executable and read in place (disc_pack)', 'pack': held.metadata()},
        # Where a match looks for it (export_identity.FIRMWARE_KEYS): two seats need the same BIOS.
        'bios': {'name': bios_name, 'sha256': bios_sha},
        'firmware': {'bios': {'name': bios_name, 'sha256': bios_sha, 'carried': 'the player\'s own file, embedded in the executable '
                                                                               '(resource 103); never shipped by Retro-Recomp'}},
        'compiler': {'engine': 'saturnllr, a whole-machine Saturn engine by mstan (licences in the game\'s notices)',
                     'engine_identity': saturn_engine.identity(), 'native_cpu': 'both SH-2 from native functions the engine\'s build '
                     'generated from a preparation run; the sound 68000 from a guarded catalog of the sound driver\'s span'},
        'saturn_checks': {'passes': len(history), 'pass_history': history, 'play_route': f'its own: {route.why}' if route else 'a light gun and a pad' if gun_first else 'common', 'declared_entries': {module['symbol']: len(module['roots'])
                                                                                   for module in saturn_title.modules(item.identity, roots, overlays, files, entries, replaced)
                                                                                   if module.get('roots')},
                          'learned_spans': [{'base': f'{span["base"]:08x}', 'size': span['size'],
                                             'captures': [{'entry': f'{c["entry"]:08x}', 'after_field': c['after_field']}
                                                          for c in span['captures']]} for span in overlays],
                          'program_files': [{'name': found.name, 'base': f'{found.base:08x}', 'size': len(found.data), 'found': found.kind}
                                            for found in files],
                          'sound_programs': saturn_build.learned_counts(project), 'window': window, 'pictures': result['pictures']},
        'final_checks': [final],
        # Stretches of the native code run again by the interpreter from the same state (saturn_build.probe); a difference stopped the conversion.
        'native_validation': {'passed': True, 'scope': 'stretches of both SH-2\'s native code on the last check run: registers, work RAM, device accesses, and the clocks where '
                              'nothing is waited for; instructions of the sound processor\'s, one at a time: registers and every byte written',
                              'compared': result['checked'], 'claim': f'no difference in the {compared_in_words(final["checks"])}; no independent CPU oracle',
                              'packed_reference_match': True,
                              'packed_reference': 'the delivered file against the built game, the whole route from the disc and the BIOS it holds: instruction counts, '
                              f'one picture in {saturn_build.PICTURE_PERIOD}, the whole sound', 'not_compared': 'the pictures and the sound of a whole run; neither side charges the waits of the '
                              'memory bus, and the game\'s SCU copies take no time', 'reference_before_learning': False,
                              'reference_kind': 'the interpreter, from the same registers and memory, with the same answers from the devices', 'cpu_agreement': True,
                              'cpu_fidelity_validated': False, 'independent_cpu_oracle': False, 'hardware_fidelity_validated': False,
                              'hardware_assumptions': result['assumptions'],
                              'full_game_validated': False},
        'native_coverage': native_coverage,
        'audio_cpu': 'm68000', 'audio_model': {'kind': 'SCSP (32 voices and its DSP), interpreted DSP', 'rate': 44100, 'channels': 2},
        'counter_unit': 'retired instructions', 'runtime_learning': False, 'runtime_feedback': played,
        'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False,
        'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'compatibility': 'exact build of this game (engine, title, disc)',
                        'validation': {'round_trip_same_picture': window['state_round_trip'], 'second_process_same_picture': window['state_in_a_second_process'],
                                       'fresh_process_match': window['state_in_a_second_process']}},
        'battery_memory': {'supported': True, 'file': 'datas/saves/<game>-<disc>.sav', 'validation': None},
        **json.loads((project / 'host' / saturn_build.PRESENTED).read_text(encoding='utf-8')),
        'executable': executable_name(title), 'build_executable': str(exe), 'toolchain': toolchain_description(),
        'build_directory': str(project), 'conversion_phases_seconds': timings,
        'conversion_wall_seconds': round(time.perf_counter() - started, 3),
        'light_guns': gun,
        'qualification_scope': {'controls': 'the light gun and the digital pad, two players' if gun_first else 'the digital pad, two players; the light gun not played' if gun else 'the digital pad, two players', 'universal_zero_fallback_claim': False},
    }
    write_report(output / 'conversion-report.json', report)
    emit(f'Sega Saturn: {title} ready (interpreter fallback reported per processor).')
    return exe


def route_frames(frames) -> int:
    """The fields a check run plays: never fewer than the preparation's route, whose end would go unchecked and unlearned (the batch command
    asks for 3,600 on every machine: Power Slave starts its second SH-2 after that)."""
    return max(CHECK_FRAMES, min(int(frames or CHECK_FRAMES), 20000))


def _percent(native: int, interpreted: int) -> str:
    return f'{100 * native / (native + interpreted):.2f} %' if native + interpreted else 'not used (0 instructions)'
