"""Offline interface catalogs; stable IDs never depend on GUI text."""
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
# A sentence raised in other words than the ones shown: its module is in the stamps of a machine that its words no longer concern (atarist.AMIGA_IPF_SENTENCE).
RAISED_AS = {'ipf_amiga_why': 'is an Amiga disk image, not an Atari ST one. Amiga games are converted from WHDLoad installs (.lha), not from disk images.'}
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


class SaidError(ValueError):
    """An error whose sentence is the player's language (a row's message, a dialog) and that the log says in English: `english`."""

    def __init__(self, text: str, english: str):
        super().__init__(text)
        self.english = english


def english_of(error: BaseException) -> str:
    """What the log says of an error: the English of a SaidError, else the error's own text (log_text turns the core's French into English)."""
    return getattr(error, 'english', None) or str(error) or type(error).__name__


@lru_cache(maxsize=16)
def _log_back_rules(language: str):
    """For a language other than English and French: the sentences a conversion's lines can carry in that language (the core's
    own `tr` calls and what log_text turns into it), as (key, a pattern that reads them back, the French source or None)."""
    rules = []
    for key in ('newer_export', 'step_timed_out', *LOG_SENTENCES):
        template = catalog(language).get('ui', {}).get(key, STRINGS[key][0])
        parts, seen, built = re.split(r'\{(\w+)(?::[^}]*)?\}', template), set(), []
        for at, part in enumerate(parts):
            if at % 2 == 0:
                built.append(re.escape(part.replace('{{', '{').replace('}}', '}')))
            else:
                built.append(f'(?P={part})' if part in seen else f'(?P<{part}>.*?)')
                seen.add(part)
        built = ''.join(built)
        rules.append((key, re.compile(r'(?P<_before>.*?)' + built + r'(?P<_after>.*)', re.DOTALL), None))
    for source, key in LOG_STEP_KEYS.items():
        rules.append((key, re.compile(re.escape(tr(key, language))), source))
    return tuple(rules)


def log_back(text: str, language: str) -> str:
    """A conversion line that the core already put in the player's language (sega8_conversion wraps its emit with log_text(language),
    and batch.py says « newer export » in it) turned back into English, for the log, which is English in every language. Lines in
    English or French, and any line these rules do not know, come back unchanged."""
    language = language_code(language)
    if language in ('en', 'fr') or not text:
        return text
    for key, pattern, source in _log_back_rules(language):
        if source is not None:
            if text == tr(key, language):
                return log_text(source, 'en')
            continue
        found = pattern.fullmatch(text)
        if found:
            values = {name: value for name, value in found.groupdict().items() if not name.startswith('_')}
            return found.group('_before') + tr(key, 'en', **values) + found.group('_after')
    batch = BATCH_LINE.match(text)
    if batch:
        at = batch.end()
        while (at := text.find('] ', at)) >= 0:
            message = text[at + 2:]
            back = log_back(message, language)
            if back != message:
                return text[:at + 2] + back
            at += 1
    return text


def log_text(text: str, language: str = 'en') -> str:
    timed_out = step_timeout_text(text, language)
    if timed_out is not None:
        return timed_out
    for key in LOG_SENTENCES:
        start, _, end = RAISED_AS.get(key, STRINGS[key][0]).partition('{log}')
        before, found, rest = text.partition(start)
        if found and rest.endswith(end):
            if key == 'amiga_floppy_unread':
                rest = _amiga_reason(rest[:len(rest) - len(end)], language) + end
            return before + tr(key, language, log=rest[:len(rest) - len(end)] if end else rest)
    batch = BATCH_LINE.match(text)
    if batch:
        # « [2/5 - Title] message » (batch.convert_emit): the message is translated, never the title, which may hold « ] ».
        at = batch.end()
        while (at := text.find('] ', at)) >= 0:
            message = text[at + 2:]
            translated = log_text(message, language)
            if translated != message:
                return text[:at + 2] + translated
            at += 1
        return text
    if language == 'fr':
        return text
    if language != 'en' and text in LOG_STEP_KEYS:
        return tr(LOG_STEP_KEYS[text], language)
    if text in LOG_TRANSLATIONS:
        return LOG_TRANSLATIONS[text]
    for pattern, replacement in LOG_PATTERNS:
        match = re.match(pattern, text)
        if match:
            # A value that is itself a French sentence (the reason a cover is unavailable) is translated too; a path,
            # a title or a number matches nothing and stays as it is.
            parts = [_log_part(part) for part in match.groups()]
            return re.sub(r'\\(\d+)', lambda number: parts[int(number.group(1)) - 1], replacement) + text[match.end():]
    return text


def _log_part(part: str | None) -> str:
    """A value of a LOG_PATTERNS line in English: a whole sentence of the tables (with or without its full stop, which
    the line may carry itself), else the value unchanged."""
    if not part:
        return part or ''
    for candidate in (part, part + '.'):
        translated = log_text(candidate, 'en')
        if translated != candidate:
            return translated if part.endswith('.') or not translated.endswith('.') else translated[:-1]
    return part
