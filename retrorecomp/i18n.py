"""Offline interface catalogs; stable IDs never depend on GUI text."""
import itertools
import re
import json
from functools import lru_cache
from . import interface_strings
from .paths import ASSETS
from .languages import LANGUAGES, language_code

# {key: (English, French)}: the modules of interface_strings/, one per area.
STRINGS = interface_strings.joined()


def tr(key: str, language: str = 'en', **values) -> str:
    language = language_code(language)
    text = STRINGS[key][language == 'fr'] if language in ('en', 'fr') else catalog(language).get('ui', {}).get(key, STRINGS[key][0])
    return text.format(**values)


@lru_cache(maxsize=8)
def catalog(language):
    path = ASSETS / 'assets/locales' / (language_code(language) + '.json')
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))


def extended_default(preferences: dict) -> bool:
    # Apply the user's new default once to old preferences; later explicit
    # choices (including opting out) remain persistent.
    from .machine_cores import BANKED_MODE
    return preferences.get('backend') == BANKED_MODE if preferences.get('coverage_default_revision') == 2 else True


def game_boy_validation_default(preferences: dict) -> bool:
    # Old preferences saved the former unchecked default even if the user never
    # touched it. Apply the new default once, then preserve subsequent opt-outs.
    return bool(preferences.get('gb_deep_validation', True)) if preferences.get('gb_validation_default_revision') == 1 else True


