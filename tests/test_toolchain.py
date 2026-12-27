"""Choosing the toolchain that builds games on Windows."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from retrorecomp import toolchain


def install_fake(tools, version=None):
    for folder, (pinned, marker) in toolchain._pinned().items():
        path = tools / folder
        (path / marker).parent.mkdir(parents=True, exist_ok=True)
        (path / marker).write_bytes(b'MZ')
        (path / toolchain.STAMP).write_text(json.dumps({'version': version or pinned}), encoding='utf-8')


@unittest.skipUnless(os.name == 'nt', 'Windows toolchain selection')
class ToolchainTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tools = Path(self.directory.name) / 'tools'
        for patcher in (patch.object(toolchain, 'tools_directory', return_value=self.tools),
                        patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')}, clear=False)):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop('RETRO_RECOMP_TOOLCHAIN', None)
        toolchain.visual_studio.cache_clear()
        self.addCleanup(toolchain.visual_studio.cache_clear)

    def studio(self):
        return patch.object(toolchain, 'visual_studio', return_value=(Path('C:/vs/cmake.exe'), 'Visual Studio 17 2022'))

    def nothing(self):
        return patch.object(toolchain, 'visual_studio', return_value=None)

    def test_portable_tools_come_first_and_extend_path(self):
        install_fake(self.tools)
        with self.studio():
            chosen = toolchain.select()
        self.assertEqual((chosen.kind, chosen.generator), (toolchain.LLVM, 'Ninja'))
        self.assertEqual(chosen.cmake, self.tools / 'cmake/bin/cmake.exe')
        entries = os.environ['PATH'].split(os.pathsep)
        self.assertEqual(entries[:3], [str(path) for path in toolchain.portable_path_entries()])

    def test_visual_studio_only_when_asked_for_by_name(self):
        with self.studio():
            with self.assertRaises(toolchain.ToolchainError):      # installed is not asked for (1.7.8)
                toolchain.select()
        with self.studio(), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}):
            self.assertEqual(toolchain.select().kind, toolchain.MSVC)
            self.assertEqual(toolchain.cmake_arguments(), ['-A', 'x64'])
            self.assertEqual(toolchain.suffix(), '')
        install_fake(self.tools)
        with self.studio(), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}):
            self.assertEqual(toolchain.select().kind, toolchain.MSVC)
        with self.nothing(), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}):
            with self.assertRaises(toolchain.ToolchainError):
                toolchain.select()

    def test_nothing_installed_is_reported_and_llvm_cannot_be_forced(self):
        with self.nothing():
            with self.assertRaises(toolchain.ToolchainError):
                toolchain.select()
            self.assertEqual(toolchain.active(), toolchain.MSVC)
        with self.studio(), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'llvm'}):
            with self.assertRaises(toolchain.ToolchainError):
                toolchain.select()

    def test_other_versions_or_missing_files_do_not_count_as_installed(self):
        install_fake(self.tools, version='0.0.1')
        self.assertFalse(toolchain.portable_installed())
        install_fake(self.tools)
        self.assertTrue(toolchain.portable_installed())
        (self.tools / 'ninja/ninja.exe').unlink()
        self.assertFalse(toolchain.portable_installed())

    def test_configure_arguments_name_every_tool_and_link_statically(self):
        install_fake(self.tools)
        arguments = toolchain.cmake_arguments()
        self.assertIn('-DCMAKE_BUILD_TYPE=Release', arguments)
        self.assertIn('-DCMAKE_EXE_LINKER_FLAGS=-static -s -Wl,--no-insert-timestamp,--gc-sections', arguments)
        for name in ('CMAKE_C_COMPILER=', 'CMAKE_CXX_COMPILER=', 'CMAKE_RC_COMPILER=', 'CMAKE_MAKE_PROGRAM='):
            self.assertTrue(any(part.startswith('-D' + name) and ':' in part for part in arguments), name)
        for flags in toolchain.SECTION_ARGUMENTS:
            self.assertIn(flags, arguments)
        self.assertFalse(any('CMAKE_PROJECT_INCLUDE' in part for part in arguments))      # Windows x64 needs its unwind tables
        self.assertNotIn('-A', arguments)
        self.assertEqual(toolchain.suffix(), '-llvm')
        self.assertEqual(toolchain.describe()['kind'], toolchain.LLVM)

    def test_ninja_builds_do_not_use_a_configuration_folder(self):
        from retrorecomp.platforms import build_executable
        build = Path('build')
        install_fake(self.tools)
        self.assertEqual(build_executable(build, 'game'), build / 'game.exe')
        with self.studio(), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}):
            self.assertEqual(build_executable(build, 'game'), build / 'Release' / 'game.exe')

    def test_a_build_folder_from_another_generator_or_compiler_is_discarded(self):
        install_fake(self.tools)
        root = Path(self.directory.name)
        compiler = (self.tools / 'llvm-mingw/bin/clang.exe').as_posix()

        def configured(name, generator, cc):
            build = root / name
            build.mkdir()
            (build / 'CMakeCache.txt').write_text(
                f'CMAKE_GENERATOR:INTERNAL={generator}\nCMAKE_C_COMPILER:FILEPATH={cc}\n', encoding='utf-8')
            return build
        command = lambda build, generator: ['cmake', '-S', 'src', '-B', str(build), '-G', generator,
                                            f'-DCMAKE_C_COMPILER={compiler}']
        same = configured('same', 'Ninja', compiler)
        toolchain.reset_incompatible_cache(command(same, 'Ninja'))
        self.assertTrue(same.exists())
        studio = configured('studio', 'Visual Studio 17 2022', 'C:/vs/cl.exe')
        toolchain.reset_incompatible_cache(command(studio, 'Ninja'))
        self.assertFalse(studio.exists())
        gcc = configured('gcc', 'Ninja', 'C:/other/gcc.exe')
        toolchain.reset_incompatible_cache(command(gcc, 'Ninja'))
        self.assertFalse(gcc.exists())
        fresh = root / 'fresh'
        toolchain.reset_incompatible_cache(command(fresh, 'Ninja'))
        self.assertFalse(fresh.exists())
        # A packaged converter's previous launch unpacked its sources elsewhere (_MEIxxxx): a folder it configured is discarded.
        def from_source(name, source):
            build = configured(name, 'Ninja', compiler)
            with (build / 'CMakeCache.txt').open('a', encoding='utf-8') as cache:
                cache.write(f'CMAKE_HOME_DIRECTORY:INTERNAL={source}' + chr(10))
            return build
        moved = from_source('moved', 'C:/Temp/_MEI0000b4942/native/amiga_machine')
        toolchain.reset_incompatible_cache(['cmake', '-S', 'C:/Temp/_MEI0000abf42/native/amiga_machine',
                                            '-B', str(moved), '-G', 'Ninja', f'-DCMAKE_C_COMPILER={compiler}'])
        self.assertFalse(moved.exists())
        kept = from_source('kept', 'C:/Src/native/amiga_machine')
        toolchain.reset_incompatible_cache(['cmake', '-S', 'C:/Src/native/amiga_machine', '-B', str(kept), '-G', 'Ninja',
                                            f'-DCMAKE_C_COMPILER={compiler}'])
        self.assertTrue(kept.exists())
        # Visual Studio asked for a folder the portable tools configured.
        ninja = configured('ninja', 'Ninja', compiler)
        toolchain.reset_incompatible_cache(['cmake', '-S', 'src', '-B', str(ninja), '-G', 'Visual Studio 17 2022', '-A', 'x64'])
        self.assertFalse(ninja.exists())


@unittest.skipIf(os.name == 'nt', 'Linux build arguments')
class LinuxArgumentsTests(unittest.TestCase):
    def test_both_compilers_leave_out_what_nothing_refers_to(self):
        for kind, linker in ((toolchain.ANVIL, '-Wl,--strip-all'), (toolchain.NATIVE, '-Wl,--gc-sections,--strip-all')):
            with self.subTest(kind=kind), patch.object(toolchain, 'select', return_value=Mock(kind=kind)):
                arguments = toolchain.cmake_arguments()
                self.assertEqual([part for part in arguments if 'LINKER_FLAGS' in part], [f'-DCMAKE_EXE_LINKER_FLAGS={linker}'])
                for flags in toolchain.SECTION_ARGUMENTS:
                    self.assertIn(flags, arguments)
                hook = next(part.split('=', 1)[1] for part in arguments if part.startswith('-DCMAKE_PROJECT_INCLUDE='))
                self.assertTrue(Path(hook).is_file())


class MovedSourceTests(unittest.TestCase):
    """Every system: a build folder configured from another source directory (a packaged converter's previous launch, unpacked
    into another temporary folder) is discarded before CMake configures it again (16 November 2026, Arthur's 1869)."""

    def folder(self, name, source):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        build = Path(directory.name) / name
        build.mkdir()
        (build / 'CMakeCache.txt').write_text('CMAKE_GENERATOR:INTERNAL=Ninja\nCMAKE_HOME_DIRECTORY:INTERNAL=' + source + '\n',
                                              encoding='utf-8')
        return build

    def test_another_unpacked_source_discards_the_folder_and_the_same_keeps_it(self):
        moved = self.folder('moved', '/tmp/_MEIaaaa/native/amiga_machine')
        toolchain.reset_incompatible_cache(['cmake', '-S', '/tmp/_MEIbbbb/native/amiga_machine', '-B', str(moved), '-G', 'Ninja'])
        self.assertFalse(moved.exists())
        kept = self.folder('kept', '/tmp/_MEIbbbb/native/amiga_machine')
        toolchain.reset_incompatible_cache(['cmake', '-S', '/tmp/_MEIbbbb/native/amiga_machine', '-B', str(kept), '-G', 'Ninja'])
        self.assertTrue(kept.exists())


class ArchitectureFlagTests(unittest.TestCase):
    """The ARM64 flags travel with the compiler's name, so no CMAKE_C_FLAGS of a machine or an engine can replace them."""
    def prepared(self, machine, **given):
        with patch.dict(os.environ, given, clear=True):
            toolchain._prepare_architecture(machine)
            toolchain._prepare_architecture(machine)            # asked at every build: added once
            return dict(os.environ)

    def test_an_x86_64_computer_gets_nothing(self):
        for machine in ('x86_64', 'AMD64'):
            self.assertEqual((self.prepared(machine), toolchain.architecture_flags(machine)), ({}, ()))
        self.assertEqual(self.prepared('x86_64', CC='gcc-14'), {'CC': 'gcc-14'})

    def test_arm64_adds_them_to_both_compilers_and_keeps_the_player_s_choice(self):
        self.assertEqual(self.prepared('aarch64'), {'CC': 'cc -ffp-contract=off -fsigned-char', 'CXX': 'c++ -ffp-contract=off -fsigned-char'})
        self.assertEqual(self.prepared('arm64', CC='gcc-14 -fsigned-char')['CC'], 'gcc-14 -fsigned-char -ffp-contract=off')

    def test_the_static_sdl_is_another_one_with_them(self):
        from retrorecomp import platforms
        keys = {}
        for machine in ('x86_64', 'aarch64'):
            with patch.object(toolchain.platform, 'machine', return_value=machine), patch.object(toolchain, 'active', return_value='native'):
                keys[machine] = platforms.sdl_install_key()
        self.assertTrue(keys['x86_64'].endswith(f';flags={platforms.SDL_BUILD_FLAGS};toolchain=native'), keys['x86_64'])
        self.assertIn(' -ffp-contract=off -fsigned-char;', keys['aarch64'])


@unittest.skipIf(os.name == 'nt', 'Linux build arguments')
class FlagsTogetherTests(unittest.TestCase):
    """CMAKE_C_FLAGS holds one value, the last one given. What CMake itself writes in the compile commands says who keeps what:
    SECTION_FLAGS where nobody else names the variable, a machine's or an engine's own flags where one does, ARM64's always. Any
    computer can answer: gcc and clang take the ARM64 flags on x86-64 too."""
    ENGINE = """cmake_minimum_required(VERSION 3.13)
project(flags C CXX)
if(ENGINE_SETS)
  set(CMAKE_C_FLAGS "-DENGINE=1")
  set(CMAKE_CXX_FLAGS "-DENGINE=1")
endif()
add_library(top STATIC top.c top.cpp)
add_subdirectory(part)
"""

    def setUp(self):
        missing = [name for name in ('cmake', 'ninja', 'cc', 'c++') if not shutil.which(name)]
        if missing:
            self.skipTest('not installed: ' + ', '.join(missing))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / 'source'
        (self.source / 'part').mkdir(parents=True)
        (self.source / 'CMakeLists.txt').write_text(self.ENGINE, encoding='utf-8')
        (self.source / 'part/CMakeLists.txt').write_text('project(part C)\nadd_library(part STATIC part.c)\n', encoding='utf-8')
        for name in ('top.c', 'top.cpp', 'part/part.c'):
            (self.source / name).write_text('int unused;\n', encoding='utf-8')

    def commands(self, machine, *own):
        """{file: its compile command} of a build configured as the converter does on `machine`, `own` after the shared arguments."""
        environment = {name: value for name, value in os.environ.items() if name not in ('CC', 'CXX', 'CFLAGS', 'CXXFLAGS')}
        environment['RETRO_RECOMP_TOOLCHAIN'] = toolchain.SYSTEM
        with patch.dict(os.environ, environment, clear=True), patch.object(toolchain.platform, 'machine', return_value=machine):
            arguments = toolchain.cmake_arguments()
            for language in ('C', 'CXX'):
                self.assertEqual(len([part for part in arguments if part.startswith(f'-DCMAKE_{language}_FLAGS=')]), 1)
            build = Path(tempfile.mkdtemp(dir=self.source.parent))
            done = subprocess.run(['cmake', '-S', self.source, '-B', build, '-G', 'Ninja', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON', *arguments, *own],
                                  capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        listed = json.loads((build / 'compile_commands.json').read_text(encoding='utf-8'))
        self.assertEqual(len(listed), 3)
        return {Path(entry['file']).name: entry['command'].split() for entry in listed}

    def holds(self, commands, flags, present=True):
        for name, words in commands.items():
            for flag in flags:
                self.assertEqual(words.count(flag), int(present), f'{name}: {flag} in {" ".join(words)}')

    def test_every_file_has_the_shared_flags_and_arm64s(self):
        sections = toolchain.SECTION_FLAGS.split()
        arm64 = self.commands('aarch64')
        self.holds(arm64, [*sections, *toolchain.ARM64_COMPILER_FLAGS])
        x86_64 = self.commands('x86_64')
        self.holds(x86_64, sections)
        self.holds(x86_64, toolchain.ARM64_COMPILER_FLAGS, present=False)

    def test_a_value_of_a_machine_or_of_an_engine_never_replaces_arm64s(self):
        from retrorecomp import platforms
        mapped = platforms.sdl_compiler_flags(Path('/retro/.deps/SDL'))
        cases = ((['-DCMAKE_C_FLAGS=-DMACHINE=1', '-DCMAKE_CXX_FLAGS=-DMACHINE=1'], ['-DMACHINE=1']),
                 ([*mapped, mapped[0].replace('_C_', '_CXX_')], ['-ffile-prefix-map=/retro/.deps/SDL=SDL']),
                 (['-DENGINE_SETS=ON'], ['-DENGINE=1']))
        for own, expected in cases:
            with self.subTest(own=own):
                self.holds(self.commands('aarch64', *own), [*expected, *toolchain.ARM64_COMPILER_FLAGS])


if __name__ == '__main__':
    unittest.main()
