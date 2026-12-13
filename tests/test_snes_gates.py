"""Super FX qualification gates: device liveness, packing record, authored routes."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from retrorecomp import packing, snes_routes, supernintendo
from retrorecomp.core import ConversionError
from retrorecomp.random_routes import SNES_BITS, write_route
import unittest.mock

STUNT_RACE_FX = 'c04d80b84514202ff319384ca20641eb0189e975eed5612915bd9c224b2ab30a'


def device_check(frames=1200, picture=1200, device=1200, audible=1200, chip='superfx', mode='interpreted', **extra):
    return dict(scenario='demo', frames=frames, cartridge_chip=chip, coprocessor_mode=mode,
                last_picture_change_frame=picture, last_device_frame=device, last_audible_frame=audible, **extra)


class DeviceLiveness(unittest.TestCase):
    def test_the_stuck_prototype_is_refused(self):
        # Star Fox 2 (Japan) prototype: notice from frame ~60, device frozen, silent.
        stuck = device_check(picture=46, device=46, audible=0)
        with self.assertRaisesRegex(ConversionError, 'stopped doing anything.*after frame 46 of 1200'):
            supernintendo.validate_device_liveness([stuck])
        long_run = device_check(frames=18000, picture=60, device=60, audible=0)
        with self.assertRaises(ConversionError):
            supernintendo.validate_device_liveness([device_check(), long_run])

    def test_a_demo_waiting_on_a_language_choice_passes_when_a_route_goes_through_it(self):
        # A European Super FX cartridge: the demo presses nothing and stays on the choice from frame 274; the play route runs the game.
        demo = device_check(frames=3600, picture=274, device=274, audible=274)
        play = dict(device_check(frames=3600, picture=3599, device=3599, audible=3598), scenario='play')
        supernintendo.validate_device_liveness([demo, play])

    def test_a_demo_is_refused_unless_a_route_keeps_picture_device_and_sound_alive(self):
        demo = device_check(frames=3600, picture=274, device=274, audible=274)
        alive = dict(picture=3599, device=3599, audible=3598)
        for name, others in (
                ('both still', [dict(demo, scenario='play')]),
                ('play silent at the end', [dict(device_check(frames=3600, **dict(alive, audible=274)), scenario='play')]),
                ('play picture frozen', [dict(device_check(frames=3600, **dict(alive, picture=274)), scenario='play')]),
                ('play without the chip running', [dict(device_check(frames=3600, **dict(alive, device=274)), scenario='play')]),
                ('a second demo only', [device_check(frames=3600, **alive)]),
                ('an ordinary cartridge only', [dict(device_check(frames=3600, chip='none', mode=None, **alive), scenario='play')]),
                ('a route too short to judge', [dict(device_check(frames=1199, picture=1199, device=1199, audible=1199), scenario='play')])):
            with self.subTest(name), self.assertRaisesRegex(ConversionError, 'stopped doing anything'):
                supernintendo.validate_device_liveness([demo, *others])

    def test_a_stuck_route_that_presses_buttons_is_refused_even_beside_a_live_one(self):
        live = dict(device_check(frames=3600, picture=3599, device=3599, audible=3598), scenario='advanced')
        stuck = dict(device_check(frames=3600, picture=274, device=274, audible=274), scenario='play')
        with self.assertRaisesRegex(ConversionError, 'play run'):
            supernintendo.validate_device_liveness([stuck, live])

    def test_a_static_screen_that_keeps_its_music_is_accepted(self):
        supernintendo.validate_device_liveness([device_check(picture=46, device=46, audible=1199)])
        supernintendo.validate_device_liveness([device_check(frames=18000, picture=60, device=60, audible=17990)])

    def test_silence_with_a_moving_picture_or_device_is_accepted(self):
        supernintendo.validate_device_liveness([device_check(picture=1190, device=46, audible=0)])
        supernintendo.validate_device_liveness([device_check(picture=46, device=1100, audible=0)])

    def test_threshold_is_a_quarter_of_long_runs_and_600_frames_of_short_ones(self):
        # 12,000 frames: 3,000 quiet frames refuse, 2,999 do not.
        supernintendo.validate_device_liveness([device_check(frames=12000, picture=9001, device=0, audible=0)])
        with self.assertRaises(ConversionError):
            supernintendo.validate_device_liveness([device_check(frames=12000, picture=9000, device=0, audible=0)])
        supernintendo.validate_device_liveness([device_check(picture=601, device=0, audible=0)])
        with self.assertRaises(ConversionError):
            supernintendo.validate_device_liveness([device_check(picture=600, device=0, audible=0)])

    def test_other_cartridges_and_short_probes_are_not_checked(self):
        silent = dict(picture=0, device=0, audible=0)
        supernintendo.validate_device_liveness([device_check(chip='none', mode=None, **silent)])
        supernintendo.validate_device_liveness([device_check(chip='dsp1', mode='command_model', **silent)])
        supernintendo.validate_device_liveness([device_check(frames=1199, **silent)])
        supernintendo.validate_device_liveness([{'scenario': 'demo', 'frames': 12000}])  # ordinary game, no device fields

    def test_missing_or_malformed_evidence_never_validates(self):
        for field in supernintendo.LIVENESS_FIELDS:
            missing = device_check()
            del missing[field]
            with self.assertRaisesRegex(ConversionError, 'missing'):
                supernintendo.validate_device_liveness([missing])
            for bad in (None, True, '5', 1.5):
                with self.assertRaises(ConversionError):
                    supernintendo.validate_device_liveness([dict(device_check(), **{field: bad})])


class PackingRecord(unittest.TestCase):
    def test_records_both_identities_and_the_upx_header(self):
        with tempfile.TemporaryDirectory() as folder:
            unpacked, published = Path(folder, 'a.exe'), Path(folder, 'b.exe')
            unpacked.write_bytes(b'MZ' + b'x' * 1000)
            published.write_bytes(b'MZ' + b'UPX!' + b'y' * 100)
            record = packing.packing_record(packing.file_identity(unpacked), published)
            self.assertEqual(record['unpacked'], {'bytes': 1002, 'sha256': hashlib.sha256(unpacked.read_bytes()).hexdigest()})
            self.assertEqual(record['published']['bytes'], 106)
            self.assertEqual(record['published']['sha256'], hashlib.sha256(published.read_bytes()).hexdigest())
            self.assertTrue(record['packed'])
            self.assertEqual((record['packer'], record['version']), ('UPX', packing.UPX_VERSION))
            self.assertEqual(record['size_ratio'], round(106 / 1002, 4))
            self.assertEqual(record['compared_on'], 'unpacked build executable')
            published.write_bytes(unpacked.read_bytes())
            self.assertFalse(packing.packing_record(packing.file_identity(unpacked), published)['packed'])


class AuthoredRoutes(unittest.TestCase):
    def test_expansion_of_repeated_blocks(self):
        events = snes_routes.expand(((0, 0, 0), ('rep', 10, 20, 3, ((0, 8, 0), (4, 0, 0)))))
        self.assertEqual(events, ((0, 0, 0), (10, 8, 0), (14, 0, 0), (30, 8, 0), (34, 0, 0), (50, 8, 0), (54, 0, 0)))

    def test_invalid_events_are_rejected(self):
        for events in (((5, 0, 0), (5, 1, 0)), ((5, 0, 0), (4, 1, 0)), ((0, 70000, 0),), ((0, -1, 0),), ((0, 0.5, 0),),
                       ((True, 0, 0),), (), tuple((n, n & 1, 0) for n in range(snes_routes.LINE_LIMIT + 1))):
            with self.assertRaises(ValueError):
                snes_routes.expand(events)

    def test_the_table_is_exact_rom_data_and_valid(self):
        self.assertEqual(len(snes_routes.ROUTES), 6)
        titles = set()
        for sha in snes_routes.ROUTES:
            self.assertRegex(sha, '^[0-9a-f]{64}$')
            routes = snes_routes.authored_routes(sha)
            self.assertEqual(len(routes), len(snes_routes.route_entries(sha)))
            self.assertEqual(routes[0].name, 'authored')
            self.assertEqual(len({route.name for route in routes}), len(routes))
            for route, route_entry in zip(routes, snes_routes.route_entries(sha)):
                titles.add(route.title.split(', two players')[0])
                self.assertEqual((route.console, route.continues_from), ('snes', None))
                self.assertLess(route.events[-1][0], route.frames)
                self.assertLessEqual(route.frames, 18000)
                self.assertEqual(route.events[0][:2], (0, 0))
                self.assertTrue(route_entry['reaches'])
                # Only the SNES pad bits are used, and the first frame releases everything.
                allowed = 0
                for bit in SNES_BITS.values():
                    allowed |= bit
                self.assertTrue(all(p1 & ~allowed == 0 and p2 & ~allowed == 0 for _, p1, p2 in route.events))
        self.assertEqual(titles, {'Star Fox (USA)', 'Star Fox 2 (USA)', 'Stunt Race FX (USA)',
                                  "Super Mario World 2 - Yoshi's Island (USA)", 'Vortex (USA)', 'Dirt Racer (Europe)'})
        # Only Stunt Race FX has a second route (its two-controller mode); the others have one.
        self.assertEqual({sha: [route.name for route in snes_routes.authored_routes(sha)]
                          for sha in snes_routes.ROUTES if len(snes_routes.route_entries(sha)) > 1},
                         {STUNT_RACE_FX: ['authored', 'authored-2p']})

    def test_the_prototype_and_unknown_roms_have_no_route(self):
        self.assertEqual(snes_routes.authored_routes('be4d3bd755ac6e5ac6061fa1c528f5ff5b1a1b539a44aadf4ee03168e1ff11f9'), ())
        self.assertEqual(snes_routes.authored_routes('0' * 64), ())

    def test_the_script_is_the_replay_format_and_hashes_stably(self):
        route = snes_routes.authored_routes(STUNT_RACE_FX)[0]
        lines = route.script().splitlines()
        self.assertEqual(route.name, 'authored')
        self.assertEqual(lines[0], '0 0 0')
        self.assertEqual(lines[-1], '3000 1 0')          # B held to the end: mask 1
        self.assertEqual(len(lines), 22)
        self.assertEqual(route.script_sha256(), hashlib.sha256(route.script().encode('ascii')).hexdigest())
        metadata = route.metadata()
        self.assertEqual((metadata['kind'], metadata['scenario'], metadata['frames']), ('authored', 'authored', 6000))
        self.assertEqual(metadata['script_sha256'], route.script_sha256())
        json.dumps(metadata)
        with tempfile.TemporaryDirectory() as folder:
            path = write_route(route, folder)
            self.assertEqual(path.name, 'authored-inputs.txt')
            self.assertEqual(path.read_bytes(), route.script().encode('ascii'))

    def test_a_replay_script_is_accepted_by_the_host_format_rules(self):
        # console16_main.c: strictly increasing frames, each below the scenario length.
        for sha in snes_routes.ROUTES:
            for route in snes_routes.authored_routes(sha):
                frames = [event[0] for event in route.events]
                self.assertEqual(frames, sorted(set(frames)))
                self.assertLess(frames[-1], route.frames)

    def test_stunt_race_fx_has_a_two_controller_route(self):
        first, second = snes_routes.authored_routes(STUNT_RACE_FX)
        self.assertEqual((first.name, second.name), ('authored', 'authored-2p'))
        self.assertEqual((first.frames, second.frames), (6000, 12000))
        self.assertNotEqual(first.script_sha256(), second.script_sha256())
        # The first route is the one of the published reports: 22 lines, pad 2 never used.
        self.assertEqual(len(first.events), 22)
        self.assertTrue(all(p2 == 0 for _, _, p2 in first.events))
        # Both pads act in the second route: pad 1 alone starts the menus, pad 2 picks its car,
        # then both drive (B held, steering on each pad).
        self.assertIn((1110, 0, 8), second.events)
        driving = [event for event in second.events if 2400 <= event[0] < 7000]
        self.assertTrue(any(p1 & 0x40 for _, p1, _ in driving) and any(p2 & 0x40 for _, _, p2 in driving))
        self.assertTrue(any(p1 & 0x80 for _, p1, _ in driving) and any(p2 & 0x80 for _, _, p2 in driving))
        self.assertTrue(all(p1 & 1 and p2 & 1 for _, p1, p2 in driving))
        self.assertLess(len(second.events), snes_routes.LINE_LIMIT)
        metadata = second.metadata()
        self.assertEqual((metadata['scenario'], metadata['kind'], metadata['frames']), ('authored-2p', 'authored', 12000))
        json.dumps(metadata)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(write_route(second, folder).name, 'authored-2p-inputs.txt')

    def test_several_routes_need_unique_valid_scenario_names(self):
        def entry(**extra):
            return {'title': 'Fixture', 'frames': 100, 'reaches': 'nothing', 'events': ((0, 0, 0), (5, 8, 0)), **extra}
        sha = '2' * 64
        table = {
            'unnamed': (entry(name='authored'), entry()),
            'duplicate': (entry(name='authored'), entry(name='authored')),
            'probe name': (entry(name='authored'), entry(name='demo')),
            'random route name': (entry(name='authored'), entry(name='long-2')),
            'file name': (entry(name='authored'), entry(name='../x')),
            'capital': (entry(name='authored'), entry(name='Second')),
        }
        for label, routes in table.items():
            with self.subTest(label), unittest.mock.patch.dict(snes_routes.ROUTES, {sha: routes}):
                with self.assertRaises(ValueError):
                    snes_routes.authored_routes(sha)
        with unittest.mock.patch.dict(snes_routes.ROUTES, {sha: (entry(name='authored'), entry(name='authored-2p'))}):
            self.assertEqual([route.name for route in snes_routes.authored_routes(sha)], ['authored', 'authored-2p'])
        # A single entry is still one route named `authored`, whatever its shape.
        with unittest.mock.patch.dict(snes_routes.ROUTES, {sha: entry()}):
            self.assertEqual([route.name for route in snes_routes.authored_routes(sha)], ['authored'])
        with unittest.mock.patch.dict(snes_routes.ROUTES, {sha: (entry(),)}):
            self.assertEqual([route.name for route in snes_routes.authored_routes(sha)], ['authored'])


class PackedCheckTool(unittest.TestCase):
    def test_routes_are_regenerated_from_the_report_and_must_match_it(self):
        from tools import snes_packed_check
        sha = STUNT_RACE_FX
        route, second = snes_routes.authored_routes(sha)
        report = {'rom': {'sha256': sha}, 'advanced_scan': {'long_routes': [], 'authored_routes': [route.metadata()]}}
        with tempfile.TemporaryDirectory() as folder:
            scripts = snes_packed_check.route_scripts(report, Path(folder))
            self.assertEqual(set(scripts), {'authored'})
            self.assertEqual(Path(scripts['authored']).read_text(), route.script())
            report['advanced_scan']['authored_routes'][0]['script_sha256'] = '0' * 64
            with self.assertRaises(SystemExit):
                snes_packed_check.route_scripts(report, Path(folder))
            # Both routes of the exact ROM are regenerated, each from its own scenario name.
            report['advanced_scan']['authored_routes'] = [route.metadata(), second.metadata()]
            scripts = snes_packed_check.route_scripts(report, Path(folder))
            self.assertEqual(set(scripts), {'authored', 'authored-2p'})
            self.assertEqual(Path(scripts['authored-2p']).read_text(), second.script())
            self.assertEqual(Path(scripts['authored']).read_text(), route.script())
            # A report naming a route this converter does not have is refused.
            report['advanced_scan']['authored_routes'][1]['scenario'] = 'authored-3p'
            with self.assertRaises(SystemExit):
                snes_packed_check.route_scripts(report, Path(folder))

    def test_random_route_seed_must_match(self):
        from tools import snes_packed_check
        from retrorecomp.random_routes import long_routes
        sha = '1' * 64
        (route,) = long_routes('snes', sha, count=1, frames=18000)
        entry = route.metadata()
        report = {'rom': {'sha256': sha}, 'advanced_scan': {'long_routes': [entry]}}
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(set(snes_packed_check.route_scripts(report, Path(folder))), {'long-1'})
            entry['seed'] = 'other'
            with self.assertRaises(SystemExit):
                snes_packed_check.route_scripts(report, Path(folder))

    def test_report_is_found_beside_the_executable(self):
        from tools import snes_packed_check
        with tempfile.TemporaryDirectory() as folder:
            reports = Path(folder, 'datas', 'reports', 'Game-1')
            reports.mkdir(parents=True)
            (reports / 'conversion-report.json').write_text('{}')
            self.assertEqual(snes_packed_check.find_report(Path(folder, 'Game.exe'), None),
                             reports / 'conversion-report.json')
            with self.assertRaises(SystemExit):
                snes_packed_check.find_report(Path(folder, 'x', 'Game.exe'), None)


if __name__ == '__main__':
    unittest.main()
