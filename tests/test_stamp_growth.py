"""After 1.15.0, a new machine, a new arcade board or a new game set moves nobody else's stamps (Arthur, 7 December 2026).

1.15.0 may move every stamp once; after it, the converter grows by additions that leave every published export as it is.
These tests add a dummy of each kind to the running tree, without a ROM and without writing a file, and compare every
existing stamp before and after:

* a machine: registering it (tests/test_stamp_isolation.py, NewMachineTests), giving it a feedback kind of its own and words
  of its own in the game menus;
* a board inside an arcade family: a native file of its own, compiled into its games only;
* a set appended to an arcade catalogue: what every other set's game hashes stays.

What a test calls the identity of a set is what the request's game part holds of the machine and of the set: the
machine's game stamp (its unit's, once a machine has units) and the record the catalogue gives that set.

Where the study `.build/next-version/stamps-after-115-study.md` found a leak (L1 feedback kinds, L2 game-menu words, the
stamp unit being the whole profile, the catalogues hashed whole), the test is marked as an expected failure; the change that
closes the leak removes the mark. `tests/test_published_stamps.py` compares the tree with the last published release.
"""
import copy
import importlib
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs
from retrorecomp import stamp_inputs
from retrorecomp.systems import ALL_PROFILES, get_profile

ROOT = Path(__file__).resolve().parents[1]


def catalogue_machines() -> dict:
    """{machine: its catalogue module}: every machine whose profile names a local catalogue, and the module that reads it."""
    modules = {}
    for path in sorted((ROOT / 'retrorecomp').glob('*_catalogue.py')):
        found = re.search(r"^RESOURCE = '([^']+)'", path.read_text(encoding='utf-8'), re.M)
        if found:
            modules[found.group(1)] = 'retrorecomp.' + path.stem
    out = {}
    for profile in ALL_PROFILES:
        resource = profile.catalogues.local_catalogue if profile.catalogues else ''
        if resource:
            out[profile.id] = modules[resource]
    return out


def catalogue_games(module) -> list:
    """The games of one catalogue module (the Neo Geo's `catalogue()` is the list itself)."""
    data = module.catalogue()
    return data['games'] if isinstance(data, dict) else data


def stamp_units(system: str) -> tuple:
    """The stamp units of one machine (retrorecomp/stamp_units.py), or the whole machine ('')."""
    return inputs.stamp_units(system) or ('',)


def unit_stamps(system: str, unit: str = '') -> dict:
    """The role stamps of one machine's unit ('' for the whole machine, the only unit before units exist)."""
    return inputs.role_stamps(system, unit) if unit else inputs.role_stamps(system)


def every_unit_stamp(systems=None) -> dict:
    return {(system, unit): unit_stamps(system, unit)
            for system in sorted(systems or inputs.SYSTEMS) for unit in stamp_units(system)}


def listed_names() -> set:
    return {name for values in inputs.INPUTS.values() for name in values}


def simulation(names=(), added=None):
    """(manifest, fingerprints): a stand-in manifest and `compilation_inputs.input_fingerprints` in which the listed inputs
    `names` changed content and the files of `added` ({owner key: (paths,)}, keyed like the resolved `stamp_inputs.INPUTS`)
    were created. Owners are resolved by the real `manifest_names`, so a new owner key goes through the rules a listed one
    does; nothing is written."""
    original, real, listed, names = inputs.INPUTS, inputs.input_fingerprints, listed_names(), frozenset(names)
    manifest = dict(original)
    for owners, paths in (added or {}).items():
        manifest[owners] = tuple(sorted({*manifest.get(owners, ()), *paths}))

    def fingerprints(system, *rest):
        created = set(inputs.manifest_names(system, *rest)) - listed
        with patch.object(inputs, 'INPUTS', original):          # what is on disk: the created files are not there
            rows = [(name, 'edited:' + value if name in names else value) for name, value in real(system, *rest)]
        return sorted(rows + [(name, ('edited:' if name in names else '') + 'created:' + name) for name in created])
    return manifest, fingerprints


def moved_by(names=(), added=None, systems=None) -> set:
    """The (machine, unit, role) whose stamp moves when `names` change and the files of `added` are created."""
    before = every_unit_stamp(systems)
    manifest, fingerprints = simulation(names, added)
    with patch.object(inputs, 'INPUTS', manifest), patch.object(inputs, 'input_fingerprints', fingerprints):
        after = every_unit_stamp(systems)
    return {(*key, role) for key in before for role in before[key] if before[key][role] != after[key][role]}


