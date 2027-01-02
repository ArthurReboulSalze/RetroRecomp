"""What an LCD handheld's game gives the Android app beside itself: `console.png`, the whole console on a clear ground, for a widget of the home screen.

The picture is the PC's own game, asked for its first one: no window, no sound, and nothing of the player's is read or written (`--headless`). An
interface module, as android_build is: no game is built with it, so it is in no stamp.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

NAME = 'console.png'
MOST = 512                  # its longer side, in pixels
FRAME = 2                   # the picture is there from the first frame on


def straight(pixels: bytes) -> bytes:
    """Premultiplied blue, green, red, alpha (the game's) as red, green, blue, alpha (a PNG's)."""
    out = bytearray(len(pixels))
    for at in range(0, len(pixels), 4):
        blue, green, red, alpha = pixels[at:at + 4]
        if alpha:
            out[at:at + 4] = (red, green, blue, 255) if alpha == 255 else (*(min(255, (value * 255 + alpha // 2) // alpha) for value in (red, green, blue)), alpha)
    return bytes(out)


def read_shot(path: Path):
    """The game's BMP (32 bits, with its transparency) as a Pillow picture."""
    import struct
    from PIL import Image
    data = path.read_bytes()
    if len(data) < 54:
        raise ValueError('not a picture')
    start, width, height, bits = struct.unpack_from('<I', data, 10)[0], *struct.unpack_from('<ii', data, 18), struct.unpack_from('<H', data, 28)[0]
    size = width * abs(height) * 4
    if data[:2] != b'BM' or bits != 32 or width < 1 or not height or start + size > len(data):
        raise ValueError('not a picture of the console')
    picture = Image.frombytes('RGBA', (width, abs(height)), straight(data[start:start + size]))
    return picture if height < 0 else picture.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def console_picture(executable: Path, folder: Path) -> Path | None:
    """`folder/console.png`, or None: without it the widget shows the cover, so nothing here stops the phone's game."""
    from .hidden_runs import REAL_PADS_OFF
    from .game_logs import swallowed
    target = folder / NAME
    try:
        with tempfile.TemporaryDirectory(prefix='rr-console-', ignore_cleanup_errors=True) as scratch:
            Path(scratch, 'script.txt').write_text(f'{FRAME} shot console.bmp\n', encoding='ascii', newline='\n')
            subprocess.run([str(executable.resolve()), '--headless', '--frames', str(FRAME + 1), '--script', 'script.txt', '--report', 'report.json'], cwd=scratch, timeout=60,
                           env={**os.environ, **REAL_PADS_OFF, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy'}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            picture = read_shot(Path(scratch, 'console.bmp'))
        picture.thumbnail((MOST, MOST))
        picture.save(target, 'PNG')
        return target
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        swallowed("the console's picture for the phone", error)
        target.unlink(missing_ok=True)
        return None