LOG_TRANSLATIONS = {
    'Choisis une ROM Master System au format .sms.': 'Choose a Master System ROM in .sms format.',
    'Taille de ROM non prise en charge (8 Ko à 4 Mo, multiple de 8 Ko).': 'Unsupported ROM size (8 KB to 4 MB, multiple of 8 KB).',
    'Même ROM déjà présente dans le lot.': 'The same ROM is already present in this batch.',
    'La ROM a changé depuis son ajout au lot ; ajoute-la à nouveau.': 'The ROM changed since it was added; add it again.',
    'La couverture native étendue prend en charge le mapper Sega uniquement.': 'Extended coverage supports the Sega mapper only.',
    'Le profil ne correspond pas au CRC32 de cette ROM.': 'The profile does not match this ROM CRC32.',
    'Le profil ne correspond pas au SHA256 de cette ROM.': 'The profile does not match this ROM SHA256.',
    'Profil mémorisé incompatible avec cette ROM ; choisis un profil explicite.': 'Saved profile incompatible with this ROM; choose an explicit profile.',
    'Cover locale absente : recherche sur Libretro…': 'No local box art: searching Libretro…',
    'Profil de compilation reconnu dans la bibliothèque.': 'Compilation profile found in the library.',
    'Vérification du mode strict…': 'Checking strict mode…',
    'Comparaison avec le processeur de référence…': 'Comparing with the reference CPU…',
    'Seuil atteint : aucun cycle de secours sur les deux parcours testés.': 'Threshold reached: zero fallback cycles on both tested scenarios.',
    'Arrêt : aucune nouvelle variante native observée.': 'Stopped: no new native variants found.',
    'Arrêt : budget de passes atteint.': 'Stopped: pass budget reached.',
    'Compilation de SDL2 statique (première utilisation)…': 'Compiling the static SDL2 (first use)…',
    'Compilation de SDL2 statique (nouveaux réglages)…': 'Compiling the static SDL2 again (new build settings)…',
    'Compilation du traducteur Z80 → C…': 'Compiling the Z80 → C translator…',
    'Aucune cover locale correspondante ; téléchargement désactivé.': 'No matching local box art; download turned off.',
    'Réponse du serveur trop volumineuse.': 'The server answer is too large.',
    'Plusieurs covers portent le même nom ; choisis une image explicitement.': 'Several box art files have the same name; choose an image yourself.',
    'Plusieurs éditions de la cover correspondent ; choisis une image explicitement.': 'Several editions of the box art match; choose an image yourself.',
    'Image vide ou supérieure à 8 Mio.': 'The image is empty or larger than 8 MiB.',
    'Image supérieure à 16 millions de pixels.': 'The image is larger than 16 million pixels.',
    "L'image est entièrement transparente.": 'The image is fully transparent.',
    'Image supérieure à 8 Mio.': 'The image is larger than 8 MiB.',
    'Catalogue Libretro indisponible.': 'The Libretro catalogue is unavailable.',
    'Catalogue de covers invalide.': 'The box art catalogue is not valid.',
    'La console de cette ROM a changé depuis son ajout au lot.': 'The console of this ROM changed since it was added; add it again.',
    "Impossible d'enregistrer le profil vidéo.": 'The video profile could not be saved.',
    # the lines batch.py and core.py write that the table did not know (found by tests/test_log_english.py)
    'Conversion arrêtée ; l’export précédent est conservé.': 'Conversion stopped; the previous export is kept.',
    'Jeu déjà généré ; remplacement désactivé.': 'Game already generated; replacement is turned off.',
    'Cette ROM est identifiée comme Game Gear ; cette version cible la Master System.': 'This ROM is identified as Game Gear; this version targets the Master System.',
    "L'en-tête indique une ROM Master System, pas Game Gear.": 'The header says Master System ROM, not Game Gear.',
    'Le profil vidéo doit préciser ntsc ou pal.': 'The video profile must say ntsc or pal.',
    'Le profil vidéo doit utiliser la section [video].': 'The video profile must use the [video] section.',
    'Le profil vidéo contient plusieurs valeurs standard.': 'The video profile holds several standard values.',
    'Ce dump est un jeu Master System (entrée révisée), pas Game Gear.': 'This dump is a Master System game (revised entry), not Game Gear.',
    # sentences without an accent, or of the other modules (found by the same test, widened on 29 December 2026)
    'Arrêt demandé.': 'Stopped as asked.',
    'Section [video] invalide dans le profil.': 'The [video] section of the profile is not valid.',
    'Réponse HTTP du fournisseur': "the provider's HTTP answer",
    "L'interface de présentation vidéo du moteur a changé.": "The engine's video presentation interface changed.",
    "L'interface vidéo du moteur a changé.": "The engine's video interface changed.",
    'Backend inconnu : functions ou banked attendu.': 'Unknown backend: functions or banked expected.',
    'Choisis 1 à 10 passes et 1 à 10000 images par test.': 'Choose 1 to 10 passes and 1 to 10000 frames per test.',
}
# The steps of dependencies() that the window names in every language (gui_updates.py): the same line in the log, in the
# player's language (English keeps its own wording above and in LOG_PATTERNS).
LOG_STEP_KEYS = {
    'Téléchargement de smsggrecomp…': 'deps_step_engine',
    'Téléchargement de SDL…': 'deps_step_sdl_fetch',
    'Mise à jour de smsggrecomp vers la version épinglée…': 'deps_step_engine_update',
    'Mise à jour de SDL vers la version épinglée…': 'deps_step_sdl_update',
    'Compilation du traducteur Z80 → C…': 'deps_step_translator',
    'Compilation de SDL2 statique (première utilisation)…': 'deps_step_sdl',
    'Compilation de SDL2 statique (nouveaux réglages)…': 'deps_step_sdl_again',
}
LOG_PATTERNS = [
    (r'^ROM : (.*), (\d+) Ko, CRC32 (.*)$', r'ROM: \1, \2 KB, CRC32 \3'),
    (r'^Icône : celle de la machine \((.*)\)\.$', r"Icon: the machine's (\1)."),
    (r'^Contenu ROM identique à « (.*) » malgré le nom différent\.$', r'Same ROM content as "\1" despite the different name.'),
    (r'^Choisis une ROM au format (.*) : aucun en-tête ne confirme la console\.$', r'Choose a ROM in \1 format: no header confirms the console.'),
    (r"^L'interface du moteur a changé ; adaptation nécessaire : (.*)$", r'The engine interface changed; adaptation needed: \1'),
    (r'^Choisis une ROM au format (\S+)\.$', r'Choose a ROM in \1 format.'),
    (r'^Ce ZIP ne contient pas de ROM (\S+)\.$', r'This ZIP holds no \1 ROM.'),
    (r'^Le profil doit cibler (.*) et rom="(.*)"\.$', r'The profile must target \1 and rom="\2".'),
    (r"^Le test (.*) n'a pas atteint (\d+) images\. Consulte (.*)$", r'The test \1 did not reach \2 frames. See \3'),
    (r'^Sortie de recompilation manquante : (.*)$', r'A file of the recompilation is missing: \1'),
    (r'^Icône de la cartouche indisponible : (.*)\. La conversion continue\.$', r'Cartridge icon unavailable: \1. Conversion continues.'),
    (r"^Impossible d'utiliser la cover choisie : (.*)$", r'The chosen box art cannot be used: \1'),
    (r'^Tag inconnu : (.*)$', r'Unknown tag: \1'),
    (r'^Icône : la cartouche Retro-Recomp\.$', r"Icon: the Retro-Recomp cartridge."),
    (r'^Icône : (.*)$', r'Icon: \1'),
    (r'^Icône de la machine inutilisable : (.*)\. La conversion continue\.$', r'Machine icon unusable: \1. Conversion continues.'),
    (r'^Icône de Retro-Recomp indisponible : (.*)\. La conversion continue\.$', r"Retro-Recomp's icon unavailable: \1. Conversion continues."),
    (r'^Cover locale inutilisable : (.*)$', r'Local box art unusable: \1'),
    (r'^Icône de cover indisponible : (.*). La conversion continue.$', r'Box art icon unavailable: \1. Conversion continues.'),
    (r'^Image de cover illisible : (.*)$', r'Unreadable box art image: \1'),
    (r'^Téléchargement HTTPS impossible \(client Windows, code (.*), HTTP (.*)\)\.?$', r'HTTPS download failed (Windows client, code \1, HTTP \2).'),
    (r"^Tags de l'icône : (.*)$", r'Icon tags: \1'),
    (r"^Tag d'icône indisponible : (.*). La cover reste utilisée.$", r'Icon tag unavailable: \1. Box art is still used.'),
    (r'^Boucle arrêtée \((.*)\) : du secours reste présent sur les parcours testés.$', r'Loop stopped (\1): fallback remains on the tested scenarios.'),
    (r'^Exécutable créé : (.*)$', r'Executable created: \1'),
    (r'^Nouvelle version prête ; remplacement à la fermeture du jeu : (.*)$', r'New version ready; installation when the game closes: \1'),
    (r'^Mémoire du jeu : (\d+) entrées ROM vérifiées, (\d+) observations RAM ; (\d+) importées des anciennes parties.$', r'Game memory: \1 verified ROM entries, \2 RAM observations; \3 imported from previous runs.'),
    (r'^Passe (.*) : couverture native ROM et variantes RAM…$', r'Pass \1: native ROM coverage and RAM variants…'),
    (r'^Passe (.*) : traduction Z80 et compilation native…$', r'Pass \1: Z80 translation and native compilation…'),
    (r'^(.*) positions ROM traduites ; (.*) corps natifs partagés.$', r'\1 ROM positions translated; \2 shared native bodies.'),
    (r'^Vérification (.*) : (.*) images…$', r'Testing \1: \2 frames…'),
    (r'^(.*) : (.*) % natif, (.*) % interprété.$', r'\1: \2% native, \3% interpreted.'),
    (r'^(.*) nouvelles variantes observées : compilation et nouveau contrôle.$', r'\1 new variants observed: compiling and checking again.'),
    (r'^(.*) nouvelles entrées repérées : recompilation à la passe suivante.$', r'\1 new entries found: recompiling on the next pass.'),
    (r'^Comparaison CPU/VDP de référence : identique.$', r'Reference CPU/VDP comparison: matching.'),
    (r'^Comparaison CPU/VDP de référence : divergence à examiner.$', r'Reference CPU/VDP comparison: differences to investigate.'),
    (r'^Niveau de scan (.*) : (\d+) parcours pseudo-aléatoires reproductibles de (\d+) images.$',
     r'Scan level \1: \2 reproducible pseudo-random routes of \3 frames.'),
    (r'^Ancien exécutable conservé : (.*)$', r'Previous executable kept: \1'),
    (r'^La variante native change le résultat (.*) : (.*)\. Exécutable candidat conservé dans (.*), sortie précédente préservée\.$',
     r'The native variant changes the result \1: \2. Candidate executable kept in \3, previous output preserved.'),
    # core.follow_pin: the engine sources and SDL of dependencies() follow their pins.
    (r'^Mise à jour de (.*) vers la version épinglée…$', r'Updating \1 to the pinned revision…'),
    (r'^Impossible de récupérer la version épinglée de (.*) \((.*)\) depuis (.*) : vérifie la connexion, puis relance la conversion \(détails dans (.*)\)\.$',
     r'Cannot fetch the pinned revision of \1 (\2) from \3: check the connection, then convert again (details in \4).'),
    (r'^Le dossier (.*) n’est pas un dépôt git : il n’est ni utilisé ni remplacé\. Supprime-le pour qu’il soit téléchargé à nouveau\.$',
     r'The folder \1 is not a git checkout: it is neither used nor replaced. Delete it so that it is downloaded again.'),
    (r'^Le dossier (.*) contient des modifications locales : il n’est ni utilisé ni remplacé\. Annule-les, ou supprime le dossier pour qu’il soit téléchargé à nouveau\.$',
     r'The folder \1 has local changes: it is neither used nor replaced. Undo them, or delete the folder so that it is downloaded again.'),
    (r'^Version inattendue de (.*) : (.*)\. Attendu : (.*)\.$', r'Unexpected revision of \1: \2. Expected: \3.'),
    # scummvm_build: the build of a runtime.
    (r'^Téléchargement de (.*)…$', r'Downloading \1…'),
    (r'^Application du correctif Retro-Recomp à ScummVM…$', r"Applying Retro-Recomp's patches to ScummVM…"),
    (r'^Compilation de FreeType…$', r'Compiling FreeType…'),
    (r'^Compilation des décodeurs audio…$', r'Compiling the audio decoders…'),
    (r'^Préparation de ScummVM \((.*)\)…$', r'Preparing ScummVM (\1)…'),
    (r'^Compilation de ScummVM \((.*)\)…$', r'Compiling ScummVM (\1)…'),
    (r'^Données de ScummVM \((.*)\) : (\d+) fichiers\.$', r'ScummVM data (\1): \2 files.'),
]
# Sentences a conversion raises in English, since a build module knows no language: the window shows them in the player's own,
# with what comes before them on the line (the title of the game).
LOG_SENTENCES = ('ipf_amiga_why', 'ipf_foreign_why', 'scummvm_download_failed', 'saturn_bios_needed', 'saturn_disc_region', 'saturn_disc_tracks', 'saturn_bios_japan', 'scummvm_build_failed', 'amiga_several_slaves', 'amiga_floppy_several', 'amiga_floppy_unread', 'amiga_floppy_kick_500', 'amiga_floppy_kick_1200', 'pce_supergrafx_why', 'cdi_set_why', 'cdi_dvc_why', 'msx_own_bios_hint', 'msx_own_disk_hint', 'msx_try_msx2_cbios_hint', 'msx_try_msx2_hint',      # the longer one first: it begins with the other
                 'waiting_for_memory', 'md_realtec_mapper', 'md_mapper_chip', 'md_prototype_no_header', 'megacd_jp_needs_mega_cd_2', 'route_verdict_black',
                 'route_verdict_still', 'route_verdict_needs_tos', 'route_verdict_tracks_guessed', 'cpc_no_program', 'cpc_start_unknown',
                 'neogeo_other_dump', 'neogeo_rename_for_parent', 'neogeo_needs_parent',
                 'fmt_fds', 'fmt_amiga_disk', 'fmt_hdf', 'fmt_c64', 'fmt_archive', 'fmt_disc_image', 'fmt_cdt', 'fmt_cas', 'fmt_ndd', 'fmt_sgx', 'fmt_cpc_snapshot', 'fmt_atari_dim', 'fmt_sufami', 'fmt_msx_disk', 'zxs_refused_disk')
