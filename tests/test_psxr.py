"""PSXRecomp, the PlayStation's second core (in development): what our side of it does. No ROM, no engine, no build."""
from __future__ import annotations

import base64
import json
import os
import re
import struct
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import machine_cores, psxr_conversion, psxr_engine, psxr_window, stamp_inputs
from retrorecomp.core import ConversionError


def program(words, load=0x80010000, entry=0x80010008) -> bytes:
    text = b''.join(struct.pack('<I', word) for word in words).ljust(0x800, b'\0')
    head = bytearray(0x800)
    head[:8] = b'PS-X EXE'
    struct.pack_into('<I', head, 0x10, entry)
    struct.pack_into('<2I', head, 0x18, load, len(text))
    struct.pack_into('<I', head, 0x30, 0x801FFFF0)
    return bytes(head) + text


class CoreDeclaration(unittest.TestCase):
    def core(self):
        return next(core for core in machine_cores.CORES['psx'] if core.id == 'psxrecomp')

    def test_beetle_stays_the_primary_core_and_the_only_one_offered(self):
        with patch.dict(os.environ, {psxr_engine.CHECKOUT: ''}):
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle'])
            self.assertEqual(machine_cores.chosen('psx', {}).id, 'beetle')
            self.assertRaises(ValueError, machine_cores.chosen, 'psx', {'psx_core': 'psxrecomp'})
            settings = {'psx_core': 'beetle', 'psx_bios': 'x'}
            machine_cores.resolve('psx', settings)
            self.assertEqual(settings, {'psx_bios': 'x'})        # a game of the primary core keeps the request it had

    def test_a_developer_s_checkout_offers_it(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {psxr_engine.CHECKOUT: folder}):
            self.assertFalse(psxr_engine.offered())
            runtime = Path(folder) / 'runtime'
            runtime.mkdir()
            (runtime / 'runtime.cmake').write_text('', encoding='ascii')
            self.assertTrue(psxr_engine.offered())
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle', 'psxrecomp'])

    def test_it_has_a_converter_of_its_own_and_the_primary_keeps_the_machine_s(self):
        profile = SimpleNamespace(convert='the machine')
        self.assertEqual(machine_cores.converter(machine_cores.primary('psx'), profile), 'the machine')
        self.assertEqual(machine_cores.converter(None, profile), 'the machine')
        self.assertIs(machine_cores.converter(self.core(), profile), psxr_conversion.convert)

    def test_its_files_are_in_its_own_stamps_only(self):
        owner = stamp_inputs.unit_owner('psx', 'psxrecomp')
        self.assertEqual(set(stamp_inputs.INPUTS[(owner,)]), {'retrorecomp.psxr_engine', 'retrorecomp.psxr_conversion', 'retrorecomp.psxr_window',
                                                                  'native/' + psxr_window.MAIN, psxr_engine.GAME_PAGE})
        self.assertFalse(any('psxr' in name for name in stamp_inputs.INPUTS[('psx',)]))

    def test_it_publishes_nothing(self):
        with patch.object(psxr_conversion, 'trial', return_value={'report': 'here'}) as trial, \
                patch('retrorecomp.toolchain.active', return_value='llvm'), \
                patch('retrorecomp.disc_zip.disc_path', return_value=Path('inside.bin')), \
                patch('retrorecomp.psx.playable', return_value=Path('disc.cue')) as playable, \
                patch('retrorecomp.psx.video_mode', return_value='ntsc'):
            with self.assertRaises(psxr_conversion.NothingPublished) as stopped:
                psxr_conversion.convert('disc.zip', title='Game', cover=None)
            playable.assert_called_once_with(Path('inside.bin'))         # opened as the machine's own converter opens it
            self.assertEqual(trial.call_args.args, (Path('disc.cue'),))
            for refused in ({'standard_override': 'pal'}, {'profile': 'x.toml'}):       # asked for and not done: never silently
                with self.assertRaises(ConversionError) as stop:
                    psxr_conversion.convert('disc.zip', **refused)
                self.assertNotIsInstance(stop.exception, psxr_conversion.NothingPublished)
            self.assertEqual(trial.call_count, 1)
        self.assertIn('Nothing was published', str(stopped.exception))
        self.assertIn('here', str(stopped.exception))

    def test_a_playable_game_is_still_barred_by_the_engine_s_provenance(self):
        self.assertEqual(psxr_engine.PROVENANCE_CLEARED, '')
        with patch.object(psxr_conversion, 'NOT_PLAYABLE', ''):
            self.assertEqual(psxr_conversion.bars(), [psxr_engine.publication_bar()])
            self.assertIn('Beetle PSX', psxr_engine.publication_bar())
            with patch.object(psxr_engine, 'PROVENANCE_CLEARED', '0' * 40):              # another revision than the pin says nothing of it
                self.assertTrue(psxr_conversion.bars())
            with patch.object(psxr_engine, 'PROVENANCE_CLEARED', psxr_engine.PSXRECOMP_REV):
                self.assertEqual(psxr_conversion.bars(), [])

    def test_the_packaged_converter_never_offers_it(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {psxr_engine.CHECKOUT: folder}):
            (Path(folder) / 'runtime').mkdir()
            (Path(folder) / 'runtime' / 'runtime.cmake').write_text('', encoding='ascii')
            self.assertTrue(psxr_engine.offered())
            with patch.object(psxr_engine.sys, 'frozen', True, create=True):
                self.assertFalse(psxr_engine.offered())


