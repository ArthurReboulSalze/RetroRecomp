"""The newest converter version an export is compatible with (retrorecomp/compatibility.py, Arthur, 20 Nov 2026): from the
role stamps only, stored in the library's row, shown in Compiled games with « Converted with … · compatible … ». No ROM,
no export; the library is a temporary file."""
import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import compatibility
from retrorecomp.compiled_games import Game, Inventory

STAMPS = {'md': ('g' * 64, 'h' * 64, 'b' * 64), 'gb': ('G' * 64, 'H' * 64, 'B' * 64)}
DIGEST = 'r' * 64
TABLE = {'1.9.0': {system: {**dict(zip(compatibility.ROLES, STAMPS[system])), 'rows': DIGEST} for system in STAMPS}}


def digest(system):
    return DIGEST


def running(system):
    return STAMPS[system]


def game(title, system='md', version='1.9.0', status='no_hints', index=1):
    base = 'C:/games' if os.name == 'nt' else '/games'               # absolute on its platform (C:/ is not on Linux)
    return Game(f'{base}/{system}/{title}.exe', system, f'{index:02x}' * 32, title, version=version, status=status)


def check(version='1.9.0', system='md', table=TABLE, now=running, rows=digest):
    return compatibility.compatible_version(version, system, table, now, running='1.9.1', rows=rows)


class FromTheStampsOnly(unittest.TestCase):
    def test_the_same_stamps_stamp_the_running_version(self):
        self.assertEqual(check(), '1.9.1')

    def test_a_different_host_stamp_stamps_nothing(self):
        moved = lambda system: (STAMPS[system][0], 'x' * 64, STAMPS[system][2])
        self.assertEqual(check(now=moved), '')

    def test_a_different_game_stamp_stamps_nothing(self):
        moved = lambda system: ('x' * 64,) + STAMPS[system][1:]
        self.assertEqual(check(now=moved), '')

    def test_a_different_build_stamp_stamps_nothing(self):
        moved = lambda system: STAMPS[system][:2] + ('x' * 64,)
        self.assertEqual(check(now=moved), '')

    def test_other_tables_or_a_release_without_their_digest_stamp_nothing(self):
        self.assertEqual(check(rows=lambda system: 'x' * 64), '')
        older = {'1.9.0': {'md': dict(zip(compatibility.ROLES, STAMPS['md']))}}       # as 1.12.1 and earlier were recorded
        self.assertEqual(check(table=older), '')

    def test_an_unrecorded_release_or_console_and_the_running_version_stamp_nothing(self):
        self.assertEqual(check(version='1.8.0'), '')
        self.assertEqual(check(system='nes', now=lambda system: ('n' * 64,) * 3), '')
        self.assertEqual(check(version='1.9.1'), '')                 # made by the running version: nothing to add
        self.assertEqual(check(version=''), '')

    def test_the_shipped_table_is_read_and_an_unknown_file_counts_as_empty(self):
        self.assertIsInstance(compatibility.load(), dict)
        folder = Path(tempfile.mkdtemp())
        (folder / 'other.json').write_text(json.dumps({'schema': 3, 'releases': TABLE}), encoding='utf-8')
        self.assertEqual(compatibility.load(folder / 'other.json'), {})
        self.assertEqual(compatibility.load(folder / 'missing.json'), {})

    def test_a_release_adds_its_own_entry_and_the_oldest_are_dropped(self):
        folder = Path(tempfile.mkdtemp())
        path = folder / 'release-stamps.json'
        for index in range(compatibility.KEEP_RELEASES + 3):
            path.write_text(json.dumps(compatibility.record(path, f'1.{index}.0', {'md': {}})), encoding='utf-8')
        releases = compatibility.load(path)
        self.assertEqual(len(releases), compatibility.KEEP_RELEASES)
        self.assertIn(f'1.{compatibility.KEEP_RELEASES + 2}.0', releases)
        self.assertNotIn('1.0.0', releases)


