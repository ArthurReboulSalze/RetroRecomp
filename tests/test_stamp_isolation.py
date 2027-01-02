"""One machine's change moves that machine's stamps only (Arthur, 1 December 2026; docs/UPGRADES.md, "Roles").

A game stamp hashes the inputs `stamp_inputs.INPUTS` lists for a console with the game role. These guards keep the
ownership honest both ways, without a ROM and without a window:

* the native files follow the builds: a file a machine owns brings the files it includes, a file a converter module names
  is owned by a machine that runs that module, and a native file shared by several machines is used by each of them;
* touching what one machine alone owns (a file, a value of its profile) moves its game stamp and no other;
* registering one more machine, or adding a profile field with an empty default, moves no existing stamp;
* a judge module (stamp_inputs.JUDGE_MODULES) is in no stamp, and a module hashed by value holds no logic.
"""
import ast
import functools
import importlib
import re
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import machine_inputs, stamp_inputs
from retrorecomp.paths import ASSETS
from retrorecomp.systems import ALL_PROFILES, SystemProfile, get_profile

ROOT = Path(__file__).resolve().parents[1]
DIRECTIVE = re.compile(r'^\s*#\s*(\w+)\s*(.*)$')
SOURCE_SUFFIXES = ('.c', '.h', '.inc', '.cpp', '.hpp')
CMAKE_SOURCE = re.compile(r'[A-Za-z0-9_./${}-]+\.(?:c|h|inc|cpp|hpp)\b')
# A native file whose use no build names in a literal: the Master System and Game Gear build runs CMake on the folder
# sega8_conversion.prepare_native_source copies native/ into (`cmake -S <that folder>`), which is native/CMakeLists.txt.
# The NES's nes_runtime.py writes the includes of save_read.h and save_misspelled.h into the engine's host program, and names save_set_aside.c in the CMake
# text of the game.
UNNAMED_ROOTS = {'native/CMakeLists.txt': ('sms', 'gg'), 'native/save_read.h': ('nes',), 'native/save_misspelled.h': ('nes',), 'native/save_set_aside.c': ('nes',)}
# Shared ownerships this scan cannot confirm, kept as they were (fail closed: an owner too many moves a stamp too often, never
# too rarely) until the machine's specialist reviews them. Each is a (file, machine) pair; a new pair fails the test.
TO_REVIEW = {
    # The 68000 family (`family:m68000`, every machine whose profile declares a 68000) owns the Neo Geo build's 68000 backend (the
    # Saturn's sound 68000 is its engine's own);
    # the scan sees it compiled by the Neo Geo build only (Neo Geo, CPS-1, CPS-2, and the X68000 which runs that module), and by
    # the family's own check harness.
    **{('native/m68000_backend.c', system): 'family:m68000' for system in ('amiga', 'atarist', 'cdtv', 'md', 's32x', 'saturn')},
    # console16 copies `{system_id}_backend.c`, a name the scan cannot read; the Sega 32X, its other owner, edits that copy by its name.
    ('native/md_backend.c', 'md'): 'staged by a computed name',
    # emu2413's pin record (upstreams.py reads it; the build compiles the two sources beside it).
    **{('native/msx_machine/emu2413/revision.json', system): 'upstream pin' for system in ('msx', 'msx2', 'msx2plus')},
    # The second core of the two Amigas is one folder of C++, which amiga_chips.py names whole (CHIPS); its CMakeLists.txt and its session the scan does see.
    # The build of the CD32 and the CDTV names that folder too (native/amiga_cd32/CMakeLists.txt), and the one file of the session it compiles.
    **{(name, system): 'built as a folder' for name in inputs.INPUTS[('amiga/chips', 'a1200/chips', 'cd32/chips', 'cdtv/chips')] if name.startswith('native/') and name != 'native/amiga_chips/CMakeLists.txt' and '/session/' not in name for system in ('amiga', 'a1200', 'cd32', 'cdtv')},
    **{('native/amiga_chips/session/RrBlitterShape.h', system): 'built as a folder' for system in ('amiga', 'a1200')},
}
# Modules shared by several machines that take a machine's own branch: what they name or import for one machine is that machine's
# (reviewed, 1 December 2026). Their files are still owned by one of their runners (checked).
BRANCHING_MODULES = {
    'retrorecomp.console16': 'the converter of the Mega Drive and of the Super Nintendo: each takes its own branch',
    'retrorecomp.neogeo_build': 'the Neo Geo build; CPS-1, CPS-2 and the X68000 take its build helpers and Geolith pin',
}
# (module, native file) -> the machines that run the module without its branch for that file.
BRANCH_FILES = {
    ('retrorecomp.feedback', name): {'scummvm', 'gnw'} for name in (
        'native/platform_io.c', 'native/platform_io.h', 'native/runtime_feedback.c', 'native/runtime_feedback.h',
        'native/runtime_feedback_sdl.h')     # stage() runs for the machines built on the player shell only
}
BRANCH_FILES.update({
    # The recorded runtime profiles: the Game Boy reads the monochrome pair, the Game Boy Color the colour pair (profile_for picks the model's own).
    **{('retrorecomp.gameboy_pgo', name): {'gbc'} for name in ('native/gb_pgo_dmg.json', 'native/gb_pgo_dmg.profdata')},
    **{('retrorecomp.gameboy_pgo', name): {'gb'} for name in ('native/gb_pgo_cgb.json', 'native/gb_pgo_cgb.profdata')},
    ('retrorecomp.sega8_conversion', 'native/gg_link.inc'): {'sms'},            # the Game Gear's link cable only
    ('retrorecomp.z80_chain', 'native/banked_reference_state.inc'): {'sms', 'gg'},   # machines with reference_state only
    # The Mega Drive profile's simulation sources name its build project's copy (a glob), not a read of native/.
    ('retrorecomp.systems.console16', 'native/m68000_state_helpers.h'): {'snes'},
    # The System 32 and Mitchell's board have no YM2151: the modules of their YM3438 and YM2413 take ymfm_text only (tests/test_mitchell.py checks it for Mitchell).
    **{('retrorecomp.ym_opm', name): {'sys32', 'mitchell'} for name in ('native/cps1_opm.cpp', 'native/cps1_opm.h')},
    # Cut into ng_arithmetic.c for the Neo Geo build; the computers take only neogeo_codegen's decoder tool and keys.
    ('retrorecomp.neogeo_codegen', 'native/md_prefetch.inc'): {'amiga', 'a1200', 'atarist', 'cd32', 'cdtv'},
    # The PlayStation, ScummVM, the CD-i, the Mega-CD, the Saturn, the Amiga CD32 and the CDTV take only the libchdr pin and its CMake lines (chd_native), not the CD build.
    **{('retrorecomp.pcecd_build', name): {'psx', 'scummvm', 'cdi', 'megacd', 'saturn', 'cd32', 'cdtv'} for name in (
        'native/pcecd_disc.cpp', 'native/pcecd_disc.h', 'native/pcecd_pack.c', 'native/pcecd_pack.h')},
})
# Import edges a machine's conversion follows into a module it does not own, each on another machine's branch (reviewed).
ALLOWED_IMPORTS = {
    ('retrorecomp.systems.sega_system16', 'retrorecomp.sys16_board'): 'the module of the two profiles: each convert() takes its own machine',
    ('retrorecomp.systems.sega_system16', 'retrorecomp.sys18_board'): 'the module of the two profiles: each convert() takes its own machine',
    ('retrorecomp.systems.console16', 'retrorecomp.supernintendo'): 'the module of the two profiles: each request_identity() takes its own machine',
    ('retrorecomp.amiga_kickstart', 'retrorecomp.amiga'): 'scan, the Kickstart an install asks for; the CD32 and the CDTV take normalise',
    ('retrorecomp.amiga_kickstart', 'retrorecomp.amiga_lha'): 'an install\'s archive; the CD32 and the CDTV take normalise',
    ('retrorecomp.amiga_kickstart', 'retrorecomp.amiga_whdload'): 'an install\'s slave; the CD32 and the CDTV take normalise',
    ('retrorecomp.amiga_kickstart', 'retrorecomp.amiga_media'): 'scan, the members of an install; the CD32 and the CDTV take normalise',
    ('retrorecomp.core', 'retrorecomp.console16'): 'core.convert dispatches each machine to its own converter',
    ('retrorecomp.core', 'retrorecomp.gameboy'): 'core.convert dispatch',
    ('retrorecomp.core', 'retrorecomp.nes'): 'core.convert dispatch',
    ('retrorecomp.core', 'retrorecomp.sega8_conversion'): 'core.convert dispatch',
    ('retrorecomp.core', 'retrorecomp.sega_dumps'): 'core._read_rom, the Master System and Game Gear cartridge reader',
    ('retrorecomp.core', 'retrorecomp.z80_chain'): 'core.dependencies builds the Z80 translator as every conversion\'s setup; '
                                                   'its output enters only the Z80 chain\'s games',
    ('retrorecomp.feedback', 'retrorecomp.nes'): 'the NES records only (nes_sites)',
    ('retrorecomp.cps1_kabuki', 'retrorecomp.cps1_catalogue'): 'keys_for, the CPS-1.5 sets only: Mitchell\'s board gives its own numbers to decode() (tests/test_mitchell.py)',
    ('retrorecomp.knowledge', 'retrorecomp.snes_knowledge'): 'the Super Nintendo records only',
    ('retrorecomp.path_profiles', 'retrorecomp.neogeo_knowledge'): 'the Neo Geo records only',
    ('retrorecomp.path_profiles', 'retrorecomp.snes_knowledge'): 'the Super Nintendo records only',
    ('retrorecomp.megadrive_z80', 'retrorecomp.megadrive'): 'read_variants, the Mega Drive\'s own bundled record',
    ('retrorecomp.megadrive_z80', 'retrorecomp.engine_checkouts'): 'read_variants, the pin of the Mega Drive\'s own records',
    ('retrorecomp.neogeo_codegen', 'retrorecomp.neogeo'): 'parse_neo, Neo Geo cartridges only',
    ('retrorecomp.neogeo_z80', 'retrorecomp.neogeo'): 'parse_neo, Neo Geo cartridges only',
    ('retrorecomp.pce_build', 'retrorecomp.pcecd_build'): 'the PC Engine CD branch of the shared build',
    ('retrorecomp.pce_rom', 'retrorecomp.pcecd_card'): 'the PC Engine CD system card branch',
    ('retrorecomp.pcecd_build', 'retrorecomp.pce_build'): 'the CD build; the PlayStation and ScummVM take only its libchdr pin',
    ('retrorecomp.systems.console16', 'retrorecomp.megadrive'): 'identification of a Mega Drive file',
    ('retrorecomp.systems.console16', 'retrorecomp.megadrive_rom'): 'identification of a Mega Drive file',
    ('retrorecomp.systems.console16', 'retrorecomp.snes_rom'): 'identification of a Super Nintendo file',
    ('retrorecomp.systems.game_boy', 'retrorecomp.systems.game_boy_color'): 'each profile names the other to tell them apart',
    ('retrorecomp.systems.game_boy_color', 'retrorecomp.systems.game_boy'): 'each profile names the other to tell them apart',
    ('retrorecomp.systems.scummvm', 'retrorecomp.psx'): 'identification: a cue sheet that describes a PlayStation disc',
}
# Files declared out of the stamps that a converter module names without building them into a game: the Amiga's bus model
# in shadow is hashed into the paths' engine identity (amiga_knowledge.NATIVE_INPUTS), not compiled.
NAMED_BUT_NOT_BUILT = {('retrorecomp.amiga_knowledge', 'native/amiga_machine/amiga_bus.cpp'),
                       ('retrorecomp.amiga_knowledge', 'native/amiga_machine/amiga_bus.h'),
                       # The converter's own CHD reader, built with the converter's toolchain for the converter (NOT_INPUTS says why).
                       ('retrorecomp.chd_native', 'native/chd_sectors/chd_sectors.c'),
                       ('retrorecomp.disc_digests', 'native/disc_stream/disc_stream.c'),
                       # The bundle's launcher, built by the converter in front of the games of a bundle (NOT_INPUTS says why).
                       ('retrorecomp.bundle', 'native/bundle/bundle_launcher.c')}
