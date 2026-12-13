"""Make every picture of Retro-Recomp's logo from its master, MEDIAS/RetroRecomp_logo.png.

    python -B tools/prepare_logo.py                      # the icons, the banners, the headers
    python -B tools/prepare_logo.py --source FILE.png    # first make the master from a new transparent drawing
    python -B tools/prepare_logo.py --menu               # print the in-game menu's bitmap (native/retro_menu.c)

At 16, 20 and 24 pixels a scaled drawing turns to mud: those three are drawn pixel by pixel here, as is the mark of
the games' menu. The banners and headers keep their lettering: only the box where the emblem sits is redrawn.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageFilter

from retrorecomp.artwork import ICON_SIZES
from retrorecomp.paths import ROOT

MASTER = 'MEDIAS/RetroRecomp_logo.png'
MASTER_SIDE = 1024
CLEAR = (0, 0, 0, 0)
COLOURS = {'.': CLEAR, 'k': (0, 0, 0, 255), 'w': (255, 255, 255, 255), 'g': (232, 176, 21, 255)}

# '.' nothing, 'k' black, 'w' white, 'g' gold. The frame, R and its mirror image, the stripe with its arrow, the pins.
SMALL = {
    16: """
................
..gggggggggggg..
.gkkkkkkkkkkkkg.
gkwwwwkkkkggggkg
gkwwkwwkkggkggkg
gkwwkwwkkggkggkg
gkwwwwkkkkggggkg
gkwwwkkkkkkgggkg
gkwwkwkkkkgkggkg
gkwwkwwkkggkggkg
gkkkkkkkkkkkkkkg
gkwwwwggggwwwwkg
.gkkkkkggkkkkkg.
..gggggggggggg..
...g.g.gg.g.g...
................
""",
    20: """
....................
..gggggggggggggggg..
.gkkkkkkkkkkkkkkkkg.
gkwwwwwwkkkkggggggkg
gkwwwwwwwkkgggggggkg
gkwwkkkwwkkggkkkggkg
gkwwwwwwwkkgggggggkg
gkwwwwwwkkkkggggggkg
gkwwkwwkkkkkkggkggkg
gkwwkkwwkkkkggkkggkg
gkwwkkkwwkkggkkkggkg
gkwwkkkwwkkggkkkggkg
gkkkkkkkkkkkkkkkkkkg
gkkwwwwwggggwwwwwkkg
gkkkkkkkkggkkkkkkkkg
.gkkkkkkkkkkkkkkkkg.
..gggggggggggggggg..
....gg.gg.gg.gg.....
....gg.gg.gg.gg.....
....................
""",
    24: """
........................
........................
..gggggggggggggggggggg..
.gkkkkkkkkkkkkkkkkkkkkg.
gkwwwwwwwkkkkkkgggggggkg
gkwwwwwwwwkkkkggggggggkg
gkwwwkkkwwwkkgggkkkgggkg
gkwwwkkkwwwkkgggkkkgggkg
gkwwwwwwwwkkkkggggggggkg
gkwwwwwwwkkkkkkgggggggkg
gkwwwkwwwkkkkkkgggkgggkg
gkwwwkkwwwkkkkgggkkgggkg
gkwwwkkwwwkkkkgggkkgggkg
gkwwwkkkwwwkkgggkkkgggkg
gkwwwkkkwwwkkgggkkkgggkg
gkkkkkkkkkkkkkkkkkkkkkkg
gkkwwwwwwggggggwwwwwwkkg
gkkkkkkkkkkggkkkkkkkkkkg
.gkkkkkkkkkkkkkkkkkkkkg.
..gggggggggggggggggggg..
....gg.gg.gg..gg.gg.gg..
....gg.gg.gg..gg.gg.gg..
........................
........................
""",
}

# The games' menu draws its mark from 2-bit cells (native/retro_menu.c, icon_logo): 0 black, 1 nothing, 2 white, 3 gold.
MENU = """
.gggggggggggggggggggggggg.
gkkkkkkkkkkkkkkkkkkkkkkkgg
gkwwwwwwwwkkkkggggggggkkkg
gkwwwwwwwwwkkgggggggggkgkg
gkwwwkkkkwwwkkgggkkkkgggkg
gkwwwkkkkwwwkkgggkkkkgggkg
gkwwwwwwwwwkkkkgggggggggkg
gkwwwwwwwwkkkkkkggggggggkg
gkwwwkwwwkkkkkkkkgggkgggkg
gkwwwkkwwwkkkkkkgggkkgggkg
gkwwwkkkwwwkkkkgggkkkgggkg
gkwwwkkkkwwwkkgggkkkkgggkg
gkkkkkkkkkkkkkkkkkkkkkkkkg
gkwwwwwwwwggggggwwwwwwwwkg
gkkkkkkkkkkkggkkkkkkkkkkkg
gkkkkkkkkkkkkkkkkkkkkkkkkg
.gggggggggggggggggggggggg.
...ggkggkggkggkggkggkgg...
...ggkggkggkggkggkggkgg...
..........................
"""


def rows(art: str) -> list[str]:
    return art.split()


def pixel_art(size: int) -> Image.Image:
    lines = rows(SMALL[size])
    assert len(lines) == size and all(len(line) == size for line in lines), size
    image = Image.new('RGBA', (size, size), CLEAR)
    image.putdata([COLOURS[cell] for line in lines for cell in line])
    return image


def menu_rows() -> list[int]:
    """The in-game mark as the menu's 64-bit words: cell x of a row is in bits 2x and 2x + 1."""
    values = {'k': 0, '.': 1, 'w': 2, 'g': 3}
    lines = rows(MENU)
    assert len(lines) == 20 and all(len(line) == 26 for line in lines)
    return [sum(values[cell] << (2 * x) for x, cell in enumerate(line)) for line in lines]


