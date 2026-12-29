"""The player's account on the service (online.py): sign-in by e-mailed code, the token file and the files
kept beside it, the pseudonym, the account view and the player's own portrait. Interface module: no game reads it."""

from __future__ import annotations

import http.client
import json
import os
import re
import tempfile

from . import __version__, data_places
from .online_link import API_PATH, ServiceConnectionError, ServiceError, _call, _owner_only, _picture, service_url


ACCOUNT_NAME = 'account.json'


def _account_path() -> Path:
    from .paths import data_directory
    return data_places.file(ACCOUNT_NAME, data_directory())


def _data() -> Path:
    """The data folder the account is in: the files that go with it are found from there (data_places.py)."""
    return data_places.data_of(_account_path())


def account() -> dict | None:
    """The signed-in account of this converter for the current service."""
    try:
        data = json.loads(_account_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or data.get('service') != service_url() or not service_url()
            or not isinstance(data.get('token'), str) or not data['token'].startswith('rr1_')):
        return None
    return data


def _save_account(data: dict | None) -> None:
    path = _account_path()
    if data is None:
        data_places.remove(ACCOUNT_NAME, _data())
        _forget_player()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp creates the file readable by its owner only on POSIX.
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            json.dump(data, file, indent=1, sort_keys=True)
        _owner_only(temporary)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def profile() -> dict | None:
    """The signed-in player's account view (pseudonym, avatar state); None
    when this converter is not signed in."""
    current = account()
    if not current:
        return None
    try:
        return _call('GET', 'account', token=current['token'])[1]
    except ServiceError as error:
        if error.status == 401:
            _save_account(None)
        raise


def avatar(limit: int = 2 * 1024 * 1024) -> bytes | None:
    """The player's own portrait as the server re-encoded it (WebP, 256 px):
    public as soon as it is sent (the maintainer moderates afterwards), or a
    legacy pending one; None without an account or a portrait."""
    current = account()
    if not current:
        return None
    try:
        return _picture(service_url() + API_PATH + 'account/avatar', {
            'User-Agent': f'RetroRecomp/{__version__}', 'Authorization': f"Bearer {current['token']}"}, 20, limit, ('image/webp',))
    except (OSError, http.client.IncompleteRead) as error:
        raise ServiceConnectionError() from error


# The header's player corner is kept locally: opening the converter shows the
# last portrait and score without a request. Profile and score are refreshed
# when the converter starts or its window comes back to the front, at most
# every PLAYER_REFRESH seconds (and at once after a sign-in or a send), so a
# purchase, an equipped item or a portrait changed on the site shows within
# minutes for two small requests (GET account and the cached GET board). The
# portrait is downloaded again only when its public file name changes.
PLAYER_NAME = 'account-player.json'
AVATAR_NAME = 'account-avatar.webp'


def _player_path() -> Path:
    return data_places.file(PLAYER_NAME, _data())


def _avatar_path() -> Path:
    return data_places.file(AVATAR_NAME, _data())


def _forget_player() -> None:
    data_places.remove(PLAYER_NAME, _data())
    data_places.remove(AVATAR_NAME, _data())


def pseudonym_chosen(profile) -> bool:
    """False while the account shows a pseudonym the server generated (the
    player is asked to choose one); true for older servers that do not say."""
    return not (isinstance(profile, dict) and profile.get('pseudonym_chosen') is False)


def _cached_avatar_url() -> str | None:
    try:
        return json.loads(_player_path().read_text(encoding='utf-8')).get('avatar_url')
    except (OSError, ValueError, AttributeError):
        return None


def request_code(email: str, language: str = 'en') -> None:
    """E-mail a sign-in code; the player has accepted the privacy terms."""
    _call('POST', 'auth/code', payload={'email': email, 'language': language, 'accept_terms': True})


def sign_in(email: str, code: str, label: str = '', pseudonym: str | None = None) -> dict:
    """Trade the e-mailed code for this converter's token, remembered locally.
    With `pseudonym`, an account that has none yet (or only a generated one)
    takes it; a taken one raises ServiceError 409 'pseudonym_taken', the code
    still unspent. Without one, the server generates one (since 26 October 2026)."""
    payload = {'email': email, 'code': code, 'label': label[:64]}
    if pseudonym and pseudonym.strip():
        payload['pseudonym'] = pseudonym.strip()[:PSEUDONYM_LIMIT]
    answer = _call('POST', 'auth/token', payload=payload)[1]
    token, details = answer.get('token'), answer.get('account')
    if not isinstance(token, str) or not token.startswith('rr1_') or not isinstance(details, dict):
        raise ServiceError(200, 'bad_answer')
    data = {'service': service_url(), 'token': token, 'email': str(details.get('email') or email),
            'pseudonym': details.get('pseudonym') if isinstance(details.get('pseudonym'), str) else None,
            'pseudonym_chosen': pseudonym_chosen(details)}
    _save_account(data)
    return data


PSEUDONYM_LIMIT = 32
_PSEUDONYM = re.compile(r'[^\W_][\w .\-]{1,30}[^\W_]')


def suggested_pseudonym() -> str:
    """A pseudonym to propose: "RetroPlayer_" and six random digits, like the
    ones the server generates (four collided too often); nothing about the
    computer or its user. The sign-in sends it only once the player edited it."""
    import secrets
    return f'RetroPlayer_{secrets.randbelow(1_000_000):06d}'


def valid_pseudonym(name: str) -> bool:
    """The server's rule: 3 to 32 letters, digits, spaces, '.', '_' or '-',
    starting and ending with a letter or a digit."""
    return bool(_PSEUDONYM.fullmatch(' '.join(str(name).split())))


def set_pseudonym(name: str) -> dict:
    """PATCH account {pseudonym}: the account view; ServiceError 400
    'invalid_pseudonym' or 409 'pseudonym_taken'."""
    current = account()
    if not current:
        raise ServiceError(401, 'unauthorized')
    try:
        details = _call('PATCH', 'account', payload={'pseudonym': ' '.join(str(name).split())}, token=current['token'])[1]
    except ServiceError as error:
        if error.status == 401:
            _save_account(None)
        raise
    if isinstance(details.get('pseudonym'), str):
        _save_account({**current, 'pseudonym': details['pseudonym'], 'pseudonym_chosen': pseudonym_chosen(details)})
    return details


def sign_out() -> None:
    """Forget the token here; revoking it on the server is best effort."""
    from . import report_queue
    report_queue.clear()        # they would leave under the next account
    from . import reports_sent
    reports_sent.clear()
    current = account()
    if current:
        try:
            _call('DELETE', 'auth/token', token=current['token'], timeout=8)
        except (ServiceError, ServiceConnectionError):
            pass
    _save_account(None)