# Files declared out of the stamps that a listed file names behind a switch no export's build sets: (the listed file, the file out) -> the switch.
NAMED_BEHIND_A_SWITCH = {
    **{('native/amiga_machine/CMakeLists.txt', f'native/amiga_machine/amiga_bus.{suffix}'): 'RR_AMIGA_SHADOW' for suffix in ('cpp', 'h')},
    ('native/cdi_machine/cdi_regions.inc', 'native/cdi_machine/cdi_regions_check.inc'): 'RR_CDI_CHECK',
}


# A machine in its first stage (docs/NEW_MACHINE.md, step 1): registered and identified, with no build yet (developer-only, no
# host-kit adapter). It owns the families its profile declares before any build of its own uses them; the two scans that read
# the builds leave it out until it has an adapter, and then apply to it like to any other.
NO_BUILD_YET = {profile.id for profile in ALL_PROFILES
                if profile.status == 'experimental' and profile.developer_only and not profile.host_adapter}


def machine_names(system) -> set:
    """What a machine's stamps list: of every unit of a machine that has units (retrorecomp/stamp_units.py), else its own.
    Machine-level checks only; a unit's own coverage is checked unit by unit (UnitCoverageTests)."""
    return {name for unit in (inputs.stamp_units(system) or ('',)) for name in inputs.manifest_names(system, unit)}


