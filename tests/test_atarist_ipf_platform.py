"""An IPF says which machine it was made for: another machine's disk is refused by the Atari ST with its reason, on authored
IPF headers written by the test (a CAPS record and an INFO record, no track, no disk of anyone)."""
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from retrorecomp import atarist, i18n
from retrorecomp.batch import identify
from retrorecomp.systems.lookup import UnsupportedConsoleError, profile_for_path


def ipf_head(*platforms: int) -> bytes:
    info = bytes(48) + struct.pack('>4I', *(list(platforms) + [0, 0, 0, 0])[:4]) + bytes(20)
    return b'CAPS' + struct.pack('>II', 12, 0) + b'INFO' + struct.pack('>II', 12 + len(info), 0) + info


class IpfPlatformTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def disk(self, name: str, *platforms: int) -> Path:
        path = self.folder / name
        path.write_bytes(ipf_head(*platforms))
        return path

    def archive(self, name: str, **members: bytes) -> Path:
        path = self.folder / name
        with zipfile.ZipFile(path, 'w') as out:
            for member, data in members.items():
                out.writestr(member.replace('_', '.'), data)
        return path

    def test_the_info_record_names_the_machines(self):
        self.assertEqual(atarist.ipf_platforms(ipf_head(1, 2)), (1, 2))
        self.assertEqual(atarist.ipf_platforms(ipf_head()), ())
        self.assertEqual(atarist.ipf_platforms(b'not an IPF' * 20), ())
        self.assertEqual(atarist.ipf_platforms(ipf_head(1)[:40]), ())

    def test_an_st_a_dual_format_and_an_unnamed_ipf_stay_the_sts(self):
        for name, platforms in (('st.ipf', (2,)), ('dual.ipf', (1, 2)), ('unnamed.ipf', ())):
            self.assertEqual(profile_for_path(self.disk(name, *platforms)).id, 'atarist', name)

    def test_an_amiga_ipf_is_refused_as_the_amigas_with_its_reason(self):
        for path in (self.disk('Turrican.ipf', 1), self.archive('Turrican.zip', a_ipf=ipf_head(1), b_ipf=ipf_head(1))):
            with self.assertRaises(UnsupportedConsoleError) as raised:
                profile_for_path(path)
            self.assertIn('WHDLoad', str(raised.exception))
            row = identify(path)
            self.assertEqual((row.system, row.refusal, row.unknown), ('amiga', 'ipf_amiga', False))
            french = i18n.log_text(row.error, 'fr')
            self.assertTrue(french.startswith(path.name + ' est une image IPF de l’Amiga') and '.adf' in french, french)

    def test_choosing_the_st_or_the_amiga_keeps_the_reason(self):
        path = self.disk('Turrican.ipf', 1)
        for chosen in ('atarist', 'amiga'):
            with self.assertRaises(UnsupportedConsoleError) as raised:
                profile_for_path(path, chosen)
            self.assertIn('Amiga disk image', str(raised.exception))

    def test_another_machines_ipf_is_named(self):
        row = identify(self.disk('game.ipf', 4))
        self.assertEqual((row.system, row.refusal), ('atarist', 'ipf_foreign'))
        self.assertIn('Amstrad CPC.', row.error)
        self.assertTrue(i18n.log_text(row.error, 'fr').endswith('pas de l’Atari ST : Amstrad CPC.'))

    def test_a_set_with_one_st_or_non_ipf_disk_is_left_to_the_st(self):
        mixed = self.archive('set.zip', a_ipf=ipf_head(1), b_ipf=ipf_head(2))
        self.assertIsNone(atarist.other_machine(mixed))
        plain = self.archive('plain.zip', a_ipf=ipf_head(1), b_st=bytes(512))
        self.assertIsNone(atarist.other_machine(plain))


if __name__ == '__main__':
    unittest.main()
