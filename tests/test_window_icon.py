"""The window's icon a Linux game carries (retrorecomp/resources.py `packed_icon`, native/hostkit/shell/rrhk_icon.inc): every pixel comes
back as it was, the colour under a transparent one too, and damaged data gives no icon instead of a fault."""
from __future__ import annotations

import os
import random
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from retrorecomp.resources import packed_icon
from tests.test_dense_tables import ROOT, _compiler

# The part of SDL the file uses, as a stand-in: no window, no thread.
SDL = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SDLCALL
#define SDL_PIXELFORMAT_RGBA32 1
typedef struct { int w, h, pitch; void *pixels; } SDL_Surface;
typedef struct SDL_Window SDL_Window;
typedef struct SDL_Thread SDL_Thread;
static SDL_Surface *SDL_CreateRGBSurfaceWithFormat(int f, int w, int h, int d, int p) {
    (void)f; (void)d; (void)p;
    SDL_Surface *s = (SDL_Surface *)malloc(sizeof *s);
    s->w = w; s->h = h; s->pitch = w * 4 + 12; s->pixels = calloc((size_t)s->pitch, (size_t)h);
    return s;
}
static void SDL_FreeSurface(SDL_Surface *s) { if (s) { free(s->pixels); free(s); } }
static SDL_Thread *SDL_CreateThread(int (*f)(void *), const char *n, void *d) { (void)f; (void)n; (void)d; return NULL; }
static void SDL_WaitThread(SDL_Thread *t, int *s) { (void)t; (void)s; }
static uint8_t data[1 << 20]; static size_t data_size;
static const void *rr_resource(unsigned id, size_t *size) { *size = data_size; return id == 101 ? data : NULL; }
static void SDL_SetWindowIcon(SDL_Window *w, SDL_Surface *s) {
    (void)w;
    for (int y = 0; y < s->h; ++y) fwrite((uint8_t *)s->pixels + y * s->pitch, 4, (size_t)s->w, stdout);
}
#include "hostkit/shell/rrhk_icon.inc"
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    data_size = fread(data, 1, sizeof data, f); fclose(f);
    if (argc > 2) {      /* damaged: a byte changed, or the end missing */
        const size_t whole = data_size;
        srand(1);
        for (int n = 0; n < 400; ++n) {
            const size_t at = (size_t)rand() % whole; const uint8_t kept = data[at];
            if (n & 1) data[at] ^= (uint8_t)(1 + rand() % 255); else data_size = at;
            uint8_t *copy = (uint8_t *)malloc(data_size + !data_size); memcpy(copy, data, data_size);
            SDL_FreeSurface(icon_surface(copy, data_size));
            free(copy); data[at] = kept; data_size = whole;
        }
        return 0;
    }
    icon_begin(); icon_give((SDL_Window *)data);
    return 0;
}
'''


@unittest.skipIf(os.name == 'nt', 'Windows has the icon in the executable itself')
@unittest.skipUnless(_compiler(), 'no C compiler on this PC')
class WindowIconTests(unittest.TestCase):
    def test_every_pixel_comes_back_and_damaged_data_is_refused(self):
        random.seed(5)
        noise = lambda w, h: Image.frombytes('RGBA', (w, h), random.randbytes(w * h * 4))
        art = Image.open(ROOT / 'assets/Retro-Recomp-icon-256.png').convert('RGBA')
        slope = Image.frombytes('RGBA', (61, 47), bytes((x * k + y * 3) & 255 for y in range(47) for x in range(61) for k in (1, 2, 5, 7)))
        pictures = {'art': art, 'noise': noise(90, 33), 'one': noise(1, 1), 'slope': slope, 'clear': Image.new('RGBA', (256, 256), (7, 8, 9, 0))}
        with tempfile.TemporaryDirectory() as folder:
            source, program, packed = (Path(folder) / name for name in ('icon.c', 'icon', 'icon.bin'))
            source.write_text(SDL, encoding='utf-8')
            subprocess.run([_compiler(), '-O1', '-std=c11', '-Wall', '-Wextra', '-Werror', f'-I{ROOT / "native"}', str(source), '-o', str(program)],
                           check=True, capture_output=True, timeout=300)
            for name, picture in pictures.items():
                with self.subTest(picture=name):
                    packed.write_bytes(packed_icon(picture))
                    out = subprocess.run([str(program), str(packed)], capture_output=True, check=True, timeout=60).stdout
                    self.assertEqual(out, picture.tobytes())
                    subprocess.run([str(program), str(packed), 'damaged'], check=True, timeout=60)
            self.assertLess(len(packed_icon(art)), 80_000)


if __name__ == '__main__':
    unittest.main()
