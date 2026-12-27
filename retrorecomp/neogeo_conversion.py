"""Neo Geo native conversion through the shared batch/export contract.

BIOS selection, reference comparison, packed replay and state checks precede
replacement of an existing export. Private probe data never enter game folders.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from . import __version__, neogeo_home, timings as stages
from .conversion_common import check_exit, resolve_scan_level, spawn
from .delivery_evidence import (FrameRow, deliver_packed, liveness_summary, replay_packed, replay_routes, report_fields,
                                require_moving_picture, silent_hash, silent_sound_hash)
from .core import executable_name, ConversionError, StopRequested
from .library import atomic_json
from .report_schema import write_report
from .neogeo import read_set, validate_bios
from .neogeo_build import convert_reference, GEOLITH_REV, LITHOGEN_REV, aes_available, aes_compatible, probe_failure
from .neogeo_validation import extended_routes, compare, route_arguments
from .paths import selected_bios_path
from .toolchain import describe as toolchain_description


# The report keys of a route's liveness, from the common record of delivery_evidence: the names CPS-1 writes in final_checks[].liveness.
LIVENESS_FIELDS = {'frames': 'frames', 'distinct_pictures': 'distinct_pictures', 'picture_changes': 'picture_changes',
                   'last_picture_change_frame': 'last_picture_change_frame', 'audible_frames': 'audible_frames',
                   'last_audible_frame': 'last_audible_frame'}


# What the reference run of a route keeps of the code it observes outside the fixed ROM: at most this many variants of work-RAM
# 68000 code and of Z80 code (`RR_NG_VARIANT_CAP` in `native/neogeo_reference.h`, written in the report as `variant_cap`). A note
# beyond it is counted, not kept.
VARIANT_CAP = 4096


def discovery_limits(project: Path, emit=print) -> dict:
    """The code the reference runs observed and could not keep, from `native-discovery/<route>-reference.json`.

    `m68k_ram_variants_dropped` and `z80_variants_dropped` count the observations of work-RAM 68000 code and of Z80 code
    that did not fit `VARIANT_CAP` (the same variant met again counts again), so they are not numbers of distinct variants.
    The figures are a maximum over the routes, never a sum, like the other fallback figures. Code that was dropped is not
    translated: if a run reaches it, the counted interpreter fallback runs it. A report that lacks a key (a reference
    executable older than this field) reads None, never 0."""
    routes, found, cap = {}, {}, VARIANT_CAP
    for path in sorted((project / 'native-discovery').glob('*-reference.json')):
        report = json.loads(path.read_text(encoding='utf-8'))
        routes[path.name[:-len('-reference.json')]] = row = {
            'm68k_ram_variants': len(report.get('m68k_ram_variants', ())),
            'm68k_ram_observations_truncated': report.get('m68k_ram_observations_truncated'),
            'm68k_ram_variants_dropped': report.get('m68k_ram_variants_dropped'),
            'z80_variants': len(report.get('z80_variants', ())),
            'z80_variants_dropped': report.get('z80_variants_dropped')}
        cap = report.get('variant_cap', cap)
        for key in ('m68k_ram_variants_dropped', 'z80_variants_dropped'):
            if row[key] is not None:
                found[key] = max(found.get(key, 0), row[key])
    flags = [row['m68k_ram_observations_truncated'] for row in routes.values() if row['m68k_ram_observations_truncated'] is not None]
    truncated = any(flags) if flags else None
    dropped = any(found.values()) or bool(truncated)
    if dropped:
        emit('Neo Geo: the reference runs dropped observed code (work-RAM 68000 observations: '
             f'{found.get("m68k_ram_variants_dropped", 0)}, Z80 variants: {found.get("z80_variants_dropped", 0)}, limit '
             f'{cap} each); a run that reaches it uses the counted interpreter fallback.')
    return {'variant_cap': cap, 'routes': routes,
            'm68k_ram_observations_truncated': truncated,
            'm68k_ram_variants_dropped': found.get('m68k_ram_variants_dropped'),
            'z80_variants_dropped': found.get('z80_variants_dropped'),
            'observed_code_dropped': dropped}


def trace_rows(trace: Path):
    """The per-frame rows of a route's trace (frame, cpu, hardware, z80, image, pcm, samples) for `delivery_evidence`.

    A frame is audible when its sound hash is not the hash of silence for its number of samples."""
    for line in trace.read_text(encoding='ascii').splitlines():
        fields = line.split(',')
        if len(fields) != 7 or not fields[0].isdigit():   # the first line names the columns
            continue
        frame, image, sound, samples = int(fields[0]), fields[4], fields[5], int(fields[6])
        yield FrameRow(frame, image, sound=sound, audible=sound != silent_hash(samples))


def route_liveness(trace: Path) -> dict:
    """Picture and sound activity of one route, read from its per-frame trace.

    A picture change is a frame whose image hash differs from the previous frame's; a frame is audible when its sound hash is
    not the hash of silence. This is evidence that the route reached a moving picture and sound (gate G8), nothing more: it
    says nothing about what the picture shows or about play. The counting is `delivery_evidence.liveness_summary`."""
    return report_fields(liveness_summary(trace_rows(trace)), LIVENESS_FIELDS)


def check_routes(executable: Path, project: Path, set_name: str, qualification=None, *, workers=1, delivered=None) -> list[dict]:
    """Recheck the packed candidate against its fresh pre-learning reference.

    With `delivered` (the DeliveredFile whose path is `executable`), the routes are replayed through `replay_packed`: a
    compressed copy that fails is replaced by the build as built and every route is replayed again on it."""
    directory = project / 'packed-checks'
    directory.mkdir(exist_ok=True)
    checked = []
    def verify(row):
        name, (frames, _) = row
        report = directory / (name + '.json')
        trace = directory / (name + '.csv')
        script = project / 'native-discovery' / (name + '.inputs')
        run = spawn([str(executable), '--headless', *route_arguments(name), '--frames', str(frames),
            '--script', str(script), '--rtc-seed', '1760000000', '--report', str(report), '--trace', str(trace)],
            cwd=directory, timeout=max(240,frames/60*4), capture_output=True)
        check_exit(run, lambda result: ConversionError(str(probe_failure('packed '+name, result))))
        native = json.loads(report.read_text(encoding='utf-8'))
        reference = json.loads((project / 'native-discovery' / (name + '-reference.json')).read_text(encoding='utf-8'))
        compare(native, reference, require_native=False)
        if not native['nonzero_samples'] or native['nonuniform_frames'] < frames // 2:
            raise ConversionError('Neo Geo validation produced no usable image/audio.')
        liveness = route_liveness(trace)
        require_moving_picture(liveness, lambda: ConversionError(
            f'Neo Geo {name}: the picture never changed during the route; the game is stuck.'))
        return {'name': name, 'frames': frames, 'native_entries': native['native_68000'],
            'interpreted_opcodes': native['interpreted_68000'],
            'audio_native_opcodes': native['native_z80'], 'audio_interpreted_opcodes': native['interpreted_z80'],
            'interpreter_percent': round(100*native['interpreted_68000']/max(1,native['native_68000']+native['interpreted_68000']),6),
            'reference_match': True, 'cpu_hash': native['cpu_hash'], 'ram_hash': native['ram_hash'],
            'hardware_hash': native['extended_hardware_hash'], 'z80_hash': native['z80_hash'],
            'image_hash': native['image_hash'], 'pcm_hash': native['pcm_hash'], 'liveness': liveness}
    routes = neogeo_home.routes(project,set_name,extended_routes(set_name,qualification,aes=aes_available(project)))
    if delivered is None:return replay_routes(routes.items(),verify,workers=workers)
    return replay_packed(delivered,routes.items(),verify,workers=workers)


def convert(path: Path, **options) -> Path:
    """Convert one cartridge. Hints that other players shared (imported bank,
    shared base) may be wrong: a conversion that fails after using some is
    run again without them, and when that succeeds they are discarded and the
    report says so (`knowledge.imported_hints_rejected`). The batch's own
    retry cannot do this for Neo Geo: it names a cartridge by its file hash,
    the imported hints by the cartridge and BIOS together."""
    from . import neogeo_knowledge
    emit=options.get('emit',print)
    neogeo_knowledge.forget_imported_use()
    try:
        return _convert(path,**options)
    except StopRequested:
        raise
    except Exception as error:
        identity=neogeo_knowledge.imported_in_use()
        if not identity:raise
        reason=str(error).strip().splitlines()[0][:300] if str(error).strip() else type(error).__name__
    from .knowledge import discard_imported, imported_set_aside
    emit('Neo Geo: failed with imported discoveries; converting again without them.')
    neogeo_knowledge.forget_imported_use()
    with imported_set_aside('ng',identity):
        executable=_convert(path,**options,_rejected={'identity':identity,'reason':reason})
    try:
        discard_imported('ng',identity,reason)
        emit('Neo Geo: imported discoveries for this cartridge and BIOS set aside; they caused the failure.')
    except OSError:
        emit('Neo Geo: imported discoveries for this cartridge and BIOS could not be set aside.')
    return executable


def record_candidate_validation(project,candidate,notice,checks):
    """Complete the build's native-validation.json once the delivered executable passed every route.

    `validated_candidate` names the file that was compared: 'packed' normally, 'unpacked' when UPX could not
    pack and test a large Linux game and the published file is the build as it is (`notice` is then packing's
    {'notice': reason}); the report's `packing` field says the same. The digest key follows the same word."""
    validation=json.loads((project/'native-validation.json').read_text(encoding='utf-8'))
    kind='unpacked' if notice else 'packed'
    validation.update(passed=True,awaiting_packed_validation=False,validated_candidate=kind,
        routes=[{'route':row['name'],'frames':row['frames'],'passed':True,
                 'main_native':row['native_entries'],'main_fallback':row['interpreted_opcodes'],
                 'sound_native':row['audio_native_opcodes'],'sound_fallback':row['audio_interpreted_opcodes']}
                for row in checks])
    validation[kind+'_sha256']=hashlib.sha256(Path(candidate).read_bytes()).hexdigest()
    if notice:validation['unpacked_reason']=notice['notice']
    atomic_json(project/'native-validation.json',validation)
    return validation


