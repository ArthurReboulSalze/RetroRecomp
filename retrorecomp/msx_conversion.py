"""MSX conversion (experimental): an MSX1 or MSX2 cartridge and its BIOS translated by the banked Z80 chain, checked against
the reference interpreter, built into a game.

The steps: read the cartridge and guess its mapper (msx_rom.py); choose the BIOS (the player's own MSX BIOS, checked: a 32 KiB
main ROM on the MSX1, the main ROM and its 16 KiB sub-ROM on the MSX2; or C-BIOS 0.29a, pinned); generate the bodies of both and learn the code run from RAM (msx_build.learn, at most three passes) on a
the routes of the scan level (msx_routes: attract, play from a start chosen on the reference, long routes); run the native
program and the reference on every route and refuse the conversion when any compared field differs (CPU, RAM, VRAM, picture
of every frame, sound, PSG, banks, every frame's row); build the game with the host kit; replay the delivered (compressed)
file on every route; check quick states in a fresh process; write the report (schema 2). The MSX2 adds the V9938 (with its
command engine, timing approximated), the memory mapper and the clock (msx_setup_msx2). Shared paths: declined on the
MSX and the MSX2 (their RAM code is BIOS hooks with no source in the cartridge, docs/MSX.md section 7); the MSX2+ shares the
RAM windows a conversion learned, as offsets in the cartridge or in the embedded disks (msx2plus_knowledge), received before
learning and recorded once every check passed. The five measures stay apart: native code and CPU agreement with the reference
are measured on the route played;
hardware fidelity, gameplay and latency are not.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from . import timings as stages
from .state_envelope import damaged_states   # the damaged copies a game must refuse (one list, state_envelope.py)

BIOS_SIZE = 0x8000
SUBROM_SIZE = 0x4000
MAPPER_KIB = (128, 256, 512)
FRAMES = 3600                    # the batch's default route length (the profile's default_frames)
LIVENESS_FIELDS = {key: key for key in ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame',
                                        'audible_frames', 'last_audible_frame', 'distinct_sound_blocks', 'distinct_ram_states',
                                        'distinct_program_counters')}
WATCH = (0xFC9E, 0xFC9F)


class ConversionError(RuntimeError):
    """The conversion cannot go on; the message is for the player."""


def _main_rom(path: Path, generation: int) -> bytes:
    """A 32 KiB MSX main ROM of `generation` (byte 2Dh: 0 MSX1, 1 MSX2, 2 MSX2+, 3 turbo R)."""
    data = path.read_bytes()
    if len(data) != BIOS_SIZE:
        raise ValueError(f'{path.name}: an MSX BIOS is a 32 KiB main ROM ({len(data)} bytes here).')
    # The BIOS's first bytes are DI then JP to its start (F3 C3 xx xx), on every MSX BIOS and on C-BIOS.
    if data[0] != 0xF3 or data[1] != 0xC3:
        raise ValueError(f'{path.name}: not an MSX BIOS (it does not start with DI and a jump).')
    if data[0x2D] != generation:
        if generation == 0:
            raise ValueError(f'{path.name}: an MSX2 or later BIOS; the MSX profile converts for an MSX1 and needs an MSX1 BIOS.')
        if data[0x2D] == 0:
            raise ValueError(f'{path.name}: an MSX1 BIOS; choose it for the MSX profile, the MSX2 needs an MSX2 BIOS.')
        raise ValueError(f'{path.name}: an MSX2+ or turbo R BIOS; the MSX2 profile needs an MSX2 BIOS (no V9958 yet).')
    return data


def own_bios(path) -> tuple[bytes, str] | None:
    """The player's own MSX1 BIOS (a 32 KiB main ROM): its bytes and SHA-256, None when no path is given."""
    if not path:
        return None
    data = _main_rom(Path(path), 0)
    return data, hashlib.sha256(data).hexdigest()


def own_bios2(main, sub, generation: int = 1) -> tuple[bytes, str] | None:
    """The player's own MSX2 (generation 1) or MSX2+ (generation 2) BIOS: its main ROM and its 16 KiB sub-ROM, as the 64 KiB
    BIOS source of msx_setup_msx2 (main, an empty logo page, sub-ROM) and its SHA-256; None when neither is given."""
    name = 'MSX2+' if generation == 2 else 'MSX2'
    if not main and not sub:
        return None
    if not main or not sub:
        raise ValueError(f'An {name} BIOS of your own is two files: the main ROM and its sub-ROM. Choose both in Options.')
    data = _main_rom(Path(main), generation)
    sub_data = Path(sub).read_bytes()
    if len(sub_data) != SUBROM_SIZE or sub_data[:2] != b'CD':
        raise ValueError(f'{Path(sub).name}: not an {name} sub-ROM (16 KiB starting with "CD").')
    image = data + bytes([0xFF]) * 0x4000 + sub_data
    return image, hashlib.sha256(image).hexdigest()


def _bios_files(work: Path, bios_image: bytes, msx2: bool, mapper_kib: int, plus: bool = False, disk: bool = False) -> list[str]:
    """The BIOS source written beside the work (main ROM, logo page when there is one, MSX2 sub-ROM; on the MSX2+ the disk ROM
    of a disk game at 10000h; the MSX-MUSIC BIOS at 14000h on any board that has it) and the runners' options for it."""
    (work / 'bios_main.rom').write_bytes(bios_image[:0x8000])
    args = ['--main', str(work / 'bios_main.rom')]
    if len(bios_image) > 0x8000:
        (work / 'bios_logo.rom').write_bytes(bios_image[0x8000:0xC000])
        args += ['--logo', str(work / 'bios_logo.rom')]
    if msx2:
        (work / 'bios_sub.rom').write_bytes(bios_image[0xC000:0x10000])
        args += ['--sub', str(work / 'bios_sub.rom'), '--mapper-kib', str(mapper_kib)]
    if disk:                                        # an MSX2+ disk game: the player's disk ROM
        (work / 'bios_diskrom.rom').write_bytes(bios_image[0x10000:0x14000])
        args += ['--diskrom', str(work / 'bios_diskrom.rom')]
    if plus:
        args += ['--msx2plus']
    if len(bios_image) >= 0x18000:                  # MSX-MUSIC: its BIOS ends the BIOS source
        (work / 'bios_fm.rom').write_bytes(bios_image[0x14000:0x18000])
        args += ['--fmbios', str(work / 'bios_fm.rom')]
    return args


def _c_string(text: str) -> str:
    """A C string literal of `text` as UTF-8 bytes (octal escapes for everything outside printable ASCII)."""
    out = []
    for byte in text.encode('utf-8'):
        char = chr(byte)
        out.append('\\' + char if char in '"\\' else char if 32 <= byte < 127 and char != '?' else f'\\{byte:03o}')
    return '"' + ''.join(out) + '"'


def _system(model: str) -> dict:
    from .systems import get_profile
    profile = get_profile(model if model in ('msx2', 'msx2plus') else 'msx')
    return {'id': profile.id, 'name': profile.name}


