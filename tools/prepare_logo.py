"""Make every picture of Retro-Recomp's logo from its masters: MEDIAS/RetroRecomp_logo.png, its letters white, and
MEDIAS/RetroRecomp_logo_black.png, the same for a light page (Arthur's logo of 14 December 2026, V11, which has no frame).

    python -B tools/prepare_logo.py                             # the icons, the banners, the cartridge icon
    python -B tools/prepare_logo.py --source WHITE.png BLACK.png    # first make the masters from new transparent drawings
    python -B tools/prepare_logo.py --cartridge FILE.png        # first make the cartridge's picture from a new drawing
    python -B tools/prepare_logo.py --menu                      # print the in-game menu's bitmap (native/retro_menu.c)

The application's icon stands on a dark plate: it is shown on light and dark desktops alike, where the white or the black
letters alone would be lost. At 16, 20 and 24 pixels a scaled drawing turns to mud: those are drawn pixel by pixel here, as
is the mark of the games' menu. In the window the logo has no plate and takes the theme's colours (gui/src/looks.rs). The
README's headers carry the logo at the left of the lettering (Arthur, 14 December 2026); the other banners carry the
lettering alone.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont

from retrorecomp.artwork import ICON_SIZES
from retrorecomp.branding import COLORS, GLYPHS, wordmark_rectangles
from retrorecomp.paths import ROOT

MASTER = 'MEDIAS/RetroRecomp_logo.png'
MASTER_BLACK = 'MEDIAS/RetroRecomp_logo_black.png'
# What the window draws, in Help and the credits: the white logo, its drawing's own box.
MARK, MARK_WIDTH = 'assets/Retro-Recomp-mark.png', 512
# Arthur's cartridge (the interface's picture): a game's last icon, since the logo never stands for a game.
CARTRIDGE = 'assets/Retro-Recomp-cartridge.png'
MASTER_SIDE = 1024
CLEAR = (0, 0, 0, 0)
PLATE = (24, 24, 24, 255)
COLOURS = {'.': CLEAR, 'k': PLATE, 'w': (255, 255, 255, 255), 'g': (214, 163, 36, 255)}

# The lettering's width in cells: each letter and the column after it, the last column left out.
WORDMARK_CELLS = sum(len(GLYPHS[letter][0]) + 1 for letter in 'Retro-Recomp') - 1
TAGLINE = 'YOUR ROMS. EVERY PLATFORM. MADE SIMPLE.'
HEADER_CELL, HEADER_GAP = 14, 56      # the headers' lettering, and the air between it and the logo
CARTRIDGE_WIDTH = 384

# '.' nothing, 'k' the plate, 'w' white, 'g' gold. R and its mirror image, the line with its triangle; the little squares of the
# mirrored R and the second line are left out, mud at these sizes.
SMALL = {
    16: """
..kkkkkkkkkkkk..
.kkkkkkkkkkkkkk.
kwwwwwkkkkgggggk
kwwkkwwkkggkkggk
kwwkkwwkkggkkggk
kwwwwwkkkkgggggk
kwwwwkkkkkkggggk
kwwkwwkkkkggkggk
kwwkkwwkkggkkggk
kwwkkwwkkggkkggk
kkkkkkkkkkkkkkkk
kwwwwkggggkwwwwk
kkkkkkkggkkkkkkk
kkkkkkkkkkkkkkkk
.kkkkkkkkkkkkkk.
..kkkkkkkkkkkk..
""",
    20: """
...kkkkkkkkkkkkkk...
.kkkkkkkkkkkkkkkkkk.
.kkkkkkkkkkkkkkkkkk.
kkwwwwwwkkkkggggggkk
kkwwwwwwwkkgggggggkk
kkwwkkkwwkkggkkkggkk
kkwwkkkwwkkggkkkggkk
kkwwwwwwwkkgggggggkk
kkwwwwwwkkkkggggggkk
kkwwkwwkkkkkkggkggkk
kkwwkwwwkkkkgggkggkk
kkwwkkwwkkkkggkkggkk
kkwwkkkwwkkggkkkggkk
kkkkkkkkkkkkkkkkkkkk
kkwwwwwkggggkwwwwwkk
kkkkkkkkkggkkkkkkkkk
kkkkkkkkkkkkkkkkkkkk
.kkkkkkkkkkkkkkkkkk.
.kkkkkkkkkkkkkkkkkk.
...kkkkkkkkkkkkkk...
""",
    24: """
