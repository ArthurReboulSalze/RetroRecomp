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
    """The stamp units of one machine: those its profile declares, or the whole machine ('')."""
    return tuple(getattr(get_profile(system), 'stamp_units', ()) or ('',))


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
        return sorted(rows + [(name, 'created:' + name) for name in created])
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
        self.assertEqual(hostkit.WORD_TABLE.findall('#include "hostkit/words/dummy16.inc"' + chr(10)), ['words/dummy16.inc'])


class NewBoardGrowthTests(unittest.TestCase):
    """A board added to an arcade family: a native file of its own, in its own games' stamp and in no other's."""

    @unittest.expectedFailure       # the stamp unit is the profile: a new Konami board moves every Konami set; closed by P1
    def test_a_new_board_moves_no_existing_board(self):
        owner_key = getattr(stamp_inputs, 'unit_owner', None)
        owners = owner_key('konami', 'dummy') if owner_key else ('konami',)
        new_file = 'native/konami/konami_board_dummy.c'
        moved = moved_by(added={owners: (new_file,)})
        self.assertEqual(moved, set())
        # Positive control: the new board's own games do hash it.
        self.assertIn(new_file, inputs.manifest_names('konami', 'dummy'))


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
        unit_of = getattr(get_profile(system), 'set_unit', None)
        return unit_of(set_name) if unit_of else ''

    def test_a_new_set_moves_no_other_set(self):
        systems = catalogue_machines()
        self.assertEqual(len(systems), 11)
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


if __name__ == '__main__':
    unittest.main()
