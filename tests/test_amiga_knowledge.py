"""The Amiga in the shared base: numeric records of RAM code tied to the player's own install and of Kickstart code tied to the player's
own Kickstart (retrorecomp/amiga_knowledge.py on the common part, retrorecomp/m68k_media_knowledge.py), and what a conversion does with them.

Numbers only: no install byte, no Kickstart byte, no RAM word, no code. No install, ROM or Kickstart is involved: the images below are
authored.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import m68k_media_knowledge as media
from retrorecomp import amiga_conversion, amiga_knowledge, knowledge, path_profiles as pp
from tests.pinned_sources import generator_changed

IDENTITY = '5' * 64
MOVE_W = bytes.fromhex('303c1234')            # move.w #$1234,d0 (two words)
NOP = bytes.fromhex('4e71')
MOVE_L = bytes.fromhex('203c11223344')        # move.l #$11223344,d0 (three words)
RTS = bytes.fromhex('4e75')
PROGRAM = MOVE_W + NOP + MOVE_L + RTS         # 14 bytes, four instructions in a row
LOAD = 0x20000                                # where the slave loads it (chip RAM)
BSR = '61001234'                              # bsr.w: a valid instruction that no image holds


def install(extra=b''):
    """An authored install medium: filler that holds none of the instructions below, and PROGRAM at 0x400."""
    data = bytearray(b'\x00\x01' * 0x1000)
    data[0x400:0x400 + len(PROGRAM)] = PROGRAM
    return bytes(data) + extra


def kickstart():
    """An authored 256 KiB Kickstart: NOPs, with MOVE_W and RTS at known places."""
    data = bytearray(NOP * (0x40000 // 2))
    data[0x100:0x104] = MOVE_W
    data[0x104:0x106] = RTS
    return bytes(data)


def variant(pc, words):
    return {'pc': pc, 'words': words if isinstance(words, str) else words.hex()}


def program_variants(base=LOAD):
    out, pc = [], base
    for raw in (MOVE_W, NOP, MOVE_L, RTS):
        out.append(variant(pc, raw))
        pc += len(raw)
    return out


KICK_OBSERVED = [(0xFC0100, MOVE_W.hex()), (0xFC0104, RTS.hex())]


def a_record(with_kickstart=True):
    record, _ = amiga_knowledge.promote(IDENTITY, install(), kickstart() if with_kickstart else None, program_variants(),
                                        KICK_OBSERVED if with_kickstart else [])
    return record


class RecordTests(unittest.TestCase):
    def test_a_run_of_instructions_in_the_install_becomes_one_span_and_kickstart_code_rows_of_its_image(self):
        spans, kick_rows, counts = amiga_knowledge.translate(install(), kickstart(), program_variants(), KICK_OBSERVED)
        self.assertEqual(spans, [(LOAD, 0x400, len(PROGRAM))])
        self.assertEqual(kick_rows, [(0xFC0100, 0x100, 4), (0xFC0104, 0x104, 2)])
        self.assertEqual(counts['ram'], {'observed': 4, 'tied': 4, 'anchored': 4, 'private': 0, 'spans': 1})
        self.assertEqual(counts['kickstart'], {'observed': 2, 'tied': 2, 'private': 0})

    def test_kickstart_code_a_slave_patched_or_outside_the_window_stays_private(self):
        observed = [(0xFC0100, BSR), (0xFC0104, RTS.hex()), (0xF80000, RTS.hex()), (0xFC0105, RTS.hex()), (0xFC0200, 'zz')]
        _, kick_rows, counts = amiga_knowledge.translate(install(), kickstart(), [], observed)
        self.assertEqual(kick_rows, [(0xFC0104, 0x104, 2)])
        self.assertEqual(counts['kickstart'], {'observed': 5, 'tied': 1, 'private': 4})
        # Another size of Kickstart: nothing is tied to it.
        self.assertEqual(amiga_knowledge.translate(install(), kickstart()[:0x20000], [], KICK_OBSERVED)[1], [])

    def test_code_that_is_not_in_the_install_stays_private_and_is_counted(self):
        variants = program_variants() + [variant(0x30000, BSR)]
        spans, _, counts = amiga_knowledge.translate(install(), None, variants, [])
        self.assertEqual(spans, [(LOAD, 0x400, len(PROGRAM))])
        self.assertEqual(counts['ram']['private'], 1)

    def test_a_record_is_a_valid_schema_3_document_of_the_amiga_with_numbers_only(self):
        record = a_record()
        self.assertIs(pp.validate_game(record), record)
        self.assertEqual(record['game'], f'amiga:{IDENTITY}')
        self.assertEqual(record['identity']['layout'], {})          # no format number of its own, as the Game Boy Advance's
        self.assertEqual(set(record['identity']['sources']), {'install', 'kickstart'})
        self.assertEqual(record['identity']['sources']['kickstart'], {'bytes': 0x40000, 'sha256': hashlib.sha256(kickstart()).hexdigest()})
        text = json.dumps(record)
        for raw in (PROGRAM, MOVE_L, kickstart()[0x100:0x106]):
            self.assertNotIn(raw.hex(), text)
        self.assertEqual({name for name, _ in amiga_knowledge.entry_set(record)}, set(amiga_knowledge.PATH_CAPS))
        profile = pp.PROFILES[('m68k', 'amiga')]
        self.assertEqual(amiga_knowledge.PATH_CAPS, {'amiga_span': profile.caps['span'], 'amiga_kick': profile.caps['insn']})
        # A record without Kickstart rows does not name a Kickstart.
        self.assertEqual(set(a_record(with_kickstart=False)['identity']['sources']), {'install'})

    def test_a_record_that_lies_is_refused_with_the_amigas_words(self):
        def refused(change):
            broken = json.loads(json.dumps(a_record()))
            change(broken)
            with self.assertRaises(ValueError) as caught:
                amiga_knowledge.validate_record(broken, IDENTITY)
            return str(caught.exception)
        self.assertEqual(refused(lambda r: r['identity']['layout'].update(format=9)), 'Invalid layout.')
        # A Kickstart of another size: refused by the schema's bounds of the Amiga's sources.
        self.assertEqual(refused(lambda r: r['identity']['sources']['kickstart'].update(bytes=0x80000)), 'Invalid source size.')
        self.assertIn('Amiga', refused(lambda r: r['identity']['sources']['install'].update(bytes=0x2001)))
        with self.assertRaises(ValueError) as caught:
            amiga_knowledge.validate_record(a_record(), '6' * 64)
        self.assertEqual(str(caught.exception), 'Amiga hints do not match their install identity.')

    def test_rows_outside_ram_or_the_kickstart_window_are_refused(self):
        record = a_record()
        far = amiga_knowledge.make_record(IDENTITY, install(), None, [(0xE00000, 0x400, 4)])
        with self.assertRaises(ValueError):
            amiga_knowledge.validate_record(far, IDENTITY)
        boot = amiga_knowledge.make_record(IDENTITY, install(), kickstart(), [], [(0xF80100, 0x100, 4)])
        with self.assertRaises(ValueError):
            amiga_knowledge.validate_record(boot, IDENTITY)
        self.assertIs(amiga_knowledge.validate_record(record, IDENTITY), record)


class RecordRulesTests(unittest.TestCase):
    def test_the_rules_the_site_reads_accept_and_refuse_the_records_validate_record_does(self):
        """RECORD_RULES is what the site's builder reads, so it must say what the converter enforces: an interpreter of the rules and
        `validate_record` agree on records the schema and the profile accept."""
        rules = amiga_knowledge.RECORD_RULES

        def accepted_by_rules(value) -> bool:
            identity = value['identity']
            sources = identity['sources']
            if list(identity['layout']) != rules['layout'] or set(sources) - set(rules['sources']['only']) or set(rules['sources']['required']) - set(sources):
                return False
            if rules['sources']['hashed'] and not all('sha256' in source for source in sources.values()):
                return False
            for cpu, section in value['cpus'].items():
                for kind, blocks in section['paths'].items():
                    rule = rules['paths'][cpu][kind]
                    for block in blocks:
                        if block['src'] != rule['src'] or rule['requires'] not in sources:
                            return False
                        low, end = rule['window']
                        if any(not low <= row[0] or row[0] + row[2] > end for row in pp.decode_table(block['table'], 3, 1 << 20)):
                            return False
            return True

        def judged(value):
            try:
                pp.validate_game(value)
            except ValueError:
                return None                 # the schema and the profile refuse it: not a question for the rules
            try:
                amiga_knowledge.validate_record(value, IDENTITY)
                return True
            except ValueError:
                return False

        good = a_record()
        cases = [good, a_record(with_kickstart=False),
                 amiga_knowledge.make_record(IDENTITY, install(), None, [(0xFC0000, 0x400, 4)]),          # a span in the Kickstart window
                 amiga_knowledge.make_record(IDENTITY, install(), kickstart(), [], [(0x20000, 0x100, 4)]),  # a Kickstart row in RAM
                 amiga_knowledge.make_record(IDENTITY, install(), kickstart(), [(0xDBFFFC, 0x400, 4)], [(0xFFFFFC, 0x3FFFC, 4)])]
        no_hash = json.loads(json.dumps(good))
        no_hash['identity']['sources']['kickstart'].pop('sha256')
        no_kick = json.loads(json.dumps(good))
        no_kick['identity']['sources'].pop('kickstart')
        layout = json.loads(json.dumps(good))
        layout['identity']['layout'] = {}
        cases += [no_hash, no_kick, layout]
        seen = set()
        for value in cases:
            verdict = judged(value)
            if verdict is None:
                continue
            seen.add(verdict)
            self.assertEqual(accepted_by_rules(value), verdict, json.dumps(value)[:200])
        self.assertEqual(seen, {True, False})
        self.assertIsNone(rules['sources']['game'])          # the game id is the archive's SHA-256, not a source's


class ExpansionTests(unittest.TestCase):
    def test_the_paths_rebuild_the_very_instructions_from_the_players_own_install_and_kickstart(self):
        rows, left = amiga_knowledge.expanded_rows(a_record(), install(), kickstart())
        self.assertEqual(left, {})
        self.assertEqual(sorted(rows), sorted([(v['pc'], v['words']) for v in program_variants()] + KICK_OBSERVED))

    def test_another_kickstart_gives_the_install_rows_only_and_says_why(self):
        other = bytearray(kickstart())
        other[0] ^= 1
        rows, left = amiga_knowledge.expanded_rows(a_record(), install(), bytes(other))
        self.assertEqual(left, {'kickstart': 'another Kickstart'})
        self.assertEqual(sorted(rows), sorted((v['pc'], v['words']) for v in program_variants()))
        with self.assertRaises(ValueError) as caught:
            amiga_knowledge.expanded_rows(a_record(), install(b'\0\0'), kickstart())
        self.assertEqual(str(caught.exception), 'Amiga hints are for other install files.')

    def test_shared_rows_count_each_bank_and_ignore_a_qualified_record_of_another_engine(self):
        record = a_record()
        stale = json.loads(json.dumps(record))
        stale['cpus']['m68k']['core'] = '0' * 40
        rows, info = amiga_knowledge.shared_rows(IDENTITY, install(), kickstart(), qualified=stale, imported=record)
        self.assertEqual(info['ignored'], {'qualified': 'another engine revision'})
        self.assertEqual(info['imported'], 6)
        self.assertEqual(len(rows), 6)


class InstallMediaTests(unittest.TestCase):
    def test_the_install_media_is_the_slave_then_the_files_by_name_each_padded_to_an_even_length(self):
        members = [SimpleNamespace(name='g/game.slave'), SimpleNamespace(name='g/data/b'), SimpleNamespace(name='g/data/a')]
        files = {'b': members[1], 'a': members[2]}
        stored = {'g/game.slave': b'SLV', 'g/data/b': b'BB', 'g/data/a': b'A'}
        with patch('retrorecomp.amiga_whdload.install', return_value=SimpleNamespace(slave_path='g/game.slave', files=files)), \
                patch('retrorecomp.amiga_lha.members', return_value=members), \
                patch('retrorecomp.amiga_lha.extract', side_effect=lambda blob, member: stored[member.name]):
            self.assertEqual(amiga_knowledge.install_content(b'archive'), b'SLV\0' + b'A\0' + b'BB')


class ConversionTests(unittest.TestCase):
    """What the conversion takes from the records it is offered, and the record it keeps."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name)
        # The library is this folder: the conversion and the knowledge module both read it through the variable.
        patcher = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.library)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.source = SimpleNamespace(game_key=IDENTITY, sha256=IDENTITY)

    def test_received_rows_are_split_between_ram_and_the_kickstart_and_checked_like_observations(self):
        with patch.object(knowledge, 'qualified_game', return_value=None), patch.object(knowledge, 'imported_game', return_value=a_record()):
            ram, kick, info = amiga_conversion.shared_hints(self.source, install(), kickstart())
        self.assertEqual(ram, {(v['pc'], v['words']) for v in program_variants()})
        self.assertEqual(kick, {0xFC0100, 0xFC0104})
        self.assertEqual(info['imported'], 6)
        # A row the generator cannot take (outside the Amiga's apertures) fails the conversion: the batch converts again without it.
        with patch.object(amiga_knowledge.KNOWLEDGE, 'shared_rows', return_value=([(0xA00000, NOP.hex())], {'imported': 1})):
            with self.assertRaises(Exception):
                amiga_conversion.shared_hints(self.source, install(), None)

    def test_another_core_takes_every_shared_path_as_a_hint_and_nothing_of_the_primary_s_own(self):
        # RR-Chips: a path says nothing of the chips, so what the base qualified for vAmiga's engine guides it like any other player's, and is
        # checked again; vAmiga's own library record is not its own. It keeps no record to send either.
        stale = json.loads(json.dumps(a_record()))
        stale['cpus']['m68k']['core'] = '0' * 40
        with patch.object(knowledge, 'qualified_game', return_value=stale), patch.object(knowledge, 'imported_game', return_value={}), \
                patch.object(amiga_knowledge, 'library_record', side_effect=AssertionError('the library was read')):
            ram, kick, info = amiga_conversion.shared_hints(self.source, install(), kickstart(), own=False)
        self.assertEqual((len(ram), len(kick), info), (4, 2, {'qualified': 0, 'library': 0, 'imported': 6, 'ignored': {}}))
        with patch.object(knowledge, 'qualified_game', return_value={}), patch.object(knowledge, 'imported_game', return_value={}):
            self.assertEqual(amiga_conversion.shared_hints(self.source, install(), None, own=False)[0], set())

    def test_the_players_observations_are_12_byte_windows_and_the_record_holds_the_instructions_they_start_with(self):
        # What the Amiga player writes: each observed pc with the 12 bytes from it (the next instructions' words included).
        def window(pc_offset):
            return install()[0x400 + pc_offset:0x400 + pc_offset + 12].hex()
        windows = {(LOAD + offset, window(offset)) for offset in (0, 4, 6, 12)}
        self.assertEqual(amiga_conversion.exact_pairs(windows), {(v['pc'], v['words']) for v in program_variants()})
        record, promotion = amiga_conversion.promoted_record(self.source, install(), kickstart(), windows,
                                                             {(0xFC0100, kickstart()[0x100:0x10c].hex()), (0xFC0104, kickstart()[0x104:0x110].hex())})
        self.assertEqual(promotion['ram'], {'observed': 4, 'tied': 4, 'anchored': 4, 'private': 0, 'spans': 1})
        self.assertEqual(promotion['kickstart'], {'observed': 2, 'tied': 2, 'private': 0})
        self.assertEqual(amiga_knowledge.rows(record), ([(LOAD, 0x400, len(PROGRAM))], [(0xFC0100, 0x100, 4), (0xFC0104, 0x104, 2)]))
        # A window too short for its instruction, or malformed, is left out.
        self.assertEqual(amiga_conversion.exact_pairs({(LOAD, MOVE_L[:4].hex()), (LOAD, 'zz71')}), set())

    def test_nothing_is_offered_when_the_install_cannot_be_read(self):
        self.assertEqual(amiga_conversion.shared_hints(self.source, None, None)[2]['ignored'], {'install': 'unreadable'})

    def test_the_kept_record_is_read_back_merged_with_the_next_conversions(self):
        record, promotion = amiga_conversion.promoted_record(self.source, install(), kickstart(), {(v['pc'], v['words']) for v in program_variants()},
                                                             set(KICK_OBSERVED))
        amiga_conversion.keep_record(self.source, record, promotion)
        self.assertEqual(amiga_knowledge.library_record(IDENTITY), record)
        self.assertTrue((self.library / 'amiga' / IDENTITY / amiga_knowledge.RECORD_FILE).is_file())
        # A later conversion that saw less keeps what the record held; one of another Kickstart keeps the first Kickstart's rows.
        later, _ = amiga_conversion.promoted_record(self.source, install(), None, set(), set())
        self.assertEqual(amiga_knowledge.entry_set(later), amiga_knowledge.entry_set(record) - {('amiga_kick', row) for row in amiga_knowledge.rows(record)[1]})
        block = amiga_conversion.knowledge_block(record, promotion, {'imported': 0})
        self.assertEqual(block['record_sha256'], amiga_knowledge.record_digest(record))
        self.assertEqual(block['received'], {'offered': 0, 'reached': 0, 'added': 0})
        self.assertIs(block['shared'], True)
        self.assertEqual(block['promotion']['kickstart'], {'observed': 2, 'tied': 2, 'private': 0})


    def test_what_the_players_game_ran_in_play_joins_the_record_and_is_counted_apart(self):
        """1.7.9 (the owner's decision of 16 November 2026): an F12 window at an interpreted RAM instruction, made native by the conversion that
        passed, joins the shared record when it sits in the install; one the game built or unpacked stays private. The instructions after the
        first one of a window are not shared (nothing says they ran)."""
        windows = [(LOAD + 6, install()[0x406:0x416]), (0x30000, bytes.fromhex(BSR) + bytes(12))]
        played = amiga_conversion.played_pairs(windows)
        record, promotion = amiga_conversion.promoted_record(self.source, install(), None, set(), set(), played=played)
        self.assertEqual(amiga_knowledge.rows(record), ([(LOAD + 6, 0x406, len(MOVE_L))], []))
        self.assertEqual(promotion['play'], {'offered': 2, 'new': 2, 'tied': 1, 'anchored': 0, 'private': 1})
        # What the fresh runs saw as well is not counted again as play's.
        fresh = {(v['pc'], v['words']) for v in program_variants()}
        record, promotion = amiga_conversion.promoted_record(self.source, install(), None, fresh, set(), played=played)
        self.assertEqual(promotion['play'], {'offered': 2, 'new': 1, 'tied': 0, 'anchored': 0, 'private': 1})
        self.assertEqual(amiga_knowledge.rows(record)[0], [(LOAD, 0x400, len(PROGRAM))])
        self.assertIn('play (F12)', amiga_conversion.knowledge_block(record, promotion, {})['source'])
        self.assertEqual(amiga_conversion.knowledge_block(record, promotion, {})['promotion']['play']['new'], 1)