class InABatch(unittest.TestCase):
    """What the player's folder is after the batch ran this core on a game it already has, made by Beetle PSX."""

    def test_it_runs_once_and_the_present_export_its_report_and_its_saves_stay(self):
        from retrorecomp import batch, knowledge
        from retrorecomp.systems import get_profile
        profile, sha, said = get_profile('psx'), 'ab' * 32, []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            checkout, output, reports = root / 'engine', root / 'games', root / 'games' / 'datas' / 'reports' / sha
            (checkout / 'runtime').mkdir(parents=True)
            (checkout / 'runtime' / 'runtime.cmake').write_text('', encoding='ascii')
            saves = output / 'datas' / 'saves' / 'Game'
            for made in (reports, saves):
                made.mkdir(parents=True)
            rom, target, cover = root / 'game.cue', output / 'Game.exe', root / 'cover.png'
            rom.write_bytes(b'not a disc')
            cover.write_bytes(b'cover')
            target.write_bytes(b'MZ the game Beetle PSX made')
            (reports / 'conversion-report.json').write_text(json.dumps({'core': 'beetle', 'rom': {'sha256': sha}}), encoding='utf-8')
            (saves / 'card1.mcd').write_bytes(b'a save')
            before = {path: path.read_bytes() for path in (target, reports / 'conversion-report.json', saves / 'card1.mcd')}
            item = batch.BatchItem(rom, 'Game', 'psx', sha, 9, cover=cover, video_hint='ntsc')
            with patch.dict(os.environ, {psxr_engine.CHECKOUT: str(checkout)}), \
                    patch.object(psxr_conversion, 'trial', return_value={'report': 'here'}) as trial, \
                    patch('retrorecomp.toolchain.active', return_value='llvm'), \
                    patch('retrorecomp.disc_zip.disc_path', side_effect=lambda path: path), \
                    patch('retrorecomp.psx.playable', side_effect=lambda path: path), \
                    patch.object(knowledge, 'imported_game', return_value=b'paths another player shared'), \
                    patch('retrorecomp.core_budget.paused_seconds', side_effect=iter(range(1000))):      # and a pause held it
                result = batch._convert_admitted(1, 0, item, 1, profile, output, reports, target, [], said.append,
                                                 {'psx_core': 'psxrecomp', 'use_cover': False, 'language': 'en', 'passes': 3, 'force': True})
            self.assertEqual((result['status'], trial.call_count), ('skipped', 1), (result, said))
            self.assertIn('Nothing was published', result['message'])
            self.assertNotIn('_trace', result)
            self.assertEqual({path: path.read_bytes() for path in before}, before)
            self.assertEqual(sorted(path.name for path in output.glob('*.exe')), ['Game.exe'])


