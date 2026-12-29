"""The host kit's 1.7.0 capabilities through its loop (tools/hostkit_capabilities_selftest.py): analog sticks, the D14
graphics page, a picture that grows, rumble and discs on a fake machine, and the same machine with all of them left out.
Runs when a C compiler and the pinned SDL2 build are available, and skips cleanly otherwise. No ROM, no visible window, no
sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'native/hostkit'
spec = importlib.util.spec_from_file_location('hostkit_capabilities_selftest', ROOT / 'tools' / 'hostkit_capabilities_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)


class CapabilityTests(unittest.TestCase):
    def test_sticks_graphics_page_picture_rumble_and_discs_through_the_loop(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        # A folder of the build tree (not a temporary one), so that a second run only relinks what changed.
        code, output, seconds = selftest.run_checks(ROOT / '.build/hostkit-capabilities-selftest')
        self.assertEqual(code, 0, output)
        self.assertIn('PASS', output)
        self.assertGreaterEqual(int(re.search(r'(\d+) checks', output).group(1)), 100, output)
        # a hang, not a speed: since 1.7.5 the runs hold real seconds (the quick combinations' 0.5 s and 1 s, 1.7.6's stick,
        # widescreen and graphics runs); about 22 s on a quiet PC, 60 s with every core busy (HANG_SECONDS: the bound)
        self.assertLess(seconds, selftest.HANG_SECONDS, output)


class DefaultsOffTests(unittest.TestCase):
    """Every new field is off when an adapter leaves it out: none of today's adapters declares one."""

    def test_no_adapter_of_today_declares_the_new_fields(self):
        fields = ('.analog_sticks', '.script_axes', '.gfx_options', '.gfx_option_count', '.gfx_apply', '.pixel_pitch',
                  '.rumble', '.host_media', '.media_count', '.media_current', '.media_select')
        # The 3D machines are the ones that declare them (decision D14); every other adapter leaves them out.
        declaring = {'rrhk_n64.inc': ('.analog_sticks', '.gfx_options', '.gfx_option_count', '.gfx_apply',
                                      '.pixel_pitch', '.rumble'),
                     # The arcade player: a set with a wheel, a stick or a dial reads the two sticks; every other set declares none (the value is 0).
                     'rrhk_arcade.c': ('.analog_sticks',),
                     # The CD-i: the left stick moves the pointer in proportion (rrhk_pad_axes in its run_frame), as the player's thumbstick does;
                     # a game on several discs changes the one in the drive (1.15.2).
                     'rrhk_cdi.c': ('.analog_sticks', '.host_media', '.media_count', '.media_current', '.media_select'),
                     # The Saturn: its finer picture (tests/test_saturn_adapter.py checks its table).
                     'rrhk_saturn.c': ('.gfx_options', '.gfx_option_count', '.gfx_apply', '.pixel_pitch'),
                     # The Amiga: a game on several floppy disks changes the one in df0.
                     'rrhk_amiga.inc': ('.media_count', '.media_current', '.media_select')}
        # The PlayStation, for which they were made, declares them (tests/test_psx_adapter.py checks its table).
        for path in (KIT / 'adapters').iterdir():
            if path.name == 'rrhk_psx.c':
                continue
            text = path.read_text(encoding='utf-8')
            for field in fields:
                if field in declaring.get(path.name, ()):
                    self.assertIn(field + ' =', text, (path.name, field))
                else:
                    self.assertNotIn(field + ' =', text, (path.name, field))

    def test_the_kit_reaches_the_new_paths_only_through_the_new_fields(self):
        input_c = (KIT / 'shell/rrhk_input.c').read_text(encoding='utf-8')
        self.assertIn('if (rrhk.pads[p] && !m->analog_sticks && !rrhk_gun_pad(p)) {', input_c)     # the left stick is the d-pad unless sticks are read (or it aims a gun, D37)
        self.assertIn('if (m->rumble) rrhk.rumble = ', input_c)
        events = (KIT / 'shell/rrhk_events.c').read_text(encoding='utf-8')
        # F3 walks the looks on every machine since 15 December 2026 (Shift+F3, or Previous look's keys, back: 16 December 2026); the
        # graphics options open from F2's own way in alone
        self.assertIn('else if (key == SDL_SCANCODE_F3) {\n            const bool back = hot == RRHK_COMBO_BACK;', events)
        self.assertIn('if (!(back ? rrhk_previous_look(run) : rrhk_next_look(run)))', events)
        self.assertEqual(events.count('toggle_graphics()'), 1, events.count('toggle_graphics()'))
        self.assertIn('void rrhk_open_graphics(void) { if (rrhk.menu != RRHK_MENU_OPTIONS) toggle_graphics(); }', events)
        video = (KIT / 'shell/rrhk_video.c').read_text(encoding='utf-8')
        self.assertIn('if (m->pixel_pitch) {', video)
        main = (KIT / 'shell/rrhk_main.c').read_text(encoding='utf-8')
        self.assertIn('if (m->gfx_option_count > 0) rrhk_gfx_start(', main)
        options = (KIT / 'shell/rrhk_options.c').read_text(encoding='utf-8')
        self.assertIn('if (m->rumble) rrhk_option_row(', options)
        # Twenty actions; a page of up to fourteen rows never scrolls, and its two last lines stay in the panel; a trigger binding on every machine (1.7.5).
        self.assertIn('#define RRHK_MAX_ACTIONS 20', (KIT / 'hostkit.h').read_text(encoding='utf-8'))
        menu = (KIT / 'shell/rrhk_menu.c').read_text(encoding='utf-8')
        self.assertIn('enum { PAGE_ROWS = 14 };', menu)
        line = {name: int(value) for name, value in re.findall(r'#define RR_MENU_(FIRST_LINE|LINE|HINT_LINE|LAST_LINE) (\d+)',
                                                              (ROOT / 'native/retro_menu.h').read_text(encoding='utf-8'))}
        self.assertLessEqual(line['FIRST_LINE'] + 14 * line['LINE'], line['HINT_LINE'])
        self.assertIn('return rr_menu_window(&page_first, rrhk.row, rows, PAGE_ROWS);', menu)
        self.assertIn('if (button != RRHK_PAD_LEFT_TRIGGER && button != RRHK_PAD_RIGHT_TRIGGER) return false;', input_c)
        self.assertIn('bool rrhk_trigger_bound(int side) {', input_c)
        self.assertIn('value == RRHK_PAD_LEFT_TRIGGER || value == RRHK_PAD_RIGHT_TRIGGER || RRHK_PAD_IS_STICK(value)))', input_c)
        # The trigger values are fixed, outside SDL's buttons; the options list (D57) shows thirteen lines above the hint line.
        header = (KIT / 'hostkit.h').read_text(encoding='utf-8')
        self.assertIn('#define RRHK_PAD_LEFT_TRIGGER ((SDL_GameControllerButton)64)', header)
        self.assertIn('#define RRHK_PAD_RIGHT_TRIGGER ((SDL_GameControllerButton)65)', header)
        self.assertIn('enum { OPTION_SHOWN = 13 };', options)
        body = int(re.search(r'#define RRHK_TITLE_BODY (\d+)', (KIT / 'hostkit_internal.h').read_text(encoding='utf-8'))[1])
        self.assertLessEqual(body + 13 * line['LINE'], line['HINT_LINE'])
    def test_the_new_strings_are_in_every_locale_and_the_game_catalogue(self):
        import json
        keys = ('Stick dead zone: %s', 'Vibration: %s', 'Retro-Recomp - Graphics', 'Filter: %s', 'Restore defaults',
                'Disc %d/%d', 'Change disc', '%s (not at this size)')
        for code in ('fr', 'it', 'es', 'de', 'ja', 'ru', 'zh'):
            runtime = json.loads((ROOT / f'assets/locales/{code}.json').read_text(encoding='utf-8'))['runtime']
            for key in keys:
                self.assertIn(key, runtime, (code, key))
        catalogue = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='ascii')
        for key in keys:
            self.assertIn('{"' + key + '",', catalogue)


if __name__ == '__main__':
    unittest.main()
