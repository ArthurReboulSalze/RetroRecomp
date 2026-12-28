"""Conservative export receipts. Unknown/old evidence always regenerates.

A request has a game part (everything that decides which code is discovered,
translated and validated) and a host part (the player shell: menus, text,
artwork, notices; see docs/UPGRADES.md). An export whose game part still
matches, with no new hints, is upgraded without rediscovery.
"""
import hashlib
import json
from .feedback import ingest
from .library import file_sha256
from .machine_cores import BANKED_MODE, FUNCTIONS_MODE
from .systems import get_profile, unsigned_option_keys


digest = file_sha256


# The revision of the judgment (Arthur's review, 1 December 2026). The judge modules (stamp_inputs.JUDGE_MODULES: this one,
# batch, scan_levels, random_routes, paths) are in no stamp, so a fix to one of them changes no stamp and leaves every earlier
# « current » verdict standing. Raising this number on purpose puts it in every request's game part: every export is then
# converted again in full at its next batch or Reconvert (docs/UPGRADES.md, "Roles"). Raise it only for a fix whose earlier
# verdicts must not stand (an export judged current that was not); a plain change of a judge leaves it.
JUDGE_REVISION = 1

# The keys a request's game part gained after a release, each with the last release that wrote requests without it, and the
# value an older request stood for (None: none). A receipt of that release or an earlier one, whose game stamp
# LEGACY_GAME_STAMPS lists, is compared with the game part as that release wrote it: the key left out (`legacy_shapes`).
# A key with a value is left out only while today's value is that one: raising JUDGE_REVISION still overturns the older
# receipts. The comparison with a receipt of the running release stays strict (every key). A change that adds a key to the
# game part records it here in the same change, with the release before it; tests/test_legacy_request_shape.py fails
# otherwise, against the request the real previous release wrote.
GAME_KEYS_ADDED = {
    # The machine's discovery budget at the level converted (scan_levels.budget), first written after 1.11.2.
    'scan_budget': ('1.11.2', None),
    # The judge revision, first written after 1.11.2: the receipts of 1.11.2 and before stand for revision 1.
    'judge': ('1.11.2', 1),
    # The record of an arcade set in its catalogue (catalogue_record, written by the profiles of the eleven machines that read
    # a catalogue), first written after 1.12.1: the catalogue file itself was in those machines' game stamps before.
    'catalogue': ('1.12.1', None),
    # What the per-game tables say of the game (request_rows.py: its gun, its board, its profile...), first written after
    # 1.12.1: the tables were in the machines' game stamps before. Only a game a table names has the key.
    'rows': ('1.12.1', None),
    # PAL or NTSC as the file's name proposes it (request_rows.hold_standard: NES, Master System, SG-1000, ColecoVision), first
    # written after 1.12.1.
    'proposed_standard': ('1.12.1', None),
}

# The keys a request's game part lost after a release, each with the last release that wrote it, the values it could hold,
# and the machines whose converter read it then. On every other machine the key said nothing of the game: an earlier request
# that holds any of those values stands for today's request without it (`former_shapes`). A machine that read it is left to
# today's request, which writes the key itself for the mode it converts with (machine_cores.resolve).
# Only a key with a closed set of values can be put back. One that held a hash, a number or a table cannot be rebuilt: record
# it with no value, which converts every export holding it in full, and declare that in docs/UPGRADES.md. A change that
# removes a key records it here in the same change; tests/test_legacy_request_shape.py fails otherwise, with no tag needed.
GAME_KEYS_REMOVED = {
    # The global mode of the Master System / Game Gear build, in every machine's request up to 1.15.1. The readers are the
    # machines of 1.15.1 whose converter read it: history, written by hand, which no later core or machine changes.
    'backend': ('1.15.1', (BANKED_MODE, FUNCTIONS_MODE), ('sms', 'gg')),
}

# Request settings that only shape the player shell or the published file.
HOST_SETTINGS = frozenset(('language', 'icon_tags', 'online_cover', 'use_cover', 'prefer_3d',
                           'cover_reference', 'cover', 'title', 'host_inputs', 'build_inputs', 'build_toolchain'))


def _hash(settings):
    return hashlib.sha256(json.dumps(settings, sort_keys=True, default=str).encode()).hexdigest()


