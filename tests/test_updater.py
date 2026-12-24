"""The converter updater downloads and replaces one verified executable."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import os
import subprocess
import sys

from retrorecomp.updater import (Update, UpdateConnectionError, UpdateServiceError,
                               _install_files, apply_update, check_for_update,
                               discard_update, finish_update, parse_version, prepare_update, select_update,
                               version_sort_key)
from retrorecomp.updater import _wait_for_process


from retrorecomp.gui_common import update_error_text

class VersionOrderTests(unittest.TestCase):
    def test_versions_compare_as_numbers_and_unknown_ones_come_last(self):
        shuffled = ["1.10.0", "1.6.4", "", "1.9.1", "dev build", "1.8.0", None, "v1.10.0"]
        ordered = sorted(shuffled, key=version_sort_key)
        self.assertEqual([v for v in ordered if parse_version(v)], ["1.6.4", "1.8.0", "1.9.1", "1.10.0", "v1.10.0"])
        self.assertEqual(sorted(("1.6.4", "1.10.0", "1.8.0"), key=version_sort_key), ["1.6.4", "1.8.0", "1.10.0"])
        self.assertEqual([parse_version(v) for v in ordered[-3:]], [None, None, None])
        self.assertEqual(version_sort_key("x"), version_sort_key("x"))
        for text in ("1.7", "1.7.9.1", "1.7.70000", "x.y.z", 7, b"1.2.3"):
            self.assertIsNone(parse_version(text), text)


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.exe = self.root / "Retro-Recomp.exe"
        self.exe.write_bytes(b"MZold converter")

    def _prepare(self, data=b"MZnew converter", stopped=None):
        update = Update("0.14.2", "https://github.com/example/Retro-Recomp.exe",
                        "https://github.com/example/tag", hashlib.sha256(data).hexdigest(), len(data))
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=lambda *a, **k: self._response(data)):
            return prepare_update(update, self.exe, stopped)

    def test_an_update_folder_left_by_a_killed_converter_goes_after_a_day(self):
        import os, time
        from retrorecomp.updater import UPDATE_PREFIX, clean_leftovers
        old, new, other = (self.root / name for name in (UPDATE_PREFIX + 'old', UPDATE_PREFIX + 'new', 'Games'))
        for folder in (old, new, other):
            (folder / 'files').mkdir(parents=True)
        (old / 'files/Retro-Recomp.exe').write_bytes(b'MZ')
        os.utime(old, (time.time() - 90000,) * 2)
        self.assertEqual(clean_leftovers(self.exe), 1)
        self.assertEqual([folder.exists() for folder in (old, new, other)], [False, True, True])

    def test_the_folder_of_the_update_that_has_just_ended_goes_once_its_helper_has_closed(self):
        # 14 December 2026: the helper of 1.12.1 closes a second after the new converter has started, and kept its folder a day
        from unittest import mock
        from retrorecomp import updater
        ended, busy = (self.root / (updater.UPDATE_PREFIX + name) for name in ('ended', 'busy'))
        for folder in (ended, busy):
            folder.mkdir()
            (folder / 'updater-helper.exe').write_bytes(b'MZ')
        (busy / 'job.json').write_text('{}', encoding='utf-8')
        real, calls = updater._remove_job_dir, []

        def closing(folder, target):
            calls.append(folder)
            if len(calls) < 3:
                raise PermissionError('still running')
            real(folder, target)
        with mock.patch.object(updater, '_remove_job_dir', closing), mock.patch.object(updater.time, 'sleep'):
            self.assertEqual(updater.clean_leftovers(self.exe), 1)
        self.assertEqual((ended.exists(), busy.exists(), len(calls)), (False, True, 3))
        with mock.patch.object(updater, '_remove_job_dir', side_effect=PermissionError):
            ended.mkdir()
            (ended / 'updater-helper.exe').write_bytes(b'MZ')
            self.assertEqual(updater.clean_leftovers(self.exe, patience=0), 0)

    def test_a_download_stopped_by_the_closing_window_leaves_nothing(self):
        with self.assertRaises(InterruptedError):
            self._prepare(stopped=lambda: True)
        self.assertEqual(list(self.root.iterdir()), [self.exe])
        self.assertEqual(self.exe.read_bytes(), b"MZold converter")

    def test_selects_newest_executable_and_ignores_drafts_and_zips(self):
        def release(version, name="Retro-Recomp.exe", draft=False):
            return {"tag_name": version, "draft": draft, "prerelease": True,
                    "assets": [{"name": name, "state": "uploaded", "size": 25,
                                "digest": "sha256:" + "a" * 64}]}
        releases = [release("v0.14.2"), release("v0.14.3", draft=True),
                    release("v0.15.0", name="RetroRecomp-v0.15.0-windows-x64.zip")]
        update = select_update(releases, current="0.14.1", target='windows-x86_64')
        self.assertEqual(update.version, "0.14.2")
        self.assertTrue(update.url.endswith("/Retro-Recomp.exe"))
        self.assertIsNone(select_update(releases, current="0.14.2", target='windows-x86_64'))

    def test_a_labelled_build_is_offered_its_own_versions_release(self):
        # A 1.15.0 beta (label « beta ») is older than the 1.15.0 release; an unlabelled 1.15.0 is not.
        def release(version):
            return {"tag_name": version, "draft": False, "assets": [{"name": "Retro-Recomp.exe", "state": "uploaded",
                                                                     "size": 25, "digest": "sha256:" + "a" * 64}]}
        releases = [release("v1.15.0"), release("v1.12.1")]
        self.assertEqual(select_update(releases, current="1.15.0", target='windows-x86_64', label="beta").version, "1.15.0")
        self.assertIsNone(select_update(releases, current="1.15.0", target='windows-x86_64', label=""))
        self.assertIsNone(select_update([release("v1.12.1")], current="1.15.0", target='windows-x86_64', label="beta"))

    def test_betas_are_offered_to_the_players_who_ask_for_them_only(self):
        def release(tag):
            return {"tag_name": tag, "draft": False, "prerelease": '-' in tag, "body": f"- What {tag} changes.",
                    "assets": [{"name": "Retro-Recomp.exe", "state": "uploaded", "size": 25, "digest": "sha256:" + "a" * 64}]}

        def offered(tags, current, label="", beta=True):
            update = select_update([release(tag) for tag in tags], current=current, target='windows-x86_64', label=label, beta=beta)
            return update and update.version
        betas = ["v1.15.0", "v1.15.1-beta.1", "v1.15.1-beta.2", "v1.15.1-beta.10"]
        self.assertIsNone(offered(betas, "1.15.0", beta=False))                     # off, the default: no beta
        self.assertEqual(offered(betas, "1.15.0"), "1.15.1-beta.10")                # the newest, numbers read as numbers
        self.assertIsNone(offered(betas, "1.15.1", "beta.10"))                      # installed: nothing above it
        self.assertEqual(offered(betas, "1.15.1", "beta"), "1.15.1-beta.10")        # « beta » alone is the first
        self.assertEqual(offered([*betas, "v1.15.1"], "1.15.1", "beta.10"), "1.15.1")       # then its release, channel on
        self.assertEqual(offered([*betas, "v1.15.1"], "1.15.1", "beta.10", beta=False), "1.15.1")   # or off
        self.assertIsNone(offered(betas, "1.15.1", "beta.2", beta=False))           # left the betas: it waits, never goes back
        self.assertIsNone(offered(betas, "1.15.1"))                                 # the release is above its betas
        self.assertIsNone(offered(["v1.16.0-rc1", "v1.16.0-", "v1.16.0-beta.0", "1.16.0-beta.1"], "1.15.0"))
        update = select_update([release(tag) for tag in betas], current="1.15.0", target='windows-x86_64', label="", beta=True)
        self.assertTrue(update.url.endswith("/download/v1.15.1-beta.10/Retro-Recomp.exe"))
        self.assertIn("What v1.15.1-beta.2 changes", update.notes)

    def test_offer_carries_the_published_notes_of_every_skipped_version(self):
        def release(version, body, asset=True):
            return {"tag_name": version, "draft": False, "body": body,
                    "assets": [{"name": "Retro-Recomp.exe", "state": "uploaded", "size": 25,
                                "digest": "sha256:" + "b" * 64}] if asset else []}
        releases = [release("v0.14.1", "# RetroRecomp v0.14.1 — old\n\n- **Old.** Installed already."),
                    release("v0.14.2", "# RetroRecomp v0.14.2 — fixes\n\n- **Fix one.** A long line\n  wrapped by hand, with `code` and a [link](https://x).\n- Second.\n\n---\n"),
                    release("v0.14.3", "# RetroRecomp v0.14.3 — latest\n\n- **New.** Newest first.", asset=False),
                    release("v0.15.0", "Future notes", asset=False)]
        releases[3]["draft"] = True
        update = select_update(releases, current="0.14.1", target='windows-x86_64')
        self.assertEqual(update.version, "0.14.2")
        # 0.14.3 has notes but no converter yet: only versions up to the offer.
        self.assertIn("RetroRecomp v0.14.2 — fixes", update.notes)
        self.assertNotIn("0.14.3", update.notes)
        self.assertNotIn("Installed already", update.notes)
        self.assertNotIn("Future", update.notes)
        self.assertIn("• Fix one. A long line wrapped by hand, with code and a link.", update.notes)
        self.assertNotIn("**", update.notes)
        self.assertNotIn("---", update.notes)
        self.assertEqual(Update("1.0.0", "u", "p", "d", 1).notes, "")

    @staticmethod
    def _response(data):
        response = io.BytesIO(data)
        response.headers = {'Content-Length': str(len(data))}
        return response

    def test_build_tools_portable_git_is_pinned_and_checked(self):
        import zipfile
        from retrorecomp import updater
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, 'w') as archive:
            archive.writestr('cmd/git.exe', b'MZ git')
        data = payload.getvalue()
        seen = []
        with patch.object(updater, 'tools_directory', return_value=self.root / 'tools'), \
                patch('retrorecomp.updater.urllib.request.urlopen', side_effect=lambda *a, **k: self._response(data)), \
                patch.object(updater, 'MINGIT_SHA256', hashlib.sha256(data).hexdigest()):
            updater.install_git(lambda label, done, total: seen.append(done))
        self.assertEqual((self.root / 'tools/mingit/cmd/git.exe').read_bytes(), b'MZ git')
        self.assertEqual(seen[-1], len(data))
        with patch.object(updater, 'tools_directory', return_value=self.root / 'other'), \
                patch('retrorecomp.updater.urllib.request.urlopen', side_effect=lambda *a, **k: self._response(data)):
            with self.assertRaises(updater.ToolInstallError):
                updater.install_git(lambda *args: None)
        self.assertFalse((self.root / 'other/mingit').exists())

    def test_the_tools_downloads_are_tried_again(self):
        from retrorecomp import updater
        for install in (updater.install_git, updater.install_toolchain):
            with self.subTest(install=install.__name__), patch.object(updater, 'tools_directory', return_value=self.root / 'tools'), \
                    patch('retrorecomp.updater.urllib.request.urlopen', side_effect=ConnectionResetError('cut')) as opened, patch('time.sleep'):
                with self.assertRaises(updater.ToolInstallError):
                    install(lambda *args: None)
                self.assertEqual(opened.call_count, 3)

    def _toolchain_archives(self):
        import zipfile
        def archive(files):
            payload = io.BytesIO()
            with zipfile.ZipFile(payload, 'w') as package:
                for name, content in files.items():
                    package.writestr(name, content)
            return payload.getvalue()
        return {
            'cmake': archive({'cmake-9.9.9-windows-x86_64/bin/cmake.exe': b'MZ cmake',
                              'cmake-9.9.9-windows-x86_64/bin/cmake-gui.exe': b'MZ gui',
                              'cmake-9.9.9-windows-x86_64/doc/manual.html': b'doc',
                              'cmake-9.9.9-windows-x86_64/share/cmake-9.9/Help/page.rst': b'help',
                              'cmake-9.9.9-windows-x86_64/share/cmake-9.9/Modules/A.cmake': b'module'}),
            'ninja': archive({'ninja.exe': b'MZ ninja'}),
            'llvm-mingw': archive({'llvm-mingw-1-ucrt-x86_64/bin/clang.exe': b'MZ clang',
                                   'llvm-mingw-1-ucrt-x86_64/bin/ld.lld.exe': b'MZ lld',
                                   'llvm-mingw-1-ucrt-x86_64/bin/lldb.exe': b'MZ lldb',
                                   'llvm-mingw-1-ucrt-x86_64/bin/libpython3.14.dll': b'py',
                                   'llvm-mingw-1-ucrt-x86_64/i686-w64-mingw32/lib/a.a': b'32',
                                   'llvm-mingw-1-ucrt-x86_64/python/x.py': b'py',
                                   'llvm-mingw-1-ucrt-x86_64/x86_64-w64-mingw32/lib/a.a': b'64',
                                   'llvm-mingw-1-ucrt-x86_64/lib/clang/23/lib/linux/asan.a': b'linux',
                                   'llvm-mingw-1-ucrt-x86_64/lib/clang/23/lib/windows/rt.a': b'windows'}),
        }

    def test_build_tools_portable_compiler_is_pinned_checked_and_pruned(self):
        from retrorecomp import updater, toolchain
        archives = self._toolchain_archives()
        urls = {toolchain.CMAKE_URL: archives['cmake'], toolchain.NINJA_URL: archives['ninja'],
                toolchain.LLVM_MINGW_URL: archives['llvm-mingw']}
        def opener(request, *args, **kwargs):
            return self._response(urls[request.full_url])
        seen = []
        tools = self.root / 'tools'
        with patch.object(toolchain, 'tools_directory', return_value=tools), \
                patch('retrorecomp.updater.urllib.request.urlopen', side_effect=opener), \
                patch.object(toolchain, 'CMAKE_SHA256', hashlib.sha256(archives['cmake']).hexdigest()), \
                patch.object(toolchain, 'CMAKE_BYTES', len(archives['cmake'])), \
                patch.object(toolchain, 'NINJA_SHA256', hashlib.sha256(archives['ninja']).hexdigest()), \
                patch.object(toolchain, 'NINJA_BYTES', len(archives['ninja'])), \
                patch.object(toolchain, 'LLVM_MINGW_SHA256', hashlib.sha256(archives['llvm-mingw']).hexdigest()), \
                patch.object(toolchain, 'LLVM_MINGW_BYTES', len(archives['llvm-mingw'])), \
                patch.object(updater, '_verify_toolchain') as verify:
            updater.install_toolchain(lambda label, done, total: seen.append(label))
            installed = toolchain.portable_installed()
        verify.assert_called_once()
        self.assertTrue(installed)
        self.assertEqual({'CMake', 'Ninja', 'LLVM-MinGW'}, set(seen))
        self.assertEqual((tools / 'llvm-mingw/bin/clang.exe').read_bytes(), b'MZ clang')
        self.assertEqual((tools / 'cmake/bin/cmake.exe').read_bytes(), b'MZ cmake')
        self.assertEqual((tools / 'ninja/ninja.exe').read_bytes(), b'MZ ninja')
        self.assertTrue((tools / 'llvm-mingw/lib/clang/23/lib/windows/rt.a').is_file())
        self.assertTrue((tools / 'cmake/share/cmake-9.9/Modules/A.cmake').is_file())
        for pruned in ('llvm-mingw/bin/lldb.exe', 'llvm-mingw/bin/libpython3.14.dll', 'llvm-mingw/i686-w64-mingw32',
                       'llvm-mingw/python', 'llvm-mingw/lib/clang/23/lib/linux', 'cmake/bin/cmake-gui.exe',
                       'cmake/doc', 'cmake/share/cmake-9.9/Help'):
            self.assertFalse((tools / pruned).exists(), pruned)
        self.assertEqual(json.loads((tools / 'ninja' / toolchain.STAMP).read_text())['version'], toolchain.NINJA_VERSION)

    def test_build_tools_portable_compiler_rejects_a_bad_checksum_and_installs_nothing(self):
        from retrorecomp import updater, toolchain
        archives = self._toolchain_archives()
        tools = self.root / 'tools'
        with patch.object(toolchain, 'tools_directory', return_value=tools), \
                patch('retrorecomp.updater.urllib.request.urlopen',
                      side_effect=lambda *a, **k: self._response(archives['cmake'])), \
                patch.object(toolchain, 'CMAKE_BYTES', len(archives['cmake'])):
            with self.assertRaises(updater.ToolInstallError):
                updater.install_toolchain(lambda *args: None)
            self.assertFalse(toolchain.portable_installed())
        self.assertFalse((tools / 'cmake').exists())
        self.assertFalse((tools / 'llvm-mingw').exists())

    def test_build_tools_unsafe_archive_member_is_refused(self):
        import zipfile
        from retrorecomp import updater
        archive = self.root / 'evil.zip'
        with zipfile.ZipFile(archive, 'w') as package:
            package.writestr('top/ok.txt', b'ok')
            package.writestr('top/../../escape.txt', b'bad')
        with self.assertRaises(updater.ToolInstallError):
            updater._unpack(archive, self.root / 'out', lambda name: True, 'Test')
        self.assertFalse((self.root / 'escape.txt').exists())

    def test_build_tools_linux_progress_from_apt_status(self):
        from retrorecomp import updater
        lines = ['dlstatus:1:12.5:Retrieving file 1\n', 'pmstatus:cmake:60.0:Installing cmake\n', 'noise\n']
        process = unittest.mock.Mock()
        process.stdout = iter(lines)
        process.wait.return_value = 0
        seen = []
        with patch('retrorecomp.updater.linux_family', return_value='debian'), \
                patch('retrorecomp.updater.shutil.which', return_value='/usr/bin/pkexec'), \
                patch('retrorecomp.updater._linux_missing_packages', return_value=[]), \
                patch('retrorecomp.updater.subprocess.Popen', return_value=process) as popen:
            updater.install_linux_packages(['cmake'], lambda label, done, total: seen.append((label, done, total)))
        self.assertEqual(seen, [('Download', 125, 1000), ('Install', 600, 1000)])
        command = popen.call_args.args[0]
        self.assertEqual(command[:2], ['pkexec', 'apt-get'])
        self.assertIn('--no-install-recommends', command)
        self.assertEqual(command[-1], 'cmake')

    def test_release_notes_are_bounded_plain_text(self):
        from retrorecomp.updater import release_notes
        self.assertEqual(release_notes(None), "")
        self.assertEqual(release_notes("   \n"), "")
        text = release_notes("- " + "x" * 50 + "\n" * 2 + "- " + "y" * 50, limit=60)
        self.assertLessEqual(len(text), 62)
        self.assertTrue(text.endswith("…"))


    def test_verified_update_stages_only_executable_beside_converter(self):
        job_dir, token = self._prepare()
        self.assertEqual((job_dir / "files/Retro-Recomp.exe").read_bytes(), b"MZnew converter")
        self.assertEqual((job_dir / "updater-helper.exe").read_bytes(), b"MZold converter")
        self.assertEqual(json.loads((job_dir / "job.json").read_text())["token"], token)
        self.assertEqual(self.exe.read_bytes(), b"MZold converter")
        self.assertEqual(set(path.name for path in (job_dir / "files").iterdir()),
                         {"Retro-Recomp.exe"})
        discard_update(job_dir, self.exe)
        self.assertFalse(job_dir.exists())

    def test_bad_download_or_non_exe_leaves_old_converter_untouched(self):
        data = b"MZnew converter"
        update = Update("0.14.2", "https://github.com/example/Retro-Recomp.exe", "page",
                        "0" * 64, len(data))
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=lambda *a, **k: self._response(data)):
            with self.assertRaisesRegex(ValueError, "checksum"):
                prepare_update(update, self.exe)
        with self.assertRaisesRegex(ValueError, "Windows executable"):
            self._prepare(b"invalid")
        self.assertEqual(list(self.root.iterdir()), [self.exe])

    def test_install_failure_restores_old_converter(self):
        job_dir, _ = self._prepare()
        files = json.loads((job_dir / "job.json").read_text())["files"]
        real_replace = __import__("os").replace

        def fail_exe(source, target):
            if source == job_dir / "files/Retro-Recomp.exe":
                raise OSError("installation interrupted")
            return real_replace(source, target)

        with patch("retrorecomp.updater.os.replace", side_effect=fail_exe):
            with self.assertRaisesRegex(OSError, "installation interrupted"):
                _install_files(job_dir, self.exe, files)
        self.assertEqual(self.exe.read_bytes(), b"MZold converter")

    def test_successful_install_preserves_games_and_settings(self):
        game = self.root / "Games/Master System/Example.exe"
        game.parent.mkdir(parents=True)
        game.write_bytes(b"saved game")
        settings = self.root / "datas/Retro-Recomp.json"
        settings.parent.mkdir()
        settings.write_bytes(b"saved settings")
        job_dir, _ = self._prepare()
        files = json.loads((job_dir / "job.json").read_text())["files"]
        _install_files(job_dir, self.exe, files)
        self.assertEqual(self.exe.read_bytes(), b"MZnew converter")
        self.assertEqual((job_dir / "backup/Retro-Recomp.exe").read_bytes(), b"MZold converter")
        self.assertEqual(game.read_bytes(), b"saved game")
        self.assertEqual(settings.read_bytes(), b"saved settings")

    def test_restart_failure_rolls_back_to_old_converter(self):
        job_dir, token = self._prepare()
        with patch("retrorecomp.updater._wait_for_process"), \
             patch("retrorecomp.updater.subprocess.Popen", side_effect=OSError("restart failed")):
            self.assertEqual(apply_update(job_dir, token), 1)
        self.assertEqual(self.exe.read_bytes(), b"MZold converter")
        self.assertIn("restart failed", (job_dir / "job.json").read_text())

    def test_detached_helper_restarts_and_new_app_cleans_stage(self):
        job_dir, token = self._prepare()
        with patch("retrorecomp.updater._wait_for_process") as wait, \
             patch("retrorecomp.updater.subprocess.Popen") as restart:
            self.assertEqual(apply_update(job_dir, token), 0)
            self.assertEqual(self.exe.read_bytes(), b"MZnew converter")
            self.assertEqual(restart.call_args.args[0][1:3],
                             ["_finish-update", str(job_dir)])
            self.assertIsNone(finish_update(job_dir, token, 12345))
            self.assertEqual(wait.call_count, 2)
        self.assertFalse(job_dir.exists())

    def test_firewall_block_uses_a_plain_localized_message(self):
        raw = urllib.error.URLError(PermissionError(13, "raw access denied 10013"))
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=raw):
            with self.assertRaises(UpdateConnectionError) as caught:
                check_for_update()
        self.assertIs(caught.exception.__cause__, raw)
        english = update_error_text(caught.exception, "en")
        french = update_error_text(caught.exception, "fr")
        self.assertIn("internet connection or firewall", english)
        self.assertIn("connexion Internet ou ton pare-feu", french)
        self.assertNotIn("10013", english + french)

        update = Update("0.14.3", "https://github.com/example/Retro-Recomp.exe",
                        "page", "0" * 64, 123)
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=raw) as opened, patch('time.sleep'):
            with self.assertRaises(UpdateConnectionError):
                prepare_update(update, self.exe)
        self.assertEqual(opened.call_count, 3)
        # Stopped while it waits to try again: no other try, nothing left.
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=raw) as opened, patch('time.sleep'):
            with self.assertRaises(InterruptedError):
                prepare_update(update, self.exe, lambda: opened.call_count == 1)
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(list(self.root.iterdir()), [self.exe])

    def test_http_service_error_is_not_reported_as_a_firewall_block(self):
        raw = urllib.error.HTTPError("https://github.com/example", 503,
                                     "Service Unavailable", {}, None)
        self.addCleanup(raw.close)
        with patch("retrorecomp.updater.urllib.request.urlopen", side_effect=raw):
            with self.assertRaises(UpdateServiceError) as caught:
                check_for_update()
        english = update_error_text(caught.exception, "en")
        self.assertIn("try again later", english)
        self.assertNotIn("firewall", english)

    def test_connection_failure_while_reading_response_is_friendly(self):
        class BlockedResponse(io.BytesIO):
            def read(self, _size=-1):
                raise PermissionError(13, "raw read access denied")

        with patch("retrorecomp.updater.urllib.request.urlopen", return_value=BlockedResponse()):
            with self.assertRaises(UpdateConnectionError) as caught:
                check_for_update()
        self.assertNotIn("raw read", update_error_text(caught.exception, "en"))


class LinuxUpdaterTests(unittest.TestCase):
    @staticmethod
    def elf(machine=62):
        return b'\x7fELF\x02\x01\x01'+bytes(9)+b'\x03\x00'+machine.to_bytes(2,'little')+b'authored converter'

    def test_selection_keeps_platforms_separate(self):
        def asset(name):
            return dict(name=name,state='uploaded',size=100,digest='sha256:'+'a'*64)
        releases=[dict(tag_name='v1.1.0', assets=[asset('Retro-Recomp.exe'),
                  asset('Retro-Recomp-linux-x86_64'),asset('Retro-Recomp-linux.tar.gz')]),
                  dict(tag_name='v1.2.0',assets=[asset('Retro-Recomp.exe')])]
        linux=select_update(releases,current='1.0.3',target='linux-x86_64')
        self.assertEqual(linux.version,'1.1.0')
        self.assertEqual(linux.target,'linux-x86_64')
        self.assertTrue(linux.url.endswith('/Retro-Recomp-linux-x86_64'))
        self.assertEqual(select_update(releases,current='1.0.3',target='windows-x86_64').version,'1.2.0')
        self.assertIsNone(select_update(releases,current='1.1.0',target='linux-x86_64'))

    def test_linux_elf_install_permissions_and_untouched_user_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); exe=root/'Retro-Recomp'
            exe.write_bytes(self.elf()+b'old');exe.chmod(0o755)
            saved=root/'datas';saved.mkdir();(saved/'cover-sources.json').write_text('private reference')
            raw=self.elf()
            update=Update('1.1.0','https://example.test/update','page',hashlib.sha256(raw).hexdigest(),len(raw),'linux-x86_64')
            with patch('retrorecomp.updater.urllib.request.urlopen',return_value=io.BytesIO(raw)):
                job,token=prepare_update(update,exe)
            self.assertTrue((job/'updater-helper').exists())
            if os.name!='nt':self.assertTrue((job/'files/Retro-Recomp').stat().st_mode & 0o100)
            with patch('retrorecomp.updater._wait_for_process'),patch('retrorecomp.updater.subprocess.Popen'):
                self.assertEqual(apply_update(job,token),0)
                self.assertIsNone(finish_update(job,token,12345))
            self.assertEqual(exe.read_bytes(),raw)
            self.assertFalse(job.exists())
            self.assertEqual((saved/'cover-sources.json').read_text(),'private reference')
            if os.name!='nt':self.assertTrue(exe.stat().st_mode & 0o100)

    def test_a_base_already_beside_the_converter_is_not_downloaded_again_and_progress_counts_what_is(self):
        # 15 December 2026: a player of 1.15.0 waited minutes, without a sign, for the 336 MB base he already had
        import zipfile
        from retrorecomp.updater import BASE_ASSET
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); exe=root/'Retro-Recomp'
            exe.write_bytes(self.elf()+b'old'); exe.chmod(0o755)
            payload=io.BytesIO()
            with zipfile.ZipFile(payload,'w') as archive: archive.writestr('manifest.json','{}')
            base=payload.getvalue(); raw=self.elf()
            update=Update('1.1.0','https://example.test/update','page',hashlib.sha256(raw).hexdigest(),len(raw),'linux-x86_64',
                          base_url='https://example.test/base',base_digest=hashlib.sha256(base).hexdigest(),base_size=len(base))
            def opened(request,*args,**kwargs):
                return io.BytesIO(base if request.full_url.endswith('/base') else raw)
            for beside,expected in ((None,True),(base,False),(base+b'x',True)):
                if beside is None: (root/BASE_ASSET).unlink(missing_ok=True)
                else: (root/BASE_ASSET).write_bytes(beside)
                seen=[]
                with patch('retrorecomp.updater.urllib.request.urlopen',side_effect=opened) as fetch:
                    job,token=prepare_update(update,exe,progress=lambda done,total: seen.append((done,total)))
                self.assertEqual((job/'files'/BASE_ASSET).exists(),expected,beside)
                self.assertEqual(fetch.call_count,2 if expected else 1)
                total=len(raw)+(len(base) if expected else 0)
                self.assertEqual(seen[-1],(total,total))
                self.assertTrue(all(a[0]<=b[0] for a,b in zip(seen,seen[1:])))
                discard_update(job,exe)

    def test_wrong_elf_architecture_does_not_replace_converter(self):
        with tempfile.TemporaryDirectory() as temp:
            exe=Path(temp)/'Retro-Recomp';exe.write_bytes(self.elf())
            raw=self.elf(machine=183)
            update=Update('1.1.0','https://example.test/update','page',hashlib.sha256(raw).hexdigest(),len(raw),'linux-x86_64')
            with patch('retrorecomp.updater.urllib.request.urlopen',return_value=io.BytesIO(raw)):
                with self.assertRaisesRegex(ValueError,'Linux x86-64'):
                    prepare_update(update,exe)
            self.assertEqual(list(Path(temp).iterdir()),[exe])
            self.assertEqual(exe.read_bytes(),self.elf())

    @unittest.skipUnless(sys.platform=='linux','Linux pidfd process wait')
    def test_helper_waits_for_parent_exit(self):
        process=subprocess.Popen([sys.executable,'-c','import time; time.sleep(.4)'])
        try:
            with self.assertRaises(TimeoutError):_wait_for_process(process.pid,timeout_ms=10)
            _wait_for_process(process.pid,timeout_ms=5000)
            self.assertEqual(process.wait(timeout=1),0)
            _wait_for_process(process.pid,timeout_ms=10)
        finally:
            if process.poll() is None:process.kill()
            process.wait()


if __name__ == "__main__":
    unittest.main()


class PinnedDownloadTests(unittest.TestCase):
    """C-BIOS and EmuTOS come from SourceForge, whose mirrors may refuse a request: retried, never a wrong file."""

    def run_with(self, outcomes):
        from retrorecomp import updater
        calls = []

        def fake(url, destination, size, digest, limit, mismatch, stopped=None, progress=None):
            calls.append(url)
            outcome = outcomes[len(calls) - 1]
            if outcome is not None:
                raise outcome
        with patch.object(updater, '_download_verified', fake), patch('time.sleep') as sleep:
            try:
                updater.download_pinned('https://example.invalid/f.zip', Path('f.part'), 1, '0' * 64, 2, 'bad',
                                        wait=3)
                return calls, [c.args[0] for c in sleep.call_args_list], None
            except Exception as exc:  # noqa: BLE001
                return calls, [c.args[0] for c in sleep.call_args_list], exc

    def test_a_refusing_mirror_is_tried_again_waiting_longer(self):
        from retrorecomp.updater import UpdateConnectionError
        calls, waits, error = self.run_with([UpdateConnectionError(), UpdateConnectionError(), None])
        self.assertEqual((len(calls), waits, error), (3, [3, 6], None))

    def test_three_refusals_reach_the_caller(self):
        from retrorecomp.updater import UpdateConnectionError
        calls, waits, error = self.run_with([UpdateConnectionError()] * 3)
        self.assertEqual((len(calls), waits), (3, [3, 6]))
        self.assertIsInstance(error, UpdateConnectionError)

    def test_a_download_cut_off_part_way_is_a_broken_connection(self):
        import http.client
        import io
        import tempfile
        from retrorecomp import updater

        def cut(*_, **__):
            wire = io.BytesIO(b'HTTP/1.1 200 OK\r\nContent-Length: 300\r\n\r\n' + bytes(100))
            response = http.client.HTTPResponse(type('Socket', (), {'makefile': lambda *_: wire})())
            response.begin()
            return response
        with tempfile.TemporaryDirectory() as folder, patch('urllib.request.urlopen', side_effect=cut) as opened, patch('time.sleep'):
            target = Path(folder) / 'f'
            with self.assertRaises(updater.UpdateConnectionError):
                updater.download_pinned('https://example.invalid/f', target, 300, '0' * 64, 400, 'bad')
            self.assertEqual(opened.call_count, 3)
            with self.assertRaises(updater.ToolInstallError):
                updater._download_retried('https://example.invalid/f', target, lambda *_: None, limit=400, label='kit')
            self.assertEqual(opened.call_count, 6)

    def test_a_wrong_file_is_never_fetched_again(self):
        calls, waits, error = self.run_with([ValueError('bad')])
        self.assertEqual((len(calls), waits, str(error)), (1, [], 'bad'))


class LinuxPackageCheckTests(unittest.TestCase):
    """The build packages are checked on Debian and Ubuntu (dpkg-query) and on Fedora and its relatives (rpm), and named for
    the package manager of the distribution. Faked os-release and package tools: nothing is run or installed."""
    FEDORA = 'NAME="Fedora Linux"\nVERSION_ID=45\nID=fedora\n'
    BAZZITE = 'NAME="Bazzite"\nID=bazzite\nID_LIKE="fedora"\nVARIANT_ID=kinoite\n'
    ROCKY = 'ID="rocky"\nID_LIKE="rhel centos fedora"\n'
    UBUNTU = 'NAME="Ubuntu"\nID=ubuntu\nID_LIKE=debian\n'
    MINT = 'ID=linuxmint\nID_LIKE="ubuntu debian"\n'
    ARCH = 'ID=arch\n'

    def test_the_distribution_is_read_from_os_release(self):
        from retrorecomp.updater import linux_family
        with patch('retrorecomp.updater.shutil.which', return_value=None):
            for text, family in ((self.FEDORA, 'fedora'), (self.BAZZITE, 'fedora'), (self.ROCKY, 'fedora'),
                                 (self.UBUNTU, 'debian'), (self.MINT, 'debian'), ('ID=debian\n', 'debian'),
                                 (self.ARCH, None)):
                self.assertEqual(linux_family(text), family, text)

    def test_the_apt_and_dnf_lists_stay_one_to_one(self):
        from retrorecomp.updater import DNF_PACKAGES, LINUX_PACKAGES
        self.assertEqual(len(DNF_PACKAGES), len(set(DNF_PACKAGES)))
        # build-essential is gcc, gcc-c++ and make; every other apt name has one dnf name.
        self.assertEqual(len(DNF_PACKAGES), len(LINUX_PACKAGES) + 2)
        for name in ('gcc', 'gcc-c++', 'make', 'cmake', 'ninja-build', 'pkgconf-pkg-config', 'git', 'curl', 'libX11-devel',
                     'libXScrnSaver-devel', 'wayland-devel', 'pulseaudio-libs-devel', 'systemd-devel', 'mesa-libgbm-devel',
                     'dbus-devel', 'alsa-lib-devel', 'libxkbcommon-devel'):
            self.assertIn(name, DNF_PACKAGES)

    def test_fedora_is_checked_with_rpm_and_names_the_dnf_packages(self):
        from retrorecomp import updater
        installed = [name for name in updater.DNF_PACKAGES if name not in ('cmake', 'libXi-devel', 'dbus-devel')]
        seen = []

        def fake_rpm(command, **options):
            seen.append(command)
            lines = [name if name in installed else f'package {name} is not installed' for name in command[4:]]
            return subprocess.CompletedProcess(command, 1, stdout='\n'.join(lines) + '\n')

        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.shutil.which', side_effect=lambda name: '/usr/bin/' + name), \
                patch('retrorecomp.updater.subprocess.run', side_effect=fake_rpm):
            self.assertEqual(updater._linux_missing_packages(), ['cmake', 'libXi-devel', 'dbus-devel'])
        self.assertEqual(seen[0][:4], ['rpm', '-q', '--qf', '%{NAME}\n'])
        self.assertEqual(tuple(seen[0][4:]), updater.DNF_PACKAGES)
        # Nothing missing, and a system with no rpm: nothing to name.
        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.shutil.which', side_effect=lambda name: '/usr/bin/' + name), \
                patch('retrorecomp.updater.subprocess.run',
                      return_value=subprocess.CompletedProcess([], 0, stdout='\n'.join(updater.DNF_PACKAGES))):
            self.assertEqual(updater._linux_missing_packages(), [])
        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.shutil.which', return_value=None):
            self.assertEqual(updater._linux_missing_packages(), [])

    def test_debian_is_still_checked_with_dpkg_query(self):
        from retrorecomp import updater
        output = ''.join(f'{name} installed\n' for name in updater.LINUX_PACKAGES if name != 'git')
        with patch('retrorecomp.updater.linux_family', return_value='debian'), \
                patch('retrorecomp.updater.shutil.which', side_effect=lambda name: '/usr/bin/' + name), \
                patch('retrorecomp.updater.subprocess.run',
                      return_value=subprocess.CompletedProcess([], 1, stdout=output)) as run:
            self.assertEqual(updater._linux_missing_packages(), ['git'])
        self.assertEqual(run.call_args.args[0][0], 'dpkg-query')

    def test_missing_build_tools_offers_the_packages_of_the_distribution(self):
        from retrorecomp import updater
        with patch('retrorecomp.updater.os.name', 'posix'), patch.object(updater, 'use_installed_tools'), \
                patch('retrorecomp.updater.shutil.which', return_value='/usr/bin/x'), \
                patch.object(updater, '_linux_missing_packages', return_value=['cmake']), \
                patch.object(updater, 'linux_kit_offered', return_value=False):          # without Retro-Anvil, installed or not
            self.assertEqual(updater.missing_build_tools(), {'packages': ['cmake']})

    def test_the_install_command_is_the_one_of_the_family(self):
        from retrorecomp import updater
        self.assertEqual(updater.linux_install_command(['cmake'], 'fedora'),
                         ['dnf', 'install', '-y', '--setopt=install_weak_deps=False', 'cmake'])
        self.assertEqual(updater.linux_install_command(['cmake'], 'debian'),
                         ['apt-get', 'install', '-y', '--no-install-recommends', 'cmake'])
        self.assertEqual(updater.linux_packages('fedora'), updater.DNF_PACKAGES)
        self.assertEqual(updater.linux_packages('debian'), updater.LINUX_PACKAGES)
        with patch('retrorecomp.updater.linux_family', return_value='fedora'):
            hint = updater.linux_install_hint()
        self.assertIn('sudo dnf install -y', hint)
        self.assertIn('pkgconf-pkg-config', hint)
        with patch('retrorecomp.updater.linux_family', return_value=None):
            self.assertEqual(updater.linux_install_hint(), '')

    def test_fedora_installs_through_pkexec_dnf_and_an_image_based_system_is_sent_to_a_toolbox(self):
        from retrorecomp import updater
        seen = []
        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.linux_immutable', return_value=False), \
                patch('retrorecomp.updater.shutil.which', return_value='/usr/bin/pkexec'), \
                patch('retrorecomp.updater._linux_missing_packages', return_value=[]), \
                patch('retrorecomp.updater.subprocess.run',
                      return_value=subprocess.CompletedProcess([], 0)) as run:
            updater.install_linux_packages(['cmake'], lambda *args: seen.append(args))
        self.assertEqual(run.call_args.args[0][:2], ['pkexec', 'dnf'])
        self.assertEqual(run.call_args.args[0][-1], 'cmake')
        self.assertEqual(seen, [('Install', 1000, 1000)])
        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.linux_immutable', return_value=True), \
                patch('retrorecomp.updater.subprocess.run') as run:
            with self.assertRaises(updater.ToolInstallError) as caught:
                updater.install_linux_packages(['cmake'], lambda *args: None)
        self.assertIn('toolbox', str(caught.exception))
        self.assertIn('sudo dnf install', str(caught.exception))
        run.assert_not_called()


class FedoraContainerTests(unittest.TestCase):
    """What a Bazzite player met in a Fedora 45 Distrobox (1.10.0): a library of the window missing from the lists, the OpenGL ES package
    renamed, no pkexec in a container, and the shared pieces prepared again and again because SDL went to lib64."""
    FEDORA45 = 'NAME="Fedora Linux"\nVERSION_ID=45\nID=fedora\n'
    FEDORA43 = 'NAME="Fedora Linux"\nVERSION_ID=43\nID=fedora\n'
    BAZZITE = 'NAME="Bazzite"\nID=bazzite\nID_LIKE="fedora"\nVERSION_ID=45\n'
    ROCKY = 'ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.4"\n'

    def test_every_list_has_what_the_window_loads(self):
        from retrorecomp import updater
        self.assertIn('libxkbcommon-x11-0', updater.LINUX_PACKAGES)
        self.assertIn('libxkbcommon-x11', updater.DNF_PACKAGES)
        for gone in ('fontconfig', 'libxft2', 'libXft'):        # the window of before 1.15.0 (Tk) used them
            self.assertNotIn(gone, (*updater.LINUX_PACKAGES, *updater.DNF_PACKAGES))
        text = (Path(__file__).resolve().parents[1] / 'docs' / 'LINUX.md').read_text(encoding='utf-8')
        command = [line for line in text.splitlines() if line.startswith('sudo dnf install')][0].split()
        for name in updater.DNF_PACKAGES:           # the guide's line is the converter's list, name for name
            self.assertIn(name, command)
        self.assertEqual(len(command) - command.index('install') - 3, len(updater.DNF_PACKAGES))
        self.assertIn('--no-install-recommends libxkbcommon-x11-0', text)

    def test_the_opengl_es_package_follows_the_release(self):
        from retrorecomp import updater
        self.assertEqual(updater.fedora_release(self.FEDORA45), 45)
        self.assertEqual(updater.fedora_release(self.BAZZITE), 45)
        self.assertIsNone(updater.fedora_release(self.ROCKY))
        self.assertNotIn('mesa-libGLES-devel', updater.DNF_PACKAGES)
        for text, wanted in ((self.FEDORA45, 'libglvnd-devel'), (self.BAZZITE, 'libglvnd-devel'),
                             (self.FEDORA43, 'mesa-libGLES-devel'), (self.ROCKY, 'mesa-libGLES-devel')):
            names = updater.dnf_packages(text)
            self.assertIn(wanted, names, text)
            self.assertEqual(len(names), len(updater.DNF_PACKAGES))
            self.assertEqual(('libglvnd-devel' in names) + ('mesa-libGLES-devel' in names), 1)

    def fake_rpm(self, installed):
        def run(command, **options):
            lines = [name if name in installed else f'package {name} is not installed' for name in command[4:]]
            return subprocess.CompletedProcess(command, 1, stdout='\n'.join(lines) + '\n')
        return run

    def test_the_check_tests_the_headers_not_the_package_name(self):
        from retrorecomp import updater
        everything_but = [name for name in updater.DNF_PACKAGES if name != 'libglvnd-devel']
        with tempfile.TemporaryDirectory() as root:
            def missing():
                with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                        patch('retrorecomp.updater.dnf_packages', return_value=updater.DNF_PACKAGES), \
                        patch('retrorecomp.updater.HEADER_DIRECTORIES', (root,)), \
                        patch('retrorecomp.updater.shutil.which', side_effect=lambda name: '/usr/bin/' + name), \
                        patch('retrorecomp.updater.subprocess.run', side_effect=self.fake_rpm(everything_but)):
                    return updater._linux_missing_packages()
            self.assertEqual(missing(), ['libglvnd-devel'])          # no package, no header: it is asked for
            for header in ('GLES2/gl2.h', 'EGL/egl.h'):               # the headers are there, from whichever package
                (Path(root) / header).parent.mkdir(parents=True, exist_ok=True)
                (Path(root) / header).write_text('', encoding='ascii')
            self.assertEqual(missing(), [])

    def test_without_pkexec_the_error_prints_the_command_for_a_terminal(self):
        from retrorecomp import updater
        for family, start in (('fedora', 'sudo dnf install -y'), ('debian', 'sudo apt-get install -y')):
            with patch('retrorecomp.updater.linux_family', return_value=family), \
                    patch('retrorecomp.updater.linux_immutable', return_value=False), \
                    patch('retrorecomp.updater.in_container', return_value=True), \
                    patch('retrorecomp.updater.shutil.which', return_value=None), \
                    patch('retrorecomp.updater.subprocess.run') as run, \
                    patch('retrorecomp.updater.subprocess.Popen') as popen:
                with self.assertRaises(updater.ToolInstallError) as caught:
                    updater.install_linux_packages(['fontconfig'], lambda *args: None)
            message = str(caught.exception)
            self.assertIn('container', message)
            self.assertIn('terminal', message)
            self.assertIn(start, message)
            self.assertTrue(message.endswith('fontconfig'))
            run.assert_not_called()
            popen.assert_not_called()

    def test_an_install_the_check_does_not_agree_with_stops_and_names_the_package(self):
        from retrorecomp import updater
        with patch('retrorecomp.updater.linux_family', return_value='fedora'), \
                patch('retrorecomp.updater.linux_immutable', return_value=False), \
                patch('retrorecomp.updater.shutil.which', return_value='/usr/bin/pkexec'), \
                patch('retrorecomp.updater._linux_missing_packages', return_value=['libglvnd-devel']), \
                patch('retrorecomp.updater.subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaises(updater.ToolInstallError) as caught:
                updater.install_linux_packages(['libglvnd-devel'], lambda *args: None)
        self.assertIn('still missing: libglvnd-devel', str(caught.exception))

    def test_a_cmake_install_goes_to_lib_on_linux(self):
        from retrorecomp import toolchain
        from types import SimpleNamespace
        with patch('retrorecomp.toolchain.os.name', 'posix'), \
                patch('retrorecomp.toolchain.select', return_value=SimpleNamespace(kind=toolchain.NATIVE)):   # the system's tools
            self.assertEqual(toolchain.cmake_arguments()[:2], ['-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_INSTALL_LIBDIR=lib'])

    def test_a_check_that_fails_after_the_build_names_the_missing_file(self):
        from retrorecomp import core, platforms, updater
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            patchers = [patch('retrorecomp.paths.ROOT', root), patch.object(core, 'ROOT', root),
                        patch('retrorecomp.toolchain.active', return_value='llvm'),
                        patch('retrorecomp.toolchain.suffix', return_value='-llvm'),
                        patch.object(core, 'suffix', return_value='-llvm')]
            for patcher in patchers:
                patcher.start()
                self.addCleanup(patcher.stop)
            header = root / '.deps/smsggrecomp/external/z80-recomp-core/include/sms_runtime.h'
            header.parent.mkdir(parents=True)
            header.write_text('', encoding='ascii')
            translator = core.build_executable(root / '.deps' / 'recompiler-build-llvm', 'SmsRecomp')
            translator.parent.mkdir(parents=True)
            translator.write_bytes(b'x')
            prefix = platforms.sdl_install()
            self.assertEqual(updater.unready_dependencies(), [str(prefix / platforms.sdl_library())])
            # Fedora's default: the library in lib64. The marker is there, the check still fails, and the message names the file.
            (prefix / 'lib64').mkdir(parents=True)
            (prefix / 'lib64' / 'libSDL2.a').write_bytes(b'!<arch>')
            (prefix / platforms.SDL_INSTALL_MARKER).write_text(platforms.sdl_install_key() + '\n', encoding='utf-8')
            self.assertEqual(updater.unready_dependencies(), [str(prefix / platforms.sdl_library())])
            self.assertFalse(core.dependencies_ready())
            (prefix / 'lib').mkdir()
            (prefix / 'lib' / 'libSDL2.a').write_bytes(b'!<arch>')                 # what the build now installs
            self.assertEqual(updater.unready_dependencies(), [])
            self.assertTrue(core.dependencies_ready())