def _basic_only(data: bytes) -> bool:
    """A cartridge whose header has no INIT and a TEXT pointer: an MSX-BASIC program, which C-BIOS cannot run."""
    for offset in (0, 0x4000):
        if data[offset:offset + 2] == b'AB':
            init = int.from_bytes(data[offset + 2:offset + 4], 'little')
            text = int.from_bytes(data[offset + 8:offset + 10], 'little')
            return init == 0 and text != 0
    return False


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None,
            msx_bios=None, frames=FRAMES, passes=3, scan_level=None,
            standard_override=None, profile=None, emit=print, model='msx1', msx2_bios=None, msx2_subrom=None,
            msx2_ram=256, msx2_diskrom=None, msx2_fmbios=None, msx2_kanji=None, msx2_soundcart='auto', **unused) -> Path:
    from . import __version__, z80_chain_build, msx_build, msx_cbios, msx_knowledge, msx_rom
    from .core import ROOT, executable_name
    from .library import entry_lock
    from .msx_rom import read_cartridge
    from .report_schema import write_report
    from .toolchain import describe as toolchain_description
    from . import msx_rom, msx_routes, route_start
    from .conversion_common import check_run_budget, resolve_scan_level
    from .delivery_evidence import (deliver_packed, liveness_summary, replay_packed, replay_routes, report_fields,
                                    require_moving_picture, same_trace)
    started = time.perf_counter()
    if profile is not None:
        raise ConversionError('MSX cartridges are read from their content; TOML cartridge profiles do not apply.')
    disks = None
    try:
        if model == 'msx2plus' and Path(path).suffix.casefold() in ('.dsk', '.di1', '.di2', '.m3u'):
            from .msx_disk import read_disks
            disks = read_disks(path)
            cart = _disk_game(disks)
        else:
            cart = read_cartridge(path)
    except (OSError, ValueError) as error:
        raise ConversionError(str(error)) from None
    guess = cart.guess
    # A MegaROM whose bytes show no store to a mapper register (it reaches them through computed addresses, as Bubble Bobble
    # does) is not refused here: the probe runs below try every mapper, and only when none fits is the cartridge refused.
    standard = 'pal' if standard_override == 'pal' else 'ntsc'
    msx2, plus = model in ('msx2', 'msx2plus'), model == 'msx2plus'
    machine_name = 'MSX2+' if plus else 'MSX2' if msx2 else 'MSX'
    if msx2:
        from .systems.msx import decided
        emit(f'{machine_name} ({decided(Path(path)) or "the console given to the conversion"}).')
    try:
        own = own_bios2(msx2_bios, msx2_subrom, 2 if plus else 1) if msx2 else own_bios(msx_bios)
    except (OSError, ValueError) as error:
        raise ConversionError(str(error)) from None
    diskrom = None
    if disks is not None:
        # A disk game needs the player's own MSX2+ BIOS (C-BIOS has no MSX-BASIC or DOS for the disk ROM to start) and the
        # player's own disk ROM (the TC8566AF interface of the Panasonic MSX2+); neither is ever shipped.
        if own is None or not msx2_diskrom or msx_cbios.is_cbios(own[0][:0x8000]):
            raise ConversionError(f'{Path(path).name}: MSX2+ disks need your own MSX2+ BIOS (its main ROM and sub-ROM) and your '
                                  'own disk ROM (16 KiB, the Panasonic TC8566AF interface), chosen in Options > MSX2+. '
                                  f'Retro-Recomp ships neither. {OWN_DISK_HINT}')
        diskrom = own_diskrom(msx2_diskrom)
    # Konami's Sound Cartridge (SCC+, 64 KB of RAM) in the cartridge slot of a disk game: the reviewed table by the first disk, or the
    # player's choice. None for every other game; the option is ignored without disks.
    soundcart = msx_rom.sound_cartridge(msx2_soundcart, hashlib.sha256(disks.images[0]).hexdigest()) if disks is not None else None
    if soundcart is not None:
        emit(f"MSX2+: this game gets Konami's Sound Cartridge (SCC+, 64 KB of RAM) in slot 1, the "
             f'{"SD Snatcher" if soundcart == "sd-snatcher" else "Snatcher"} layout.')
    mapper_kib = int(msx2_ram or 256) if msx2 else 0
    if msx2 and mapper_kib not in MAPPER_KIB:
        raise ConversionError(f'MSX2: the mapper RAM is {", ".join(map(str, MAPPER_KIB))} KiB, not {mapper_kib}.')
    if own is None and _basic_only(cart.data):
        raise ConversionError(f'{Path(path).name} starts as an MSX-BASIC cartridge: C-BIOS has no BASIC.'
                              + (f' Choose your own {machine_name} BIOS in Options to convert it.' if msx2 else f' {TRY_MSX2_CBIOS_HINT}'))
    title = title or Path(path).stem
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid MSX game title.')
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id=_system(model)['id']) / 'datas/reports' / cart.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    # The BIOS source: main ROM, logo page (FFh with an own BIOS on the MSX2, absent on the MSX1), then the MSX2 sub-ROM.
    if own is not None:
        bios_image, bios_source = own[0], {'kind': 'own', 'sha256': own[1]}
        if diskrom is not None:                    # the disk ROM ends the BIOS source (8 KB banks 8 and 9)
            bios_image = bios_image + diskrom
            bios_source['disk_rom_sha256'] = hashlib.sha256(diskrom).hexdigest()
    else:
        bios_image = msx_cbios.image(standard, emit, model=model if msx2 else 'msx1')
        bios_source = {'kind': 'c-bios', 'version': msx_cbios.VERSION, 'sha256': hashlib.sha256(bios_image).hexdigest()}
    # MSX-MUSIC: built into every MSX2+; on the MSX and MSX2 for a cartridge that names it (msx_rom.names_fm), unless the reviewed
    # table keeps it on the PSG without the player's own ROM.
    music = plus
    if not plus and msx_rom.names_fm(cart.data):
        kept = msx_rom.FM_KEPT_ON_PSG.get(cart.sha256)
        if kept and not msx2_fmbios:
            emit(f'{machine_name}: this cartridge looks for MSX-MUSIC, but {kept}: it plays on the PSG. Your own MSX-MUSIC ROM '
                 '(Options) gives it FM.')
            bios_source['fm_kept_on_psg'] = kept
        else:
            music = True
            which = 'your own MSX-MUSIC ROM' if msx2_fmbios else "C-BIOS's music ROM"
            emit(f'{machine_name}: this cartridge looks for MSX-MUSIC: the game gets the YM2413, with {which}.')
    if music:
        # Its BIOS at 14000h of the BIOS source (8 KB banks 10 and 11), after the disk ROM's place (FFh where there is none): the
        # player's own FM BIOS when chosen, else C-BIOS's music ROM.
        try:
            fm_bios = own_fmbios(msx2_fmbios) if msx2_fmbios else msx_cbios.music(emit)
        except (OSError, ValueError) as error:
            raise ConversionError(str(error)) from None
        bios_image = bios_image.ljust(0x14000, b'\xFF') + fm_bios
        bios_source['fm_bios'] = {'kind': 'own' if msx2_fmbios else 'c-bios', 'sha256': hashlib.sha256(fm_bios).hexdigest()}
    kanji = None
    if plus and msx2_kanji:
        # The player's own kanji font on ports D8h-DBh (C-BIOS has none): embedded in the player's game, never shipped.
        try:
            kanji = own_kanji(msx2_kanji)
        except (OSError, ValueError) as error:
            raise ConversionError(str(error)) from None
        bios_source['kanji_font'] = {'kind': 'own', 'bytes': len(kanji), 'sha256': hashlib.sha256(kanji).hexdigest()}
    # One work folder per cartridge and BIOS (with the kanji font when there is one): the probe, the bodies, the learned
    # patterns and the game are those of this pair.
    work = ROOT / '.build' / 'msx' / (f"{cart.sha256[:12]}-"
                                      f"{hashlib.sha256(bios_image + (kanji or b'') + (soundcart or '').encode('ascii')).hexdigest()[:8]}")
    timings = {}
    probe = reference_probe = None
    standard_args = ['--pal'] if standard == 'pal' else []
    with entry_lock(work, timeout=1800):
        work.mkdir(parents=True, exist_ok=True)
        bios_args = _bios_files(work, bios_image, msx2, mapper_kib, plus, disk=disks is not None)
        if soundcart is not None:
            bios_args += ['--soundcart', SOUND_CARTRIDGE_ARGUMENT[soundcart]]
        msx_build.set_music(work, music)
        if kanji is not None:
            if not (work / 'kanji.rom').is_file() or (work / 'kanji.rom').read_bytes() != kanji:
                (work / 'kanji.rom').write_bytes(kanji)
            bios_args += ['--kanji', str(work / 'kanji.rom')]
        if disks is not None:
            for disk in disks.disks:                          # read in place; drive A holds the first
                bios_args += ['--disk', str(disk)]
        if guess.mapper != 'plain':
            # A mapper cartridge: the static guess reads LD (nn),A stores only; short reference runs under each mapper
            # settle what the program really drives (msx_build.probe_mapper).
            try:
                reference_probe = msx_build.build_reference(work, emit)
                found, details = msx_build.probe_mapper(reference_probe, cart.data, [*bios_args, *standard_args], guess.mapper)
            except msx_build.MsxBuildError as error:
                raise ConversionError(f'MSX: {error}') from None
            probe = {'chosen': found, 'static_guess': guess.mapper, 'runs': details, 'frames': msx_build.PROBE_FRAMES}
            if found or guess.mapper:
                # The choice played longer (msx_build.confirm_mapper): the probe's frames are little more than the BIOS's start-up.
                kept, confirmed = msx_build.confirm_mapper(reference_probe, work / 'probe', cart.data, [*bios_args, *standard_args],
                                                           found or guess.mapper, details, guess.mapper)
                probe['confirmation'] = {'frames': msx_build.CONFIRM_FRAMES, 'runs': confirmed, 'kept': kept}
                if kept != (found or guess.mapper):
                    emit(f'{machine_name}: under {found or guess.mapper} the game does not run; under {kept} it does.')
                    found = probe['chosen'] = kept
            if found is not None and found != guess.mapper:
                emit(f'MSX: the probe runs say {found}, not {guess.mapper or "unknown"} (the static guess).')
                from dataclasses import replace
                guess = replace(guess, mapper=found, reason=f'{guess.reason}; probe runs: {found}')
                msx_knowledge.forget(work)                              # learned under the other mapper
            if guess.mapper is None:
                raise ConversionError(f'{Path(path).name}: its mapper could not be recognised ({guess.reason}; no probe run '
                                      'under a mapper was credible). The MSX profile reads plain, Konami, Konami SCC, ASCII 8, '
                                      'ASCII 16 and R-Type cartridges.' + refusal_hint(msx2))
        cartridge = msx_build.padded(cart.data, guess.mapper)
        level = resolve_scan_level(scan_level)
        frames, passes = int(frames or FRAMES), int(passes or 3)
        check_run_budget(passes, frames, 'MSX: a conversion runs 1 to 10 learning passes on routes of 1 to 10,000 frames.')
        machine_args = [*bios_args, *guess.arguments(), *standard_args]
        watch = [w for a in WATCH for w in ('--watch', f'{a:04X}')]
        # A game of several disks has its disk requests answered on every route, by the three programs alike (G9).
        disk_requests = msx_routes.auto_disk(len(disks.disks) if disks is not None else 1)
        folder = work / 'routes'
        folder.mkdir(parents=True, exist_ok=True)
        reference_exe = reference_probe or msx_build.build_reference(work, emit)

        def options(name: str, count: int, text: str) -> list[str]:
            """A route's options for every program (the check, the reference, the game): its length, its script."""
            script = folder / f'{name}.inputs'
            if not script.is_file() or script.read_text(encoding='ascii') != text:
                script.write_text(text, encoding='ascii', newline='\n')
            return ['--frames', str(count), *watch, '--script', str(script), *disk_requests]

        def reference_rows(name: str, count: int, text: str) -> tuple[dict, Path]:
            rows = folder / f'{name}-reference.csv'
            return msx_build.run(reference_exe, [*machine_args, *options(name, count, text), '--rows', str(rows)], cartridge), rows

        # The start (route_start, as the PC Engine): each variant played on the reference against the route without input.
        phase = time.perf_counter()
        with stages.phase('reference_runs'):
            play_frames = max(frames, msx_routes.PLAY_FRAMES)
            seed = msx_routes.route_seed(cart.sha256, 'play')
            variants = msx_routes.candidates(play_frames)
            emit(f'MSX: choosing how the play route starts ({len(variants)} variants on the reference).')
            try:
                played = replay_routes([('baseline', None), *((f'start-{msx_routes.variant_name(v)}', v) for v in variants)],
                                       lambda row: reference_rows(row[0], play_frames, '' if row[1] is None else
                                                                  msx_routes.script(msx_routes.events(play_frames, seed, row[1]))),
                                       workers=z80_chain_build.run_workers(len(variants) + 1))
            except msx_build.MsxBuildError as error:
                raise ConversionError(f'MSX: {error}') from None

            def pictures(rows: Path) -> dict:
                return {row.frame: row.picture for row in msx_build.frame_rows(rows)}
            baseline = pictures(played[0][1])
            results = {}
            for variant, (_result, rows) in zip(variants, played[1:]):
                mine = pictures(rows)
                results[variant] = {'liveness': report_fields(liveness_summary(msx_build.frame_rows(rows)), LIVENESS_FIELDS),
                                    'divergence': route_start.divergence(mine, baseline),
                                    'reach': route_start.reach(mine, baseline, msx_routes.walk_start(msx_routes.presses_of(variant)),
                                                               msx_routes.QUIET_WALK)}
            bank_high = 0
            for result, _rows in played:
                bank_high |= cartridge_bank_high(result)
            found = msx_rom.sram_bit(guess.mapper, cart.size, bank_high) if guess.sram is None else None
            if found is not None:
                # The game selected a bank past its image: the cartridge's battery SRAM. The start is chosen again with it.
                from dataclasses import replace
                guess = replace(guess, sram=found)
                machine_args = [*bios_args, *guess.arguments(), *standard_args]
                emit(f'MSX: battery SRAM found (bank bit {found}); choosing the start again with it.')
                try:
                    played = replay_routes([('baseline', None), *((f'start-{msx_routes.variant_name(v)}', v) for v in variants)],
                                           lambda row: reference_rows(row[0], play_frames, '' if row[1] is None else
                                                                      msx_routes.script(msx_routes.events(play_frames, seed, row[1]))),
                                           workers=z80_chain_build.run_workers(len(variants) + 1))
                except msx_build.MsxBuildError as error:
                    raise ConversionError(f'MSX: {error}') from None
                baseline = pictures(played[0][1])
                results = {}
                for variant, (_result, rows) in zip(variants, played[1:]):
                    mine = pictures(rows)
                    results[variant] = {'liveness': report_fields(liveness_summary(msx_build.frame_rows(rows)), LIVENESS_FIELDS),
                                        'divergence': route_start.divergence(mine, baseline),
                                        'reach': route_start.reach(mine, baseline,
                                                                   msx_routes.walk_start(msx_routes.presses_of(variant)),
                                                                   msx_routes.QUIET_WALK)}
            chosen = route_start.choose_start(results, play_frames, msx_routes.variant_order)
            start_record = {'presses': msx_routes.presses_of(chosen), 'confirm': chosen[1] if isinstance(chosen, tuple) else None,
                            'rule': 'alive until the last 120 frames, then most pictures the walk reached that no input showed, '
                                    'then most frames the input changed, then the fewest presses',
                            'variants': {msx_routes.variant_name(v): r for v, r in results.items()}}
            emit(f'MSX: the play route starts with {msx_routes.variant_name(chosen)} press(es) of fire'
                 f'{" and RETURN" if isinstance(chosen, tuple) else ""}.')
            routes = msx_routes.routes(cart.sha256, frames=frames, level=level, variant=chosen,
                                       disks=len(disks.disks) if disks is not None else 1)
        timings['start_choice'] = round(time.perf_counter() - phase, 3)

        emit(f'{machine_name}: {title}: {cart.size // 1024} KiB, {guess.mapper} mapper, '
             f'{"your own BIOS" if own else "C-BIOS " + msx_cbios.VERSION}; translating the cartridge and the BIOS, learning on '
             f'{len(routes)} route(s) ({", ".join(name for name, _, _ in routes)}).')
        # Paths from the shared base, an imported file and this player's own library: windows guarded by their bytes, translated from the
        # first pass. The routes below validate what they run; the record made at the end holds only what this player's conversions learned.
        media = cart.data if disks is None else disks.images          # a cartridge, or the disks in order
        use = msx_knowledge.receive(_system(model)['id'], cart.sha256, media, work)
        if use.get('new_to_this_build'):
            emit(f'{machine_name}: {use["new_to_this_build"]} RAM windows received from shared paths and from your library, '
                 'translated with byte guards from the first pass.')
        phase = time.perf_counter()
        try:
            check, pass_counts = msx_build.learn(work, cartridge, bios_image,
                                                 [[*machine_args, *options(*route)] for route in routes], emit,
                                                 passes=passes, workers=z80_chain_build.run_workers(len(routes)))
        except msx_build.MsxBuildError as error:
            raise ConversionError(f'MSX: {error}') from None
        timings['translation_and_learning'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        with stages.phase('reference_runs'):
            emit('MSX: comparing the native runs with the reference interpreter, field by field and frame by frame.')

            def compare(route):
                name = route[0]
                rows_native = folder / f'{name}-native.csv'
                native = msx_build.run(check, [*machine_args, *options(*route), '--rows', str(rows_native)], cartridge)
                reference, rows_reference = reference_rows(*route)
                differing = msx_build.differences(native, reference)
                if rows_native.read_bytes() != rows_reference.read_bytes():
                    differing['frame_rows'] = ('native', 'reference')
                return native, reference, rows_reference, differing
            try:
                compared = dict(zip((route[0] for route in routes),
                                    replay_routes(routes, compare, workers=z80_chain_build.run_workers(len(routes)))))
            except msx_build.MsxBuildError as error:
                raise ConversionError(f'MSX: {error}') from None
        timings['reference_comparison'] = round(time.perf_counter() - phase, 3)
        for name, (_native, _reference, _rows, differing) in compared.items():
            if differing:
                raise ConversionError(f'MSX: on the {name} route the native run differs from the reference '
                                      f'({", ".join(sorted(differing))}); nothing was built.')
        liveness = {name: liveness_summary(msx_build.frame_rows(rows)) for name, (_, _, rows, _) in compared.items()}
        if guess.mapper != 'plain' and disks is None:
            # A wrong mapper gives the same broken run to the native bodies and to the reference: their equality says nothing of it.
            check_game_runs({name: (reference, list(msx_build.frame_rows(rows))) for name, (_, reference, rows, _) in compared.items()},
                            f'{machine_name}: {title}', guess.mapper, cbios=own is None, msx2=msx2)
        for name, record in liveness.items():
            if name != 'attract':
                require_moving_picture(record, lambda name=name: ConversionError(
                    f'{machine_name}: {title}: the picture never changes on the {name} route; nothing was built.'
                    + refusal_hint(msx2)))
        phase = time.perf_counter()
        emit('MSX: building the game.')
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover,
                        'online_cover': online_cover, 'boxart_dir': boxart_dir}
        prepared = prepare_game(work, cart, cartridge, title, guess, standard, bios_image, emit, model=model, disks=disks,
                                mapper_kib=mapper_kib, presentation=presentation,
                                cbios=own is None or (music and not msx2_fmbios), music=music, kanji=kanji, soundcart=soundcart)
        try:
            executable = msx_build.build(work, ('game',), emit)['game']
        except Exception as error:  # noqa: BLE001 - the build's own log names the cause
            raise ConversionError(f'MSX: the game could not be built ({error}).') from None
        timings['game_build'] = round(time.perf_counter() - phase, 3)
        # The delivered file (G5): the compressed copy the player receives, replayed headless on every route and compared
        # with the fresh reference (report and every frame's row); delivery_evidence falls back to the build if UPX fails.
        phase = time.perf_counter()
        with stages.phase('packed_replays'):
            delivered = deliver_packed(executable, work / ('packed-' + executable.name), machine_name, emit)

            def replay(route):
                name = route[0]
                return msx_build.run_game(delivered.path, [*options(*route), '--rows', str(folder / f'{name}-packed.csv')],
                                          folder / f'{name}-packed.json')

            def same(route, result):
                name = route[0]
                return (not msx_build.differences(result, compared[name][1])
                        and same_trace(folder / f'{name}-packed.csv', compared[name][2]))

            try:
                replay_packed(delivered, routes, replay, same=same, workers=z80_chain_build.run_workers(len(routes)),
                              mismatch=lambda route: ConversionError(
                    f'MSX: the delivered (compressed) game differs from the reference on the {route[0]} route; nothing was published.'))
            except msx_build.MsxBuildError as error:
                raise ConversionError(f'MSX: {error}') from None
        timings['packed_replay'] = round(time.perf_counter() - phase, 3)
        # Quick states (G6) on the delivered file: saved near the play route's end, continued by a fresh process.
        phase = time.perf_counter()
        with stages.phase('state_checks'):
            emit('MSX: checking quick states in a fresh process.')
            play = next(route for route in routes if route[0] == 'play')
            try:
                states = check_states(delivered.path, work / 'states', 'play', play[1], options(*play)[2:],
                                      folder / 'play-packed.csv')
                sram = None
                if guess.sram is not None:
                    emit('MSX: checking the battery SRAM file in fresh processes.')
                    sram = check_sram(delivered.path, work / 'sram', play[1], options(*play)[2:],
                                      0x2000 if guess.mapper == 'ascii8' else 0x800, cart.sha256)
                disk_writes = None
                if disks is not None:
                    emit('MSX2+: checking what the game writes to its disks, in fresh processes.')
                    longest = max(routes, key=lambda route: route[1])
                    disk_writes = check_disks(delivered.path, work / 'disk-copies', longest[0], longest[1],
                                              options(*longest)[2:])
            except msx_build.MsxBuildError as error:
                raise ConversionError(f'MSX: {error}') from None
        timings['quick_states'] = round(time.perf_counter() - phase, 3)
    final_checks = []
    for name, count, text in routes:
        native = compared[name][0]
        executed = native['native_steps'] + native['fallback_steps']
        final_checks.append({
            'name': name, 'scenario': name, 'frames': native['frames'],
            'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest(),
            'script_events': len(text.splitlines()), 'native_steps': native['native_steps'],
            'halt_steps': native['halt_steps'], 'interpreted_steps': native['fallback_steps'],
            'interpreted_cycles': native['fallback_cycles'], 'guarded_steps': native['guarded_steps'],
            # The same counts under the names the common report reads (report_schema._main_scenario): Z80 instructions.
            'native_entries': native['native_steps'], 'interpreted_opcodes': native['fallback_steps'],
            'interpreter_cycles': native['fallback_cycles'],
            'interpreter_percent': round(100 * native['fallback_steps'] / max(1, executed), 6),
            'reference_match': True, 'compared_fields': list(msx_build.COMPARED),
            'frame_trace': native['frame_trace'], 'ram_hash': native['ram_fnv'], 'vram_hash': native['vram_fnv'],
            'image_hash': native['frame_fnv'], 'pcm_hash': native['audio_fnv'], 'pcm_samples': native['audio_samples'],
            'interrupts': native['interrupts'], 'frame_rows_equal': True, 'packed_rows_equal': True,
            'liveness': report_fields(liveness[name], LIVENESS_FIELDS)})
    native = compared['play'][0]
    native_coverage = all(row['interpreted_steps'] == 0 for row in final_checks)
    report = {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
        'system': _system(model), 'rom': {'sha256': cart.sha256, 'bytes': cart.size, 'file': Path(path).name},
        'converted': True,
        'compiler': {'engine': 'the banked Z80 chain (retrorecomp/z80_chain.py), machine "msx"',
                     'native_cpu': 'every instruction position of the cartridge and of the BIOS translated ahead of time; '
                                   'code run from RAM learned and translated with byte guards'},
        'msx_checks': {'machine': 'MSX1' if not msx2 else machine_name, 'mapper': guess.mapper, 'mapper_reason': guess.reason,
                       'mapper_candidates': list(guess.candidates), 'cartridge_base': f'{guess.base:04X}',
                       'mirrored': guess.mirrored, 'bios': bios_source, 'standard': standard,
                       'mapper_probe': probe,
                       'learning_passes_fallback_steps': pass_counts,
                       **z80_chain_build.learning_record(work),
                       **({'mapper_ram_kib': mapper_kib, 'rtc': 'RP5C01 started on Saturday 2000-01-01 12:00:00, machine time only',
                           'v9938_commands_started': (native.get('v9938') or {}).get('cmd_writes', 0),
                           'v9938_commands_by_kind': dict(zip(('stop', 'stop1', 'stop2', 'stop3', 'point', 'pset', 'srch', 'line', 'lmmv',
                                                               'lmmm', 'lmcm', 'lmmc', 'hmmv', 'hmmm', 'ymmm', 'hmmc'),
                                                              ((native.get('v9938') or {}).get('engine') or [0] * 24)[8:24])),
                           'v9938_command_timing': 'approximated: an average cost per byte or dot in three classes, no access slots',
                           'lines_per_frame': (native.get('v9938') or {}).get('lines_per_frame'),
                           'lines': (native.get('v9938') or {}).get('lines')} if msx2 else {})},
        'final_checks': final_checks, 'scan_level': level, 'route_start': start_record,
        'hardware_devices': hardware_devices(guess, msx2, plus, len(disks.disks) if disks is not None else 0, music=music,
                                             soundcart=soundcart),
        'route_warnings': route_warnings(final_checks),
        **({'disk_writes': disk_writes} if disks is not None else {}),
        'ordinary_saves': ({'supported': True, 'reason': None,
                            'scope': f'the battery SRAM of the cartridge ({"8 KiB" if guess.mapper == "ascii8" else "2 KiB"}), '
                                     'kept beside the game and loaded at start',
                            'path': 'datas/saves/<game>-<cartridge>.rrsram', 'validation': sram}
                           if guess.sram is not None else
                           {'supported': False, 'reason': 'no battery SRAM was seen on this cartridge', 'scope': None,
                            'path': None, 'validation': None}),
        'sound_routes': {name: bool(record['audible_frames']) for name, record in liveness.items()},
        'native_validation': {'passed': True, 'reference_kind': 'the same machine with every instruction on the reference '
                                                                'interpreter (corrected SuperZazu, MSX wait states)',
                              'cpu_agreement': True, 'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                              'hardware_fidelity_validated': False, 'full_game_validated': False,
                              'sound_heard': any(record['audible_frames'] for record in liveness.values()),
                              **delivered.validation_fields()},
        **delivered.report_fields(), 'delivered_file': delivered.kind,
        'native_coverage': native_coverage,
        'video_model': {'chip': f'{"V9958" if plus else "V9938"} (our own C, line by line; commands: all twelve, timing approximated'
                                f'{"; YJK, YAE and the horizontal scroll" if plus else ""})' if msx2 else
                                'TMS9918A (our own C, line by line)',
                        'standard': 'decided by your own MSX2 BIOS (R#9)' if msx2 and own is not None else standard,
                        'display_aspect': '4:3'},
        'audio_cpu': None,
        'audio_model': {'kind': 'AY-3-8910, key click and Konami SCC (our own C)'
                                + ('; MSX-MUSIC, the YM2413 on emu2413 v1.7.1' if music else '')
                                + '; mixing levels stated, not validated',
                        'rate': 44100, 'channels': 1},
        'counter_unit': 'cycles', 'physical_latency_measured': False, 'latency_ms': None,
        'hardware_accuracy_validated': False, 'full_game_validated': False,
        'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9',
                        'schema': 'RRMSX2P-STATE-1' if plus else 'RRMSX2-STATE-1' if msx2 else 'RRMSX-STATE-1',
                        'compatibility': 'the exact cartridge, BIOS, options and build',
                        'fresh_process_verified': True, 'validation': states},
        'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'],
        'executable': executable_name(title), 'build_executable': str(executable), 'toolchain': toolchain_description(),
        'build_directory': str(work),
        'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
        'qualification_scope': {'controls': 'joystick 1 and the keyboard as the default mapping drives them: directions on '
                                            'the joystick and the cursor keys, fire on trigger A and SPACE, RETURN, 1 and 2',
                                'universal_zero_fallback_claim': False}}
    # The shared path record: offsets in this cartridge of the windows this player's own conversions learned, once every check above passed.
    report['knowledge'] = msx_knowledge.conclude(_system(model)['id'], cart.sha256, media, bios_image, work, use, title)
    write_report(output / 'conversion-report.json', report)
    emit(f'MSX: {title} ready ({"no interpreter on the routes played" if native_coverage else "interpreter fallback reported"}).')
    return executable


