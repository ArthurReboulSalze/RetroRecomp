"""The Amiga's multiplayer session (rollback): the authored slave of tools/amiga_rollback_selftest.py reads as a WHDLoad slave, and the
adapter gives the kit its snapshot, digest and session hooks. The check itself (it builds against vAmiga) is the self-test."""
import struct
import sys
import unittest
from pathlib import Path

from retrorecomp import amiga_whdload as W
from retrorecomp import amiga_cd32_vamiga, amiga_knowledge, amiga_vamiga, amiga_vamiga_display, amiga_vamiga_ports, amiga_vamiga_session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import amiga_rollback_selftest as selftest  # noqa: E402


class AuthoredSlaveTests(unittest.TestCase):
    def test_the_slave_is_a_version_10_slave_whose_loader_copies_the_program(self):
        body = selftest.program()
        blob = selftest.slave(body)
        header = W.slave_header(W.hunks(blob))
        self.assertEqual(header.version, 10)
        self.assertEqual(header.current_dir, 'data/')
        code = W.hunks(blob)[0].data
        self.assertEqual(code[4:12], b'WHDLOADS')
        loader = header.game_loader
        self.assertEqual(struct.unpack_from('>H', code, loader)[0], 0x43FA)                 # lea body(pc),a1
        self.assertEqual(code[loader + 2 + struct.unpack_from('>h', code, loader + 2)[0]:][:len(body)], body)
        self.assertEqual(struct.unpack_from('>H', code, loader + 12)[0] + 1, len(body) // 2)  # move.w #words-1,d1

    def test_the_program_saves_between_the_two_loads(self):
        self.assertLess(selftest.FIRST_LOAD_AT, selftest.SAVE_AT)
        self.assertLess(selftest.SAVE_AT, selftest.LOAD_AT)
        body = selftest.program()
        self.assertEqual(body.count(bytes.fromhex('4ead000c')), 1)     # jsr resload_SaveFile(a5)
        self.assertEqual(body.count(bytes.fromhex('4ead0008')), 2)     # jsr resload_LoadFile(a5)


class SidesTests(unittest.TestCase):
    """Paula's channels 0 and 3 are heard on the left, 1 and 2 on the right (docs/AMIGA.md, « Left and right »). What is heard is the self-test's
    (sides_check); this reads that the finished sides are exchanged once, at the one place every machine's sound passes."""

    def test_the_two_sides_are_exchanged_once_for_the_four_machines(self):
        changed = [(old, new) for rel, old, new in amiga_vamiga.REPLACEMENTS if rel == 'Ports/AudioPort.cpp']
        self.assertEqual(len(changed), 1)
        self.assertIn('SamplePair { float(l), float(r) }', changed[0][0])
        self.assertIn('SamplePair { float(r), float(l) }', changed[0][1])
        # The CD32 and the CDTV build on the same adapted Core, and no layer after it touches the file again.
        for layer in (amiga_vamiga_display, amiga_vamiga_ports, amiga_vamiga_session, amiga_cd32_vamiga):
            self.assertNotIn('Ports/AudioPort.cpp', {rel for rel, *_ in layer.REPLACEMENTS}, layer.__name__)
        # The pan options are saved in vAmiga's snapshots: a machine that set them would take the sides of an older quick state.
        for source in ('amiga_machine/amiga_session.cpp', 'amiga_cd32/cd32_machine.cpp'):
            self.assertNotIn('AUD_PAN', (ROOT / 'native' / source).read_text(encoding='utf-8'), source)

    def test_the_program_plays_each_channel_alone(self):
        body = selftest.sides_program()
        for channel in range(4):
            self.assertEqual(body.count(bytes.fromhex(f'33fc{0x8200 | 1 << channel:04x}00dff096')), 1)
        self.assertEqual(body.count(bytes.fromhex('33fc000f00dff096')), 4)      # the four of them off before each


class ImageChecksTests(unittest.TestCase):
    """An image is checked whole before any part of it is loaded. What the checks refuse is run by the self-test (images_check); this reads
    that every loader still asks them, and asks them first."""
    TEXT = (ROOT / 'native' / 'amiga_machine' / 'amiga_session.cpp').read_text(encoding='utf-8')

    def body(self, name):
        start = self.TEXT.index(name)
        return self.TEXT[start:self.TEXT.index('\n}\n', start)]

    def test_a_match_image_is_checked_before_it_is_loaded(self):
        load = self.body('extern "C" int rr_amiga_snap_load(')
        loaded = load.index('machine_load(')
        for check in ('inputs_fit(', 'flags_only(head.keys_down', 'resload_fits(', 's->match.valid(', 'audio_fits(', 'machine_fits(', 'next_valid('):
            self.assertLess(load.index(check), loaded, check)
        self.assertLess(loaded, load.index('s->match.load('))

    def test_a_quick_state_is_checked_before_it_is_loaded(self):
        load = self.body('extern "C" int rr_amiga_state_load(')
        loaded = load.index('machine_load(')
        for check in ('inputs_fit(', 'resload_fits(', 'audio_fits(', 'snapshot_fits(', 'next_valid('):
            self.assertLess(load.index(check), loaded, check)

    def test_the_host_saves_and_an_image_share_one_check(self):
        saves = (ROOT / 'native' / 'amiga_machine' / 'amiga_match_saves.h').read_text(encoding='utf-8')
        take = saves[saves.index('bool take('):saves.index('// The host\'s written back')]
        self.assertLess(take.index('valid('), take.index('load('))
        for session in ('amiga_machine/amiga_session.cpp', 'amiga_chips/session/session.cpp'):
            self.assertIn('->match.take(in, size)', (ROOT / 'native' / session).read_text(encoding='utf-8'), session)

    def test_rr_chips_checks_an_image_before_any_of_it_is_loaded(self):
        text = (ROOT / 'native/amiga_chips/session/session.cpp').read_text(encoding='utf-8')
        load = text[text.index('extern "C" int rr_amiga_snap_load('):]
        load = load[:load.index('\n}\n')]
        self.assertLess(load.index('!snap_fits(s, head, in, size)) return 0;'), load.index('rr_floppy_leave(s)'))
        fits = text[text.index('static bool snap_fits('):text.index('extern "C" int rr_amiga_snap_load(')]
        for check in ('inputs_fit(', 's->cpu->fits(', 'resload_fits(', 'rr_machine_fits(', 'match.valid(', 'rr_floppy_snap_fits('):
            self.assertIn(check, fits)
        # every chip says what it relies on, and the machine asks each
        chips = (ROOT / 'native/amiga_chips/src/fits.cpp').read_text(encoding='utf-8')
        machine = chips[chips.index('bool Machine::fits('):]
        for chip in ('agnus', 'denise', 'lisa', 'paula', 'cia[0]', 'cia[1]', 'keyboard', 'disk', 'sound', 'pads[0]', 'pads[1]'):
            self.assertIn(f'!{chip}.fits(', machine)
        for chip in ('blitter', 'copper'):
            self.assertIn(f'{chip}.fits()', chips[chips.index('bool Agnus::fits('):chips.index('bool Denise::fits(')])

    def test_an_image_holds_no_address_of_the_process(self):
        for name in ('extern "C" int rr_amiga_state_save(', 'extern "C" size_t rr_amiga_snap_save('):
            self.assertIn('resload_image(s, rl)', self.body(name))
            self.assertNotIn('&s->rl', self.body(name))

    def test_a_load_lets_the_buttons_go_before_it_presses_them(self):
        """vAmiga keeps the mouse's buttons and the pad's second button through a load: a frame run again would read those taken back."""
        load = self.body('static void after_load(')
        for let_go, pressed in (('mouse.leftButton = mouse.rightButton = Sticky<bool>(', 'mouse.trigger(GamePadAction::PRESS_LEFT'),
                                ('controlPort1.joystick.trigger(GamePadAction::RELEASE_FIRE2)', 'joystick_actions(s->amiga->controlPort1'),
                                ('controlPort2.joystick.trigger(GamePadAction::RELEASE_FIRE2)', 'joystick_actions(s->amiga->controlPort2')):
            self.assertLess(load.index(let_go), load.index(pressed))


class AdapterTests(unittest.TestCase):
    def test_the_adapter_gives_the_session_hooks(self):
        text = (ROOT / 'native' / 'hostkit' / 'adapters' / 'rrhk_amiga.inc').read_text(encoding='utf-8')
        for hook in ('snap_bound', 'snap_save', 'snap_load', 'digest', 'side_effects', 'session_option', 'session_options', 'session_begin', 'session_save', 'session_save_put'):
            self.assertIn(f'machine.{hook} = a_', text)
        # The CPU's speed changes the run: its row is the kit's run-changing row, refused in a session.
        self.assertIn('rrhk_option_row_run(rows, A_ROW_CPU', text)

    # The line between the session's changes and a generator source: `amiga_vamiga_session` is not pinned (nothing it adds runs unless a
    # snapshot is saved or loaded, so a path cannot notice it), and it only adds to the files of SESSION_FILES.
    def test_the_session_changes_stay_outside_the_generator_pins(self):
        self.assertNotIn('retrorecomp/amiga_vamiga_session.py', amiga_knowledge.GENERATOR_SOURCES)
        self.assertEqual({rel for rel, _, _ in amiga_vamiga_session.REPLACEMENTS}, set(amiga_vamiga_session.SESSION_FILES))
        joined = ''.join(new for _, _, new in amiga_vamiga_session.REPLACEMENTS)
        for name in ('CoreComponent::rrSave(', 'CoreComponent::rrLoad(', 'rrSaveAudioTo(', 'rrKeysDown(', 'rrSetKeysDown('):
            self.assertIn(name, joined)
        # amiga_vamiga holds none of it (its text is pinned with the generator's).
        self.assertFalse(any('rrSave(u8' in new or 'rrKeysDown' in new for _, _, new in amiga_vamiga.REPLACEMENTS))


if __name__ == '__main__':
    unittest.main()
