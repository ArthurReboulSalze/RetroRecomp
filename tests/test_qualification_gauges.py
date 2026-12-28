"""The gauges and the symbol matrix of docs/QUALIFICATION.md are written from the matrix in letters, never by hand."""
import sys
import unittest
from pathlib import Path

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

    def test_the_compact_form_has_one_line_per_console_and_says_what_it_is(self):
        text = qg.short(_page())
        rows = [line for line in text.splitlines() if line.startswith('| ') and not line.endswith('** | | | | |')]
        # One line per profile, then one per machine in progress (no profile yet), after the header and its rule (the families'
        # heading rows aside).
        self.assertEqual(len(rows), 2 + len(ALL_PROFILES) + len(qg.COMING_MACHINES))
        self.assertIn('not a quality score', text)
        self.assertIn(qg.ANCHOR, text)

    def test_the_machines_in_progress_are_named_as_such_and_none_is_a_profile(self):
        text = qg.short(_page())
        names = {profile.name.casefold() for profile in ALL_PROFILES}
        self.assertNotIn('Sega Saturn', qg.COMING_MACHINES)          # its experimental profile joined the registry
        # Arthur, 14 December 2026: the Saturn (a profile no installation offers) is in development, with a rough figure; the Commodore 64 joined 1.15.2 as an experimental machine (15 December 2026);
        # Mitchell's board was one on 22 December 2026 and opened the next day.
        unlisted = [profile.name for profile in ALL_PROFILES if profile.developer_only and profile.status == 'experimental']
        waiting = {**dict.fromkeys(unlisted, 'in development'), **qg.COMING_MACHINES}
        self.assertEqual(waiting, {})                                 # the Saturn was the last one; it opened on 26 December 2026
        for name, status in waiting.items():
            line = next(row for row in text.splitlines() if row.startswith(f'| [{name}]('))
            self.assertIn(f' | {status} | ', line)
            self.assertIn('no figure yet' if name in qg.WITHOUT_FIGURE else f'~{qg.COMING_PROGRESS[name]} % †', line)
            self.assertIn(qg.COMING_ANCHOR, line)
        # A machine without a figure is named, and leaves the list when it has one or when it opens.
        self.assertEqual(qg.WITHOUT_FIGURE, set())
        self.assertLessEqual(qg.WITHOUT_FIGURE, set(waiting) - set(qg.COMING_PROGRESS))
        for name in qg.COMING_MACHINES:
            self.assertNotIn(name.casefold(), names, 'a machine with a profile leaves COMING_MACHINES')
        self.assertEqual(qg.COMING_PROGRESS_NOTE in text, any(name in qg.COMING_PROGRESS for name in waiting))
        # Each status a row uses is explained under the table, and only those.
        for status, legend in qg.COMING_LEGEND.items():
            self.assertEqual(legend in text, status in waiting.values(), status)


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
        # The pages say « five more » beside the number.
        self.assertEqual(len(qg.EMULATOR_CORE), 5)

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

    def test_the_readme_names_the_experimental_status_in_clear_and_every_console(self):
        block = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        for profile in RECOMPILED:
            line = next(row for row in block.splitlines() if row.startswith('| [' + profile.name + '](docs/'))
            unlisted = profile.status == 'experimental' and profile.developer_only
            self.assertIn(' in development ' if unlisted else ' ' + profile.status + ' ', line)
        # No machine of the list is experimental since 1.6.9: the status column reads the profile, so a new experimental machine shows up here.
        # A developer-only machine (no installation lists it yet) is « in development »: the Saturn is not in 1.15.0 (Arthur, 14 December 2026).
        self.assertEqual(block.count('| experimental |'),
                         sum(profile.status == 'experimental' and not profile.developer_only for profile in RECOMPILED))

    def test_the_asterisk_marks_the_machines_on_an_emulator_core_and_its_explanation_only(self):
        block = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        rows = [line for line in block.splitlines() if line.startswith('| [')]
        marked = {profile.id for profile in RECOMPILED
                  if next(row for row in rows if row.startswith('| [' + profile.name + '](docs/')).split(' | ')[0].endswith('\\*')}
        self.assertEqual(marked, set(qg.EMULATOR_CORE + qg.EXPERIMENTAL_ON_CORE))
        notes = [line for line in block.splitlines() if line.startswith('\\* ')]
        self.assertEqual(notes, [qg.EMULATOR_CORE_NOTE])
        for word in ('PlayStation', 'Nintendo 64', 'Atari ST', 'Amiga', 'not fully recompiled'):
            self.assertIn(word, notes[0])

    def test_an_emulated_category_has_a_visible_line_without_a_bar(self):
        block = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        emulated = [profile for profile in ALL_PROFILES if getattr(profile, 'emulated', '')]
        self.assertTrue(emulated)
        for profile in emulated:
            page = qg.EMULATED_PAGES[profile.id]
            self.assertTrue((qg.REPO / 'docs' / page).is_file(), page)
            line = next(row for row in block.splitlines() if row.startswith(f'| **[{profile.name}](docs/{page})** |'))
            self.assertIn(f' {profile.status} ', line)
            self.assertIn('0 % native code', line)
            self.assertNotIn('█', line)
            self.assertNotIn('░', line)

    def test_the_multiplayer_column_comes_from_the_profiles(self):
        # Arthur, 20 Nov 2026, then 1 Dec 2026: the README names each machine's multiplayer mode in the site's words, without
        # « supported » (every machine has it); a machine without multiplayer says « not offered ».
        block = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        self.assertIn('| System | Status | Qualification | Multiplayer | CPU per frame |', block)
        # one heading row per family, in their order, each before its machines (Arthur, 15 December 2026)
        headings = [line for line in block.splitlines() if line.startswith('| **') and line.endswith('| | | | |')]
        self.assertEqual(headings[:4], ['| **Home consoles** | | | | |', '| **Handhelds** | | | | |', '| **Arcade** | | | | |',
                                        '| **Computers** | | | | |'])
        self.assertLess(block.index('| **Arcade**'), block.index('[Capcom CPS-1]'))
        self.assertLess(block.index('[Capcom CPS-1]'), block.index('| **Computers**'))
        facts = qg.multiplayer_facts()
        for profile in ALL_PROFILES:
            cell = facts[profile.id]
            if not profile.netplay_session:
                self.assertEqual(cell, 'not offered')
                continue
            self.assertTrue(cell.startswith(qg.ADVANCED if profile.netplay_rollback else qg.STANDARD), cell)
            self.assertNotIn('supported', cell)
            self.assertEqual('link cable' in cell, bool(profile.netplay_link_seats))
        self.assertEqual(facts['psx'], 'Standard synchronised')
        self.assertEqual(facts['md'], 'Advanced rollback')
        self.assertNotIn('delay', block)
        self.assertIn(qg.MULTIPLAYER_NOTE, block)

    def test_the_cpu_per_frame_column_comes_from_the_performance_page(self):
        # Arthur, 20 Nov 2026: a CPU time per frame per machine and system, its change against the previous version, never a latency.
        block = qg.current_block(qg.README.read_text(encoding='utf-8'), qg.README_BEGIN, qg.END)
        facts, pairs = qg.performance_facts()
        ids = {profile.id for profile in ALL_PROFILES}
        self.assertTrue(facts)
        self.assertLessEqual(set(facts), ids)
        rows = [line for line in block.splitlines() if line.startswith('| [') or line.startswith('| **[')]
        for profile in ALL_PROFILES:
            if profile.developer_only and profile.status == 'experimental':
                continue        # in development: nothing is measured yet
            row = next(line for line in rows if f'[{profile.name}](docs/' in line)
            cell = row.rstrip(' |').rsplit(' | ', 1)[1]
            self.assertEqual(cell, facts.get(profile.id, 'not measured'), profile.id)
        part = r'(Win|Linux) \d+\.\d\d ms( \(((\+|−)\d+|±0) %\))?'
        for cell in facts.values():
            self.assertRegex(cell, rf'^\[{part}( · {part})?\]\(docs/PERFORMANCE\.md#the-figures\)$')
        self.assertIn(qg.performance_note(pairs), block)
        self.assertIn('not latency', qg.performance_note(pairs))
        self.assertIn('minus sign means faster', qg.performance_note(pairs))
        self.assertNotIn('response time', block)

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
        self.assertIn('1.10.0 against 1.9.0', qg.performance_note(pairs))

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

    def test_the_check_command_succeeds_and_fails_on_a_drifted_readme(self):
        self.assertEqual(qg.main(['--check']), 0)
        readme = qg.README.read_text(encoding='utf-8')
        first = qg.gauges(_page())[0]['percent']
        drifted = readme.replace(f'` {first} % |', f'` {(first + 1) % 100} % |', 1)
        self.assertNotEqual(drifted, readme)
        self.assertFalse(qg.readme_in_agreement(drifted, _page()))


if __name__ == '__main__':
    unittest.main()
