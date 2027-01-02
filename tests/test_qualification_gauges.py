"""The gauges and the symbol matrix of docs/QUALIFICATION.md are written from the matrix in letters, never by hand."""
from html import escape
import re
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))
sys.path.insert(0, str(REPO))

import qualification_gauges as qg  # noqa: E402
from retrorecomp.systems import ALL_PROFILES  # noqa: E402
from tests.test_machine_registry import _qualification_matrix  # noqa: E402


def _page() -> str:
    return qg.PAGE.read_text(encoding='utf-8')


# The matrix and its gauges cover the recompiled machines; an emulated one (registry.emulated) is a category apart.
RECOMPILED = [profile for profile in ALL_PROFILES if not getattr(profile, 'emulated', '')]

class GaugeArithmeticTests(unittest.TestCase):
    def test_met_counts_one_partial_a_half_unknown_and_no_zero_and_not_applicable_leaves_the_count(self):
        row = qg.gauge(list('YYPP?N-'))
        self.assertEqual(row['applicable'], 6)
        self.assertEqual(row['percent'], 50)   # (2 + 1) / 6
        self.assertEqual(row['bar'], '█████░░░░░')
        self.assertEqual(qg.gauge(list('YYYY'))['percent'], 100)
        self.assertEqual(qg.gauge(list('YYYY'))['bar'], '██████████')
        self.assertEqual(qg.gauge(list('?N'))['percent'], 0)
        self.assertEqual(qg.gauge(list('---'))['percent'], 0)

    def test_rounding_is_half_up_to_the_unit(self):
        # 5 met and 9 partial of 15 applicable: 63.33 -> 63; 1 met and 1 partial of 4: 37.5 -> 38
        self.assertEqual(qg.gauge(list('YYYYY' + 'P' * 9 + '?' + '-'))['percent'], 63)
        self.assertEqual(qg.gauge(list('YP??'))['percent'], 38)

    def test_the_bar_has_ten_cells(self):
        for letters in ('Y', 'P', 'YP', 'YYP?', '?'):
            self.assertEqual(len(qg.gauge(list(letters))['bar']), qg.CELLS)


class PageTests(unittest.TestCase):
    def test_the_block_agrees_with_the_matrix(self):
        text = _page()
        self.assertEqual(qg.current_block(text), qg.render(text),
                         'run python tools/qualification_gauges.py --write')

    def test_rewriting_changes_nothing_when_the_page_is_in_agreement(self):
        text = _page()
        self.assertEqual(qg.rewritten(text), text)

    def test_the_letters_stay_the_source_the_registry_test_reads(self):
        ids, matrix = qg.read_matrix(_page())
        registry = _qualification_matrix()
        self.assertEqual(ids, list(registry))
        for gate, cells in matrix.items():
            for console in ids:
                self.assertEqual(cells[console], registry[console][gate], (gate, console))

    def test_every_cell_has_a_symbol_and_every_gate_a_short_name(self):
        text = _page()
        _, matrix = qg.read_matrix(text)
        names = qg.read_short_names(text)
        self.assertEqual(list(matrix), list(names))
        self.assertEqual(len(matrix), 16)
        for gate, cells in matrix.items():
            self.assertTrue(names[gate], gate)
            self.assertLessEqual(len(names[gate]), 18, gate)
            for console, cell in cells.items():
                self.assertIn(cell, qg.SYMBOLS, (gate, console))

    def test_the_status_column_is_the_registry_status_and_covers_every_console(self):
        rows = qg.gauges(_page())
        self.assertEqual({row['id'] for row in rows}, {profile.id for profile in RECOMPILED})
        for row in rows:
            profile = next(p for p in ALL_PROFILES if p.id == row['id'])
            self.assertEqual((row['name'], row['status']), (profile.name, profile.status))

    def test_the_text_says_what_the_bar_is_not(self):
        block = qg.render(_page())
        self.assertIn('not a quality score', block)
        for measure in ('native code', 'CPU fidelity', 'hardware fidelity', 'gameplay validation', 'physical latency'):
            self.assertIn(measure, block)
        self.assertIn('owner\'s own decision', block)



