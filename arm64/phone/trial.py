"""trial.py (inside the phone's Linux; packed by trial_pack.py): runs every line of runs.json without picture or sound and compares with x86-64's digests.
CPU time per emulated frame is the game's own work and the digests' cost; it says nothing of the window, the screen or the latency."""
import hashlib, json, os, resource, shutil, subprocess, sys, wave
from pathlib import Path
H = Path(__file__).parent; G = Path.home()/'Retro-Recomp/Export/Games'; T = Path('/tmp/trial'); names = sys.argv[1:]; out = []
E = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', LC_ALL='C.UTF-8', RETRO_RECOMP_LIBRARY_DIR='/tmp/trial-l', SMSRECOMP_LIBRARY_DIR='/tmp/trial-l')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
for r in json.loads((H/'runs.json').read_text()):
    if names and r['game'] not in names: continue
    shutil.rmtree(T, ignore_errors=True); T.mkdir(); exe = T/'game'; shutil.copy2(G/r['folder']/r['game'], exe)      # a private copy: no save beside the real one
    args = [str(H/a[2:]) if a.startswith('@/') else str(T/a[1:])+('.png' if a == '@last' and '--dump-out' in r['args'] else '') if a.startswith('@') else a for a in r['args']]
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try: p = subprocess.run([str(exe), *args], cwd=T, env=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900); code, text = p.returncode, p.stdout.decode('utf-8','replace')
    except subprocess.TimeoutExpired: code, text = 'timeout', ''
    after = resource.getrusage(resource.RUSAGE_CHILDREN); cpu = after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime; bad = []
    for k, want in r['want'].items():
        if k == 'printed': got = next((l for l in text.splitlines()[::-1] if l.startswith('[DIFF] Matched')), None); ok = got is not None and got.split(' steps')[0] == want.split(' steps')[0]
        elif k == 'pcm':
            with wave.open(str(T/'sound')) as s: got = hashlib.sha256(s.readframes(s.getnframes())).hexdigest()
            ok = got == want
        else: got = sha(next(iter(sorted(T.glob(k+'*'))), T/k)); ok = got == want
        if not ok: bad.append([k, want, got])
    line = dict(game=r['game'], route=r['route'], kind=r['kind'], frames=r['frames'], exit=code, same=not bad and code == 0, cpu_s=round(cpu,2), ms_per_frame=round(cpu*1000/r['frames'],2), bad=bad)
    out.append(line); print(('SAME ' if line['same'] else 'DIFFERENT ')+json.dumps({k: v for k, v in line.items() if k != 'same' and v != []}), text[-300:] if not line['same'] else '', flush=True)
(H/'result.json').write_text(json.dumps(out, indent=1)); print('TOTAL', len(out), 'same', sum(l['same'] for l in out))
