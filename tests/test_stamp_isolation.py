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
import importlib
import re
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import stamp_inputs
from retrorecomp.paths import ASSETS
from retrorecomp.systems import ALL_PROFILES, SystemProfile, get_profile

ROOT = Path(__file__).resolve().parents[1]
DIRECTIVE = re.compile(r'^\s*#\s*(\w+)\s*(.*)$')
SOURCE_SUFFIXES = ('.c', '.h', '.inc', '.cpp', '.hpp')
CMAKE_SOURCE = re.compile(r'[A-Za-z0-9_./${}-]+\.(?:c|h|inc|cpp|hpp)\b')
# A native file whose use no build names in a literal: the Master System and Game Gear build runs CMake on the folder
# sega8_conversion.prepare_native_source copies native/ into (`cmake -S <that folder>`), which is native/CMakeLists.txt.
UNNAMED_ROOTS = {'native/CMakeLists.txt': ('sms', 'gg')}
# Shared ownerships this scan cannot confirm, kept as they were (fail closed: an owner too many moves a stamp too often, never
# too rarely) until the machine's specialist reviews them. Each is a (file, machine) pair; a new pair fails the test.
TO_REVIEW = {
    # The 68000 family (`family:m68000`, every machine whose profile declares a 68000) owns the Neo Geo build's 68000 backend;
    # the scan sees it compiled by the Neo Geo build only (Neo Geo, CPS-1, CPS-2), and by the family's own check harness.
    **{('native/m68000_backend.c', system): 'family:m68000' for system in ('amiga', 'atarist', 'md', 'x68')},
    # The X68000 shares the Neo Geo's native 68000 steps (`shares:neogeo_native`); its code generator writes the include of
    # neogeo_native.h into generated text, which no literal names.
    **{(name, 'x68'): 'shares:neogeo_native' for name in ('native/neogeo_native.c', 'native/neogeo_native.h',
                                                          'native/neogeo_reference.h')},
    # emu2413's pin record (upstreams.py reads it; the build compiles the two sources beside it).
    **{('native/msx_machine/emu2413/revision.json', system): 'upstream pin' for system in ('msx', 'msx2', 'msx2plus')},
}
# Files declared out of the stamps that a converter module names without building them into a game: the Amiga's bus model
# in shadow is hashed into the paths' engine identity (amiga_knowledge.NATIVE_INPUTS), not compiled.
NAMED_BUT_NOT_BUILT = {('retrorecomp.amiga_knowledge', 'native/amiga_machine/amiga_bus.cpp'),
                       ('retrorecomp.amiga_knowledge', 'native/amiga_machine/amiga_bus.h'),
                       # The converter's own CHD reader, built with the converter's toolchain for the converter (NOT_INPUTS says why).
                       ('retrorecomp.chd_native', 'native/chd_sectors/chd_sectors.c')}


def owners_of(name) -> set:
    return {system for system in inputs.SYSTEMS if name in inputs.manifest_names(system)}


def listed_native() -> set:
    return {name for name in inputs.manifest_names() if name.startswith('native/')}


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
    try:
        text = (ASSETS / name).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return set()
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
        return out
    for include in re.findall(r'^\s*#\s*include\s*"([^"]+)"', text, re.M):
        resolved = _resolve_c(name, include, listed)
        if resolved:
            out.add(resolved)
    return out


def module_references(module: str, listed: set) -> set:
    """The listed native files a converter module names in a string literal (docstrings aside): 'native/a/b.c', 'a/b.c'
    (below native/) or a bare top-level name ('platform_io.c'; 'CMakeLists.txt' alone names every project's own)."""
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
    return out


def reached(system: str, listed: set) -> set:
    """The native files one machine's build can use: what its converter modules name, what the profile says it compiles
    (the player shell for a machine built on it, its host-kit adapter), then everything those include or list."""
    import retrorecomp.hostkit as hostkit
    profile = get_profile(system)
    roots = {name for name, systems in UNNAMED_ROOTS.items() if system in systems}
    for name in inputs.manifest_names(system):
        if name.startswith('retrorecomp.') and name not in stamp_inputs.VALUE_MODULES:
            roots |= module_references(name, listed)
    if profile.shell_notices:
        roots |= {'native/hostkit/' + name for name in (*hostkit.HEADERS, *hostkit.SHELL, *hostkit.SHELL_INCLUDED)}
    if profile.host_adapter:
        roots.add('native/hostkit/' + profile.host_adapter)
    # Its check harnesses are built by its self-tests: what only they include is still this machine's.
    roots |= {name for name in inputs.manifest_names(system) if name in listed and '_checks.' in name}
    seen, stack = set(), [name for name in roots if name in listed]
    while stack:
        name = stack.pop()
        if name not in seen:
            seen.add(name)
            stack.extend(native_references(name, listed) - seen)
    return seen