def trimmed(image: Image.Image) -> Image.Image:
    box = image.getchannel('A').point(lambda alpha: 255 if alpha >= 16 else 0).getbbox()
    if not box:
        raise ValueError('The logo is empty')
    return image.crop(box)


def on_square(logo: Image.Image, side: int) -> Image.Image:
    fitted = trimmed(logo)
    height = round(fitted.height * side / fitted.width) if fitted.width >= fitted.height else side
    width = side if fitted.width >= fitted.height else round(fitted.width * side / fitted.height)
    fitted = fitted.resize((width, height), Image.Resampling.LANCZOS)
    square = Image.new('RGBA', (side, side), CLEAR)
    square.alpha_composite(fitted, ((side - width) // 2, (side - height) // 2))
    return square


def icon(logo: Image.Image, size: int) -> Image.Image:
    if size in SMALL:
        return pixel_art(size)
    image = on_square(logo, size)
    if size <= 48:
        image = image.filter(ImageFilter.UnsharpMask(radius=0.6, percent=70, threshold=2))
    return image


def emblem_in(picture: Path, box: tuple, logo: Image.Image, fill=CLEAR) -> None:
    """Redraw one box of a picture: cleared, then the logo centred in it, as large as it fits."""
    with Image.open(picture) as source:
        image = source.convert('RGBA')
    left, top, right, bottom = box
    image.paste(fill, box)
    scale = min((right - left) / logo.width, (bottom - top) / logo.height)
    fitted = logo.resize((round(logo.width * scale), round(logo.height * scale)), Image.Resampling.LANCZOS)
    image.alpha_composite(fitted, (left + (right - left - fitted.width) // 2, top + (bottom - top - fitted.height) // 2))
    image.save(picture, optimize=True)


def make_master(source: Path) -> None:
    with Image.open(source) as drawing:
        on_square(drawing.convert('RGBA'), MASTER_SIDE).save(ROOT / MASTER, optimize=True)


def main() -> None:
    with Image.open(ROOT / MASTER) as source:
        master = source.convert('RGBA')
    logo = trimmed(master)
    # the wide copy the site's builder reads: the drawing has its own frame, so it needs no added outline
    logo.resize((960, round(logo.height * 960 / logo.width)), Image.Resampling.LANCZOS).save(
        ROOT / 'MEDIAS/RetroRecomp_logo_outlined.png', optimize=True)
    pictures = {size: icon(logo, size) for size in ICON_SIZES}
    for size, picture in pictures.items():
        picture.save(ROOT / f'assets/Retro-Recomp-icon-{size}.png', optimize=True)
    largest = max(ICON_SIZES)
    pictures[largest].save(ROOT / 'assets/Retro-Recomp.ico', sizes=[(n, n) for n in ICON_SIZES],
                           append_images=[pictures[n] for n in ICON_SIZES if n != largest])
    emblem_in(ROOT / 'assets/Retro-Recomp-banner.png', (0, 4, 156, 128), logo)
    header = (24, 24, 24, 255)
    emblem_in(ROOT / 'MEDIAS/RetroRecomp_ban.png', (60, 30, 540, 366), logo, header)
    for name in ('dark', 'light'):
        emblem_in(ROOT / f'MEDIAS/RetroRecomp_header_{name}.png', (0, 0, 280, 213), logo)


if __name__ == '__main__':
    arguments = sys.argv[1:]
    if arguments == ['--menu']:
        print(',\n'.join(f'    {value:#x}ull' for value in menu_rows()))
    else:
        if len(arguments) == 2 and arguments[0] == '--source':
            make_master(Path(arguments[1]))
        elif arguments:
            raise SystemExit(__doc__)
        main()