def _release(version: str) -> tuple:
    return tuple(int(part) for part in version.split('.'))


def legacy_shapes(game: dict) -> list:
    """The game part as each earlier release wrote it: today's form (a listed release that writes every key), then, for each
    release of GAME_KEYS_ADDED, the form without the keys added after it. None of the older forms when today's value of a key
    differs from the value its absence stood for."""
    shapes = [game]
    for release in sorted({since for since, _ in GAME_KEYS_ADDED.values()}, key=_release):
        shape = dict(game)
        for key, (since, implied) in GAME_KEYS_ADDED.items():
            if _release(since) < _release(release):
                continue
            if implied is not None and game.get(key) != implied:
                shape = None
                break
            shape.pop(key, None)
        if shape is not None and shape not in shapes:
            shapes.append(shape)
    return shapes


def former_shapes(game: dict) -> list:
    """`game` (the settings of a request, or their game part) as a release of GAME_KEYS_REMOVED wrote it: each removed key
    it lacks put back, in each value of that key's closed set, for a machine that never read it. `game` itself is not among
    them. A key recorded with no value (an open set) gives no form."""
    shapes = [game]
    for key, (_, values, readers) in GAME_KEYS_REMOVED.items():
        if game.get('system') not in readers:
            shapes += [{**shape, key: value} for shape in shapes if key not in shape for value in values]
    return shapes[1:]


def request_parts(item, options):
    """The whole request signature, plus its game and host parts."""
    from .platforms import target_id
    # Options that only size the work or name firmware (the profiles'
    # option_keys with signature=False), plus the generic firmware key.
    unsigned = unsigned_option_keys() | {'bios'}
    settings = {key: value for key, value in options.items() if key not in unsigned}
    settings['target'] = target_id()
    # Which toolchain builds now (toolchain.identity, 1.15.2): in the host part, so an export another one built is upgraded
    # (built again, no rediscovery), never current; a Linux game built offline with gcc is rebuilt once Retro-Anvil is there.
    from .toolchain import identity
    settings['build_toolchain'] = identity()
    # What discovery ran with: the machine's budget at the level converted (scan_levels.budget). The batch resolves the level,
    # passes and frames before it asks for the request; a budget change reconverts the exports of that machine and level only.
    from .scan_levels import LEVELS, budget
    level = settings.get('scan_level') or 'standard'
    if level in LEVELS:
        settings['scan_budget'] = budget(item.system, level, settings.get('frames'))
    settings['judge'] = JUDGE_REVISION
    # The console's own identity (X68000 machine, Neo Geo BIOS), if it has one.
    profile = get_profile(item.system)
    profile.request_identity(item, options, settings)
    if options.get('use_cover', True):
        from .cover_settings import load_settings
        from .cover_references import find as cover_reference
        settings['prefer_3d'] = load_settings().get('box_3d', False)
        # A game folder (Adventure (ScummVM)) is identified by item.sha256 (its names and sizes), never hashed as a file.
        reference = (cover_reference(item.system, digest(item.path) if item.path.is_file() else item.sha256, item.path.stem,
                                    prefer3d=settings['prefer_3d']) if not item.cover else None)
        settings['cover_reference'] = reference['revision'] if reference else None
    from .compilation_inputs import knowledge_stamp, legacy_game_stamps, role_stamps
    # A machine with stamp units (retrorecomp/stamp_units.py): the stamps of this game's unit, from the set its request names
    # (`catalogue`), so a new board of the machine moves no other board's games. A file that is none of its sets is refused
    # here, as its conversion would refuse it.
    # A machine of several cores (machine_cores.py): the unit of the core the request names, '' for the primary core, which is
    # the whole machine. The knowledge part of another core is its name, and what the bases hold of this game when it reads them (`Core.imported`).
    from .stamp_units import unit_of
    from . import machine_cores
    core_unit = machine_cores.unit(item.system, settings)
    unit = unit_of(item.system, settings.get('catalogue')) or core_unit
    stamps = role_stamps(item.system, unit) if unit else role_stamps(item.system)
    known = (knowledge_stamp(item.system, profile.knowledge_identity(item, settings), if_any=bool(core_unit))
             if machine_cores.reads_imported(item.system, settings) else '')
    settings['knowledge'] = f'core:{core_unit}{known and ":" + known}' if core_unit else known
    settings.update(engine=stamps['game'], host_inputs=stamps['host'], build_inputs=stamps.get('build', ''),
                    title=item.title, system=item.system, rom=item.sha256,
                    cover=digest(item.cover) if item.cover else None)
    game = {k: v for k, v in settings.items() if k not in HOST_SETTINGS}

    # A profile that derives part of its request from today's game stamp (the X68000's SDK stamp) says how to derive it from a
    # listed one: `legacy_identity(settings, game_stamp)`. An optional method of the machine's own profile, not a base hook,
    # so that it moves only that machine's game stamp (systems/hooks.py is a game input of every machine).
    derive = getattr(profile, 'legacy_identity', None)

    def legacy(stamp, shape):
        # One earlier form of the game part: `shape` (legacy_shapes) with that release's game stamp, and what the console
        # derives from it.
        earlier = {**shape, 'engine': stamp}
        if derive:
            derive(earlier, stamp)
        return _hash(earlier)
    listed = legacy_game_stamps(item.system, unit) if unit else legacy_game_stamps(item.system)
    shapes = legacy_shapes(game)
    shapes += [former for shape in shapes for former in former_shapes(shape)]
    return {'request': _hash(settings), 'game': _hash(game),
            'host': _hash({k: v for k, v in settings.items() if k in HOST_SETTINGS}),
            # The game part an earlier release would have written for this same request: its listed game stamp, what the console
            # derives from it (legacy, above) and the keys that release wrote (GAME_KEYS_ADDED). Only a listed stamp is ever
            # accepted, so each form belongs to one release.
            'legacy_games': list(dict.fromkeys(legacy(stamp, shape) for stamp in listed for shape in shapes)),
            # The same game, written with a key since removed (former_shapes): today's game stamp, so nothing is listed. An
            # export holding one is upgraded like one whose game part is today's, never current.
            'former_games': [legacy(stamps['game'], shape) for shape in former_shapes(game)],
            # The same whole request, written with a key since removed: an export holding one, with nothing else moved, is
            # current.
            'former_requests': [_hash(shape) for shape in former_shapes(settings)]}


