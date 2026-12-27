"""The recorded profile of the Game Boy runtime (retrorecomp/gameboy_pgo.py, tools/gameboy_pgo_profile.py): when the converter applies it, when it
refuses it and says why, and that the shipped profiles match the records. No ROM, no compiler. That a build with the profile gives the same picture, sound and
machine state as one without is checked by `tools/gameboy_pgo_profile.py check` on real kept builds (it needs a ROM)."""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import gameboy, gameboy_pgo as pgo
from retrorecomp.gameboy_runtime import adapt_generated_project

CLANG = 'llvm-mingw 20261006'
ENGINE = Path(__file__).resolve().parents[1] / '.deps' / 'gb-recompiled'
_NAME = 'gbrecomp.exe' if os.name == 'nt' else 'gbrecomp'      # one build folder per system, and one more per configuration with Visual Studio
RECOMPILER = next((path for pattern in ('build-retrorecomp*/bin/', 'build-retrorecomp*/bin/Release/') for path in sorted(ENGINE.glob(pattern + _NAME))), None)


def write(path: Path, text: str) -> None:
    path.write_bytes(text.encode('utf-8'))      # LF on every system: the line-ending test sets its own


def make_project(root: Path, body: str = 'int a;') -> Path:
    """A runtime of the shape the converter leaves: the profiled sources (ppu.c includes gbrt.h and a header of runtime/src, interpreter.c the feedback
    header), a menu nothing includes, the platform layer, a host kit file, the library's CMake files."""
    runtime = root / 'runtime'
    for folder in ('src', 'include'):
        (runtime / folder).mkdir(parents=True, exist_ok=True)
    for name in pgo.PROFILED_SOURCES:
        write((runtime / name), 'int unit;')
    write((runtime / 'src/ppu.c'), '#include "gbrt.h"\n#include "font.h"\n' + body)
    write((runtime / 'src/interpreter.c'), '#include "runtime_feedback.h"\n')
    write((runtime / 'include/gbrt.h'), 'int header;')
    write((runtime / 'src/font.h'), 'int font;')
    write((runtime / 'src/retro_menu.c'), 'int menu_a;')       # in runtime/src, not included by a profiled source
    write((runtime / 'src/platform_sdl.cpp'), 'title A')
    write((runtime / 'CMakeLists.txt'), 'add_library(gbrt src/ppu.c)\n')
    (root / 'hostkit/shell').mkdir(parents=True, exist_ok=True)
    write((root / 'hostkit/shell/rrhk_menu.c'), 'int shell_a;')
    write((root / 'runtime_feedback.h'), 'int feedback_a;')
    (root / 'CMakeLists.txt').write_text('project(x)\ntarget_compile_definitions(gbrt PUBLIC GB_HAS_SDL2)\n'
                                         'target_compile_definitions(gbrt PRIVATE [[RR_RECOMP_VERSION="1.0"]])\n', encoding='utf-8')
    return root


class RuntimeDigestTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.project = make_project(self.root / 'one')

    def digest(self, project: Path | None = None) -> str:
        return pgo.runtime_digest(project or self.project)

    def test_what_the_profiled_sources_are_built_from_moves_the_digest(self):
        base = self.digest()
        for name, text in (('runtime/src/ppu.c', 'int changed;'), ('runtime/include/gbrt.h', 'int other;'), ('runtime/src/font.h', 'int bigger;'),
                           ('runtime_feedback.h', 'int feedback_b;'), ('runtime/CMakeLists.txt', 'add_library(gbrt src/ppu.c src/new.c)\n')):
            with self.subTest(name=name):
                project = make_project(self.root / name.replace('/', '_'))
                (project / name).write_text(text, encoding='utf-8')
                self.assertNotEqual(self.digest(project), base)

    def test_a_definition_given_to_the_library_moves_the_digest_but_the_converters_version_number_does_not(self):
        base = self.digest()
        project = make_project(self.root / 'defined')
        with open(project / 'CMakeLists.txt', 'a', encoding='utf-8') as handle:
            handle.write('target_compile_definitions(gbrt PRIVATE RR_GB_COLOR=1)\n')
        self.assertNotEqual(self.digest(project), base)
        versioned = make_project(self.root / 'versioned')
        (versioned / 'CMakeLists.txt').write_text(
            'project(x)\ntarget_compile_definitions(gbrt PUBLIC GB_HAS_SDL2)\ntarget_compile_definitions(gbrt PRIVATE [[RR_RECOMP_VERSION="9.9"]])\n', encoding='utf-8')
        self.assertEqual(self.digest(versioned), base)

    def test_the_global_flags_and_include_folders_and_a_statement_over_several_lines_move_the_digest(self):
        base = self.digest()
        for name, extra in (('flag', 'add_compile_options(-O3)\n'),
                            ('include', 'target_include_directories(gbrt PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")\n'),
                            ('option', 'target_compile_options(gbrt PRIVATE -ffast-math)\n'),
                            ('multi', 'target_compile_definitions(gbrt PUBLIC\n    GB_HAS_SDL2\n    RR_GB_COLOR=1\n)\n')):
            with self.subTest(name=name):
                project = make_project(self.root / name)
                with open(project / 'CMakeLists.txt', 'a', encoding='utf-8') as handle:
                    handle.write(extra)
                self.assertNotEqual(self.digest(project), base)
        first = make_project(self.root / 'first')
        second = make_project(self.root / 'second')
        for project, tail in ((first, 'GB_A'), (second, 'GB_B')):
            with open(project / 'CMakeLists.txt', 'a', encoding='utf-8') as handle:
                handle.write('target_compile_definitions(gbrt PUBLIC\n    GB_HAS_SDL2\n    ' + tail + '\n)\n')
        self.assertNotEqual(self.digest(first), self.digest(second))        # the continuation line counts

    def test_what_belongs_to_the_game_and_not_to_the_runtime_does_not_move_the_digest(self):
        base = self.digest()
        project = make_project(self.root / 'game')
        with open(project / 'CMakeLists.txt', 'a', encoding='utf-8') as handle:
            handle.write('# a comment with add_compile_options(-O3) in it\ntarget_sources(game PRIVATE game_funcs_0.c)\n'
                         'target_compile_options(game PRIVATE /MP4)\nset(GAME_TITLE "x")\n')
        self.assertEqual(self.digest(project), base)

    def test_flag_statements_in_file_order_with_the_version_number_left_out(self):
        text = ('if(X)\n  add_compile_options(-O0   -g)\nendif()\ntarget_compile_definitions(gbrt PUBLIC\n  A\n  B)  # c\n'
                'target_compile_definitions(gbrt PRIVATE [[RR_RECOMP_VERSION="1.0"]])\n')
        self.assertEqual(pgo.flag_statements(text), ['add_compile_options(-O0 -g)', 'target_compile_definitions(gbrt PUBLIC A B)'])

    def test_files_the_profile_is_not_given_to_do_not_move_it(self):
        """The title of the game, the host kit shell, a menu no profiled source includes: other work, other owners."""
        base = self.digest()
        project = make_project(self.root / 'other')
        (project / 'runtime/src/platform_sdl.cpp').write_text('another title', encoding='utf-8')
        (project / 'hostkit/shell/rrhk_menu.c').write_text('int shell_b;', encoding='utf-8')
        (project / 'runtime/src/retro_menu.c').write_text('int menu_b;', encoding='utf-8')
        self.assertEqual(self.digest(project), base)

    def test_line_endings_do_not_move_it(self):
        """Windows writes the adapted runtime with CRLF, Linux with LF."""
        base = self.digest()
        project = make_project(self.root / 'crlf')
        for path in (project / 'runtime/src/ppu.c', project / 'runtime/CMakeLists.txt', project / 'CMakeLists.txt'):
            path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n'))
        self.assertEqual(self.digest(project), base)


class ProfileForTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.native = Path(self.folder.name) / 'native'
        self.native.mkdir()
        self.project = make_project(Path(self.folder.name) / 'project')
        patcher = mock.patch.object(pgo, 'NATIVE', self.native)
        patcher.start()
        self.addCleanup(patcher.stop)

    def record(self, model: str, profile: bytes = b'profile', digest: str | None = None, compiler: str | None = CLANG):
        (self.native / pgo.PROFILE_FILES[model]).write_bytes(profile)
        entry = {'runtime_sha256': digest or pgo.runtime_digest(self.project), 'profile_sha256': hashlib.sha256(profile).hexdigest(), 'compiler': compiler}
        (self.native / pgo.RECORD_FILES[model]).write_text(json.dumps(entry), encoding='utf-8')

    def test_nothing_recorded_means_the_plain_build_and_says_so(self):
        file, reason = pgo.profile_for(self.project, 'dmg', CLANG)
        self.assertIsNone(file)
        self.assertIn('no recorded profile', reason)

    def test_a_profile_recorded_on_this_runtime_with_this_compiler_is_applied(self):
        self.record('dmg')
        file, reason = pgo.profile_for(self.project, 'dmg', CLANG)
        self.assertEqual(file, self.native / pgo.PROFILE_FILES['dmg'])
        self.assertIn('applied', reason)

    def test_a_runtime_that_changed_since_the_recording_is_refused_with_the_way_out(self):
        self.record('dmg')
        (self.project / 'runtime/src/ppu.c').write_text('int changed;', encoding='utf-8')
        file, reason = pgo.profile_for(self.project, 'dmg', CLANG)
        self.assertIsNone(file)
        self.assertIn('gameboy_pgo_profile.py record', reason)

    def test_another_version_of_the_compiler_is_refused_and_named(self):
        self.record('dmg')
        file, reason = pgo.profile_for(self.project, 'dmg', 'llvm-mingw 20270101')
        self.assertIsNone(file)
        self.assertIn(CLANG, reason)
        self.assertIn('20270101', reason)

    def test_a_record_without_a_compiler_is_refused(self):
        self.record('dmg', compiler=None)
        self.assertIsNone(pgo.profile_for(self.project, 'dmg', CLANG)[0])

    def test_another_compiler_than_the_converters_clang_gets_no_profile_and_no_message(self):
        """Visual Studio, a Linux distribution's GCC: the measure does not exist there, the conversion says nothing about it."""
        self.record('dmg')
        self.assertEqual(pgo.profile_for(self.project, 'dmg', None), (None, ''))

    def test_a_profile_file_that_is_not_the_recorded_one_is_refused(self):
        self.record('dmg')
        (self.native / pgo.PROFILE_FILES['dmg']).write_bytes(b'something else')
        self.assertIsNone(pgo.profile_for(self.project, 'dmg', CLANG)[0])

    def test_a_profile_file_missing_or_a_record_that_is_not_an_object_never_stops_a_conversion(self):
        self.record('dmg')
        (self.native / pgo.PROFILE_FILES['dmg']).unlink()
        self.assertIsNone(pgo.profile_for(self.project, 'dmg', CLANG)[0])
        for text in ('[1, 2]', '"text"', '12', 'not json'):
            with self.subTest(text=text):
                (self.native / pgo.RECORD_FILES['dmg']).write_text(text, encoding='utf-8')
                self.assertIn('no recorded profile', pgo.profile_for(self.project, 'dmg', CLANG)[1])

    def test_each_machine_reads_only_its_own_record(self):
        self.record('cgb')
        self.assertIsNone(pgo.profile_for(self.project, 'dmg', CLANG)[0])
        self.assertIsNotNone(pgo.profile_for(self.project, 'cgb', CLANG)[0])

    def test_the_profile_is_copied_into_the_project_and_a_stale_copy_is_removed(self):
        self.record('dmg')
        used, _ = pgo.install_profile(self.project, 'dmg', CLANG)
        copy = self.project / pgo.PROJECT_PROFILE
        self.assertTrue(used)
        self.assertEqual(copy.read_bytes(), b'profile')
        used, reason = pgo.install_profile(self.project, 'dmg', 'llvm-mingw 20270101')
        self.assertFalse(used)
        self.assertTrue(reason)
        self.assertFalse(copy.exists())


class RecorderTests(unittest.TestCase):
    def test_the_check_reads_the_counted_interpreter_fallback_and_refuses_a_run_without_it(self):
        from tools import gameboy_pgo_profile as tool
        line = '[INTERP] Summary: fallbacks=3 interpreter_entries=2 interpreter_instructions=40 interpreter_cycles=160'
        self.assertEqual(tool.interpreter_count(line), '3 handoffs, 2 entries, 40 instructions, 160 cycles')
        self.assertEqual(tool.interpreter_count('[INTERP] No interpreter fallback recorded.'), 'none')
        with self.assertRaisesRegex(SystemExit, 'nothing to compare'):
            tool.interpreter_count('[LIMIT] Reached frame limit 3000')


