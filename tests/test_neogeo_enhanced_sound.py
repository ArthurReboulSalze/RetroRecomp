"""The enhanced-mode sound rule is staged from the Neo Geo conversion only (retrorecomp/neogeo_enhanced_sound.py)."""
import inspect
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import neogeo_build, neogeo_enhanced_sound
from retrorecomp.paths import ROOT


@unittest.skipUnless((ROOT / '.deps' / 'geolith-libretro' / 'src' / 'geo.c').is_file(), 'needs the pinned Geolith sources')
class EnhancedSoundStagingTests(unittest.TestCase):
    def stage(self, folder: Path, plain: bool = False) -> Path:
        stage = neogeo_build.prepare_project
        if plain:        # a Neo Geo conversion earlier in the process may have installed the wrappers: the function under them
            stage = inspect.unwrap(stage)
        stage(folder)
        return folder / 'engine'

    def test_staging_alone_leaves_the_engine_without_the_rule(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = self.stage(Path(folder), plain=True)
            self.assertNotIn(neogeo_enhanced_sound.MARK, (engine / 'geo.c').read_text(encoding='utf-8'))
            self.assertNotIn(neogeo_enhanced_sound.MARK, (engine / 'geo_m68k.c').read_text(encoding='utf-8'))

    def test_installed_staging_adds_the_hook_once_and_twice_is_the_same(self):
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project):
            neogeo_enhanced_sound.install(neogeo_build)
            first = neogeo_build.prepare_project
            neogeo_enhanced_sound.install(neogeo_build)
            self.assertIs(first, neogeo_build.prepare_project)        # wrapped once
            with tempfile.TemporaryDirectory() as folder:
                project = Path(folder)
                engine = self.stage(project)
                geo, m68k = (engine / 'geo.c').read_text(encoding='utf-8'), (engine / 'geo_m68k.c').read_text(encoding='utf-8')
                self.assertEqual(geo.count('void rr_ng_sound_write_hook(void) {'), 1)
                self.assertEqual(geo.count('rr_ng_sound_seen = 0;\n    while (mcycs < MCYC_PER_FRAME) {'), 1)
                self.assertEqual(m68k.count('rr_ng_sound_write_hook();'), 2)
                self.stage(project)                                    # staged again: the same text
                self.assertEqual((engine / 'geo.c').read_text(encoding='utf-8'), geo)
                self.assertEqual((engine / 'geo_m68k.c').read_text(encoding='utf-8'), m68k)
                neogeo_enhanced_sound.patch_engine(engine)             # already there: nothing more
                self.assertEqual((engine / 'geo.c').read_text(encoding='utf-8'), geo)

    def test_the_furthest_the_sound_may_run_ahead_fits_its_buffers(self):
        """Blazing Star closed by itself: a burst of commands ran the Z80 past what Geolith's one-frame buffer holds."""
        import re
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project), tempfile.TemporaryDirectory() as folder:
            neogeo_enhanced_sound.install(neogeo_build)
            engine = self.stage(Path(folder))
            geo, ymfm = (engine / 'geo.c').read_text(encoding='utf-8'), (engine / 'geo_ymfm.c').read_text(encoding='utf-8')
        define = lambda name: int(re.search(rf'#define {name} (\d+)', geo)[1])
        frame = define('MCYC_PER_LINE') * 264
        self.assertIn('#define MCYC_PER_FRAME (MCYC_PER_LINE * 264)', geo)
        self.assertIn('if (target > 2u * MCYC_PER_FRAME - 1024u) target = 2u * MCYC_PER_FRAME - 1024u;', geo)
        self.assertGreater(1024, 23 * define('DIV_Z80'))               # the longest Z80 instruction stays inside the margin
        words = 2 * (2 * frame // (define('DIV_Z80') * define('DIV_YM2610')) + 1)
        self.assertGreater(int(re.search(r'#define SIZE_YMBUF (\d+)', ymfm)[1]), words)
        self.assertGreater(int(re.search(r'static int16_t audio\[(\d+)\];', (ROOT / 'native/neogeo_main.c').read_text(encoding='utf-8'))[1]), words)
        self.assertIn('ymbuf[SIZE_YMBUF]', ymfm)

    def test_a_changed_pinned_source_is_refused(self):
        with self.assertRaises(ValueError):
            neogeo_enhanced_sound._replace('nothing of the engine', 'void geo_exec(void) {', 'x')


class OtherMachinesNeverReceiveTheRuleTests(unittest.TestCase):
    """`install` wraps `neogeo_build.prepare_project` for the whole process (a batch may convert a Neo Geo game and then a game of
    another machine). The rule cannot reach the second one: it stages Geolith's CPU cores read-only from the pinned checkout and
    never calls the three Neo Geo entry points that stage `geo.c` / `geo_m68k.c`; the pinned checkout itself is never patched."""
    ENTRY_POINTS = ('prepare_project', 'convert_reference', 'compile_native', 'convert_native', 'preparation_tool')
    OWNERS = {'neogeo_build.py', 'neogeo_conversion.py', 'neogeo_enhanced_sound.py'}

    def test_only_the_neo_geo_modules_name_the_staging_entry_points(self):
        import re
        pattern = re.compile(r'\b(%s)\b' % '|'.join(self.ENTRY_POINTS))
        found = {}
        for source in sorted((ROOT / 'retrorecomp').rglob('*.py')):
            if source.name in self.OWNERS:
                continue
            hits = sorted({m.group(1) for m in pattern.finditer(source.read_text(encoding='utf-8'))})
            if hits:
                found[source.relative_to(ROOT).as_posix()] = hits
        self.assertEqual(found, {}, 'a module outside the Neo Geo names a staging entry point: it could receive the sound rule '
                                   '(and the stamps would not say so): declare it on the Neo Geo or stage another way')

    @unittest.skipUnless((ROOT / '.deps' / 'geolith-libretro' / 'src' / 'geo.c').is_file(), 'needs the pinned Geolith sources')
    def test_the_pinned_checkout_is_never_patched(self):
        pinned = ROOT / '.deps' / 'geolith-libretro' / 'src'
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project):
            neogeo_enhanced_sound.install(neogeo_build)
            with tempfile.TemporaryDirectory() as folder:
                neogeo_build.prepare_project(Path(folder))
                self.assertIn(neogeo_enhanced_sound.MARK, (Path(folder) / 'engine' / 'geo.c').read_text(encoding='utf-8'))
        for name in ('geo.c', 'geo_m68k.c'):
            self.assertNotIn(neogeo_enhanced_sound.MARK, (pinned / name).read_text(encoding='utf-8'), name)


if __name__ == '__main__':
    unittest.main()