# A sentence raised in other words than the ones shown: its module is in the stamps of a machine, which its words alone would move (atarist.AMIGA_IPF_SENTENCE;
# amiga_floppy.kickstart, written before Options had « Machines »).
RAISED_AS = {'ipf_amiga_why': 'is an Amiga disk image, not an Atari ST one. Amiga games are converted from WHDLoad installs (.lha), not from disk images.',
             'amiga_floppy_kick_500': 'starts from a floppy disk and needs the Kickstart of an Amiga 500 (1.3 is the usual one): choose yours in Options > Commodore Amiga.',
             'amiga_floppy_kick_1200': 'starts from a floppy disk and needs the Kickstart 3.1 of an Amiga 1200: choose yours in Options > Commodore Amiga 1200.'}
# The reason inside « amiga_floppy_unread », by the English its modules raise (amiga_disk, amiga_dms, amiga_floppy): the first one that is
# found, its group being the value shown. Any other reason is a damaged file, shown with its English details.
AMIGA_REASONS = tuple((re.compile(pattern), key) for pattern, key in (
    (r'\(no boot block\)$', 'amiga_disk_no_boot'), (r'high-density disk', 'amiga_disk_high_density'), (r'are not numbered$', 'amiga_disk_no_number'),
    (r'^(.+) is not there$', 'amiga_disk_absent'), (r'^(\d+) disk', 'amiga_disk_many'), (r'is encrypted', 'amiga_disk_password'),
    (r'^an IPF image', 'amiga_disk_ipf'), (r'^an extended ADF', 'amiga_disk_extended'), (r'^the same disk is there twice \((.+)\)$', 'amiga_disk_twice'),
    (r'^two files say they are disk \d+ \((.+)\)$', 'amiga_disk_one_number'), (r'only a part of the disk \(missing: track (.+)\)$', 'amiga_disk_part'),
    (r'^(.+)$', 'amiga_disk_damaged')))


