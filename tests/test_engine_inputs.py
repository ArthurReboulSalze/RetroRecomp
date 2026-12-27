"""An engine key says which code qualified a path, so it must see every file that code is made from.

For each 68000 machine whose key is a digest of files (`NATIVE_INPUTS`, hashed at run time) and of a revision (`GENERATOR_SOURCES`, pinned by
tests/*_generator_pins.json), this collects what its generators read: the files of native/ their strings name, the files those and the hashed
ones include, and the project's modules they import. Each must be in the key's lists or in `OUTSIDE`, with the reason why no path can notice it.
A new input fails here until one or the other is written."""
from __future__ import annotations

import ast
from fnmatch import fnmatch
import importlib
from pathlib import Path
import re
import tempfile
import unittest

from retrorecomp import pinned_text
from retrorecomp.core import ConversionError

ROOT = Path(__file__).resolve().parents[1]
NATIVE = [path.relative_to(ROOT).as_posix() for path in (ROOT / 'native').rglob('*') if path.is_file()]

HELPERS = 'writes, locates or builds: it decides no generated text (a strict replacement refuses, a part that is cut is hashed)'
HOST = 'the player around the machine: window, sound output, pads, menus, saves'
DEVICE = 'a device beside the CPU: a path is an address and the words found there, checked against this same machine at each conversion'
RECOMPILER = "the instruction bodies of the Mega Drive recompiler, which this machine replaces by its own CPU's"
MNEMONICS = 'the names of the mnemonics, from the pinned recompiler; the bodies are Hatari\'s'
TYPES = 'the declared shape of a profile (types only)'
COMMON = {f'retrorecomp/{name}.py': HELPERS for name in
          ('conversion_common', 'core', 'engine_checkouts', 'library', 'neogeo_build', 'paths', 'pinned_text', 'platforms')}