def unit_stamps(system) -> dict:
    """{unit: role stamps} of one machine ('' for a machine without units)."""
    return {unit: inputs.role_stamps(system, unit) for unit in (inputs.stamp_units(system) or ('',))}


def every_stamp(system) -> tuple:
    """The engine stamps and the role stamps of one machine, of each of its units."""
    return {unit: inputs.engine_stamp(system, unit) for unit in (inputs.stamp_units(system) or ('',))}, unit_stamps(system)


def machine_of(key: str) -> str:
    """The machine of a 'machine' or 'machine/unit' key."""
    return key.split('/')[0]


def owners_of(name) -> set:
    return {system for system in inputs.SYSTEMS if name in machine_names(system)}


def listed_native() -> set:
    return {name for name in inputs.manifest_names() if name.startswith('native/')}


def native_out_of_stamps() -> set:
    """The files of native/ declared out of the stamps, one by one (a declaration may be a prefix)."""
    return {name for path in (ASSETS / 'native').rglob('*') if path.is_file()
            and (name := path.relative_to(ASSETS).as_posix()).startswith(stamp_inputs.NOT_INPUTS)}


def _normalise(path: str) -> str:
    parts = []
    for segment in path.split('/'):
        if segment == '..' and parts:
            parts.pop()
        elif segment not in ('', '.'):
            parts.append(segment)
    return '/'.join(parts)


def unconditional_includes(name: str, listed: set) -> set:
    """The listed files `name` includes outside any #if (an include guard is no condition)."""
    lines = (ASSETS / name).read_text(encoding='utf-8', errors='replace').split('\n')
    depth, guarded, found = 0, False, []
    for index, line in enumerate(lines):
        match = DIRECTIVE.match(line)
        if not match:
            continue
        word, rest = match.groups()
        if word == 'ifndef' and not guarded and depth == 0 and rest.split():
            following = next((text for text in lines[index + 1:] if text.strip()), '')
            if re.match(r'^\s*#\s*define\s+' + re.escape(rest.split()[0]) + r'\b', following):
                guarded = True
                continue
        if word in ('if', 'ifdef', 'ifndef'):
            depth += 1
        elif word == 'endif':
            depth = max(0, depth - 1)
        elif word == 'include' and depth == 0:
            quoted = re.match(r'"([^"]+)"', rest.strip())
            if quoted:
                found.append(quoted.group(1))
    return {resolved for include in found if (resolved := _resolve_c(name, include, listed))}


def _resolve_c(name: str, include: str, listed: set):
    for base in (PurePosixPath(name).parent.as_posix(), 'native'):
        candidate = _normalise(base + '/' + include)
        if candidate in listed:
            return candidate
    return None


def native_references(name: str, listed: set) -> set:
    """What a native file brings in: every #include (conditional too: it may be compiled), and for a CMake file the
    sources it names (by path below its folder, below native/, or by its tail when a variable starts it)."""
    return set(_native_references(name, frozenset(listed)))


# The scans are kept for the same file and list: every machine's closure walks the shared files again (the host kit's shell
# 27 times), and parsing them each time was most of this module's 70 s. No test here edits a scanned file.
@functools.cache
def _native_references(name: str, listed: frozenset) -> frozenset:
    try:
        text = (ASSETS / name).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return frozenset()
    out = set()
    if name.endswith(('CMakeLists.txt', '.cmake')):
        for token in CMAKE_SOURCE.findall(text):
            tail = token.split('}/')[-1] if '}' in token else token
            resolved = _resolve_c(name, tail, listed)
            if resolved is None:
                ends = [item for item in listed if item.endswith('/' + _normalise(tail))]
                resolved = ends[0] if len(ends) == 1 else None
            if resolved:
                out.add(resolved)
        return frozenset(out)
    for include in re.findall(r'^\s*#\s*include\s*"([^"]+)"', text, re.M):
        resolved = _resolve_c(name, include, listed)
        if resolved:
            out.add(resolved)
    return frozenset(out)


def module_references(module: str, listed: set) -> set:
    """The listed native files a converter module names in a string literal (docstrings aside): 'native/a/b.c', 'a/b.c'
    (below native/) or a bare top-level name ('platform_io.c'; 'CMakeLists.txt' alone names every project's own)."""
    return set(_module_references(module, frozenset(listed)))