def _amiga_reason(reason: str, language: str) -> str:
    """The reason an Amiga disk is refused, in the player's language: « member.adf: » before it is kept."""
    if language_code(language) == 'en':
        return reason
    member, said = re.fullmatch(r'(?s)((?:.*\.(?:adf|adz|dms|ipf|gz): )?)(.*)', reason, re.I).groups()
    for pattern, key in AMIGA_REASONS:
        if found := pattern.search(said):
            return member + tr(key, language, log=found.group(1) if pattern.groups else '')
    return reason


# What Python says when a step of the conversion goes past its time limit (subprocess.TimeoutExpired): the whole command line
# and the limit in seconds. The window says it in the player's language, with the step named by its program and first
# arguments (which carry the compiler jobs, `--parallel N`). Read here, at display time, so no game stamp moves for it.
# The line a batch conversion says for one of its games: « [2/5 - Title] message » (batch.convert_emit).
BATCH_LINE = re.compile(r'\[\d+/\d+ - ')
STEP_TIMEOUT = re.compile(r"Command '(.*)' timed out after ([0-9.]+) seconds")
_STEP_ARGUMENTS = 8


def _step_name(command: str) -> str:
    try:
        import ast
        parts = ast.literal_eval(command)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        parts = [re.sub(r'\\(.)', r'\1', part) for part in re.findall(r"'((?:[^'\\]|\\.)*)'", command)]
    if isinstance(parts, str) or not isinstance(parts, (list, tuple)) or not parts:
        return command[:160]
    words = [re.split(r'[\\/]', str(part).rstrip('\\/'))[-1] if re.search(r'[\\/]', str(part)) else str(part) for part in parts]
    words[0] = re.sub(r'\.exe$', '', words[0], flags=re.IGNORECASE)
    shown = words[:1 + _STEP_ARGUMENTS]
    return ' '.join(shown + (['…'] if len(words) > len(shown) else []))


