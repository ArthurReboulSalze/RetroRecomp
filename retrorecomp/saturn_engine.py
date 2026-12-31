"""The Sega Saturn's engine: its pinned revision, our patches on it, and its staged copy.

The engine is saturnllr by mstan, cloned at the pin into `.deps` when a conversion needs it (`fetch`); none of its files is copied into
this repository. A conversion uses a staged copy:

* exported at the pinned commit with `git archive` (each submodule at the commit the tree records), so local edits in the checkout never
  reach a game;
* with our patch series applied (`native/saturn_machine/patches`, in order: 01 to 03 and 05 are offered to the engine's author as pull
  requests and go away once merged, 04 is what only this converter needs, 06 to 10 are corrections found on Power Slave and Sega Rally,
  11 records the sound and DSP programs a run goes through, 12 lets the host make the picture's rows on several threads,
  13 gives a run that plays the room to record all its calls, 14 makes the way from native code to the interpreter and back cheap, 17
  ends a slice of native code at an event the program has just made, 18 reads a turned
  background's table in the colour memory, 19 holds the native code against the interpreter while a game runs, 20 makes a processor wait
  for the SCU copy still running, 22 changes stacks on Linux in a few instructions, 23 starts more discs (low stacks, the whole first file, two more ROM services), 24 lets a disc start through the
  firmware (a console past its first setup: the backup device formatted, the clock set), 25 keeps the sound
  chip's timers counting past FFh, 26 chooses the console's area code per build (North America by default, Japan),
  27 stops the run when a device refuses a copy by the processor's own DMA controller, 28 draws the high-resolution and
  interlaced pictures (640 and 704 dots, 448 and 480 lines) and the VDP1's 8-bit dots, 29 plays a sound slot on the zero source
  (Sega Rally), 30 gives the processor's DMA controller its 16-byte units (Radiant Silvergun), 31 and 32 initialize the
  processor's timer, DMA control and serial registers in standby, as its manual says, 43 lets a game write sectors into the CD block's
  buffer (Virtual On: Cyber Troopers), 44 draws a turned background with both rotation parameters, chosen dot by dot (Panzer Dragoon II
  Zwei), 45 draws a finer picture beside the machine's own, for the player's eye only, 46 lets a game copy, move, describe and search the
  sectors in the CD block's buffer, 47 is the engine author's own: corners past 11 bits (Virtua Fighter Remix), 48 makes a data read wait
  before its first sector, 49 goes back to native code only when the cache does not hold the old program (Sonic 3D Blast), 50 writes 28's
  high-resolution rules again from the manuals, 51 gives a network match its digest and its battery record, 52 holds the sound processor's
  native code against the interpreter, 53 counts the room of a sector copy when it is made, 54 bounds the walk of a sprite outside the
  picture, 55 takes at once the turns of a wait that cannot find the other processor's signal (Sonic 3D Blast), 56 gives the second
  processor its own copy of the words both use at the same time (Virtua Fighter Remix) and 66 makes that copy come and go line by line, as in
  its cache, 57 and 58 are the engine author's own: single bytes of the interrupt status, and addresses that repeat (NiGHTS, Gex), 59 starts
  a disc whose header puts the first stacks lower in the work RAM (Shining the Holy Ark), 60 lets a write to the firmware's ROM change nothing
  (Virtua Racing), 61 holds a sound processor that ran out of the memory until its reset (Tomb Raider) and 67 says whether it started again,
  69 is his too: voices made of noise or shaken by it (Virtua Racing), 70 lets no missing sound stop a game,
  71 to 74 draw what was missing in four games: windows with their own edges on each line (his reading of them) and windows that hide sprites, a line
  colour by dot, and backgrounds left without room (Christmas NiGHTS, Clockwork Knight 2, Sonic Jam, Mega Man X4), 75 counts a lost sound again,
  62 interprets code in the picture memory (Virtua Cop 2), 63 draws a transparency by character or by dot (Gex), 64 16-bit sprites under a
  640-dot screen and 65 a rotated frame buffer (Sonic Jam); 15, 16 and 21 are out (21 waits for the bus waits);
  the preparation's pad pulses are the title's own `prepare.pad`, which the engine plays since 25be3b4);
* with the adaptations below, each one checked to match exactly once: the build runs headless with our portable tools, in a build folder
  wherever the converter keeps them, and takes its revisions from us instead of from git (a staged copy is not a repository).

A staged copy is named after everything that makes it (`identity()`), so it is made once and shared by the conversions that use it.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

from .paths import ROOT

# The engine's commit our patches apply to.
ENGINE_COMMIT = '25be3b46c9a4c1996131b0d773fa4daa3df7c2ec'
ENGINE_URL = 'https://github.com/mstan/saturnllr.git'
PATCHES = ROOT / 'native' / 'saturn_machine' / 'patches'
# (patch file, the folder of the staged tree it applies to). Upstream: 01 saturnllr#10, 02 saturnllr#11, 03 saturnllr#15, 05 sh2-recomp-core#7.
SERIES = (('01-word-lanes.patch', ''), ('02-sh2-dma.patch', ''), ('03-machine-state.patch', ''), ('04-converter.patch', ''),
          ('05-sh2-core-word-lanes.patch', 'external/sh2-recomp-core'), ('06-boot-video-state.patch', ''), ('07-vdp1-list.patch', ''),
          ('08-scu-bus-wait.patch', ''), ('09-vdp1-late-change.patch', ''),
          ('10-vdp1-time-and-manual-dma.patch', ''), ('11-learn-programs.patch', ''),
          ('12-picture-bands.patch', ''), ('13-longer-evidence.patch', ''),
          ('14-cheaper-episodes.patch', ''), ('17-slice-at-event.patch', ''), ('18-colour-coefficients.patch', ''),
          ('19-native-check.patch', ''), ('20-copies-in-a-row.patch', ''), ('22-linux-fibers.patch', ''),
          ('23-disc-start.patch', ''), ('24-firmware-boot.patch', ''), ('25-scsp-timers.patch', ''), ('26-console-area.patch', ''),
          ('27-dmac-device-refusal.patch', ''),
          ('28-high-resolution.patch', ''), ('29-scsp-zero-source.patch', ''),
          ('30-dmac-16-byte-units.patch', 'external/sh2-recomp-core'), ('31-standby-registers.patch', 'external/sh2-recomp-core'),
          ('32-standby-end.patch', ''), ('33-erase-area.patch', ''), ('34-cell-scroll.patch', ''), ('35-cell-scroll-corrections.patch', ''),
          ('36-sh2-signals.patch', ''), ('37-vdp1-change-of-field.patch', ''), ('38-reserved-reads.patch', ''),
          ('39-external-media.patch', ''), ('40-loop-entries.patch', 'external/sh2-recomp-core'),
          ('41-callers-wait.patch', ''),
          ('42-switch-tables.patch', ''), ('43-put-sectors.patch', ''),
          ('44-two-rotations.patch', ''), ('45-fine-picture.patch', ''),
          ('46-pass-sectors.patch', ''), ('47-vertex-range.patch', ''), ('48-data-seek.patch', ''),
          ('49-old-cache-line.patch', ''), ('50-high-resolution-rules.patch', ''),
          ('51-match-digest.patch', ''), ('52-sound-check.patch', ''),
          ('53-copy-room.patch', ''), ('54-far-sprites.patch', ''),
          ('55-cached-wait.patch', ''), ('56-own-words.patch', ''),
          ('57-byte-accesses.patch', ''),
          ('58-address-mirrors.patch', ''),
          ('59-start-stacks.patch', ''),
          ('60-rom-writes.patch', ''),
          ('61-lost-sound-processor.patch', ''),
          ('62-vdp2-memory-code.patch', ''),
          ('63-special-colour-calculation.patch', ''),
          ('64-word-sprites-high-resolution.patch', ''),
          ('65-rotated-frame-buffer.patch', ''),
          ('66-own-words-by-line.patch', ''),
          ('67-sound-started-again.patch', ''),
          ('68-pads-after-the-blank.patch', ''),
          ('69-noise-voices.patch', ''),
          ('70-silent-voices.patch', ''),
          ('71-line-windows.patch', ''),
          ('72-sprite-layer-window.patch', ''),
          ('73-line-colour-by-dot.patch', ''),
          ('74-screens-without-room.patch', ''),
          ('75-lost-sound-counted.patch', ''),
          ('76-dsp-next-address.patch', ''),
          ('77-light-gun.patch', ''))
# The patches that change only how a finished picture is made or shown, or the released game's native code (the preparation runs the engine's
# other processor model): what a preparation run captures does not depend on them.
PRESENTATION = ('12-picture-bands.patch', '14-cheaper-episodes.patch', '17-slice-at-event.patch', '18-colour-coefficients.patch',
                '19-native-check.patch', '22-linux-fibers.patch', '34-cell-scroll.patch', '35-cell-scroll-corrections.patch',
                '36-sh2-signals.patch', '39-external-media.patch', '40-loop-entries.patch', '41-callers-wait.patch',
                '42-switch-tables.patch', '44-two-rotations.patch', '45-fine-picture.patch', '49-old-cache-line.patch',
                '51-match-digest.patch', '52-sound-check.patch', '54-far-sprites.patch',
                '55-cached-wait.patch', '56-own-words.patch',
                '63-special-colour-calculation.patch', '64-word-sprites-high-resolution.patch',
                '66-own-words-by-line.patch', '67-sound-started-again.patch')
MARKER = '.retrorecomp-staged'

# (file of the engine, ((text found exactly once, its replacement), ...))
ADAPTATIONS = (
    ('tools/build_title.py', (
        # Our build folders live in the converter's data folder, which may be on the system drive.
        ("    if args.build.drive.lower() == 'c:':\n        raise ValueError('Build output must stay off the system drive')\n", ''),
        # The revisions come from the converter: a staged copy is not a git repository.
        ("    p.add_argument('--shader-compiler',type=Path)\n",
         "    p.add_argument('--shader-compiler',type=Path)\n"
         "    p.add_argument('--rr-engine-id',default='')\n"
         "    p.add_argument('--rr-core-id',default='')\n"
         "    p.add_argument('--rr-capture-id',default='')\n"
         "    p.add_argument('--rr-configure',action='append',default=[])\n"),
        ("              'engine':subprocess.check_output(['git','-C',str(ENGINE),'rev-parse','HEAD'],text=True).strip()}\n",
         "              'engine':args.rr_capture_id}\n"),
        ("             'core':subprocess.check_output(['git','-C',str(ENGINE/'external/sh2-recomp-core'),\n"
         "                                            'rev-parse','HEAD'],text=True).strip()}\n",
         "             'core':args.rr_core_id}\n"),
        # Our toolchain's own configure values (the static runtime, no link timestamp), and the revisions the title records.
        ("               '-DSATURNLLR_DISC=direct', '-DSATURNLLR_BOOT='+('firmware' if firmware or data.get('boot')=='firmware' else 'direct')]\n",
         "               '-DSATURNLLR_DISC=direct', '-DSATURNLLR_BOOT='+('firmware' if data.get('boot')=='firmware' else 'direct'), *args.rr_configure,\n"
         "               '-DRR_SATURN_engine_COMMIT='+args.rr_engine_id, '-DRR_SATURN_source_COMMIT='+digest(args.title_root/'title.json'),\n"
         "               '-DRR_SATURN_ui_COMMIT=none']\n"),
        # The script runs inside the converter (saturn_script), so it takes the converter's own functions: a large generated module is compiled in
        # pieces, side by side (saturn_split; the title's CMake file adds them to the game), and the sound programs a run went through (saturn_learned).
        ("from title_manifest import load\n",
         "from title_manifest import load, write_header\n"
         "from retrorecomp.saturn_learned import learned_programs\n"
         "from retrorecomp.saturn_script import run_tool\n"
         "from retrorecomp.saturn_split import split_functions\n"),
        # The title's header, which the engine's CMake file had a Python program write: no Python is looked for (a player has none).
        ("    configure=[args.cmake,", "    write_header(data,args.build/'title-data'/'saturn_title_data.h')\n    configure=[args.cmake,"),
        ("    modules=[]\n    evidence=", "    modules=[]\n    parts=[]\n    evidence="),
        ("        modules.append(symbol+'='+output.as_posix())\n",
         "        pieces=split_functions(output,symbol)\n        modules.append(symbol+'='+pieces[0].as_posix())\n"
         "        parts+=[piece.as_posix() for piece in pieces[1:]]\n"),
        ("    function_values={'SATURNLLR_FUNCTION_MODULES':';'.join(modules)}\n",
         "    function_values={'SATURNLLR_FUNCTION_MODULES':';'.join(modules),'RR_SATURN_FUNCTION_PARTS':';'.join(parts)}\n"),
        # The generator's script runs in this process: a packaged converter is not a Python command line.
        ("        command=[sys.executable,'-I',ENGINE/'tools/function-inputs.py',", "        command=[ENGINE/'tools/function-inputs.py',"),
        # A disc's IP whose code only passes through has no entry to compile: left out, as the build leaves an unused span. So is a piece
        # a learned span cut a module into (`cut`, saturn_title.modules), or a bank of work RAM, that the run entered only by a jump: no observed
        # entry (exit 2). The check run then names its entries and the next pass compiles it (Power Slave's low work RAM).
        ("            run(command)\n            cache.write_text(json.dumps({'key':key,'source':digest(output)},indent=2)+'\\n')\n",
         "            try:\n                run_tool(command)\n            except subprocess.CalledProcessError as error:\n"
         "                if module['source']!='file' and (not (module['source']=='ip' or (error.returncode==2 and (module.get('cut') or module['source'] in ('low_ram','high_ram')))) or module.get('roots')):\n"
         "                    raise\n"
         "                print('Unentered native image:',symbol,flush=True)\n                continue\n"
         "            cache.write_text(json.dumps({'key':key,'source':digest(output)},indent=2)+'\\n')\n"),
        # The game runs headless under our shell: software video, no launcher window (no SDL3, no recomp-ui).
        ("    video=[]\n    if args.profile=='lle':\n", "    video=[]\n    if True:\n"),
        # Our player shell joins only the game itself (RR_SATURN_HOST, the title's CMake file): never the preparation binary.
        ("'-C',generated/'functions.cmake','-DSATURNLLR_PREPARE=OFF',",
         "'-C',generated/'functions.cmake','-DSATURNLLR_PREPARE=ON','-DRR_SATURN_HOST=ON',"),
        ("'-DSATURNLLR_PREPARE=ON','-DSATURNLLR_VIDEO=software','-DSATURNLLR_BUILD_PROFILE=quick',",
         "'-DSATURNLLR_PREPARE=ON','-DSATURNLLR_VIDEO=software','-DSATURNLLR_BUILD_PROFILE=quick','-DRR_SATURN_HOST=OFF',"),
        # Every sound driver and DSP program the run goes through (saturn_learned), in place of the hand-given spans of a title and of the
        # program one game keeps at one place of its sound RAM.
        ("        for path in (trace,sound,scu,low,high,*(p for p,_ in capture_images)):\n",
         "        for path in (trace,sound,scu,low,high,*(p for p,_ in capture_images),*generated.glob('learned-*')):\n"),
        ("                 '--execution-map',trace,", "                 '--learn-programs',generated/'learned','--execution-map',trace,"),
        ("        dsp=generated/'scsp.dsp'\n",
         "        spans,scsp_learned,scu_learned=learned_programs(generated,sound_image)\n"
         "        for number,(address,code) in enumerate(() if preparation['sound_ranges'] else spans):\n"
         "            path=generated/f'learned-span-{number:02d}-{address:08x}.bin'\n"
         "            path.write_bytes(code)\n"
         "            catalogs.append(f'0x{address:x}={path.as_posix()}')\n"
         "        dsp=generated/'scsp.dsp'\n"),
        ("                      SATURNLLR_DSP_PROGRAMS=dsp.as_posix(),SATURNLLR_SCU_DSP_PROGRAMS=scu.as_posix(),\n",
         "                      SATURNLLR_DSP_PROGRAMS=';'.join(p.as_posix() for p in scsp_learned or [dsp]),\n"
         "                      SATURNLLR_SCU_DSP_PROGRAMS=';'.join(p.as_posix() for p in scu_learned or [scu]),\n"),
        # A module may be a file of the disc placed in work RAM (saturn_files): its bytes are in the title's `files` folder. One that does
        # not compile is left out (the adaptation above): the RAM images still cover what the run met there.
        ("        image=generated/(symbol+'-image.bin') if module['source']=='capture' else sources[module['source']]\n",
         "        image=generated/(symbol+'-image.bin') if module['source']=='capture' else args.title_root/'files'/(symbol+'.bin')"
         " if module['source']=='file' else sources[module['source']]\n"),
        # A capture module may be taken from a given field on (`after_field`, 04-converter.patch's --capture-code-image-after): the code a
        # game loads later over an earlier image, or rewrites in place (saturn_title.overlay_modules). Each capture carries its option.
        # An image taken for a span that has grown since (a later pass widens it) is taken again: its name holds no size.
        ("            capture_images.append((path,spec))\n",
         "            if path.exists() and path.stat().st_size!=item['size']:\n                path.unlink()\n"
         "            capture_images.append((path,('--capture-code-image-after',hex(item['after_field'])+':'+spec)"
         " if item.get('after_field') else ('--capture-code-image',spec)))\n"),
        ("    capture_args=[value for _,spec in capture_images for value in ('--capture-code-image',spec)]\n",
         "    capture_args=[value for _,spec in capture_images for value in spec]\n"),
        ("                 *[value for spec in missing for value in ('--capture-code-image',spec)]],\n",
         "                 *[value for spec in missing for value in spec]],\n"),
        # The release run met each of these places before its `after_field`: a run for them alone stops ten seconds after the last one.
        ("    missing=[spec for path,spec in capture_images if not path.exists()]\n    if missing:\n",
         "    missing=[spec for path,spec in capture_images if not path.exists()]\n    if missing:\n"
         "        fields=[item.get('after_field') or preparation['frames'] for item in preparation['function_modules'] if item['source']=='capture']\n"
         "        preparation={**preparation,'frames':min(preparation['frames'],max(fields)+600)}\n"),
    )),
    ('cmake/SaturnTitle.cmake', (
        ('find_package(Python3 REQUIRED COMPONENTS Interpreter)\n', ''),
        ('    execute_process(COMMAND "${Python3_EXECUTABLE}" "${SATURNLLR_ENGINE_ROOT}/tools/title_manifest.py"\n'
         '                    "${T_MANIFEST}" "${header_dir}/saturn_title_data.h"\n'
         '                    COMMAND_ERROR_IS_FATAL ANY)\n',
         '    if(NOT EXISTS "${header_dir}/saturn_title_data.h")\n'
         '        message(FATAL_ERROR "tools/build_title.py writes saturn_title_data.h before it configures")\n'
         '    endif()\n'),
        ('        execute_process(COMMAND git -C "${component_root}" rev-parse HEAD\n'
         '                        OUTPUT_VARIABLE ${component}_commit OUTPUT_STRIP_TRAILING_WHITESPACE\n'
         '                        COMMAND_ERROR_IS_FATAL ANY)\n',
         '        if(DEFINED RR_SATURN_${component}_COMMIT)\n'
         '            set(${component}_commit "${RR_SATURN_${component}_COMMIT}")\n'
         '        else()\n'
         '            execute_process(COMMAND git -C "${component_root}" rev-parse HEAD\n'
         '                            OUTPUT_VARIABLE ${component}_commit OUTPUT_STRIP_TRAILING_WHITESPACE\n'
         '                            COMMAND_ERROR_IS_FATAL ANY)\n'
         '        endif()\n'),
    )),
)


# The licence files of the parts compiled into a game, read from the staged engine at its pinned revision (the full terms go into the
# game's notices; none is copied into this repository). Globs below the staged tree, in this order; a pattern that finds nothing is an
# error, so that a moved file never drops a notice silently.
LICENCE_FILES = ('LICENSE', 'LICENSING.md', 'THIRD_PARTY_NOTICES.md', 'external/sh2-recomp-core/LICENSE', 'external/sh2-recomp-core/LICENSE-SCOPE.md',
                 'external/m68k-recomp-core/LICENSE', 'external/m68k-recomp-core/LICENSE-SCOPE.md', 'external/m68k-recomp-core/LICENSES/*',
                 'external/shared-cores/*/LICENSE', 'external/shared-cores/*/LICENSE-SCOPE.md', 'external/shared-cores/*/[Ll][Ii][Cc][Ee][Nn][Ss][Ee][Ss]/*',
                 'external/musashi/readme.txt')
# Submodules the game does not build (the engine's own window links the audio core; our host kit replaces that window): no notice of theirs.
NOT_BUILT = ('external/shared-cores/recomp-audio-core/',)


def licence_texts(staged: Path) -> list[tuple[str, str]]:
    """(title, text) of each licence file of the staged engine, for `notices.notice_text(extra=...)`."""
    out = []
    for pattern in LICENCE_FILES:
        found = sorted(path for path in staged.glob(pattern)
                       if path.is_file() and not path.relative_to(staged).as_posix().startswith(NOT_BUILT))
        if not found:
            raise EngineError(f'The staged Saturn engine has no {pattern}: its notices cannot be written.')
        out += [(f'Sega Saturn engine: {path.relative_to(staged).as_posix()}', path.read_text(encoding='utf-8', errors='replace'))
                for path in found]
    return out


class EngineError(RuntimeError):
    """The engine cannot be staged (no checkout, a patch or an adaptation that does not apply)."""


def checkout() -> Path:
    """The engine's checkout: `.deps/saturnllr`, or the one RETRO_RECOMP_SATURN_ENGINE names (used as it is, never fetched)."""
    return Path(os.environ.get('RETRO_RECOMP_SATURN_ENGINE') or ROOT / '.deps' / 'saturnllr')


