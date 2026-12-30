"""What the Sega Saturn engine cannot do yet, in words: why a game stopped, and which pictures it could not draw.

The engine's runner says it in registers: the access no device answered (`write address=25d00002 size=2 value=0000000c`), or the VDP2
settings of a picture it left out. A conversion that fails or loses pictures says what the game asked for, so that a player knows the disc
and the BIOS are right, and a report is enough to know which feature is missing."""
from __future__ import annotations

import re

RESULT = re.compile(r'^result=(.+?) pc=([0-9a-f]+)', re.M)
ACCESS = re.compile(r'^(read|write) address=([0-9a-f]+) size=(\d)(?: value=([0-9a-f]+))?', re.M)
BOOT = re.compile(r'^Saturn direct boot: (.+)$', re.M)
PICTURE = re.compile(r'^Cannot render the current VDP2 configuration((?: [0-9a-f]{3}=[0-9a-f]{4})*)\s*\nFrame (\d+) render failed', re.M)
RESERVED = re.compile(r'^reserved_reads count=(\d+) first=([0-9a-f]+) field=(\d+)', re.M)
HELD_DRAWS = re.compile(r'^held_draws count=(\d+) field=(\d+)', re.M)
LIGHT_GUN = re.compile(r'^light_gun ports=([12])', re.M)
OWN_WORDS = re.compile(r'^own_words from=([0-9a-f]+) bytes=(\d+)', re.M)
SOUND_LOST = re.compile(r'^sound_lost count=(\d+) first=([0-9a-f]+) field=(\d+) still=([01]) reason=(\S+)', re.M)
SOUND_MISSED = re.compile(r'^sound_missed what=(voice|transfer|register) count=(\d+) first=([0-9a-f]+) value=([0-9a-f]+) field=(\d+)', re.M)
# What the engine did without in the sound (70-silent-voices.patch): the report's id, what happened, and the same for the log.
MISSED_SOUNDS = {
    'voice': ('sound_silent_voices', 'the game started a voice with settings the sound chip\'s manual forbids or guarantees nothing for; the engine leaves it silent and '
              'the rest goes on; what a console plays then is not known', 'voices stayed silent, for settings the sound chip\'s manual forbids'),
    'transfer': ('sound_dma_not_made', 'the game asked the sound chip for a copy by its own DMA, which the engine does not make: it says at once that it has ended. The sound '
                 'may lack what was to be copied', 'copies by the sound chip\'s own DMA were not made'),
    'register': ('sound_unknown_registers', 'the game used addresses of the sound chip where its manual has no register; the engine answers 0 and a write is lost; what a '
                 'console does is not known', 'accesses to the sound chip met no register')}
VDP2_CODE = re.compile(r'^vdp2_code processor=(\S+) instructions=(\d+) first=([0-9a-f]+) field=(\d+)', re.M)
VDP2_BYTES = re.compile(r'^vdp2_byte_(write|read)s count=(\d+) first=([0-9a-f]+) field=(\d+)', re.M)

# Physical addresses (the SH-2's cache bits put aside), end exclusive.
PLACES = ((0x00000000, 0x00100000, 'the BIOS'), (0x00100000, 0x00180000, 'the SMPC (pads, clock, resets)'),
          (0x00180000, 0x00200000, 'the battery memory'), (0x00200000, 0x00300000, 'the low work RAM'),
          (0x01000000, 0x02000000, 'the link between the two SH-2'), (0x02000000, 0x04000000, 'the cartridge slot'),
          (0x04000000, 0x05000000, 'the cartridge slot'), (0x05000000, 0x05800000, 'the cartridge slot'),
          (0x05800000, 0x05900000, 'the CD block'), (0x05A00000, 0x05C00000, 'the sound (SCSP)'),
          (0x05C00000, 0x05D00000, 'the VDP1 memory'), (0x05D00000, 0x05E00000, 'the VDP1 registers'),
          (0x05E00000, 0x05F80000, 'the VDP2 memory'), (0x05F80000, 0x05FC0000, 'the VDP2 registers'),
          (0x05FE0000, 0x05FF0000, 'the SCU'), (0x06000000, 0x08000000, 'the high work RAM'))