def cartridge_bank_high(result: dict) -> int:
    """The bank values past the image's last bank that the cartridge in slot 1 was given, ORed (msx_print_state: the last
    number of the slot's entry in `blocks`); 0 when there is none."""
    for entry in result.get('blocks') or ():
        if len(entry) >= 17 and entry[0] == 1 and entry[1] == 0:
            return int(entry[-1])
    return 0


def own_fmbios(path) -> bytes:
    """The player's own MSX-MUSIC BIOS: 16 KiB, an MSX ROM header ("AB") and the "APRLOPLL" signature at 18h."""
    data = Path(path).read_bytes()
    if len(data) != 0x4000 or data[:2] != b'AB' or data[0x18:0x20] != b'APRLOPLL':
        raise ConversionError(f'{Path(path).name}: not an MSX-MUSIC BIOS (16 KiB with the "APRLOPLL" signature).')
    return data


def own_kanji(path) -> bytes:
    """The player's own kanji font: 128 KiB (JIS level 1) or 256 KiB (levels 1 and 2), not a blank image."""
    data = Path(path).read_bytes()
    if len(data) not in (0x20000, 0x40000) or len(set(data[:0x4000])) < 2:
        raise ConversionError(f'{Path(path).name}: not an MSX kanji font (128 or 256 KiB of glyphs).')
    return data


