"""Retro-Anvil (retrorecomp/anvil.py): the Linux kit's selection and CMake arguments, the prebuilt SDL2, the batch's shared
pieces. No download, no compiler: fake kits in a scratch folder."""
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from retrorecomp import anvil, platforms, toolchain


def fake_linux_kit(folder: Path, **overrides) -> Path:
    for name in anvil.LINUX_PROGRAMS:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b'#!/bin/sh\n')
    manifest = {'kit': anvil.KIT, 'glibc': anvil.GLIBC, 'zig': anvil.ZIG_VERSION, **overrides}
    (folder / anvil.MANIFEST).write_text(json.dumps(manifest), encoding='utf-8')
    return folder


def fake_sdl(folder: Path, key: str) -> Path:
    (folder / 'lib').mkdir(parents=True, exist_ok=True)
    (folder / 'lib/libSDL2.a').write_bytes(b'!<arch>\n')
    (folder / 'include/SDL2').mkdir(parents=True, exist_ok=True)
    (folder / 'include/SDL2/SDL.h').write_text('/* SDL */\n', encoding='utf-8')
    (folder / anvil.SDL_MANIFEST).write_text(json.dumps({'sdl_install_key': key}), encoding='utf-8')
    return folder


class Scratch(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tools = Path(self.directory.name) / 'tools'
        for patcher in (patch.object(toolchain, 'tools_directory', return_value=self.tools),
                        patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')}, clear=False)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ('RETRO_RECOMP_TOOLCHAIN', 'ZIG_GLOBAL_CACHE_DIR', anvil.SYSTEM_GIT_VARIABLE):
            os.environ.pop(name, None)


class LinuxKitTests(Scratch):
    def test_installed_only_when_this_kit_is_complete(self):
        self.assertFalse(anvil.installed())
        fake_linux_kit(anvil.kit_directory(), glibc='2.17')
        self.assertFalse(anvil.installed())                     # another glibc: another kit
        fake_linux_kit(anvil.kit_directory())
        self.assertTrue(anvil.installed())
        (anvil.kit_directory() / 'sdl/lib/libSDL2.a').unlink()
        self.assertFalse(anvil.installed())

    def test_the_kit_comes_first_and_the_system_only_when_asked_or_when_it_is_missing(self):
        self.assertEqual(toolchain.select_linux().kind, toolchain.NATIVE)
        with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'anvil'}):
            with self.assertRaises(toolchain.ToolchainError):
                toolchain.select_linux()
        fake_linux_kit(anvil.kit_directory())
        chosen = toolchain.select_linux()
        self.assertEqual((chosen.kind, chosen.generator, chosen.cmake), (toolchain.ANVIL, 'Ninja', anvil.cmake()))
        entries = os.environ['PATH'].split(os.pathsep)
        self.assertEqual(entries[:2], [str(anvil.bin_directory()), str(anvil.kit_directory() / anvil.GIT_FRONT)])
        self.assertTrue((anvil.kit_directory() / anvil.GIT_FRONT / 'git').read_text(encoding='utf-8').startswith('#!/bin/sh'))
        self.assertEqual(os.environ['ZIG_GLOBAL_CACHE_DIR'], str(anvil.kit_directory() / 'zig-cache'))
        self.assertIn(anvil.PROGRAM_VARIABLE, os.environ)
        toolchain.select_linux()
        self.assertEqual(os.environ['PATH'].split(os.pathsep).count(str(anvil.bin_directory())), 1)
        with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'system'}):
            self.assertEqual(toolchain.select_linux().kind, toolchain.NATIVE)

    def test_the_system_s_tools_go_on_with_the_folders_the_kit_fetched(self):
        """A player's Nintendo 64 (31 December 2026): the kit had fetched the sources, then the system's git was asked about them."""
        from retrorecomp import anvil_git
        root = Path(self.directory.name) / 'app'
        with patch('retrorecomp.paths.ROOT', root), patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'system'}):
            before = os.environ['PATH']
            toolchain.select_linux()
            self.assertEqual(os.environ['PATH'], before, 'nothing of the kit where it fetched nothing')
            (root / '.deps/core/.git').mkdir(parents=True)
            (root / '.deps/core/.git' / anvil_git.STATE).write_text('{}', encoding='utf-8')
            self.assertEqual(toolchain.select_linux().kind, toolchain.NATIVE)
            entries = os.environ['PATH'].split(os.pathsep)
            self.assertEqual(entries[0], str(anvil.kit_directory() / anvil.GIT_FRONT))
            self.assertNotIn(str(anvil.bin_directory()), entries)               # the compiler stays the player's
            self.assertNotIn('ZIG_GLOBAL_CACHE_DIR', os.environ)
            self.assertIn(anvil.PROGRAM_VARIABLE, os.environ)
            toolchain.select_linux()
            self.assertEqual(os.environ['PATH'].split(os.pathsep).count(entries[0]), 1)

    def test_cmake_names_every_tool_of_the_kit(self):
        arguments = anvil.cmake_arguments()
        for name, program in (('CMAKE_C_COMPILER', 'cc'), ('CMAKE_CXX_COMPILER', 'c++'), ('CMAKE_AR', 'ar'),
                              ('CMAKE_RANLIB', 'ranlib'), ('CMAKE_STRIP', 'strip'), ('CMAKE_MAKE_PROGRAM', 'ninja')):
            self.assertIn(f'-D{name}={(anvil.bin_directory() / program).as_posix()}', arguments)
        self.assertIn('-DCMAKE_EXE_LINKER_FLAGS=-Wl,--strip-all', arguments)
        self.assertIn(f'-DCMAKE_C_COMPILER_AR={(anvil.bin_directory() / "ar").as_posix()}', arguments)      # LTO archives
        described = anvil.describe()
        self.assertEqual((described['glibc'], described['compiler']), (anvil.GLIBC, f'zig {anvil.ZIG_VERSION}'))

    def test_the_kits_files_come_from_the_kits_own_repository_one_release_per_version(self):
        import re
        pattern = re.compile(r'^https://github\.com/ArthurReboulSalze/RetroRecomp-anvil/releases/download/anvil-(\d+)/'
                             r'(retro-anvil-(\d+)-linux-x86_64\.tar\.xz|retro-anvil-sdl-(\d+)-windows-x86_64\.zip)$')
        for asset in (anvil.LINUX_ASSET, anvil.WINDOWS_SDL_ASSET):
            found = pattern.match(anvil.RELEASE_URL + asset)
            self.assertIsNotNone(found, asset)
            numbers = {int(number) for number in found.groups()[::2] + found.groups()[3:] if number and number.isdigit()}
            self.assertEqual(numbers, {anvil.KIT}, asset)                 # the release, the file and the kit say one version
        for digest, size in ((anvil.LINUX_SHA256, anvil.LINUX_BYTES), (anvil.WINDOWS_SDL_SHA256, anvil.WINDOWS_SDL_BYTES)):
            self.assertTrue(digest == '' or (re.fullmatch(r'[0-9a-f]{64}', digest) and size > 0))

    def test_the_glibc_and_cpu_aim_stay_portable(self):
        self.assertEqual(anvil.ZIG_TARGET, 'x86_64-linux-gnu.2.28')
        self.assertEqual(anvil.ZIG_CPU, 'baseline')

    def test_the_git_front_script_hands_over_to_the_converter(self):
        script = anvil.GIT_FRONT_SCRIPT
        self.assertIn('_anvil-git "$@"', script)
        self.assertIn('"$RETRO_RECOMP_ANVIL_PROGRAM"', script)
        self.assertNotIn('\r', script)


