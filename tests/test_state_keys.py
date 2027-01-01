"""A machine's quick-state key moves only when the move is declared.

A quick state loads in a game whose key is the one it was written under, and is refused by every other build. Most keys hash the text of
native files and of converter modules, import lines included, so an edit that changes nothing in a game can refuse every player's quick
states. `tests/state_keys.json` holds the keys of the last release; a key that differs needs a line in its `moves`: the release that ships
it, the machines, why, and where the change is told. `new` lists the keys that release did not have. It failed? Keep the key when the machine's code did not really change (put the import
line back), else add that line and tell the players. Once a release is recorded (tools/release_stamps.py --write),
`python -B -m tests.test_state_keys --write` starts the file again from it. A machine whose engine is not in `.deps` keeps its line and its
declared move then, and is named in `kept`: the same command where the engine is, on the released tree, fills it in. Each time the command refuses a
tree that is not the released one and an engine that is not the pinned text (`refusal`, which the tests ask too: none orders a command that would
refuse); a skip then names the line that still waits.

Here: the machines on the 16-bit family's quick-state file, and the NES. No ROM, no compiler; the keys that hash a patched engine (NES,
Mega-CD, 32X) are compared where the pinned checkout is in `.deps`, without an edit, and named in a skip elsewhere. Not here: the Amiga, Atari ST, C64, N64 and X68000, whose keys hold the
stamp of the build (their states are refused each time tests/stamp_moves.json declares them), and the machines whose key is a layout name
written by hand. Windows only: elsewhere a key also names its system."""
import ast
import contextlib
import functools
import importlib
import io
import json
import os
import platform
import re
import subprocess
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
# The keys that also hold the compiled code of converter modules (core.module_fingerprint): one source gives another code under another Python
# (neogeo_build, alone of 558 modules, between 3.14.5 and 3.14.11). The released converter carries one Python, `python` in the file.
COMPILED = frozenset(('ng', 'snes', 'cps1', 'cps2'))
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


MISSING = 'no pinned engine in .deps'