def own_diskrom(path) -> bytes:
    """The player's own disk ROM: 16 KiB, an MSX ROM header ("AB")."""
    data = Path(path).read_bytes()
    if len(data) != 0x4000 or data[:2] != b'AB':
        raise ConversionError(f'{Path(path).name}: not an MSX disk ROM (16 KiB starting with "AB").')
    return data


def _disk_game(disks):
    """A disk game as the rest of the conversion reads a cartridge: no cartridge in the slot (8 KB of FFh, an empty socket to
    the BIOS), the identity and size of the disks."""
    from .msx_rom import Cartridge, Guess
    return Cartridge(path=disks.path, data=b'\xFF' * 0x2000, sha256=disks.sha256,
                     guess=Guess('plain', base=0x4000, mirrored=False, reason='no cartridge: a disk game'))


# The end of that refusal under C-BIOS (interface string `msx_own_bios_hint`, translated at display time).
OWN_BIOS_HINT = 'C-BIOS starts cartridges only: your own MSX BIOS may start it. Choose it in Options, or use “Find firmware in a folder…”.'


# The end of a refusal on the MSX1 board, before anything else is advised: nothing in a cartridge names its machine, and an MSX2 one given as
# a plain .rom comes here (interface strings `msx_try_msx2_hint`, and `msx_try_msx2_cbios_hint` under C-BIOS, one sentence each because
# the window translates one per line).
TRY_MSX2_HINT = 'If it is an MSX2 game, choose MSX2 in the system menu and convert it again.'
TRY_MSX2_CBIOS_HINT = (TRY_MSX2_HINT + ' If it is an MSX1 game, your own MSX BIOS may start it instead of C-BIOS: choose it in Options, or use '
                       '“Find firmware in a folder…”.')


