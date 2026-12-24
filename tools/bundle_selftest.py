"""ROM-free check of the bundle's launcher (native/bundle/bundle_launcher.c) with three small authored programs as its games.

The launcher is built with the project's toolchain (retrorecomp/bundle.build_launcher), and three « games » that only record how
they were started: their arguments, the variables the launcher gives (RETRO_RECOMP_HOME, RETRO_RECOMP_BUNDLE,
RETRO_RECOMP_BUNDLE_GAME, RETRO_RECOMP_BUNDLE_START, RETRO_RECOMP_BUNDLE_RAISE, RETRO_RECOMP_BUNDLE_LAUNCHER) and
RETRO_RECOMP_SETTINGS, in datas/games/<name>/runs.txt below the home they were given. A game asks for another one the way the
host kit's screen of covers does (the chosen id in "<menu file>.choice", then a normal exit). The bundle is written by
retrorecomp/bundle_format.py in a folder whose name has a space and an accent; two of its three games have a cover. Checked: the
first game by default, --bundle-game, the last game played, a switch and the exit code, the menu file (the same text as
bundle_format.menu_text), the covers written beside it (and written again when changed), the screen of covers asked for a start
the player made only, the window raised after a switch only, the saves' home, the arguments passed on unchanged, a copy changed on
disk written again, a damaged bundle refused (--bundle-check and a start; a damaged cover is only left out at a start), a damaged
footer, and the custom settings kept for the first game only.

    python tools/bundle_selftest.py

Nothing is written outside a temporary folder. No window: the launcher and the games are Windows programs without a console,
and every start passes --headless, so a refusal is never a message box."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GAMES = ('Alpha', 'Beta', 'Gamma')
# The stored games' file names; one beyond ASCII, as a player's may be (the launcher writes it as its own file name).
FILES = {'Alpha': 'Alpha.exe', 'Beta': 'Bêta 游戏.exe', 'Gamma': 'Gamma.exe'}
FAKE = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <shellapi.h>
#define CH wchar_t
#define T_(x) L##x
#define T(x) T_(x)
#define GETENV _wgetenv
#define FOPEN _wfopen
#define FPRINT fwprintf
#define FMT T("%ls")
#define REMOVE _wremove
#define MKDIR(p) CreateDirectoryW(p, NULL)
#define SNPRINT(b, n, ...) _snwprintf(b, n, __VA_ARGS__)
#else
#include <sys/stat.h>
#include <unistd.h>
#define CH char
#define T(x) x
#define GETENV getenv
#define FOPEN fopen
#define FPRINT fprintf
#define FMT "%s"
#define REMOVE remove
#define MKDIR(p) mkdir(p, 0755)
#define SNPRINT snprintf
#endif
static const CH *value(const CH *name) { const CH *v = GETENV(name); return v && v[0] ? v : T("-"); }
static int body(int argc, CH **argv) {
    const CH *home = GETENV(T("RETRO_RECOMP_HOME")), *menu = GETENV(T("RETRO_RECOMP_BUNDLE"));
    CH path[4096], other[4096], id[128];
    if (!home || !menu) return 50;
    SNPRINT(path, 4096, FMT T("/datas/games"), home); MKDIR(path);
    SNPRINT(path, 4096, FMT T("/datas/games/") T(GAME), home); MKDIR(path);
    SNPRINT(path, 4096, FMT T("/datas/games/") T(GAME) T("/runs.txt"), home);
    FILE *log = FOPEN(path, T("a"));
    if (!log) return 51;
    FPRINT(log, T(GAME) T(" id=") FMT T(" settings=") FMT T(" start=") FMT T(" raise=") FMT T(" launcher=") FMT T(" args="),
           value(T("RETRO_RECOMP_BUNDLE_GAME")), value(T("RETRO_RECOMP_SETTINGS")), value(T("RETRO_RECOMP_BUNDLE_START")),
           value(T("RETRO_RECOMP_BUNDLE_RAISE")), value(T("RETRO_RECOMP_BUNDLE_LAUNCHER")));
    for (int i = 1; i < argc; ++i) FPRINT(log, FMT T("|"), argv[i]);
    FPRINT(log, T("\n"));
    fclose(log);
#ifdef _WIN32
    /* A machine that starts itself again (the Amiga, the Atari ST): a new process with the same command line, the first ends. */
    SNPRINT(path, 4096, FMT T("/respawn-") T(GAME) T(".child"), home);
    FILE *again = FOPEN(path, T("r"));
    if (again) {
        fclose(again); REMOVE(path); Sleep(1500);
        SNPRINT(other, 4096, FMT T("/datas/games/") T(GAME) T("/child.txt"), home);
        FILE *mark = FOPEN(other, T("w"));
        if (mark) { fputs("child\n", mark); fclose(mark); }
        return 0;
    }
    SNPRINT(path, 4096, FMT T("/respawn-") T(GAME) T(".txt"), home);
    FILE *respawn = FOPEN(path, T("r"));
    if (respawn) {
        fclose(respawn); REMOVE(path);
        SNPRINT(other, 4096, FMT T("/respawn-") T(GAME) T(".child"), home);
        FILE *mark = FOPEN(other, T("w"));
        if (mark) fclose(mark);
        STARTUPINFOW si; PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof si); si.cb = sizeof si;
        wchar_t *line = _wcsdup(GetCommandLineW());
        if (line && CreateProcessW(NULL, line, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { CloseHandle(pi.hThread); CloseHandle(pi.hProcess); }
        free(line);
        return 0;
    }
#endif
    SNPRINT(path, 4096, FMT T("/wait-") T(GAME) T(".txt"), home);      /* a long game: a second start comes meanwhile */
    FILE *wait = FOPEN(path, T("r"));
    if (wait) {
        fclose(wait); REMOVE(path);
#ifdef _WIN32
        Sleep(4000);
#else
        sleep(4);
#endif
    }
    SNPRINT(path, 4096, FMT T("/switch-") T(GAME) T(".txt"), home);
    FILE *sw = FOPEN(path, T("r"));
    if (sw) {
        char text[128] = ""; size_t n = fread(text, 1, 127, sw); fclose(sw); text[n] = 0; REMOVE(path);
        SNPRINT(other, 4096, FMT T(".choice"), menu);
        FILE *choice = FOPEN(other, T("w"));
        if (!choice) return 52;
        fputs(text, choice); fclose(choice);
        (void)id;
        return 0;
    }
    SNPRINT(path, 4096, FMT T("/exit-") T(GAME) T(".txt"), home);
    FILE *code = FOPEN(path, T("r"));
    if (code) { int c = 0; if (fscanf(code, "%d", &c) != 1) c = 53; fclose(code); return c; }
    return 0;
}
#ifdef _WIN32
int WINAPI WinMain(HINSTANCE a, HINSTANCE b, LPSTR c, int d) {
    (void)a; (void)b; (void)c; (void)d;
    int argc = 0; wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    return body(argc, argv);
}
#else
int main(int argc, char **argv) { return body(argc, argv); }
#endif
'''


def build_games(folder: Path) -> list[Path]:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'fake.c').write_text(FAKE, encoding='utf-8', newline='\n')
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(bundle_fakes C)', 'set(CMAKE_C_STANDARD 11)']
    for name in GAMES:
        lines += [f'add_executable(fake_{name} WIN32 fake.c)', f'target_compile_definitions(fake_{name} PRIVATE GAME="{name}")']
        lines += [f'if(WIN32)', f'  target_link_libraries(fake_{name} PRIVATE shell32)', 'endif()']
    (folder / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', folder, '-B', folder / 'build', '-G', generator, *cmake_target_args()], log=folder / 'build.log')
    run([cmake, '--build', folder / 'build', '--config', 'Release'], log=folder / 'build.log')
    return [build_executable(folder / 'build', f'fake_{name}') for name in GAMES]


def identity(name: str) -> str:
    import hashlib
    return hashlib.sha256(name.encode()).hexdigest()


def executable(path: Path) -> None:
    """A written bundle runs as a program (bundle.assemble does the same on Linux)."""
    if os.name != 'nt':
        os.chmod(path, 0o755)


# The covers the launcher stores and writes out (it never reads them: plain bytes, a BMP's mark first). Beta has none.
COVERS = {'Alpha': b'BM' + bytes(range(256)) * 4, 'Gamma': b'BM' + bytes(reversed(range(256))) * 3}


def field(line: str, name: str) -> str:
    """One `name=value` of a game's line in runs.txt."""
    for part in line.split(' '):
        if part.startswith(name + '='):
            return part[len(name) + 1:]
    return ''