# File or pattern -> the reason it is in no key. A pattern that matches nothing any more fails too.
OUTSIDE = {
    'x68': COMMON | {
        'native/x68000_machine/base74/*.[ch]': DEVICE,
        'native/x68000_machine/base74/alias/*': DEVICE,
        'native/x68000_machine/base74/m68000/m68000.h': DEVICE,
        'native/x68000_machine/base74/x11/*': HOST,
        'native/save_read.h': HOST, 'native/save_set_aside.[ch]': HOST,
        'native/neogeo_decode.c': "the Neo Geo's decoder: the X68000 has its own (decode.c)",
        'native/m68000_backend.h': "included by neogeo_reference.h, which the runner's text does not keep",
        'native/neogeo_reference.h': "its include is replaced by observe.h in the runner's text",
        'native/runtime_feedback.h': HOST,
        'native/md_prefetch.h': 'included by md_prefetch.inc outside the part the runner takes',
        'retrorecomp/dense_tables.py': "the Neo Geo's step maps; the X68000's index is written by m68k_observed.py",
        'retrorecomp/m68000_decoder_tool.py': 'the clock estimate of the other decoders; decode.c takes none',
        'retrorecomp/neogeo.py': "reads the Neo Geo's cartridge files",
        'retrorecomp/systems/specs.py': TYPES,
        'retrorecomp/x68000_media.py': 'packs the disks of an export',
        'tools/x68000_reference.py': 'fetches the pinned sources (their revision is in the key) and packs the export',
        'tools/x68000_state_hardware.py': 'quick states',
    },
    'cps1': COMMON | {
        'native/cps1_eeprom.[ch]': DEVICE,
        'native/cps1_oki.[ch]': DEVICE,
        'native/cps1_opm.*': DEVICE,
        'native/cps1_qsound.[ch]': DEVICE,
        'native/x68000_machine/base74/alias/m68000/musashi/m68k.h': "the X68000's; the CPS-1 includes the pinned Musashi's own m68k.h",
        'native/md_decode_dump.c': "the Mega Drive's decoder, built beside; the CPS-1 runs neogeo_decode.c",
        'native/md_prefetch.h': 'included by md_prefetch.inc outside the part the CPS-1 takes',
        'native/md_timing.h': 'included by md_prefetch.inc outside the part the CPS-1 takes',
        'native/cps1_probe.c': 'the observation run',
        'native/cps1_host.[ch]': HOST, 'native/cps1_main.c': HOST, 'native/cps1_persistence.[ch]': HOST, 'native/audio_*.h': HOST,
        'native/autofire.h': HOST, 'native/console16_*.[ch]': HOST, 'native/display_settings.h': HOST, 'native/embedded_resources.h': HOST,
        'native/font*.h': HOST, 'native/game_options.h': HOST, 'native/gun16.h': HOST, 'native/neogeo_host.h': HOST,
        'native/hostkit/hostkit_home.h': HOST,      # by game_options.h: where a bundle's game keeps its files
        'native/neogeo_persistence.h': HOST, 'native/platform_io.[ch]': HOST, 'native/retro_*.[ch]': HOST, 'native/runtime_*': HOST,
        'native/save_read.h': HOST, 'native/save_set_aside.[ch]': HOST, 'native/scale2x.h': HOST, 'native/scanline*.h': HOST, 'native/snes_timing.h': HOST, 'native/xbr_*.h': HOST,
        'retrorecomp/artwork.py': HOST, 'retrorecomp/hostkit.py': HOST, 'retrorecomp/metadata.py': HOST, 'retrorecomp/resources.py': HOST,
        'retrorecomp/cps1_board.py': "the board of one set, written in the game's own files and part of its identity",
        'retrorecomp/cps1_catalogue.py': 'the catalogue of the sets, part of the identity of a game',
        'retrorecomp/feedback.py': "the player's report", 'retrorecomp/knowledge.py': 'gives the paths to the generator; it writes no code',
        'retrorecomp/megadrive.py': "reads the Mega Drive's cartridge files", 'retrorecomp/neogeo.py': "reads the Neo Geo's cartridge files",
    },
    'megacd': COMMON | {
        'native/md_prefetch.h': 'included by md_prefetch.inc outside the part the Mega-CD takes',
        'native/md_timing.h': 'included by md_prefetch.inc outside the part the Mega-CD takes',
        'native/megacd_machine/megacd_backup.[ch]': HOST, 'native/megacd_machine/megacd_main.c': HOST, 'native/megacd_machine/megacd_state.c': HOST,
        'native/megacd_machine/retro_console16.h': HOST,
        'native/megacd_machine/megacd_disc.[ch]': DEVICE, 'native/megacd_machine/megacd_format.c': DEVICE,
        'native/megacd_machine/megacd_gun.[ch]': DEVICE, 'native/megacd_machine/megacd_sound.*': DEVICE,
        'native/megacd_machine/megacd_z80.[ch]': "the sound Z80, which has no path in the key's section", 'native/z80_board_cpu.h': "the sound Z80",
        'native/megacd_machine/megacd_no_steps.c': 'the empty table of a build without steps', 'native/megacd_machine/megacd_probe.c': 'the observation run',
        'native/x68000_machine/*': "a file of the same name (machine.c) and its includes, the X68000's",
        'native/cart_save.h': HOST, 'native/console16_state.h': HOST, 'native/cps1_host.h': HOST, 'native/disc_pack.h': HOST,
        'native/embedded_resources.h': HOST, 'native/gun16.[ch]': HOST, 'native/neogeo_host.h': HOST, 'native/platform_io.h': HOST,
        'native/retro_console16.h': HOST, 'native/runtime_*.h': HOST, 'native/snes_timing.h': HOST,
        'retrorecomp/disc_pack.py': HOST, 'retrorecomp/gun16_runtime.py': DEVICE, 'retrorecomp/guns16.py': DEVICE,
        'retrorecomp/z80_boards.py': "the sound Z80, which has no path in the key's section",
    },
    'atarist': COMMON | {
        'native/atarist_machine/atarist_snapshot.h': HOST, 'native/display_settings.h': HOST, 'native/embedded_resources.h': HOST,
        'native/hostkit/*': HOST, 'native/platform_io.h': HOST, 'native/retro_menu.h': HOST, 'native/runtime_*.h': HOST,
        'native/save_read.h': HOST, 'native/save_set_aside.[ch]': HOST,
        'native/disk_loading.h': HOST, 'native/wide_digest.h': HOST,
        'native/audio_cushion.h': HOST, 'native/scanline*.h': HOST, 'native/xbr_*.h': HOST,      # by hostkit_internal.h
        'retrorecomp/atarist_hatari_rollback.py': "a match's snapshots",
        'retrorecomp/m68000.py': MNEMONICS, 'retrorecomp/m68000_state_rules.py': RECOMPILER, 'retrorecomp/neogeo_codegen.py': RECOMPILER,
        'retrorecomp/systems/specs.py': TYPES,
    },
    'amiga': COMMON | {
        'retrorecomp/m68000.py': RECOMPILER, 'retrorecomp/m68000_state_rules.py': RECOMPILER, 'retrorecomp/neogeo_codegen.py': RECOMPILER,
        'retrorecomp/m68k_media_knowledge.py': 'reads the records; its table of lengths is pinned by tests/test_amiga_knowledge.py',
        'retrorecomp/systems/specs.py': TYPES,
    },
}