class MovedLayoutTests(unittest.TestCase):
    """1.15.7 (Arthur, 20 December 2026): every Amiga 1200 ExpMem in fast RAM. For an install whose ExpMem used to fit the slow RAM, the code
    of ExpMem and of the slave area moved; rows of the slow RAM remembered or received from before are left out, the chip RAM's kept."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name)
        patcher = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.library)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.source = SimpleNamespace(game_key=IDENTITY, sha256=IDENTITY)
        self.a1200 = amiga_conversion.MODELS['a1200']

    def test_only_the_amiga_1200_installs_whose_expmem_fitted_the_slow_ram_moved(self):
        moved = amiga_conversion.moved_window
        self.assertEqual(moved(self.a1200, 0x80000), (0xC00000, 0xD80000))
        self.assertEqual(moved(self.a1200, -0x80000), (0xC00000, 0xD80000))      # an optional ExpMem moved too
        self.assertIsNone(moved(self.a1200, 0))                                   # no ExpMem: the slave area stays at $C00000
        self.assertIsNone(moved(self.a1200, 0x140000))                            # too large for the slow RAM: in fast RAM already
        self.assertIsNone(moved(amiga_conversion.A500, 0x80000))                  # the Amiga 500 keeps its layout
        # The largest ExpMem that still fitted: its slave area ended just inside the slow RAM.
        self.assertIsNotNone(moved(self.a1200, 0x100000))
        self.assertIsNone(moved(self.a1200, 0x100001))

    def test_remembered_observations_of_the_slow_ram_are_left_out(self):
        memory = self.library / 'memory'
        memory.mkdir()
        chip, slow = (LOAD, PROGRAM[:4].hex() + '0' * 16), (0xC01000, PROGRAM[:4].hex() + '0' * 16)
        (memory / amiga_conversion.OBSERVATIONS).write_text(f'{chip[0]:06x} {chip[1]}\n{slow[0]:06x} {slow[1]}\n', encoding='ascii')
        said = []
        samples, _, ignored = amiga_conversion.load_remembered(memory, None, said.append, (0xC00000, 0xD80000))
        self.assertEqual({pc for pc, _ in samples}, {LOAD})
        self.assertEqual(ignored, [])
        self.assertIn('1 remembered instructions of the slow RAM are left out', said[0])
        samples, _, _ = amiga_conversion.load_remembered(memory, None, said.append)
        self.assertEqual({pc for pc, _ in samples}, {LOAD, 0xC01000})

    def test_offered_rows_the_play_record_and_the_held_record_lose_their_slow_ram_rows(self):
        window = (0xC00000, 0xD80000)
        self.assertEqual(amiga_conversion.outside(window, [(LOAD, b''), (0xC00000, b''), (0xD7FFFE, b''), (0xD80000, b''), (0x200000, b'')]),
                         [(LOAD, b''), (0xD80000, b''), (0x200000, b'')])
        self.assertEqual(amiga_conversion.outside(None, [(0xC00000, b'')]), [(0xC00000, b'')])
        rows = [(LOAD, NOP.hex()), (0xC01000, NOP.hex())]
        with patch.object(amiga_knowledge.KNOWLEDGE_A1200, 'shared_rows', return_value=(rows, {'imported': 2})):
            ram, _, info = amiga_conversion.shared_hints(self.source, install(), None, model=self.a1200, moved=window)
        self.assertEqual(ram, {(LOAD, NOP.hex())})
        self.assertEqual(info['moved'], 1)
        knowledge_a1200 = amiga_knowledge.KNOWLEDGE_A1200
        held = knowledge_a1200.make_record(IDENTITY, install(), None, [(LOAD, 0x400, len(PROGRAM)), (0xC01000, 0x400, len(PROGRAM))])
        kept = amiga_conversion.record_outside(self.a1200, window, held)
        self.assertEqual(knowledge_a1200.rows(kept), ([(LOAD, 0x400, len(PROGRAM))], []))
        self.assertIs(amiga_conversion.record_outside(self.a1200, None, held), held)
        only_slow = knowledge_a1200.make_record(IDENTITY, install(), None, [(0xC01000, 0x400, len(PROGRAM))])
        self.assertIsNone(amiga_conversion.record_outside(self.a1200, window, only_slow))
        # The merge of a conversion keeps the held record's chip rows and never its slow ones.
        entry = self.library / 'a1200' / IDENTITY
        entry.mkdir(parents=True)
        (entry / amiga_knowledge.RECORD_FILE).write_text(json.dumps({'system': 'a1200', 'game': IDENTITY, 'fresh_reference_passed': True, 'record': held}), encoding='utf-8')
        record, _ = amiga_conversion.promoted_record(self.source, install(), None, set(), set(), self.a1200, moved=window)
        self.assertEqual(knowledge_a1200.rows(record)[0], [(LOAD, 0x400, len(PROGRAM))])
        record, _ = amiga_conversion.promoted_record(self.source, install(), None, set(), set(), self.a1200)
        self.assertEqual(len(knowledge_a1200.rows(record)[0]), 2)


class ReplayFailureTests(unittest.TestCase):
    def test_a_name_outside_ascii_does_not_hide_the_error(self):
        # The player writes an install's file name as the Amiga holds it, in Latin-1 (Cogans Run: a no-break space).
        with tempfile.TemporaryDirectory() as name:
            def stopped(args, **_):
                Path(args[args.index('--report') + 1]).write_bytes(b'{"stopped":true,"frames":7,"error":"File not found: Cogans\xa0Run"}')
                return SimpleNamespace(returncode=2)
            with patch.object(amiga_conversion, 'spawn', stopped), \
                    self.assertRaisesRegex(amiga_conversion.ConversionError, 'stopped at frame 7: File not found: Cogans\xa0Run'):
                amiga_conversion.replay(Path(name) / 'player.exe', Path(name) / 'run', 100, Path(name) / 'in.txt')
            path = Path(name) / 'result.json'
            path.write_text('{"error": "Café"}', encoding='utf-8')
            self.assertEqual(amiga_conversion.read_result(path), {'error': 'Café'})

    def test_an_exit_with_no_message_says_it_was_stopped_from_outside_and_where(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'stderr.log').write_text('', encoding='utf-8')
            (folder / 'trace.tsv').write_text('frame\tvideo\n' + ''.join(f'{n}\tx\n' for n in range(1, 1146)), encoding='ascii')
            message = amiga_conversion.replay_failure(folder, 1, 3600)
            self.assertIn('at frame 1145 of 3600', message)
            self.assertIn('stopped from outside', message)
            (folder / 'stderr.log').write_text('Cannot write the trace\n', encoding='utf-8')
            self.assertEqual(amiga_conversion.replay_failure(folder, 1, 3600), 'Amiga replay failed (exit code 1): Cannot write the trace')


class Amiga1200Tests(unittest.TestCase):
    """The Amiga 1200 shares from 1.7.9 like the Amiga 500 (the owner's decision of 16 November 2026): its own module and section, the 68EC020's
    lengths and its Kickstart 3.x, 512 KiB at $F80000."""

    @staticmethod
    def kickstart_3x():
        data = bytearray(NOP * (0x80000 // 2))
        data[0x100:0x104] = MOVE_W
        return bytes(data)

    def test_the_a1200_is_in_the_experimental_tier_with_its_own_module(self):
        from retrorecomp import a1200_knowledge
        self.assertIn('a1200', pp.EXPERIMENTAL_SHARED)
        self.assertIn('a1200', pp.SCHEMA3_ONLY)
        self.assertIn('a1200', pp.WITHDRAWABLE)
        self.assertIs(knowledge.schema3_module('a1200'), a1200_knowledge)
        self.assertEqual((a1200_knowledge.KNOWLEDGE.memory_map, a1200_knowledge.KNOWLEDGE.firmware_sizes), ('a1200', (0x80000,)))
        self.assertEqual(a1200_knowledge.engine(), amiga_knowledge.engine())
        self.assertEqual(a1200_knowledge.RECORD_RULES['paths']['m68k']['ram_code']['window'], [0xF80000, 0x1000000])
        with patch.object(pp, 'SHARED_SYSTEMS', tuple(system for system in pp.SHARED_SYSTEMS if system != 'a1200')):
            self.assertIsNone(knowledge.schema3_module('a1200'))

    def test_a_record_of_the_a1200_ties_its_kickstart_3x_and_the_amiga_500_refuses_it(self):
        from retrorecomp import a1200_knowledge
        record, counts = a1200_knowledge.promote(IDENTITY, install(), self.kickstart_3x(), program_variants(), [(0xF80100, MOVE_W.hex() + '4e71')])
        self.assertEqual(a1200_knowledge.rows(record), ([(LOAD, 0x400, len(PROGRAM))], [(0xF80100, 0x100, 4)]))
        self.assertEqual(record['cpus']['m68k']['map'], 'a1200')
        self.assertEqual(record['identity']['sources']['kickstart']['bytes'], 0x80000)
        pp.validate_game({**record, 'game': 'a1200:' + IDENTITY})
        with self.assertRaises(ValueError):
            amiga_knowledge.validate_record(record, IDENTITY)
        # A 256 KiB Kickstart on the Amiga 1200 is not the one its rows count: its rows stay private.
        _, counts = a1200_knowledge.promote(IDENTITY, install(), kickstart(), [], KICK_OBSERVED)
        self.assertEqual(counts['kickstart'], {'observed': 2, 'tied': 0, 'private': 2})
        rows, left = a1200_knowledge.expanded_rows(record, install(), self.kickstart_3x())
        self.assertEqual(left, {})
        self.assertIn((0xF80100, MOVE_W.hex()), rows)

    def test_received_kickstart_rows_of_the_a1200_are_split_at_its_own_window(self):
        from retrorecomp import a1200_knowledge
        record, _ = a1200_knowledge.promote(IDENTITY, install(), self.kickstart_3x(), program_variants(), [(0xF80100, MOVE_W.hex())])
        source = SimpleNamespace(game_key=IDENTITY, sha256=IDENTITY)
        with patch.object(knowledge, 'qualified_game', return_value=None), patch.object(knowledge, 'imported_game', return_value=record):
            ram, kick, info = amiga_conversion.shared_hints(source, install(), self.kickstart_3x(), use_library=False,
                                                            model=amiga_conversion.MODELS['a1200'])
        self.assertEqual(kick, {0xF80100})
        self.assertEqual(len(ram), 4)
        self.assertEqual(info['imported'], 5)


class EngineTests(unittest.TestCase):
    def setUp(self):
        amiga_knowledge.engine_core.cache_clear()
        self.addCleanup(amiga_knowledge.engine_core.cache_clear)

    def test_each_input_of_the_engine_moves_the_core(self):
        base = amiga_knowledge.engine()
        self.assertRegex(base, '^[0-9a-f]{40}$')
        with patch.object(amiga_knowledge, 'GENERATOR_REVISION', 99):
            amiga_knowledge.engine_core.cache_clear()
            self.assertNotEqual(amiga_knowledge.engine(), base)
        amiga_knowledge.engine_core.cache_clear()
        with patch('retrorecomp.amiga_vamiga.VAMIGA_REV', '5' * 40):
            amiga_knowledge.engine_core.cache_clear()
            self.assertNotEqual(amiga_knowledge.engine(), base)
        amiga_knowledge.engine_core.cache_clear()
        real = amiga_knowledge.text_digest
        with patch.object(amiga_knowledge, 'text_digest', side_effect=lambda name, root=None: 'f' * 64 if name.endswith('moira_map.cpp') else real(name, root)):
            amiga_knowledge.engine_core.cache_clear()
            self.assertNotEqual(amiga_knowledge.engine(), base)
        amiga_knowledge.engine_core.cache_clear()
        self.assertEqual(amiga_knowledge.engine(), base)
        for name in amiga_knowledge.NATIVE_INPUTS + amiga_knowledge.GENERATOR_SOURCES:
            self.assertTrue((Path(__file__).resolve().parents[1] / name).is_file(), name)

    # The Python that generates the code a RAM path becomes. Editing one of these files without raising amiga_knowledge.GENERATOR_REVISION
    # would let a path validated by the old code count as qualified for the new one, so this test fails until the pins
    # follow: its message says when the revision is raised and when it is not.
    def test_the_generator_sources_are_pinned_to_their_revision(self):
        root = Path(__file__).resolve().parents[1]
        found = {name: amiga_knowledge.text_digest(name, root) for name in amiga_knowledge.GENERATOR_SOURCES}
        pins = json.loads(Path(__file__).with_name('amiga_generator_pins.json').read_text(encoding='utf-8'))
        self.assertEqual(pins['revision'], amiga_knowledge.GENERATOR_REVISION, 'GENERATOR_REVISION changed: update tests/amiga_generator_pins.json')
        self.assertEqual(pins['sources'], found, generator_changed('Amiga', 'amiga_knowledge', 'tests/amiga_generator_pins.json'))

    def test_the_table_of_lengths_its_records_are_read_with_is_the_pinned_one(self):
        pins = json.loads(Path(__file__).with_name('amiga_generator_pins.json').read_text(encoding='utf-8'))
        self.assertEqual(hashlib.sha256(media.word_counts()).hexdigest(), pins['word_counts_sha256'],
                         'The word-count table changed: a span of an older record may hold a word read otherwise; raise '
                         'amiga_knowledge.GENERATOR_REVISION, then update tests/amiga_generator_pins.json')


class SharingTests(unittest.TestCase):
    def test_the_amiga_is_the_experimental_tier_of_the_base_and_one_line_withdraws_it(self):
        self.assertIn('amiga', pp.EXPERIMENTAL_SHARED)
        self.assertIn('amiga', pp.SCHEMA3_ONLY)
        self.assertIs(knowledge.schema3_module('amiga'), amiga_knowledge)
        with patch.object(pp, 'SHARED_SYSTEMS', tuple(system for system in pp.SHARED_SYSTEMS if system != 'amiga')):
            self.assertIsNone(knowledge.schema3_module('amiga'))


if __name__ == '__main__':
    unittest.main()
