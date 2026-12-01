"""Sharp X68000 profile (supported since 1.6.9: see docs/X68000.md)."""
from pathlib import Path
from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, ObservedCode, PathSpec, ReportShape, SharedKnowledge


class X68000Profile(SystemProfile):
    id = 'x68'
    scan_budget = 'x68000'        # scan_levels.x68000_budget
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    simulation_sources = (SimulationSource('native/steps/*.c'),
                          SimulationSource('native/step_semantics.h'),
                          SimulationSource('native/arithmetic.c'),
                          SimulationSource('payload/x68000_payload.h', drop=('RR_X68K_GAME_TITLE',)),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/x68000-machine.md', 'licenses/fmgen.md', 'licenses/musashi.md', 'licenses/segagenesisrecomp.md')
    name = 'Sharp X68000'
    extensions = ('.dim', '.xdf', '.m3u', '.d88', '.88d', '.hdm', '.2hd', '.dup')
    export_folder = 'Sharp X68000'
    video_modes = ('native',)
    # Left the experimental status in 1.6.9 on the owner's decision of 5 November 2026, with the evidence in docs/QUALIFICATION.md
    # (G10 and G11 stay partial there, as for the other 68000 machines). Floppy games only, local (no shared paths).
    status = 'supported'
    cpus = (Cpu('m68000', 'main', 'instructions'),)
    media_kinds = ('disk',)
    firmware = ('ipl', 'cgrom')
    quick_state_family = 'x68k'
    netplay_session = True       # the host kit's adapter gives a digest and an in-process snapshot (multiplayer rollback, joystick games)
    capabilities = Capabilities(mouse=True, keyboard=True, disks=True)
    feedback_kinds = frozenset({13})
    default_frames = 4000
    quick_frames = 4000
    # Checks count interpreted 68000 opcodes and the result summary carries
    # them, so the summary line reads like the other opcode consoles.
    fallback_display = 'opcodes'
    option_keys = (OptionKey('x68_ipl', kind='path', label='x68_ipl'),
                   OptionKey('x68_cgrom', kind='path', label='x68_cgrom'),
                   OptionKey('x68_ram', kind='choice', label='RAM (MiB)', choices=(2, 4), default=2, changes_run=True))
    developer_only = True
    stamp_groups = ('megadrive_codegen', 'md_prefetch', 'conversion_gates', 'neogeo_codegen', 'neogeo_native', 'musashi_fixes', 'm68000_state_rules', 'm68k_observed', 'hostkit_computer', 'm68k_media_knowledge', 'path_records')
    path_spec = PathSpec(order=8, sections=(('m68k', 'x68'),),
                         source_bounds=(('ipl', (1, 1 << 20)), ('disk', (1, 1 << 30))),
                         shapes=(('m68k', 'x68', dict(roles=('ipl', 'disk'), caps={'insn': 65536, 'span': 16384},
                                                      windows=((0, 0xc00000), (0xe00000, 0xe80000),
                                                               (0xea0000, 0xea2000), (0xfc0000, 0xfffffe)),
                                                      contained=True, length=(2, 16), length_align=2,
                                                      offset_align=2, address_align=2, span_max=131072)),))
    # Shares its paths as the experimental tier of the shared base, like the CPS-1: schema 3 only, withdrawable (docs/COMPILATION_LIBRARY.md).
    shared_knowledge = SharedKnowledge('experimental', withdrawable=True, quick_check_from_shared=False, module='x68_knowledge')
    # The native code of the instructions it runs from RAM: the chain of the Mega Drive recompiler's semantics and the shared state rules, executed by Musashi.
    observed_code = ObservedCode('m68k_observed:recompiler_bodies', 'rr_x68k_', 'RrX68NativeStep',
                                 ((0, 0xc00000, 0xc00000), (0xe00000, 0xe80000, 0xe80000), (0xea0000, 0xea2000, 0xea2000), (0xfc0000, 0xfffffe, 0x1000000)))
    report_shape = ReportShape('x68000_conversion', 'exploration_checks')
    catalogues = Catalogues(libretro='libretro-thumbnails/Sharp_-_X68000', screenscraper=79, thegamesdb=4931,
                            igdb='sharp-x68000', cover_references=True)
    library_layout = LibraryLayout(folder='x68', summary_glob='*/compilation.json')
    # No pad layout for the random routes: it plays routes of its own (x68000_scan.long_routes).
    # Disk images and playlists are claimed by their extension, whatever their bytes.
    identify = Identify(path_order=10)

    def available(self) -> bool:
        from ..x68000 import developer_available
        return developer_available()

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix not in self.extensions:
            return None
        self.refuse_other_machines_files(path, suffix)
        if not self.available():
            raise UnsupportedConsoleError(
                'The Sharp X68000 profile is unavailable in this installation.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Sharp X68000; choose Automatic or Sharp X68000.', self.id)
        return self

    @staticmethod
    def refuse_other_machines_files(path: Path, suffix: str) -> None:
        """`.d88` and `.m3u` are other machines' names too (the X1, PC-88 and PC-98 write D88 images; every frontend writes M3U
        playlists, of PlayStation discs among others): the extension alone does not make them an X68000's. A D88 whose header names a
        medium other than 2HD, or a playlist that lists anything but X68000 disk images, is refused as no X68000 disk set, with the
        reason, instead of being handed to the X68000 reader (audit of 27 November 2026)."""
        from ..x68000_media import D88_HEADER_BYTES, D88_MEDIA, DISK_EXTENSIONS, d88_media
        if suffix in ('.d88', '.88d'):
            try:
                with path.open('rb') as source:
                    header = source.read(D88_HEADER_BYTES)
                media = d88_media(header, path.stat().st_size)    # the reader's own test: a raw image named .d88 is not a D88
            except OSError:
                return
            if media is not None and media != 0x20:
                raise UnsupportedConsoleError(
                    f'{path.name} is a D88 image of a {D88_MEDIA[media]} disk (an X1, PC-88 or PC-98 disk): '
                    'not an X68000 2HD disk.')
        elif suffix == '.m3u':
            try:
                if path.stat().st_size > 32768:
                    return              # the reader refuses it with its own sentence
                lines = [line.strip() for line in path.read_text(encoding='utf-8-sig').splitlines()]
            except (OSError, ValueError):
                return
            members = [line for line in lines if line and not line.startswith('#')]
            foreign = sorted({Path(line).suffix.casefold() or '(none)' for line in members
                              if Path(line).suffix.casefold() not in DISK_EXTENSIONS})
            if foreign or not members:
                what = ('lists ' + ', '.join(foreign) + ' files' if foreign else 'lists no disk')
                raise UnsupportedConsoleError(f'{path.name} is a playlist that {what}: not an X68000 disk set.')

    def read_rom(self, path: Path):
        from ..x68000 import read_input
        return read_input(path)

    def default_video_mode(self, path): return 'native'

    def convert(self, path, **options):
        from ..x68000_conversion import convert
        return convert(path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..x68000 import machine
        from ..x68000_conversion import sdk_stamp
        _, manifest = machine(item.path, options.get('x68_ipl'), options.get('x68_cgrom'), options.get('x68_ram', 2))
        settings['machine_identity'] = manifest.sha256
        settings['x68_sdk'] = sdk_stamp('game')
        settings.pop('x68_ipl', None); settings.pop('x68_cgrom', None)

    def legacy_identity(self, settings: dict, game_stamp: str) -> None:
        """The SDK stamp the tree of that listed game stamp wrote into its request."""
        from ..x68000_conversion import sdk_stamp
        settings['x68_sdk'] = sdk_stamp('game', game=game_stamp)


X68000 = X68000Profile()
