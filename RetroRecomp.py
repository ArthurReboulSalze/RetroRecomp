from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
from retrorecomp.platforms import restore_system_library_path
restore_system_library_path()
if sys.argv[1:] == ['_netplay-worker']:
    # The multiplayer worker (retrorecomp/netplay/worker.py): a process of its own, started by the converter, that owns
    # one game's pipes and its lockstep driver. Handled before the converter's heavy imports: no window, no Tk.
    from retrorecomp.netplay.worker import main as _netplay_worker
    sys.exit(_netplay_worker())
if sys.argv[1:] == ['_bridge']:
    # The services of the Rust interface (gui/): JSON lines on stdin and stdout (retrorecomp/ui_bridge.py). No window, no Tk.
    from retrorecomp.ui_bridge import serve as _bridge
    sys.exit(_bridge())
if sys.argv[1:] in ([], ['gui']) and __name__ == '__main__':
    # The window (retrorecomp/window.py), started before the converter's heavy imports: it draws at once from what it reads
    # itself, and its bridge (`_bridge` above) loads the converter beside it. The portable tools go on PATH first (Windows
    # only: updater.use_installed_tools does nothing elsewhere, and importing it costs a start more than the rest).
    if os.name == 'nt':
        from retrorecomp.updater import use_installed_tools
        use_installed_tools()
    from retrorecomp.window import launch
    sys.exit(launch())
if sys.argv[1:2] == ['_anvil-git'] and __name__ == '__main__':
    # Retro-Anvil's git (retrorecomp/anvil_git.py): the pinned upstream sources as archives, for a system without git. The
    # kit's `git` script hands every git command of a conversion here; nothing else of the converter is loaded.
    from retrorecomp.anvil_git import main as _anvil_git
    sys.exit(_anvil_git(sys.argv[2:]))
if sys.argv[1:2] == ['_netplay-room']:
    # The command line of the two-PC test (retrorecomp/netplay/room_cli.py): hosts or joins a room with no window.
    from retrorecomp.data_places import at_start as _tidy
    from retrorecomp.netplay.room_cli import main as _netplay_room
    _tidy()
    sys.exit(_netplay_room(sys.argv[2:]))
from retrorecomp.core import ConversionError, convert, dependencies, read_rom
from retrorecomp.library import GameMemory, list_games, library_root
from retrorecomp.paths import ROOT, save_game_language, games_root, load_preferences, console_options
from retrorecomp.i18n import log_text
from retrorecomp import conversion_counts, one_version
from retrorecomp.batch import MEASURED, identify_all, convert_batch, system_output
from retrorecomp.build_cleanup import hold_work_folders
from retrorecomp.systems import MASTER_SYSTEM, UnsupportedConsoleError, available_profiles, get_profile, profile_for_path
from retrorecomp.systems.registry import discover_games
PROFILES = available_profiles()

# What `--help` says of the options the machines declare (OptionKey in systems/<machine>.py). The command line
# builds one flag per option from the profiles; these texts keep the words of the existing flags, and a
# machine added later gets a generic line until it has its own here.
_PATH_HELP = {
    'ng_bios': 'Neo Geo: your own BIOS ZIP, or "neofree" for NeoFree BIOS, which comes with Retro-Recomp; otherwise what Options says.',
    'qsound_rom': 'Capcom CPS-1.5 and CPS-2 (QSound sets): your own DSP ROM, dl-1425.bin or the qsound.zip that holds it; otherwise use the path saved in Options.',
    'amiga_kickstart': 'Commodore Amiga: your own Kickstart, one image or a folder of images (needed only by the installs that ask for one); otherwise use the path saved in Options.',
    'a1200_kickstart': 'Commodore Amiga 1200: your own Kickstart, one image or a folder of images (needed only by the installs that ask for one); otherwise use the path saved in Options.',
    'atarist_tos': 'Atari ST: your own TOS 1.00 to 1.04, one image or a folder of images (otherwise EmuTOS 1.4); otherwise use the path saved in Options.',
    'atarist_timer_d': 'Atari ST: timer D, auto (the Hatari patch of it, dropped for a game that shows signs of using the timer as the TOS left it), patched or exact.',
    'gba_bios': 'Game Boy Advance: your own BIOS (gba_bios.bin, 16 KiB, read in place), or "emibios" for the free one, which comes with Retro-Recomp; otherwise what Options says.',
    'x68_ipl': 'X68000: your own IPL ROM.',
    'x68_cgrom': 'X68000: your own font ROM (CGROM).',
    'x68_ram': 'X68000 RAM in MiB.',
    'psx_bios': 'PlayStation: your own BIOS, a file or a folder (the image of the disc\'s region is chosen and embedded in the '
                'game); without it the free OpenBIOS is used.',
    'megacd_bios': 'Mega-CD: your own BIOS of the disc\'s zone (US, European or Japanese), a 128 KiB file or a folder that holds '
                   'them; checked by its hash, never shipped.',
    'pcecd_system_card': 'PC Engine CD: your own System Card (a 256 KiB file or a folder; checked by its hash, never shipped).',
    'cdi_player_rom': 'Philips CD-i: your own player ROM, a 512 KiB file, a ZIP such as cdimono1.zip or a folder; '
                      'checked by its hash, never shipped.',
    'cdi_cartridge_rom': "Philips CD-i: your own Digital Video cartridge ROM (vmpega.rom or cdi490a.zip), for games with MPEG video (in "
                         'development); never shipped.',
    'cd32_roms': 'Amiga CD32: your own Kickstart 3.1 (40.60) and extended ROM (40.60), in one folder or one file; checked by their hash, never shipped.',
    'cdtv_roms': 'Commodore CDTV: your own Kickstart 1.3 and extended ROM 1.0, in one folder or one file; checked by their hash, never shipped.',
    'saturn_bios': 'Sega Saturn: your own BIOS (a 512 KiB file), MPR-17933 for North American discs, 1.00 or 1.01 for Japanese ones, or a folder that holds them; '
                   'checked by its hash, never shipped.',
    'msx_bios': 'MSX: your own MSX1 BIOS (a 32 KiB main ROM); without it C-BIOS 0.29a is used.',
    'msx2_bios': 'MSX2: your own MSX2 BIOS main ROM (with --msx2-subrom); without both C-BIOS 0.29a is used.',
    'msx2_subrom': 'MSX2: your own MSX2 sub-ROM (16 KiB, with --msx2-bios).',
    'msx2_ram': 'MSX2 memory mapper RAM in KiB.',
    'msx2plus_bios': 'MSX2+: your own MSX2+ BIOS main ROM (with --msx2plus-subrom); without both C-BIOS 0.29a is used.',
    'msx2plus_subrom': 'MSX2+: your own MSX2+ sub-ROM (16 KiB, with --msx2plus-bios).',
    'msx2plus_ram': 'MSX2+ memory mapper RAM in KiB.',
    'msx2plus_diskrom': 'MSX2+: your own disk ROM (16 KiB, the Panasonic TC8566AF interface), needed for disk games with --msx2plus-bios and --msx2plus-subrom; never shipped.',
    'msx2plus_fmbios': 'MSX, MSX2, MSX2+: your own MSX-MUSIC BIOS (16 KiB with the APRLOPLL signature); without it C-BIOS\'s music ROM is used; never shipped.',
    'msx2plus_soundcart': "MSX2+: Konami's Sound Cartridge (SCC+, 64 KB of RAM) in slot 1 of a disk game: auto (only the games a reviewed list knows need it: SD Snatcher), none, snatcher or sd-snatcher (always, with that layout of the RAM).",
    'msx2plus_kanji':'MSX2+: your own kanji font ROM (128 KiB JIS level 1, or 256 KiB with level 2) for Japanese games that draw kanji; C-BIOS has none; never shipped.',
    'zxs_rom48': 'ZX Spectrum: your own 48K ROM (16 KiB, accepted when it is the original image); without it the Amstrad ROM is fetched from its pinned source.',
    'coleco_bios': 'ColecoVision: your own BIOS (8 KiB, the image of the common sets), required to convert a cartridge; never shipped.',
    'zxs_rom128': 'ZX Spectrum: your own 128K ROM (one 32 KiB image, or the editor ROM with the BASIC ROM beside it); without it the Amstrad ROMs are fetched from their pinned source.',
    'cpc_system': 'Amstrad CPC: your own system ROM (32 KiB, the OS and BASIC of a CPC 6128 or 664); never shipped.',
    'cpc_amsdos': 'Amstrad CPC: your own AMSDOS ROM (16 KiB); never shipped.',
    'c64_kernal': 'Commodore 64: your own KERNAL ROM (8 KiB, or the 16 KiB C64C ROM that holds BASIC and KERNAL); checked by its hash, never shipped.',
    'c64_basic': 'Commodore 64: your own BASIC ROM (8 KiB, or the 16 KiB C64C ROM that holds BASIC and KERNAL); checked by its hash, never shipped.',
    'c64_chars': 'Commodore 64: your own character ROM (4 KiB); checked by its hash, never shipped.',
    'c64_drive': 'Commodore 64: your own 1541 drive ROM (16 KiB, or its two 8 KiB halves in one folder); checked by its hash, never shipped.',
}
_FLAG_HELP = {
    'convert': {
        'gb_deep_validation': 'Extra Game Boy CPU checks during play (default: on; use --no-gb-deep-validation for a '
                              'faster check). Native discovery is unchanged.',
        'md_advanced_scan': 'Mega Drive / Super Nintendo: add a 24,000-frame attract test, reproducible pseudo-random play '
                            'routes and, on Mega Drive, the authored replays, with reference checks on each learning pass (default: off).',
        'nes_advanced_scan': 'Add NES menu/dialogue/varied-input replays with complete reference CPU/image/audio checks (default: off).',
        'psx_static_discovery': 'PlayStation: also native code for disc code that no route ran (bigger game, longer conversion; default: off).',
    },
    'batch': {
        'gb_deep_validation': 'Extra Game Boy CPU checks during play (default: on; use --no-gb-deep-validation for a '
                              'faster check). Ignored for other consoles.',
        'md_advanced_scan': 'Extra Mega Drive / Super Nintendo coverage scan (default: off); ignored for other consoles.',
        'nes_advanced_scan': 'Extra NES menu/dialogue/varied-input coverage and reference checks (default: off); ignored for other consoles.',
        'psx_static_discovery': 'PlayStation static discovery (default: off); ignored for other consoles.',
    },
}


