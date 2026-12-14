"""Make every picture of Retro-Recomp's logo from its master, MEDIAS/RetroRecomp_logo.png.

    python -B tools/prepare_logo.py                      # the icons, the banners, the cartridge icon
    python -B tools/prepare_logo.py --source FILE.png    # first make the master from a new transparent drawing
    python -B tools/prepare_logo.py --menu               # print the in-game menu's bitmap (native/retro_menu.c)

At 16, 20, 24 and 32 pixels a scaled drawing turns to mud: those are drawn pixel by pixel here, as is the mark of
the games' menu. The README's headers carry the logo at the left of the lettering (Arthur, 14 December 2026); the other
banners carry the lettering alone.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from retrorecomp.artwork import ICON_SIZES
from retrorecomp.branding import COLORS, GLYPHS, wordmark_rectangles
from retrorecomp.paths import ROOT

MASTER = 'MEDIAS/RetroRecomp_logo.png'
# Arthur's cartridge, his pixel version (14 December 2026; the interface's picture): a game's last icon, since the logo never stands for a game.
CARTRIDGE = 'assets/Retro-Recomp-cartridge.png'
MASTER_SIDE = 1024
CLEAR = (0, 0, 0, 0)
COLOURS = {'.': CLEAR, 'k': (0, 0, 0, 255), 'w': (255, 255, 255, 255), 'g': (221, 164, 37, 255)}

# The lettering's width in cells: each letter and the column after it, the last column left out.
WORDMARK_CELLS = sum(len(GLYPHS[letter][0]) + 1 for letter in 'Retro-Recomp') - 1
TAGLINE = 'YOUR ROMS. EVERY PLATFORM. MADE SIMPLE.'
HEADER_CELL, HEADER_GAP = 14, 56      # the headers' lettering, and the air between it and the logo
OUTLINE = 10                          # the width of the drawing's own white outline, in the master's pixels

# '.' nothing, 'k' black, 'w' white, 'g' gold. The white outline, R and its mirror image, the line with its triangle,
# the pins from 24 pixels up; the little squares of the mirrored R are left out, mud at these sizes.
SMALL = {
    16: """
................
.wwwwwwwwwwwwww.
wkkkkkkkkkkkkkkw
wkwwwwkkkkggggkw
wkwwkwwkkggkggkw
wkwwkwwkkggkggkw
wkwwwwkkkkggggkw
wkwwwkkkkkkgggkw
wkwwkwkkkkgkggkw
wkwwkwwkkggkggkw
wkkkkkkkkkkkkkkw
wkwwwwggggwwwwkw
wkkkkkkggkkkkkkw
wkkkkkkkkkkkkkkw
.wwwwwwwwwwwwww.
................
""",
    20: """
....................
....................
.wwwwwwwwwwwwwwwwww.
wkkkkkkkkkkkkkkkkkkw
wkwwwwwkkkkkkgggggkw
wkwwwwwwkkkkggggggkw
wkwwkkkwwkkggkkkggkw
wkwwkkkwwkkggkkkggkw
wkwwwwwwkkkkggggggkw
wkwwwwwkkkkkkgggggkw
wkwwkwwkkkkkkggkggkw
wkwwkkwwkkkkggkkggkw
wkwwkkkwwkkggkkkggkw
wkkkkkkkkkkkkkkkkkkw
wkwwwwwggggggwwwwwkw
wkkkkkkkkggkkkkkkkkw
wkkkkkkkkkkkkkkkkkkw
.wwwwwwwwwwwwwwwwww.
....................
....................
""",
    24: """
........................
..wwwwwwwwwwwwwwwwwwww..
.wkkkkkkkkkkkkkkkkkkkkw.
wkkwwwwwwkkkkkkggggggkkw
wkkwwwwwwwkkkkgggggggkkw
wkkwwkkkwwwkkgggkkkggkkw
wkkwwkkkkwwkkggkkkkggkkw
wkkwwkkkwwwkkgggkkkggkkw
wkkwwwwwwwkkkkgggggggkkw
wkkwwwwwwkkkkkkggggggkkw
wkkwwkwwkkkkkkkkggkggkkw
wkkwwkkwwkkkkkkggkkggkkw
wkkwwkkkwwkkkkggkkkggkkw
wkkwwkkkkwwkkggkkkkggkkw
wkkkkkkkkkkkkkkkkkkkkkkw
wkkwwwwwggggggggwwwwwkkw
wkkkkkkkkggggggkkkkkkkkw
wkkkkkkkkkggggkkkkkkkkkw
wkkkkkkkkkkkkkkkkkkkkkkw
.wkkkkkkkkkkkkkkkkkkkkw.
..wwwgkgkgkgkgkgkgkwww..
....wgkgkgkgkgkgkgkw....
....wgkgkgkgkgkgkgkw....
........................
""",
    32: """
