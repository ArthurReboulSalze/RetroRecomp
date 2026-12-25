"""ZX Spectrum profile (supported in the release after 1.9.1, on the owner's play test of 27 November 2026; opened on 21 November
2026 as an experimental, developer-only profile: see docs/ZX_SPECTRUM.md).

What it converts: snapshots of the 16K, 48K and 128K (and the +2, a 128K with another menu ROM), `.z80` versions 1 to 3
`.sna` and `.szx`, and `.tap` and `.tzx` tapes (loaded on the reference machine, then snapshotted: zxs_tape), from a file or a ZIP holding one; on
the shared banked Z80 chain the Master System and the MSX use, with the ULA, the beeper, the 128K paging and the AY-3-8910 in our
own C. Not yet: the +2A and +3, disks (`.trd`, `.scl`, +3 `.dsk`: refused with a sentence), the Interface 1.
"""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, ConsoleMismatchError, Cpu, OptionKey, SimulationSource, SystemProfile, UnsupportedConsoleError
from ..z80_chain import Z80Machine, Z80RegionMap
from .specs import Catalogues, Identify, LibraryLayout, PathSpec, ReportShape

# The Spectrum on the banked Z80 chain: four 16 KiB regions, the ROM (16 KiB, or the 128K's two banks) as the one translated source
# at 0000h and RAM above (the snapshot's code runs from RAM: it is learned and translated with byte guards); the ULA's contention
# (Z80Machine.contention: the machine's rule, native/zxs_machine/zxs_machine.c, on the chain's evaluator); /INT read once the machine has caught up with the instruction; 16-bit ports (the keyboard's
# half-rows, the 128K's paging and AY are decoded by the high byte); the registers are the snapshot's (not the reset values);
# its own generator folders.
ZXS_MACHINE = Z80Machine('zxs', Z80RegionMap(region_bits=14, sources=('rom',), bank_values=2, scope='zx-spectrum-rom-region-map'),
                         irq_sample='instruction_end', generator_tag='-zxs', step_begin=True, reference_state=True,
                         port_bits=16, reset_registers=False, contention=True)

# The sources of a game: the snapshot (its RAM, where almost all the code lives) and the ROM (16 KiB on the 48K, the 128K's
# two banks as 32 KiB). A snapshot is 16 KiB of RAM plus a header at the least, 128 KiB plus headers at the most.
SNAPSHOT_BOUNDS = (0x401B, 0x30000)
ROM_BOUNDS = (0x4000, 0x8000)