def _option_flag(key) -> str:
    return '--' + key.name.replace('_', '-')


def core_systems() -> tuple:
    """The machines that offer a choice of cores on this installation."""
    from retrorecomp.machine_cores import CORES, offered
    shown = {profile.id for profile in available_profiles()}
    return tuple(system for system in CORES if system in shown and len(offered(system)) > 1)


def core_words(system: str) -> str:
    """A machine's cores as --help lists them: « automatic », then each id with its name and what the window says of it."""
    from retrorecomp.i18n import STRINGS
    from retrorecomp.machine_cores import AUTOMATIC, default, label, offered, short_name
    return ', '.join([f'{AUTOMATIC} (recommended: {short_name(default(system))} for a new game, a game already there keeps its core)',
                      *(f"{core.id} ({label(system, core.id, lambda key: STRINGS[key][0]).replace(' · ', ', ')})" for core in offered(system))])


def core_list() -> str:
    """Every machine's cores, the machines that share a list named together."""
    groups = {}
    for system in core_systems():
        groups.setdefault(core_words(system), []).append(get_profile(system).name)
    return '; '.join(f"{', '.join(machines)}: {words}" for words, machines in groups.items())


def add_core_options(command) -> None:
    """--core, and --backend, its former name for the machines whose cores are modes of their build."""
    from retrorecomp.machine_cores import CORES, cores
    command.add_argument('--core', metavar='NAME',
        help='The core to convert with, for a machine that has more than one, by its id or its name; or automatic, whatever Options say. ' + core_list() +
             '. Default: the core chosen in Options. Refused (exit 2) when none of the games has a machine with that core.')
    modes = tuple(dict.fromkeys(core.backend for system in CORES for core in cores(system) if core.backend))
    machines = ', '.join(get_profile(system).name for system in CORES if any(core.backend for core in cores(system)))
    command.add_argument('--backend', choices=modes, default=None,
        help=f'Former name of --core for {machines} ({" or ".join(modes)}); default: the core chosen in Options, '
             'else what the former Options checkbox said.')


def add_machine_options(command, *, developer: bool | None = None) -> None:
    """The firmware paths and choices every machine declares, as `--<id>-<firmware>` flags.

    ``developer`` keeps the options of the machines every installation carries (False) or of the developer-only
    ones (True); None adds all of them, in registration order."""
    from retrorecomp.machine_cores import named_choice, option_names
    for profile, key in console_options('path', 'choice'):
        if developer is not None and profile.developer_only != developer:
            continue
        if key.name in option_names():      # a machine's own core flag: an id or a name, as --core takes them
            command.add_argument(_option_flag(key), choices=key.choices, default=None,
                type=lambda text, system=profile.id: named_choice(system, text) or text,
                help=f'{profile.name}: the core to convert with, {core_words(profile.id)}; default: the one chosen in '
                     'Options. Ignored for other consoles.')
            continue
        from retrorecomp.i18n import STRINGS
        words = STRINGS[key.label][0] if key.label in STRINGS else key.label or key.name     # an interface key: its English words
        help_text = _PATH_HELP.get(key.name, f'{profile.name}: {words}.')
        if key.kind == 'path':
            command.add_argument(_option_flag(key), type=Path, help=help_text)
        else:
            command.add_argument(_option_flag(key), type=type(key.choices[0]), choices=key.choices, default=None,
                                 help=help_text)


def machine_switches() -> list:
    """The on/off options of the machines, by name (`--gb-deep-validation` / `--no-gb-deep-validation`)."""
    return sorted(console_options('flag'), key=lambda pair: pair[1].name)


def add_machine_switches(command, name: str) -> None:
    for profile, key in machine_switches():
        generic = f'{profile.name}: {key.name.replace("_", " ")} (default: {"on" if key.default else "off"}).'
        command.add_argument(_option_flag(key), action=argparse.BooleanOptionalAction, default=bool(key.default),
                             help=_FLAG_HELP[name].get(key.name, generic))


def switch_keywords(args) -> dict:
    """The machines' on/off options as `convert_batch` keywords."""
    return {key.name: getattr(args, key.name) for _, key in machine_switches()}


def machine_keywords(args) -> dict:
    """The firmware paths and choices as `convert_batch` keywords: the flag, else the value saved in Options."""
    from retrorecomp.machine_cores import by_backend, option_names, usable
    saved = usable(load_preferences())      # a saved core that is gone: none chosen (tell_unavailable_cores says it)
    values = {}
    for profile, key in console_options('path', 'choice'):
        given = getattr(args, key.name)
        if key.kind == 'path':
            values[key.name] = given.expanduser().resolve() if given else saved.get(key.name)
        elif key.name in option_names() and not given and by_backend(profile.id, getattr(args, 'backend', None) or ''):
            values[key.name] = by_backend(profile.id, args.backend).id      # an explicit --backend names the core, not the saved one
        else:
            values[key.name] = given or saved.get(key.name, key.default)
    # a firmware path that says nothing: the converter's own BIOS folder is looked at, as the window does (bios_tree.py)
    from retrorecomp.bios_tree import fill_options
    from retrorecomp.bios_choice import apply       # and the setting that chooses between it and a free BIOS we ship
    given = {key.name for _, key in console_options('path') if getattr(args, key.name)}
    return apply(fill_options(values, free=saved.get('bios_free')), saved, given)