@unittest.skipUnless(os.name == 'nt', 'the Windows branch of toolchain.identity reads os.name')
class WindowsIdentityTests(unittest.TestCase):
    def test_the_identity_is_the_next_build_s_even_before_the_tools_are_there(self):
        with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': ''}), \
                patch.object(toolchain, 'portable_installed', return_value=False):
            self.assertEqual(toolchain.active(), toolchain.MSVC)            # nothing installed yet
            self.assertEqual(toolchain.identity(), toolchain.LLVM)          # but llvm-mingw builds the next game
        with patch.dict(os.environ, {'RETRO_RECOMP_TOOLCHAIN': 'msvc'}):
            self.assertEqual(toolchain.identity(), toolchain.MSVC)


@unittest.skipIf(os.name == 'nt', 'the Linux branches of toolchain read os.name')
class LinuxToolchainTests(Scratch):
    def test_configure_arguments_suffix_and_receipt(self):
        self.assertNotIn('-DCMAKE_C_COMPILER', ' '.join(toolchain.cmake_arguments()))
        self.assertEqual(toolchain.suffix(), '')
        fake_linux_kit(anvil.kit_directory())
        arguments = toolchain.cmake_arguments()
        self.assertEqual(arguments[:2], ['-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_INSTALL_LIBDIR=lib'])
        self.assertIn(f'-DCMAKE_C_COMPILER={(anvil.bin_directory() / "cc").as_posix()}', arguments)
        self.assertEqual(toolchain.suffix(), '-anvil')
        self.assertEqual(toolchain.describe()['kind'], toolchain.ANVIL)

    def test_a_folder_of_the_kits_compiler_is_discarded_for_the_systems(self):
        build = Path(self.directory.name) / 'build'
        build.mkdir()
        (build / 'CMakeCache.txt').write_text(
            f'CMAKE_C_COMPILER:FILEPATH={(anvil.bin_directory() / "cc").as_posix()}\n'
            'CMAKE_GENERATOR:INTERNAL=Ninja\n', encoding='utf-8')
        toolchain.reset_incompatible_cache(['cmake', '-S', '.', '-B', str(build), '-G', 'Ninja'])
        self.assertFalse(build.exists())