class NativeOwnershipTests(unittest.TestCase):
    """The owners of a native file are the machines whose build compiles, includes or reads it."""

    @classmethod
    def setUpClass(cls):
        cls.listed = listed_native()
        cls.owners = {name: owners_of(name) for name in inputs.manifest_names()}

    def test_a_file_a_machine_owns_brings_what_it_includes(self):
        # A check harness (`*_checks.*`) is never compiled into a game: what it includes is the business of its self-test.
        missing = []
        for name in sorted(self.listed):
            if inputs.role(name) != 'game' or name.endswith(('CMakeLists.txt', '.cmake')) or '_checks.' in name:
                continue
            for include in unconditional_includes(name, self.listed):
                lacking = self.owners[name] - self.owners.get(include, set())
                if lacking:
                    missing.append((name, include, sorted(lacking)))
        self.assertEqual(missing, [], 'a machine that owns a file must own what it includes (stamp_inputs.INPUTS)')

    def test_every_native_file_a_converter_module_names_is_owned_by_a_machine_that_runs_it(self):
        gaps = []
        for module in sorted(name for name in inputs.manifest_names()
                             if name.startswith('retrorecomp.') and name not in stamp_inputs.VALUE_MODULES):
            runners = self.owners[module]
            for name in sorted(module_references(module, self.listed)):
                if not (self.owners.get(name, set()) & runners):
                    gaps.append((module, name))
        self.assertEqual(gaps, [], 'a build names a native file none of its machines owns: list it with its owners')

    def test_no_file_declared_out_of_the_stamps_is_staged_by_a_converter_module(self):
        # banked_reference_state.inc was declared out while five machines of the Z80 chain pasted it into their step loop.
        out = [name for name in stamp_inputs.NOT_INPUTS if name.startswith('native/') and not name.endswith(('/', '-', '_'))]
        named = []
        for module in sorted(name for name in inputs.manifest_names() if name.startswith('retrorecomp.')
                             and name not in stamp_inputs.VALUE_MODULES):
            found = module_references(module, set(out))
            named += [(module, name) for name in sorted(found) if (module, name) not in NAMED_BUT_NOT_BUILT]
        self.assertEqual(named, [])

    def test_no_machine_owns_a_shared_native_file_its_build_never_uses(self):
        # Files owned by several machines (a machine's own files are its own business). A check harness (`*_checks.*`) is
        # built by its self-test, never by a game: its owners are the machines whose code it checks.
        unused = []
        reach = {system: reached(system, self.listed) for system in sorted(inputs.SYSTEMS)}
        for name in sorted(self.listed):
            owners = self.owners[name]
            if inputs.role(name) != 'game' or len(owners) < 2 or '_checks.' in name:
                continue
            unused += [(name, system) for system in sorted(owners)
                       if name not in reach[system] and (name, system) not in TO_REVIEW]
        self.assertEqual(unused, [], 'a shared native file is owned by a machine whose build never uses it')
        stale = sorted(pair for pair in TO_REVIEW if pair[1] in self.owners.get(pair[0], ()) and pair[0] in reach[pair[1]])
        self.assertEqual(stale, [], 'confirmed by the scan now: remove from TO_REVIEW')

    def test_no_owner_key_is_written_twice_in_the_manifest(self):
        # A dict literal keeps the last of two equal keys: the first group would vanish from every stamp without a word.
        tree = ast.parse(Path(stamp_inputs.__file__).read_text(encoding='utf-8'))
        call = next(node for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == '_resolve')
        keys = [ast.unparse(key) for key in call.args[0].keys]
        self.assertEqual(sorted({key for key in keys if keys.count(key) > 1}), [])

    def test_the_former_shared_runtime_has_its_real_owners(self):
        shell = {profile.id for profile in ALL_PROFILES if profile.shell_notices}
        self.assertEqual(self.owners['native/platform_io.c'], shell)
        self.assertNotIn('scummvm', shell)
        self.assertEqual(self.owners['native/banked_runtime.inc'], set(stamp_inputs.sharing('z80_main')))
        for name in ('native/CMakeLists.txt', 'native/launcher.c', 'native/lightphaser.c', 'native/learning.c'):
            self.assertEqual(self.owners[name], {'sms', 'gg'}, name)
        self.assertEqual(self.owners['native/banked_reference_state.inc'], set(stamp_inputs.sharing('z80_chain_glue')))
        self.assertEqual(self.owners['retrorecomp.cartridge16'], {'md', 'snes'})
        self.assertEqual(self.owners['retrorecomp.sega8_conversion'], {'sms', 'gg'})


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
        return {system: inputs.role_stamps(system)['game'] for system in sorted(inputs.SYSTEMS)}

    def own_file(self, system):
        """A listed game file only this machine owns, if it has one."""
        for name in inputs.manifest_names(system):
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
                self.assertNotEqual(after[system], before[system])
                self.assertEqual({key: value for key, value in after.items() if key != system},
                                 {key: value for key, value in before.items() if key != system})
        self.assertGreaterEqual(tried, 15)      # the others own no file alone (their profile values are tested below)

    def test_a_value_one_machine_sets_on_its_profile_moves_its_game_stamp_only(self):
        before = self.games()
        for profile in ALL_PROFILES:
            with self.subTest(system=profile.id), patch.object(profile, 'scope_note', profile.scope_note + ' (edited)'):
                after = self.games()
                self.assertNotEqual(after[profile.id], before[profile.id])
                self.assertEqual({key: value for key, value in after.items() if key != profile.id},
                                 {key: value for key, value in before.items() if key != profile.id})


