from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from retrorecomp import nes
from retrorecomp.batch import identify
from retrorecomp.core import ConversionError, run, toolchain
from retrorecomp.nes import _compare_references, _probe, _probe_routes, _write_probe_scripts, read_nes_rom
from retrorecomp.nes_codegen import prepare_compiler
from retrorecomp.nes_catalog import zapper_game
from retrorecomp.metadata import game_metadata
from retrorecomp.paths import ROOT
from retrorecomp.systems import profile_for_path


def cartridge(*, nes2=False, timing=0, battery=False):
    header = bytearray(16)
    header[:4] = b'NES\x1a'
    header[4] = 2
    header[5] = 1
    if nes2:
        header[7] = 0x08
        header[12] = timing
    if battery:
        header[6] |= 0x02
    return bytes(header) + bytes(2 * 16384 + 8192)


class NesProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_nes_zip_detected_without_writing_beside_source(self):
        source = self.root / 'Sample.zip'
        with ZipFile(source, 'w') as archive:
            archive.writestr('Sample.nes', cartridge())
        before = source.read_bytes()
        self.assertEqual(profile_for_path(source).id, 'nes')
        self.assertEqual(identify(source).system, 'nes')
        self.assertEqual(read_nes_rom(source).mapper, 0)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [source])

    def test_headered_bin_and_nes2_timing_are_separate_from_game_boy(self):
        source = self.root / 'Sample.bin'
        source.write_bytes(cartridge(nes2=True, timing=1))
        self.assertEqual(profile_for_path(source).id, 'nes')
        self.assertEqual(identify(source).video_hint, 'pal')
        self.assertEqual(read_nes_rom(source).video_standard, 'pal')

    def test_size_mismatch_is_rejected_before_compilation(self):
        source = self.root / 'Broken.nes'
        source.write_bytes(cartridge()[:-1])
        with self.assertRaisesRegex(ConversionError, 'declares'):
            read_nes_rom(source)

    def test_nes_timing_priority_and_uncertainty(self):
        cases = [('Sample (Europe).nes', cartridge(), 'pal', 'filename_region'),
                 ('Sample (USA, Europe).nes', cartridge(), 'ntsc', 'filename_region'),
                 ('Sample.nes', cartridge(), 'ntsc', 'default_guess'),
                 ('Sample (Europe).nes', cartridge(nes2=True), 'ntsc', 'nes2_header'),
                 ('Sample.nes', cartridge(nes2=True,timing=2), 'multi', 'nes2_header'),
                 ('Sample.nes', cartridge(nes2=True,timing=3), 'dendy', 'nes2_header')]
        for name, data, standard, origin in cases:
            with self.subTest(name=name, standard=standard, origin=origin):
                path=self.root/name; path.write_bytes(data)
                rom=read_nes_rom(path)
                self.assertEqual((rom.video_standard,rom.timing_source),(standard,origin))
        data=bytearray(cartridge()); data[9]=1
        path=self.root/'Sample (USA).nes'; path.write_bytes(data)
        self.assertEqual(read_nes_rom(path).timing_source,'ines_header')
        self.assertEqual(read_nes_rom(path).video_standard,'pal')

    def test_zapper_catalogue_exact_names_header_and_metadata(self):
        for name in ('Duck Hunt (World).zip', "Hogan's Alley.nes", 'Super Mario Bros. + Duck Hunt (USA).nes'):
            self.assertTrue(zapper_game(cartridge(),name))
        for name in ("Lone Ranger, The (USA).zip", "The Lone Ranger.nes", "Day Dreamin' Davey (USA).zip",
                     'Track & Field II (USA).zip', 'Mad City (Japan) (Translated En).nes', 'Gumshoe (USA, Europe).zip'):
            self.assertTrue(zapper_game(cartridge(), name), name)
        for name in ('Super Mario Bros.nes','Duck Tales.nes','Duck Hunt Fan Sequel.nes',
                     'Hunt for Red October, The (USA).zip'):
            self.assertFalse(zapper_game(cartridge(),name))
        # No CRC table: the same bytes under another name are not recognised (the catalogue holds no ROM-derived value).
        from retrorecomp import nes_catalog
        self.assertFalse(hasattr(nes_catalog, 'ZAPPER_PAYLOAD_CRCS'))
        data=bytearray(cartridge(nes2=True));data[15]=8
        self.assertTrue(zapper_game(bytes(data),'Unlabelled.nes'))
        data[15]=9  # Dual Zapper is a separate, unsupported accessory.
        self.assertFalse(zapper_game(bytes(data),'Unlabelled.nes'))
        info=game_metadata('Duck Hunt',False,'pal','nes',zapper=True)
        self.assertIn('Nintendo NES PAL',info['FileDescription'])
        self.assertIn('Zapper',info['Controls'])

    def test_the_four_score_games_are_known_by_header_or_exact_title_and_a_gun_game_never_is_one(self):
        from retrorecomp.nes_catalog import four_score_game
        for name in ('Gauntlet II (USA).zip', 'Super Off Road.nes', 'Nintendo World Cup (USA).nes', 'R.C. Pro-Am II (USA).zip',
                     'Nightmare on Elm Street, A (USA).zip', 'Bomberman II (USA).nes'):
            self.assertTrue(four_score_game(cartridge(), name), name)
        for name in ('Super Mario Bros.nes', 'Gauntlet.nes', 'Gauntlet II Fan Edition.nes', 'Duck Hunt (World).nes'):
            self.assertFalse(four_score_game(cartridge(), name), name)
        data = bytearray(cartridge(nes2=True)); data[15] = 2            # default expansion device: NES Four Score / Satellite
        self.assertTrue(four_score_game(bytes(data), 'Unlabelled.nes'))
        data[15] = 1                                                    # a standard controller
        self.assertFalse(four_score_game(bytes(data), 'Unlabelled.nes'))
        data[15] = 8                                                    # a Zapper: port 2 holds the gun
        self.assertFalse(four_score_game(bytes(data), 'Unlabelled.nes'))
        self.assertFalse(four_score_game(cartridge(), 'Gumshoe (USA).zip') or four_score_game(b'', 'Gauntlet II.nes'))

    def test_probe_accepts_zero_fallback_and_counts_other_interpretation(self):
        executable = self.root / 'game.exe'
        executable.write_bytes(b'fixture executable')
        seed = self.root / 'seeds.trace'
        trace_line = ('0 trace=0000000000000000 mem=AAAA PC=8000 A=00 X=00 Y=00 S=FD P=24 int=00 cycles=100 '
                      'hw=1111111111111111 pic=A1 snd=B1 aud=0')

        def answer(text):
            # The exported game writes its frame trace beside the output; the stand-in does the same.
            def fake(*arguments, **options):
                (self.root / 'boot-native.hash').write_text(trace_line + '\n', encoding='ascii')
                return text
            return fake
        with patch('retrorecomp.nes.run', side_effect=answer('mode=native frames=1 cycles=100 native_cycles=100 (100.0%)')):
            self.assertEqual(_probe(executable, self.root, 'boot', 1, seed)['interpreter_cycles'], 0)
        output = ('mode=native frames=1 cycles=100 native_cycles=90 (90.0%)\n'
                  '  interpreted: ROM 2 (2.0%)  RAM 3 (3.0%)  $2000-$7FFF 4 (4.0%)\n')
        with patch('retrorecomp.nes.run', side_effect=answer(output)):
            result = _probe(executable, self.root, 'boot', 1, seed)
            self.assertEqual(result['interpreter_cycles'], 9)
            self.assertEqual(result['non_dispatch_cycles'], 1)

    def test_probes_isolate_battery_saves_and_keep_differential_checks(self):
        executable = self.root / 'game.exe'
        executable.write_bytes(b'fixture executable')
        save_relative = Path('datas/games/cartridge.sav')
        existing_save = self.root / save_relative
        existing_save.parent.mkdir(parents=True)
        existing_save.write_bytes(b'existing player progress')
        launches = []
        mismatch = False
        audio_mode = 'same'

        def simulate_game(command, **kwargs):
            launched = Path(command[0])
            launches.append(launched.parent)
            self.assertEqual(launched.read_bytes(), executable.read_bytes())
            save = launched.parent / save_relative
            self.assertFalse(save.exists(), 'A probe inherited another run\'s battery RAM')
            save.parent.mkdir(parents=True)
            save.write_bytes(b'changed cartridge RAM')
            if '--hash-out' in command:
                output = Path(command[command.index('--hash-out') + 1])
                different = mismatch and '--interp-only' in command
                output.write_bytes(b'mismatch\n' if different else b'same state\n')
            if '--wav-out' in command:
                import wave
                output = Path(command[command.index('--wav-out') + 1])
                if audio_mode != 'missing' or '--interp-only' not in command:
                    with wave.open(str(output), 'wb') as wav:
                        wav.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
                        wav.writeframes(b'\x01\x00' if audio_mode == 'different' and '--interp-only' in command else b'\x00\x00')
            return 'mode=native frames=1 cycles=100 native_cycles=100 (100.0%)'

        with patch('retrorecomp.nes.run', side_effect=simulate_game):
            _probe(executable, self.root, 'coverage', 1, self.root / 'seeds.trace')
            result = _probe(executable, self.root, 'compare', 1,
                            self.root / 'seeds.trace', differential=True)
            self.assertTrue(result['internal_differential'])
            self.assertTrue(result['audio_pcm_match'])
            self.assertEqual(result['audio_samples'], 1)
            self.assertFalse((self.root / 'compare-native.wav').exists())
            mismatch = True
            with self.assertRaisesRegex(ConversionError, 'frame states differ'):
                _probe(executable, self.root, 'different', 1,
                       self.root / 'seeds.trace', differential=True)
            mismatch = False
            audio_mode = 'different'
            with self.assertRaisesRegex(ConversionError, 'audio samples differ'):
                _probe(executable, self.root, 'audio', 1, self.root / 'seeds.trace', differential=True)
            audio_mode = 'missing'
            # A successful old capture must not hide a failed new capture.
            (self.root / 'missing-reference.wav').write_bytes(b'stale')
            with self.assertRaisesRegex(ConversionError, 'invalid reference audio capture'):
                _probe(executable, self.root, 'missing', 1, self.root / 'seeds.trace', differential=True)
        self.assertEqual(existing_save.read_bytes(), b'existing player progress')
        self.assertEqual(len(set(launches)), 9)
        self.assertTrue(all(not folder.exists() for folder in launches))

    def test_references_run_side_by_side_without_learning_and_log_in_route_order(self):
        executable = self.root / 'game.exe'
        executable.write_bytes(b'fixture executable')
        routes = ('boot', 'play_right', 'play_left')
        commands, delayed = [], []

        def simulate_game(command, **kwargs):
            command = [str(item) for item in command]
            commands.append(command)
            trace = Path(command[command.index('--hash-out') + 1])
            trace.write_bytes(b'same state\n')
            import wave
            with wave.open(command[command.index('--wav-out') + 1], 'wb') as wav:
                wav.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\x00\x00')
            if '--interp-only' in command:
                scenario = trace.name.removesuffix('-reference.hash')
                if scenario == 'boot':
                    time.sleep(0.2)             # the first route ends last
                delayed.append(scenario)
                Path(kwargs['log']).write_text(scenario + '\n', encoding='utf-8')
            return 'mode=native frames=1 cycles=100 native_cycles=100 (100.0%)'

        with patch('retrorecomp.nes.run', side_effect=simulate_game), \
                patch('retrorecomp.core_budget.workers', return_value=3):
            rows = [_probe(executable, self.root, name, 1, self.root / 'seeds.trace', differential=True,
                           defer_reference=True) for name in routes]
            self.assertFalse(any(row['internal_differential'] for row in rows))
            self.assertFalse(any('--interp-only' in command for command in commands))
            _compare_references(executable, self.root, rows, dict.fromkeys(routes))
        self.assertTrue(all(row['internal_differential'] and row['audio_pcm_match'] for row in rows))
        references = [command for command in commands if '--interp-only' in command]
        self.assertEqual(len(references), 3)
        self.assertFalse(any('--miss-log' in command for command in references))
        self.assertEqual(delayed[-1], 'boot')
        self.assertEqual((self.root / 'validation.log').read_text(encoding='utf-8').split(), list(routes))
        self.assertEqual(list(self.root.glob('*-reference.log')), [])

    def test_routes_side_by_side_learn_what_one_after_the_other_does(self):
        executable = self.root / 'game.exe'
        executable.write_bytes(b'fixture executable')
        routes = ('boot', 'play_right', 'play_left')
        learned = {'boot': '4k:0:8000 3', 'play_right': '4k:0:8010 2', 'play_left': '4k:1:9000 1'}

        def learn(ram, workers):
            """The seed, the rows and the runs of each route; `ram`: the route that finds code in RAM."""
            seed, runs = self.root / 'seeds.trace', []
            seed.write_text('4k:0:C000 1\n', encoding='ascii')

            def simulate_game(command, **_kwargs):
                command = [str(item) for item in command]
                scenario = Path(command[command.index('--hash-out') + 1]).name.removesuffix('-native.hash')
                runs.append(scenario)
                Path(command[command.index('--hash-out') + 1]).write_bytes(b'state\n')
                log = Path(command[command.index('--miss-log') + 1])
                text = log.read_text(encoding='ascii')
                # As the game's sweep at the end of a run: an instruction that follows from an entry already in the log.
                followed = '# ram:0203:60\n' if scenario == 'play_left' and '# ram:0200:A9' in text else ''
                log.write_text(text + learned[scenario] + '\n' + followed +
                               ('# ram:0200:A9\n' if scenario == ram else ''), encoding='ascii')
                return 'mode=native frames=1 cycles=100 native_cycles=100 (100.0%)'

            with patch('retrorecomp.nes.run', side_effect=simulate_game), \
                    patch('retrorecomp.core_budget.workers', return_value=workers):
                rows = _probe_routes(executable, self.root, dict.fromkeys(routes), dict.fromkeys(routes, 1), seed,
                                     differential=False)
            self.assertEqual(list(self.root.glob('*-seeds.trace')), [])
            return (nes._seed_sites(seed), nes.ram_sites(seed), rows), sorted(runs)

        for ram in (None, 'boot', 'play_right', 'play_left'):
            with self.subTest(ram=ram):
                serial, once = learn(ram, 1)
                beside, runs = learn(ram, 3)
                self.assertEqual(beside, serial)
                again = {'boot': ['play_left', 'play_right'], 'play_right': ['play_left']}.get(ram, [])
                self.assertEqual((once, runs), (sorted(routes), sorted([*routes, *again])))

    def test_all_banks_have_native_entries_with_live_boundary_operands(self):
        engine = ROOT / '.deps/nesrecomp'
        if not (engine / 'recompiler/src/cyc_codegen.c').is_file():
            self.skipTest('Pinned NESRecomp checkout unavailable')
        cmake, generator = toolchain()
        compiler = prepare_compiler(engine, cmake, generator, lambda _message: None)
        config = self.root / 'game.toml'
        config.write_text('[game]\n', encoding='ascii')
        seeds = self.root / 'seeds.trace'
        seeds.write_text('4k:00:8FFE\n4k:01:9FFF\n4k:07:FFFE\n', encoding='ascii')
        for mapper, prg_banks in ((0, 2), (0, 1), (2, 2)):
            with self.subTest(mapper=mapper, prg_banks=prg_banks):
                header = bytearray(16)
                header[:4] = b'NES\x1a'
                header[4], header[5], header[6] = prg_banks, 1, mapper << 4
                prg = bytearray([0xEA] * (16384 * prg_banks))
                prg[0x0FFE:0x1001] = b'\x4c\xfe\x8f'  # JMP $8FFE, operand crosses $9000.
                prg[0x1FFF:0x2001] = b'\xa9\x42'  # LDA #$42, operand crosses $A000.
                prg[-6:] = b'\xfe\x8f' * 3  # NMI, reset, IRQ vectors.
                rom = self.root / f'mapper{mapper}-{prg_banks}.nes'
                rom.write_bytes(header + prg + bytes(8192))
                out = self.root / f'mapper{mapper}-{prg_banks}'
                out.mkdir()
                log = run([compiler, rom, '--game', config, '--cycle-accurate',
                           '--cycle-seed-file', seeds, '--output-prefix', 'game'], cwd=out)
                generated = '\n'.join(path.read_text(encoding='utf-8')
                                      for path in (out / 'generated').glob('game_cyc_b*.c'))
                for address in ('8FFE', '9FFF'):
                    if mapper == 0:
                        self.assertIn(f'case 0x{address}:', generated)
                    else:
                        self.assertNotIn(f'case 0x{address}:', generated)
                # Unobserved positions now use compact native bodies. They do
                # not require an address-specific hot block or another pass.
                self.assertTrue('case 0x8123:' not in generated)
                self.assertNotIn('case 0xFFFE:', generated)
                self.assertIn(f'Native PRG ROM positions: {len(prg)}/{len(prg)}', log)
                # A ROM position runs the body of the opcode the conversion read there (one body per
                # opcode, shared with RAM entries), after its fetch: operands on the live bus.
                dense = '\n'.join(path.read_text(encoding='utf-8')
                                  for path in (out / 'generated').glob('game_cyc_dense_*.c'))
                live = (out / 'generated/game_cyc_live.c').read_text(encoding='utf-8')
                umbrella = (out / 'generated/game_cyc.c').read_text(encoding='utf-8')
                self.assertIn('cpu_fetch_rom(cpu.pc, opcode)', dense)
                self.assertIn('cyc_live_bodies[opcode]();', dense)
                self.assertIn('static void live_A9(void)', live)
                self.assertIn('cpu_read((uint16_t)(pc + 1)', live)
                self.assertIn('rr_nes_dense_run(rr_nes_rom_opcodes[', umbrella)
                for source in (dense, live):
                    self.assertNotIn('cpu_interp_step', source)
                    self.assertNotIn('switch (opcode)', source)

    def test_nes2_pal_header_compiles_and_dendy_is_refused(self):
        # The pinned engine refused every NES 2.0 timing but 0 and 2 ("unsupported cartridge metadata"); the converter models PAL
        # itself, so PAL (1) and multi-region (2) compile, as does NTSC (0), and only Dendy (3) stays refused.
        engine = ROOT / '.deps/nesrecomp'
        if not (engine / 'recompiler/src/cyc_codegen.c').is_file():
            self.skipTest('Pinned NESRecomp checkout unavailable')
        cmake, generator = toolchain()
        compiler = prepare_compiler(engine, cmake, generator, lambda _message: None)
        config = self.root / 'game.toml'
        config.write_text('[game]\n', encoding='ascii')
        prg = bytearray([0xEA] * 32768)
        prg[-6:] = b'\x00\x80' * 3
        for timing, compiles in ((0, True), (1, True), (2, True), (3, False)):
            with self.subTest(timing=timing):
                header = bytearray(16)
                header[:4] = b'NES\x1a'
                header[4], header[5], header[7], header[12] = 2, 1, 0x08, timing
                rom = self.root / f'nes2-timing{timing}.nes'
                rom.write_bytes(bytes(header) + prg + bytes(8192))
                out = self.root / f'nes2-timing{timing}'
                out.mkdir()
                command = [compiler, rom, '--game', config, '--cycle-accurate', '--output-prefix', 'game']
                if compiles:
                    run(command, cwd=out)
                    self.assertTrue(any((out / 'generated').glob('game_cyc*.c')))
                else:
                    with self.assertRaisesRegex(ConversionError, 'unsupported cartridge metadata for mapper 0'):
                        run(command, cwd=out)

    def test_pal_header_patch_changes_only_the_timing_refusal(self):
        from retrorecomp.nes_codegen import patched_cart_header
        refusal = 'if (c->console || (c->nes2 && c->timing != 0 && c->timing != 2)) return false;'
        fallback = '    default: return c->submapper == 0;'
        self.assertEqual(patched_cart_header(refusal + '\n' + fallback),
                         'if (c->console || (c->nes2 && c->timing == 3)) return false;\n'
                         '    case 4: return c->submapper <= 3;\n' + fallback)
        with self.assertRaises(ConversionError):
            patched_cart_header('a header that no longer has the refusal')

    def test_gameplay_probes_keep_exercising_inputs_without_repeated_start(self):
        for frames in (12, 1800):
            for name, path in _write_probe_scripts(self.root, frames).items():
                if path is None:
                    continue
                with self.subTest(frames=frames, scenario=name):
                    events = [(int(line.split()[0]), set(line.split()[1].split('+')))
                              for line in path.read_text().splitlines()]
                    self.assertTrue(all(0 <= frame < frames for frame, _keys in events))
                    self.assertLessEqual(sum('START' in keys for _frame, keys in events), 1)
                    self.assertTrue(all(not {'LEFT', 'RIGHT'} <= keys for _frame, keys in events))
                    if frames == 1800:
                        tail = [keys for frame, keys in events if frame >= frames - 128]
                        self.assertTrue(any('A' in keys for keys in tail))
                        self.assertTrue(any('A' not in keys for keys in tail))
                        self.assertTrue(all('LEFT' in keys or 'RIGHT' in keys for keys in tail))

    def test_advanced_paths_are_deterministic_bounded_and_cover_both_ports(self):
        for frames in (12, 600, 3600):
            scripts=_write_probe_scripts(self.root,frames,advanced=True)
            self.assertEqual(len(scripts),6)
            first={name:path.read_bytes() for name,path in scripts.items() if path}
            _write_probe_scripts(self.root,frames,advanced=True)
            self.assertEqual(first,{name:path.read_bytes() for name,path in scripts.items() if path})
            for name,path in scripts.items():
                if not path:continue
                events=[line.split() for line in path.read_text().splitlines()]
                self.assertEqual([int(e[0]) for e in events],sorted(int(e[0]) for e in events))
                self.assertTrue(all(0<=int(e[0])<frames for e in events))
                for port in (1,2):
                    starts=0
                    for _,value in events:
                        tagged=value.startswith('2:')
                        if (port==2)!=tagged:continue
                        keys=set(value.split(':')[-1].split('+'))
                        starts+='START' in keys
                        self.assertFalse({'LEFT','RIGHT'}<=keys)
                        self.assertFalse({'UP','DOWN'}<=keys)
                    self.assertLessEqual(starts,1)
            if frames==3600:
                self.assertIn(b'2:RIGHT+B',first['select_confirm'])
                self.assertIn(b'DOWN',first['menu_confirm'])
                self.assertIn(b'LEFT+B',first['varied_play'])


if __name__ == '__main__':
    unittest.main()
