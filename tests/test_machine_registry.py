"""A machine declared in the profiles must be present in every registry a machine needs.

The registries of the converter that still hold their own console list (the E4 dry run of a tenth machine
found them; docs/NEW_MACHINE.md orders them) are checked here, so that a future machine cannot forget one.
Two tiers, because the lifecycle has two stages (docs/NEW_MACHINE.md, "Experimental, then supported"):

* **Every machine, experimental ones included**: it is identified, converted or refused cleanly, reported,
  fingerprinted, translated, shown in the interface and in the documents, and listed in the verification
  tools. Anything it cannot do yet is said by its status and its qualification column, never by a gap.
* **A `supported` machine only**: what docs/QUALIFICATION.md and docs/STANDARDS.md require before the word
  "supported" (Linux witness, shared knowledge, a panel of risk cases, a qualification record without a
  failed gate). An experimental machine is not asked for these.

`registry_problems(profile)` returns the missing registries of one profile, as sentences. The tests run it on
the profiles of the converter (no problem expected) and on synthetic profiles (every gap must be found).
"""
import ast
import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))

from retrorecomp import hostkit, path_profiles, random_routes, report_schema, scan_levels, stamp_inputs  # noqa: E402
from retrorecomp import compilation_inputs, feedback  # noqa: E402
from retrorecomp.i18n import STRINGS, catalog  # noqa: E402
from retrorecomp.languages import LANGUAGES  # noqa: E402
from retrorecomp.systems.registry import in_development  # noqa: E402
from retrorecomp.systems import (ALL_PROFILES, ROM_CANDIDATE_EXTENSIONS, STATUSES, Cpu,  # noqa: E402
                                 SystemProfile, system_ids)
import campaign  # noqa: E402
import release_check  # noqa: E402
import status_lint  # noqa: E402
import std_baseline  # noqa: E402

# The first three consoles named their options tab by what it shows; every later machine uses `options_<id>`.
LEGACY_TAB_KEYS = {'sms': 'options_master_system', 'gg': 'options_game_gear', 'gb': 'options_game_boy'}

