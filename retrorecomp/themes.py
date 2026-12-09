"""Colour themes of the converter's window (converter only: no game, no stamp reads this module).

`branding.COLORS` is hashed by the stamp of every machine, so it never changes. The window reads PALETTE instead: a dict that starts
as a copy of COLORS and is overlaid, once, by the theme the player chose in Options (preference `theme`). The overlay is applied the
first time this module is imported, which is before any interface module builds a module-level colour, so a change of theme takes
effect at the next start. The interface modules do `from .themes import PALETTE as COLORS` and read it exactly as they read the
branding dict before.

A preset gives the 18 keys of branding.COLORS (`gold` is the accent whatever its hue: the hyphen of the wordmark, the primary button,
the focus ring). Presets are checked by tests/test_themes.py: the text against the background and against the field is at least
4.5:1 (WCAG 2.x). In-game menus and generated games are not themed here.
"""
from __future__ import annotations

from contextlib import contextmanager

from . import branding
from .branding import COLORS as BRANDING_COLORS

DEFAULT = 'retro'
KEYS = tuple(BRANDING_COLORS)

PRESETS = {
    # Anthracite and gold: the look the converter always had (the branding dict itself, not a copy of its values).
    'retro': BRANDING_COLORS,
    # A light theme, warm paper tones with a dark gold accent.
    'daylight': {
        'background': '#f3f1ec', 'header': '#e4e0d6', 'field': '#ffffff',
        'panel': '#ebe8e1', 'button': '#dcd8cd', 'hover': '#cfcabd',
        'border': '#8a867a', 'subtle_border': '#c9c5b9', 'text': '#1c1c1c',
        'muted': '#55524a', 'disabled': '#8c8a82', 'gold': '#9a6700',
        'gold_hover': '#7a5200', 'gold_text': '#ffffff', 'selected': '#f1deaa',
        'success': '#1f6f3a', 'error': '#b3261e', 'green': '#1f8a3c',
    },
    # Black and white with a yellow accent: the widest margins, for low vision.
    'contrast': {
        'background': '#000000', 'header': '#000000', 'field': '#000000',
        'panel': '#0a0a0a', 'button': '#1a1a1a', 'hover': '#333333',
        'border': '#ffffff', 'subtle_border': '#8c8c8c', 'text': '#ffffff',
        'muted': '#e0e0e0', 'disabled': '#9a9a9a', 'gold': '#ffdd00',
        'gold_hover': '#fff04d', 'gold_text': '#000000', 'selected': '#1f3f8f',
        'success': '#5dff8a', 'error': '#ff8a85', 'green': '#3dff6b',
    },
    # A cool dark blue with a sky-blue accent.
    'ocean': {
        'background': '#0f1b2b', 'header': '#0a1420', 'field': '#0a1420',
        'panel': '#14233a', 'button': '#1d3050', 'hover': '#2a4268',
        'border': '#4f6d96', 'subtle_border': '#25395a', 'text': '#eef3fa',
        'muted': '#a9b9d0', 'disabled': '#6a7c96', 'gold': '#4fa8ff',
        'gold_hover': '#7bc0ff', 'gold_text': '#08121f', 'selected': '#1f4570',
        'success': '#8fd6a6', 'error': '#f2a29f', 'green': '#45c58a',
    },
    # A dark green with a lime accent.
    'forest': {
        'background': '#17211b', 'header': '#0f1712', 'field': '#0f1712',
        'panel': '#1c2a22', 'button': '#263a2e', 'hover': '#33503f',
        'border': '#5e7d68', 'subtle_border': '#2d4234', 'text': '#f1f6f2',
        'muted': '#aec4b5', 'disabled': '#6f8577', 'gold': '#c9d65a',
        'gold_hover': '#dfe987', 'gold_text': '#121a0f', 'selected': '#3f5a2c',
        'success': '#9bd7a8', 'error': '#f0a7a2', 'green': '#5ed07a',
    },
    # Volcanic charcoal with a molten orange accent.
    'lava': {
        'background': '#1d1513', 'header': '#140e0d', 'field': '#140e0d', 'panel': '#241a17', 'button': '#33231f', 'hover': '#47302a',
        'border': '#7a5a50', 'subtle_border': '#3a2a25', 'text': '#f7efec', 'muted': '#c8b3ac', 'disabled': '#85706a', 'gold': '#ff6a1a',
        'gold_hover': '#ff8c4a', 'gold_text': '#1a0d06', 'selected': '#5a2416', 'success': '#9fd3a3', 'error': '#ff9a8f', 'green': '#56c26f',
    },
    # A second light theme: ice white and pale blue with a deep blue accent.
    'polar': {
        'background': '#eef3f7', 'header': '#dde7ef', 'field': '#ffffff', 'panel': '#e4ecf2', 'button': '#d3dfe9', 'hover': '#c3d3e0',
        'border': '#7d8fa0', 'subtle_border': '#c2cfdb', 'text': '#14202b', 'muted': '#4a5a69', 'disabled': '#8593a0', 'gold': '#1d5fa8',
        'gold_hover': '#164b86', 'gold_text': '#ffffff', 'selected': '#cfe2f7', 'success': '#1d6b3c', 'error': '#b42318', 'green': '#1f8a4a',
    },
    # Deep purple with a magenta accent.
    'psyka': {
        'background': '#1a1029', 'header': '#120a1e', 'field': '#120a1e', 'panel': '#221536', 'button': '#301d4b', 'hover': '#432966',
        'border': '#7a5ca3', 'subtle_border': '#34224f', 'text': '#f6f0ff', 'muted': '#c3b3dc', 'disabled': '#7f6e99', 'gold': '#ff4fd8',
        'gold_hover': '#ff86e5', 'gold_text': '#1a0617', 'selected': '#4a2a7a', 'success': '#8ff0c0', 'error': '#ff9fb0', 'green': '#3de0a0',
    },
    # A green phosphor monitor: near-black with green text and a bright green accent.
    'phosphor': {
        'background': '#0b120c', 'header': '#070c08', 'field': '#070c08', 'panel': '#0f1a11', 'button': '#16261a', 'hover': '#213a27',
        'border': '#3f7a4c', 'subtle_border': '#1c3122', 'text': '#c8ffd2', 'muted': '#86c895', 'disabled': '#4f7a59', 'gold': '#39ff6a',
        'gold_hover': '#7dff9b', 'gold_text': '#031006', 'selected': '#1d4a28', 'success': '#9cffb3', 'error': '#ff9a8a', 'green': '#39ff6a',
    },
    # Night navy with a cyan neon accent.
    'neon': {
        'background': '#12122a', 'header': '#0b0b1e', 'field': '#0b0b1e', 'panel': '#18183a', 'button': '#22224f', 'hover': '#31316b',
        'border': '#6a6ab0', 'subtle_border': '#2a2a55', 'text': '#f2f2ff', 'muted': '#b5b5e0', 'disabled': '#75759e', 'gold': '#00e5ff',
        'gold_hover': '#6ff0ff', 'gold_text': '#06101f', 'selected': '#3a2470', 'success': '#8fe8b8', 'error': '#ff8fb0', 'green': '#3ee09a',
    },
}
# The words of the option (one i18n key per preset); the order is the one of the list in Options.
NAME_KEYS = {name: 'theme_' + name for name in PRESETS}