class HiddenRun(unittest.TestCase):
    """The hidden game answers to the window's Stop, and few questions are asked of it."""

    class Game:
        """A process that runs until it is killed."""
        code = None

        def poll(self):
            return self.code

        def wait(self, limit=None):
            return self.code

        def kill(self):
            self.code = 1

    def run_it(self, answers, script=''):
        from retrorecomp import core
        game, registered = self.Game(), []

        class Link:
            def __init__(self, process, port, clock):
                pass

            def ask(self, command, **fields):
                return answers(command, game)
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_conversion.subprocess, 'Popen', return_value=game) as started, \
                patch.object(psxr_conversion, 'Link', Link), \
                patch.object(core, 'core_process', side_effect=lambda process, add=True: registered.append(add)):
            try:
                psxr_conversion.run_route(Path('game.exe'), Path(folder), Path('bios'), Path(folder) / 'run', 600, script, 0)
            finally:
                self.environment = started.call_args.kwargs['env']
                self.assertEqual(registered, [True, False])
                self.assertIsNotNone(game.poll(), 'the hidden game is still there')

    def test_stop_ends_it(self):
        from retrorecomp import core
        with patch.object(core, 'stop_requested', return_value=True):
            self.assertRaises(core.StopRequested, self.run_it, lambda command, game: {'frame': 5})
        self.assertEqual(self.environment['PSX_BENCH_EXIT'], '1')            # and it ends by itself if the converter is killed
        self.assertEqual(self.environment['PSX_BENCH_WINDOW'], '1:4800')

    def test_the_game_waits_while_it_is_given_its_route(self):
        """A route that arrives after its first press would play another game than the window's."""
        from retrorecomp import core
        said = []

        def answers(at):
            def answer(command, game):
                said.append(command)
                return {'ok': True, 'frame': at}
            return answer
        with patch.object(core, 'stop_requested', side_effect=lambda: 'continue' in said), self.assertRaisesRegex(ConversionError, 'came too late'):
            self.run_it(answers(20), '20 0001 0\n30 0000 0\n')
        self.assertEqual(said[0], 'pause')
        self.assertNotIn('continue', said)
        said.clear()
        with patch.object(core, 'stop_requested', side_effect=lambda: 'continue' in said):
            self.assertRaises(core.StopRequested, self.run_it, answers(3), '20 0001 0\n30 0000 0\n')
        self.assertLess(said.index('input_route_start'), said.index('continue'))
        self.assertEqual((self.environment['PSX_X_DEBUG_PAUSE'], Path(self.environment['RR_PSXR_TRACE']).name), ('1', 'trace.txt'))

    def test_it_is_left_alone_until_the_frame_wanted(self):
        self.assertEqual(psxr_conversion.wait_for(1000, 9000, 4.0), psxr_conversion.POLL)
        self.assertAlmostEqual(psxr_conversion.wait_for(1000, 1050, 4.0), 0.18)
        self.assertEqual(psxr_conversion.wait_for(1000, 1001, 4.0), 0.02)
        self.assertEqual(psxr_conversion.wait_for(0, 60, 0.0), 0.05)


