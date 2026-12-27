"""The witness of one converted Master System or Game Gear program, run headless on its target, reduced to digests.
  witness_sega.py <tree x64|arm> <name> <frames> [press...]
Runs, side by side: the delivered executable (all sound as WAV, per-frame VDP trace, last picture, RAM, counters), its interpreter
reference (--interp), and a build of the same generated sources with a hook that hashes every picture and every sample.
Writes work-<tree>/witness/<name>.json. The two targets' files are compared by compare.py."""
import hashlib, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

B = Path(os.environ['RR_ARM64_WORK'])
tree, name, frames, press = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
W = B / f'work-{tree}'
OUT = W / 'witness' / (name + os.environ.get('WITNESS_TAG', ''))
EXTRA = os.environ.get('WITNESS_CFLAGS', '')
ENV = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', HOME=str(W), LC_ALL='C.UTF-8')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

hook = (Path(__file__).parent / 'picture_digest.inc').read_text(encoding='utf-8') + '''
static RrSha rr_video_sha, rr_audio_sha; static uint64_t rr_video_frames, rr_audio_frames; static int rr_bench_on;
static int rr_bench_frame(const uint32_t *fb,int w,int h){ rr_video_frames++; rr_sha_add(&rr_video_sha,fb,(size_t)w*(size_t)h*4u); return 0; }
static void rr_bench_audio(const int16_t *s,size_t n){ rr_audio_frames+=n; rr_sha_add(&rr_audio_sha,s,n*4u); }
static void rr_bench_arm(void){ if(!getenv("RR_BENCH")) return; rr_bench_on=1; rr_sha_init(&rr_video_sha); rr_sha_init(&rr_audio_sha);
  glue_set_frame_callback(rr_bench_frame); glue_set_audio_sink(rr_bench_audio); }
static void rr_bench_report(void){ if(!rr_bench_on) return; char v[65],a[65]; rr_sha_hex(rr_video_sha,v); rr_sha_hex(rr_audio_sha,a);
  fprintf(stderr,"[bench] frames=%llu video=%s audio=%s samples=%llu\\n",(unsigned long long)rr_video_frames,v,a,(unsigned long long)rr_audio_frames); }
'''

def once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f'hook: {old!r} found {text.count(old)} times')
    return text.replace(old, new)

def play(exe, folder, *more, env=ENV):
    shutil.rmtree(folder, ignore_errors=True); folder.mkdir(parents=True)
    args = [str(exe), '--headless', '--frames', str(frames), '--log', str(folder / 'run.log'), '--vdp-trace', str(folder / 'vdp.csv'),
            '--dump-frame', str(frames), '--dump-out', str(folder / 'last.png'), *more]
    for value in press:
        args += ['--press', value]
    code = subprocess.run(args, cwd=folder, env=dict(env, SMSRECOMP_LIBRARY_DIR=str(folder / 'l'), RETRO_RECOMP_LIBRARY_DIR=str(folder / 'l')),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1500).returncode
    text = (folder / 'run.log').read_text(encoding='utf-8', errors='replace')
    got = {'exit': code, 'vdp_trace': sha(folder / 'vdp.csv'), 'last_picture': sha(folder / 'last.png'), 'ram': sha(folder / 'last.png.ram')}
    for key, pattern in (('exec', r'\[exec\] hybrid\(interp\): (\d+) calls, (\d+) of (\d+) Z80 cyc'), ('banked', r'\[banked\] (.*)'),
                         ('guards', r'\[banked-guards\] (.*)'), ('prefixes', r'\[banked-prefixes\] (.*)'), ('cpu', r'\[cpu\] (\{[^\n]+\})'),
                         ('share', r'([\d.]+% interp / [\d.]+% static)'), ('bench', r'\[bench\] (.*)')):
        found = re.search(pattern, text)
        got[key] = (list(map(int, found.groups())) if key == 'exec' else found[1]) if found else None
    return got