@functools.cache
def _module_references(module: str, listed: frozenset) -> frozenset:
    spec = importlib.util.find_spec(module)
    tree = ast.parse(Path(spec.origin).read_text(encoding='utf-8'))
    docstrings = set()
    for node in ast.walk(tree):
        if (isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
                and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)):
            docstrings.add(id(node.body[0].value))
    below = {name[len('native/'):]: name for name in listed}
    # A folder a build runs CMake on (`cmake -S native/<folder>`): its CMakeLists.txt.
    folders = {name[:-len('/CMakeLists.txt')]: name for name in listed
               if name.endswith('/CMakeLists.txt') and name.count('/') > 1}
    constants = {node.value.strip().strip('/') for node in ast.walk(tree)
                 if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    out = set()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docstrings:
            continue
        value = node.value.strip()
        if value in listed:
            out.add(value)
        elif value.rstrip('/') in folders:
            out.add(folders[value.rstrip('/')])
        elif value in below and ('/' in value or value != 'CMakeLists.txt'):
            out.add(below[value])
        elif value.endswith(SOURCE_SUFFIXES):
            # A name a build stages from a folder of its own ((folder, names) tuples): a listed file that ends with it,
            # below a folder the same module names ('tms9918', 'native/msx_machine').
            for name in listed:
                if name.endswith('/' + value):
                    folder = name[:-len(value) - 1]
                    if folder in constants or folder[len('native/'):] in constants:
                        out.add(name)
    return frozenset(out)


def reached(system: str, listed: set) -> set:
    """The native files one machine's build can use: what its converter modules name, what the profile says it compiles
    (the player shell for a machine built on it, its host-kit adapter), then everything those include or list."""
    import retrorecomp.hostkit as hostkit
    profile = get_profile(system)
    roots = {name for name, systems in UNNAMED_ROOTS.items() if system in systems}
    for name in machine_names(system):
        if name.startswith('retrorecomp.') and name not in stamp_inputs.VALUE_MODULES:
            roots |= module_references(name, listed)
    if profile.host_adapter:
        roots.add('native/hostkit/' + profile.host_adapter)
    # Its check harnesses are built by its self-tests: what only they include is still this machine's.
    roots |= {name for name in machine_names(system) if name in listed and '_checks.' in name}
    seen = _closure(roots, listed)
    if compiles_the_shell(system, seen):
        seen = _closure(seen | {'native/hostkit/' + name for name in (*hostkit.HEADERS, *hostkit.SHELL, *hostkit.SHELL_INCLUDED)},
                        listed)
    return seen


def _closure(roots, listed) -> set:
    seen, stack = set(), [name for name in roots if name in listed]
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(native_references(name, listed) - seen)
    return seen


def compiles_the_shell(system: str, seen: set) -> bool:
    """From the build, not from a profile flag: the machine's adapter is staged with the shell (`hostkit.stage`, which every
    adapter-carrying machine's build calls), or a CMake file its build runs compiles the shell's files."""
    if get_profile(system).host_adapter:
        return True
    return any(name.endswith('CMakeLists.txt') and 'hostkit/shell/rrhk_' in (ASSETS / name).read_text(encoding='utf-8')
               for name in seen)


class NativeOwnershipTests(unittest.TestCase):
    """The owners of a native file are the machines whose build compiles, includes or reads it."""

    @classmethod
    def setUpClass(cls):
        cls.listed = listed_native()
        cls.owners = {name: owners_of(name) for name in inputs.manifest_names()}

    def test_a_file_a_machine_owns_brings_what_it_includes(self):
        # A check harness (`*_checks.*`) is never compiled into a game: what it includes is the business of its self-test.
        missing = []
        # Host files too (an adapter's word table, the shell's headers): a host file owned by the wrong machine would leave a
        # rebuild out of the stamps of the machines that compile it (7 December 2026).
        for name in sorted(self.listed):
            if name.endswith(('CMakeLists.txt', '.cmake')) or '_checks.' in name:
                continue
            for include in unconditional_includes(name, self.listed):
                lacking = self.owners[name] - self.owners.get(include, set())
                if lacking:
                    missing.append((name, include, sorted(lacking)))
        self.assertEqual(missing, [], 'a machine that owns a file must own what it includes (stamp_inputs.INPUTS)')

    def test_every_machine_that_runs_a_module_owns_the_native_files_it_names(self):
        gaps = []
        for module in sorted(name for name in inputs.manifest_names()
                             if name.startswith('retrorecomp.') and name not in stamp_inputs.VALUE_MODULES):
            if module in BRANCHING_MODULES:
                continue
            runners = self.owners[module]
            for name in sorted(module_references(module, self.listed)):
                if inputs.role(name) != 'game':
                    continue
                lacking = runners - self.owners.get(name, set()) - BRANCH_FILES.get((module, name), set())
                if lacking:
                    gaps.append((module, name, sorted(lacking)))
        self.assertEqual(gaps, [], 'a machine runs a module that names a native file the machine does not own')
        for module in BRANCHING_MODULES:
            self.assertIn(module, self.owners, module)
            # Still, someone who runs it owns each file it names.
            for name in module_references(module, self.listed):
                if inputs.role(name) == 'game':
                    self.assertTrue(self.owners.get(name, set()) & self.owners[module], (module, name))

    def test_no_file_declared_out_of_the_stamps_is_staged_by_a_converter_module(self):
        # banked_reference_state.inc was declared out while five machines of the Z80 chain pasted it into their step loop.
        out = [name for name in stamp_inputs.NOT_INPUTS if name.startswith('native/') and not name.endswith(('/', '-', '_'))]
        named = []
        for module in sorted(name for name in inputs.manifest_names() if name.startswith('retrorecomp.')
                             and name not in stamp_inputs.VALUE_MODULES):
            found = module_references(module, set(out))
            named += [(module, name) for name in sorted(found) if (module, name) not in NAMED_BUT_NOT_BUILT]
        self.assertEqual(named, [])

    def test_no_listed_native_file_takes_one_declared_out_of_the_stamps(self):
        # Such a file would be compiled into games and move no stamp: an edit of it would leave every old export looking current. A check harness still
        # listed is no part of a game: it may take another.
        out = native_out_of_stamps()
        self.assertGreater(len(out), 100)
        taken = {(name, other) for name in self.listed if '_checks.' not in name for other in native_references(name, self.listed | out) & out}
        self.assertEqual(sorted(taken - set(NAMED_BEHIND_A_SWITCH)), [], 'a file games are built from includes or compiles a file declared out of the '
                         'stamps: list that file as an input of its machines, with its owners, and take it out of NOT_INPUTS (stamp_exclusions.py)')
        self.assertEqual(sorted(set(NAMED_BEHIND_A_SWITCH) - taken), [], 'not named any more: remove from NAMED_BEHIND_A_SWITCH')
        for (name, _), switch in NAMED_BEHIND_A_SWITCH.items():
            self.assertIn(switch, (ASSETS / name).read_text(encoding='utf-8'), name)

    def test_no_machine_owns_a_shared_native_file_its_build_never_uses(self):
        # Files owned by several machines (a machine's own files are its own business). A check harness (`*_checks.*`) is
        # built by its self-test, never by a game: its owners are the machines whose code it checks.
        unused = []
        reach = {system: reached(system, self.listed) for system in sorted(inputs.SYSTEMS)}
        for name in sorted(self.listed):
            owners = self.owners[name]
            if inputs.role(name) != 'game' or len(owners) < 2 or '_checks.' in name:
                continue
            unused += [(name, system) for system in sorted(owners - NO_BUILD_YET)
                       if name not in reach[system] and (name, system) not in TO_REVIEW]
        self.assertEqual(unused, [], 'a shared native file is owned by a machine whose build never uses it')
        stale = sorted(pair for pair in TO_REVIEW if pair[1] in self.owners.get(pair[0], ()) and pair[0] in reach[pair[1]])
        self.assertEqual(stale, [], 'confirmed by the scan now: remove from TO_REVIEW')

    def test_no_owner_key_is_written_twice_in_the_manifest(self):
        # A dict literal keeps the last of two equal keys: the first group would vanish from every stamp without a word.
        def written(module, name):
            tree = ast.parse(Path(module.__file__).read_text(encoding='utf-8'))
            return next(node.value.keys for node in tree.body if isinstance(node, ast.Assign) and node.targets[0].id == name)

        found = written(stamp_inputs, 'SHARED_INPUTS')
        for name in machine_inputs.MODULES:         # each machine's own groups, a file per machine
            found = [*found, *written(importlib.import_module('retrorecomp.machine_inputs.' + name), 'INPUTS')]
        # Compared by value, not by spelling: a key written another way that names the same owners (a name and its value,
        # (*RR16_FAMILY,) and the literal tuple) replaces the first entry just the same.
        keys = [eval(compile(ast.Expression(key), 'stamp_inputs', 'eval'), vars(stamp_inputs)) for key in found]
        self.assertEqual([key for index, key in enumerate(keys) if key in keys[:index]], [])

    def test_the_former_shared_runtime_has_its_real_owners(self):
        # The shell family (profiles: every machine but a `standalone_player`) is the set of machines whose build compiles the
        # player shell, derived from the builds (compiles_the_shell), not from a profile flag.
        shell = {profile.id for profile in ALL_PROFILES if compiles_the_shell(profile.id, reached(profile.id, self.listed))}
        self.assertEqual(set(stamp_inputs.SHELL_FAMILY) - NO_BUILD_YET, shell)
        # the LCD handhelds' own player opens its files through it, without the shell
        self.assertEqual(self.owners['native/platform_io.c'] - NO_BUILD_YET, shell | {'gnw'})
        self.assertNotIn('scummvm', shell)
        self.assertEqual(self.owners['native/banked_runtime.inc'], set(stamp_inputs.sharing('z80_main')))
        for name in ('native/CMakeLists.txt', 'native/launcher.c', 'native/lightphaser.c', 'native/learning.c'):
            self.assertEqual(self.owners[name], {'sms', 'gg'}, name)
        self.assertEqual(self.owners['native/banked_reference_state.inc'], set(stamp_inputs.sharing('z80_chain_glue')))
        self.assertEqual(self.owners['retrorecomp.cartridge16'], {'md', 'snes', 's32x'})
        self.assertEqual(self.owners['retrorecomp.sega8_conversion'], {'sms', 'gg'})


def module_imports(module: str) -> set:
    """The converter modules a module imports, at its top or inside a function (static, from its source)."""
    spec = importlib.util.find_spec(module)
    if spec is None or not spec.origin or not spec.origin.endswith('.py'):
        return set()
    tree = ast.parse(Path(spec.origin).read_text(encoding='utf-8'))
    package = module if spec.origin.endswith('__init__.py') else module.rpartition('.')[0]
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {alias.name for alias in node.names if alias.name.startswith('retrorecomp')}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ''
            if node.level:
                parts = package.split('.')
                base = '.'.join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else []))
            if not base.startswith('retrorecomp'):
                continue
            out.add(base)
            for alias in node.names:
                if importlib.util.find_spec(base) and importlib.util.find_spec(base).submodule_search_locations \
                        and importlib.util.find_spec(base + '.' + alias.name):
                    out.add(base + '.' + alias.name)
    return out