class OurWindow(unittest.TestCase):
    """The game a player would open: our main over the host kit, the engine's own program under it."""
    MAIN = (psxr_window.ASSETS / 'native' / psxr_window.MAIN).read_text(encoding='utf-8')

    # Written out: a name that leaves psxr_window.HOOKS must be missed here.
    HOOKS = {'gpu_set_vblank_callback': 'rr_psxr_vblank', 'spu_output_pop': 'rr_psxr_sound', 'memcard_init_slots': 'rr_psxr_cards',
             'debug_server_set_shutdown_callback': 'rr_psxr_stop', 'freeze_heartbeat_start': 'rr_psxr_watch', 'GetModuleFileNameW': 'rr_psxr_module'}

    def function(self, name: str) -> str:
        """The body of one function of our main."""
        head = re.search(rf'(?m)^\w[^\n;]*\b{name}\([^\n;]*\) \{{', self.MAIN)
        body = self.MAIN[head.end():]
        line = body.split('\n', 1)[0]
        return line if line.endswith('}') else body.split('\n}', 1)[0]

    def test_each_name_given_to_our_file_is_there_and_calls_the_real_one(self):
        self.assertEqual(psxr_window.HOOKS, self.HOOKS)
        lines = '\n'.join(psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=False))
        for theirs, ours in self.HOOKS.items():
            self.assertRegex(lines, rf'COMPILE_DEFINITIONS .*\b{theirs}={ours}\b')
            self.assertIn(f'{theirs}(', self.function(ours))
        self.assertEqual(lines.count('set_property(SOURCE'), 1)
        self.assertIn('/runtime/src/main.cpp"', lines)

    def test_the_game_a_player_opens_has_no_diagnostics_and_the_checked_one_no_window(self):
        def build(checked):
            return '\n'.join((psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'X', Path('C:/sdl'), Path('C:/b'), {}, checked=checked),
                              *psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=checked)))
        for word in ('TCP_DEBUG_RELEASE', 'DIAG_RINGS_RELEASE', 'RR_PSXR_CHECKED=1 '):
            self.assertIn(word, build(True))
            self.assertNotIn(word, build(False))
        self.assertIn('RR_PSXR_CHECKED=0 ', build(False))
        checked, played = self.function('main').split('windowed = true;')
        self.assertRegex(checked, r'if \(RR_PSXR_CHECKED\) \{\s+if \(hidden\) return SDL_main\(argc, argv\);[^}]*return 2;\s+\}')
        self.assertIn('"--headless"', played)

    def test_nothing_of_the_other_core_is_in_the_window(self):
        from retrorecomp import psx_build
        own = {*psx_build.MACHINE_FILES, 'psx_host.c', 'console16_state.c'}
        lines = '\n'.join(psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=False))
        for name in own:
            self.assertNotIn(name, psxr_window.FILES)
            self.assertNotIn(f'/{name}"', lines)
        self.assertNotIn('rrhk_psx', lines)

    def test_the_engine_s_files_stay_under_the_game_s_datas(self):
        """The engine writes beside the program and looks up to three folders above it for a catalogue that starts another program."""
        folders = re.search(r'parts\[\] = \{(.*?)\};', self.function('own_folder'))[1].split(', ')
        self.assertEqual(folders, ['L"\\\\datas"', 'L"\\\\psxrecomp"', 'disc', 'L"\\\\engine"'])
        self.assertIn('L"%ls\\\\game.exe", home', self.function('rr_psxr_module'))
        self.assertIn('PSX_OVERLAY_CAPTURES=%ls', self.function('own_folder'))

    def test_a_card_the_engine_could_not_open_is_said(self):
        cards = self.function('rr_psxr_cards')
        self.assertIn('strlen(path) < CARD_PATH', cards)
        self.assertRegex(cards.rsplit('memcard_init_slots(', 1)[1], r'if \(!memcard_is_present\(0\)\) \{[^\n]*\n\s+card_notice = 2;')

    def test_the_card_s_name_is_the_one_an_export_has(self):
        """The title's file name and the disc, as the other core writes them, in this core's folder."""
        from retrorecomp import psx_cards
        self.assertRegex(self.MAIN, r'saves", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, "\.mcr"\)')
        with tempfile.TemporaryDirectory() as folder:
            staged = psxr_window.stage(Path(folder), title='A: "game" (USA)', identity='ab' * 32, config=Path('C:/g.toml'), bios=Path('C:/b.bin'))
            names = dict(re.findall(r'#define RR_PSXR_(\w+) (".*")', (staged / 'psxr_game.h').read_text(encoding='utf-8')))
        name = json.loads(names['STATE_NAME']) + '-' + json.loads(names['DISC_SHA'])[:12] + '.mcr'
        self.assertEqual(name, psx_cards.card_file(Path(), 'A: "game" (USA)', 'ab' * 32).name)

    def test_the_card_is_never_the_other_core_s(self):
        """Same disc, same folder: each core has its card in a folder of its own, so none opens or sets aside the other's."""
        other = (psxr_window.ASSETS / 'native/psx_machine/psx_main.c').read_text(encoding='utf-8')
        folders = [re.findall(r'rr_game_data_file\([^;]*?"([^"]+)", *\w+, *\w+, "\.mcr"\)', text) for text in (self.MAIN, other)]
        self.assertEqual(folders, [['psxrecomp\\\\saves'], ['saves']])
        self.assertNotIn('"saves"', self.MAIN)

    def test_the_known_differences_of_its_console_are_in_the_report_and_on_the_page(self):
        page = (psxr_window.ASSETS / 'docs/PLAYSTATION.md').read_text(encoding='utf-8').split('Known differences of its console')[1].split('\n## ')[0]
        self.assertIn("'known_hardware_differences': list(HARDWARE_DIFFERENCES)", Path(psxr_conversion.__file__).read_text(encoding='utf-8'))
        self.assertEqual(page.count('\n- **'), len(psxr_conversion.HARDWARE_DIFFERENCES))
        for figure in ('564,480', '60.00', '59.94', '59.83', '49.75', '3 seconds', '1.3 times'):
            self.assertIn(figure, page)
            self.assertIn(figure, ' '.join(psxr_conversion.HARDWARE_DIFFERENCES))
        self.assertIn('machine.frame_seconds = (double)g_psx_vblank_cycles / CLOCK', self.MAIN)        # the kit's clock follows the engine's frame

    def test_a_player_s_controls_are_the_other_core_s(self):
        def table(text):
            return re.findall(r'\{"(\w+)", L"(\w+)", \w+, RRHK_\w+, (\w+), \{(\w+), (\w+)\}, PADS\((\w+)\)\}', text)
        ours = table(self.MAIN)
        self.assertEqual(len(ours), 17)
        other = (psxr_window.ASSETS / 'native/hostkit/adapters/rrhk_psx.c').read_text(encoding='utf-8')
        self.assertEqual(ours, table(other)[:len(ours)])
        section = [re.findall(r'\.ini_section = (L"\w+")', text) for text in (self.MAIN, other)]     # where a player's controls are kept
        self.assertEqual(section[0], ['L"PlayStation"'])
        self.assertEqual(*section)

    def play(self, **row):
        status = row.pop('status', 0)

        def game(args, *, cwd, env, **rest):
            self.seen = env, (cwd / 'input.txt').read_text(encoding='ascii')
            self.ran = Path(args[0]), cwd, rest['creationflags']
            Path(args[2]).write_text(json.dumps({'frames': 100, 'card_notice': 0, 'height': 224, 'shown_width': 299, **row}), encoding='utf-8')
            return SimpleNamespace(returncode=status)
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run_process', side_effect=game), \
                patch.dict(os.environ, {'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'loud'}):
            exe = Path(folder) / 'RetroPsxr.exe'
            exe.write_bytes(b'')
            result = psxr_conversion.run_window(exe, Path(folder) / 'run', 100, '20 0001 0\n30 0000 0\n', 10)
            self.assertFalse((Path(folder) / 'run' / exe.name).exists())
            return result

    def test_its_check_is_hidden_silent_and_plays_the_route(self):
        self.assertEqual(self.play()['frames'], 100)
        env, script = self.seen
        self.assertEqual({name: env.get(name) for name in ('SDL_AUDIODRIVER', 'SDL_VIDEODRIVER', 'RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_HOST_TEST_UNPACED',
                                                           'RETRORECOMP_NO_RESUME')},
                         {'SDL_AUDIODRIVER': 'dummy', 'SDL_VIDEODRIVER': None, 'RETRORECOMP_HOST_TEST_FRAMES': '99', 'RETRORECOMP_HOST_TEST_UNPACED': '1',
                          'RETRORECOMP_NO_RESUME': '1'})        # the kit stops at the blank after its last frame
        executable, folder, flags = self.ran
        self.assertEqual(executable.parent, folder)             # a copy, with its data beside it: never the one that was built
        self.assertEqual(flags, psxr_conversion.HIDDEN)
        if os.name == 'nt':
            self.assertTrue(flags & subprocess.CREATE_NO_WINDOW)
        self.assertEqual(script.splitlines()[1:], ['10 1 0x4000', '20 1 0x0000'])

    def test_a_window_that_closes_early_or_saves_nothing_stops_the_conversion(self):
        for wrong in ({'frames': 40}, {'card_notice': 2}, {'status': 1}, {'shown_width': 320}):
            with self.assertRaises(ConversionError):
                self.play(**wrong)

    def test_the_played_game_must_do_what_the_checked_one_did(self):
        one = {blank: (str(blank * 9), '0', f'ram{blank}', 'sound', 'picture') for blank in (60, 120, 180, 240)}
        idle = {**one, 180: ('1620', '0', 'other', 'sound', 'picture')}
        played = {blank: row for blank, row in one.items() if blank < 240}
        self.assertEqual(psxr_conversion.same_console(one, played, idle, 200),
                         {'compared': list(psxr_conversion.TRACE), 'at_frames': [60, 180, 3], 'the_presses_act_by_frame': 180})
        self.assertIsNone(psxr_conversion.same_console(one, played, one, 200)['the_presses_act_by_frame'])
        for part, name in enumerate(psxr_conversion.TRACE):
            wrong = list(one[120])
            wrong[part] = 'x'
            with self.assertRaisesRegex(ConversionError, rf'by frame 120 \({name}\)'):
                psxr_conversion.same_console(one, {**played, 120: tuple(wrong)}, idle, 200)
        for short in ({}, {60: one[60], 120: one[120]}):            # a run that wrote nothing, or stopped before the end
            with self.assertRaisesRegex(ConversionError, 'cannot be compared'):
                psxr_conversion.same_console(one, short, idle, 200)
        with self.assertRaisesRegex(ConversionError, 'cannot be compared'):
            psxr_conversion.same_console({60: one[60]}, played, idle, 200)
        self.assertEqual(self.MAIN.count('trace_frame();'), 2)      # both builds write it
        window = self.function('end_frame').split('if (!opened)')[1]
        self.assertLess(window.index('++frame;'), window.index('rrhk_frame_done()'))      # else a press comes a frame later than in the check
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'trace.txt'
            self.assertEqual(psxr_conversion.read_trace(file), {})
            file.write_text('60 540 0 a b c\n120 10', encoding='ascii')
            self.assertEqual(psxr_conversion.read_trace(file), {60: ('540', '0', 'a', 'b', 'c')})