class PrebuiltSdlTests(Scratch):
    def test_placed_only_for_its_own_key_with_the_marker_last(self):
        source = fake_sdl(Path(self.directory.name) / 'kit-sdl', 'sdl=x;flags=y;toolchain=anvil')
        prefix = Path(self.directory.name) / 'deps/SDL/install-anvil-1234'
        self.assertFalse(anvil.place_sdl(source, prefix, 'sdl=x;flags=OTHER;toolchain=anvil'))
        self.assertFalse(prefix.exists())
        self.assertTrue(anvil.place_sdl(source, prefix, 'sdl=x;flags=y;toolchain=anvil'))
        self.assertEqual((prefix / platforms.SDL_INSTALL_MARKER).read_text(encoding='utf-8'), 'sdl=x;flags=y;toolchain=anvil\n')
        self.assertTrue((prefix / 'lib/libSDL2.a').is_file())
        self.assertFalse(list(prefix.parent.glob('*.anvil-*')))     # no staging folder left

    def test_a_marker_without_its_library_is_not_taken_as_complete(self):
        source = fake_sdl(Path(self.directory.name) / 'kit-sdl', 'sdl=x;flags=y;toolchain=anvil')
        prefix = Path(self.directory.name) / 'deps/SDL-installs/install-anvil-1234'
        prefix.mkdir(parents=True)
        (prefix / platforms.SDL_INSTALL_MARKER).write_text('sdl=x;flags=y;toolchain=anvil\n', encoding='utf-8')   # damaged
        self.assertTrue(anvil.place_sdl(source, prefix, 'sdl=x;flags=y;toolchain=anvil'))
        self.assertTrue((prefix / 'lib/libSDL2.a').is_file())

    def test_sdl_install_puts_the_prebuilt_one_in_place_for_the_active_toolchain(self):
        deps = Path(self.directory.name) / 'root'
        with patch('retrorecomp.paths.ROOT', deps), patch.object(toolchain, 'active', return_value=toolchain.LLVM), \
                patch.object(toolchain, 'suffix', return_value='-llvm'):
            fake_sdl(anvil.windows_sdl_directory(), platforms.sdl_install_key())
            prefix = platforms.sdl_install()
            self.assertTrue(platforms.sdl_install_current(prefix))
            self.assertTrue(prefix.is_relative_to(deps / '.deps/SDL-installs'))
            # Never inside the source checkout's folder: core.follow_pin must still be able to clone SDL there.
            self.assertFalse((deps / '.deps/SDL').exists())
        with patch('retrorecomp.paths.ROOT', deps / 'other'), patch.object(toolchain, 'active', return_value=toolchain.MSVC):
            self.assertFalse(platforms.sdl_install_current(platforms.sdl_install()))   # Visual Studio: none prebuilt


    def test_the_switch_restores_the_old_path_and_a_status_query_never_downloads(self):
        """RETRO_RECOMP_PREBUILT_SDL=0: SDL is configured and compiled as before Retro-Anvil (the exact path it replaces)."""
        deps = Path(self.directory.name) / 'root'
        with patch('retrorecomp.paths.ROOT', deps), patch.object(toolchain, 'active', return_value=toolchain.LLVM), \
                patch.object(toolchain, 'suffix', return_value='-llvm'):
            fake_sdl(anvil.windows_sdl_directory(), platforms.sdl_install_key())
            with patch.dict(os.environ, {anvil.PREBUILT_SDL_VARIABLE: '0'}):
                self.assertFalse(platforms.sdl_install_current(platforms.sdl_install()))
            shutil.rmtree(anvil.windows_sdl_directory())
            from retrorecomp.ui_bridge_extras import shared_sdl_ready
            with patch.object(anvil, '_fetch_windows_sdl_once', return_value=None) as fetched:
                self.assertFalse(shared_sdl_ready())
                fetched.assert_not_called()
                shared_sdl_ready(fetch=True)
                fetched.assert_called_once()


