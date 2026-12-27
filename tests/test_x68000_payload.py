"""The X68000 host prepares its private game data in a folder deeper than 260 characters (Windows long paths).

The real native/x68000_reference/payload.c is compiled against stub resources (a few authored bytes, no disk image,
no firmware, no ROM) and run on a folder tree created under the worktree's .build, which this test deletes.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = '0123456789abcdef' * 4

# What x68000_conversion.payload() declares: the same record type and the same fields, with authored bytes.
PAYLOAD_HEADER = '''#ifndef RR_X68000_PAYLOAD_CONFIG
#define RR_X68000_PAYLOAD_CONFIG
#define RR_X68K_SOURCE_IDENTITY "%s"
typedef struct {const char *path;unsigned resource;int writable;} RrX68kPayloadFile;
static const RrX68kPayloadFile rr_x68k_files[]={
{"media/disk-01.d88",300,1},
{"media/game.m3u",301,0},
{"system/keropi/iplrom.dat",302,0},
};
#define RR_X68K_FILE_COUNT (sizeof(rr_x68k_files)/sizeof(rr_x68k_files[0]))
#endif
''' % IDENTITY

# The real embedded_resources.h needs SDL and the executable's resources; the payload only calls rr_resource().
RESOURCES_HEADER = '''#ifndef RR_EMBEDDED_RESOURCES_H
#define RR_EMBEDDED_RESOURCES_H
#include <stddef.h>
static inline const void *rr_resource(unsigned id,size_t *size) {
    static const unsigned char disk[]="authored disk bytes";
    static const unsigned char list[]="disk-01.d88\\n";
    static const unsigned char ipl[]="authored ipl bytes";
    switch(id){
    case 300:*size=sizeof(disk)-1;return disk;
    case 301:*size=sizeof(list)-1;return list;
    case 302:*size=sizeof(ipl)-1;return ipl;
    }
    *size=0;return NULL;
}
#endif
'''

# What a player's session leaves in the writable disk: other bytes, the same size.
PLAYED = b'the player wrote it'

CONTENT = {'media/disk-01.d88': b'authored disk bytes', 'media/game.m3u': b'disk-01.d88\n',
           'system/keropi/iplrom.dat': b'authored ipl bytes'}


def extended(path):
    """What Python needs to reach a path beyond 260 characters on Windows."""
    path = os.path.abspath(path)
    return '\\\\?\\' + path if os.name == 'nt' and not path.startswith('\\\\?\\') else path


class LongPathPayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        cls.build_temp = tempfile.TemporaryDirectory(prefix='rr-x68000-payload-')
        project = Path(cls.build_temp.name)
        stubs = project / 'stubs'
        stubs.mkdir()
        (stubs / 'x68000_payload.h').write_text(PAYLOAD_HEADER, encoding='ascii', newline='\n')
        (stubs / 'embedded_resources.h').write_text(RESOURCES_HEADER, encoding='ascii', newline='\n')
        source = (ROOT / 'native/x68000_reference').as_posix()
        (project / 'CMakeLists.txt').write_text(
            'cmake_minimum_required(VERSION 3.20)\n'
            'project(PayloadFixtures LANGUAGES C)\n'
            'set(CMAKE_C_STANDARD 11)\n'
            # platform_io.c holds the POSIX file helpers (Windows has them inline in platform_io.h).
            f'add_executable(payload-test "{ROOT.as_posix()}/tests/x68000_payload_harness.c" "{source}/payload.c"'
            f' "{ROOT.as_posix()}/native/platform_io.c")\n'
            # The stubs come first: the real embedded_resources.h in native/ needs SDL.
            f'target_include_directories(payload-test PRIVATE "{stubs.as_posix()}" "{source}" "{ROOT.as_posix()}/native")\n'
            'if(MSVC)\n'
            'target_compile_options(payload-test PRIVATE /W4 /WX /utf-8)\n'
            'target_compile_definitions(payload-test PRIVATE _CRT_SECURE_NO_WARNINGS)\n'
            'else()\n'
            # payload.c keeps the project's compact one-line style, which GCC's misleading-indentation check rejects.
            'target_compile_options(payload-test PRIVATE -Wall -Wextra -Werror -Wno-misleading-indentation)\n'
            'endif()\n', encoding='utf-8')
        cmake, generator = toolchain()
        for command in (
            [str(cmake), '-S', str(project), '-B', str(project / 'build'), '-G', generator, *cmake_target_args()],
            [str(cmake), '--build', str(project / 'build'), '--config', 'Release'],
        ):
            compiled = subprocess.run(command, capture_output=True, text=True)
            if compiled.returncode:
                cls.build_temp.cleanup()
                raise RuntimeError(compiled.stdout + compiled.stderr)
        cls.binary = build_executable(project / 'build', 'payload-test')

    @classmethod
    def tearDownClass(cls):
        cls.build_temp.cleanup()

    def setUp(self):
        scratch = ROOT / '.build'
        scratch.mkdir(exist_ok=True)
        self.tree = scratch / f'x68000-payload-long-{os.getpid()}'
        self.addCleanup(lambda: shutil.rmtree(extended(self.tree), ignore_errors=True))

    def folder(self, depth):
        """A base folder of `depth` levels of 40 characters under the scratch tree, as the host receives it."""
        base = self.tree
        for level in range(depth):
            base = base / (f'level-{level:02}-' + 'x' * 30)
        os.makedirs(extended(base))
        return str(base) + os.sep

    def prepare(self, base):
        result = subprocess.run([str(self.binary), base], capture_output=True, text=True)
        return result.returncode, result.stdout.strip()

    def game_folder(self, base):
        return Path(base) / 'datas' / 'games' / ('x68-' + IDENTITY)

    def test_a_folder_deeper_than_260_characters_is_prepared_without_changing_the_returned_path(self):
        base = self.folder(8)
        game = self.game_folder(base)
        self.assertGreater(len(str(game / 'media' / 'disk-01.d88.new')), 300)
        status, output = self.prepare(base)
        self.assertEqual((status, output), (0, 'DIRECTORY ' + str(game)))
        for name, content in CONTENT.items():
            with open(extended(game / name), 'rb') as handle:
                self.assertEqual(handle.read(), content, name)
        self.assertEqual(sorted(os.listdir(extended(game / 'media'))), ['disk-01.d88', 'game.m3u'])
        self.assertTrue(os.path.isfile(extended(game / 'session.lock')))
        # A second start finds the same files and keeps a writable disk the player changed (a floppy keeps its size).
        with open(extended(game / 'media/disk-01.d88'), 'wb') as handle:
            handle.write(PLAYED)
        self.assertEqual(self.prepare(base)[0], 0)
        with open(extended(game / 'media/disk-01.d88'), 'rb') as handle:
            self.assertEqual(handle.read(), PLAYED)

    def written(self, game, name):
        with open(extended(game / name), 'rb') as handle:
            return handle.read()

    def test_a_writable_disk_survives_every_start_and_a_second_build_of_the_same_game(self):
        # The folder is named by the machine identity, which a reconversion of the same disks, IPL, font ROM and RAM
        # keeps: the new build finds the played disk where the old one left it. The stub build is one binary, so
        # "the second build" is the next start with the same embedded bytes.
        base = self.folder(0)
        game = self.game_folder(base)
        self.assertEqual(self.prepare(base)[0], 0)
        with open(game / 'media/disk-01.d88', 'wb') as handle:
            handle.write(PLAYED)
        for _ in range(3):
            self.assertEqual(self.prepare(base)[0], 0)
            self.assertEqual(self.written(game, 'media/disk-01.d88'), PLAYED)
        self.assertEqual(sorted(os.listdir(game / 'media')), ['disk-01.d88', 'game.m3u'])

    def test_a_writable_disk_of_another_size_is_set_aside_not_deleted_and_the_game_still_starts(self):
        base = self.folder(0)
        game = self.game_folder(base)
        self.assertEqual(self.prepare(base)[0], 0)
        for attempt, damaged in enumerate((b'', b'too short', b'x' * 5000), start=1):
            with open(game / 'media/disk-01.d88', 'wb') as handle:
                handle.write(damaged)
            status, output = self.prepare(base)
            self.assertEqual((status, output), (0, 'DIRECTORY ' + str(game)))
            self.assertEqual(self.written(game, 'media/disk-01.d88'), CONTENT['media/disk-01.d88'])
            self.assertEqual(self.written(game, f'media/disk-01.d88.unusable-{attempt}'), damaged)
        self.assertEqual(sorted(os.listdir(game / 'media')),
                         ['disk-01.d88', 'disk-01.d88.unusable-1', 'disk-01.d88.unusable-2', 'disk-01.d88.unusable-3',
                          'game.m3u'])

    def test_a_writable_disk_that_another_program_holds_is_left_alone(self):
        # Set aside or written again, the saves on it would be gone from the game: it starts once the disk is free, as it was.
        base = self.folder(0)
        disk = self.game_folder(base) / 'media/disk-01.d88'
        self.assertEqual(self.prepare(base)[0], 0)
        disk.write_bytes(PLAYED)
        if os.name == 'nt':
            import _winapi
            # shared for a rename or a deletion only: a program like that would let the disk be set aside
            handle = _winapi.CreateFile(str(disk), 0x80000000, 4, 0, 3, 0, 0)
        else:
            disk.chmod(0)
            if os.access(disk, os.R_OK):
                self.skipTest('this account reads every file')
        try:
            self.assertEqual(self.prepare(base), (1, 'PREPARE-FAILED held'))
        finally:
            _winapi.CloseHandle(handle) if os.name == 'nt' else disk.chmod(0o600)
        self.assertEqual(sorted(os.listdir(disk.parent)), ['disk-01.d88', 'game.m3u'])
        self.assertEqual(disk.read_bytes(), PLAYED)
        self.assertEqual(self.prepare(base)[0], 0)
        self.assertEqual(disk.read_bytes(), PLAYED)

    def test_a_writable_disk_that_is_a_folder_or_missing_never_blocks_the_game(self):
        base = self.folder(0)
        game = self.game_folder(base)
        self.assertEqual(self.prepare(base)[0], 0)
        os.remove(game / 'media/disk-01.d88')
        self.assertEqual(self.prepare(base)[0], 0)
        self.assertEqual(self.written(game, 'media/disk-01.d88'), CONTENT['media/disk-01.d88'])
        os.remove(game / 'media/disk-01.d88')
        os.mkdir(game / 'media/disk-01.d88')
        self.assertEqual(self.prepare(base)[0], 0)
        self.assertEqual(self.written(game, 'media/disk-01.d88'), CONTENT['media/disk-01.d88'])
        self.assertTrue(os.path.isdir(game / 'media/disk-01.d88.unusable-1'))

    def test_a_changed_host_file_is_set_aside_and_written_again_from_the_executable(self):
        base = self.folder(0)
        game = self.game_folder(base)
        self.assertEqual(self.prepare(base)[0], 0)
        for name in ('media/game.m3u', 'system/keropi/iplrom.dat'):
            with open(game / name, 'wb') as handle:
                handle.write(b'changed')
            self.assertEqual(self.prepare(base)[0], 0)
            self.assertEqual(self.written(game, name), CONTENT[name])
            self.assertEqual(self.written(game, name + '.unusable-1'), b'changed')

    def test_the_forward_slash_spelling_of_a_long_folder_works_too(self):
        base = self.folder(8)
        status, output = self.prepare(base.replace(os.sep, '/'))
        self.assertEqual(status, 0, output)
        with open(extended(self.game_folder(base) / 'system/keropi/iplrom.dat'), 'rb') as handle:
            self.assertEqual(handle.read(), CONTENT['system/keropi/iplrom.dat'])

    def test_a_long_folder_with_a_parent_segment_is_normalised_first(self):
        # The extended-length form skips Win32's own normalisation, so "sub/.." must be resolved before the prefix.
        base = self.folder(8)
        os.makedirs(extended(Path(base) / 'sub'))
        status, output = self.prepare(base + 'sub' + os.sep + '..' + os.sep)
        self.assertEqual(status, 0, output)
        with open(extended(self.game_folder(base) / 'system/keropi/iplrom.dat'), 'rb') as handle:
            self.assertEqual(handle.read(), CONTENT['system/keropi/iplrom.dat'])

    def link(self, link, target):
        """A folder link the player could have (a Windows junction, a POSIX symbolic link), removed before the tree."""
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(target, link, target_is_directory=True)
        # Only the link goes: os.rmdir on a junction and os.unlink on a symbolic link never touch the target.
        self.addCleanup(lambda: (os.path.isjunction(link) or os.path.islink(link)) and
                        (os.rmdir(link) if os.name == 'nt' else os.unlink(link)))

    def test_a_game_reached_through_a_linked_folder_above_its_own_starts(self):
        # Since 6 November 2026 the project folder on K: is a link to C:, and a player's library may sit on a linked folder:
        # the folders above the executable's are the player's and are never refused.
        real = Path(self.folder(0)) / 'real library'
        (real / 'games').mkdir(parents=True)
        linked = self.tree / 'linked library'
        self.link(linked, real)
        base = str(linked / 'games') + os.sep
        status, output = self.prepare(base)
        self.assertEqual((status, output), (0, 'DIRECTORY ' + str(self.game_folder(base))))
        self.assertEqual(self.written(self.game_folder(str(real / 'games') + os.sep), 'media/game.m3u'),
                         CONTENT['media/game.m3u'])
        # The executable's own folder may be the link too.
        status, output = self.prepare(str(linked) + os.sep)
        self.assertEqual(status, 0, output)

    def test_a_link_inside_the_games_own_data_is_still_refused(self):
        base = self.folder(0)
        elsewhere = self.tree / 'elsewhere'
        elsewhere.mkdir()
        game = self.game_folder(base)
        for inside in (Path(base) / 'datas', Path(base) / 'datas' / 'games', game, game / 'media', game / 'system'):
            with self.subTest(link=str(inside.relative_to(base))):
                shutil.rmtree(Path(base) / 'datas', ignore_errors=True)
                inside.parent.mkdir(parents=True, exist_ok=True)
                self.link(inside, elsewhere)
                self.assertEqual(self.prepare(base), (1, 'PREPARE-FAILED'))
                os.rmdir(inside) if os.name == 'nt' else os.unlink(inside)
                self.assertEqual(os.listdir(elsewhere), [])

    def test_a_short_folder_is_prepared_as_before(self):
        base = self.folder(0)
        game = self.game_folder(base)
        self.assertLess(len(str(game / 'media' / 'disk-01.d88.new')), 240)
        status, output = self.prepare(base)
        self.assertEqual((status, output), (0, 'DIRECTORY ' + str(game)))
        self.assertEqual(sorted(os.listdir(game / 'media')), ['disk-01.d88', 'game.m3u'])


if __name__ == '__main__':
    unittest.main()
