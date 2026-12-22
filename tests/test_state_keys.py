"""A machine's quick-state key moves only when the move is declared.

A quick state loads in a game whose key is the one it was written under, and is refused by every other build. Most keys hash the text of
native files and of converter modules, import lines included, so an edit that changes nothing in a game can refuse every player's quick
states. `tests/state_keys.json` holds the keys of the last release; a key that differs needs a line in its `moves`: the release that ships
it, the machines, why, and where the change is told. `new` lists the keys that release did not have. It failed? Keep the key when the machine's code did not really change (put the import
line back), else add that line and tell the players. Once a release is recorded (tools/release_stamps.py --write),
`python -B -m tests.test_state_keys --write` starts the file again from it. A machine whose engine is not in `.deps` keeps its line and its
declared move then, and is named in `kept`: the same command where the engine is, on the released tree, fills it in. On any other tree it refuses
(the machine's stamps or another machine's key are not the release's), and a skip names the line that still waits.

Here: the machines on the 16-bit family's quick-state file, and the NES. No ROM, no compiler; the keys that hash a patched engine (NES,
Mega-CD, 32X) are compared where the pinned checkout is in `.deps`, and named in a skip elsewhere. Not here: the Amiga, Atari ST, C64, N64 and X68000, whose keys hold the
stamp of the build (their states are refused each time tests/stamp_moves.json declares them), and the machines whose key is a layout name
written by hand. Windows only: elsewhere a key also names its system."""
import ast
import contextlib
import importlib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import compatibility, compilation_inputs, stamp_units
from retrorecomp.paths import ASSETS, ROOT

KEYS = ROOT / 'tests' / 'state_keys.json'
DEPS = ROOT / '.deps'
NATIVE = ASSETS / 'native'


def module(name: str):
    return importlib.import_module('retrorecomp.' + name)


def key(text: str) -> str:
    return re.search(r'STATE_ABI "([0-9a-f]{64})"', text).group(1)


def console16(system: str) -> str:
    from retrorecomp.engine_checkouts import REPOSITORIES
    for name in ('snes_timing', 'snes_video', 'snes_cart', 'snes_dma', 'snes_bus', 'snes_ppu_bus', 'snes_chips'):
        module(name)
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        (project / ('retro_md_game.h' if system == 'md' else 'retro_snes_game.h')).write_text('#define X 1\n')
        module('console16_state').write_config(project, SimpleNamespace(sha256='d' * 64), system, 'Test', REPOSITORIES)
        return key((project / 'retro16_state_config.h').read_text(encoding='ascii'))


def neogeo() -> str:
    with patch('retrorecomp.neogeo.parse_neo', return_value=SimpleNamespace(sha256='a' * 64)), \
            patch('retrorecomp.neogeo.validate_bios', return_value={'sha256': 'b' * 64}):
        return key(module('neogeo_build').state_config(Path('cartridge.neo'), Path('neogeo.zip'), 'Test'))


def native(name: str) -> Path:
    """A staged file's source, by its path under native/ or, for the shared processors' and the YM2151's, by its name."""
    found = [NATIVE / name] if (NATIVE / name).is_file() else sorted(NATIVE.rglob(Path(name).name))
    if len(found) != 1:
        raise AssertionError(f'{name}: {len(found)} files of that name under native/')
    return found[0]


def arcade(system: str, build: str, **names) -> str:
    """The key of an arcade board. The files it hashes are written once, in the board's own `Build(...)` (its `state_sources`): read there."""
    board = module(build)
    call, = (node for node in ast.walk(ast.parse(Path(board.__file__).read_text(encoding='utf-8')))
             if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'Build')
    listed = next((word.value for word in call.keywords if word.arg == 'state_sources'), None) or call.args[3]
    files, = (part.iter for part in listed.args[0].generators)           # tuple(folder / name for name in FILES [if ...])
    wanted = [test for part in listed.args[0].generators for test in part.ifs]
    scope = {**vars(board), **names}
    chosen = eval(compile(ast.Expression(files), build, 'eval'), scope)
    chosen = [name for name in chosen if all(eval(compile(ast.Expression(test), build, 'eval'), {**scope, 'name': name}) for test in wanted)]
    return key(module('arcade_game').state_config(SimpleNamespace(system=system, state_number=1), 'c' * 64, 'Test',
                                                  SimpleNamespace(state_sources=[native(name) for name in chosen])))


def megacd() -> str:
    build, player = module('megacd_build'), module('megacd_player')
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        module('megacd_engine').stage(DEPS / 'segacdrecomp', project / 'engine')
        for name in (*build.MACHINE, *build.MACHINE_HEADERS, *player.PLAYER, 'z80_board_cpu.c'):
            own = NATIVE / 'megacd_machine' / name
            (project / name).write_bytes((own if own.is_file() else native(name)).read_bytes().replace(b'\r\n', b'\n'))
        build.stage_gun(project, None)
        return player.state_abi(project)