class CMakeTests(unittest.TestCase):
    def test_the_option_is_off_by_default_and_only_for_clang_and_the_runtimes_own_c_files(self):
        text = pgo.adapt_cmake('project(x)\n')
        self.assertTrue(text.startswith('project(x)\n'))
        self.assertIn('set(RR_GB_PGO OFF CACHE BOOL', text)
        self.assertIn('if(RR_GB_PGO AND CMAKE_C_COMPILER_ID STREQUAL "Clang"', text)
        self.assertIn('set_source_files_properties(${RR_GB_PGO_FILES} TARGET_DIRECTORY gbrt', text)
        self.assertNotIn('target_compile_options(gbrt', text)           # not the whole library: the host kit shell and the platform layer are not profiled
        self.assertNotIn('fprofile-instr-generate', text)             # nothing is trained at conversion time
        for name in pgo.PROFILED_SOURCES:
            self.assertIn(name, text)
        self.assertNotIn('rrhk_', text)

    def test_a_profile_that_no_longer_matches_a_function_is_not_hidden(self):
        text = pgo.adapt_cmake('')
        self.assertIn('-Wno-profile-instr-unprofiled', text)            # a function the training never ran: normal, and said why in the comment
        self.assertNotIn('-Wno-profile-instr-out-of-date', text)
        self.assertIn('-Werror=profile-instr-out-of-date', text)          # RR_GB_PGO_STRICT, which the recorder's check sets

    def test_the_recorders_build_instruments_the_same_files_and_no_others(self):
        for name in pgo.PROFILED_SOURCES:
            self.assertIn(name, pgo.CMAKE_INSTRUMENT)
        self.assertIn('-fprofile-instr-generate', pgo.CMAKE_INSTRUMENT)
        self.assertNotIn('target_compile_options(gbrt', pgo.CMAKE_INSTRUMENT)


class ShippedProfileTests(unittest.TestCase):
    def test_each_shipped_profile_matches_its_record(self):
        for model in ('dmg', 'cgb'):
            with self.subTest(model=model):
                entry = pgo.record_of(model)
                self.assertTrue(entry, 'the record of the profile is missing: run tools/gameboy_pgo_profile.py record')
                profile = pgo.NATIVE / pgo.PROFILE_FILES[model]
                self.assertEqual(hashlib.sha256(profile.read_bytes()).hexdigest(), entry['profile_sha256'])
                self.assertEqual(len(entry['runtime_sha256']), 64)
                self.assertRegex(entry['compiler'], r'^llvm-mingw \d+$')

    def test_the_recorded_compiler_is_the_one_the_converter_pins(self):
        """A bump of the pinned llvm-mingw makes the profile go plain: this fails first, so the profile is recorded again with the new compiler."""
        from retrorecomp import toolchain
        for model in ('dmg', 'cgb'):
            with self.subTest(model=model):
                self.assertEqual(pgo.record_of(model).get('compiler'), f'llvm-mingw {toolchain.LLVM_MINGW_VERSION}')


@unittest.skipUnless(RECOMPILER and (ENGINE / 'runtime/src/ppu.c').is_file(), 'the built Game Boy engine is not present')
class ShippedProfileFitsTheRuntimeTests(unittest.TestCase):
    """The profiles that ship were recorded on the runtime the converter makes today. The converter refuses a profile of another runtime and builds
    without it: correct games, the speed measure lost. That happened from 1.15.0 to 1.15.6 and no test saw it."""
    def test_the_recorded_digest_is_the_digest_of_a_project_made_now(self):
        for model, variant, flag in (('dmg', gameboy.DMG, 0x00), ('cgb', gameboy.COLOR, 0x80)):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as folder:
                project = Path(folder)
                rom = bytearray(32768)                  # an authored program (JR to itself): the runtime does not depend on the game
                rom[0x100:0x104] = bytes.fromhex('00c35001')
                rom[0x150:0x152] = bytes.fromhex('18fe')
                rom[0x143] = flag
                (project / 'rom.gb').write_bytes(rom)
                done = subprocess.run([str(RECOMPILER), str(project / 'rom.gb'), '-o', str(project), '--runtime-dir', str(ENGINE / 'runtime'),
                                       '--output-prefix', 'game', '--no-comments'], capture_output=True, timeout=120,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.assertEqual(done.returncode, 0, done.stderr[-500:])
                adapt_generated_project(project, 'authored', '0' * 64, 'Authored', variant=variant)
                self.assertEqual(pgo.runtime_digest(project), pgo.record_of(model).get('runtime_sha256'),
                                 f'the runtime changed after the {model} profile was recorded: every conversion would build without it. Record it again '
                                 'with tools/gameboy_pgo_profile.py record (docs/GAME_BOY.md)')


if __name__ == '__main__':
    unittest.main()