class TableTests(unittest.TestCase):
    """The coloured table (tools/machine_table.py, Arthur, 28 December 2026) of README.md and of docs/MACHINES.md."""

    @classmethod
    def setUpClass(cls):
        cls.readme = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        cls.page = qg.MACHINES.read_text(encoding='utf-8')
        cls.rows = qg.table_rows(_page())

    def line(self, block, profile, docs):
        return next(row for row in block.splitlines() if f'">{escape(profile.name)}</a>' in row and f'href="{docs}' in row)

    def test_both_pages_name_every_machine_with_its_status_and_its_page(self):
        shown = [profile for profile in ALL_PROFILES if not (profile.developer_only and profile.status == 'experimental')]
        self.assertEqual({row['id'] for row in self.rows}, {profile.id for profile in shown})
        for block, docs, up in ((self.readme, 'docs/', ''), (self.page, '', '../')):
            self.assertEqual(block.count('<tr><td>'), len(shown))
            for profile in shown:
                line = self.line(block, profile, docs)
                self.assertIn(f'<img src="{up}MEDIAS/table/{profile.status}.svg" alt="{profile.status}">', line)
                self.assertTrue((qg.REPO / 'docs' / re.search(r'href="(?:docs/)?([^"]+)"', line)[1]).is_file(), line)

    def test_a_machine_has_its_percentage_and_the_bar_of_that_percentage(self):
        for row in qg.gauges(_page()):
            profile = next(p for p in ALL_PROFILES if p.id == row['id'])
            line = self.line(self.readme, profile, 'docs/')
            if profile.status == 'supported':
                self.assertIn(f'bar-{row["percent"]}.svg" alt="">&nbsp;&nbsp;<b>{row["percent"]}&nbsp;%</b>', line)
            else:
                self.assertNotIn('bar-', line)
        for profile in ALL_PROFILES:
            if getattr(profile, 'emulated', '') and not (profile.developer_only and profile.status == 'experimental'):
                line = self.line(self.readme, profile, 'docs/')
                self.assertIn('0&nbsp;% native&nbsp;code', line)
                self.assertNotIn('bar-', line)

    def test_the_families_stand_in_their_order(self):
        found = re.findall(r'^### (.*)$', self.readme, re.M)
        self.assertEqual(found, ['Home consoles', 'Handhelds', 'Arcade', 'Computers', 'Emulated'])
        self.assertLess(self.readme.index('### Arcade'), self.readme.index('>Capcom CPS-1<'))
        self.assertLess(self.readme.index('>Capcom CPS-1<'), self.readme.index('### Computers'))

    def test_the_asterisk_marks_the_machines_on_an_emulator_core_and_is_explained(self):
        marked = {row['id'] for row in self.rows if '</a>&nbsp;*' in self.line(self.readme, next(p for p in ALL_PROFILES if p.id == row['id']), 'docs/')}
        self.assertEqual(marked, set(qg.EMULATOR_CORE + qg.EXPERIMENTAL_ON_CORE))
        self.assertIn('not fully recompiled', self.readme)
        self.assertIn(qg.EMULATOR_CORE_NOTE.replace('](docs/', ']('), self.page)
        for word in ('PlayStation', 'Nintendo 64', 'Atari ST', 'Amiga', 'not fully recompiled'):
            self.assertIn(word, qg.EMULATOR_CORE_NOTE)

    def test_the_multiplayer_column_comes_from_the_profiles(self):
        facts = qg.multiplayer_facts()
        self.assertEqual((facts['psx'], facts['md']), ('Standard synchronised', 'Advanced rollback'))
        for profile in ALL_PROFILES:
            if profile.developer_only and profile.status == 'experimental':
                continue
            line = self.line(self.readme, profile, 'docs/')
            word = '' if not profile.netplay_session else 'Advanced' if profile.netplay_rollback else 'Standard'
            self.assertEqual([kind for kind in ('Advanced', 'Standard') if kind in line], [word] if word else [], profile.id)
            self.assertEqual('link&nbsp;cable' in line, bool(profile.netplay_session and profile.netplay_link_seats))

    def test_the_times_come_from_the_performance_page_and_are_no_latency(self):
        # Arthur, 20 Nov 2026: a CPU time per frame per machine and system, never a latency.
        newest = {}
        for row in qg.performance_rows():
            key = row['id'], row['system']
            if key not in newest or qg._version_key(row['version']) > qg._version_key(newest[key]['version']):
                newest[key] = row
        for profile in ALL_PROFILES:
            if profile.developer_only and profile.status == 'experimental':
                continue
            cells = re.findall(r'<td align="right">([^<]*)</td>', self.line(self.readme, profile, 'docs/'))
            wanted = [f"{newest[profile.id, system]['median']:.2f}&nbsp;ms" if (profile.id, system) in newest else '–' for system in ('Windows', 'Linux')]
            self.assertEqual(cells, wanted, profile.id)
        self.assertIn('not latency', self.readme)
        self.assertIn(qg.performance_note().replace('](docs/', ']('), self.page)
        self.assertNotIn('response time', self.readme)

    def test_the_words_say_what_the_bar_is_not(self):
        self.assertIn('not a quality score', self.readme)
        self.assertIn('docs/MACHINES.md#how-to-read-it', self.readme)
        self.assertIn('\n## How to read it\n', self.page)
        for word in ('not a quality score', 'native code', 'fidelity', 'gameplay validation', 'physical latency', "own decision", qg.ANCHOR.removeprefix('docs/')):
            self.assertIn(word, self.page)

    def test_the_pictures_are_the_ones_the_table_shows_and_are_public(self):
        self.assertEqual(qg.machine_table.stale_pictures(self.rows), [], 'run python tools/qualification_gauges.py --write')
        shown = set(re.findall(r'src="MEDIAS/table/([^"]+)"', self.readme))
        self.assertEqual(shown, set(qg.machine_table.pictures(self.rows)))
        for svg in qg.machine_table.pictures(self.rows).values():
            ElementTree.fromstring(svg)

    def test_a_bar_is_as_long_and_of_the_colour_of_its_percentage(self):
        table = qg.machine_table
        self.assertEqual([table.colour(value) for value in (97, 95, 94, 90, 89, 10)], [table.GREEN] * 2 + [table.LIGHT] * 2 + [table.AMBER] * 2)
        widths = [int(re.findall(r'<rect width="(\d+)"', table.bar(value))[-1]) for value in (25, 50, 100)]
        self.assertEqual(widths, [table.BAR // 4, table.BAR // 2, table.BAR])
        self.assertEqual(table.bar(0).count('<rect'), 1)

    def test_the_check_command_succeeds_and_fails_on_a_drifted_page(self):
        self.assertEqual(qg.main(['--check']), 0)
        readme = qg.README.read_text(encoding='utf-8')
        drifted = re.sub(r'<b>(\d+)&nbsp;%</b>', lambda match: f'<b>{(int(match[1]) + 1) % 100}&nbsp;%</b>', readme, count=1)
        self.assertNotEqual(drifted, readme)
        self.assertFalse(qg.readme_in_agreement(drifted, _page()))
        with patch.object(qg, '_machines_text', return_value=self.page + 'x'), redirect_stdout(StringIO()) as said:
            self.assertEqual(qg.main(['--check']), 1)
        self.assertIn('docs/MACHINES.md', said.getvalue())


class MachineCountTests(unittest.TestCase):
    """The number of machines of the public pages: the supported ones that are statically recompiled (Arthur, 4 December 2026)."""

    def test_the_pages_give_the_registrys_number(self):
        for name in {name for name, _ in qg.COUNTED}:
            page = (qg.REPO / name).read_text(encoding='utf-8')
            self.assertEqual(qg.counted(name, page), page, f'{name}: run python tools/qualification_gauges.py --write')

    def test_the_emulator_cores_and_the_emulated_categories_are_left_out(self):
        supported = {profile.id for profile in RECOMPILED if profile.status == 'supported'}
        self.assertLessEqual(set(qg.EMULATOR_CORE), supported)
        self.assertEqual(qg.recompiled_count(), len(supported) - len(qg.EMULATOR_CORE))
        # The pages say « eight more » beside the number.
        self.assertEqual(len(qg.EMULATOR_CORE), 8)

    def test_every_sentence_is_rewritten_and_a_lost_one_is_refused(self):
        number = str(qg.recompiled_count())
        text = 'Static recompiler for 1 retro machines badge/recompiled_machines-1-6 alt="1 statically recompiled machines" 1 machines are statically recompiled'
        self.assertEqual(qg.counted('README.md', text), text.replace('1', number))
        with self.assertRaises(ValueError):
            qg.counted('docs/INDEX.md', 'Thirty-three machines are covered today')


class ReadmeTests(unittest.TestCase):
    def test_the_readme_block_agrees_with_the_matrix(self):
        readme = qg.README.read_text(encoding='utf-8')
        self.assertTrue(qg.readme_in_agreement(readme, _page()), 'run python tools/qualification_gauges.py --write')
        self.assertEqual(qg.rewritten(readme, True, _page()), readme)

    def test_the_change_is_against_the_previous_version_timed_the_same_day(self):
        page = '\n'.join([qg.PERFORMANCE_HEADER, '|' + '---|' * 9,
                          '| md | Mega Drive | Windows | Sonic 2 | 2.0000 | 1 % | 3 x 240 | 1.8.0 | 2026-11-20 |',
                          '| md | Mega Drive | Windows | Sonic 2 | 2.2000 | 1 % | 3 x 240 | 1.10.0 | 2026-12-01 |',
                          '| md | Mega Drive | Windows | Sonic 2 | 1.8000 | 1 % | 3 x 240 | 1.9.0 (main abc) | 2026-12-01 |',
                          '| nes | NES | Windows | Metroid | 2.0000 | 1 % | 3 x 240 | 1.9.0 | 2026-11-20 |',
                          '| nes | NES | Windows | Metroid | 1.5000 | 1 % | 3 x 240 | 1.10.0 | 2026-12-01 |',
                          '| md | Mega Drive | Linux | Sonic 2 | 2.0500 | 1 % | 3 x 240 | 1.9.0 | 2026-11-20 |',
                          '| sms | Master System | Windows | Sonic | 0.8600 | 1 % | 3 x 240 | 1.9.0 | 2026-11-20 |', ''])
        facts, pairs = qg.performance_facts(page)
        self.assertEqual(facts['md'], '[Win 2.20 ms (+22 %) · Linux 2.05 ms](docs/PERFORMANCE.md#the-figures)')
        self.assertEqual(facts['sms'], '[Win 0.86 ms](docs/PERFORMANCE.md#the-figures)')
        self.assertEqual(facts['nes'], '[Win 1.50 ms](docs/PERFORMANCE.md#the-figures)', 'two days are not compared')
        self.assertEqual(pairs, {('1.10.0', '1.9.0')})

    def test_another_game_or_another_bios_is_not_compared(self):
        row = '| psx | PlayStation | Windows | {} | {} | 1 % | 5 x 240 | {} | 2026-12-14 |'
        page = [qg.PERFORMANCE_HEADER, '|' + '---|' * 9, row.format('Ape Escape', '3.4159', '1.12.1')]
        same = qg.performance_facts('\n'.join([*page, row.format('Ape Escape', '4.1797', '1.15.0'), '']))[0]['psx']
        other = qg.performance_facts('\n'.join([*page, row.format('Ape Escape (free BIOS)', '4.1797', '1.15.0'), '']))[0]['psx']
        self.assertIn('(+22 %)', same)
        self.assertEqual(other, '[Win 4.18 ms](docs/PERFORMANCE.md#the-figures)')

    def test_a_remark_leaves_with_the_version_it_speaks_of(self):
        head = [qg.PERFORMANCE_HEADER, '|' + '---|' * 9]
        row = '| psx | PlayStation | Windows | Ape Escape | 4.0000 | 1 % | 3 x 240 | {} | 2026-12-14 |'
        remark = ' ' + qg.PERFORMANCE_REMARKS['psx', '1.15.0']
        self.assertEqual(qg.performance_remarks('\n'.join([*head, row.format('1.15.0 (main abc)'), ''])), remark)
        self.assertEqual(qg.performance_remarks('\n'.join([*head, row.format('1.15.0'), row.format('1.16.0'), ''])), '')

    def test_one_row_per_machine_system_and_version(self):
        keys = [(row['id'], row['system'], row['version'].split()[0]) for row in qg.performance_rows()]
        self.assertEqual(len(keys), len(set(keys)), 'two rows of one version would be compared with each other')

    def test_every_console_of_the_matrix_has_a_page_that_exists(self):
        page = _page()
        ids, _ = qg.read_matrix(page)
        pages = qg.read_pages(page)
        self.assertEqual(sorted(pages), sorted(ids))
        for name in pages.values():
            self.assertTrue((qg.REPO / 'docs' / name).is_file(), name)

    def test_the_link_of_the_readme_reaches_a_heading_of_the_page(self):
        page = _page()
        self.assertIn('\n### Progress through the qualification list\n', page)
        self.assertTrue(qg.ANCHOR.endswith('#progress-through-the-qualification-list'))



if __name__ == '__main__':
    unittest.main()