def sega32x() -> str:
    """The project of an empty cartridge, up to the decoder (a compiled tool): the translated steps after it are in no key."""
    build, cartridge = module('s32x_build'), module('cartridge16').Cartridge16
    steps = build.megadrive_codegen.generate_steps

    def undecoded(*arguments, **options):
        with patch.object(build.megadrive_codegen, 'decode', side_effect=StopIteration), contextlib.suppress(StopIteration):
            steps(*arguments, **options)
        return {'translated_instructions': 0, 'guarded_ram_variants': 0}

    data = bytes(0x100) + b'SEGA 32X'.ljust(0x100) + b'\x4e\x75'.ljust(0x3fe00, b'\0')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'empty.32x'
        path.write_bytes(data)
        with patch.object(build, '_layout'), patch.object(build, '_resources', return_value={}), patch.object(build.megadrive_z80, 'generate'), \
                patch.object(build.megadrive_codegen, 'generate_steps', undecoded), \
                patch.object(build.s32x_patch, 'EDITS', [edit for edit in build.s32x_patch.EDITS if not edit[0].startswith('steps/')]):
            build.stage(project := Path(folder) / 'project', cartridge(path, data, 's32x', 'Test', 'ntsc', 'linear'), DEPS / 'segagenesisrecomp',
                        Path('none'), emit=lambda text: None)
        return key((project / 'retro16_state_config.h').read_text(encoding='ascii'))


def nes() -> str:
    with tempfile.TemporaryDirectory() as folder:
        return key((module('nes_machine').prepare_machine(Path(folder), DEPS / 'nesrecomp') / 'nes_state_abi.h').read_text())


def absent(system: str) -> bool:
    """The machine's key hashes an engine that is not in `.deps`."""
    return not {'nes': lambda: (DEPS / 'nesrecomp').is_dir(), 'megacd': lambda: (DEPS / 'segacdrecomp').is_dir(),
                's32x': lambda: (DEPS / 'segagenesisrecomp').is_dir() and module('sh2_core').present()}.get(system, lambda: True)()


def keys() -> dict:
    """{machine, or machine/what tells its keys apart: key} of this tree; None where the engine is absent."""
    disc, game = SimpleNamespace(sha256='c' * 64), 'c' * 64
    cps, cdi = key(module('cps1_build').state_config(disc, 'Test')), module('cdi_build').state_config
    found = {'md': console16('md'), 'snes': console16('snes'), 'ng': neogeo(), 'cps1': cps, 'cps2': cps,
             'pce': key(module('pce_build').state_config(disc, 'Test')),
             'pcecd': key(module('pce_build').state_config(disc, 'Test', module('pcecd_build').GAME_FILES)),
             'cdi': key(cdi(game, 'Test', 'e' * 64, True)), 'cdi/video-cartridge': key(cdi(game, 'Test', 'e' * 64, True, 'f' * 64)),
             'psx': key(module('psx_build').state_config(game, 'Test', 'ntsc', None)),
             **{system: arcade(system, build) for system, build in (
                 ('gx400', 'gx400_board'), ('mitchell', 'mitchell_board'), ('sys24', 'sys24_board'), ('sys32', 'sys32_machine'), ('xboard', 'xboard_board'),
                 ('yboard', 'yboard_board'))}}
    konami = module('konami_machine')
    for unit in stamp_units.units('konami'):
        found['konami/' + unit] = arcade('konami', 'konami_machine', files=konami.native_files(konami.unit(unit)))
    for system, boards in (('sys16', ('SYSTEM_16A', 'SYSTEM_16B')), ('sys18', ('SYSTEM_18',))):
        for name in boards:
            found[f'{system}/{name.lower()}' if len(boards) > 1 else system] = arcade(system, 'sys16_project', board=getattr(module(system + '_board'), name))
    for system, function in (('nes', nes), ('megacd', megacd), ('s32x', sega32x)):
        found[system] = None if absent(system) else function()
    return found


def last_release() -> str:
    return max(compatibility.load(ROOT / compatibility.RESOURCE), key=lambda version: tuple(map(int, version.split('.'))))


def changed_since(release: str, names) -> list:
    """The machines of `names` whose stamps in this tree are not the ones the release recorded: their keys are not the release's either."""
    published = compatibility.load(ROOT / compatibility.RESOURCE)[release]
    return [name for name in names if any(published.get(name, {}).get(part) != stamp for part, stamp in compilation_inputs.role_stamps(name).items())]


