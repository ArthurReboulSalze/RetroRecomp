"""What the conversion of a game on PSXRecomp says of it: the report every machine writes (report_schema.py), from what the core measured
(psxr_conversion.trial), and what the game's file carries for Windows beside its program (its icon, its version, its identity).

The words are kept to what was done. The finished game is compared with a build of the same engine that has the engine's diagnostics: the same translated
code and the same interpreter for the rest, another program. It shows that what a player opens does what was checked. It is not a check of the
processor against another one: nothing here is, and the report says so."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__

SCOPE = ("every route played in the finished game, in its own file, gives the RAM, the pictures, the sound and the instruction counts of the build of the checks "
         "(another process), by digests over every frame read every 60 frames")
REFERENCE = ("the same engine built with its diagnostics, with the same translated code: it says that the finished game does what was checked, not that the "
             "processor is right")
RESOURCES = 'game_resources.rc'         # metadata.write_game_metadata's


def dress(project: Path, *, title: str, filename: str, identity: str, video_mode: str, presentation: dict | None) -> dict:
    """The game's icon (its cover, as every machine's), its version and its identity, in files that bios.rc includes (`resource_lines`). The engine gives Windows
    a manifest of its own, and one program has one: ours is left out. Its icon is the one left out of its build (project_cmake, APP_ICON)."""
    from .artwork import prepare_icon
    from .metadata import manifest_resource, write_game_metadata
    from .paths import ROOT, boxart_cache_directory
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        artwork = prepare_icon(project, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt', explicit=presentation.get('cover'),
                               online=presentation.get('online_cover', True), enabled=presentation.get('use_cover', True),
                               cache_directory=boxart_cache_directory('psx'), system_id='psx', emit=presentation.get('emit', print))
    metadata = write_game_metadata(project, title, filename, light_phaser=False, icon=artwork['embedded'], standard=video_mode, system_id='psx')
    text = (project / RESOURCES).read_text(encoding='utf-8')
    (project / RESOURCES).write_text(text.replace('\n'.join(manifest_resource()) + '\n', ''), encoding='utf-8')
    (project / 'export-identity.bin').write_bytes(b'[Retro-Recomp]\0' + identity.encode('ascii') + b'\0')
    return {'artwork': artwork, 'windows_metadata': metadata}


def light_guns(serial: str | None) -> dict | None:
    """psx_guns.py's line for a game of this core: None where the pad is played, the Justifier's games included. `match`: what every seat holds in a match, which carries no gun of this
    core yet (psxr_gun.inc)."""
    from . import psx_guns
    from .psxr_conversion import guns_of
    return {**psx_guns.describe(serial), 'match': psx_guns.NAMES[psx_guns.PAD]} if any(guns_of(serial)[0]) else None


def resource_lines(project: Path) -> str:
    """What bios.rc has after the BIOS."""
    return (f'205 RCDATA "{(project / "export-identity.bin").as_posix()}"\n' + f'#include "{(project / RESOURCES).as_posix()}"\n')


def liveness(shown: dict) -> dict:
    """The record of a route's pictures and sound (gate G8) from what the finished game counted (psxr_main.c, `report`)."""
    return {'frames': shown['frames'], 'picture_changes': shown['picture_changes'], 'last_picture_change_frame': shown['last_picture_change'],
            'nonblack_frames': shown['pictures_not_black'], 'audible_frames': shown['frames_with_sound'], 'last_audible_frame': shown['last_sound']}


def final_checks(rows: list[dict], digests: dict[str, tuple], scripts: dict[str, str]) -> list[dict]:
    """The routes as every report has them. `digests`: the last line of each route's trace, the same in both builds (psxr_conversion.same_console refuses otherwise)."""
    return [{'name': row['name'], 'frames': row['frames'], 'reference_match': True, 'native_entries': row['native_entries'], 'interpreted_opcodes': row['interpreted_opcodes'],
             'interpreter_percent': row['interpreter_percent'], 'interpreted_dispatches_by_place': row['interpreted_dispatches_by_place'],
             'breaks_given_to_its_own_handler': row['breaks_given_to_its_own_handler'],
             'against_the_interpreter': row['against_the_interpreter'], 'ram_hash': digests[row['name']][2], 'pcm_hash': digests[row['name']][3], 'image_hash': digests[row['name']][4],
             'liveness': liveness(row['finished_game']), 'finished_game': row['finished_game'],
             'script_sha256': hashlib.sha256(scripts[row['name']].encode('ascii')).hexdigest()} for row in rows]


