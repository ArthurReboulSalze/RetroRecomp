"""The name of every machine's core (retrorecomp/machine_cores.py): `CORES` for a machine that has the choice, `ONE_CORE` for the others. It is shown in
Compiled Games and by `games`, and changes nothing else. A core of another project keeps its name and says whose it is; one of our own says whose work is in it."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp import cli_commands, machine_cores
from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.i18n import LANGUAGES, tr
from retrorecomp.systems import ALL_PROFILES, get_profile
from retrorecomp.upstreams import MACHINE_UPSTREAMS

ROOT = Path(__file__).resolve().parents[1]
# Upstreams that are no part of a core of ours: the systems' ROMs a game boots, and what reads a disc or writes the picture's name.
NOT_PARTS = {'C-BIOS', 'zx-spectrum-roms', 'amstrad-cpc-roms', 'libchdr'}
# A project whose record of upstreams.py is said by another name: Geolith's copy gives our boards their two processors, vAmiga its processor.
SAID_AS = {'geolith-libretro': ('Musashi', 'z80'), 'vamiga': ('Moira',)}


def named():
    """(machine, core) for every core of every machine."""
    for profile in ALL_PROFILES:
        for core in machine_cores.cores(profile.id) or (machine_cores.ONE_CORE[profile.id],):
            yield profile.id, core


def not_in_the_credits(projects: set[str]) -> dict[str, set[str]]:
    """machine -> the projects of its cores that `projects` lacks. A machine in development is not asked for: the profile's own fields say it, never this
    PC's files or switches. Both fields: the X68000 is developer only too, and published (systems.registry.in_development)."""
    missing = {}
    for system, core in named():
        profile = get_profile(system)
        if profile.developer_only and profile.status == 'experimental':
            continue
        for name in [machine_cores.short_name(core)] if core.origin else [part.split(' (')[0] for part in core.parts]:
            name = {'Musashi': 'geolith-libretro', 'Geolith': 'geolith-libretro', 'Moira': 'vamiga', 'Mupen64Plus-Next': 'mupen64plus-libretro-nx',
                    'Beetle PSX': 'beetle-psx-libretro', 'Functions': 'smsggrecomp'}.get(name, name).casefold()
            if name not in projects:
                missing.setdefault(system, set()).add(name)
    return missing


def notices(system: str) -> str:
    """The notices a machine's games carry, their files' names included, in lower case."""
    return '\n'.join(path + '\n' + (ROOT / path).read_text(encoding='utf-8') for path in get_profile(system).notice_files).casefold()


class Records(unittest.TestCase):
    def test_every_machine_names_its_core_in_one_place(self):
        machines = {profile.id for profile in ALL_PROFILES}
        several, one = set(machine_cores.CORES), set(machine_cores.ONE_CORE)
        self.assertEqual(machines - several - one, set(), 'a new machine names its core in machine_cores.ONE_CORE (docs/NEW_MACHINE.md)')
        self.assertEqual(several & one, set(), 'a machine with a choice has its cores in CORES alone')
        self.assertEqual((several | one) - machines, set())

    def test_ours_start_with_rr_and_another_projects_says_whose_it_is(self):
        for system, core in named():
            with self.subTest(system=system, core=core.label):
                if not core.origin:
                    self.assertRegex(core.label, r'^RR-[A-Z][a-z]+$')
                    self.assertTrue(core.parts, 'whose work is in it besides ours')
                    continue
                self.assertFalse(core.label.startswith('RR-') or core.parts)
                self.assertTrue(core.label.endswith(f' ({core.origin})') or core.label == core.origin)

    def test_a_name_and_its_author_are_those_of_an_upstream_of_the_machine(self):
        for system, core in machine_cores.ONE_CORE.items():
            if not core.origin:
                continue
            with self.subTest(system=system):
                name = machine_cores.short_name(core)
                found = [item for item in MACHINE_UPSTREAMS[system] if name.casefold() in (item.key.casefold(), item.repo.split('/')[1].casefold())
                         or item.repo.split('/')[1].casefold().startswith(name.casefold() + '-')]
                self.assertTrue(found, name)
                self.assertTrue(core.origin.casefold() in found[0].repo.casefold() or core.origin.casefold() in notices(system), core.origin)

    def test_a_core_of_ours_credits_every_project_whose_work_is_in_it(self):
        for system, core in named():
            if core.origin:
                continue
            with self.subTest(system=system, core=core.label):
                said = {part.split(' (')[0].casefold() for part in core.parts}
                self.assertEqual(len(said), len(core.parts))
                foreign = {key for other in machine_cores.cores(system) if other is not core for key in other.upstreams}
                known = notices(system)
                for item in MACHINE_UPSTREAMS[system]:
                    if item.parent is None and item.key not in NOT_PARTS | foreign:
                        names = SAID_AS.get(item.key, (item.repo.split('/')[1],))
                        self.assertTrue(said & {name.casefold() for name in names}, f'{item.key} is not credited')
                    known += f'\n{item.key} {item.repo} {item.role}'.casefold()
                for part in core.parts:                 # and names nothing that is not there: a notice of its games or an upstream says it, its author too
                    name, _, author = part.removesuffix(')').partition(' (')
                    self.assertIn(name.casefold(), known)
                    if author != 'Mitsutaka Okazaki':   # emu2413's notice goes with a game that plays FM (licenses/emu2413.md)
                        self.assertIn(author.casefold(), known)
                self.assertEqual('musashi' in said, 'licenses/musashi.md' in get_profile(system).notice_files)
                self.assertEqual('z80' in said, 'licenses/superzazu-z80.md' in get_profile(system).notice_files)
        self.assertIn('Mitsutaka Okazaki', (ROOT / 'licenses/emu2413.md').read_text(encoding='utf-8'))

    def test_the_credits_window_has_every_project(self):
        source = (ROOT / 'gui/src/credits.rs').read_text(encoding='utf-8')
        projects = {name.casefold() for name in re.findall(r'\("[^"/]+/([^"]+)", "https://', source)}
        self.assertEqual(not_in_the_credits(projects), {})

    def test_a_machine_is_asked_for_in_the_credits_from_the_day_it_opens(self):
        for profile in ALL_PROFILES:                # each one in development, then opened by either field: no machine is named here
            for developer_only, status, asked in ((True, 'experimental', False), (False, 'experimental', True), (True, 'supported', True),
                                                  (False, 'supported', True)):
                with self.subTest(profile.id, developer_only=developer_only, status=status), \
                        patch.object(type(profile), 'developer_only', developer_only), patch.object(type(profile), 'status', status):
                    self.assertEqual(profile.id in not_in_the_credits(set()), asked)

    def test_a_record_gives_a_machine_no_choice(self):
        for system in machine_cores.ONE_CORE:
            self.assertEqual((machine_cores.cores(system), machine_cores.offered(system), machine_cores.default(system)), ((), (), None))
            self.assertIsNone(machine_cores.option_key(get_profile(system)))
            self.assertEqual(machine_cores.told_core(system, {}), '', 'the line of a conversion does not say it')
            self.assertNotIn(machine_cores.option_name(system), machine_cores.option_names())