class Licences(unittest.TestCase):
    def ninja(self, *objects) -> Path:
        path = Path(self.folder.name) / 'build.ninja'
        lines = [f'build {name}: CXX {name.removesuffix(".obj").removesuffix(".o")} | made.h || {"beetle_later"}' for name in objects]
        lines.append('build beetle_oracle.exe: LINK mednafen_psx.c.obj')                    # another target of the engine's build
        path.write_text('\n'.join([*lines, 'build game.exe other.map: LINK $\n ' + ' '.join(objects)]) + '\n', encoding='utf-8')
        return path

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_comparison_emulator_never_reaches_a_game(self):
        for name in ('beetle_libretro.cpp.obj', 'src/beetle_main.cpp.o', 'x/mednafen_psx.c.obj', 'duckstation_oracle.cpp.obj',
                     'mednafen/psx/spu.cpp.obj', 'beetle-psx/libretro.cpp.obj', 'beetle_main.cxx.obj', 'mednafen_cpu.S.obj', 'lib/libbeetle_psx.a',
                     'C$:/other/Beetle$ PSX/gpu.c.obj'):
            with self.subTest(name):
                self.assertRaises(ConversionError, psxr_engine.check_link_inputs, self.ninja('gpu.c.obj', name), 'game.exe')

    def test_the_folder_retro_recomp_is_in_is_not_an_emulator_s(self):
        with patch.object(psxr_engine, 'ROOT', Path('C:/duckstation/work')):
            psxr_engine.check_link_inputs(self.ninja('C$:/Duckstation/work/gpu.c.obj', 'x/C_/duckstation/work/spu.c.obj'), 'game.exe')

    def test_a_build_that_does_not_say_what_the_game_is_made_from_is_refused(self):
        self.assertRaises(ConversionError, psxr_engine.check_link_inputs, self.ninja('gpu.c.obj'), 'another.exe')

    def test_the_engine_s_own_reader_of_a_texture_pack_format_is_its_own_code(self):
        psxr_engine.check_link_inputs(self.ninja('gpu.c.obj', 'src/duckstation_texture_pack.cpp.obj', 'spu.c.obj'), 'game.exe')