class ProfileFieldTests(unittest.TestCase):
    def stamps(self):
        return {system: inputs.role_stamps(system) for system in sorted(inputs.SYSTEMS)}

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
        self.assertEqual(moved, keeping)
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
                        continue                                    # a constant: hashed by value (`_module_constants`)
                    self.assertIsInstance(node, ast.ClassDef, 'only declarations: logic goes to systems/hooks.py or lookup.py')
                    for item in node.body:
                        self.assertTrue(isinstance(item, ast.AnnAssign)
                                        or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant)),
                                        f'{node.name}: fields and a docstring only (line {item.lineno})')
                    for decorator in node.decorator_list:
                        self.assertIn(ast.unparse(decorator), ('dataclass(frozen=True)', 'dataclass'))


class NewMachineTests(unittest.TestCase):
    def test_registering_one_more_machine_moves_no_existing_stamp(self):
        from retrorecomp.systems import Cpu, registry
        before = {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in sorted(inputs.SYSTEMS)}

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
                after = {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in before}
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
        before = {system: inputs.role_stamps(system) for system in sorted(inputs.SYSTEMS)}
        real = inputs._code_digest

        def edited(name, *rest):
            return 'edited' if name.rsplit('.', 1)[-1] in stamp_inputs.JUDGE_MODULES else real(name, *rest)

        # Whatever a judge module's code becomes, and even if it were listed by mistake, no stamp reads it.
        manifest = {**inputs.INPUTS, stamp_inputs.ALL: (*inputs.INPUTS[stamp_inputs.ALL],
                                                        *('retrorecomp.' + name for name in sorted(stamp_inputs.JUDGE_MODULES)))}
        with patch.object(inputs, '_code_digest', side_effect=edited), patch.object(inputs, 'INPUTS', manifest):
            self.assertEqual({system: inputs.role_stamps(system) for system in before}, before)

    def test_the_judges_are_the_reviewed_ones(self):
        self.assertEqual(stamp_inputs.JUDGE_MODULES,
                         {'freshness', 'batch', 'scan_levels', 'random_routes', 'paths', 'export_identity'})
        self.assertIn('platforms', stamp_inputs.BUILD_MODULES)
        self.assertEqual(inputs.role('retrorecomp.platforms'), 'build')
        # What the batch publishes, and how, stayed on a stamped side: the host's publication.
        self.assertEqual(inputs.role('retrorecomp.publishing'), 'host')
        from retrorecomp import publishing
        self.assertTrue(callable(publishing.publish_build) and callable(publishing.stage_build))


class SharedByAllTests(unittest.TestCase):
    def test_few_game_inputs_are_shared_by_every_machine(self):
        # 64 before this work (1 December 2026), 11 after: what every converter really runs (core, conversion_common,
        # feedback, knowledge, library, path_profiles, resources) and the profile machinery (systems.hooks and
        # systems.lookup as code, systems and systems.specs by value). A new one is a decision: say why in stamp_inputs.
        everyone = None
        for system in inputs.SYSTEMS:
            game = {name for name in inputs.manifest_names(system)
                    if inputs.role(name) == 'game' and name.rsplit('.', 1)[-1] not in stamp_inputs.INTERFACE_MODULES}
            everyone = game if everyone is None else everyone & game
        self.assertEqual(everyone, {
            'retrorecomp.conversion_common', 'retrorecomp.core', 'retrorecomp.feedback', 'retrorecomp.knowledge',
            'retrorecomp.library', 'retrorecomp.path_profiles', 'retrorecomp.resources', 'retrorecomp.systems',
            'retrorecomp.systems.hooks', 'retrorecomp.systems.lookup', 'retrorecomp.systems.specs'})


if __name__ == '__main__':
    unittest.main()