VDP1_TV_MODE, VDP1_FRAME_CHANGE, VDP2_TV_MODE = 0x05D00000, 0x05D00002, 0x05F80000
DOUBLE_INTERLACE = 'a double-interlaced picture (448 lines)'


def _asked(kind: str, address: int, value: int | None) -> str:
    """One access no device answered, as the feature it asks for when it is a known one, else as the device and the address."""
    place = address & 0x1FFFFFFF
    if kind == 'write' and value is not None:
        if place == VDP1_TV_MODE and value & 6:
            return 'a rotated or HDTV VDP1 frame buffer'
        if place == VDP1_FRAME_CHANGE and value & 8:
            return DOUBLE_INTERLACE
        if place == VDP2_TV_MODE:
            mode = value >> 16 if value > 0xFFFF else value
            if mode & 0xC0:
                return DOUBLE_INTERLACE if mode & 0xC0 == 0xC0 else 'an interlaced picture'
            if mode & 7 > 3:
                return 'a picture for a high-resolution monitor'
    name = next((name for first, end, name in PLACES if first <= place < end), 'no known device')
    return f'a {kind} of {name} ({address:08x}' + (f', value {value:x})' if value is not None and kind == 'write' else ')')


def assumptions(text: str) -> list[dict]:
    """What this run rests on that no document or console has confirmed, for the report's hardware fidelity: empty when the game used none."""
    reads, held, own = RESERVED.search(text), HELD_DRAWS.search(text), OWN_WORDS.search(text)
    found = []
    if reads is not None and int(reads.group(1)):
        found.append({'id': 'sh2_reserved_reads', 'count': int(reads.group(1)), 'first_address': reads.group(2), 'first_field': int(reads.group(3)), 'answer': 0,
                      'status': 'assumption, not a fact',
                      'note': "the game reads addresses the SH7604 manual reserves (H'80000000 to H'BFFFFFFF, table 7.3); the engine answers 0 and goes on; "
                              'what a console answers is not known'})
    if held is not None and int(held.group(1)):
        found.append({'id': 'vdp1_held_draws', 'count': int(held.group(1)), 'first_field': int(held.group(2)), 'status': 'assumption, not a fact',
                      'note': 'the game asks for a drawing (PTMR 1) just before the sprite chip changes its picture; the engine begins it at the change, in the new '
                              "picture, where the VDP1 manual (4.3) says at once; it rests on the moment the engine gives to the change, the first horizontal blank "
                              'after the vertical one; what a console does is not known'})
    if own is not None:
        found.append({'id': 'sh2_own_words', 'first_address': own.group(1), 'bytes': int(own.group(2)), 'status': 'a known difference',
                      'note': 'both SH-2 use these words of the work RAM at the same time, each behind its cache, which native code does not have; the second one has '
                              'its own copy of them, each line read again at its first use after the game took it out of the cache. On the console a line can also leave '
                              'the cache by itself, and what that processor writes there reaches the memory too'})
    gun = LIGHT_GUN.search(text)
    if gun is not None:
        found.append({'id': 'light_gun_light', 'ports': int(gun.group(1)), 'status': 'a known difference',
                      'note': "the light gun sees the beam wherever it aims in a picture that is on; a real one sees nothing in a dark place (Sega's note STN-41), "
                              'which is why its games whiten the screen for a shot. Its delay is the one the game takes away where that was read, else a value between two games\''})
    lost = SOUND_LOST.search(text)
    if lost is not None and int(lost.group(1)):
        back = lost.group(4) == '0'
        found.append({'id': 'sound_68000_lost', 'count': int(lost.group(1)), 'first_address': lost.group(2), 'first_field': int(lost.group(3)),
                      'started_again': back, 'status': 'assumption, not a fact',
                      'reason': lost.group(5),
                      'note': ('the sound 68000 met an odd address' if lost.group(5) == 'odd-address' else 'the sound 68000 could not go on' if lost.group(5) == 'other' else
                               'the sound 68000 met an address nobody answers, as when a game starts it before it has loaded the sound program')
                              + '; the engine holds it there until its next reset and the rest goes on; what a console does with it meanwhile is not known. '
                              + ('The game started it again: it ran at the end of this run' if back else
                                 'The game had not started it again at the end of this run: its sound program plays nothing from there on')})
    for what, count, first, value, field in SOUND_MISSED.findall(text):
        if int(count):
            found.append({'id': MISSED_SOUNDS[what][0], 'count': int(count), 'first_address': first, 'first_value': value, 'first_field': int(field),
                          'status': 'missing, not a fact about the console', 'note': MISSED_SOUNDS[what][1]})
    for way, count, first, field in VDP2_BYTES.findall(text):
        if int(count):
            found.append({'id': f'vdp2_byte_{way}s', 'count': int(count), 'first_address': first, 'first_field': int(field), 'status': 'assumption, not a fact',
                          'note': "the VDP2 manual forbids single bytes in its registers and does not say what one does; the engine "
                                  + ('changes that byte of the register' if way == 'write' else 'answers with that byte of the register')})
    for processor, count, first, field in VDP2_CODE.findall(text):
        if int(count):
            found.append({'id': 'vdp2_code', 'processor': processor, 'count': int(count), 'first_address': first, 'first_field': int(field),
                          'status': 'interpreted, never native',
                          'note': "the game runs code it copied into the VDP2's memory; the interpreter runs it, and these instructions are counted among the interpreted "
                                  'ones of this processor'})
    return found