def make_bundle(launcher: Path, games: list[Path], target: Path, name='Mon coffret é') -> object:
    from retrorecomp import bundle_format
    header = {'name': name, 'folder': 'Mon_coffret-1a2b3c4d', 'system': 'sg1000', 'target': 'windows-x86_64',
              'converter': 'test', 'created_utc': '2026-12-06T00:00:00Z', 'launcher_stamp': 'test'}
    entries = [{'path': path, 'id': identity(title), 'title': f'{title} : le jeu é', 'executable': FILES[title],
                'report': {'system': {'id': 'sg1000'}, 'rom': {'sha256': identity(title)}, 'bundle_home': 1},
                **({'cover': COVERS[title]} if title in COVERS else {})}
               for path, title in zip(games, GAMES)]
    return bundle_format.write(target, launcher, entries, header)


class Checks:
    def __init__(self):
        self.passed, self.failed, self.messages = 0, 0, []

    def check(self, condition, message):
        if condition:
            self.passed += 1
        else:
            self.failed += 1
            self.messages.append(message)
        return condition


def run_checks(work: Path) -> dict:
    from retrorecomp import bundle, bundle_format
    launcher = bundle.build_launcher(work / 'launcher', emit=lambda text: None)
    games = build_games(work / 'games')
    home = work / 'Jeux é 1'
    home.mkdir(parents=True)
    target = home / 'Mon coffret.exe'
    made = make_bundle(launcher, games, target)
    executable(target)
    data = home / 'datas' / 'bundles' / 'Mon_coffret-1a2b3c4d'
    c = Checks()
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    environment = {key: value for key, value in os.environ.items() if not key.startswith('RETRO_RECOMP_')}

    def start(*args, settings=None):
        env = dict(environment)
        if settings:
            env['RETRO_RECOMP_SETTINGS'] = settings
        return subprocess.run([str(target), *args], cwd=work, env=env, capture_output=True, timeout=60, creationflags=flags)

    def runs(name):
        path = home / 'datas' / 'games' / name / 'runs.txt'
        return path.read_text(encoding='utf-8').splitlines() if path.is_file() else []

    def last():
        path = data / 'last.txt'
        return path.read_text(encoding='utf-8').strip() if path.is_file() else ''

    c.check(bundle_format.read(target) is not None, 'the Python reader reads the bundle it wrote')
    c.check(bundle_format.verify(target).folder == 'Mon_coffret-1a2b3c4d', 'verify accepts it')
    check = start('--bundle-check')
    c.check(check.returncode == 0, f'--bundle-check: exit {check.returncode} {check.stderr!r}')
    c.check(check.stdout.decode('utf-8').count('ok\t') == 3, f'--bundle-check lists three games: {check.stdout!r}')
    c.check(not data.exists(), '--bundle-check writes nothing')

    first = start('--headless', 'two words', 'quote"in', 'back\\slash\\')
    c.check(first.returncode == 0, f'first start: exit {first.returncode} {first.stderr!r}')
    alpha = runs('Alpha')
    c.check(len(alpha) == 1 and f'id={identity("Alpha")}' in alpha[0], f'the first game starts by default: {alpha}')
    c.check(bool(alpha) and alpha[0].endswith('args=--headless|two words|quote"in|back\\slash\\|'),
            f'the arguments reach the game unchanged: {alpha}')
    c.check(last() == identity('Alpha'), 'the last game played is recorded')
    menu = (data / 'menu.txt').read_bytes().decode('utf-8') if (data / 'menu.txt').is_file() else ''
    c.check(menu == bundle_format.menu_text(made), f'the menu file is the Python one: {menu!r}')
    stored = data / FILES['Alpha']
    c.check(stored.is_file() and stored.read_bytes() == games[0].read_bytes(), 'the game is written beside, byte for byte')
    covers = data / 'covers'
    c.check(all((covers / f'{identity(t)}.bmp').read_bytes() == COVERS[t] for t in COVERS if (covers / f'{identity(t)}.bmp').is_file())
            and sorted(p.name for p in covers.iterdir()) == sorted(f'{identity(t)}.bmp' for t in COVERS),
            f'the covers are written beside the menu file, byte for byte, none for a game without: {sorted(covers.glob("*"))}')
    c.check(bool(alpha) and field(alpha[0], 'start') == '1' and field(alpha[0], 'raise') == '-',
            f'a start the player made asks for the screen of covers, not for the window raised: {alpha}')
    c.check(bool(alpha) and field(alpha[0], 'launcher').isdigit(), f'the game knows the launcher\'s process: {alpha}')

    second = start('--headless', '--bundle-game', identity('Beta'))
    c.check(second.returncode == 0 and len(runs('Beta')) == 1, f'--bundle-game starts that game: {second.returncode}')
    c.check(bool(runs('Beta')) and field(runs('Beta')[0], 'start') == '-', 'a game asked by name opens without the screen of covers')
    third = start('--headless')
    c.check(third.returncode == 0 and len(runs('Beta')) == 2 and len(runs('Alpha')) == 1, 'the bundle opens on the last game played')
    c.check(len(runs('Beta')) == 2 and field(runs('Beta')[1], 'start') == '1', 'on it, the screen of covers is asked for')

    (home / 'switch-Beta.txt').write_text(identity('Gamma'), encoding='utf-8')
    (home / 'exit-Gamma.txt').write_text('7', encoding='utf-8')
    switched = start('--headless', settings='Beta.ini')
    beta, gamma = runs('Beta'), runs('Gamma')
    c.check(switched.returncode == 7, f'a switch starts the chosen game, whose exit code is the bundle\'s: {switched.returncode}')
    c.check(len(beta) == 3 and len(gamma) == 1, f'the chosen game starts after the first: {beta} {gamma}')
    c.check(bool(beta) and 'settings=Beta.ini' in beta[-1], 'the custom settings reach the game they were asked for')
    c.check(bool(gamma) and 'settings=-' in gamma[-1], 'the next game follows its own switch (no custom settings carried over)')
    c.check(bool(gamma) and field(gamma[-1], 'raise') == '1' and field(gamma[-1], 'start') == '-' and field(beta[-1], 'raise') == '-',
            f'the game switched to is asked to raise its window, without the screen of covers: {beta[-1:]} {gamma}')
    c.check(bool(gamma) and field(gamma[-1], 'launcher') == field(beta[-1], 'launcher'), 'one launcher for both games')
    c.check(last() == identity('Gamma'), 'the last game is the one switched to')
    c.check(not (data / 'menu.txt.choice').exists(), 'the choice is consumed')
    (home / 'exit-Gamma.txt').unlink()

    stored = data / FILES['Gamma']
    stored.write_bytes(stored.read_bytes()[:-1] + b'\x00')
    cover = data / 'covers' / f'{identity("Gamma")}.bmp'
    cover.write_bytes(b'BM changed')
    again = start('--headless')
    c.check(again.returncode == 0 and stored.read_bytes() == games[2].read_bytes(), 'a copy changed on disk is written again')
    c.check(cover.read_bytes() == COVERS['Gamma'], 'a cover changed on disk is written again')

    if os.name == 'nt':       # the machines that start themselves again do it on Windows only
        (home / 'respawn-Alpha.txt').write_text('1', encoding='utf-8')
        child = home / 'datas' / 'games' / 'Alpha' / 'child.txt'
        respawned = start('--headless', '--bundle-game', identity('Alpha'))
        c.check(respawned.returncode == 0 and child.is_file(),
                f'a game that starts itself again is waited for, never killed with the job: {respawned.returncode}')

    beta_copy = data / FILES['Beta']
    c.check(beta_copy.is_file() and beta_copy.read_bytes() == games[1].read_bytes(), 'a file name beyond ASCII is written as it is')

    # One launcher per bundle (review S7): a second start while the first runs goes away quietly (94), the first one goes on.
    (home / 'wait-Alpha.txt').write_text('1', encoding='utf-8')
    env = dict(environment)
    first_run = subprocess.Popen([str(target), '--headless', '--bundle-game', identity('Alpha')], cwd=work, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    import time
    deadline = time.monotonic() + 30
    while (home / 'wait-Alpha.txt').exists() and time.monotonic() < deadline:
        time.sleep(0.1)                                           # the first launcher's game is running now
    beta_before = len(runs('Beta'))
    second_run = start('--headless', '--bundle-game', identity('Beta'))
    c.check(second_run.returncode == 94, f'a second start of an open bundle goes away (94): {second_run.returncode}')
    c.check(first_run.wait(timeout=60) == 0, 'the first start went on to the end')
    c.check(len(runs('Beta')) == beta_before, 'the second start started no game')

    unknown = start('--headless', '--bundle-game', '0' * 64)
    c.check(unknown.returncode == 93, f'an unknown game is refused: {unknown.returncode}')

    damaged = home / 'Abime.exe'
    raw = bytearray(target.read_bytes())
    game = made.game(identity('Beta'))
    raw[game.offset + game.bytes // 2] ^= 0xFF
    damaged.write_bytes(raw)
    executable(damaged)
    check = subprocess.run([str(damaged), '--bundle-check'], cwd=work, env=environment, capture_output=True, timeout=60,
                           creationflags=flags)
    c.check(check.returncode == 91 and 'damaged\t' + identity('Beta') in check.stdout.decode(), f'--bundle-check finds the damage: {check.returncode}')
    c.check(bundle_format.read(damaged) is not None, 'the footer of a bundle with a damaged game still reads')
    try:
        bundle_format.verify(damaged)
        c.check(False, 'verify refuses a damaged game')
    except bundle_format.BundleError:
        c.check(True, '')
    shutil.rmtree(data, ignore_errors=True)
    refused = subprocess.run([str(damaged), '--headless', '--bundle-game', identity('Beta')], cwd=work, env=environment,
                             capture_output=True, timeout=60, creationflags=flags)
    c.check(refused.returncode == 91, f'a damaged stored game is never started: {refused.returncode}')
    c.check(not (home / 'datas' / 'bundles' / 'Mon_coffret-1a2b3c4d' / 'Beta.exe').exists(), 'nor left beside')

    raw = bytearray(target.read_bytes())                          # a damaged cover: the bundle is damaged, as for a game
    picture = made.game(identity('Gamma')).cover
    raw[picture['offset'] + picture['bytes'] // 2] ^= 0xFF
    damaged.write_bytes(raw)
    check = subprocess.run([str(damaged), '--bundle-check'], cwd=work, env=environment, capture_output=True, timeout=60,
                           creationflags=flags)
    c.check(check.returncode == 91 and 'damaged\t' + identity('Gamma') in check.stdout.decode(),
            f'--bundle-check finds a damaged cover: {check.returncode}')
    shutil.rmtree(data, ignore_errors=True)
    alpha_before = len(runs('Alpha'))
    started = subprocess.run([str(damaged), '--headless', '--bundle-game', identity('Alpha')], cwd=work, env=environment,
                             capture_output=True, timeout=60, creationflags=flags)
    c.check(started.returncode == 0 and len(runs('Alpha')) == alpha_before + 1,
            f'a damaged cover does not stop the bundle: its game starts ({started.returncode})')
    c.check(not (data / 'covers' / f'{identity("Gamma")}.bmp').exists(), 'the damaged cover is left out (the kit draws a label)')
    c.check((data / 'covers' / f'{identity("Alpha")}.bmp').read_bytes() == COVERS['Alpha'], 'the other covers are written')

    raw = bytearray(target.read_bytes())
    raw[-64 + 3] ^= 0x01                                          # the manifest's digest
    damaged.write_bytes(raw)
    footer = subprocess.run([str(damaged), '--headless'], cwd=work, env=environment, capture_output=True, timeout=60,
                            creationflags=flags)
    c.check(footer.returncode == 90 and bundle_format.read(damaged) is None, f'a damaged manifest is refused: {footer.returncode}')
    return {'passed': c.passed, 'failed': c.failed, 'messages': c.messages}


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        result = run_checks(Path(name))
    for message in result['messages']:
        print('FAIL', message)
    print(f"bundle launcher: {result['passed']} passed, {result['failed']} failed")
    return 1 if result['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