def cpu_share(parallel_games=1) -> int:
    """Host CPUs one conversion may keep busy now with its own probes (a probe is a single-threaded game process): its share
    of the conversions running (core_budget); outside a counted conversion, its share of `parallel_games`."""
    from . import core_budget
    from .platforms import available_cpus, game_cpu_share
    if core_budget.counted():
        return core_budget.share()
    return max(1,min(game_cpu_share(),available_cpus()//max(1,parallel_games)))


def validation_workers(routes: int, parallel_games=1) -> int:
    """Routes of one conversion replayed together: its CPU share, never more than its routes. Only the schedule changes:
    every route and check is the same run with the same inputs, so the report fields and hashes do not move."""
    return max(1,min(int(routes),cpu_share(parallel_games)))


def _convert(path: Path, *, ng_bios=None, bios=None, title=None, output=None, cover=None,
             use_cover=True, online_cover=True, boxart_dir=None, icon_tags=True,
             language='en', passes=3, frames=3600, backend='banked', standard_override=None,
             publish_result=True, profile=None, ng_qualification_routes=None, ng_parallel_games=1,
             scan_level=None, emit=print, _rejected=None) -> Path:
    started=time.perf_counter()
    from .scan_levels import neogeo_budget
    level=resolve_scan_level(scan_level)
    scan=neogeo_budget(level)
    timings={}
    # convert_reference runs the whole preparation in one call. Its steps are named from here, without editing
    # neogeo_build, neogeo_codegen or neogeo_z80: the key of the quick states hashes their code.
    from . import neogeo_build, neogeo_codegen, neogeo_z80
    from . import neogeo_enhanced_sound
    neogeo_enhanced_sound.install(neogeo_build)   # the enhanced-mode sound rule, staged from here: see that module
    stages.instrument(neogeo_build, 'configure_build', 'compile')
    stages.instrument(neogeo_build, 'compile_native', 'reference_runs')
    stages.instrument(neogeo_codegen, 'generate', 'code_generation')
    stages.instrument(neogeo_z80, 'generate', 'code_generation')
    firmware=selected_bios_path(ng_bios or bios)
    if firmware is None:
        raise ConversionError('Select your BIOS archive in Options → Neo Geo before converting.')
    bios_info=validate_bios(firmware)
    if profile is not None:
        raise ConversionError('Neo Geo identifies cartridge layouts by CRC; Sega TOML profiles do not apply.')
    if standard_override not in (None, 'mvs'):
        raise ConversionError('Neo Geo currently uses the qualified MVS Europe profile.')
    game=read_set(path)
    title=title or game.title
    if scan['route_count']:
        # Extended and thorough add credited pseudo-random routes to the
        # qualification routes of this set, as developer extra routes: same
        # validation, fallback stays reported rather than fatal.
        from .random_routes import long_routes as pseudo_random_routes, neogeo_script
        plans=dict(ng_qualification_routes or {})
        extra=dict(plans.get(game.set_name,{}))
        for route in pseudo_random_routes('ng',game.sha256,count=scan['route_count'],frames=scan['route_frames']):
            extra.setdefault(route.name,(route.frames,neogeo_script(route)))
        plans[game.set_name]=extra
        ng_qualification_routes=plans
        emit(f'Neo Geo scan level {level}: {scan["route_count"]} reproducible pseudo-random routes of '
             f'{scan["route_frames"]} frames, with a credit, join the qualification routes.')
    workers=validation_workers(len(extended_routes(game.set_name,ng_qualification_routes,aes=True)),ng_parallel_games)
    check_workers=cpu_share(ng_parallel_games)
    presentation={'rom_path':path,'export_identity':game.sha256,'cover':cover,
        'use_cover':use_cover,'online_cover':online_cover,'boxart_dir':boxart_dir,'emit':emit,
        'feedback_output':output}
    executable=convert_reference(path,bios=firmware,set_name=game.set_name if path.suffix.casefold()!='.neo' else None,
        native=True,title=title,presentation=presentation,pack=False,emit=emit,qualification=ng_qualification_routes,
        validation_workers=workers,defer_to_packed=True,
        extension=neogeo_home)                    # Home held by the program, for a BIOS that carries the mark
    timings['prepare_translate_build_and_compare']=round(time.perf_counter()-started,3)
    phase=time.perf_counter()
    import os
    project=executable.parents[2 if os.name == 'nt' and executable.parent.name == 'Release' else 1]
    manifest=json.loads((project/'input.json').read_text(encoding='utf-8'))
    if manifest['bios']['sha256']!=bios_info['sha256'] or manifest['source']['sha256']!=game.sha256:
        raise ConversionError('Neo Geo cartridge or BIOS changed during conversion; add the files again.')
    from .neogeo_knowledge import remember_prepared
    remember_prepared(game.sha256,manifest['prepared']['sha256'])
    used=json.loads((project/'knowledge-use.json').read_text(encoding='utf-8'))
    if used.get('imported'):
        emit(f'Neo Geo: {used["imported"]} numeric hints from other players guided this conversion; '
             'every route is still checked against the fresh reference.')
    console_capable=aes_compatible(project/'cartridge.neo')
    home=neogeo_home.project_home(project)
    console_available='aes' in bios_info and console_capable and not home
    # The game's second machine, with its own routes and checks: a console AES, or the arcade board held in Home.
    second='home' if home else 'aes' if console_available else None
    if not console_capable:emit('Neo Geo: Arcade Only; AES is not a supported machine for this cartridge.')
    packed=project/'packed-game.exe'
    delivered=deliver_packed(executable,packed,'Neo Geo',emit)
    timings['executable_compression']=round(time.perf_counter()-phase,3);phase=time.perf_counter()
    with stages.phase('packed_replays'):
        checks=check_routes(packed,project,game.set_name,ng_qualification_routes,workers=workers,delivered=delivered)
    # `verify` compared each route with its reference and raised on a difference. A compressed copy that failed was replaced
    # by the build as built and replayed again (`replay_packed`): the notice is read now, not before.
    notice=delivered.notice
    delivered.record_match(row['name'] for row in checks)
    # The delivered, compressed executable is the native candidate. Compare
    # every route once against the fresh reference; an earlier uncompressed
    # replay of identical CPU code adds no coverage. Until this gate passes,
    # the build receipt remains explicitly unqualified.
    record_candidate_validation(project,packed,notice,checks)
    timings['packed_replays']=round(time.perf_counter()-phase,3);phase=time.perf_counter()
    from .neogeo_state_checks import check as check_states
    warmups=(30,3300,7000) if game.set_name=='nam1975' else (30,4500,6000)
    state_script=project/'native-discovery'/('card-save.inputs' if game.set_name=='nam1975' else 'play.inputs')
    extra=(ng_qualification_routes or {}).get(game.set_name,{})
    if extra:
        longest,(count,_)=max(extra.items(),key=lambda row:row[1][0])
        warmups=(30,4500,count-600)
        state_script=project/'native-discovery'/(longest+'.inputs')
    emit('Neo Geo: checking F8/F9 in fresh processes and rejecting invalid states.')
    from concurrent.futures import ThreadPoolExecutor
    mode_jobs=min(workers,2) if second else 1
    with stages.phase('state_checks'), ThreadPoolExecutor(max_workers=mode_jobs) as pool:
        mvs=pool.submit(check_states,packed,project/'state-checks',warmups=warmups,
            input_script=state_script,require_native=False,workers=max(1,check_workers//mode_jobs))
        other=pool.submit(check_states,packed,project/f'{second}-state-checks',warmups=(30,4500),
            input_script=project/f'native-discovery/{second}-play.inputs',require_native=False,
            workers=max(1,check_workers//mode_jobs),mode=second) if second else None
        states=mvs.result()
        if other:states[second]=other.result()
    timings['state_checks']=round(time.perf_counter()-phase,3);phase=time.perf_counter()
    from .neogeo_persistence_checks import check as check_memory
    emit('Neo Geo: checking ordinary scores/card persistence without F8/F9.')
    with stages.phase('save_checks'), ThreadPoolExecutor(max_workers=mode_jobs) as pool:
        mvs=pool.submit(check_memory,packed,project,frames=13800 if game.set_name=='nam1975' else 7200,script=state_script)
        other=pool.submit(check_memory,packed,project,frames=7200,
            script=project/f'native-discovery/{second}-play.inputs',mode=second) if second else None
        ordinary=mvs.result()
        if other:ordinary[second]=other.result()
    if home:
        emit('Neo Geo: checking Arcade and Home together: quick states and scores.')
        ordinary['arcade_and_home']=neogeo_home.check_both_modes(packed,project)
        emit(neogeo_home.both_modes_text(ordinary['arcade_and_home']))
    timings['ordinary_saves']=round(time.perf_counter()-phase,3)
    from .metadata import game_metadata
    from .neogeo_knowledge import remember
    memory=remember(project,checks,states,title=title,source=game.metadata())
    from .systems.neogeo import NEOGEO
    native_coverage=all(not row['interpreted_opcodes'] and not row['audio_interpreted_opcodes'] for row in checks)
    report={'tool':'Retro-Recomp','version':__version__,
        'status':'completed' if not NEOGEO.experimental and native_coverage else 'experimental',
        'created_utc':datetime.now(timezone.utc).isoformat(),'system':{'id':'ng','name':'Neo Geo'},
        'rom':game.metadata(),'prepared_cartridge':manifest['prepared'],'bios':bios_info,
        'compiler':{'repository':'libretro/geolith-libretro','revision':GEOLITH_REV,
                    'loader_revision':LITHOGEN_REV,'native_cpu':'shared 68000 and guarded Z80'},
        'final_checks':checks,'native_validation':{'passed':True,**delivered.validation_fields(),
            'reference_before_learning':True,'reference_kind':'internal Geolith hardware family',
            'cpu_agreement':True,'hardware_fidelity_validated':False,'full_game_validated':False},
        'video_model':{'standard':'mvs','region':'eu','visible_pixels':[320,224],'hz':59.185606},
        'audio_cpu':'Z80','counter_unit':'retired instructions','runtime_learning':True,
        'runtime_feedback':json.loads((project/'runtime-feedback-use.json').read_text(encoding='utf-8')),
        'physical_latency_measured':False,'game_states':{'supported':True,'save_key':'F8','load_key':'F9',
            'compatibility':'exact cartridge regions, selected BIOS, MVS Europe and runtime ABI','validation':states},
        'ordinary_saves':{'supported':True,'scope':'game-scoped MVS NVRAM and writable memory card',
            'path':'datas/saves/NeoGeo-<exact-cart-and-BIOS-key>.rrsave','validation':ordinary},
        'native_discovery':discovery_limits(project,emit),
        'knowledge':{**memory,'use':used,
                     **({'imported_hints_rejected':_rejected} if _rejected else {})},
        'artwork':json.loads((project/'artwork.json').read_text(encoding='utf-8')),
        'windows_metadata':game_metadata(title,False,standard='mvs',system_id='ng'),
        'executable':executable_name(title),'build_executable':str(executable),'toolchain':toolchain_description(),
        'build_directory':str(project),
        **delivered.report_fields(),
        'conversion_wall_seconds':round(time.perf_counter()-started,3)}
    report['conversion_phases_seconds']=timings
    report['validation_workers']=workers
    report['runtime_modes']={'default':'mvs','aes_available':console_available,
        'arcade_only':not console_capable,'aes_bios_present':'aes' in bios_info,'switch_key':'F11',
        'switch_restarts_game':bool(second),'enhanced_default':True}
    if home:report['runtime_modes'].update(home_by_program=True,home_default=False)
    report['scan_level']=level
    report['qualification_scope']={'system':'MVS','region':'Europe','bios':'NeoFree BIOS' if 'family' in bios_info else 'four verified user-supplied components',
        'controls':'ordinary two-player joysticks' if manifest['prepared'].get('ngh')!=0x236 else 'MVS trackball mapping not yet qualified',
        'native_board_families':['standard','LINKABLE','CT0','KOF98','SMA','MSLUGX','PVC'],
        'hardware_specification_checks':136,'independent_game_hardware_implementation':False,
        'electrical_bus_phases_qualified':False,'universal_zero_fallback_claim':False}
    report['qualification_extra_routes']={name:{'frames':count,'script_sha256':hashlib.sha256(text.encode('ascii')).hexdigest()}
        for name,(count,text) in (ng_qualification_routes or {}).get(game.set_name,{}).items()}
    if output is None:
        from .paths import games_directory
        output=games_directory(system_id='ng')/'datas/reports'/game.sha256
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    write_report(output/'conversion-report.json',report)
    return executable