def _limit_text(seconds: str) -> str:
    value = float(seconds)
    # A step still writing is let run past its limit (core.run_process), so the time it stopped at is rarely whole minutes.
    return f'{int(value / 60 + 0.5)} min' if value >= 120 else f'{value:g} s'


def step_timeout_text(text: str, language: str = 'en') -> str | None:
    """The time-limit message of a conversion step in the player's language, or None when the text is not one."""
    found = STEP_TIMEOUT.search(text)
    if not found:
        return None
    message = tr('step_timed_out', language, step=_step_name(found.group(1)), limit=_limit_text(found.group(2)))
    return text[:found.start()] + message + text[found.end():]


# What core.run raises when a program it runs fails: French words, then all the program said. core.py is in the machines' stamps, so its
# words are read here, where they are shown.
COMMAND_STOPPED = re.compile(r'Commande interrompue \((-?\d+)\)\.\s*')
# conversion_common.bring_to_pin around that failure: « vAmiga: cannot fetch its pinned revision ... (<the failure>) ».
_PIN_NOT_FETCHED = re.compile(r'[^:\]\n]*: cannot fetch its pinned revision [^\n]*\($')
# Which program failed is not said: Git is known by the code it ends with on a fatal error (128, also Retro-Anvil's own git), or by its line
# « fatal: » (a build that calls Git). Any other failure is never a lost download, whatever words it prints.
_GIT_FATAL_CODE = '128'
_GIT_FATAL_LINE = re.compile(r'^fatal\s?:', re.M | re.I)
# Then the words of a line that failed. Git speaks the system's language on Linux; curl's part of its sentence is always English.
_LINE_LOST = re.compile(r"could not resolve|couldn't resolve|unable to access 'https?://|failed to connect|couldn't connect|recv failure|send failure"
                        r"|connection (?:was |is )?(?:reset|refused|aborted|closed|timed out)|operation (?:too slow|timed out)|rpc failed|early eof"
                        r"|hung up unexpectedly|unexpected disconnect|empty reply from server|not closed cleanly|network is unreachable|no route to host"
                        r"|(?<!\w)curl \d+|download failed: https?://|SSL_ERROR|SSL_connect|SSL_read|GnuTLS (?:recv|send|handshake)|gnutls_handshake"
                        r"|TLS connect error|failed to receive handshake|unexpected eof while reading", re.I)
