"""The saved queue keeps what reading each file found (queue_state, `ident`), across updates of the converter: as long as
`READING_REVISION` is the same. This test holds that promise: it follows, from the sources, everything the recognition of a file
reaches (`batch.identify_all`, every machine's hooks and the functions, classes and constants they use, wherever they are) and
compares each piece's form with the pinned ones (tests/reading_pins.json).

It failed: a piece of the recognition changed. Two ways out, after reading what changed:
- the same files can now give another machine, title, identity or refusal: raise `queue_state.READING_REVISION`, then write the pins
  (players' queues are read again, once, at their first start after the update);
- every file gives what it gave: write the pins with the same revision.

    python -B -m tests.test_reading_revision --write
"""
from __future__ import annotations

import ast
import builtins
import hashlib
import json
import sys
import unittest
from functools import lru_cache
from pathlib import Path

from retrorecomp import queue_state

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / 'retrorecomp'
PINS = Path(__file__).with_name('reading_pins.json')
# Where a scan enters, and what decides without being named by it: the preparers are imported by name, the arcade catalogues are data.
ENTRIES = ('retrorecomp.batch:identify_all', 'retrorecomp.queue_import:prepare_path', 'retrorecomp.neogeo_homebrew:unlisted_set',
           'retrorecomp.disc_digests:known_identity', 'retrorecomp.disc_digests:remember_identity', 'retrorecomp.catalogue_pins:*',
           'retrorecomp.scummvm_build:SCUMMVM_REV', 'retrorecomp.pcecd_build:LIBCHDR_REV')
# The questions a scan asks of a machine's profile (systems/*.py), whoever answers them.
HOOKS = ('identify_path', 'identify_content', 'identify_playlist', 'identify_image', 'refine_match', 'read_rom', 'variants',
         'default_video_mode', 'identify', 'extensions', 'claimed_by_content', 'title_from_romset', 'media_kinds', 'available')
# Followed no further: what they do is not how a file is recognised (the export a row already has and the core it runs on, its readable title, the words said,
# the building of a reader's tool, how many processors it takes).
OUTSIDE = frozenset('retrorecomp' + ('.' + name if name else '') for name in (
    '', 'report_folders', 'game_titles', 'i18n', 'library', 'publishing', 'report_schema', 'paths', 'data_places', 'compilation_inputs', 'toolchain',
    'conversion_common', 'core_budget', 'updater', 'platforms', 'timings', 'anvil', 'pcecd_build',
    'machine_cores'))
# Of these, only what reads a file or says which reader is built.
ONLY = {'retrorecomp.core': ('ConversionError', 'Rom', '_read_rom', 'read_rom', 'read_game_gear_rom'),
        'retrorecomp.scummvm_build': ('SCUMMVM_REV',)}


class Module:
    """A module's top-level definitions, by name, and where its imported names come from (at its top or inside a function)."""

    def __init__(self, name: str, path: Path):
        self.name, self.package = name, name if path.name == '__init__.py' else name.rpartition('.')[0]
        tree = ast.parse(path.read_text(encoding='utf-8'))
        self.defined: dict[str, list[ast.AST]] = {}
        self.imported: dict[str, tuple[str, str]] = {}
        for node in tree.body:
            for name in _bound(node):
                self.defined.setdefault(name, []).append(node)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                base = self.base(node)
                for alias in node.names:
                    self.imported.setdefault(alias.asname or alias.name, (base, alias.name))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    self.imported.setdefault((alias.asname or alias.name).split('.')[0], (alias.name, ''))

    def base(self, node: ast.ImportFrom) -> str:
        if not node.level:
            return node.module or ''
        parts = self.package.split('.')
        parts = parts[:len(parts) - node.level + 1]
        return '.'.join(parts + ([node.module] if node.module else []))


def _bound(node) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [leaf.id for target in targets for leaf in ast.walk(target) if isinstance(leaf, ast.Name)]
    if isinstance(node, (ast.If, ast.Try, ast.With, ast.For)):
        return [name for child in ast.iter_child_nodes(node) if isinstance(child, ast.stmt) for name in _bound(child)]
    return []


@lru_cache(maxsize=None)
def module(name: str) -> Module | None:
    if not name.startswith('retrorecomp'):
        return None
    place = ROOT.joinpath(*name.split('.'))
    path = place / '__init__.py' if place.is_dir() else place.with_suffix('.py')
    return Module(name, path) if path.is_file() else None


