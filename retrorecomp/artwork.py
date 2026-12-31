"""Cover discovery, optional official API downloads and Windows box icons.

Names are sent to cover services; ScreenScraper also receives ROM hashes/size.
ROM bytes never leave the machine.
Artwork is optional; downloaded images are validated before entering the cache.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from . import machine_icons, tls_roots
from .paths import ASSETS, boxart_cache_directory
from .systems import ALL_PROFILES
from .cover_settings import load_settings, configured

tls_roots.ensure()      # Linux: find the distribution's CA bundle before the first HTTPS request
from .cover_sources import ORDER as SERVICE_ORDER, PROVIDERS, CoverServiceError, available, fetch
from . import cover_sources
from .cover_references import find as cover_reference
from .cover_titles import matching_indices, normalized, regions, sequence_numbers

# Each repository's own default branch: « master » for the older ones, « main » for the CD-i's, the CD32's and the CDTV's (31 December 2026).
LIBRETRO_BRANCH = 'HEAD'
# The libretro-thumbnails repository of each machine that has one: read from the profiles' catalogues.
REPOSITORIES = {profile.id: profile.catalogues.libretro for profile in ALL_PROFILES
                if profile.catalogues and profile.catalogues.libretro}
REPOSITORY = REPOSITORIES['sms']  # Keep the existing SMS artwork source stable.
FORMATS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".ico"}
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
IMAGE_SOURCE_POLICY = 2  # Prefer original/HD provider images over older thumbnails.
PUBLIC_MEDIA = {'Named_Boxarts': 'front', 'Named_Titles': 'title', 'Named_Snaps': 'snapshot'}
# Stable tag IDs are separate from artwork filenames and peripheral detection.
ICON_TAGS = {"shooting": "tag-shooting.png"}
ICON_TAG_LAYOUT = {
    "anchor": "bottom_left_of_visible_cover", "size_ratio": 0.189,
    "minimum_size": 4, "margin_ratio": 0.025, "halo_pixels": 1,
    "opacity": 0.8, "left_overhang_ratio": 0.15, "rendered_per_size": True,
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16 * 1024 * 1024
TIMEOUT = 6
_catalog_locks = {key: threading.Lock() for key in REPOSITORIES}


class ArtworkError(ValueError):
    pass


class QuotaError(ArtworkError):
    """GitHub's hourly API quota is spent: the libretro catalogues cannot be listed until it returns."""


GITHUB_API = 'api.github.com'


@lru_cache(maxsize=1)
def _neogeo_title_aliases() -> dict[str,str]:
    """Only collapse alternate titles explicitly joined in the pinned catalogue."""
    from .neogeo_catalogue import catalogue
    from .cover_titles import clean_title
    aliases={}
    for game in catalogue():
        full=game['title']
        if ' / ' not in full:continue
        canonical=clean_title(full);primary=canonical.split(' / ',1)[0]
        aliases.setdefault(normalized(canonical),set()).add(primary)
    return {name:next(iter(values)) for name,values in aliases.items() if len(values)==1}


def profile_cover_titles(system_id: str, rom_path: Path) -> tuple[str, ...]:
    """Extra names a machine offers for its games' boxes (an optional profile capability, `cover_titles(path)`): tried
    after the file's name and the title, never instead of them. None offered, or a failure to read them: none."""
    from .systems import get_profile
    try:
        hook = getattr(get_profile(system_id), 'cover_titles', None)
        return tuple(name for name in (hook(rom_path) if hook else ()) if isinstance(name, str) and name.strip())
    except Exception:  # noqa: BLE001 - a box is never worth a failed conversion
        return ()


def profile_cover_fallback_titles(system_id: str, rom_path: Path) -> tuple[str, ...]:
    """Names a machine offers as a last resort (an optional profile capability, `cover_fallback_titles(path)`): the arcade
    boards' other official editions of the game. Only an exact catalogue name is taken from them (`_download`)."""
    from .systems import get_profile
    try:
        hook = getattr(get_profile(system_id), 'cover_fallback_titles', None)
        return tuple(name for name in (hook(rom_path) if hook else ()) if isinstance(name, str) and name.strip())
    except Exception:  # noqa: BLE001 - a box is never worth a failed conversion
        return ()


def _exact_fallback(names: list[str], titles: tuple[str, ...]) -> str | None:
    for title in titles:
        exact = [n for n in names if normalized(Path(n).stem) == normalized(title)]
        if len(exact) == 1:
            return exact[0]
    return None


def _no_intro_names(system_id: str | None) -> bool:
    from .systems import get_profile
    try:
        catalogues = get_profile(system_id or 'sms').catalogues
    except (KeyError, ValueError):
        return False
    return bool(catalogues and not catalogues.local_catalogue and not catalogues.arcadeitalia)


def _whole_titles(system_id: str | None) -> bool:
    return system_id in cover_sources.ARCADEITALIA


def choose_cover(names: list[str], rom_name: str, title: str, *, regional_fallback=False,
                 system_id: str | None = None, extra_titles: tuple[str, ...] = ()) -> str | None:
    """The box of the file's name or the title; when neither finds one, of each extra name in turn. An extra name that is
    exactly one catalogue file's name (MAME's description of the set, with its region and date) is taken first: it names
    the edition, where the title alone would pick any region's box."""
    for extra in extra_titles:
        exact = [n for n in names if normalized(Path(n).stem) == normalized(extra)]
        if len(exact) == 1:
            return exact[0]
    found, refused = None, None
    try:
        found = _choose_cover(names, rom_name, title, regional_fallback=regional_fallback, system_id=system_id)
    except ArtworkError as exc:
        if not extra_titles:
            raise
        refused = exc      # several images of the same name: the extra names may still name one
    for extra in extra_titles:
        if found:
            break
        try:
            found = _choose_cover(names, extra, extra, regional_fallback=regional_fallback, system_id=system_id)
        except ArtworkError as exc:
            refused = refused or exc
    if refused is not None and not found:
        raise refused
    return found


