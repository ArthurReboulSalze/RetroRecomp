"""Relative documentation links must point at existing files. No ROM is needed."""
from pathlib import Path
import tempfile
import unittest

import re

from tools.check_doc_links import ROOT, anchors, check_links


class DocLinkTests(unittest.TestCase):
    def test_public_documentation_links_resolve(self):
        report = check_links(ROOT, public=True)
        self.assertGreater(report.files, 10)
        self.assertEqual(report.broken, [])
        self.assertEqual(report.private, [], 'a public page links to a file the public repository does not hold')

    def test_a_link_from_a_public_file_to_a_local_one_fails_the_public_check(self):
        # 4 December 2026: a reader of the public repository cannot open a local document; name it as plain text.
        from unittest import mock
        import contextlib
        import io
        import sys
        import tools.check_doc_links as cdl
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()         # a Windows runner's temporary folder has a short name (RUNNER~1)
            (root / 'docs').mkdir()
            (root / 'README.md').write_text('[public](docs/PUBLIC.md) [local](docs/LOCAL.md)\n', encoding='utf-8')
            (root / 'docs/PUBLIC.md').write_text('# Public\n', encoding='utf-8')
            (root / 'docs/LOCAL.md').write_text('# Local\n', encoding='utf-8')
            with mock.patch.object(cdl, 'markdown_files', lambda root, public: [root / 'README.md']), \
                    mock.patch('tools.prepare_publication.PUBLIC_SET', {'README.md', 'docs/PUBLIC.md'}):
                report = cdl.check_links(root, public=True)
                self.assertEqual((report.broken, report.private), ([], [('README.md', 'docs/LOCAL.md')]))
                with mock.patch.object(sys, 'argv', ['check_doc_links.py', '--root', temp, '--public']), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(cdl.main(), 1)
                self.assertIn('not public: README.md: docs/LOCAL.md', out.getvalue())

    def test_local_documentation_links_resolve(self):
        if not (ROOT / 'docs/PROJECT_STATE.md').exists():
            self.skipTest('local documentation is not present in this checkout')
        report = check_links(ROOT, public=False)
        self.assertEqual(report.broken, [])

    def test_missing_targets_and_html_links_are_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            (root / 'docs/GOOD.md').write_text('# Good\n', encoding='utf-8')
            (root / 'README.md').write_text(
                '[ok](docs/GOOD.md) [anchor](docs/GOOD.md#good) <a href="docs/MISSING.md">x</a>\n'
                '![image](MEDIAS/absent.png) [web](https://example.invalid/page.md) [self](#here)\n# Here\n',
                encoding='utf-8')
            report = check_links(root, public=False)
            self.assertEqual(report.links, 4)
            self.assertEqual(sorted(report.broken),
                             [('README.md', 'MEDIAS/absent.png'), ('README.md', 'docs/MISSING.md')])


    def test_a_dead_anchor_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            (root / 'docs/GOOD.md').write_text('# Good\n```\n# Not a heading\n```\n', encoding='utf-8')
            (root / 'README.md').write_text(
                '[ok](docs/GOOD.md#good) [dead](docs/GOOD.md#gone) [fenced](docs/GOOD.md#not-a-heading) [self](#nowhere)\n'
                '<a href="docs/GOOD.md#lost">x</a> [line](tools/a.py#L3)\n', encoding='utf-8')
            report = check_links(root, public=False)
            self.assertEqual(sorted(report.broken),
                             [('README.md', '#nowhere'), ('README.md', 'docs/GOOD.md#gone'), ('README.md', 'docs/GOOD.md#lost'),
                              ('README.md', 'docs/GOOD.md#not-a-heading'), ('README.md', 'tools/a.py#L3')])

    def test_anchors_are_named_as_github_names_them(self):
        page = ('# A `code` title: (1.8.0)\n## Same\n## Same\n### See [the page](X.md#y), *now*\n<a id="kept"></a>\n'
                '## Exit codes ##\n## Système é_x\n')
        self.assertEqual(anchors(page), {'a-code-title-180', 'same', 'same-1', 'see-the-page-now', 'kept', 'exit-codes', 'système-é_x'})

    def test_find_it_fast_links_to_exact_sections_in_the_readme_and_the_index(self):
        # Arthur, 3 December 2026: the short README lands a reader or an agent on the right table in one click, never on the top of a page.
        for name in ('README.md', 'docs/INDEX.md'):
            text = (ROOT / name).read_text(encoding='utf-8')
            table = text.split('## Find it fast\n', 1)[1].split('\n## ', 1)[0]
            links = [link for row in table.splitlines() if row.startswith('| ') for link in re.findall(r'\]\(([^)]+)\)', row)]
            self.assertGreater(len(links), 12, name)
            # The newest release is the first thing of its page.
            self.assertEqual({link.rsplit('/', 1)[-1] for link in links if '#' not in link}, {'RELEASE_NOTES.md'}, name)


if __name__ == '__main__':
    unittest.main()
