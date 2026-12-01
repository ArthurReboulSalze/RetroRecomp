"""The behaviour every machine profile inherits: the hooks the pipeline calls and the properties read from a profile's data.

`systems/__init__.py` declares the data of a profile (the fields of `SystemProfile` and of its value types, each with its
default) and no behaviour; a stamp hashes that module by the values each machine resolves (`compilation_inputs`,
`stamp_inputs.VALUE_MODULES`), so adding a field with an empty default moves no machine's stamp. What a profile does is
here, and this module is hashed as code, as a game input of every machine: a change to a hook moves every stamp.
"""
from __future__ import annotations

import importlib
import re
from abc import ABC, abstractmethod
from pathlib import Path

STATUSES = ('experimental', 'supported')

# The notices of the player shell every game on the common host is built with (retrorecomp/notices.py): SDL2, the xBR filter,
# the menu fonts, the portable compiler's runtime and the packer. A machine adds its own components on its profile
# (`notice_files`); a program that is not built on the shell (Adventure) sets `shell_notices` to False and lists everything.
SHELL_NOTICE_FILES = ('licenses/SDL2.md', 'licenses/xbr.md', 'licenses/misc-fixed.md', 'licenses/llvm-mingw.md', 'licenses/UPX.md',
                      'licenses/crt-lottes.md')


class ProfileHooks(ABC):
    """The hooks and derived properties of `SystemProfile` (its base class). The data they read are the profile's fields."""

    @property
    def declared_notice_files(self) -> tuple[str, ...]:
        """Every notice file a game of this machine may embed: its own, the optional ones, then the shell's."""
        names = (*self.notice_files, *self.optional_notice_files, *(SHELL_NOTICE_FILES if self.shell_notices else ()))
        return tuple(dict.fromkeys(names))

    @property
    def options_tab(self) -> str:
        """The interface string key of the machine's options tab."""
        return 'options_' + self.id

    @property
    def experimental(self) -> bool:
        """Read-only compatibility with the former ad-hoc attribute."""
        return self.status != 'supported'

    @property
    def option_key_names(self) -> frozenset:
        return frozenset(key.name for key in self.option_keys)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """Add the console's own identity (firmware, machine) to the request
        settings that are about to be hashed. Most consoles have none."""

    def simulation_files(self, project: Path) -> tuple[SimulationSource, ...]:
        """The simulation sources of one finished conversion, given its build project: ``simulation_sources``, unless
        the machine must read the project to know which generated folder was compiled (PC Engine)."""
        return self.simulation_sources

    def available(self) -> bool:
        """True when this installation can convert the machine (True unless ``developer_only``)."""
        return True

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        """Claim a file from its path before a ZIP is opened: return this profile, or None when the file is not
        this machine's. May raise ``UnsupportedConsoleError`` or ``ConsoleMismatchError``."""
        return None

    def refine_match(self, path: Path, data: bytes | None):
        """The profile that finally owns a file whose extension named this one (two machines may share a
        cartridge format and tell each other apart by header). ``data`` is the bytes of a ZIP member, else None."""
        return self

    def identify_content(self, data: bytes):
        """Sniff the bytes of a ``.bin`` or ``.rom``: return the profile that owns them, or None."""
        return None

    def knowledge_identity(self, item, settings: dict) -> str:
        """The key of this game in the paths banks: the ROM's hash, unless the console names its
        games otherwise (Neo Geo: its prepared cartridge and BIOS). `settings` is what
        `request_identity` filled in."""
        return item.sha256

    @abstractmethod
    def read_rom(self, path: Path):
        """Validate and identify one cartridge without changing it."""

    @abstractmethod
    def default_video_mode(self, path: Path) -> str:
        """Return this console's default timing, with no fidelity claim."""

    @abstractmethod
    def convert(self, path: Path, **options) -> Path:
        """Build the console-specific runtime and executable."""


class ObservedCodeHooks:
    """What `specs.ObservedCode` does with its data (its base class): load the instruction bodies, check an observed sample."""

    def load_bodies(self, engine):
        module, _, function = self.bodies.partition(':')
        return getattr(importlib.import_module('retrorecomp.' + module), function)(engine, self.prefix)

    def check_sample(self, pc, words) -> None:
        """ValueError for an observed instruction that no aperture of the machine can hold."""
        if type(pc) is not int or pc & 1 or not any(low <= pc < last for low, last, _ in self.apertures):
            raise ValueError('Unsupported observed code aperture.')
        if not isinstance(words, str) or not re.fullmatch('[0-9a-f]{4,32}', words) or len(words) % 4:
            raise ValueError('Invalid bounded CPU words.')
        end = next(end for low, last, end in self.apertures if low <= pc < last)
        if pc + len(words) // 2 > end:
            raise ValueError('CPU sample crosses a mapping boundary.')
