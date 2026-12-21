"""Assemble a CPS-1 set's memory regions and board description for the runtime.

Load operations follow MAME's ROM loader: grouped and skipped writes,
reversed word groups, CONTINUE/RELOAD/IGNORE on the same file, FILL and COPY
processed in definition order. Regions hold logical byte order (the 68000
program region is big-endian as addressed). Nothing is written beside ROMs.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
from zipfile import ZipFile

from . import cps1_catalogue, cps1_kabuki, cps2_catalogue

# (group size, skip, reversed) per load operation.
LAYOUTS = {'load': (1, 0, False), 'load16_byte': (1, 1, False), 'load16_word': (1, 0, False),
           'load16_word_swap': (2, 0, True), 'load32_byte': (1, 3, False),
           'load64_byte': (1, 7, False), 'load64_word': (2, 6, False)}
RUNTIME_REGIONS = ('maincpu', 'audiocpu', 'gfx', 'oki', 'stars', 'audiocpu-op', 'qsound', 'audiorom_raw', 'qsound_dsp', 'maincpu-op')
PORTS = ('IN0', 'IN1', 'IN2', 'IN3', 'DSWA', 'DSWB', 'DSWC')


def member_bytes(game_set) -> dict:
    """Re-read the identified members; contents must still match the identity."""
    data = {}
    for member in game_set.members:
        with ZipFile(member['archive']) as archive:
            payload = archive.read(member['archive_path'])
        if member.get('half'):                  # a ROM stored twice over (retrorecomp/cps2.py, DOUBLED_BY_FBNEO): the first half is the ROM
            payload = payload[:len(payload) // 2]
        if hashlib.sha256(payload).hexdigest() != member['sha256']:
            raise ValueError('CPS-1 ROM ' + member['name'] + ' changed after identification.')
        data[member['name']] = payload
    return data


def _write(region: bytearray, offset: int, payload: bytes, layout: tuple, tag: str, name: str):
    group, skip, reverse = layout
    count = (len(payload) + group - 1) // group
    if offset + count * group + (count - 1) * skip > len(region):
        raise ValueError(f'CPS-1 ROM {name} does not fit region {tag}.')
    if skip == 0 and not reverse:
        region[offset:offset + len(payload)] = payload
        return
    position = offset
    for start in range(0, len(payload), group):
        chunk = payload[start:start + group]
        if reverse:
            for index, value in enumerate(chunk):
                region[position + group - 1 - index] = value
        else:
            region[position:position + len(chunk)] = chunk
        position += group + skip


def assemble(game: dict, files: dict) -> dict:
    regions = {}
    for spec in game['regions']:
        tag = spec['tag']
        region = regions[tag] = bytearray([spec['erase'] or 0]) * spec['bytes']
        payload, cursor, layout, name = None, 0, None, ''
        for load in spec['loads']:
            op = load['op']
            if op in LAYOUTS:
                if load.get('no_dump'):
                    payload, name = None, load['name']
                    continue
                payload, name, layout = files[load['name']], load['name'], LAYOUTS[op]
                part, cursor = payload[:load['bytes']], load['bytes']
                _write(region, load['offset'], part, layout, tag, name)
            elif op in ('continue', 'reload', 'ignore'):
                if payload is None:
                    continue
                if op == 'reload':
                    cursor = 0
                if op == 'ignore':
                    cursor += load['bytes']
                    continue
                part = payload[cursor:cursor + load['bytes']]
                if len(part) != load['bytes']:
                    raise ValueError(f'CPS-1 ROM {name} is shorter than its layout.')
                _write(region, load['offset'], part, layout, tag, name)
                cursor += load['bytes']
            elif op == 'fill':
                region[load['offset']:load['offset'] + load['bytes']] = bytes([load['value'] & 0xff]) * load['bytes']
            elif op == 'copy':
                source = regions[load['source']]
                region[load['offset']:load['offset'] + load['bytes']] = \
                    source[load['source_offset']:load['source_offset'] + load['bytes']]
            else:
                raise ValueError('Unknown CPS-1 load operation ' + op)
    return regions


def board_kind(board: Path) -> str:
    """'cps2', 'qsound' (the CPS-1.5) or 'cps1': what a board folder describes, read from its `board.txt` (the descriptor of the catalogue's `machine`).

    The one answer to "is this the CPS-2 board" for everything that works from the folder (the code generator, the build); a region file left
    in a reused folder decides nothing."""
    descriptor_file = Path(board) / 'board.txt'
    if not descriptor_file.is_file():
        return 'cps1'
    for line in descriptor_file.read_text(encoding='ascii').splitlines():
        if line.startswith('machine '):
            return line.split()[1]
    return 'cps1'


def pang3_decrypt(program: bytes) -> bytes:
    """Pang! 3's program from 0x80000 to 0xfffff is scrambled by a PLD on the board (MAME's init_pang3): only the low byte of each
    68000 word (the odd address of our big-endian image)."""
    table = bytearray(256)
    for value in range(256):
        out = 0
        for bit, flip in ((0x01, 0x04), (0x02, 0x21), (0x04, 0x01), (0x10, 0x40), (0x20, 0x06), (0x40, 0x08)):
            if value & bit:
                out ^= flip
        if not value & 0x08:
            out ^= 0x50
        if not value & 0x80:
            out ^= 0x88
        table[value] = out
    out_program = bytearray(program)
    if len(out_program) < 0x100000:
        raise ValueError('The Pang! 3 program ROM is shorter than 1 MiB.')
    out_program[0x80001:0x100000:2] = out_program[0x80001:0x100000:2].translate(bytes(table))
    return bytes(out_program)


def descriptor(game: dict) -> str:
    """Plain key/value text read by the C runtime (no JSON parser there)."""
    data = cps1_catalogue.catalogue()
    board, mapper = data['boards'][game['board']], data['mappers'][game['mapper']]
    qsound = game['machine'] == 'qsound'      # the CPS-1.5 board: a 12 MHz CPS-1 with a Kabuki Z80 and a QSound chip
    cps2 = game['machine'] == 'cps2'          # the CPS-2 board: a 16 MHz 68000 with encrypted opcodes, the object chip and a QSound chip
    # The CPS-2's 68000 is a 16 MHz part; MAME runs it at 16 MHz x 0.7375 = 11.8 MHz for the waitstates it does not emulate, and so does
    # this board (the working model of docs/CPS2.md: hardware fidelity of the speed is not validated).
    clock = 11800000 if cps2 else 12000000 if game['machine'] in ('cps1_12MHz', 'pang3') or qsound else 10000000
    lines = ['cps1-board 1', 'set ' + game['set'], f'cpu_clock {clock}',
             f'id {board["id_address"]} {board["id_value"]}',
             'mult {} {} {} {}'.format(board['mult_factor1'], board['mult_factor2'],
                                        board['mult_result_lo'], board['mult_result_hi']),
             f'layer_control {board["layer_control"]}',
             'priority ' + ' '.join(map(str, board['priority'])),
             f'palette_control {board["palette_control"]}',
             'layer_enable ' + ' '.join(map(str, board['layer_enable'])),
             'bank_sizes ' + ' '.join(map(str, mapper['bank_sizes'])),
             'ports ' + ' '.join(map(str, game.get('ports', (0, 0, 0)))), f'kludge {game.get("kludge", 0)}',
             f'rotation {game["rotation"]}']
    if game['machine'] == 'forgottn':
        lines.append('dial upd4701')            # Forgotten Worlds' two rotary dials (MAME's forgottn)
    if game['machine'] == 'pang3':
        lines.append('eeprom 93c46')            # the one CPS-1 board with a serial EEPROM, at 0x80017a (MAME's pang3)
    if game['init'] == 'init_sf2ee':
        lines.append(f'cps_b_base {0x8001c0}')  # SF2 World/USA 910228: the B-board PAL (IOB2) maps the CPS-B at 0x8001c0, not 0x800140
    if qsound:
        lines += ['machine qsound', 'z80_clock 8000000']
    elif cps2:
        lines += ['machine cps2', 'z80_clock 8000000']
        # the sets MAME starts with its own handlers: the spinner and paddle controls, and the single board without a volume slider
        extra = {'init_ecofghtr': 'dial spinner', 'init_pzloop2': 'dial paddle', 'init_singbrd': 'digital_volume 0'}.get(game['init'])
        if extra:
            lines.append(extra)
    lines += ['range ' + ' '.join(map(str, row)) for row in mapper['ranges']]
    for port in PORTS:
        if port in game['inputs'] and not (cps2 and port.startswith('DSW')):      # the CPS-2's switches exist on development boards only
            lines.append(f'input {port} {game["inputs"][port]["default"]}')
    return '\n'.join(lines) + '\n'


def write_board(directory: Path, game_set, game: dict | None = None, dsp_rom: bytes | None = None) -> dict:
    """The board folder of a set. A QSound board also gets `dsp_rom`, the player's own dump of the chip's internal ROM."""
    game = game or (cps2_catalogue.by_set() if getattr(game_set, 'system_id', 'cps1') == 'cps2' else cps1_catalogue.by_set())[game_set.set_name]
    files = member_bytes(game_set)
    regions = assemble(game, files)
    if dsp_rom is not None:
        regions['qsound_dsp'] = dsp_rom
    if game['machine'] == 'cps2':
        # The 68000 sees its program twice: instruction fetches (opcodes, extension words, PC-relative operands) through the
        # decrypted image, everything else through the stored one (retrorecomp/cps2_crypt.py). The key is the player's own file.
        from . import cps2_catalogue, cps2_crypt
        regions['maincpu-op'] = cps2_crypt.decrypt(bytes(regions['maincpu']), files[cps2_catalogue.key_file(game)['name']])
    if game['init'] == 'init_pang3':
        regions['maincpu'] = pang3_decrypt(bytes(regions['maincpu']))
    keys = cps1_kabuki.keys_for(game)
    if keys:
        # A Kabuki sound CPU sees its ROM twice: instruction fetches through the opcode image, everything else through
        # the data image, which is the one the board's sound ROM holds (retrorecomp/cps1_kabuki.py).
        opcodes, regions['audiocpu'] = cps1_kabuki.decode(bytes(regions['audiocpu']), keys)
        regions['audiocpu-op'] = opcodes
    directory.mkdir(parents=True, exist_ok=True)
    written = {}
    for tag in RUNTIME_REGIONS:
        path = directory / (tag + '.bin')
        if tag in regions:
            path.write_bytes(bytes(regions[tag]))
            written[tag] = path
        elif path.is_file():
            path.unlink()               # a region of an earlier board in a reused folder (the decrypted program of a CPS-2) is not this board's
    (directory / 'board.txt').write_text(descriptor(game), encoding='ascii', newline='\n')
    written['board'] = directory / 'board.txt'
    return written
