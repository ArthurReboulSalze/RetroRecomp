"""witness_z80.py <tree> <name...>: the witness of a machine of the Z80 chain (SG-1000, ColecoVision, MSX, MSX2, ZX Spectrum, Amstrad CPC).
For the converted game: digests of the generated C, of the learned patterns and of every route file; on each route the delivered program (all
the sound, one row per frame with the CPU, RAM, picture and sound hashes, the last picture, counters), the interpreter-only reference's
rows, and a build of the same sources with a hook that writes every picture; the save state and the snapshot probe. Compare: compare.py"""
import hashlib, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
B = Path(os.environ['RR_ARM64_WORK']); tree = sys.argv[1]; W = B / f'work-{tree}'
ENV = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', HOME=str(W), LC_ALL='C.UTF-8', RETRO_RECOMP_LIBRARY_DIR=str(W / 'library'))
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while part := f.read(1 << 20): h.update(part)
    return h.hexdigest()
OPEN = '{ static FILE *rr; if (!rr && getenv("RR_PICTURES")) rr = fopen(getenv("RR_PICTURES"), "wb"); if (rr) '
# file of the work folder, text found once, what follows it: every finished picture into RR_PICTURES
HOOKS = {'sg1000': ('sg1000_headless.inc', '    route_frame_due = 0;\n    if (route_trace_file)', 0, OPEN + 'sg_dump_frame(&machine, rr); }\n'),
         'coleco': ('coleco_headless.inc', '    route_frame_due = 0;\n    if (route_trace_file)', 0, OPEN + 'cv_dump_frame(&machine, rr); }\n'),
         'zxs': ('zxs_headless.inc', '        route_take_sound();\n        closed_sound', 0, OPEN + 'fwrite(machine.picture, 1, sizeof machine.picture, rr); }\n'),
         'cpc': ('cpc_headless.inc', '        machine.frame_ready = 0;\n        headless_take_audio();\n', 0, OPEN + 'fwrite(headless_picture, 1, sizeof headless_picture, rr); }\n')}

def run(args, folder, env=ENV):
    done = subprocess.run([str(a) for a in args], cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1700)
    return done.returncode, done.stdout.decode('utf-8', 'replace')

