"""The late-join proof of one machine (session ABI 11): a real converted game, its state handed from one game to another.

    python -B tools/session_late_join_selftest.py GAME.exe [--frames 900] [--join-at 300] [--rollback CAP] [--delay 2]
                                                  [--machine ID] [--output DIR]

Not part of the test suite: it needs a game the player converted with an ABI 11 kit (never in the repository). Every copy of the
game runs hidden (SDL's dummy drivers: no window, no sound device) in its own folder under DIR (default
.build/late-proof/<game>), is driven by this process (`lockstep` drivers, the in-memory link: nothing is opened on the network)
and ends on the session's STOP. Scripted pads (pseudo-random, fixed by the seat) make the games leave their title screen.

1. The host plays alone with its second seat vacant. At --join-at it lets a player in: its game exports its state, a second
   copy of the game loads it, catches up silently and plays live from the frame the host names; a third copy then watches.
   The check: the newcomer's and the spectator's histories are the host's from their image's frame on, and every digest two
   of them hold for the same frame is equal; the match ends for all three.
2. The six damaged images (a wrong token, a changed byte, a truncated image, random bytes, another machine's name, a length
   beyond the bound) are given to fresh copies of the game: each must refuse them at SETUP (REFUSED_SNAPSHOT « late ») and run
   no frame. The kit's envelope stops all six.
3. The hostile bodies (review B3): the envelope valid (this game's name and bound, the token, the FNV-1a recomputed, as a hostile
   host can), the body not the game's: random bytes, every byte 0xff, the real body cut in half, the real first half then 0xff
   (counts and indexes past their range). Each reaches the machine's loader: it must refuse the image at SETUP, or load it and
   run 60 frames without a crash or a hang.
It prints the game's snapshot bound (HELLO) and the image's length (the measured size). Counts only, never a duration.
Exit 0: PASS; 1: FAIL (the reasons are printed); 2: the game could not be run.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import queue
import shutil
import struct
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.hidden_runs import REAL_PADS_OFF   # noqa: E402
from retrorecomp.netplay import (LinkSimulator, Settings, late_join, rollback, scripted_inputs,      # noqa: E402
                                 session_pipe as pipe, seat_map)
from retrorecomp.netplay.session_game import SessionGame                                              # noqa: E402

HIDDEN = {'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', 'SDL_RENDER_VSYNC': '0', **REAL_PADS_OFF}
TOKEN = 0x6c61_7465_6a6f_696e
WAIT = 120.0                       # seconds for any one step: a hang, not a speed


def copy_game(game: Path, folder: Path) -> SessionGame:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copy = folder / game.name
    shutil.copy2(game, copy)
    reports = game.parent / 'datas'
    if reports.is_dir():           # the game's reports beside it, as an export has them (the scan of a game needs them)
        shutil.copytree(reports, folder / 'datas', dirs_exist_ok=True)
    return SessionGame(copy, cwd=folder, env=dict(HIDDEN), stdout=folder / 'stdout.txt', stderr=folder / 'stderr.txt')


def damaged_images(image: bytes) -> dict:
    """The six images the kit must refuse (as tools/hostkit_session_selftest.py late_scenarios builds them): label -> (bytes,
    token given in SETUP, cut the last chunk off)."""
    head = pipe.STATE_HEADER + image[32]
    token = pipe.state_header(image)['token']           # the image's own match token: the others are given it, one is not
    other = bytearray(image)
    other[33] ^= 0x20                                   # the machine's name, one letter changed
    beyond = bytearray(image)
    struct.pack_into('<I', beyond, 16, struct.unpack_from('<I', image, 12)[0] + 1)
    flipped = bytearray(image)
    flipped[head + 3] ^= 0x01
    return {'wrong token': (image, token ^ 1, False), 'a changed byte': (bytes(flipped), token, False),
            'truncated': (image + (bytes(pipe.SAVE_CHUNK) if len(image) <= pipe.SAVE_CHUNK else b''), token, True),
            'random bytes': (bytes((i * 151 + 7) & 0xff for i in range(len(image))), token, False),
            'another machine': (bytes(other), token, False), 'beyond its bound': (bytes(beyond), token, False)}


def fnv1a(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def sealed(image: bytes, body: bytes) -> bytes:
    """`body` behind `image`'s own header, its length and checksum rewritten: an envelope the kit takes (as a hostile host can
    build it: the checksum is no secret)."""
    head = pipe.STATE_HEADER + image[32]
    header = bytearray(image[:head])
    struct.pack_into('<I', header, 16, len(body))
    struct.pack_into('<I', header, 28, fnv1a(body))
    return bytes(header) + body


def hostile_images(image: bytes) -> dict:
    """label -> an image whose envelope is valid and whose body is not the game's (review B3)."""
    head = pipe.STATE_HEADER + image[32]
    body = image[head:]
    half = body[:max(1, len(body) // 2)]
    seed, noise = 0x2545f491, bytearray()
    while len(noise) < len(body):
        seed = (seed * 1103515245 + 12345) & 0x7fffffff
        noise += struct.pack('<I', seed)
    return {'random body': sealed(image, bytes(noise[:len(body)])), 'every byte 0xff': sealed(image, b'\xff' * len(body)),
            'cut in half': sealed(image, half), 'half then 0xff': sealed(image, half + b'\xff' * (len(body) - len(half)))}


def survives(game: SessionGame, image: bytes, token: int, frames: int = 60) -> tuple[str, str]:
    """(outcome, problem): 'refused' at SETUP, or 'ran' `frames` live frames after loading it; problem '' when one of the two."""
    messages: queue.Queue = queue.Queue()
    game.attach(messages.put)
    ran = 0
    try:
        first = messages.get(timeout=WAIT)
        if not first or first[0] != pipe.MSG_HELLO:
            return 'none', f'no HELLO ({first})'
        players = max(1, pipe.parse_hello(first[1]).players)
        ports = min(2, players)
        for part in pipe.state_in(image):
            game.send(part)
        game.send(pipe.setup(ports - 1, ports, 0, guest=True, late_token=token))
        deadline = time.monotonic() + WAIT
        while ran < frames:
            message = messages.get(timeout=max(0.1, deadline - time.monotonic()))
            if message is None:
                return 'crashed', f'the game ended after {ran} frames (exit {game.finish(timeout=10.0)})'
            kind, payload = message
            if kind == pipe.MSG_REFUSED:
                code, text = pipe.parse_refused(payload)
                if ran == 0 and code == pipe.REFUSED_SNAPSHOT:
                    return 'refused', ''
                return ('refused after frames', '') if ran else ('refused', f'refused with code {code} ({text}), not a snapshot refusal')
            if kind == pipe.MSG_LOCAL:
                frame = struct.unpack_from('<I', payload)[0]
                game.send(pipe.run(frame, [0] * ports))
                ran += 1
                deadline = time.monotonic() + WAIT
        game.send(pipe.stop(pipe.STOP_ENDED))
        return 'ran', ''
    except queue.Empty:
        return 'hung', f'no answer after {ran} frames'
    finally:
        game.close_pipe()
        game.finish(timeout=10.0)


def refuses(game: SessionGame, image: bytes, token: int, truncate: bool, seats: int) -> str:
    """'' when the game refuses the image at SETUP (REFUSED_SNAPSHOT) and runs no frame; else what happened."""
    messages: queue.Queue = queue.Queue()
    game.attach(messages.put)
    try:
        first = messages.get(timeout=WAIT)
        if not first or first[0] != pipe.MSG_HELLO:
            return f'no HELLO ({first})'
        parts = pipe.state_in(image)
        for part in parts[:-1] if truncate else parts:
            game.send(part)
        game.send(pipe.setup(1, seats, 0, guest=True, late_token=token))
        deadline = time.monotonic() + WAIT
        while time.monotonic() < deadline:
            message = messages.get(timeout=max(0.1, deadline - time.monotonic()))
            if message is None:
                return 'the game ended without refusing'
            kind, payload = message
            if kind == pipe.MSG_REFUSED:
                code, _text = pipe.parse_refused(payload)
                return '' if code == pipe.REFUSED_SNAPSHOT else f'refused with code {code}, not a snapshot refusal'
            if kind == pipe.MSG_LOCAL:
                continue                # a LOCAL before the refusal would mean SETUP was taken: the REFUSED says it is not
        return 'no answer'
    except queue.Empty:
        return 'no answer'
    finally:
        game.close_pipe()
        game.finish(timeout=10.0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('game', type=Path)
    parser.add_argument('--frames', type=int, default=900)
    parser.add_argument('--join-at', type=int, default=300)
    parser.add_argument('--rollback', type=int, default=0, help='prediction cap of the rollback tier (0: the delay tier)')
    parser.add_argument('--delay', type=int, default=2)
    parser.add_argument('--machine', default=None, help='the profile id (a handheld plays in input sharing)')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--json', type=Path, help='write the result row here')
    parser.add_argument('--restart-at', type=int, default=0,
                        help='the host restarts everyone in its LOCAL of this frame, after the joins: in place on every seat, or a '
                             'relaunch of the match on a machine of late_join.RESTART_FROM_BOOT')
    args = parser.parse_args()
    game = args.game.resolve()
    if not game.is_file():
        print('no such game:', game)
        return 2
    out = (args.output or ROOT / '.build/late-proof' / game.stem).resolve()
    sharing = seat_map.effective(args.machine, seat_map.PER_PLAYER)
    if sharing == seat_map.LINK:        # a handheld's link cable takes nobody while it runs: its input sharing does
        sharing = seat_map.SHARED_ALL
    link = LinkSimulator(3, seed=7)
    events: queue.Queue = queue.Queue()
    common = dict(seats=2, delay=args.delay, digest_every=30, keep_history=True, last_frame=args.frames, rollback=args.rollback,
                  sharing=sharing, drop_after=30.0)
    drivers = {}

    def start(seat, folder, **settings):
        driver = rollback.driver_for(copy_game(game, out / folder), link.endpoint(seat), Settings(seat=seat, **{**common, **settings}))
        drivers[folder] = driver
        driver.start()
        return driver

    problems, row = [], {'game': game.name, 'machine': args.machine, 'tier': 'rollback' if args.rollback else 'delay'}
    relaunches = args.machine in late_join.RESTART_FROM_BOOT
    expected = 'relaunch' if args.restart_at and relaunches else 'ended'
    script = {'kind': 'random', 'seat': 0, 'hold': 12}
    if args.restart_at:
        script['system_at'] = {str(args.restart_at): seat_map.SYS_RESTART}
        row['restart'] = 'relaunch' if relaunches else 'in place'
    try:
        host = start(0, 'host', vacant=(1,), late_join=True, restart_relaunches=relaunches,
                     local_source=scripted_inputs.local_source(script))
        host.on_join = lambda seat, what, info: events.put((seat, what, info))
        if not host.reached(args.join_at, WAIT):
            problems.append(f'the host did not reach frame {args.join_at}: {host.outcome} {host.detail}')
            raise RuntimeError
        row['snap_bound'] = host.hello.snap_bound if host.hello else None
        for seat, folder, watch in ((1, 'newcomer', False), (2, 'spectator', True)):
            (host.let_watch if watch else host.let_in)(seat, TOKEN + seat)
            outcome = {}
            deadline = time.monotonic() + WAIT
            while time.monotonic() < deadline:
                got_seat, what, info = events.get(timeout=max(0.1, deadline - time.monotonic()))
                if got_seat != seat:
                    continue
                outcome[what] = info
                if what == 'exported':
                    row.setdefault('image_bytes', len(info['image']))
                    if seat == 1:
                        row['image'] = info['image']
                    start(seat, folder, delay=info['delay'], start_frame=info['frame'], state=info['image'],
                          late_token=info['token'], start_seat_state=tuple(info['seat_state']), watch=watch,
                          local_source=None if watch else scripted_inputs.local_source({'kind': 'random', 'seat': 1, 'hold': 12}))
                if what in ('joined', 'watching', 'dropped', 'refused'):
                    break
            if not any(what in outcome for what in ('joined', 'watching')):
                problems.append(f'{folder}: not let in ({outcome.get("dropped") or outcome.get("refused") or "no answer"})')
        for name, driver in drivers.items():
            if not driver.join(WAIT + args.frames / 20.0):
                problems.append(f'{name}: did not end')
    except (RuntimeError, queue.Empty):
        pass
    finally:
        for driver in drivers.values():
            if not driver.done:
                driver.stop()
                driver.join(20.0)
        link.close()
    whole = drivers['host'].history if 'host' in drivers else []
    for name, driver in drivers.items():
        print(f'{name}: outcome {driver.outcome} {driver.detail}; {driver.history_frames} frames, {len(driver.digests)} digests; '
              f'catch-up {driver.stats.get("catch_up_frames", 0)}; joins {driver.stats.get("joins", 0)}')
        if driver.outcome != expected:
            problems.append(f'{name}: {driver.outcome} {driver.detail} (expected {expected})')
        start = driver.settings.start_frame or 0      # a member let in after the restart started from a state past it
        host_restarts = [frame for frame in drivers['host'].restarts if frame >= start]
        if args.restart_at and expected == 'ended' and list(driver.restarts) != host_restarts:
            problems.append(f'{name}: restarted before {list(driver.restarts)}, the host before {host_restarts}')
        if name != 'host':
            # the frames both ran, from this member's image on (a match that stops for a relaunch ends before every seat has
            # confirmed the same last frames)
            part, start = driver.history, driver.settings.start_frame or 0
            overlap = min(len(part), len(whole) - start)
            if overlap <= 0 or part[:overlap] != whole[start:start + overlap] or (expected == 'ended' and len(part) != len(whole) - start):
                problems.append(f'{name}: its frames are not the host\'s')
            common_frames = set(driver.digests) & set(drivers['host'].digests)
            if not common_frames:
                problems.append(f'{name}: no digest in common with the host')
            elif any(driver.digests[frame] != drivers['host'].digests[frame] for frame in common_frames):
                problems.append(f'{name}: a digest differs from the host\'s')
    image = row.pop('image', None)
    if image is not None:
        refused = []
        for label, (data, token, truncate) in damaged_images(image).items():
            why = refuses(copy_game(game, out / 'damaged'), data, token, truncate, 2)
            if why:
                problems.append(f'damaged image « {label} »: {why}')
            else:
                refused.append(label)
        row['damaged_refused'] = len(refused)
        hostile = {}
        for label, data in hostile_images(image).items():
            outcome, why = survives(copy_game(game, out / 'hostile'), data, pipe.state_header(image)['token'])
            hostile[label] = outcome
            if why:
                problems.append(f'hostile body « {label} »: {why}')
        row['hostile'] = hostile
    else:
        problems.append('no image was exported')
    row['result'] = 'PASS' if not problems else 'FAIL'
    row['problems'] = problems
    print(json.dumps(row))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(row, indent=1), encoding='utf-8')
    for problem in problems:
        print('FAIL:', problem)
    print('PASS' if not problems else 'FAIL')
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
