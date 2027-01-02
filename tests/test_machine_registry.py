"""A machine declared in the profiles must be present in every registry a machine needs.

The registries of the converter that still hold their own console list (the E4 dry run of a tenth machine
found them; docs/NEW_MACHINE.md orders them) are checked here, so that a future machine cannot forget one.
Two tiers, because the lifecycle has two stages (docs/NEW_MACHINE.md, "Experimental, then supported"):

* **Every machine, experimental ones included**: it is identified, converted or refused cleanly, reported,
  fingerprinted, translated, shown in the interface and in the documents, and listed in the verification
  tools. Anything it cannot do yet is said by its status and its qualification column, never by a gap.
* **A `supported` machine only**: what docs/QUALIFICATION.md and docs/STANDARDS.md require before the word
  "supported" (Linux witness, shared knowledge, a panel of risk cases, a qualification record without a
  failed gate). An experimental machine is not asked for these.

`registry_problems(profile)` returns the missing registries of one profile, as sentences. The tests run it on
the profiles of the converter (no problem expected) and on synthetic profiles (every gap must be found).
"""
import ast
import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))

from retrorecomp import hostkit, machine_inputs, path_profiles, random_routes, report_schema, scan_levels, stamp_inputs  # noqa: E402
from retrorecomp import compilation_inputs, feedback  # noqa: E402
from retrorecomp.i18n import STRINGS, catalog  # noqa: E402
from retrorecomp.languages import LANGUAGES  # noqa: E402
from retrorecomp.systems.registry import in_development  # noqa: E402
from retrorecomp.systems import (ALL_PROFILES, ROM_CANDIDATE_EXTENSIONS, STATUSES, Cpu,  # noqa: E402
                                 SystemProfile, system_ids)
import campaign  # noqa: E402
from qualification_gauges import EMULATED_PAGES  # noqa: E402
import release_check  # noqa: E402
import status_lint  # noqa: E402
import std_baseline  # noqa: E402

# The first three consoles named their options tab by what it shows; every later machine uses `options_<id>`.
LEGACY_TAB_KEYS = {'sms': 'options_master_system', 'gg': 'options_game_gear', 'gb': 'options_game_boy'}