class Notices(unittest.TestCase):
    """What a game of this core tells a player about its licences, in the executable itself."""

    def engine(self, folder) -> Path:
        for title, name in psxr_engine.LICENCES:
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'terms of {title}\n', encoding='utf-8')
        return Path(folder)

    def test_it_opens_with_the_noncommercial_terms_and_the_permission(self):
        with tempfile.TemporaryDirectory() as folder:
            text = psxr_engine.notices(self.engine(folder))
        opening = text.partition('## ')[0]
        for word in ('PolyForm Noncommercial License 1.0.0', 'additional permissions', 'Matthew', 'Nobody may sell', 'corrections of its own'):
            self.assertIn(word, ' '.join(opening.split()))
        self.assertLess(text.index('terms of PSXRecomp: PolyForm'), text.index('terms of PSXRecomp: additional permissions'))
        for title, _ in psxr_engine.LICENCES:
            self.assertIn(f'terms of {title}', text)
        for name in ('Retro-Recomp', 'zlib', 'SDL2', 'llvm-mingw'):
            self.assertIn(f'\n## {name}\n', text)

    def test_it_never_carries_the_other_core_s_notice(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertNotIn('Beetle', psxr_engine.notices(self.engine(folder)))

    def test_a_missing_licence_text_stops_the_build(self):
        with tempfile.TemporaryDirectory() as folder:
            (self.engine(folder) / 'PERMISSIONS.md').unlink()
            self.assertRaisesRegex(ConversionError, 'PERMISSIONS', psxr_engine.notices, Path(folder))


class Corrections(unittest.TestCase):
    """Our corrections to the engine (`FIXES`)."""

    def test_each_finds_its_place_once_or_the_build_stops(self):
        for name in {file for file, _, _ in psxr_engine.FIXES}:
            pairs = [(original, ours) for file, original, ours in psxr_engine.FIXES if file == name]
            text = psxr_engine.corrected(name, '\n'.join(original for original, _ in pairs))
            for _, ours in pairs:
                self.assertIn(ours, text)
            self.assertRaisesRegex(ConversionError, 'no longer finds its place', psxr_engine.corrected, name, 'another revision')
        self.assertEqual(psxr_engine.corrected('another.c', 'as it is'), 'as it is')

    def test_the_checkout_is_never_written(self):
        with tempfile.TemporaryDirectory() as folder:
            engine, held = Path(folder) / 'engine', Path(folder) / 'cache'
            for name, original, _ in psxr_engine.FIXES:
                path = engine / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('a', encoding='utf-8', newline='\r\n') as file:            # as git writes it on Windows
                    file.write(original + '\n')
            (engine / '.git').mkdir()
            before = {path: path.read_bytes() for path in engine.rglob('*') if path.is_file()}
            with patch.object(psxr_engine, 'cache', lambda: held):
                copy = psxr_engine.source(engine, lambda *_: None)
            self.assertEqual(before, {path: path.read_bytes() for path in engine.rglob('*') if path.is_file()})
            self.assertIn('lands the link', (copy / 'runtime/src/dirty_ram_interp.c').read_text(encoding='utf-8'))
            self.assertFalse((copy / '.git').exists())


class Bioses(unittest.TestCase):
    def test_the_preferred_bios_of_each_region_has_a_profile(self):
        from retrorecomp import psx_bios
        self.assertEqual(len(psxr_engine.BIOS_PROFILES), len(psx_bios.PREFERRED))

    def test_no_bios_is_the_free_one_and_an_unknown_one_is_refused_by_name(self):
        self.assertEqual(psxr_engine.bios_profile(None), 'OpenBIOS')
        known = SimpleNamespace(free=False, sha256=next(iter(psxr_engine.BIOS_PROFILES)), model='', version='')
        self.assertEqual(psxr_engine.bios_profile(known), 'SCPH5500')
        with self.assertRaises(ConversionError) as refused:
            psxr_engine.bios_profile(SimpleNamespace(free=False, sha256='0' * 64, model='SCPH-7001', version='4.1'))
        self.assertIn('SCPH-7001', str(refused.exception))


class Routes(unittest.TestCase):
    def test_the_console_s_word_is_active_low(self):
        self.assertEqual(psxr_conversion.console_word(0), 0xFFFF)
        self.assertEqual(psxr_conversion.console_word(1 << 3), 0xFFF7)       # Start
        self.assertEqual(psxr_conversion.console_word(1 << 0), 0xBFFF)       # Cross
        self.assertEqual(psxr_conversion.console_word(1 << 7), 0xFFDF)       # right
        self.assertEqual(psxr_conversion.console_word(0xFFFF), 0)            # sixteen buttons, sixteen different bits

    def test_a_route_is_moved_by_the_introduction_this_core_skips(self):
        first, rows = psxr_conversion.route_segments('0 0000 0000\n1500 0008 0000\n1508 0000 0000\n1620 0001 0000\n', 1000, 840)
        self.assertEqual(first, 1)
        self.assertEqual(rows, [(659, 0xFFFF), (8, 0xFFF7), (112, 0xFFFF), (220, 0xBFFF)])
        self.assertEqual(first + sum(held for held, _ in rows), 1000)

    def test_a_route_without_input_gives_nothing_to_hold(self):
        self.assertEqual(psxr_conversion.route_segments('0 0000 0000\n', 1000, 840), (0, []))


class Introduction(unittest.TestCase):
    """The start through the player's BIOS: it reaches the game, or the conversion says so."""

    def read(self, line):
        row = {'bios_run': 'SCPH-5501', 'frames': 1200, 'pictures': [], 'native_entries': 5, 'interpreted_opcodes': 7}
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'run.log').write_text(f'first line\npsxrecomp: bios phase: {line} disp_interp=9 shell=9\n', encoding='utf-8')
            return psxr_conversion.introduction(Path(folder), row)

    def test_it_says_when_the_game_was_entered_and_counts_the_shell(self):
        started = self.read('end=game_entry frame=789')
        self.assertEqual((started['game_entered_at_frame'], started['interpreted_opcodes']), (789, 7))

    def test_a_start_that_stops_in_the_bios_is_refused(self):
        self.assertRaisesRegex(ConversionError, 'introduction of the BIOS SCPH-5501', self.read, 'end=exit_no_game_entry frame=386')


