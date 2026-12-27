"""The PlayStation's quick-state refusals (G6) and the report rows the release check reads (G2). No ROM, no build."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

from retrorecomp import console16_states, psx_conversion, report_schema  # noqa: E402
import release_check  # noqa: E402


def sample_state(core: bytes = bytes(range(200)), picture: bytes = b'P' * 24) -> bytes:
    """A state as psx_main.c writes it inside console16_state.c's envelope (the core's and the picture's bytes made up)."""
    machine = bytes([0, 0, 0, 0]) + len(core).to_bytes(4, 'little') + core + len(picture).to_bytes(4, 'little') + picture
    payload = psx_conversion.INNER_MAGIC + (1234).to_bytes(4, 'little') + len(machine).to_bytes(4, 'little') + machine
    header = bytearray(console16_states.HEADER)
    header[:8] = b'RR16ST1\0'
    header[8:12] = (1).to_bytes(4, 'little')
    header[32:96] = b'a' * 64
    header[96:160] = b'b' * 64
    return console16_states.rewrap(bytes(header), payload)


def envelope_accepts(state: bytes) -> bool:
    """console16_state.c's own checks of the envelope: the length, a byte more or less, the checksum."""
    head, payload = state[:console16_states.HEADER], state[console16_states.HEADER:]
    return (len(head) == console16_states.HEADER and int.from_bytes(head[20:24], 'little') == len(payload)
            and int.from_bytes(head[24:32], 'little') == console16_states.fnv64(payload))


class DamagedStatesTests(unittest.TestCase):
    def test_every_label_is_listed_for_the_side_by_side_refusals(self):
        self.assertEqual([*psx_conversion.damaged_states(sample_state()), None], list(psx_conversion.STATE_REFUSALS))

    def test_every_copy_differs_from_the_state(self):
        state = sample_state()
        for label, data in psx_conversion.damaged_states(state).items():
            self.assertNotEqual(data, state, label)

    def test_the_envelope_cases_fail_the_envelope(self):
        state = sample_state()
        variants = psx_conversion.damaged_states(state)
        for label in ('empty', 'header-cut', 'one-byte-short', 'one-byte-long', 'body-cut', 'size', 'checksum', 'payload',
                      'not-a-state'):
            self.assertFalse(envelope_accepts(variants[label]), label)

    def test_the_machine_cases_pass_the_envelope_so_the_machine_must_refuse_them(self):
        state = sample_state()
        variants = psx_conversion.damaged_states(state)
        for label in ('inner-magic', 'inner-length', 'machine-disc', 'machine-cut', 'picture-length'):
            self.assertTrue(envelope_accepts(variants[label]), label)

        def machine_of(label):
            payload = variants[label][console16_states.HEADER:]
            self.assertEqual(int.from_bytes(payload[12:16], 'little'), len(payload) - 16)    # psx_main.c's length holds
            machine = payload[16:]
            core = int.from_bytes(machine[4:8], 'little')
            return machine, core, int.from_bytes(machine[8 + core:12 + core], 'little')
        machine, core, picture = machine_of('machine-cut')
        self.assertEqual(core, 199)                                    # not retro_serialize_size: psx_session.c refuses it
        self.assertEqual(12 + core + picture, len(machine))
        machine, core, picture = machine_of('picture-length')
        self.assertEqual(core, 200)
        self.assertNotEqual(12 + core + picture, len(machine))        # psx_session.c's lengths do not add up
        self.assertEqual(variants['machine-disc'][console16_states.HEADER + 16], 0x0F)

    def test_a_state_of_another_shape_gets_the_envelope_cases_only(self):
        state = console16_states.rewrap(bytes(console16_states.HEADER), b'not a PlayStation payload, long enough to pass')
        self.assertNotIn('inner-magic', psx_conversion.damaged_states(state))

    def test_the_checksum_is_console16_states(self):
        self.assertEqual(console16_states.fnv64(b''), 14695981039346656037)
        self.assertEqual(console16_states.fnv64(b'a'), 0xAF63DC4C8601EC8C)


def report(*, written_since_1157: bool) -> dict:
    legacy = {'tool': 'Retro-Recomp', 'version': 'x', 'system': {'id': 'psx', 'name': 'Sony PlayStation', 'status': 'supported'},
              'scan_level': 'standard', 'disc': {},
              'final_checks': [{'name': 'attract', 'frames': 10, 'native_entries': 5, 'interpreted_opcodes': 0,
                                **({'reference_match': True} if written_since_1157 else {})}],
              'native_validation': {'passed': True, **({'packed_reference_match': True} if written_since_1157 else {})},
              'packing': {'packer': 'UPX', 'packed': False, 'unpacked': {'bytes': 1, 'sha256': 'a'},
                          'published': {'bytes': 1, 'sha256': 'a'}},
              'game_states': {'supported': True, 'validation': {'fresh_process_match': True, 'truncated_state_rejected': True}},
              'simulation_identity': {'identity': 'x'}}
    return report_schema.with_schema_v2(legacy)


class ReleaseCheckReadsTheReportTests(unittest.TestCase):
    def check(self, document):
        return release_check.check_report(document, 'psx', level='standard', max_fallback=0, require_states=True,
                                          require_packed=True)

    def test_the_rows_of_1157_pass_every_report_gate(self):
        result = self.check(report(written_since_1157=True))
        self.assertEqual(result['problems'], [])
        self.assertEqual(result['gates']['native_reference']['status'], 'pass')
        self.assertEqual(result['gates']['packed']['status'], 'pass')

    def test_the_rows_before_it_were_read_as_differing(self):
        result = self.check(report(written_since_1157=False))
        self.assertEqual(result['gates']['native_reference']['status'], 'fail')


if __name__ == '__main__':
    unittest.main()