def assumption_in_words(used: dict) -> str:
    """One of them, for the conversion's log."""
    if used['id'] == 'light_gun_light':
        return 'the light gun sees the beam in the dark places of the picture too, where a real gun sees nothing.'
    if used['id'] == 'sh2_own_words':
        return (f'the second SH-2 has its own copy of {used["bytes"]} bytes from {used["first_address"]}, which both processors use at the same time; '
                'close to the console\'s caches, not the same.')
    if used['id'] == 'vdp1_held_draws':
        return (f'this game asked for {used["count"]} drawings just before a change of picture (the first in field {used["first_field"]}); the engine begins them '
                'at the change, an assumption: what a console does is not known.')
    if used['id'] == 'sound_68000_lost':
        return (f'the sound processor got lost {used["count"]} times (first at {used["first_address"]}, field {used["first_field"]}); the engine holds it until the game '
                'resets it, an assumption: what a console does is not known. '
                + ('The game started it again.' if used['started_again'] else 'The game had NOT started it again at the end of this run: its sound may stay silent.'))
    for name, _, words in MISSED_SOUNDS.values():
        if used['id'] == name:
            return f'{used["count"]} {words} (the first in field {used["first_field"]}, {used["first_address"]}: {used["first_value"]}); the game goes on without.'
    if used['id'] in ('vdp2_byte_writes', 'vdp2_byte_reads'):
        way = 'wrote' if used['id'] == 'vdp2_byte_writes' else 'read'
        return (f'this game {way} {used["count"]} single bytes in the VDP2 registers (first {used["first_address"]}); the engine takes each for that byte alone, an assumption: '
                'what a console does is not known.')
    if used['id'] == 'vdp2_code':
        return (f'{used["count"]} instructions of {used["processor"]} ran from the VDP2 memory (first {used["first_address"]}), in the interpreter: code there is never '
                'made native.')
    return (f'this game read {used["count"]} times at reserved addresses (first {used["first_address"]}); the engine answers 0, an assumption: '
            'what a console answers is not known.')


def stop_reason(text: str) -> str | None:
    """Why the runner's run stopped before its end; None when it did not say, or when the run went well."""
    boot = BOOT.search(text)
    if boot:
        return f'the engine cannot start this disc ({boot.group(1).strip()})'
    result = RESULT.search(text)
    if result is None or result.group(1) == 'ok':
        return None
    access = None
    for access in ACCESS.finditer(text):
        pass
    if access is not None:
        kind, address, _, value = access.groups()
        return 'the game asks for ' + _asked(kind, int(address, 16), int(value, 16) if value else None) + ', which the engine does not do yet'
    return f'{result.group(1)} at {result.group(2)}'