# A download that stopped for a reason that starting again does not change.
_NOT_THE_LINE = re.compile(r'no space left|not enough space|disk quota|permission denied|certificate|(?:returned error:|HTTP Error) 4(?!08|29)\d\d', re.I)
_GIT_CHATTER = re.compile(r'(?:remote: )?[^:]*:\s+\d+%|Cloning into |remote: (?:Enumerating|Total)', re.I)
_GIT_LINES = 6


def _lost(stopped, text: str) -> bool:
    """Whether the program of `stopped` (a match of COMMAND_STOPPED in `text`) is a download that the network stopped."""
    said = text[stopped.end():]
    downloads = (stopped.group(1) == _GIT_FATAL_CODE or _GIT_FATAL_LINE.search(said) or _PIN_NOT_FETCHED.search(text[:stopped.start()]))
    return bool(downloads and _LINE_LOST.search(said) and not _NOT_THE_LINE.search(said))


def download_lost(text: str) -> bool:
    """Whether the failure of a build module is a download that the network stopped: Git could not reach a pinned source, or lost it."""
    stopped = COMMAND_STOPPED.search(text)
    return bool(stopped and _lost(stopped, text)) or text.startswith('Impossible de récupérer')


def _command_stopped_text(text: str, language: str) -> str | None:
    """core.run's failure in the player's language, or None when the text is not one. A lost connection is one sentence, then Git's own
    words on the lines after it (a row shows the first line only); any other failure keeps all the program said."""
    stopped = COMMAND_STOPPED.search(text)
    if not stopped:
        return None
    before, said = text[:stopped.start()], text[stopped.end():]
    if _lost(stopped, text):
        pinned = _PIN_NOT_FETCHED.search(before)
        if pinned:
            before, said = before[:pinned.start()], said.rstrip().removesuffix(')')
            before = before.rstrip() + ' ' if before.strip() else ''
        lines = [line.strip() for line in re.split(r'[\r\n]+', said) if line.strip()]
        kept = [line for line in lines if not _GIT_CHATTER.match(line)]
        if pinned or stopped.group(1) == _GIT_FATAL_CODE:       # Git alone spoke; a build around it keeps all it said
            kept = kept[-_GIT_LINES:]
        return '\n'.join([before + tr('download_stopped', language), *kept])
    if language_code(language) == 'fr':
        return text
    return before + tr('conversion_step_stopped', language, code=stopped.group(1)) + ('\n' + said if said else '')


