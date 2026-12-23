"""labels.py <font> <out.h>: the words of the pad on the screen as grey masks, drawn once here: the phone's Linux needs no font program. Needs Pillow."""
import sys

from PIL import Image, ImageDraw, ImageFont

WORDS = ('A B C D X Y Z 1 2 3 4 5 6 I II L R L1 R1 L2 R2 START SELECT PAUSE MODE RUN COIN SPACE RETURN ENTER F1 KEYPAD').split()
SIZE, BOLD = 64, 1.5


def main(font_path, out):
    font = ImageFont.truetype(font_path, SIZE)
    top, bottom = (font.getbbox('H')[1], font.getbbox('H')[3])
    lines, table = [], []
    for index, word in enumerate(WORDS):
        left, _, right, _ = font.getbbox(word)
        image = Image.new('L', (right - left + 6, bottom - top + 6))
        ImageDraw.Draw(image).text((3 - left, 3 - top), word, 255, font, stroke_width=BOLD, stroke_fill=255)
        lines.append(f'static const unsigned char word{index}[] = {{{",".join(map(str, image.tobytes()))}}};')
        table.append(f'{{"{word}", {image.width}, {image.height}, word{index}}}')
    text = '/* made by labels.py */\n' + '\n'.join(lines) + '\nstatic const struct word { const char *text; int w, h; const unsigned char *grey; } words[] = {' + ', '.join(table) + '};\n'
    with open(out, 'w', newline='\n') as file:
        file.write(text)


main(*sys.argv[1:])
