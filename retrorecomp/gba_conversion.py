"""Game Boy Advance conversion (docs/GAME_BOY_ADVANCE.md): the engine, our patches, the observation loop, the report.

The engine is `mstan/gbarecomp` (PolyForm Noncommercial 1.0.0, the author's permission held by the maintainer), pinned by
commit like the other machines' engines, downloaded at its pinned revision on the first conversion and never copied into
this repository; our fixes are carried as anchored patches on a staged copy (`gba_patches`, docs/UPSTREAMS.md). Its CPU
core is the engine's own submodule `arm-recomp-core` (MIT), kept at the revision the engine records.

What a conversion does, in this stage (the machine is supported since 1.7.6):

1. checks the cartridge and the player's BIOS (the one image the engine knows, by SHA-1);
2. builds the engine's recompiler once per patch set, and generates the BIOS code from the player's own file (private);
3. generates the cartridge's code from the engine's analysis plus what earlier runs learned (`gba_analysis`);
4. builds the engine's headless probe host with that code and runs it on bounded, scripted scenarios;
5. turns every PC that fell to the interpreter into paths (ROM roots, RAM routines copied from the cartridge) and repeats;
6. replays the scenarios with the engine's own interpreter alone and compares the final picture and cycle count;
7. writes the report through the common builder. The interpreter fallback is counted, never hidden.

It produces no player: the probe host has no window and no sound. The player is a host-kit adapter (a later stage).
The five measures stay apart: native code (counted fallback), CPU fidelity (agreement with the engine's own interpreter
on the scenarios, not an independent oracle), hardware fidelity, gameplay validation and physical latency (the last
three are not claimed).
"""
from __future__ import annotations

import collections
import copy
import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .core import ConversionError
from .gba import read_rom
from .platforms import target_id
from .report_schema import write_report
from .systems import get_profile

ENGINE_URL = 'https://github.com/mstan/gbarecomp.git'
# mstan/gbarecomp, 31 Oct 2026 (merge of release/final-gba-prs-20261101), read on 4-5 Nov 2026 (docs/GAME_BOY_ADVANCE.md).
ENGINE_REV = 'c1a5fda36fb41c2fcba6c901692006ac69d50555'
# The revision of external/arm-recomp-core the pinned engine records (not the head of that repository).
ARM_CORE_REV = '63dd32dd210a8bf18bbd11933393a7b87f9b3bf6'
LICENSE = 'PolyForm Noncommercial 1.0.0'
BOOT_FRAMES = 600
# Passes beyond the number asked for that run only while the last pass still taught something and the tested scenarios still interpret code:
# what a pass learns is built by the next one, and the last paths of a game often arrive on the third (a routine reached only after the others are native).
SETTLING_PASSES = 4
# The cycle count of the snapshot is the guest's, taken at the same machine cycle by both runs: it is expected to be equal; the
# tolerance only keeps one cycle of accounting from refusing a run whose memories and registers agree.
CYCLE_TOLERANCE = 2


# The memory counted for one probe or player process running a scenario (about 30 MB working set measured on 28 November 2026; counted generously).
PROBE_MEMORY_MB = 256

def _row(name, frames, native, interpreted, **extra) -> dict:
    percent = None if native is None or interpreted is None else 100 * interpreted / max(1, native + interpreted)
    return {'scenario': name, 'frames': frames, 'native_entries': native, 'interpreted_opcodes': interpreted,
            'interpreter_percent': percent, 'reference_match': None, **extra}


def report_of(source, level: str, rows: list, *, validation: dict | None = None, coverage=None, compiler=None,
              extra=None) -> dict:
    """The conversion report's own keys (the common builder adds the rest). Nothing here claims more than was measured."""
    document = {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
                'system': {'id': 'gba', 'name': 'Game Boy Advance'}, 'status': get_profile('gba').status, 'target': target_id(),
                'rom': source.metadata(), 'scan_level': level,
                'native_validation': validation or {'passed': None, 'scope': 'nothing was compared',
                                                    'cpu_fidelity_validated': False, 'independent_cpu_oracle': False},
                'native_coverage': coverage or 'not measured', 'final_checks': rows, 'gba_checks': rows,
                'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
                'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None,
                'physical_latency_measured': False}
    if compiler:
        document['compiler'] = compiler
    document.update(extra or {})
    return document