# Registries a machine may decline, listed here with the reason so that declining is a visible, reviewed
# decision (a new machine adds itself here, in the same change, only with a sentence saying why).
DECLINED = {
    # Random long routes: the X68000 plays routes of its own (x68000_scan.long_routes), in its own script format.
    # The PC Engine plays the attract and play routes of its own converter (pce_conversion), not the random pad layout.
    # The Amiga plays routes of its own too (joystick, mouse and keyboard scripts of amiga_conversion), and so does the Amiga 1200.
    # The PlayStation (in development) has no pad script writer yet: its routes come with its conversion.
    # The Atari ST likewise (atarist_conversion.main_route / explore_route: joystick and keyboard events in its own script format).
    # The Nintendo 64 too (n64_conversion.main_route / explore_route: pad buttons and analog stick events in its own script format).
    # The MSX, MSX2 and MSX2+: their routes come from msx_routes (the default mapping's keys and joystick).
    # The PC Engine CD plays the routes of its own converter too (the PC Engine's attract and play routes, pcecd_conversion), no random pad layout.
    # The ZX Spectrum: its own keyboard and joystick routes (zxs_routes), as the MSX's.
    # The Amstrad CPC: its routes type the start command into BASIC, then play keyboard and joystick events in a script of its
    # own (cpc_routes), as the MSX's do; it has no pad layout.
    # The SG-1000 and the ColecoVision play the routes of their own converters (sg1000_routes, coleco_routes: a start chosen on
    # the reference, then a walk seeded by the cartridge; the ColecoVision's ends with a keypad tour), no random pad layout.
    # The Konami boards (in development): their routes (four-player sets have no Start button) come with their conversion.
    # The Mega-CD (in development, 2 Dec 2026) waits with it: its routes come with the player.
    # The Philips CD-i (in development): its routes aim a pointer, in a script of its own (cdi_conversion.routes).
    # The Sega X Board (in development, 2 Dec 2026): nothing converts yet; its routes will drive a stick, a wheel or pedals, in a script of its own.
    # The Sega Saturn (experimental): its conversion checks the attract mode only; no pad script writer yet.
    # The Commodore 64: its routes type the start command and play keyboard and joystick events in a script of its own (c64_routes), no pad layout.
    # Mitchell's board: the scripted routes of the Konami boards (konami_routes), its dials turned by left and right.
    # The Amiga CD32 and the Commodore CDTV: their routes walk the pad in a script of their own (amiga_cd32_conversion.play_rows).
    'random_routes': {'cd32', 'cdtv', 'x68', 'pce', 'pcecd', 'amiga', 'a1200', 'atarist', 'n64', 'psx', 'msx', 'msx2', 'msx2plus', 'zxs', 'sg1000', 'coleco', 'cpc', 'konami', 'gx400', 'cdi', 'megacd', 's32x', 'xboard', 'yboard', 'sys24', 'saturn', 'c64', 'mitchell'},
    # Per-console reader of the local library for the memory window (retrorecomp/ui_bridge.py). The PC Engine
    # keeps no per-ROM library record (its report is conversion-report.json beside the game), so there is nothing to summarise.
    # The Game Boy Advance keeps its paths in library/gba/<sha256>/<engine revision>/paths.json and no per-ROM summary.
    # The PC Engine CD keeps its observations in its own library folder and no per-ROM summary yet (stage 1 of its profile).
    # The Konami boards and the Sega System 16 and 18 (in development) keep no record yet.
    # The Philips CD-i and the Mega-CD (in development): no conversion writes a library record yet, so there is nothing to summarise.
    # The Sega System 32 (in development): the shared arcade loop keeps what a set's runs observed, and no summary reads it yet.
    # The Sega Saturn (in development): no conversion writes a library record yet.
    # The Commodore 64: its conversion writes no path record (nothing is learned), so there is nothing to summarise.
    # Mitchell's board: no summary reads what the shared arcade loop keeps of its runs yet, as on the other arcade boards.
    # The Amiga CD32 and the Commodore CDTV: no conversion writes a library record yet.
    'memory_view': {'cd32', 'cdtv', 'cps1', 'cps2', 'konami', 'gx400', 'sys16', 'sys18', 'pce', 'pcecd', 'gba', 'psx', 'cdi', 'sys32', 'megacd', 's32x', 'xboard', 'yboard', 'sys24', 'saturn', 'c64', 'mitchell'},
    # Path sharing (gate G16) for a supported machine. Arthur, 14 Nov 2026: a machine on which sharing paths serves no purpose
    # does not share them and can still leave the experimental status. A console is listed here only on the measured evidence
    # of its panel (received paths would add no native instruction and save no conversion pass, or a gain Arthur judges too small to be
    # worth it, 15 Nov 2026), written in its
    # QUALIFICATION.md entry, with G16 `-`; it then stays out of path_profiles.SHARED_SYSTEMS.
    # MSX and MSX2: the 16-game panel of 14 November 2026 learns only BIOS hooks built in RAM (C3 nn nn C9), none in the cartridge
    # (QUALIFICATION.md, "MSX and MSX2 (14 November 2026)").
    # Nintendo 64: declined by Arthur (15 November 2026) because the gain is small, not because it is nil: received paths would make native
    # what a Standard conversion leaves on the interpreter beyond its own routes, 2.3 % to 11.5 % of a play route's instructions on the
    # panel (QUALIFICATION.md, "Nintendo 64: evidence behind its column"); « Ça me paraît bien faible pour partager les chemins. »
    # The Amiga 1200 was listed here from 1.7.8, not shared for now pending a measure; it shares from 1.7.9 on Arthur's word of 16 November 2026
    # (« Je préfère que tu mettes en place directement le partage de chemin pour l'Amiga 500 et 1200 »), the measure cancelled.
    # The SG-1000 and the ColecoVision: declined on the panel's evidence (22 November 2026, under Arthur's rule of 14 Nov, « useless sharing → no
    # sharing »): the 16 games of their two panels learn no pattern (learned_patterns 0, every learning pass 0 interpreted steps) and reach 0
    # interpreted steps on every route, so a received path would add no native instruction and save no pass (QUALIFICATION.md,
    # "SG-1000 and ColecoVision (22 November 2026"), with G16 `-`.
    # The Amstrad CPC (27 November 2026, same rule): on three disks beyond its panel (Carrier Command, Dark Side, Rigel's Revenge) the
    # patterns a conversion learned, given back to a fresh one, add no native instruction (the same native steps, 0 interpreted either
    # way) and save one learning pass, about 12 to 15 s of a 60 to 95 s conversion (QUALIFICATION.md, "Amstrad CPC"), with G16 `-`.
    # The ZX Spectrum: declined on its measure of 27 November 2026, under the same rule. The native code each of the six delivered games
    # learned at the Standard level replayed the two 18,000-frame long routes a deeper level adds: 0.000 % to 0.089 % of the instructions
    # ran on the interpreter, which is all a received path could make native (QUALIFICATION.md, "ZX Spectrum, the exit"), with G16 `-`.
    # The PC Engine CD: declined for this release on its measure of 27 November 2026, the owner's to confirm: a received module of the same disc adds no
    # native instruction (same routes, same hashes, 0 interpreted either way) and saves the second learning pass (Ys Book I & II 2,144 s to 1,629 s, The Addams
    # Family 2,158 s to 1,710 s), and no path format can carry it yet: a disc's code runs from the CD RAM, which the PC Engine's records (offsets in the card)
    # do not name, and its bytes cannot travel (QUALIFICATION.md, "PC Engine CD, the exit"), with G16 `-`.
    # The Sega System 16 and 18 (proposed 13 Dec 2026, the owner's to decide): nothing is learned to share. 32 conversions from an empty
    # library record 0 runtime candidates, 0 observed Z80 places and 0 interpreted instructions on the final routes (docs/QUALIFICATION.md).
    # The Philips CD-i: declined on its measure of 13 December 2026, the owner's to confirm: every conversion reaches 0 interpreted instructions on its own routes, so a
    # received path could only reach what a longer route leaves to the interpreter (0.00 to 1.39 % on the eight discs, median 0.05 %), with no pass saved (the CD-i
    # records no path yet: a sharing path would have to be written) (docs/CDI.md), with G16 `-`.
    # System 32 (13 December 2026): 8 conversions on Windows and 8 on Debian from empty libraries, 0 interpreted on every route and an empty
    # observations.json for every set, so a received path would add nothing (docs/QUALIFICATION.md, "System 32, the exit"), with G16 `-`.
    # Sega X Board and Y Board (13 December 2026): every set converts in one pass with 0 interpreted, the whole program being translated at once, so a received
    # path would add no native instruction and save no pass (QUALIFICATION.md, "Sega X Board and Sega Y Board, the exit"), with G16 `-`.
    # Sega System 24: proposed on its measure of 13 December 2026, the owner's to confirm: Hot Rod from an empty library takes a learning pass (the code its disk
    # puts in RAM), a library that was given those records takes one pass: the same 0 interpreted instructions, about 45 s saved of 200 s, once for a floppy
    # game (QUALIFICATION.md, "Sega System 24, the exit"), with G16 `-`.
    # Konami 68000 and GX400 (proposed 13 December 2026, the owner's to confirm): on the 68000 boards every set converts in one pass with 0 interpreted and an empty
    # observations.json, the whole program being translated at once: nothing to send, nothing to gain. On the GX400 only the four games that load their code in RAM take a
    # learning pass; a library that was given those records saves it, with the same native code and 0 interpreted either way (docs/QUALIFICATION.md), with G16 `-`.
    # Sega 32X: proposed on the measure of 13 December 2026, the owner's to confirm: the most a received path could remove is the small share of instructions still
    # interpreted on play a conversion never saw, and a record of SH-2 code would need a format (QUALIFICATION.md, "Sega 32X, the exit"), with G16 `-`.
    # Commodore 64 (the owner's decision of 16 December 2026): the whole 6510 runs on one generated code whatever the table of shapes holds, which only counts, so a received path would
    # change nothing that runs; a conversion learns no path and a play records none (docs/QUALIFICATION.md, "Commodore 64: evidence behind its column"), with G16 `-`.
    # Mitchell (the owner's decision of 23 December 2026, « Oui, sans partage »): the program is translated whole, and only Super Pang copies code to its work RAM; a library
    # that knows those paths takes one pass and 16.6 s in place of two and 23.5 s, for the same game and 0 interpreted either way (docs/QUALIFICATION.md, "Mitchell's
    # board: evidence behind its column"), with G16 `-`.
    # The Amiga CD32 and the Commodore CDTV: not shared in 1.20.0, for now, as the Amiga 1200 in 1.7.8. Not because it is useless: no route leaves anything to the interpreter, but
    # the owner's play of CD32 discs did (3,144 to 4,096 places a game), so a received path would help. A conversion writes no record of paths yet, and nothing was measured
    # (docs/QUALIFICATION.md, "Amiga CD32 and Commodore CDTV"), with G16 `?`.
    'path_sharing': {'cd32', 'cdtv', 'mitchell', 'c64', 's32x', 'konami', 'gx400', 'sys16', 'sys18', 'sys24', 'sys32', 'xboard', 'yboard', 'msx', 'msx2', 'n64', 'sg1000', 'coleco', 'cpc', 'zxs', 'pcecd', 'cdi'},
    # A runtime-feedback kind: a machine in development that records nothing yet may wait for it. Since 1.15.0 a new machine
    # declares its own number, 32 to 255, in its profile (RR_FB_MAX_KIND, native/runtime_feedback.h, takes no more names), so no
    # other machine's stamp moves (stamps after 1.15.0, P3). The ZX Spectrum, SG-1000, ColecoVision and Amstrad CPC hold 28 to
    # 31, reserved together in 1.10.0 (a kind obliges no record: the MSX family records nothing under 26 and 27).
    # A kind number belongs to its machine's own file, so a new machine needs a record format, not a new number (docs/NEW_MACHINE.md): the eight boards of the
    # arcade player share one since 3 December 2026 (tests/test_system_profiles.py, FEEDBACK_FAMILIES).
    # The Sega Saturn (experimental): its engine keeps its own execution map; nothing is recorded yet.
    'feedback_kind': {'saturn'},
}
# An emulated machine (SystemProfile.emulated) is not recompiled: its profile gives the reason in a sentence, and the registry
# asks it for no CPU, path profile, scan level, feedback kind or quick-state family, no qualification column (it is a category
# apart from the matrix of recompiled consoles) and no recompilation campaign, baseline or release reader. Adventure (ScummVM):
# also no random pad routes (the games are played with the pointer) and no library record to summarise (nothing is learned).
# The LCD handhelds (Game & Watch): each console has buttons of its own, which its conversion reads from the game and presses in turn; nothing is learned.
DECLINED['random_routes'] |= {'scummvm', 'gnw'}
DECLINED['memory_view'] |= {'scummvm', 'gnw'}
# What a machine may leave out only while no installation offers it (registry.in_development). The day it opens, these lines no longer count and the registry asks
# again: join the registry then, or decline it above with the reason. {machine: (names of DECLINED)}; nothing waits now.
WHILE_IN_DEVELOPMENT: dict[str, tuple[str, ...]] = {}
for _profile in ALL_PROFILES:
    if in_development(_profile):
        for _name in WHILE_IN_DEVELOPMENT.get(_profile.id, ()):
            DECLINED[_name] |= {_profile.id}

