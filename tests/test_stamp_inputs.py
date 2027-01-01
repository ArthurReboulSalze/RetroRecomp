"""Stamps hash explicit lists and normalised text, never what happens to be on disk (docs/STANDARDS.md rule 5)."""
import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import machine_inputs, stamp_inputs
from retrorecomp.paths import ASSETS

ROOT = Path(__file__).resolve().parents[1]
CONSOLES = ('sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'x68', 'cps1')
# Output of the algorithm on the synthetic input of AlgorithmTests. If it changes, the stamps of every
# game change: bump compilation_inputs.STAMP_LABEL on purpose, then update these values.
PINNED_SYNTHETIC = {
    # Label v4 (7 December 2026, stamps after 1.15.0 P6: modules hashed by their syntax tree); the seed names the label.
    'game': '00eb88cd64e160963a1ff07b0e911e6555f9429ef347241da67e220f564292a7',
    'host': 'b53e84bd338d5d992269664223204fd6be0c31145f419803126f8c8b2745aa52',
    'build': '799527dd96ef4ca8e2801435c3bbd0f52d2d3969870656db2116ff4fb3533810',
}


def tracked_files():
    try:
        done = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return [name for name in done.stdout.decode('utf-8').split('\0') if name]


def module_name(path):
    name = path[:-3].replace('/', '.')
    return name[:-len('.__init__')] if name.endswith('.__init__') else name


class WorkTree:
    """A temporary copy of every listed file, standing in for the bundle root."""

    def setUpTree(self, crlf=False):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in inputs.manifest_names():
            if name.startswith('retrorecomp.'):
                continue
            data = (ASSETS / name).read_bytes()
            if crlf and inputs._file_kind(name) == 'text':
                data = data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        patched = patch('retrorecomp.paths.ASSETS', self.root); patched.start(); self.addCleanup(patched.stop)

    def stamps(self):
        return {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in CONSOLES}


class ManifestTests(unittest.TestCase):
    def test_each_machine_lists_what_it_owns_alone_in_its_own_file(self):
        from retrorecomp.systems import system_ids
        self.assertEqual(sorted(machine_inputs.MACHINES), sorted(system_ids()),
                         'a registered machine has its retrorecomp/machine_inputs/inputs_<machine>.py')
        folder = Path(machine_inputs.__file__).parent
        self.assertEqual({path.stem for path in folder.glob('*.py')}, {'__init__', *machine_inputs.MODULES})
        self.assertLessEqual({'machine_inputs', *machine_inputs.MODULES}, stamp_inputs.INTERFACE_MODULES)

    def test_a_machine_file_that_names_another_owner_is_refused(self):
        module = importlib.import_module('retrorecomp.machine_inputs.inputs_md')
        for owners in (('md', 's32x'), ('nes',), ('konami/base',), ()):
            with self.subTest(owners), patch.object(module, 'INPUTS', {owners: ('native/planar_rows.h',)}), self.assertRaises(ValueError):
                machine_inputs.entries()

    def test_the_manifest_itself_refuses_what_would_lose_a_file(self):
        # At import, not in a test only: a group of one machine left in the shared table (an old branch merged with no conflict) would
        # win over the machine's own, or lose to it, and a machine without its file would have fewer inputs, both without a word.
        shared = stamp_inputs.SHARED_INPUTS
        self.assertEqual(stamp_inputs._resolve(machine_inputs.manifest(shared)), stamp_inputs.INPUTS)
        for owners in (('nes',), ('md',), ('konami/base',), ('konami/base', 'konami/xmen')):
            with self.subTest(owners), self.assertRaisesRegex(ValueError, 'machine_inputs/inputs_' + owners[0].partition('/')[0]):
                machine_inputs.manifest({**shared, owners: ('native/planar_rows.h',)})
        with patch.object(machine_inputs, 'MACHINES', (*machine_inputs.MACHINES, 'newmachine')), \
                patch.object(machine_inputs, 'MODULES', (*machine_inputs.MODULES, 'inputs_newmachine')), self.assertRaises(ImportError):
            machine_inputs.manifest(shared)

    def test_every_tracked_input_is_listed_or_declared_out(self):
        tracked = tracked_files()
        if tracked is None:
            self.skipTest('not a git checkout')
        listed = set(inputs.manifest_names())
        stray = [name for name in tracked
                 if name.startswith(('native/', 'assets/', 'profiles/', 'licenses/'))
                 and name not in listed and name not in stamp_inputs.SLICED_FILES
                 and not name.startswith(stamp_inputs.NOT_INPUTS)]
        self.assertEqual(stray, [], 'add each file to its machine\'s retrorecomp/machine_inputs/inputs_<machine>.py, to SHARED_INPUTS '
                                    '(retrorecomp/stamp_inputs.py) when several machines own it, or to NOT_INPUTS (stamp_exclusions.py)')
        # A sliced file (an arcade catalogue) is in no machine's stamp: each game hashes its own set's record instead.
        self.assertFalse(listed & stamp_inputs.SLICED_FILES)
        self.assertFalse(stamp_inputs.SLICED_FILES & set(stamp_inputs.NOT_INPUTS))
        self.assertLessEqual(stamp_inputs.SLICED_FILES, set(tracked))
        modules = [module_name(name) for name in tracked if name.startswith('retrorecomp/') and name.endswith('.py')
                   and name != 'retrorecomp/__init__.py']
        unhashed = stamp_inputs.INTERFACE_MODULES | stamp_inputs.JUDGE_MODULES
        unlisted = [name for name in modules if name not in listed and name.rsplit('.', 1)[-1] not in unhashed]
        self.assertEqual(unlisted, [], 'add each module to its machine\'s retrorecomp/machine_inputs/inputs_<machine>.py, or to SHARED_INPUTS, '
                                       'INTERFACE_MODULES or JUDGE_MODULES in retrorecomp/stamp_inputs.py')
        # The complete public list is embedded in no game: each game embeds its own components' notices (test_game_notices.py).
        self.assertNotIn('THIRD_PARTY_NOTICES.md', listed)
        for name in listed:
            if not name.startswith('retrorecomp.'):
                self.assertIn(name, tracked, name + ' is listed but not tracked')
            else:
                self.assertIn(name, modules, name + ' is listed but is no tracked module')

    def test_the_lists_are_consistent(self):
        names = [name for listed in stamp_inputs.INPUTS.values() for name in listed]
        self.assertEqual(len(names), len(set(names)), 'a name is listed twice')
        listed = set(names)
        self.assertFalse(listed & set(stamp_inputs.NOT_INPUTS))
        interface = {name for name in listed if name.rsplit('.', 1)[-1] in stamp_inputs.INTERFACE_MODULES
                     and name.startswith('retrorecomp')}
        self.assertEqual(interface, set(), 'a module cannot be both listed and an interface module')
        judges = {name for name in listed if name.rsplit('.', 1)[-1] in stamp_inputs.JUDGE_MODULES and name.startswith('retrorecomp')}
        self.assertEqual(judges, set(), 'a module cannot be both listed and a judge module')
        self.assertFalse(stamp_inputs.JUDGE_MODULES & stamp_inputs.INTERFACE_MODULES)
        self.assertFalse(stamp_inputs.JUDGE_MODULES & (stamp_inputs.HOST_MODULES | stamp_inputs.BUILD_MODULES))
        for module in stamp_inputs.HOST_MODULES | stamp_inputs.BUILD_MODULES:
            self.assertTrue(any(name.endswith('.' + module) for name in listed), module)
        for name in stamp_inputs.HOST_NATIVE:
            self.assertIn('native/' + name, listed)
        from retrorecomp.systems import system_ids
        for key in stamp_inputs.INPUTS:
            self.assertTrue(key == stamp_inputs.ALL or {owner.split('/')[0] for owner in key} <= set(system_ids()), key)
        for name in listed:
            if not name.startswith('retrorecomp'):
                inputs._file_kind(name)  # every listed type is classified as text or binary

    def test_the_manifest_is_the_only_place_an_owner_is_stated(self):
        # There is no default scope by file name any more (the old `owners()` rules): a name's owners are the
        # consoles whose list holds it, and every listed name has at least one.
        self.assertFalse(hasattr(inputs, 'owners'))
        from retrorecomp.systems import system_ids
        names = {system: inputs.machine_names(system) for system in system_ids()}
        for name in inputs.manifest_names():
            owners = [system for system in system_ids() if name in names[system]]
            self.assertTrue(owners, name)

    def test_each_profile_module_is_owned_by_at_least_the_consoles_it_defines(self):
        from retrorecomp.systems import ALL_PROFILES
        defined = {}
        for profile in ALL_PROFILES:
            defined.setdefault(type(profile).__module__, set()).add(profile.id)
        for module, systems in defined.items():
            owners = {profile.id for profile in ALL_PROFILES if module in inputs.machine_names(profile.id)}
            # Possibly by more: other consoles share a profile module (Neo Geo and CPS-1 link the 16-bit family's).
            self.assertLessEqual(systems, owners, module)

    def test_the_cpu_family_group_follows_the_profiles(self):
        from retrorecomp.systems import ALL_PROFILES
        family = tuple(profile.id for profile in ALL_PROFILES if any(cpu.arch == 'm68000' for cpu in profile.cpus))
        self.assertEqual(family, stamp_inputs.M68000_FAMILY)
        self.assertEqual(tuple(system for system in family if system in CONSOLES), ('md', 'ng', 'x68', 'cps1'))
        self.assertIn(family, stamp_inputs.INPUTS)
        names = {profile.id: inputs.machine_names(profile.id) for profile in ALL_PROFILES}
        for name in stamp_inputs.INPUTS[family]:
            for system in names:
                self.assertEqual(system in family, name in names[system], (name, system))

    def test_the_shared_groups_are_the_ones_the_profiles_name(self):
        from retrorecomp.systems import ALL_PROFILES
        used = {group for profile in ALL_PROFILES for group in profile.stamp_groups}
        self.assertEqual(used, stamp_inputs.SHARED_GROUPS, 'a profile names a group nobody defines, or a group has no machine')
        # The reuse chains of the nine consoles of 1.6.2, now stated by the profiles.
        # 1.20.0: the small helpers left the Mega Drive's modules, so each is owned by its machines only.
        owners = lambda name: {system for system in inputs.SYSTEMS if name in inputs.machine_names(system)}
        self.assertEqual(owners('retrorecomp.megadrive_codegen'), {'md', 's32x'})
        # An edit of the Mega Drive's profile, build or quick states converts no PC Engine, PlayStation, CD-i, Neo Geo, CPS or arcade game again.
        for name in ('console16', 'console16_optimization', 'console16_state', 'systems.console16'):
            self.assertEqual(owners('retrorecomp.' + name), {'md', 'snes', 's32x'}, name)
        self.assertFalse(owners('retrorecomp.pinned_text') & {'pce', 'pcecd', 'cdi', 'psx'}, 'none of them imports it')
        self.assertEqual(owners('retrorecomp.gun16_runtime'), {'md', 'snes', 's32x', 'megacd'})
        self.assertEqual(owners('native/gun16.c'), {'md', 'snes', 's32x', 'megacd'})
        self.assertEqual(sorted(stamp_inputs.sharing('conversion_gates')),
                         sorted(('sms', 'gg', 'gb', 'gbc', 'nes', 'md', 'snes', 'ng', 'x68', 'cps1', 'cps2', 'pce', 'pcecd', 'gba', 'amiga', 'a1200', 'atarist', 'n64', 'psx', 'msx', 'msx2', 'msx2plus', 'sg1000', 'zxs', 'coleco', 'cpc', 'konami', 'sys16', 'sys18', 'sys32', 'megacd', 's32x', 'cdi', 'cd32', 'cdtv', 'xboard', 'yboard', 'sys24', 'gx400', 'saturn', 'c64', 'mitchell', 'gnw')))  # the NES joined in 1.6.6, the CPS-2 and the PC Engine in 1.6.9, the Amiga in 1.7, the Atari ST in 1.7.1, the Nintendo 64 after, the MSX and MSX2 with their stage 8
        self.assertEqual(stamp_inputs.sharing('guns16')[:2], ('md', 'snes'))
        self.assertEqual(stamp_inputs.RR16_FAMILY[:4], ('md', 'snes', 'ng', 'cps1'))
        self.assertEqual(stamp_inputs.HOST_KIT_FAMILY[:8], ('sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'cps1'))

    def test_the_host_adapters_and_profile_modules_come_from_the_profiles(self):
        from retrorecomp.systems import ALL_PROFILES
        for profile in ALL_PROFILES:
            names = inputs.machine_names(profile.id)
            self.assertIn('retrorecomp.systems.' + type(profile).__module__.rsplit('.', 1)[-1], names, profile.id)
            if profile.host_adapter:
                self.assertIn('native/hostkit/' + profile.host_adapter, names, profile.id)
                self.assertEqual(inputs.role('native/hostkit/' + profile.host_adapter), 'host')

    def test_the_registration_list_is_an_interface_module_and_the_profile_data_is_game_side(self):
        self.assertIn('registry', stamp_inputs.INTERFACE_MODULES)
        self.assertFalse([name for name in inputs.manifest_names() if name.endswith('systems.registry')])
        self.assertEqual(inputs.role('retrorecomp.systems.specs'), 'game')
        for system in CONSOLES:
            self.assertIn('retrorecomp.systems.specs', inputs.manifest_names(system))

    def test_everything_listed_is_bundled_in_the_executable(self):
        from tools.prepare_publication import BUNDLED_FILES, PUBLIC_MODULES
        for name in inputs.manifest_names():
            if name.startswith('retrorecomp'):
                self.assertIn(name, PUBLIC_MODULES)
            else:
                self.assertIn(name, BUNDLED_FILES, name + ' is a stamp input missing from the executable')
        for name in stamp_inputs.SLICED_FILES:
            self.assertIn(name, BUNDLED_FILES, name + ' is a sliced file missing from the executable')

    def test_the_definition_of_the_stamps_is_not_an_input(self):
        for system in CONSOLES:
            names = {name for name, _ in inputs.input_fingerprints(system)}
            self.assertFalse({'retrorecomp.compilation_inputs', 'retrorecomp.stamp_inputs'} & names, system)
        self.assertLessEqual({'compilation_inputs', 'stamp_inputs'}, stamp_inputs.INTERFACE_MODULES)

    def test_the_x68000_sdk_tools_are_listed(self):
        from retrorecomp.x68000_conversion import SDK_TOOLS
        self.assertEqual({name for name in inputs.manifest_names('x68') if name.startswith('tools/')},
                         {'tools/' + name for name in SDK_TOOLS})
        for name in ('retrorecomp.neogeo_codegen', 'retrorecomp.m68000_decoder_tool', 'retrorecomp.engine_checkouts', 'native/neogeo_native.h',
                     'native/neogeo_native.c', 'native/md_prefetch.inc'):
            self.assertIn(name, inputs.manifest_names('x68'))

    def test_the_package_qualification_hook_covers_the_nine_consoles(self):
        with tempfile.TemporaryDirectory() as folder:
            for command, expected in (('_compilation-stamps', inputs.engine_stamp),
                                      ('_compilation-inputs', lambda system, *unit: [list(pair) for pair in inputs.input_fingerprints(system, *unit)])):
                out = Path(folder) / (command + '.json')
                subprocess.run([sys.executable, '-B', str(ROOT / 'RetroRecomp.py'), command, str(out)], cwd=ROOT, check=True)
                written = json.loads(out.read_text(encoding='utf-8'))
                from retrorecomp.compatibility import released_keys
                from retrorecomp.systems import system_ids
                keys = [key for system in system_ids() for key in released_keys(system)]        # one a machine, or one a unit
                self.assertEqual(sorted(written), sorted(keys))
                self.assertEqual(written, {key: expected(*key.split('/', 1)) for key in keys})

    def test_stamps_do_not_enumerate_the_disk(self):
        with patch('pkgutil.iter_modules', side_effect=AssertionError('modules are listed, not discovered')):
            self.assertEqual(len(inputs.engine_stamp('sms')), 64)

    def test_text_line_ends_are_pinned_by_gitattributes(self):
        attributes = (ROOT / '.gitattributes').read_text(encoding='utf-8')
        for pattern in ('CMakeLists.txt', '*.cmake', '*.json', '*.txt', '*.c', '*.h', '*.inc', '*.md', '*.py', '*.toml'):
            self.assertRegex(attributes, r'(?m)^' + pattern.replace('.', r'\.').replace('*', r'\*') + r' text eol=lf\s*$')
        for name in stamp_inputs.RAW_FILES:
            self.assertRegex(attributes, r'(?m)^' + name.replace('.', r'\.') + r' -text\b')
        tracked = tracked_files()
        if tracked is None:
            self.skipTest('not a git checkout')
        # Every tracked file is listed and ours are kept here: their names together are longer than a Windows command line may be (32,767 characters).
        listing = subprocess.run(['git', 'ls-files', '--eol', '-z'], cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8')
        listed = set(tracked) & set(inputs.manifest_names())
        entries = [entry for entry in filter(None, listing.split('\0')) if entry.split('\t', 1)[1] in listed]
        self.assertEqual(len(entries), len(listed))
        for entry in entries:
            info, name = entry.split('\t', 1)
            if inputs._file_kind(name) == 'text' and name not in stamp_inputs.RAW_FILES:
                self.assertTrue(info.startswith('i/lf') or info.startswith('i/none'), entry)
                # The working tree too: the state-ABI keys of several machines hash these files as they are on disk, so a
                # stale CRLF copy (checked out before the LF rule) gives that checkout another key than a player's build
                # (16 Nov 2026: 36 such files in the main checkout). Fix: delete the file and `git checkout -- <file>`.
                self.assertNotIn('w/crlf', info.split(), entry)


class ReproducibleTests(WorkTree, unittest.TestCase):
    """What lies beside the listed files, and the line ends they carry, change no stamp."""

    def test_a_crlf_copy_gives_the_stamps_of_the_original(self):
        reference = {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in CONSOLES}
        self.setUpTree(crlf=True)
        self.assertEqual(self.stamps(), reference)

    def test_files_that_are_not_listed_change_no_stamp(self):
        self.setUpTree()
        before = self.stamps()
        for stray in ('native/dummy_untracked.c', 'native/x68000_reference/dummy_untracked.c',
                      'native/x68000_native/dummy_untracked.inc', 'native/x68000_machine/dummy_untracked.h',
                      'native/x68000_reference/adapt_upstream.cmake', 'assets/dummy.png', 'licenses/dummy.md',
                      'profiles/dummy.toml', 'tools/x68000_dummy.py'):
            path = self.root / stray
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('stray file ' + stray, encoding='utf-8')
        self.assertEqual(self.stamps(), before)

    def test_the_x68000_sdk_stamp_ignores_stray_files_and_line_ends(self):
        from retrorecomp.x68000_conversion import sdk_stamp
        self.setUpTree()
        before = (sdk_stamp(), sdk_stamp('game'))
        for stray in ('native/x68000_reference/dummy.c', 'native/x68000_native/dummy.c', 'native/x68000_machine/dummy.c'):
            (self.root / stray).write_text('stray', encoding='utf-8')
        self.assertEqual((sdk_stamp(), sdk_stamp('game')), before)
        # A listed file moves it; the player shell moves the full stamp only.
        (self.root / 'native/hostkit/adapters/rrhk_x68k.inc').write_text('new menu', encoding='utf-8')
        self.assertEqual(sdk_stamp('game'), before[1])
        self.assertNotEqual(sdk_stamp(), before[0])
        (self.root / 'native/x68000_reference/probe.c').write_text('new probe', encoding='utf-8')
        self.assertNotEqual(sdk_stamp('game'), before[1])

    def test_a_listed_file_that_is_missing_is_an_error_not_a_skip(self):
        self.setUpTree()
        (self.root / 'native/x68000_reference/probe.c').unlink()
        with self.assertRaises(ValueError):
            inputs.engine_stamp('x68')
        self.assertEqual(len(inputs.engine_stamp('sms')), 64)  # other consoles do not own it
        with patch.object(inputs, 'INPUTS', {**inputs.INPUTS, ('sms',): ('native/unknown_type.xyz',)}):
            (self.root / 'native/unknown_type.xyz').write_text('x', encoding='utf-8')
            with self.assertRaises(ValueError):
                inputs.engine_stamp('sms')

    def test_adding_a_console_file_list_entry_moves_only_that_console(self):
        self.setUpTree()
        before = self.stamps()
        (self.root / 'native/gb_new_file.c').write_text('new Game Boy file', encoding='utf-8')
        self.assertEqual(self.stamps(), before)  # on disk only: ignored
        listed = {**stamp_inputs.INPUTS, ('gb',): (*stamp_inputs.INPUTS[('gb',)], 'native/gb_new_file.c')}
        with patch.object(inputs, 'INPUTS', listed):
            after = self.stamps()
        self.assertNotEqual(before['gb'], after['gb'])
        for system in CONSOLES:
            if system != 'gb':
                self.assertEqual(before[system], after[system], system)

    def test_a_listed_file_that_changes_moves_only_its_owners(self):
        self.setUpTree()
        before = self.stamps()
        (self.root / 'native/hostkit/adapters/rrhk_gb.inc').write_text('new Game Boy menu', encoding='utf-8')
        after = self.stamps()
        self.assertNotEqual(before['gb'][0], after['gb'][0])
        self.assertNotEqual(before['gb'][1]['host'], after['gb'][1]['host'])
        self.assertEqual(before['gb'][1]['game'], after['gb'][1]['game'])
        for system in CONSOLES:
            if system != 'gb':
                self.assertEqual(before[system], after[system], system)

    def test_save_state_and_compiler_signatures_follow_the_listed_files_only(self):
        from retrorecomp import console16_state, sega8_conversion
        self.setUpTree()
        game = self.root / 'game'
        game.mkdir()
        project = self.root / 'project'
        project.mkdir()
        (project / 'retro_md_game.h').write_text('#define X 1\n')
        rom = SimpleNamespace(sha256='d' * 64)

        def abi():
            console16_state.write_config(project, rom, 'md', 'Test', {})
            return (project / 'retro16_state_config.h').read_text(encoding='ascii')

        before = (abi(), sega8_conversion.compiler_signature(game))
        for stray in ('native/dummy_untracked.c', 'native/dummy_untracked.h'):
            (self.root / stray).write_text('stray', encoding='utf-8')
        self.assertEqual((abi(), sega8_conversion.compiler_signature(game)), before)
        # Another console's file moves neither; a shared or own file moves them.
        (self.root / 'native/hostkit/adapters/rrhk_gb.inc').write_text('new Game Boy menu', encoding='utf-8')
        self.assertEqual((abi(), sega8_conversion.compiler_signature(game)), before)
        (self.root / 'native/md_prefetch.inc').write_text('new pipeline', encoding='utf-8')
        self.assertNotEqual(abi(), before[0])
        self.assertEqual(sega8_conversion.compiler_signature(game), before[1])
        (self.root / 'native/CMakeLists.txt').write_text('new shared build file', encoding='utf-8')
        self.assertNotEqual(sega8_conversion.compiler_signature(game), before[1])
        # The same text with CRLF line ends is the same input.
        text = (self.root / 'native/CMakeLists.txt').read_bytes()
        signature, state = sega8_conversion.compiler_signature(game), abi()
        (self.root / 'native/CMakeLists.txt').write_bytes(text.replace(b'\n', b'\r\n'))
        self.assertEqual((abi(), sega8_conversion.compiler_signature(game)), (state, signature))


class InterfaceListTests(unittest.TestCase):
    def test_registering_an_interface_module_changes_no_stamp(self):
        before = {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in CONSOLES}
        registered = inputs.INTERFACE_MODULES | {'a_new_interface_module', 'another_one'}
        with patch.object(inputs, 'INTERFACE_MODULES', registered), \
                patch.object(stamp_inputs, 'INTERFACE_MODULES', registered):
            after = {system: (inputs.engine_stamp(system), inputs.role_stamps(system)) for system in CONSOLES}
        self.assertEqual(before, after)

    def test_legacy_stamps_and_the_role_tables_are_not_inputs(self):
        before = {system: inputs.role_stamps(system) for system in CONSOLES}
        with patch.dict(inputs.LEGACY_GAME_STAMPS, {'sms': ('f' * 64,), 'x68': ('e' * 64,)}):
            self.assertEqual(before, {system: inputs.role_stamps(system) for system in CONSOLES})


class AlgorithmTests(unittest.TestCase):
    """The algorithm is not hashed (it is an interface module); this pins its output instead."""

    def test_the_stamp_of_a_synthetic_input_is_pinned(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        files = {'native/retro_menu.c': b'menu\r\nsecond line\r\n', 'native/launcher.c': b'launcher\n',
                 'assets/Retro-Recomp.ico': b'\x00\x01\r\n\x02', 'assets/neogeo-catalogue.json': b'{"a":1}\r\n'}
        for name, data in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(data)
        manifest = {inputs.ALL: ('retrorecomp.core', 'retrorecomp.toolchain', *files)}
        with patch('retrorecomp.paths.ASSETS', root), patch.object(inputs, 'INPUTS', manifest), \
                patch.object(inputs, '_code_digest', side_effect=lambda name, *rest: 'code:' + name):
            stamps = inputs.role_stamps('sms')
            # Line ends of text are not part of the stamp; the pinned catalogue and the icon stay exact.
            (root / 'native/retro_menu.c').write_bytes(b'menu\nsecond line\n')
            self.assertEqual(inputs.role_stamps('sms'), stamps)
            (root / 'assets/neogeo-catalogue.json').write_bytes(b'{"a":1}\n')
            self.assertNotEqual(inputs.role_stamps('sms')['game'], stamps['game'])
            (root / 'assets/neogeo-catalogue.json').write_bytes(b'{"a":1}\r\n')
        self.assertEqual(inputs.STAMP_LABEL, 'v4')
        self.assertEqual(stamps, PINNED_SYNTHETIC, 'the algorithm changed: bump STAMP_LABEL and update the pinned values')


if __name__ == '__main__':
    unittest.main()