def _named(text: str) -> list[str]:
    """The files of native/ a string of a generator names: by path, by folder or by file name."""
    text = text.strip('/')
    if not text or ' ' in text or '\n' in text or text == 'CMakeLists.txt':
        return []
    if text.startswith('native/'):
        return [text] if text in NATIVE else [name for name in NATIVE if name.startswith(text + '/')]
    if '.' not in text.rsplit('/', 1)[-1]:
        return []
    return [name for name in NATIVE if name == 'native/' + text] or [name for name in NATIVE if name.endswith('/' + text)]


def _imported(tree: ast.AST) -> set[str]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = (node.module or '').replace('.', '/')
            if node.level:
                base = f'retrorecomp/{base}' if base else 'retrorecomp'
            found |= {base + '.py'} | {f'{base}/{alias.name}.py' for alias in node.names}
        elif isinstance(node, ast.Import):
            found |= {alias.name.replace('.', '/') + '.py' for alias in node.names}
    return {name for name in found if name.startswith(('retrorecomp/', 'tools/')) and (ROOT / name).is_file()}


def _docstrings(tree: ast.AST) -> set[int]:
    return {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
            and node.body and isinstance(node.body[0], ast.Expr)}


def inputs(sources, native) -> set[str]:
    """Every file of the project the generators `sources` name or import, and what those and the hashed `native` files include."""
    modules, files = set(), set(native)
    for source in sources:
        tree = ast.parse((ROOT / source).read_text(encoding='utf-8'))
        modules |= _imported(tree)
        prose = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
                files.update(_named(node.value))
    waiting = list(files)
    while waiting:
        name = waiting.pop()
        if not name.endswith(('.c', '.h', '.inc', '.cpp')):
            continue
        for include in re.findall(r'^\s*#\s*include\s*"([^"]+)"', (ROOT / name).read_text(encoding='utf-8'), re.M):
            beside = (ROOT / name).parent / include
            found = beside.resolve().relative_to(ROOT).as_posix() if beside.is_file() else 'native/' + include
            if found in NATIVE and found not in files:
                files.add(found)
                waiting.append(found)
    return modules | files


def missing(sources, native, outside) -> list[str]:
    return sorted(name for name in inputs(sources, native) - set(sources) - set(native) if not any(fnmatch(name, pattern) for pattern in outside))