QUALIFICATION_CELLS = set('YPN?-')


def _text(path: str) -> str:
    return (REPO / path).read_text(encoding='utf-8')


def _qualification_matrix() -> dict:
    """{console id: {gate: cell}} from the status matrix of docs/QUALIFICATION.md."""
    lines = _text('docs/QUALIFICATION.md').splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith('| Gate |'))
    ids = [cell.strip() for cell in lines[header].strip('|').split('|')][1:]
    matrix = {system: {} for system in ids}
    for line in lines[header + 2:]:
        if not line.startswith('| G'):
            break
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        for system, cell in zip(ids, cells[1:]):
            matrix[system][cells[0]] = cell
    return matrix


def _window_options_systems() -> set[str]:
    """The machines that have a page in the window's Options: the list the bridge sends (ui_bridge_options.op_options)."""
    from retrorecomp.gui_common import PROFILES
    return {profile.id for profile in PROFILES}


def _module_leaf(profile: SystemProfile) -> str:
    return type(profile).__module__.rsplit('.', 1)[-1]


CORE_ID = re.compile(r'[a-z][a-z0-9-]{1,23}')


def core_problems(profile: SystemProfile) -> list[str]:
    """What one machine's cores (retrorecomp/machine_cores.py) lack, as for a new machine: none for a machine of one core."""
    from retrorecomp import machine_cores, stamp_units, upstreams
    declared, problems = machine_cores.cores(profile.id), []
    add = problems.append
    if not declared:
        return problems
    if len(declared) < 2:
        add('cores: a machine declares two cores or none (one core is the machine itself)')
    if profile.id in stamp_units.UNITS:
        add('cores: a machine cut by its sets (stamp_units.UNITS) cannot also be cut by cores')
    ids = [core.id for core in declared]
    if len(set(ids)) != len(ids) or not all(isinstance(core_id, str) and CORE_ID.fullmatch(core_id) for core_id in ids):
        add('cores: each core id is unique, lowercase letters, digits and -')
    known = {item.key for item in upstreams.all_upstreams()}
    machine = {item.key for item in upstreams.MACHINE_UPSTREAMS.get(profile.id, ())}
    sections = set(profile.path_spec.sections) if profile.path_spec else set()
    owned = {owner for owners in stamp_inputs.INPUTS if isinstance(owners, tuple) for owner in owners}
    first = declared[0]
    if first.developer_only or first.status != ('experimental' if profile.status == 'experimental' else 'supported'):
        add('cores: the primary core (the first) is offered everywhere and has the machine\'s status')
    if first.default or sum(core.default for core in declared) > 1:
        add('cores: one core at most is the default apart from the primary, which is it when none says so')
    for core in declared:
        if core.status not in machine_cores.STATUSES or not core.label:
            add(f'cores: {core.id} needs a label and a status among {machine_cores.STATUSES}')
        # Arthur, 15 December 2026: a core of our own is « RR-<name> »; another project's keeps its name and says whose it is.
        elif not core.origin and not core.label.startswith('RR-'):
            add(f'cores: {core.id} is our own: its label starts with « RR- »')
        elif core.origin and (core.label.startswith('RR-') or not core.label.endswith(f'({core.origin})')):
            add(f'cores: {core.id} comes from {core.origin}: its label keeps its own name and ends with « ({core.origin}) »')
        for place in filter(None, (core.available, core.unavailable, core.refusal, core.carry_saves)):
            try:
                if not callable(machine_cores._function(place)):
                    add(f'cores: {core.id}: {place} is not a function')
            except (ImportError, AttributeError, ValueError):
                add(f'cores: {core.id}: {place} is not \'module:function\'')
        if core.developer_only and (not core.available or ':' not in core.available):
            add(f'cores: {core.id} is developer only and names no availability check (\'module:function\')')
        if set(core.upstreams) - known or set(core.upstreams) - machine:
            add(f'cores: {core.id} names upstreams that are not the machine\'s in upstreams.MACHINE_UPSTREAMS')
        if set(core.sections) - sections:
            add(f'cores: {core.id} learns path sections the machine\'s path_spec does not have')
        if core is not first and not core.backend and stamp_inputs.unit_owner(profile.id, core.id) not in owned:
            add(f'cores: {core.id} owns no input in stamp_inputs.INPUTS and names no backend of the machine\'s build '
                '(its unit would be the primary core again)')
        if core.converter:
            if core is first or core.backend:
                add(f'cores: {core.id}: the primary core and a mode of the machine\'s build take the machine\'s converter')
            module = core.converter.partition(':')[0]
            if stamp_inputs.unit_owner(profile.id, core.id) not in {
                    owner for owners, names in stamp_inputs.INPUTS.items() if module in names
                    for owner in (owners if isinstance(owners, tuple) else (owners,))}:
                add(f'cores: {core.id}: its converter {module} is not an input of its own unit')
            try:
                if not callable(machine_cores.converter(core, profile)):
                    add(f'cores: {core.id}: {core.converter} is not a function')
            except (ImportError, AttributeError, ValueError):
                add(f'cores: {core.id}: {core.converter} is not \'module:function\'')
    backends = [core.backend for core in declared]
    if any(backends) and (not all(backends) or len(set(backends)) != len(backends)):
        add('cores: the cores of one build each name their own backend, all of them or none')
    if any(core.id == machine_cores.AUTOMATIC for core in declared):
        add(f'cores: « {machine_cores.AUTOMATIC} » is no core\'s id: it is the choice of none')
    for key in (machine_cores.LABEL_KEY, machine_cores.HINT_KEY, machine_cores.HINT_CORE_KEY, machine_cores.HINT_NAMED_KEY, machine_cores.AUTOMATIC_KEY,
                machine_cores.RECOMMENDED_KEY, machine_cores.EXPERIMENTAL_KEY, *(key for core in declared for key in (core.about, core.made_of) if key)):
        if key not in STRINGS or any(key not in catalog(language).get('ui', {}) for language in LANGUAGES if language not in ('en', 'fr')):
            add(f'cores: i18n has no {key!r} in every language')
    return problems