# Registries a machine may decline, listed here with the reason so that declining is a visible, reviewed
# decision (a new machine adds itself here, in the same change, only with a sentence saying why).
DECLINED = {
    # Random long routes: the X68000 plays routes of its own (x68000_scan.long_routes), in its own script format.
    # The PC Engine plays the attract and play routes of its own converter (pce_conversion), not the random pad layout.
    # The Amiga plays routes of its own too (joystick, mouse and keyboard scripts of amiga_conversion), and so does the Amiga 1200.
    # The PlayStation (in development) has no pad script writer yet: its routes come with its conversion.
    # The Atari ST likewise (atarist_conversion.main_route / explore_route: joystick and keyboard events in its own script format).
    # The Nintendo 64 too (n64_conversion.main_route / explore_route: pad buttons and analog stick events in its own script format).
    # The MSX, MSX2 and MSX2+: their routes come from msx_routes (the default mapping's keys and joystick).
    # The PC Engine CD plays the routes of its own converter too (the PC Engine's attract and play routes, pcecd_conversion), no random pad layout.
    # The ZX Spectrum: its own keyboard and joystick routes (zxs_routes), as the MSX's.
    # The Amstrad CPC: its routes type the start command into BASIC, then play keyboard and joystick events in a script of its
    # own (cpc_routes), as the MSX's do; it has no pad layout.
    # The SG-1000 and the ColecoVision play the routes of their own converters (sg1000_routes, coleco_routes: a start chosen on
    # the reference, then a walk seeded by the cartridge; the ColecoVision's ends with a keypad tour), no random pad layout.
    # The Konami boards (in development): their routes (four-player sets have no Start button) come with their conversion.
    # The Mega-CD (in development, 2 Dec 2026) waits with it: its routes come with the player.
    # The Philips CD-i (in development): its routes aim a pointer, in a script of its own (cdi_conversion.routes).
    # The Sega X Board (in development, 2 Dec 2026): nothing converts yet; its routes will drive a stick, a wheel or pedals, in a script of its own.
    # The Sega Saturn (in development): its conversion checks the attract mode only; no pad script writer yet.
    'random_routes': {'x68', 'pce', 'pcecd', 'amiga', 'a1200', 'atarist', 'n64', 'psx', 'msx', 'msx2', 'msx2plus', 'zxs', 'sg1000', 'coleco', 'cpc', 'konami', 'gx400', 'cdi', 'megacd', 's32x', 'xboard', 'yboard', 'sys24', 'saturn'},
    # Libretro-thumbnails folders and the shared box-art provider tables (retrorecomp/artwork.py): every machine has one
    # since 1.7.0 (the Capcom boards use the MAME thumbnails). The Sega Saturn (in development): its catalogue pages are
    # not read yet, and nothing of it is published.
    'artwork': {'saturn'},
    # Per-console reader of the local library for the memory window (retrorecomp/memory_view.py). The PC Engine
    # keeps no per-ROM library record (its report is conversion-report.json beside the game), so there is nothing to summarise.
    # The Game Boy Advance keeps its paths in library/gba/<sha256>/<engine revision>/paths.json and no per-ROM summary.
    # The PC Engine CD keeps its observations in its own library folder and no per-ROM summary yet (stage 1 of its profile).
    # The Konami boards and the Sega System 16 and 18 (in development) keep no record yet.
    # The Philips CD-i and the Mega-CD (in development): no conversion writes a library record yet, so there is nothing to summarise.
    # The Sega System 32 (in development): the shared arcade loop keeps what a set's runs observed, and no summary reads it yet.
    # The Sega Saturn (in development): no conversion writes a library record yet.
    'memory_view': {'cps1', 'cps2', 'konami', 'gx400', 'sys16', 'sys18', 'pce', 'pcecd', 'gba', 'psx', 'cdi', 'sys32', 'megacd', 's32x', 'xboard', 'yboard', 'sys24', 'saturn'},
    # Path sharing (gate G16) for a supported machine. Arthur, 14 Nov 2026: a machine on which sharing paths serves no purpose
    # does not share them and can still leave the experimental status. A console is listed here only on the measured evidence
    # of its panel (received paths would add no native instruction and save no conversion pass, or a gain Arthur judges too small to be
    # worth it, 15 Nov 2026), written in its
    # QUALIFICATION.md entry, with G16 `-`; it then stays out of path_profiles.SHARED_SYSTEMS.
    # MSX and MSX2: the 16-game panel of 14 November 2026 learns only BIOS hooks built in RAM (C3 nn nn C9), none in the cartridge
    # (QUALIFICATION.md, "MSX and MSX2 (14 November 2026)").
    # Nintendo 64: declined by Arthur (15 November 2026) because the gain is small, not because it is nil: received paths would make native
    # what a Standard conversion leaves on the interpreter beyond its own routes, 2.3 % to 11.5 % of a play route's instructions on the
    # panel (QUALIFICATION.md, "Nintendo 64: evidence behind its column"); « Ça me paraît bien faible pour partager les chemins. »
    # The Amiga 1200 was listed here from 1.7.8, not shared for now pending a measure; it shares from 1.7.9 on Arthur's word of 16 November 2026
    # (« Je préfère que tu mettes en place directement le partage de chemin pour l'Amiga 500 et 1200 »), the measure cancelled.
    # The SG-1000 and the ColecoVision: declined on the panel's evidence (22 November 2026, under Arthur's rule of 14 Nov, « useless sharing → no
    # sharing »): the 16 games of their two panels learn no pattern (learned_patterns 0, every learning pass 0 interpreted steps) and reach 0
    # interpreted steps on every route, so a received path would add no native instruction and save no pass (QUALIFICATION.md,
    # "SG-1000 and ColecoVision (22 November 2026"), with G16 `-`.
    # The Amstrad CPC (27 November 2026, same rule): on three disks beyond its panel (Carrier Command, Dark Side, Rigel's Revenge) the
    # patterns a conversion learned, given back to a fresh one, add no native instruction (the same native steps, 0 interpreted either
    # way) and save one learning pass, about 12 to 15 s of a 60 to 95 s conversion (QUALIFICATION.md, "Amstrad CPC"), with G16 `-`.
    # The ZX Spectrum: declined on its measure of 27 November 2026, under the same rule. The native code each of the six delivered games
    # learned at the Standard level replayed the two 18,000-frame long routes a deeper level adds: 0.000 % to 0.089 % of the instructions
    # ran on the interpreter, which is all a received path could make native (QUALIFICATION.md, "ZX Spectrum, the exit"), with G16 `-`.
    # The PC Engine CD: declined for this release on its measure of 27 November 2026, the owner's to confirm: a received module of the same disc adds no
    # native instruction (same routes, same hashes, 0 interpreted either way) and saves the second learning pass (Ys Book I & II 2,144 s to 1,629 s, The Addams
    # Family 2,158 s to 1,710 s), and no path format can carry it yet: a disc's code runs from the CD RAM, which the PC Engine's records (offsets in the card)
    # do not name, and its bytes cannot travel (QUALIFICATION.md, "PC Engine CD, the exit"), with G16 `-`.
    'path_sharing': {'msx', 'msx2', 'n64', 'sg1000', 'coleco', 'cpc', 'zxs', 'pcecd'},
    # A runtime-feedback kind: a machine in development that records nothing yet may wait for it. Since 1.15.0 a new machine
    # declares its own number, 32 to 255, in its profile (RR_FB_MAX_KIND, native/runtime_feedback.h, takes no more names), so no
    # other machine's stamp moves (stamps after 1.15.0, P3). The ZX Spectrum, SG-1000, ColecoVision and Amstrad CPC hold 28 to
    # 31, reserved together in 1.10.0 (a kind obliges no record: the MSX family records nothing under 26 and 27).
    # A kind number belongs to its machine's own file, so a new machine needs a record format, not a new number (docs/NEW_MACHINE.md): the eight boards of the
    # arcade player share one since 3 December 2026 (tests/test_system_profiles.py, FEEDBACK_FAMILIES).
    # The Sega 32X (in development): its format is chosen, nothing is recorded yet.
    # The Sega Saturn (in development): its engine keeps its own execution map; nothing is recorded yet.
    'feedback_kind': {'s32x', 'saturn'},
}
# An emulated machine (SystemProfile.emulated) is not recompiled: its profile gives the reason in a sentence, and the registry
# asks it for no CPU, path profile, scan level, feedback kind or quick-state family, no qualification column (it is a category
# apart from the matrix of recompiled consoles) and no recompilation campaign, baseline or release reader. Adventure (ScummVM):
# also no random pad routes (the games are played with the pointer) and no library record to summarise (nothing is learned).
DECLINED['random_routes'] |= {'scummvm'}
DECLINED['memory_view'] |= {'scummvm'}