class EngineInputTests(unittest.TestCase):
    def test_every_file_an_engine_is_built_from_is_in_its_key_or_has_a_reason(self):
        for system, outside in OUTSIDE.items():
            with self.subTest(system=system):
                module = importlib.import_module(f'retrorecomp.{system}_knowledge')
                self.assertEqual(missing(module.GENERATOR_SOURCES, module.NATIVE_INPUTS, outside), [],
                                 f'{system}: add the file to NATIVE_INPUTS (hashed) or GENERATOR_SOURCES (pinned) and raise GENERATOR_REVISION if a path '
                                 'could notice, or write in OUTSIDE why none can')

    def test_no_reason_outlives_its_file(self):
        for system, outside in OUTSIDE.items():
            module = importlib.import_module(f'retrorecomp.{system}_knowledge')
            rest = inputs(module.GENERATOR_SOURCES, module.NATIVE_INPUTS) - set(module.GENERATOR_SOURCES) - set(module.NATIVE_INPUTS)
            for pattern in outside.keys() - COMMON.keys():
                with self.subTest(system=system, pattern=pattern):
                    self.assertTrue(any(fnmatch(name, pattern) for name in rest), 'nothing of the engine matches it: remove it')

    def test_a_file_left_out_is_found(self):
        # The four omissions of the review of 22 December 2026: found again when the key does without them.
        for system, name in (('x68', 'native/md_exception_decode.h'), ('cps1', 'native/md_exception_decode.h'),
                             ('megacd', 'retrorecomp/megacd_engine.py'), ('megacd', 'native/md_exception_decode.h')):
            with self.subTest(system=system, name=name):
                module = importlib.import_module(f'retrorecomp.{system}_knowledge')
                sources = [source for source in module.GENERATOR_SOURCES if source != name]
                native = [source for source in module.NATIVE_INPUTS if source != name]
                self.assertIn(name, missing(sources, native, OUTSIDE[system]))


class PartTests(unittest.TestCase):
    def digest_after(self, module, name: str, old: str, new: str) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / name
            target.parent.mkdir(parents=True)
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertEqual(text.count(old), 1)
            target.write_text(text.replace(old, new), encoding='utf-8')
            return module.text_digest(name), module.text_digest(name, Path(folder))

    def test_only_the_part_the_x68000_takes_of_the_neo_geo_text_is_hashed(self):
        from retrorecomp import x68_knowledge
        name = 'native/neogeo_native.c'
        text = (ROOT / name).read_text(encoding='utf-8')
        end = 'void rr_ng_native_bind(void)'
        same, after = self.digest_after(x68_knowledge, name, end, end + ' /* the chained run */')
        self.assertEqual(same, after)
        first = text.splitlines()[0]
        same, after = self.digest_after(x68_knowledge, name, first + '\n', first + '\n\n')
        self.assertNotEqual(same, after)

    def test_only_the_multiply_and_divide_clocks_of_the_prefetch_text_are_hashed(self):
        from retrorecomp import cps1_knowledge, megacd_knowledge, x68_knowledge
        begin, end = pinned_text.ARITHMETIC_CLOCKS
        for module in (cps1_knowledge, megacd_knowledge, x68_knowledge):
            same, after = self.digest_after(module, 'native/md_prefetch.inc', end, '/* the prefetch */ ' + end)
            self.assertNotEqual(same, after)          # still before the end of the part
            same, after = self.digest_after(module, 'native/md_prefetch.inc', end, end + ' ')
            self.assertEqual(same, after)
            same, after = self.digest_after(module, 'native/md_prefetch.inc', begin, begin + ' ')
            self.assertNotEqual(same, after)

    def test_a_part_that_moved_is_refused(self):
        self.assertEqual(pinned_text.cut('a <b> c </b> d', '<b>', '</b>'), '<b> c ')
        self.assertEqual(pinned_text.cut('a </b> d', '', '</b>'), 'a ')
        for text in ('a c </b>', '<b> c', '<b><b> </b>', '<b> </b></b>', '</b> <b>'):
            with self.subTest(text=text), self.assertRaises(ConversionError):
                pinned_text.cut(text, '<b>', '</b>')


if __name__ == '__main__':
    unittest.main()