class Captures(unittest.TestCase):
    """The code seen in RAM: every variant kept, the same code seen twice joined, and the entries of the run's report given back."""

    def record(self, words, ran, load=0x80114000):
        named = [f'0x{load + index * 4:08X}' for index in ran]
        return {'load_addr': f'0x{load:08X}', 'size': len(words) * 4, 'bytes_b64': base64.b64encode(struct.pack(f'<{len(words)}I', *words)).decode('ascii'),
                'executed_pcs': named, 'dispatch_entry_pcs': named[:1], 'dispatch_entry_segments': {'kseg0': named[:1]}, 'seeds': named[:1]}

    def merged(self, *records, entries=()):
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder) / 'seen.json'
            history = Path(folder) / 'seen.json.d'
            history.mkdir()
            store.write_text('[]', encoding='ascii')            # the last run saw nothing: what the others saw still counts
            for index, record in enumerate(records):
                (history / f'{index}.json').write_text(json.dumps([record]), encoding='ascii')
            return psxr_conversion.merged_captures(store, entries)

    def test_the_same_code_beside_other_data_is_one_variant(self):
        rows = self.merged(self.record([1, 2, 3, 70, 0], [0, 1]), self.record([1, 2, 3, 80, 0], [1, 2]))
        self.assertEqual([row['executed_pcs'] for row in rows], [['0x80114000', '0x80114004', '0x80114008']])
        self.assertEqual(rows[0]['dispatch_entry_segments'], {'kseg0': ['0x80114000', '0x80114004']})

    def test_other_code_at_the_same_place_stays_apart(self):
        self.assertEqual(len(self.merged(self.record([1, 2, 3, 0], [0, 1]), self.record([1, 9, 3, 0], [0, 1]))), 2)

    def test_an_entry_of_the_report_joins_the_page_it_is_in(self):
        row, = self.merged(self.record([5, 6, 7, 0, 0], [1]), entries=(0x00114000, 0x0011400C, 0x00200000))
        self.assertEqual(row['dispatch_entry_pcs'], ['0x80114000', '0x80114004'])        # not the empty word, not the other page
        self.assertEqual(row['executed_pcs'], ['0x80114000', '0x80114004'])


