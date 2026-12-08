"""Find the system's CA bundle for the frozen Linux converter.

The Linux release is built on Debian, so the OpenSSL it carries looks for
certificates only at Debian's compiled-in path (/usr/lib/ssl/cert.pem). On
Fedora, Bazzite, Arch, openSUSE or Alpine that path does not exist, every HTTPS
request fails certificate verification, and the player sees only "no
connection". This module points OpenSSL at the bundle the distribution really
keeps, once, before the first request. Windows and macOS are never touched.
The distribution's own store (with the administrator's additions) stays the
source of trust.

One addition on every system (8 December 2026): the two roots of Let's
Encrypt, the authority of retro-recomp.com, are trusted too (`KNOWN_ROOTS`,
`trust_known_roots`). Windows installs a missing root only when Windows itself
checks a site, and Python reads its store as it is: on a PC where no program
had needed these roots, the converter said « cannot be reached » while a
browser opened the site (two players, 3 and 8 December 2026). Every store
already trusts these two roots; they are added, nothing is removed.
"""
from __future__ import annotations

import os
from pathlib import Path
import ssl
import sys

# One concatenated PEM file per distribution family, most common first.
BUNDLE_PATHS = (
    '/etc/ssl/certs/ca-certificates.crt',      # Debian, Ubuntu, Arch (symlink), Alpine
    '/etc/pki/tls/certs/ca-bundle.crt',        # Fedora, RHEL, Bazzite and other Fedora Atomic
    '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem',   # the same bundle, extracted path
    '/etc/ssl/ca-bundle.pem',                  # openSUSE
    '/var/lib/ca-certificates/ca-bundle.pem',  # openSUSE (older)
    '/etc/ssl/cert.pem',                       # Alpine, some BSD-like layouts
    '/etc/pki/tls/cacert.pem',                 # old RHEL
    '/usr/share/ca-certificates/ca-bundle.crt',
    '/usr/share/ssl/certs/ca-bundle.crt',
)

# ISRG Root X1 and X2 (Let's Encrypt), as Debian's ca-certificates ships them. SHA-256 of their DER:
# X1 96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6, X2 69729b8e15a86efc177a57afb7171dfc64add28c2fca8cf1507e34453ccb1470.
KNOWN_ROOTS = """-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
"""

_state: dict = {'done': False, 'path': None, 'warned': False}


def _usable(path) -> bool:
    try:
        return bool(path) and Path(path).is_file() and Path(path).stat().st_size > 0
    except OSError:
        return False


def _default_store_works() -> bool:
    """True when OpenSSL's own compiled-in locations already hold certificates."""
    paths = ssl.get_default_verify_paths()
    if _usable(paths.cafile):
        return True
    try:
        return bool(paths.capath) and any(Path(paths.capath).iterdir())
    except OSError:
        return False


def find_bundle(paths=BUNDLE_PATHS) -> str | None:
    for candidate in paths:
        if _usable(candidate):
            return candidate
    return None


def ensure(platform: str | None = None, environ=None, paths=BUNDLE_PATHS) -> str | None:
    """Set SSL_CERT_FILE to a system bundle when OpenSSL cannot find its own.

    Idempotent; returns the bundle used, or None when nothing was needed or
    nothing was found. A SSL_CERT_FILE or SSL_CERT_DIR the player set, or a
    default store that works, is never overridden."""
    environ = os.environ if environ is None else environ
    if environ is os.environ:
        trust_known_roots()
    if _state['done'] and platform is None and environ is os.environ:
        return _state['path']
    if (platform or sys.platform) != 'linux':
        return None
    if environ is os.environ:
        _state['done'] = True
    if _usable(environ.get('SSL_CERT_FILE')) or environ.get('SSL_CERT_DIR'):
        return None
    if environ is os.environ and _default_store_works():
        return None
    found = find_bundle(paths)
    if found:
        environ['SSL_CERT_FILE'] = found
        if environ is os.environ:
            _state['path'] = found
    return found


def trust_known_roots() -> bool:
    """Every default HTTPS context of this process (urllib, http.client) trusts KNOWN_ROOTS besides the system's store.
    Once per process; True when the hook was installed by this call."""
    if getattr(ssl._create_default_https_context, 'known_roots', False):
        return False
    system = ssl._create_default_https_context

    def with_known_roots(*args, **kwargs):
        context = system(*args, **kwargs)
        try:
            context.load_verify_locations(cadata=KNOWN_ROOTS)
        except (ssl.SSLError, ValueError):
            pass            # the system store alone, as before
        return context
    with_known_roots.known_roots = True
    ssl._create_default_https_context = with_known_roots
    return True


def is_verification_failure(error: BaseException | None) -> bool:
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, ssl.SSLCertVerificationError):
            return True
        reason = getattr(error, 'reason', None)
        error = reason if isinstance(reason, BaseException) else (error.__cause__ or error.__context__)
    return False


def note_failure(error: BaseException | None, write=None) -> bool:
    """Say once on stderr that a request failed on certificate verification
    (the window only shows 'no connection'). Returns True when it did."""
    if _state['warned'] or not is_verification_failure(error):
        return False
    _state['warned'] = True
    write = write or (lambda text: print(text, file=sys.stderr))
    if sys.platform == 'linux' and _state['path'] is None and find_bundle() is None:
        write('Retro-Recomp: HTTPS certificate verification failed and no system CA bundle was found. '
              'Install your distribution\'s ca-certificates package, or set SSL_CERT_FILE to a PEM bundle.')
    else:
        write('Retro-Recomp: HTTPS certificate verification failed (' + str(_state['path'] or 'default store')
              + '). The system clock, a proxy or an outdated CA bundle can cause it; '
                'SSL_CERT_FILE can name another PEM bundle.')
    return True