PALETTE = dict(BRANDING_COLORS)
current = DEFAULT


def mix(base: str, foreground: str, visibility: float = 0.50) -> str:
    """`foreground` blended over `base` ('#rrggbb' each), `visibility` 0 to 1."""
    channel = lambda color, at: int(color[at:at + 2], 16)
    values = [round(channel(base, at) * (1 - visibility) +
                    channel(foreground, at) * visibility) for at in (1, 3, 5)]
    return '#{:02x}{:02x}{:02x}'.format(*values)


def _luminance(colour: str) -> float:
    def part(at):
        value = int(colour[at:at + 2], 16) / 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(1) + 0.7152 * part(3) + 0.0722 * part(5)


def contrast_ratio(first: str, second: str) -> float:
    """The WCAG 2.x contrast ratio of two '#rrggbb' colours (1 to 21)."""
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette_of(name: str) -> dict:
    """The full palette of a preset: its 18 keys, plus the shades the window derives from them (card, card2, odd_row), which
    equal the grey literals the default look always used, so the default theme draws what it drew before."""
    base = PRESETS.get(name, PRESETS[DEFAULT])
    palette = {key: base[key] for key in KEYS}
    palette['card'] = mix(palette['panel'], palette['button'], 0.2)
    palette['card2'] = mix(palette['panel'], palette['button'], 0.8)
    palette['odd_row'] = mix(palette['field'], palette['background'], 0.5)
    return palette


def select(name) -> str:
    """Make `name` the window's palette (an unknown name is the default). PALETTE keeps its identity, so a module that already
    holds it sees the change. Returns the name used."""
    global current
    current = name if name in PRESETS else DEFAULT
    PALETTE.clear()
    PALETTE.update(palette_of(current))
    return current


def saved_name() -> str:
    """The theme the player chose (preference `theme`); the default when there is none or it is unknown."""
    from .paths import load_preferences
    name = load_preferences().get('theme')
    return name if isinstance(name, str) and name in PRESETS else DEFAULT


def ink_on(background: str) -> dict:
    """The header's text colours (text, muted, gold) over `background`: the theme's own while they read there (4.5:1), else the
    default look's light ones. A shop header band is dark whatever the theme, so a light theme must not draw dark text on it."""
    if contrast_ratio(PALETTE['text'], background) >= 4.5:
        return {key: PALETTE[key] for key in ('text', 'muted', 'gold')}
    return {key: BRANDING_COLORS[key] for key in ('text', 'muted', 'gold')}


