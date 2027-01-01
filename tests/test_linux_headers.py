"""A Linux build asks for no header that Retro-Anvil's kit lacks (tools/linux_headers.py): it must fail here, not on a player's PC. No ROM.

Two parts: every source of our own, for every machine, in any checkout; and, where the pinned upstream is in `.deps`, everything CMake compiles for a
machine's Linux build, the upstream's sources included (MACHINES: the Nintendo 64, whose core asked for <GL/gl.h> until 1.20.0).
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from retrorecomp import anvil
from tools import linux_headers

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'native'
# What our sources take from a pinned upstream, in its own checkout or copied from it: each build gives its folder.
UPSTREAM = {
    'encodings/deflate.h': 'libretro-common, in Beetle PSX', 'libchdr/chd.h': 'libchdr', 'zlib.h': "libchdr's",
    'FLAC/stream_encoder.h': 'FLAC', 'libretro.h': 'libretro-common', 'm68k.h': 'Musashi',
    'bsreader.h': 'gw-libretro', 'bstree.h': 'gw-libretro', 'gwlua.h': 'gw-libretro', 'gwrom.h': 'gw-libretro', 'bzlib.h': 'bzip2, in gw-libretro',
    'rl_backgrnd.h': 'retroluxury, in gw-libretro', 'rl_image.h': 'retroluxury, in gw-libretro', 'rl_rand.h': 'retroluxury, in gw-libretro',
    'rl_sound.h': 'retroluxury, in gw-libretro', 'rl_sprite.h': 'retroluxury, in gw-libretro', 'lauxlib.h': 'Lua',
}
# Compiled on Windows only: what it asks for is Windows'.
WINDOWS_ONLY = {
    'native/learning.c': "the Windows games' learning file",
    'native/cart_save_checks.c': 'a check of a file held as Windows holds it',
    'native/disk_copies_checks.c': 'a check of a file held as Windows holds it',
    'native/state_file_checks.c': 'a check of a file held as Windows holds it',
    'native/psxr_machine/psxr_main.c': 'PSXRecomp makes games on Windows only (psxr_engine.unavailable)',
}


def tracked(*arguments) -> list[str]:
    done = subprocess.run(['git', '-C', str(ROOT), 'ls-files', *arguments], capture_output=True, text=True)
    return done.stdout.splitlines() if done.returncode == 0 else []


def nintendo_64(folder: Path):
    """(CMake project, definitions, targets), or why not. The checkout is read as it is, never fetched or moved."""
    from retrorecomp import n64_core
    checkout = ROOT / '.deps/mupen64plus-libretro-nx'
    head = subprocess.run(['git', '-C', str(checkout), 'rev-parse', '--show-prefix', 'HEAD'], capture_output=True, text=True).stdout.split()
    if head != [n64_core.CORE_REV]:         # a prefix before it: the folder is in this repository, with no checkout of its own
        return 'Mupen64Plus-Next is not in .deps at its pinned revision'
    tree = n64_core.adapt(checkout, folder / 'core')
    return NATIVE / 'n64_machine', [f'-DRR_N64_TREE={tree.as_posix()}'], ('rr_n64_core', 'n64_player')


MACHINES = {'n64': nintendo_64}


class LinuxHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit, cls.given = linux_headers.kit_headers()
        cls.compiler = linux_headers.compiler()

    def ready(self):
        if not self.compiler:
            self.skipTest('no compiler')

    def test_the_list_is_the_kits(self):
        self.assertEqual(self.kit, anvil.KIT, 'a new kit: python -B tools/linux_headers.py --write <its folder>')
        for name in ('stdint.h', 'vector', 'sys/prctl.h', 'linux/input.h', 'SDL.h', 'SDL_syswm.h', 'X11/extensions/XInput2.h'):
            self.assertIn(name, self.given)
        for name in ('GL/gl.h', 'EGL/egl.h', 'alsa/asoundlib.h', 'zlib.h', 'windows.h'):
            self.assertNotIn(name, self.given)
        if anvil.linux_supported() and anvil.installed():
            self.assertEqual(self.given, frozenset(linux_headers.headers_of(anvil.kit_directory())))

    def test_a_missing_header_is_seen_through_the_ones_that_ask_for_it_and_only_where_linux_reads_it(self):
        self.ready()
        with tempfile.TemporaryDirectory(prefix='rr-headers-') as folder:
            Path(folder, 'middle.h').write_text('#include <GL/gl.h>\n#ifdef _WIN32\n#include <windows.h>\n#endif\n', encoding='ascii')
            source = Path(folder, 'a.c')
            source.write_text('#include <stdint.h>\n#include "middle.h"\n#error "names a board"\n', encoding='ascii')
            self.assertEqual(linux_headers.not_found(self.compiler, source) - self.given, {'GL/gl.h'})

    def test_our_sources_ask_for_nothing_the_kit_lacks(self):
        self.ready()
        files = tracked()
        if not files:
            self.skipTest('no git checkout')
        ends = {'/'.join(name.split('/')[n:]) for name in files for n in range(name.count('/') + 1)}
        texts = {name: (ROOT / name).read_text(encoding='utf-8', errors='replace') for name in files
                 if name.startswith('native/') and name.endswith(('.c', '.cpp', '.h', '.hpp', '.inc'))}
        asked = {name: {header for header in linux_headers.BRACKETS.findall(text)
                        if header not in self.given and header not in ends and header not in UPSTREAM} for name, text in texts.items()}
        suspects = [name for name, headers in asked.items() if headers and name not in WINDOWS_ONLY]
        language = lambda name: () if name.endswith('.c') else ('-x', 'c++', '-std=gnu++20')
        found = linux_headers.each(lambda name: linux_headers.not_found(self.compiler, ROOT / name, language(name)) & asked[name], suspects)
        self.assertEqual({name: headers for name, headers in zip(suspects, found) if headers}, {})
        self.assertEqual([name for name in WINDOWS_ONLY if name not in texts], [])

    def test_a_machines_whole_linux_build_asks_for_nothing_the_kit_lacks(self):
        self.ready()
        for machine, project in MACHINES.items():
            with self.subTest(machine), tempfile.TemporaryDirectory(prefix='rr-headers-') as folder:
                answer = project(Path(folder))
                if isinstance(answer, str):
                    self.skipTest(answer)
                source, definitions, targets = answer
                commands = linux_headers.cmake_commands(source, Path(folder, 'build'), definitions, targets)
                self.assertGreater(len(commands), 50)
                found = linux_headers.each(lambda command: linux_headers.not_found(self.compiler, *command) - self.given, commands)
                self.assertEqual({file.name: headers for (file, _), headers in zip(commands, found) if headers}, {})


if __name__ == '__main__':
    unittest.main()
