"""The Mega-CD's engine: mstan's segacdrecomp at a fixed revision (docs/MEGACD.md, docs/UPSTREAMS.md).

The engine is fetched with its own submodules (the Genesis engine it pins, the 68000 core with contexts, the Z80 core) into a checkout of its own,
`.deps/segacdrecomp`, apart from the Mega Drive's `.deps/segagenesisrecomp`: the two revisions of the Genesis engine live side by side and the Mega Drive's
is never touched. Our changes are anchored edits of a staged copy, never a fork and never an edit of the checkout; each one carries the game that
showed it. The pins are changed only on a review (mstan's engine is being refactored): nothing follows it by itself.

This stage holds the pins and the submodules that a conversion needs; the staging arrives with the machine file.
"""
from __future__ import annotations

SEGACD_REPO = 'mstan/segacdrecomp'
SEGACD_REV = '73c9508cf2fa21a5c7f7c9270bdc65bcb329d7c8'
# The submodules of that commit the machine builds with (read from the checkout at conversion time): the Genesis engine and, below it, the CPU cores.
SUBMODULES = ('external/segagenesisrecomp',)
GENESIS_SUBMODULES = ('external/m68k-recomp-core', 'external/z80-recomp-core', 'external/shared-cores/sega-psg-core')
# The commits those submodules stand at, so that a checkout that differs is refused, whatever a later `git submodule update` does.
GENESIS_REV = '767e17df75a7276c24ccae62229153bfd52c9cca'
M68K_REV = '6326f4f70d9f3b144fa9d39786da61f87c3ed172'
