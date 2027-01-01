"""The number a disk's or a CD's file name gives it in its set: « (Disk 1 of 2) », « (Disque 2) », « Game CD2 ».

Names alone, no file opened: rom_sources groups the player's files with it, and the lobby's game check (netplay/lobby_check) reads one
name with it. It imports nothing of the converter, so the check runs where the game list and its pictures do not (the Android app).
"""
from __future__ import annotations

from pathlib import Path
import re

# Multi-disk games named "(Disk 1 of 2)", "(Disk 2)" or "(Disk B)", of every machine that reads disks (the X68000's since 1.1.9,
# the MSX2+'s since 1.7.4). Grouping only arranges the player's own files: the console reader still hashes every disk, and a
# set keeps the identity of the equivalent M3U. This module is outside the fingerprinted compiler modules, so it never
# changes an exported game's stamp.
DISK_TAG = re.compile(r'\(\s*dis[kc]\s+(\d{1,2}|[a-z])(?:\s+of\s+(\d{1,2}))?\s*\)', re.I)
# A file named by its number alone (« Maniac Mansion/Disk 1.d64 »), read as a set member only for a machine whose profile says so
# (`disk_set_by_folder`): its folder then names the game.
BARE_DISK = re.compile(r'(?:dis[kc]|side)[\s_-]*(\d{1,2}|[a-z])(?:\s+of\s+(\d{1,2}))?', re.I)
MAX_SET_DISKS = 10
# A floppy numbered at the end of its name without brackets (« Game Disk 1 », « Game_Disk2 of 3 »), read only for a machine that can tell whether
# such files are one game (`disk_set_unbracketed`): a series of disks that each hold their own programs is named the same way.
UNBRACKETED_DISK = re.compile(r'(?<=[\s_.-])dis[kc][\s_.-]*(\d{1,2}|[a-h])(?:[\s_]*of[\s_]*(\d{1,2}))?$', re.I)
UNBRACKETED = '\0'          # their dump flags: never mixed with bracketed ones
# A CD's number as players and other dumpers also write it, for the kinds of CD only (a kind with `claims`: what the discs hold decides,
# never the name alone): « (CD 2) », « (Disque 2) », « (Disco 2) », « (CD 2 of 3) », « (2 of 3) », or at the end of the name without
# brackets (« Game - Disc 2 », « Game CD2 »).
DISC_TAG = re.compile(r'\(\s*(?:dis[kc]|disque|disco|cd)\s*(\d{1,2})(?:\s*(?:of|sur|de|di|von|/)\s*(\d{1,2}))?\s*\)'
                      r'|\(\s*(\d{1,2})\s*(?:of|sur|/)\s*(\d{1,2})\s*\)', re.I)
TRAILING_DISC = re.compile(r'(?:^|[\s_.-])(?:dis[kc]|disque|disco|cd)[\s_-]*(\d{1,2})(?:\s*(?:of|sur|/)\s*(\d{1,2}))?$', re.I)

# A group naming the disc itself (« (Game Disc) », « (Music Disc) », TOSEC's media label): it tells the discs of one edition apart.
DISC_LABEL = re.compile(r'\([^)]*\b(?:Disc|Disk)\)', re.IGNORECASE)
# The dump codes of a name in square brackets ([a], [a2], [b], [h Group], [T+Fre]): the only groups after a CD's number that make
# another copy of it. TOSEC also describes each disc there ([The Game], [CD-Audio], [DVC], a serial), and marks a verified one [!].
DUMP_CODE = re.compile(r'\[(?:(?:a|b|c|cr|f|h|m|o|p|t|tr|u|v)\d*(?:[ +-][^\]]*)?|T[+-][^\]]*)\]')


def disk_tag(name, by_folder=False, disc=False, described=False, most=MAX_SET_DISKS, unbracketed=False):
    """(prefix, dump flags, number, total) of a disk named as part of a set; `by_folder`: of one named by its number alone too.
    `disc`: of a CD (a kind with `claims`), named as Redump or TOSEC do: every group in parentheses after the number tells an edition
    apart (a region, a revision), so two editions are never one set; in square brackets only a dump code does; and « I » is a Roman
    numeral, not a ninth disc. `described`: the brackets of such a floppy count the same way. `unbracketed`: a number at
    the end of the name without brackets is one too, its flags being UNBRACKETED."""
    stem = Path(name).stem
    match = DISK_TAG.search(stem) or (BARE_DISK.fullmatch(stem) if by_folder else None)
    trailing = False
    if match:
        value, of = match.group(1), match.group(2)
    elif disc and (match := DISC_TAG.search(stem) or TRAILING_DISC.search(stem)):
        value, of = next((match.group(i), match.group(i + 1)) for i in range(1, match.re.groups, 2) if match.group(i))
        trailing = match.re is TRAILING_DISC
    elif unbracketed and (match := UNBRACKETED_DISK.search(stem)):
        value, of = match.groups()
        trailing = True
    else:
        return None
    if disc and value.casefold() == 'i':
        return None
    number = int(value) if value.isdigit() else ord(value.casefold()) - ord('a') + 1
    total = int(of) if of else None
    if number < 1 or (total is not None and not number <= total <= most):
        return None
    # "[a]" alternate dumps form their own set, never mixed with the originals.
    rest = stem[match.end():]
    if disc:
        flags = ''.join(' ' + group for group in re.findall(r'\[[^\]]*\]|\([^)]*\)', rest)
                        if group.startswith('(') and not DISC_LABEL.fullmatch(group) or DUMP_CODE.fullmatch(group))
    else:
        flags = ''.join(group for group in re.findall(r'\[[^\]]*\]', rest) if not described or DUMP_CODE.fullmatch(group))
    if match.re is UNBRACKETED_DISK:
        flags = UNBRACKETED
    prefix = stem[:match.start()]
    return (prefix.rstrip(' -_.') if trailing else prefix.rstrip()), flags, number, total