class DeveloperOnlyCores(unittest.TestCase):
    """A core in development has stamps, and no released game: its key is in no release's table and asked of no export."""

    def setUp(self):
        """The PlayStation's second core as it was in development, whatever its switch says now."""
        from dataclasses import replace
        from retrorecomp import machine_cores
        beetle, second = machine_cores.CORES['psx']
        closed = patch.dict(machine_cores.CORES, {'psx': (beetle, replace(second, developer_only=True))})
        closed.start()
        self.addCleanup(closed.stop)

    def test_its_key_is_computed_and_never_released(self):
        self.assertEqual(compatibility.stamp_keys('psx'), ['psx', 'psx/psxrecomp'])
        self.assertEqual(compatibility.released_keys('psx'), ['psx'])
        self.assertEqual(compatibility.released_keys('sms'), ['sms', 'sms/functions'], 'an experimental core that is offered is released')
        self.assertEqual(compatibility.released_keys('md'), ['md'])

    def test_an_export_that_does_not_say_its_core_is_not_asked_for_it(self):
        stamps = ('p' * 64, 'q' * 64, 's' * 64)
        table = {'1.9.0': {'psx': {**dict(zip(compatibility.ROLES, stamps)), 'rows': DIGEST}}}
        self.assertEqual(check(system='psx', table=table, now=lambda key: stamps), '1.9.1')

    def test_the_table_is_the_one_there_would_be_without_the_core(self):
        from retrorecomp import machine_cores
        from tools import release_stamps
        with_it = json.dumps(release_stamps.tree_stamps(), sort_keys=True)
        cores = {system: tuple(core for core in declared if not core.developer_only) for system, declared in machine_cores.CORES.items()}
        self.assertNotEqual(cores, machine_cores.CORES)
        with patch.object(machine_cores, 'CORES', cores):
            self.assertEqual(json.dumps(release_stamps.tree_stamps(), sort_keys=True), with_it)
        self.assertNotIn('psxrecomp', with_it)


class TheDigestOfTheTables(unittest.TestCase):
    """What converts a game again without moving a stamp removes the label of its machine, and of no other."""
    MACHINES = ('sms', 'gg', 'md', 's32x', 'snes', 'megacd', 'psx', 'amiga', 'a1200', 'nes', 'cps1', 'cps2', 'ng')

    def digests(self):
        compatibility.rows_digest.cache_clear()
        self.addCleanup(compatibility.rows_digest.cache_clear)
        return {system: compatibility.rows_digest(system) for system in self.MACHINES}

    def changed(self, before):
        return {system for system, value in self.digests().items() if value != before[system]}

    def test_every_table_of_the_data_modules_is_in_the_list(self):
        for module in {module for _, module, _ in compatibility.ROWS_READ}:
            tables = {name for name, value in vars(importlib.import_module('retrorecomp.' + module)).items()
                      if name.isupper() and not name.startswith('_') and isinstance(value, (dict, set, frozenset, tuple, list))}
            listed = [name for _, other, names in compatibility.ROWS_READ if other == module for name in names]
            self.assertEqual(sorted(listed), sorted(tables), module)

    def test_a_changed_table_changes_the_digest_of_the_machines_that_read_it_only(self):
        before = self.digests()
        for machines, module, names in compatibility.ROWS_READ:
            for name in names:
                tables = importlib.import_module('retrorecomp.' + module)
                with self.subTest(f'{module}.{name}'), patch.object(tables, name, {'another': 'row'}):
                    self.assertEqual(self.changed(before), set(machines))

    def test_a_catalogue_and_the_judge_revision_change_it_too(self):
        from retrorecomp import cps1_catalogue, freshness
        before = self.digests()
        data = cps1_catalogue.catalogue()
        with patch.object(cps1_catalogue, 'catalogue', lambda: {**data, 'games': data['games'][1:]}):
            self.assertEqual(self.changed(before), {'cps1', 'cps2'})      # the CPS-2's boards are in the CPS-1's
        with patch.object(freshness, 'JUDGE_REVISION', freshness.JUDGE_REVISION + 1):
            self.assertEqual(self.changed(before), set(self.MACHINES))

    def test_a_budget_a_unit_and_the_identity_rules_change_it_too(self):
        from retrorecomp import scan_levels, simulation_identity, stamp_units
        before = {system: compatibility.rows_digest.__wrapped__(system) for system in ('md', 'konami', 'gb')}

        def now():
            return {system for system in before if compatibility.rows_digest.__wrapped__(system) != before[system]}
        real = scan_levels.budget
        with patch.object(scan_levels, 'budget', lambda system, level, frames=None: {**real(system, level, frames), 'x': system == 'md'} if system == 'md'
                          else real(system, level, frames)):
            self.assertEqual(now(), {'md'})
        field, units = stamp_units.UNITS['konami']
        with patch.dict(stamp_units.UNITS, {'konami': (field, {**units, 'mia': 'xmen'})}):
            self.assertEqual(now(), {'konami'})
        with patch.object(simulation_identity, 'SCHEMA', simulation_identity.SCHEMA + 1):
            self.assertEqual(now(), set(before))

    def test_the_release_records_it_beside_the_stamps(self):
        from tools import release_stamps
        with patch.object(release_stamps, 'system_ids', lambda: ('md',)):
            entry = release_stamps.tree_stamps()['md']
        self.assertEqual(set(entry), {*compatibility.ROLES, 'rows'})
        self.assertEqual(entry['rows'], compatibility.rows_digest('md'))