def refusal_hint(msx2: bool, cbios: bool = False) -> str:
    """What to try after a refusal (after a space, or nothing): the MSX2 first for a cartridge converted as an MSX1 game, then the player's
    own BIOS where C-BIOS may be the cause (`cbios`)."""
    if msx2:
        return f' {OWN_BIOS_HINT}' if cbios else ''
    return f' {TRY_MSX2_CBIOS_HINT if cbios else TRY_MSX2_HINT}'


# The end of the refusal of a disk game without the player's own firmware (interface string `msx_own_disk_hint`).
OWN_DISK_HINT = 'C-BIOS cannot start a disk: “Find firmware in a folder…” in Options looks for the files of a Panasonic MSX2+.'


def check_game_runs(runs: dict, what: str, mapper: str, cbios: bool = False, msx2: bool = True) -> None:
    """Refuse a mapper cartridge whose routes show no working game: {route: (reference report, frame rows)}, the rows being the native
    run's too (compared). Either a route read empty memory far more than a program does, or no route got past the BIOS's start-up
    (msx_build.started). `msx2`: the MSX2 or MSX2+ board; on the MSX1's the refusal names the MSX2 first (refusal_hint)."""
    from . import msx_build
    for name, (report, _rows) in runs.items():
        if report['unmapped_reads'] > msx_build.LOST_UNMAPPED:
            raise ConversionError(f'{what}: on the {name} route the program runs into empty memory ({report["unmapped_reads"]} reads) '
                                  f'under the {mapper} mapper: it would not play. Nothing was built.'
                                  + refusal_hint(msx2))
    if not any(msx_build.started(rows) for _report, rows in runs.values()):
        raise ConversionError(f'{what}: no route gets past the BIOS\'s start-up (silent, on a picture of the start-up) under the {mapper} '
                              'mapper: it would not play. Nothing was built.'
                              + refusal_hint(msx2, cbios))


