"""An incomplete profiling pass must never become an exported game."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp.core import ConversionError
from retrorecomp.console16_optimization import build_game


class HardwareOptimizationTests(unittest.TestCase):
    def exercise(self, *, available=True, frames=600, counters=True, fail_use=False, clang=False, merged=True):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        project = Path(temporary.name)
        built = project / 'build/game'
        cache = project / 'build/CMakeCache.txt'
        built.parent.mkdir()
        modes = []
        profile = None

        def command(args, **kwargs):
            nonlocal profile
            args = list(map(str, args))
            if clang and Path(args[0]).name == 'llvm-profdata.exe':
                self.assertEqual(args[1], 'merge')
                output = Path(next(a.split('=', 1)[1] for a in args if a.startswith('-output=')))
                self.assertEqual(output, project / 'hardware-profile.profdata')   # outside the temporary folder
                self.assertTrue(all(a.endswith('.profraw') for a in args[3:]) and len(args) > 3)
                if merged:
                    output.write_bytes(b'merged profile')
                return ''
            if '-S' in args:
                mode = next(a.split('=', 1)[1] for a in args if a.startswith('-DRR16_PROFILE_MODE='))
                profile = Path(next(a.split('=', 1)[1] for a in args if a.startswith('-DRR16_PROFILE_DIR=')))
                modes.append(mode)
                self.assertEqual('-DRR16_CLANG_PGO=ON' in args, clang and mode != '')   # the fallback build is ordinary
                self.assertIn(f'-DRR16_PROFILE_DATA={(project / "hardware-profile.profdata").as_posix()}', args)
                cache.parent.mkdir(parents=True, exist_ok=True)          # CMake makes the build folder
                cache.write_text(f'RR16_PGO_AVAILABLE:INTERNAL={"TRUE" if available else "FALSE"}\n'
                                 f'RR16_PROFILE_MODE:STRING={mode}\n')
            elif '--build' in args:
                if modes[-1] == 'use' and fail_use:
                    raise ConversionError('authored optimization failure')
                built.write_bytes(b'instrumented' if available and modes[-1] == 'generate' else b'final')
            else:
                self.assertEqual(Path(args[0]).parent, profile / 'training')
                self.assertEqual(kwargs['cwd'], profile / 'training')
                Path(args[args.index('--report') + 1]).write_text(json.dumps({'frames': frames}))
                if counters:
                    (profile / ('rr-1.profraw' if clang else 'authored.gcda')).write_bytes(b'private compiler counters')
            return ''

        def invoke():
            with patch('retrorecomp.console16_optimization.run', side_effect=command), \
                 patch('retrorecomp.console16_optimization.build_executable', return_value=built), \
                 patch('retrorecomp.console16_optimization.clang_profile',
                       return_value=Path('tools/llvm-profdata.exe') if clang else None):
                build_game(project, Path('cmake'), 'Ninja', project / 'sdl', lambda _: None, 'snes' if clang else None)

        invoke.command = command
        return project, built, modes, invoke

    def test_completed_profile_rebuilds_final_and_removes_private_counters(self):
        project, built, modes, invoke = self.exercise()
        invoke()
        self.assertEqual(modes, ['generate', 'use'])
        self.assertEqual(built.read_bytes(), b'final')
        self.assertFalse(list(project.glob('hardware-profile-*')))
        self.assertTrue(json.loads((project / 'hardware-optimization.json').read_text())['profile_guided'])

    def test_incomplete_run_or_absent_counters_cannot_succeed(self):
        for kwargs in ({'frames': 599}, {'counters': False}):
            with self.subTest(kwargs=kwargs):
                project, _, modes, invoke = self.exercise(**kwargs)
                with self.assertRaises(ConversionError):
                    invoke()
                self.assertEqual(modes, ['generate'])
                self.assertFalse((project / 'hardware-optimization.json').exists())
                self.assertFalse(list(project.glob('hardware-profile-*')))

    def test_failed_optimized_build_cannot_succeed(self):
        project, _, _, invoke = self.exercise(fail_use=True)
        with self.assertRaises(ConversionError):
            invoke()
        self.assertFalse((project / 'hardware-optimization.json').exists())

    def test_clang_profile_is_merged_into_the_project_and_trained_longer(self):
        project, built, modes, invoke = self.exercise(clang=True, frames=1800)
        invoke()
        self.assertEqual(modes, ['generate', 'use'])
        self.assertEqual(built.read_bytes(), b'final')
        self.assertTrue((project / 'hardware-profile.profdata').is_file())
        self.assertFalse(list(project.glob('hardware-profile-*')))
        record = json.loads((project / 'hardware-optimization.json').read_text())
        self.assertEqual((record['profile_guided'], record['training_frames'], record['compiler_profile']),
                         (True, 1800, 'clang-thinlto'))

    def test_clang_run_without_counters_or_profile_builds_without_one(self):
        """A failed training run never exports the instrumented program; the Windows build then
        goes on without a profile (the validation that follows judges the game as before)."""
        for kwargs in ({'frames': 600}, {'counters': False}, {'merged': False}):
            with self.subTest(kwargs=kwargs):
                project, built, modes, invoke = self.exercise(clang=True, **{'frames': 1800, **kwargs})
                messages = []
                with patch('retrorecomp.console16_optimization.run', side_effect=invoke.command),                      patch('retrorecomp.console16_optimization.build_executable', return_value=built),                      patch('retrorecomp.console16_optimization.clang_profile', return_value=Path('tools/llvm-profdata.exe')):
                    build_game(project, Path('cmake'), 'Ninja', project / 'sdl', messages.append, 'snes')
                self.assertEqual(modes, ['generate', ''])
                self.assertEqual(built.read_bytes(), b'final')
                self.assertFalse((project / 'hardware-profile.profdata').exists())
                self.assertTrue(any('ordinary build' in message for message in messages))
                record = json.loads((project / 'hardware-optimization.json').read_text())
                self.assertEqual((record['profile_guided'], record['training_frames']), (False, 0))
                self.assertNotIn('compiler_profile', record)

    def test_clang_profile_only_for_snes_and_md_on_the_portable_toolchain(self):
        from retrorecomp import console16_optimization as module
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / 'llvm-mingw/bin').mkdir(parents=True)
        (folder / 'llvm-mingw/bin/llvm-profdata.exe').write_bytes(b'x')
        with patch.object(module.os, 'name', 'nt'), patch('retrorecomp.toolchain.active', return_value='llvm'), \
                patch('retrorecomp.toolchain.tools_directory', return_value=folder):
            self.assertEqual(module.clang_profile('snes'), folder / 'llvm-mingw/bin/llvm-profdata.exe')
            self.assertEqual(module.clang_profile('md'), folder / 'llvm-mingw/bin/llvm-profdata.exe')
            for other in ('ng', 'cps1', 'x68', 'sms', 'gg', 'gb', 'nes'):
                self.assertIsNone(module.clang_profile(other), other)
            self.assertIsNone(module.clang_profile(None))
            with patch.dict(module.os.environ, {'RETRO_RECOMP_PGO': '0'}):
                self.assertIsNone(module.clang_profile('snes'))
                self.assertIsNone(module.clang_profile('md'))
            with patch('retrorecomp.toolchain.active', return_value='msvc'):
                self.assertIsNone(module.clang_profile('snes'))
                self.assertIsNone(module.clang_profile('md'))
        # Linux: the kit's own llvm-profdata under Retro-Anvil, nothing with the system's tools (whatever this computer has).
        kit = folder / 'retro-anvil/bin/llvm-profdata'
        with patch.object(module.os, 'name', 'posix'), patch('retrorecomp.anvil.llvm_profdata', return_value=kit):
            with patch('retrorecomp.toolchain.active', return_value='system'):
                self.assertIsNone(module.clang_profile('snes'))
                self.assertIsNone(module.clang_profile('md'))
            with patch('retrorecomp.toolchain.active', return_value='anvil'):
                self.assertEqual(module.clang_profile('snes'), kit)
                self.assertIsNone(module.clang_profile('ng'))

    def test_a_trained_clang_profile_is_recorded_and_the_next_build_uses_it_without_training(self):
        """The compiled-code cache (object_store): the profile a training run measured is kept under the key of the game-side
        sources; a later build of the same sources (an upgrade whose host alone changed) builds once with it and does not train."""
        from retrorecomp import object_store
        store = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, store, True)
        with patch.dict('os.environ', {object_store.VARIABLE: '1'}),                 patch.object(object_store, 'store_directory', return_value=store):
            project, built, modes, invoke = self.exercise(clang=True, frames=1800)
            (project / 'game.c').write_text('int game;', encoding='utf-8')
            invoke()
            self.assertEqual(modes, ['generate', 'use'])
            record = json.loads((project / 'hardware-optimization.json').read_text())
            self.assertEqual((record['profile_source'], record['training_frames']), ('trained', 1800))
            self.assertEqual(object_store.recorded_profile(record['profile_key']).read_bytes(), b'merged profile')

            again, built, modes, invoke = self.exercise(clang=True, frames=1800)
            (again / 'game.c').write_text('int game;', encoding='utf-8')
            (again / 'build/stale.obj').write_bytes(b'an object of another profile')   # an earlier pass's build
            (again / 'hostkit').mkdir()
            (again / 'hostkit/rrhk_menu.c').write_text('a new menu', encoding='utf-8')     # the host changed: same key
            invoke()
            self.assertEqual(modes, ['use'])
            self.assertFalse((again / 'build/stale.obj').exists())          # built afresh: never two profiles in one link
            self.assertEqual((again / 'hardware-profile.profdata').read_bytes(), b'merged profile')
            record = json.loads((again / 'hardware-optimization.json').read_text())
            self.assertEqual((record['profile_source'], record['training_frames'], record['compiler_profile']),
                             ('recorded', 0, 'clang-thinlto'))

            changed, built, modes, invoke = self.exercise(clang=True, frames=1800)
            (changed / 'game.c').write_text('int game = 1;', encoding='utf-8')                  # the game code changed
            invoke()
            self.assertEqual(modes, ['generate', 'use'])

    def test_with_the_cache_off_the_clang_build_always_trains(self):
        project, built, modes, invoke = self.exercise(clang=True, frames=1800)
        invoke()
        again, built, modes, invoke = self.exercise(clang=True, frames=1800)
        invoke()
        self.assertEqual(modes, ['generate', 'use'])            # a test run has the cache off
    def test_clang_profile_build_is_reproducible(self):
        # Two links of the same objects gave different executables while lld ordered functions by the
        # profile's call graph (SNES, Zelda: four exes in six links); plain objects carried a compile time.
        from retrorecomp.console16_optimization import CMAKE
        clang = CMAKE.split('elseif(RR16_CLANG_PGO AND')[1]                  # Windows and Linux (Retro-Anvil) since 1.15.2
        self.assertIn('if(WIN32)\n    target_link_options(game PRIVATE -Wl,--Xlink=', clang)     # a COFF option: Windows only
        self.assertIn('target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)', clang)
        self.assertIn('target_compile_options(game PRIVATE -mno-incremental-linker-compatible)', clang)
        # Outside the profile's mode tests: it holds for the instrumented link too.
        self.assertNotIn('call-graph', clang.split('if(RR16_PROFILE_MODE STREQUAL "generate")\n    target_link_options')[1].split('endif()')[0])

    def test_unsupported_compiler_keeps_ordinary_build(self):
        project, built, modes, invoke = self.exercise(available=False)
        invoke()
        self.assertEqual(modes, ['generate'])
        self.assertEqual(built.read_bytes(), b'final')
        self.assertFalse(json.loads((project / 'hardware-optimization.json').read_text())['profile_guided'])


if __name__ == '__main__':
    unittest.main()
