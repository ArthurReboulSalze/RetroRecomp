"""A big queue starts at once (F-V9): the checks made before the line opens never open an item's own file. An Amiga install's
Kickstart is checked by its own conversion, which fails that game alone with the same sentence."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import amiga_kickstart, conversion_run
from retrorecomp.batch import BatchItem
from retrorecomp.i18n import tr as translate


def tr(key, **values):
    return translate(key, 'en', **values)


class StartFast(unittest.TestCase):
    def amiga_queue(self, count=300):
        return [BatchItem(Path(f'//nas/whd/game{index}.lha'), f'Game {index}', 'amiga', f'{index:064x}') for index in range(count)]

    def test_no_install_is_opened_before_the_line_starts(self):
        items = self.amiga_queue() + [BatchItem(Path('//nas/whd/aga.lha'), 'Aga', 'a1200', 'f' * 64)]
        with patch.object(amiga_kickstart, 'require', Mock()) as require, \
                patch.object(amiga_kickstart, 'kickstart_request', Mock()) as request:
            conversion_run.check_firmware(items, {}, 'en', tr)
        require.assert_not_called()
        request.assert_not_called()

    def test_x68000_sets_are_not_read_before_the_start_but_a_missing_ipl_is_reported(self):
        item = BatchItem(Path('//nas/x68/game.dim'), 'Game', 'x68', 'a' * 64)
        with patch('retrorecomp.x68000.machine', Mock()) as machine:
            with self.assertRaises(ValueError) as caught:
                conversion_run.check_firmware([item], {}, 'en', tr)
            self.assertIn('IPL', str(caught.exception))
        machine.assert_not_called()

    def test_a_valid_qsound_rom_settles_every_cps_set_without_reading_them(self):
        items = [BatchItem(Path(f'//nas/cps/s{n}.zip'), f's{n}', 'cps1', f'{n:064x}') for n in range(50)]
        with patch('retrorecomp.cps1_qsound.validate_dsp_rom', Mock(return_value={})), \
                patch('retrorecomp.cps1_qsound.path_needs_dsp_rom', Mock()) as needs:
            conversion_run.check_firmware(items, {}, 'en', tr)
        needs.assert_not_called()

    def test_a_missing_qsound_rom_is_still_reported_up_front_and_the_scan_says_so(self):
        items = [BatchItem(Path(f'//nas/cps/s{n}.zip'), f's{n}', 'cps1', f'{n:064x}') for n in range(5)]
        notes = []
        with patch('retrorecomp.cps1_qsound.validate_dsp_rom', Mock(side_effect=ValueError('absent'))), \
                patch('retrorecomp.cps1_qsound.path_needs_dsp_rom', Mock(side_effect=lambda path: path.name == 's4.zip')):
            with self.assertRaises(ValueError) as caught:
                conversion_run.check_firmware(items, {}, 'en', tr, note=notes.append)
        self.assertIn('absent', str(caught.exception))
        self.assertTrue(notes and notes[0].endswith('1/5') and notes[-1].endswith('5/5'), notes)
        # no set needs it: the batch starts
        with patch('retrorecomp.cps1_qsound.validate_dsp_rom', Mock(side_effect=ValueError('absent'))), \
                patch('retrorecomp.cps1_qsound.path_needs_dsp_rom', Mock(return_value=False)):
            conversion_run.check_firmware(items, {}, 'en', tr)

    def test_a_game_whose_install_needs_a_missing_kickstart_fails_alone_with_the_message(self):
        from retrorecomp import amiga_conversion
        request = amiga_kickstart.Request('Some Game', 'header', ({'name': '40063.A500', 'size': 0x80000, 'crc16': 1},), 11)
        source = Mock(slave_path='Game/Game.slave', title='Some Game')
        with tempfile.TemporaryDirectory() as folder, \
                patch('retrorecomp.amiga.converter_available', Mock(return_value=True)), \
                patch('retrorecomp.amiga.read_input', Mock(return_value=source)), \
                patch.object(amiga_kickstart, 'kickstart_request', Mock(return_value=request)):
            with self.assertRaises(amiga_conversion.ConversionError) as caught:
                amiga_conversion.convert(Path(folder) / 'game.lha', amiga_kickstart=None)
        self.assertEqual(str(caught.exception), amiga_kickstart.blocked_message(request, 'en'))
        self.assertIn('Some Game', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
