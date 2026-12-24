"""Atari ST profile (supported since 1.7.5, open as experimental in 1.7.1: see docs/ATARI_ST.md).

The machine is listed when the installation carries the converter's own files (`available()`); a ST floppy image is refused with a
sentence otherwise.

What it converts: a game on the floppy images of a plain ST, STF or Mega ST (IPF, STX, MSA or ST images, alone, in a ZIP that
holds only them, in an M3U, or as the numbered files of one folder), run on Hatari (GPL-2.0, its cycle-exact 68000) with the player's own TOS 1.00-1.04 or EmuTOS. The 68000
instructions it is seen running (RAM, TOS ROM, cartridge area) become guarded native steps that call Hatari's own handler of their
opcode; the rest runs on Hatari's interpreter, counted. Not yet:
the STE, the Mega STE, the TT and the Falcon, hard disks, the monochrome monitor.
"""
from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from .specs import Catalogues, Identify, LibraryLayout, ObservedCode, PathSpec, ReportShape, SharedKnowledge

# Where the 68000 of an ST runs code: the ST RAM (up to 4 MiB), the cartridge area and the TOS ROM of a 192 KiB TOS.
APERTURES = ((0, 0x400000, 0x400000), (0xFA0000, 0xFC0000, 0xFC0000), (0xFC0000, 0xFF0000, 0xFF0000))


def _refuse_other_machine(path: Path) -> None:
    """An IPF says which machine it is for: an Amiga (or other) disk is refused with that reason, never converted as the ST's."""
    from ..atarist import AMIGA_IPF_SENTENCE, FOREIGN_IPF_SENTENCE, IPF_AMIGA, IPF_PLATFORMS, other_machine
    code = other_machine(path)
    if code is None:
        return
    if code == IPF_AMIGA:
        refused = UnsupportedConsoleError(f'{path.name} {AMIGA_IPF_SENTENCE}')
        refused.detected_system, refused.refusal = 'amiga', 'ipf_amiga'      # read by batch.identify: the row's status
    else:
        refused = UnsupportedConsoleError(f'{path.name} {FOREIGN_IPF_SENTENCE}{IPF_PLATFORMS.get(code, code)}.')
        refused.detected_system, refused.refusal = 'atarist', 'ipf_foreign'
    raise refused