class _NoWords(ast.NodeTransformer):
    """A definition without its docstrings: a comment or a sentence changed is no change."""

    def visit(self, node):
        self.generic_visit(node)
        body = getattr(node, 'body', None)
        if (isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
        return node


def form(nodes) -> str:
    import copy
    return hashlib.sha256('\n'.join(ast.dump(_NoWords().visit(copy.deepcopy(node))) for node in nodes).encode()).hexdigest()[:12]


def reached() -> dict[str, str]:
    """{module:name: its form} of everything the recognition reaches."""
    waiting, forms = list(ENTRIES), {}
    for path in sorted((PACKAGE / 'systems').glob('*.py')):
        name = 'retrorecomp.systems' + ('' if path.stem == '__init__' else '.' + path.stem)
        for defined, nodes in module(name).defined.items():
            for node in nodes:
                if isinstance(node, ast.ClassDef) and any(hook in _members(node) for hook in HOOKS):
                    waiting.append(f'{name}:{defined}')
    while waiting:
        key = waiting.pop()
        if key in forms:
            continue
        place, _, name = key.partition(':')
        found = module(place)
        if found is None or (place in OUTSIDE and key not in ENTRIES) or name not in ONLY.get(place, (name,)):
            continue
        if name == '*':
            waiting.extend(f'{place}:{defined}' for defined in found.defined)
            continue
        if name not in found.defined:
            if name in found.imported:                      # a name the module only hands on
                base, original = found.imported[name]
                waiting.append(f'{base}:{original}' if module(f'{base}.{original}') is None else f'{base}.{original}:*')
            continue
        nodes = found.defined[name]
        if place.startswith('retrorecomp.systems.') and any(isinstance(node, ast.ClassDef) for node in nodes):
            nodes = [_questions(node) if isinstance(node, ast.ClassDef) else node for node in nodes]
        forms[key] = form(nodes)
        for node in nodes:
            waiting.extend(_uses(found, node))
    return forms


def _members(node: ast.ClassDef) -> dict:
    return {name: child for child in node.body for name in _bound(child)}


def _questions(node: ast.ClassDef) -> ast.ClassDef:
    """A machine's profile as a scan sees it: the hooks it is asked, and the methods of its own they call."""
    members = _members(node)
    kept, waiting = {}, [hook for hook in HOOKS if hook in members]
    while waiting:
        name = waiting.pop()
        if name in kept or name not in members:
            continue
        kept[name] = members[name]
        waiting.extend(leaf.attr for leaf in ast.walk(members[name]) if isinstance(leaf, ast.Attribute)
                       and isinstance(leaf.value, ast.Name) and leaf.value.id in ('self', 'cls'))
    return ast.ClassDef(name=node.name, bases=node.bases, keywords=node.keywords, body=[child for child in node.body if child in kept.values()]
                        or [ast.Pass()], decorator_list=node.decorator_list, type_params=[])


def _uses(found: Module, node) -> set[str]:
    """The definitions a piece names: in its own module, imported, or through a module it imported (`psx_disc.open_disc`)."""
    used = set()
    for leaf in ast.walk(node):
        if isinstance(leaf, ast.Attribute) and isinstance(leaf.value, ast.Name) and leaf.value.id in found.imported:
            base, original = found.imported[leaf.value.id]
            inner = f'{base}.{original}' if original else base
            if module(inner) is not None:
                used.add(f'{inner}:{leaf.attr}')
        elif isinstance(leaf, ast.Name) and not hasattr(builtins, leaf.id):
            if leaf.id in found.defined:
                used.add(f'{found.name}:{leaf.id}')
            elif leaf.id in found.imported:
                base, original = found.imported[leaf.id]
                if original and module(f'{base}.{original}') is None:
                    used.add(f'{base}:{original}')
    return used


def pinned() -> dict:
    return json.loads(PINS.read_text(encoding='utf-8'))


def changes(before: dict, now: dict) -> list[str]:
    return ([f'changed: {key}' for key in sorted(before.keys() & now.keys()) if before[key] != now[key]]
            + [f'new: {key}' for key in sorted(now.keys() - before.keys())] + [f'gone: {key}' for key in sorted(before.keys() - now.keys())])


class ReadingRevision(unittest.TestCase):
    def test_the_recognition_of_a_file_is_the_one_its_revision_was_given_for(self):
        pins = pinned()
        found = changes(pins['pieces'], reached())
        self.assertEqual(found[:20], [], f'{len(found)} pieces of the recognition changed since the pins of revision {pins["revision"]}. '
                         + __doc__.split('It failed', 1)[1])
        self.assertEqual(pins['revision'], queue_state.READING_REVISION, 'the number changed: write the pins with it')

    def test_it_follows_the_readers_and_not_the_converters(self):
        places = {key.partition(':')[0] for key in pinned()['pieces']}
        for reader in ('batch', 'format_routing', 'systems.lookup', 'psx_disc', 'amiga_whdload', 'megadrive_rom', 'snes_rom', 'n64', 'nes',
                       'gameboy', 'x68000_media', 'catalogue_pins', 'queue_import'):
            self.assertIn('retrorecomp.' + reader, places)
        for other in ('retrorecomp', 'retrorecomp.m68000', 'retrorecomp.megadrive_codegen', 'retrorecomp.artwork', 'retrorecomp.ui_bridge'):
            self.assertNotIn(other, places, 'a change there says nothing of how a file is recognised')

    def test_a_changed_test_of_a_reader_is_seen_and_a_changed_sentence_is_not(self):
        read = lambda text: form(ast.parse(text).body)
        self.assertEqual(read('def a(x):\n    """One."""\n    return x[0] == 1'), read('def a(x):\n    # two\n    """Two."""\n    return x[0] == 1'))
        self.assertNotEqual(read('def a(x):\n    return x[0] == 1'), read('def a(x):\n    return x[0] == 2'))

    def test_the_readings_of_the_release_before_are_read(self):
        self.assertEqual(queue_state.READING_OF_VERSION.get('1.15.6'), 1)


if __name__ == '__main__':
    if sys.argv[1:] == ['--write']:
        now = reached()
        if PINS.is_file():
            print('\n'.join(changes(pinned()['pieces'], now)) or 'nothing changed')
        PINS.write_text(json.dumps({'revision': queue_state.READING_REVISION, 'pieces': now}, indent=0, sort_keys=True) + '\n',
                        encoding='utf-8', newline='\n')
    else:
        unittest.main()