def registry_problems(profile: SystemProfile) -> list[str]:
    """What this profile lacks. Tier one for every machine; tier two only when its status is `supported`."""
    system, problems = profile.id, []
    add = problems.append

    # --- the profile itself -------------------------------------------------------------------
    if profile.status not in STATUSES:
        add(f'status {profile.status!r} is not one of {STATUSES}')
    cpus = list(profile.cpus)
    reason = getattr(profile, 'emulated', '') or ''
    emulated = bool(reason)
    if emulated and (cpus or len(reason.split()) < 4):
        add('an emulated profile declares no CPU and says why in a sentence (SystemProfile.emulated)')
    if not emulated and sum(cpu.role == 'main' for cpu in cpus) != 1:
        add('the profile must declare exactly one main CPU')
    if not (profile.extensions or getattr(profile, 'accepts_folders', False)) \
            or not in_development(profile) and not set(profile.extensions) <= ROM_CANDIDATE_EXTENSIONS:
        add('extensions missing from systems.ROM_CANDIDATE_EXTENSIONS (discover_roms would skip them)')
    waiting = system in DECLINED['feedback_kind']
    if not profile.video_modes or not emulated and (not (profile.feedback_kinds or waiting) or not profile.quick_state_family):
        add('video_modes, feedback_kinds and quick_state_family must be declared')
    if profile.linux not in ('witnessed', 'pending'):
        add('linux must be "witnessed" or "pending"')
    if system not in system_ids():
        add('not in systems.ALL_PROFILES / system_ids()')
        return problems  # the registries below derive from it; nothing more can be said
    problems += core_problems(profile)

    # --- derived registries must follow the profile (they are lists today, data tomorrow) -------
    for name, listed in (('scan_levels.CONSOLES', scan_levels.CONSOLES), ('scan_levels.DEFAULT_FRAMES', scan_levels.DEFAULT_FRAMES),
                         ('scan_levels.QUICK_FRAMES', scan_levels.QUICK_FRAMES), ('feedback.KINDS', feedback.KINDS),
                         ('compilation_inputs.SYSTEMS', compilation_inputs.SYSTEMS)):
        if system not in listed:
            add(f'{name} does not list the console')

    # --- paths, schema 3 (not for an emulated machine: nothing is recompiled, no path is learned) --------------
    sections = path_profiles.SYSTEM_SECTIONS.get(system)
    if emulated:
        if sections or system in path_profiles.SYSTEMS:
            add('an emulated machine has no path profile (path_spec must stay None)')
    else:
        if system not in path_profiles.SYSTEMS or not path_profiles.GAME_KEY.fullmatch(f'{system}:' + '0' * 64):
            add('path_profiles.SYSTEMS (and so GAME_KEY) does not list the console')
        if not sections:
            add('path_profiles.SYSTEM_SECTIONS has no CPU section for the console')
        else:
            for section in sections:
                known = path_profiles.PROFILES.get(section)
                if known is None or system not in known.systems:
                    add(f'path_profiles.PROFILES has no {section} profile naming the console')
        if system not in path_profiles.SOURCE_BOUNDS:
            add('path_profiles.SOURCE_BOUNDS has no source bounds for the console')

    # --- reports -------------------------------------------------------------------------------
    shape = report_schema._SHAPES.get(system)
    if shape is None:
        add('report_schema._SHAPES has no entry (read_report would refuse the console)')
    elif emulated:
        if not shape.emulated:
            add('report_schema._SHAPES does not give the emulated machine its emulated shape')
    elif cpus:
        main = next((cpu for cpu in cpus if cpu.role == 'main'), None)
        sound = next((cpu for cpu in cpus if cpu.role == 'sound'), None)
        if main and (shape.main_arch, shape.main_unit) != (main.arch, main.unit):
            add('report_schema._SHAPES disagrees with the profile on the main CPU (a copy that must not drift)')
        if (sound.arch if sound else None) != shape.audio_arch:
            add('report_schema._SHAPES disagrees with the profile on the sound CPU')

    # --- fingerprints --------------------------------------------------------------------------
    if system not in machine_inputs.MACHINES:
        add('machine_inputs.MACHINES: the machine has no file of the stamp inputs the machine owns alone (retrorecomp/machine_inputs)')
    try:
        names = compilation_inputs.machine_names(system)
        if f'retrorecomp.systems.{_module_leaf(profile)}' not in names:
            add('stamp_inputs.INPUTS does not list the profile module for the console')
        if any(set(stamps) != {'game', 'host', 'build'} for stamps in compilation_inputs.per_unit(compilation_inputs.role_stamps, system).values()):
            add('role_stamps did not return game, host and build')
    except (ValueError, KeyError, OSError) as error:
        add(f'the stamps cannot be computed: {error}')
    if profile.quick_state_family == 'rr16':
        if system not in hostkit.ADAPTERS:
            add('quick_state_family "rr16" needs an adapter in hostkit.ADAPTERS')
        elif f'native/{"hostkit/" + hostkit.ADAPTERS[system]}' not in compilation_inputs.machine_names(system):
            add('the host-kit adapter is not listed for the console in stamp_inputs.INPUTS')

    # --- firmware the user supplies: one option per firmware, in the command line, the saved paths and the window
    for firmware in profile.firmware:
        option = f'{system}_{firmware}'
        if option not in profile.option_key_names:
            add(f'the profile declares the firmware {firmware!r} but no option_keys entry {option!r}')
        # Since 1.6.3 the command line, the saved paths and the window read the option from the profile.
        import argparse
        import RetroRecomp
        from retrorecomp import paths
        parser = argparse.ArgumentParser()
        RetroRecomp.add_machine_options(parser)
        if '--' + option.replace('_', '-') not in parser._option_string_actions:
            add(f'RetroRecomp.py builds no --{option.replace("_", "-")} flag (firmware option of the console)')
        if option not in paths.path_option_names():
            add(f'retrorecomp/paths.py does not save {option!r} relative to the export folder (firmware option of the console)')

    # --- firmware search (Options, "Find firmware in a folder"): it holds no list of machines, it reads the path options of
    # the profiles, so each of them needs a recogniser keyed by its name (retrorecomp/firmware_search.py, RECOGNISERS).
    from retrorecomp import firmware_search
    for key in profile.option_keys:
        if key.kind == 'path' and key.name not in firmware_search.RECOGNISERS:
            add(f'retrorecomp/firmware_search.py RECOGNISERS has no recogniser for the firmware option {key.name!r} '
                '(the firmware search would not look for it)')

    # --- interface: tab, scan note, translations in every language -------------------------------
    tab = LEGACY_TAB_KEYS.get(system, 'options_' + system)
    for key in (tab, 'scan_note_' + system):
        if key not in STRINGS:
            add(f'i18n.STRINGS has no {key!r}')
        else:
            for code in LANGUAGES[2:]:
                if not catalog(code).get('ui', {}).get(key):
                    add(f'assets/locales/{code}.json has no {key!r}')
    if system not in _window_options_systems() and not profile.developer_only:
        add('the window has no options page for the console (ui_bridge_options.op_options)')

    # --- documents and lints -------------------------------------------------------------------
    if system not in dict(status_lint.CONSOLES) or system not in status_lint.ALIASES:
        add('tools/status_lint.py (CONSOLES, ALIASES) does not know the console')
    names = status_lint.ALIASES.get(system, (profile.name,))
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(name) for name in names) + r')(?!\w)')
    if not pattern.search(status_lint.readme_section(_text('README.md'))):
        add('README.md "Machines" does not name the console')
    if not pattern.search(_text('docs/COMPATIBILITY.md')):
        add('docs/COMPATIBILITY.md does not name the console')
    matrix = _qualification_matrix()
    if emulated:
        if system in matrix:
            add('an emulated machine is a category apart: no column in the qualification matrix of the recompiled consoles')
    elif system not in matrix:
        add('docs/QUALIFICATION.md has no column for the console in its status matrix')
    elif not all(cell in QUALIFICATION_CELLS for cell in matrix[system].values()) or len(matrix[system]) != 16:
        add('docs/QUALIFICATION.md: the console column must hold G1..G16, each one of Y P N ? -')
    if f'retrorecomp/systems/{_module_leaf(profile)}.py' not in _public_files():
        add('tools/prepare_publication.py PUBLIC_FILES does not list the profile module')

    # --- verification tools (recompilation campaigns: not for an emulated machine) ---------------------
    if emulated:
        pass
    elif system not in release_check.CONSOLES or not callable(release_check.READERS.get(system)):
        add('tools/release_check.py (CONSOLES, READERS) does not know the console')
    # A romset console is read from ZIPs whatever its own extension (Neo Geo also reads .neo).
    read = set(profile.extensions) | ({'.zip'} if 'romset' in profile.media_kinds else set())
    if not emulated and (system not in campaign.DEFAULT_FOLDERS or not set(campaign.EXTENSIONS.get(system, ())) & read):
        add('tools/campaign.py (DEFAULT_FOLDERS, EXTENSIONS) does not know the console')
    cases = json.loads(_text('tools/campaign-risk-cases.json'))['consoles']
    if system not in cases and profile.status == 'supported' and not emulated:      # an emulated category has no risk case
        add('tools/campaign-risk-cases.json has no list for the console (an experimental machine may have none yet)')
    if not emulated and (system not in std_baseline.SYSTEMS or system not in std_baseline.CONSOLE_OPTIONS):
        add('tools/std_baseline.py (SYSTEMS, CONSOLE_OPTIONS) does not know the console')

    # --- registries a machine may decline, on the record --------------------------------------
    from retrorecomp import artwork
    if system not in random_routes.CONSOLES and system not in DECLINED['random_routes']:
        add('random_routes.CONSOLES has no pad layout (or list the console in DECLINED["random_routes"] with the reason)')
    # The covers cannot be declined, even by an experimental machine: the Saturn, the Commodore 64, the CD32 and the CDTV were « to be read
    # later » here, and reached the players without a cover (the owner, 31 December 2026: « when we add a machine, the covers are forgotten »).
    if system not in artwork.REPOSITORIES:
        add('artwork.REPOSITORIES has no box-art repository: its covers are looked up like every machine\'s (Catalogues of the profile)')

    if not (profile.library_layout and profile.library_layout.summary_glob) and system not in DECLINED['memory_view']:
        add('the profile has no library_layout.summary_glob for the memory window (ui_bridge; or decline it in DECLINED["memory_view"])')

    # --- tier two: only a `supported` machine -------------------------------------------------
    if profile.status == 'supported':
        if profile.linux != 'witnessed':
            add('supported: the conversion must be witnessed on Linux (linux = "witnessed")')
        if emulated:
            # An emulated category has no path to share, no risk case and no matrix column: its criteria are written in its own page.
            page = _text(f'docs/{EMULATED_PAGES[system]}')
            if '## What "supported" means here' not in page:
                add('supported and emulated: its page (qualification_gauges.EMULATED_PAGES) must have a section \'What "supported" means here\'')
            return problems
        if system not in path_profiles.SHARED_SYSTEMS and system not in DECLINED['path_sharing']:
            add('supported: shared knowledge (gate G16) needs the console in path_profiles.SHARED_SYSTEMS '
                '(or DECLINED["path_sharing"] on the evidence that sharing would change nothing, or too little to be worth it, as Arthur decides)')
        if system in path_profiles.SHARED_SYSTEMS and system in DECLINED['path_sharing']:
            add('supported: a console cannot both share its paths and decline the sharing')
        # Arthur, 27 Oct 2026: four or five risk cases a console, plus two random games.
        if len(cases.get(system, [])) < 4:
            add('supported: tools/campaign-risk-cases.json needs at least four risk cases')
        column = matrix.get(system, {})
        if any(cell == 'N' for cell in column.values()):
            add('supported: docs/QUALIFICATION.md records a failed gate (N)')
        if any(column.get(gate) not in ('Y', 'P') for gate in ('G1', 'G2', 'G4')):
            add('supported: gates G1 (status), G2 (report) and G4 (CPU fidelity) must be at least partial')
    return problems