def former_backend(args) -> str:
    """The `backend` setting of a conversion: --backend, else the one the window passes (machine_cores.former_backend)."""
    from retrorecomp import machine_cores
    return args.backend or machine_cores.former_backend(load_preferences())


def with_default_cores(keywords: dict, args) -> dict:
    """The machines' options of a command, once --core has said its word: each machine's default core where nothing names one (« automatic »)."""
    from retrorecomp.machine_cores import apply_default
    return {name: value for name, value in apply_default({**keywords, 'backend': former_backend(args)}).items() if name != 'backend'}


def tell_unavailable_cores(args, items) -> None:
    """One stderr line per core used instead of a saved one that is gone, for the machines of the games to convert whose core
    no option of this command names."""
    from retrorecomp.machine_cores import fallbacks, named_choice, option_name
    if args.backend:
        return
    systems = {item.system for item in items if item.system and not item.error}
    systems = {system for system in systems
               if not getattr(args, option_name(system), None) and not (args.core and named_choice(system, args.core))}
    from retrorecomp.i18n import tr
    for core, machines in fallbacks(load_preferences(), systems).items():
        print('Retro-Recomp: ' + tr('core_unavailable', 'en', machines=machines, core=core), file=sys.stderr)


def asked_cores(args, items, parser) -> dict:
    """What --core adds to the `convert_batch` keywords, checked against the machines of the games to convert: an explicit
    --core or --backend that none of them can follow is a usage error (exit 2), and so are two that disagree. A machine's own
    --<id>-core wins over --core."""
    from retrorecomp.machine_cores import AUTOMATIC, CORES, by_backend, cores, named, named_choice, option_name, refused_name
    systems = sorted({item.system for item in items if item.system and not item.error})
    names = lambda found: ', '.join(get_profile(system).name for system in found)
    for system in systems:                              # as --core automatic: two answers to one question
        if getattr(args, option_name(system), None) == AUTOMATIC and by_backend(system, args.backend or ''):
            parser.error(f"--{option_name(system).replace('_', '-')} {AUTOMATIC} and --backend {args.backend} ask for two different cores.")
    if not args.core:
        if args.backend and systems and not any(core.backend for system in systems for core in cores(system)):
            parser.error(f'--backend {args.backend} does not apply to {names(systems)}. ' + core_list() + '.')
        return {}
    several = core_systems()                            # one core offered here: nothing to choose, « automatic » included
    says = lambda system: named_choice(system, args.core) if system in several else None
    taking = [system for system in systems if says(system)]
    if (systems and not taking) or not any(map(says, several)):
        # a core this system does not have says why (Core.unavailable), of the games' machines, or of any when none is known
        why = next(filter(None, (refused_name(system, args.core) for system in systems or CORES)), '')
        parser.error(f'--core {args.core}: ' + (why or (f'{names(systems)} has no such core. ' if systems else 'no such core. ')
                                                + core_list() + '.'))
    values = {option_name(system): says(system) for system in several if says(system) and not getattr(args, option_name(system), None)}
    if args.backend and any(says(system) == AUTOMATIC or named(system, args.core).backend not in ('', args.backend) for system in taking):
        parser.error(f'--core {args.core} and --backend {args.backend} ask for two different cores.')
    others = [system for system in systems if system not in taking]
    if others:
        print(f'Retro-Recomp: --core {args.core} is left aside for {names(others)}.', file=sys.stderr)
    return values


def path_argument(text: str) -> Path:
    """A path given on the command line. An empty one is refused: `Path('')` is the current folder, so a quoting mistake
    (a name split into words, a trailing empty word) would otherwise scan that whole folder (6 Dec 2026)."""
    if not text.strip():
        raise argparse.ArgumentTypeError('an empty path: check the quoting of the file names')
    return Path(text)


def game_languages(folders) -> dict:
    """The language the games of each console folder already use (its datas/Retro-Recomp.ini), for the folders
    that have one. A conversion writes the language it runs in into that file; a command given no --language puts
    these back afterwards, so it never replaces the language the player chose in the window or in a game's menu."""
    import configparser
    from retrorecomp.languages import LANGUAGES
    from retrorecomp.paths import data_directory
    found = {}
    for folder in folders:
        config = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            config.read(data_directory(folder) / 'Retro-Recomp.ini', encoding='utf-8')
        except (OSError, UnicodeError, configparser.Error):
            continue
        language = config.get('Interface', 'language', fallback='').strip()
        if language in LANGUAGES:
            found[folder] = language
    return found


def tidy_data_folder() -> None:
    """The loose files of the converter's data folder go to their places, before a command reads or writes one (data_places.py). Said on
    stderr: several commands print an answer of their own on stdout."""
    from retrorecomp import data_places
    for line in data_places.at_start().done():
        print(line, file=sys.stderr)


