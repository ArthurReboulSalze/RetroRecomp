"""The enhanced-mode sound rule is staged from the Neo Geo conversion only (retrorecomp/neogeo_enhanced_sound.py)."""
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
        if plain:        # a Neo Geo conversion earlier in the process may have installed the wrapper: the function under it
            stage = getattr(stage, '__wrapped__', stage)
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

    def test_a_changed_pinned_source_is_refused(self):
        with self.assertRaises(ValueError):
            neogeo_enhanced_sound._replace('nothing of the engine', 'void geo_exec(void) {', 'x')


if __name__ == '__main__':
    unittest.main()