class InTheLibrary(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.inventory = Inventory(self.folder / 'compiled-games.json')
        self.rows = [game('Sonic', index=1), game('Tetris', 'gb', index=2), game('Gone', status='missing', index=3),
                     game('Old', version='1.8.0', index=4), game('Edited', status='changed', index=5)]
        for row in self.rows:
            self.inventory.remember(row)

    def update(self, now=running):
        return compatibility.update(self.inventory, TABLE, now, running='1.9.1', rows=digest)

    def test_rows_are_stamped_kept_apart_from_their_version_and_saved(self):
        self.assertEqual(self.update(), 2)
        values = {g.title: (g.version, g.compatible) for g in self.inventory.snapshot()}
        self.assertEqual(values, {'Sonic': ('1.9.0', '1.9.1'), 'Tetris': ('1.9.0', '1.9.1'), 'Gone': ('1.9.0', ''),
                                  'Old': ('1.8.0', ''), 'Edited': ('1.9.0', '')})
        self.inventory.save()
        again = {g.title: (g.version, g.compatible) for g in Inventory(self.folder / 'compiled-games.json').snapshot()}
        self.assertEqual(again, values)
        self.assertEqual(self.update(), 0)                            # nothing new: nothing changed

    def test_a_stamp_that_moves_later_clears_the_row(self):
        self.update()
        moved = lambda system: ('x' * 64,) + STAMPS[system][1:] if system == 'md' else STAMPS[system]
        self.assertEqual(self.update(moved), 1)
        self.assertEqual({g.title: g.compatible for g in self.inventory.snapshot() if g.compatible}, {'Tetris': '1.9.1'})

    def test_a_refresh_of_the_collection_stamps_the_rows(self):
        with patch('retrorecomp.compatibility.update', return_value=1) as update, \
                patch('retrorecomp.compiled_games.gone', return_value=False), \
                patch('retrorecomp.compiled_games.watch_signature', side_effect=lambda g: g.watch):
            for row in self.inventory.snapshot():
                row.level = 'standard'
            from retrorecomp.compiled_games import refresh_changed
            self.assertEqual(refresh_changed(self.inventory), 1)
        update.assert_called_once_with(self.inventory)


if __name__ == '__main__':
    unittest.main()