................................
..wwwwwwwwwwwwwwwwwwwwwwwwwwww..
.wkkkkkkkkkkkkkkkkkkkkkkkkkkkkw.
wkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkw
wkkkwwwwwwwwkkkkkkkkggggggggkkkw
wkkkwwwwwwwwwwkkkkggggggggggkkkw
wkkkwwwwwwwwwwwkkgggggggggggkkkw
wkkkwwwkkkkwwwwkkggggkkkkgggkkkw
wkkkwwwkkkkkwwwkkgggkkkkkgggkkkw
wkkkwwwkkkkwwwwkkggggkkkkgggkkkw
wkkkwwwwwwwwwwwkkgggggggggggkkkw
wkkkwwwwwwwwwwkkkkggggggggggkkkw
wkkkwwwwwwwwkkkkkkkkggggggggkkkw
wkkkwwwkwwwkkkkkkkkkkgggkgggkkkw
wkkkwwwkkwwwkkkkkkkkgggkkgggkkkw
wkkkwwwkkkwwwkkkkkkgggkkkgggkkkw
wkkkwwwkkkkwwwkkkkgggkkkkgggkkkw
wkkkwwwkkkkwwwwkkggggkkkkgggkkkw
wkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkw
wkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkw
wkkkwwwwwwwggggggggggwwwwwwwkkkw
wkkkwwwwwwwwggggggggwwwwwwwwkkkw
wkkkkkkkkkkkkggggggkkkkkkkkkkkkw
wkkkkkkkkkkkkkggggkkkkkkkkkkkkkw
wkkkkkkkkkkkkkkggkkkkkkkkkkkkkkw
wkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkw
.wkkkkkkkkkkkkkkkkkkkkkkkkkkkkw.
..wwwwwgkgkgkgkgkgkgkgkgkwwwww..
......wgkgkgkgkgkgkgkgkgkw......
......wgkgkgkgkgkgkgkgkgkw......
......wgkgkgkgkgkgkgkgkgkw......
................................
""",
}

# The games' menu draws its mark from 2-bit cells (native/retro_menu.c, icon_logo): . nothing, g the menu's gold, w white.
# R and its mirror image, the line and the triangle of the logo, without the chip around them: as tall as a title's capitals
# (Arthur, 13 December 2026).
MENU = """
wwwww....ggggg
ww..ww..gg..gg
ww..ww..gg..gg
wwwww....ggggg
wwww......gggg
ww.ww....gg.gg
ww..ww..gg..gg
..............
wwww.gggg.wwww
......gg......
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
    values = {'.': 0, 'g': 1, 'w': 2}
    lines = rows(MENU)
    assert len(lines) == 10 and all(len(line) == 14 for line in lines)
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


def outlined(logo: Image.Image, size: int) -> Image.Image:
    """The drawing with its white outline grown outward to about one pixel of `size`; the letters are not touched."""
    drawing = trimmed(logo)
    steps = max(0, round(drawing.width / size) - OUTLINE) // 4
    if not steps:
        return drawing
    wide = Image.new('RGBA', (drawing.width + 8 * steps, drawing.height + 8 * steps), CLEAR)
    wide.alpha_composite(drawing, (4 * steps, 4 * steps))
    alpha = wide.getchannel('A')
    for _ in range(steps):
        alpha = alpha.filter(ImageFilter.MaxFilter(9))
    white = Image.new('RGBA', wide.size, (255, 255, 255, 0))
    white.putalpha(alpha)
    white.alpha_composite(wide)
    return white


def icon(logo: Image.Image, size: int) -> Image.Image:
    if size in SMALL:
        return pixel_art(size)
    image = on_square(outlined(logo, size), size)
    if size <= 48:
        image = image.filter(ImageFilter.UnsharpMask(radius=0.6, percent=70, threshold=2))
    return image


