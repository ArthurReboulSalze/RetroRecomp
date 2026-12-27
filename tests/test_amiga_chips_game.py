"""A finished game on the second core of the two Amigas, RR-Chips (retrorecomp/amiga_chips_game.py): what the core takes, what it keeps apart from
vAmiga's games, and what its report says. No game, no ROM, no compiler."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import amiga_chips_game as game, amiga_conversion, build_cleanup, compilation_inputs, core_records, machine_cores, stamp_inputs
from retrorecomp.amiga_conversion import A500
from retrorecomp.systems import get_profile

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = 'ab' * 32


class RefusalTests(unittest.TestCase):
    def reason(self, *, system='amiga', floppy=False, kickstart='', pad=False, sixty_hz=False, error=None):
        game._refusal.cache_clear()
        self.addCleanup(game._refusal.cache_clear)
        source = SimpleNamespace(slave_path='Game.Slave', data=lambda: b'archive')
        read = {'side_effect': error} if error else {'return_value': source}
        with TemporaryDirectory() as folder, patch('retrorecomp.amiga.read_input', **read), \
                patch('retrorecomp.amiga_conversion.is_floppy', return_value=floppy), \
                patch('retrorecomp.amiga_whdload.install', return_value=SimpleNamespace(slave_path='Game.Slave')), \
                patch('retrorecomp.amiga_media.members', return_value=[SimpleNamespace(name='Game.Slave')]), \
                patch('retrorecomp.amiga_media.extract', return_value=b'WHDLOADS'), \
                patch('retrorecomp.amiga_kickstart.request_of_slave', return_value=SimpleNamespace(mode=kickstart)), \
                patch('retrorecomp.amiga_conversion.ntsc_install', return_value=sixty_hz), \
                patch('retrorecomp.amiga_conversion.cd32_pad', return_value=pad):
            path = Path(folder) / 'Game.lha'
            path.write_bytes(b'archive')
            return game.refusal(system, path)

    def test_each_reason_is_a_sentence_of_its_own(self):
        self.assertEqual(self.reason(), '')
        said = [self.reason(kickstart='header'), self.reason(pad=True), self.reason(floppy=True)]
        self.assertEqual(said, [game.KICKSTART, game.CD32_PAD, game.FLOPPY])
        self.assertEqual(len(set(said)), 3)
        self.assertIn('Kickstart', said[0])
        self.assertNotIn('CD32', said[0])
        self.assertNotIn('Kickstart', said[1])

    def test_each_machine_refuses_what_it_has_not(self):
        self.assertEqual(self.reason(sixty_hz=True), '')
        aga = {'system': 'a1200'}
        self.assertEqual([self.reason(**aga), self.reason(**aga, kickstart='header'), self.reason(**aga, pad=True)], ['', '', ''])
        self.assertEqual([self.reason(**aga, sixty_hz=True), self.reason(**aga, floppy=True)], [game.SIXTY_HZ, game.FLOPPY])

    def test_a_file_that_cannot_be_read_is_left_to_its_conversion(self):
        self.assertEqual(self.reason(error=ValueError('no slave')), '')
        self.assertEqual(game.refusal('amiga', 'nowhere/Game.lha'), '')

    def test_such_a_game_is_vamiga_s_and_says_so(self):
        settings = {'amiga_core': 'chips', 'frames': 3000}
        with patch.object(game, 'refusal', return_value=game.KICKSTART):
            core, said = machine_cores.for_game('amiga', settings, 'Game.lha')
        self.assertEqual((core.id, settings), ('vamiga', {'frames': 3000}))
        self.assertEqual(said, 'RR-Chips cannot run this game: it needs a Kickstart, which this core does not run yet. '
                               'It is converted with vAmiga (Dirk W. Hoffmann).')

    def test_the_row_names_the_core_the_game_runs_on(self):
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'vamiga'}), '')
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'chips'}), 'RR-Chips')
        self.assertEqual(machine_cores.told_core('amiga', {'core': 'vamiga', 'core_instead': 'why'}), 'vAmiga')
        self.assertEqual(machine_cores.told_core('md', {}), '')


class ApartTests(unittest.TestCase):
    """Nothing one core learned or saved is read by the other."""
    chips = game.Chips('amiga')

    def test_what_it_learns(self):
        self.assertFalse(self.chips.shares)
        self.assertTrue(amiga_conversion.VAMIGA.shares)
        source = SimpleNamespace(game_key=IDENTITY, sha256=IDENTITY)
        theirs, ours = (amiga_conversion.game_entry(source, None, 'amiga', machine) for machine in (amiga_conversion.VAMIGA, self.chips))
        self.assertEqual(ours.relative_to(theirs.parent), Path('core-chips') / IDENTITY)

    def test_the_player_s_record(self):
        names = {core_records.file_name('amiga', IDENTITY, core) for core in machine_cores.cores('amiga')}
        self.assertEqual(names, {f'amiga-{IDENTITY}.rrfb', f'amiga-{IDENTITY}.chips.rrfb'})
        with TemporaryDirectory() as folder:
            config = Path(folder) / 'runtime_feedback_config.h'
            config.write_text(f'#define RR_FEEDBACK_SYSTEM "amiga"\n#define RR_FEEDBACK_IDENTITY "{IDENTITY}"\n', encoding='ascii')
            chips = game.Chips('amiga')
            chips.identity = IDENTITY
            with patch.object(game, 'build_player', return_value=Path('player')):
                for _ in range(2):              # a second pass of the conversion builds again
                    chips.build(Path(folder), None, None, emit=None, generated=None, payload=Path(folder), stamp='')
            self.assertIn(f'"{IDENTITY}.chips"', config.read_text(encoding='ascii'))

    def test_the_work_folder(self):
        base, source = Path('amiga/win-llvm/0123456789ab'), SimpleNamespace(sha256=IDENTITY)
        theirs, ours = (machine.work(base, source, A500) for machine in (amiga_conversion.VAMIGA, self.chips))
        self.assertNotEqual(theirs, ours)
        self.assertNotEqual(ours, game.Chips('a1200').work(base, source, A500))         # one archive may be converted for both machines
        for folder in (theirs, ours):           # both are a game's project for the cleanup; the machine built beside them is not
            self.assertEqual(build_cleanup.classify(folder.parts), ('amiga', folder.name))
        self.assertIsNone(build_cleanup.classify((base / 'core-0123456789ab').parts))

    def test_the_quick_states(self):
        """Another magic, and another file beside the game: a state of one core is refused by the other and never written over by it."""
        ours = (ROOT / 'native/amiga_chips/session/session.cpp').read_text(encoding='utf-8')
        theirs = (ROOT / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        magic = re.search(r'STATE_MAGIC\[16\] = "([^"]+)"', ours)[1]
        self.assertNotIn(magic, theirs)
        self.assertEqual(game.STATES, magic)
        build = (ROOT / 'native/amiga_chips/session/CMakeLists.txt').read_text(encoding='utf-8')
        self.assertIn('RR_AMIGA_STATE_FILE="quick-rr-chips.rrstate"', build)
        self.assertIn('"%s/" RR_AMIGA_STATE_FILE', (ROOT / 'native/amiga_machine/amiga_player.c').read_text(encoding='utf-8'))


class StampTests(unittest.TestCase):
    def test_a_file_of_rr_chips_moves_its_own_games_only(self):
        own = stamp_inputs.INPUTS[('amiga/chips',)]
        self.assertIn('retrorecomp.amiga_chips_game', own)
        self.assertIn('native/amiga_chips/session/session.cpp', own)
        ours = {name for name, _ in compilation_inputs.input_fingerprints('amiga', 'chips')}
        self.assertLessEqual(set(own), ours)
        for system, unit in (('amiga', ''), ('a1200', ''), ('cd32', ''), ('cdtv', '')):
            self.assertFalse(set(own) & {name for name, _ in compilation_inputs.input_fingerprints(system, unit)}, system)
        # and no file of that folder is another machine's
        for owners, names in stamp_inputs.INPUTS.items():
            if owners != ('amiga/chips',):
                self.assertFalse([name for name in names if 'amiga_chips' in name], owners)

    def test_no_shared_file_of_the_conversion_names_the_core(self):
        """The conversion asks its machine (`amiga_conversion.VAmiga`): work on this core needs no edit of a file vAmiga's games are stamped with."""
        for name in ('amiga_conversion.py', 'amiga_codegen.py', 'amiga_translate.py', 'amiga_knowledge.py'):
            text = (ROOT / 'retrorecomp' / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r'import[^\n]*amiga_chips|core == |CORE_CHIPS', name)