report = next(p for p in (W / 'out' / name).rglob('conversion-report.json'))
data = json.loads(report.read_text(encoding='utf-8'))
exe = report.parent / data['executable']
if not exe.is_file():
    exe = next(p for p in (W / 'out' / name).rglob(data['executable']) if p.is_file())
game = Path(data['build_directory'])

def delivered():
    got = play(exe, OUT / 'delivered', '--audio-wav', str(OUT / 'delivered/sound.wav'))
    got['sound_wav'] = sha(OUT / 'delivered/sound.wav'); got['sound_bytes'] = (OUT / 'delivered/sound.wav').stat().st_size
    return got

def hooked():
    base = OUT / 'hooked'
    built = OUT / 'hooked.built'                  # the same delivered file hooked before: only run it again
    if built.is_file() and built.read_text().split('|')[0] == sha(exe):
        return play(Path(built.read_text().split('|')[1]), OUT / 'hooked-run', env=dict(ENV, RR_BENCH='1'))
    shutil.rmtree(base, ignore_errors=True)
    shutil.copytree(game, base / 'game', ignore=shutil.ignore_patterns('build-native', 'checks'))
    main = (base / 'game/runtime_main.c').read_text(encoding='utf-8')
    main = once(main, 'int main(int argc, char **argv){', hook + '\nint main(int argc, char **argv){')
    main = once(main, '    rr_feedback_start(!interp && want_window);\n', '    rr_feedback_start(!interp && want_window);\n    rr_bench_arm();\n')
    main = once(main, '    wav_close();\n', '    rr_bench_report();\n    wav_close();\n')
    (base / 'game/runtime_main.c').write_text(main, encoding='utf-8')
    old = dict(re.findall(r'^([A-Za-z_]+):[A-Z]+=(.*)$', (game / 'build-native/CMakeCache.txt').read_text(encoding='utf-8'), re.M))
    args = ['cmake', '-S', old['CMAKE_HOME_DIRECTORY'], '-B', str(base / 'b'), '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release', f"-DENGINE_DIR={old['ENGINE_DIR']}",
            f"-DGAME_DIR={base / 'game'}", '-DSMSRECOMP_BANKED_AOT=ON', f"-DGAME_SYSTEM={old['GAME_SYSTEM']}", f"-DGAME_NAME={old['GAME_NAME']}",
            f"-DCMAKE_PREFIX_PATH={old['CMAKE_PREFIX_PATH']}", f"-DCMAKE_C_FLAGS={old.get('CMAKE_C_FLAGS', '')} {EXTRA}".rstrip()]
    with (OUT / 'hooked.log').open('w') as log:
        subprocess.run(args, env=ENV, stdout=log, stderr=log, check=True)
        subprocess.run(['cmake', '--build', str(base / 'b'), '--target', old['GAME_NAME'], '--parallel', os.environ.get('JOBS', '3')], env=ENV, stdout=log, stderr=log, check=True)
    built.write_text(f"{sha(exe)}|{base / 'b' / old['GAME_NAME']}")
    return play(base / 'b' / old['GAME_NAME'], OUT / 'hooked-run', env=dict(ENV, RR_BENCH='1'))

OUT.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(3) as pool:
    jobs = {'delivered': pool.submit(delivered), 'reference': pool.submit(lambda: play(exe, OUT / 'reference', '--interp')), 'hooked': pool.submit(hooked)}
    result = {key: job.result() for key, job in jobs.items()}
head = exe.read_bytes()[:20]
result['elf'] = {'machine': int.from_bytes(head[18:20], 'little'), 'bytes': exe.stat().st_size, 'sha256': sha(exe)}
result['report'] = {k: data.get(k) for k in ('version', 'target', 'reference_vdp_trace_match', 'reference_final_ram_match', 'reference_final_cpu_match', 'reference_final_png_match')}
result['frames'], result['press'] = frames, press
(W / 'witness' / (OUT.name + '.json')).write_text(json.dumps(result, indent=1))
print(json.dumps(result, indent=1))