class Programs(unittest.TestCase):
    def test_the_starting_points_come_from_the_program(self):
        exe = program([0x0C004010, 0, 0x0C004000 | 0x1FF, 0x0C000000, 0x03E00008])
        # the entry, and the JAL targets inside the text (0x80010040 and 0x800107FC); 0x80000000 is outside
        self.assertEqual([hex(seed) for seed in psxr_conversion.jal_seeds(exe)], ['0x80010008', '0x80010040', '0x800107fc'])

    def test_the_build_names_the_player_s_bios_and_says_what_it_linked(self):
        # Without its image the engine's build leaves a profile out with a warning, and the game runs on the free BIOS unseen.
        text = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {'SCPH5501': Path('C:/my/bios.bin')}, checked=True)
        self.assertIn('set(PSXRECOMP_BIOS_SCPH5501_IMAGE "C:/my/bios.bin" CACHE FILEPATH "" FORCE)', text)
        self.assertIn('"OpenBIOS;SCPH5501"', text)
        free = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {}, checked=True)
        self.assertIn('set(PSXRECOMP_BIOS_STEMS "OpenBIOS" ', free)
        self.assertEqual(psxr_conversion.linked_bioses('x\n-- BIOS backends linked: OpenBIOS;SCPH5501\n'), {'OpenBIOS', 'SCPH5501'})
        self.assertEqual(psxr_conversion.linked_bioses('nothing'), set())

    def test_what_the_translator_could_not_translate_is_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'x_full_00.c'
            source.write_text('void func_1(CPUState* cpu)\n{\n    psx_unknown_dispatch(cpu, 0x80010000u, 0x00010000u);\n}\n'
                              'void func_2(CPUState* cpu)\n{\n    cpu->pc = 0;\n}\n', encoding='utf-8')
            said = '✓ Generated 5 functions:\n...\n✓ Generated 7473 functions\n'
            self.assertEqual(psxr_conversion.translated(said, [source]), {'functions': 7473, 'functions_left_as_a_stop': 1})

    def test_the_configuration_is_whole_paths_and_says_nothing_of_one_title(self):
        project = Path('C:/work/p')
        text = psxr_conversion.game_config(project, SimpleNamespace(serial='SLUS-00001'), 'Jeu « à » 2: "x"', 'SLUS_000.01', program([0]),
                                           project / 'disc' / 'disc1.cue', Path('C:/engine/bios/OpenBIOS.toml'))
        read = tomllib.loads(text)
        self.assertEqual(read['game']['entry_pc'], '0x80010008')
        self.assertEqual(read['game']['id'], 'SLUS-00001')
        for value in (read['game']['exe'], read['game']['disc'], read['recompiler']['out_dir'], read['recompiler']['seeds'], read['runtime']['memcard_dir']):
            self.assertTrue(value.startswith('C:/work/p/'), value)       # the translator looks for a git root above a relative path

    def test_a_disc_is_written_as_the_engine_reads_it(self):
        from tests.test_psx_disc import DiscReaders, SECTOR
        case = DiscReaders('test_pbp_single_and_multi_disc')
        case.setUp()
        self.addCleanup(case.tearDown)
        (case.dir / 'game.pbp').write_bytes(case.pbp_image(1))
        sheet = psxr_conversion.write_disc(case.dir / 'game.pbp', case.dir / 'out')
        image = (case.dir / 'out' / 'disc1-1.bin').read_bytes()
        self.assertEqual(image[:len(case.raw + case.audio)], case.raw + case.audio)      # an EBOOT gives back the disc's own sectors
        self.assertEqual(len(image) % SECTOR, 0)
        self.assertIn('TRACK 02 AUDIO', sheet.read_text(encoding='ascii'))
        self.assertEqual(psxr_conversion.boot_program(case.dir / 'game.pbp')[1], case.exe)
        (case.dir / 'two.pbp').write_bytes(case.pbp_image(2))
        self.assertRaises(ConversionError, psxr_conversion.write_disc, case.dir / 'two.pbp', case.dir / 'out2')


if __name__ == '__main__':
    unittest.main()
