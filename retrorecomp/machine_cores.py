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
one core that says `Core.default` (the Amigas' RR-Chips, 29 December 2026). To choose nothing is the first row of the page, « Automatic »
(`AUTOMATIC`; Arthur, 29 December 2026), for every machine with several cores. The default enters a run at its edges only (`apply_default`: the
window's queue and Reconvert, the command line), marked as not chosen (`UNCHOSEN`), and the batch then keeps the core of a game that
is there already (`made_with`): its quick states, its last session and its matches are that core's. A core the player chose by its name always
wins, in Options for the whole machine or for one game (« Reconvert with… », `offers`).

A request names a core only when it is not the primary (`resolve`), so a primary-core game keeps its request, its receipt
and its simulation identity byte for byte; another core's games have stamps, an identity and knowledge of their own. A
core that is not the primary sends no path, and reads the ones other players shared only when it says so (`Core.imported`); what
it learns stays in its own library folder (`library_root`). docs/NEW_MACHINE.md, « Adding a core », is the playbook.

**The command line needs no edit for a new core** (Arthur, 16 December 2026): declare it in `CORES` and nowhere else. The
`--core` and `--<machine>-core` flags, their help and refusals, `games`, the request, the identity and the recipe options all
read this module; never name a machine, a core id or a `backend` value in the command line's code.
`tests/test_machine_cores.py` (EveryCoreOnTheCommandLineTests) reaches every declared core, and one registered by the test.

`ONE_CORE` names the core of every other machine (31 December 2026), for display alone: the « Core » column, the card, `games`. A machine is in
`CORES` or there, never in both nor in neither (tests/test_core_names.py); `cores` stays () for it, so nothing else knows it has a record.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import importlib

STATUSES = ('supported', 'experimental')
# The interface strings of the choice (i18n.STRINGS): its label and its tooltip (`hint_words`). A core's own label is its name, never translated.
LABEL_KEY = 'option_core'
HINT_KEY, HINT_CORE_KEY, HINT_NAMED_KEY = 'option_core_hint', 'option_core_hint_core', 'option_core_hint_named'
AUTOMATIC_KEY = 'option_core_automatic'
# The words after a name in the choice: « Automatic » is recommended, and an experimental core that is not the default says so. Never both.
RECOMMENDED_KEY = 'option_core_recommended'
EXPERIMENTAL_KEY = 'option_core_experimental'
# « Automatic », no core chosen: the value the page shows and the word the command line takes. No core has this id, and it is never saved: a
# player who chose nothing has no value.
AUTOMATIC = 'automatic'
# A run's option: the machines given their default core with no choice of the player's (`apply_default`). The batch takes it out: no
# conversion and no request sees it.
UNCHOSEN = 'cores_unchosen'
# A preference, 1 once this page of Options was saved: from then on a saved core is one the player named. Before it, every save wrote the core
# shown, chosen or not (`usable`), and a former switch spoke for a player who had none (`former_backend`).
REVISION = 'core_choice_revision'


@dataclass(frozen=True)
class Core:
    """One core of a machine. `id`: lowercase letters, digits and '-' (it names the stamp unit and the option's value);
    `label`: its name as players read it, never translated: a core of our own starts with « RR- » (« RR-Banked »), a core
    from another project keeps its own name and says whose it is (« Functions (smsggrecomp, mstan) », Arthur's rule of 15
    December 2026); `origin`: '' for our own, else that project and its author as the label says them (« smsggrecomp, mstan »); `status`: 'supported' or 'experimental'; `developer_only`: offered
    only where this installation carries its files, as a developer-only machine; `available`: 'module:function' returning whether this
    installation can offer the core, for a developer's core and for any other that some systems do not have (one built on Windows only); `unavailable`: 'module:function' returning why, a sentence a player reads when they
    ask for such a core all the same (`why_unavailable`), never for a developer's; `sections`: the (CPU family, memory map) path sections it learns, some of the machine's own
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
    as it is; `no_match`: why a game of this core plays no multiplayer match, '' when it does (no_session);
    `identity_labels`: ((name, words), ...), what its games' simulation identity holds that is no choice of the player's, and the words
    the room names it with when two games of this core differ by it (`identity_label`);
    `parts`: for a core of our own, whose work is in it besides ours (`OneCore.parts`);
    `about` and `made_of`: interface keys, what the core is in a few words, after its name in the tooltip (« our own chips, by … ») and on the card of
    « Reconvert with… » (« our own chips »), '' for nothing;
    `quick_states`, `own_saves`, `own_session`: what a game keeps when its core changes, said on that card (`change_words`): whether this core's games
    have quick states; whether they keep the game's saves in a place of their own, that the machine's other cores do not read (`carry_saves`,
    below); whether a game
    of this core and one of another set each other's last session aside, or keep one each: it does not follow the change;
    `carry_saves`: 'module:function', named by one core for all of its machine's, where they keep saves apart. The batch calls it once a game is
    delivered, or found up to date, and never while the game is open, for it may still save (batch._Conversion.carry_saves): `function(folder, title, sha256, core_id)`, the folder the game's file is in, its title, its
    original's SHA-256 and the id of the core it has now, and logs the sentence it returns ('' for nothing done). The newest saves go on with `core_id`
    (title_saves.newest, the one rule). Its duties: it deletes nothing, writes over nothing (the save that was there gets a dated name) and does not change the one it copies; it writes under a temporary name
    in the same folder, then renames, so that a stop halfway leaves no save that looks whole; and what it cannot do it says in its sentence, since the game is delivered already."""
    id: str
    label: str
    status: str = 'supported'
    developer_only: bool = False
    sections: tuple = ()
    upstreams: tuple[str, ...] = ()
    available: str = ''
    unavailable: str = ''
    backend: str = ''
    origin: str = ''
    converter: str = ''
    imported: bool = True
    refusal: str = ''
    no_match: str = ''
    default: bool = False       # what a game never made is converted with when nothing is chosen (`default`); one core at most, never the primary
    identity_labels: tuple[tuple[str, str], ...] = ()
    about: str = ''
    made_of: str = ''
    parts: tuple[str, ...] = ()
    quick_states: bool = True
    own_saves: bool = False
    carry_saves: str = ''
    own_session: bool = False


# Whose work is in the cores of our own, as their credit says it: the project, and its author where its name does not say who that is. The engines and
# chips of upstreams.py and of the notices a game carries; no BIOS, disc reader or build tool. A part of a part (m68k-recomp-core in segagenesisrecomp,
# z80-recomp-core in smsggrecomp, both mstan's) is said by the whole.
SMSGGRECOMP, SEGAGENESISRECOMP = 'smsggrecomp (mstan)', 'segagenesisrecomp (mstan)'
MUSASHI, Z80 = 'Musashi (Karl Stenerud)', 'z80 (superzazu)'         # the two processors of Geolith's copy; the Master System's chain has the second too
YMFM, MAME = 'ymfm (Aaron Giles)', 'MAME'

# The Master System and the Game Gear (1.15.2, Arthur's decision of 15 December 2026): their two engines, built from one generator
# file (core.patched_generator_source: the pinned « functions » generator with our banked emitter appended). Banked is the
# primary core, the default since the « extended » switch; « functions » games have stamps of their own.
# « Functions » is kept as the reference engine and the example of a second core, experimental.
# The two modes of the Sega 8-bit build (Core.backend), as convert_sega8 takes them.
BANKED_MODE, FUNCTIONS_MODE = 'banked', 'functions'
SEGA8 = (Core('banked', 'RR-Banked', backend=BANKED_MODE, about='core_about_banked', parts=(SMSGGRECOMP, Z80)),
         Core('functions', 'Functions (smsggrecomp, mstan)', status='experimental', backend=FUNCTIONS_MODE, origin='smsggrecomp, mstan',
              about='core_about_functions', quick_states=False,         # sega8_conversion's `game_states`: the banked engine alone serves a state
              imported=False))          # systems.master_system.convert_checked sets them aside
# The PlayStation (22 December 2026, Arthur's word: start on mstan's PSXRecomp beside Beetle PSX): Beetle PSX stays the primary core and
# the one « Automatic » gives. PSXRecomp is offered beside it as experimental, on Windows (psxr_engine.offered); psxr_gate.py is the other half of the switch.
# A game is built by one of the two: Beetle PSX is GPL, PSXRecomp noncommercial.
PLAYSTATION = (Core('beetle', 'Beetle PSX (libretro)', origin='libretro', upstreams=('beetle-psx-libretro', 'Vulkan-Headers')),
               Core('psxrecomp', 'PSXRecomp (RetroPortingToolKit, mstan)', status='experimental',
                    available='retrorecomp.psxr_engine:offered', unavailable='retrorecomp.psxr_engine:unavailable',
                    refusal='retrorecomp.psxr_conversion:refusal',         # the games played with a light gun alone
                    upstreams=('psxrecomp',), origin='RetroPortingToolKit, mstan',
                    converter='retrorecomp.psxr_conversion:convert', imported=False, own_saves=True,       # datas/psxrecomp/saves (psxr_main.c)
                    carry_saves='retrorecomp.psxr_cards:carry',
                    identity_labels=(('psx_disc_records', 'Disc protection files (.sbi)'),)))
# The Amiga 500 (25 December 2026, proposed by sanviler): vAmiga stays the primary core. RR-Chips is a machine of our own
# (native/amiga_chips), offered since 27 December 2026, the default and supported since the 29th (Arthur). Its converter is the machine's own conversion on our chips
# (amiga_chips_game), which compares each game with vAmiga: vAmiga is its upstream too. The games it cannot run stay vAmiga's (`refusal`).
AMIGA = (Core('vamiga', 'vAmiga (Dirk W. Hoffmann)', origin='Dirk W. Hoffmann', about='core_about_vamiga'),
         Core('chips', 'RR-Chips', default=True, about='core_about_chips', made_of='core_made_of_chips', parts=('Moira (Dirk W. Hoffmann)',),
              own_session=True,         # amiga_two_cores.h
              converter='retrorecomp.amiga_chips_game:convert', refusal='retrorecomp.amiga_chips_game:refusal'))
# The Amiga 1200 has the same two: one machine of ours, with Alice, Lisa and a 68EC020 in the place of the first chips. A switch of its own:
# `developer_only=True, available='retrorecomp.amiga_chips:offered'` here takes it from the players and leaves the Amiga 500's.
AMIGA_1200 = (AMIGA[0], replace(AMIGA[1], converter='retrorecomp.amiga_chips_game:convert_1200'))
# The Amiga CD32 and the CDTV (30 December 2026): vAmiga stays the primary core and the one « Automatic » gives. RR-Chips, the chips of our Amiga 1200 and Amiga 500 with
# the console's own board, is the second choice. Both keep a game's saves in the same file.
CD32 = (AMIGA[0],
        Core('chips', 'RR-Chips', status='experimental', about='core_about_chips', made_of='core_made_of_chips', imported=False,
             parts=('Moira (Dirk W. Hoffmann)', 'CopperScreen (ilehtoranta)'),
             own_session=True,          # a state file each, and the row of « Resume last session » goes by its name
             converter='retrorecomp.amiga_cd32_chips:convert'))
CDTV = (CD32[0], replace(CD32[1], converter='retrorecomp.amiga_cd32_chips:convert_cdtv',
                         parts=(*CD32[1].parts, MAME)))
CORES: dict[str, tuple[Core, ...]] = {'sms': SEGA8, 'gg': SEGA8, 'psx': PLAYSTATION, 'amiga': AMIGA, 'a1200': AMIGA_1200, 'cd32': CD32, 'cdtv': CDTV}


@dataclass(frozen=True)
class OneCore:
    """The core of a machine that has one, for display alone. `label`, `origin`: as a `Core`'s, « RR-<name> » and '' for our own, else the project's own name
    and whose it is; a project known by its name alone (Hatari, ScummVM) is its own `origin`. `parts`: for our own, whose work is in it besides ours."""
    label: str
    origin: str = ''
    parts: tuple[str, ...] = ()


# A 68000 board of ours: the native 68000 and its fallback, the Z80 of the sound where there is one, the FM chip, the board after MAME's driver.
BOARD = (SEGAGENESISRECOMP, MUSASHI, Z80, YMFM, MAME)
ARCADE = OneCore('RR-Arcade', parts=BOARD)
COMBO = OneCore('RR-Combo', parts=BOARD)
MICRO = OneCore('RR-Micro', parts=(SMSGGRECOMP, Z80))
MSX = OneCore('RR-Micro', parts=(SMSGGRECOMP, Z80, 'emu2413 (Mitsutaka Okazaki)'))
GB_RECOMPILED = OneCore('gb-recompiled (arcanite24)', 'arcanite24')
PCENGINERECOMP = OneCore('pcenginerecomp (rages4calm)', 'rages4calm')
ONE_CORE: dict[str, OneCore] = {
    'nes': OneCore('nesrecomp (mstan)', 'mstan'),
    'md': OneCore('segagenesisrecomp (mstan)', 'mstan'),
    'megacd': OneCore('segacdrecomp (mstan)', 'mstan'),
    'gba': OneCore('gbarecomp (mstan)', 'mstan'),
    'saturn': OneCore('saturnllr (mstan)', 'mstan'),
    'snes': OneCore('snesrecomp (RetroPortingToolKit)', 'RetroPortingToolKit'),
    'gb': GB_RECOMPILED, 'gbc': GB_RECOMPILED,
    'pce': PCENGINERECOMP, 'pcecd': PCENGINERECOMP,
    'ng': OneCore('Geolith (Rupert Carmichael)', 'Rupert Carmichael'),          # its author (licenses/geolith.md); libretro keeps the port we pin
    'cdi': OneCore('cdiPC (vs-sr-dev)', 'vs-sr-dev'),
    'x68': OneCore('px68k (hissorii)', 'hissorii'),
    'atarist': OneCore('Hatari', 'Hatari'),
    'n64': OneCore('Mupen64Plus-Next (libretro)', 'libretro'),
    'c64': OneCore('VirtualC64 (Dirk W. Hoffmann)', 'Dirk W. Hoffmann'),
    'scummvm': OneCore('ScummVM', 'ScummVM'),
    'gnw': OneCore('gw-libretro (leiradel)', 'leiradel'),
    'konami': ARCADE, 'gx400': ARCADE, 'sys16': ARCADE, 'sys18': ARCADE, 'xboard': ARCADE, 'yboard': ARCADE,
    'sys24': replace(ARCADE, parts=(SEGAGENESISRECOMP, MUSASHI, YMFM, MAME)),          # two 68000, no Z80
    'sys32': replace(ARCADE, parts=(Z80, YMFM, MAME)),                                 # a V60, MAME's
    'mitchell': replace(ARCADE, parts=(Z80, YMFM, MAME)),                              # one Z80
    'cps1': COMBO, 'cps2': COMBO,
    'msx': MSX, 'msx2': MSX, 'msx2plus': MSX,
    'zxs': MICRO, 'cpc': MICRO, 'coleco': MICRO, 'sg1000': MICRO,
    's32x': OneCore('RR-Twin', parts=(SEGAGENESISRECOMP, 'sh2-recomp-core (mstan)', 'ares', MAME, 'ChaotixRecompiled (YuutaTsubasa)')),
}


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


def apply_default(options: dict) -> dict:
    """`options` of a run with each machine's default core where they name none, or say `AUTOMATIC`: its machine is then in `UNCHOSEN`. Called
    where a player's run begins, after the options they saved and the ones they typed, never inside: there a request that names no core is the
    primary's. A `backend` that says another core than the default is a choice (`former_backend`, `--backend`), left as it is, but for `AUTOMATIC`.
    A machine that offers one core here has nothing to choose."""
    for system in CORES:
        name = option_name(system)
        value = options.get(name)
        if len(offered(system)) < 2:
            if value == AUTOMATIC:
                options = {**options, name: None}
            continue
        if value in (None, ''):
            said = by_backend(system, options.get('backend') or '')
            if said is not None and said != default(system):
                continue
        elif value != AUTOMATIC:
            continue
        options = {**options, name: default(system).id, UNCHOSEN: (*options.get(UNCHOSEN, ()), system)}
    return options


def choose(options: dict, system: str, core_id: str) -> dict:
    """`options` of a run with a core named for one machine: a choice, whatever Options say."""
    return {**options, option_name(system): core_id, UNCHOSEN: tuple(other for other in options.get(UNCHOSEN, ()) if other != system)}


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


def shown_choice(system: str, preferences: dict) -> str:
    """The value the page's « Core » shows for the saved preferences: a core's id, or `AUTOMATIC`."""
    preferences = usable(preferences)
    value = preferences.get(option_name(system))
    if value in (None, ''):
        said = by_backend(system, former_backend(preferences))
        value = said.id if said is not None and said != default(system) else AUTOMATIC
    return str(value)


def saved_change(system: str, shown) -> dict:
    """What an Options save writes of the « Core » shown: the core the player named, nothing for « Automatic ». The page writes `REVISION` beside."""
    return {option_name(system): next((core.id for core in offered(system) if core.id == str(shown)), None)}


def is_available(core: Core) -> bool:
    """True when this installation may offer the core: what its `available` says; without one, always, unless it is developer only."""
    if not core.available:
        return not core.developer_only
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


def why_unavailable(core: Core) -> str:
    """Why a declared core is not offered here, in its own words (`Core.unavailable`); '' when it says nothing, and for a developer's core, which no
    player is told of."""
    return '' if core.developer_only or not core.unavailable or is_available(core) else str(_function(core.unavailable)())


def named(system: str, text: str) -> Core | None:
    """The offered core a player names, by its id or by its name as the window shows it, in any case (a foreign core's name
    also without its « (origin) »); None when the machine offers no core of that name, « Automatic » included (`AUTOMATIC`)."""
    return _of_name(offered(system), text)


def refused_name(system: str, text: str) -> str:
    """Why the core a player names is not offered here, '' when there is no such core or it says nothing (`why_unavailable`)."""
    core = _of_name(cores(system), text)
    return why_unavailable(core) if core is not None else ''


def _of_name(listed, text: str) -> Core | None:
    wanted = str(text).strip().casefold()
    for core in listed:
        name = core.label.casefold()
        if wanted in {core.id.casefold(), name, name.removesuffix(f' ({core.origin.casefold()})')}:
            return core
    return None


def named_choice(system: str, text: str) -> str | None:
    """What a player names for a machine's « Core » on the command line: a core's id (`named`), or `AUTOMATIC`; None for neither."""
    core = named(system, text)
    return core.id if core is not None else AUTOMATIC if str(text).strip().casefold() == AUTOMATIC else None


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
    return OptionKey(option_name(profile.id), kind='choice', label=LABEL_KEY, hint=HINT_KEY,
                     choices=(AUTOMATIC, *(core.id for core in choices)), default=None, changes_run=True)


def option_keys(profile) -> tuple:
    """A machine's options as its pages and the command line list them: the profile's own, then the « Core » choice when it has one."""
    key = option_key(profile)
    return profile.option_keys + ((key,) if key is not None else ())


def by_backend(system: str, backend: str) -> Core | None:
    """The core of a machine that runs a mode of its build (`Core.backend`), None when none does."""
    return next((core for core in cores(system) if core.backend and core.backend == backend), None)


def former_backend(preferences: dict) -> str:
    """The `backend` setting of a run that names none, as the window passes it: the value of the former Options checkbox of the
    machines whose cores are modes of their build, which chooses the core of a player who never saw the choice. Once the page of
    « Automatic » was saved (`REVISION`), it says nothing any more: no core named is « Automatic »."""
    from .i18n import extended_default
    recommended, other = (core.backend for core in SEGA8)
    if (preferences or {}).get(REVISION) == 1:
        return recommended
    return recommended if extended_default(preferences) else other


def unavailable_choices(preferences: dict) -> dict:
    """{system: saved value} of the saved « Core » choices this installation cannot convert with: a core this version no longer
    declares, or one not offered here."""
    found = {}
    for system in CORES:
        value = (preferences or {}).get(option_name(system))
        if value not in (None, '', AUTOMATIC) and str(value) not in {core.id for core in offered(system)}:
            found[system] = value
    return found


def usable(preferences: dict) -> dict:
    """The saved preferences as a conversion reads them: an unavailable « Core » choice is no choice, never a refusal, and neither is the core
    every save wrote before `REVISION`: the primary, for a machine whose default it still is. A core saved for a machine whose default is another
    was named by the player, who keeps it. Where the former switch would then speak for them, though they had a core, the primary is named.
    The file is left as it is: the next Options save writes what is returned here. Only for saved preferences; what a command names is still
    refused (`chosen`, `named`)."""
    dropped = set(unavailable_choices(preferences))
    if (preferences or {}).get(REVISION) != 1:
        dropped.update(system for system in CORES if default(system) == primary(system)
                       and (preferences or {}).get(option_name(system)) == primary(system).id)
    changed = {}
    for system in dropped:
        said = by_backend(system, former_backend(preferences))
        changed[option_name(system)] = None if said is None or said == default(system) else primary(system).id
    if all(preferences.get(name) == value for name, value in changed.items()):
        return preferences
    return {**preferences, **changed}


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
    followed by « experimental » where it says so (`told_experimental`); `AUTOMATIC` is « Automatic · recommended »."""
    if core_id == AUTOMATIC and tr:
        return f'{tr(AUTOMATIC_KEY)} · {tr(RECOMMENDED_KEY)}'
    core = next((core for core in cores(system) if core.id == core_id), None)
    if core is None:
        return ''
    return f'{core.label} · {tr(EXPERIMENTAL_KEY)}' if tr and told_experimental(system, core) else core.label


def told_experimental(system: str, core: Core) -> bool:
    """Whether a list says « experimental » after this core's name: not of the primary, whose status is its machine's (its page says it), nor of
    the default, which every new game gets: « Automatic · recommended » is that core."""
    return core.status == 'experimental' and core not in (primary(system), default(system))


def hint_words(system: str, tr) -> str:
    """The tooltip of a machine's « Core »: what « Automatic » does, each core in a few words (`Core.about`), the default first, and what naming one
    does. The names are the records'; `tr`: an interface key and its fields to words."""
    first = default(system)
    listed = sorted(offered(system), key=lambda core: core != first)
    return _sentences([tr(HINT_KEY, core=short_name(first)),
                       *(tr(HINT_CORE_KEY, core=short_name(core), about=tr(core.about)) for core in listed if core.about), tr(HINT_NAMED_KEY)])


def _sentences(sentences) -> str:
    """Sentences one after the other: a space between two, none after a full stop that brings its own (Japanese, Chinese)."""
    text = ''
    for sentence in filter(None, sentences):
        text += sentence if not text or text.endswith('。') else ' ' + sentence
    return text


def offers(system: str, now: Core | None, refused) -> tuple[Core, ...]:
    """The cores one game may be made again with (« Reconvert with… »): the others this installation offers that can make it. `now`: the core it
    was made with (`made_with`), None: nothing to offer. `refused`: a core to why it cannot make this game, '' when it can (`refusal`)."""
    if now is None:
        return ()
    return tuple(core for core in offered(system) if core != now and not refused(core))


def refusal(core: Core, system: str, path, variant: str = '') -> str:
    """Why a core cannot make a game, in words after « it », '' when it can or refuses none (`Core.refusal`)."""
    return _function(core.refusal)(system, path, variant) if core.refusal else ''


def change_words(now: Core, to: Core, tr, match: bool = True) -> str:
    """The card's words before a game made with `now` is made again with `to`: only what is true of these two cores (`quick_states`, `own_saves`,
    `own_session`). `match`: the game plays matches over the network. A developer-only core makes no game (batch.convert_unpublished): it says so alone."""
    name = short_name(to)
    if to.developer_only:
        return tr('core_change_measured', core=name)
    made = tr('core_change_made_of', core=name, about=tr(to.made_of)) if to.made_of else tr('core_change_made', core=name)
    same_saves, both_states = not (now.own_saves or to.own_saves), now.quick_states and to.quick_states
    kept = [tr('core_change_saves_stay') if same_saves else tr('core_change_own_all' if both_states else 'core_change_own_saves')]
    if not same_saves and (now.carry_saves or to.carry_saves):
        kept.insert(0, tr('core_change_saves_copied', core=name))
    if both_states and same_saves:
        kept.append(tr('core_change_own_states'))
    elif not to.quick_states:
        kept.append(tr('core_change_no_states', core=name))
    if now.own_session or to.own_session:
        kept.append(tr('core_change_session'))
    return _sentences([made, tr('core_change_match') if match and not to.no_match else '']) + '\n\n' + _sentences(kept)


def short_name(core: Core | OneCore | None) -> str:
    """A core's name in a row of the window: its label without whose it is."""
    return core.label.removesuffix(f' ({core.origin})') if core is not None else ''


def told_core(system: str, report) -> str:
    """The core a row names for a finished game, from its report: the one that is not the machine's primary, and the primary when it took
    the place of the chosen one (`core_instead`, `for_game`); '' for every other game."""
    if not isinstance(report, dict) or not cores(system):
        return ''
    core = core_of_report(system, report)
    return short_name(core) if core is not None and (core != primary(system) or report.get('core_instead')) else ''


# What a list says for a game whose core is not known: a report that names a core this version does not declare, or that cannot be read.
NOT_KNOWN = '—'


def row_core(system: str, report) -> str:
    """`told_core` for the row of a compiled game, and `NOT_KNOWN` where the report does not say which of the machine's cores it is:
    '' is then the primary alone, or the one core of its machine (`ONE_CORE`), unless the report names one: a later version's."""
    if not cores(system):
        return NOT_KNOWN if _names_a_core(system, report) else ''
    if not isinstance(report, dict) or not report or unknown_core(system, report):
        return NOT_KNOWN
    return told_core(system, report)


def _names_a_core(system: str, report) -> bool:
    """Whether a report names a core of its own words, as `core_of_report` reads it. No report of a machine of one core does."""
    if not isinstance(report, dict):
        return False
    identity = report.get('simulation_identity')
    options = identity.get('options') if isinstance(identity, dict) else None
    return isinstance(report.get('core'), str) or isinstance(options, dict) and isinstance(options.get(option_name(system)), str)


def names(system: str) -> list[dict]:
    """The cores of a machine as the window tells them, one alone included: `name` in a row, `label` on the card with whose it is, and for one of our own
    `about` (an interface key, '' for nothing) and `parts`, whose work is in it (empty for another project's: its label says it)."""
    return [{'name': short_name(core), 'label': core.label, 'about': '' if core.origin else getattr(core, 'about', ''), 'parts': list(core.parts)}
            for core in cores(system) or filter(None, [ONE_CORE.get(system)])]


def declared_ids(system: str) -> str:
    """The cores a machine declares, as one text: what a row read by another version may not have known."""
    return ','.join(core.id for core in cores(system))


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
        raise ValueError(why_unavailable(core) or f'{system}: the core « {core.label} » is not offered on this installation')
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
    reason = refusal(core, system, path, variant) if core is not None else ''
    if not reason:
        return core, ''
    first = primary(system)
    settings.pop(option_name(system), None)
    if core.backend:
        settings['backend'] = first.backend
    return first, f'{_cannot(core)} it {reason}. It is converted with {first.label}.'


def _cannot(core: Core) -> str:
    return f'{core.label} cannot run this game:'


def refused_before(core: Core, report) -> str:
    """What a game's report says when its conversion was asked of `core`, which could not make it (`for_game`'s sentence, `core_instead`); '' else."""
    said = report.get('core_instead') if isinstance(report, dict) else None
    return said if isinstance(said, str) and said.startswith(_cannot(core)) else ''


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


def no_session(raw) -> str:
    """Why this very game plays no match though its machine does, as its own report says (`multiplayer`: {'session': False, 'reason'}), or the
    core it was made with (`Core.no_match`), which a report rebuilt from the executable alone knows too; '' for every other game. A floppy
    game copied without its report is offered like the others, and refuses the match itself."""
    said = raw.get('multiplayer') if isinstance(raw, dict) else None
    if not isinstance(said, dict) or said.get('session') is not False:
        system = raw.get('system') if isinstance(raw, dict) else None
        machine = system.get('id') if isinstance(system, dict) else None
        core = core_of_report(machine, raw) if isinstance(machine, str) else None
        return core.no_match if core is not None else ''
    reason = said.get('reason')
    return reason if isinstance(reason, str) and reason else 'this game has no multiplayer session'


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
