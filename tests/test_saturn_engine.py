"""The Sega Saturn's staged engine and game project, on an authored repository and authored discs.

No byte of the engine is used: a tiny git repository stands in for it, with one patch and one adaptation.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import disc_pack, saturn, saturn_build, saturn_engine
from retrorecomp.core import ConversionError
from retrorecomp.saturn_split import split_functions
from tests.test_saturn_disc import AUDIO_SECTORS, DATA_SECTORS, SECTOR, header, write_disc

PATCH = """diff --git a/engine/a.c b/engine/a.c
--- a/engine/a.c
+++ b/engine/a.c
@@ -1 +1 @@
-int a = 1;
+int a = 2;
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', '-C', str(repo), *args],
                          check=True, capture_output=True, text=True).stdout.strip()


class StageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-engine-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.repo = self.root / 'engine-repo'
        (self.repo / 'engine').mkdir(parents=True)
        (self.repo / 'tools').mkdir()
        _git(self.repo, 'init', '-q')
        (self.repo / 'engine' / 'a.c').write_text('int a = 1;\n', encoding='ascii', newline='\n')
        (self.repo / 'tools' / 'build.py').write_text('LIMIT = 3\n', encoding='ascii', newline='\n')
        _git(self.repo, 'add', '.')
        _git(self.repo, 'commit', '-q', '-m', 'pinned')
        self.commit = _git(self.repo, 'rev-parse', 'HEAD')
        # A local edit after the pin never reaches a staged copy.
        (self.repo / 'engine' / 'a.c').write_text('int a = 99;\n', encoding='ascii', newline='\n')
        self.patches = self.root / 'patches'
        self.patches.mkdir()
        (self.patches / 'engine.diff').write_text(PATCH, encoding='ascii', newline='\n')
        self.options = dict(commit=self.commit, series=(('engine.diff', ''),),
                            adaptations=(('tools/build.py', (('LIMIT = 3\n', 'LIMIT = 0\n'),)),))

    def test_a_drawing_patch_keeps_the_captures_and_any_other_does_not(self):
        self.assertTrue(set(saturn_engine.PRESENTATION) < {name for name, _ in saturn_engine.SERIES})
        self.assertNotEqual(saturn_engine.capture_identity(), saturn_engine.identity())
        kept = tuple(row for row in saturn_engine.SERIES if row[0] not in saturn_engine.PRESENTATION)
        self.assertEqual(saturn_engine.capture_identity(), saturn_engine.identity(series=kept))
        self.assertNotEqual(saturn_engine.capture_identity(), saturn_engine.identity(series=kept[:-1]))

    def test_the_pinned_tree_is_staged_patched_and_adapted(self):
        target = saturn_engine.stage(self.root / 'cache', self.repo, self.patches, **self.options)
        self.assertEqual((target / 'engine' / 'a.c').read_text(encoding='ascii'), 'int a = 2;\n')
        self.assertEqual((target / 'tools' / 'build.py').read_text(encoding='ascii'), 'LIMIT = 0\n')
        self.assertFalse((target / '.git').exists())
        key = saturn_engine.identity(self.patches, **self.options)
        self.assertEqual((target / saturn_engine.MARKER).read_text(encoding='ascii').strip(), key)
        self.assertEqual(target.name, f'saturn-engine-{key[:16]}')

    def test_a_staged_copy_is_made_once(self):
        first = saturn_engine.stage(self.root / 'cache', self.repo, self.patches, **self.options)
        (first / 'engine' / 'kept.txt').write_text('still here', encoding='ascii')
        again = saturn_engine.stage(self.root / 'cache', self.repo, self.patches, **self.options)
        self.assertEqual(first, again)
        self.assertTrue((again / 'engine' / 'kept.txt').exists())

    def test_another_patch_is_another_staged_copy(self):
        first = saturn_engine.identity(self.patches, **self.options)
        (self.patches / 'engine.diff').write_text(PATCH.replace('int a = 2;', 'int a = 3;'), encoding='ascii', newline='\n')
        self.assertNotEqual(first, saturn_engine.identity(self.patches, **self.options))

    def test_a_patch_or_an_adaptation_that_does_not_apply_is_an_error(self):
        (self.patches / 'engine.diff').write_text(PATCH.replace('-int a = 1;', '-int a = 7;'), encoding='ascii', newline='\n')
        with self.assertRaises(saturn_engine.EngineError):
            saturn_engine.stage(self.root / 'cache', self.repo, self.patches, **self.options)
        (self.patches / 'engine.diff').write_text(PATCH, encoding='ascii', newline='\n')
        broken = dict(self.options, adaptations=(('tools/build.py', (('LIMIT = 9\n', 'x'),)),))
        with self.assertRaises(saturn_engine.EngineError):
            saturn_engine.stage(self.root / 'cache', self.repo, self.patches, **broken)

    def test_no_checkout_is_a_clear_error(self):
        with self.assertRaises(saturn_engine.EngineError):
            saturn_engine.stage(self.root / 'cache', self.root / 'nowhere', self.patches, **self.options)

    def test_the_real_series_and_adaptations_are_well_formed(self):
        for name, _ in saturn_engine.SERIES:
            self.assertTrue((saturn_engine.PATCHES / name).is_file(), name)
        for name, replacements in saturn_engine.ADAPTATIONS:
            olds = [old for old, _ in replacements]
            self.assertTrue(all(olds), name)
            self.assertEqual(len(olds), len(set(olds)), name)