def hardware_devices(guess, msx2: bool, plus: bool = False, disks: int = 0, *, music: bool | None = None,
                     soundcart: str | None = None) -> list:
    """The `hardware_devices` of the common report (gate G2): the cartridge mapper, the video chip and the sound units. None of them
    is a CPU with a program, so none has an interpreter counter; each is a C model of the runtime whose fidelity is not validated.
    A disk game (`disks` images) has no cartridge: its slot device is the disk interface, the player's disk ROM with the
    TC8566AF controller's registers, named in the mapper's place (the report's kinds have no disk controller of their own)."""
    scc = guess.mapper == 'konami-scc'
    common = {'translated_from_rom': False, 'hardware_fidelity_validated': False}
    if disks:
        mapper = {'id': 'disk-interface', 'kind': 'cartridge_mapper', 'mode': 'c_model',
                  'details': {'slot': '2, page 1 (4000h-7FFFh): the disk ROM, registers at 7FF8h-7FFBh',
                              'controller': 'TC8566AF (uPD765 command set), one drive, double-sided 720 KiB or single-sided 360 KiB',
                              'disks': disks, 'disk_change': 'Page Up / Page Down, and the long routes',
                              'writes': 'kept in a copy of each written disk beside the game; the embedded disks never change',
                              'timing': 'no rotation or seek delays: a command ends when the program reads its result',
                              'interpreter': 'none: the controller is C code in the runtime; the disk ROM is Z80 code of the '
                                             'program, translated like the rest',
                              **common}}
        return [mapper, *hardware_devices(guess, msx2, plus, music=music)[1:], *sound_cartridge_devices(soundcart)]
    mapper = {'id': guess.mapper, 'kind': 'cartridge_mapper', 'mode': 'c_model',
              'details': {'cartridge_base': f'{guess.base:04X}', 'mirrored': guess.mirrored, 'reason': guess.reason,
                          'sram_modelled': getattr(guess, 'sram', None) is not None,
                          'sram_bit': getattr(guess, 'sram', None),
                          'interpreter': 'none: the mapper is C code in the runtime, driven by the writes the program makes',
                          **common}}
    video = {'id': 'v9958' if plus else 'v9938' if msx2 else 'tms9918a', 'kind': 'video_unit', 'mode': 'c_model',
             'details': {'display': 'line by line', 'interpreter': 'none: the video chip is C code in the runtime, not a CPU '
                                                                   'with a program',
                         **({'commands': 'all twelve, timing approximated (no access slots)'} if msx2 else {}), **common}}
    psg = {'id': 'ay-3-8910', 'kind': 'audio_unit', 'mode': 'c_model',
           'details': {'with': 'the key click', 'mixing_levels': 'stated, not validated',
                       'interpreter': 'none: the sound chip is C code in the runtime', **common}}
    units = [mapper, video, psg]
    if plus if music is None else music:
        slot = '3-1' if msx2 else '2'
        what = ('MSX-MUSIC, built into the MSX2+ (I/O ports 7Ch-7Dh, its BIOS in slot 3-1)' if plus else
                f'MSX-MUSIC, for a cartridge that looks for it (I/O ports 7Ch-7Dh, its BIOS in slot {slot})')
        units.append({'id': 'ym2413', 'kind': 'audio_unit', 'mode': 'c_model',
                      'details': {'what': what,
                                  'core': 'emu2413 v1.7.1 (MIT), one sample every 72 cycles (49,716 Hz)',
                                  'mixing_levels': 'the FM against the PSG set to openMSX 22.0\'s balance on an authored cartridge (one voice, one '
                                                    'tone); not validated on games',
                                  'interpreter': 'none: the sound chip is C code in the runtime', **common}})
    if scc:
        units.append({'id': 'scc', 'kind': 'audio_unit', 'mode': 'c_model',
                      'details': {'in': 'the cartridge', 'mixing_levels': 'stated, not validated',
                                  'interpreter': 'none: the sound chip is C code in the runtime', **common}})
    return units


# The runners' name for each layout of the Sound Cartridge (--soundcart): the RAM at bank values 0-7 (low) or 8-15 (high).
SOUND_CARTRIDGE_ARGUMENT = {'snatcher': 'low', 'sd-snatcher': 'high'}
SOUND_CARTRIDGE_DEFINE = {'snatcher': 1, 'sd-snatcher': 2}      # RR_MSX_SOUNDCART in msx_game.h (0: none)


def sound_cartridge_devices(layout: str | None) -> list:
    """The Sound Cartridge's entry of the report's `hardware_devices` (empty without one): a C model of the runtime, no CPU."""
    if layout is None:
        return []
    return [{'id': 'scc-plus-cartridge', 'kind': 'audio_unit', 'mode': 'c_model',
             'details': {'what': "Konami's Sound Cartridge (SCC-I, the 052539 and 64 KB of RAM), a cartridge in slot 1",
                         'layout': 'the RAM at bank values 8-15 (SD Snatcher)' if layout == 'sd-snatcher'
                         else 'the RAM at bank values 0-7 (Snatcher)',
                         'modes': 'SCC mode and SCC+ mode (five own waves), bank-select and RAM modes of the mode register at BFFEh',
                         'mixing_levels': 'stated, not validated',
                         'interpreter': 'none: the cartridge is C code in the runtime; code run from its RAM would be counted as '
                                        'interpreter fallback',
                         'translated_from_rom': False, 'hardware_fidelity_validated': False}}]


