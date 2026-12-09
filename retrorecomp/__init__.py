"""Retro-Recomp local cartridge-to-native build tool."""
__version__ = "1.12.1"
# A pre-release label ('beta') shown after the version; empty in a release. For the updater, a labelled build is older than
# the same version without a label, so a 1.15.0 beta is offered the 1.15.0 release.
__label__ = ""


def version_text() -> str:
    """The version as players read it: '1.15.0' or '1.15.0-beta'."""
    return f'{__version__}-{__label__}' if __label__ else __version__
