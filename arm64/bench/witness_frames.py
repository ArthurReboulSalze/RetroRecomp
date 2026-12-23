"""witness_frames.py <tree> <name...>: the witness of a Game Boy, Game Boy Color, NES or PC Engine program.
Run from the tree's folder. The routes are those of the x86-64 conversion's report. For each: digests of the project's sources; every route on the
delivered program (rows, sound, counters printed by the game, save file) and on the interpreter; a build of the same sources that also writes every
picture and every sample raw; a quick state, its continuation in a fresh process and the other processor's state. Compare: compare.py.
  share <name...>  (tree arm): takes the x86-64 tree's project (same generated C) instead of converting, to be compiled here
  build <name...>    : compiles the project in place as the converter does, and keeps the program as the delivered one
  lockstep <name...> : Game Boy, the native code and the interpreter side by side on 60 frames (slow under QEMU)"""
import hashlib, json, os, re, shutil, struct, subprocess, sys, time, wave
from pathlib import Path
B = Path(os.environ['RR_ARM64_WORK']); tree = sys.argv[1]; W = B / f'work-{tree}'; ROOT = B / tree
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
os.environ.update(HOME=str(W), LC_ALL='C.UTF-8', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', RETRO_RECOMP_TOOLCHAIN='system', PYTHONUTF8='1',
                  RETRO_RECOMP_BUILD_JOBS=os.environ.get('JOBS', '3'), RETRO_RECOMP_LIBRARY_DIR=str(W / 'library'), RETRO_RECOMP_DATA_DIR=str(W / 'data'))
TEXT = {'.txt', '.cmake', '.S', '.c', '.h', '.inc', '.cpp', '.hpp', '.rc', '.json', '.input', '.inputs', '.csv', '.toml'}
SKIP = shutil.ignore_patterns('build', 'checks', 'state-checks', 'packed-*', '*.log', 'nes-probe-*', 'hardware-profile-*', 'frames-*', '*.hash', 'work', 'states')

def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while part := f.read(1 << 20): h.update(part)
    return h.hexdigest()

def report_of(name, t='x64'):
    path = next((B / f'work-{t}/out' / name).rglob('conversion-report.json')); return path, json.loads(path.read_text(encoding='utf-8'))

def project_of(data): return Path(data['build_directory'])

def copy_project(source, target, old, new):
    shutil.rmtree(target, ignore_errors=True); shutil.copytree(source, target, ignore=SKIP)
    for p in target.rglob('*'):
        if p.is_file() and p.suffix in TEXT and (raw := p.read_bytes()).find(old.encode()) >= 0: p.write_bytes(raw.replace(old.encode(), new.encode()))

def build(system, project, name):
    """The converter's own build of a prepared project, with this processor's flags."""
    from retrorecomp import core
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install, sdl_library
    if not (sdl_install() / sdl_library()).is_file(): core.dependencies(print)
    sdl = sdl_install(); cmake, generator = core.toolchain()
    if system == 'pce':
        from retrorecomp.pce_build import build_game
        return build_game(project)
    if system == 'nes':
        from retrorecomp.nes_optimization import build_game
        script = project / 'play-right.input'
        build_game(project, cmake, generator, sdl, script if script.is_file() else None, print); return build_executable(project / 'build', 'game')
    core.run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(), '-DGBRECOMP_GENERATED_OPT_LEVEL=2',
              f'-DGBRECOMP_GENERATED_COMPILE_JOBS={build_jobs()}', f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', '-DRR_GB_PGO=OFF'], log=project / 'build.log', timeout=1700)
    core.run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=3400)
    return build_executable(project / 'build', 'game')

