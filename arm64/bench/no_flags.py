"""no_flags.py arm <name...>: the control of the comparison. The same project compiled for ARM64 WITHOUT -ffp-contract=off -fsigned-char, in a scratch copy, plays the
routes; its rows and sound against the witness of the ordinary ARM64 program. A difference shows the comparison sees one, and where the flags matter."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import witness_frames as g
from retrorecomp import platforms, toolchain
sdl = platforms.sdl_install(); platforms.sdl_install = lambda: sdl; toolchain.ARM64_COMPILER_FLAGS = ()
for name in ('CC', 'CXX'): g.os.environ.pop(name, None)                       # where the flags travel
for name in sys.argv[2:]:
    path, data = g.report_of(name); system = data['system']['id'] if isinstance(data['system'], dict) else data['system']
    data = json.loads(path.read_text(encoding='utf-8').replace(str(g.B / 'x64') + '/', str(g.ROOT) + '/')); project = g.project_of(data)
    out = g.W / 'witness' / (name + '-noflags'); shutil.rmtree(out, ignore_errors=True); out.mkdir(); src = out / 'src'; g.copy_project(project, src, str(project), str(src))
    exe = g.build(system, src, name); known = json.loads((g.W / 'witness' / f'{name}.json').read_text()); cache = (src / 'build/CMakeCache.txt').read_text()
    print(name, 'compiled without the flags:', 'ffp-contract' not in cache and 'fsigned-char' not in cache)
    for n, frames, script in g.routes_of(system, data, project):
        a = out / n; g.play(exe, a, g.commands(system, frames, script, a)['run']); rows = (a / 'rows').read_text().splitlines()
        kept = (g.W / 'witness' / name / n / 'a' / 'rows').read_text().splitlines(); bad = [i for i, (x, y) in enumerate(zip(rows, kept)) if x != y]
        line = f'{name} {n}: {len(rows)} rows, {len(bad)} differ' + (f', first {bad[0]}: {rows[bad[0]]} | {kept[bad[0]]}' if bad else '')
        if (a / 'sound.wav').is_file(): line += f"; sound the same: {list(g.pcm(a / 'sound.wav')) == list(known['routes'][n]['sound'])}"
        print(line, flush=True)
    shutil.rmtree(src)
