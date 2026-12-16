"""The Windows profile of the NES machine core: trained per game at conversion time, compared with the plain build, and
never able to fail a conversion or to export a build that differs from the plain one."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp import nes_optimization as module
from retrorecomp.core import ConversionError, StopRequested

TOOL = Path('tools/llvm-profdata.exe')


class WindowsProfileTests(unittest.TestCase):
    def project(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        project = Path(temporary.name)
        (project / 'rom.nes').write_bytes(b'NES\x1a a cartridge')
        (project / 'CMakeLists.txt').write_text('set(RR_RECOMP_VERSION "1")\nadd_executable(game)\n', encoding='utf-8')
        (project / 'machine').mkdir()
        (project / 'machine/ppu.c').write_text('int ppu;', encoding='utf-8')
        (project / 'build').mkdir()
        return project

    def exercise(self, project=None, *, frames=1800, counters=True, merged=True, fail_tuned=False, tuned_hashes='same',
                 tuned_cycles='same', stop=False, fail_plain=False, hang_identity=False):
        """Run `_build_game_clang` against a fake CMake, compiler and game. Returns (project, modes, messages, result)."""
        project = project or self.project()
        built = project / 'build/game'
        modes, messages, runs = [], [], []
        scratch = []

        def command(args, **kwargs):
            args = [str(a) for a in args]
            if args[0] == 'cmake' and '-S' in args:
                mode = next(a.split('=', 1)[1] for a in args if a.startswith('-DRR_NES_PROFILE_MODE='))
                self.assertIn('-DRR_NES_CLANG_PGO=ON', args)
                modes.append(mode)
                scratch.append(Path(next(a.split('=', 1)[1] for a in args if a.startswith('-DRR_NES_PROFILE_DIR='))))
                (project / 'build/CMakeCache.txt').write_text(f'RR_NES_PROFILE_MODE:STRING={mode}\n')
                return ''
            if args[0] == 'cmake':
                if modes[-1] == '' and fail_plain:
                    raise ConversionError('the plain build failed')
                if modes[-1] == 'use' and fail_tuned:
                    raise ConversionError('the profile-guided build failed')
                built.write_bytes({'': b'plain', 'generate': b'instrumented', 'use': b'tuned'}[modes[-1]])
                return ''
            if Path(args[0]) == TOOL:
                self.assertEqual(args[1], 'merge')
                output = Path(next(a.split('=', 1)[1] for a in args if a.startswith('-output=')))
                self.assertTrue(all(a.endswith('.profraw') for a in args[3:]) and len(args) > 3)
                if merged:
                    output.write_bytes(b'merged profile ' + (project / 'rom.nes').read_bytes()[:4])
                return ''
            # The game itself: a private copy, in a folder of its own.
            cwd, executable = Path(kwargs['cwd']), Path(args[0])
            runs.append((cwd, args))
            self.assertEqual(executable.parent, cwd)
            self.assertEqual(cwd.parent, scratch[0])               # a folder of the conversion's own, never a player's saves
            number = int(args[args.index('--frames') + 1])
            if stop:
                raise StopRequested('stopped')
            if cwd.name == 'training':
                self.assertEqual(executable.read_bytes(), b'instrumented')
                self.assertNotIn('--hash-out', args)
                if counters:
                    (scratch[0] / 'rr-1.profraw').write_bytes(b'private compiler counters')
                return f'mode=native frames={frames if number == 1800 else number} cycles=10 native_cycles=10\n'
            if hang_identity:
                raise ConversionError('the identity run did not end')
            lines = [f'{index:04d} hash' for index in range(number)]
            tuned = executable.read_bytes() == b'tuned'
            if tuned and tuned_hashes != 'same':
                lines[7] = 'a different hash'
            Path(args[args.index('--hash-out') + 1]).write_text('\n'.join(lines) + '\n', encoding='ascii')
            cycles = 11 if tuned and tuned_cycles != 'same' else 10
            return f'mode=native frames={number} cycles={cycles} native_cycles={cycles}\n'

        with patch.object(module, 'run', side_effect=command), patch.object(module, 'build_executable', return_value=built), \
                patch.object(module, 'cmake_target_args', return_value=[]), patch.object(module, 'build_jobs', return_value='2'), \
                patch('retrorecomp.toolchain.describe', return_value={'kind': 'llvm'}):
            result = module._build_game_clang(project, Path('cmake'), 'Ninja', project / 'sdl', TOOL, messages.append)
        return project, modes, messages, result, built, runs

    def record(self, project):
        return json.loads((project / 'hardware-optimization.json').read_text())

    def test_a_trained_profile_that_gives_the_plain_hashes_is_exported(self):
        project, modes, messages, result, built, runs = self.exercise()
        self.assertEqual(modes, ['', 'generate', 'use'])
        self.assertEqual(built.read_bytes(), b'tuned')
        self.assertEqual((result['hardware_profile_guided'], result['profile_source'], result['profile_frames']),
                         (True, 'trained', [1800]))
        self.assertEqual((result['profile_identity_frames'], result['profile_note']), (1200, None))
        record = self.record(project)
        self.assertEqual((record['profile_guided'], record['profile_source'], record['training_frames'],
                          record['identity_frames'], record['compiler_profile']), (True, 'trained', 1800, 1200, 'clang-instr'))
        self.assertEqual(len(list(project.glob('hardware-profile-*.profdata'))), 1)
        known = json.loads((project / 'hardware-profile.json').read_text())
        self.assertEqual(known['file'], next(project.glob('hardware-profile-*.profdata')).name)
        self.assertFalse([path for path in project.glob('hardware-profile-*') if path.is_dir()])   # the private counters are gone

    def test_the_training_is_a_private_run_of_a_fixed_input_never_of_a_player_save(self):
        project, modes, messages, result, built, runs = self.exercise()
        (training, command), *identity = runs
        self.assertEqual(training.name, 'training')
        self.assertEqual(command[command.index('--frames') + 1], '1800')
        self.assertEqual(Path(command[command.index('--input') + 1]).name, 'training.input')
        self.assertEqual(command[command.index('--wav-out') + 1], __import__('os').devnull)
        self.assertEqual(sorted(cwd.name for cwd, _ in identity), ['identity-plain', 'identity-tuned'])
        for cwd, args in identity:
            self.assertEqual(args[args.index('--frames') + 1], '1200')
        self.assertFalse(list(project.glob('*.sav')) + list(project.glob('saves')))

    def test_training_input_is_fixed_and_carries_nothing_of_a_rom_or_a_save(self):
        text = module.training_input(1800)
        self.assertEqual(text, module.training_input(1800))
        self.assertTrue(text.startswith('120 START\n124 -\n300 START\n'))
        for line in text.splitlines():
            frame, buttons = line.split(' ')
            self.assertLess(int(frame), 1800)
            self.assertRegex(buttons, r'^(-|(START|RIGHT|LEFT|UP|DOWN|A|B)(\+(A|B))*)$')
        self.assertLess(len(text), 4000)

    def test_a_failed_training_keeps_the_plain_build_and_does_not_fail_the_conversion(self):
        for label, kwargs in (('short run', {'frames': 1799}), ('no counters', {'counters': False}),
                              ('no profile', {'merged': False}), ('tuned build', {'fail_tuned': True})):
            with self.subTest(label):
                project, modes, messages, result, built, runs = self.exercise(**kwargs)
                self.assertEqual(modes[-1], '')                              # the plain build is rebuilt and exported
                self.assertEqual(built.read_bytes(), b'plain')
                self.assertFalse(result['hardware_profile_guided'])
                self.assertTrue(result['profile_note'])
                self.assertTrue(any('plain build kept' in message for message in messages))
                record = self.record(project)
                self.assertEqual((record['profile_guided'], record['training_frames'], record['identity_frames']), (False, 0, 0))
                self.assertNotIn('compiler_profile', record)
                self.assertFalse(list(project.glob('hardware-profile-*.profdata')))
                self.assertFalse((project / 'hardware-profile.json').exists())

    def test_a_profile_that_changes_a_hash_or_a_cycle_count_is_not_exported(self):
        for label, kwargs in (('hash', {'tuned_hashes': 'different'}), ('cycles', {'tuned_cycles': 'different'})):
            with self.subTest(label):
                project, modes, messages, result, built, runs = self.exercise(**kwargs)
                self.assertEqual(modes, ['', 'generate', 'use', ''])
                self.assertEqual(built.read_bytes(), b'plain')
                self.assertFalse(result['hardware_profile_guided'])
                self.assertIn('is not the plain build', result['profile_note'])
                self.assertIn('differ', result['profile_note'])
                self.assertFalse(list(project.glob('hardware-profile-*.profdata')))
                # The next pass of the same conversion does not train again: the same inputs give the same answer.
                again = self.exercise(project)
                self.assertEqual(again[1], ['', ''])
                self.assertEqual(again[4].read_bytes(), b'plain')
                self.assertEqual([cwd.name for cwd, _ in again[5]], [])

    def test_an_identity_run_that_cannot_finish_keeps_the_plain_build(self):
        project, modes, messages, result, built, runs = self.exercise(hang_identity=True)
        self.assertEqual((built.read_bytes(), result['hardware_profile_guided']), (b'plain', False))
        self.assertIn('did not end', result['profile_note'])

    def test_a_stop_request_is_not_swallowed_by_the_fallback(self):
        project = self.project()
        with self.assertRaises(StopRequested):
            self.exercise(project, stop=True)
        self.assertFalse((project / 'hardware-optimization.json').exists())

    def test_a_failed_plain_build_is_the_conversions_own_failure(self):
        project = self.project()
        with self.assertRaises(ConversionError):
            self.exercise(project, fail_plain=True)
        self.assertFalse((project / 'hardware-optimization.json').exists())

    def test_a_later_pass_reuses_the_profile_of_the_project_without_training(self):
        project, modes, *_ = self.exercise()
        again = self.exercise(project)
        self.assertEqual(again[1], ['', 'use'])
        self.assertEqual((again[3]['profile_source'], again[3]['profile_frames'], again[3]['hardware_profile_guided']),
                         ('project', [], True))
        self.assertEqual(self.record(project)['training_frames'], 0)
        self.assertEqual(len(list(project.glob('hardware-profile-*.profdata'))), 1)

    def test_a_changed_machine_core_trains_again_in_a_later_pass(self):
        project, *_ = self.exercise()
        (project / 'machine/ppu.c').write_text('int ppu = 1;', encoding='utf-8')
        again = self.exercise(project)
        self.assertEqual(again[1], ['', 'generate', 'use'])
        self.assertEqual(again[3]['profile_source'], 'trained')
        self.assertEqual(len(list(project.glob('hardware-profile-*.profdata'))), 1)

    def test_a_profile_recorded_for_the_same_machine_core_is_used_without_training(self):
        from retrorecomp import object_store
        store = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, store, True)
        with patch.dict('os.environ', {object_store.VARIABLE: '1'}), patch.object(object_store, 'store_directory', return_value=store):
            first, modes, *_ = self.exercise()
            self.assertEqual(modes, ['', 'generate', 'use'])
            with patch('retrorecomp.toolchain.describe', return_value={'kind': 'llvm'}):
                key = module.profile_key(first, 1800)
            self.assertIsNotNone(object_store.recorded_profile(key))
            other = self.project()                                       # another conversion of the same cartridge and engine
            other_result = self.exercise(other)
            self.assertEqual(other_result[1], ['', 'use'])
            self.assertEqual((other_result[3]['profile_source'], other_result[3]['profile_frames']), ('recorded', []))
            self.assertEqual(self.record(other)['training_frames'], 0)
            another_rom = self.project()
            (another_rom / 'rom.nes').write_bytes(b'NES\x1a another cartridge')
            self.assertEqual(self.exercise(another_rom)[1], ['', 'generate', 'use'])

    def test_the_profile_key_follows_the_machine_core_and_the_cartridge_only(self):
        project = self.project()
        with patch('retrorecomp.toolchain.describe', return_value={'kind': 'llvm'}):
            key = module.profile_key(project, 1800)
            (project / 'CMakeLists.txt').write_text('set(RR_RECOMP_VERSION "2")\nadd_executable(game)\n', encoding='utf-8')
            (project / 'cycle').mkdir()
            (project / 'cycle/game.c').write_text('generated 6502 code', encoding='utf-8')
            self.assertEqual(module.profile_key(project, 1800), key)
            self.assertNotEqual(module.profile_key(project, 600), key)
            (project / 'machine/ppu.c').write_text('int ppu = 2;', encoding='utf-8')
            self.assertNotEqual(module.profile_key(project, 1800), key)
        with patch('retrorecomp.toolchain.describe', return_value={'kind': 'llvm', 'compiler': 'another'}):
            self.assertNotEqual(module.profile_key(project, 1800), key)


class GatingTests(unittest.TestCase):
    def test_the_clang_profile_is_for_windows_on_the_portable_toolchain_and_has_an_off_switch(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / 'llvm-mingw/bin').mkdir(parents=True)
        (folder / 'llvm-mingw/bin/llvm-profdata.exe').write_bytes(b'x')
        with patch.object(module.os, 'name', 'nt'), patch('retrorecomp.toolchain.active', return_value='llvm'), \
                patch('retrorecomp.toolchain.tools_directory', return_value=folder):
            self.assertEqual(module.clang_profile(), folder / 'llvm-mingw/bin/llvm-profdata.exe')
            with patch.dict(module.os.environ, {'RETRO_RECOMP_PGO': '0'}):
                self.assertIsNone(module.clang_profile())
            with patch('retrorecomp.toolchain.active', return_value='msvc'):
                self.assertIsNone(module.clang_profile())
            (folder / 'llvm-mingw/bin/llvm-profdata.exe').unlink()
            self.assertIsNone(module.clang_profile())
        # Linux: the kit's own llvm-profdata under Retro-Anvil, nothing with the system's tools (whatever this computer has).
        kit = folder / 'retro-anvil/bin/llvm-profdata'
        with patch.object(module.os, 'name', 'posix'), patch('retrorecomp.anvil.llvm_profdata', return_value=kit):
            with patch('retrorecomp.toolchain.active', return_value='system'):
                self.assertIsNone(module.clang_profile())
            with patch('retrorecomp.toolchain.active', return_value='anvil'):
                self.assertEqual(module.clang_profile(), kit)

    def test_the_off_switch_and_other_platforms_leave_the_gcc_build_alone(self):
        project = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, project, True)
        configured = []
        (project / 'hardware-optimization.json').write_text('{"profile_guided": true}', encoding='utf-8')   # a clang conversion's

        def command(args, **kwargs):
            configured.append([str(a) for a in args])
            raise ConversionError('the gcc path was reached')
        with patch.object(module, 'clang_profile', return_value=None),                 patch.object(module, '_build_game_clang', side_effect=AssertionError('the clang profile ran')),                 patch.object(module, 'cmake_target_args', return_value=[]), patch.object(module, 'run', side_effect=command):
            with self.assertRaisesRegex(ConversionError, 'gcc path was reached'):
                module.build_game(project, Path('cmake'), 'Ninja', project / 'sdl', None, print)
        # A project folder that an earlier conversion configured for the clang profile keeps the option ON in its CMake cache:
        # the ordinary build names it OFF, or it would ask for a training target that does not exist on Windows.
        self.assertFalse((project / 'hardware-optimization.json').exists())     # no stale claim about an ordinary build
        self.assertIn('-DRR_NES_CLANG_PGO=OFF', configured[0])
        self.assertNotIn('-DRR_NES_CLANG_PGO=ON', configured[0])
        with patch.object(module, 'clang_profile', return_value=TOOL),                 patch.object(module, '_build_game_clang', return_value={'hardware_profile_guided': False}) as clang:
            self.assertEqual(module.build_game(project, Path('cmake'), 'Ninja', project / 'sdl', None, print),
                             {'hardware_profile_guided': False})
            clang.assert_called_once()

    def test_the_generated_cmake_profiles_the_machine_core_only_and_keeps_two_builds_equal(self):
        import inspect
        from retrorecomp import nes_runtime
        # The CMake text is an f-string of prepare_host: read as the file it writes (doubled braces are single ones).
        text = inspect.getsource(nes_runtime.prepare_host).replace('{{', '{').replace('}}', '}')
        block = text.split('option(RR_NES_CLANG_PGO')[1].split("'''")[0]
        self.assertIn('if(RR_NES_CLANG_PGO AND', block)                  # OFF unless the conversion asks for it; Windows and Linux
        self.assertIn('if(WIN32)\n        target_link_options(game PRIVATE -Wl,--Xlink=', block)   # COFF options: Windows only
        self.assertIn('target_compile_options(nes_hardware PRIVATE "-fprofile-instr-generate=', block)
        self.assertIn('target_link_options(game PRIVATE "-fprofile-instr-generate=', block)
        self.assertIn('-fprofile-instr-use=${RR_NES_PROFILE_DATA}', block)
        self.assertNotIn('nes_training_code', block)
        self.assertNotIn('CYC_PROJECT_SOURCES', block)                   # the generated 6502 code is not profiled
        self.assertIn('target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)', block)
        self.assertIn('target_compile_options(game PRIVATE -mno-incremental-linker-compatible)', block)
        self.assertIn('target_compile_options(nes_hardware PRIVATE -mno-incremental-linker-compatible)', block)

if __name__ == '__main__':
    unittest.main()
