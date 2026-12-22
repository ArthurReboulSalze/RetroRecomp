"""Small helpers every generator of adapted engine text uses: a strict one-time replacement, the C text with its comments and
literals hidden, a part of a native text cut between two anchors, and a write that leaves an unchanged file alone. They name no machine, so that a machine's own module is an input of
its machines only (docs/UPGRADES.md)."""
from __future__ import annotations
import hashlib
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


# The clocks of MULU, MULS, DIVU and DIVS from their operands, in native/md_prefetch.inc: the part of that file every 68000 of the project takes.
ARITHMETIC_CLOCKS = ('unsigned rr_md_multiply_clocks(', 'void rr_md_arithmetic_phase(')


def cut(source: str, begin: str, end: str) -> str:
    """The text from `begin` (its first line included; '' is the start) to `end` (left out), each standing exactly once, in that order."""
    if source.count(end) != 1 or begin and source.count(begin) != 1 or source.find(begin) > source.index(end):
        raise ConversionError(f'A native text moved: {(begin or end).strip()[:60]!r} is not where the generator cuts it.')
    return source[source.find(begin):source.index(end)]


def input_digest(path: Path, part: tuple[str, str] | None = None) -> str:
    """SHA-256 of a text file, or of the part of it a generator cuts, with CR LF read as LF (the checkout and the package differ only there):
    what an engine's key hashes for one of its inputs."""
    data = path.read_bytes().replace(b'\r\n', b'\n')
    return hashlib.sha256(cut(data.decode('utf-8'), *part).encode('utf-8') if part else data).hexdigest()


def write_changed(path: Path, source: str) -> None:
    """Write text (the platform's line ends, as `Path.write_text`), unless the file already reads as `source`."""
    if not path.is_file() or path.read_text(encoding='utf-8') != source:
        path.write_text(source, encoding='utf-8')