RAW = '{ static FILE *rr; if (!rr && getenv("%s")) rr = fopen(getenv("%s"), "wb"); if (rr) %s; }\n'
def raw(env, write): return RAW % (env, env, write)
def hook(system, project):
    """Every picture (and the samples where no option gives them) raw into RR_PICTURES / RR_SOUND."""
    def put(name, anchor, code):
        p = project / name; text = p.read_text(encoding='utf-8'); assert text.count(anchor) == 1, (name, text.count(anchor)); p.write_text(text.replace(anchor, code), encoding='utf-8')
    if system in ('gb', 'gbc'):
        h = 'runtime/include/gb_frame_trace.h'
        put(h, '#include <stdio.h>\n', '#include <stdio.h>\n#include <stdlib.h>\n')
        put(h, '    if (left != 0 || right', '    ' + raw('RR_SOUND', 'fwrite(pair, 1, sizeof pair, rr)') + '    if (left != 0 || right')
        put(h, '    uint64_t ram = rr_gb', '    ' + raw('RR_PICTURES', 'fwrite(pixels, 4, 160 * 144, rr)') + '    uint64_t ram = rr_gb')
    else:       # the indices the picture is made of, then the colours the window shows (the table is computed in floating point)
        put('cyc_host.c', 'static void write_hash_line(FILE *f, long frame) {', '#include <stdlib.h>\nstatic void write_hash_line(FILE *f, long frame) {\n    '
            + raw('RR_PICTURES', 'fwrite(cyc_frame_index(), 2, 256 * 240, rr)') + '    ' + raw('RR_COLOURS', 'fwrite(cyc_frame_argb(), 4, 256 * 240, rr)'))

NOISE = re.compile(r'(/home/|/tmp/|\bms\b|seconds|elapsed|fps|wall|MB/s)', re.I)
def play(program, at, args, env=None, only=None):
    """One run of a private copy in an empty folder: exit code, printed lines without paths and times, digests of what it left in datas."""
    at.mkdir(parents=True, exist_ok=True); game = at / 'game'; shutil.copy2(program, game); game.chmod(0o755); shutil.rmtree(at / 'datas', ignore_errors=True)
    done = subprocess.run([str(a) for a in (game, *args)], cwd=at, env=dict(os.environ, **(env or {})), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3400)
    game.unlink(); lines = [l for l in done.stdout.decode('utf-8', 'replace').splitlines() if not NOISE.search(l)]
    steps = [l for l in lines if l.startswith('[DIFF] Matched')]                # the lockstep's progress: a digest of all, the last one in clear
    if steps: lines = [l for l in lines if l not in set(steps)] + [f'{len(steps)} progress lines {hashlib.sha256(chr(10).join(steps).encode()).hexdigest()[:16]}', steps[-1]]
    return {'exit': done.returncode, 'printed': lines, 'saves': {str(p.relative_to(at)): sha(p) for p in sorted((at / 'datas').rglob('*')) if p.is_file()}}

def routes_of(system, data, project):
    found = []
    for c in data['final_checks']:
        n = c.get('scenario') or c.get('name') or c.get('route')
        script = c.get('input_script') if system in ('gb', 'gbc') else None
        if system == 'nes': script = None if n == 'boot' else project / (n.replace('_', '-') + '.input')
        if system == 'pce': script = project.parent / 'checks/inputs' / f'{n}.inputs'
        found.append((n, c['frames'], script))
    return found

def pcm(path):
    with wave.open(str(path), 'rb') as s: d = s.readframes(s.getnframes())
    path.unlink(); return hashlib.sha256(d).hexdigest(), len(d)

def digest_raw(path, keep=False):
    if not path.is_file(): return None
    out = [sha(path), path.stat().st_size]
    if not keep: path.unlink()
    return out

def rows_facts(system, rows):
    """(pictures, audible) of the rows: hash of each picture, whether the frame had sound."""
    if system in ('gb', 'gbc'): r = [l.split(',') for l in rows[1:]]; return [x[1] for x in r], [int(x[3]) > 0 for x in r]
    if system == 'pce':
        from retrorecomp.delivery_evidence import silent_hash
        r = [l.split(',') for l in rows if l[:1].isdigit()]; return [x[3] for x in r], [x[4] != silent_hash(int(x[5])) for x in r]
    r = [dict(i.split('=', 1) for i in l.split()[1:] if '=' in i) for l in rows]; return [x['pic'] for x in r], [x['aud'] == '1' for x in r]

