"""Every machine's adapter gives the host kit what its shell calls without a check (14 December 2026: the Saturn's adapter had no
`help_controls`, a hook of the former F1 page, and F1 called address 0 in every Saturn game). The self-tests run the shell around made-up machines, which have
them all; the real adapters are compiled only by a conversion, so they are read here from their sources."""
import re
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / 'native' / 'hostkit'
# What the shell calls on every machine, wherever it is: no adapter may leave one out.
REQUIRED = {'players', 'reset', 'run_frame', 'pause', 'pixels', 'visible_width', 'visible_height', 'raster_height', 'display_width', 'audio',
            'interpreted', 'audio_interpreted', 'state_path', 'state_ready', 'state_file'}
# What the shell calls without a check beside the call, because the part it belongs to opens only on a machine that has it.
CONDITIONAL = {
    'pointer_input': 'rrhk_pointer.c: only while a gun is plugged, on a machine that declares guns',
    'snap_bound': 'a match and the rewind: their capability check asks for the copy in memory first',
    'snap_save': 'the same', 'snap_load': 'the same',
    'image_bound': 'a match with whole-machine images: chosen when the machine has them',
    'image_save': 'the same', 'image_load': 'the same',
    'session_save': 'the rewind of a game with a battery: after the check that the machine has it',
    'session_save_commit': 'a match that copies a save: after session_save_put was found',
}
# « Resume last session » on a machine without `session_save`: a newer save, written by a run that does not resume, is noticed by that hook alone, and the
# session's own save would go over it. Only where no game has a save.
NO_SAVE = {'rrhk_coleco.inc': 'no cartridge of the ColecoVision keeps a save', 'rrhk_sg1000.inc': 'no cartridge of the SG-1000 keeps a save',
           'rrhk_zxs.inc': 'a tape or a snapshot, never written: a ZX Spectrum game keeps nothing'}
# An adapter built on another file's table: what it does not set is that file's.
BASE = {'rrhk_pcecd.c': 'rrhk_pce.c', 'rrhk_cd32.c': 'rrhk_amiga_cd.inc', 'rrhk_cdtv.c': 'rrhk_amiga_cd.inc'}


def without_comments(text):
    return re.sub(r'/\*.*?\*/', lambda match: '\n' * match[0].count('\n'), text, flags=re.S)


def hooks():
    header = without_comments((KIT / 'hostkit.h').read_text(encoding='utf-8'))
    table = header[header.index('typedef struct RrhkMachine {'):header.index('} RrhkMachine;')]
    return re.findall(r'\(\*(\w+)\)\s*\(', table)


def called_unchecked(sources, hook):
    """Where `hook` is called with no word of it, other than a call, in the six lines before."""
    found = []
    for name, text in sources.items():
        lines = text.split('\n')
        for number, line in enumerate(lines):
            for match in re.finditer(r'(?:->|\.)' + hook + r'\s*\(', line):
                before = '\n'.join(lines[max(0, number - 6):number] + [line[:match.start()]])
                if not re.search(r'(?:->|\.)' + hook + r'\b(?!\s*\()', before):
                    found.append(f'{name}:{number + 1}')
    return found


def sets(text, hook):
    return re.search(r'(?:\.|->)' + hook + r'\s*=[^=]', text) is not None


class Adapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = {path.name: without_comments(path.read_text(encoding='utf-8', errors='replace')) for path in sorted((KIT / 'shell').iterdir())}
        texts = {path.name: without_comments(path.read_text(encoding='utf-8')) for path in sorted((KIT / 'adapters').iterdir())}
        cls.machines = {name: text for name, text in texts.items() if re.search(r'\bini_section\s*=', text)}
        for name, base in BASE.items():
            cls.machines[name] = texts[name] + texts[base]

    def test_every_adapter_is_read(self):
        self.assertGreaterEqual(len(self.machines), 20)
        self.assertIn('rrhk_saturn.c', self.machines)
        folder = {path.name for path in (KIT / 'adapters').iterdir() if 'RrhkMachine ' in path.read_text(encoding='utf-8')}
        shared = {'rrhk_computer.inc', 'rrhk_keypad.inc', 'rrhk_pad_mouse.inc'}        # parts several adapters include, no table of their own
        self.assertEqual(folder - shared - set(self.machines), set())

    def test_a_hook_called_without_a_check_is_declared(self):
        named = hooks()
        self.assertGreater(len(named), 60)
        unchecked = {hook: where for hook in named if (where := called_unchecked(self.shell, hook))}
        surprise = {hook: where for hook, where in unchecked.items() if hook not in REQUIRED and hook not in CONDITIONAL}
        self.assertEqual(surprise, {}, 'check the pointer at the call, or declare the hook here')
        self.assertEqual((REQUIRED | set(CONDITIONAL)) - set(named), set())

    def test_every_machine_with_a_cartridge_save_says_what_became_of_it(self):
        # Their save files say that another program holds the file (native/save_read.h); the kit then writes no last session that would replace it (RrhkMachine.save_notice).
        from retrorecomp.compilation_inputs import manifest_names, stamp_units
        from retrorecomp.systems import ALL_PROFILES
        kept = {'native/cart_save.c', 'native/neogeo_persistence.c', 'native/cps1_persistence.c'}
        saving = {profile.id: Path(profile.host_adapter).name for profile in ALL_PROFILES
                  if profile.host_adapter and any(kept & set(manifest_names(profile.id, unit)) for unit in stamp_units(profile.id) or ('',))}
        self.assertLessEqual({'md', 's32x', 'snes', 'pce', 'pcecd', 'megacd', 'cdi', 'sms', 'gg', 'msx', 'msx2', 'msx2plus', 'sys16', 'gx400', 'konami', 'ng', 'cps1', 'cps2'}, set(saving))
        lacking = {system: name for system, name in saving.items() if not sets(self.machines[name], 'save_notice')}
        self.assertEqual(lacking, {})
        # An unusable file is set aside there too, and the kit says it.
        self.assertIn('rr_ng_persist_aside() ? RRHK_SAVE_ASIDE', self.machines['rrhk_ng.c'])
        self.assertIn('rr_cps1_save_aside() ? RRHK_SAVE_ASIDE', self.machines['rrhk_cps1.c'])
        self.assertIn('rr_gb_machine.save_notice = rr_gb_save_notice;', self.machines['rrhk_gb.inc'])
        # The rule and its words are the kit's: no machine reads the numbers for itself (the PlayStation's second core has its own window).
        native = KIT.parent
        saying = {path.relative_to(native).as_posix() for path in native.rglob('*') if path.suffix in ('.c', '.cpp', '.h', '.inc')
                  and path.name != 'runtime_catalog.inc' and '"Save unreadable: s' in path.read_text(encoding='utf-8', errors='replace')}
        self.assertEqual(saying, {'hostkit/shell/rrhk_resume.inc', 'psxr_machine/psxr_main.c'})

    def test_the_cartridge_save_and_the_kit_number_the_same_things(self):
        def numbers(text, *names):
            return [int(re.search(rf'\b{name}\s*=\s*(\d+)', text)[1]) for name in names]
        self.assertEqual(numbers((KIT.parent / 'cart_save.h').read_text(encoding='utf-8'), *('RR_CART_SAVE_NOTICE_' + name for name in ('ASIDE', 'OFF', 'HELD', 'LEFT'))),
                         numbers((KIT / 'hostkit.h').read_text(encoding='utf-8'), 'RRHK_SAVE_ASIDE', 'RRHK_SAVE_OFF', 'RRHK_SAVE_IN_USE', 'RRHK_SAVE_LEFT'))

    def test_every_machine_gives_what_the_shell_always_calls(self):
        missing = {name: lost for name, text in self.machines.items() if (lost := sorted(hook for hook in REQUIRED if not sets(text, hook)))}
        self.assertEqual(missing, {})

    def test_a_machine_that_resumes_gives_the_save_it_must_not_roll_back(self):
        resuming = {name: text for name, text in self.machines.items() if re.search(r'\bresume\s*=\s*(?!false)\w', text)}
        self.assertGreater(len(resuming), 15)
        self.assertEqual({name for name, text in resuming.items() if not sets(text, 'session_save')}, set(NO_SAVE))

    def test_the_check_sees_a_missing_hook(self):
        broken = {'x.c': 'void f(void) {\n    m->help_rows(h);\n}\n', 'y.c': 'if (m->help_rows) m->help_rows(h);\n'}
        self.assertEqual(called_unchecked(broken, 'help_rows'), ['x.c:2'])


if __name__ == '__main__':
    unittest.main()
