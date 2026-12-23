"""flag_compare.py <out.json>  (cwd: a converter tree): every compiler-shaping command and variable, per toolchain. Runs nothing."""
import json, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, os.getcwd())
os.environ['RETRO_RECOMP_TESTING'] = '1'
from retrorecomp import anvil, core, platforms, psxr_engine, scummvm_build, toolchain
VARS = ('CC', 'CXX', 'CFLAGS', 'CXXFLAGS', 'LDFLAGS', 'CMAKE_GENERATOR', 'PATH')
found = {}

def record(label):
    rows = []
    def took(command, *a, **k):
        command = [str(part) for part in command]
        rows.append({'argv': command, 'env': {name: os.environ.get(name) for name in VARS}})
        if 'rcs' in command:
            Path(command[2]).write_bytes(b'')
    with tempfile.TemporaryDirectory(dir='.build') as folder:
        folder = Path(folder)
        fake = folder / 'mad'; fake.mkdir(); (fake / 'mad.h').write_text('x')
        with patch.object(core, 'run', took), patch.object(scummvm_build, '_run', took), patch.object(core, 'sdl_install_current', return_value=False), \
             patch.object(scummvm_build, 'build_root', return_value=folder), patch.object(scummvm_build, 'patched_libmad', return_value=fake), \
             patch.object(scummvm_build, '_fetch_libmad', return_value=fake), patch.object(scummvm_build, '_rewrite_mad_header', lambda text: text), \
             patch.object(psxr_engine, 'cache', return_value=folder):
            (folder / 'install').mkdir()
            cmake, generator = core.toolchain()
            core.ensure_sdl(cmake, generator, Path('.deps/SDL').absolute(), folder / 'install', folder / 'log', lambda text: None)
            took(['cmake_target_args', *platforms.cmake_target_args()])
            took(['psxr', *psxr_engine.cmake_values(folder)])
            took(['scummvm', *scummvm_build._anvil_arguments(), scummvm_build._linux_linker_flags('-Lx')])
            scummvm_build._build_xiph('ogg', fake, folder / 'prefix', [], folder / 'log')
            scummvm_build._build_libmad(folder / 'prefix', folder / 'log', lambda text: None)
        rows.append({'sdl_key': platforms.sdl_install_key(), 'sdl_folder': str(platforms._sdl_folder('install')), 'describe': toolchain.describe(), 'suffix': toolchain.suffix()})
    found[label] = json.loads(json.dumps(rows).replace(folder.name, 'TMP'))

Path('.build').mkdir(exist_ok=True)
if os.name == 'nt':
    record('windows llvm')
    with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}), patch.object(toolchain, 'visual_studio', return_value=(Path('C:/vs/cmake.exe'), 'Visual Studio 17 2022')):
        record('windows msvc')
else:
    with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'system'}):
        record('linux system')
        with patch.dict(os.environ, {'CC': 'gcc-14', 'CXX': 'g++-14'}):
            record('linux system, the player names gcc-14')
    with patch.object(anvil, 'installed', return_value=True), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'anvil'}):
        record('linux retro-anvil')
Path(sys.argv[1]).write_text(json.dumps(found, indent=1, sort_keys=True), encoding='utf-8')
print({label: sum('argv' in row for row in rows) for label, rows in found.items()})
