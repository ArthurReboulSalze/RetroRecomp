"""Native ELF resources, linked directly as bytes rather than compiled C arrays."""
from pathlib import Path
import json
import lzma
import os
from .conversion_common import write_if_changed
from .paths import ASSETS


def embed_resources(project: Path, resources: dict[int, Path]) -> None:
    if os.name == 'nt':
        return
    write_embedding(project, resources)


def packed_icon(image) -> bytes:
    """An icon without loss for native/hostkit/shell/rrhk_icon.inc, which has the format: the image's own pixels, the colour under a
    transparent one too."""
    image = image.convert('RGBA')
    width, height = image.size
    data = image.tobytes()
    alpha, green = data[3::4], data[1::4]
    planes = (alpha, green, *(bytes((a - g) & 255 for a, g in zip(data[k::4], green)) for k in (0, 2)))
    zigzag = bytes((v << 1 ^ 255) & 255 if v & 128 else v << 1 for v in range(256))
    out = bytearray()
    for plane in planes:
        above = bytes(width)
        for start in range(0, width * height, width):
            row = plane[start:start + width]
            line = bytearray()
            for value, left, up, corner in zip(row, b'\0' + row, above, b'\0' + above):
                low, high = (left, up) if left < up else (up, left)
                guess = low if corner >= high else high if corner <= low else left + up - corner
                line.append((value - guess) & 255)
            out += line.translate(zigzag)
            above = row
    packed = lzma.compress(bytes(out), lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'preset': 9 | lzma.PRESET_EXTREME,
                                                                  'lc': 4, 'lp': 0, 'pb': 0, 'dict_size': 1 << 18}])
    return b'RRIC' + width.to_bytes(2, 'little') + height.to_bytes(2, 'little') + packed


def write_embedding(project: Path, resources: dict[int, Path]) -> None:
    """The window icon and the two files that link `resources` into the program. A file that would not change keeps its
    timestamp, so preparing a game again rebuilds and relinks nothing."""
    from PIL import Image
    icon=project/'game-icon.png'
    if not icon.is_file():icon=ASSETS/'assets/Retro-Recomp-icon-256.png'
    packed=project/'embedded-window-icon.bin'
    with Image.open(icon) as image:write_if_changed(packed,packed_icon(image))
    resources={101:packed,**resources}
    assembly=['.section .rodata',' .balign 16']
    source=['#include "embedded_resources.h"']
    cases=[]
    for identifier,path in sorted(resources.items()):
        path=path.resolve()
        if not path.is_file():raise FileNotFoundError(path)
        symbol=f'rr_resource_{identifier}'
        assembly += [f'.global {symbol}',f'.hidden {symbol}',symbol+':',
                     '.incbin '+json.dumps(str(path),ensure_ascii=False),
                     f'.global {symbol}_end',f'.hidden {symbol}_end',symbol+'_end:','.balign 16']
        source.append(f'extern const unsigned char {symbol}[],{symbol}_end[];')
        cases.append(f'case {identifier}: *size=(size_t)((uintptr_t){symbol}_end-(uintptr_t){symbol});return {symbol};')
    assembly.append('.section .note.GNU-stack,""')
    source.insert(0,'#include <stdint.h>')
    source += ['const void *rr_resource(unsigned id,size_t *size){switch(id){',*cases,'default:*size=0;return NULL;}}']
    write_if_changed(project/'embedded_resources.S',('\n'.join(assembly)+'\n').encode('utf-8'))
    write_if_changed(project/'embedded_resources.c',('\n'.join(source)+'\n').encode('utf-8'))