def conversion_entry(profile) -> set:
    """The modules a profile's convert hook imports, and the profile module itself."""
    import inspect
    import textwrap
    owner = next(cls for cls in type(profile).__mro__ if 'convert' in cls.__dict__)
    tree = ast.parse(textwrap.dedent(inspect.getsource(owner.__dict__['convert'])))
    parts = owner.__module__.split('.')[:-1]
    out = {owner.__module__}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            out.add('.'.join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else [])))
    return out


class ImportOwnershipTests(unittest.TestCase):
    """A machine owns every converter module its conversion entry imports, transitively (reviewed exceptions aside)."""

    def test_a_machine_owns_the_modules_its_conversion_imports(self):
        listed = {name for name in inputs.manifest_names() if name.startswith('retrorecomp.')}
        unhashed = stamp_inputs.INTERFACE_MODULES | stamp_inputs.JUDGE_MODULES | stamp_inputs.HOST_MODULES | stamp_inputs.BUILD_MODULES
        owners = {name: owners_of(name) for name in listed}
        imports = {}
        gaps = set()
        for profile in ALL_PROFILES:
            seen, stack = set(), list(conversion_entry(profile))
            while stack:
                module = stack.pop()
                if module in seen:
                    continue
                seen.add(module)
                if module not in listed or module.rsplit('.', 1)[-1] in unhashed or profile.id not in owners[module]:
                    continue
                if module not in imports:
                    imports[module] = module_imports(module)
                for imported in imports[module]:
                    if (imported in listed and imported.rsplit('.', 1)[-1] not in unhashed and inputs.role(imported) == 'game'
                            and profile.id not in owners[imported] and module not in BRANCHING_MODULES
                            and (module, imported) not in ALLOWED_IMPORTS):
                        gaps.add((module, imported, profile.id))
                    stack.append(imported)
        self.assertEqual(sorted(gaps), [], 'a conversion imports a module its machine does not own (stamp_inputs.INPUTS)')
        for importer, imported in ALLOWED_IMPORTS:
            self.assertIn(imported, module_imports(importer), 'stale entry: ' + importer + ' -> ' + imported)