def request(item, options):
    return request_parts(item, options)['request']


def feedback(report):
    return report.get('runtime_feedback') or report.get('runtime_data', {}).get('runtime_feedback', {})


def _no_new_hints(item, report, report_path, emit):
    previous = feedback(report)
    from . import core_records, machine_cores
    if machine_cores.unknown_core(item.system, report):
        return False                                    # a removed core: converted again, and no core's records touched
    own = machine_cores.core_of_report(item.system, report)
    if core_records.side(item.system, own):             # its core's records only
        return core_records.ingest(item.system, previous['identity'], own, report_path.parent,
                                   emit=emit)['fingerprint'] == previous['fingerprint']
    latest = ingest(item.system, previous['identity'], report_path.parent, emit=emit)
    if latest['fingerprint'] != previous['fingerprint']:
        return False
    if previous.get('aes'):
        aes = previous['aes']
        if ingest(item.system, aes['identity'], report_path.parent, emit=emit)['fingerprint'] != aes['fingerprint']:
            return False
    return True


def published_was_replayed(report, published_sha256) -> bool:
    """The publication check the next conversion makes. The exported file is the one the conversion replayed
    (`packed_candidate_sha256`), that file with its identity trailer appended (`identity_trailer`, whose `program_sha256`
    is the replayed file's: export_identity), or one of those with only covers applied to it since (`cover_applied`, whose
    chain starts at that file: cover_apply). A report without a replayed-file hash makes no such claim."""
    candidate = report.get('packed_candidate_sha256')
    if candidate is None or published_sha256 == candidate:
        return True
    trailer = report.get('identity_trailer')
    carried = (trailer.get('sha256') if isinstance(trailer, dict) and trailer.get('program_sha256') == candidate
               and isinstance(trailer.get('sha256'), str) else None)
    if carried is not None and published_sha256 == carried:
        return True
    starts = {candidate, carried} - {None}
    cover = report.get('cover_applied')
    return (isinstance(cover, dict) and cover.get('new_sha256') == published_sha256
            and bool(starts & {cover.get('previous_sha256'), cover.get('first_previous_sha256')}))