def scene_ink(*backgrounds: str) -> dict:
    """The text colours (text, muted, gold, gold_hover, gold_text) for a scene that stays dark whatever the theme (the help, the
    credits): `ink_on` decides for the text, as the header does on a shop band; then each other colour keeps the theme's own while it
    reads on every background (4.5:1; gold_text on the gold, 3:1) and takes the default look's otherwise."""
    base = ink_on(backgrounds[0])
    own = base['text'] == PALETTE['text']
    result = dict(base)
    for key in ('gold_hover', 'gold_text'):
        result[key] = PALETTE[key] if own else BRANDING_COLORS[key]
    for key in ('muted', 'gold', 'gold_hover'):
        if any(contrast_ratio(result[key], background) < 4.5 for background in backgrounds):
            result[key] = BRANDING_COLORS[key]
    if contrast_ratio(result['gold_text'], result['gold']) < 4.5:
        result['gold_text'] = BRANDING_COLORS['gold_text']
    if any(contrast_ratio(result['text'], background) < 4.5 for background in backgrounds):
        result['text'] = BRANDING_COLORS['text']
    return result


def scene() -> dict:
    """The colours of the converter's scenes, the help and the credits: background, card, edge (a card's border), tile (a gold
    card's border), face and rim (a button drawn on them), star (the credits' starfield), version (its footer), and the inks text,
    muted, gold, gold_hover, gold_text. The default look keeps its dark scene, literal for literal. Every other theme takes its
    own tokens (Arthur, 3 December 2026: « que toutes les zones suivent le thème »): a light theme gets a light scene, its own
    dark inks on it, its accent for the gold."""
    if current == DEFAULT:
        return dict(background='#141414', card='#202020', edge='#33302a', tile='#584b2a', face='#262626', rim='#4a4a4a',
                    star='#777269', version='#777777', **scene_ink('#141414', '#202020'))
    p = PALETTE
    gold = p['gold']
    return dict(background=p['background'], card=p['panel'], edge=p['subtle_border'], tile=mix(p['panel'], gold, 0.45),
                face=p['button'], rim=p['border'], star=mix(p['background'], p['text'], 0.45), version=p['muted'],
                text=p['text'], muted=p['muted'], gold=gold, gold_hover=p.get('gold_hover', gold),
                gold_text=p.get('gold_text', p['background']))


def accent_wash(base: str, *inks: str, share: float = 0.14) -> str:
    """`base` with a faint share of the theme's accent (gold) in it, for a box that must stand out from its panel (a warning):
    the share is lowered until every one of `inks` reads on it (4.5:1); `base` itself when none does."""
    while share > 0.005:
        colour = mix(base, PALETTE['gold'], share)
        if all(contrast_ratio(ink, colour) >= 4.5 for ink in inks):
            return colour
        share -= 0.02
    return base


def accent_share(literal: str, base: str) -> float:
    """How much of the default look's gold over `base` the colour `literal` is (least squares over its channels, 0 to 1):
    a dark gold of the default look becomes the same share of another theme's accent (credits_demo.scene_gold)."""
    channel = lambda colour: [int(colour[at:at + 2], 16) for at in (1, 3, 5)]
    low, high, value = channel(base), channel(BRANDING_COLORS['gold']), channel(literal)
    span = sum((h - b) ** 2 for b, h in zip(low, high))
    if not span:
        return 0.0
    return max(0.0, min(1.0, sum((v - b) * (h - b) for b, h, v in zip(low, high, value)) / span))


def status_tints() -> dict:
    """The row backgrounds of the collection's table (new_hints, bad, covered). The default look keeps its literals; the other
    themes blend the status colour (gold_hover, error, success) faintly into the field, so the row reads on a light field too."""
    if current == DEFAULT:
        return {'new_hints': '#382e1d', 'bad': '#332724', 'covered': '#202b23'}
    return {name: mix(PALETTE['field'], PALETTE[key], 0.15)
            for name, key in (('new_hints', 'gold_hover'), ('bad', 'error'), ('covered', 'success'))}


@contextmanager
def _branding_shows_palette():
    """branding.apply_theme reads branding.COLORS when it runs. branding.py is hashed by every game, so it is not edited: the dict
    is overlaid for the length of that one call (start-up, one thread) and put back afterwards."""
    saved = dict(BRANDING_COLORS)
    BRANDING_COLORS.update({key: PALETTE[key] for key in KEYS})
    try:
        yield
    finally:
        BRANDING_COLORS.clear()
        BRANDING_COLORS.update(saved)


def apply_theme(app, font_family='Segoe UI'):
    """branding.apply_theme (the ttk styles) painted with the window's palette."""
    with _branding_shows_palette():
        return branding.apply_theme(app, font_family)


def wordmark_rectangles(x=0, y=0, scale=1):
    """branding.wordmark_rectangles (the letter shapes) in the theme's colours: letters in the text colour, the hyphen in the accent."""
    hyphen = BRANDING_COLORS['gold']
    for box, colour in branding.wordmark_rectangles(x, y, scale):
        yield box, PALETTE['gold'] if colour == hyphen else PALETTE['text']


select(saved_name())