def skeleton_report(source, scenarios, level='standard') -> dict:
    """A report for scenarios run elsewhere, `(name, frames, native, interpreted)` each; nothing is measured here."""
    rows = [_row(name, frames, native, interpreted) for name, frames, native, interpreted in scenarios]
    return report_of(source, level, rows, validation={'passed': None, 'scope': 'skeleton: nothing was compared',
                                                      'cpu_fidelity_validated': False, 'independent_cpu_oracle': False})


def write_skeleton_report(path, source, scenarios, level='standard') -> dict:
    return write_report(path, skeleton_report(source, scenarios, level))


def _matches(native, reference) -> bool | None:
    """Do the engine's generated code and its own interpreter end a scenario in the same place? None when no
    reference run ended."""
    if reference is None or reference.returncode or native.returncode:
        return None
    return not differences(native, reference)


def differences(native, reference) -> list[str]:
    """What differs between two runs that both ended: the picture, the guest's cycle count, the state of the machine (memories and device registers,
    then the CPU registers) and the sound (a hash of every sample the mixer produced, and how many) at the first VBlank after the frame limit, which
    both runs reach at the same machine cycle. A measure one of them did not give counts as different: no agreement is claimed without it."""
    if native.cycles is None or reference.cycles is None or not native.mem_hash or not reference.mem_hash:
        return ['the state (one of the two runs reported none)']
    found = []
    if not native.frame_sha256 or native.frame_sha256 != reference.frame_sha256:
        found.append('the picture')
    if abs(native.cycles - reference.cycles) > CYCLE_TOLERANCE:
        found.append(f'the cycle count ({native.cycles - reference.cycles:+d})')
    if native.mem_hash != reference.mem_hash:
        found.append('the memories or device registers')
    if native.cpu_hash != reference.cpu_hash:
        found.append('the CPU registers')
    if not native.audio_hash or native.audio_hash != reference.audio_hash or native.audio_samples != reference.audio_samples:
        found.append('the sound')
    return found


def validation_failures(rows: list, runs: dict, references: dict | None = None) -> list[str]:
    """Why a conversion cannot be delivered, one sentence per scenario; empty when every scenario ran to its end and the generated code ended where
    the engine's own interpreter did. A scenario whose generated code stopped with an error is a failure, not a scenario that was skipped: before
    this check it was left out of the verdict and the conversion went on to publish the game."""
    failures = []
    for row in rows:
        name = row['scenario']
        run, reference = runs[name], (references or {}).get(name)
        if run.returncode:
            failures.append(f'{name}: the generated code stopped with exit code {run.returncode}' + (f' ({run.aborted})' if run.aborted else ''))
        elif row['reference_match'] is None:
            failures.append(f"{name}: the engine's interpreter did not replay it to the end"
                            + (f' (exit code {reference.returncode}: {reference.aborted})' if reference is not None and reference.returncode else ''))
        elif not row['reference_match']:
            failures.append(f"{name}: the generated code and the engine's interpreter end in different states"
                            + (f" (different: {', '.join(differences(run, reference))})" if reference is not None else ''))
    return failures


def convert(path: Path, **arguments) -> Path:
    """Convert one cartridge (see `_convert`). Rows received from other players (the shared base, an import) are hints: a conversion that fails with some of them
    (the generator refuses a root, or the generated code differs from the engine's interpreter) is converted once more without them, here, because the batch's
    own retry only sets the imported bank aside and a qualified row would fail the cartridge on every conversion."""
    state: dict = {}
    try:
        return _convert(path, _state=state, **arguments)
    except ConversionError as error:
        if not state.get('received_rows'):
            raise
        arguments.get('emit', print)(f"Game Boy Advance: the conversion failed with {state['received_rows']} received rows; converting again without them.")
        return _convert(path, _state={}, use_shared=False, set_aside=str(error)[:300], **arguments)