QUALIFICATION_CELLS = set('YPN?-')


def _text(path: str) -> str:
    return (REPO / path).read_text(encoding='utf-8')


def _qualification_matrix() -> dict:
    """{console id: {gate: cell}} from the status matrix of docs/QUALIFICATION.md."""
    lines = _text('docs/QUALIFICATION.md').splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith('| Gate |'))
    ids = [cell.strip() for cell in lines[header].strip('|').split('|')][1:]
    matrix = {system: {} for system in ids}
    for line in lines[header + 2:]:
        if not line.startswith('| G'):
            break
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        for system, cell in zip(ids, cells[1:]):
            matrix[system][cells[0]] = cell
    return matrix


def _gui_builds_the_tab(source: str, system: str) -> bool:
    """The options panel of gui.py builds a tab for this console: the generic page over the registered profiles
    (1.6.3), else a call or a loop over a tuple of ids."""
    if 'self.build_console_tab(profile, tab, checkbox)' in source or 'self.build_console_tab(profile, page_of(profile), checkbox)' in source:
        return system in {profile.id for profile in ALL_PROFILES}
    # Since 27 November 2026 the pages are built when first shown: one page per registered profile, each built by
    # build_console_tab (tests/test_toolbar.py OptionsPagesBuiltWhenShown builds every one of them in a real window).
    # Since 6 December 2026 the pages are the third column, sorted by title (`ordered` is PROFILES sorted), each built by
    # build_console_tab(profiles[...]).
    lazy = bool(re.search(r'pages = \[\(profile\.id, profile\.options_tab, ttk\.Frame\(\w+\)\) for profile in (PROFILES|ordered)\]', source)
                and ('self.build_console_tab(PROFILES[index], ' in source
                     or 'self.build_console_tab(profiles[pages[index][0]], ' in source))
    if lazy:
        return system in {profile.id for profile in ALL_PROFILES}
    quoted = r"""['"]%s['"]""" % re.escape(system)
    call = re.search(r'build_scan_options\([^)\n]*' + quoted + r'[^)\n]*\)', source)
    loop = re.search(r'for \w+ in \([^)\n]*' + quoted + r'[^)\n]*\)\s*:', source)
    return bool(call or loop)