def recorded(document: dict, now: dict, release: str, changed=changed_since) -> dict:
    """The file started again from `release`, the last one recorded, whose tree has the keys `now`."""
    absent = [name for name, value in now.items() if value is None]
    if document['since'] == release:
        kept = document.get('kept', ())
        filled = {name: now[name] for name in kept if now.get(name)}
        if not kept:
            raise ValueError(f'tests/state_keys.json already starts from {release}, the last release recorded: run tools/release_stamps.py --write '
                             'first. A key that moved since then needs a line in `moves`.')
        if not filled:
            raise ValueError(f'{release} is recorded, but for {", ".join(kept)}: no pinned engine in .deps here either.')
        if other := sorted({name for name, was in document['keys'].items() if name not in kept and now.get(name) not in (was, None)} | set(changed(release, filled))):
            raise ValueError(f'This is not the tree of {release} ({", ".join(other)} changed since): run it on that tree, or the keys of {", ".join(filled)} '
                             'would be recorded as published while no player has them.')
        return {**document, 'keys': {**document['keys'], **filled}, 'kept': [name for name in document['kept'] if name not in filled],
                'moves': [{**entry, 'machines': left} for entry in document['moves'] if (left := [name for name in entry['machines'] if name not in filled])]}
    if lost := [name for name in absent if name not in document['keys']]:
        raise ValueError('No pinned engine in .deps and no line to keep for ' + ', '.join(lost))
    return {**document, 'since': release, 'keys': {name: value or document['keys'][name] for name, value in now.items()}, 'new': [], 'kept': absent,
            'moves': [{**entry, 'machines': left} for entry in document['moves'] if (left := [name for name in entry['machines'] if name in absent])]}


def forgotten(document: dict, now: dict, published) -> list:
    """The keys of this tree without a line, but those of a machine the last release did not have."""
    return sorted(name for name in now if name not in document['keys'] and name not in document['new']
                  and any(name.partition('/')[0] == machine.partition('/')[0] for machine in published))


@unittest.skipUnless(os.name == 'nt', 'a key names its system everywhere but on Windows')
class StateKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.now = json.loads(KEYS.read_text(encoding='utf-8')), keys()
        cls.moved = {name for name, was in cls.data['keys'].items() if cls.now.get(name, 'gone') not in (was, None)}
        cls.absent = {name for name, value in cls.now.items() if value is None}
        cls.declared = {name for entry in cls.data['moves'] for name in entry['machines']}

    def test_every_moved_key_is_declared(self):
        self.assertEqual(sorted(self.moved - self.declared), [], f'the quick states of {self.data["since"]} would be refused without a line in '
                         'tests/state_keys.json. ' + __doc__.split('It failed? ', 1)[1].split('Once a release')[0])

    def test_every_declared_key_moved(self):
        self.assertEqual(sorted(self.declared - self.moved - self.absent), [], 'declared in tests/state_keys.json, but the key is the published one')

    def test_the_file_starts_from_the_last_release_and_says_why(self):
        self.assertEqual(self.data['since'], last_release(), 'record the release: python -B -m tests.test_state_keys --write')
        self.assertLessEqual(self.declared, set(self.data['keys']), 'a move is declared only for a key that was published')
        for entry in self.data['moves']:
            self.assertEqual(set(entry), {'release', 'machines', 'why', 'change'})
            self.assertTrue(entry['why'].strip() and entry['change'].startswith('docs/'))

    def test_no_machine_of_the_family_is_forgotten(self):
        from retrorecomp.stamp_inputs import RR16_FAMILY
        self.assertEqual({name.partition('/')[0] for name in self.now}, {*RR16_FAMILY, 'nes'})
        published = compatibility.load(ROOT / compatibility.RESOURCE)[self.data['since']]
        self.assertEqual(forgotten(self.data, self.now, published), [], 'without a line in tests/state_keys.json: put it back, or name in `new` a '
                                                                        'key the last release did not have')
        self.assertEqual(sorted({*self.data['keys'], *self.data['new']} - set(self.now)), [], 'a line of tests/state_keys.json no machine has')
        self.assertEqual(sorted(set(self.data['new']) & set(self.data['keys'])), [])

    def test_every_key_is_compared(self):
        if self.absent:
            self.not_compared('no pinned engine in .deps: ' + ', '.join(sorted(self.absent)))

    def test_no_line_waits_for_an_engine_that_is_here(self):
        waiting = [name for name in self.data['kept'] if self.now.get(name)]
        if not waiting:
            return
        since, command = self.data['since'], 'python -B -m tests.test_state_keys --write'
        self.assertTrue(changed_since(since, waiting), f'this tree is the one of {since} and has the engine of {", ".join(waiting)}: {command}')
        self.not_compared(f'the line is still the one before {since}: {", ".join(waiting)}. On the tree of {since}, with the engine in .deps: {command}')

    def not_compared(self, reason: str):
        """A skip said in every run: unittest gives a reason with -v only, and tools/run_tests.py repeats such a line in its summary."""
        print('\nNOT COMPARED, ' + reason, file=sys.stderr)
        self.skipTest('NOT COMPARED, ' + reason)