def witness(name):
    out = W / 'witness' / name; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    report = next((W / 'out' / name).rglob('conversion-report.json')); data = json.loads(report.read_text(encoding='utf-8'))
    exe = next(p for p in (W / 'out' / name).rglob(data['executable']) if p.is_file())
    work = Path(data['build_directory']); system = work.parent.name
    got = {'system': system, 'files': {}, 'routes': {}, 'states': {}}
    for p in sorted([*work.glob('generated/*'), *work.glob('*_banked_loop.inc'), *work.glob('runtime_reference.*'), *work.glob('native.patterns'),
                     *work.glob('routes/*.inputs'), *work.glob('routes/*.csv')]):
        if p.is_file() and p.name != 'banked.sources': got['files'][str(p.relative_to(work))] = sha(p)
    for p in sorted(work.glob('routes/*-packed.json')):
        got['files'][str(p.relative_to(work))] = hashlib.sha256(json.dumps(json.loads(p.read_text()), sort_keys=True).encode()).hexdigest()

    def hooked():
        if system == 'msx': return None                                         # --pictures writes every one
        name_, anchor, _, code = HOOKS[system]
        shutil.copytree(work, out / 'src', ignore=shutil.ignore_patterns('build', 'states', 'disk-copies', 'start-trial', 'packed-*'))
        text = (out / 'src' / name_).read_text(encoding='utf-8')
        assert text.count(anchor) == 1, (name_, text.count(anchor))
        first, rest = (anchor, '') if system == 'cpc' else (anchor[:anchor.index('\n') + 1], anchor[anchor.index('\n') + 1:])
        (out / 'src' / name_).write_text(text.replace(anchor, first + code + rest), encoding='utf-8')
        prefix = re.search(r'^CMAKE_PREFIX_PATH:[A-Z]+=(.*)$', (work / 'build/CMakeCache.txt').read_text(), re.M)[1]
        with (out / 'hooked.log').open('w') as log:
            for step in (['cmake', '-S', out / 'src', '-B', out / 'b', '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_INSTALL_LIBDIR=lib', f'-DCMAKE_PREFIX_PATH={prefix}'],
                         ['cmake', '--build', out / 'b', '--target', 'game', '--parallel', os.environ.get('JOBS', '3')]):
                subprocess.run([str(s) for s in step], env=ENV, stdout=log, stderr=log, check=True)
        return out / 'b/game'
    program = hooked()

    def route(check):
        route_name, frames = check['name'], check['frames']; at = out / route_name; at.mkdir()
        script = work / 'routes' / f'{route_name}.inputs'
        args = ['--headless', '--frames', frames, *(['--script', script] if script.is_file() else [])]
        picture = '--picture' if system == 'cpc' else '--frame'
        code, _ = run([exe, *args, '--rows', at / 'rows.csv', '--audio', at / 'sound', picture, at / 'last', '--report', at / 'report.json'], at)
        made = {'frames': frames, 'exit': code, 'rows': sha(at / 'rows.csv'), 'sound': sha(at / 'sound'), 'sound_bytes': (at / 'sound').stat().st_size,
                'last_picture': sha(at / 'last'), 'report': json.loads((at / 'report.json').read_text())}
        reference = work / 'routes' / f'{route_name}-reference.csv'
        made['rows_equal_reference'] = reference.read_bytes() == (at / 'rows.csv').read_bytes()
        if system == 'msx':
            (at / 'p').mkdir(); run([exe, *args, '--pictures', at / 'p', '--picture-every', 1, '--report', at / 'hooked.json'], at)
            h, shots = hashlib.sha256(), sorted((at / 'p').iterdir())
            for shot in shots: h.update(shot.read_bytes())
            made['pictures'], made['picture_count'], made['picture_kinds'] = h.hexdigest(), len(shots), len({sha(s) for s in shots})
            shutil.rmtree(at / 'p')
        else:
            code, _ = run([program, *args, '--rows', at / 'hooked.csv', '--report', at / 'hooked.json'], at, dict(ENV, RR_PICTURES=str(at / 'p')))
            made['hooked_rows_equal'] = (at / 'hooked.csv').read_bytes() == (at / 'rows.csv').read_bytes()
            made['pictures'], made['picture_bytes'] = sha(at / 'p'), (at / 'p').stat().st_size; (at / 'p').unlink()
        columns = [line.split(',') for line in (at / 'rows.csv').read_text().splitlines()[1:]]
        made['row_count'], made['distinct_pictures'], made['audible_frames'] = len(columns), len({c[3] for c in columns}), sum(c[6] == '1' for c in columns)
        return route_name, made
    checks = data['final_checks']
    with ThreadPoolExecutor(3) as pool: got['routes'] = dict(pool.map(route, checks))
    keep = ('name', 'frames', 'native_steps', 'halt_steps', 'guarded_steps', 'interpreted_steps', 'interpreted_cycles', 'interpreter_percent', 'reference_match', 'frame_rows_equal', 'packed_rows_equal')
    got['counters'] = [{k: c.get(k) for k in keep} for c in checks]
    got['native_coverage'], got['game_states'] = data.get('native_coverage'), data.get('game_states')
    play = next(c for c in checks if c['name'] == 'play'); script = work / 'routes/play.inputs'
    state = next(iter(sorted((work / 'states').glob('quick*.rrstate'))), None)
    got['states'] = {'file': sha(state) if state else None, 'name': str(state)}
    code, text = run([exe, '--headless', '--frames', 700, '--script', script, '--snap-probe', '300:120', '--report', out / 'probe.json'], out)
    got['states']['snap_probe'] = [code, next((l for l in text.splitlines() if 'snap-probe' in l), text[-200:])]
    # the state saved by the other target's game goes on here, and gives the rows of the uninterrupted run
    other = B / f"work-{'x64' if tree != 'x64' else 'arm'}/witness/{name}.json"
    if other.is_file() and state:
        theirs = Path(json.loads(other.read_text())['states']['name']); at = max(60, play['frames'] - 660)
        copy = out / 'theirs.rrstate'; shutil.copyfile(theirs, copy)
        code, _ = run([exe, '--headless', '--frames', at + 600, '--script', script, '--load-state', copy, '--rows', out / 'cross.csv', '--report', out / 'cross.json'], out)
        cross = (out / 'cross.csv').read_text().splitlines()[1:]; mine = (out / 'play/rows.csv').read_text().splitlines()[1:]
        got['cross_state'] = {'exit': code, 'rows': len(cross), 'equal': len(cross) >= 590 and set(cross) <= set(mine)}
    head = exe.read_bytes()[:20]; got['elf'] = {'machine': int.from_bytes(head[18:20], 'little'), 'bytes': exe.stat().st_size, 'sha256': sha(exe)}
    (W / 'witness' / f'{name}.json').write_text(json.dumps(got, indent=1)); shutil.rmtree(out / 'src', ignore_errors=True)
    print(tree, name, system, json.dumps({'routes': {k: {x: v[x] for x in v if x != 'report'} for k, v in got['routes'].items()}, 'counters': got['counters'], 'states': got['states'], 'cross': got.get('cross_state')}, indent=1))
for n in sys.argv[2:]: witness(n)