class ZxSpectrumProfile(SystemProfile):
    id = 'zxs'
    name = 'ZX Spectrum'
    extensions = ('.z80', '.sna', '.szx', '.tap', '.tzx', '.trd', '.scl')      # the disks only to be refused with a reason
    archived_rom_limits = (('.z80', 0x30000), ('.sna', 0x30000), ('.szx', 0x100000), ('.tap', 0x100000), ('.tzx', 0x100000))
    export_folder = 'ZX Spectrum'
    # The 48K runs 69,888 T-states a frame and the 128K 70,908, both close to 50 Hz: the machine had no 60 Hz model.
    video_modes = ('pal',)
    status = 'supported'       # the owner's decision of 27 November 2026 after his play test (G14; docs/ZX_SPECTRUM.md, section 6)
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py): the translated code the
    # shared banked Z80 chain writes, as on the MSX; the machine's own files join them with its conversion.
    simulation_sources = (SimulationSource('generated/game_banked_index.c'), SimulationSource('generated/game_banked_ops_*.c'),
                          SimulationSource('generated/game_banked.h'), SimulationSource('zxs_banked_loop.inc'))
    linux = 'witnessed'
    scope_note = ('ZX Spectrum 16K, 48K and 128K snapshots (.z80, .sna, .szx) and .tap and .tzx tapes (loaded, then snapshotted): converted with the ULA\'s '
                  'contention and the floating bus; no +2A, +3 or disks')
    # One processor; the ULA, the beeper and the AY-3-8910 are chips of our own C, not CPUs.
    cpus = (Cpu('z80', 'main', 'cycles'),)
    media_kinds = ('snapshot',)
    # The ROMs (Amstrad's, under its 1999 permission for emulators): fetched from a pinned source by default
    # (retrorecomp/zxs_roms.py); the player's own, checked by its SHA-256, when an option names one. Not part of the request
    # signature: the ROM image's identity is (request_identity).
    firmware = ('rom48', 'rom128')
    option_keys = (OptionKey('zxs_rom48', signature=False, kind='path', label='zxs_rom48_label'),
                   OptionKey('zxs_rom128', signature=False, kind='path', label='zxs_rom128_label'))
    capabilities = Capabilities(keyboard=True)
    quick_state_family = 'zxs'
    # The player's window on the host kit (a computer adapter, as the MSX's).
    host_adapter = 'adapters/rrhk_zxs.inc'
    # RR_FB_ZXS in native/runtime_feedback.h, reserved with the SG-1000's, the ColecoVision's and the CPC's in one change (1.10.0) so
    # that every machine's stamp moved once. Nothing is recorded under it yet: the game never starts the recorder, as on the MSX.
    feedback_kinds = frozenset({28})
    records_play = False                                 # no game of this machine writes a record yet
    # Its game keeps its quick state, save slots, last session, player.cfg, pad keys, settings and profiles where RETRO_RECOMP_HOME says
    # (zxs_player.c's prepare_data_folder and the kit, native/hostkit/hostkit_home.h): it can be stored in a bundle (docs/BUNDLES.md)
    # and keeps the same files there as alone.
    bundle_home = True
    fallback_display = 'cycles'
    # The banked Z80 chain's generator and core, the counted fallback's reference interpreter, and the ROMs' permission notice
    # (every game holds a Spectrum ROM, the player's own or the pinned one).
    notice_files = ('licenses/smsggrecomp.md', 'licenses/z80-recomp-core.md', 'licenses/superzazu-z80.md',
                    'licenses/zx-spectrum-roms.md')
    # Multiplayer (docs/HOST_KIT.md 2.5, the multiplayer checklist of 21 Nov 2026): rollback on the game's own snapshots, two seats
    # (player 1 on the snapshot's joystick interface, player 2 on the Interface 2 keys player 1 does not use), the host typing for
    # everyone; no save to carry.
    netplay_session = True
    netplay_seats = 2
    netplay_rollback = True
    # The shared groups its game is built from: the banked Z80 chain and its glue, the AY-3-8910 of the 128K (native/ay38910), the
    # computers' side of the host kit (rrhk_computer.inc, which its adapter includes).
    stamp_groups = ('z80_main', 'z80_chain_glue', 'ay38910', 'audio_box', 'z80_chain_state', 'state_file', 'hostkit_computer', 'conversion_gates')
    z80_machine = ZXS_MACHINE
    path_spec = PathSpec(order=20, sections=(('z80', 'zxs'),),
                         source_bounds=(('snapshot', SNAPSHOT_BOUNDS), ('rom', ROM_BOUNDS)),
                         required_sources=('snapshot',), hashed_sources=('snapshot', 'rom'),
                         shapes=(('z80', 'zxs', dict(roles=('snapshot', 'rom'), caps={'window4': 4096})),))
    report_shape = ReportShape('zxs_conversion', 'zxs_checks')
    # ScreenScraper 76 and TheGamesDB 4913 read on their platform pages on 21 November 2026; IGDB's slug of the platform.
    catalogues = Catalogues(libretro='libretro-thumbnails/Sinclair_-_ZX_Spectrum', screenscraper=76, thegamesdb=4913, igdb='zxs')
    library_layout = LibraryLayout(folder='zxs', summary_glob='*/compilation.json')
    # A snapshot is claimed by its extension, or a ZIP by the one snapshot it holds (its names only), before the ZIP is opened.
    identify = Identify(path_order=65)

    # tools/banked_vector_selftest.py --machine zxs: the SingleStepTests vectors run with the ULA's contention on (G10). Each vector
    # starts at its own T-state inside a 48K frame's contended window; its bodies ask the machine's own C rule (native/zxs_machine,
    # with the glue below); the T-states expected are the vector's plus the delay the documented rule gives over its bus cycles.
    z80_vector_files = (('native/zxs_machine', ('zxs_machine.c', 'zxs_machine.h')), ('native/ay38910', ('ay38910.c', 'ay38910.h')),
                        ('native', ('audio_box.h',)))
    z80_vector_glue = ('/* The ZX Spectrum\'s contention rule for the vector check (tools/banked_vector_selftest.py): a 48K machine. */\n'
                       '#include "zxs_machine.h"\nuint8_t sms_read8(uint16_t a);\n'
                       'static ZxsMachine rr_vector_machine;\nstatic const uint8_t rr_vector_rom[0x4000];\n'
                       'static ZxsMachine *rr_vector(void) {\n'
                       '    static int ready;\n'
                       '    if (!ready) { zxs_reset(&rr_vector_machine, ZXS_48K, 0, rr_vector_rom); ready = 1; }\n'
                       '    return &rr_vector_machine;\n}\n'
                       'unsigned rr_contend_memory(uint64_t t, uint16_t a) { return zxs_contend_memory(rr_vector(), t, a); }\n'
                       'unsigned rr_contend_io(uint64_t t, uint16_t p) { return zxs_contend_io(rr_vector(), t, p); }\n'
                       'uint8_t rr_contend_peek(uint16_t a) { return sms_read8(a); }\n')

    @staticmethod
    def z80_vector_start(index: int) -> int:
        """The T-state vector `index` starts at: inside the 48K's contended window (from 14335), across every phase of its 8 T-state
        pattern, its idle 96 T-states of each line and several lines."""
        return 14335 + 224 * (index % 7) + (index * 37) % 224

    @staticmethod
    def z80_vector_delay(case, start: int) -> int:
        """The contention delay of one vector on a 48K started at `start`: the documented rule (4000h-7FFFh held 6, 5, 4, 3, 2, 1, 0,
        0 within the first 128 T-states of each of the 192 lines from 14335, 224 a line; the four I/O cases) over the vector's bus
        cycles (retrorecomp/z80_timing, which these vectors check T-state by T-state), from its initial state; the extra cycles
        when the vector took the branch or the repeat."""
        from ..z80_timed import delay
        from ..z80_timing import cycles, length

        def at(t):
            in_frame = t % 69888
            if in_frame < 14335 or in_frame >= 14335 + 192 * 224:
                return 0
            pos = (in_frame - 14335) % 224
            return (6, 5, 4, 3, 2, 1, 0, 0)[pos & 7] if pos < 128 else 0

        def memory(t, address):
            return at(t) if (address & 0xC000) == 0x4000 else 0

        def io(t, port):
            high, ula = (port & 0xC000) == 0x4000, not port & 1
            if not high:
                return at(t + 1) if ula else 0
            if ula:
                first = at(t)
                return first + at(t + first + 1)
            total = 0
            for _ in range(4):
                wait = at(t + total + _)
                total += wait
            return total

        family = case['family'].lower().split()
        if family[:2] in (['dd', 'cb'], ['fd', 'cb']):
            group, opcode = ('ddcb' if family[0] == 'dd' else 'fdcb'), int(family[3], 16)
        elif len(family) == 2:
            group, opcode = family[0], int(family[1], 16)
        else:
            group, opcode = '', int(family[0], 16)
        state = dict(case['initial'], vec=case['initial']['i'] << 8 | 0xFF)
        ram = dict(case['initial']['ram'])
        taken = len(case['cycles']) > length(cycles(group, opcode)[0])
        return delay(group, opcode, state, lambda address: ram.get(address, 0), start, memory, io, taken=taken)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if suffix == '.zip':
            from ..zxs_snapshot import zip_holds_disk, zip_holds_snapshot
            from ..zxs_tape import zip_holds_tape
            if not zip_holds_snapshot(path) and not zip_holds_tape(path) and not zip_holds_disk(path):
                return None
        elif suffix not in self.extensions:
            return None
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected ZX Spectrum; choose Automatic or ZX Spectrum.', self.id)
        return self

    def read_rom(self, path: Path):
        """The snapshot or the tape at `path`: either gives its SHA-256, its size and its model. What is recognised and not
        converted (a disk, another model, a tape block the runner does not play) is refused with its interface string."""
        from ..zxs_snapshot import DISK_EXTENSIONS, Refused, disk_refusal, read_snapshot, zip_holds_disk
        from ..zxs_tape import is_tape, read_tape, zip_holds_tape
        path = Path(path)
        suffix = path.suffix.casefold()
        try:
            if suffix in DISK_EXTENSIONS or suffix == '.zip' and zip_holds_disk(path):
                raise disk_refusal(path)
            if is_tape(path) or suffix == '.zip' and zip_holds_tape(path):
                return read_tape(path)
            return read_snapshot(path)
        except Refused as error:
            refused = UnsupportedConsoleError(str(error))          # the row names the machine and says why (batch.identify)
            refused.refusal, refused.detected_system = error.refusal, self.id
            raise refused from None

    def default_video_mode(self, path: Path) -> str:
        return 'pal'

    def convert(self, path: Path, **options) -> Path:
        from ..zxs_conversion import convert
        return convert(path, **options)

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """The ROM image the snapshot's model runs on (its SHA-256: the player's own and the pinned one are equal)."""
        from ..zxs_roms import rom_identity
        try:
            model = self.read_rom(item.path).model
        except (OSError, ValueError):
            model = '48k'
        option = 'zxs_rom128' if model == '128k' else 'zxs_rom48'
        settings['zx_rom'] = rom_identity(options.get(option), model)
        settings.pop('zxs_rom48', None)
        settings.pop('zxs_rom128', None)


ZX_SPECTRUM = ZxSpectrumProfile()