def fetch(emit=print) -> Path:
    """The checkout at the pin, cloned or moved to it with its submodules; an override is taken as it is."""
    path = checkout()
    if os.environ.get('RETRO_RECOMP_SATURN_ENGINE'):
        return path
    from .core import follow_pin, run, serialized_setup

    def get():
        (ROOT / '.deps').mkdir(exist_ok=True)
        log = ROOT / '.deps' / 'setup.log'
        follow_pin(path, ENGINE_URL, ENGINE_COMMIT, log, emit)
        run(['git', '-C', path, 'submodule', 'update', '--init', '--recursive'], log=log)

    serialized_setup(get)()
    return path


def identity(patches: Path = PATCHES, *, commit: str = ENGINE_COMMIT, series=SERIES, adaptations=ADAPTATIONS) -> str:
    """Everything that makes a staged copy: the commit, each patch, each adaptation."""
    digest = hashlib.sha256(b'rr-saturn-engine-2\0' + commit.encode())
    for name, folder in series:
        digest.update(f'\0{name}\0{folder}\0'.encode())
        digest.update((patches / name).read_bytes())
    digest.update(repr(adaptations).encode())
    return digest.hexdigest()


def capture_identity() -> str:
    """What a preparation run depends on: the engine without the `PRESENTATION` patches. A capture costs a game's whole preparation, and
    the title build keeps it as long as this stays the same."""
    return identity(series=tuple(row for row in SERIES if row[0] not in PRESENTATION))