class OneMachineMovesOneStampTests(unittest.TestCase):
    """Touching what one machine alone owns moves its own game stamp and no other's."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in inputs.manifest_names():
            if name.startswith('retrorecomp.'):
                continue
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ASSETS / name).read_bytes())
        patched = patch('retrorecomp.paths.ASSETS', self.root)
        patched.start()
        self.addCleanup(patched.stop)

    def games(self):
        # Keyed by machine, or 'machine/unit' for each unit of a machine that has units.
        return {f'{system}/{unit}' if unit else system: stamps['game'] for system in sorted(inputs.SYSTEMS)
                for unit, stamps in unit_stamps(system).items()}

    def own_file(self, system):
        """A listed game file only this machine owns, if it has one."""
        for name in machine_names(system):
            if (not name.startswith('retrorecomp.') and inputs.role(name) == 'game'
                    and owners_of(name) == {system}):
                return name
        return None

    def test_an_edit_of_a_file_only_one_machine_owns_moves_its_game_stamp_only(self):
        before = self.games()
        tried = 0
        for system in sorted(inputs.SYSTEMS):
            name = self.own_file(system)
            if name is None:
                continue
            tried += 1
            with self.subTest(system=system, file=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original + b'\n/* edited */\n')
                try:
                    after = self.games()
                finally:
                    path.write_bytes(original)
                moved = {key for key in before if after[key] != before[key]}
                self.assertTrue(moved)                              # of a machine with units, the units that own the file (test_stamp_growth)
                self.assertEqual({machine_of(key) for key in moved}, {system})
        self.assertGreaterEqual(tried, 15)      # the others own no file alone (their profile values are tested below)

    def test_a_value_one_machine_sets_on_its_profile_moves_its_game_stamp_only(self):
        before = self.games()
        for profile in ALL_PROFILES:
            with self.subTest(system=profile.id), patch.object(profile, 'scope_note', profile.scope_note + ' (edited)'):
                after = self.games()
                self.assertEqual({key for key in before if after[key] != before[key]}, {key for key in before if machine_of(key) == profile.id})


class ProfileFieldTests(unittest.TestCase):
    def stamps(self):
        return {f'{system}/{unit}' if unit else system: stamps for system in sorted(inputs.SYSTEMS)
                for unit, stamps in unit_stamps(system).items()}

    def test_a_field_added_to_the_base_class_with_an_empty_default_moves_no_stamp(self):
        before = self.stamps()
        names = inputs._annotated_names
        for default in (None, False, 0, '', (), frozenset()):
            with self.subTest(default=default), \
                    patch.object(SystemProfile, 'a_new_capability', default, create=True), \
                    patch.object(inputs, '_annotated_names',
                                 side_effect=lambda cls: names(cls) + (['a_new_capability'] if cls is SystemProfile else [])):
                self.assertEqual(self.stamps(), before)

    def test_a_default_changed_on_the_base_class_moves_the_machines_that_keep_it(self):
        before = self.stamps()
        keeping = {profile.id for profile in ALL_PROFILES if 'feedback_limit' not in type(profile).__dict__}
        with patch.object(SystemProfile, 'feedback_limit', 8192):
            after = self.stamps()
        moved = {system for system in before if before[system]['game'] != after[system]['game']}
        self.assertEqual(moved, {key for key in before if machine_of(key) in keeping})
        self.assertTrue(moved)

    def test_the_value_hashed_modules_hold_no_logic(self):
        for module in stamp_inputs.VALUE_MODULES:
            path = Path(importlib.util.find_spec(module).origin)
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in tree.body:
                with self.subTest(module=module, line=node.lineno):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        continue
                    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                        continue                                    # the docstring
                    if isinstance(node, (ast.Assign, ast.AnnAssign)):
                        # A constant, hashed by value (`_module_constants`): literal data, never a call or a lambda.
                        self.assertTrue(literal(node.value), f'line {node.lineno}: a module value must be literal data')
                        continue
                    self.assertIsInstance(node, ast.ClassDef, 'only declarations: logic goes to systems/hooks.py or lookup.py')
                    declared = {item.name for item in tree.body if isinstance(item, ast.ClassDef)}
                    for item in node.body:
                        self.assertTrue(isinstance(item, ast.AnnAssign)
                                        or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant)),
                                        f'{node.name}: fields and a docstring only (line {item.lineno})')
                        if isinstance(item, ast.AnnAssign) and item.value is not None:
                            # A default: literal data, or an empty value type declared in these modules (Capabilities()).
                            self.assertTrue(literal(item.value, types=declared | VALUE_TYPES),
                                            f'{node.name}.{ast.unparse(item.target)}: a default must be literal data')
                    for decorator in node.decorator_list:
                        self.assertIn(ast.unparse(decorator), ('dataclass(frozen=True)', 'dataclass'))


# The value types whose empty instance a field may default to (declared in the value-hashed modules, or a built-in collection).
VALUE_TYPES = {'Capabilities', 'Identify', 'frozenset', 'tuple'}


def literal(node, types=frozenset()) -> bool:
    """Literal data: constants, containers of literal data, arithmetic on numbers, and a call without arguments of one of
    `types` (an empty value). No name, attribute, lambda, comprehension or other call."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(literal(item, types) for item in node.elts)
    if isinstance(node, ast.Dict):
        return all(key is not None and literal(key, types) and literal(value, types) for key, value in zip(node.keys, node.values))
    if isinstance(node, ast.BinOp):
        return literal(node.left, types) and literal(node.right, types)
    if isinstance(node, ast.UnaryOp):
        return literal(node.operand, types)
    if isinstance(node, ast.Call):
        return (isinstance(node.func, ast.Name) and node.func.id in types and not node.args and not node.keywords)
    return False