class ReportTests(unittest.TestCase):
    SAME = {'route': 'main', 'frames': 1200, 'same_length': True, 'resload_match': True, 'same': True,
            'frames_that_differ': {'picture': 0, 'sound': 900, 'ram': 0, 'cpu_registers': 0}}
    OTHER = {**SAME, 'route': 'explore', 'same': False, 'frames_that_differ': {'picture': 3, 'sound': 900, 'ram': 5, 'cpu_registers': 7}}

    def test_the_comparison_in_words(self):
        self.assertIn('in all 1200 frames', game.told([self.SAME]))
        said = game.told([self.SAME, self.OTHER, {'route': 'long-1', 'stopped': {'RR-Chips': 'why'}, 'same': False}])
        self.assertIn('explore: of 1200 frames the picture differs in 3, the memory in 5, the registers in 7', said)
        self.assertIn('long-1: stopped on RR-Chips', said)
        self.assertNotIn('main', said)

    def test_what_the_report_says_of_the_machine(self):
        before = {'machine': {'model': 'x', 'reference': 'vAmiga Core', 'boot_rom': 'authored'}, 'game_states': {'supported': True, 'schema': 'RRAMIGA-STATE-8'},
                  'final_checks': [{'route': 'main', 'interpreted_opcodes': 4, 'blitter': {}, 'agnus_denise': {}}], 'input_players': 2}
        done = game.completed('amiga', before, [self.SAME, self.OTHER], 6.5)
        self.assertEqual(done['final_checks'], [{'route': 'main', 'interpreted_opcodes': 4}])       # the counted interpreter stays
        self.assertNotIn('vAmiga', done['machine']['reference'])
        self.assertEqual({device['mode'] for device in done['hardware_devices']}, {'emulated'})
        self.assertEqual((done['vamiga_comparison']['same'], done['vamiga_comparison']['seconds']), (False, 6.5))
        self.assertEqual(done['game_states']['schema'], game.STATES)
        from retrorecomp.compiled_games import no_session
        self.assertIn('vAmiga', no_session(done))
        self.assertEqual((done['status'], done['input_players']), ('experimental', 2))

    def test_the_notices_name_what_is_in_the_game(self):
        text = self.notices()
        self.assertIn('Copyright (C) Dirk W. Hoffmann', text)               # Moira, MIT
        self.assertNotIn('Mozilla', text)                                   # no other file of vAmiga
        self.assertIn('## SDL2', text)
        self.assertIn('Lorenzo Castelletta', text)
        self.assertIn('Mozilla', amiga_conversion.VAMIGA.notices('amiga'))

    def notices(self):
        return game.Chips('amiga').notices('amiga')

    def test_a_notice_that_moved_is_an_error(self):
        with patch.object(type(get_profile('amiga')), 'notice_files', ('licenses/copperscreen.md',)), \
                patch('retrorecomp.notices.notice_text', return_value='nothing'), self.assertRaises(ValueError):
            self.notices()


if __name__ == '__main__':
    unittest.main()
