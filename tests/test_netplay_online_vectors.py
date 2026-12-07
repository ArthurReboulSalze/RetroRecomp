"""The shared vectors of the online games list (M2): tests/fixtures/m2_contract_vectors.json, the same file the web specialist
tests the site against (.build/next-version/M2-contract-vectors.json). If this converter's reading of the contract moves, this
test fails before the two sides drift apart."""
import json
import unittest
from pathlib import Path

from retrorecomp.netplay import internet_key, online_list as rules

VECTORS = json.loads((Path(__file__).parent / 'fixtures' / 'm2_contract_vectors.json').read_text(encoding='utf-8'))


class VectorTests(unittest.TestCase):
    def test_requests_valid_and_invalid_with_the_field_named(self):
        for kind, cases in VECTORS['requests'].items():
            for body in cases['valid']:
                self.assertIsNone(rules.request_problem(kind, body), (kind, body))
            for case in cases['invalid']:
                self.assertEqual(rules.request_problem(kind, case['body']), case['field'], (kind, case))

    def test_answers(self):
        answers = VECTORS['answers']
        readers = dict(publish=rules.parse_publish_answer, beat=rules.parse_beat_answer, ask=rules.parse_ask_answer,
                       ask_state=rules.parse_ask_state)
        for kind, cases in answers.items():
            for answer in cases.get('valid', []):
                self.assertIsNotNone(readers[kind](answer), (kind, answer))
            for answer in cases.get('invalid', []):
                self.assertIsNone(readers[kind](answer), (kind, answer))

    def test_files(self):
        files = VECTORS['files']
        view = rules.parse_list(json.dumps(files['list']['file']).encode(), files['list']['date'])
        self.assertEqual([room.room for room in view.rooms], files['list']['kept_rooms'])
        self.assertEqual(view.dropped, len(files['list']['dropped_rooms']))
        for raw in files['inbox']['valid']:
            self.assertIsNotNone(rules.parse_inbox(json.dumps(raw).encode()))
        for raw in files['inbox']['invalid']:
            self.assertIsNone(rules.parse_inbox(json.dumps(raw).encode()))
        for raw in files['watch']['valid']:
            self.assertIsNotNone(rules.parse_watch(json.dumps(raw).encode()))
        for raw in files['watch']['invalid']:
            self.assertIsNone(rules.parse_watch(json.dumps(raw).encode()))

    def test_the_sealing_vector_is_reproduced_and_opens(self):
        vector = VECTORS['sealing']
        private, public = rules.ask_keys(bytes.fromhex(vector['asker_private_hex']))
        self.assertEqual(rules.b64url(public), vector['asker_public'])
        payload = internet_key.key_payload(vector['rr2_key'])
        self.assertEqual(payload.hex(), vector['payload_hex'])
        sealed = rules.seal_key(vector['room'], vector['ask'], public, payload, bytes.fromhex(vector['ephemeral_private_hex']))
        self.assertEqual(rules.b64url(sealed), vector['sealed'])
        self.assertEqual(rules.open_key(vector['room'], vector['ask'], private, public, sealed), payload)


if __name__ == '__main__':
    unittest.main()