def main() -> int:
    if len(sys.argv)==3 and sys.argv[1] in ('_compilation-stamps','_compilation-inputs'):
        # Package qualification only: no ROM access, GUI or compiler launch.
        from retrorecomp.compatibility import released_keys
        from retrorecomp.compilation_inputs import engine_stamp,input_fingerprints
        from retrorecomp.library import atomic_json
        describe=input_fingerprints if sys.argv[1]=='_compilation-inputs' else engine_stamp
        from retrorecomp.systems import system_ids
        # One key per machine, or per stamp unit ('machine/unit') of a machine that has units (retrorecomp/stamp_units.py),
        # but none for a core that is developer only: no released game is made with it.
        atomic_json(Path(sys.argv[2]),{key:describe(*key.split('/',1)) for s in system_ids() for key in released_keys(s)})
        return 0
    if sys.argv[1:] == ['_install-launcher'] and sys.platform == 'linux':
        from retrorecomp.linux_desktop import publish_converter_launcher
        publish_converter_launcher()
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == '_snes-generate':
        import runpy
        engine = Path(sys.argv[2]).resolve()
        bridge = engine / 'snesrecomp_cli.py'
        sys.path.insert(0, str(engine))
        sys.argv = [str(bridge), *sys.argv[3:]]
        # This upstream bridge resolves sources through _MEIPASS when frozen.
        # Our pinned sources live in .deps, outside the converter bundle.
        bundle = getattr(sys, '_MEIPASS', None)
        if bundle is not None:
            del sys._MEIPASS
        old_stdout, old_stderr = sys.stdout, sys.stderr
        child_log = None
        if old_stdout is None or old_stderr is None:
            directory = ROOT / '.build'
            directory.mkdir(parents=True, exist_ok=True)
            child_log = (directory / 'snes-generator-child.log').open('w', encoding='utf-8')
            if old_stdout is None:
                sys.stdout = child_log
            if old_stderr is None:
                sys.stderr = child_log
        try:
            runpy.run_path(str(bridge), run_name='__main__')
        except Exception as error:
            import traceback
            traceback.print_exc(file=sys.stderr)
            return 1
        finally:
            if bundle is not None:
                sys._MEIPASS = bundle
            sys.stdout, sys.stderr = old_stdout, old_stderr
            if child_log is not None:
                child_log.close()
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == '_nes-prepare-project':
        # A frozen converter is not a Python command-line interpreter. Run the
        # pinned bridge in this dedicated child so parallel games do not share
        # argparse/sys.argv state, and no installed Python is required.
        import runpy

        bridge = Path(sys.argv[2]) / 'tools/cyc/prepare_project.py'
        sys.argv = [str(bridge), *sys.argv[3:]]
        try:
            runpy.run_path(str(bridge), run_name='__main__')
        except Exception as exc:
            if sys.stderr is not None:
                print(str(exc), file=sys.stderr)
            return 1
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == '_saturn-build':
        # The Saturn engine's own build script, in a process of its own for each game (retrorecomp/saturn_script.py).
        from retrorecomp.saturn_script import main as saturn_build
        return saturn_build(sys.argv[2:])
    if len(sys.argv) >= 3 and sys.argv[1] == '_psxr-overlays':
        # PSXRecomp's own translation of the code a game loads from its disc, in a process of its own for each game (retrorecomp/psxr_script.py).
        from retrorecomp.psxr_script import main as psxr_overlays
        return psxr_overlays(sys.argv[2:])
    if len(sys.argv) == 3 and sys.argv[1] == '_recipe-convert':
        # The conversion of a multiplayer recipe (retrorecomp/netplay_recipe.py), started by `apply_recipe` with
        # recipe mode in its environment.
        from retrorecomp.netplay_recipe import run_job
        return run_job(Path(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '_verify-update':
        from retrorecomp import version_text     # with its label: a beta is never taken for the release, nor the reverse

        return 0 if version_text() == sys.argv[2] else 1
    if len(sys.argv) == 4 and sys.argv[1] == '_apply-update':
        from retrorecomp.updater import apply_update

        return apply_update(Path(sys.argv[2]), sys.argv[3])
    if len(sys.argv) == 5 and sys.argv[1] == '_finish-update':
        from retrorecomp.updater import finish_update
        from retrorecomp.window import launch

        try:
            error = finish_update(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
        except Exception as exc:
            error = str(exc)
        return launch(update_error=error)
    if len(sys.argv) == 3 and sys.argv[1] == '_restart' and sys.argv[2].isdigit():
        # Options › « Save and restart Retro-Recomp » (updater.start_restart): the window opens once the previous one closed.
        from retrorecomp.updater import wait_for_restart
        from retrorecomp.window import launch

        wait_for_restart(int(sys.argv[2]))
        return launch()
    if len(sys.argv) == 4 and sys.argv[1] == '_install-pending':
        from retrorecomp.publishing import install_pending
        return install_pending(Path(sys.argv[2]), sys.argv[3])
    from retrorecomp import cli_support as cli
    cli.attach_console()     # a packaged Windows program has no console of its own: say how its output reaches the terminal
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Retro-Recomp: multi-console ROM → local native executable.")
    parser.add_argument("--json", action="store_true",
                        help="Print the answer as one JSON object {\"schema\": 2, ...} on stdout; progress goes to stderr.")
    parser.add_argument("--low-priority", action="store_true",
                        help="Run behind the player's own work (below-normal priority; the compilers and games started inherit it).")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--low-priority", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")
    build = sub.add_parser("convert", parents=[common], help="Convert a ROM into a standalone executable.")
    build.add_argument("rom", type=path_argument)
    build.add_argument("--language", choices=("en", "fr", "it", "es", "de", "zh", "ja", "ru"),
        help="Converter and game language (default: the language saved in the window, else English; "
             "the games keep the language they already use).")
    build.add_argument("--title")
    build.add_argument("--output", type=Path)
    build.add_argument("--patch", type=path_argument, metavar="FILE", action="append",
        help="Apply your own patch (a ROM hack or a translation: IPS, UPS, BPS, PPF or xdelta) to a copy of the ROM and "
             "convert that copy as a game of its own, « Title [hack] ». The ROM itself is never changed; the copy is kept "
             "in datas/patched. Repeat it for a game on several disks (an .m3u): each patch goes on the disk it is for.")
    build.add_argument("--patch-on-file", action="store_true",
        help="Put a patch that checks nothing (IPS) on the file as it is, copier header included, for an old patch made on a "
             "headered dump (default: on the image without the header, the form patch authors use today).")
    build.add_argument("--patch-name", metavar="NAME", help="The hack's name in the title (default: from the patch file's name).")
    build.add_argument("--patch-system", metavar="ID", choices=[p.id for p in PROFILES],
        help="The patch makes the game another machine's with the same processor (a Game Gear game made a Master System one, "
             "GG2SMS): convert the patched copy as that machine's game.")
    build.add_argument("--system", choices=('auto',*(p.id for p in PROFILES)), default="auto",
        help="Automatic console detection or an explicit choice for ambiguous .bin/.rom dumps.")
    build.add_argument("--profile", type=Path)
    add_machine_options(build, developer=False)
    build.add_argument("--video-standard", choices=("auto", *MASTER_SYSTEM.video_modes, "dmg", "mvs"), default="auto",
        help="Console timing; Game Gear uses NTSC, Game Boy uses DMG.")
    build.add_argument("--passes", type=int, default=3,
        help="Build/test/learn pass limit (1–10, default 3).")
    build.add_argument("--frames", type=int, default=1200)
    add_machine_switches(build, 'convert')
    build.add_argument('--scan-level', choices=('quick', 'standard', 'extended', 'thorough'),
        help='Discovery scan level for every console (default: the per-console level saved in Options, '
             'else standard; --md-advanced-scan means thorough and --nes-advanced-scan extended).')
    add_core_options(build)
    covers = build.add_mutually_exclusive_group()
    covers.add_argument("--cover", type=Path, help="Choose an icon image; takes priority over BoxArt.")
    covers.add_argument("--no-cover", action="store_true", help="Build without box art icons.")
    build.add_argument("--boxart-dir", type=Path, help="Box art folder (default: BoxArt beside Retro-Recomp.exe).")
    build.add_argument("--no-online-cover", action="store_true", help="Use local box art only, without network access.")
    build.add_argument("--no-icon-tags", action="store_true", help="Keep box art icons without automatic peripheral badges.")
    build.add_argument("--no-folder-icons", action="store_true", help="Do not put Retro-Recomp's icons on the games folders this time.")
    build.add_argument('--compress', action=argparse.BooleanOptionalAction, default=None,
        help="Compress the published games with UPX (default: the 'Compress games' option saved in Options, on unless turned off). "
             "--no-compress publishes them unpacked: 3 to 4 times larger, the same program; it exists because Windows Defender "
             "sometimes mistakes a freshly built compressed game for a threat (a false positive).")
    build.add_argument("--keep-build", action="store_true", help="Keep each game's build folder under .build after publication (developer checks read it); also RETRO_RECOMP_KEEP_BUILD=1.")
    add_machine_options(build, developer=True)
    batch = sub.add_parser("batch", parents=[common], help="Convert several ROMs to a shared games folder.")
    batch.add_argument("roms", type=path_argument, nargs="*")
    batch.add_argument("--language", choices=("en", "fr", "it", "es", "de", "zh", "ja", "ru"),
        help="Converter and game language (default: the language saved in the window, else English; "
             "the games keep the language they already use).")
    batch.add_argument("--rom-dir", type=path_argument, action="append", default=[],
        help="Add a mixed ROM folder recursively; repeat this option for more folders.")
    batch.add_argument("--system", choices=('auto',*(p.id for p in PROFILES)), default="auto")
    add_machine_options(batch)
    batch.add_argument("--output", type=Path, default=games_root(),
        help="Games root (default: Games beside the converter). Console folders are added automatically.")
    add_core_options(batch)
    batch.add_argument("--passes", type=int, default=3)
    batch.add_argument("--frames", type=int, default=3600)
    batch.add_argument("--jobs", type=int, default=0,
                       help="games converted at once: 0 (the default) is automatic, from the processor and the memory")
    batch.add_argument("--no-overwrite", action="store_true",
        help="Skip an already generated game instead of regenerating it.")
    batch.add_argument('--force', action='store_true', help='Regenerate even if an export is up to date (still respects --no-overwrite).')
    add_machine_switches(batch, 'batch')
    batch.add_argument('--scan-level', choices=('quick', 'standard', 'extended', 'thorough'),
        help='Discovery scan level for every console in the batch (default: the per-console levels saved in Options).')
    batch.add_argument("--video-standard", choices=("auto", *MASTER_SYSTEM.video_modes, "dmg", "mvs"), default="auto",
        help="Override console timing for this batch; auto resolves each ROM separately.")
    batch.add_argument("--boxart-dir", type=Path)
    batch.add_argument("--no-cover", action="store_true")
    batch.add_argument("--no-online-cover", action="store_true")
    batch.add_argument('--shared-base', action=argparse.BooleanOptionalAction, default=None,
        help="Bring the shared base up to date before the batch (default: the option saved in Options). Its qualified "
             "paths apply either way, so a known game takes the quick check instead of a discovery.")
    batch.add_argument("--no-icon-tags", action="store_true", help="Keep box art icons without automatic peripheral badges.")
    batch.add_argument("--no-folder-icons", action="store_true", help="Do not put Retro-Recomp's icons on the games folders this time.")
    batch.add_argument('--compress', action=argparse.BooleanOptionalAction, default=None,
        help="Compress the published games with UPX (default: the 'Compress games' option saved in Options, on unless turned off). "
             "--no-compress publishes them unpacked: 3 to 4 times larger, the same program; it exists because Windows Defender "
             "sometimes mistakes a freshly built compressed game for a threat (a false positive).")
    batch.add_argument("--keep-build", action="store_true", help="Keep each game's build folder under .build after publication (developer checks read it); also RETRO_RECOMP_KEEP_BUILD=1.")
    recipe = sub.add_parser("recipe", parents=[common], help="Multiplayer: make the recipe of a compiled game, or convert your own dump as a recipe says.")
    recipe_sub = recipe.add_subparsers(dest="recipe_command", required=True)
    recipe_make = recipe_sub.add_parser("make", parents=[common], help="Write the ROM-free recipe of one compiled game of this PC.")
    recipe_make.add_argument("report", type=Path, help="The game's conversion-report.json.")
    recipe_make.add_argument("--rom", type=Path, help="The game's dump (default: the one the report names).")
    recipe_make.add_argument("--output", type=Path, required=True, help="The recipe file to write.")
    recipe_apply = recipe_sub.add_parser("apply", parents=[common], help="Convert your own dump exactly as the recipe's host did, into a folder of its own.")
    recipe_apply.add_argument("recipe", type=Path)
    recipe_apply.add_argument("rom", type=path_argument, help="Your own copy of the dump the recipe names.")
    recipe_apply.add_argument("--output", type=Path, required=True, help="A folder of its own (never your games folder).")
    recipe_apply.add_argument("--language", choices=("en", "fr", "it", "es", "de"), default="en")
    recipe_apply.add_argument('--compress', action=argparse.BooleanOptionalAction, default=None)
    inspect = sub.add_parser("inspect", parents=[common], help="Identify a ROM without modifying it.")
    inspect.add_argument("rom", type=path_argument)
    sub.add_parser("setup", parents=[common], help="Prepare dependencies and compiler.")
    sub.add_parser("gui", parents=[common], help="Open the graphical interface.")
    memory = sub.add_parser("memory", parents=[common], help="Show game memory or import verified observations.")
    memory.add_argument("rom", type=path_argument, nargs="?")
    memory.add_argument("--import-manifest", type=Path)
    memory.add_argument("--core", metavar="NAME", help="For a machine with more than one core: the core whose library is shown "
        "and imported into (default for an import: the core of the export the manifest comes from, else the one chosen in Options).")
    from retrorecomp import cli_commands
    games = sub.add_parser("games", parents=[common], help="List the compiled games of this PC (the Compiled Games list).")
    games.add_argument("--system", action="append", metavar="ID", help="Only this machine (its id, as `inspect` prints it); repeatable.")
    games.add_argument("--status", action="append", choices=sorted(cli_commands.STATUSES), help="Only this status; repeatable.")
    games.add_argument("--scan", action="store_true", help="Scan the games folders first, as the window's Scan games does.")
    play = sub.add_parser("play", parents=[common], help="Start a compiled game as the games list does; returns its exit code.")
    play.add_argument("game", help="The game's executable, or its title (whole, or a part when only one game has it).")
    play.add_argument("--system", dest="system_one", metavar="ID", help="Narrow a title to one machine.")
    play.add_argument("--profile", action=argparse.BooleanOptionalAction, default=None,
                      help="Force the game's custom settings on (--profile) or off (--no-profile); by default as the list's tick.")
    play.add_argument("--headless", action="store_true", help="No window and no sound: SDL's offscreen video and dummy audio.")
    play.add_argument("--timeout", type=float, metavar="SECONDS", help="Stop the game after this long (exit code 124).")
    bundle = sub.add_parser("bundle", parents=[common], help="Make a bundle: several compiled games of one machine in one executable (docs/BUNDLES.md).")
    bundle.add_argument("name", help="The bundle's name (its file name, beside the games).")
    bundle.add_argument("games", nargs="+", help="Two games or more: executables, or titles of the collection.")
    bundle.add_argument("--system", dest="system_one", metavar="ID", help="Narrow a title to one machine.")
    covers = sub.add_parser("covers", parents=[common], help="Search the missing box art online, or `covers apply` the saved covers to the executables.")
    covers.add_argument("games", nargs="*", help="Games to treat (titles or executables); none: the whole list. Start with `apply` to apply covers.")
    covers.add_argument("--system", action="append", metavar="ID", help="Only this machine; repeatable.")
    covers.add_argument("--all", action="store_true", help="Search every game again, not only those without a saved cover.")
    covers.add_argument("--limit", type=int, metavar="N", help="Search at most N games.")
    covers.add_argument("--dry-run", action="store_true", help="List what would be searched or changed; write nothing.")
    icons = sub.add_parser("folder-icons", parents=[common], help="Show Retro-Recomp's icons on the games folders in the file manager: on, off, or the state.")
    icons.add_argument("state", nargs="?", choices=("on", "off"), help="Save the option and apply it now; without it, say the option.")
    icons.add_argument("--output", type=Path, help="The games folder (default: the one of the options).")
    icons.add_argument("--no-online-cover", action="store_true", help="Draw only the pictures already on this PC.")
    sync = sub.add_parser("sync", parents=[common], help="Sync with the shared base (the Knowledge menu's), then send when signed in.")
    sync.add_argument("--no-send", action="store_true", help="Update the base only.")
    profile = sub.add_parser("profile", parents=[common], help="A game's custom settings: enable, disable, reset or show.")
    profile.add_argument("game")
    profile.add_argument("action", choices=("enable", "disable", "reset", "show"))
    profile.add_argument("--system", dest="system_one", metavar="ID", help="Narrow a title to one machine.")
    doctor = sub.add_parser("doctor", parents=[common], help="Write a diagnostic bundle to attach to a bug report (personal data redacted).")
    doctor.add_argument("--output", type=Path, help="A .zip file, or a folder; default datas/doctor/<date>.zip.")
    doctor.add_argument("--logs", type=int, default=5, metavar="N", help="The newest N logs of each kind (default 5).")
    args = parser.parse_args()
    if args.low_priority:
        cli.lower_priority()
    if args.command not in (None, 'gui', 'doctor'):     # the window's services do it and say it in their log; the doctor changes nothing
        tidy_data_folder()
    from retrorecomp import cli_commands, cli_doctor

    def emit_json(text):
        """What the commands that print their answer as JSON print: the text as it was, or under --json the versioned envelope."""
        if args.json:
            cli.emit(args, args.command, json.loads(text))
        else:
            print(text)
    log_to = cli.log_line(args)
    cli.keep_stdout(args)
    try:
        if args.command in ("convert", "batch", "setup", "recipe", "doctor"):
            # The converter's own build tools first on PATH (Retro-Anvil: Windows and Linux), as the window's bridge does.
            from retrorecomp.updater import use_installed_tools
            use_installed_tools()
        if args.command == "setup":
            # Linux: Retro-Anvil installed when it is missing, its steps said as in the window (cli_commands.ensure_build_tools);
            # convert, batch and recipe apply do it once their games are read, only when one will be compiled.
            cli_commands.ensure_build_tools(args, explicit=True)
        if args.command in (None, "gui"):
            from retrorecomp.updater import use_installed_tools
            from retrorecomp.window import launch
            use_installed_tools()
            return launch()
        elif args.command in ("games", "play", "bundle", "covers", "sync", "profile", "doctor", "folder-icons"):
            return {"games": cli_commands.cmd_games, "play": cli_commands.cmd_play, "bundle": cli_commands.cmd_bundle,
                    "covers": cli_commands.cmd_covers,
                    "sync": cli_commands.cmd_sync, "profile": cli_commands.cmd_profile,
                    "folder-icons": cli_commands.cmd_folder_icons,
                    "doctor": cli_doctor.cmd_doctor}[args.command](args)
        elif args.command == "recipe":
            from retrorecomp import netplay_recipe
            if args.recipe_command == "make":
                made = netplay_recipe.make_recipe(args.report, args.rom)
                netplay_recipe.write_recipe(made, args.output)
                emit_json(json.dumps({name: made[name] for name in ('system', 'rom_sha256', 'name', 'title', 'options', 'identity')}
                                 | {'recipe': str(args.output)}, indent=2, ensure_ascii=False))
            else:
                if os.name != 'nt':
                    # The recipe and the dump checked first (a wrong dump is refused before any download); the recipe names its
                    # machine, and every machine compiles.
                    netplay_recipe.check_recipe(netplay_recipe.read_recipe(args.recipe), Path(args.rom))
                    cli_commands.ensure_build_tools(args)
                answer = netplay_recipe.apply_recipe(args.recipe, args.rom, args.output, language=args.language,
                                                     compress=args.compress, emit=lambda line: print(line, file=sys.stderr))
                emit_json(json.dumps(answer, indent=2, ensure_ascii=False))
                return 0 if answer['same'] else cli.CONVERSION_FAILED
        elif args.command == "inspect":
            system = profile_for_path(args.rom)
            try:
                rom = system.read_rom(args.rom)
            except UnsupportedConsoleError as refused:
                # A file of several games (docs/ARCHITECTURE.md, « Variants »): each game, as the batch reads it.
                from retrorecomp.batch import read_source, source_variants
                games = source_variants(system, Path(args.rom).resolve()) if getattr(refused, 'refusal', None) else []
                if not games:
                    raise
                emit_json(json.dumps({"system": system.id, "games": [
                    {**read_source(system, Path(args.rom).resolve(), key).metadata(), "title": title} for key, title in games]},
                    indent=2, ensure_ascii=False))
                return 0
            emit_json(json.dumps({**rom.metadata(), "system": system.id,
                "video_default": system.default_video_mode(args.rom),
                "video_default_source": "cartridge_header" if system.id in ('md', 'snes') else
                    "filename_only" if system.id == 'sms' else "console_fixed"},
                indent=2, ensure_ascii=False))
        elif args.command == "setup":
            dependencies()
            if os.name == 'nt':
                from retrorecomp.gameboy import _dependencies
                _dependencies(print)
                from retrorecomp.nes import _dependencies as nes_dependencies
                nes_dependencies(print)
            if args.json:
                emit_json(json.dumps({'dependencies_ready': True}))
        elif args.command == "memory":
            if args.core and not args.rom:
                parser.error("--core goes with a ROM.")
            if args.rom:
                system = profile_for_path(args.rom)
                if args.core:
                    from retrorecomp.machine_cores import named
                    if not named(system.id, args.core):
                        parser.error(f'--core {args.core}: {system.name} has no such core. ' + core_list() + '.')
                if system.id=='ng':
                    if args.import_manifest:
                        raise ConversionError('Neo Geo uses BIOS-scoped numeric memory, not Sega observation manifests.')
                    from retrorecomp.neogeo_knowledge import list_memory as ng_memory
                    rom=system.read_rom(args.rom)
                    emit_json(json.dumps({'console':'ng','rom_sha256':rom.sha256,
                        'memories':[r for r in ng_memory() if r.get('source_sha256')==rom.sha256],
                        'runtime_learning':False},indent=2))
                    return 0
                if system.id in ('md', 'snes'):
                    if args.import_manifest:
                        raise ConversionError('16-bit proofs do not import Z80 observation manifests.')
                    from retrorecomp.console16 import conversion_rom
                    from retrorecomp.engine_checkouts import REPOSITORIES
                    rom = conversion_rom(args.rom, system.id)
                    from retrorecomp import megadrive, supernintendo
                    entries = megadrive.read_entries(rom) if system.id == 'md' else set()
                    ram = (megadrive.read_ram_variants(rom) if system.id == 'md' else
                           supernintendo.read_ram_variants(rom))
                    record = (megadrive.memory_file(rom) if system.id == 'md' else
                              supernintendo.memory_file(rom))
                    if system.id == 'snes':
                        from retrorecomp import snes_spc
                        masks = snes_spc.read_masks(rom)
                        sound_record = snes_spc.memory_file(rom)
                        sound = {'cpu': 'SPC700', 'guarded_opcode_variants': sum(value.bit_count() for value in masks),
                                 'library_bytes': sound_record.stat().st_size if sound_record.is_file() else 0}
                    else:
                        from retrorecomp import megadrive_z80
                        sound_record = megadrive_z80.memory_file(rom)
                        sound = {'cpu': 'Z80', 'guarded_opcode_variants': len(megadrive_z80.read_variants(rom)),
                                 'library_bytes': sound_record.stat().st_size if sound_record.is_file() else 0}
                    emit_json(json.dumps({'system': system.id, 'sha256': rom.sha256,
                        'engine_revision': REPOSITORIES[system.id][1],
                        'analysis': 'instruction AOT and exact-ROM converter observations',
                        'rom_entries': len(entries), 'ram_variants': len(ram),
                        'library_bytes': record.stat().st_size if record.is_file() else 0,
                        'sound_cpu': sound,
                        'runtime_learning': False}, indent=2))
                    return 0
                if system.id == 'gb':
                    if args.import_manifest:
                        raise ConversionError("Game Boy uses verified entry traces, not Sega observation manifests.")
                    from retrorecomp.gameboy import memory_summary
                    emit_json(json.dumps(memory_summary(system.read_rom(args.rom)), indent=2, ensure_ascii=False))
                    return 0
                if system.id == 'x68':
                    if args.import_manifest:
                        raise ConversionError('X68000 observations require exact media/firmware identity and fresh validation.')
                    from retrorecomp.compiled_games import read_json
                    rom=system.read_rom(args.rom)
                    profiles=[read_json(p) for p in library_root('x68').glob('*/compilation.json')]
                    emit_json(json.dumps({'system':'x68','sha256':rom.sha256,
                        'profiles':[p for p in profiles if p.get('rom_sha256')==rom.sha256]},indent=2))
                    return 0
                if system.id in ('amiga', 'a1200'):
                    if args.import_manifest:
                        raise ConversionError('The Amiga keeps its own records of verified paths, not Sega observation manifests.')
                    # Each game of the archive (one, or one per slave of an archive of several: docs/ARCHITECTURE.md, « Variants »)
                    # and whether this library holds its record of verified paths (amiga_knowledge.library_record).
                    from retrorecomp.amiga_knowledge import library_record
                    rows = identify_all(Path(args.rom), system.id)
                    if all(row.error for row in rows):
                        raise ConversionError(rows[0].error)
                    emit_json(json.dumps({'system': system.id, 'games': [
                        {'title': row.title, 'sha256': row.sha256, 'variant': row.variant,
                         'paths_record': library_record(row.sha256, system.id) is not None,
                         **({'cores': each} if (each := cli_commands.core_entries(system.id, row.sha256)) else {})} for row in rows if not row.error],
                        'runtime_learning': False}, indent=2, ensure_ascii=False))
                    return 0
                if system.id == 'nes':
                    if args.import_manifest:
                        raise ConversionError("NES uses ROM-specific cycle traces, not Sega observation manifests.")
                    from retrorecomp.nes import memory_summary
                    emit_json(json.dumps(memory_summary(system.read_rom(args.rom)), indent=2, ensure_ascii=False))
                    return 0
                rom, core = system.read_rom(args.rom), None
                if args.import_manifest:
                    core = cli_commands.manifest_core(system.id, rom.sha256, args.import_manifest, args.core)
                elif args.core:
                    core = named(system.id, args.core)
                if core is None:        # one core, or nothing asked: the machine's own library, its primary core's
                    game = GameMemory(rom, library_root(system.id) if system.id != 'sms' else None)
                else:
                    from retrorecomp import core_records
                    game = core_records.memory(rom, core)
                if args.import_manifest:
                    added = game.import_manifest(args.import_manifest) | ({'core': core.id} if core else {})
                    print(json.dumps(added, indent=2), file=sys.stderr if args.json else sys.stdout)
                result, each = game.summary(), cli_commands.core_memories(system.id, game.rom)
                emit_json(json.dumps(result | ({'cores': each} if each else {}), indent=2, ensure_ascii=False))
            else:
                if args.import_manifest:
                    parser.error("Provide a ROM to verify imported observations.")
                from retrorecomp.gameboy import list_memory
                from retrorecomp.nes import list_memory as list_nes_memory
                from retrorecomp.neogeo_knowledge import list_memory as list_ng_memory
                emit_json(json.dumps({"directory": str(library_root()), "games": list_games(),
                    "game_boy_traces": list_memory(), "nes_cycle_traces": list_nes_memory(),
                    'neo_geo_memories':list_ng_memory(), "core_games": cli_commands.core_games()},
                    indent=2, ensure_ascii=False))
        elif args.command in ("convert", "batch"):
            # Without --language: the window's language (the saved preference) for the messages and new game folders;
            # a console folder whose games already have a language keeps it (game_languages).
            explicit_language = args.language is not None
            if not explicit_language:
                from retrorecomp.languages import language_code
                args.language = language_code(load_preferences().get('language'))
            if args.keep_build:
                from retrorecomp.build_cleanup import KEEP_VARIABLE
                os.environ[KEEP_VARIABLE] = '1'
            if not 1 <= args.passes <= 10 or not 1 <= args.frames <= 10000:
                parser.error("--passes must be 1–10; --frames must be 1–10000.")
            if args.command == 'batch' and args.jobs < 0:
                parser.error("--jobs must be 0 (automatic) or more.")
            # The player's option "Compress games" (UPX), for this process: the flag, else the saved preference.
            from retrorecomp import packing
            packing.set_compression(args.compress if args.compress is not None
                                    else packing.compression_from_preferences(load_preferences()))
            if args.command == "batch":
                paths, folder_games, unavailable = [], [], []
                for source in [*args.roms, *args.rom_dir]:
                    if source.is_dir():
                        # Game folders of a machine that takes folders (Adventure (ScummVM)), beside the files; the
                        # files inside such a folder are the game's data, not cartridges.
                        roms, games = discover_games(source, unavailable)
                        # The files of a format no machine reads are said once per format, never one error each.
                        from retrorecomp.format_routing import group_lines, split_unread
                        from retrorecomp.i18n import tr as say_in
                        roms, skipped = split_unread(roms)
                        for line in group_lines(skipped, lambda key, **values: say_in(key, args.language, **values)):
                            print(line, file=sys.stderr)
                        paths.extend(roms)
                    else:
                        paths.append(source)
                        games = []
                    folder_games.extend(games)
                # Each multi-disk X68000 game is converted once, as a playlist.
                from retrorecomp.rom_sources import disk_sets
                from retrorecomp.i18n import tr
                sets = disk_sets(paths)
                if sets.grouped > len(sets.claimed):
                    print(tr('x68_sets_grouped', args.language, count=sets.grouped - len(sets.claimed)), file=sys.stderr)
                for profile, title, count, left_out in sets.claimed:
                    if not left_out:
                        print(tr(f'{profile}_set_queued', args.language, title=title, count=count), file=sys.stderr)
                    for number, name, why in left_out:
                        print(tr(f'{profile}_set_left_out', args.language, title=title, number=number, count=count, name=name, why=why), file=sys.stderr)
                for title, missing, total in sets.incomplete:
                    print(tr('x68_set_incomplete', args.language, title=title,
                             missing=', '.join(map(str, missing)), total=total), file=sys.stderr)
                paths = list(dict.fromkeys([*(p.resolve() for p in sets.paths), *(g.resolve() for g in folder_games)]))
                from retrorecomp.i18n import tr as translate
                sentences = list(dict.fromkeys(translate(exc.key, args.language) for exc in unavailable))
                if not paths:
                    parser.error(sentences[0] if sentences else "Add ROMs or a folder with --rom-dir.")
                for sentence in sentences:
                    print(sentence, file=sys.stderr)
                # A file that holds several games (an Amiga archive of two installs) gives one item per game.
                # The files named are picked (batch.BatchItem.picked), not what a folder holds: `paths` are resolved already, so no game of
                # a library is asked of the disk again.
                named, items = {source.resolve() for source in args.roms}, []
                for p in paths:
                    found = identify_all(p, None if args.system == 'auto' else args.system)
                    if p in named:
                        for item in found:
                            item.picked = True
                    items += found
                machine = with_default_cores({**machine_keywords(args), **asked_cores(args, items, parser)}, args)
                tell_unavailable_cores(args, items)
                # After the games and the options are checked (a wrong one stops first). Whether a game is already up to date
                # is decided inside the batch, by its judge, as the shared pieces are: a batch of current games still installs.
                cli_commands.ensure_build_tools(args, items=items)
                # The only firmware the shared base's keys depend on: the Neo Geo BIOS (shared_batch.rom_keys).
                ng_bios = machine.get('ng_bios')
                # The shared base, as the window applies it: its qualified paths let a known game take the
                # quick check; with the option on it is first brought up to date (at most once a day).
                from retrorecomp import bios_choice, shared_batch, online
                use_shared = (args.shared_base if args.shared_base is not None
                              else load_preferences().get('use_shared_base', True) is not False)
                keys = shared_batch.rom_keys([(item.system, item.sha256, item.path) for item in items
                                              if item.system and item.sha256 and not item.error], ng_bios,
                                             machine.get(bios_choice.UNASKED, {}).get('ng'))
                # A first batch downloads the whole base: its size, then its steps, as `sync` says them.
                outcome = shared_batch.prepare(keys, use_shared, cli_commands.base_steps(
                    lambda text: print(text, file=sys.stderr, flush=True), args.language))
                say = lambda key, **values: tr(key, args.language, **values)
                def problem(error):
                    return (shared_batch.base_problem(error, say)
                            or getattr(error, 'reason', '') or str(error) or type(error).__name__)
                for kind, text in shared_batch.base_lines(outcome['base'], outcome['summary'], outcome['error'],
                                                          say, problem):
                    if kind == 'log':
                        print(text, file=sys.stderr)
                if outcome['error'] is not None:
                    print(say('shared_unavailable', error=problem(outcome['error'])), file=sys.stderr)
                shared_batch.start_source(lambda more: shared_batch.prepare(more, use_shared), keys,
                                          {item.system for item in items})
                kept = {} if explicit_language else game_languages(
                    {system_output(args.output, item.system) for item in items if item.system})
                try:
                    with hold_work_folders():
                        record = convert_batch(items, args.output, shared_paths=outcome['paths'],
                            emit=lambda text: log_to(log_text(text, args.language)),
                            jobs=args.jobs, prepare_shared=True, overwrite=not args.no_overwrite, force=args.force,
                            passes=args.passes, frames=args.frames,
                            backend=former_backend(args), language=args.language,
                            boxart_dir=args.boxart_dir, online_cover=not args.no_online_cover, use_cover=not args.no_cover,
                            icon_tags=not args.no_icon_tags, **switch_keywords(args),
                            scan_level=args.scan_level, console_scan=load_preferences().get('console_scan'),
                            **machine,
                            standard_override=None if args.video_standard == 'auto' else args.video_standard)
                finally:
                    shared_batch.stop_source()
                    for game_output, language in kept.items():
                        save_game_language(game_output, language)
                conversion_counts.after_run()
                one_version.enlist_later(record['games'])
                cli_commands.place_folder_icons(args, record['games'])
                shared_batch.forget_rejected(outcome['paths'], record['games'])
                for game_output in {system_output(args.output, game['system']) for game in record['games']
                                    if game['status'] == 'success'} - set(kept):
                    save_game_language(game_output, args.language)
                minutes, seconds = divmod(int(record.get('elapsed_seconds') or 0), 60)
                print(f"Retro-Recomp: batch finished in {minutes} min {seconds} s: "
                      f"{record['succeeded']}/{record['requested']} ready, {record['failed']} errors, "
                      f"{record['current'] + record['existing']} unchanged, {record['pending']} not started"
                      + (f", {record['measured']} measured without a game (core in development)." if record.get('measured') else '.'),
                      file=sys.stderr)
                for game in record['games']:      # where a failed game's whole log is (datas/logs/conversions)
                    if game['status'] == 'error' and game.get('conversion_log'):
                        print(f"Retro-Recomp: {game['title']}: its conversion log: {game['conversion_log']}", file=sys.stderr)
                emit_json(json.dumps(record, indent=2, ensure_ascii=False))
                return cli.CONVERSION_FAILED if record["failed"] else 0
            else:
                if args.patch:
                    from retrorecomp import rom_patch
                    patched = rom_patch.apply(args.rom, args.patch, system=None if args.system == 'auto' else args.system,
                                              name=args.patch_name, result_system=args.patch_system,
                                              on_file=args.patch_on_file)
                    crc = patched.record['original'].get('crc32', '?')
                    form = rom_patch.FORM_WORDS.get(patched.record['patch'].get('applied_form') or '')
                    unchecked = (f"; applied to {form} (CRC32 {crc})" if form else
                                 '' if patched.record['patch']['checked'] else
                                 f"; your dump's CRC32 is {crc}: compare it with the one the patch's readme names")
                    print(f"Retro-Recomp: {patched.title}: {patched.record['patch']['detail']}{unchecked}"
                          f"{' (the same copy as before)' if patched.reused else ''} -> {patched.path}", file=sys.stderr)
                    args.rom = patched.path
                elif args.patch_name or args.patch_system or args.patch_on_file:
                    raise ValueError('--patch-name, --patch-system and --patch-on-file go with --patch.')
                # A file that holds several games (an Amiga archive of two installs) converts each of them; --title names a lone game.
                items = identify_all(args.rom, None if args.system == 'auto' else args.system)
                for item in items:
                    if args.title and len(items) == 1:
                        item.title = args.title
                    item.cover = args.cover
                    item.picked = True
                asked = asked_cores(args, items, parser)
                tell_unavailable_cores(args, items)
                cli_commands.ensure_build_tools(args, items=items)      # after the game and its options are checked
                kept = {} if explicit_language or not items[0].system else game_languages(
                    [system_output(args.output or games_root(), items[0].system)])
                try:
                    with hold_work_folders():
                        record = convert_batch(items, args.output or games_root(), profile=args.profile,
                            emit=lambda text: log_to(log_text(text, args.language)),
                            prepare_shared=True,
                            passes=args.passes, frames=args.frames, backend=former_backend(args), language=args.language,
                            boxart_dir=args.boxart_dir, online_cover=not args.no_online_cover,
                            use_cover=not args.no_cover, icon_tags=not args.no_icon_tags,
                            **switch_keywords(args),
                            scan_level=args.scan_level, console_scan=load_preferences().get('console_scan'),
                            **with_default_cores({**machine_keywords(args), **asked}, args),
                            standard_override=None if args.video_standard == 'auto' else args.video_standard)
                finally:
                    for game_output, language in kept.items():
                        save_game_language(game_output, language)
                conversion_counts.after_run()
                one_version.enlist_later(record['games'])
                cli_commands.place_folder_icons(args, record['games'])
                results = record['games']
                for result in results:
                    if result['status'] == 'error' and result.get('conversion_log'):
                        print(f"Retro-Recomp: the conversion log: {result['conversion_log']}", file=sys.stderr)
                for result in results:
                    if result['status'] in ('success', 'current'):
                        game_output = Path(result['executable']).parent.resolve()
                        if game_output not in kept:
                            save_game_language(game_output, args.language)
                # `measured`: a core in development did all it does and publishes no game: not a failure (batch.MEASURED).
                failed = [result for result in results if result['status'] not in ('success', 'current', MEASURED)]
                if failed:
                    made = [Path(result['executable']).name for result in results if result['status'] in ('success', 'current')]
                    # A file of several games: the games that were made are named beside the failure (review L4).
                    raise (ValueError if failed[0]['status'] == 'unrecognized' else ConversionError)(
                        failed[0]['message'] + (f" (made from the same file: {', '.join(made)})" if made else ''))
                if args.json:
                    # One game: its result, as always; a file of several games: the list of their results.
                    emit_json(json.dumps(results[0] if len(results) == 1 else results, indent=2, ensure_ascii=False, default=str))
        return 0
    except (ConversionError, OSError, TimeoutError, ValueError) as exc:
        message = log_text(str(exc), getattr(args, "language", None) or "en")
        if str(exc).startswith("Missing Linux build tools"):
            from retrorecomp.updater import linux_install_hint
            message += linux_install_hint()    # the packages to install, named for this distribution (apt or dnf)
        return cli.fail(args, args.command or 'gui', cli.exit_code_for(exc), message)
    finally:
        cli.give_stdout_back(args)


if __name__ == "__main__":
    raise SystemExit(main())
