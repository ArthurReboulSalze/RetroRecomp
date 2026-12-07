"""ROM-free, pinned Sega System 18 board descriptors: the second catalogue of tools/build_sys16_catalogue.py (see `sys16_catalogue`)."""
from functools import lru_cache

from . import sys16_catalogue
from .capcom_catalogue import files as capcom_files, load_catalogue, program_files as capcom_program_files
from . import catalogue_pins

RESOURCE = 'assets/sys18-catalogue.json'
SHA256 = catalogue_pins.SHA256[RESOURCE]        # unhashed: a set added moves no other set's stamp
supported = sys16_catalogue.supported


@lru_cache(maxsize=1)
def catalogue() -> dict:
    return load_catalogue(RESOURCE, SHA256, sys16_catalogue.MAME_REVISION, sys16_catalogue.MAX_BYTES, 'Sega System 18')


def games() -> list[dict]:
    return catalogue()['games']


@lru_cache(maxsize=1)
def by_set() -> dict:
    return {game['set']: game for game in games()}


def files(game: dict) -> list[dict]:
    return capcom_files(game, 'Sega System 18')


def program_files(game: dict) -> list[dict]:
    return capcom_program_files(game, 'Sega System 18')


def key_files(game: dict) -> list[dict]:
    return [item for item in files(game) if item['region'] in sys16_catalogue.KEY_REGIONS]


def dips(game: dict) -> list[dict]:
    """Without MAME's own option for Laser Ghost's guns (its port « FAKE »): the cabinet has no such switch."""
    return [dip for dip in catalogue()['dip_blocks'].get(game['input'], []) if dip['port'] != 'FAKE']


def unsupported_reason(game: dict) -> str:
    return sys16_catalogue.refusal(game, 'Sega System 18')
