"""The command line's own commands: `games`, `play`, `covers`, `sync` and `profile` (docs/COMMAND_LINE.md).

Each one calls the functions the windows call, never a copy of them: the games list's scan (compiled_games.scan and
refresh_changed), its launch (game_logs.new_game_log and game_profiles.launch_environment), the front-end's box-art search
(game_details.Cards.online_cover) and the window's cover apply (cover_apply.plan and apply_cover), the Knowledge menu's sync
(base_sync) and the custom-settings line (game_profiles.tick). `doctor` is in cli_doctor.py.

Every command returns its exit code (cli_support) and says its answer through `cli_support.emit`, so `--json` prints the
versioned envelope for all of them. Interface module (no game reads it).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from . import cli_support as cli
from .compiled_games import STATUSES
from .cli_support import Ambiguous
from .hidden_runs import REAL_PADS_OFF
from .throttle import Throttle

PLAY_TIMEOUT_CODE = 124       # the code of `play --timeout` when the game had to be stopped (the one of coreutils' timeout)
# A headless play (an agent's) never loads or writes the game's last session: it marks the save beside a waiting one (docs/HOST_KIT.md D38).
# Nor does it hear the PC's pads: someone may be playing another game with them.
HEADLESS_ENVIRONMENT = {'SDL_VIDEODRIVER': 'offscreen', 'SDL_AUDIODRIVER': 'dummy', 'RETRORECOMP_NO_RESUME': '1', **REAL_PADS_OFF}


# ---- the collection ----------------------------------------------------------------------------------------------------

def load_inventory(scan: bool = False):
    """The games list's inventory (datas/settings/compiled-games.json). `scan` runs the list's own scan first (the « Scan games »
    button: the default folders, the folders added in the window, the saved ROM and feedback folders); an empty inventory is
    scanned once, so a first call on a fresh install still finds the games. Returns (inventory, preferences)."""
    from .compiled_games import Inventory, default_roots, refresh_changed, scan as scan_games
    from .paths import load_preferences
    inventory, preferences = Inventory(), load_preferences()
    if scan or not inventory.snapshot():
        scan_games(inventory, [*default_roots(preferences), *map(Path, inventory.roots)], preferences)
        inventory.save()
    else:
        refresh_changed(inventory, preferences)
    return inventory, preferences


def machine_name(system: str) -> str:
    try:
        from .systems import get_profile
        return get_profile(system).name
    except (KeyError, ValueError):
        return system


def game_core(game):
    """(what `--core` takes for the core an export was built with, its name with whose it is), from its report. No id for a machine that offers
    one core here: nothing to choose. (None, None) for an unreadable report and for a core this version does not declare."""
    from . import machine_cores
    if not machine_cores.cores(game.system):
        only = machine_cores.ONE_CORE.get(game.system)
        return None, only.label if only and game.core != machine_cores.NOT_KNOWN else None         # (the list read its report)
    if not game.report:
        return None, None
    try:
        report = json.loads(Path(game.report).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, None
    core = machine_cores.core_of_report(game.system, report) if isinstance(report, dict) else None
    if core is None:
        return None, None
    # one core offered here, which made the game: the PlayStation where its second one is not (Linux)
    chosen = core != machine_cores.primary(game.system) or len(machine_cores.offered(game.system)) > 1
    return core.id if chosen else None, core.label


def core_memories(system: str, rom) -> list:
    """What each core of a machine that offers several learned of one ROM, each from its own library
    (machine_cores.library_root); empty for a machine with one core."""
    from . import core_records, machine_cores
    offered = machine_cores.offered(system)
    if len(offered) < 2:
        return []
    return [{'core': core.id, 'core_name': core.label, **core_records.memory(rom, core).summary()} for core in offered]


def manifest_core(system: str, rom_sha256: str, manifest: Path, asked: str | None):
    """The core whose library `memory --import-manifest` writes into: --core; else the one that built the export the manifest
    comes from (the conversion-report.json beside it, when it is this ROM's); else the one saved in Options, by the rule of
    the window (machine_cores.chosen). None for a machine without cores; ValueError for a core this version does not have."""
    from . import machine_cores
    from .paths import load_preferences
    if not machine_cores.cores(system):
        return None
    if asked:
        return machine_cores.named(system, asked)
    try:
        report = json.loads((manifest.parent / 'conversion-report.json').read_text(encoding='utf-8'))
        beside = report['rom']['sha256'] == rom_sha256
    except (OSError, ValueError, KeyError, TypeError):
        beside = False
    if beside:
        core = machine_cores.core_of_report(system, report)
        if core is None:
            raise ValueError(f'{manifest.name} comes from an export built with a core this version does not have: '
                             'say which core takes it with --core.')
        return core
    saved = load_preferences()
    from .i18n import tr
    for used, machines in machine_cores.fallbacks(saved, {system}).items():
        print('Retro-Recomp: ' + tr('core_unavailable', 'en', machines=machines, core=used), file=sys.stderr)
    saved = machine_cores.usable(saved)
    name = machine_cores.option_name(system)
    return machine_cores.chosen(system, machine_cores.apply_default({name: saved.get(name), 'backend': machine_cores.former_backend(saved)}))


def core_games() -> list:
    """The games learned by the cores that are not their machine's primary one (the primary's are `memory`'s own list)."""
    from . import machine_cores
    from .library import list_games
    return [{'system': system, 'core': core.id, **game, **_compiled(Path(game['directory']))} for system in machine_cores.CORES
            for core in machine_cores.offered(system)[1:]
            for game in list_games(machine_cores.library_root(system, core))]


def _compiled(entry: Path) -> dict:
    """A library entry of a machine that keeps its games by identity alone, the Amiga's: its title, and how many pieces of code its conversion saw.
    {} for the other machines' entries, whose folder and `observations.log` say both."""
    try:
        record = json.loads((entry / 'compilation.json').read_text(encoding='utf-8'))
        if record.get('rom_sha256') != entry.name:
            return {}
        with (entry / 'converter-observations.txt').open(encoding='ascii') as lines:
            return {'title': str(record.get('title') or entry.name[:12]), 'observations': sum(1 for line in lines if line.strip())}
    except (OSError, ValueError, AttributeError):
        return {}


def core_entries(system: str, identity: str) -> list:
    """Each offered core of a machine that offers several, with what its library holds of one game kept by identity (the two Amigas)."""
    from . import machine_cores
    offered = machine_cores.offered(system)
    if len(offered) < 2:
        return []
    return [{'core': core.id, 'core_name': core.label,
             'observations': _compiled(machine_cores.library_root(system, core) / identity).get('observations', 0)} for core in offered]


def game_row(game) -> dict:
    """One game as `games --json` lists it: stable keys (those of the envelope's schema)."""
    from . import game_profiles
    core, core_name = game_core(game)
    return {'title': game.title, 'system': game.system, 'machine': machine_name(game.system), 'version': game.version,
            'core': core, 'core_name': core_name,
            'compatible': game.compatible, 'status': game.status, 'level': game.level, 'target': game.target,
            'executable': game.executable, 'report': game.report, 'exists': Path(game.executable).is_file(),
            'favorite': game.favorite, 'identity': game.identity, 'hints': game.hints,
            'custom_settings': game_profiles.active(game),
            'custom_settings_ticked': bool(game.custom_settings),
            'custom_settings_profile': game_profiles.has_profile(game.executable),
            'custom_settings_supported': game_profiles.supported(game)}


def select_games(inventory, system=None, status=None):
    games = [game for game in inventory.snapshot()
             if (not system or game.system in system) and (not status or game.status in status)]
    return sorted(games, key=lambda game: (game.system, game.title.casefold(), game.executable))


def _table(rows, columns) -> str:
    widths = [max(len(head), *(len(str(row[key])) for row in rows)) if rows else len(head) for head, key in columns]
    lines = ['  '.join(head.ljust(width) for (head, _), width in zip(columns, widths)).rstrip()]
    lines += ['  '.join(str(row[key]).ljust(width) for (_, key), width in zip(columns, widths)).rstrip() for row in rows]
    return '\n'.join(lines)


def cmd_games(args) -> int:
    inventory, _ = load_inventory(args.scan)
    games = select_games(inventory, args.system, args.status)
    rows = [game_row(game) for game in games]
    result = {'count': len(rows), 'games': rows, 'inventory': str(inventory.path)}

    def text(result):
        if not rows:
            return 'No game found. Convert one, or scan a folder from the window; `games --scan` looks again.'
        shown = [{**row, 'custom': 'yes' if row['custom_settings'] else '', 'file': row['executable'],
                  'core': row['core_name'] or ''} for row in rows]
        core = [('CORE', 'core')] if any(row['core'] for row in shown) else []
        return _table(shown, [('TITLE', 'title'), ('MACHINE', 'system'), *core, ('VERSION', 'version'), ('STATUS', 'status'),
                              ('LEVEL', 'level'), ('CUSTOM', 'custom'), ('EXECUTABLE', 'file')])
    return cli.emit(args, 'games', result, text)


# ---- play --------------------------------------------------------------------------------------------------------------

def resolve(args, inventory, name: str):
    """The game `name` stands for, or an error code already reported (an int)."""
    try:
        game = cli.find_game(inventory, name, getattr(args, 'system_one', None))
    except Ambiguous as many:
        choices = [{'title': g.title, 'system': g.system, 'executable': g.executable} for g in many.choices[:20]]
        return cli.fail(args, args.command, cli.REFUSED,
                        f'several games match "{name}": give the executable path, or --system. ' +
                        '; '.join(f"{c['title']} [{c['system']}] {c['executable']}" for c in choices),
                        {'matches': choices})
    if game is None:
        return cli.fail(args, args.command, cli.REFUSED, f'no game of the collection is called "{name}" '
                        '(`games` lists them; `games --scan` looks for new ones).')
    return game


def play_environment(game, profile=None, headless=False) -> tuple[dict, str | None]:
    """(the child's environment, the profile's file name or None). `profile` None follows the games list (the line ticked and
    the profile there); True asks for it, False refuses it. A multiplayer session never comes here."""
    import dataclasses
    from . import game_profiles
    if game is None:
        environment = dict(os.environ)
        environment.pop(game_profiles.ENV, None)
        environment.pop(game_profiles.SHARED_ENV, None)
    else:
        environment = game_profiles.launch_environment(game, profile=profile)
    if headless:
        environment.update(HEADLESS_ENVIRONMENT)
    return environment, environment.get(game_profiles.ENV)


def cmd_play(args, popen=subprocess.Popen) -> int:
    from .game_logs import new_game_log
    from .platforms import target_id
    from . import game_profiles
    inventory, _ = load_inventory(False)
    game = None
    path = Path(args.game).expanduser()
    if path.is_file():
        key = os.path.normcase(os.path.abspath(path))
        game = next((g for g in inventory.snapshot() if g.key == key), None)
    else:
        found = resolve(args, inventory, args.game)
        if isinstance(found, int):
            return found
        game, path = found, Path(found.executable)
    if not path.is_file():
        return cli.fail(args, 'play', cli.REFUSED, f'the executable is not there: {path}')
    if game is not None and game.target and game.target != target_id():
        return cli.fail(args, 'play', cli.REFUSED, f'"{game.title}" was built for {game.target}, not for this PC.')
    if args.profile and (game is None or not game_profiles.supported(game) or not game_profiles.has_profile(game.executable)):
        return cli.fail(args, 'play', cli.REFUSED, 'this game has no custom-settings profile: `profile GAME enable` makes one.')
    environment, profile_name = play_environment(game, args.profile, args.headless)
    if not args.headless:
        from .device_settings import share_devices
        share_devices(path)
    log = new_game_log(path)           # what the game says (datas/logs/games), kept small; None: nowhere
    output = open(log, 'wb') if log is not None else subprocess.DEVNULL
    try:
        process = popen([str(path)], cwd=path.parent, stdout=output, stderr=subprocess.STDOUT, env=environment)
    except OSError as error:
        return cli.fail(args, 'play', cli.REFUSED, f'the game cannot be started: {error}')
    finally:
        if log is not None:
            output.close()
    timed_out = False
    try:
        code = process.wait(timeout=args.timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        code = PLAY_TIMEOUT_CODE
    result = {'executable': str(path), 'title': game.title if game else path.stem, 'exit_code': code,
              'timed_out': timed_out, 'headless': bool(args.headless), 'custom_settings_profile': profile_name,
              'log': str(log) if log is not None else None}
    return cli.emit(args, 'play', result,
                    lambda r: f"Game log: {r['log']}" if r['log'] else 'No game log could be made.', code,
                    status='game_exit' if code else 'ok')


# ---- bundle ------------------------------------------------------------------------------------------------------------

def cmd_bundle(args, assemble=None) -> int:
    """Make a bundle (« Coffret », docs/BUNDLES.md) of games of the collection: no game is converted again; a game that cannot go
    in is left out and said (`refused`: its reason's key and words)."""
    from . import bundle
    from .i18n import tr
    inventory, _ = load_inventory(False)
    executables, reports, titles = [], [], []
    for name in args.games:
        path = Path(name).expanduser()
        game = None
        if path.is_file():
            key = os.path.normcase(os.path.abspath(path))
            game = next((g for g in inventory.snapshot() if g.key == key), None)
        else:
            found = resolve(args, inventory, name)
            if isinstance(found, int):
                return found
            game, path = found, Path(found.executable)
        executables.append(path)
        reports.append(game.report if game is not None and game.report else None)
        titles.append(game.title if game is not None else '')
    try:
        made = (assemble or bundle.assemble)(args.name, executables, reports=reports, titles=titles,
                                             emit=lambda text: None if getattr(args, 'json', False) else print(text))
    except bundle.BundleRefused as refusal:
        return cli.fail(args, 'bundle', cli.REFUSED, f'no bundle made: {tr(refusal.reason)}'
                        + (f' ({refusal.detail})' if refusal.detail and refusal.detail != refusal.reason else ''),
                        {'reason': refusal.reason})
    result = {'bundle': str(made.bundle), 'folder': str(made.folder), 'system': made.manifest['system'],
              'games': made.included, 'warnings': list(made.warnings),
              'refused': [{'title': t, 'executable': e, 'reason': r, 'words': tr(r)} for t, e, r in made.refused]}

    def text(result):
        lines = [tr('bundle_made', name=Path(result['bundle']).stem, count=len(result['games']))]
        lines += ['  ' + tr('bundle_left_out', title=row['title'], reason=row['words']) for row in result['refused']]
        lines += [f'  {warning}' for warning in result['warnings']]
        return '\n'.join(lines)
    return cli.emit(args, 'bundle', result, text)


# ---- covers ------------------------------------------------------------------------------------------------------------

def _has_card_cover(cards, game) -> bool:
    try:
        return (cards.folder(game) / 'cover.png').is_file()
    except (OSError, ValueError):
        return False


def cmd_covers(args) -> int:
    names = list(args.games)
    apply = bool(names) and names[0] == 'apply'
    if apply:
        names = names[1:]
    inventory, _ = load_inventory(False)
    chosen = []
    if names:
        for name in names:
            found = resolve(args, inventory, name)
            if isinstance(found, int):
                return found
            chosen.append(found)
    else:
        chosen = select_games(inventory, args.system)
    chosen = [game for game in chosen if game.status != 'missing']
    return covers_apply(args, chosen) if apply else covers_search(args, chosen)


def covers_search(args, chosen) -> int:
    """The front-end's search (game_details.Cards.online_cover: the game's own identity, boxes only, the host health table
    inside resolve_cover) for the games without a saved cover; `--all` searches the others again. One at a time; it stops
    when GitHub's hourly limit is spent (the hour it returns is said)."""
    from .artwork import GITHUB_API
    from .cover_sources import CoverServiceError, quota_returns
    from .game_details import Cards
    cards = Cards()
    # a box art the player removed is never searched again by itself
    wanted = [game for game in chosen if not cards.removed(game) and (args.all or not _has_card_cover(cards, game))]
    if args.limit:
        wanted = wanted[:args.limit]
    rows, counts = [], {'found': 0, 'not_found': 0, 'unavailable': 0, 'deferred': 0}
    returns = None
    say = cli.log_line(args)
    for number, game in enumerate(wanted, 1):
        row = {'title': game.title, 'system': game.system, 'identity': game.identity}
        returns = returns or quota_returns(GITHUB_API)
        if args.dry_run or returns:
            row['result'] = 'deferred' if returns else 'would_search'
            counts['deferred'] += bool(returns)
        else:
            try:
                cards.online_cover(game)
                row['result'] = 'found'
            except CoverServiceError as error:
                row['result'] = 'unavailable' if error.down or error.temporary else 'not_found'
            except OSError:
                row['result'] = 'unavailable'
            except Exception as error:              # the front-end's worker takes any failure as « no cover »
                from .game_logs import swallowed
                swallowed('cover search', error)
                row['result'] = 'not_found'
            counts[row['result']] += 1
            say(f"[{number}/{len(wanted)}] {game.title}: {row['result']}")
        rows.append(row)
    result = {'dry_run': bool(args.dry_run), 'candidates': len(wanted), **counts, 'games': rows,
              'github_limit_returns_at': time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(returns)) if returns else None}
    network_down = bool(wanted) and not args.dry_run and counts['unavailable'] == len(wanted)
    code = cli.NETWORK_UNAVAILABLE if network_down else cli.OK
    return cli.emit(args, 'covers', result, lambda r: (
        f"{r['candidates']} game(s) to search: {r['found']} found, {r['not_found']} not found, "
        f"{r['unavailable']} unreachable, {r['deferred']} waiting for GitHub's limit"
        + (f" (back at {r['github_limit_returns_at']})" if r['github_limit_returns_at'] else '')
        if not r['dry_run'] else
        '\n'.join(f"would search: {row['title']} [{row['system']}]" for row in r['games']) or 'nothing to search')
        , code)


def covers_apply(args, chosen) -> int:
    """`covers apply`: the cover each game's card holds goes into its executable's icon (cover_apply.apply_cover: its checks,
    a start check, the previous file kept for the undo). `--dry-run` lists what would change and writes nothing."""
    from . import cover_apply
    from .i18n import tr
    from .paths import data_directory
    plan = cover_apply.plan(chosen)
    describe = lambda game: {'title': game.title, 'system': game.system, 'executable': game.executable}
    result = {'dry_run': bool(args.dry_run), 'would_change': [describe(g) for g, _ in plan['ready']],
              'without_cover': [describe(g) for g in plan['without']], 'already_applied': [describe(g) for g in plan['same']],
              'busy': [describe(g) for g in plan['busy']], 'applied': [], 'refused': []}
    if not args.dry_run:
        work = data_directory() / 'cover-apply'
        work.mkdir(parents=True, exist_ok=True)
        say = cli.log_line(args)
        for game, image in plan['ready']:
            outcome = cover_apply.apply_cover(game, image, work=work, emit=say)
            if outcome.applied:
                result['applied'].append(describe(game))
            else:
                try:
                    reason = tr(outcome.reason) if outcome.reason else ''
                except KeyError:
                    reason = outcome.reason
                result['refused'].append({**describe(game), 'reason': outcome.reason, 'message': reason,
                                          'detail': outcome.detail})
    code = cli.OK if not result['refused'] else cli.REFUSED
    return cli.emit(args, 'covers', result, lambda r: (
        f"{len(r['would_change'])} would change" if r['dry_run'] else
        f"{len(r['applied'])} applied, {len(r['refused'])} left as they were") +
        f", {len(r['already_applied'])} already showing their cover, {len(r['without_cover'])} without a saved cover, "
        f"{len(r['busy'])} busy", code)


# ---- sync --------------------------------------------------------------------------------------------------------------

SYNC_EVERY = 5.0        # seconds between two lines of one step of the base's update


def base_steps(say, language: str = 'en'):
    """The steps of the base's update (`online.update_base`) as the window's own sentences (`sync` says them in English, `batch` in
    its --language): how much it downloads, one line when a step begins, one when it ends and at most one every SYNC_EVERY seconds
    between."""
    from .i18n import tr
    from .shared_batch import BASE_STEPS, plan_line, step_figures
    every = Throttle(SYNC_EVERY)

    def progress(stage, done, total):
        words = lambda key, **values: tr(key, language, **values).replace('\u2026', '...')     # a console may lack the character
        if stage == 'base_plan':
            say(plan_line(done, total, words))
        elif stage in BASE_STEPS:
            if not every.due(stage, final=lambda: done >= total):
                return
            say(words('prep_' + stage, **step_figures(stage, done, total, words)))
    return progress


def tool_steps(args, every: float = SYNC_EVERY):
    """(progress, step) for updater.install_kit_or_system, as the window's bridge gives them: the build tools' install said on
    the command line. Plain lines in --language when the strings exist (English otherwise; « ... » for « … », which a console
    may lack): one when a step begins, at most one every `every` seconds within a step, and the end of a download. Under
    --json, one JSON object a line and nothing else, {"event": "tools_progress", ...} with the bridge's fields ("step", or
    "label"; "done" and "total" when counted; "error" with the fallback) and the string's "key". Both go where progress goes
    (cli.log_line: stderr under --json), so stdout keeps the envelope alone."""
    import json
    import sys
    from .i18n import tr
    as_json = getattr(args, 'json', False)
    language = getattr(args, 'language', None) or 'en'
    say = cli.log_line(args)
    spaced = Throttle(every)

    def words(key, **values) -> str:
        return tr(key, language, **values).replace('\u2026', '...')

    def due(what, done=None, total=None) -> bool:
        return spaced.due(what, final=lambda: bool(total and done is not None and done >= total))

    def megabytes(done, total) -> str:
        return f'{done / 1048576:.1f} / {total / 1048576:.1f} MB' if total else f'{done / 1048576:.1f} MB'

    def progress(label, done, total):
        if not due(('download', label), done, total) or (as_json and sys.stderr is None):
            return                           # under --json with stderr closed: dropped, never on stdout (the envelope's)
        if as_json:
            print(json.dumps({'event': 'tools_progress', 'label': label, 'done': done, 'total': total}), file=sys.stderr, flush=True)
        else:
            say(words('tools_step_download', name=label) + ' ' + megabytes(done, total))

    def step(key, done=None, total=None, error=None, **values):
        if key == 'tools_step_fallback' and not error:
            from .anvil import NAME
            key, values = 'tools_step_system', {**values, 'name': NAME}   # nothing failed: the system's tools convert (`setup`: the kit)
        if not due(key, done, total) or (as_json and sys.stderr is None):
            return
        if as_json:
            fields = {'done': done, 'total': total} if total else {}
            fields.update({'error': error} if error else {})
            print(json.dumps({'event': 'tools_progress', 'key': key, 'step': words(key, **values), **fields}), file=sys.stderr,
                  flush=True)
        elif key == 'tools_step_fallback' and error:
            say(words('anvil_fallback_system', error=error))          # why, in the same sentence as the window's log
        else:
            say(words(key, **values) + (' ' + megabytes(done, total) if total else ''))
    return progress, step


def needs_compiler(items) -> bool:
    """A queued game will be compiled: one a machine recognised, not skipped, not refused (every machine compiles, an emulated
    one its runtime too). A run whose games are all refused needs no build tools."""
    return any(item.system and not (getattr(item, 'skipped', False) or getattr(item, 'unknown', False) or item.error)
               for item in items)


def _terminal(stream) -> bool:
    try:
        return stream is not None and stream.isatty()     # stdin is None when its descriptor was closed at start
    except (AttributeError, OSError, ValueError):
        return False


# The answers that mean « no » to the kit's question, in the eight interface languages (Enter, or anything else, is yes).
NO_ANSWERS = frozenset(('n', 'no', 'non', 'nein', 'nee', 'нет', 'н', 'いいえ', '否', '不'))


def ensure_build_tools(args, explicit: bool = False, items=None, answer=input) -> None:
    """Linux: install Retro-Anvil, the converter's build kit, when this computer needs it (updater.missing_build_tools says
    {'anvil': True}), as the window does through its bridge, with the same fallback rule (updater.install_kit_or_system).

    `setup` (`explicit`) installs at once. `convert`, `batch` and `recipe apply` (`items`: their queued games; nothing when
    none will be compiled) install without asking when no terminal is attached (a script, an agent) or under --json; at a
    terminal they use the system's tools when those are all there, without a question (run `setup` for the kit), and ask
    only when the kit is really needed. A « no » (or Ctrl-D) takes the system's tools when they are all there. The kit cannot
    come or is refused and the system's tools are not all there: ConversionError « Missing Linux build tools: <what> » (exit 3,
    the packages named). Ctrl-C at the question stops the command (exit 130). Nothing on Windows, where the window installs
    the portable tools, or when the kit is not offered (another processor, the system's tools asked for by name)."""
    import sys
    if os.name == 'nt' or (items is not None and not needs_compiler(items)):
        return
    from . import anvil, updater
    from .core import ConversionError
    if not updater.missing_build_tools().get('anvil'):
        return
    progress, step = tool_steps(args)
    use_kit = True
    at_terminal = not getattr(args, 'json', False) and _terminal(sys.stdin) and _terminal(sys.stderr)
    if not explicit and at_terminal:
        if not updater.system_build_tools_missing():
            use_kit = False                              # the kit is not needed: the system's tools convert, as before it
        else:
            from .i18n import tr
            question = tr('anvil_question', getattr(args, 'language', None) or 'en', name=anvil.NAME,
                          download=anvil.LINUX_BYTES // 1048576, installed=anvil.LINUX_INSTALLED_BYTES // 1048576)
            print(question.replace('\u2026', '...') + ' [Y/n] ', end='', file=sys.stderr, flush=True)   # seen with stdout in a file
            try:
                reply = answer('').strip().lower()
            except EOFError:
                reply = 'n'                                  # Ctrl-D: no
            except KeyboardInterrupt:
                print('', file=sys.stderr)
                raise SystemExit(130)
            use_kit = reply not in NO_ANSWERS
    if use_kit:
        step('tools_step_preparing')
    outcome, missing, error = updater.install_kit_or_system(progress, step, use_kit=use_kit)
    if outcome == 'missing':
        named = ', '.join(missing.get('packages') or missing.get('commands') or ())
        why = (f'{anvil.NAME} could not be installed: {error.rstrip(".")}' if error else
               f'{anvil.NAME} was not installed: run `setup` to install it')
        raise ConversionError(f'Missing Linux build tools: {named} ({why})')
    updater.use_installed_tools()


def cmd_sync(args, sync=None) -> int:
    from . import base_sync
    from .i18n import tr
    from .knowledge_exchange import base_facts
    from .shared_batch import update_problem
    inventory, preferences = load_inventory(False)
    say = cli.log_line(args)
    record = (sync or base_sync.sync)(inventory, preferences, threading.Event(), send=not args.no_send,
                                      say=lambda step: say({'base': 'Updating the shared base...',
                                                            'collect': 'Counting what can be sent...',
                                                            'send': 'Sending...'}[step]), progress=base_steps(say))
    base = record.get('base') or {}
    result = {'base_version': base.get('version'), 'base_previous': base.get('previous'),
              'base_downloaded_bytes': base.get('downloaded_bytes', 0), 'base_error': base.get('error'),
              'base_needed_bytes': base.get('needed_bytes'), 'base_free_bytes': base.get('free_bytes'),      # with the error 'room'
              # with 'host' (the file's host) and 'offline' (the service); the two sizes when a file was on its way
              'base_host': base.get('host'), 'base_received_bytes': base.get('received_bytes'), 'base_file_bytes': base.get('file_bytes'),
              'base_store': base_facts()['store'],
              'signed_in': record['signed_in'], 'sign_in_needed': record['sign_in_needed'],
              'pending_games': record['pending_games'], 'sent': record['sent'], 'error': record['error']}

    def text(r):
        problem = update_problem(base, lambda key, **values: tr(key, 'en', **values)) or r['base_error']
        lines = [f"Shared base: version {r['base_version']}" if not r['base_error'] else f"Shared base: {problem}"]
        if r['sign_in_needed']:
            lines.append('Not signed in: sending needs a sign-in (Knowledge menu in the window); the base is up to date.')
        elif r['sent'] is not None:
            lines.append(f"Sent: {r['sent'].get('games', 0)} game(s).")
        elif r['pending_games'] == 0:
            lines.append('Nothing new to send.')
        if r['error']:
            lines.append(f"Stopped: {r['error']}.")
        return '\n'.join(lines)
    code = cli.NETWORK_UNAVAILABLE if record['error'] == 'offline' else cli.FAILED if record['error'] else cli.OK
    return cli.emit(args, 'sync', result, text, code)


# ---- folder-icons ------------------------------------------------------------------------------------------------------

def place_folder_icons(args, games) -> None:
    """After `convert` and `batch`: the icons of the folders the games went to, when the option is on and `--no-folder-icons` was not
    given. Never an error or a change of the exit code (the machine's picture may take a few seconds to fetch, once)."""
    if getattr(args, 'no_folder_icons', False):
        return
    from . import folder_icons
    try:
        folder_icons.settle()
        _clean_folder_icons()
        pairs = [(game['executable'], game['system']) for game in games
                 if game.get('status') in ('success', 'current') and game.get('executable') and game.get('system')]
        # once for every distinct folder, not once a game; the player's « online covers » choice and `--no-online-cover` rule the network
        folder_icons.after_conversions(pairs, online=folder_icons.online() and not getattr(args, 'no_online_cover', False))
    except Exception:  # noqa: BLE001 - an icon is never worth a conversion
        pass


def _clean_folder_icons() -> None:
    """The cleaning 1.21 has still to do, as the window tries it at its start; its lines go to the error stream."""
    from . import folder_icons
    report = folder_icons.clean_pending()
    if report and report.removed:
        print(folder_icons.taken_away(report), file=sys.stderr)
    said = folder_icons.to_say(report)
    if said:
        print(f'Folder icons: {said[0]} could not be cleaned ({said[1]}).', file=sys.stderr)


def cmd_folder_icons(args) -> int:
    """`folder-icons [on|off]`: without a word, says the option; `on` saves it and marks the games folder and the machine folders
    now; `off` saves it and takes ours away (folder_icons.py)."""
    from . import folder_icons
    from .paths import load_preferences, preferred_games_root, update_preferences
    preferences = folder_icons.settle()
    root = Path(os.path.abspath(args.output)) if args.output else preferred_games_root(preferences)[0]
    report = None
    try:
        if args.state in ('on', 'off'):
            def change(latest):
                latest.update({folder_icons.PREFERENCE: args.state == 'on', folder_icons.REVISION: 1})
                if args.state == 'on':                          # nothing is left to clean from before 1.21
                    latest.pop(folder_icons.CLEANUP, None)
                return latest
            update_preferences(change)
            report = (folder_icons.apply(root, online=folder_icons.online(preferences) and not args.no_online_cover) if args.state == 'on'
                      else folder_icons.remove(root))
    except OSError as error:
        return cli.fail(args, 'folder-icons', cli.FAILED, f'the option cannot be saved: {error}')
    if args.state != 'on':
        _clean_folder_icons()
    state = 'on' if (args.state == 'on' or (args.state is None and folder_icons.enabled(preferences))) else 'off'
    result = {'folder_icons': state, 'games_folder': str(root), **(report.summary() if report else {})}

    def text(r):
        lines = [f"Folder icons: {r['folder_icons']} ({r['games_folder']})."]
        if report is not None:
            done = r['marked'] + r['current'] if state == 'on' else r['removed']
            lines.append(f"{done} folder(s) {'with our icon' if state == 'on' else 'cleaned'}"
                         + (f", {r['foreign']} left as they were (not ours)" if r['foreign'] else '')
                         + (f", {r['waiting']} waiting for a picture (offline)" if r['waiting'] else '') + '.')
            if r['stopped']:
                lines.append(f"Stopped at {r['stopped'][0]}: {r['stopped'][1]}.")
        return '\n'.join(lines)
    return cli.emit(args, 'folder-icons', result, text, cli.FAILED if report and report.stopped else cli.OK)


# ---- profile -----------------------------------------------------------------------------------------------------------

def cmd_profile(args) -> int:
    from . import game_profiles
    inventory, _ = load_inventory(False)
    game = resolve(args, inventory, args.game)
    if isinstance(game, int):
        return game
    action = args.action
    if action in ('enable', 'reset') and not game_profiles.supported(game):
        return cli.fail(args, 'profile', cli.REFUSED,
                        f'"{game.title}" was built by a converter before custom settings (1.10.0 or older): convert it again.')
    try:
        if action == 'enable':
            game_profiles.tick(game, inventory)
        elif action == 'disable':
            game_profiles.untick(game, inventory)
        elif action == 'reset':
            if not game_profiles.has_profile(game.executable):
                return cli.fail(args, 'profile', cli.REFUSED, 'this game has no profile yet: `profile GAME enable` makes one.')
            game_profiles.create_profile(game, replace=True)
    except OSError as error:
        return cli.fail(args, 'profile', cli.FAILED, f'the profile cannot be written: {error}')
    entry = inventory.games.get(game.key, game)
    result = {'title': game.title, 'system': game.system, 'executable': game.executable, 'action': action,
              'supported': game_profiles.supported(entry), 'ticked': bool(entry.custom_settings),
              'profile_exists': game_profiles.has_profile(entry.executable),
              'profile': str(game_profiles.profile_path(entry.executable)),
              'active': game_profiles.active(entry)}
    return cli.emit(args, 'profile', result, lambda r: (
        f"{r['title']}: custom settings {'on' if r['active'] else 'off'}"
        f" (profile {'exists' if r['profile_exists'] else 'does not exist'}: {r['profile']})"))
