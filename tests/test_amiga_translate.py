"""The Amiga's translator of 68000 forms, on text (no ROM; two checks compile a small C++ program with the project's toolchain). What it translates is
proved elsewhere: tools/amiga_vector_selftest.py runs every translated opcode against Moira's handler, and each conversion compares every frame with
the fresh reference."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from retrorecomp import amiga_vamiga

from retrorecomp import amiga_translate as translate
from retrorecomp.amiga_translate import AI, AL, AN, BYTE, DI, DN, IM, IP, IX, LONG, PD, PI, WORD


def run_cpp(test, program):
    """Builds `program` (C++17) with the project's toolchain, as tests/test_amiga_resload.py does, runs it and gives its output."""
    from retrorecomp.core import toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    with tempfile.TemporaryDirectory(prefix='rr-amiga-kick-') as folder:
        project = Path(folder)
        (project / 'check.cpp').write_text(program, encoding='utf-8')
        (project / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(KickChecks LANGUAGES CXX)\n'
                                                'set(CMAKE_CXX_STANDARD 17)\nadd_executable(kick-checks check.cpp)\n', encoding='utf-8')
        cmake, generator = toolchain()
        for command in ([str(cmake), '-S', str(project), '-B', str(project / 'build'), '-G', generator, *cmake_target_args()],
                        [str(cmake), '--build', str(project / 'build'), '--config', 'Release']):
            built = subprocess.run(command, capture_output=True, text=True)
            test.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        return subprocess.run([str(build_executable(project / 'build', 'kick-checks'))], check=True, capture_output=True, text=True).stdout