def not_pinned(checkout: Path, revision: str, parts=()) -> str:
    """What a checkout has that its pin has not ('' when nothing): a key made from it is no player's. Files git does not know count, a build stages headers
    by pattern; so does a submodule of `parts` that is not there."""
    def git(*arguments):
        done = subprocess.run(['git', '-C', str(checkout), *arguments], capture_output=True, text=True, encoding='utf-8', errors='replace',
                              stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return done.stdout.strip() if done.returncode == 0 else None
    head = git('rev-parse', 'HEAD')
    if head != revision:
        return f'{checkout.name} in .deps is at {(head or "no revision")[:12]}, not at its pin {revision[:12]}'
    if git('status', '--porcelain', '--untracked-files=normal', '--ignore-submodules=none') != '':
        return f'{checkout.name} in .deps has local changes'
    lost = [part for part in parts if not (checkout / part / '.git').exists()]
    return f'{checkout.name} in .deps lacks {", ".join(lost)}' if lost else ''


@functools.cache
def fault(system: str) -> str:
    """Why the machine's key cannot be made here: the engine it hashes is not in `.deps` (MISSING), or is there and is not the pinned text. '' when it can."""
    if system == 'nes':
        folder, revision, parts = 'nesrecomp', module('nes').ENGINE_REV, ()
    elif system == 'megacd':
        engine = module('megacd_engine')
        folder, revision, parts = 'segacdrecomp', engine.SEGACD_REV, [path for path, *_ in engine.SUBMODULES]
    elif system == 's32x':
        (_, revision, folder), parts, sh2 = module('engine_checkouts').REPOSITORIES['md'], (), module('sh2_core')
        if not sh2.present():
            return f'{sh2.directory().name} in .deps is not the pinned text' if sh2.directory().is_dir() else MISSING
    else:
        return ''
    return not_pinned(DEPS / folder, revision, parts) if (DEPS / folder).is_dir() else MISSING


def edited() -> dict:
    """{machine: what its engine in `.deps` has that the pin has not}."""
    return {system: why for system in ('nes', 'megacd', 's32x') if (why := fault(system)) not in ('', MISSING)}


def keys() -> dict:
    """{machine, or machine/what tells its keys apart: key} of this tree; None where the engine is absent or not the pinned one."""
    disc, game = SimpleNamespace(sha256='c' * 64), 'c' * 64
    cps, cdi = key(module('cps1_build').state_config(disc, 'Test')), module('cdi_build').state_config
    found = {'md': console16('md'), 'snes': console16('snes'), 'ng': neogeo(), 'cps1': cps, 'cps2': cps,
             'pce': key(module('pce_build').state_config(disc, 'Test')),
             'pcecd': key(module('pce_build').state_config(disc, 'Test', module('pcecd_build').GAME_FILES)),
             'cdi': key(cdi(game, 'Test', 'e' * 64, True)), 'cdi/video-cartridge': key(cdi(game, 'Test', 'e' * 64, True, 'f' * 64)),
             'psx': key(module('psx_build').state_config(game, 'Test', 'ntsc', None)),
             **{name + suffix: key(module('amiga_cd32_build').state_config(console, game, 'Test', SimpleNamespace(kickstart=b'k', extended=b'e'), False,
                                                                           engine(console).sources))
                for name, console in module('amiga_cd32_build').CONSOLES.items()
                for suffix, engine in (('', module('amiga_cd32_conversion').VAmiga), ('/chips', module('amiga_cd32_chips').Chips))},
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
        found[system] = None if fault(system) else function()
    return found


def last_release() -> str:
    return max(compatibility.load(ROOT / compatibility.RESOURCE), key=lambda version: tuple(map(int, version.split('.'))))


def changed_since(release: str, names) -> list:
    """The machines of `names` whose stamps in this tree are not the ones the release recorded: their keys are not the release's either."""
    published = compatibility.load(ROOT / compatibility.RESOURCE)[release]

    def moved(name: str) -> bool:
        machine, _, unit = name.partition('/')
        unit = unit if unit in stamp_units.units(machine) else ''           # else what tells the keys of one machine apart
        there = published.get(f'{machine}/{unit}' if unit else machine, {})
        return any(there.get(part) != stamp for part, stamp in compilation_inputs.role_stamps(machine, unit).items())
    return [name for name in names if moved(name)]


def refusal(document: dict, now: dict, release: str, engines: dict, changed=changed_since) -> str:
    """Why `--write` would record nothing here, '' when it would. The tests that name the command ask this too. The tree is the released one when each key
    the file already has from `release` is the same, and when the stamps of every other machine are the ones recorded. `engines` is `edited()`."""
    again = document['since'] == release
    kept = document.get('kept', ())
    if again and not kept:
        return (f'tests/state_keys.json already starts from {release}, the last release recorded: run tools/release_stamps.py --write first. A key that '
                'moved since then needs a line in `moves`.')
    if wrong := [f'{name} ({why})' for name, why in engines.items() if not again or name in kept]:
        return f'A key made from an engine that is not the pinned one is no player\'s: {", ".join(wrong)}. Put the pinned text back, or take the engine away.'
    if again and not any(now.get(name) for name in kept):
        return f'{release} is recorded, but for {", ".join(kept)}: {MISSING} here either.'
    if lost := [name for name, value in now.items() if value is None and name not in document['keys']]:
        return 'No pinned engine in .deps and no line to keep for ' + ', '.join(lost)
    settled = set(document['keys']) - set(kept) if again else set()
    here = {name for name, value in now.items() if value}
    if other := sorted({name for name in settled & here if now[name] != document['keys'][name]} | set(changed(release, sorted(here - settled)))):
        return (f'This is not the tree of {release} ({", ".join(other)} changed since): run it on that tree, or keys would be recorded as published '
                'while no player has them.')
    return ''


def recorded(document: dict, now: dict, release: str, engines: dict, changed=changed_since) -> dict:
    """The file started again from `release`, the last one recorded, whose tree has the keys `now`."""
    if why := refusal(document, now, release, engines, changed):
        raise ValueError(why)
    again = document['since'] == release
    waiting = [name for name in (document['kept'] if again else now) if not now.get(name)]
    keys = {name: value for name, value in now.items() if value and (not again or name in document['kept'])}
    lines = document['keys'] if again else {name: document['keys'].get(name) for name in now}
    return {**document, 'since': release, 'keys': {**lines, **keys}, 'new': document['new'] if again else [], 'kept': waiting,
            'moves': [{**entry, 'machines': left} for entry in document['moves']
                      if (left := [name for name in entry['machines'] if (name not in keys if again else name in waiting)])]}


def forgotten(document: dict, now: dict, published) -> list:
    """The keys of this tree without a line, but those of a machine the last release did not have."""
    return sorted(name for name in now if name not in document['keys'] and name not in document['new']
                  and any(name.partition('/')[0] == machine.partition('/')[0] for machine in published))


COMMAND = 'python -B -m tests.test_state_keys --write'


@unittest.skipUnless(os.name == 'nt', 'a key names its system everywhere but on Windows')
class StateKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.now, cls.edited = json.loads(KEYS.read_text(encoding='utf-8')), keys(), edited()
        cls.moved = {name for name, was in cls.data['keys'].items() if cls.now.get(name, 'gone') not in (was, None)}
        cls.absent = {name for name, value in cls.now.items() if value is None}
        cls.declared = {name for entry in cls.data['moves'] for name in entry['machines']}
        cls.apart = set() if platform.python_version() == cls.data['python'] else (cls.moved & COMPILED) - cls.declared
        cls.moved -= cls.apart

    def test_every_moved_key_is_declared(self):
        self.assertEqual(sorted(self.moved - self.declared), [], f'the quick states of {self.data["since"]} would be refused without a line in '
                         'tests/state_keys.json. ' + __doc__.split('It failed? ', 1)[1].split('Once a release')[0])

    def test_every_declared_key_moved(self):
        self.assertEqual(sorted(self.declared - self.moved - self.absent), [], 'declared in tests/state_keys.json, but the key is the published one')

    def test_the_file_starts_from_the_last_release_and_says_why(self):
        if self.data['since'] != (release := last_release()):
            self.fail(f'{release} is recorded and tests/state_keys.json is not: {COMMAND}. ' + refusal(self.data, self.now, release, self.edited))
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
        if missing := sorted(self.absent - set(self.edited)):
            missing = [f'{MISSING}: ' + ', '.join(missing)]
        if self.apart:
            missing.append(f'compiled by Python {platform.python_version()}, the release by {self.data["python"]}: ' + ', '.join(sorted(self.apart)))
        if reasons := [*missing, *(f'{name}, whose engine is not the pinned one ({why})' for name, why in sorted(self.edited.items()))]:
            self.not_compared('; '.join(reasons))

    def test_no_line_waits_for_an_engine_that_is_here(self):
        waiting = [name for name in self.data['kept'] if self.now.get(name)]
        if not waiting:
            return
        why = refusal(self.data, self.now, last_release(), self.edited)
        self.assertTrue(why, f'the engine of {", ".join(waiting)} is here and its line can be filled in: {COMMAND}')
        self.not_compared(f'the line is still the one before {self.data["since"]}: {", ".join(waiting)}. {why}')

    def not_compared(self, reason: str):
        """A skip said in every run: unittest gives a reason with -v only, and tools/run_tests.py repeats such a line in its summary."""
        print('\nNOT COMPARED, ' + reason, file=sys.stderr)
        self.skipTest('NOT COMPARED, ' + reason)


def nothing_changed(release, names):
    return []


class RecordTests(unittest.TestCase):
    """What `--write` does, on a small file."""
    FILE = {'since': '1.0.0', 'keys': {'md': 'a', 'megacd': 'b'}, 'new': ['cdi'],
            'moves': [{'release': '1.0.1', 'machines': ['md', 'megacd'], 'why': 'w', 'change': 'docs/'}]}
    THERE = {'md': 'A', 'megacd': 'B', 'cdi': 'C'}

    def write(self, document, now, release='1.0.1', engines=None, changed=nothing_changed):
        return recorded(document, now, release, engines or {}, changed)

    def kept(self):
        return self.write(self.FILE, {**self.THERE, 'megacd': None})

    def test_the_file_starts_again_from_the_recorded_release(self):
        self.assertEqual(self.write(self.FILE, self.THERE), {'since': '1.0.1', 'keys': self.THERE, 'new': [], 'kept': [], 'moves': []})

    def test_nothing_is_written_before_the_release_is_recorded(self):
        with self.assertRaisesRegex(ValueError, 'release_stamps.py'):
            self.write(self.FILE, self.THERE, '1.0.0')

    def test_the_first_write_of_a_release_is_on_its_tree_too(self):
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(md changed'):
            self.write(self.FILE, self.THERE, changed=lambda release, names: [name for name in names if name == 'md'])

    def test_a_machine_without_its_engine_keeps_its_line_until_the_engine_is_there(self):
        kept = self.kept()
        self.assertEqual((kept['keys'], kept['kept']), ({'md': 'A', 'megacd': 'b', 'cdi': 'C'}, ['megacd']))
        self.assertEqual([entry['machines'] for entry in kept['moves']], [['megacd']])      # its line is of the release before: still a declared move
        filled = self.write(kept, self.THERE)
        self.assertEqual((filled['keys'], filled['kept'], filled['moves']), (self.THERE, [], []))
        with self.assertRaisesRegex(ValueError, 'release_stamps.py'):
            self.write(filled, self.THERE)
        with self.assertRaisesRegex(ValueError, 'but for megacd: no pinned engine'):
            self.write(kept, {**self.THERE, 'megacd': None})

    def test_a_kept_line_is_filled_on_the_released_tree_only(self):
        kept, later = self.kept(), {**self.THERE, 'megacd': 'moved again'}
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(megacd changed'):           # only its own key moved: its stamps say so
            self.write(kept, later, changed=lambda release, names: list(names))
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(md changed'):
            self.write(kept, {**later, 'md': 'other'})
        with self.assertRaisesRegex(ValueError, r'not the tree of 1.0.1 \(cdi changed'):
            self.write(kept, {**later, 'cdi': 'other'})

    def test_no_key_is_made_from_an_engine_that_is_not_the_pinned_one(self):
        engines = {'megacd': 'segacdrecomp in .deps has local changes'}
        now = {**self.THERE, 'megacd': None}                                # what `keys` gives then
        for document in (self.FILE, self.kept()):
            with self.assertRaisesRegex(ValueError, r'megacd \(segacdrecomp in .deps has local changes\)'):
                self.write(document, now, engines=engines)
        kept = self.write(self.FILE, {**self.THERE, 'md': None})            # an engine no line waits for refuses nothing
        self.assertEqual(self.write(kept, {**now, 'md': 'A'}, engines=engines)['kept'], [])

    def test_the_command_is_ordered_only_where_it_records(self):
        """A later tree that has the engine, once the release was recorded without it: a skip with the refusal of the command, never its order."""
        case = StateKeyTests('test_no_line_waits_for_an_engine_that_is_here')
        case.data, case.now, case.edited = self.kept(), self.THERE, {}
        here = patch.multiple(sys.modules[__name__], last_release=lambda: '1.0.1', refusal=lambda *arguments: real(*arguments, nothing_changed))
        real = refusal
        with here, contextlib.redirect_stderr(io.StringIO()) as said:
            with self.assertRaisesRegex(AssertionError, 'can be filled in: python'):
                case.test_no_line_waits_for_an_engine_that_is_here()
            case.now = {**self.THERE, 'md': 'moved in the next release'}
            with self.assertRaisesRegex(unittest.SkipTest, r'NOT COMPARED, .*: megacd\. This is not the tree of 1.0.1 \(md changed'):
                case.test_no_line_waits_for_an_engine_that_is_here()
        self.assertEqual(said.getvalue().count('NOT COMPARED'), 1)
        with self.assertRaisesRegex(ValueError, 'not the tree'):
            self.write(case.data, case.now)
        self.assertEqual(self.write(case.data, self.THERE)['kept'], [])

    def test_the_stamps_tell_the_released_tree(self):
        own = {'game': 'g', 'host': 'h', 'build': 'b'}
        releases = {'1.0.1': {'megacd': {**own, 'rows': 'r'}, 's32x': own, 'cdi': own, 'konami/base': own}}
        stamps = {('megacd', ''): own, ('s32x', ''): {**own, 'game': 'later'}, ('nes', ''): own, ('cdi', ''): own, ('konami', 'base'): own,
                  ('konami', 'xmen'): own}
        with patch.object(compatibility, 'load', return_value=releases), \
                patch.object(compilation_inputs, 'role_stamps', lambda system, unit='': stamps[system, unit]):
            self.assertEqual(changed_since('1.0.1', ['megacd', 's32x', 'nes', 'cdi/video-cartridge', 'konami/base', 'konami/xmen']),
                             ['s32x', 'nes', 'konami/xmen'])

    def test_the_pinned_text_of_an_engine(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = Path(folder) / 'engine'

            def git(*arguments):
                return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', '-C', str(engine), *arguments],
                                      capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.strip()
            engine.mkdir()
            git('init', '-q')
            (engine / 'machine.h').write_text('int a;\n')
            git('add', '.')
            git('commit', '-q', '-m', 'one')
            pin = git('rev-parse', 'HEAD')
            self.assertEqual(not_pinned(engine, pin), '')
            self.assertIn('not at its pin 0000', not_pinned(engine, '0' * 40))
            self.assertIn('lacks core', not_pinned(engine, pin, ['core']))
            (engine / 'new.h').write_text('int b;\n')                        # a header git does not know: a build stages it by pattern
            self.assertIn('local changes', not_pinned(engine, pin))
            (engine / 'new.h').unlink()
            (engine / 'machine.h').write_text('int a; /* edited */\n')
            self.assertIn('local changes', not_pinned(engine, pin))
            git('commit', '-q', '-a', '-m', 'two')
            self.assertIn('not at its pin', not_pinned(engine, pin))
            self.assertIn('no revision', not_pinned(Path(folder) / 'none', pin))

    def test_a_removed_line_is_seen(self):
        now = {'md': 'A', 'megacd': None, 'cdi': 'C', 'cdi/more': 'D', 'later': 'E'}
        self.assertEqual(forgotten(self.FILE, now, ('md', 'megacd', 'cdi')), ['cdi/more'])
        self.assertEqual(forgotten({**self.FILE, 'keys': {}}, now, ('md', 'megacd', 'cdi')), ['cdi/more', 'md', 'megacd'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--write']:
        if os.name != 'nt':
            raise SystemExit('The keys are recorded on Windows: elsewhere a key names its system.')
        try:
            document = recorded(before := json.loads(KEYS.read_text(encoding='utf-8')), keys(), last_release(), edited())
        except ValueError as refusal:
            raise SystemExit(str(refusal)) from None
        if document['since'] != before['since']:
            document['python'] = platform.python_version()
        KEYS.write_text(json.dumps(document, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        print(f'{KEYS.name}: {len(document["keys"])} keys of {document["since"]}')
        if document['kept']:
            print('NOT recorded, no pinned engine in .deps: ' + ', '.join(document['kept']) + '. Their lines are those of the release before; run this '
                  'again on this tree where the engines are.')
    else:
        unittest.main()