def commands(system, frames, script, at):
    if system in ('gb', 'gbc'):
        i = ['--input', script] if script else []
        return dict(run=['--headless', '--limit-frames', frames, '--report-interpreter-hotspots', '--frame-trace', at / 'rows', '--dump-state', at / 'end.json', *i],
                    reference=['--differential', '--differential-frames', min(frames, 240), *i])
    if system == 'nes':
        i = ['--input', script] if script else []
        base = ['--frames', frames, *i, '--hash-out', at / 'rows', '--wav-out', at / 'sound.wav']; return dict(run=base, reference=[*base, '--interp-only'])
    base = ['--headless', '--frames', frames, '--script', script, '--trace', at / 'rows', '--report', at / 'report.json', '--pcm', at / 'sound.raw']
    return dict(run=base, reference=[*base, '--reference'])

def witness(name, hooked=True):
    path, data = report_of(name); system = data['system']['id'] if isinstance(data['system'], dict) else data['system']
    if tree != 'x64': data = json.loads(path.read_text(encoding='utf-8').replace(str(B / 'x64') + '/', str(ROOT) + '/'))
    project = project_of(data); out = W / 'witness' / name; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    own = next((W / 'out' / name).rglob('conversion-report.json'), None)
    exe = next(p for p in (W / 'out' / name).rglob('*') if p.is_file() and p.read_bytes()[:4] == b'\x7fELF')
    got = {'system': system, 'files': {}, 'routes': {}, 'states': {}, 'converted_here': own is not None and not (W / 'out' / name / 'shared-project').is_file()}
    base = project.parent if system == 'pce' else project
    for p in sorted(base.rglob('*')):                                          # the project's sources, their own folder's name aside
        r = p.relative_to(base)
        if p.is_file() and p.suffix in TEXT and not {'build', 'checks', 'state-checks', 'work', 'states', 'reference-build'} & set(r.parts) and not p.name.startswith(('packed-', 'frames-', 'hardware', 'game_metadata', 'validation')):
            got['files'][str(r)] = hashlib.sha256(p.read_bytes().replace(str(ROOT).encode(), b'@')).hexdigest()
    program = None
    if hooked and system != 'pce':
        if system != 'nes' and tree != 'x64' and (project / 'build/CMakeCache.txt').is_file():
            # under QEMU a Game Boy build takes 450 s: the hook goes into the built project, one file is compiled again, and the header is put back
            header = project / 'runtime/include/gb_frame_trace.h'; kept = header.read_bytes(); hook(system, project)
            try: program = out / 'hooked'; shutil.copy2(build(system, project, name), program)
            finally: header.write_bytes(kept)
        else:
            src = out / 'src'; copy_project(project, src, str(project), str(src)); hook(system, src); program = build(system, src, name)
    for n, frames, script in routes_of(system, data, project):
        at = out / n; c = commands(system, frames, script, at / 'a'); made = play(exe, at / 'a', c['run']); a = at / 'a'
        rows = (a / 'rows').read_text().splitlines(); pictures, audible = rows_facts(system, rows)
        made.update(frames=frames, rows=sha(a / 'rows'), row_count=len(pictures), distinct_pictures=len(set(pictures)), audible_frames=sum(audible),
                    end_state=sha(a / 'end.json') if (a / 'end.json').is_file() else None)
        if (a / 'sound.wav').is_file(): made['sound'] = pcm(a / 'sound.wav')
        if (a / 'sound.raw').is_file(): made['sound'] = digest_raw(a / 'sound.raw')
        if (a / 'report.json').is_file(): made['report'] = json.loads((a / 'report.json').read_text())
        r = at / 'r'; c = commands(system, frames, script, r)                  # the Game Boy's interpreter runs in lockstep, very slowly under QEMU: step `lockstep`
        made['reference'] = play(exe, r, c['reference']) if system not in ('gb', 'gbc') else {}
        if (r / 'rows').is_file(): made['reference_rows_equal'] = (r / 'rows').read_text().splitlines() == rows
        r.mkdir(exist_ok=True)
        for x in ('sound.wav', 'sound.raw'): (r / x).unlink(missing_ok=True)
        h = at / 'h'; c = commands(system, frames, script, h)
        if program:
            play(program, h, c['run'], {'RR_PICTURES': str(h / 'p'), 'RR_COLOURS': str(h / 'c'), 'RR_SOUND': str(h / 's')})
            made['hooked_rows_equal'] = (h / 'rows').read_text().splitlines() == rows
            made['pictures'], made['colours'] = digest_raw(h / 'p', True), digest_raw(h / 'c', True)
            if 'sound' not in made: made['sound'] = digest_raw(h / 's')
            show(system, h, at); (h / 'p').unlink(missing_ok=True); (h / 'c').unlink(missing_ok=True); (h / 'sound.wav').unlink(missing_ok=True)
        else:                                                                # the PC Engine writes its own pictures
            (h / 'p').mkdir(parents=True); play(exe, h, [*c['run'], '--capture', h / 'p', '--capture-every', 1])
            d, total = hashlib.sha256(), 0
            shots = sorted((h / 'p').iterdir())
            for s in shots: b = s.read_bytes(); d.update(b); total += len(b)
            made['pictures'], made['picture_count'] = [d.hexdigest(), total], len(shots)
            shutil.copy2(shots[len(shots) * 3 // 4], at / 'look.ppm'); shutil.rmtree(h / 'p'); (h / 'sound.raw').unlink(missing_ok=True)
        got['routes'][n] = made
    got['states'] = states(system, exe, out / 'state', routes_of(system, data, project)[-1], name)
    got['elf'] = {'machine': int.from_bytes(exe.read_bytes()[18:20], 'little'), 'bytes': exe.stat().st_size, 'sha256': sha(exe)}
    (W / 'witness' / f'{name}.json').write_text(json.dumps(got, indent=1)); shutil.rmtree(out / 'src', ignore_errors=True)
    print(tree, name, system, json.dumps({'routes': {k: {x: y for x, y in v.items() if x != 'report'} for k, v in got['routes'].items()}, 'states': got['states'], 'elf': got['elf']}, indent=1)[:9000])

def show(system, h, at):
    """One picture of the route, three quarters in, kept for a look."""
    w, tall, f, px = (160, 144, h / 'p', 4) if system != 'nes' else (256, 240, h / 'c', 4)
    if not f.is_file(): return
    n = f.stat().st_size // (w * tall * px); s = f.open('rb'); s.seek(n * 3 // 4 * w * tall * px); b = s.read(w * tall * px)
    o = (2, 1, 0) if True else (0, 1, 2)
    (at / 'look.ppm').write_bytes(b'P6 %d %d 255\n' % (w, tall) + bytes(b[i * 4 + k] for i in range(w * tall) for k in o))

def states(system, exe, at, route, name):
    """A state at frame 300 of the route without input, its continuation of 120 frames in a fresh process, and the other processor's state here."""
    at.mkdir(parents=True); other = B / f"work-{'x64' if tree != 'x64' else 'arm'}/witness/{name}/state/one"; empty = at / 'none.inputs'; empty.write_text('')
    if system == 'pce':
        from retrorecomp.pce_conversion import _script
        empty.write_text(_script([]))
    def save(p):
        if system in ('gb', 'gbc'): return ['--headless', '--limit-frames', 300, '--save-state-file', p]
        if system == 'nes': return ['--frames', 300, '--quick-save', p, '--quick-save-frame', 299, '--wav-out', at / 's.wav']
        return ['--headless', '--frames', 301, '--script', empty, '--save-state', p, '--save-at', 300]
    def load(p, rows):
        if system in ('gb', 'gbc'): return ['--headless', '--limit-frames', 120, '--load-state-file', p, '--frame-trace', rows]
        if system == 'nes': return ['--frames', 120, '--quick-load', p, '--hash-out', rows, '--wav-out', at / 'l.wav']
        return ['--headless', '--frames', 120, '--script', empty, '--load-state', p, '--trace', rows]
    whole = {'gb': ['--headless', '--limit-frames', 420, '--frame-trace', at / 'whole'], 'nes': ['--frames', 420, '--hash-out', at / 'whole', '--wav-out', at / 'w.wav'],
             'pce': ['--headless', '--frames', 420, '--script', empty, '--trace', at / 'whole']}['gb' if system == 'gbc' else system]
    one = at / 'one'; made = {'save_exit': play(exe, at / 's', save(one))['exit'], 'file': sha(one) if one.is_file() else None, 'bytes': one.stat().st_size if one.is_file() else 0}
    if system == 'pce' and one.is_file(): made['payload_after_header'] = hashlib.sha256(one.read_bytes()[160:]).hexdigest()
    play(exe, at / 'w', whole)
    def tail(p):                                                             # what follows the frame number and the counts since the start of the process
        r = [l for l in p.read_text().splitlines() if l[:1].isdigit()][-120:]
        return [l[l.index('mem='):] if system == 'nes' else l.split(',', 1)[1] for l in r]
    r = play(exe, at / 'l', load(one, at / 'resumed')); made['load_exit'] = r['exit']
    if (at / 'resumed').is_file(): made['resumed'] = sha(at / 'resumed'); made['resumed_equals_whole'] = tail(at / 'resumed') == tail(at / 'whole')
    if other.is_file():
        r = play(exe, at / 'x', load(other, at / 'crossed')); made['cross'] = {'exit': r['exit'], 'said': r['printed'][-1:], 'equal': r['exit'] == 0 and (at / 'crossed').is_file() and tail(at / 'crossed') == tail(at / 'whole')}
    return made

def share(name):
    path, data = report_of(name); source = project_of(data); target = Path(str(source).replace(str(B / 'x64'), str(ROOT)))
    if source.parent.parent.name == 'pce': source, target = source.parent, target.parent      # the game's folder and its module's; the routes' inputs
    copy_project(source, target, str(B / 'x64') + '/', str(ROOT) + '/')
    if (source / 'checks/inputs').is_dir(): shutil.copytree(source / 'checks/inputs', target / 'checks/inputs')
    o = W / 'out' / name; shutil.rmtree(o, ignore_errors=True); o.mkdir(parents=True); (o / 'shared-project').write_text('the generated C of the x86-64 conversion, compiled here\n')
    print('shared', name, target)

def deliver(name):
    _, data = report_of(name); system = data['system']['id'] if isinstance(data['system'], dict) else data['system']
    project = Path(str(project_of(data)).replace(str(B / 'x64'), str(ROOT))); start = time.time(); exe = build(system, project, name)
    shutil.copy2(exe, W / 'out' / name / 'game'); print('built', name, exe.stat().st_size, f'{time.time() - start:.0f} s')
def lockstep(name, frames=60):
    """Game Boy: the native code and the interpreter side by side, every step compared, on the first play route."""
    _, data = report_of(name); system = data['system']['id'] if isinstance(data['system'], dict) else data['system']
    exe = next(p for p in (W / 'out' / name).rglob('*') if p.is_file() and p.read_bytes()[:4] == b'\x7fELF'); at = W / 'witness' / (name + '-lockstep')
    route = next(x for x in routes_of(system, data, project_of(data)) if x[0] == 'play_r')
    made = play(exe, at, ['--differential', '--differential-frames', frames, '--input', route[2]]); shutil.rmtree(at)
    (W / 'witness' / f'{name}-lockstep.json').write_text(json.dumps(made, indent=1)); print(tree, name, made['exit'], made['printed'][-2:])

if __name__ == '__main__':
    if sys.argv[2] in ('share', 'build', 'lockstep'):
        for n in sys.argv[3:]: {'share': share, 'build': deliver, 'lockstep': lockstep}[sys.argv[2]](n)
    else:
        for n in sys.argv[2:]:
            start = time.time(); witness(n); print(tree, n, f'witness in {time.time() - start:.0f} s', flush=True)
