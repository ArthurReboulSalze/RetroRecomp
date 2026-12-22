"""Small helpers every generator of adapted engine text uses: a strict one-time replacement, the C text with its comments and
literals hidden, and a write that leaves an unchanged file alone. They name no machine, so that a machine's own module is an input of
its machines only (docs/UPGRADES.md)."""
from __future__ import annotations
from pathlib import Path
import re

from .conversion_common import replace_counted
from .core import ConversionError


def replace(source: str, old: str, new: str) -> str:
    """`old` must stand exactly once in the pinned text; otherwise the conversion is refused, never patched in part."""
    return replace_counted(source, old, new, error=lambda lost: ConversionError(
        'Pinned engine text changed; refusing an ambiguous patch.'))


def mask_source(source: str) -> str:
    """Preserve offsets while hiding C comments and quoted literals."""
    pattern = r'/\*[\s\S]*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
    return re.sub(pattern, lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), source)


def write_changed(path: Path, source: str) -> None:
    """Write text (the platform's line ends, as `Path.write_text`), unless the file already reads as `source`."""
    if not path.is_file() or path.read_text(encoding='utf-8') != source:
        path.write_text(source, encoding='utf-8')
