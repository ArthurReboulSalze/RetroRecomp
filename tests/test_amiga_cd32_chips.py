"""The second core of the Amiga CD32 and the CDTV, RR-Chips (retrorecomp/amiga_cd32_chips.py): what it answers to the conversion, and its comparison with vAmiga."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import amiga_cd32_build, amiga_cd32_chips, amiga_cd32_conversion, machine_cores
from retrorecomp.amiga_cd32_chips import Chips, UNFINISHED, convert, convert_cdtv, differences, told

CD32 = amiga_cd32_build.CONSOLES['cd32']
HEAD = 'frame,cpu,ram,image,sound,audible'
SAME = [(1, 'a', 'b', 'c', 'd'), (2, 'e', 'f', 'g', 'h'), (3, 'i', 'j', 'k', 'l')]


class ComparisonTests(unittest.TestCase):
    def compare(self, ours, theirs):
        with tempfile.TemporaryDirectory() as name:
            paths = [Path(name) / side for side in ('ours.csv', 'theirs.csv')]
            for path, rows in zip(paths, (ours, theirs)):
                path.write_text('\n'.join([HEAD, *(','.join(map(str, row)) + ',1' for row in rows)]) + '\n', encoding='ascii')
            return differences(*paths)

    def test_the_sound_is_counted_and_not_judged(self):
        ours = [(*row[:4], 'z') for row in SAME]
        row = self.compare(ours, SAME)
        self.assertEqual((row['same'], row['frames'], row['frames_that_differ']), (True, 3, {'cpu_registers': 0, 'ram': 0, 'picture': 0, 'sound': 3}))

    def test_the_first_frame_s_clock_and_a_frame_vamiga_did_not_finish_are_no_difference(self):
        ours = [(1, 'x', 'b', 'c', 'd'), SAME[1], SAME[2]]
        theirs = [SAME[0], (2, 'e', 'f', UNFINISHED[0], 'h'), SAME[2]]
        row = self.compare(ours, theirs)
        self.assertEqual((row['same'], row['frames_vamiga_did_not_finish']), (True, 1))

    def test_a_difference_is_told(self):
        for at, kind in ((1, 'cpu_registers'), (2, 'ram'), (3, 'picture')):
            changed = list(SAME[2])
            changed[at] = 'x'
            row = self.compare([*SAME[:2], tuple(changed)], SAME)
            self.assertEqual((row['same'], row['frames_that_differ'][kind]), (False, 1), kind)
            self.assertIn('not the same as vAmiga everywhere (play: of 3 frames', told([{'route': 'play', **row}]))
        shorter = self.compare(SAME[:2], SAME)
        self.assertFalse(shorter['same'] or shorter['same_length'])

    def test_a_run_that_stopped_is_told(self):
        said = told([{'route': 'play', 'stopped': {'vAmiga': 'why'}, 'same': False}, {'route': 'attract', 'same': True, 'frames': 9}])
        self.assertEqual(said, 'not the same as vAmiga everywhere (play: stopped on vAmiga).')


class CoreTests(unittest.TestCase):
    def test_its_conversion_is_the_machine_s_on_our_chips(self):
        with patch.object(amiga_cd32_conversion, 'convert') as machine:
            convert('disc.chd', cd32_roms='roms', frames=3)
            convert('disc.chd', amiga_kickstart='given')
        first, second = machine.call_args_list
        self.assertEqual((first.args, first.kwargs['system'], first.kwargs['amiga_kickstart'], first.kwargs['frames']), (('disc.chd',), 'cd32', 'roms', 3))
        self.assertIsInstance(first.kwargs['engine'], Chips)
        self.assertEqual(second.kwargs['amiga_kickstart'], 'given')
        self.assertIs(machine_cores.converter(amiga_cd32_chips.core('cd32'), CD32.profile), convert)

    def test_the_cdtv_has_the_same_second_core(self):
        with patch.object(amiga_cd32_conversion, 'convert') as machine:
            convert('disc.chd', system='cdtv', cdtv_roms='roms')
        given = machine.call_args.kwargs
        self.assertEqual((given['system'], given['amiga_kickstart'], given['engine'].console.system), ('cdtv', 'roms', 'cdtv'))
        self.assertIn('native/amiga_chips/src/amiga.cpp', given['engine'].sources)
        self.assertIn('## rr-chips\n', given['engine'].notices())
        self.assertIs(machine_cores.converter(amiga_cd32_chips.core('cdtv'), amiga_cd32_build.CONSOLES['cdtv'].profile), convert_cdtv)

    def test_a_player_s_disc_goes_to_its_own_machine(self):
        # As the batch calls it: the file and the options of the page, which name no machine. A CDTV disc was refused for want of the CD32's ROMs.
        for system, console in amiga_cd32_build.CONSOLES.items():
            with patch.object(amiga_cd32_conversion, 'convert') as machine:
                machine_cores.converter(amiga_cd32_chips.core(system), console.profile)('disc.cue', **{f'{system}_roms': 'roms'})
            given = machine.call_args.kwargs
            self.assertEqual((given['system'], given['engine'].console.system, given['amiga_kickstart']), (system, system, 'roms'))
            self.assertNotIn(f'{system}_roms', given)

    def test_the_first_core_has_its_machine_s_status(self):
        # vAmiga is what a new disc gets: the day a machine leaves the experimental ones, its first core does with it, and RR-Chips on its own proofs.
        for system, console in amiga_cd32_build.CONSOLES.items():
            self.assertEqual(machine_cores.primary(system).status, console.profile.status, system)

    def test_the_two_cores_share_no_quick_state_nor_record(self):
        class Roms:
            kickstart = extended = b''
        vamiga, chips = amiga_cd32_conversion.VAmiga(CD32), Chips(CD32)
        self.assertIn('native/amiga_chips/src/amiga.cpp', chips.sources)
        self.assertNotIn(amiga_cd32_build.MACHINE, chips.sources)
        states = [amiga_cd32_build.state_config(CD32, 'a' * 64, 'Game', Roms, False, engine.sources) for engine in (vamiga, chips)]
        self.assertNotEqual(*states)
        self.assertEqual(states[0], amiga_cd32_build.state_config(CD32, 'a' * 64, 'Game', Roms, False))
        self.assertNotEqual((vamiga.folder, vamiga.record_suffix), (chips.folder, chips.record_suffix))

    def test_its_notices_name_our_chips_and_not_vamiga_s_licence(self):
        vamiga, chips = amiga_cd32_conversion.VAmiga(CD32).notices(), Chips(CD32).notices()
        self.assertIn('## vamiga\n', vamiga)
        self.assertNotIn('## vamiga\n', chips)
        for page in ('## rr-chips\n', '## copperscreen\n', 'Dirk W. Hoffmann'):
            self.assertIn(page, chips)


if __name__ == '__main__':
    unittest.main()
