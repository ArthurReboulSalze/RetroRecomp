"""Reviewed console data of Master System and Game Gear dumps (MIT): the console of a dump whose 'TMR SEGA' header names the
other one, keyed by the SHA-256 of the cartridge as read (a copier header removed, ZIP member or not: core.Rom.sha256). Numbers
about a dump only, never its bytes.

The two consoles share a cartridge format and the header's region nibble tells them apart (3-4 Master System, 5-7 Game Gear):
systems/master_system.sega_profile and core._read_rom follow it. CONSOLE holds the few dumps where it is wrong; for them the
entry wins over the nibble, and the report still records the nibble as read (rom.region).

Add an entry only after the dump was converted for the console it names and seen in play, with the date and what was seen.
"""
from __future__ import annotations

CONSOLE: dict[str, dict] = {
    # Prince of Persia (Europe).sms, 262,144 bytes, CRC32 BA6344FC (not in MAME 0.289's sms or gamegear lists; MAME's Master
    # System « Prince of Persia (Europe, Brazil) » is CRC32 7704287D), 28 November 2026: the header at $7FF0 has region nibble 7
    # (Game Gear, international), so the file was taken as a Game Gear game. The game writes the Master System's one-byte palette
    # and draws on the Master System's whole 256 x 192 picture: converted for the Master System it plays its title and its first
    # level (docs/MASTER_SYSTEM.md, « Dumps whose header names the Game Gear »).
    '714da6a883216b66edcbb7d15ff3940ff43608daa5765dfb79eb717a1b02b23a': {
        'console': 'sms',
        'why': 'a Master System game whose header carries the Game Gear region nibble 7',
    },
}


def console_of(sha256: str) -> str | None:
    """The console ('sms' or 'gg') of a reviewed dump, None for every other one."""
    entry = CONSOLE.get(sha256)
    return entry['console'] if entry else None
