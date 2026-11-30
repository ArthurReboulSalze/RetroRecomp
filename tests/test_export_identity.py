"""The identity trailer of a published executable (retrorecomp/export_identity.py): what the lobby compares survives a lost report.

Arthur, 29 Nov 2026: a datas folder that was not copied must repair itself. The batch appends the report fields the lobby reads
to the published executable; the collection's rebuild copies them back; the lobby then compares the rebuilt report like the
original. No ROM: small authored files stand for executables.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import __version__, export_identity, simulation_identity
from retrorecomp.batch import _embedded_export_identity, convert_batch, identify
from retrorecomp.feedback import ingest
from retrorecomp.freshness import published_was_replayed
from retrorecomp.netplay import gun_modes, lobby_check

SHA = 'ab' * 32


def report(**changes):
    record = {'schema': simulation_identity.SCHEMA, 'identity': 'f' * 64, 'engine': {'files': 3, 'pins': {'x': 'y'}, 'sha256': 'cd' * 32},
              'rom': SHA, 'options': {'standard_override': None}, 'sources': {'files': 2, 'sha256': '11' * 32}, 'reason': None}
    data = {'tool': 'Retro-Recomp', 'version': '1.11.0', 'system': {'id': 'nes', 'name': 'NES'}, 'rom': {'sha256': SHA, 'name': 'x.nes'},
            'executable': 'Game.exe', 'title': 'Zapper Game', 'simulation_identity': record,
            'bios': {'sha256': '9' * 64, 'path': 'C:/secret/bios.bin'}, 'zapper': True, 'input_players': 2,
            'peripheral': {'type': 'zapper', 'device': 'zapper', 'guns': 1, 'note': 'not carried'},
            'cover': {'path': 'C:/covers/x.png'}, 'source_rom': 'C:/ROMS/x.nes', 'final_checks': [{'interpreter_percent': 0}]}
    data.update(changes)
    return data


class TrailerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def exe(self, body=b'MZ' + bytes(5000) + b'[Retro-Recomp]\0' + SHA.encode() + b'\0' + bytes(300)):
        path = self.root / 'Game.exe'
        path.write_bytes(body)
        return path

    def test_the_record_holds_the_lobby_s_fields_and_nothing_else(self):
        record = export_identity.record_of(report())
        carried = record['report']
        self.assertEqual(record['schema'], 1)
        self.assertEqual(set(carried), {'version', 'system', 'rom', 'simulation_identity', 'bios', 'zapper', 'input_players', 'peripheral'})
        self.assertEqual(carried['system'], {'id': 'nes'})
        self.assertEqual(carried['rom'], {'sha256': SHA})
        self.assertEqual(carried['bios'], {'sha256': '9' * 64})                      # never the firmware's path
        self.assertEqual(carried['peripheral'], {'type': 'zapper', 'device': 'zapper', 'guns': 1})
        text = export_identity.trailer(record)
        for private in (b'C:/', b'secret', b'covers', b'ROMS', b'Zapper Game', b'title'):
            self.assertNotIn(private, text)
        self.assertEqual(export_identity.FIRMWARE_KEYS, lobby_check.FIRMWARE_KEYS)    # the one list

    def test_appended_read_split_and_the_program_hash(self):
        path = self.exe()
        program = path.read_bytes()
        appended = export_identity.append(path, report())
        data = path.read_bytes()
        self.assertEqual(len(data), len(program) + appended)
        self.assertTrue(data.startswith(program) and data.endswith(b'\0'))
        self.assertEqual(export_identity.read(path), export_identity.record_of(report())['report'])
        self.assertEqual(export_identity.split(data), (program, export_identity.record_of(report())))
        self.assertEqual(export_identity.program_sha256(path), hashlib.sha256(program).hexdigest())
        # appending again replaces it: never two trailers
        export_identity.append(path, report(version='1.11.1'))
        self.assertEqual(export_identity.split(path.read_bytes())[0], program)
        self.assertEqual(export_identity.read(path)['version'], '1.11.1')
        # the dump's marker is still found, and the trailer alone is no marker and no brand
        self.assertEqual(_embedded_export_identity(path), SHA)
        bare = self.root / 'bare.exe'
        bare.write_bytes(b'MZ' + bytes(100) + export_identity.trailer(export_identity.record_of(report())))
        self.assertIsNone(_embedded_export_identity(bare))
        self.assertNotIn(b'[Retro-Recomp]', export_identity.MAGIC)

    def test_a_file_without_a_valid_trailer_has_none(self):
        path = self.exe()
        self.assertIsNone(export_identity.read(path))
        self.assertEqual(export_identity.program_sha256(path), hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertIsNone(export_identity.read(self.root / 'nothing.exe'))
        good = export_identity.trailer(export_identity.record_of(report()))
        text = good[good.index(b'\0', len(export_identity.MAGIC)) + 1:-1]
        damaged = (good[:-1],                                                              # cut
                   good + b'x',                                                            # something after it
                   good.replace(text, text[:-1] + b' ', 1),                                # a byte of the JSON
                   good.replace(str(len(text)).encode(), str(len(text) + 1).encode(), 1),  # the length
                   export_identity.MAGIC + b'2\0{}\0',                                     # no report
                   export_identity.trailer({'schema': 2, 'report': {}}),                   # another schema
                   export_identity.trailer({'schema': 1, 'report': {'title': 'x'}}))      # a key it never carries
        program = path.read_bytes()
        for tail in damaged:
            path.write_bytes(program + tail)
            self.assertIsNone(export_identity.read(path), tail[-40:])
            self.assertEqual(export_identity.split(program + tail), (program + tail, None))
        with self.assertRaises(ValueError):
            export_identity.trailer({'schema': 1, 'report': {'version': 'x' * (export_identity.MAX_JSON + 1)}})

    def test_a_report_rebuilt_from_the_trailer_is_compared_like_the_original(self):
        original = report()
        rebuilt = {'tool': 'Retro-Recomp', 'rebuilt': {'schema': 1, 'from': 'executable'}, 'title': 'Zapper Game',
                   'executable': 'Game.exe', **export_identity.read(self._published(original))}
        one, two = lobby_check.game_from_report(original, 't'), lobby_check.game_from_report(rebuilt, 't')
        self.assertIsNotNone(two.game, two.reason)
        self.assertEqual(one.game, two.game)
        self.assertEqual(lobby_check.compare(one.game, two.game), 0)
        self.assertEqual(gun_modes.guns_of_report(rebuilt), gun_modes.guns_of_report(original))
        cps = report(system={'id': 'cps1'}, qualification_scope={'controls': 'players 1 to 3, 6 buttons', 'other': 'x'})
        self.assertEqual(lobby_check.players_in_report(export_identity.read(self._published(cps))), 3)

    def _published(self, data):
        path = self.exe()
        export_identity.append(path, data)
        return path

    def test_the_freshness_check_takes_the_replayed_file_with_its_trailer(self):
        replayed, published = '1' * 64, '2' * 64
        trailer = {'schema': 1, 'bytes': 900, 'program_sha256': replayed, 'sha256': published}
        self.assertTrue(published_was_replayed({'packed_candidate_sha256': replayed, 'identity_trailer': trailer}, published))
        self.assertTrue(published_was_replayed({'packed_candidate_sha256': replayed, 'identity_trailer': trailer}, replayed))
        other = dict(trailer, program_sha256='3' * 64)                                    # the trailer of other bytes
        self.assertFalse(published_was_replayed({'packed_candidate_sha256': replayed, 'identity_trailer': other}, published))
        self.assertFalse(published_was_replayed({'packed_candidate_sha256': replayed}, published))
        cover = {'previous_sha256': published, 'new_sha256': '4' * 64}                    # a cover over the published file
        self.assertTrue(published_was_replayed({'packed_candidate_sha256': replayed, 'identity_trailer': trailer,
                                                'cover_applied': cover}, '4' * 64))
        self.assertFalse(published_was_replayed({'packed_candidate_sha256': replayed, 'identity_trailer': other,
                                                 'cover_applied': cover}, '4' * 64))


class BatchTrailerTests(unittest.TestCase):
    """The batch's publication: the trailer is on the published file, the receipt is that file's hash, the export is current."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.output = self.root / 'Games'
        rom = self.root / 'Authored.sms'
        rom.write_bytes(bytes(8192))
        self.item = identify(rom)
        self.packed = []
        for name, value in [('retrorecomp.paths.load_preferences', {}), ('retrorecomp.cover_settings.load_settings', {}),
                            ('retrorecomp.library.library_root', self.root / 'bank')]:
            mocked = patch(name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)
        mocked = patch('retrorecomp.publishing.compact_executable', side_effect=self.pack)
        mocked.start()
        self.addCleanup(mocked.stop)
        mocked = patch('retrorecomp.systems.master_system.MasterSystemProfile.convert', side_effect=self.compiler)
        mocked.start()
        self.addCleanup(mocked.stop)

    def pack(self, path, emit=None):
        # Stands for UPX: the "packed" bytes are what a conversion would have replayed. The trailer must come after this.
        data = Path(path).read_bytes()
        self.assertIsNone(export_identity.split(data)[1], 'packed after the trailer was appended')
        Path(path).write_bytes(b'PACKED' + data)
        self.packed.append(hashlib.sha256(b'PACKED' + data).hexdigest())
        return None

    def compiler(self, path, *, output, title, **options):
        output.mkdir(parents=True, exist_ok=True)
        exe = output / 'build.exe'
        exe.write_bytes(b'authored executable')
        data = {'version': __version__, 'rom': {'name': path.name}, 'executable': exe.name, 'system': {'id': 'sms'},
                'runtime_feedback': ingest(self.item.system, self.item.sha256, output), 'final_checks': [{'interpreter_percent': 0}]}
        (output / 'conversion-report.json').write_text(json.dumps(data))
        return exe

    def run_batch(self):
        return convert_batch([self.item], self.output, emit=lambda _: None)['games'][0]

    def test_the_published_file_carries_the_trailer_and_its_receipt_is_the_final_hash(self):
        result = self.run_batch()
        self.assertEqual(result['status'], 'success', result.get('message'))
        target, data = Path(result['executable']), json.loads(Path(result['report']).read_text())
        carried = export_identity.read(target)
        self.assertEqual(carried['rom'], {'sha256': self.item.sha256})
        self.assertEqual(carried['version'], __version__)
        self.assertEqual(carried['system'], {'id': 'sms'})
        self.assertIn('simulation_identity', carried)
        final = hashlib.sha256(target.read_bytes()).hexdigest()
        self.assertEqual(data['export_receipt']['sha256'], final)
        self.assertEqual(data['packing']['published']['sha256'], final)
        self.assertEqual(data['identity_trailer']['sha256'], final)
        self.assertEqual(data['identity_trailer']['program_sha256'], self.packed[-1])
        self.assertEqual(export_identity.program_sha256(target), self.packed[-1])
        self.assertEqual(data['identity_trailer']['bytes'], len(target.read_bytes()) - len(export_identity.split(target.read_bytes())[0]))
        # the next batch: current, and current also when the conversion said it replayed the packed bytes
        self.assertEqual(self.run_batch()['status'], 'current')
        data['packed_candidate_sha256'] = self.packed[-1]
        Path(result['report']).write_text(json.dumps(data))
        self.assertEqual(self.run_batch()['status'], 'current')
        data['packed_candidate_sha256'] = '0' * 64                                          # bytes nobody published
        Path(result['report']).write_text(json.dumps(data))
        self.assertEqual(self.run_batch()['status'], 'success')

    def test_a_machine_that_reads_the_end_of_its_file_gets_no_trailer(self):
        with patch('retrorecomp.systems.master_system.MasterSystemProfile.identity_trailer', False):
            result = self.run_batch()
        self.assertEqual(result['status'], 'success', result.get('message'))
        self.assertIsNone(export_identity.read(result['executable']))
        self.assertNotIn('identity_trailer', json.loads(Path(result['report']).read_text()))
        from retrorecomp.systems import find_profile
        self.assertFalse(find_profile('scummvm').identity_trailer)
        self.assertTrue(all(find_profile(machine).identity_trailer for machine in ('nes', 'sms', 'gb', 'md', 'cps1', 'x68')))


if __name__ == '__main__':
    unittest.main()


class AppendedPacksTakeNoTrailer(unittest.TestCase):
    """A machine whose executable ends with a pack found from its last bytes must not get the identity trailer after it:
    1.11.0 appended one to PlayStation exports, which then refused to start (« holds no PlayStation pack »)."""

    def test_disc_and_adventure_exports_end_with_their_pack(self):
        from retrorecomp.systems import ALL_PROFILES
        by_id = {profile.id: profile for profile in ALL_PROFILES}
        for machine in ('psx', 'pcecd', 'scummvm'):
            self.assertFalse(by_id[machine].identity_trailer, machine)