def _own_export(item, target, report, receipt):
    if report['rom']['sha256'] != item.sha256 or report['executable'] != target.name:
        return False
    published = digest(target)
    return receipt['sha256'] == published and published_was_replayed(report, published)


def current(item, target, report_path, signature, emit, former=()):
    """The report of an export that is left as it is, else None. `former` holds the signatures that say the same as
    `signature` (request_parts 'former_requests')."""
    try:
        report = json.loads(report_path.read_text(encoding='utf-8'))
        receipt = report['export_receipt']
        # Only the receipt this release writes (schema 3): those of releases before 1.6.0 are not current.
        if (receipt.get('schema') != 3 or
                receipt['request'] not in (signature, *former) or not _own_export(item, target, report, receipt)
                or not _identity_current(report)):
            return None
        if not feedback(report) and not get_profile(item.system).records_play:
            return report               # its games record nothing: there is never a hint to learn from (an upgrade stays refused below)
        return report if _no_new_hints(item, report, report_path, emit) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):       # AttributeError: a part that is no object
        return None


def _identity_current(report) -> bool:
    """False for an export whose simulation identity follows older rules (simulation_identity.SCHEMA): the multiplayer
    room could never match it with a new export, so it is converted again. A report without the record is as before."""
    from .simulation_identity import REPORT_KEY, SCHEMA
    record = report.get(REPORT_KEY)
    return not isinstance(record, dict) or record.get('schema') == SCHEMA


def upgradable(item, target, report_path, parts, emit):
    """The previous report when only host or build inputs changed: same game part
    (code, settings, knowledge), the exact EXE it published, a passed validation
    and no new gameplay hints. Older receipts have no game part: full conversion.

    A receipt carrying a game part listed in LEGACY_GAME_STAMPS is accepted too,
    even if nothing else changed: it is never current, always rebuilt. The
    returned report then names the release that wrote it under 'legacy_release'."""
    try:
        report = json.loads(report_path.read_text(encoding='utf-8'))
        receipt = report['export_receipt']
        legacy = receipt.get('game') in parts.get('legacy_games', ())
        former = receipt.get('game') in parts.get('former_games', ())
        if (receipt.get('schema') != 3 or not (receipt.get('game') == parts['game'] or former or legacy)
                or (receipt.get('host') == parts['host'] and not (former or legacy))
                or not _own_export(item, target, report, receipt) or not _identity_current(report)
                or report.get('native_validation', {}).get('passed') is False):
            return None
        if not _no_new_hints(item, report, report_path, emit):
            return None
        return {**report, 'legacy_release': str(report.get('version'))} if legacy else report
    except (OSError, ValueError, KeyError, TypeError, AttributeError):       # AttributeError: a part that is no object
        return None


def report_scan_level(report):
    """The scan level a report was converted at: the top-level `scan_level` every writer carries, or the schema-2
    `scan.level`. 'standard' when none."""
    scan = report.get('scan')
    for level in (report.get('scan_level'), scan.get('level') if isinstance(scan, dict) else None):
        if isinstance(level, str) and level:
            return level
    return 'standard'


def upgrade_record(previous):
    """What an upgraded export inherits: the original discovery, kept across
    successive upgrades, with its own checks (and any fallback they met)."""
    legacy = previous.get('legacy_release')
    origin = previous.get('upgrade', {}).get('discovery') or {
        'version': previous.get('version'), 'created_utc': previous.get('created_utc'),
        'scan_level': report_scan_level(previous),
        'final_checks': previous.get('final_checks', [])}
    reason = ('Only player-shell inputs changed and no new paths were found; '
              'the code was rebuilt from the paths already learned and checked on quick routes.')
    if legacy:
        reason = (f'Exported by Retro-Recomp {legacy}, whose game code is listed as equivalent: only how the game is '
                  'built changed. The code was rebuilt from the paths already learned and checked on quick routes.')
    return {'reason': reason, 'check_level': 'quick', 'discovery': origin,
            **({'from_release': legacy} if legacy else {})}