def _choose_cover(names: list[str], rom_name: str, title: str, *, regional_fallback=False,
                  system_id: str | None = None) -> str | None:
    """Exact names first, then a clear title match with protected sequel numbers."""
    if system_id=='ng':
        from .neogeo_catalogue import catalogue
        from .cover_titles import clean_title
        descriptor=next((g for g in catalogue() if g['set']==rom_name.casefold()),None)
        primary=clean_title(descriptor['title']).split(' / ',1)[0] if descriptor else ''
        if primary and normalized(clean_title(title).split(' / ',1)[0])==normalized(primary):
            # Short MAME identifiers contain layout digits, not necessarily a
            # sequel number: fatfury1 and goalx3 name unnumbered game titles.
            title={'flipshot':'Battle Flip Shot'}.get(descriptor['set'],primary)
            rom_name=title
    for query in (rom_name, title):
        if sequence_numbers(rom_name) and sequence_numbers(query) != sequence_numbers(rom_name):
            continue
        matches = [n for n in names if normalized(Path(n).stem) == normalized(query)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ArtworkError("Plusieurs covers portent le même nom ; choisis une image explicitement.")
    # Thumbnails named after No-Intro entries may give several names of the game; a machine whose sets are named by its own
    # reviewed catalogue (the arcade boards) keeps its reviewed aliases only.
    indices = matching_indices([Path(n).stem for n in names], rom_name, title, alternatives=_no_intro_names(system_id),
                               whole_titles=_whole_titles(system_id))
    if not indices and system_id=='ng':
        from .cover_titles import clean_title
        aliases=_neogeo_title_aliases();titles=[]
        for name in names:
            stem=Path(name).stem;primary=aliases.get(normalized(clean_title(stem)))
            suffix=re.search(r'((?:\s*(?:\([^)]*\)|\[[^]]*\]))+)\s*$',stem)
            titles.append(primary+(suffix[1] if suffix else '') if primary else stem)
        indices=matching_indices(titles,rom_name,title)
    matches = [names[i] for i in indices]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        # Keep edition/region preference only when it identifies one image.
        tags = regions(rom_name)
        scores = {n: len(tags & regions(n)) for n in matches}
        best = max(scores.values())
        winners = [n for n, score in scores.items() if score == best]
        if best and len(winners) == 1:
            return winners[0]
        if best and len(winners) > 1:
            # No-Intro thumbnails may duplicate one regional cover with an
            # extra language suffix. Prefer the least qualified edition only
            # when that rule selects one candidate unambiguously.
            groups = {n: len(re.findall(r"\([^)]*\)|\[[^]]*\]", Path(n).stem)) for n in winners}
            least = min(groups.values())
            shorter = [n for n in winners if groups[n] == least]
            if len(shorter) == 1:
                return shorter[0]
        if regional_fallback:
            # Online collections often have only a World cover, or several
            # retail revisions of the same regional box. Reuse that game's
            # front instead of falling through to a screenshot. This never
            # changes the selected game or affects local edition ambiguity.
            candidates = winners if best else matches
            retail = [n for n in candidates if not re.search(
                r'\b(?:mini|hack|alpha|beta|demo|prototype)\b', n, re.I)]
            if retail:
                candidates = retail
            def rank(name):
                return (0 if best or 'world' in regions(name) else 1,
                        len(re.findall(r'\([^)]*\)|\[[^]]*\]', Path(name).stem)), name.casefold())
            return min(candidates, key=rank)
        raise ArtworkError("Plusieurs éditions de la cover correspondent ; choisis une image explicitement.")
    return None


def _image(data: bytes) -> Image.Image:
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ArtworkError("Image vide ou supérieure à 8 Mio.")
    try:
        with Image.open(BytesIO(data)) as source:
            if source.width * source.height > MAX_PIXELS:
                raise ArtworkError("Image supérieure à 16 millions de pixels.")
            image = ImageOps.exif_transpose(source).convert("RGBA")
        if not image.getchannel("A").getbbox():
            raise ArtworkError("L'image est entièrement transparente.")
        return image
    except ArtworkError:
        raise
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ArtworkError(f"Image de cover illisible : {exc}") from exc


def _read_image(path: Path) -> bytes:
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ArtworkError("Image supérieure à 8 Mio.")
    data = path.read_bytes()
    _image(data)
    return data


# A list of a game's disks or tracks, not the game: two games may have the same one, word for word (« disk1.d64, disk2.d64 »).
SHEETS = frozenset(('.m3u', '.cue', '.ccd', '.gdi', '.toc'))


def _file_digest(path: Path) -> str | None:
    try:
        with path.open('rb') as rom:
            return hashlib.file_digest(rom, 'sha256').hexdigest()
    except OSError:
        return None


def _rom_key(path: Path, digest: str | None = None) -> str | None:
    """What a saved cover is filed under: the file's SHA-256, whatever its name; for a sheet its own name and its folder's count too
    (Turrican II had taken the box of Maniac Mansion, 31 December 2026)."""
    digest = digest or _file_digest(path)
    if digest is None or path.suffix.casefold() not in SHEETS:
        return digest
    names = '\0'.join((digest, path.absolute().parent.name.casefold(), path.stem.casefold()))
    return hashlib.sha256(names.encode('utf-8', 'surrogatepass')).hexdigest()


def _names_the_game(cover: dict, rom_path: Path, title: str, system_id: str) -> bool:
    """A cover a sheet's words alone were filed under (before 31 December 2026) is this game's when its picture's name says so."""
    try:
        return bool(choose_cover([cover['path'].name], rom_path.stem, title, system_id=system_id))
    except ArtworkError:
        return False


def _another_region(name: str, rom_name: str) -> bool:
    """The picture says its regions, the file its own, and they share none (a World box is every region's)."""
    shown, wanted = regions(Path(name).stem), regions(rom_name)
    return bool(shown and wanted) and 'world' not in shown | wanted and not shown & wanted


def _saved_cover(directory: Path, key: str | None, system_id: str, prefer3d: bool,
                 online: bool) -> dict | None:
    if key is None:
        return None
    choices = (prefer3d,) if online else (prefer3d, not prefer3d)
    for choice in choices:
        record_path = directory / 'Saved' / (key + ('-box3d.json' if choice else '-front.json'))
        try:
            record = json.loads(record_path.read_text(encoding='utf-8'))
            if (record.get('format') != 1 or record.get('system_id') != system_id
                    or record.get('rom_sha256') != key):
                continue
            relative = Path(record['image'])
            if relative.is_absolute() or not relative.parts or relative.parts[0] != 'Downloaded':
                continue
            path = (directory / relative).resolve()
            if not path.is_relative_to(directory.resolve()):
                continue
            data = _read_image(path)
            if record['sha256'] != hashlib.sha256(data).hexdigest():
                continue
            if online and not prefer3d and record.get('style') == 'box3d':
                continue
            provider = record.get('provider')
            if provider not in (*PROVIDERS, 'libretro', 'reference'):
                continue
            return {'path': path, 'data': data, 'source': provider + '_cache',
                    'url': _public_url(record.get('url')), 'style': record.get('style', 'front'),
                    'source_page': _public_url(record.get('source_page')),
                    'reference_revision': record.get('reference_revision'), 'title': str(record.get('title') or '')[:160]}
        except (OSError, ArtworkError, ValueError, KeyError, TypeError, AttributeError):
            pass  # Missing or damaged artwork can be recovered by the usual search.
    return None


def _borrowed(cover: dict, rom_path: Path, title: str, system_id: str, extra_titles: tuple[str, ...]) -> bool:
    """A box an arcade set saved under its own ROM although it is proven another game's (tmnt held the box of Turtles in
    Time, 16 December 2026): its name is not this set's and is another game's of the same catalogue. Anything less keeps
    the saved box. Only a libretro box is known by its name; a renamed file names no set and cannot be judged."""
    if not _whole_titles(system_id) or not extra_titles or cover['source'] != 'libretro_cache':
        return False
    name = [cover['path'].name]
    if (choose_cover(name, rom_path.stem, title, system_id=system_id, extra_titles=extra_titles)
            or _exact_fallback(name, profile_cover_fallback_titles(system_id, rom_path))):
        return False
    games = _catalogue_games(system_id)
    family = {g['set']: g.get('parent') or g['set'] for g in games}
    own = family.get(rom_path.stem.casefold())
    for rom_set, parent in family.items():
        if own is None or parent == own:
            continue
        other = profile_cover_titles(system_id, Path(rom_set + '.zip'))[:1]
        if other and choose_cover(name, rom_set, other[0], system_id=system_id, extra_titles=other):
            return True
    return False


def _catalogue_games(system_id: str) -> list[dict]:
    """The sets of an arcade board's catalogue; none when it cannot be read (a saved box then stays)."""
    from . import catalogue_record
    from .systems import get_profile
    try:
        return catalogue_record.module_for(get_profile(system_id).catalogues.local_catalogue).games()
    except Exception:  # noqa: BLE001 - a box is never worth a failed conversion
        return []


def _remember_cover(cover: dict, directory: Path, key: str | None, system_id: str,
                    prefer3d: bool) -> dict:
    if key is None or directory.drive.startswith('\\\\'):
        return cover
    provider = cover['source'].removesuffix('_cache')
    if provider not in (*PROVIDERS, 'libretro', 'reference'):
        return cover
    try:
        relative = cover['path'].resolve().relative_to(directory.resolve())
        if not relative.parts or relative.parts[0] != 'Downloaded':
            return cover
        record = {'format': 1, 'system_id': system_id, 'rom_sha256': key,
                  'image': relative.as_posix(), 'provider': provider,
                  'sha256': hashlib.sha256(cover['data']).hexdigest(),
                  'style': cover.get('style', 'front'), 'url': _public_url(cover.get('url')),
                  'source_page': _public_url(cover.get('source_page')),
                  'reference_revision': cover.get('reference_revision'), 'title': str(cover.get('title') or '')[:160]}
        _atomic(directory / 'Saved' / (key + ('-box3d.json' if prefer3d else '-front.json')),
                json.dumps(record, indent=2).encode())
    except (OSError, ValueError):
        pass  # A read-only cache must not prevent conversion.
    return cover


def _store_download(directory: Path, filename: str, data: bytes, record: dict) -> Path:
    digest = hashlib.sha256(data).hexdigest()
    style = record.get('style', 'front')
    if style not in ('front', 'box3d', 'title', 'snapshot'):
        raise ArtworkError('Unsupported downloaded artwork style.')
    # Different providers/styles cannot overwrite an image used by another ROM.
    path = directory / 'Downloaded' / style / digest / filename
    if not path.is_file() or path.stat().st_size != len(data) or path.read_bytes() != data:
        _atomic(path, data)
    _atomic(path.with_suffix('.png.json'), json.dumps({**record, 'sha256': digest}, indent=2).encode())
    return path


def _downloaded_cover(path: Path) -> dict:
    data = _read_image(path)
    record = {}
    try:
        loaded = json.loads(path.with_suffix('.png.json').read_text(encoding='utf-8'))
        if isinstance(loaded, dict):
            if loaded.get('sha256') != hashlib.sha256(data).hexdigest():
                raise ArtworkError('Cached image does not match its saved checksum.')
            record = loaded
    except ArtworkError:
        raise
    except (OSError, ValueError):
        pass
    provider = record.get('provider', 'libretro')
    if provider not in (*PROVIDERS, 'libretro', 'reference'):
        provider = 'libretro'
    return {'path': path, 'data': data, 'source': provider + '_cache',
            'url': _public_url(record.get('url')), 'source_page': _public_url(record.get('source_page')),
            'style': record.get('style', 'front' if provider == 'libretro' else 'auto'),
            'checked_box_3d': record.get('checked_box_3d'),
            'reference_revision': record.get('reference_revision')}


def _download_style(path: Path) -> str:
    try:
        record = json.loads(path.with_suffix('.png.json').read_text(encoding='utf-8'))
        if isinstance(record, dict):
            return record.get('style', 'front')
    except (OSError, ValueError):
        pass
    return 'title' if 'Named_Titles' in path.parts else 'snapshot' if 'Named_Snaps' in path.parts else 'front'


def _atomic(path: Path, data: bytes) -> None:
    if path.drive.startswith('\\\\'):
        raise ArtworkError('Cover downloads and generated artwork must use a local cache.')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _get(url: str, maximum: int) -> bytes:
    # Prefer the built-in Windows HTTPS client in the frozen application;
    # source runs and systems without curl keep the standard Python transport.
    curl = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/curl.exe"
    if os.name == "nt" and getattr(sys, "frozen", False) and curl.is_file():
        result = subprocess.run([str(curl), "--silent", "--show-error", "--fail", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", str(TIMEOUT),
            "--max-time", str(TIMEOUT * 2), "--max-filesize", str(maximum),
            "--user-agent", "Retro-Recomp/0.7.0 (cover downloader)", "--write-out", "%{http_code}", url],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT * 2 + 2,
            creationflags=subprocess.CREATE_NO_WINDOW)
        status_bytes = result.stdout[-3:]
        status = int(status_bytes) if status_bytes.isdigit() else 0
        if status >= 400:
            raise urllib.error.HTTPError(url, status, "Réponse HTTP du fournisseur", {}, None)
        if result.returncode == 63 or len(result.stdout) > maximum + 3:
            raise ArtworkError("Réponse du serveur trop volumineuse.")
        if result.returncode or status != 200:
            raise ArtworkError(f"Téléchargement HTTPS impossible (client Windows, code {result.returncode}, HTTP {status}).")
        return result.stdout[:-3]
    request = urllib.request.Request(url, headers={"User-Agent": "Retro-Recomp/0.7.0 (cover downloader)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        data = response.read(maximum + 1)
    if len(data) > maximum:
        raise ArtworkError("Réponse du serveur trop volumineuse.")
    return data


def _public_get(url: str, maximum: int, unavailable: set[str]) -> bytes:
    """Through the host's health shared by every search (cover_sources.host_open): a host that keeps failing, or whose
    hourly quota is spent (GitHub's API), is skipped instead of being asked once per game."""
    host = cover_sources.host_of(url)
    if host in unavailable or not cover_sources.host_open(host):
        if cover_sources.quota_returns(host):
            raise QuotaError("GitHub's hourly limit for catalogue lookups is reached.")
        raise ArtworkError('Public artwork server unavailable for this search.')
    try:
        data = _get(url, maximum)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429) and host == GITHUB_API:
            try:
                returns_at = float((exc.headers or {}).get('X-RateLimit-Reset') or 0)
            except (TypeError, ValueError):
                returns_at = 0
            cover_sources.quota_spent(host, returns_at)
            raise QuotaError("GitHub's hourly limit for catalogue lookups is reached.") from None
        if exc.code >= 500:
            unavailable.add(host)
            cover_sources.host_failed(host)
        else:
            cover_sources.host_answered(host)
        raise
    except (ArtworkError, OSError, subprocess.TimeoutExpired):
        unavailable.add(host)
        cover_sources.host_failed(host)
        raise
    cover_sources.host_answered(host)
    return data


def _catalog(directory: Path, system_id: str = 'sms', category: str = 'Named_Boxarts',
             unavailable: set[str] | None = None) -> list[str]:
    with _catalog_locks[system_id]:
        return _load_catalog(directory, system_id, category, unavailable)


def _load_catalog(directory: Path, system_id: str, category: str = 'Named_Boxarts',
                  unavailable: set[str] | None = None) -> list[str]:
    unavailable = unavailable if unavailable is not None else set()
    repository = REPOSITORIES[system_id]
    # Contents listings stop at 1,000 files (the Game Boy exceeds it), and a recursive tree of a large repository is
    # refused (the PlayStation's): the category's own folder is read, from the root's listing.
    root_url = f"https://api.github.com/repos/{repository}/git/trees/{LIBRETRO_BRANCH}"
    cache = directory / 'Downloaded' / ('libretro-catalog.json' if category == 'Named_Boxarts'
                                      else f'libretro-{category}-catalog.json')
    try:
        record = json.loads(cache.read_text(encoding="utf-8"))
        if (record.get("repository") == repository and record.get('format') == 2
                and time.time() - record["downloaded_at"] < 7 * 86400):
            return _catalog_names(record["names"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    try:
        root = json.loads(_public_get(root_url, 8 * 1024 * 1024, unavailable))
        folder = next((r for r in root.get('tree', []) if isinstance(r, dict) and r.get('path') == category
                       and r.get('type') == 'tree' and re.fullmatch(r'[0-9a-f]{40}', str(r.get('sha', '')))), None)
        if folder is None:
            raise ArtworkError('Catalogue Libretro indisponible.')
        record = json.loads(_public_get(f"https://api.github.com/repos/{repository}/git/trees/{folder['sha']}",
                                        16 * 1024 * 1024, unavailable))
        if not isinstance(record, dict) or record.get('truncated') or not isinstance(record.get('tree'), list):
            raise ArtworkError('Catalogue Libretro indisponible.')
        names = _catalog_names([r['path'] for r in record['tree']
            if isinstance(r, dict) and r.get('type') == 'blob' and isinstance(r.get('path'), str)])
    except QuotaError:
        raise
    except (ArtworkError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            exc.close()
        raise ArtworkError('Catalogue Libretro indisponible.') from None
    _atomic(cache, json.dumps({"repository": repository, 'format': 2,
                             "downloaded_at": time.time(), "names": names}).encode())
    return names


def _catalog_names(names) -> list[str]:
    if not isinstance(names, list):
        raise ArtworkError("Catalogue de covers invalide.")
    return [n for n in names if isinstance(n, str) and n.lower().endswith(".png")
        and not any(c in n for c in ('/', '\\', '\x00')) and len(n) < 240]


def _one_per_name(names: list[str]) -> list[str]:
    """A provider's catalogue may file one box under two spellings of the same name (MAME's ": " as " - " and as "_ "): they are the
    same game and edition, so one stands for both and the choice is not refused as ambiguous. Only a machine that offers extra titles
    (`cover_titles`) asks for it, and local images never go through it."""
    seen, unique = set(), []
    for name in sorted(names):
        key = normalized(Path(name).stem)
        if key not in seen:
            seen.add(key)
            unique.append(name)
    return unique


def _link_target(data: bytes) -> str | None:
    """The name of the picture a link of the collection stands for: GitHub's raw address answers a symbolic link with its text, a name beside
    it (one Super Nintendo box in six, one Saturn box in ten)."""
    if not 5 <= len(data) <= 260 or data.startswith(b'\x89PNG'):
        return None
    try:
        name = data.decode('utf-8').strip().removeprefix('./')
    except UnicodeDecodeError:
        return None
    return name if name.lower().endswith('.png') and not any(c in name for c in '/\\\0\r\n') else None


def _download(rom_name: str, title: str, directory: Path, emit, system_id: str = 'sms',
              category: str = 'Named_Boxarts', unavailable: set[str] | None = None,
              extra_titles: tuple[str, ...] = ()) -> tuple[Path, str]:
    unavailable = unavailable if unavailable is not None else set()
    # A machine whose profile names no libretro-thumbnails repository (CPS-1) has nothing to search here: the
    # caller moves on to its other sources instead of the conversion stopping on a missing key.
    if system_id not in REPOSITORIES:
        raise ArtworkError('No libretro thumbnails catalogue for this machine.')
    repository = REPOSITORIES[system_id]
    # GitHub's raw files only: libretro's own thumbnail server answers « not found » to every request (checked 20 Nov 2026).
    raw_base = f'https://raw.githubusercontent.com/{repository}/{LIBRETRO_BRANCH}/{category}/'
    # Libretro replaces filename-restricted characters (including &) with _.
    filename = re.sub(r'[&*/:`<>?\\|"\x00-\x1f]', "_", rom_name) + ".png"
    emit(f'Artwork: searching Libretro ({PUBLIC_MEDIA[category]})…')

    def retrieve(name):
        url = raw_base + urllib.parse.quote(name, safe='')
        try:
            data = _public_get(url, MAX_IMAGE_BYTES, unavailable)
            target = _link_target(data)
            if target:
                url = raw_base + urllib.parse.quote(target, safe='')
                data = _public_get(url, MAX_IMAGE_BYTES, unavailable)
            return _image(data), url
        except (ArtworkError, OSError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
        return None

    result = retrieve(filename)
    if result is None:
        match = choose_cover(_one_per_name(_catalog(directory, system_id, category, unavailable)) if extra_titles
                             else _catalog(directory, system_id, category, unavailable), rom_name, title,
                             regional_fallback=True,system_id=system_id, extra_titles=extra_titles)
        if not match:
            # Last, the other official editions of an arcade game, by their exact names only.
            match = _exact_fallback(_catalog(directory, system_id, category, unavailable),
                                    profile_cover_fallback_titles(system_id, Path(rom_name + '.zip')))
        if not match:
            raise ArtworkError('No matching artwork in this Libretro collection.')
        filename = match
        result = retrieve(filename)
    if result is None:
        raise ArtworkError('No usable image from the Libretro thumbnails.')
    image, url = result
    # Store validated PNG content, regardless of the server's content-type.
    buffer = BytesIO(); image.save(buffer, format="PNG")
    path = _store_download(directory, filename, buffer.getvalue(), {"provider": "libretro", "url": url,
        'source_page': f'https://github.com/{repository}', 'style': PUBLIC_MEDIA[category],
        "downloaded_utc": datetime.now(timezone.utc).isoformat()})
    return path, url


def _referenced_cover(reference: dict, storage: Path, *, online: bool) -> dict | None:
    """Reuse a reviewed download, including after a previously wrong cache entry."""
    metadata = storage / 'References' / (reference['id'] + '.json')
    try:
        record = json.loads(metadata.read_text(encoding='utf-8'))
        relative = Path(record['image'])
        path = (storage / relative).resolve()
        if (relative.is_absolute() or not relative.parts or relative.parts[0] != 'Downloaded'
                or not path.is_relative_to(storage.resolve())
                or record['revision'] != reference['revision']):
            raise ValueError('Stale cover reference.')
        cover = _downloaded_cover(path)
        if (record['sha256'] != hashlib.sha256(cover['data']).hexdigest()
                or cover['url'] not in reference['image_urls']
                or cover.get('style') != reference['style']):
            raise ValueError('Stale cover download.')
        cover.update(source='reference_cache', reference_revision=reference['revision'])
        return cover
    except (OSError, ArtworkError, ValueError, KeyError, TypeError, AttributeError):
        pass
    if not online:
        return None
    for url in reference['image_urls']:
        try:
            image = _image(_get(url, MAX_IMAGE_BYTES))
            buffer = BytesIO(); image.save(buffer, format='PNG')
            data = buffer.getvalue()
            record = {'provider': 'reference', 'url': url, 'source_page': reference['source_page'],
                      'style': reference['style'], 'reference_revision': reference['revision'],
                      'downloaded_utc': datetime.now(timezone.utc).isoformat()}
            path = _store_download(storage, reference['id'] + '.png', data, record)
            _atomic(metadata, json.dumps({'revision': reference['revision'],
                'image': path.relative_to(storage).as_posix(),
                'sha256': hashlib.sha256(data).hexdigest()}, indent=2).encode())
            return {'path': path, 'data': data, 'source': 'reference', **{k: record[k]
                    for k in ('url', 'source_page', 'style', 'reference_revision')}}
        except (ArtworkError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
    return None


def resolve_cover(rom_path: Path, title: str, directory: Path, *, explicit: Path | None = None,
                  online: bool = True, cache_directory: Path | None = None,
                  system_id: str = 'sms', settings: dict | None = None, emit=print, boxes_only: bool = False) -> dict:
    """The game's cover from the sources in order (docs/BOXART.md). `boxes_only`: a search that wants a box and nothing else
    (the front-end's) takes no title screen or game image, saved or online, and asks for none."""
    if explicit is not None:
        path = explicit.resolve()
        data = _read_image(path)  # Explicit selection errors must be actionable.
        return {"path": path, "source": "explicit", "url": None, "data": data}
    if cache_directory is None and directory.drive.startswith('\\\\'):
        cache_directory = boxart_cache_directory(system_id)
    settings = settings if settings is not None else load_settings()
    prefer3d = settings.get('box_3d', False) is True
    extra_titles = profile_cover_titles(system_id, rom_path)
    active = [p for p in SERVICE_ORDER
              if available(p, system_id) and configured(p, settings.get('accounts', {}).get(p, {}))]
    cached = None
    local = None
    storage = cache_directory or directory
    digest = _file_digest(rom_path)
    key = _rom_key(rom_path, digest)

    def remember(cover):
        return _remember_cover(cover, storage, key, system_id, prefer3d)

    saved = _saved_cover(storage, key, system_id, prefer3d, online)
    if saved is None and key != digest:
        former = _saved_cover(storage, digest, system_id, prefer3d, online)
        if former is not None and _names_the_game(former, rom_path, title, system_id):
            saved = remember(former)
    if saved is not None and _borrowed(saved, rom_path, title, system_id, extra_titles):
        saved = None
    reference = cover_reference(system_id, digest, rom_path.stem, prefer3d=prefer3d)
    if reference is not None:
        if (saved is not None and saved.get('reference_revision') == reference['revision']
                and saved.get('url') in reference['image_urls']
                and saved.get('style') == reference['style']):
            emit('Box art: reusing the reviewed cover download.')
            return saved
        reviewed = _referenced_cover(reference, storage, online=online)
        if reviewed is not None:
            emit('Box art: using a reviewed online reference.')
            return remember(reviewed)
        if online:
            emit('Box art: reviewed source unavailable; continuing the usual search.')
    if saved is not None and boxes_only and saved.get('style') in ('title', 'snapshot'):
        saved = None          # a box is wanted: the saved title screen or game image does not answer
    if saved is not None:
        emit('Box art: reusing the saved download.')
        return saved

    def style_matches(cover):
        return prefer3d or cover.get('style') != 'box3d'

    def fresh(cover):
        if online and not style_matches(cover):
            return False  # A completed search cannot make a 3D box a front cover.
        # Regeneration reuses downloaded art, even after account changes.
        # A new explicit 3D preference may try once for a real box instead.
        return (not online or not prefer3d or cover.get('style') == 'box3d'
                or cover.get('checked_box_3d') is True)

    if cache_directory is not None and cache_directory.resolve() != directory.resolve():
        try:
            cover = resolve_cover(rom_path, title, cache_directory, online=False,
                                  system_id=system_id, settings=settings, emit=emit, boxes_only=boxes_only)
            other = online and _another_region(cover['path'].name, rom_path.stem)      # its own region's box is asked for first
            if cover['source'].endswith('_cache') and fresh(cover) and not other:
                return remember(cover)
            if cover['source'].endswith('_cache'):
                cached = cover
        except ArtworkError:
            pass
    paths = sorted((p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in FORMATS),
        key=lambda p: ("Downloaded" in p.relative_to(directory).parts, str(p).casefold())) if directory.exists() else []
    # Explicit selections were handled above. Automatic local matches may be
    # Batocera mixed-media compositions, so prefer online boxes when enabled.
    for downloaded in (True, False):
        pool = [p for p in paths if ("Downloaded" in p.relative_to(directory).parts) == downloaded]
        match = None
        groups = (('box3d', 'front', 'auto', 'title', 'snapshot') if prefer3d else
                  ('front', 'auto', 'box3d', 'title', 'snapshot')) if downloaded else (None,)
        if boxes_only:
            groups = tuple(group for group in groups if group not in ('title', 'snapshot'))
        for category in groups:
            candidates = [p for p in pool if not downloaded or
                (_download_style(p) == category and (not online or prefer3d or category != 'box3d'))]
            try:
                match = choose_cover([str(p.relative_to(directory)) for p in candidates], rom_path.stem, title,system_id=system_id,
                                     extra_titles=extra_titles)
            except ArtworkError:
                if not online:
                    raise
                emit('Box art: ambiguous local editions; continuing the online search.')
                continue
            if match:
                break
        if match:
            path = directory / match
            try:
                data = _read_image(path)
            except (OSError, ArtworkError) as exc:
                emit(f"Cover locale inutilisable : {exc}")
                continue
            if downloaded:
                try:
                    cover = _downloaded_cover(path)
                except ArtworkError:
                    continue
            else:
                cover = {'path': path, 'source': 'local', 'url': None, 'data': data, 'style': 'auto'}
            if not downloaded and online:
                local = cover
                continue
            if not downloaded or (fresh(cover) and not (online and _another_region(path.name, rom_path.stem))):
                return remember(cover)
            cached = cover

    def from_service(provider, account):
        emit(f"Box art: searching {PROVIDERS[provider][0]}…")
        try:
            cover = fetch(provider, account, rom_path, title, system_id,
                          prefer3d=prefer3d, normalize=normalized)
            if cover is None:
                return None
            if not prefer3d and cover.style == 'box3d':
                emit(f"Box art · {PROVIDERS[provider][0]}: no front cover; trying the next source.")
                return None
            image = _image(cover.data)
            buffer = BytesIO(); image.save(buffer, format='PNG')
            filename = re.sub(r'[&*/:`<>?\\|"\x00-\x1f]', '_', rom_path.stem) + '.png'
            data = buffer.getvalue()
            record = {'provider': provider, 'source_page': _public_url(cover.source_page),
                      'url': _public_url(cover.url), 'style': cover.style, 'title': cover.title,
                      'checked_sources': active, 'settings_revision': settings.get('revision', ''),
                      'checked_box_3d': prefer3d,
                      'checked_image_policy': IMAGE_SOURCE_POLICY,
                      'sha256': hashlib.sha256(data).hexdigest(),
                      'downloaded_utc': datetime.now(timezone.utc).isoformat()}
            path = _store_download(storage, filename, data, record)
            return remember({'path': path, 'source': provider, 'data': data, 'url': record['url'],
                             'source_page': record['source_page'], 'style': cover.style, 'title': cover.title})
        except CoverServiceError as exc:
            emit(f"Box art · {PROVIDERS[provider][0]}: {exc}")
        except (ArtworkError, OSError):
            emit(f"Box art · {PROVIDERS[provider][0]}: unusable image; trying the next source.")
        return None

    if online:
        for provider in active:
            account = settings.get('accounts', {}).get(provider, {})
            if not configured(provider, account):
                continue
            found = from_service(provider, account)
            if found is not None:
                return found
        if (cached is not None and cached.get('style') not in ('title', 'snapshot')
                and style_matches(cached) and not _another_region(cached['path'].name, rom_path.stem)):
            _checked_cache(cached['path'], active, settings)
            return remember(cached)
        unavailable, quota_said = set(), False
        media = [(category, style) for category, style in PUBLIC_MEDIA.items()
                 if not boxes_only or style not in ('title', 'snapshot')]
        for category, style in media:
            try:
                path, url = _download(rom_path.stem, title, cache_directory or directory,
                                      emit, system_id, category, unavailable, extra_titles)
            except (ArtworkError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    exc.close()
                if isinstance(exc, QuotaError) and not quota_said:
                    quota_said = True
                    returns = cover_sources.quota_returns(GITHUB_API)
                    emit("Box art: GitHub's hourly limit for the libretro catalogues is reached"
                         + (f" until {time.strftime('%H:%M', time.localtime(returns))}" if returns else '')
                         + '; only exact file names were tried.')
                # Only boxes matching the requested style beat a screenshot.
                # Keep an incompatible 3D image on disk for offline/3D use.
                if cached is not None and style_matches(cached) and (
                        cached.get('style') not in ('title', 'snapshot') or
                        (category == 'Named_Titles' and cached.get('style') == 'title')):
                    _checked_cache(cached['path'], active, settings)
                    return remember(cached)
                # An arcade set's flyer from ArcadeItalia (no account), after the libretro boxes and before any title screen.
                if category == 'Named_Boxarts' and available('arcadeitalia', system_id):
                    found = from_service('arcadeitalia', {})
                    if found is not None:
                        return found
                if category == 'Named_Boxarts' and local is not None:
                    emit('Box art: online boxes unavailable; using the matching local image.')
                    return local
                continue
            _checked_cache(path, active, settings)
            return remember({'path': path, 'source': 'libretro', 'url': url, 'data': _read_image(path),
                             'style': style, 'source_page': f'https://github.com/{REPOSITORIES[system_id]}'})
        if cached is not None and style_matches(cached) and not (boxes_only and cached.get('style') in ('title', 'snapshot')):
            return remember(cached)
        if boxes_only and cover_sources.quota_returns(GITHUB_API):
            raise QuotaError("No box art found yet: GitHub's hourly limit for the libretro catalogues is reached.")
        raise ArtworkError('No box art, title screen or game image found for this title.')
    raise ArtworkError("Aucune cover locale correspondante ; téléchargement désactivé.")


def _checked_cache(path, active, settings):
    if path.drive.startswith('\\\\'):
        return  # Never update sidecars in read-only network source collections.
    record_path = path.with_suffix('.png.json')
    try:
        record = json.loads(record_path.read_text(encoding='utf-8'))
        record.update(checked_sources=active, settings_revision=settings.get('revision', ''),
                      checked_box_3d=settings.get('box_3d', False) is True,
                      checked_image_policy=IMAGE_SOURCE_POLICY)
        record['url'] = _public_url(record.get('url'))
        record['source_page'] = _public_url(record.get('source_page'))
        _atomic(record_path, json.dumps(record, indent=2).encode())
    except (OSError, ValueError, AttributeError):
        pass  # Provenance bookkeeping must not invalidate an otherwise good image.


def _public_url(url) -> str | None:
    if not isinstance(url, str):
        return None
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if (parsed.scheme != 'https' or parsed.username or parsed.password or
            any(key.casefold() in ('apikey', 'devid', 'devpassword', 'ssid', 'sspassword',
                                  'client_id', 'client_secret', 'access_token', 'token')
                for key, value in urllib.parse.parse_qsl(parsed.query))):
        return None
    return url


def icon_image(image: Image.Image, size: int) -> Image.Image:
    """Fit the source directly to one resource size, preserving its silhouette."""
    fitted = ImageOps.contain(image, (size, size), Image.Resampling.LANCZOS)
    square = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    square.alpha_composite(fitted, ((size-fitted.width)//2, (size-fitted.height)//2))
    return square


def tagged_icon_image(square: Image.Image, size: int, tags: list[Image.Image]) -> Image.Image:
    """Compose a discreet badge at the cover's bottom-left, at each ICO size."""
    image = square.resize((size, size), Image.Resampling.LANCZOS)
    visible = image.getchannel("A").point(lambda a: 255 if a >= 32 else 0).getbbox()
    if not visible:
        return image
    # 30% smaller than the initial 27% badge, rounded to whole icon pixels.
    edge = max(ICON_TAG_LAYOUT["minimum_size"], round(size * ICON_TAG_LAYOUT["size_ratio"]))
    margin = max(1, round(size * ICON_TAG_LAYOUT["margin_ratio"]))
    y = visible[3] - margin
    for tag in tags:
        badge = ImageOps.contain(tag, (edge, edge), Image.Resampling.LANCZOS)
        halo = Image.new("RGBA", (badge.width+2, badge.height+2), (255, 255, 255, 0))
        mask = Image.new("L", halo.size)
        mask.paste(badge.getchannel("A"), (1, 1))
        halo.putalpha(mask.filter(ImageFilter.MaxFilter(3)))
        halo.alpha_composite(badge, (1, 1))
        # Fade the entire badge, including the halo, leaving the cover intact.
        halo.putalpha(halo.getchannel("A").point(lambda a: round(a * ICON_TAG_LAYOUT["opacity"])))
        x = max(0, visible[0] - round(halo.width * ICON_TAG_LAYOUT["left_overhang_ratio"]))
        y -= halo.height
        image.alpha_composite(halo, (x, max(0, y)))
        y -= margin
    return image


def _write_icon(game: Path, image: Image.Image, tag_images: list, tag_sources: list, report: dict) -> Image.Image:
    """game.ico, game-icon.png and the resource line that embeds the icon, from one RGBA picture; returns the 256 square."""
    buffer = BytesIO()
    # Each size comes straight from the full-resolution source, never from
    # an intermediate 256px thumbnail. Tags are composed at each size too.
    frames = [tagged_icon_image(icon_image(image, n), n, tag_images)
              if tag_images else icon_image(image, n) for n in ICON_SIZES]
    square = frames[-1]
    square.save(buffer, format="ICO", sizes=[(n, n) for n in ICON_SIZES], append_images=frames[:-1])
    if tag_images:
        report.update(tags=[s["id"] for s in tag_sources], tag_assets=tag_sources,
                      tag_layout=dict(ICON_TAG_LAYOUT))
    _atomic(game / "game.ico", buffer.getvalue())
    # Unicode RC input encoded explicitly; filename is generated, fixed and
    # relative to GAME_DIR so user image paths never enter RC source text.
    (game / "game_resources.rc").write_text('#pragma code_page(65001)\n101 ICON "game.ico"\n', encoding="utf-8")
    square.save(game / "game-icon.png")
    report.update(embedded=True, icon_sha256=hashlib.sha256(buffer.getvalue()).hexdigest(),
                  sizes=list(ICON_SIZES), resource_id=101)
    return square


def _icon_tag_images(tags, tag_directory, report: dict, emit) -> tuple[list, list]:
    images, sources = [], []
    for tag_id in dict.fromkeys(tags):
        try:
            filename = ICON_TAGS.get(tag_id)
            if filename is None:
                raise ArtworkError(f"Tag inconnu : {tag_id}")
            data = _read_image((tag_directory or ASSETS / "assets") / filename)
            tag = _image(data)
            images.append(tag.crop(tag.getchannel("A").getbbox()))
            sources.append({"id": tag_id, "asset_sha256": hashlib.sha256(data).hexdigest()})
        except (ArtworkError, OSError) as exc:
            report.setdefault("tag_warnings", []).append(str(exc))
            emit(f"Tag d'icône indisponible : {exc}. La cover reste utilisée.")
    return images, sources


def _machine_picture(game: Path, system_id: str, picture: bytes | None, tags, tag_directory, report: dict, emit) -> bool:
    """The machine's own icon as the game's (report["stand_in"] == "machine"); False when `picture` cannot be used."""
    if picture is None:
        return False
    try:
        image = _image(picture)
        image = image.crop(image.getchannel("A").getbbox())
        _write_icon(game, image, *_icon_tag_images(tags, tag_directory, report, emit), report)
    except (ArtworkError, OSError, ValueError) as exc:
        emit(f"Icône de la machine inutilisable : {exc}. La conversion continue.")
        return False
    name, digest = machine_icons.ICONS[system_id]
    report.update(stand_in="machine", machine_icon={"file": name, "commit": machine_icons.COMMIT, "sha256": digest})
    emit(f"Icône : celle de la machine ({name}).")
    return True


# Our own pictures, which a machine may hand over as a game's "cover" when it found none (ScummVM's folder_cover).
STAND_INS = ('assets/Retro-Recomp-icon-256.png', 'assets/Retro-Recomp-cartridge-256.png')


def _is_stand_in(path: Path) -> bool:
    return any(Path(path) == ASSETS / name for name in STAND_INS)


def _cartridge_icon(game: Path, report: dict, emit) -> None:
    """Retro-Recomp's cartridge, copied as it is: neither a cover nor a machine icon. Never the logo, which stands for
    the converter only (Arthur, 13 December 2026)."""
    try:
        data = (ASSETS / "assets/Retro-Recomp-cartridge.ico").read_bytes()
        _atomic(game / "game.ico", data)
        _atomic(game / "game-icon.png", (ASSETS / "assets/Retro-Recomp-cartridge-256.png").read_bytes())
        (game / "game_resources.rc").write_text('#pragma code_page(65001)\n101 ICON "game.ico"\n', encoding="utf-8")
    except OSError as exc:
        emit(f"Icône de la cartouche indisponible : {exc}. La conversion continue.")
        return
    report.update(embedded=True, stand_in="cartridge", icon_sha256=hashlib.sha256(data).hexdigest(), resource_id=101)
    emit("Icône : la cartouche Retro-Recomp.")


def _cover_icon(game: Path, rom_path: Path, title: str, directory: Path, report: dict, *, explicit, online, cache_directory,
                tags, tag_directory, system_id, settings, emit) -> None:
    """The cover as the game's icon; `report` says so, or keeps the warning of why there is none."""
    try:
        settings = settings if settings is not None else load_settings()
        cover = resolve_cover(rom_path, title, directory, explicit=explicit, online=online,
                              cache_directory=cache_directory, system_id=system_id, settings=settings, emit=emit)
        image = _image(cover["data"])
        original_size = list(image.size)
        style = cover.get('style', 'auto')
        # A real box is used as supplied. A front remains a front: no invented
        # spine, perspective, border or decoration. Trim empty alpha only.
        image = image.crop(image.getchannel("A").getbbox())
        visible_size = list(image.size)
        square = _write_icon(game, image, *_icon_tag_images(tags, tag_directory, report, emit), report)
        report.update(source=cover["source"], image=str(cover["path"]), url=cover["url"],
            image_sha256=hashlib.sha256(cover["data"]).hexdigest(), image_size=original_size,
            visible_image_size=visible_size, largest_icon_size=max(ICON_SIZES),
            source_resolution_sufficient=max(visible_size) >= max(ICON_SIZES),
            fit="preserve_aspect_trim_transparent_margins")
        report.update(source_page=cover.get('source_page'),
                      reference_revision=cover.get('reference_revision'),
                      media_style=style,
                      box_style='source_3d' if style == 'box3d' else 'original')
        emit(f"Icône : {cover['path'].name} ({cover['source']}).")
        if style in ('title', 'snapshot'):
            emit(f'Icon fallback: {"title screen" if style == "title" else "in-game image"}; no box art found.')
        if report["tags"]:
            emit("Tags de l'icône : " + ", ".join(report["tags"]) + ".")
    except (ArtworkError, OSError, urllib.error.URLError, ValueError, subprocess.TimeoutExpired) as exc:
        if explicit is not None:
            raise ArtworkError(f"Impossible d'utiliser la cover choisie : {exc}") from exc
        report["warning"] = str(exc)
        emit(f"Icône de cover indisponible : {str(exc).rstrip('.')}. La conversion continue.")


def prepare_icon(game: Path, rom_path: Path, title: str, directory: Path, *, explicit: Path | None = None,
                 online: bool = True, enabled: bool = True, cache_directory: Path | None = None,
                 tags: tuple[str, ...] = (), tag_directory: Path | None = None,
                 system_id: str = 'sms', settings: dict | None = None, machine_icon: bool | None = None,
                 emit=print) -> dict:
    """The game's icon in `game` (game.ico, game-icon.png, the resource line): its cover, else its machine's icon, else
    Retro-Recomp's cartridge. `machine_icon` True puts the machine's icon whatever the cover (None: the player's preference); a
    stand-in is named in report["stand_in"], and report["source"] still says why the cover is not there."""
    resource, icon = game / "game_resources.rc", game / "game.ico"
    # Always replace the generated resource description, including when a
    # formerly covered game is reconverted with --no-cover or without its art.
    resource.write_text("/* Generated optional game icon. */\n", encoding="ascii")
    report = {"embedded": False, "source": "disabled" if not enabled else "missing",
        "online_enabled": online, "image": None, "url": None, "tags": [], "requested_tags": list(tags)}
    if explicit is not None and _is_stand_in(explicit):
        explicit = None
    forced = machine_icons.forced() if machine_icon is None else machine_icon
    picture = machine_icons.icon(system_id, online) if forced else None
    if _machine_picture(game, system_id, picture, tags, tag_directory, report, emit):
        report["source"] = "forced"
        return report
    if enabled:
        _cover_icon(game, rom_path, title, directory, report, explicit=explicit, online=online,
                    cache_directory=cache_directory, tags=tags, tag_directory=tag_directory, system_id=system_id,
                    settings=settings, emit=emit)
    if not report["embedded"]:
        if not forced:
            picture = machine_icons.icon(system_id, online)
        if not _machine_picture(game, system_id, picture, tags, tag_directory, report, emit):
            _cartridge_icon(game, report, emit)
    return report