class RecordTests(unittest.TestCase):
    """What `--write` does, on a small file."""
    FILE = {'since': '1.0.0', 'keys': {'md': 'a', 'megacd': 'b'}, 'new': ['cdi'],
            'moves': [{'release': '1.0.1', 'machines': ['md', 'megacd'], 'why': 'w', 'change': 'docs/'}]}

    def test_the_file_starts_again_from_the_recorded_release(self):
        found = recorded(self.FILE, {'md': 'A', 'megacd': 'B', 'cdi': 'C'}, '1.0.1')
        self.assertEqual(found, {'since': '1.0.1', 'keys': {'md': 'A', 'megacd': 'B', 'cdi': 'C'}, 'new': [], 'kept': [], 'moves': []})

    def test_nothing_is_written_before_the_release_is_recorded(self):
        with self.assertRaisesRegex(ValueError, 'release_stamps.py'):
            recorded(self.FILE, {'md': 'A', 'megacd': 'B', 'cdi': 'C'}, '1.0.0')

    def test_a_machine_without_its_engine_keeps_its_line_until_the_engine_is_there(self):
        kept = recorded(self.FILE, {'md': 'A', 'megacd': None, 'cdi': 'C'}, '1.0.1')
        self.assertEqual((kept['keys'], kept['kept']), ({'md': 'A', 'megacd': 'b', 'cdi': 'C'}, ['megacd']))
        self.assertEqual([entry['machines'] for entry in kept['moves']], [['megacd']])      # its line is of the release before: still a declared move
        there = {'md': 'A', 'megacd': 'B', 'cdi': 'C'}
        filled = recorded(kept, there, '1.0.1', lambda *_: [])
        self.assertEqual((filled['keys'], filled['kept'], filled['moves']), (there, [], []))
        with self.assertRaisesRegex(ValueError, 'release_stamps.py'):
            recorded(filled, there, '1.0.1')
        with self.assertRaisesRegex(ValueError, 'but for megacd: no pinned engine'):
            recorded(kept, {**there, 'megacd': None}, '1.0.1')

    def test_a_kept_line_is_filled_on_the_released_tree_only(self):
        kept = recorded(self.FILE, {'md': 'A', 'megacd': None, 'cdi': 'C'}, '1.0.1')
        later = {'md': 'A', 'megacd': 'moved again', 'cdi': 'C'}
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(megacd changed'):           # only its own key moved: its stamps say so
            recorded(kept, later, '1.0.1', lambda release, names: list(names))
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(md changed'):
            recorded(kept, {**later, 'md': 'other'}, '1.0.1', lambda *_: [])
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(cdi changed'):
            recorded(kept, {**later, 'cdi': 'other'}, '1.0.1', lambda *_: [])

    def test_the_stamps_tell_the_released_tree(self):
        releases = {'1.0.1': {'megacd': {'game': 'g', 'host': 'h', 'build': 'b', 'rows': 'r'}, 's32x': {'game': 'g', 'host': 'h', 'build': 'b'}}}
        stamps = {'megacd': {'game': 'g', 'host': 'h', 'build': 'b'}, 's32x': {'game': 'later', 'host': 'h', 'build': 'b'}, 'nes': {'game': 'g', 'host': 'h', 'build': 'b'}}
        with patch.object(compatibility, 'load', return_value=releases), patch.object(compilation_inputs, 'role_stamps', stamps.get):
            self.assertEqual(changed_since('1.0.1', ['megacd', 's32x', 'nes']), ['s32x', 'nes'])

    def test_a_removed_line_is_seen(self):
        now = {'md': 'A', 'megacd': None, 'cdi': 'C', 'cdi/more': 'D', 'later': 'E'}
        self.assertEqual(forgotten(self.FILE, now, ('md', 'megacd', 'cdi')), ['cdi/more'])
        self.assertEqual(forgotten({**self.FILE, 'keys': {}}, now, ('md', 'megacd', 'cdi')), ['cdi/more', 'md', 'megacd'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--write']:
        if os.name != 'nt':
            raise SystemExit('The keys are recorded on Windows: elsewhere a key names its system.')
        try:
            document = recorded(json.loads(KEYS.read_text(encoding='utf-8')), keys(), last_release())
        except ValueError as refusal:
            raise SystemExit(str(refusal)) from None
        KEYS.write_text(json.dumps(document, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        print(f'{KEYS.name}: {len(document["keys"])} keys of {document["since"]}')
        if document['kept']:
            print('NOT recorded, no pinned engine in .deps: ' + ', '.join(document['kept']) + '. Their lines are those of the release before; run this '
                  'again on this tree where the engines are.')
    else:
        unittest.main()