class NewMachineTests(unittest.TestCase):
    def test_registering_one_more_machine_moves_no_existing_stamp(self):
        from retrorecomp.systems import Cpu, registry
        before = {system: every_stamp(system) for system in sorted(inputs.SYSTEMS)}

        class Dummy(SystemProfile):
            id = 'dummy16'
            name = 'Dummy'
            extensions = ('.dummy16',)
            export_folder = 'Dummy'
            video_modes = ('ntsc',)
            status = 'experimental'
            # It joins every family and group it can: the 68000's, the common shell, the shared gates.
            cpus = (Cpu('m68000', 'main', 'cycles'),)
            stamp_groups = ('conversion_gates', 'm68000_state_rules', 'z80_main')
            quick_state_family = 'rr16'

            def read_rom(self, path):
                raise NotImplementedError

            def default_video_mode(self, path):
                return 'ntsc'

            def convert(self, path, **options):
                raise NotImplementedError

        registry.register(Dummy())
        try:
            fresh = importlib.reload(stamp_inputs)
            self.assertIn('dummy16', fresh.M68000_FAMILY)
            self.assertIn('dummy16', fresh.sharing('z80_main'))
            with patch.object(inputs, 'INPUTS', fresh.INPUTS), \
                    patch.object(inputs, 'SYSTEMS', inputs.SYSTEMS | {'dummy16'}):
                self.assertIn('native/m68000_backend.c', inputs.manifest_names('dummy16'))
                inputs.role_stamps('dummy16')
                after = {system: every_stamp(system) for system in before}
        finally:
            registry.unregister('dummy16')
            importlib.reload(stamp_inputs)
        self.assertEqual(after, before)


class JudgeModuleTests(unittest.TestCase):
    def test_a_judge_module_is_in_no_stamp_and_its_edit_moves_none(self):
        listed = inputs.manifest_names()
        for module in stamp_inputs.JUDGE_MODULES:
            self.assertIsNotNone(importlib.util.find_spec('retrorecomp.' + module), module)
            self.assertNotIn('retrorecomp.' + module, listed)
        before = {system: unit_stamps(system) for system in sorted(inputs.SYSTEMS)}
        real = inputs._code_digest

        def edited(name, *rest):
            return 'edited' if name.rsplit('.', 1)[-1] in stamp_inputs.JUDGE_MODULES else real(name, *rest)

        # Whatever a judge module's code becomes, and even if it were listed by mistake, no stamp reads it.
        manifest = {**inputs.INPUTS, stamp_inputs.ALL: (*inputs.INPUTS[stamp_inputs.ALL],
                                                        *('retrorecomp.' + name for name in sorted(stamp_inputs.JUDGE_MODULES)))}
        with patch.object(inputs, '_code_digest', side_effect=edited), patch.object(inputs, 'INPUTS', manifest):
            self.assertEqual({system: unit_stamps(system) for system in before}, before)

    def test_the_judges_are_the_reviewed_ones(self):
        # imported_store (1 December 2026): where other players' paths are kept, one file per game; the readers it binds
        # in knowledge.py's place give the same records (tests/test_imported_store.py).
        # route_verdict (3 December 2026): words about a game whose routes are still or black, read from its report.
        # format_routing (13 December 2026): which machine reads a file when its name is not enough, and the formats nobody reads.
        # machine_icon_pins (13 December 2026): which picture stands for each machine's games without a cover.
        # request_rows (14 December 2026): writes into a game's request what the per-game tables say of it; the lookups are
        # the machines' own stamped code (tests/test_game_rows.py).
        # neogeo_homebrew (17 December 2026): prepares the input of a Neo Geo cartridge outside the catalogue (a ZIP holding one .neo,
        # loose files) as a plain NEO container; the Neo Geo modules are untouched (tests/test_neogeo_homebrew.py).
        # report_folders (17 December 2026, F-V11): where a game's report folder is (by its ROM identity, older title-based names
        # accepted) and the merge of duplicate folders; it locates and moves folders, never what a report holds
        # (tests/test_report_folders.py, an export of 1.15.3 stays current).
        # one_reading (28 December 2026): what a scan reads of one file serves all it asks of it, and goes with that file; a conversion
        # reads what it converts (tests/test_one_reading.py compares the rows with and without it).
        # data_places (29 December 2026): the place of each loose file of the converter's own data folder; it moves whole files and reads none
        # (tests/test_data_places.py).
        self.assertEqual(stamp_inputs.JUDGE_MODULES, {'one_reading', 'freshness', 'batch', 'scan_levels', 'random_routes', 'paths', 'data_places',
                                                     'imported_store', 'route_verdict', 'format_routing', 'recovered', 'editions', 'amiga_edition', 'one_version', 'title_saves', 'same_game', 'amiga_same_game',
                                                     'machine_icon_pins', 'request_rows', 'disc_digests', 'neogeo_homebrew', 'neogeo_neofree', 'gba_emibios', 'bundled_file',
                                                     'report_folders'})
        # The identity trailer is bytes of the published file: a host input of every machine, beside publishing.
        self.assertEqual(inputs.role('retrorecomp.export_identity'), 'host')
        for system in inputs.SYSTEMS:
            self.assertIn('retrorecomp.export_identity', machine_names(system))
        self.assertIn('platforms', stamp_inputs.BUILD_MODULES)
        self.assertEqual(inputs.role('retrorecomp.platforms'), 'build')
        # What the batch publishes, and how, stayed on a stamped side: the host's publication.
        self.assertEqual(inputs.role('retrorecomp.publishing'), 'host')
        from retrorecomp import publishing
        self.assertTrue(callable(publishing.publish_build) and callable(publishing.stage_build))