def _public_files() -> set:
    import prepare_publication
    return set(prepare_publication.PUBLIC_FILES)


class RegistryTests(unittest.TestCase):
    def test_every_declared_machine_is_in_every_registry_it_needs(self):
        for profile in ALL_PROFILES:
            with self.subTest(profile.id):
                self.assertEqual(registry_problems(profile), [], profile.id)

    def test_the_tiers_exist_and_experimental_machines_are_not_asked_for_supported_gates(self):
        statuses = {profile.id: profile.status for profile in ALL_PROFILES}
        # Both tiers exist in the vocabulary; since 1.6.9 every machine of the list is supported (the X68000 was the last experimental one),
        # and the next machine enters as experimental (docs/NEW_MACHINE.md).
        self.assertEqual(set(STATUSES), {'experimental', 'supported'})
        self.assertIn('supported', statuses.values())
        # An experimental machine may have no risk case, no shared knowledge and no Linux witness yet.
        cases = json.loads(_text('tools/campaign-risk-cases.json'))['consoles']
        for profile in ALL_PROFILES:
            if profile.status == 'experimental':
                self.assertFalse([p for p in registry_problems(profile) if p.startswith('supported:')], profile.id)
        self.assertTrue(all(isinstance(cases[profile.id], list) for profile in ALL_PROFILES if profile.id in cases))

    def test_the_declined_registries_name_known_machines_and_are_still_true(self):
        from retrorecomp import artwork
        ids = set(system_ids())
        for registry, declined in DECLINED.items():
            self.assertLessEqual(declined, ids, registry)
        self.assertEqual({profile.id for profile in ALL_PROFILES if profile.id in WHILE_IN_DEVELOPMENT and in_development(profile)}, set(WHILE_IN_DEVELOPMENT),
                         'the machine has opened: settle what it left out, then take it off WHILE_IN_DEVELOPMENT')
        self.assertTrue(DECLINED['random_routes'].isdisjoint(random_routes.CONSOLES))
        self.assertNotIn('artwork', DECLINED)            # no machine is left without covers
        # A machine waiting for its feedback kind records nothing and is still experimental.
        waiting = [profile for profile in ALL_PROFILES if profile.id in DECLINED['feedback_kind']]
        self.assertTrue(all(not profile.feedback_kinds and profile.status == 'experimental' for profile in waiting))

    def test_the_qualification_matrix_has_one_column_per_machine_and_no_stranger(self):
        # An emulated machine is a category apart from the matrix of the recompiled consoles.
        recompiled = {profile.id for profile in ALL_PROFILES if not getattr(profile, 'emulated', '')}
        self.assertEqual(set(_qualification_matrix()), recompiled)

    def test_the_lints_and_tools_list_exactly_the_machines_of_the_profiles(self):
        ids = set(system_ids())
        self.assertEqual({system for system, _ in status_lint.CONSOLES}, ids)
        self.assertEqual(set(status_lint.ALIASES), ids)
        self.assertEqual(set(release_check.CONSOLES), ids)
        self.assertEqual(set(release_check.READERS), ids)
        self.assertEqual(set(campaign.DEFAULT_FOLDERS), ids)
        self.assertEqual(set(std_baseline.SYSTEMS), ids)
        recompiled = {profile.id for profile in ALL_PROFILES if not getattr(profile, 'emulated', '')}
        self.assertEqual(set(path_profiles.SYSTEMS), recompiled)     # an emulated machine learns no path
        self.assertEqual(set(report_schema._SHAPES), ids)
        self.assertEqual(set(path_profiles.SYSTEM_SECTIONS), recompiled)
        self.assertLessEqual(set(path_profiles.SHARED_SYSTEMS), ids)
        self.assertLessEqual(set(hostkit.ADAPTERS), ids)


