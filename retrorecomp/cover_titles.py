"""Artwork-only title matching, shared by local catalogues and cover services.

ROM identification and duplicate detection must never use these relaxed rules.
Callers restrict the candidates to the requested console before matching.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata

from . import cover_aliases


TITLE_ALIASES = cover_aliases.TITLE_ALIASES
_ROMAN = {'i': '1', 'ii': '2', 'iii': '3', 'iv': '4', 'v': '5',
          'vi': '6', 'vii': '7', 'viii': '8', 'ix': '9', 'xi': '11',
          'xii': '12', 'xiii': '13', 'xiv': '14', 'xv': '15', 'xvi': '16'}
# X is intentionally a letter: Mega Man X and Mega Man 10 are distinct games.
_WORDS = {'brothers': 'bros', 'versus': 'vs', 'junior': 'jr'}
_ARTICLES = frozenset(('a', 'an', 'the', 'and', 'n'))
_SUBTITLE = re.compile(r'\s+[-\u2013\u2014]\s+|:\s*|\s+starring\s+', re.I)
_SPECIAL_EDITIONS = frozenset(('hack', 'redux', 'redesign', 'randomizer', 'remix',
                               'dx', 'deluxe', 'remastered', 'prototype', 'alpha',
                               'beta', 'demo', 'collection', 'trilogy'))


def clean_title(name: str) -> str:
    while re.search(r'\s*(?:\([^)]*\)|\[[^]]*\])\s*$', name):
        name = re.sub(r'\s*(?:\([^)]*\)|\[[^]]*\])\s*$', '', name)
    name = re.sub(r'^(.+?),\s*(The|A|An)(?=\s*(?:-|:|\(|\[|$))',
                  r'\2 \1', name, flags=re.I).strip()
    # MAME artwork repeats the same game under two subtitle aliases. Its
    # slash becomes an underscore in public filenames. Collapse only identical
    # game heads (including every sequel/year token), never two different games.
    aliases = re.split(r'\s+[/_]\s+', name, maxsplit=1)
    if len(aliases)==2:
        first,second=(_tokens(_SUBTITLE.split(part,maxsplit=1)[0]) for part in aliases)
        if first and first==second:
            name=aliases[0]
    return name


def normalized(name: str, *, base: bool = False) -> str:
    if base:
        name = clean_title(name)
    else:
        name = re.sub(r'^(.+?),\s*(The|A|An)(?=\s*(?:-|\(|\[|$))',
                      r'\2 \1', name, flags=re.I)
    name = unicodedata.normalize('NFKD', name).casefold()
    return ''.join(c for c in name if c.isalnum())


_SHORT_REGIONS = {'us': 'usa', 'eu': 'europe', 'jp': 'japan'}


def regions(name: str) -> set[str]:
    """The regions a file's name gives, in No-Intro's words; a short tag of its own, « (US) », says the same."""
    name = name.casefold()
    return set(re.findall(r'europe|usa|japan|brazil|world|korea', name)) | {_SHORT_REGIONS[tag] for tag in re.findall(r'\((us|eu|jp)\)', name)}


def _tokens(name: str) -> tuple[str, ...]:
    text = unicodedata.normalize('NFKD', name).casefold()
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"['\u2019](?=[a-z])", '', text)
    words = re.findall(r'[^\W\d_]+|\d+', text)
    # Publisher branding is optional on the box, unlike words such as Super.
    if words and words[0] in ('disney', 'disneys'):
        words = words[1:]
    return tuple(_ROMAN.get(w, _WORDS.get(w, w)) for w in words if w not in _ARTICLES)


@dataclass(frozen=True)
class _Title:
    exact: str
    key: str
    numbers: tuple[str, ...]
    head: str
    subtitle: bool


@lru_cache(maxsize=8192)
def _describe(name: str) -> _Title:
    base = clean_title(name)
    tokens = _tokens(base)
    parts = _SUBTITLE.split(base, maxsplit=1)
    return _Title(normalized(base), ''.join(tokens),
                  tuple(t for t in tokens if t.isdecimal()),
                  ''.join(_tokens(parts[0])), len(parts) > 1)


def _queries(rom_name: str, title: str, *, arcade: bool = False) -> list[str]:
    names = []
    for name in (rom_name, title):
        base = clean_title(name)
        key = normalized(base)
        alias = TITLE_ALIASES.get(key) or (cover_aliases.ARCADE_TITLE_ALIASES.get(key, '') if arcade else '')
        for variant in (base, *base.split(' ~ '), alias):
            if variant and variant not in names:
                names.append(variant)
    return names


def sequence_numbers(name: str) -> tuple[str, ...]:
    return _describe(name).numbers


def _editions(name: str) -> frozenset[str]:
    return frozenset(re.findall(r'\b[a-z]+\b', name.casefold())) & _SPECIAL_EDITIONS


def _near(left: str, right: str) -> float:
    """At most one edit, or two on long titles, including adjacent swaps."""
    minimum = min(len(left), len(right))
    limit = 2 if minimum >= 16 else 1
    if minimum < 6 or abs(len(left) - len(right)) > limit:
        return 0
    previous = list(range(len(right) + 1))
    before = previous
    for i, a in enumerate(left, 1):
        row = [i]
        for j, b in enumerate(right, 1):
            distance = min(previous[j] + 1, row[j - 1] + 1,
                           previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == right[j - 2] and left[i - 2] == b:
                distance = min(distance, before[j - 2] + 1)
            row.append(distance)
        if min(row) > limit:
            return 0
        before, previous = previous, row
    return 1 - previous[-1] / max(len(left), len(right)) if previous[-1] <= limit else 0


def _score(query: _Title, candidate: _Title, *, fuzzy: bool, whole_titles: bool = False) -> float:
    if query.exact and query.exact == candidate.exact:
        return 1
    if not query.key or query.numbers != candidate.numbers:
        return 0
    if query.key == candidate.key:
        return .99
    if query.subtitle != candidate.subtitle:
        short, long = (candidate, query) if query.subtitle else (query, candidate)
        if short.key == long.head:
            # An arcade board's « title » and « title: subtitle » are two games (`whole_titles`).
            return 0 if whole_titles else .96
        if fuzzy and not whole_titles:
            similarity = _near(short.key, long.head)
            if similarity:
                return .86 + .01 * similarity
    if not fuzzy:
        return 0
    similarity = _near(query.key, candidate.key)
    return .90 + .01 * similarity if similarity else 0


# A file named after one of a game's alternative names scores this much below a file named after the game itself.
ALTERNATIVE_PENALTY = .03


@lru_cache(maxsize=8192)
def _alternatives(name: str) -> tuple[str, ...]:
    """The first name a No-Intro file gives its game when it has several ("Columns / Shapes and Columns", whose slash the
    thumbnail collections turn into " _ "). A slash and an "&" become the same " _ ", so each leading run of names is
    offered: "Putt _ Putter _ Minigolf" offers "Putt" and "Putt _ Putter" (Putt & Putter). A later name alone is never
    offered: "Tennis Ace _ Super Tennis" is not the box of another game called Super Tennis. The whole name is not one."""
    base = clean_title(name)
    parts = [part.strip() for part in base.split(' _ ')]
    if len(parts) < 2 or not all(parts):
        return ()
    return tuple(' _ '.join(parts[:end]) for end in range(1, len(parts)))


def matching_indices(names: list[str], rom_name: str, title: str, *, alternatives: bool = False,
                     whole_titles: bool = False) -> list[int]:
    """Return editions of one sufficiently clear title, otherwise no match. With `alternatives`, a file named after several
    names of its game (No-Intro thumbnails) also answers to its first name (`_alternatives`)."""
    queries = [_describe(q) for q in _queries(rom_name, title, arcade=whole_titles)]
    # An abbreviated export label must not remove a sequel number from the ROM.
    authoritative = _describe(rom_name).numbers
    if authoritative:
        queries = [q for q in queries if q.numbers == authoritative]
    candidates = [_describe(name) for name in names]
    requested_editions = _editions(rom_name) | _editions(title)
    # Do not calculate edit distances for ordinary exact/canonical lookups.
    plain_keys = {q.key for q in queries if not q.subtitle}
    for fuzzy in (False, True):
        groups = {}
        for index, candidate in enumerate(candidates):
            editions = _editions(names[index])
            # A word of a subtitle that is a name is not an edition of the title it follows: "Speedball 2" is the box
            # of "Speedball 2 - Brutal Deluxe", whose "Deluxe" names the game, not a deluxe edition of it. Only for a
            # query without a subtitle that equals the candidate's head, and only when the subtitle holds other
            # words too ("Super Metroid - Redux" is still the Redux edition); edition words of the head or of the
            # bracketed tags still count.
            if candidate.subtitle and candidate.head in plain_keys:
                head, subtitle = _SUBTITLE.split(clean_title(names[index]), maxsplit=1)
                if set(_tokens(subtitle)) - _SPECIAL_EDITIONS:
                    editions = _editions(head + names[index][len(clean_title(names[index])):])
            if not editions <= requested_editions:
                continue
            score = max((_score(q, candidate, fuzzy=fuzzy, whole_titles=whole_titles) for q in queries), default=0)
            for alternative in (_alternatives(names[index]) if alternatives else ()):
                # Only an exact first name counts, and a little lower, so a file that bears the name itself always wins.
                described = _describe(alternative)
                exact = max((_score(q, described, fuzzy=False) for q in queries), default=0)
                if exact >= .99:
                    score = max(score, exact - ALTERNATIVE_PENALTY)
            if score > 0:
                group = groups.setdefault(candidate.key, [0, []])
                group[0] = max(group[0], score)
                group[1].append(index)
        if groups:
            break
    ranked = sorted(groups.values(), key=lambda group: group[0], reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < .025):
        return []
    return ranked[0][1]


def search_queries(rom_name: str, title: str) -> list[str]:
    """Try at most three search strings, only after an earlier lookup misses."""
    names = _queries(title, rom_name)
    for name in tuple(names):
        head = _SUBTITLE.split(name, maxsplit=1)[0]
        if _describe(head).numbers == _describe(name).numbers and head not in names:
            names.append(head)
        digits = re.sub(r'\b(?:XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|III|II|V|I)\b',
                        lambda m: _ROMAN[m[0].casefold()], name)
        if digits != name and digits not in names:
            names.append(digits)
    return names[:3]
