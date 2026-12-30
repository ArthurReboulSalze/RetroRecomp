"""The engine's own Python step, run by the converter.

PSXRecomp translates the code that a game loads from its disc with a Python program of its own (`tools/compile_overlays.py`). A player has no
Python, and a packaged converter is not a Python command line: the converter starts itself again with `_psxr-overlays`, and that process, which
belongs to one game, runs the program (as the Saturn engine's build: saturn_script.py). Nothing here is used by a conversion's own process but `command`.

With one job, always: with more, the program shares its work between processes that look for its functions in the file they were started from, which a
packaged converter does not have. Its result is the same whatever their number (Tekken 3: the same C with 1, 3, 6 and 8, and no quicker with 8)."""
from __future__ import annotations

import os
import re
import runpy
import subprocess
import sys
from pathlib import Path

COMMAND = '_psxr-overlays'
ONE_JOB = ('--jobs', '1')
SCRIPT = Path('tools') / 'compile_overlays.py'


def command(engine: Path) -> list:
    """The start of the command line: the converter itself, then our copy of the engine whose program runs; the program's own options follow."""
    from .paths import ROOT
    own = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-B', ROOT / 'RetroRecomp.py']
    return [*own, COMMAND, engine]


def left_out(said: str) -> int:
    """The images the program did not translate, and gave up nothing else for: it ends with an error when one image holds an instruction it does not know (code for a chip the
    console has not, or data taken for code), after it wrote all the others. That code stays interpreted, and counted. 0: another error, or none. Every failure has to say that
    cause and no other: under the same word (« audit ») the program also tells a fault of its translator, a call in its own C to a function that is not there (`unknown_bad`)."""
    result = re.search(r'^PSX_SHARD_RESULT ok=\d+ failed=(\d+) ', said, re.M)
    failures = re.findall(r'^    ! \[(\w+)\] [^\r\n]*: (\d+) unknown_bad, (\d+) unsupported\r?$', said, re.M)
    known = [1 for cause, bad, unsupported in failures if cause == 'audit' and int(bad) == 0 and int(unsupported) > 0]
    return len(known) if result and len(known) == int(result[1]) else 0


def _written_where_asked() -> None:
    """A packaged converter has no console: its `print` may have nowhere to go, and each console program it starts would open a window. The first
    writes to the pipe or file this process was started with, the others open none and write there too."""
    for name, number in (('stdout', 1), ('stderr', 2)):
        if getattr(sys, name) is None:
            try:
                stream = os.fdopen(os.dup(number), 'w', encoding='utf-8', errors='replace', buffering=1)
            except OSError:
                stream = open(os.devnull, 'w', encoding='utf-8')
            setattr(sys, name, stream)
    if os.name == 'nt':
        start = subprocess.Popen.__init__

        def quiet(self, *arguments, **options):
            options['creationflags'] = options.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
            start(self, *arguments, **options)
        subprocess.Popen.__init__ = quiet


def _for_the_packager() -> None:
    """Never called. The program is fetched with the engine, so whoever packages the converter cannot see what it imports: PyInstaller reads it here, and takes it along.
    test_psxr.py compares the list with the program at the pin."""
    import argparse, array, base64, binascii, bisect, collections, concurrent.futures, contextlib, contextvars, ctypes, functools, glob, hashlib, heapq, io, itertools, json  # noqa: E401, F401
    import msvcrt, platform, shutil, struct, sysconfig, tempfile, threading, time, tomllib, uuid        # noqa: E401, F401


def main(arguments: list[str]) -> int:
    """`<engine> <options>`: the program's exit code."""
    _written_where_asked()
    sys.dont_write_bytecode = True      # no byte-code cache in our copy of the engine
    script, options = Path(arguments[0]) / SCRIPT, arguments[1:]
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *options]
    runpy.run_path(str(script), run_name='__main__')
    return 0