class Shown(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_every_machine_has_its_name_in_the_list(self):
        inventory = Inventory(self.root / 'compiled-games.json')
        for system, core in machine_cores.ONE_CORE.items():
            self.assertEqual(inventory.core_name(Game('Game.exe', system, 'a' * 64, 'Game', report='report.json')), machine_cores.short_name(core))
        self.assertEqual(machine_cores.short_name(machine_cores.ONE_CORE['nes']), 'nesrecomp')
        self.assertEqual(machine_cores.short_name(machine_cores.ONE_CORE['atarist']), 'Hatari')

    def test_a_core_of_a_later_version_is_not_called_the_one_we_know(self):
        inventory = Inventory(self.root / 'compiled-games.json')
        for report in ({'core': 'one-day'}, {'simulation_identity': {'options': {'nes_core': 'one-day'}}}):
            row = machine_cores.row_core('nes', report)
            self.assertEqual(row, machine_cores.NOT_KNOWN)
            game = Game('Game.exe', 'nes', 'a' * 64, 'Game', report='report.json', core=row)
            self.assertEqual(inventory.core_name(game), machine_cores.NOT_KNOWN)
            self.assertEqual(cli_commands.game_core(game), (None, None))
        for report in ({}, None, [], {'core': None}, {'simulation_identity': {'options': {'sms_core': 'functions'}}}):
            self.assertEqual(machine_cores.row_core('nes', report), '')

    def test_games_names_the_core_and_gives_no_value_for_the_core_option(self):
        with patch.object(Path, 'read_text', side_effect=AssertionError('no report is read for it')):
            for system, core in machine_cores.ONE_CORE.items():
                self.assertEqual(cli_commands.game_core(Game('Game.exe', system, 'a' * 64, 'Game', report='report.json')), (None, core.label))

    def test_the_window_is_told_each_core_whose_it_is_and_whose_work_is_in_it(self):
        self.assertEqual(machine_cores.names('nes'), [{'name': 'nesrecomp', 'label': 'nesrecomp (mstan)', 'about': '', 'parts': []}])
        self.assertEqual([core['name'] for core in machine_cores.names('psx')], ['Beetle PSX', 'PSXRecomp'])
        chips = machine_cores.names('amiga')[1]
        self.assertEqual((chips['name'], chips['about'], chips['parts']), ('RR-Chips', 'core_about_chips', ['Moira (Dirk W. Hoffmann)']))
        self.assertIn('sanviler', tr(chips['about'], 'en'))
        self.assertEqual(json.loads(json.dumps(machine_cores.names('cps1')))[0]['parts'][0], 'segagenesisrecomp (mstan)')
        self.assertEqual(machine_cores.names('no-such-machine'), [])
        for profile in ALL_PROFILES:
            listed = machine_cores.names(profile.id)
            self.assertEqual(len({core['name'] for core in listed}), len(listed), 'the window finds a core by its name in the row')
        for language in LANGUAGES:
            self.assertIn('ymfm', tr('core_parts', language, parts='ymfm'))


if __name__ == '__main__':
    unittest.main()