def route_warnings(final_checks: list) -> list:
    """The routes whose picture stopped changing early, in words (the Master System's rule, shared by import)."""
    from .conversion_gates import route_warnings as words
    return words(final_checks)


STATE_LAYOUT = 'msx-state-8'     # raised whenever msx_state.c or msx_state_file.inc writes another body (2: R#18 per line; 3: SRAM; 4: port F4h; 5: the disk interface; 6: MSX-MUSIC; 7: emu2413 1.6.4's chip image; 8: the Sound Cartridge)
STATE_SETTLE = 600               # frames a fresh process continues after it loaded a quick state


SRAM_MAGIC = b'RRMSXSR1'
SRAM_FRAMES = 60            # frames of a run that only checks what a file gave the game at the start


def check_sram(game: Path, folder: Path, frames: int, route_rest: list[str], sram_bytes: int, rom_sha256: str) -> dict:
    """The cartridge's battery SRAM beside the game, in fresh processes of the delivered file (as the PC Engine's Backup RAM). No
    file: the blank memory, and a file only if the game wrote. A valid file reaches the game. Damaged files are set aside whole
    and never block it. What the play route leaves in the SRAM is there in the next process. `route_rest`: the play route's
    options without its frame count."""
    from . import msx_build
    from .conversion_gates import cart_save_file, damaged_cart_saves, fnv64, require

    def failure(text: str):
        return lambda: ConversionError(f'MSX SRAM: {text}')

    def hex64(data: bytes) -> str:
        return f'{fnv64(data):016x}'

    def run(label: str, count: int, rest: list[str], path: Path) -> dict:
        return msx_build.run_game(game, ['--frames', str(count), *rest, '--sram', str(path)], folder / f'{label}.json')
    import shutil
    shutil.rmtree(folder, ignore_errors=True)       # the build folder is reused: no file of an earlier conversion may be read
    folder.mkdir(parents=True, exist_ok=True)
    blank = bytes(sram_bytes)
    none = folder / 'none.rrsram'
    start = run('sram-none', SRAM_FRAMES, [], none)
    require(start['sram_start_hash'] == hex64(blank) and not start['sram_notice'],
            failure('without a file the game did not find the blank memory.'))
    require(none.exists() == (start['sram_hash'] != start['sram_start_hash']),
            failure('a file was written though the game wrote nothing, or the reverse.'))
    seeded = blank[:-1] + b'\x5a'
    valid = folder / 'valid.rrsram'
    good = cart_save_file(SRAM_MAGIC, seeded, rom_sha256)
    valid.write_bytes(good)
    loaded = run('sram-valid', SRAM_FRAMES, [], valid)
    require(loaded['sram_start_hash'] == hex64(seeded) and not loaded['sram_notice'], failure('a valid file did not reach the game.'))
    damaged = damaged_cart_saves(good)
    for label, data in damaged.items():
        path = folder / f'damaged-{label}.rrsram'
        path.write_bytes(data)
        result = run(f'sram-{label}', SRAM_FRAMES, [], path)
        aside = path.with_name(path.name + '.unusable-1')
        require(result['sram_notice'] == 1 and result['sram_start_hash'] == hex64(blank),
                failure(f'a damaged file ({label}) was used.'))
        require(aside.is_file() and aside.read_bytes() == data, failure(f'a damaged file ({label}) was not kept as it was.'))
    route = folder / 'route.rrsram'
    played = run('sram-route', frames, route_rest, route)
    changed = played['sram_hash'] != played['sram_start_hash']
    require(route.exists() == changed, failure('the file does not follow what the game wrote on the play route.'))
    if changed:
        survived = run('sram-survived', SRAM_FRAMES, [], route)
        require(survived['sram_start_hash'] == played['sram_hash'],
                failure('what the game wrote did not survive into a fresh process.'))
    return {'play_route_wrote_memory': changed, 'written_memory_survives_a_fresh_process': changed or None,
            'no_file_starts_blank': True, 'valid_file_loaded': True, 'damaged_files_set_aside': sorted(damaged),
            'sram_bytes': sram_bytes}


def check_disks(game: Path, folder: Path, name: str, frames: int, route_rest: list[str]) -> dict:
    """What an MSX2+ disk game writes, kept in the copies beside it (here --disk-copies), in fresh processes of the delivered
    file: the route `name` played with no copy leaves a copy exactly when the game wrote, and a new process starts from that
    copy; a copy of the wrong size is not read (the embedded disk is used) and is set aside whole. The embedded disks never
    change. `route_rest`: the route's options without its frame count."""
    import shutil
    from . import msx_build
    from .conversion_gates import require

    def failure(text: str):
        return lambda: ConversionError(f'MSX2+ disks: {text}')

    def run(label: str, count: int, rest: list[str], copies: Path) -> dict:
        return msx_build.run_game(game, ['--frames', str(count), *rest, '--disk-copies', str(copies)],
                                  folder / f'{label}.json')
    shutil.rmtree(folder, ignore_errors=True)      # the build folder is reused: no copy of an earlier conversion may be read
    copies = folder / 'copies'
    copies.mkdir(parents=True)
    played = run('route', frames, route_rest, copies)
    wrote = played['disk_hashes'] != played['disk_start_hashes']
    written = sorted(path.name for path in copies.glob('disk-*.dsk'))
    require(bool(written) == wrote, failure('the copies do not follow what the game wrote on the route.'))
    if wrote:
        again = run('again', 60, [], copies)
        require(again['disk_start_hashes'] == played['disk_hashes'],
                failure('what the game wrote did not come back in a fresh process.'))
    damaged = folder / 'damaged'
    damaged.mkdir()
    (damaged / 'disk-1.dsk').write_bytes(b'not a disk')
    blank = run('damaged', 60, [], damaged)
    aside = damaged / 'disk-1.dsk.unusable-1'
    require(blank['disk_start_hashes'][0] == played['disk_start_hashes'][0] and aside.is_file() and aside.read_bytes() == b'not a disk',
            failure('a copy of the wrong size was read, or not set aside whole.'))
    return {'route': name, 'game_wrote': wrote, 'copies_written': written, 'written_data_survives_a_fresh_process': wrote or None,
            'wrong_size_copy_ignored_and_kept': True, 'embedded_disks_unchanged': True}


def check_states(game: Path, folder: Path, name: str, frames: int, route_rest: list[str], expected: Path) -> dict:
    """F8 at a frame of the route, F9 in a fresh process (conversion_gates.check_quick_states, as the PC Engine): the loaded
    process continues the uninterrupted trace `expected` for STATE_SETTLE frames; damaged states are refused and left as they
    were; a missing state is refused and creates nothing. `route_rest`: the route's options without its frame count."""
    from . import msx_build
    from .conversion_gates import check_quick_states
    folder.mkdir(parents=True, exist_ok=True)
    at = max(60, frames - STATE_SETTLE - 60)
    state = folder / 'quick.rrstate'
    state.unlink(missing_ok=True)

    def continued():
        msx_build.run_game(game, ['--frames', str(at + 1), *route_rest, '--rows', str(folder / 'save.csv'),
                                  '--save-state', str(state), '--save-at', str(at)], folder / 'save.json')
        msx_build.run_game(game, ['--frames', str(at + STATE_SETTLE), *route_rest, '--rows', str(folder / 'load.csv'),
                                  '--load-state', str(state)], folder / 'load.json')
        return (expected.read_text(encoding='ascii').splitlines()[1:],
                (folder / 'load.csv').read_text(encoding='ascii').splitlines()[1:])

    def refused(path: Path) -> bool:
        return msx_build.game_exit_code(game, ['--frames', '1', '--load-state', str(path)]) == 4
    return check_quick_states(folder, state, machine='MSX', route=name, at=at, settle=STATE_SETTLE, continued=continued,
                              refused=refused, damaged=damaged_states, error=ConversionError)


