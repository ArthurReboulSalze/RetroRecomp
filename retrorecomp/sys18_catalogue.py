"""ROM-free, pinned Sega System 18 board descriptors: the second catalogue of tools/build_sys16_catalogue.py (see `sys16_catalogue`)."""
from functools import lru_cache

from . import sys16_catalogue
from .capcom_catalogue import files as capcom_files, load_catalogue, program_files as capcom_program_files

RESOURCE = 'assets/sys18-catalogue.json'
SHA256 = '3edbee19bab6eb58038b319eac75345c9180e00bd78264e360026ab7db03aeba'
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
    return catalogue()['dip_blocks'].get(game['input'], [])


def unsupported_reason(game: dict) -> str:
    return sys16_catalogue.refusal(game, 'Sega System 18')