class TranslateTest(unittest.TestCase):
    def body(self, opcode, handler, mode, size):
        text = translate.translate(opcode, handler, mode, size)
        self.assertIsNotNone(text)
        return text

    def test_what_it_does_not_know_stays_moiras_code(self):
        self.assertIsNone(translate.translate(0xc0c0, 'Mulu', DN, WORD))
        self.assertIsNone(translate.translate(0x4e73, 'Rte', IP, WORD))
        self.assertIsNone(translate.translate(0x4afc, 'Illegal', IP, WORD))

    def test_only_the_68000(self):
        self.assertIsNotNone(translate.translate(0x4e71, 'Nop', IP, LONG))
        self.assertIsNone(translate.translate(0x4e71, 'Nop', IP, LONG, core='C68020'))

    def test_registers_are_literals_and_the_bus_stays_the_machines(self):
        text = self.body(0x3211, 'Move0', AI, WORD)      # MOVE.W (A1),D1
        self.assertIn('ea = r.a[1];', text)
        self.assertIn('m.read<Core::C68000, AddrSpace::DATA, Word, 0>(ea)', text)
        self.assertIn('r.d[1] = WRITE<Word>(r.d[1], data);', text)
        self.assertIn('m.prefetch<Core::C68000, POLL>();', text)
        self.assertNotIn('opcode', text)
        self.assertNotIn('exec', text)

    def test_an_extension_word_is_read_live(self):
        text = self.body(0x302a, 'Move0', DI, WORD)      # MOVE.W d(A2),D0
        self.assertIn('ea = U32_ADD(r.a[2], (i16)q.irc);', text)
        self.assertIn('m.readExt<Core::C68000>();', text)
        self.assertIn('AE_DEC_PC', text)                 # Moira's frame for an address error in this mode

    def test_the_stack_pointer_keeps_its_byte_step(self):
        self.assertIn('U32_DEC(r.a[7], 2);', self.body(0x1027, 'Move0', PD, BYTE))
        self.assertIn('U32_INC(r.a[7], 2);', self.body(0x101f, 'Move0', PI, BYTE))
        self.assertIn('U32_INC(r.a[6], 1);', self.body(0x101e, 'Move0', PI, BYTE))

    def test_a_condition_comes_from_its_field(self):
        self.assertIn('if (!r.sr.z) {', self.body(0x6602, 'Bcc', 12, BYTE))
        self.assertIn('if (r.sr.z) {', self.body(0x6702, 'Bcc', 12, BYTE))
        self.assertIn('if (!(false)) {', self.body(0x51c8, 'Dbcc', 12, WORD))

    def test_addition_and_subtraction_share_a_handler(self):
        self.assertIn('U64_ADD(op1, op2)', self.body(0xd041, 'AddEaRg', DN, WORD))
        self.assertIn('U64_SUB(op2, op1)', self.body(0x9041, 'AddEaRg', DN, WORD))
        self.assertIn('U64_SUB3(op2, op1, r.sr.x)', self.body(0x9141, 'AddxRg', DN, WORD))

    def test_logic_comes_from_the_opcode(self):
        self.assertIn('& (', self.body(0xc041, 'AndEaRg', DN, WORD))
        self.assertIn('| (', self.body(0x8041, 'AndEaRg', DN, WORD))
        self.assertIn('^ (', self.body(0xb141, 'AndRgEa', DN, WORD))
        self.assertIn('| (', self.body(0x0041, 'AndiRg', DN, WORD))
        self.assertIn('^ (', self.body(0x0a41, 'AndiRg', DN, WORD))

    def test_a_long_move_from_a_register_writes_before_its_flags(self):
        text = self.body(0x2281, 'Move2', DN, LONG)      # MOVE.L D1,(A1)
        self.assertLess(text.index('m.write<'), text.index('r.sr.n ='))
        text = self.body(0x3281, 'Move2', DN, WORD)
        self.assertLess(text.index('r.sr.n = NBIT<Word>(data);'), text.index('m.write<'))

    def test_a_move_to_a_long_address_after_a_memory_read_fetches_in_the_middle(self):
        text = self.body(0x23d0, 'Move8', AI, LONG)
        self.assertLess(text.index('m.read<'), text.index('ea2 |= q.irc;'))
        self.assertLess(text.index('ea2 |= q.irc;'), text.index('m.write<'))
        self.assertGreater(text.rindex('m.readExt<'), text.index('m.write<'))
        self.assertNotIn('ea2', self.body(0x23c0, 'Move8', DN, LONG))

    def test_a_shift_charges_its_count(self):
        self.assertIn('m.sync(6);', self.body(0xe548, 'ShiftIm', IM, WORD))      # LSL.W #2,D0
        self.assertIn('const int cnt = 8;', self.body(0xe148, 'ShiftIm', IM, WORD))
        self.assertIn('int cyc = 4 + 2 * cnt;', self.body(0xe1a8, 'ShiftRg', DN, LONG))

    def test_bits(self):
        self.assertNotIn('m.write<', self.body(0x0810, 'BitImEa', AI, BYTE))      # BTST writes nothing
        self.assertIn('data |= (1u << b);', self.body(0x08d0, 'BitImEa', AI, BYTE))
        self.assertIn('src & 0b111;', self.body(0x08d0, 'BitImEa', AI, BYTE))
        self.assertIn('src & 0b11111;', self.body(0x08c0, 'BitImDy', DN, BYTE))

    def test_jumps_pass_their_last_extension_word_without_fetching_it(self):
        text = self.body(0x4ef9, 'Jmp', AL, LONG)
        self.assertIn('r.pc += 2;', text)
        self.assertEqual(text.count('m.readExt<'), 1)
        self.assertIn('m.fullPrefetch<Core::C68000, POLL>();', text)
        self.assertIn('m.sync(4);', self.body(0x4ef0, 'Jmp', IX, LONG))
        self.assertIn('AE_DEC_PC', self.body(0x4eb0, 'Jsr', IX, LONG))
        self.assertNotIn('AE_DEC_PC', self.body(0x4e90, 'Jsr', AI, LONG))

    def test_every_handler_answers_for_a_form_of_its_own(self):
        for handler, (opcode, mode, size) in {
                'Bra': (0x6002, 12, BYTE), 'Bsr': (0x6102, 12, BYTE), 'Cmp': (0xb041, DN, WORD), 'CmpiEa': (0x0c50, AI, WORD), 'CmpiRg': (0x0c40, DN, WORD), 'Cmpa': (0xb0c1, DN, WORD),
                'Tst': (0x4a50, AI, WORD), 'Move3': (0x32c1, DN, WORD), 'Move4': (0x3301, DN, WORD), 'Move5': (0x3341, DN, WORD), 'Move6': (0x3381, DN, WORD), 'Move7': (0x31c1, DN, WORD),
                'Movea': (0x3041, AN, WORD), 'Moveq': (0x7001, 11, LONG), 'AndiEa': (0x0250, AI, WORD), 'AddRgEa': (0xd150, AI, WORD), 'AddqDn': (0x5240, DN, WORD), 'AddqAn': (0x5248, AN, WORD),
                'AddqEa': (0x5250, AI, WORD), 'AddiRg': (0x0640, DN, WORD), 'AddiEa': (0x0650, AI, WORD), 'Adda': (0xd0c1, DN, WORD), 'BitDxEa': (0x0350, AI, BYTE), 'BitDxDy': (0x0341, DN, BYTE),
                'Lea': (0x41d0, AI, LONG), 'Rts': (0x4e75, IP, LONG), 'Swap': (0x4840, DN, WORD), 'Clr': (0x4250, AI, WORD), 'MovemEaRg': (0x4c90, AI, WORD), 'MovemRgEa': (0x48a0, PD, WORD),
                'Ext': (0x4880, DN, WORD), 'NegRg': (0x4440, DN, WORD), 'Pea': (0x4850, AI, LONG), 'Dbcc': (0x51c8, 12, WORD), 'AndEaRg': (0xc051, AI, WORD), 'AndRgEa': (0xc151, AI, WORD),
                'Move8': (0x33c1, DN, WORD), 'Move2': (0x3281, DN, WORD), 'Move0': (0x3001, DN, WORD), 'BitImDy': (0x0800, DN, BYTE), 'BitImEa': (0x0810, AI, BYTE), 'AndiRg': (0x0240, DN, WORD),
                'AddxRg': (0xd141, DN, WORD), 'AddEaRg': (0xd041, DN, WORD), 'Bcc': (0x6602, 12, BYTE), 'ShiftIm': (0xe548, IM, WORD), 'ShiftRg': (0xe168, DN, WORD), 'Jmp': (0x4ed0, AI, LONG),
                'Jsr': (0x4e90, AI, LONG), 'Nop': (0x4e71, IP, LONG)}.items():
            with self.subTest(handler):
                self.assertIn(handler, translate.HANDLERS)
                self.assertIn('\n', self.body(opcode, handler, mode, size))
        self.assertEqual(len(translate.HANDLERS), 50)

    def test_a_jsr_leaves_the_return_address_moiras_jsr_leaves(self):
        # The Kickstart's JSR to code outside it leaves its copy's address (WHDLoad's relocated Kickstart): Moira's execJsr and the
        # translated form call the same function, so the native and the interpreted run push the same word.
        for opcode, mode in ((0x4e91, AI), (0x4eb9, AL), (0x4eae, DI)):
            self.assertIn('rr_moira_kick_return(r.pc, ea)', self.body(opcode, 'Jsr', mode, LONG))
        moira = [new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('MoiraExec_cpp.h')]
        self.assertEqual(sum(text.count('rr_moira_kick_return(reg.pc, ea)') for text in moira), 2)    # the 68000's and the 68020's
        loop = [new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('Moira.cpp') and 'rrAt' in new]
        self.assertEqual(len(loop), 2)                                                                 # the fast and the slow path

    def test_the_return_address_of_a_kickstart_jsr(self):
        header = next(new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('Moira.h') and 'rr_moira_kick_return' in new)
        function = header[header.index('extern u32 rr_moira_kick_low'):header.index('class Moira')]
        program = ('#include <cstdint>\n#include <cstdio>\ntypedef uint32_t u32;\n' + function +
                   'u32 rr_moira_kick_low, rr_moira_kick_copy, rr_moira_kick_size;\n'
                   'int main() {\n'
                   '    u32 none = rr_moira_kick_return(0xFE4470, 0x001000);\n'               # no Kickstart: as it was
                   '    rr_moira_kick_low = 0xFC0000; rr_moira_kick_copy = 0xC00000; rr_moira_kick_size = 0x40000;\n'
                   '    printf("%06x %06x %06x %06x %06x %06x %06x\\n", none,\n'
                   '           rr_moira_kick_return(0xFE4470, 0x001000),\n'                    # Kickstart to chip RAM: the copy
                   '           rr_moira_kick_return(0xFE4470, 0xCC1134),\n'                    # Kickstart to the slave: the copy
                   '           rr_moira_kick_return(0xFE4470, 0xFC2000),\n'                    # inside the Kickstart: as it is
                   '           rr_moira_kick_return(0xFE4470, 0xC02000),\n'                    # into the copy: as it is
                   '           rr_moira_kick_return(0x001234, 0x002000),\n'                    # a RAM JSR: as it is
                   '           rr_moira_kick_return(0xFE4470, 0x01001000));\n'                 # 24 bits: chip RAM
                   '    return 0;\n}\n')
        out = run_cpp(self, program).split()
        self.assertEqual(out, ['fe4470', 'c24470', 'c24470', 'fe4470', 'fe4470', '001234', 'c24470'])

    def test_only_a_256_kib_kickstart_is_redirected(self):
        # The session sets the window from the Kickstart's size: a 256 KiB image (1.x) is redirected; a 512 KiB one (3.1, which the
        # slaves of Spot, Jouster 3 and Super Loopz load themselves with resload_LoadKick) keeps its ROM return addresses, as before.
        session = (Path(__file__).resolve().parents[1] / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        body = session[session.index('static void native_kick_window() {'):]
        body = body[:body.index('\n}\n')]
        lines = [line.strip() for line in body.splitlines() if 'redirected' in line]
        self.assertEqual(len(lines), 3)                                    # the size, then the two values the CPU reads
        window = '\n'.join(lines).replace('vamiga::moira::', '').replace('S->kick_size', 'kick_size')
        header = next(new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('Moira.h') and 'rr_moira_kick_return' in new)
        function = header[header.index('extern u32 rr_moira_kick_low'):header.index('class Moira')]
        program = ('#include <cstdint>\n#include <cstdio>\ntypedef uint32_t u32;\n' + function +
                   'u32 rr_moira_kick_low, rr_moira_kick_copy, rr_moira_kick_size;\n'
                   'static void set(u32 kick_size) {\n' + window + '\n    rr_moira_kick_copy = 0xC00000;\n}\n'
                   'int main() {\n'
                   '    const u32 sizes[] = {0x40000, 0x80000, 0};\n'
                   '    for (u32 size : sizes) {\n'
                   '        set(size);\n'
                   '        printf("%x %06x %06x %06x\\n", rr_moira_kick_size, rr_moira_kick_low,\n'
                   '               rr_moira_kick_return(0xFE4470, 0x001000), rr_moira_kick_return(0xF84470, 0x001000));\n'
                   '    }\n    return 0;\n}\n')
        out = run_cpp(self, program).splitlines()
        self.assertEqual(out, ['40000 fc0000 c24470 f84470',               # Kickstart 1.x: the copy's address
                               '0 000000 fe4470 f84470',                   # Kickstart 3.1: as it was
                               '0 000000 fe4470 f84470'])                  # no Kickstart: as it was

    def test_whdload_reads_the_keyboard_before_the_programs_handler(self):
        # Alpha-1 as an Amiga 1200 game: from a 68010 up WHDLoad's handler reads CIA-A first, a wait for the E clock that moves the program's
        # handler from frame to frame. Only the interpreter's and the native code's common entry to an interrupt makes it.
        entry = [new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('CPU/CPU.cpp') and 'rr_moira_whdload_keyboard' in new]
        self.assertEqual(len(entry), 1)
        self.assertIn('if (rr_moira_whdload_keyboard && level <= 3) agnus.executeUntilBusIsFreeForCIA();', entry[0])
        session = (Path(__file__).resolve().parents[1] / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        self.assertIn('rr_moira_whdload_keyboard = S->model == RR_AMIGA_MODEL_A1200 && !S->no_keyboard;', session)

    def test_the_slave_starts_with_the_systems_sprite_priority(self):
        # Alpha-1 never writes BPLCON2: graphics.library's $0024 (sprites in front) must be there, not the reset's 0.
        session = (Path(__file__).resolve().parents[1] / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        self.assertIn('0x33FC, 0x0024, 0x00DF, 0xF104,', session)
        self.assertLess(session.index('0x00DF, 0xF104'), session.index('0x60FE};'))

    def test_a_floppy_game_has_neither_whdloads_wait_nor_the_slaves_tolerance(self):
        # Both are set for a slave (enter_slave) and live outside the session: a new machine starts without them.
        session = (Path(__file__).resolve().parents[1] / 'native/amiga_machine/amiga_session.cpp').read_text(encoding='utf-8')
        start = session.index('S->amiga = &S->emu->rrMain();')
        self.assertIn('slave_window(0, 0);', session[start:start + 400])
        self.assertIn('rr_moira_whdload_keyboard = false;', session[start:start + 400])
        self.assertLess(start, session.index('enter_slave(game, error, error_size)', start))

    def test_an_operand_at_an_odd_address_is_the_slaves_privilege(self):
        # Every check of an operand's address asks the same question in Moira's handlers and in the translated forms; a program counter
        # or a stack pointer keeps the plain one.
        for opcode, handler, mode, size in ((0x2300, 'Move4', DN, LONG), (0x23d0, 'Move8', AI, LONG), (0x4cd0, 'MovemEaRg', AI, LONG),
                                            (0x48e0, 'MovemRgEa', PD, LONG), (0x48d0, 'MovemRgEa', AI, LONG)):
            text = self.body(opcode, handler, mode, size)
            self.assertIn('m.rrMisalignedData<', text)
            self.assertNotIn('m.misaligned<', text)
        for opcode, handler, mode in ((0x4e91, 'Jsr', AI), (0x4ed1, 'Jmp', AI), (0x4e75, 'Rts', IP)):
            text = self.body(opcode, handler, mode, LONG)
            self.assertIn('m.misaligned<', text)
            self.assertNotIn('rrMisalignedData', text)
        changed = [(rel, new) for rel, _, new in amiga_vamiga.REPLACEMENTS if 'rrMisalignedData<C, S>(' in new and rel.endswith('_cpp.h')]
        self.assertEqual(sorted(rel.rsplit('/', 1)[1] for rel, _ in changed), ['MoiraDataflow_cpp.h'] * 2 + ['MoiraExec_cpp.h'] * 5)

    def test_which_instructions_may_reach_an_odd_address(self):
        header = next(new for rel, _, new in amiga_vamiga.REPLACEMENTS if rel.endswith('Moira.h') and 'rr_moira_odd_allowed' in new)
        function = header[header.index('extern u32 rr_moira_slave_base'):header.index('class Moira')]
        program = ('#include <cstdint>\n#include <cstdio>\ntypedef uint32_t u32;\n' + function +
                   'u32 rr_moira_slave_base, rr_moira_slave_size;\n'
                   'int main() {\n'
                   '    int none = rr_moira_odd_allowed(0) + rr_moira_odd_allowed(0xC41126);\n'          # no slave: nobody
                   '    rr_moira_slave_base = 0xC40000; rr_moira_slave_size = 0x1384;\n'
                   '    printf("%d %d %d %d %d %d %d\\n", none, rr_moira_odd_allowed(0xC41126), rr_moira_odd_allowed(0xFFC41126),\n'
                   '           rr_moira_odd_allowed(0xC3FFFE), rr_moira_odd_allowed(0xC41384),\n'          # just outside
                   '           rr_moira_odd_allowed(0xFC0D14), rr_moira_odd_allowed(0x020000));\n'         # the Kickstart, the game
                   '    return 0;\n}\n')
        out = run_cpp(self, program).split()
        self.assertEqual(out, ['0', '1', '1', '0', '0', '0', '0'])

    def test_a_negx_is_not_a_clear(self):
        self.assertIsNone(translate.translate(0x4240, 'NegRg', DN, WORD))
        self.assertIn('U64_SUB3', self.body(0x4040, 'NegRg', DN, WORD))
        self.assertIn('~CLIP<Word>(r.d[0])', self.body(0x4640, 'NegRg', DN, WORD))


if __name__ == '__main__':
    unittest.main()