def state_binding(bios: bytes, guess, standard: str, model: str, mapper_kib: int, soundcart: str | None = None,
                  disks: int = 0) -> bytes:
    """The quick state's build binding (RR_MSX_STATE_ABI, 32 bytes): a state of another layout, BIOS, mapper, cartridge base,
    mirror, standard, model or RAM size is refused as incompatible. A game of several disks adds its own marker: its states name
    the disk in drive A, those of before (without it) are refused; a cartridge or one disk keeps its states."""
    text = '\n'.join([STATE_LAYOUT, hashlib.sha256(bios).hexdigest(), guess.mapper, f'{guess.base:04X}',
                      str(getattr(guess, 'sram', None)),
                      str(int(guess.mirrored)), standard, model, str(mapper_kib), *([soundcart] if soundcart else []),
                      *(['drive-disk'] if disks > 1 else [])])
    return hashlib.sha256(text.encode('ascii')).digest()


def prepare_game(work: Path, cart, cartridge: bytes, title: str, guess, standard: str, bios: bytes, emit=print, *,
                 model: str = 'msx1', mapper_kib: int = 0, presentation: dict | None = None, cbios: bool = True,
                 disks=None, kanji: bytes | None = None, music: bool = False, soundcart: str | None = None) -> dict:
    """The game's resources beside the project: the cartridge as the checked runs saw it (103, padded to whole banks), the BIOS
    (104), the notices (203), the identity (205), the Windows metadata and icon, and msx_game.h. `presentation` (the
    player's cover options: rom_path, cover, use_cover, online_cover, boxart_dir) gives the icon its cover, found as on the
    other machines (artwork.prepare_icon: an explicit file, the BoxArt folder, then the online catalogues of the profile)."""
    from .core import ASSETS, executable_name
    from .metadata import write_game_metadata
    from .resources import embed_resources
    _write_bytes = lambda path, data: path.write_bytes(data) if not path.is_file() or path.read_bytes() != data else None
    _write_bytes(work / 'cartridge.rom', cartridge)
    _write_bytes(work / 'slot0.rom', bios)
    from .notices import notice_text
    # The notices of the components compiled into this game (the profile's list); C-BIOS's only when the game boots it or carries
    # its music ROM; emu2413's on an MSX or MSX2 game that has MSX-MUSIC (the MSX2+ lists it for every game).
    optional = (*(('licenses/cbios.md',) if cbios else ()), *(('licenses/emu2413.md',) if music and model != 'msx2plus' else ()))
    _write_bytes(work / 'notices.txt', notice_text(_system(model)['id'], optional=optional).encode('utf-8'))
    _write_bytes(work / 'runtime_feedback_config.h',
                 f'#define RR_FEEDBACK_SYSTEM "{_system(model)['id']}"\n#define RR_FEEDBACK_IDENTITY "{cart.sha256}"\n'.encode('ascii'))
    _write_bytes(work / 'export-identity.bin', b'[Retro-Recomp]\0' + cart.sha256.encode('ascii') + b'\0')
    system_id = _system(model)['id']
    artwork = {'embedded': False, 'source': 'disabled'}
    if presentation is not None:
        from .artwork import prepare_icon
        from .core import ROOT
        from .paths import boxart_cache_directory
        artwork = prepare_icon(work, presentation['rom_path'], title, presentation.get('boxart_dir') or ROOT / 'BoxArt',
                               explicit=presentation.get('cover'), online=presentation.get('online_cover', True),
                               enabled=presentation.get('use_cover', True), cache_directory=boxart_cache_directory(system_id),
                               system_id=system_id, emit=emit)
    (work / 'artwork.json').write_text(json.dumps(artwork, indent=2), encoding='utf-8')
    metadata = write_game_metadata(work, title, executable_name(title), light_phaser=False, icon=bool(artwork['embedded']),
                                   standard=standard, system_id=system_id)
    (work / 'content.rc').write_text('#pragma code_page(65001)\n103 RCDATA "cartridge.rom"\n104 RCDATA "slot0.rom"\n'
                                     + ('106 RCDATA "disks.bin"\n' if disks is not None else '')
                                     + ('107 RCDATA "kanji.rom"\n' if kanji is not None else '') +
                                     '203 RCDATA "notices.txt"\n205 RCDATA "export-identity.bin"\n#include "game_resources.rc"\n',
                                     encoding='utf-8', newline='\n')
    resources = {103: work / 'cartridge.rom', 104: work / 'slot0.rom', 203: work / 'notices.txt',
                 205: work / 'export-identity.bin'}
    if disks is not None:                         # the disks, in order: the player keeps its own copies of what the game writes
        _write_bytes(work / 'disks.bin', b''.join(disks.images))
        resources[106] = work / 'disks.bin'
    if kanji is not None:                         # the player's own kanji font
        resources[107] = work / 'kanji.rom'
    embed_resources(work, resources)
    mappers = {'plain': 'MSX_MAPPER_PLAIN', 'konami': 'MSX_MAPPER_KONAMI', 'konami-scc': 'MSX_MAPPER_KONAMI_SCC',
               'ascii8': 'MSX_MAPPER_ASCII8', 'ascii16': 'MSX_MAPPER_ASCII16', 'rtype': 'MSX_MAPPER_RTYPE'}
    (work / 'msx_game.h').write_text('#pragma once\n'
        f'#define RR_MSX_TITLE {_c_string(title)}\n#define RR_MSX_IDENTITY "{cart.sha256}"\n'
        f'#define RR_MSX_MAPPER {mappers[guess.mapper]}\n'
        f'#define RR_MSX_CART_BASE 0x{guess.base:04X}\n#define RR_MSX_MIRRORED {int(guess.mirrored)}\n'
        f'#define RR_MSX_PAL {int(standard == "pal")}\n#define RR_MSX_MODEL {3 if model == "msx2plus" else 2 if model == "msx2" else 1}\n'
        f'#define RR_MSX_MAPPER_SEGMENTS {mapper_kib // 16}\n'
        f'#define RR_MSX_SRAM_BIT {0 if guess.sram is None else 1 << guess.sram}\n'
        f'#define RR_MSX_DISKS {0 if disks is None else len(disks.images)}\n'
        f'#define RR_MSX_KANJI {int(kanji is not None)}\n'
        f'#undef RR_MSX_SOUNDCART\n#define RR_MSX_SOUNDCART {SOUND_CARTRIDGE_DEFINE.get(soundcart, 0)}\n'
        f'#define RR_MSX_DISK_SIZES {{{", ".join(str(len(i)) for i in (disks.images if disks is not None else ()))}}}\n'
        f'#define RR_MSX_STATE_ABI {{{", ".join(f"0x{b:02X}" for b in state_binding(bios, guess, standard, model, mapper_kib, soundcart, 0 if disks is None else len(disks.images)))}}}\n',
        encoding='utf-8', newline='\n')
    # cart_save.c's names: the SRAM file is datas/saves/<game>-<cartridge>.rrsram, checked against the exact cartridge.
    stem = Path(executable_name(title)).stem if os.name == 'nt' else executable_name(title)
    (work / 'retro16_state_config.h').write_text(f'#pragma once\n#define RR16_STATE_ROM "{cart.sha256}"\n'
                                                 f'#define RR16_STATE_NAME {_c_string(stem)}\n', encoding='utf-8', newline='\n')
    return {'artwork': artwork, 'windows_metadata': metadata}