class HarnessTests(unittest.TestCase):
    """The simulation itself sees a move where there is one (a positive control for each kind of edit)."""

    def test_an_edit_of_a_machine_s_own_file_moves_that_machine_only(self):
        self.assertEqual({(system, role) for system, _, role in moved_by(['retrorecomp.konami_catalogue'])},
                         {('konami', 'game')})

    def test_a_file_created_for_a_machine_moves_that_machine_only(self):
        self.assertEqual({(system, role) for system, _, role in moved_by(added={('gx400',): ('native/gx400_dummy.c',)})},
                         {('gx400', 'game')})

    def test_an_edit_of_a_file_every_machine_owns_moves_every_machine(self):
        moved = {(system, role) for system, _, role in moved_by(['native/runtime_catalog.inc'])}
        self.assertEqual(moved, {(system, 'host') for system in inputs.SYSTEMS})


class NewMachineGrowthTests(unittest.TestCase):
    """What a new machine needs beyond its registration (which tests/test_stamp_isolation.py covers)."""

    def test_a_new_machine_declares_a_feedback_kind_without_a_shared_edit(self):
        # The runtime recorder refuses a kind above the bound of the shared header: a new machine must find room under it
        # without editing that header (a game input of every machine on the player shell).
        header = (ROOT / 'native/runtime_feedback.h').read_text(encoding='utf-8')
        bound = int(re.search(r'RR_FB_MAX_KIND=(\d+)', header).group(1))
        self.assertGreaterEqual(bound, 255)
        taken = {kind for profile in ALL_PROFILES for kind in profile.feedback_kinds}
        self.assertTrue(set(range(32, bound + 1)) - taken)
        # The header names no kind above 31: a later machine names its own in its own files.
        named = {name: int(value) for name, value in re.findall(r'(RR_FB_\w+)=(\d+)', header) if name != 'RR_FB_MAX_KIND'}
        self.assertLessEqual(max(named.values()), 31, named)
        # A record of a kind above 31 round-trips for the machine that declares it.
        from retrorecomp import feedback
        identity = 'a' * 64
        rows = [feedback.Observation(200, 0x1234, 0, b'')]
        with patch.dict(feedback.KINDS, {'md': {200}}):
            self.assertEqual(feedback.decode(feedback.encode(rows, 'md', identity), 'md', identity)[0], rows)

    def test_a_new_machine_s_words_move_no_other_host_stamp(self):
        # Where the words of a new word group (a new machine's adapter) are written: its own table once the words are
        # split per owner (tools/build_languages.word_file), the shared catalogue before.
        from tools import build_languages
        word_file = getattr(build_languages, 'word_file', None)
        target = word_file('dummy16') if word_file else 'native/runtime_catalog.inc'
        if target in listed_names():
            moved = moved_by([target])
        else:
            moved = moved_by(added={('dummy16',): (target,)})
        self.assertEqual(moved, set())
        # Its table is a host input, staged with the adapter that includes it.
        from retrorecomp import hostkit
        self.assertEqual(inputs.role(target), 'host')
        # Staging follows the adapter: the table named after it (rrhk_msx -> words/msx.inc), whoever includes it.
        self.assertEqual(hostkit.word_table('msx'), 'words/msx.inc')
        self.assertIn('words/msx.inc', hostkit.adapter_includes('msx2plus'))