class AtariStProfile(SystemProfile):
    id = 'atarist'
    netplay_session = True       # the host kit's adapter gives a digest, an in-process snapshot and a restart in place (multiplayer rollback)
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    # The payload header carries the timer D choice and the program started from the desktop.
    simulation_sources = (SimulationSource('native/steps/*.c'),
                          SimulationSource('native/step_semantics.h'),
                          SimulationSource('payload/atarist_payload.h', drop=('RR_ST_GAME_TITLE', 'RR_ST_SOURCES_NAME')),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/hatari.md',)
    # Only a game that uses it embeds it.
    optional_notice_files = ('licenses/emutos.md',)
    name = 'Atari ST'
    extensions = ('.ipf', '.stx', '.msa', '.st', '.zip')
    # A playlist is the ST's by the disks it lists (format_routing).
    claimed_by_content = ('.m3u',)
    # The numbered disks of one game become one entry, an M3U (rom_sources.disk_sets). TOSEC describes each disk after its number, as the Amiga's: only a
    # dump code tells another copy of the set.
    disk_set = (('.ipf', '.stx', '.msa', '.st'), 'atarist-sets')      # atarist.DISK_EXTENSIONS
    disk_set_described = True
    disk_set_most = 8                        # atarist.MAX_DISKS

    def disk_set_unbracketed(self, files) -> bool:
        """Whether disks numbered without brackets (« Game Disk 1.st ») can only be one game: a series of public domain disks has such names too, and each of
        those has its own programs."""
        from ..atarist import one_game
        return one_game(files)

    export_folder = 'Atari ST'
    video_modes = ('native',)
    status = 'supported'
    scope_note = 'Atari ST, STF and Mega ST floppy games (IPF, STX, MSA, ST), with EmuTOS or the player\'s own TOS 1.0x'
    cpus = (Cpu('m68000', 'main', 'instructions'),)
    media_kinds = ('disk',)
    # The player's own TOS (a file or a folder of images, recognised by content: retrorecomp/atarist_tos.py). Optional: without
    # one the machine boots EmuTOS. The option itself is not part of the request signature (signature=False); the identity of the
    # TOS used is (request_identity).
    firmware = ('tos',)
    # The MFP's timer D (docs/ATARI_ST.md, known limits): `auto` runs Hatari's patch of the TOS's own start of the timer and drops it for a
    # game the references show using the timer as the TOS left it; `patched` and `exact` force it. It changes the machine, so it is
    # part of the request signature.
    option_keys = (OptionKey('atarist_tos', signature=False, kind='path', label='atarist_tos_label'),
                   OptionKey('atarist_timer_d', kind='choice', label='atarist_timer_d_label', hint='tip_atarist_timer_d',
                             choices=('auto', 'patched', 'exact'), default='auto', changes_run=True))
    quick_state_family = 'atarist'
    capabilities = Capabilities(mouse=True, keyboard=True, disks=True)
    linux = 'witnessed'
    feedback_kinds = frozenset({24})
    default_frames = 3000
    quick_frames = 3000
    fallback_display = 'opcodes'
    # neogeo_codegen, m68000_state_rules: m68k_observed builds with their decoder tool and state rules.
    stamp_groups = ('m68k_observed', 'hostkit_computer', 'held_saves', 'conversion_gates', 'm68k_media_knowledge', 'path_records',
                    'neogeo_codegen', 'm68000_state_rules')
    path_spec = PathSpec(order=13, sections=(('m68k', 'atarist'),),
                         source_bounds=(('disk', (1, 1 << 30)), ('tos', (1, 1 << 20))),
                         shapes=(('m68k', 'atarist', dict(roles=('disk', 'tos'), caps={'insn': 65536, 'span': 16384},
                                                          windows=tuple((low, last) for low, last, _ in APERTURES),
                                                          contained=True, length=(2, 16), length_align=2,
                                                          offset_align=2, address_align=2, span_max=262144)),))
    # Shares its paths as the experimental tier of the shared base, like the X68000: schema 3 only, withdrawable (docs/COMPILATION_LIBRARY.md). A path is a row into the
    # player's own TOS or into the standard sectors of the player's own disks; what a loader relocates or unpacks, or a custom-format track holds, stays private.
    # The quick check does not replace the scan level: what the shared rows add is declared code no route of this player ran, so the routes still run in full.
    shared_knowledge = SharedKnowledge('experimental', withdrawable=True, quick_check_from_shared=False, module='atarist_knowledge')
    # The instructions the game runs become guarded native steps that call Hatari's own handler of their opcode (C); the index that
    # lists them is C too (retrorecomp/atarist_codegen.py).
    observed_code = ObservedCode('atarist_codegen:hatari_bodies', 'rr_st_', 'RrStStep', APERTURES,
                                 source_extension='.c', steps_head='#include "step_semantics.h"\n', index_extension='.c')
    report_shape = ReportShape('atarist_conversion', 'floppy')
    catalogues = Catalogues(libretro='libretro-thumbnails/Atari_-_ST', screenscraper=42, thegamesdb=4937,
                            igdb='atari-st')
    library_layout = LibraryLayout(folder='atarist', summary_glob='*/compilation.json')
    # A .zip is the ST's only when every member is a ST floppy image (before the arcade sets, which never hold one).
    identify = Identify(path_order=35)

    def available(self) -> bool:
        from ..atarist import converter_available
        return converter_available()

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        from ..atarist import DISK_EXTENSIONS, disk_members, playlist
        if suffix == '.zip':
            if disk_members(path) is None:
                return None
        elif suffix == '.m3u':
            try:
                playlist(path)
            except RuntimeError:
                return None
        elif suffix not in DISK_EXTENSIONS:
            return None
        _refuse_other_machine(path)
        if not self.available():
            raise UnsupportedConsoleError('The Atari ST profile is unavailable in this installation.')
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Atari ST; choose Automatic or Atari ST.', self.id)
        return self

    def identify_playlist(self, path: Path, selected_system: str | None):
        """A playlist of ST disks (format_routing): the game, or the reason it is not one."""
        from ..atarist import playlist
        try:
            playlist(path)
        except RuntimeError as error:
            raise UnsupportedConsoleError(str(error)) from None
        return self.identify_path(path, '.m3u', selected_system)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """The TOS the machine boots is part of the request: the player's own image (its SHA-256), or EmuTOS (its pin)."""
        from .. import atarist_emutos, atarist_tos
        try:
            tos = atarist_tos.require(options.get('atarist_tos'))
        except (OSError, ValueError):
            tos = None
        settings['atarist_tos'] = tos.sha256 if tos is not None else 'emutos-' + atarist_emutos.VERSION
        settings['atarist_timer_d'] = options.get('atarist_timer_d') or 'auto'

    def read_rom(self, path: Path):
        from ..atarist import read_input
        return read_input(path)

    def default_video_mode(self, path): return 'native'

    def convert(self, path, **options):
        from ..atarist_conversion import convert
        return convert(path, **options)


ATARI_ST = AtariStProfile()