def _module_leaf(profile: SystemProfile) -> str:
    return type(profile).__module__.rsplit('.', 1)[-1]


def _public_files() -> set:
    import prepare_publication
    return set(prepare_publication.PUBLIC_FILES)


class RegistryTests(unittest.TestCase):


    def test_the_declined_registries_name_known_machines_and_are_still_true(self):
        from retrorecomp import artwork
        ids = set(system_ids())
        for registry, declined in DECLINED.items():
            self.assertLessEqual(declined, ids, registry)
        self.assertTrue(DECLINED['random_routes'].isdisjoint(random_routes.CONSOLES))
        self.assertTrue(DECLINED['artwork'].isdisjoint(artwork.REPOSITORIES))
        # A machine waiting for its feedback kind records nothing and is still experimental.
        waiting = [profile for profile in ALL_PROFILES if profile.id in DECLINED['feedback_kind']]
        self.assertTrue(all(not profile.feedback_kinds and profile.status == 'experimental' for profile in waiting))

    def test_the_qualification_matrix_has_one_column_per_machine_and_no_stranger(self):
        # An emulated machine is a category apart from the matrix of the recompiled consoles.
        recompiled = {profile.id for profile in ALL_PROFILES if not getattr(profile, 'emulated', '')}
        self.assertEqual(set(_qualification_matrix()), recompiled)

    def test_the_lints_and_tools_list_exactly_the_machines_of_the_profiles(self):
        ids = set(system_ids())
        self.assertEqual({system for system, _ in status_lint.CONSOLES}, ids)
        self.assertEqual(set(status_lint.ALIASES), ids)
        self.assertEqual(set(release_check.CONSOLES), ids)
        self.assertEqual(set(release_check.READERS), ids)
        self.assertEqual(set(campaign.DEFAULT_FOLDERS), ids)
        self.assertEqual(set(std_baseline.SYSTEMS), ids)
        recompiled = {profile.id for profile in ALL_PROFILES if not getattr(profile, 'emulated', '')}
        self.assertEqual(set(path_profiles.SYSTEMS), recompiled)     # an emulated machine learns no path
        self.assertEqual(set(report_schema._SHAPES), ids)
        self.assertEqual(set(path_profiles.SYSTEM_SECTIONS), recompiled)
        self.assertLessEqual(set(path_profiles.SHARED_SYSTEMS), ids)
        self.assertLessEqual(set(hostkit.ADAPTERS), ids)


class CommandLineHelpTests(unittest.TestCase):
    def test_a_firmware_path_flag_has_its_own_help_not_the_raw_label_key(self):
        import RetroRecomp
        from retrorecomp.paths import console_options
        for profile, key in console_options('path'):
            with self.subTest(option=key.name):
                self.assertIn(key.name, RetroRecomp._PATH_HELP, f'--{key.name.replace("_", "-")} has no help text of its own: --help would show the label key {key.label!r}')


class FrozenAvailabilityTests(unittest.TestCase):
    """A frozen converter keeps its Python modules inside the executable: a machine that asks for a .py file to say it is
    available refuses every game once packaged, and only a release check sees it (the Amiga in 1.7.0, the PlayStation in 1.7.1)."""

    def test_no_machine_asks_for_a_python_file_to_be_available(self):
        for source in sorted((REPO / 'retrorecomp').glob('*.py')):
            tree = ast.parse(source.read_text(encoding='utf-8'))
            for node in tree.body:
                named = (isinstance(node, ast.FunctionDef) and node.name == 'converter_available') or (
                    isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'CONVERTER_FILES' for t in node.targets))
                if not named:
                    continue
                docstring = ast.get_docstring(node) if isinstance(node, ast.FunctionDef) else None
                for value in ast.walk(node):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value != docstring:
                        self.assertFalse(value.value.endswith('.py'), f'{source.name}: {value.value}')


if __name__ == '__main__':
    unittest.main()
