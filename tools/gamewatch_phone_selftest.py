"""The Game & Watch player as a phone has it (native/gamewatch_player/gw_phone.inc), on this computer: simulated fingers, no window, no player's file.

    python -B tools/gamewatch_phone_selftest.py [work folder]

The authored game of gamewatch_selftest.py is built with GW_PHONE, which gives the program a phone's screen in the place of its window. A second thread plays
the fingers and keeps pictures of that screen: a button under a finger, beside it, under a thumb that slides; two fingers; the menu by its sign and by Back;
then the clear background, where the console is moved, made larger, and its menu opened by a finger that stays. What only a phone can say (its graphics
chip, the home screen behind, a real finger) is not tried here.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamewatch_selftest as authored                                       # noqa: E402

ROOT, build = authored.ROOT, authored.build
SCREEN = (540, 1170)
HANDS = r'''#include <SDL.h>
#include <stdio.h>
#include <string.h>
int game_main(int, char **);
extern const char *volatile gw_phone_shot;
static const char *script;
static int SDLCALL hands(void *nothing) {       /* "down|move|up <finger> <x> <y>", "back", "wait <ms>", "shot <file>", "quit" */
    static char line[300], what[20], rest[260];
    FILE *in = fopen(script, "r");
    (void)nothing;
    while (!SDL_WasInit(SDL_INIT_VIDEO)) SDL_Delay(5);
    SDL_Delay(300);
    while (in && fgets(line, sizeof line, in)) {
        int id = 0;
        float x = 0, y = 0;
        SDL_Event event;
        SDL_zero(event);
        rest[0] = 0;
        if (sscanf(line, "%19s %259[^\r\n]", what, rest) < 1) continue;
        if (!strcmp(what, "wait")) { SDL_Delay((Uint32)SDL_atoi(rest)); continue; }
        if (!strcmp(what, "shot")) {
            gw_phone_shot = rest; event.type = SDL_RENDER_TARGETS_RESET; SDL_PushEvent(&event);
            for (int turn = 0; turn < 600 && gw_phone_shot; ++turn) SDL_Delay(5);
            continue;
        }
        if (!strcmp(what, "back")) { event.key.keysym.scancode = SDL_SCANCODE_ESCAPE; event.type = SDL_KEYDOWN; SDL_PushEvent(&event); event.type = SDL_KEYUP; }
        else if (!strcmp(what, "quit")) event.type = SDL_QUIT;
        else {
            sscanf(rest, "%d %f %f", &id, &x, &y);
            event.type = !strcmp(what, "down") ? SDL_FINGERDOWN : !strcmp(what, "up") ? SDL_FINGERUP : SDL_FINGERMOTION;
            event.tfinger.fingerId = id; event.tfinger.x = x; event.tfinger.y = y;
        }
        SDL_PushEvent(&event);
    }
    return 0;
}
int main(int count, char **words) {
    char *alone[] = {words[0], NULL};
    if (count < 2) return 9;
    script = words[1];
    SDL_SetMainReady();
    SDL_DetachThread(SDL_CreateThread(hands, "hands", NULL));
    return game_main(1, alone);
}
'''


def make(work: Path, emit=print) -> Path:
    plain = build.project_cmake

    def with_hands(version: str) -> str:
        text = plain(version)
        assert text.count('add_executable(game gw_main.c') == 1
        return text.replace('add_executable(game gw_main.c', 'set_source_files_properties(gw_main.c PROPERTIES COMPILE_DEFINITIONS "main=game_main;GW_PHONE=1" '
                            'COMPILE_OPTIONS "-Wall;-Wextra;-Werror")\nadd_executable(game hands.c gw_main.c')
    work.mkdir(parents=True, exist_ok=True)
    (work / 'hands.c').write_text(HANDS, encoding='ascii', newline='\n')
    build.project_cmake = with_hands
    try:
        return authored.make(work, emit)
    finally:
        build.project_cmake = plain


def screen_of(path: Path):
    """A picture of the screen: (r, g, b, a) at a point."""
    data = path.read_bytes()
    start, width, height, bits = struct.unpack_from('<I', data, 10)[0], *struct.unpack_from('<ii', data, 18), struct.unpack_from('<H', data, 28)[0]
    assert bits == 32 and (width, abs(height)) == SCREEN, (bits, width, height)

    def at(x: float, y: float) -> tuple[int, int, int, int]:
        row = int(y) if height < 0 else height - 1 - int(y)
        blue, green, red, alpha = data[start + (row * width + int(x)) * 4:][:4]
        return red, green, blue, alpha
    return at


def play(game: Path, work: Path, name: str, steps: list[tuple], clear: bool) -> tuple[int, dict]:
    folder, lines, shots = work / name, [], {}
    folder.mkdir(parents=True, exist_ok=True)
    for what, *rest in steps:
        if what == 'shot':
            shots[rest[0]] = folder / f'{rest[0]}.bmp'
            shots[rest[0]].unlink(missing_ok=True)
            lines.append(f'shot {rest[0]}.bmp')
        elif what in ('down', 'move'):
            lines.append(f'{what} {rest[0]} {rest[1] / SCREEN[0]:.6f} {rest[2] / SCREEN[1]:.6f}')
        else:
            lines.append(' '.join(map(str, (what, *rest))))
    (folder / 'hands.txt').write_text('\n'.join((*lines, 'quit')) + '\n', encoding='ascii', newline='\n')
    environment = {**os.environ, **authored.REAL_PADS_OFF, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', 'RETRORECOMP_HOST_TEST_FRAMES': '3600',
                   'GW_PHONE_SCREEN': '{}x{}'.format(*SCREEN)}
    for variable in ('RR_ANDROID_CLEAR', 'RR_ANDROID_AT'):
        environment.pop(variable, None)
    if clear:
        environment.update(RR_ANDROID_CLEAR='1', RR_ANDROID_AT='170,485,370,685')           # a widget in the middle
    done = subprocess.run([str(game), 'hands.txt'], cwd=folder, timeout=90, env=environment, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return done.returncode, {name: screen_of(path) if path.is_file() else None for name, path in shots.items()}


def problems(work: Path, emit=print) -> list[str]:
    game, found = make(work, emit), []
    (w, h), (bw, bh) = SCREEN, (authored.WIDTH, authored.HEIGHT)

    def places(scale: float, middle=(w / 2, h / 2)):
        return lambda x, y: (middle[0] + (x - bw / 2) * scale, middle[1] + (y - bh / 2) * scale)

    def expect(what: str, got, wanted) -> None:
        if got != wanted:
            found.append(f'{what}: {got!r}, expected {wanted!r}')
    lit = lambda shot, place: shot(*place(32, 12))[1] > 200                 # the lamp, green over the red body
    drawn = lambda shot, x, y: shot(x, y)[:3] != (0, 0, 0)                   # this driver keeps no transparency: what is clear on a phone is black here
    menu = lambda shot: shot(w / 2, h / 2 + 100)[0] < 60                    # the panel, dark over the red body

    # In the app: the whole screen, the console in the middle of it.
    at = places((w - 12) / bw)
    button, body = at(4, 12), at(20, 22)
    sign = (w - 39, 43)
    code, shot = play(game, work, 'screen', [
        ('shot', 'start'), ('down', 1, *button), ('wait', 150), ('shot', 'pressed'), ('up', 1), ('wait', 150), ('shot', 'lifted'),
        ('down', 1, *at(7.5, 12)), ('wait', 150), ('shot', 'beside'), ('move', 1, *body), ('wait', 150), ('shot', 'slid off'), ('move', 1, *button), ('wait', 150), ('shot', 'slid on'),
        ('down', 2, *button), ('up', 1), ('wait', 150), ('shot', 'second finger'), ('up', 2),
        ('down', 1, *body), ('wait', 900), ('shot', 'body held'), ('up', 1),
        ('down', 1, *sign), ('up', 1), ('wait', 150), ('shot', 'sign'), ('back',), ('wait', 150), ('shot', 'back closes'), ('back',), ('wait', 150), ('shot', 'back opens')], False)
    expect('the screen: exit', code, 0)
    for name, wanted in (('start', (False, False)), ('pressed', (True, False)), ('lifted', (False, False)), ('beside', (True, False)), ('slid off', (False, False)), ('slid on', (True, False)),
                         ('second finger', (True, False)), ('body held', (False, False)), ('sign', (False, True)), ('back closes', (False, False)), ('back opens', (False, True))):
        expect(f'the screen, {name}: the lamp and the menu', shot[name] and (lit(shot[name], at), menu(shot[name])), wanted)
    if shot['start']:
        expect('the screen: a ground all around', {drawn(shot['start'], *place) for place in ((5, 5), (w - 5, h - 5), at(20, 15))}, {True})

    # Above the home screen: clear around the console, which goes where its player wants it.
    whole = w / bw
    drawn_line = lambda shot: any(drawn(shot, x, h / 2 - 200 - bh / 2 * whole - 25) for x in range(w - 60, w, 3))      # where the sign stands then
    at, moved = places(whole * .6), places(whole * .6, (w / 2 + 60, h / 2 - 200))
    fifth = places(whole, (w / 2, h / 2 - 200))
    hold = at(20, 24)
    code, shot = play(game, work, 'clear', [
        ('shot', 'start'), ('down', 1, *at(4, 12)), ('wait', 150), ('shot', 'pressed'), ('up', 1),
        ('down', 1, *hold), ('move', 1, hold[0] + 12, hold[1]), *(('move', 1, hold[0] + 12 + 6 * n, hold[1] - 20 * n) for n in range(1, 11)), ('up', 1), ('wait', 100), ('shot', 'moved'),
        ('down', 1, *moved(14, 24)), ('down', 2, *moved(26, 24)), ('move', 2, *moved(26.5, 24)), ('move', 2, *moved(38, 24)), ('up', 1), ('up', 2), ('wait', 100), ('shot', 'larger'),
        ('wait', 3200), ('shot', 'quiet'), ('down', 1, *fifth(20, 24)), ('wait', 900), ('up', 1), ('wait', 50), ('shot', 'held')], True)
    expect('the clear screen: exit', code, 0)
    if all(shot.values()):
        start, far_corner = shot['start'], ((3, 3), (w - 3, h - 3), at(0, 0), at(bw - .5, bh - .5))
        expect('the clear screen: around the console, and its own corners', {drawn(start, *place) for place in far_corner}, {False})
        expect('the clear screen: the console', drawn(start, *at(20, 15)), True)
        expect('the clear screen: a button pressed', lit(shot['pressed'], at), True)
        expect('moved: where it was, where it is', (drawn(shot['moved'], *at(20, 27)), drawn(shot['moved'], *moved(20, 15))), (False, True))
        expect('larger', (drawn(shot['moved'], *moved(-2, 15)), drawn(shot['larger'], *moved(-2, 15)), drawn(shot['larger'], 6, h / 2 - 200)), (False, True, True))
        expect('quiet: no sign any more', (drawn_line(shot['larger']), drawn_line(shot['quiet'])), (True, False))
        expect('held: the menu', (drawn(shot['quiet'], w / 2, h / 2 + 150), drawn(shot['held'], w / 2, h / 2 + 150)), (False, True))
    else:
        found.append(f'the clear screen: no picture of {[name for name, at_ in shot.items() if not at_]}')
    return found


def main() -> int:
    found = problems(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / '.build' / 'gamewatch-phone-selftest')
    for line in found:
        print('FAIL', line)
    print('Game & Watch player on a phone\'s screen: ' + ('FAIL' if found else 'PASS'))
    return 1 if found else 0


if __name__ == '__main__':
    raise SystemExit(main())
