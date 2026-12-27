"""The engine's own build script, run by the converter.

The Saturn engine builds a title with Python scripts of its own (`tools/build_title.py` and the two it uses). A player has no Python, and a
packaged converter is not a Python command line: the converter starts itself again with `_saturn-build`, and that process, which belongs to
one game, runs the staged script (as the Super Nintendo's and the NES's generators). Nothing here is used by a conversion's own process but
`command`.
"""
from __future__ import annotations

import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path

COMMAND = '_saturn-build'
SCRIPT = Path('tools') / 'build_title.py'


def command(engine: Path) -> list:
    """The start of the command line: the converter itself, then the staged engine whose script runs; the script's own options follow."""
    if getattr(sys, 'frozen', False):
        return [sys.executable, COMMAND, engine]
    from .paths import ROOT
    return [sys.executable, '-B', ROOT / 'RetroRecomp.py', COMMAND, engine]


def _console() -> None:
    """A packaged converter has no console, so its `print` may have nowhere to go: the pipe or file it was started with is used."""
    for name, number in (('stdout', 1), ('stderr', 2)):
        if getattr(sys, name) is None:
            try:
                stream = os.fdopen(os.dup(number), 'w', encoding='utf-8', errors='replace', buffering=1)
            except OSError:
                stream = open(os.devnull, 'w', encoding='utf-8')
            setattr(sys, name, stream)


def _quiet_children() -> None:
    """CMake, the compiler and the game's preparation run are console programs: started by a packaged converter, each would open a window.
    They get none, and write where this process writes."""
    if os.name != 'nt':
        return
    start = subprocess.Popen.__init__

    def quiet(self, *arguments, **options):
        options['creationflags'] = options.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
        for name in ('stdout', 'stderr'):
            if options.get(name) is None:
                options[name] = getattr(sys, name)
        start(self, *arguments, **options)

    subprocess.Popen.__init__ = quiet


def _run(script: Path, arguments) -> int:
    """`script` with its options, here; its exit code (a message or an error it did not expect is 1, and is printed)."""
    before = sys.argv, list(sys.path)
    sys.argv = [str(script), *map(str, arguments)]
    try:
        runpy.run_path(str(script), run_name='__main__')
    except SystemExit as stop:
        if stop.code is None or isinstance(stop.code, int):
            return stop.code or 0
        print(stop.code, file=sys.stderr)
        return 1
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    finally:
        sys.argv, sys.path[:] = before
        sys.stdout.flush()
        sys.stderr.flush()
    return 0


def run_tool(arguments) -> None:
    """What the staged script calls in place of `python <script> ...` (saturn_engine.ADAPTATIONS): the same script in this process, and the
    same CalledProcessError when it fails."""
    arguments = [str(argument) for argument in arguments]
    print('+', subprocess.list2cmdline(arguments), flush=True)
    code = _run(Path(arguments[0]), arguments[1:])
    if code:
        raise subprocess.CalledProcessError(code, arguments)


def main(arguments: list[str]) -> int:
    _console()
    _quiet_children()
    sys.dont_write_bytecode = True      # no byte-code cache in the staged engine
    return _run(Path(arguments[0]) / SCRIPT, arguments[1:])