def _settings(registers: dict[int, int]) -> list[str]:
    """The features a refused picture's VDP2 registers ask for, the layers shown only; what the engine draws is not named."""
    get = registers.get
    on = shown = get(0x020, 0)
    # NBG0 or NBG1 with many colours, or allowed to be reduced, leaves no room for other backgrounds (74-screens-without-room.patch).
    colours = get(0x028, 0) >> 4 & 7, get(0x028, 0) >> 12 & 3
    crowded = [shown >> index & 1 and (colours[index] >= 2 or reduced & 2 or colours[index] == 1 and reduced & 1)
               for index, reduced in ((0, get(0x098, 0)), (1, get(0x098, 0) >> 8))]
    shown &= ~((0b1110 if colours[0] == 4 else 0b0100) if crowded[0] else 0) & ~(0b1000 if crowded[1] else 0)
    layers = [index for index in range(4) if shown & 1 << index] + ([4] if shown & 0x10 else [])
    found = []
    if shown & 0x20:
        found.append('a second rotating layer')
    if any(get(0x0EA, 0) >> 2 * index & 3 > 1 for index in layers):
        found.append('a priority that changes with the dot')
    # A transparency by character or by dot is drawn (63-special-colour-calculation.patch), but for these cases. A layer that others hide still says that
    # the picture has one (74).
    special = {index: get(0x0EE, 0) >> 2 * index & 3 for index in range(5) if on >> index & get(0x0EC, 0) >> index & 1 and get(0x0EE, 0) >> 2 * index & 3 in (1, 2)}
    depth = {0: get(0x028, 0) >> 4 & 7, 1: get(0x028, 0) >> 12 & 3, 2: get(0x02A, 0) >> 1 & 1, 3: get(0x02A, 0) >> 5 & 1, 4: get(0x02A, 0) >> 12 & 7}
    if any(special.get(index) == 2 and depth[index] >= 3 for index in layers):
        found.append('a transparency chosen by colour codes in a layer that has none')
    mixed = get(0x0EC, 0)
    adding = get(0x0E8, 0) & (mixed & shown & 0x1F | (mixed & 0x40) >> 1)            # the layers that calculate and add the line colour
    if special and mixed & 0x420 == 0x420 and not get(0x000, 0) & 2 and adding:
        found.append('four images mixed in one dot')
    windows = [get(0x0D0 + (index & 2), 0) >> 8 * (index & 1) & 0xFF for index in layers if index < 4] + ([get(0x0D4, 0) & 0xFF] if 4 in layers else [])
    windows.append(get(0x0D4, 0) >> 8 if get(0x0E0, 0) & 0x10 else 0)                 # the sprites' own
    mixing = get(0x0D6, 0) >> 8 if special else 0        # the window of the colour calculation, looked at for that transparency only
    if any(window & 0x20 for window in windows) or (mixing & 0x20 and get(0x0E0, 0) & 0x10):
        found.append('a window made of sprites')
    # A line colour by dot is drawn (73-line-colour-by-dot.patch), but for these cases.
    sides = {0: (0,), 1: (1,), 2: (0,), 3: (0, 1)}[get(0x0B0, 0) & 3]                                      # the tables the rotation mode reads it from (6.4)
    if 4 in layers and any(get(0x0B4, 0) >> 8 * side & 0x13 == 0x11 for side in sides) and adding:
        if get(0x022, 0) & 0x10 and get(0x022, 0) & 0x0F00:                                                # a block of one dot is none
            found.append('blocks of dots in a rotating layer with its own line colour')
        if adding & ~0x10:
            found.append('two layers that both add the line colour')
    return found


def pictures(text: str, checked: int) -> dict:
    """The pictures of a run that the engine left out: how many of the `checked`, the first field, and what they asked for."""
    missing = PICTURE.findall(text)
    asked: list[str] = []
    registers: list[str] = []
    for line, _ in missing:
        values = {int(name, 16): int(value, 16) for name, value in (part.split('=') for part in line.split())}
        asked += [feature for feature in _settings(values) if feature not in asked]
        if line.strip() not in registers:
            registers.append(line.strip())
    return {'checked': checked, 'not_drawn': len(missing), 'first_not_drawn': int(missing[0][1]) if missing else None,
            'asked_for': asked, 'vdp2_settings': registers[:8]}


def pictures_in_words(found: dict) -> str:
    what = ', '.join(found['asked_for']) or 'VDP2 settings ' + '; '.join(found['vdp2_settings'][:1])
    return f'{found["not_drawn"]} of {found["checked"]} pictures, from field {found["first_not_drawn"]}: {what}'
