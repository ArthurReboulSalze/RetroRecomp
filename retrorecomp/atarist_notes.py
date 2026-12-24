"""Atari ST: what the routes of a conversion are known to stop on, for the games where the stop is not the converter's (MIT).

A route that reaches a copy protection, or a game that EmuTOS cannot run, shows a picture that stays still. The conversion reports that
generically (`route_warnings`: the picture stopped changing early); this table says why for the dumps that were looked at, keyed by the
SHA-256 of the dump (the report's `source_identity`), each sentence something the reference run showed on the panel boots of 13 November
2026. It changes nothing a conversion does: no protection is answered, skipped or patched, and no route is chosen from it. Words about a
game, never its bytes.

`BOOT_RESOLUTION` is the other reviewed table, and it does change the machine: the games that ask for a higher resolution than the low one
start their desktop in it. Keyed by the SHA-256 of the first disk's image, so a ZIP and the bare image are the same game.

`PAD_MOUSE` is the third: the games that read the mouse and never the joystick start with player 1's gamepad as the mouse. It only says
where the row « Acts as » of the game's Controls page starts; the player's own choice, kept per game, always wins.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable

ROUTE_STOPS: dict[str, str] = {
    '996d23479230da6190cf749bb2752d0c844965b99deaadf84cd92f7b2bb37694':
        "Another World: the routes end on the game's own code-wheel check, a black screen that says ERROR after the entry the route makes; the answer is on the wheel that came "
        "with the game and no route gives it",
    '54da61f4622b4f5929f3dd6f8d4cff4ef37401bd0c128597bfc77132c2bfbcb5':
        "Carrier Command: the routes end on its manual-word protection, a screen that blanks after three wrong entries; the word is in the game's manual and no route gives it",
    '1b43d862698dc62fde2e2bd118ad860f8285f883c44d90aa47a42ead74685d8c':
        "Elite: the routes stop on its 'Novella Protection', which asks for a word of the Space Trader's Flight Training Manual (page 34, paragraph 4, line 1, word 1 on the "
        "routes of the panel run); the word is in the manual and no route gives it",
    '5cbe66c5d16e57c24b8e9102389605c9db6bbfba353e9c4b34d9869f567c02f1':
        "Operation Stealth: the routes stop on its colour-code check, which asks to refer to the card of colour codes; the answer is on that card and no route gives it",
    'c362193fffbcaf06b5b4c2af77effbfac01740c31ac0911599a4c6538ce507e9':
        "Leader Board: it starts by itself, shows its title and waits on 'INSERT SECURITY KEY', a hardware-key protection (the same with TOS 1.04 and with EmuTOS); "
        "the converter does not answer or skip it",
    '1f204778eb5298535821944c74f2cc2d1f853bdfbfad33de63924ba8abb77805':
        "Metro-Cross: on EmuTOS the screen stays blank; the game starts its own title with the player's own TOS 1.04 (Options > Atari ST)",
    '1d04ed8256e85f30930c20cd9f9c4f07a8bf4aa89339cef334d8f14a22e93219':
        "Pharaoh III: on EmuTOS its program ends in a 'Panic: Bus Error'; it starts its menu with the player's own TOS 1.04 (Options > Atari ST)",
}


BOOT_RESOLUTION: dict[str, str] = {
    # Trinity (Europe) (r11): "Your screen resolution is too low" in low resolution (and in high); its title and play in medium.
    '8409cfc0e9edb51e1f00a998eac394e1e05a5f3e863faa2fafbccb350d15c019': 'med',
}


PAD_MOUSE: dict[str, str] = {
    # The set's disks (`disk_set_sha256`), and what showed that the joystick does nothing there while the mouse plays.
    '162128f610a24e24b6466d1de31e181b6103b788b412e07b8922099510883eb3':
        "Captain Blood (Europe): the pad as the joystick does nothing; as the mouse the stick moves the arm and Button A clicks "
        "(converted game, 22 December 2026)",
}


def disk_set_sha256(images: Iterable[bytes]) -> str:
    """The identity of a set of disks, whatever holds them: the SHA-256 of their images one after the other, in the disks' order. A
    game of one disk has its image's own SHA-256."""
    digest = hashlib.sha256()
    for image in images:
        digest.update(image)
    return digest.hexdigest()


def pad_is_mouse(disk_set: str) -> bool:
    """Whether player 1's gamepad starts as the mouse for a reviewed set of disks; False for any other: the joystick."""
    return disk_set in PAD_MOUSE


def boot_resolution(disk_sha256: str) -> str | None:
    """The desktop resolution a reviewed first disk starts in ("med"), None for any other disk: the TOS's own."""
    return BOOT_RESOLUTION.get(disk_sha256)


def route_stops(source_identity: str) -> list[str]:
    """The known stop of a dump, as the words `route_warnings` carries: [] for a dump that is not in the table."""
    note = ROUTE_STOPS.get(source_identity)
    return [f'known stop (panel of 13 November 2026): {note}'] if note else []