def common(found: dict, *, item, bios, level: str, dressed: dict, final: Path) -> dict:
    """The report the batch, the window and the tools read. `found`: what `trial` measured; what has no place in the common report is under `core_details`."""
    from .conversion_gates import route_warnings
    from .library import file_sha256
    from .platforms import target_id
    from .psx_conversion import container_notes
    from .systems.psx import PLAYSTATION
    from .toolchain import describe as toolchain_description
    states, rows = dict(found['quick_states']), found['final_checks']
    kept = ('title', 'serial', 'known_hardware_differences', 'holds', 'measures', 'introduction', 'player_start', 'input_check', 'engine_revision', 'engine_with_our_corrections',
            'simulation_identity', 'counter_unit', 'video_mode')
    notes = container_notes(item.discs, item.path)
    return {
        'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(), 'core': 'psxrecomp',
        'system': {'id': 'psx', 'name': 'Sony PlayStation', 'status': PLAYSTATION.status}, 'private_development_only': False, 'target': target_id(),
        'rom': item.metadata(), 'converted': True,
        'disc': {'discs': [disc.metadata() for disc in item.discs], 'container': item.discs[0].container, 'carried': 'appended to the executable and read in place',
                 'changes': found['disc_changes']},
        'bios': (bios.metadata() | {'kind': 'player'}) if bios else {'kind': 'free', 'name': 'OpenBIOS (PCSX-Redux, MIT)'},
        'compiler': {'machine': 'PSXRecomp (PolyForm Noncommercial 1.0.0)', 'machine_revision': found['engine_revision'], 'adaptation': found['engine_with_our_corrections'],
                     'native_cpu': "the disc's boot program and the BIOS translated to C ahead of time, and the code the routes saw arriving from the disc; the rest runs on the "
                                   "engine's interpreter and is counted"},
        **{key: found[key] for key in kept},
        'final_checks': rows, 'route_warnings': route_warnings([{**row, 'scenario': row['name']} for row in rows]) + notes,
        'native_validation': {'passed': True, 'scope': SCOPE, 'reference_kind': REFERENCE, 'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                              'hardware_fidelity_validated': False, 'full_game_validated': False,
                              'packed_reference_match': True},      # the routes ran in the finished file: nothing is compressed nor added after them
        'native_coverage': "the boot program from its entry and its calls, the BIOS, and the code of the disc that the routes ran, each used only while the RAM holds the words it was made from"
                           + (f'; {left} image(s) of that code could not be translated and are interpreted' if (left := found['overlays'].get('images_left_to_the_interpreter')) else ''),
        'runtime_learning': False, 'hardware_fidelity': 'not measured' + ('' if bios else '; free BIOS (OpenBIOS) instead of the console\'s own'),
        'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False,
        'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'compatibility': 'exact disc, engine revision, corrections and build settings',
                        'validation': {'fresh_process_match': states['same'] and states['another_process'], **states}},
        'artwork': dressed['artwork'], 'windows_metadata': dressed['windows_metadata'], 'executable': final.name, 'build_executable': str(final),
        'build_directory': found['build_directory'], 'toolchain': toolchain_description(), 'published_compressed': False, 'executable_sha256': file_sha256(final),
        'executable_bytes': final.stat().st_size, 'scan_level': level, 'conversion_phases_seconds': found['phases_seconds'], 'conversion_wall_seconds': found['wall_seconds'],
        'light_guns': light_guns(found['serial']),
        'qualification_scope': {'controls': 'DualShock pad (digital mode at power-on; sticks, the Analog button), players 1 and 2; the routes drive player 1 with the digital buttons',
                                'universal_zero_fallback_claim': False},
        'core_details': {key: value for key, value in found.items() if key not in {*kept, 'final_checks', 'quick_states', 'phases_seconds', 'wall_seconds', 'disc_changes', 'bios', 'rom', 'system'}}}
