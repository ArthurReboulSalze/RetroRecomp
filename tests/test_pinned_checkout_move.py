"""A pinned checkout left at another pin by an update is brought to the new one (`conversion_common.pinned_checkout`).

Every case runs on repositories the test makes itself (two commits, a checkout at the first, the pin on the second):
no network, no ROM. The same shared rule serves the Amiga, Atari ST, Nintendo 64, Neo Geo, PlayStation, 16-bit and
SMS/GG engines.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from retrorecomp.conversion_common import pinned_checkout  # noqa: E402
from retrorecomp.core import ConversionError  # noqa: E402

ENV = dict(os.environ, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='protocol.file.allow', GIT_CONFIG_VALUE_0='always',
           GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')


def git(folder: Path | None, *arguments) -> str:
    command = ['git', *(('-C', str(folder)) if folder else ()), *arguments]
    result = subprocess.run(command, capture_output=True, text=True, env=ENV)
    if result.returncode:
        raise ConversionError(f'{" ".join(command)}: {result.stderr}')
    return result.stdout


class MovedPinTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.base = Path(self._folder.name)
        self.sub = self.base / 'sub'
        self.sub.mkdir()
        git(self.sub, 'init', '-q', '-b', 'main')
        (self.sub / 'inner.txt').write_text('inner\n')
        git(self.sub, 'add', '.')
        git(self.sub, 'commit', '-qm', 'inner')
        self.origin = self.base / 'origin'
        self.origin.mkdir()
        git(self.origin, 'init', '-q', '-b', 'main')
        git(self.origin, 'config', 'uploadpack.allowFilter', 'true')
        git(self.origin, 'config', 'uploadpack.allowAnySHA1InWant', 'true')
        (self.origin / 'file.txt').write_text('one\n')
        git(self.origin, 'add', '.')
        git(self.origin, 'commit', '-qm', 'one')
        self.first = git(self.origin, 'rev-parse', 'HEAD').strip()
        (self.origin / 'file.txt').write_text('two\n')
        git(self.origin, 'add', '.')
        git(self.origin, 'commit', '-qm', 'two')
        self.second = git(self.origin, 'rev-parse', 'HEAD').strip()

    def add_submodule(self):
        git(self.origin, 'submodule', 'add', '-q', self.sub.as_uri(), 'deps/sub')
        git(self.origin, 'commit', '-qm', 'submodule')
        self.second = git(self.origin, 'rev-parse', 'HEAD').strip()

    def clone(self, *options) -> Path:
        target = self.base / 'checkout'
        git(None, 'clone', '-q', *options, self.origin.as_uri(), str(target))
        git(target, 'checkout', '-q', '--detach', self.first)
        return target

    def follow(self, target: Path, revision: str, lines: list):
        pinned_checkout(target, revision, lambda *a, **o: git(target, *a), present=True, clone=lambda: self.fail('cloned'),
                        dirty=lambda: ValueError('edited'), upstream='Engine', name='Machine', emit=lines.append)

    def test_a_clean_checkout_at_another_pin_is_moved_and_says_so_once(self):
        target, lines = self.clone(), []
        self.follow(target, self.second, lines)
        self.assertEqual(git(target, 'rev-parse', 'HEAD').strip(), self.second)
        self.assertEqual(lines, ['Machine: bringing Engine to its pinned revision.'])
        self.follow(target, self.second, lines)
        self.assertEqual(len(lines), 1)

    def test_a_dirty_checkout_is_refused_and_left_alone(self):
        target, lines = self.clone(), []
        (target / 'file.txt').write_text('mine\n')
        with self.assertRaisesRegex(ValueError, 'edited'):
            self.follow(target, self.second, lines)
        self.assertEqual(git(target, 'rev-parse', 'HEAD').strip(), self.first)
        self.assertEqual((target / 'file.txt').read_text(), 'mine\n')
        self.assertEqual(lines, [])

    def test_an_unknown_revision_names_the_upstream_and_the_revision(self):
        target = self.clone()
        with self.assertRaises(ConversionError) as caught:
            self.follow(target, 'deadbeef' * 5, [])
        self.assertIn('Engine', str(caught.exception))
        self.assertIn('deadbeefdead', str(caught.exception))
        self.assertEqual(git(target, 'rev-parse', 'HEAD').strip(), self.first)

    def test_the_submodules_of_the_new_pin_come_with_it(self):
        self.add_submodule()
        target = self.clone()
        self.assertFalse((target / 'deps' / 'sub' / 'inner.txt').exists())
        self.follow(target, self.second, [])
        self.assertEqual((target / 'deps' / 'sub' / 'inner.txt').read_text(), 'inner\n')

    def test_a_partial_clone_fetches_from_its_own_origin_and_takes_blobs_on_demand(self):
        target = self.clone('--filter=blob:none')
        self.assertEqual(git(target, 'config', 'remote.origin.promisor').strip(), 'true')
        self.follow(target, self.second, [])
        self.assertEqual((target / 'file.txt').read_text(), 'two\n')

    def test_a_shallow_checkout_is_fetched_at_depth_one(self):
        target = self.base / 'checkout'
        git(None, 'clone', '-q', '--depth', '1', self.origin.as_uri(), str(target))
        self.assertEqual(git(target, 'rev-parse', 'HEAD').strip(), self.second)
        self.follow(target, self.first, [])
        self.assertEqual((target / 'file.txt').read_text(), 'one\n')


if __name__ == '__main__':
    unittest.main()
