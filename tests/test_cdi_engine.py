"""The adaptation of the pinned CD-i engine, without the engine (no network, no compiler): an authored tree holding just the texts the edits look
for stands in for the checkout."""
from __future__ import annotations

import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import cdi_engine, compilation_inputs, core  # noqa: E402
from retrorecomp.paths import ASSETS  # noqa: E402


def write_tree(folder: Path, skip: str | None = None) -> Path:
    source = folder / 'engine' / 'src'
    source.mkdir(parents=True, exist_ok=True)
    for name in (*cdi_engine.SOURCES, *cdi_engine.HEADERS):
        text = f'/* {name} */\n' + ''.join(old * count for file, old, _, count in cdi_engine.EDITS if file == name and old != skip)
        (source / name).write_text(text, encoding='utf-8', newline='\n')
    return folder / 'engine'


class EngineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        # The text the native steps need of m68k.c is tests/test_cdi_codegen.py's matter: the authored tree does not hold it.
        patch = mock.patch.object(cdi_engine, 'handlers', lambda text: text)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_copy_holds_every_edit_and_our_files(self):
        stage = cdi_engine.stage(write_tree(self.folder), self.folder / 'stage')
        for name, old, new, _ in cdi_engine.EDITS:
            self.assertIn(new, (stage / name).read_text(encoding='utf-8'))
            if old not in new:                  # an edit may add beside the text it finds
                self.assertNotIn(old, (stage / name).read_text(encoding='utf-8'))
        self.assertTrue((stage / 'cdi.c').read_text(encoding='utf-8').endswith('#include "cdi_access.inc"\n'))
        self.assertEqual({path.name for path in stage.iterdir()},
                         {*cdi_engine.SOURCES, *cdi_engine.HEADERS, *cdi_engine.OWN_SOURCES, *cdi_engine.OWN_HEADERS})

    def test_a_file_is_written_only_when_its_text_changes(self):
        checkout = write_tree(self.folder)
        stage = cdi_engine.stage(checkout, self.folder / 'stage')
        before = {path.name: path.stat().st_mtime_ns for path in stage.iterdir()}
        cdi_engine.stage(checkout, stage)
        self.assertEqual(before, {path.name: path.stat().st_mtime_ns for path in stage.iterdir()})

    def test_an_engine_whose_text_moved_stops_the_conversion(self):
        for name, old, _, _ in cdi_engine.EDITS:
            with self.subTest(name), self.assertRaisesRegex(core.ConversionError, 'pinned CD-i engine changed'):
                cdi_engine.adapted(write_tree(self.folder, skip=old))

    def test_the_decoders_and_the_cartridge_of_the_engine_are_not_compiled(self):
        for name in ('dvc.c', 'mpeg1v.c', 'mpeg1a.c', 'disc.c', 'chd.c', 'flac.c', 'lzma.c', 'inflate.c', 'zip.c', 'main.c', 'serial.c'):
            self.assertNotIn(name, cdi_engine.SOURCES)
        self.assertRegex(cdi_engine.ENGINE_REV, '^[0-9a-f]{40}$')

    def test_no_host_clock_and_no_floating_point_in_our_machine_files(self):
        for name in (*cdi_engine.OWN_SOURCES, *cdi_engine.OWN_HEADERS):
            text = (ASSETS / 'native/cdi_machine' / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r'\b(time|localtime|mktime|clock|pow)\s*\(|\b(double|float)\b', name)
            self.assertIn(f'native/cdi_machine/{name}', compilation_inputs.manifest_names('cdi'))

    def test_a_change_of_disc_is_told_to_the_driver_and_starts_the_next_read_on_the_other_buffer(self):
        """Creature Shock, disc 1 to disc 2: the status carries bit 6 once a tray has closed (the driver then asks for the disc base), and the first read after
        it starts on the turn after the last sector's. Both only after a tray closing, so a game that never changes disc computes what it did."""
        edits = {(name, new): count for name, _, new, count in cdi_engine.EDITS}
        wanted = ('(s->fresh ? 0x40 : 0)', 's->fresh = s->swapped = 1;', 's->fresh = s->swapped = 0;', '!c->last_buf', 'c->last_buf = c->dbuf & 1;', 'm->cd.swapped = 1;',
                  'case SLAVE_TRAY_CLOSING: b[2] = MECH_OPEN;')
        for text in wanted:
            self.assertTrue(any(text in new for _, new in edits), text)
        self.assertTrue(all(count == 1 for count in edits.values()))


if __name__ == '__main__':
    unittest.main()
