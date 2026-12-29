"""Selectable cores per machine (1.15.2): a machine may be converted by more than one core (engine), the working one and
others in development, chosen per machine on its Options page, so that a new core grows beside the one players use.

An interface module: no stamp hashes it (stamp_inputs.INTERFACE_MODULES). The cores are declared here and nowhere in the
machine's profile module, for the reason stamp_units.py gives for the boards: the profile module is a code input of the
machine, and `systems/__init__` is hashed by the values a profile resolves, so a core declared there would move the
working core's stamp at every edit of the core in development.

`CORES`: {machine: (Core, ...)}. The FIRST core is the machine's **primary** core: the one every game, report and request that
names no core is of, and the whole machine for the stamps (unit '', the seed and inputs it had before it declared
cores: declaring them moves none of its games). It never changes: the games made before the machine had cores name none, so
another first core would take them all for its own. Every other core is a stamp unit 'machine/<core id>'
(stamp_units.units, stamp_inputs.unit_owner): a file owned by that unit is in that core's stamps only, a file owned by
the machine is in every core's. A machine is cut by its sets (stamp_units.UNITS) or by its cores, never both.

The **default** core (`default`) is what a game never made is converted with when the player chose nothing: the primary, or the
one core that says `Core.default` (the Amigas' RR-Chips, 29 December 2026). It enters a run at its edges only (`apply_default`: the
window's queue and Reconvert, the command line), marked as not chosen (`UNCHOSEN`), and the batch then keeps the core of a game that
is there already (`made_with`): its quick states, its last session and its matches are that core's. A core the player chose always wins.

A request names a core only when it is not the primary (`resolve`), so a primary-core game keeps its request, its receipt
and its simulation identity byte for byte; another core's games have stamps, an identity and knowledge of their own. A
core that is not the primary sends no path, and reads the ones other players shared only when it says so (`Core.imported`); what
it learns stays in its own library folder (`library_root`). docs/NEW_MACHINE.md, « Adding a core », is the playbook.

**The command line needs no edit for a new core** (Arthur, 16 December 2026): declare it in `CORES` and nowhere else. The
`--core` and `--<machine>-core` flags, their help and refusals, `games`, the request, the identity and the recipe options all
read this module; never name a machine, a core id or a `backend` value in the command line's code.
`tests/test_machine_cores.py` (EveryCoreOnTheCommandLineTests) reaches every declared core, and one registered by the test.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import importlib

STATUSES = ('supported', 'experimental')
# The interface strings of the choice (i18n.STRINGS): its label and its tooltip. A core's own label is its name, never translated.
LABEL_KEY = 'option_core'
HINT_KEY = 'option_core_hint'
# The words after a core's name in the choice: an experimental core says so, the default is recommended once it is no longer one.
RECOMMENDED_KEY = 'option_core_recommended'
EXPERIMENTAL_KEY = 'option_core_experimental'
# A run's option: the machines given their default core with no choice of the player's (`apply_default`). The batch takes it out: no
# conversion and no request sees it.
UNCHOSEN = 'cores_unchosen'
# A machine whose cores differ in a way one line can say has a tooltip of its own instead of HINT_KEY.
HINTS = {'sms': 'option_core_hint_sega8', 'gg': 'option_core_hint_sega8', 'amiga': 'option_core_hint_amiga', 'a1200': 'option_core_hint_amiga'}


@dataclass(frozen=True)
class Core:
    """One core of a machine. `id`: lowercase letters, digits and '-' (it names the stamp unit and the option's value);
    `label`: its name as players read it, never translated: a core of our own starts with « RR- » (« RR-Banked »), a core
    from another project keeps its own name and says whose it is (« Functions (smsggrecomp, mstan) », Arthur's rule of 15
    December 2026); `origin`: '' for our own, else that project and its author as the label says them (« smsggrecomp, mstan »); `status`: 'supported' or 'experimental'; `developer_only`: offered
    only where this installation carries its files, as a developer-only machine (`available`, 'module:function' returning a
    bool); `sections`: the (CPU family, memory map) path sections it learns, some of the machine's own
    (`SystemProfile.path_spec.sections`); `upstreams`: the keys (upstreams.py) of the projects it is built from; `backend`: for
    a core that is a mode of the machine's own build, the value of the converter's `backend` argument it runs with (the Master
    System's « banked » and « functions »): a request that chooses no core takes the core of its `backend` setting, so the
    former switch and `--backend` keep their meaning; `converter`: 'module:function', for a core with a converter of its own: it
    receives the arguments of the profile's `convert`, and the batch's file as it is, before anything that `convert` does to open it;
    '' when the machine's converter makes this core's games too. A core that publishes no game yet ends its converter with an
    exception that has `nothing_published` true: the batch says its sentence and converts nothing again (batch.MEASURED). A game
    that the converter of a `developer_only` core returns all the same is never published (batch._Conversion.convert);
    `imported`: whether its converter reads the discoveries other players shared: they are then part of its request (freshness), and a failed
    conversion is made a second time without them; `refusal`: 'module:function', for a core that cannot run every game of its machine: it receives the
    machine's id, the game's file and its variant and answers why not, in words a player reads after « it » (« needs a Kickstart »), '' when it can.
    Such a game is converted with the primary core and its request is the primary's (`for_game`), so an export it already has stays
    as it is; `no_match`: why a game of this core plays no multiplayer match, '' when it does (compiled_games.no_session);
    `identity_labels`: ((name, words), ...), what its games' simulation identity holds that is no choice of the player's, and the words
    the room names it with when two games of this core differ by it (`identity_label`)."""
    id: str
    label: str
    status: str = 'supported'
    developer_only: bool = False
    sections: tuple = ()
    upstreams: tuple[str, ...] = ()
    available: str = ''
    backend: str = ''
    origin: str = ''
    converter: str = ''
    imported: bool = True
    refusal: str = ''
    no_match: str = ''
    default: bool = False       # what a game never made is converted with when nothing is chosen (`default`); one core at most, never the primary
    identity_labels: tuple[tuple[str, str], ...] = ()


# The Master System and the Game Gear (1.15.2, Arthur's decision of 15 December 2026): their two engines, built from one generator
# file (core.patched_generator_source: the pinned « functions » generator with our banked emitter appended). Banked is the
# primary core, the default since the « extended » switch; « functions » games have stamps of their own.
# « Functions » is kept as the reference engine and the example of a second core, experimental.
# The two modes of the Sega 8-bit build (Core.backend), as convert_sega8 takes them.
BANKED_MODE, FUNCTIONS_MODE = 'banked', 'functions'
SEGA8 = (Core('banked', 'RR-Banked', backend=BANKED_MODE),
         Core('functions', 'Functions (smsggrecomp, mstan)', status='experimental', backend=FUNCTIONS_MODE, origin='smsggrecomp, mstan',
              imported=False))          # systems.master_system.convert_checked sets them aside
# The PlayStation (22 December 2026, Arthur's word: start on mstan's PSXRecomp beside Beetle PSX): Beetle PSX stays the primary core and
# the only one offered. PSXRecomp is in development, developer only (psxr_engine.offered: a developer names a checkout), and publishes no
# game yet. A game is built by one of the two: Beetle PSX is GPL, PSXRecomp noncommercial.
PLAYSTATION = (Core('beetle', 'Beetle PSX (libretro)', origin='libretro', upstreams=('beetle-psx-libretro', 'Vulkan-Headers')),
               Core('psxrecomp', 'PSXRecomp (RetroPortingToolKit, mstan)', status='experimental', developer_only=True,
                    available='retrorecomp.psxr_engine:offered', upstreams=('psxrecomp',), origin='RetroPortingToolKit, mstan',
                    converter='retrorecomp.psxr_conversion:convert', imported=False,
                    identity_labels=(('psx_disc_records', 'Disc protection files (.sbi)'),)))
# The Amiga 500 (25 December 2026, proposed by Lorenzo Castelletta): vAmiga stays the primary core. RR-Chips is a machine of our own
# (native/amiga_chips), offered as experimental since 27 December 2026 and the default since the 29th (Arthur, both). Its converter is the machine's own conversion on our chips
# (amiga_chips_game), which compares each game with vAmiga: vAmiga is its upstream too. The games it cannot run stay vAmiga's (`refusal`).
AMIGA = (Core('vamiga', 'vAmiga (Dirk W. Hoffmann)', origin='Dirk W. Hoffmann'),
         Core('chips', 'RR-Chips', status='experimental', default=True, converter='retrorecomp.amiga_chips_game:convert', refusal='retrorecomp.amiga_chips_game:refusal'))
# The Amiga 1200 has the same two: one machine of ours, with Alice, Lisa and a 68EC020 in the place of the first chips. A switch of its own:
# `developer_only=True, available='retrorecomp.amiga_chips:offered'` here takes it from the players and leaves the Amiga 500's.
AMIGA_1200 = (AMIGA[0], replace(AMIGA[1], converter='retrorecomp.amiga_chips_game:convert_1200'))
CORES: dict[str, tuple[Core, ...]] = {'sms': SEGA8, 'gg': SEGA8, 'psx': PLAYSTATION, 'amiga': AMIGA, 'a1200': AMIGA_1200}


def cores(system: str) -> tuple[Core, ...]:
    """The cores one machine declares, the primary first; () for a machine of one core (every machine today)."""
    return CORES.get(system, ())


def primary(system: str) -> Core | None:
    """The machine's primary core, None for a machine that declares none."""
    declared = cores(system)
    return declared[0] if declared else None


def _function(place: str):
    """What a core names by 'module:function' (`available`, `converter`)."""
    module, _, function = place.partition(':')
    return getattr(importlib.import_module(module), function)


def default(system: str) -> Core | None:
    """The core a game never made is converted with when nothing is chosen (`Core.default`): the primary for a machine that says no
    other, or where this installation does not offer that one. None for a machine without cores."""
    return next((core for core in offered(system) if core.default), primary(system))


def _default_apart(system: str) -> bool:
    return default(system) != primary(system)


def apply_default(options: dict) -> dict:
    """`options` of a run with each machine's default core where they name none, its machine then in `UNCHOSEN`. Called where a player's
    run begins, after the options they saved and the ones they typed, never inside: there a request that names no core is the primary's."""
    for system in CORES:
        name = option_name(system)
        if _default_apart(system) and options.get(name) in (None, ''):
            options = {**options, name: default(system).id, UNCHOSEN: (*options.get(UNCHOSEN, ()), system)}
    return options


def made_with(system: str, report: dict | None, executables=()) -> Core | None:
    """The core of a game that is there already, from its report, else from the record its executable ends with (`executables`: its exes);
    the primary when neither names one. None when no game is there, or for a core this version no longer declares or offers."""
    if not report:
        there = [path for path in executables if path.is_file()]
        if not there:
            return None
        from .compiled_games import trailer_record
        report = next(filter(None, map(trailer_record, there)), {})
    core = core_of_report(system, report)
    return core if core in offered(system) else None


def saved_change(system: str, saved: dict, shown) -> dict:
    """What an Options save writes of the « Core » shown. The page shows the default to a player who chose nothing, and saving it unchanged
    is no choice: the games they have would then all be made again with another core. A machine whose default is its primary writes
    what is shown, as before."""
    name, value = option_name(system), next((core.id for core in offered(system) if core.id == str(shown)), None)
    if _default_apart(system) and value == default(system).id and usable(saved).get(name) in (None, ''):
        value = None
        if saved.get(name) in (None, ''):
            return {}
    return {name: value}


def is_available(core: Core) -> bool:
    """True when this installation may offer the core: always, unless it is developer only and its files are absent."""
    if not core.developer_only:
        return True
    if not core.available:
        return False
    try:
        return bool(_function(core.available)())
    except Exception as error:   # a broken check offers nothing, never a crash of the Options page
        from .game_logs import swallowed
        swallowed('core availability', error, ImportError)
        return False


def offered(system: str) -> tuple[Core, ...]:
    """The cores the player may choose on this installation: the primary always, the others when available."""
    declared = cores(system)
    return declared[:1] + tuple(core for core in declared[1:] if is_available(core))


def named(system: str, text: str) -> Core | None:
    """The offered core a player names, by its id or by its name as the window shows it, in any case (a foreign core's name
    also without its « (origin) »); None when the machine offers no core of that name."""
    wanted = str(text).strip().casefold()
    for core in offered(system):
        name = core.label.casefold()
        names = {core.id.casefold(), name, name.removesuffix(f' ({core.origin.casefold()})')}
        if wanted in names:
            return core
    return None


def option_name(system: str) -> str:
    """The preference that holds a machine's chosen core: one name per machine, so that the choices never mix."""
    return f'{system}_core'


def option_names() -> frozenset:
    """Every machine's core preference."""
    return frozenset(option_name(system) for system in CORES)


def identity_label(name: str) -> str | None:
    """The words of what a core adds to its games' identity (`Core.identity_labels`), None for anything else."""
    return next((words for declared in CORES.values() for core in declared for held, words in core.identity_labels if held == name), None)


def option_key(profile):
    """The « Core » choice of a machine's Options page, an OptionKey built here (never in the profile, see the module's
    docstring); None when fewer than two cores are offered on this installation."""
    choices = offered(profile.id)
    if len(choices) < 2:
        return None
    from .systems import OptionKey
    # No default: a request that names no core takes the one of its `backend` setting, else the primary (`chosen`), and a player who chose none
    # the machine's default (`apply_default`).
    return OptionKey(option_name(profile.id), kind='choice', label=LABEL_KEY, hint=HINTS.get(profile.id, HINT_KEY),
                     choices=tuple(core.id for core in choices), default=None, changes_run=True)


def option_keys(profile) -> tuple:
    """A machine's options as its pages and the command line list them: the profile's own, then the « Core » choice when it has one."""
    key = option_key(profile)
    return profile.option_keys + ((key,) if key is not None else ())


def by_backend(system: str, backend: str) -> Core | None:
    """The core of a machine that runs a mode of its build (`Core.backend`), None when none does."""
    return next((core for core in cores(system) if core.backend and core.backend == backend), None)


def former_backend(preferences: dict) -> str:
    """The `backend` setting of a run that names none, as the window passes it: the value of the former Options checkbox of the
    machines whose cores are modes of their build, which chooses the core of a player who never chose one."""
    from .i18n import extended_default
    recommended, other = (core.backend for core in SEGA8)
    return recommended if extended_default(preferences) else other


def unavailable_choices(preferences: dict) -> dict:
    """{system: saved value} of the saved « Core » choices this installation cannot convert with: a core this version no longer
    declares, or one not offered here."""
    found = {}
    for system in CORES:
        value = (preferences or {}).get(option_name(system))
        if value not in (None, '') and str(value) not in {core.id for core in offered(system)}:
            found[system] = value
    return found


def usable(preferences: dict) -> dict:
    """The saved preferences as a conversion reads them: an unavailable « Core » choice is the machine's primary core, never a
    refusal (the former switch does not speak for a player who chose a core); no choice at all where the default is another. The file is left as it is: the next Options save
    writes what is returned here. Only for saved preferences; what a command names is still refused (`chosen`, `named`)."""
    stale = unavailable_choices(preferences)
    if not stale:
        return preferences
    return {**preferences, **{option_name(system): None if _default_apart(system) else primary(system).id for system in stale}}


def fallbacks(preferences: dict, systems=None) -> dict:
    """{the core used instead: the names of the machines} for the unavailable saved choices, of `systems` only when given: what
    the player is told."""
    from .systems import get_profile
    told = {}
    for system in unavailable_choices(preferences):
        if systems is None or system in systems:
            told.setdefault(default(system).label, []).append(get_profile(system).name)
    return {core: ', '.join(names) for core, names in told.items()}


def label(system: str, core_id: str, tr=None) -> str:
    """A core's name as players read it, '' for a core the machine does not declare. With `tr` (an interface key to its words),
    followed by « experimental » for an experimental one and « recommended » for the default core that is not."""
    core = next((core for core in cores(system) if core.id == core_id), None)
    if core is None:
        return ''
    first = core == primary(system)         # its status is its machine's, which its page says
    note = (EXPERIMENTAL_KEY if core.status == 'experimental' and not first else RECOMMENDED_KEY if core == default(system) else '')
    return f'{core.label} · {tr(note)}' if tr and note else core.label


def short_name(core: Core | None) -> str:
    """A core's name in a row of the window: its label without whose it is."""
    return core.label.removesuffix(f' ({core.origin})') if core is not None else ''


def told_core(system: str, report) -> str:
    """The core a row names for a finished game, from its report: the one that is not the machine's primary, and the primary when it took
    the place of the chosen one (`core_instead`, `for_game`); '' for every other game."""
    if not isinstance(report, dict) or not cores(system):
        return ''
    core = core_of_report(system, report)
    return short_name(core) if core is not None and (core != primary(system) or report.get('core_instead')) else ''


def chosen(system: str, options: dict) -> Core | None:
    """The core a request converts with: the one its options name, else the core of its `backend` setting (`Core.backend`),
    else the primary (None for a machine without cores). A core the machine does not declare, or one this installation does
    not offer, is refused (ValueError)."""
    declared = cores(system)
    if not declared:
        return None
    value = (options or {}).get(option_name(system))
    if value in (None, ''):
        legacy = (options or {}).get('backend')
        return next((core for core in offered(system) if legacy and core.backend == legacy), declared[0])
    core = next((core for core in declared if core.id == str(value)), None)
    if core is None:
        raise ValueError(f'{system}: no core « {value} » (retrorecomp/machine_cores.py)')
    if core not in offered(system):
        raise ValueError(f'{system}: the core « {core.label} » is not offered on this installation')
    return core


def converter(core: Core | None, profile):
    """What makes a game with `core`: the core's own converter, else the machine's (`SystemProfile.convert`)."""
    if core is None or not core.converter:
        return profile.convert
    return _function(core.converter)


def reads_imported(system: str, options: dict) -> bool:
    """Whether the conversion these options ask for reads the discoveries other players shared (`Core.imported`)."""
    try:
        core = chosen(system, options)
    except ValueError:
        return True         # a refused choice: the conversion says so itself
    return core is None or core.imported


def resolve(system: str, settings: dict) -> Core | None:
    """Make a request's settings name this machine's core as the stamps expect, in place: every other machine's core
    preference is dropped, and this one's is kept only for a core that is not the primary (a primary-core request is today's,
    key for key); `backend` is dropped for a machine none of whose cores is a mode of its build. Returns the chosen core (None for a machine without cores)."""
    own = option_name(system)
    for name in option_names() - {own}:
        settings.pop(name, None)
    core = chosen(system, settings)
    if core is None or core == primary(system):
        settings.pop(own, None)
    else:
        settings[own] = core.id
    # A core that is a mode of the machine's build tells its converter which mode. A primary-core request with no `backend`
    # keeps none (the converter's default), so that its request is today's.
    if core is not None and core.backend and (core != primary(system) or settings.get('backend') is not None):
        settings['backend'] = core.backend
    # The global `backend` setting is a mode of the Master System / Game Gear build only: a machine with no core that is such a
    # mode never reads it, so it stays out of that machine's request (1.15.2; before, it was in every machine's game part).
    if not any(declared.backend for declared in cores(system)):
        settings.pop('backend', None)
    return core


def for_game(system: str, settings: dict, path, variant: str = '') -> tuple[Core | None, str]:
    """(the core one game is converted with, why it is not the chosen one or ''), its request's settings made to name it (`resolve`):
    the chosen core, or the primary for a game that core cannot run (`Core.refusal`). Decided before anything is converted."""
    core = resolve(system, settings)
    if core is None or not core.refusal:
        return core, ''
    reason = _function(core.refusal)(system, path, variant)
    if not reason:
        return core, ''
    first = primary(system)
    settings.pop(option_name(system), None)
    if core.backend:
        settings['backend'] = first.backend
    return first, f'{core.label} cannot run this game: it {reason}. It is converted with {first.label}.'


def unit(system: str, settings: dict) -> str:
    """The stamp unit of a request: '' for the primary core (and for a machine without cores), else the core's id."""
    core = chosen(system, settings)
    return '' if core is None or core == primary(system) else core.id


def unit_of_report(system: str, report: dict) -> str:
    """The stamp unit of a finished conversion, from the `core` its report names ('' when it names none or the primary)."""
    name = report.get('core') if isinstance(report, dict) else None
    core = next((core for core in cores(system) if core.id == name), None)
    return '' if core is None or core == primary(system) else core.id


def core_of_report(system: str, report: dict) -> Core | None:
    """The core a finished conversion was built with; None for a machine without cores, and for a report that names a core
    (or, in 1.15.1 or before, only its mode, `backend`) the machine no longer declares: an unknown core, never the primary.
    A report rebuilt from the executable alone names none: the executable's own identity record does (`simulation_identity.options`)."""
    declared = cores(system)
    if not declared:
        return None
    name = report.get('core')
    if not isinstance(name, str):
        identity = report.get('simulation_identity')
        options = identity.get('options') if isinstance(identity, dict) else None
        name = options.get(option_name(system)) if isinstance(options, dict) else None
    if isinstance(name, str):
        return next((core for core in declared if core.id == name), None)
    mode = report.get('backend')
    if isinstance(mode, str) and mode and any(core.backend for core in declared):
        return by_backend(system, mode)
    return declared[0]


def unknown_core(system: str, report: dict) -> bool:
    """Whether a finished conversion was built with a core this version no longer declares."""
    return bool(cores(system)) and core_of_report(system, report) is None


def foreign_upstreams(system: str, unit: str = '') -> frozenset:
    """The upstream keys (upstreams.py) the other cores of a machine declare and the core of `unit` ('' the primary) does not:
    its simulation identity leaves their pins out."""
    declared = cores(system)
    if not declared:
        return frozenset()
    own = next((core for core in declared if core.id == unit), None) if unit else declared[0]
    mine = set(own.upstreams if own else ())
    return frozenset(key for core in declared if core is not own for key in core.upstreams if key not in mine)


def library_root(system: str, core: Core | None):
    """Where a core's learned paths are kept: the machine's library folder for the primary core, a folder of its own below
    it for any other, so that two cores never read each other's observations."""
    from .library import library_root as machine_root
    root = machine_root(system)
    return root if core is None or core == primary(system) else root / f'core-{core.id}'