def wordmark(draw: ImageDraw.ImageDraw, x: int, y: int, cell: int) -> None:
    for (left, top, right, bottom), colour in wordmark_rectangles(x, y, cell):
        draw.rectangle((left, top, right - 1, bottom - 1), fill=colour)


def header(picture: Image.Image, logo: Image.Image) -> Image.Image:
    """A README header: the logo at the left of the lettering, the two together in the middle, the lettering's pixels
    unchanged. The lettering is the rightmost WORDMARK_CELLS cells of what is drawn, with or without a logo before it."""
    right = picture.getchannel('A').getbbox()[2]
    words = picture.crop((right - WORDMARK_CELLS * HEADER_CELL, 0, right, picture.height))
    words = words.crop(words.getchannel('A').getbbox())
    mark = trimmed(logo)
    mark = mark.resize((round(mark.width * words.height / mark.height), words.height), Image.Resampling.LANCZOS)
    left = (picture.width - mark.width - HEADER_GAP - words.width) // 2
    top = (picture.height - words.height) // 2
    image = Image.new('RGBA', picture.size, CLEAR)
    image.alpha_composite(mark, (left, top))
    image.paste(words, (left + mark.width + HEADER_GAP, top))
    return image


def site_banner(consoles: Image.Image) -> Image.Image:
    """The wide banner: the lettering and its motto on the left, the consoles drawn at its right."""
    image = Image.new('RGBA', (2700, 396), COLORS['header'])
    draw = ImageDraw.Draw(image)
    cell = 18
    width = WORDMARK_CELLS * cell
    art = trimmed(consoles)
    scale = min(840 / art.width, 280 / art.height)
    art = art.resize((round(art.width * scale), round(art.height * scale)), Image.Resampling.LANCZOS)
    gap, squares = 120, 105
    left = (image.width - width - gap - art.width - squares) // 2
    wordmark(draw, left, 92, cell)
    try:
        font = ImageFont.truetype('segoeuib.ttf', 48)
    except OSError:
        font = ImageFont.load_default(size=48)
    # the motto's letters spread so its line is as wide as the name above it
    room = (width - sum(draw.textlength(letter, font=font) for letter in TAGLINE)) / (len(TAGLINE) - 1)
    x = float(left)
    for letter in TAGLINE:
        draw.text((round(x), 262), letter, font=font, fill=COLORS['muted'])
        x += draw.textlength(letter, font=font) + room
    art_left = left + width + gap
    image.alpha_composite(art, (art_left, (image.height - art.height) // 2 + 14))
    for dx, y, side in ((30, 118, 30), (69, 79, 36)):
        x = art_left + art.width + dx
        draw.rectangle((x, y, x + side - 1, y + side - 1), fill=COLORS['gold'])
    return image


def app_banner() -> Image.Image:
    image = Image.new('RGBA', (600, 132), CLEAR)
    cell = 7
    wordmark(ImageDraw.Draw(image), (image.width - WORDMARK_CELLS * cell) // 2, (image.height - 8 * cell) // 2, cell)
    return image


def banners() -> None:
    with Image.open(ROOT / MASTER) as source:
        logo = source.convert('RGBA')
    for name in ('dark', 'light'):
        path = ROOT / f'MEDIAS/RetroRecomp_header_{name}.png'
        with Image.open(path) as source:
            picture = source.convert('RGBA')
        header(picture, logo).save(path, optimize=True)
    with Image.open(ROOT / 'MEDIAS/RetroRecomp_consoles.png') as source:
        consoles = source.convert('RGBA')
    site_banner(consoles).save(ROOT / 'MEDIAS/RetroRecomp_ban.png', optimize=True)
    app_banner().save(ROOT / 'assets/Retro-Recomp-banner.png', optimize=True)


def cartridge() -> None:
    """The last game icon (artwork.prepare_icon), from the cartridge: its .ico and its 256-pixel square."""
    with Image.open(ROOT / CARTRIDGE) as source:
        drawing = source.convert('RGBA')
    pictures = {size: on_square(drawing, size) for size in ICON_SIZES}
    largest = max(ICON_SIZES)
    pictures[largest].save(ROOT / 'assets/Retro-Recomp-cartridge-256.png', optimize=True)
    pictures[largest].save(ROOT / 'assets/Retro-Recomp-cartridge.ico', sizes=[(n, n) for n in ICON_SIZES],
                           append_images=[pictures[n] for n in ICON_SIZES if n != largest])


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
    banners()
    cartridge()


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
