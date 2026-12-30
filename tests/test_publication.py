"""Publication guards use synthetic data; no ROMs or credentials are needed."""
from pathlib import Path
import tempfile
import unittest

from tools.prepare_publication import PUBLIC_FILES, check_public_file, audit_staged


class PublicationTests(unittest.TestCase):
    def test_audit_cli_validates_knowledge_without_cwd_or_pythonpath(self):
        import gzip
        import json
        import subprocess
        import sys

        script = Path(__file__).resolve().parents[1] / 'tools/prepare_publication.py'
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / 'synthetic-public'
            for name in PUBLIC_FILES:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'synthetic public fixture\n')
            knowledge = source / 'assets/compilation-knowledge.json.gz'
            knowledge.write_bytes(gzip.compress(json.dumps({'schema': 1, 'consoles': {}}).encode()))
            (source / 'assets/cover-references.json').write_text(
                json.dumps({'format': 1, 'entries': []}), encoding='utf-8')
            from retrorecomp.neogeo_neofree import ARCHIVE
            from tools.prepare_publication import UPX_SOURCE
            for catalogue in ('assets/neogeo-catalogue.json', 'assets/cps1-catalogue.json', ARCHIVE, UPX_SOURCE[0]):      # checked by their content
                (source / catalogue).write_bytes((script.parents[1] / catalogue).read_bytes())
            report = folder / 'audit.json'
            result = subprocess.run([sys.executable, '-I', str(script), '--source', str(source),
                                     '--report', str(report)], cwd=folder, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(report.read_text())['source']['count'], len(PUBLIC_FILES))

    def test_the_public_list_is_sorted_and_names_no_file_twice(self):
        from tools.prepare_publication import PUBLIC_LIST, public_list_text, read_public_list
        path = Path(__file__).resolve().parents[1] / PUBLIC_LIST
        self.assertEqual(path.read_bytes().decode('utf-8'), public_list_text(path), 'run tools/prepare_publication.py --sort')
        self.assertEqual(read_public_list(path), PUBLIC_FILES)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'list.txt'
            path.write_text('# a note\nb.py\na.py\n\nb.py\n', encoding='utf-8')
            self.assertEqual(read_public_list(path), ('a.py', 'b.py'))
            self.assertEqual(public_list_text(path), '# a note\na.py\nb.py\n')

    def test_every_public_module_is_frozen_by_both_packaging_scripts(self):
        from tools.prepare_publication import PUBLIC_MODULES, RUNTIME_MODULES, write_module_hook
        expected = {name[:-3].replace('/', '.').removesuffix('.__init__') for name in PUBLIC_FILES
                    if name.startswith('retrorecomp/') and name.endswith('.py')}
        self.assertEqual(set(PUBLIC_MODULES), expected)
        self.assertIn('retrorecomp.cps1_codegen', PUBLIC_MODULES)
        with tempfile.TemporaryDirectory() as temp:
            hook = write_module_hook(Path(temp))
            namespace = {}
            exec(hook.read_text(encoding='utf-8'), namespace)
            self.assertEqual(namespace['hiddenimports'], list(PUBLIC_MODULES) + list(RUNTIME_MODULES))
            # The window is the Rust program: Pillow's Tk bridge is no longer frozen in.
            self.assertNotIn('PIL._tkinter_finder', namespace['hiddenimports'])
        tools = Path(__file__).resolve().parents[1] / 'tools'
        self.assertIn('write_module_hook', (tools / 'package.ps1').read_text(encoding='utf-8'))
        self.assertIn('write_module_hook(hooks)', (tools / 'package_linux.py').read_text(encoding='utf-8'))

    def test_every_module_of_the_window_is_public(self):
        # a `mod x;` of the window without its file in the public snapshot breaks the public CI's cargo build (review, 21 Dec 2026)
        import re
        main = Path(__file__).resolve().parents[1] / 'gui/src/main.rs'
        modules = re.findall(r'^\s*(?:pub(?:\(crate\))?\s+)?mod\s+(\w+)\s*;', main.read_text(encoding='utf-8'), re.M)
        self.assertTrue(modules)
        self.assertEqual([name for name in modules if f'gui/src/{name}.rs' not in PUBLIC_FILES], [])
        # the parts of the app, one folder down (30 December 2026)
        parts = re.findall(r'^mod\s+(\w+);', main.with_name('app.rs').read_text(encoding='utf-8'), re.M)
        self.assertIn('answers', parts)
        self.assertEqual([name for name in parts if not {f'gui/src/app/{name}.rs', f'gui/src/{name}.rs'} & set(PUBLIC_FILES)], [])

    def test_game_files_and_private_histories_are_not_public(self):
        for name in ("ROMS/game.sms", "ROMS/game.neo", "assets/cartridge.pack", "boxart/game.png", "Export/game.exe",
                     "profiles/12345678.manifest", "docs/PROJECT_STATE.md",
                     ".env", "MEDIAS/extra.png"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_public_file(name, b"synthetic private fixture")

    def test_only_approved_branding_is_allowed(self):
        check_public_file("MEDIAS/RetroRecomp_ban.png", b"synthetic banner")
        check_public_file("MEDIAS/TAG_SHOOTING.png", b"synthetic tag")
        check_public_file("assets/tag-shooting.png", b"synthetic tag")
        with self.assertRaises(ValueError):
            check_public_file("assets/Retro-Recomp-logo.png", b"stale image")

    def test_secrets_are_rejected_without_echoing_the_value(self):
        fake = "gh" + "p_" + "x" * 36
        with self.assertRaises(ValueError) as error:
            check_public_file("README.md", fake.encode())
        self.assertNotIn(fake, str(error.exception))

    def test_personal_paths_are_rejected(self):
        drive = "D:/"
        network = "\\\\" + ".".join(("10", "0", "0", "1")) + "\\synthetic"
        for text in (drive + "Users/synthetic/cache", drive + "Projects/synthetic/build",
                     network):
            with self.subTest(text=text), self.assertRaises(ValueError):
                check_public_file("README.md", text.encode())

    def test_git_index_audit_reads_staged_not_working_tree(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            git("init", "-q")
            path = root / "README.md"
            path.write_text("sk-" + "x" * 36, encoding="utf-8")
            git("add", "README.md")
            path.write_text("clean working tree", encoding="utf-8")
            with self.assertRaises(ValueError):
                audit_staged(root)
            git("add", "README.md")
            self.assertEqual(audit_staged(root)["staged_count"], 1)


if __name__ == "__main__":
    unittest.main()
