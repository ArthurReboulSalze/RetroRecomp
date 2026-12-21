"""The System 32 picture (native/sys32_machine/sys32_video.c) on a few authored scenes: the opaque tile pens and the sprites' blending and pen
priority MAME added after our pinned revision (commits 2ff302b and 3fbae46). No ROM: the tiles, the sprite and the palette are written by the
harness. Needs a compiler; skipped without one."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from retrorecomp.paths import ASSETS

# Three tiles of 16x16 pixels, 4 bits a pixel: code 0 is pen 0 throughout, code 1 pen 9, code 2 pen 3. One sprite of 8x8 pixels from the
# sprite RAM, all pen 1. The palette: the background (A), NBG0's pen 0 (B), 9 (C) and 3 (D), the sprite's pen 1 (E).
HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sys32_board.h"
#include "sys32_video.h"

Sys32Board sys32_board;
static uint8_t tiles[3 * 128];
static uint32_t pixels[SYS32_WIDTH * SYS32_HEIGHT];

/* layer (0: NBG0, zoomed; 2: NBG2, row scroll), opaque register bit, tile name, layer priority, sprite (0/1), sprite palette word,
   sprite priority, mixer $4E, layer's blend register, mirrored sprites, flipped screen, x, y */
int main(int argc, char **argv) {
    if (argc != 14) return 2;
    int v[13];
    for (int i = 0; i < 13; ++i) v[i] = (int)strtol(argv[i + 1], NULL, 16);
    int bg = v[0];
    memset(tiles + 128, 0x99, 128);
    memset(tiles + 256, 0x33, 128);
    sys32_graphics.tiles = tiles;
    sys32_graphics.tiles_bytes = sizeof(tiles);
    Sys32Board *b = &sys32_board;
    uint16_t *vram = b->videoram;
    b->display_enable = 1;
    vram[0x1ff00 / 2] = (uint16_t)(0x8000 | (v[10] ? 0x0200 : 0));        /* 416 wide, the screen flipped or not */
    vram[0x1ff02 / 2] = (uint16_t)(0x3f & ~(1 << bg));                    /* only the plane under test, no text, no bitmap */
    vram[0x1ff8e / 2] = (uint16_t)(v[1] << (8 + bg));
    vram[0x1ff40 / 2 + 2 * bg] = 0x0101;                                  /* page 1 in the four quarters */
    vram[0x1ff42 / 2 + 2 * bg] = 0x0101;
    vram[0x1ff50 / 2 + 2 * bg] = 0x200;                                   /* zoom 1:1 (NBG0) */
    for (int i = 0; i < 0x200; ++i) vram[0x200 + i] = (uint16_t)v[2];
    b->paletteram[0x000] = 0x03e0;                                        /* A, green */
    b->paletteram[0x400] = 0x7fff;                                        /* B, white */
    b->paletteram[0x409] = 0x7c00;                                        /* C, blue */
    b->paletteram[0x403] = 0x4210;                                        /* D, grey */
    b->paletteram[0x801] = 0x001f;                                        /* E, red */
    uint16_t *m = b->mixer;
    m[0x20 / 2 + 1 + bg] = (uint16_t)(0x10 | v[3]);                       /* palette 0x400 */
    m[0x30 / 2 + 1 + bg] = (uint16_t)v[8];
    m[0] = m[1] = (uint16_t)(0x20 | v[6]);                                /* both sprite groups: palette 0x800 */
    m[0x4e / 2] = (uint16_t)v[7];
    b->sprite_latched[2] = (uint8_t)v[9];
    b->sprite_latched[6] = 1;
    uint16_t *s = b->spriteram;
    s[0] = 0x050a;                  /* from the sprite RAM, 4 bits, pen 0 transparent, placed by its top left corner */
    s[1] = 0x0802;                  /* 8 lines of one word */
    s[2] = 8; s[3] = 8;             /* drawn 8x8 */
    s[4] = 100; s[5] = 100;         /* y, x */
    s[6] = 0x100;                   /* the pixels' first word */
    s[7] = (uint16_t)v[5];
    s[8] = 0xc000;                  /* the end of the list */
    if (!v[4]) s[0] = 0xc000;       /* no sprite: the list ends at once */
    for (int i = 0; i < 16; ++i) s[0x200 + i] = 0x1111;
    b->sprite_buffer = 0;
    sys32_video_erase_sprites();
    b->sprite_buffer = 1;
    sys32_video_erase_sprites();
    sys32_video_draw_sprites();     /* into buffer 0, the hidden one */
    b->sprite_buffer = 0;           /* shown */
    sys32_video_draw(pixels);
    printf("%06x\n", (unsigned)pixels[v[12] * SYS32_WIDTH + v[11]]);
    return 0;
}
'''


def rgb(color):
    """A palette word as the picture shows it."""
    return (color & 31) << 19 | (color >> 5 & 31) << 11 | (color >> 10 & 31) << 3


A, B, C, D, E = (rgb(color) for color in (0x03e0, 0x7fff, 0x7c00, 0x4210, 0x001f))
SYS32_WIDTH = 416


class VideoTests(unittest.TestCase):
    program = None

    @classmethod
    def setUpClass(cls):
        try:
            from retrorecomp.core import run, toolchain
            from retrorecomp.platforms import build_executable, cmake_target_args
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')
        cls.folder = tempfile.TemporaryDirectory()
        project = Path(cls.folder.name)
        native = ASSETS / 'native'
        (project / 'main.c').write_text(HARNESS, encoding='utf-8')
        includes = ' '.join(f'"{(native / name).as_posix()}"' for name in ('sys32_machine', 'sega_arcade', 'v60', '.'))
        (project / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(video C)\n'
            f'add_executable(video main.c "{(native / "sys32_machine/sys32_video.c").as_posix()}")\n'
            f'target_include_directories(video PRIVATE {includes})\n', encoding='utf-8')
        run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
        run([cmake, '--build', project / 'build', '--config', 'Release'], log=project / 'build.log', timeout=600)
        cls.program = build_executable(project / 'build', 'video')

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def pixel(self, layer=0, opaque=0, name=0, layer_priority=5, sprite=0, palette=0, sprite_priority=5, mixer=0, blend=0, mirrored=0,
              flipped=0, x=10, y=10):
        values = (layer, opaque, name, layer_priority, sprite, palette, sprite_priority, mixer, blend, mirrored, flipped, x, y)
        out = subprocess.run([str(self.program), *(f'{value:x}' for value in values)], check=True, timeout=60, capture_output=True, text=True)
        return int(out.stdout, 16)

    def test_pen_0_is_opaque_only_with_the_register_bit_and_name_bit_13(self):
        for layer in (0, 2):                    # a zoomed plane and a row-scrolled one
            for flipped in (0, 1):
                with self.subTest(layer=layer, flipped=flipped):
                    self.assertEqual(self.pixel(layer, opaque=1, name=0x2000, flipped=flipped), B)
                    self.assertEqual(self.pixel(layer, opaque=1, name=0x0000, flipped=flipped), A)
                    self.assertEqual(self.pixel(layer, opaque=0, name=0x2000, flipped=flipped), A)
                    self.assertEqual(self.pixel(layer, opaque=1, name=0x2002, flipped=flipped), D)       # the other pens are as before

    def test_an_opaque_pen_0_hides_a_sprite_of_lower_priority(self):
        self.assertEqual(self.pixel(opaque=1, name=0x2000, sprite=1, sprite_priority=3, x=102, y=102), B)
        self.assertEqual(self.pixel(opaque=0, name=0x2000, sprite=1, sprite_priority=3, x=102, y=102), E)

    def test_pen_priority_lets_pens_8_to_f_of_an_equal_priority_plane_beat_a_sprite(self):
        at = {'sprite': 1, 'x': 102, 'y': 102}
        self.assertEqual(self.pixel(name=0x0001, mixer=0x1000, **at), C)                     # pen 9
        self.assertEqual(self.pixel(name=0x0002, mixer=0x1000, **at), E)                     # pen 3
        self.assertEqual(self.pixel(name=0x0001, mixer=0x0000, **at), E)                     # without the bit, the sprite wins the tie
        self.assertEqual(self.pixel(name=0x0001, mixer=0x1000, layer_priority=4, **at), E)   # a lower plane never
        self.assertEqual(self.pixel(name=0x2000, opaque=1, mixer=0x1000, **at), E)          # an opaque pen 0 is pen 0

    def test_a_sprite_with_palette_bit_15_clear_blends_with_a_plane_below_that_asks(self):
        # The plane at priority 3 blends with the sprites (bit 12) of priority == 5; mixing on, factor 3: half and half.
        half = rgb((31 >> 1) | (31 >> 1) << 10)
        at = {'name': 0x0001, 'layer_priority': 3, 'sprite': 1, 'mixer': 0x0b00, 'x': 102, 'y': 102}
        self.assertEqual(self.pixel(palette=0x0000, blend=0x1005, **at), half)
        self.assertEqual(self.pixel(palette=0x8000, blend=0x1005, **at), E)                  # palette bit 15 set
        self.assertEqual(self.pixel(palette=0x0000, blend=0x1035, **at), E)                  # "always" never does
        self.assertEqual(self.pixel(palette=0x0000, blend=0x1004, **at), E)                  # the priority does not pass
        self.assertEqual(self.pixel(palette=0x0000, blend=0x0005, **at), E)                  # the plane does not ask
        self.assertEqual(self.pixel(palette=0x0000, blend=0x1005, **{**at, 'mixer': 0x0300}), E)    # mixing off
        # Mirrored sprites: the blend plane is read where the sprite is.
        at.update(x=SYS32_WIDTH - 1 - 102)
        self.assertEqual(self.pixel(palette=0x0000, blend=0x1005, mirrored=1, **at), half)


if __name__ == '__main__':
    unittest.main()