class KitInstallTests(Scratch):
    def test_a_wait_for_another_install_is_said_and_an_hour_ends_it_clearly(self):
        from retrorecomp import updater
        from retrorecomp.library import entry_lock
        steps = []
        self.tools.mkdir(parents=True)
        with entry_lock(self.tools / 'retro-anvil-install'), patch.object(updater, 'KIT_LOCK_SECONDS', 0.2), \
                patch.object(updater, '_install_anvil_now') as installed:
            with self.assertRaises(updater.ToolInstallError) as waited:
                updater.install_anvil(lambda *arguments: None, lambda key, **values: steps.append(key))
        self.assertEqual(steps, ['tools_step_waiting'])
        self.assertIn('another install of the kit has been running', str(waited.exception))
        installed.assert_not_called()

    def test_two_installs_at_once_download_once_and_never_break_the_kit(self):
        """Two processes install together (two command lines, the window and a command line): the lock beside the kit makes the
        second wait, then find the first one's kit; nothing is deleted or moved into it."""
        import subprocess
        import sys
        child = r"""
import json, os, sys, time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[3])
from retrorecomp import anvil, toolchain, updater
tools, log = Path(sys.argv[1]), Path(sys.argv[2])
def note(text):                       # one file per process: two appends at once can lose a line on Windows
    with (log / f'{os.getpid()}.txt').open('a', encoding='utf-8') as out:
        out.write(f'{os.getpid()} {text}\n')
def archive(temp, *arguments, **options):
    note('download'); time.sleep(1.5); return Path(temp) / 'kit.tar.xz'
def unpack(archive, staged, step=None, total=0):
    for name in anvil.LINUX_PROGRAMS:
        (staged / name).parent.mkdir(parents=True, exist_ok=True); (staged / name).write_bytes(b'#!/bin/sh')
    (staged / anvil.MANIFEST).write_text(json.dumps({'kit': anvil.KIT, 'glibc': anvil.GLIBC, 'zig': anvil.ZIG_VERSION}))
with patch.object(toolchain, 'tools_directory', return_value=tools), patch.object(updater, '_kit_archive', side_effect=archive), \
        patch.object(updater, 'unpack_kit', side_effect=unpack), patch.object(updater, '_verify_linux_kit'), \
        patch.object(updater, 'install_object_store'), patch.object(updater, 'use_installed_tools'):
    note('ready')                                     # both processes start the install together
    while len(list(log.glob('*.txt'))) < 2:
        time.sleep(0.02)
    updater.install_anvil(lambda *arguments: None)
note('installed ' + str(anvil.installed(tools / f'retro-anvil-{anvil.KIT}')))
"""
        log = Path(self.directory.name) / 'log'
        log.mkdir()
        root = str(Path(__file__).resolve().parents[1])
        environment = {**os.environ, 'RETRO_RECOMP_DATA_DIR': str(Path(self.directory.name) / 'datas')}
        runs = [subprocess.Popen([sys.executable, '-B', '-c', child, str(self.tools), str(log), root], env=environment,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(2)]
        outputs = [run.communicate(timeout=120)[0] for run in runs]
        self.assertEqual([run.returncode for run in runs], [0, 0], outputs)
        lines = [line for path in log.glob('*.txt') for line in path.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(sum(line.endswith(' download') for line in lines), 1, lines)
        self.assertEqual(sum(line.endswith(' installed True') for line in lines), 2, lines)
        self.assertTrue(anvil.installed(self.tools / f'retro-anvil-{anvil.KIT}'))
        self.assertFalse((self.tools / f'retro-anvil-{anvil.KIT}' / 'kit').exists())      # never moved into the first kit

    def test_a_hard_link_loses_the_top_folder_too(self):
        import io
        import tarfile
        from retrorecomp import updater
        archive = Path(self.directory.name) / 'kit.tar.xz'
        with tarfile.open(archive, 'w:xz') as made:
            for name, kind in (('retro-anvil-1', tarfile.DIRTYPE), ('retro-anvil-1/bin', tarfile.DIRTYPE)):
                info = tarfile.TarInfo(name)
                info.type, info.mode = kind, 0o755
                made.addfile(info)
            info = tarfile.TarInfo('retro-anvil-1/bin/zig')
            info.size, info.mode = 4, 0o755
            made.addfile(info, io.BytesIO(b'zig\n'))
            link = tarfile.TarInfo('retro-anvil-1/bin/cc-link')
            link.type, link.linkname = tarfile.LNKTYPE, 'retro-anvil-1/bin/zig'
            made.addfile(link)
        staged = Path(self.directory.name) / 'staged'
        updater.unpack_kit(archive, staged)
        self.assertEqual((staged / 'bin/cc-link').read_bytes(), b'zig\n')
        self.assertEqual((staged / 'bin/zig').read_bytes(), b'zig\n')

    def test_the_kit_download_is_tried_again_but_never_a_wrong_size(self):
        import urllib.error
        from retrorecomp import updater
        calls = []

        def flaky(url, destination, progress, *, limit, label):
            calls.append(url)
            if len(calls) < 3:
                raise updater.ToolInstallError('refused') from urllib.error.URLError('reset')

        with patch.object(updater, '_download', side_effect=flaky), patch('time.sleep'):
            updater._download_retried('u', Path('x'), None, limit=1, label='kit')
        self.assertEqual(len(calls), 3)
        with patch.object(updater, '_download', side_effect=updater.ToolInstallError('kit: unexpected download size.')) as one, \
                patch('time.sleep'):
            with self.assertRaises(updater.ToolInstallError):
                updater._download_retried('u', Path('x'), None, limit=1, label='kit')
        self.assertEqual(one.call_count, 1)

    def test_without_the_kit_the_missing_packages_are_still_offered(self):
        """The kit cannot be fetched and the system lacks packages: the apt or dnf route of before the kit runs."""
        from types import SimpleNamespace
        from retrorecomp import updater
        from retrorecomp.ui_bridge_extras import ExtrasServices
        logged = []
        bridge = SimpleNamespace(channel=SimpleNamespace(event=lambda *a, **k: None), tr=lambda key, **values: key,
                                 log=logged.append, log_tr=lambda key, **values: logged.append(key), refresh_first_use=lambda: None, tools_running=False)
        with patch('os.name', 'posix'), \
                patch.object(updater, 'install_anvil', side_effect=updater.ToolInstallError('offline')), \
                patch.object(updater, 'system_build_tools_missing', return_value={'packages': ['cmake']}), \
                patch.object(updater, 'install_linux_packages') as packages, \
                patch('retrorecomp.core.dependencies_ready', return_value=True):
            answer = ExtrasServices.op_tools_install(bridge, {'anvil': True})
        packages.assert_called_once()
        self.assertEqual(packages.call_args.args[0], ['cmake'])
        self.assertEqual(answer, {'ok': True})
        self.assertIn('anvil_fallback_system', logged)


class InstallProgressTests(Scratch):
    """What the window (its progress strip) is told while the build tools come: a first step at once, the download's bytes,
    then unpacking with its bytes, checking, a new try, the system's tools; the prebuilt SDL2's download on Windows."""

    def bridge(self):
        from types import SimpleNamespace
        self.events = []
        return SimpleNamespace(channel=SimpleNamespace(event=lambda name, **fields: self.events.append((name, fields))),
                               tr=lambda key, **values: key, log=lambda text: None, log_tr=lambda key, **values: None,
                               refresh_first_use=lambda: None, tools_running=False)

    def test_the_first_step_comes_at_once_then_every_step_of_the_kit(self):
        from retrorecomp import updater
        from retrorecomp.ui_bridge_extras import ExtrasServices
        bridge, seen_before = self.bridge(), []

        def install(progress, step):
            seen_before.extend(self.events)
            progress('Retro-Anvil', 50, 100)
            step('tools_step_unpack', name='Retro-Anvil', done=5, total=10)
            step('tools_step_check', name='Retro-Anvil')

        with patch('os.name', 'posix'), patch.object(updater, 'install_anvil', side_effect=install), \
                patch('retrorecomp.core.dependencies_ready', return_value=True):
            self.assertEqual(ExtrasServices.op_tools_install(bridge, {'anvil': True}), {'ok': True})
        self.assertEqual(seen_before, [('tools_progress', {'step': 'tools_step_preparing'})])
        fields = [fields for name, fields in self.events if name == 'tools_progress']
        self.assertIn({'label': 'Retro-Anvil', 'done': 50, 'total': 100}, fields)
        self.assertIn({'step': 'tools_step_unpack', 'done': 5, 'total': 10}, fields)
        self.assertIn({'step': 'tools_step_check'}, fields)

    def test_the_fallback_to_the_system_s_tools_is_said(self):
        from retrorecomp import updater
        from retrorecomp.ui_bridge_extras import ExtrasServices
        bridge = self.bridge()
        with patch('os.name', 'posix'), patch.object(updater, 'install_anvil', side_effect=updater.ToolInstallError('offline')), \
                patch.object(updater, 'system_build_tools_missing', return_value={}), \
                patch('retrorecomp.core.dependencies_ready', return_value=True):
            ExtrasServices.op_tools_install(bridge, {'anvil': True})
        self.assertIn(('tools_progress', {'step': 'tools_step_fallback'}), self.events)

    def test_unpacking_counts_the_bytes_and_a_new_try_is_said(self):
        import io
        import tarfile
        import urllib.error
        from retrorecomp import updater
        archive = Path(self.directory.name) / 'kit.tar.xz'
        with tarfile.open(archive, 'w:xz') as made:
            for index in range(3):
                info = tarfile.TarInfo(f'retro-anvil-1/bin/f{index}')
                info.size = 1000
                made.addfile(info, io.BytesIO(bytes(1000)))
        steps = []
        updater.unpack_kit(archive, Path(self.directory.name) / 'staged', lambda key, **values: steps.append((key, values)), 3000)
        self.assertEqual(steps[0][0], 'tools_step_unpack')
        self.assertEqual(steps[0][1]['total'], 3000)
        self.assertLessEqual(steps[-1][1]['done'], 3000)
        tries = []

        def flaky(url, destination, progress, *, limit, label):
            if len(tries) < 2:
                raise updater.ToolInstallError('refused') from urllib.error.URLError('reset')

        with patch.object(updater, '_download', side_effect=flaky), patch('time.sleep'):
            updater._download_retried('u', Path('x'), None, limit=1, label='Retro-Anvil',
                                      step=lambda key, **values: tries.append((key, values)))
        self.assertEqual(tries, [('tools_step_retry', {'name': 'Retro-Anvil', 'attempt': 2, 'attempts': 3}),
                                 ('tools_step_retry', {'name': 'Retro-Anvil', 'attempt': 3, 'attempts': 3})])
        import errno
        full = OSError(errno.ENOSPC, 'No space left on device')
        tries.clear()

        def no_room(url, destination, progress, *, limit, label):
            raise updater.ToolInstallError('no room') from full

        with patch.object(updater, '_download', side_effect=no_room) as once, patch('time.sleep'):
            with self.assertRaises(updater.ToolInstallError):
                updater._download_retried('u', Path('x'), None, limit=1, label='Retro-Anvil',
                                          step=lambda key, **values: tries.append(key))
        self.assertEqual((once.call_count, tries), (1, []))       # a full disk: no « trying again »

    def test_the_windows_sdl_download_and_its_placing_are_shown(self):
        from retrorecomp.ui_bridge_extras import shared_sdl_ready
        deps = Path(self.directory.name) / 'root'
        progress, steps = (lambda *arguments: None), []
        step = lambda key, **values: steps.append(key)
        with patch('retrorecomp.paths.ROOT', deps), patch.object(toolchain, 'active', return_value=toolchain.LLVM), \
                patch.object(toolchain, 'suffix', return_value='-llvm'):
            source = fake_sdl(Path(self.directory.name) / 'fetched', platforms.sdl_install_key())
            with patch.object(anvil, '_fetch_windows_sdl_once', return_value=source) as fetched:
                self.assertTrue(shared_sdl_ready(fetch=True, progress=progress, step=step))
        self.assertEqual(fetched.call_args.args, (progress, step))
        self.assertEqual(steps, ['tools_step_place_sdl'])


def tiny_elf(versions) -> bytes:
    """A 64-bit ELF with a string table and a .gnu.version_r naming `versions` of libc.so.6 (no code: the reader needs none)."""
    import struct
    strings = b'\0libc.so.6\0' + b''.join(name.encode() + b'\0' for name in versions)
    names, position = [], len(b'\0libc.so.6\0')
    for name in versions:
        names.append(position)
        position += len(name) + 1
    need = struct.pack('<HHIII', 1, len(versions), 1, 16, 0)
    for index, name in enumerate(names):
        need += struct.pack('<IHHII', 0, 0, 2 + index, name, 16 if index < len(names) - 1 else 0)
    header_size = 64
    strings_at = header_size
    need_at = strings_at + len(strings)
    sections_at = need_at + len(need)
    sections = struct.pack('<IIQQQQIIQQ', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    sections += struct.pack('<IIQQQQIIQQ', 0, 3, 0, 0, strings_at, len(strings), 0, 0, 1, 0)
    sections += struct.pack('<IIQQQQIIQQ', 0, anvil.VERNEED, 0, 0, need_at, len(need), 1, 1, 8, 0)
    header = (b'\x7fELF\x02\x01\x01' + bytes(9) + struct.pack('<HHIQQQIHHHHHH', 2, 62, 1, 0, 0, sections_at, 0, 64, 56, 0, 64, 3, 0))
    return header + strings + need + sections


class GlibcCeilingTests(Scratch):
    def write(self, name, data):
        path = Path(self.directory.name) / name
        path.write_bytes(data)
        return path

    def test_the_highest_glibc_version_a_program_needs(self):
        self.assertEqual(anvil.glibc_needed(self.write('a', tiny_elf(['GLIBC_2.2.5', 'GLIBC_2.28', 'GLIBC_2.17']))), (2, 28))
        self.assertEqual(anvil.glibc_needed(self.write('b', tiny_elf(['GLIBC_2.38', 'GLIBC_2.2.5']))), (2, 38))
        self.assertIsNone(anvil.glibc_needed(self.write('c', b'MZ not an elf')))
        self.assertIsNone(anvil.glibc_needed(self.write('d', b'\x7fELF' + bytes(10))))
        self.assertIsNone(anvil.glibc_needed(self.write('e', b'\x7fELF')))
        self.assertIsNone(anvil.glibc_needed(self.write('f', b'')))

    def test_a_kit_build_above_the_ceiling_is_never_published(self):
        newer = self.write('game', tiny_elf(['GLIBC_2.34']))
        with patch.object(toolchain, 'active', return_value=toolchain.ANVIL):
            with self.assertRaises(RuntimeError) as caught:
                anvil.check_glibc_ceiling(newer)
            self.assertIn('2.34', str(caught.exception))
            anvil.check_glibc_ceiling(self.write('ok', tiny_elf(['GLIBC_2.28'])))
        with patch.object(toolchain, 'active', return_value=toolchain.NATIVE):
            anvil.check_glibc_ceiling(newer)                # the system's gcc builds for its own system

    def test_only_the_batch_starts_a_machine_s_conversion(self):
        """So every published game passes check_glibc_ceiling (batch._convert_one): a machine's convert, which may publish
        by itself (converter_publishes), is called from the batch only, which then passes publish_result=False."""
        import re
        root = Path(__file__).resolve().parents[1]
        # `core_converter` (machine_cores.converter) gives the machine's convert, or the one of the core the player chose.
        call = re.compile(r'\b(?:system|profile|get_profile\([^)]*\))\.convert\(|\bcore_converter\([^)]*\)\(')
        callers = sorted(path.relative_to(root).as_posix() for path in [root / 'RetroRecomp.py', *(root / 'retrorecomp').rglob('*.py')]
                         if call.search(path.read_text(encoding='utf-8')))
        self.assertEqual(callers, ['retrorecomp/batch.py'])
        from retrorecomp.systems.registry import all_profiles
        publishing = sorted(profile.id for profile in all_profiles() if profile.converter_publishes)
        self.assertEqual(publishing, ['gg', 'sms'])
        text = (root / 'retrorecomp/batch.py').read_text(encoding='utf-8')
        self.assertIn("if system.converter_publishes:\n            settings['publish_result'] = False", text)

    def test_scummvm_takes_the_kit_flags_on_linux(self):
        from retrorecomp import scummvm_build
        with patch.object(toolchain, 'active', return_value=toolchain.ANVIL):
            arguments = scummvm_build._anvil_arguments()
            self.assertIn(f'-DCMAKE_C_COMPILER={(anvil.bin_directory() / "cc").as_posix()}', arguments)
            self.assertFalse([word for word in arguments if word.startswith('-DCMAKE_EXE_LINKER_FLAGS=')])
            self.assertEqual(scummvm_build._linux_linker_flags('-L/x/lib'), f'{anvil.LINKER_FLAGS} -L/x/lib')
        with patch.object(toolchain, 'active', return_value=toolchain.NATIVE):
            self.assertEqual(scummvm_build._anvil_arguments(), [])
            self.assertEqual(scummvm_build._linux_linker_flags(''), '')


class PlaceFolderTests(Scratch):
    """anvil.place_folder: the one rule of every tools folder (kit, Windows tools and SDL2, ccache, MinGit, SDL2 installs)."""

    def folder(self, name, done=True):
        path = Path(self.directory.name) / name
        (path / 'bin').mkdir(parents=True)
        (path / 'bin' / 'tool').write_bytes(name.encode())
        if done:
            (path / 'done').write_text('1', encoding='utf-8')
        return path

    def test_a_complete_folder_is_kept_and_an_unfinished_one_replaced(self):
        complete = lambda folder: (folder / 'done').is_file()
        target = Path(self.directory.name) / 'target'
        self.folder('target', done=False)
        self.assertTrue(anvil.place_folder(self.folder('one'), target, complete))
        self.assertEqual((target / 'bin' / 'tool').read_bytes(), b'one')
        self.assertFalse(anvil.place_folder(self.folder('two'), target, complete))
        self.assertEqual((target / 'bin' / 'tool').read_bytes(), b'one')              # kept
        self.assertFalse((Path(self.directory.name) / 'two').exists())                # the staged copy removed
        self.assertEqual(sorted(p.name for p in Path(self.directory.name).iterdir() if p.name != 'tools'),
                         [anvil.PLACING_LOCK, 'target'])                              # nothing left aside

    def test_a_rename_held_by_an_antivirus_is_tried_again_and_a_failure_puts_the_old_folder_back(self):
        complete = lambda folder: (folder / 'done').is_file()
        target = self.folder('target', done=False)
        staged = self.folder('one')
        real, refused = Path.rename, []

        def held(path, destination):
            if path == staged:
                refused.append(path)
                raise PermissionError(13, 'in use')               # winerror None: as on Linux; Windows gives 5 or 32
            return real(path, destination)

        with patch.object(Path, 'rename', held), patch.object(anvil, 'RENAME_SECONDS', 0.3):
            with self.assertRaises(PermissionError):
                anvil.place_folder(staged, target, complete)
        self.assertGreater(len(refused), 1)                            # tried again before giving up
        self.assertEqual((target / 'bin' / 'tool').read_bytes(), b'target')     # the folder that was there is back
        self.assertFalse(list(Path(self.directory.name).glob('target.old-*')))
        flaky = iter([PermissionError(13, 'in use'), PermissionError(13, 'in use')])

        def briefly(path, destination):
            if path == staged:
                failure = next(flaky, None)
                if failure:
                    raise failure
            return real(path, destination)

        with patch.object(Path, 'rename', briefly), patch.object(anvil, 'RENAME_SECONDS', 5):
            self.assertTrue(anvil.place_folder(staged, target, complete))
        self.assertEqual((target / 'bin' / 'tool').read_bytes(), b'one')

    def test_an_aside_folder_a_stopped_process_left_is_removed(self):
        target = self.folder('target', done=False)
        stale = self.folder('target.old-424242-7', done=False)
        with patch('retrorecomp.platforms._process_running', return_value=False):
            anvil.place_folder(self.folder('one'), target, lambda folder: (folder / 'done').is_file())
        self.assertFalse(stale.exists())

    def test_two_processes_place_at_once_one_wins_and_nothing_is_nested(self):
        import subprocess
        import sys
        child = r"""
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from retrorecomp import anvil
base, name = Path(sys.argv[1]), sys.argv[2]
staged = base / name
(staged / 'bin').mkdir(parents=True)
(staged / 'bin' / 'tool').write_bytes(name.encode())
(staged / 'done').write_text('1')
(base / f'ready-{name}').write_text('1')
while len(list(base.glob('ready-*'))) < 2:
    time.sleep(0.01)
print(anvil.place_folder(staged, base / 'target', lambda folder: (folder / 'done').is_file()))
"""
        base = Path(self.directory.name) / 'race'
        base.mkdir()
        root = str(Path(__file__).resolve().parents[1])
        environment = {**os.environ, 'RETRO_RECOMP_DATA_DIR': str(Path(self.directory.name) / 'datas')}
        runs = [subprocess.Popen([sys.executable, '-B', '-c', child, str(base), name, root], env=environment,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for name in ('a', 'b')]
        outputs = [run.communicate(timeout=120)[0].strip() for run in runs]
        self.assertEqual(sorted(outputs), ['False', 'True'], outputs)
        target = base / 'target'
        self.assertIn((target / 'bin' / 'tool').read_bytes(), (b'a', b'b'))
        self.assertFalse((target / 'a').exists() or (target / 'b').exists())        # never moved into the other's folder
        self.assertFalse([p.name for p in base.iterdir() if p.name in ('a', 'b') or '.old-' in p.name])


class BatchSharedPiecesTests(unittest.TestCase):
    def items(self, *systems):
        from retrorecomp.batch import BatchItem
        return [BatchItem(Path(f'g{i}'), f'g{i}', system) for i, system in enumerate(systems)]

    def test_the_z80_chain_only_for_a_game_that_needs_it(self):
        from retrorecomp.batch import _wants_z80_chain
        for system in ('sms', 'gg', 'sg1000', 'coleco', 'msx', 'msx2', 'zxs', 'cpc', 'gb', 'gbc'):
            self.assertTrue(_wants_z80_chain(self.items(system), [0]), system)
        for system in ('gba', 'psx', 'md', 'snes', 'nes', 'n64', 'amiga'):
            self.assertFalse(_wants_z80_chain(self.items(system), [0]), system)
        self.assertTrue(_wants_z80_chain(self.items('gba', 'sms'), [0, 1]))
        self.assertTrue(_wants_z80_chain(self.items('gba'), []))          # nothing queued: as before

    def test_a_batch_without_z80_game_prepares_sdl_alone(self):
        from retrorecomp import batch
        with patch.object(batch, '_prepare_shared') as full, patch.object(batch, '_prepare_sdl') as sdl, \
                patch.object(batch, '_convert_one', side_effect=RuntimeError('stop here')):
            try:
                with tempfile.TemporaryDirectory() as output:             # never an « out » folder in the checkout
                    batch.convert_batch(self.items('gba'), Path(output), prepare_shared=True, emit=lambda text: None)
            except Exception:
                pass
        full.assert_not_called()
        sdl.assert_called_once()


if __name__ == '__main__':
    unittest.main()
