"""The Vulkan host's picture conversion (PlayStation and Nintendo 64), without a game, a GPU or the Vulkan headers: the function's own
text is compiled alone and compared with the byte rule it replaced, on both byte orders, odd sizes and an unaligned source."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from retrorecomp import toolchain

SOURCE = Path(__file__).resolve().parents[1] / 'native/libretro_vulkan_host.c'

CHECK = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
%s
int main(void)
{
    static uint8_t bytes[4 * 70000 + 8];
    static uint32_t picture[70001];
    uint32_t seed = 0x12345678u;
    static const size_t sizes[] = {0, 1, 3, 7, 8, 15, 16, 17, 33, 320, 641, 70000};
    for (size_t i = 0; i < sizeof bytes; ++i) { seed = seed * 1664525u + 1013904223u; bytes[i] = (uint8_t)(seed >> 24); }
    for (int bgra = 0; bgra < 2; ++bgra)
        for (unsigned offset = 0; offset < 4; ++offset)
            for (size_t n = 0; n < sizeof sizes / sizeof *sizes; ++n) {
                const uint8_t *src = bytes + offset;
                memset(picture, 0xA5, sizeof picture);
                rr_vk_host_picture(src, bgra, picture, sizes[n]);
                for (size_t i = 0; i < sizes[n]; ++i) {
                    const uint8_t *p = src + i * 4;
                    const uint32_t want = bgra ? ((uint32_t)p[2] << 16 | (uint32_t)p[1] << 8 | p[0])
                                               : ((uint32_t)p[0] << 16 | (uint32_t)p[1] << 8 | p[2]);
                    if (picture[i] != want) { printf("bgra %%d offset %%u pixel %%u\n", bgra, offset, (unsigned)i); return 1; }
                }
                if (picture[sizes[n]] != 0xA5A5A5A5u) { puts("written past the end"); return 2; }
            }
    puts("picture ok");
    return 0;
}
'''


def compiler() -> str | None:
    """The converter's own clang, else a compiler of the PATH (Linux)."""
    portable = toolchain.tools_directory() / 'llvm-mingw/bin/clang.exe'
    return str(portable) if portable.is_file() else shutil.which('cc') or shutil.which('clang')


class VulkanPictureTests(unittest.TestCase):
    def test_a_word_at_a_time_gives_the_bytes_picture(self):
        cc = compiler()
        if not cc:
            self.skipTest('no C compiler')
        text = SOURCE.read_text(encoding='utf-8')
        start = text.index('void rr_vk_host_picture(')
        function = text[start:text.index('\n}\n', start) + 3]
        with tempfile.TemporaryDirectory() as folder:
            source, binary = Path(folder) / 'picture.c', Path(folder) / 'picture.exe'
            source.write_text(CHECK % function, encoding='utf-8')
            for level in ('-O0', '-O2'):
                built = subprocess.run([cc, level, '-Wall', '-Werror', str(source), '-o', str(binary)], capture_output=True, text=True)
                self.assertEqual(built.returncode, 0, built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stdout.strip()), (0, 'picture ok'), level)


if __name__ == '__main__':
    unittest.main()
