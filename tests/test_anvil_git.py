"""Retro-Anvil's git (retrorecomp/anvil_git.py): pinned sources from archives, checked; no network (archives made here)."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp import anvil_git, upstreams
from retrorecomp.anvil_git import GitFrontError, archive_digest, run

REV_A = 'a' * 40
REV_B = 'b' * 40
REV_SUB = 'c' * 40
ROOT = Path(__file__).resolve().parents[1]


def make_archive(path: Path, files: dict, top: str = 'repo-x', executable=()) -> Path:
    """A .tar.gz like GitHub's: one top folder; `files` maps a path to bytes, or to ('link', target)."""
    with tarfile.open(path, 'w:gz') as archive:
        for name in [top + '/'] + [f'{top}/{key}' for key in files]:
            pass
        folder = tarfile.TarInfo(top)
        folder.type = tarfile.DIRTYPE
        folder.mode = 0o775
        archive.addfile(folder)
        for name, value in files.items():
            info = tarfile.TarInfo(f'{top}/{name}')
            if isinstance(value, tuple):
                info.type = tarfile.SYMTYPE
                info.linkname = value[1]
                archive.addfile(info)
                continue
            info.size = len(value)
            info.mode = 0o775 if name in executable else 0o664
            archive.addfile(info, io.BytesIO(value))
    return path


def digest_of(path: Path):
    with tarfile.open(path, 'r:gz') as archive:
        return archive_digest(archive)


class GitFrontTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.archives = {}
        self.sources = {'schema': 1, 'sources': {}, 'tags': {}}
        self.downloads = []
        downloader = patch.object(anvil_git, 'fetch_archive', side_effect=self.fake_fetch)
        downloader.start()
        self.addCleanup(downloader.stop)
        environment = patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': ''})
        environment.start()
        self.addCleanup(environment.stop)

    def publish(self, repo, revision, files, submodules=(), executable=(), record=True):
        archive = make_archive(self.base / f'{repo.replace("/", "_")}-{revision[:6]}.tar.gz', files,
                               top=f'{repo.split("/")[1]}-{revision}', executable=executable)
        self.archives[anvil_git.ARCHIVE_URL.format(repo=repo, revision=revision)] = archive
        if record:
            digest, count = digest_of(archive)
            self.sources['sources'][f'{repo}@{revision}'] = {'digest': digest, 'files': count,
                                                             'submodules': list(submodules)}
        return archive

    def fake_fetch(self, url, destination, attempts=3):
        self.downloads.append(url)
        shutil.copyfile(self.archives[url], destination)

    def git(self, *arguments, cwd=None):
        out = io.StringIO()
        code = run(list(arguments), cwd=cwd or self.base, out=out, sources=self.sources)
        return code, out.getvalue()

    # -- the digest ---------------------------------------------------------------------------------------------------
    def test_the_digest_reads_the_entries_not_the_top_folder_nor_their_order(self):
        files = {'a.c': b'int a;\n', 'dir/b.h': b'#pragma once\n', 'link': ('link', 'a.c')}
        one = make_archive(self.base / 'one.tar.gz', files, top='x-1')
        two = make_archive(self.base / 'two.tar.gz', dict(reversed(files.items())), top='other-2')
        self.assertEqual(digest_of(one), digest_of(two))
        self.assertEqual(digest_of(one)[1], 3)
        mode = make_archive(self.base / 'mode.tar.gz', files, top='x-1', executable={'a.c'})
        self.assertNotEqual(digest_of(one)[0], digest_of(mode)[0])
        edited = make_archive(self.base / 'edit.tar.gz', {**files, 'a.c': b'int b;\n'}, top='x-1')
        self.assertNotEqual(digest_of(one)[0], digest_of(edited)[0])

    # -- a module's usual sequence ----------------------------------------------------------------------------------------
    def test_clone_fetch_checkout_and_status_as_the_modules_use_them(self):
        self.publish('owner/engine', REV_A, {'src/main.c': b'int main(void){return 0;}\n', 'CMakeLists.txt': b'project(x)\n'})
        self.assertEqual(self.git('clone', '--no-checkout', 'https://github.com/owner/engine.git', 'engine')[0], 0)
        engine = self.base / 'engine'
        self.assertTrue((engine / '.git').exists())                     # `present` checks of the modules
        self.assertEqual(self.git('-C', str(engine), 'rev-parse', 'HEAD')[1].strip(), anvil_git.ZERO)
        self.assertEqual(self.git('-C', str(engine), 'cat-file', '-e', REV_A + '^{commit}')[0], 1)
        self.assertEqual(self.git('-C', str(engine), 'rev-parse', '--is-shallow-repository')[1].strip(), 'true')
        self.assertEqual(self.git('fetch', '--depth', '1', 'origin', REV_A, cwd=engine)[0], 0)
        self.assertEqual(self.git('-C', str(engine), 'cat-file', '-e', REV_A + '^{commit}')[0], 0)
        self.assertEqual(self.git('-C', str(engine), 'checkout', '--detach', REV_A)[0], 0)
        self.assertEqual((engine / 'src/main.c').read_bytes(), b'int main(void){return 0;}\n')
        self.assertEqual(self.git('-C', str(engine), 'rev-parse', 'HEAD')[1].strip(), REV_A)
        self.assertEqual(self.git('-C', str(engine), 'status', '--porcelain', '--untracked-files=no')[1], '')
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(self.git('-C', str(engine), 'checkout', '--detach', REV_A)[0], 0)
        self.assertEqual(len(self.downloads), 1)                         # already there: nothing fetched again
        (engine / 'src/main.c').write_bytes(b'edited\n')
        (engine / 'untracked.txt').write_bytes(b'x')
        self.assertEqual(self.git('-C', str(engine), 'status', '--porcelain', '--untracked-files=no')[1], ' M src/main.c\n')
        self.assertEqual(self.git('-C', str(engine), 'status', '--porcelain', '--', '.', ':(exclude)src')[1], '')

    def git_bytes(self, *arguments, cwd=None):
        class Out(io.StringIO):
            pass
        out = Out()
        out.buffer = io.BytesIO()
        code = run(list(arguments), cwd=cwd or self.base, out=out, sources=self.sources)
        return code, out.buffer.getvalue()

    def test_the_commodore_64_sequence_init_remote_fetch_update_ref_archive(self):
        """c64_core.source and read_clone: an empty repository, its remote, a shallow fetch, HEAD set, then `git archive`."""
        self.publish('dirkwhoffmann/virtualc64', REV_A, {'VCCore/a.cpp': b'int a;\n', 'VCCore/sub/b.h': b'#pragma once\n',
                                                         'Other/c.txt': b'x\n'})
        core = self.base / 'virtualc64'
        self.assertEqual(self.git('-C', str(core), 'init', '--quiet')[0], 0)
        self.assertTrue((core / '.git').exists())
        self.assertEqual(self.git('-C', str(core), 'remote', 'add', 'origin',
                                  'https://github.com/dirkwhoffmann/virtualc64.git')[0], 0)
        self.assertEqual(self.git('-C', str(core), 'cat-file', '-e', REV_A + '^{commit}')[0], 1)
        self.assertEqual(self.git('-C', str(core), 'fetch', '--depth', '1', 'origin', REV_A)[0], 0)
        self.assertEqual(self.git('-C', str(core), 'cat-file', '-e', REV_A + '^{commit}')[0], 0)
        self.assertEqual(self.git('-C', str(core), 'update-ref', '--no-deref', 'HEAD', REV_A)[0], 0)
        self.assertEqual(self.git('-C', str(core), 'update-ref', '--no-deref', 'HEAD', REV_A)[0], 0)
        self.assertEqual(len(self.downloads), 1)
        code, data = self.git_bytes('-c', 'core.autocrlf=false', '-C', str(core), 'archive', '--format=tar', REV_A, 'VCCore')
        self.assertEqual(code, 0)
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            files = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
        self.assertEqual(files, {'VCCore/a.cpp': b'int a;\n', 'VCCore/sub/b.h': b'#pragma once\n'})
        with self.assertRaises(GitFrontError):
            self.git_bytes('-C', str(core), 'archive', '--format=zip', REV_A)
        with self.assertRaises(GitFrontError):
            self.git('-C', str(core), 'remote', 'add', 'origin', 'https://github.com/dirkwhoffmann/virtualc64.git')

    def test_with_git_on_the_computer_init_is_git_s_and_options_are_passed_on(self):
        real = self.base / 'real'
        (real / '.git').mkdir(parents=True)
        (real / '.git' / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
        with patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': '/usr/bin/git'}), \
                patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            self.git('-C', str(self.base / 'new'), 'init', '--quiet')
            self.git('-c', 'core.autocrlf=false', '-C', str(real), 'archive', '--format=tar', REV_A, 'VCCore')
        self.assertEqual(handed.call_args_list[0].args[:1], (['init', '--quiet'],))
        self.assertFalse((self.base / 'new' / '.git' / anvil_git.STATE).exists())
        self.assertEqual(handed.call_args_list[1].args, (['archive', '--format=tar', REV_A, 'VCCore'], real, ['core.autocrlf=false']))

    def test_a_revision_not_recorded_goes_to_the_system_git_when_there_is_one(self):
        """A pin moved before the sources file was written again: git takes the checkout over instead of « install git »."""
        self.publish('owner/engine', REV_A, {'a.c': b'1\n'})
        self.git('clone', 'https://github.com/owner/engine.git', 'engine')
        engine = self.base / 'engine'
        self.git('-C', str(engine), 'checkout', REV_A)
        with self.assertRaises(GitFrontError):                   # no git: refused, nothing changed
            self.git('-C', str(engine), 'checkout', REV_B)
        self.assertEqual((engine / 'a.c').read_bytes(), b'1\n')
        with patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': '/usr/bin/git'}), \
                patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            self.assertEqual(self.git('-c', 'x.y=z', '-C', str(engine), 'checkout', '--detach', REV_B)[0], 0)
            self.git('clone', '--branch', 'v9', 'https://github.com/owner/engine.git', 'other')
        commands = [call.args[0] for call in handed.call_args_list]
        self.assertEqual(commands, [['init', '--quiet'], ['remote', 'add', 'origin', 'https://github.com/owner/engine.git'],
                                    ['fetch', '--depth', '1', 'origin', REV_B], ['checkout', '--detach', REV_B],
                                    ['clone', '--branch', 'v9', 'https://github.com/owner/engine.git', 'other']])
        self.assertTrue(all(call.args[2] == ['x.y=z'] for call in handed.call_args_list[:4]))
        self.assertEqual(list(engine.iterdir()), [])             # the front's files and state went: git's repository now
        self.assertFalse((self.base / 'other').exists())

    def test_describe_answers_what_git_said_of_the_commit_and_nothing_else(self):
        self.publish('libsdl-org/SDL', REV_A, {'CMakeLists.txt': b'project(SDL2)\n'})
        self.sources['sources'][f'libsdl-org/SDL@{REV_A}']['describe'] = 'release-2.32.10-0-g5d2495703'
        self.git('clone', 'https://github.com/libsdl-org/SDL.git', 'SDL')
        sdl = self.base / 'SDL'
        self.git('-C', str(sdl), 'checkout', '--detach', REV_A)
        self.assertEqual(self.git('describe', '--always', '--tags', '--long', cwd=sdl)[1], 'release-2.32.10-0-g5d2495703\n')
        with self.assertRaises(GitFrontError):
            self.git('describe', '--tags', cwd=sdl)
        # Never handed to a system git from a front checkout (it would describe the repository above the folder).
        with patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': '/usr/bin/git'}), \
                patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            with self.assertRaises(GitFrontError):
                self.git('log', '-1', cwd=sdl)
        handed.assert_not_called()

    def test_a_revision_nobody_pinned_and_a_wrong_tree_are_refused_and_change_nothing(self):
        self.publish('owner/engine', REV_A, {'a.c': b'1\n'})
        self.publish('owner/engine', REV_B, {'a.c': b'2\n'}, record=False)
        self.git('clone', 'https://github.com/owner/engine', 'engine')
        engine = self.base / 'engine'
        self.git('-C', str(engine), 'checkout', REV_A)
        with self.assertRaises(GitFrontError):
            self.git('-C', str(engine), 'fetch', 'origin', REV_B)
        # The record says one tree, the archive gives another (a tampered or changed archive): refused.
        self.sources['sources'][f'owner/engine@{REV_B}'] = dict(self.sources['sources'][f'owner/engine@{REV_A}'])
        with self.assertRaises(GitFrontError) as refused:
            self.git('-C', str(engine), 'checkout', '--detach', REV_B)
        self.assertIn('does not hold the pinned tree', str(refused.exception))
        self.assertEqual((engine / 'a.c').read_bytes(), b'1\n')
        self.assertEqual(self.git('-C', str(engine), 'rev-parse', 'HEAD')[1].strip(), REV_A)

    def test_a_new_pin_replaces_the_whole_tree(self):
        self.publish('owner/engine', REV_A, {'old.c': b'1\n', 'keep.c': b'k\n'})
        self.publish('owner/engine', REV_B, {'keep.c': b'k2\n'})
        self.git('clone', '--no-checkout', 'https://github.com/owner/engine', 'engine')
        engine = self.base / 'engine'
        self.git('-C', str(engine), 'checkout', '--detach', REV_A)
        self.git('-C', str(engine), 'checkout', '--detach', REV_B)
        self.assertFalse((engine / 'old.c').exists())
        self.assertEqual((engine / 'keep.c').read_bytes(), b'k2\n')

    def test_an_unrecorded_submodule_revision_makes_the_submodule_git_s_never_the_parent(self):
        """A nested submodule at a revision the sources file lacks: its own folder and remote go to git; the parent keeps
        its files and its front state."""
        inner = [{'path': 'deep', 'url': 'https://github.com/owner/deep.git', 'revision': REV_B}]
        self.publish('owner/deep', REV_B, {'deep.h': b'#define D 1\n'}, record=False)
        self.publish('owner/core', REV_SUB, {'core.h': b'#define C 1\n'}, submodules=inner)
        self.publish('owner/engine', REV_A, {'main.c': b'x\n'},
                     submodules=[{'path': 'external/core', 'url': 'https://github.com/owner/core.git', 'revision': REV_SUB}])
        self.git('clone', 'https://github.com/owner/engine.git', 'engine')
        engine = self.base / 'engine'
        self.git('-C', str(engine), 'checkout', '--detach', REV_A)
        with self.assertRaises(GitFrontError):                   # no git: refused
            self.git('submodule', 'update', '--init', '--recursive', cwd=engine)
        deep = engine / 'external/core/deep'
        with patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': '/usr/bin/git'}), \
                patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            self.assertEqual(self.git('submodule', 'update', '--init', '--recursive', cwd=engine)[0], 0)
        self.assertEqual([(call.args[0], call.args[1]) for call in handed.call_args_list],
                         [(['init', '--quiet'], deep), (['remote', 'add', 'origin', 'https://github.com/owner/deep.git'], deep),
                          (['fetch', '--depth', '1', 'origin', REV_B], deep), (['checkout', '--detach', REV_B], deep),
                          (['submodule', 'update', '--init', '--recursive'], deep)])
        self.assertEqual((engine / 'main.c').read_bytes(), b'x\n')
        self.assertEqual((engine / 'external/core/core.h').read_bytes(), b'#define C 1\n')
        self.assertEqual(self.git('-C', str(engine), 'rev-parse', 'HEAD')[1].strip(), REV_A)
        (deep / '.git').mkdir(exist_ok=True)
        (deep / '.git' / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')   # git's repository now
        with patch.dict(os.environ, {'RETRO_RECOMP_ANVIL_SYSTEM_GIT': '/usr/bin/git'}), \
                patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            self.git('submodule', 'update', '--init', '--recursive', cwd=engine)
        self.assertEqual({call.args[1] for call in handed.call_args_list}, {deep})
        self.assertNotIn(['init', '--quiet'], [call.args[0] for call in handed.call_args_list])

    def test_submodules_relative_urls_recursion_and_ls_tree(self):
        inner = [{'path': 'deep', 'url': 'https://github.com/owner/deep.git', 'revision': REV_B}]
        self.publish('owner/deep', REV_B, {'deep.h': b'#define D 1\n'})
        self.publish('owner/core', REV_SUB, {'core.h': b'#define C 1\n'}, submodules=inner)
        self.publish('owner/engine', REV_A, {'main.c': b'x\n'},
                     submodules=[{'path': 'external/core', 'url': 'https://github.com/owner/core.git', 'revision': REV_SUB}])
        self.git('clone', 'https://github.com/owner/engine.git', 'engine')
        engine = self.base / 'engine'
        self.git('-C', str(engine), 'checkout', '--detach', REV_A)
        self.assertEqual(self.git('-C', str(engine), 'ls-tree', 'HEAD', 'external/core')[1],
                         f'160000 commit {REV_SUB}\texternal/core\n')
        self.assertEqual(self.git('-C', str(engine), 'ls-tree', 'HEAD', 'main.c')[1], '')
        self.git('-C', str(engine), 'submodule', 'update', '--init', '--depth', '1', 'external/core')
        self.assertTrue((engine / 'external/core/core.h').is_file())
        self.assertFalse((engine / 'external/core/deep/deep.h').exists())
        self.assertEqual(self.git('-C', str(engine / 'external/core'), 'rev-parse', 'HEAD')[1].strip(), REV_SUB)
        self.git('submodule', 'update', '--init', '--recursive', cwd=engine)
        self.assertTrue((engine / 'external/core/deep/deep.h').is_file())
        self.assertEqual(anvil_git.resolve_url('https://github.com/mstan/smsggrecomp.git', '../z80-recomp-core.git'),
                         'https://github.com/mstan/z80-recomp-core.git')

    def test_clone_by_tag_restore_and_clean(self):
        self.publish('scummvm/scummvm', REV_A, {'engine.cpp': b'a\n', 'gui/theme.cpp': b't\n'})
        self.sources['tags']['scummvm/scummvm@v1'] = REV_A
        self.git('clone', '--depth', '1', '--branch', 'v1', 'https://github.com/scummvm/scummvm.git', 'tree.partial')
        tree = self.base / 'tree.partial'
        self.assertEqual(self.git('-C', str(tree), 'rev-parse', 'HEAD')[1].strip(), REV_A)
        (tree / 'gui/theme.cpp').write_bytes(b'patched\n')
        (tree / 'gui/added.cpp').write_bytes(b'new\n')
        (tree / 'other.txt').write_bytes(b'kept\n')
        self.git('-C', str(tree), 'checkout', '--', '.')
        self.git('-C', str(tree), 'clean', '-fdq', '--', 'gui')
        self.assertEqual((tree / 'gui/theme.cpp').read_bytes(), b't\n')
        self.assertFalse((tree / 'gui/added.cpp').exists())
        self.assertTrue((tree / 'other.txt').exists())                 # outside the folders named
        with self.assertRaises(GitFrontError):
            self.git('clone', '--branch', 'v2', 'https://github.com/scummvm/scummvm.git', 'other')

    # -- git apply ----------------------------------------------------------------------------------------------------
    def test_the_saturn_s_engine_is_exported_and_patched_as_its_module_asks(self):
        """`archive`, `ls-tree -r <commit>` in the checkout and in each submodule, then `apply` in a folder that is no checkout: the commands of
        saturn_engine themselves (until 1.20.0 every Saturn conversion stopped at the second one on Linux)."""
        from retrorecomp import saturn_engine
        self.publish('owner/core', REV_SUB, {'core.h': b'#define C 1\n'})
        self.publish('owner/engine', REV_A, {'src/main.c': b'one\ntwo\n'},
                     submodules=[{'path': 'z/core', 'url': 'https://github.com/owner/core.git', 'revision': REV_SUB}])
        self.git('clone', 'https://github.com/owner/engine.git', 'engine')
        self.git('-C', str(self.base / 'engine'), 'checkout', '--detach', REV_A)
        self.git('submodule', 'update', '--init', '--recursive', cwd=self.base / 'engine')
        change = self.base / 'one.patch'
        change.write_bytes(b'diff --git a/main.c b/main.c\n--- a/main.c\n+++ b/main.c\n@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n')

        def front(command, cwd=None, text=False, check=False, **_):
            self.assertEqual(command[0], 'git')
            raw = io.BytesIO()
            out = io.TextIOWrapper(raw, encoding='utf-8', newline='')
            try:
                code, error = run([str(word) for word in command[1:]], cwd=cwd or self.base, out=out, sources=self.sources), ''
            except GitFrontError as refused:
                code, error = refused.code, str(refused)
            out.flush()
            if check and code:
                raise subprocess.CalledProcessError(code, command, stderr=error)
            return subprocess.CompletedProcess(command, code, raw.getvalue().decode() if text else raw.getvalue(), error if text else error.encode())

        staged = self.base / 'staged'
        staged.mkdir()
        with patch.object(saturn_engine.subprocess, 'run', side_effect=front):
            saturn_engine.export(self.base / 'engine', REV_A, staged)
            self.assertEqual((staged / 'z/core/core.h').read_bytes(), b'#define C 1\n')
            saturn_engine._apply(staged, change, 'src')
            self.assertEqual((staged / 'src/main.c').read_bytes(), b'one\nTWO\n')
            with self.assertRaises(saturn_engine.EngineError):                  # a patch that does not apply is still said
                saturn_engine._apply(staged, change, 'src')
        with self.assertRaises(GitFrontError):
            self.git('-C', str(self.base / 'engine'), 'ls-tree', '-r', REV_B)       # another commit than the one there

    def test_apply_text_patches_all_or_nothing(self):
        (self.base / 'a.c').write_bytes(b'one\ntwo\nthree\nfour\n')
        (self.base / '.git').mkdir()
        (self.base / '.git' / anvil_git.STATE).write_text('{}', encoding='utf-8')
        patch_text = (b'diff --git a/a.c b/a.c\nindex 1..2 100644\n--- a/a.c\n+++ b/a.c\n@@ -2,3 +2,4 @@\n two\n-three\n'
                      b'+THREE\n+3.5\n four\n'
                      b'diff --git a/new.h b/new.h\nnew file mode 100644\nindex 0..1\n--- /dev/null\n+++ b/new.h\n'
                      b'@@ -0,0 +1,2 @@\n+#pragma once\n+int x;\n\\ No newline at end of file\n')
        (self.base / 'one.patch').write_bytes(patch_text)
        self.assertEqual(self.git('apply', '--whitespace=nowarn', str(self.base / 'one.patch'))[0], 0)
        self.assertEqual((self.base / 'a.c').read_bytes(), b'one\ntwo\nTHREE\n3.5\nfour\n')
        self.assertEqual((self.base / 'new.h').read_bytes(), b'#pragma once\nint x;')
        bad = (b'diff --git a/a.c b/a.c\n--- a/a.c\n+++ b/a.c\n@@ -1,1 +1,1 @@\n-one\n+ONE\n'
               b'diff --git a/b.c b/b.c\n--- a/b.c\n+++ b/b.c\n@@ -1,1 +1,1 @@\n-missing\n+x\n')
        (self.base / 'bad.patch').write_bytes(bad)
        (self.base / 'b.c').write_bytes(b'other\n')
        with self.assertRaises(GitFrontError):
            self.git('apply', str(self.base / 'bad.patch'))
        self.assertTrue((self.base / 'a.c').read_bytes().startswith(b'one\n'))   # the first file was not written either

    def test_apply_finds_a_hunk_moved_by_a_few_lines_but_keeps_git_s_start_and_end_rules(self):
        """As git's apply.c (match_beginning, match_end): a hunk is found a few lines away, except one at line 1, which must match
        at the start of the file, and one with no context after its last change, which must match at its end
        (tools/retro_anvil_apply_check.py compares these with git itself)."""
        (self.base / '.git').mkdir()
        (self.base / '.git' / anvil_git.STATE).write_text('{}', encoding='utf-8')
        (self.base / 'f.c').write_bytes(b'extra\nextra\nalpha\nbeta\ngamma\n')
        (self.base / 'p.patch').write_bytes(b'diff --git a/f.c b/f.c\n--- a/f.c\n+++ b/f.c\n@@ -2,3 +2,3 @@\n alpha\n-beta\n+BETA\n'
                                            b' gamma\n')
        self.git('apply', str(self.base / 'p.patch'))
        self.assertEqual((self.base / 'f.c').read_bytes(), b'extra\nextra\nalpha\nBETA\ngamma\n')
        (self.base / 'q.patch').write_bytes(b'diff --git a/f.c b/f.c\n--- a/f.c\n+++ b/f.c\n@@ -1,2 +1,2 @@\n alpha\n-BETA\n+B\n'
                                            b' gamma\n')
        with self.assertRaises(GitFrontError):                      # at line 1, so at the start of the file: not there
            self.git('apply', str(self.base / 'q.patch'))
        (self.base / 'r.patch').write_bytes(b'diff --git a/f.c b/f.c\n--- a/f.c\n+++ b/f.c\n@@ -3,2 +3,2 @@\n extra\n-alpha\n+A\n')
        with self.assertRaises(GitFrontError):                      # no context after the change, so at the end: not there
            self.git('apply', str(self.base / 'r.patch'))
        (self.base / 'sub').mkdir()
        (self.base / 'sub' / 'g.c').write_bytes(b'one\ntwo\n')
        (self.base / 's.patch').write_bytes(b'diff --git a/g.c b/g.c\n--- a/g.c\n+++ b/g.c\n@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n')
        self.git('apply', '--directory=sub', str(self.base / 's.patch'))              # git's --directory (the Saturn's series)
        self.assertEqual((self.base / 'sub' / 'g.c').read_bytes(), b'one\nTWO\n')

    def test_a_patch_path_outside_the_tree_is_refused(self):
        (self.base / '.git').mkdir()
        (self.base / '.git' / anvil_git.STATE).write_text('{}', encoding='utf-8')
        (self.base / 'p.patch').write_bytes(b'diff --git a/../x.c b/../x.c\nnew file mode 100644\n--- /dev/null\n+++ b/../x.c\n'
                                            b'@@ -0,0 +1,1 @@\n+x\n')
        with self.assertRaises(GitFrontError):
            self.git('apply', str(self.base / 'p.patch'))
        self.assertFalse((self.base.parent / 'x.c').exists())

    # -- what the front does not do -------------------------------------------------------------------------------------
    def test_other_commands_and_other_hosts_need_the_systems_git(self):
        with self.assertRaises(GitFrontError):
            self.git('describe', '--tags')
        with self.assertRaises(GitFrontError):
            self.git('clone', 'https://gitlab.com/owner/engine.git', 'x')
        real = self.base / 'real'
        (real / '.git').mkdir(parents=True)
        (real / '.git' / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
        with patch.object(anvil_git, 'hand_over', return_value=0) as handed:
            self.git('-C', str(real), 'rev-parse', 'HEAD')
        handed.assert_called_once()
        self.assertEqual(handed.call_args.args[0], ['rev-parse', 'HEAD'])


class DownloadTests(unittest.TestCase):
    """The git front's own process: the system's certificates found as the converter finds them, and a cap on what it
    downloads."""

    def test_the_front_s_downloads_find_the_system_s_certificates_and_a_bad_size_is_refused(self):
        from retrorecomp import tls_roots

        class Response(io.BytesIO):
            headers = {'Content-Length': 'twelve'}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with tempfile.TemporaryDirectory() as folder, patch.object(tls_roots, 'ensure') as ensured, \
                patch('urllib.request.urlopen', return_value=Response(b'x')):
            with self.assertRaises(GitFrontError):                      # a size that is no number: refused cleanly
                anvil_git.fetch_archive('https://codeload.github.com/o/r/tar.gz/x', Path(folder) / 'a.tar.gz')
        ensured.assert_called_once_with()
        with patch.object(tls_roots, 'ensure') as ensured, patch('sys.stdout', io.StringIO()):
            anvil_git.main(['--version'])
        ensured.assert_not_called()                                      # only a download needs them

    def test_an_archive_above_the_cap_is_refused_and_nothing_is_kept(self):
        class Response(io.BytesIO):
            def __init__(self, data, announced=None):
                super().__init__(data)
                self.headers = {'Content-Length': str(len(data) if announced is None else announced)}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'a.tar.gz'
            for response in (Response(b'x' * 10, announced=5000), Response(b'x' * 5000, announced=0)):
                with patch('urllib.request.urlopen', return_value=response):
                    with self.assertRaises(GitFrontError):
                        anvil_git.fetch_archive('https://codeload.github.com/o/r/tar.gz/x', target, limit=1000)
                self.assertFalse(target.exists())
            with patch('urllib.request.urlopen', return_value=Response(b'y' * 900)):
                anvil_git.fetch_archive('https://codeload.github.com/o/r/tar.gz/x', target, limit=1000)
            self.assertEqual(target.read_bytes(), b'y' * 900)


class PinnedSourcesTests(unittest.TestCase):
    def setUp(self):
        self.sources = anvil_git.load_sources()

    def test_every_pinned_checkout_and_its_direct_submodules_are_recorded(self):
        """A pin that moves needs `tools/retro_anvil_sources.py` again, or a computer without git cannot convert."""
        missing = []
        for upstream in upstreams.all_upstreams():
            revision = upstreams.read_pin(upstream.pin) or ''
            if not upstream.checkout or not re.fullmatch(r'[0-9a-f]{40}', revision):
                continue
            entry = self.sources['sources'].get(f'{upstream.repo}@{revision}')
            if entry is None:
                missing.append(f'{upstream.repo}@{revision[:12]}')
                continue
            for module in entry['submodules']:
                repo = anvil_git.github_repo(module['url'])
                if repo and f'{repo}@{module["revision"]}' not in self.sources['sources']:
                    missing.append(f'{upstream.repo}: {module["path"]} {repo}@{module["revision"][:12]}')
        self.assertEqual(missing, [])

    def test_the_submodules_the_engines_initialise_by_name_are_recorded(self):
        """The Mega-CD and the Game Boy Advance initialise named submodules only (nested ones of the Mega-CD's Genesis engine,
        such as rbengine or the shared cores, are never initialised, and need no record)."""
        from retrorecomp import gba_engine, megacd_engine
        recorded = {key.split('@', 1)[1] for key in self.sources['sources']}
        wanted = [row[3] for row in megacd_engine.SUBMODULES] + [revision for _path, revision in gba_engine.SUBMODULES]
        self.assertEqual([revision for revision in wanted if revision not in recorded], [])

    def test_sdl_has_the_description_its_library_carries(self):
        from retrorecomp import core
        entry = self.sources['sources'][f'libsdl-org/SDL@{core.SDL_REV}']
        self.assertEqual(entry['describe'], 'release-2.32.10-0-g5d2495703')

    def test_the_tags_scummvm_clones_are_recorded(self):
        from retrorecomp import scummvm_build as scummvm
        for url, tag, revision in ((scummvm.SCUMMVM_URL, scummvm.SCUMMVM_TAG, scummvm.SCUMMVM_REV),
                                   (scummvm.FREETYPE_URL, scummvm.FREETYPE_TAG, scummvm.FREETYPE_REV)):
            self.assertEqual(self.sources['tags'].get(f'{anvil_git.github_repo(url)}@{tag}'), revision)


class GitCommandsTests(unittest.TestCase):
    def test_every_git_command_of_the_converter_is_one_the_front_carries_out(self):
        """The front answers a fixed list of commands; a module that starts using another must extend it (or say why)."""
        found = set()
        call = re.compile(r"""(?:\[\s*['"]git['"]\s*,(?:\s*['"]-c['"]\s*,\s*[^,]+,)*(?:\s*['"]-C['"]\s*,\s*[^,]+,)?|\bgit\()"""
                          r"""\s*['"]([a-z][a-z-]*)['"]""")
        for path in (ROOT / 'retrorecomp').rglob('*.py'):
            if path.name in ('anvil_git.py', 'upstreams.py', 'cli_doctor.py'):
                continue                       # the front itself; the registry and doctor read checkouts, never on a player's path
            found |= set(call.findall(path.read_text(encoding='utf-8')))
        self.assertEqual(sorted(found - set(anvil_git.SUPPORTED)), [])


if __name__ == '__main__':
    unittest.main()
