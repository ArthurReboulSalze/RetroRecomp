"""Gameplay records kept apart by core (retrorecomp/core_records.py): a game of one core writes its own file, a core reads its
own records and seeds only, and an untagged record (1.15.1 and before) or a shared path is the primary core's."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import core_records, feedback, machine_cores

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / '.deps/smsggrecomp'
IDENTITY = 'a' * 64
ROM_DATA = bytes(range(256)) * 128
BANKS = 0x020100


def record(address):
    return feedback.Observation(1, address, BANKS, ROM_DATA[address:address + 4])


def compiler():
    from retrorecomp import toolchain
    if os.environ.get('CC') and shutil.which(os.environ['CC']):
        return shutil.which(os.environ['CC'])
    try:
        candidate = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / ('clang.exe' if os.name == 'nt' else 'clang')
        if candidate.is_file():
            return str(candidate)
    except Exception:
        pass
    return next(filter(None, map(shutil.which, ('clang', 'gcc', 'cc'))), None)


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for setting in (patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'library'),
                                                'RETRO_RECOMP_BUNDLED_KNOWLEDGE': '0'}),
                        patch('retrorecomp.paths.games_directory', return_value=self.root / 'default games'),
                        patch('retrorecomp.paths.preferred_games_root', return_value=(self.root / 'configured', False)),
                        patch('retrorecomp.paths.load_preferences', return_value={})):
            setting.start()
            self.addCleanup(setting.stop)
        self.banked, self.functions = machine_cores.cores('sms')
        self.games = self.root / 'games'
        self.rom = SimpleNamespace(system_id='sms', data=ROM_DATA, sha256=IDENTITY, path=Path('Game.sms'))

    def played(self, core, *rows, folder=None):
        """The record a game of `core` left beside itself."""
        path = (folder or self.games) / 'datas/fallbacks' / core_records.file_name('sms', IDENTITY, core)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(feedback.encode(list(rows), 'sms', IDENTITY))
        return path

    def seeds(self, core):
        return sorted(entry[0] for entry in core_records.memory(self.rom, core).seeds())


class RecordTests(Scratch):
    def test_each_core_reads_its_own_records_only(self):
        plain = self.played(self.banked, record(0x100))             # what 1.15.1 wrote too: untagged
        tagged = self.played(self.functions, record(0x200))
        self.assertEqual((plain.name, tagged.name), (f'sms-{IDENTITY}.rrfb', f'sms-{IDENTITY}.functions.rrfb'))
        for core, address in ((self.banked, 0x100), (self.functions, 0x200)):
            report = core_records.ingest('sms', IDENTITY, core, self.games)
            self.assertEqual(report['unique_candidates'], 1, core.id)
            self.assertEqual([row.address for row in core_records.records('sms', IDENTITY, core)], [address])
            self.assertEqual(self.seeds(core), [address])
            self.assertEqual(core_records.memory(self.rom, core).code_patterns(), {ROM_DATA[address:address + 4]})
        plain.unlink()
        tagged.unlink()                                            # each core's own copy stays in its library
        self.assertEqual((self.seeds(self.banked), self.seeds(self.functions)), ([0x100], [0x200]))

    def test_paths_shared_by_others_are_the_primary_core_s(self):
        shared = [(1, 0x300, BANKS, 4, 0x300)]
        with patch('retrorecomp.knowledge.imported_observations', return_value=shared):
            self.assertEqual(self.seeds(self.banked), [0x300])
            self.assertEqual(self.seeds(self.functions), [])
            self.assertEqual(core_records.memory(self.rom, self.functions).code_patterns(), set())

    def test_a_moved_game_is_found_in_the_record_folder_of_the_machine(self):
        moved = self.root / 'moved/a game'
        self.played(self.banked, record(0x100), folder=moved)
        self.played(self.functions, record(0x200), folder=moved)
        with patch('retrorecomp.paths.load_preferences', return_value={'feedback_paths': {'sms': str(self.root / 'moved')}}), \
                patch('retrorecomp.feedback._isolated', return_value=False):
            core_records.ingest('sms', IDENTITY, self.functions, None)
        self.assertEqual([row.address for row in core_records.records('sms', IDENTITY, self.functions)], [0x200])

    def test_the_games_list_and_the_freshness_check_take_the_export_s_core(self):
        from retrorecomp import compiled_games, freshness
        from retrorecomp.platforms import target_id
        tagged = self.played(self.functions, record(0x200))
        exe = self.games / 'Game.exe'
        exe.write_bytes(b'MZ')
        rows = {}
        for core in (self.banked, self.functions):
            report = self.games / 'conversion-report.json'
            before = core_records.ingest('sms', IDENTITY, core, self.root / 'elsewhere')
            content = {'core': core.id, 'rom': {'sha256': IDENTITY}, 'executable': exe.name, 'runtime_feedback': before}
            report.write_text(json.dumps(content), encoding='utf-8')
            game = compiled_games.refresh(compiled_games.Game(str(exe), 'sms', IDENTITY, 'Game', version='1.15.2',
                                                              target=target_id(), report=str(report)))
            item = SimpleNamespace(system='sms')
            rows[core.id] = (game.hints, game.status,
                             freshness._no_new_hints(item, content, report, lambda message: None))
        self.assertEqual(rows['banked'][0], 0)                      # the Functions record says nothing to RR-Banked
        self.assertEqual(rows['banked'][1:], ('no_hints', True))
        self.assertEqual(rows['functions'], (1, 'new_hints', False))
        self.assertTrue(compiled_games.watch_signature(game).count(','))
        tagged.unlink()

    def test_an_export_of_a_removed_core_reads_and_writes_no_core_s_records(self):
        from retrorecomp import compiled_games, freshness
        from retrorecomp.platforms import target_id
        self.played(self.banked, record(0x100))                    # untagged, beside the game
        exe = self.games / 'Game.exe'
        exe.write_bytes(b'MZ')
        report = self.games / 'conversion-report.json'
        content = {'core': 'gone', 'rom': {'sha256': IDENTITY}, 'executable': exe.name,
                   'runtime_feedback': {'identity': IDENTITY, 'fingerprint': '0'*64}}
        report.write_text(json.dumps(content), encoding='utf-8')
        game = compiled_games.refresh(compiled_games.Game(str(exe), 'sms', IDENTITY, 'Game', version='1.15.2',
                                                          target=target_id(), report=str(report)))
        self.assertEqual((game.hints, game.status), (0, 'unknown_core'))
        self.assertFalse(freshness._no_new_hints(SimpleNamespace(system='sms'), content, report, lambda message: None))
        self.assertFalse(feedback.private_file('sms', IDENTITY).exists())

    def test_the_recovery_puts_each_core_s_files_in_its_bank(self):
        folder = self.root / 'kept games'
        self.played(self.banked, record(0x100), folder=folder / 'one')
        self.played(self.functions, record(0x200), folder=folder / 'one')
        self.played(self.functions, record(0x200), record(0x300), folder=folder / 'two')
        settings = {'feedback_paths': {'sms': str(folder)}}
        report = core_records.import_saved_feedback('sms', settings)
        self.assertEqual((report['games'], report['files'], report['observations'], report['updated_games']), (2, 3, 3, 2))
        self.assertEqual([row.address for row in core_records.records('sms', IDENTITY, self.banked)], [0x100])
        self.assertEqual(sorted(row.address for row in core_records.records('sms', IDENTITY, self.functions)),
                         [0x200, 0x300])
        self.assertEqual(core_records.import_saved_feedback('sms', settings)['updated_games'], 0)

    def test_the_recording_choice_of_a_1_15_1_game_follows_its_core(self):
        folder = self.root / 'exports'
        ini = folder / 'datas/Retro-Recomp.ini'
        ini.parent.mkdir(parents=True)
        old, own = f'sms.{IDENTITY}', f'sms.{IDENTITY}.functions'

        def carried(previous, content, core=None):
            ini.write_text(f'[FallbackRecording]\n{content}', encoding='ascii')
            core_records.keep_recording_choice(folder, 'sms', IDENTITY, core or self.functions, previous)
            return f'{own}=0' in ini.read_text(encoding='utf-8', errors='replace').replace(' ', '')

        self.assertTrue(carried({'backend': 'functions'}, f'{old}=0\n'))
        self.assertFalse(carried({'backend': 'functions'}, f'{old}=1\n'))
        self.assertFalse(carried({'backend': 'banked'}, f'{old}=0\n'))               # RR-Banked's choice stays its own
        self.assertFalse(carried({'core': 'functions'}, f'{old}=0\n'))               # 1.15.2: already kept per core
        self.assertFalse(carried({'backend': 'functions'}, f'{old}=0\n', self.banked))
        self.assertFalse(carried({}, f'{old}=0\n'))
        carried({'backend': 'functions'}, f'{old}=0\n{own}=1\n')
        self.assertIn(f'{own}=1', ini.read_text(encoding='ascii'))


    def test_the_rows_are_read_as_the_primary_core_reads_them(self):
        """core_records.sega_rows is a copy of feedback.sega_candidates (core_records says why): the same rows, the same seeds."""
        rows = [record(0x100), record(0x4100), record(0x8100), record(0xbf80),            # fixed and banked ROM, a window past it
                feedback.Observation(1, 0xc000, BANKS, b'\1\2\3\4'),                       # writable code
                feedback.Observation(1, 0x200, BANKS, b'\xff\xff\xff\xff'),                # bytes that are not the ROM's
                feedback.Observation(1, 0x10000, BANKS, ROM_DATA[:4]), feedback.Observation(1, 0x300, 0x1000000, ROM_DATA[:4]),
                feedback.Observation(1, 0x400, BANKS, ROM_DATA[:3])]
        bank = feedback.private_file('sms', IDENTITY)
        bank.parent.mkdir(parents=True, exist_ok=True)
        bank.write_bytes(feedback.encode([row for row in rows if len(row.data) == 4 and row.auxiliary <= 0xffffff
                                          and row.address <= 0xffff], 'sms', IDENTITY))
        with patch('retrorecomp.knowledge.imported_observations', return_value=[]):
            self.assertEqual(feedback.sega_candidates(self.rom), core_records.sega_rows(self.rom, rows))
        seeds, patterns = core_records.sega_rows(self.rom, rows)
        self.assertTrue(seeds and b'\1\2\3\4' in patterns)


class RecorderTests(Scratch):
    def test_only_another_core_s_game_is_tagged(self):
        project = self.root / 'project'
        project.mkdir()
        config = project / 'runtime_feedback_config.h'
        feedback.stage(project, 'sms', IDENTITY, cmake=False)
        plain = config.read_bytes()
        for core in (self.banked, None):
            core_records.tag(project, 'sms', IDENTITY, core)
            self.assertEqual(config.read_bytes(), plain)
        core_records.tag(project, 'sms', IDENTITY, self.functions)
        self.assertIn(f'#define RR_FEEDBACK_IDENTITY "{IDENTITY}.functions"', config.read_text(encoding='ascii'))
        for system, declared in machine_cores.CORES.items():
            for core in declared:                                   # the recorder's name[100] and F12 key hold it
                feedback.stage(project, system, IDENTITY, cmake=False)
                core_records.tag(project, system, IDENTITY, core)
                self.assertLess(len(core_records.file_name(system, IDENTITY, core)), 100)
        feedback.stage(project, 'sms', IDENTITY, cmake=False)
        with self.assertRaises(ValueError):                         # 'sms.' + 64 + '.' + 11 is past raw[80]
            core_records.tag(project, 'sms', IDENTITY, machine_cores.Core('elevenchars', 'Long'))
        core_records.tag(project, 'sms', IDENTITY, machine_cores.Core('ten-chars-', 'Fits'))
        self.assertIn('char raw[80];', (ROOT / 'native/runtime_feedback.c').read_text(encoding='utf-8'))

    @unittest.skipUnless(compiler(), 'no C compiler')
    def test_the_shared_recorder_writes_each_core_s_file(self):
        main = self.root / 'main.c'
        main.write_text('#include <stdlib.h>\n#include "runtime_feedback.h"\n'
                        'int main(void){ static const uint8_t b[4]={1,2,3,4};\n'
                        ' rr_feedback_start(1); rr_feedback_note(1,0x100,0x020100,b,4); rr_feedback_finish(); return 0; }\n',
                        encoding='ascii')
        for core in (self.banked, self.functions):
            project = self.root / core.id
            project.mkdir()
            feedback.stage(project, 'sms', IDENTITY, cmake=False)
            core_records.tag(project, 'sms', IDENTITY, core)
            program = project / ('game.exe' if os.name == 'nt' else 'game')
            sources = [main, project / 'runtime_feedback.c'] + ([] if os.name == 'nt' else [project / 'platform_io.c'])
            subprocess.run([compiler(), '-O1', '-I', str(project), *map(str, sources), '-o', str(program)], check=True,
                           capture_output=True)
            subprocess.run([str(program)], check=True, env={**os.environ, 'RETRO_RECOMP_FEEDBACK': '1'}, cwd=project)
            written = sorted(path.name for path in (project / 'datas/fallbacks').glob('*.rrfb'))
            self.assertEqual(written, [core_records.file_name('sms', IDENTITY, core)])
            rows, _ = feedback._load(project / 'datas/fallbacks' / written[0], 'sms', IDENTITY)   # the header names the dump
            self.assertEqual([(row.address, row.data) for row in rows], [(0x100, b'\1\2\3\4')])

    @unittest.skipUnless((ENGINE / 'runner/glue.c').is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_an_exported_game_is_staged_for_its_core(self):
        from retrorecomp.sega8_conversion import prepare_runtime
        from retrorecomp.systems import get_profile
        path = self.root / 'rom.sms'
        path.write_bytes(bytes(8192))
        rom = get_profile('sms').read_rom(path)
        for functions, suffix in ((False, ''), (True, '.functions')):
            game = self.root / f'game{suffix}'
            game.mkdir()
            prepare_runtime(game, rom, 'Authored fixture', ENGINE, functions=functions)
            self.assertIn(f'#define RR_FEEDBACK_IDENTITY "{rom.sha256}{suffix}"',
                          (game / 'runtime_feedback_config.h').read_text(encoding='ascii'))


if __name__ == '__main__':
    unittest.main()