class CommandLineHelpTests(unittest.TestCase):
    def test_a_firmware_path_flag_has_its_own_help_not_the_raw_label_key(self):
        import RetroRecomp
        from retrorecomp.paths import console_options
        for profile, key in console_options('path'):
            with self.subTest(option=key.name):
                self.assertIn(key.name, RetroRecomp._PATH_HELP, f'--{key.name.replace("_", "-")} has no help text of its own: --help would show the label key {key.label!r}')


class FrozenAvailabilityTests(unittest.TestCase):
    """A frozen converter keeps its Python modules inside the executable: a machine that asks for a .py file to say it is
    available refuses every game once packaged, and only a release check sees it (the Amiga in 1.7.0, the PlayStation in 1.7.1)."""

    def test_no_machine_asks_for_a_python_file_to_be_available(self):
        for source in sorted((REPO / 'retrorecomp').glob('*.py')):
            tree = ast.parse(source.read_text(encoding='utf-8'))
            for node in tree.body:
                named = (isinstance(node, ast.FunctionDef) and node.name == 'converter_available') or (
                    isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'CONVERTER_FILES' for t in node.targets))
                if not named:
                    continue
                docstring = ast.get_docstring(node) if isinstance(node, ast.FunctionDef) else None
                for value in ast.walk(node):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value != docstring:
                        self.assertFalse(value.value.endswith('.py'), f'{source.name}: {value.value}')