....kkkkkkkkkkkkkkkk....
..kkkkkkkkkkkkkkkkkkkk..
.kkkkkkkkkkkkkkkkkkkkkk.
.kkkkkkkkkkkkkkkkkkkkkk.
kkkwwwwwwkkkkkkggggggkkk
kkkwwwwwwwkkkkgggggggkkk
kkkwwkkkwwwkkgggkkkggkkk
kkkwwkkkkwwkkggkkkkggkkk
kkkwwkkkwwwkkgggkkkggkkk
kkkwwwwwwwkkkkgggggggkkk
kkkwwwwwwkkkkkkggggggkkk
kkkwwkwwwkkkkkkgggkggkkk
kkkwwkkwwkkkkkkggkkggkkk
kkkwwkkwwwkkkkgggkkggkkk
kkkwwkkkwwkkkkggkkkggkkk
kkkwwkkkwwwkkgggkkkggkkk
kkkkkkkkkkkkkkkkkkkkkkkk
kkkwwwwwkggggggkwwwwwkkk
kkkkkkkkkkggggkkkkkkkkkk
kkkkkkkkkkkggkkkkkkkkkkk
.kkkkkkkkkkkkkkkkkkkkkk.
.kkkkkkkkkkkkkkkkkkkkkk.
..kkkkkkkkkkkkkkkkkkkk..
....kkkkkkkkkkkkkkkk....
""",
}

# The games' menu draws its mark from 2-bit cells (native/retro_menu.c, icon_logo): . nothing, g the menu's gold, w white.
# R and its mirror image, the line and the triangle of the logo: as tall as a title's capitals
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


def body(drawing: Image.Image) -> tuple[int, int, int, int]:
    """The box of the two letters and their line in a trimmed logo: what is put in the middle of an icon. The little squares,
    which stand past the mirrored R at its top right, do not count (Arthur, 14 December 2026)."""
    alpha = drawing.getchannel('A').point(lambda value: 255 if value >= 128 else 0)
    width, height = drawing.size
    left, _, right, _ = alpha.crop((0, height // 2, width, height)).getbbox()
    _, top, _, _ = alpha.crop((0, 0, width // 3, height)).getbbox()
    return left, top, right, height


def plated(logo: Image.Image, size: int) -> Image.Image:
    """The logo on its dark plate, which is drawn large and reduced for its round corners."""
    large = 8 * size
    image = Image.new('RGBA', (large, large), PLATE[:3] + (0,))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, large - 1, large - 1), radius=round(large * 0.19), fill=PLATE)
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    drawing = trimmed(logo)
    width = round(size * (0.84 if size <= 48 else 0.78))
    drawing = drawing.resize((width, round(drawing.height * width / drawing.width)), Image.Resampling.LANCZOS)
    left, top, right, bottom = body(drawing)
    image.alpha_composite(drawing, (round((size - left - right) / 2), round((size - top - bottom) / 2)))
    return image


def icon(logo: Image.Image, size: int) -> Image.Image:
    return pixel_art(size) if size in SMALL else plated(logo, size)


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
    for name, master in (('dark', MASTER), ('light', MASTER_BLACK)):
        with Image.open(ROOT / master) as source:
            logo = source.convert('RGBA')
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


def make_master(source: Path, master: str) -> None:
    with Image.open(source) as drawing:
        on_square(drawing.convert('RGBA'), MASTER_SIDE).save(ROOT / master, optimize=True)


def make_cartridge(source: Path) -> None:
    with Image.open(source) as drawing:
        picture = trimmed(drawing.convert('RGBA'))
    picture.resize((CARTRIDGE_WIDTH, round(picture.height * CARTRIDGE_WIDTH / picture.width)), Image.Resampling.LANCZOS).save(
        ROOT / CARTRIDGE, optimize=True)


def main() -> None:
    with Image.open(ROOT / MASTER) as source:
        logo = trimmed(source.convert('RGBA'))
    logo.resize((MARK_WIDTH, round(logo.height * MARK_WIDTH / logo.width)), Image.Resampling.LANCZOS).save(ROOT / MARK, optimize=True)
    # the wide copy the site's builder reads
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
        if len(arguments) == 3 and arguments[0] == '--source':
            make_master(Path(arguments[1]), MASTER)
            make_master(Path(arguments[2]), MASTER_BLACK)
        elif len(arguments) == 2 and arguments[0] == '--cartridge':
            make_cartridge(Path(arguments[1]))
        elif arguments:
            raise SystemExit(__doc__)
        main()
