"""Retro-Recomp local cartridge-to-native build tool."""
import os as _os

__version__ = "1.15.6"
# A bundle's launcher gives the game it starts where to keep its files and how to switch games (docs/BUNDLES.md). Neither the
# converter nor any program it starts (a conversion's runs, a test, a game it plays) ever carries them on: a conversion's runs
# never read a player's datas, and a game the converter starts keeps its own.
for _name in ('RETRO_RECOMP_HOME', 'RETRO_RECOMP_BUNDLE', 'RETRO_RECOMP_BUNDLE_GAME', 'RETRO_RECOMP_BUNDLE_START',
              'RETRO_RECOMP_BUNDLE_RAISE', 'RETRO_RECOMP_BUNDLE_LAUNCHER'):
    _os.environ.pop(_name, None)
# A pre-release label ('beta') shown after the version; empty in a release. For the updater, a labelled build is older than
# the same version without a label, so a 1.15.0 beta is offered the 1.15.0 release.
__label__ = ""


def version_text() -> str:
    """The version as players read it: '1.15.0' or '1.15.0-beta'."""
    return f'{__version__}-{__label__}' if __label__ else __version__