class DetectionOfGapsTests(unittest.TestCase):
    """The check itself: a machine with no registry at all must be reported for each of them."""

    @staticmethod
    def profile(status='experimental', **attributes):
        class Fake(SystemProfile):
            id = 'zx'
            name = 'ZX Dry Run'
            extensions = ('.zxd',)
            export_folder = 'ZX'
            video_modes = ('pal',)
            cpus = (Cpu('z80', 'main', 'cycles'),)
            quick_state_family = 'rr16'
            feedback_kinds = frozenset({99})

            def read_rom(self, path):
                raise NotImplementedError

            def default_video_mode(self, path):
                return 'pal'

            def convert(self, path, **options):
                raise NotImplementedError

        Fake.status = status
        for key, value in attributes.items():
            setattr(Fake, key, value)
        return Fake()

    def test_an_unregistered_machine_is_reported_by_registry(self):
        problems = ' | '.join(registry_problems(self.profile()))
        self.assertIn('not in systems.ALL_PROFILES', problems)
        self.assertIn('ROM_CANDIDATE_EXTENSIONS', problems)

    def test_a_machine_in_the_profile_list_but_nowhere_else_misses_each_registry(self):
        from unittest.mock import patch
        fake = self.profile()
        with patch(__name__ + '.system_ids', return_value=(*system_ids(), 'zx')):
            problems = ' | '.join(registry_problems(fake))
        for expected in ('scan_levels.CONSOLES', 'feedback.KINDS', 'compilation_inputs.SYSTEMS',
                         'path_profiles.SYSTEMS', 'path_profiles.SYSTEM_SECTIONS', 'path_profiles.SOURCE_BOUNDS',
                         'report_schema._SHAPES', 'stamp_inputs.INPUTS', 'machine_inputs.MACHINES', 'hostkit.ADAPTERS', "i18n.STRINGS has no 'options_zx'",
                         "i18n.STRINGS has no 'scan_note_zx'", 'the window has no options page', 'status_lint',
                         'README.md', 'docs/COMPATIBILITY.md', 'docs/QUALIFICATION.md has no column',
                         'prepare_publication', 'release_check', 'campaign.py', 'std_baseline',
                         'random_routes', 'artwork', 'memory window'):
            self.assertIn(expected, problems)
        self.assertNotIn('supported:', problems)  # an experimental machine is not asked for the supported gates

    def test_a_supported_machine_is_also_asked_for_the_supported_gates(self):
        from unittest.mock import patch
        fake = self.profile('supported', linux='pending')
        with patch(__name__ + '.system_ids', return_value=(*system_ids(), 'zx')):
            problems = ' | '.join(registry_problems(fake))
        for expected in ('supported: the conversion must be witnessed on Linux', 'supported: shared knowledge',
                         'supported: tools/campaign-risk-cases.json needs at least four'):
            self.assertIn(expected, problems)

    def test_a_firmware_option_without_a_recogniser_is_reported(self):
        from retrorecomp.systems import OptionKey
        from unittest.mock import patch
        fake = self.profile(option_keys=(OptionKey('zx_rom', signature=False, kind='path', label='zx_rom'),))
        with patch(__name__ + '.system_ids', return_value=(*system_ids(), 'zx')):
            problems = ' | '.join(registry_problems(fake))
        self.assertIn("RECOGNISERS has no recogniser for the firmware option 'zx_rom'", problems)
        from retrorecomp import firmware_search
        self.assertEqual(firmware_search.missing_recognisers(), [])

    def test_an_emulated_machine_is_asked_for_no_cpu_and_no_path_but_still_for_the_rest(self):
        from unittest.mock import patch
        fake = self.profile(cpus=(), quick_state_family='', feedback_kinds=frozenset(), extensions=(), accepts_folders=True,
                            emulated='An emulator runs the games, so nothing is recompiled.')
        with patch(__name__ + '.system_ids', return_value=(*system_ids(), 'zx')):
            problems = ' | '.join(registry_problems(fake))
        for absent in ('main CPU', 'path_profiles', 'quick_state_family', 'QUALIFICATION.md', 'campaign.py', 'std_baseline',
                       'release_check', 'ROM_CANDIDATE_EXTENSIONS'):
            self.assertNotIn(absent, problems)
        for expected in ('report_schema._SHAPES', 'stamp_inputs.INPUTS', "i18n.STRINGS has no 'options_zx'", 'README.md'):
            self.assertIn(expected, problems)

    def test_an_emulated_machine_with_a_cpu_or_no_reason_is_reported(self):
        for attributes in ({'emulated': 'An emulator runs the games here.'},
                           {'emulated': 'emulated', 'cpus': ()}):
            with self.subTest(attributes=attributes):
                self.assertIn('an emulated profile declares no CPU', ' | '.join(registry_problems(self.profile(**attributes))))

    def test_a_status_outside_the_two_known_ones_is_reported(self):
        self.assertIn("status 'beta' is not one of", ' | '.join(registry_problems(self.profile('beta'))))

    def test_a_core_missing_from_a_registry_it_needs_is_reported(self):
        from unittest.mock import patch
        from retrorecomp import machine_cores
        from retrorecomp.machine_cores import Core
        from retrorecomp.systems import get_profile
        profile, owned = get_profile('gb'), {(stamp_inputs.unit_owner('gb', 'beta'),): ('docs/NEW_MACHINE.md',)}
        good = (Core('alpha', 'RR-Alpha'), Core('beta', 'Beta (betarecomp, someone)', status='experimental', origin='betarecomp, someone'))
        with patch.dict(machine_cores.CORES, {'gb': good}), patch.dict(stamp_inputs.INPUTS, owned):
            self.assertEqual(core_problems(profile), [])
        cases = {
            'owns no input in stamp_inputs.INPUTS': (good, {}),
            'all of them or none': ((Core('alpha', 'RR-Alpha', backend='banked'), good[1]), owned),
            'starts with « RR- »': ((Core('alpha', 'Alpha'), good[1]), owned),
            'ends with « (betarecomp, someone) »': ((good[0], Core('beta', 'Beta', origin='betarecomp, someone')), owned),
            'two cores or none': (good[:1], owned),
            'unique, lowercase': ((good[0], Core('Beta', 'RR-Beta')), owned),
            "nowhere:why is not 'module:function'": ((good[0], Core('beta', 'RR-Beta', unavailable='nowhere:why')), owned),
            'the choice of none': ((good[0], Core('automatic', 'RR-Beta')), owned),
            "i18n has no 'core_about_nobody'": ((good[0], Core('beta', 'RR-Beta', about='core_about_nobody')), owned),
            'the primary core (the first)': ((Core('alpha', 'RR-Alpha', status='experimental'), good[1]), owned),
            'one core at most is the default': ((Core('alpha', 'RR-Alpha', default=True), good[1]), owned),
            'names no availability check': ((good[0], Core('beta', 'RR-Beta', developer_only=True)), owned),
            'upstreams.MACHINE_UPSTREAMS': ((good[0], Core('beta', 'RR-Beta', upstreams=('no-such-upstream',))), owned),
            'path sections': ((good[0], Core('beta', 'RR-Beta', sections=(('mips', 'nowhere'),))), owned),
        }
        for expected, (declared, files) in cases.items():
            with self.subTest(expected), patch.dict(machine_cores.CORES, {'gb': declared}), patch.dict(stamp_inputs.INPUTS, files):
                self.assertIn(expected, ' | '.join(core_problems(profile)))
        with patch.dict(machine_cores.CORES, {'konami': good}):
            self.assertIn('cut by its sets', ' | '.join(core_problems(get_profile('konami'))))


if __name__ == '__main__':
    unittest.main()