class NewBoardGrowthTests(unittest.TestCase):
    """A board added to an arcade family: a native file of its own, in its own games' stamp and in no other's."""

    def test_a_new_board_moves_no_existing_board(self):
        # All that a new Konami family needs: its module, its model file, a chip of its own, its licence page, its line in stamp_units.py (an interface module),
        # and a second owner for a chip it shares with a family that exists.
        from retrorecomp import stamp_units
        owner = stamp_inputs.unit_owner('konami', 'dummy')
        own = ('native/konami_machine/konami_board_dummy.c', 'native/konami_machine/k05dummy.c', 'licenses/konami-dummy.md', 'retrorecomp.konami_dummy')
        chip = 'native/konami_machine/k053936.h'
        shared = next(owners for owners, names in inputs.INPUTS.items() if chip in names)
        manifest = {owners: tuple(name for name in names if name != chip) for owners, names in inputs.INPUTS.items()} | {(*shared, owner): (chip,)}
        self.assertEqual(moved_by(['retrorecomp.stamp_units'], added={(owner,): own}), set())
        before = every_unit_stamp(['konami'])
        with patch.object(inputs, 'INPUTS', manifest):
            self.assertEqual(every_unit_stamp(['konami']), before)
        # Positive control: the new board's own games do hash it, and the trunk.
        field, boards = stamp_units.UNITS['konami']
        with patch.dict(stamp_units.UNITS, {'konami': (field, {**boards, 'dummy': 'dummy'})}), patch.object(inputs, 'INPUTS', {**manifest, (owner,): own}):
            names = inputs.manifest_names('konami', 'dummy')
        self.assertLessEqual({*own, chip, 'native/konami_machine/konami_board.c'}, set(names))

    def test_a_family_s_file_moves_its_games_alone_and_a_shared_chip_those_that_have_it(self):
        def moved(name):
            return {(system, unit) for system, unit, role in moved_by([name]) if role == 'game'}
        native = 'native/konami_machine/'
        for unit, names in {'base': ('konami_board1.c',), 'tmnt2': ('konami_board2.c', 'k053260.c'), 'xmen': ('konami_board3.c',), 'rungun': ('konami_board4.c', 'k053936.h')}.items():
            for name in (*(native + name for name in names), 'retrorecomp.konami_' + unit):
                self.assertEqual(moved(name), {('konami', unit)}, name)
        self.assertEqual(moved(native + 'k053247.c'), {('konami', 'xmen'), ('konami', 'rungun')})
        self.assertEqual(moved(native + 'k007232.c'), {('konami', 'base'), ('gx400', '')})
        self.assertEqual(moved(native + 'konami_board.c'), {('konami', unit) for unit in ('base', 'tmnt2', 'xmen', 'rungun')})


class NewSetGrowthTests(unittest.TestCase):
    """A set appended to an arcade catalogue moves the identity of no other set, of this machine or another."""

    def identities(self, systems: dict, appended: dict | None = None) -> dict:
        """{(machine, set): (game stamp, catalogue record)} for the first set of each catalogue; with `appended`
        ({catalogue module: its games with one more set}), as if those catalogues had been regenerated."""
        from retrorecomp.catalogue_record import record_stamp as record
        modules = {name: importlib.import_module(name) for name in set(systems.values())}
        sets = {system: catalogue_games(modules[name])[0]['set'] for system, name in systems.items()}
        names, listed, patches = set(), listed_names(), []
        for name, games in (appended or {}).items():
            module = modules[name]
            if module.RESOURCE in listed:
                names.add(module.RESOURCE)
            # A stamped module that pins the catalogue's bytes changes with them.
            pin = getattr(module, 'SHA256', '')
            names.update(other for other in listed if other.startswith('retrorecomp.') and pin and pin in Path(
                importlib.util.find_spec(other).origin).read_text(encoding='utf-8'))
            data = module.catalogue()
            data = {**data, 'games': games} if isinstance(data, dict) else games
            patches.append(patch.object(module, 'catalogue', lambda data=data: data))
            if hasattr(module, 'by_set'):
                patches.append(patch.object(module, 'by_set', lambda games=games: {game['set']: game for game in games}))
            if hasattr(module, 'games'):
                patches.append(patch.object(module, 'games', lambda games=games: games))
        manifest, fingerprints = simulation(names)
        patches.append(patch.object(inputs, 'input_fingerprints', fingerprints))
        out = {}
        for item in patches:
            item.start()
        try:
            for system, name in systems.items():
                stamps = unit_stamps(system, self.unit(system, sets[system]))
                out[system, sets[system]] = (stamps['game'], record(modules[name], sets[system]))
        finally:
            for item in reversed(patches):
                item.stop()
        return out

    def unit(self, system, set_name):
        from retrorecomp.stamp_units import unit_of
        return unit_of(system, {'set': set_name})

    def test_a_new_set_moves_no_other_set(self):
        systems = catalogue_machines()
        self.assertEqual(len(systems), 12)
        before = self.identities(systems)
        failures = {}
        for name in sorted(set(systems.values())):
            games = copy.deepcopy(catalogue_games(importlib.import_module(name)))
            games.append({**copy.deepcopy(games[-1]), 'set': 'zzdummy', 'parent': ''})
            after = self.identities(systems, {name: games})
            moved = sorted(key for key in before if before[key] != after[key])
            if moved:
                failures[name] = moved
        self.assertEqual(failures, {})