class SplitTests(unittest.TestCase):
    """A generated module in pieces: the same functions, once each, in files that only lose `static`."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-split-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        heads = [f'fn_{0x06060000 + 16 * n:08x}(Sh2FunctionContext *context)' for n in range(6)]
        self.bodies = [f'Sh2FunctionResult {head}\n{{\n    /* {"x" * 40} */\n    return {n};\n}}\n' for n, head in enumerate(heads)]
        text = '#define SH2_PC(at) (at)\n' + ''.join(f'#define {h[:11]} stage_{h[:11]}\nstatic Sh2FunctionResult {h};\n' for h in heads)
        text += 'static const Sh2Function stage_index[] = {fn_06060000};\nconst Sh2FunctionCode stage_image = {0};\n'
        text += '#define stage_lookup(context, pc) look(&stage_image, context, pc)\n\n' + ''.join('static ' + body + '\n' for body in self.bodies)
        text += 'const Sh2FunctionEntry stage[] = {{0x06060000, fn_06060000}};\nconst size_t stage_count = 1;\n'
        self.source = self.root / 'stage.c'
        self.source.write_text(text, encoding='ascii', newline='\n')

    def test_a_small_module_stays_whole(self):
        self.assertEqual(split_functions(self.source, 'stage'), [self.source])

    def test_every_body_is_in_one_piece_and_the_tables_in_the_first(self):
        files = split_functions(self.source, 'stage', limit=200, whole=100)
        texts = [file.read_text(encoding='ascii') for file in files]
        self.assertGreater(len(files), 3)
        for body in self.bodies:
            self.assertEqual([text.count(body) for text in texts].count(1), 1)
            self.assertEqual(texts[0].count(body), 0)
        self.assertTrue(all('static Sh2FunctionResult' not in text for text in texts))
        self.assertIn('stage_index[] =', texts[0])
        self.assertIn('stage_count = 1', texts[0])
        self.assertTrue(all('extern const Sh2FunctionCode stage_image;' in text and '#define stage_lookup(' in text for text in texts[1:]))
        kept = files[1].stat().st_mtime_ns
        self.assertEqual(split_functions(self.source, 'stage', limit=200, whole=100), files)
        self.assertEqual(files[1].stat().st_mtime_ns, kept)                   # unchanged: not compiled again


class SwitchTableTests(unittest.TestCase):
    """The reader of the compilers' switches that patch 42 adds to the engine, run on a program written here."""
    BASE = 0x06004000

    def setUp(self):
        patch = (saturn_engine.PATCHES / '42-switch-tables.patch').read_text(encoding='utf-8')
        added = '\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+') and not line.startswith('+++'))
        scope: dict = {}
        exec(added[added.index('def found_tables('):added.index('    return edges\n') + len('    return edges\n')], scope)
        self.found = scope['found_tables']

    def image(self, *words):
        return b''.join((word & 0xFFFF).to_bytes(2, 'big') for word in words)

    def test_both_compilers_forms_are_read_whole(self):
        # mov #2,r1; cmp/hi r1,r4; bf/s; mov r4,r1; add r1,r1; mova table,r0; mov.w @(r0,r1),r1; add r1,r0; jmp @r0; nop; table; three cases
        words = [0xE102, 0x3416, 0x8F02, 0x6143, 0x311C, 0xC702, 0x011D, 0x301C, 0x402B, 0x0009, 6, 8, 10, 0x000B, 0x0009, 0x000B, 0x0009]
        at = self.BASE + 16
        self.assertEqual(self.found(self.image(*words), self.BASE), {(at, self.BASE + 26), (at, self.BASE + 28), (at, self.BASE + 30)})
        # mov #2,r1; cmp/hs r1,r0; bf; shll r0; mov r0,r1; mova table,r0; mov.w @(r0,r1),r0; braf r0; nop: from the branch's own address
        words = [0xE102, 0x3012, 0x8B00, 0x4000, 0x6103, 0xC702, 0x001D, 0x0023, 0x0009, 0x0009, 6, 8, 0x000B, 0x0009, 0x0009]
        at = self.BASE + 14
        self.assertEqual(self.found(self.image(*words), self.BASE), {(at, self.BASE + 24), (at, self.BASE + 26)})

    def test_a_switch_without_a_bound_or_with_an_impossible_case_is_left_out(self):
        words = [0xE102, 0x3416, 0x8F02, 0x6143, 0x311C, 0xC702, 0x011D, 0x301C, 0x402B, 0x0009, 6, 8, 10, 0x000B, 0x0009, 0x000B, 0x0009]
        self.assertEqual(self.found(self.image(0x0009, 0x0009, *words[2:]), self.BASE), set())
        for wrong in (7, 0x7000, 2):                   # odd, outside the image, in the table itself
            self.assertEqual(self.found(self.image(*words[:11], wrong, *words[12:]), self.BASE), set())


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-project-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_the_title_folder(self):
        disc = write_disc(self.root, 'disc', header(product='MK-99999'))
        title = saturn_build.write_title(self.root / 'project', saturn.read_input(disc).identity, Path('C:/engine'))
        manifest = json.loads((title / 'title.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['disc']['product'], 'MK-99999')
        self.assertIn('include("C:/engine/cmake/SaturnTitle.cmake")', (title / 'CMakeLists.txt').read_text(encoding='ascii'))
        self.assertEqual((title / 'assets' / 'cover.png').read_bytes()[:8], b'\x89PNG\r\n\x1a\n')

    def _host(self, digest: str, engine: Path, *more) -> Path:
        """The shell staged with an authored BIOS; the pack's decoders, from the pinned libchdr, are not needed here."""
        bios = self.root / 'player.bin'
        bios.write_bytes(b'authored firmware')
        with mock.patch.object(disc_pack, 'stage_decoder'):
            return saturn_build.stage_host(self.root / 'project', digest, engine, bios, *more)

    def _licensed_engine(self) -> Path:
        engine = self.root / 'engine'
        for name in ('LICENSE', 'LICENSING.md', 'THIRD_PARTY_NOTICES.md', 'external/sh2-recomp-core/LICENSE', 'external/sh2-recomp-core/LICENSE-SCOPE.md',
                     'external/m68k-recomp-core/LICENSE', 'external/m68k-recomp-core/LICENSE-SCOPE.md', 'external/m68k-recomp-core/LICENSES/a.txt',
                     'external/shared-cores/x/LICENSE', 'external/shared-cores/x/LICENSE-SCOPE.md', 'external/shared-cores/x/licenses/b',
                     'external/musashi/readme.txt'):
            (engine / name).parent.mkdir(parents=True, exist_ok=True)
            (engine / name).write_text(f'terms of {name}', encoding='utf-8')
        return engine

    def test_the_engine_licences_go_whole_into_the_notices_and_a_missing_one_is_an_error(self):
        engine = self._licensed_engine()
        host = self._host('cd' * 32, engine, 'GAME')
        notices = (host / 'notices.txt').read_text(encoding='utf-8')
        for name in ('LICENSE', 'LICENSING.md', 'external/m68k-recomp-core/LICENSES/a.txt', 'external/shared-cores/x/licenses/b', 'external/musashi/readme.txt'):
            self.assertIn(f'terms of {name}', notices)
        config = (host / 'saturn_game_config.h').read_text(encoding='utf-8')
        self.assertIn('#define RR_SATURN_GAME_NAME "GAME"', config)
        self.assertIn('#define RR_SATURN_DISC_SHA "' + 'cd' * 32 + '"', config)
        (engine / 'external/musashi/readme.txt').unlink()
        with self.assertRaisesRegex(saturn_engine.EngineError, 'musashi'):
            saturn_engine.licence_texts(engine)

    def test_the_player_shell_is_staged_and_joins_the_game_only(self):
        digest = 'ab' * 32
        host = self._host(digest, self._licensed_engine())
        for name in (*(name for name in saturn_build.HOST_SOURCES if name != 'zstddeclib.c'), 'disc_pack.h', 'saturn_host.h', 'hostkit/hostkit.h', 'hostkit/adapters/rrhk_saturn.c',
                     'runtime_feedback_config.h', 'notices.txt', 'content.rc'):
            self.assertTrue((host / name).is_file(), name)
        self.assertIn(digest.encode(), (host / 'export-identity.bin').read_bytes())
        self.assertEqual((host / 'bios.bin').read_bytes(), b'authored firmware')
        self.assertIn('103 RCDATA "bios.bin"', (host / 'content.rc').read_text(encoding='utf-8'))
        before = (host / 'saturn_host.c').stat().st_mtime_ns
        self._host(digest, self.root / 'engine')
        self.assertEqual((host / 'saturn_host.c').stat().st_mtime_ns, before, 'an unchanged file keeps its time')
        disc = write_disc(self.root, 'disc', header())
        title = saturn_build.write_title(self.root / 'project', saturn.read_input(disc).identity, Path('C:/engine'), host)
        cmake = (title / 'CMakeLists.txt').read_text(encoding='utf-8')
        # The preparation run alone is optimised here, before the title takes the flags; the game keeps the engine's own Release flags.
        self.assertLess(cmake.index('if(SATURNLLR_PREPARE)\n  set(CMAKE_C_FLAGS_DEBUG "-O2")'), cmake.index('saturnllr_add_title('))
        self.assertGreater(cmake.index('saturn_firmware.c'), cmake.index('saturnllr_add_title('))
        self.assertIn('COMPILE_OPTIONS "-O0;-fno-sanitize=undefined"', cmake)      # Zig's checks have no run time in a program linked with -O2
        self.assertNotIn('FLAGS_RELEASE', cmake)
        # After the title (the engine's target exists then), and only on the game's own configure.
        self.assertLess(cmake.index('saturnllr_add_title('), cmake.index('if(RR_SATURN_HOST)'))
        for line in ('SATURNLLR_RUNNER_ENTRY=saturn_runner_main', 'SATURNLLR_EXTERNAL_HOST=1', 'SATURNLLR_EXTERNAL_MEDIA=1', '"${RR_HOST}/saturn_disc.c"', 'SDL2::SDL2-static',
                     '"${RR_HOST}/hostkit/adapters/rrhk_saturn.c"', '"${RR_HOST}/saturn_game.c"'):
            self.assertIn(line, cmake)
        # The preparation configure turns it off, the game's turns it on (saturn_engine.ADAPTATIONS).
        build_title = dict(saturn_engine.ADAPTATIONS)['tools/build_title.py']
        self.assertEqual(sum("'-DRR_SATURN_HOST=ON'" in new for _, new in build_title), 1)
        self.assertEqual(sum("'-DRR_SATURN_HOST=OFF'" in new for _, new in build_title), 1)

    def test_the_disc_copy_has_one_file_per_track_at_its_index_00(self):
        disc = write_disc(self.root, 'disc', header(), 'single')
        game = saturn.read_input(disc)
        cue = saturn_build.write_disc(disc, self.root / 'project', game.sha256)
        self.assertEqual((cue.parent / 'track01.bin').stat().st_size, DATA_SECTORS * SECTOR)
        self.assertEqual((cue.parent / 'track02.bin').stat().st_size, AUDIO_SECTORS * SECTOR)
        text = cue.read_text(encoding='ascii')
        self.assertEqual(text.count('FILE '), 2)
        self.assertIn('TRACK 02 AUDIO', text)
        self.assertEqual(saturn.read_input(cue).identity.header, game.identity.header)
        before = (cue.parent / 'track01.bin').stat().st_mtime_ns
        saturn_build.write_disc(disc, self.root / 'project', game.sha256)
        self.assertEqual((cue.parent / 'track01.bin').stat().st_mtime_ns, before, 'the same disc is not copied twice')

    def test_a_dump_of_the_data_alone_is_refused_not_filled_with_silence(self):
        with self.assertRaisesRegex(ConversionError, 'whole dump'):
            saturn_build.write_disc(write_disc(self.root, 'disc', header(), 'iso'), self.root / 'project', 'x')

    def test_no_patch_carries_windows_line_ends(self):
        for patch in sorted(saturn_engine.PATCHES.glob('*.patch')):
            self.assertNotIn(b'\r', patch.read_bytes(), patch.name)

    def test_the_patches_apply_below_a_git_repository_too(self):
        """git takes a patch's paths for those of the repository around the folder, and skips them all without a word."""
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True, capture_output=True)
        target = self.root / 'data' / 'engine'
        target.mkdir(parents=True)
        (target / 'a.txt').write_text('one\n', encoding='ascii', newline='\n')
        patch = self.root / 'one.patch'
        patch.write_text('--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-one\n+two\n', encoding='ascii', newline='\n')
        saturn_engine._apply(target, patch, '')
        self.assertEqual((target / 'a.txt').read_text(encoding='ascii'), 'two\n')


if __name__ == '__main__':
    unittest.main()