def _convert(path: Path, *, output: Path | None = None, title: str | None = None, passes: int = 3, frames: int = 3600,
             scan_level: str | None = None, gba_bios=None, emit=print, player: bool = True, cover: Path | None = None,
             boxart_dir: Path | None = None, online_cover: bool = True, use_cover: bool = True, use_shared: bool = True,
             set_aside: str = '', _state: dict | None = None, **options) -> Path:
    """Convert one cartridge with the pinned engine. With `output` the player is built and returned (the report goes
    to `output`, the batch publishes the executable: compaction, the games folder); `player=False`, or no `output`, returns the headless probe host (the report goes to the project)."""
    from . import gba_analysis as analysis, gba_build as build, gba_engine as engine, gba_knowledge, gba_link, gba_patches, knowledge, path_profiles, timings
    from . import core_budget
    from .delivery_evidence import replay_routes
    from .conversion_common import check_run_budget, resolve_scan_level, write_if_changed
    from .core import slug, toolchain
    from .delivery_evidence import report_fields
    from .conversion_gates import route_warnings
    from . import gba_bios as firmware
    from .gba import read_bytes
    from .library import atomic_json, library_root
    from .paths import ROOT, selected_bios_path
    from .platforms import require_backend
    level = resolve_scan_level(scan_level)
    check_run_budget(passes, frames, 'Choose 1–10 passes and 1–10000 frames per test.')
    started = time.perf_counter()
    rom = read_rom(path)
    data = read_bytes(path)
    image = firmware.read(gba_bios)
    if image is None:
        raise ConversionError('This Game Boy Advance conversion was given no BIOS, or its file is gone: choose emibios, the free one, or your own (gba_bios.bin) in Options.')
    try:
        bios_record = firmware.record(image)
    except ValueError as error:
        raise ConversionError(f'Game Boy Advance: {error}. Choose another in Options.') from error
    bios, bios_sha1 = selected_bios_path(gba_bios), hashlib.sha1(image).hexdigest()
    require_backend('gba')
    cmake, generator = toolchain()
    title = title or rom.path.stem.split(' (')[0].strip() or rom.path.stem
    project = ROOT / '.build' / f'gba_{slug(title)}_{rom.sha256[:12]}_{ENGINE_REV[:8]}'
    project.mkdir(parents=True, exist_ok=True)
    emit(f'Game Boy Advance: {title}, {rom.size // 1024} KB, {rom.save_type}, CRC32 {rom.crc32:08X}.')
    checkout = engine.checkout(emit)
    digest = engine.patch_digest(gba_patches.PATCHES, gba_patches.ADDED_FILES)
    key = f'{ENGINE_REV[:8]}-{digest[:8]}'
    stage_root = ROOT / '.deps' / f'gbarecomp-stage-{key}'
    _, notes = engine.stage(stage_root, checkout, gba_patches.PATCHES, gba_patches.ADDED_FILES)
    recompile = build.recompiler(stage_root, key, cmake, generator, emit)
    bios_code = build.generate_bios(recompile, stage_root, bios, project / 'bios', emit)
    rom_file = project / 'rom.gba'
    write_if_changed(rom_file, data)
    sha1 = hashlib.sha1(data).hexdigest()
    store = library_root('gba') / rom.sha256 / ENGINE_REV / 'paths.json'
    observations = analysis.Observations()
    try:
        observations = analysis.observations_of(json.loads(store.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        pass
    imported = observations.size()
    emit(f'Game Boy Advance library: {imported} observed entries from earlier runs.')
    # Paths other players found (the shared base, an import) are built with the player's own, kept apart from them: they are used as hints, counted as
    # pending, never written to the player's paths and never part of the record this conversion shares (a row is the sender's until a conversion that
    # received it reaches it, which the engine's miss reports cannot show yet).
    received, received_info = gba_knowledge.shared_rows(
        rom.sha256, len(data), qualified=knowledge.qualified_game('gba', rom.sha256) if use_shared else None,
        imported=knowledge.imported_game('gba', rom.sha256) if use_shared else None, own=observations)
    if set_aside:
        received_info['set_aside_after_a_failure'] = set_aside
    if _state is not None:
        _state['received_rows'] = received.size()
    if received.size() or received_info['ignored'] or received_info['already_known']:
        emit(f"Game Boy Advance: {received_info['used_roots']} roots and {received_info['used_ram_copies']} RAM copies received from shared paths "
             f"({received_info['qualified_by_the_base']} qualified by the base, {received_info['pending']} pending"
             + (f", {received_info['left_out_by_the_cap']['roots']} roots left out by the cap" if received_info['left_out_by_the_cap']['roots'] else '')
             + '); this conversion checks them and qualifies none.')
    # The roots of the link cable (gba_link): reviewed data of this cartridge (none for most: the cable then runs through the counted interpreter fallback), built with the rest, never written to the player's own paths nor shared (they are not observed here).
    link_roots = gba_link.roots(rom.sha256)
    scripts = project / 'scripts'
    scenarios = [('boot', min(frames, BOOT_FRAMES), 'boot'), ('generic', frames, 'generic')]
    paths = {}
    for name, count, kind in scenarios:
        write_if_changed(scripts / f'{name}.txt', build.input_script(count, kind).encode('ascii'))
        paths[name] = scripts / f'{name}.txt'
    rows, runs, history, generated, unresolved, host = [], {}, [], {}, [], None
    reasons = collections.Counter()
    ram_code, ram_entries, image = analysis.RamCode(), [], data          # code the cartridge does not hold: memory of this conversion only
    capped, config_stats = set(), {}                                      # the caps that refused something: counted in the report, never silent
    learned_total, built_learned = analysis.Observations(), analysis.Observations()   # what this conversion's passes learned, and what the last pass built of it
    total = passes + SETTLING_PASSES
    # What each pass was built from, so that a pass whose run never ends goes back to the last one that did (below).
    last_good, reverted, number = None, False, 0
    while number < total:
        number += 1
        pass_inputs = (analysis.Observations(set(observations.roots), set(observations.spans)), copy.deepcopy(ram_code),
                       analysis.Observations(set(learned_total.roots), set(learned_total.spans)))
        timings.begin_pass(number)
        built_learned = analysis.Observations(set(learned_total.roots), set(learned_total.spans))
        in_build = analysis.Observations(observations.roots | received.roots | link_roots, observations.spans | received.spans)
        emit(f'Game Boy Advance pass {number}' + (f'/{passes}' if number <= passes else ' (settling)') + ': generating and compiling native ARM and Thumb code…')
        with timings.phase('code_generation'):
            image, ram_entries, ram_ranges = analysis.generator_image(data, ram_code)
            generator_rom = rom_file
            if ram_entries:                                  # the generator reads the cartridge followed by the RAM code bytes
                generator_rom = project / 'rom+ram.bin'
                write_if_changed(generator_rom, image)
            write_if_changed(project / 'game.toml', analysis.config_text(
                title, hashlib.sha1(image).hexdigest(), len(image), in_build, ram_entries, ram_ranges, config_stats,
                scan=(analysis.ROM_BASE, analysis.ROM_BASE + len(data)) if build.static_scan() else None).encode('utf-8'))
            try:
                generated = build.generate_game(recompile, generator_rom, project / 'game.toml', project / 'generated', emit,
                                                timeout=build.RECEIVED_GENERATION_TIMEOUT if received.size() or last_good else build.GENERATION_TIMEOUT)
            except build.GeneratorTimeout as error:
                # A generator that ended on the passes before and not on this one: what the last run added is what changed. As for a probe that never
                # ends (below), the last pass that ran is built again and kept.
                if last_good is None or reverted:
                    raise ConversionError(f'Game Boy Advance pass {number}: {error}') from error
                generated = None
        if generated is None:
            observations, ram_code, learned_total = last_good
            reverted, total = True, max(total, number + 1)
            emit(f'Game Boy Advance: the generator of pass {number} never ended; rebuilding the last pass that ran, without the entries that came after it.')
            continue
        emit(f"Game Boy Advance: {generated['functions']} functions in {generated['shards']} shards.")
        build.host_project(project, stage_root, project / 'generated', bios_code)
        host = build.build_host(project, cmake, generator, emit)
        runs, rows, learned, unresolved = {}, [], analysis.Observations(), []
        reasons = collections.Counter()
        fresh = 0
        # The scenarios run side by side (each in its own folder, the ROM and the probe read-only); what they returned is folded in scenario order, as the sequential
        # loop did it: the numbering of the RAM code versions, the paths learned and the report do not depend on which run ended first.
        # The phase is opened here, around the pool: one opened by a pool thread is not the recorder's and would leave the time in `other`.
        try:
            with timings.phase('native_runs'):
                outcomes = replay_routes(scenarios, lambda s: build.run_scenario(host, rom_file, sha1, bios, project / 'runs', s[0], s[1], paths[s[0]], bios_sha1=bios_sha1),
                                         workers=core_budget.workers(len(scenarios), per_worker_mb=PROBE_MEMORY_MB))
        except subprocess.TimeoutExpired:
            # A probe that never ends after a pass that did (a player's report of 13 Dec 2026: the third pass, one new entry, then 15 minutes on 600
            # frames): what this pass added is what changed. It is built again from the entries of the last pass that ran, and those are kept.
            if last_good is None or reverted:
                raise
            observations, ram_code, learned_total = last_good
            reverted, total = True, max(total, number + 1)
            emit(f'Game Boy Advance: a run of pass {number} never ended; rebuilding the last pass that ran, without the entries that came after it.')
            continue
        last_good = pass_inputs
        for (name, count, _), outcome in zip(scenarios, outcomes):
            runs[name] = outcome
            capped.update(address for address, _kept in outcome.capped)
            found, left = analysis.observations_from_misses(analysis.parse_misses(outcome.misses), data, outcome.iwram, outcome.ewram, outcome.samples)
            learned.merge(found)
            unresolved += left
            for item in left:
                known = ram_code.has(item.address, item.thumb)
                added = ram_code.take(item, outcome.samples)
                fresh += added
                if added:
                    reasons['RAM code seen on this pass: its guarded native code is built on the next one'] += 1
                elif known:
                    reasons['RAM code known: still reached by the interpreter (the live bytes are none of the versions built, or the code did not fit the image the generator reads)'] += 1
                else:
                    reasons[analysis.why_unresolved(item, data, outcome.iwram, outcome.ewram, outcome.samples)] += 1
            interpreted = outcome.coverage.get('interpreted_insns')
            rows.append(_row(name, count, None, interpreted, coverage=outcome.coverage.get('coverage'),
                             distinct_misses=outcome.coverage.get('distinct_misses'), healed_native=outcome.coverage.get('healed_native'),
                             aborted=outcome.aborted or None,
                             exit_code=outcome.returncode, picture_sha256=outcome.frame_sha256 or None,
                             cycles_total=outcome.cycles, audio_hash=outcome.audio_hash or None, audio_samples=outcome.audio_samples))
            history.append({**rows[-1], 'pass': number})
            emit(f"Game Boy Advance {name}: {outcome.coverage.get('coverage', 'no coverage report')}, "
                 f"{interpreted} interpreted instructions, {outcome.coverage.get('distinct_misses')} distinct addresses"
                 + (f", {outcome.coverage['healed_native']} healed natively (the engine's label counts a heal as not fully static)"
                    if outcome.coverage.get('healed_native') else '')
                 + (f'; stopped: {outcome.aborted}' if outcome.aborted else '.'))
        if reverted:
            emit('Game Boy Advance: no further entry is learned; the remaining fallback stays reported.')
            break                           # learning again would bring back the entry that made the run hang
        new = len(learned.roots - in_build.roots) + len(learned.spans - in_build.spans) + fresh
        observations.merge(learned)
        learned_total.merge(learned)
        if all(row['interpreted_opcodes'] == 0 and not row['aborted'] for row in rows):
            emit('Game Boy Advance: no interpreted instruction on the tested scenarios.')
            break
        if not new:
            emit('Game Boy Advance: no new entry; the remaining fallback stays reported.')
            break
        emit(f'Game Boy Advance: {new} new entries for the next pass.')
    timings.end_passes()
    # What the passes learned is kept before the long replay: a conversion that is stopped there has not lost it.
    store.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(store, path_profiles.validate_game(analysis.record(rom.sha256, len(data), ARM_CORE_REV, observations)))
    emit("Game Boy Advance: replaying the scenarios with the engine's own interpreter alone…")
    judged = [(row, name, count) for row, (name, count, _) in zip(rows, scenarios) if not runs[name].returncode]
    with timings.phase('reference_runs'):
        references = replay_routes(judged, lambda j: build.run_scenario(host, rom_file, sha1, bios, project / 'runs', j[1], j[2], paths[j[1]], timeout=3600, reference=True, bios_sha1=bios_sha1),
                                   workers=core_budget.workers(len(judged), per_worker_mb=PROBE_MEMORY_MB))
    for (row, name, _), reference in zip(judged, references):
        row['reference_match'] = _matches(runs[name], reference)
    failures = validation_failures(rows, runs, {name: reference for (_, name, _), reference in zip(judged, references)})
    if failures:
        # Nothing is published: the paths learned stay (they were saved above), the report is not written and the batch sees an error, so that it
        # converts again without imported paths if there were some.
        raise ConversionError('Game Boy Advance: the check against the engine\'s interpreter failed; no game was built. ' + '; '.join(failures) + '.')
    checked = [row for row in rows if row['reference_match'] is not None]
    validation = {'passed': (all(row['reference_match'] for row in checked) if checked else None),
                  'method': "final picture, guest cycle count and a hash of the machine state (memories, device registers, CPU registers) and a hash of every sound sample the mixer produced at the first VBlank after the frame limit, against the engine's own interpreter, same scenario",
                  'scope': "bounded scripted scenarios; the interpreter is the engine's, not an independent oracle",
                  'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                  'scenarios': [{'scenario': row['scenario'], 'frames': row['frames'], 'match': row['reference_match']}
                                for row in rows]}
    # Only what this conversion's own runs reached, built by the last pass, is a candidate for the record it shares (the check above has passed).
    record, promotion = gba_knowledge.promote(rom.sha256, data, built_learned, previous=gba_knowledge.library_record(rom.sha256),
                                              private={'ram_code_addresses': len(ram_code.variants), 'unresolved_misses': len(unresolved),
                                                       'versions_refused_by_the_converter': ram_code.refused})
    proof = gba_knowledge.reached(received, learned_total)
    coverage = {'imported_entries': imported, 'observed_entries': observations.size(),
                'rom_roots': len(observations.roots), 'ram_routines': len(observations.spans),
                'built_rom_roots': len(observations.roots | received.roots), 'built_ram_routines': len(observations.spans | received.spans),
                'shared_paths': gba_knowledge.shared_paths_report(received_info, proof),
                'link_cable': gba_link.report(rom.sha256),
                'unresolved_misses': len(unresolved), 'unresolved_reasons': dict(sorted(reasons.items())), 'generated': generated,
                'ram_code': {'addresses': len(ram_code.variants), 'versions': ram_code.size(), 'entries': len(ram_entries), 'parameter_words': len(ram_ranges),
                             'caps': {'versions_refused_by_the_converter': ram_code.refused, 'addresses_capped_in_the_probe': len(capped),
                                      'versions_without_a_mirror': config_stats.get('versions_without_mirror', 0),
                                      'image_over_the_cartridge_window': ram_code.image_overflow},
                             'image_bytes_added': len(image) - len(data),
                             'note': 'bytes the game had in work RAM that the cartridge does not hold; derived from it, kept in memory for the '
                                     'conversion and in the generated code (a guard compares the live bytes before every entry), never in the paths library'},
                'static_scan': {'enabled': build.static_scan(), **({'range': [analysis.ROM_BASE, analysis.ROM_BASE + len(data)], 'max_functions': build.STATIC_MAX_FUNCTIONS,
                                'note': 'static candidates of the pointer-table scan are compiled with the rest and counted in generated functions; none is counted as run or qualified '
                                        'until a route runs it, and a code the scan did not name stays interpreted and counted'} if build.static_scan() else {})},
                'tested_scenarios': [name for name, *_ in scenarios],
                'unit': 'interpreted ARM and Thumb instructions, counted by the engine'}
    compiler = {'url': ENGINE_URL, 'revision': ENGINE_REV, 'license': LICENSE, 'arm_core_revision': ARM_CORE_REV,
                'patch_digest': digest, 'patches': notes, 'bios': 'generated from emibios' if firmware.holds_emibios(bios_record) else "generated from the player's own system ROM, private"}
    exported = artwork = None
    delivery_extra: dict = {}
    if player and output is not None:
        exported, artwork = _export_player(project, stage_root, bios_code, (bios, bios_sha1, bios_record), rom_file, rom, title, sha1, emit,
                                           {'rom_path': rom.path, 'cover': cover, 'boxart_dir': boxart_dir,
                                            'online_cover': online_cover, 'use_cover': use_cover, 'emit': emit})
        delivered, liveness = _delivery_evidence(exported, project, scenarios, paths, emit)
        validation = {**validation, **delivered.validation_fields(),
                      'sound_heard': any(record['audible_frames'] for record in liveness.values())}
        for row in rows:
            row['liveness'] = report_fields(liveness[row['scenario']], LIVENESS_FIELDS)
        delivery_extra = {**delivered.report_fields(), 'delivered_file': delivered.kind, 'route_warnings': route_warnings(rows),
                          'sound_routes': {name: bool(record['audible_frames']) for name, record in liveness.items()}}
    report = report_of(rom, level, rows, validation=validation, coverage=coverage, compiler=compiler,
                       extra={'bios': bios_record, 'history': history, 'backend': 'gbarecomp-player' if exported else 'gbarecomp-probe-host',
                              'executable': exported.name if exported else build.HOST_NAME,
                              'build_executable': str(exported) if exported else str(host),
                              'build_directory': str(project), 'artwork': artwork,
                              'knowledge': gba_knowledge.knowledge_block(record, promotion, {**received_info, **proof}),
                              'conversion_wall_seconds': round(time.perf_counter() - started, 6), **delivery_extra,
                              'hardware_devices': [dict(entry, details=dict(entry['details'])) for entry in HARDWARE_DEVICES],
                              'qualification_scope': {'controls': 'two bounded key scripts of the engine (boot: none, generic: A, Start, Right, taps of A and B)',
                                                      'media': 'one cartridge image, its save chip read from its library strings',
                                                      'universal_zero_fallback_claim': False},
                              'player': ('host kit: window, controls, menus, sound at 32768 Hz mono, quick state, battery save'
                                         if exported else 'none: the probe host has no window and no sound')})
    destination = (output.resolve() if output else project) / 'conversion-report.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_report(destination, report)
    # The record this conversion shares: made once everything above has passed (an error before this line leaves the library's record as it was).
    summary = library_root('gba') / rom.sha256 / 'compilation.json'
    summary.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(summary, {'schema': 1, 'title': title, 'system': 'gba', 'game': rom.sha256, 'rom_sha256': rom.sha256, 'private_development_only': True,
                          'fresh_reference_passed': True, 'record': record, 'cores': gba_knowledge.engine(),
                          'record_source': "the misses of this conversion's own runs, built and checked against the engine's interpreter",
                          'record_counts': promotion})
    emit('Game Boy Advance run checked on tested scenarios; gameplay and hardware fidelity remain unverified.')
    return exported or host


# The units the engine models that are not the ARM7TDMI: named in the report (gate G2), without a counter of their own: the engine runs them as C models and the
# ARM core's instruction counts below do not include them.
HARDWARE_DEVICES = (
    {'id': 'gba_ppu', 'kind': 'video_unit', 'mode': 'emulated',
     'details': {'by': 'the pinned engine (src/gba), a C model', 'what': 'the picture processing unit: background modes 0 to 5, affine layers, sprites, windows, blending'}},
    {'id': 'gba_sound', 'kind': 'audio_unit', 'mode': 'emulated',
     'details': {'by': 'the pinned engine (src/gba), a C model', 'what': 'the four tone channels, the two Direct Sound channels and their DMA, mixed at 32768 Hz'}})
# The liveness keys of the report, from the common record of delivery_evidence.
LIVENESS_FIELDS = {'frames': 'frames', 'distinct_pictures': 'distinct_pictures', 'picture_changes': 'picture_changes',
                   'last_picture_change_frame': 'last_picture_change_frame', 'audible_frames': 'audible_frames',
                   'last_audible_frame': 'last_audible_frame', 'distinct_sound_blocks': 'distinct_sound_blocks'}


def _delivery_evidence(executable: Path, project: Path, scenarios: list, paths: dict, emit) -> tuple:
    """The player is run on the scenarios (the reference of the delivered file: its picture, its frame count and one row per frame, the hashes of the
    picture and of the sound), then the compressed copy that is delivered is run the same way and must give the same rows (gate G5); the rows say that the
    picture and the sound change (gate G8). Returns `(delivered, liveness)`. Not a reference of the CPU: that is the interpreter comparison above."""
    from . import gba_build as build, timings
    from .delivery_evidence import deliver_packed, liveness_summary, replay_packed, require_moving_picture
    work = project / 'delivery'
    emit('Game Boy Advance: running the player on the scenarios (the reference of the delivered file).')
    reference = {}
    from . import core_budget
    from .delivery_evidence import replay_routes
    with timings.phase('native_runs'):
        built = replay_routes(scenarios, lambda s: build.run_player(executable, work / s[0] / 'build', s[1], paths[s[0]]),
                              workers=core_budget.workers(len(scenarios), per_worker_mb=PROBE_MEMORY_MB))
    for (name, count, _), run in zip(scenarios, built):
        if run.returncode or run.frames != count or not run.rows:
            raise ConversionError(f'Game Boy Advance: the player did not run the {name} scenario to its end (code {run.returncode}, '
                                  f'frames {run.frames} of {count}); nothing was published.')
        reference[name] = run
    liveness = {name: liveness_summary(build.frame_rows(run.rows)) for name, run in reference.items()}
    require_moving_picture(liveness['generic'], lambda: ConversionError(
        'Game Boy Advance: the picture never changes on the generic scenario of the player; nothing was published.'))
    delivered = deliver_packed(executable, project / ('packed-' + executable.name), 'Game Boy Advance', emit)
    routes = [(name, count, paths[name]) for name, count, _ in scenarios]

    def replay(route):
        return build.run_player(delivered.path, work / route[0] / 'packed', route[1], route[2])

    def same(route, result):
        expected = reference[route[0]]
        return (result.returncode == 0 and result.frames == expected.frames and result.picture_sha256 == expected.picture_sha256
                and result.rows == expected.rows)

    with timings.phase('packed_replays'):
        replay_packed(delivered, routes, replay, same=same, workers=core_budget.workers(len(routes), per_worker_mb=PROBE_MEMORY_MB), mismatch=lambda route: ConversionError(
            f'Game Boy Advance: the delivered (compressed) player differs from the player as built on the {route[0]} scenario; nothing was published.'))
    return delivered, liveness


def _export_player(project: Path, stage_root: Path, bios_code: Path, bios: tuple, rom_file: Path, rom, title: str, sha1: str,
                   emit, presentation: dict | None = None) -> tuple[Path, dict | None]:
    """Build the player of this cartridge on the host kit. `bios`: its file, the file's SHA-1 and its record (gba_bios). The publication (compaction, the games folder) is the batch's."""
    from . import __version__, gba_player, timings
    from .core import dependencies, executable_name, toolchain
    from .platforms import sdl_install, sdl_library
    cmake, generator = toolchain()
    sdl = sdl_install()
    if not (sdl / sdl_library()).is_file():
        _, sdl, cmake, generator = dependencies(emit)
    file_name = executable_name(title)
    player = project / 'player'
    artwork = gba_player.prepare(player, stage_root, project / 'generated', bios_code, rom_file, bios, title=title,
                       name=Path(file_name).stem, sha1=sha1, sha256=rom.sha256, version=__version__, presentation=presentation)
    with timings.phase('compile'):
        built = gba_player.build(player, cmake, generator, sdl, emit)
    emit(f'Game Boy Advance player: {file_name}.')
    return built, artwork