class StampUnitTests(unittest.TestCase):
    """The machinery of stamp units (P1): a dummy machine with units 'a' and 'b', registered for the test, declared where a
    family declares its units (retrorecomp/stamp_units.py, an interface module), its files only in a stand-in manifest."""

    def setUp(self):
        from retrorecomp import stamp_units
        from retrorecomp.systems import Cpu, SystemProfile, registry

        class Dummy(SystemProfile):
            id = 'dummyu'
            name = 'Dummy units'
            extensions = ('.dummyu',)
            export_folder = 'DummyU'
            video_modes = ('arcade',)
            status = 'experimental'
            cpus = (Cpu('z80', 'main', 'instructions'),)

            def request_identity(self, item, options, settings):
                settings['catalogue'] = {'set': item.path.stem, 'record': 'r-' + item.path.stem}

            def read_rom(self, path):
                raise NotImplementedError

            def default_video_mode(self, path):
                return 'arcade'

            def convert(self, path, **options):
                raise NotImplementedError

        registry.register(Dummy())
        self.addCleanup(registry.unregister, 'dummyu')
        self.boards = {'A': 'a', 'B': 'b'}
        rows = {'a-game': {'board': 'A'}, 'b-game': {'board': 'B'}, 'c-game': {'board': 'C'}}
        for item in (patch.object(inputs, 'SYSTEMS', inputs.SYSTEMS | {'dummyu'}),
                     patch.dict(stamp_units.UNITS, {'dummyu': ('board', self.boards)}),
                     patch.object(stamp_units, '_row', lambda system, name: rows[name])):
            item.start()
            self.addCleanup(item.stop)
        self.files = {('dummyu',): ('native/dummyu_trunk.c',), ('dummyu/a',): ('native/dummyu_a.c',),
                      ('dummyu/b',): ('native/dummyu_b.c',), ('dummyu/a', 'gx400'): ('native/dummyu_chip.c',)}

    def stamps(self, names=(), added=None, units=('a', 'b')):
        manifest, fingerprints = simulation(names, {**self.files, **(added or {})})
        with patch.object(inputs, 'INPUTS', manifest), patch.object(inputs, 'input_fingerprints', fingerprints):
            out = {('dummyu', unit): inputs.role_stamps('dummyu', unit) for unit in units}
            out.update({(system, ''): inputs.role_stamps(system) for system in ('gx400', 'cps1', 'md')})
            names_a = inputs.manifest_names('dummyu', 'a')
        return out, names_a

    def test_a_machine_with_units_has_no_whole_machine_stamp(self):
        with self.assertRaisesRegex(ValueError, 'dummyu has stamp units a, b'):
            inputs.role_stamps('dummyu')
        with self.assertRaisesRegex(ValueError, 'name one'):
            inputs.role_stamps('dummyu', 'zz')
        with self.assertRaisesRegex(ValueError, 'no stamp units'):
            inputs.role_stamps('md', 'a')
        # A machine without units hashes what it hashed before units existed: its seed names the machine alone.
        self.assertEqual(inputs.role_stamps('md'), inputs.role_stamps('md', ''))

    def test_units_are_declared_where_no_stamp_reads_them(self):
        # Not in the profile (its module is a code input of every unit of the machine), in an interface module.
        from retrorecomp.systems import SystemProfile
        self.assertFalse(hasattr(SystemProfile, 'stamp_units'))
        self.assertIn('stamp_units', stamp_inputs.INTERFACE_MODULES)
        self.assertNotIn('retrorecomp.stamp_units', inputs.manifest_names())

    def test_a_unit_hashes_the_machine_s_files_and_its_own(self):
        _, names = self.stamps()
        self.assertTrue({'native/dummyu_trunk.c', 'native/dummyu_a.c', 'native/dummyu_chip.c'} <= set(names))
        self.assertNotIn('native/dummyu_b.c', names)

    def test_a_new_unit_declared_the_real_way_moves_no_existing_unit_or_machine(self):
        # Declaring a board: its unit in retrorecomp/stamp_units.py (that module's source edited) and its own file.
        before, _ = self.stamps()
        with patch.dict(self.boards, {'C': 'c'}):
            after, _ = self.stamps(names=['retrorecomp.stamp_units'], added={('dummyu/c',): ('native/dummyu_c.c',)},
                                   units=('a', 'b', 'c'))
            manifest, _ = simulation((), {**self.files, ('dummyu/c',): ('native/dummyu_c.c',)})
            with patch.object(inputs, 'INPUTS', manifest):
                self.assertIn('native/dummyu_c.c', inputs.manifest_names('dummyu', 'c'))
                self.assertNotIn('native/dummyu_c.c', inputs.manifest_names('dummyu', 'a'))
        self.assertEqual({key: after[key] for key in before}, before)

    def test_an_edit_moves_its_owners_only(self):
        before, _ = self.stamps()
        edits = {'native/dummyu_a.c': {('dummyu', 'a')}, 'native/dummyu_trunk.c': {('dummyu', 'a'), ('dummyu', 'b')},
                 'native/dummyu_chip.c': {('dummyu', 'a'), ('gx400', '')}}
        for name, owners in edits.items():
            with self.subTest(name):
                after, _ = self.stamps(names=[name])
                self.assertEqual({key for key in before if before[key] != after[key]}, owners)

    def test_the_request_takes_its_unit_s_stamp_and_refuses_a_set_without_one(self):
        from types import SimpleNamespace
        from retrorecomp import freshness
        stamps, _ = self.stamps()
        options = {'use_cover': False, 'passes': 3, 'frames': 1200}
        seen = []

        def unit_stamps_of(system, unit=''):
            seen.append((system, unit))
            return stamps[(system, unit)]
        with patch.object(inputs, 'role_stamps', unit_stamps_of):
            for stem, unit in (('a-game', 'a'), ('b-game', 'b')):
                item = SimpleNamespace(system='dummyu', path=Path(stem + '.zip'), sha256='e' * 64, title='Game', cover=None)
                freshness.request_parts(item, dict(options))
                self.assertEqual(seen[-1], ('dummyu', unit))
            item = SimpleNamespace(system='dummyu', path=Path('c-game.zip'), sha256='e' * 64, title='Game', cover=None)
            with self.assertRaisesRegex(ValueError, 'has no stamp unit'):
                freshness.request_parts(item, dict(options))

    def test_the_release_table_holds_one_key_per_unit(self):
        from retrorecomp import compatibility
        self.assertEqual(compatibility.stamp_keys('dummyu'), ['dummyu/a', 'dummyu/b'])
        self.assertEqual(compatibility.stamp_keys('md'), ['md'])
        now = {'dummyu/a': ('A',) * 3, 'dummyu/b': ('B',) * 3}
        table = {'1.15.0': {key: {**dict(zip(compatibility.ROLES, value)), 'rows': 'r'} for key, value in now.items()}}
        check = lambda table: compatibility.compatible_version('1.15.0', 'dummyu', table, now.__getitem__, '1.15.1',  # noqa: E731
                                                               rows=lambda system: 'r')
        self.assertEqual(check(table), '1.15.1')
        # One unit moved, or missing from the table: the machine's rows are not vouched for.
        self.assertEqual(check({'1.15.0': {**table['1.15.0'], 'dummyu/b': {'game': 'X', 'host': 'B', 'build': 'B', 'rows': 'r'}}}), '')
        self.assertEqual(check({'1.15.0': {'dummyu/a': table['1.15.0']['dummyu/a']}}), '')
        self.assertEqual(compatibility.SCHEMA, 2)
        self.assertIn(1, compatibility.READ_SCHEMAS)


class UnitOwnerTests(unittest.TestCase):
    def test_every_unit_owner_names_a_declared_unit(self):
        # A typo in 'machine/unit' would leave its files in no stamp once a machine has units.
        from retrorecomp.stamp_units import units
        for owners in inputs.INPUTS:
            for owner in owners if isinstance(owners, tuple) else ():
                if '/' in owner:
                    machine, _, unit = owner.partition('/')
                    self.assertIn(unit, units(machine), owner)


if __name__ == '__main__':
    unittest.main()