class JudgeRequestTests(unittest.TestCase):
    """What a judge decides that shapes a conversion is in the request (the review of 1 December 2026)."""

    def parts(self, system, options):
        from types import SimpleNamespace
        from retrorecomp import freshness
        item = SimpleNamespace(system=system, path=Path('game.bin'), sha256='e' * 64, title='Game', cover=None)
        return freshness.request_parts(item, {'use_cover': False, 'passes': 3, 'frames': 1200, **options})

    def test_a_budget_change_reconverts_that_machine_at_that_level_only(self):
        from retrorecomp import scan_levels
        before = {(system, level): self.parts(system, {'scan_level': level} if level != 'standard' else {})['game']
                  for system in ('md', 'snes', 'nes', 'sms') for level in ('standard', 'extended')}
        real = scan_levels.console16_budget

        def changed(level, frames):
            value = real(level, frames)
            return {**value, 'demo_frames': value['demo_frames'] + 1} if level == 'extended' else value

        with patch.object(scan_levels, 'console16_budget', changed):
            after = {key: self.parts(key[0], {'scan_level': key[1]} if key[1] != 'standard' else {})['game'] for key in before}
        moved = {key for key in before if before[key] != after[key]}
        self.assertEqual(moved, {('md', 'extended'), ('snes', 'extended')})

    def test_every_budget_function_is_named_by_a_profile_and_every_name_exists(self):
        from retrorecomp import scan_levels
        functions = {name[:-len('_budget')] for name in vars(scan_levels) if name.endswith('_budget') and callable(getattr(scan_levels, name))}
        named = {profile.scan_budget for profile in ALL_PROFILES if profile.scan_budget}
        self.assertEqual(named, functions)
        for profile in ALL_PROFILES:
            for level in scan_levels.LEVELS:
                self.assertIn('long_routes', scan_levels.budget(profile.id, level))

    def test_the_judge_revision_is_in_the_game_part(self):
        from retrorecomp import freshness
        before = self.parts('gb', {})
        with patch.object(freshness, 'JUDGE_REVISION', freshness.JUDGE_REVISION + 1):
            after = self.parts('gb', {})
        self.assertNotEqual(before['game'], after['game'])
        self.assertEqual(before['host'], after['host'])


class SharedByAllTests(unittest.TestCase):
    def test_few_game_inputs_are_shared_by_every_machine(self):
        # 64 before this work (1 December 2026), 11 after: what every converter really runs (core, conversion_common,
        # feedback, knowledge, library, path_profiles, resources) and the profile machinery (systems.hooks and
        # systems.lookup as code, systems and systems.specs by value). A new one is a decision: say why in stamp_inputs.
        # 12 since 7 December 2026: native/platform_io.h, compiled by every machine on the player shell and included by the
        # excerpt of rrhk_input.c that ScummVM copies (stamp_inputs, ('family:shell', 'scummvm')).
        everyone = None
        for system in inputs.SYSTEMS:
            game = {name for name in machine_names(system)
                    if inputs.role(name) == 'game' and name.rsplit('.', 1)[-1] not in stamp_inputs.INTERFACE_MODULES}
            everyone = game if everyone is None else everyone & game
        self.assertEqual(everyone, {
            'retrorecomp.conversion_common', 'retrorecomp.core', 'retrorecomp.feedback', 'retrorecomp.knowledge',
            'retrorecomp.library', 'retrorecomp.path_profiles', 'retrorecomp.resources', 'retrorecomp.systems',
            'retrorecomp.systems.hooks', 'retrorecomp.systems.lookup', 'retrorecomp.systems.specs', 'native/platform_io.h'})


def unit_coverage_problems(system: str, build_files) -> list:
    """For a machine with stamp units: what a unit's build compiles (`build_files(unit)`, the native files it stages or
    compiles, and what they include) that its stamp does not list, and the files a unit owns that its build never uses.
    Either would let a unit's game change without its stamp moving, or move a unit for nothing."""
    listed = listed_native()
    problems = []
    for unit in inputs.stamp_units(system):
        stamp = set(inputs.manifest_names(system, unit))
        used = _closure(set(build_files(unit)), listed) | {name for name in build_files(unit) if name not in listed}
        problems += [(system, unit, 'compiled, not in its stamp', name) for name in sorted(used - stamp)]
        own = {name for owners, names in inputs.INPUTS.items() if isinstance(owners, tuple)
               and f'{system}/{unit}' in owners for name in names if name.startswith('native/')}
        problems += [(system, unit, 'owned, never compiled', name) for name in sorted(own - used)]
    return problems


class UnitCoverageTests(unittest.TestCase):
    def test_every_unit_s_stamp_covers_what_its_build_compiles(self):
        from retrorecomp import stamp_units
        for system in stamp_units.UNITS:
            with self.subTest(system):
                self.assertIn(system, stamp_units.BUILDS, 'a machine with units names the build of each unit')
                module, _, function = stamp_units.BUILDS[system].partition(':')
                self.assertEqual(unit_coverage_problems(system, getattr(importlib.import_module(module), function)), [])

    def test_the_check_sees_a_unit_file_compiled_by_another_unit(self):
        from retrorecomp import stamp_units
        files = {('dummyu',): ('native/dummyu_trunk.c',), ('dummyu/a',): ('native/dummyu_a.c',),
                 ('dummyu/b',): ('native/dummyu_b.c',)}
        builds = {'a': ['native/dummyu_trunk.c', 'native/dummyu_a.c'], 'b': ['native/dummyu_trunk.c', 'native/dummyu_b.c']}
        with patch.dict(stamp_units.UNITS, {'dummyu': ('board', {'A': 'a', 'B': 'b'})}), \
                patch.object(inputs, 'INPUTS', {**inputs.INPUTS, **files}):
            self.assertEqual(unit_coverage_problems('dummyu', builds.__getitem__), [])
            builds['a'].append('native/dummyu_b.c')          # unit a's build compiles b's board: its stamp would not see it
            self.assertEqual(unit_coverage_problems('dummyu', builds.__getitem__),
                             [('dummyu', 'a', 'compiled, not in its stamp', 'native/dummyu_b.c')])
            builds['b'].remove('native/dummyu_b.c')
            self.assertIn(('dummyu', 'b', 'owned, never compiled', 'native/dummyu_b.c'),
                          unit_coverage_problems('dummyu', builds.__getitem__))

if __name__ == '__main__':
    unittest.main()
