"""The three generators that translate a ROM whole write one body for the words that are no 68000 instruction, and that body reads the word.

`step_form` is what the key and the body of a step are made of. A generator that took one of the two from the instruction itself would give every such
word the vector of the first one met (line A taken as line F), or a body per word again. Here each generator runs whole on an authored program, with a
stand-in for the decoder and for the pinned interpreter text: no ROM, no compiler, no engine. What the compiled steps do is checked by
tools/neogeo_vector_selftest.py, cps1_vector_selftest.py and m68000_boards_selftest.py (nine authored words that take vector 4, 655 of lines A and F)."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from retrorecomp import cps1_codegen, m68000_boards, neogeo_codegen
from retrorecomp.engine_checkouts import REPOSITORIES

NAMES = {1: 'MN_NOP', 84: 'MN_ILLEGAL'}
VECTOR = 'unsigned line = ins->words[0] >> 12;'
BODIES = {'MN_NOP': 'return M68KI_OK;', 'MN_ILLEGAL': VECTOR + ' return M68KI_OK;'}
NONE = (0x4afc, 0x1008, 0xa123, 0xa124, 0xfece)         # ILLEGAL, a word no 68000 has, line A twice, line F
IN_RAM = 0xf00d
PROGRAM = b''.join(word.to_bytes(2, 'big') for word in (*NONE, 0x4e71)) + b'\x4e\x71' * 122
RECORDS = [{'offset': 0x10, 'words': f'{IN_RAM:04x}'}]
SOURCE = ('static uint32_t szmask(\n/* =====\nstatic uint8_t *s_exec_cov\n'
          'static int interp_popcount16(\n/* The emit_cycle_accounting\nstatic void interp_account_cycles(\n')


def instruction(address: int, word: int) -> dict:
    none = word != 0x4e71
    return dict(addr=address, mnemonic=84 if none else 1, size=-1, words=[word] + [0] * 7, word_count=1, byte_length=2, src_ea=0, dst_ea=0, reg=-1,
                imm32=0, target_addr=0, has_target=0, dst_is_ea=0, predec_mem_form=0, mem_shift=0)


def run(command, **_):
    """The decoder's command line (image, base, addresses, output), every even offset; git's one question."""
    if command[0] == 'git':
        return REPOSITORIES['md'][1]
    image, base = Path(command[1]).read_bytes(), int(command[2], 16)
    Path(command[4]).write_text(json.dumps([instruction(base + at, int.from_bytes(image[at:at + 2], 'big')) for at in range(0, len(image) - 1, 2)]))
    return ''


def swapped(data: bytes) -> bytes:
    return b''.join(data[at:at + 2][::-1] for at in range(0, len(data), 2))


class StepFormSiteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / 'project'
        self.project.mkdir()

    def check(self, analysis: dict):
        text = '\n'.join(path.read_text(encoding='utf-8') for path in sorted((self.project / 'steps').glob('*.c')))
        bodies = dict(re.findall(r'^M68kiStatus (\w+_form_\d+)\(.*?\) \{\n(.*?)^\}$', text, re.S | re.M))
        entries = re.findall(r'\{0x\w+u,(MN_\w+),\(M68KSize\)-?\d+,\{0x(\w{4})u.*\},(\w+_form_\d+)\}', text)
        none = {(int(word, 16), form) for name, word, form in entries if name == 'MN_ILLEGAL'}
        self.assertEqual({word for word, _ in none}, {*NONE, IN_RAM}, 'each word keeps a descriptor of its own')
        self.assertEqual(len({form for _, form in none}), 1, 'one body for all of them')
        self.assertIn(VECTOR, bodies[next(iter(none))[1]], 'and it reads the word, so its vector, from the descriptor')
        self.assertEqual((len(bodies), analysis['structural_bodies']), (2, 2))

    def test_the_cps1_and_the_cps2(self):
        with patch.object(cps1_codegen, '_translator', return_value=(Path('engine'), SOURCE, NAMES, BODIES, 'decoder')), patch.object(cps1_codegen, 'run', run):
            self.check(cps1_codegen.generate_m68k(self.project, PROGRAM, RECORDS, RECORDS))

    def test_the_arcade_boards(self):
        regions = (m68000_boards.CodeRegion('rom', 1, 0x1000, swept=True), m68000_boards.CodeRegion('work', 2, 0x100, base=0x38000))
        naming = m68000_boards.board_naming(m68000_boards.BoardCpu(0))
        for legal in (None, frozenset({0x4e71})):
            with self.subTest(legal=legal), patch.object(m68000_boards, 'write_semantics', return_value=(Path('engine'), SOURCE)), \
                    patch.object(m68000_boards, 'mnemonic_names', return_value=NAMES), patch.object(m68000_boards, 'decoder_tool', return_value='decoder'), \
                    patch.object(m68000_boards, 'run', run):
                self.check(m68000_boards.generate_steps(self.project, naming, regions, {'rom': PROGRAM}, {'work': RECORDS},
                                                        bodies_of=lambda source: BODIES, legal=legal))

    def test_the_neo_geo(self):
        engine = self.project.parent / '.deps/segagenesisrecomp'
        for name, text in (('external/m68k-recomp-core/common/m68k_decoder.h', ''), ('recompiler/src/rom_parser.h', ''), ('runner/m68k_interp.c', SOURCE)):
            (engine / name).parent.mkdir(parents=True, exist_ok=True)
            (engine / name).write_text(text)
        (self.project / 'cartridge.neo').write_bytes(swapped(PROGRAM))
        with ZipFile(self.project / 'bios.zip', 'w') as archive:
            archive.writestr('sp-s2.sp1', swapped(PROGRAM))
        cartridge = SimpleNamespace(members=[{'region': 'p', 'offset': 0, 'bytes': len(PROGRAM)}])
        with patch('retrorecomp.neogeo.parse_neo', return_value=cartridge), patch.multiple(
                neogeo_codegen, ROOT=self.project.parent, run=run, mnemonic_names=lambda _: NAMES, operation_bodies=lambda _: BODIES, decoder_tool=lambda _: 'decoder',
                adapt_semantics=lambda text, **_: text, adapt_state_rules=lambda text: text):
            self.check(neogeo_codegen.generate(self.project, set(), ram_variants=RECORDS))


if __name__ == '__main__':
    unittest.main()