def adapt(text: str, replacements, name: str) -> str:
    for old, new in replacements:
        found = text.count(old)
        if found != 1:
            raise EngineError(f'{name}: an adaptation found {found} times instead of once: {old.splitlines()[0][:80]!r}')
        text = text.replace(old, new)
    return text


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(['git', '-c', 'core.autocrlf=false', '-C', str(repo), *args], check=True, capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0).stdout


def export(repo: Path, commit: str, target: Path) -> None:
    """The tree of `commit` (and of every submodule at the commit it records) into `target`."""
    with tarfile.open(fileobj=io.BytesIO(_git(repo, 'archive', '--format=tar', commit))) as archive:
        archive.extractall(target, filter='data')
    for line in _git(repo, 'ls-tree', '-r', commit).decode('utf-8').splitlines():
        meta, path = line.split('\t', 1)
        mode, kind, sha = meta.split()
        if kind == 'commit':
            export(repo / path, sha, target / path)


def _apply(target: Path, patch: Path, folder: str, commit: str = ENGINE_COMMIT) -> None:
    # With autocrlf (usual on Windows) git would write CR LF into the files it patches, and a patch made from those applies on no other system.
    command = ['git', '-c', 'core.autocrlf=false', 'apply', '--whitespace=nowarn', *(['--directory=' + folder] if folder else []), str(patch)]
    # Below a git repository (a data folder in a clone of ours) git would take the paths for that repository's, and skip every one without a word.
    alone = {**os.environ, 'GIT_CEILING_DIRECTORIES': str(target.resolve().parent)}
    done = subprocess.run(command, cwd=target, env=alone, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if done.returncode:
        raise EngineError(f'{patch.name} does not apply to the engine at {commit[:8]}: {done.stderr.strip()[:400]}')


def stage(cache: Path, source: Path | None = None, patches: Path = PATCHES, *, commit: str = ENGINE_COMMIT, series=SERIES,
          adaptations=ADAPTATIONS) -> Path:
    """The staged engine of this identity under `cache`, made once."""
    key = identity(patches, commit=commit, series=series, adaptations=adaptations)
    target = cache / f'saturn-engine-{key[:16]}'
    if (target / MARKER).is_file() and (target / MARKER).read_text(encoding='ascii').strip() == key:
        return target
    source = source or fetch()
    if not (source / '.git').exists():
        raise EngineError(f'The Sega Saturn engine checkout is not at {source} (RETRO_RECOMP_SATURN_ENGINE names another).')
    work = cache / f'saturn-engine-{key[:16]}.partial'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    export(source, commit, work)
    for name, folder in series:
        _apply(work, patches / name, folder, commit)
    for name, replacements in adaptations:
        path = work / name
        path.write_text(adapt(path.read_text(encoding='utf-8'), replacements, name), encoding='utf-8', newline='\n')
    (work / MARKER).write_text(key + '\n', encoding='ascii')
    shutil.rmtree(target, ignore_errors=True)
    work.rename(target)
    return target