class SaidError(ValueError):
    """An error whose sentence is the player's language (a row's message, a dialog) and that the log says in English: `english`."""

    def __init__(self, text: str, english: str):
        super().__init__(text)
        self.english = english


def english_of(error: BaseException) -> str:
    """What the log says of an error: the English of a SaidError, else the error's own text (log_text turns the core's French into English)."""
    return getattr(error, 'english', None) or str(error) or type(error).__name__


def log_back_keys() -> tuple:
    """The interface's sentences that a conversion says in the player's language itself: batch.py's (a newer export, the same game, a
    firmware to choose), and those log_text makes."""
    from .bios_choice import CHOICES, needed
    firmware = [key for system, choice in CHOICES.items() for key in (needed(system), choice.path + '_invalid')]
    return ('newer_export', 'same_game', *firmware, 'step_timed_out', 'download_stopped', 'conversion_step_stopped', *LOG_SENTENCES)


@lru_cache(maxsize=16)
def _log_back_rules(language: str):
    """For a language other than English: the sentences a conversion's lines can carry in that language (the core's
    own `tr` calls and what log_text turns into it), as (key, a pattern that reads them back, the words it cannot be without); a step
    of the shared pieces is a whole line, with its French source in place of the pattern."""
    rules = []
    for key in log_back_keys():
        if language == 'fr' and key == 'conversion_step_stopped':
            continue            # core.run's own words, which log_text reads
        template = STRINGS[key][1] if language == 'fr' else catalog(language).get('ui', {}).get(key, STRINGS[key][0])
        parts, seen, built = re.split(r'\{(\w+)(?::[^}]*)?\}', template), set(), []
        words = []
        for at, part in enumerate(parts):
            if at % 2 == 0:
                words.append(part.replace('{{', '{').replace('}}', '}'))
                built.append(re.escape(words[-1]))
            else:
                built.append(f'(?P={part})' if part in seen else f'(?P<{part}>.*?)')
                seen.add(part)
        built = ''.join(built)
        # a sentence that begins with a value (« {title} ... ») takes it after the last « : » or « ] », not the whole line's beginning
        before = r'(?P<_before>(?:.*(?: : |: |\] ))?)' if template.startswith('{') else r'(?P<_before>.*?)'
        rules.append((key, re.compile(before + built + r'(?P<_after>.*)', re.DOTALL), tuple(filter(None, words))))
    for source, key in LOG_STEP_KEYS.items():
        rules.append((key, source, (tr(key, language),)))
    return tuple(rules)


def log_back(text: str, language: str) -> str:
    """A conversion line that the core already put in the player's language (sega8_conversion wraps its emit with log_text(language),
    and batch.py says « newer export » in it) turned back into English, for the log, which is English in every language. Lines in
    English, any line these rules do not know, and one they fail on come back unchanged."""
    try:
        return _log_back(text, language_code(language))
    except Exception as error:      # noqa: BLE001 - a line is said as it came rather than lost
        _translation_failed(error)
        return text


def _translation_failed(error: Exception) -> None:
    from .game_logs import swallowed
    swallowed('translation of a line', error)


