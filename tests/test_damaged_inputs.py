"""One file that cannot be read never costs the others: names that are not UTF-8, damaged archives and sheets, settings files."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from retrorecomp import batch, paths, rom_sources, ui_bridge


class DamagedInputs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def corrupt_zip(self) -> Path:
        path = self.root / 'bad.zip'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as out:
            out.writestr('game.nes', os.urandom(4096))
        data = bytearray(path.read_bytes())
        data[60:200] = b'\xff' * 140
        path.write_bytes(data)
        return path

    def test_a_damaged_archive_is_an_item_in_error_and_matches_nothing(self):
        path = self.corrupt_zip()
        with patch.object(batch, 'read_source', side_effect=__import__('zlib').error('bad stream')):
            item, _ = batch._identified(path, None)
        self.assertTrue(item.error)
        sources = rom_sources.RomSources(self.root / 'sources.json')
        with patch.object(sources, 'identities', side_effect=__import__('struct').error('short')):
            self.assertFalse(sources.matches(path, type('Game', (), {'identity': 'a', 'system': 'nes'})))

    def test_an_incomplete_sheet_is_an_item_in_error(self):
        # Through the whole scan, nothing replaced: the files of a sheet are listed before the disc is read.
        (self.root / 'cut.bin').write_bytes(bytes(2352))
        for line in ('INDEX 01', 'INDEX', 'TRACK', 'INDEX 01 00:00'):
            path = self.root / 'cut.cue'
            path.write_text(f'FILE "cut.bin" BINARY\n  TRACK 01 MODE2/2352\n    {line}\n', encoding='ascii')
            with self.subTest(line=line):
                item, = batch.identify_all(path)
                self.assertTrue(item.error)

    def test_sheets_with_an_incomplete_line_stay_separate_files(self):
        sheets = []
        for number in (1, 2):
            (self.root / f'{number}.bin').write_bytes(bytes(2352))
            sheets.append(self.root / f'Game (Disc {number}).cue')
            sheets[-1].write_text(f'FILE "{number}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01\n', encoding='ascii')
        good = self.root / 'good.nes'
        good.write_bytes(b'NES')
        self.assertEqual(rom_sources.disk_sets([*sheets, good]).paths, [*sheets, good])

    @unittest.skipIf(os.name == 'nt', 'a Linux file name')
    def test_a_name_that_is_not_utf8_is_sent_and_grouped(self):
        name = os.fsdecode(b'Pok\xe9mon.nes')
        wire = io.BytesIO()
        ui_bridge.Channel(None, wire).event('rows', path=name, title='\u30bc\u30eb\u30c0')
        self.assertEqual(json.loads(wire.getvalue().decode('utf-8'))['path'], name)
        self.assertIn('\u30bc\u30eb\u30c0'.encode(), wire.getvalue())
        self.assertTrue(rom_sources._playlist_path(self.root, 'x', [name]))

    @unittest.skipIf(os.name == 'nt', 'a Linux file name')
    def test_a_name_that_is_not_utf8_goes_through_a_batch(self):
        path = self.root / os.fsdecode(b'Pok\xe9mon (Europe).nes')
        path.write_bytes(b'not a game')
        item, = batch.identify_all(path)
        self.assertEqual(item.title, 'Pok?mon')
        record = batch.convert_batch([item], self.root / 'out', emit=lambda text: None)      # refused, and recorded
        self.assertEqual(len(record['games']), 1)
        written = (self.root / 'out/datas/Retro-Recomp-batch.json').read_bytes()
        self.assertEqual(json.loads(written.decode('utf-8'))['games'][0]['rom'], str(path))

    @unittest.skipIf(os.name == 'nt', "Windows' own functions write it there")
    def test_a_settings_file_is_edited_line_by_line(self):
        path = self.root / 'Retro-Recomp.ini'
        write = lambda **entries: paths.write_ini_entries(path, {'Interface': entries})
        write(language='en')
        self.assertEqual(path.read_bytes(), b'[Interface]\nlanguage=en\n')
        for before, after in (
                (b'\xef\xbb\xbf[Interface]\r\nlanguage=en\r\n', b'\xef\xbb\xbf[Interface]\r\nlanguage=fr\r\n'),
                (b'; \xe9t\xe9\nstray\n[interface]\nLanguage = en\n\n[Z]\na:b=1', b'; \xe9t\xe9\nstray\n[interface]\nlanguage=fr\n\n[Z]\na:b=1\n'),
                (b'[Interface]\nx=1\n\n[Z]\n', b'[Interface]\nx=1\nlanguage=fr\n\n[Z]\n'),
                (b'[Z]\na=1\n', b'[Z]\na=1\n\n[Interface]\nlanguage=fr\n')):
            path.write_bytes(before)
            write(language='fr')
            self.assertEqual(path.read_bytes(), after)

    @unittest.skipIf(os.name == 'nt', 'Windows opens it itself')
    def test_the_conversion_log_is_opened_not_started(self):
        log = self.root / 'game.log'
        log.write_text('why')
        bridge = type('Bridge', (), {'results': {}, 'items': {}})()
        with patch.object(ui_bridge, 'conversion_log', return_value=log), patch.object(ui_bridge.subprocess, 'Popen') as popen:
            self.assertEqual(ui_bridge.Bridge.op_open(bridge, 'p0', 'conversion_log'), {'opened': True})
        self.assertEqual(popen.call_args.args[0], ['xdg-open', str(log)])


if __name__ == '__main__':
    unittest.main()
