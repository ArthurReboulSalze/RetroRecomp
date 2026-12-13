"""The Saturn's one guard: no public file names what belongs to a repository of the engine's author that is still private (a title built on
the engine, its repository, module names and widescreen work). The words are kept as SHA-256 so that this test names none of them."""
import hashlib
import re
import unittest
from pathlib import Path

from tools import prepare_publication

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = frozenset("""
03a00a0c491f7dce98938bba2f3e9e0d7bd6a9cdfe99d91db481210e04aeb906
132159cc556078c84f4b27dcdff81595b3ac8949613a98b5598400d833d4ca7e
2662e30aec0c2be83babec00ed67769ddbfa1e73c97386132c2135506f502c06
43cb9668cc816d45d2c1a7bd76e8a544d786c3cec1fcb3112d4281a07cf8cdd1
647833c660dd7d0e4494ff3938f90569820842c7bcc3014bc05c8244e689b351
64d89bea2d1ef2d1b7884a056c32610af6cbc612bbee4355d2bbe798fadad5fc
7fd06443a0824338c810c0ba35ff50e6db18c88f45602a4f5175de8734e3c3fa
97873d22cbea5bbc2d61dafcf813c5e037b05a1dba254c32d90a3be52a00ed2a
b88ce52af8e583304784111d68b70920be7df6dd1da286e3aa8d034cc1d840a1
d40483f5e8a6cb4b174e672831eb487399f0397766f603de44bbd3338de4dce1
""".split())
TOKEN = re.compile(rb'[A-Za-z0-9_]+')


def found(data: bytes, private=PRIVATE, seen=None) -> list[str]:
    """The private words of `data`; `seen` keeps each word's verdict, so a word common to many files is hashed once."""
    seen = {} if seen is None else seen
    out = set()
    for word in set(TOKEN.findall(data)):
        if word not in seen:
            seen[word] = hashlib.sha256(word.lower()).hexdigest() in private
        if seen[word]:
            out.add(word.decode('ascii'))
    return sorted(out)


class SaturnGuardTests(unittest.TestCase):
    def test_no_public_file_names_the_private_title(self):
        hits, seen = {}, {}
        for name in prepare_publication.PUBLIC_FILES:
            path = ROOT / name
            words = found(name.encode() + b' ' + (path.read_bytes() if path.is_file() else b''), seen=seen)
            if words:
                hits[name] = words
        self.assertEqual(hits, {})

    def test_a_listed_word_is_found_whatever_its_case_and_separators(self):
        listed = {hashlib.sha256(b'probeword').hexdigest()}
        self.assertEqual(found(b'a/ProbeWord.py and probewords', listed), ['ProbeWord'])


if __name__ == '__main__':
    unittest.main()