def _log_back(text: str, language: str) -> str:
    if language == 'en' or not text:
        return text
    batch = BATCH_LINE.match(text)
    messages = [0] + ([found.end() for found in itertools.islice(re.compile(r'\] ').finditer(text, batch.end()), _STARTS)] if batch else [])
    for key, pattern, words in _log_back_rules(language):
        if any(word not in text for word in words):         # at once for almost every line: a pattern over a long one is slow
            continue
        if isinstance(pattern, str):
            for at in messages:
                if text[at:] == words[0]:
                    return text[:at] + log_text(pattern, 'en')
            continue
        found = pattern.fullmatch(text)
        if found:
            values = {name: value for name, value in found.groupdict().items() if not name.startswith('_')}
            return found.group('_before') + tr(key, 'en', **values) + found.group('_after')
    return text


# How far into a line a sentence is looked for (« [2/5 - Title] », « Title : », « Shared dependencies: »), how long a line a pattern reads
# (theirs are short; a tool's line of JSON is not one), and how deep a sentence holds another (the reason a cover is unavailable).
_STARTS, _LONG, _DEEP = 20, 2000, 3
_SEPARATOR = re.compile(r' : |: ')


def log_text(text: str, language: str = 'en') -> str:
    """A line of a conversion in `language`: the build modules write French or English, and know no other. A line no rule knows, or one a
    rule fails on, comes back as it is: what is said of a game is never lost for its translation."""
    try:
        return _log_text(text, language)
    except Exception as error:      # noqa: BLE001 - see above
        _translation_failed(error)
        return text


def _log_text(text: str, language: str, depth: int = 0) -> str:
    timed_out = step_timeout_text(text, language)
    if timed_out is not None:
        return timed_out
    stopped = _command_stopped_text(text, language)
    if stopped is not None:
        return stopped
    for key in LOG_SENTENCES:
        start, _, end = RAISED_AS.get(key, STRINGS[key][0]).partition('{log}')
        before, found, rest = text.partition(start)
        if found and rest.endswith(end):
            if key == 'amiga_floppy_unread':
                rest = _amiga_reason(rest[:len(rest) - len(end)], language) + end
            return before + tr(key, language, log=rest[:len(rest) - len(end)] if end else rest)
    if language == 'fr':
        return text
    for at in _sentence_starts(text):
        translated = _known_sentence(text[at:], language, depth)
        if translated is not None:
            return text[:at] + translated
    return text


def _sentence_starts(text: str):
    """Where a sentence of the tables can begin on the first line: its start, then after each « ] » of a batch line (batch.convert_emit; a
    title may hold one) and each « : » (« Title : message » of batch.py). A title is never translated: the first place that is known wins."""
    line = text.partition('\n')[0]
    batch = BATCH_LINE.match(line)
    places = [found.end() for found in itertools.islice(_SEPARATOR.finditer(line), _STARTS)]
    if batch:
        places += [found.end() for found in itertools.islice(re.compile(r'\] ').finditer(line, batch.end()), _STARTS)]
    else:
        places.append(0)
    return sorted(set(places))


def _known_sentence(text: str, language: str, depth: int) -> str | None:
    """`text` translated when it is a sentence of the tables, else None."""
    if language != 'en' and text in LOG_STEP_KEYS:
        return tr(LOG_STEP_KEYS[text], language)
    if text in LOG_TRANSLATIONS:
        return LOG_TRANSLATIONS[text]
    if len(text.partition('\n')[0]) > _LONG:
        return None
    for pattern, replacement in LOG_PATTERNS:
        match = re.match(pattern, text)
        if match:
            # A value that is itself a French sentence (the reason a cover is unavailable) is translated too; a path,
            # a title or a number matches nothing and stays as it is.
            parts = [_log_part(part, depth + 1) for part in match.groups()]
            return re.sub(r'\\(\d+)', lambda number: parts[int(number.group(1)) - 1], replacement) + text[match.end():]
    return None


def _log_part(part: str | None, depth: int) -> str:
    """A value of a LOG_PATTERNS line in English: a whole sentence of the tables (with or without its full stop, which
    the line may carry itself), else the value unchanged."""
    if not part or depth > _DEEP:
        return part or ''
    for candidate in (part, part + '.'):
        translated = _log_text(candidate, 'en', depth)
        if translated != candidate:
            return translated if part.endswith('.') or not translated.endswith('.') else translated[:-1]
    return part
