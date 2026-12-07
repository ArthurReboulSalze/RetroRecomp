"""A line that loses packets (service_link): connections within their time over every address, a GET tried again, anything
that changes the service only when no connection was made, and the uploads and the base's files as they were.

Local sockets only: a server that cuts its first connections, or never answers a TLS handshake; a connection nobody answers is
a local socket that never becomes writable."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import errno
import json
import os
import socket
import ssl
import threading
import time
import unittest
import urllib.error
from unittest.mock import patch

from retrorecomp import online, service_link

V4, V6 = socket.AF_INET, socket.AF_INET6


def address(family, host, port=1):
    return (family, socket.SOCK_STREAM, 0, '', (host, port) if family == V4 else (host, port, 0, 0))


class Server:
    """A fake service: `cut` first connections are closed without an answer, then each request gets `status`."""

    def __init__(self, test, cut=0, status=200):
        self.connections, self.requests = [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def handle(self):
                outer.connections.append(self.client_address)
                if len(outer.connections) > cut:
                    super().handle()

            def answer(self):
                length = int(self.headers.get('Content-Length') or 0)
                outer.requests.append((self.command, self.path, self.rfile.read(length)))
                data = json.dumps({'ok': True} if status < 400 else {'error': 'server'}).encode()
                self.send_response(status)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_POST = do_PATCH = do_DELETE = answer
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        environment = patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': f'http://127.0.0.1:{self.server.server_address[1]}'})
        environment.start()
        test.addCleanup(environment.stop)


class Dialling(unittest.TestCase):
    def silent_sockets(self, *hosts):
        """Patch the module's sockets: a connection to one of `hosts` starts and nobody ever answers it."""
        test, real = self, socket.socket

        class Silent(real):
            def connect_ex(self, target):
                if target[0] not in hosts:
                    return super().connect_ex(target)
                mute, peer = socket.socketpair()
                test.addCleanup(peer.close)
                mute.setblocking(False)
                try:
                    while True:                     # a full buffer: this end is never writable
                        mute.send(b'x' * 65536)
                except (BlockingIOError, InterruptedError):
                    pass
                self.close()
                socket.socket.__init__(self, fileno=mute.detach())
                self.setblocking(False)
                return errno.EWOULDBLOCK
        return patch.object(service_link.socket, 'socket', Silent)

    def listener(self):
        server = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(server.close)
        return server.getsockname()[1]

    def test_the_families_alternate_and_a_later_try_starts_with_the_other_one(self):
        found = [address(V6, 'a'), address(V6, 'b'), address(V4, 'c')]
        self.assertEqual([item[4][0] for item in service_link.in_turn(found)], ['a', 'c', 'b'])
        self.assertEqual([item[4][0] for item in service_link.in_turn(found, 1)], ['c', 'b', 'a'])
        self.assertEqual([item[4][0] for item in service_link.in_turn(found[:1], 2)], ['a'])

    def test_an_address_nobody_answers_costs_the_stagger_not_the_whole_time(self):
        port = self.listener()
        with patch.object(service_link.socket, 'getaddrinfo',
                          return_value=[address(V4, '127.0.0.9', port), address(V4, '127.0.0.1', port)]), \
                self.silent_sockets('127.0.0.9'):
            started = time.monotonic()
            link = service_link.dial('host', port, 4.0)
        self.addCleanup(link.close)
        self.assertEqual(link.getpeername(), ('127.0.0.1', port))
        self.assertLess(time.monotonic() - started, 2.0)

    def test_nobody_answering_ends_with_the_limit_whatever_the_number_of_addresses(self):
        hosts = ['127.0.0.7', '127.0.0.8', '127.0.0.9']
        with patch.object(service_link.socket, 'getaddrinfo', return_value=[address(V4, host) for host in hosts]), \
                patch.object(service_link, 'STAGGER', 0.05), self.silent_sockets(*hosts):
            started, spent = time.monotonic(), time.thread_time()
            with self.assertRaises(TimeoutError):
                service_link.dial('host', 1, 0.6)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertLess(time.thread_time() - spent, 0.3, 'it waits, it does not spin')

    def test_a_refused_address_lets_the_next_one_answer(self):
        port = self.listener()

        class Refusing(socket.socket):
            def connect_ex(self, target):
                return errno.ECONNREFUSED if target[0] == '127.0.0.9' else super().connect_ex(target)
        with patch.object(service_link.socket, 'getaddrinfo',
                          return_value=[address(V4, '127.0.0.9', port), address(V4, '127.0.0.1', port)]), \
                patch.object(service_link.socket, 'socket', Refusing):
            service_link.dial('host', port, 4.0).close()
        with patch.object(service_link.socket, 'getaddrinfo', return_value=[address(V4, '127.0.0.9', port)]), \
                patch.object(service_link.socket, 'socket', Refusing), self.assertRaises(ConnectionRefusedError):
            service_link.dial('host', port, 4.0)


class Trying(unittest.TestCase):
    def setUp(self):
        item = patch.object(service_link, 'PAUSE', 0.01)
        item.start()
        self.addCleanup(item.stop)

    def dropping(self, count):
        """The first `count` connections are never made."""
        real, calls = service_link.dial, []

        def dial(host, port, limit, first=0):
            calls.append((limit, first))
            if len(calls) <= count:
                raise TimeoutError('dropped')
            return real(host, port, limit, first)
        return patch.object(service_link, 'dial', dial), calls

    def test_a_get_gets_through_when_the_first_connections_are_dropped_or_cut(self):
        server = Server(self, cut=2)
        self.assertEqual(online._call('GET', 'status'), (200, {'ok': True}))
        self.assertEqual((len(server.connections), len(server.requests)), (3, 1), 'a new socket at each try')
        dropped, calls = self.dropping(2)
        with dropped:
            self.assertEqual(online._call('GET', 'status')[0], 200)
        self.assertEqual([first for _, first in calls], [0, 1, 2])
        self.assertTrue(all(limit <= service_link.CONNECT for limit, _ in calls))

    def test_three_lost_tries_are_the_end(self):
        server = Server(self, cut=9)
        with self.assertRaises(online.ServiceConnectionError):
            online._call('GET', 'status')
        self.assertEqual(len(server.connections), service_link.TRIES)

    def test_what_changes_the_service_is_tried_again_only_when_no_connection_was_made(self):
        for method in ('POST', 'PATCH', 'DELETE'):
            with self.subTest(method):
                server = Server(self)
                dropped, calls = self.dropping(2)
                with dropped:
                    self.assertEqual(online._call(method, 'account', payload={'a': 1})[0], 200)
                self.assertEqual((len(calls), len(server.requests)), (3, 1), 'done once')
                server = Server(self, cut=1)
                with self.assertRaises(online.ServiceConnectionError):
                    online._call(method, 'account', payload={'a': 1})
                self.assertEqual(len(server.connections), 1, 'bytes had left: never sent again')

    def test_an_answer_whatever_its_status_is_not_asked_again(self):
        server = Server(self, status=503)
        with self.assertRaises(online.ServiceError):
            online._call('GET', 'status')
        self.assertEqual(len(server.requests), 1)

    def test_what_another_try_would_not_change_is_said_at_once(self):
        url = urllib.error.URLError
        for error in (socket.gaierror(11001, 'no such host'), ConnectionRefusedError(), PermissionError(10013, 'firewall'),
                      ssl.SSLCertVerificationError('bad certificate'), OSError(errno.ENETUNREACH, 'no network')):
            self.assertFalse(service_link.lost(error), error)
            self.assertFalse(service_link.lost(url(error)), error)
        for error in (TimeoutError(), ConnectionResetError(), ssl.SSLEOFError()):
            self.assertTrue(service_link.lost(url(error)), error)

    def test_no_new_try_starts_once_the_callers_time_has_passed(self):
        Server(self)

        def slow(host, port, limit, first=0):
            calls.append(limit)
            time.sleep(0.3)
            raise TimeoutError
        calls = []
        with patch.object(service_link, 'dial', slow), self.assertRaises(online.ServiceConnectionError):
            online._call('GET', 'status', timeout=0.5)
        self.assertEqual(len(calls), 2)

    def test_the_uploads_keep_one_plain_try_and_a_difference_is_tried_again(self):
        server = Server(self, cut=1)
        with patch.object(service_link, 'dial', side_effect=AssertionError('the former connection is used')):
            with self.assertRaises(online.ServiceConnectionError):
                online._call('GET', 'a/get', retry=False)
            self.assertEqual(online._call('POST', 'contributions', body=b'x', retry=False)[0], 200)
        self.assertEqual(len(server.connections), 2)
        # Who asks for it: the three sends of paths. A difference of the base is a GET: nothing can be done twice (3 December 2026).
        import inspect
        from retrorecomp import online_base, online_sharing
        text = ''.join(inspect.getsource(module) for module in (online, online_sharing, online_base))   # online and its parts
        for start in ("_call('POST', 'contributions'", "f'contributions/{int(contribution)}/claims'",
                      "f'contributions/{contribution}/levels'"):
            self.assertIn('retry=False', text[text.index(start):text.index(start) + 260], start)
        difference = text.index('f"{BASE_ROUTE}/files/{item[\'file\']}"')
        self.assertNotIn('retry=False', text[difference:difference + 260])

    def test_a_tls_handshake_nobody_answers_is_tried_again_for_a_get_only(self):
        silent, accepted, held = socket.create_server(('127.0.0.1', 0)), [], []

        def accept():
            try:
                while True:
                    link, _ = silent.accept()
                    held.append(link)
                    accepted.append(time.monotonic())
            except OSError:
                pass
        threading.Thread(target=accept, daemon=True).start()
        self.addCleanup(lambda: [link.close() for link in (silent, *held)])
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': f'https://127.0.0.1:{silent.getsockname()[1]}'}), \
                patch.object(service_link, 'CONNECT', 0.3):
            with self.assertRaises(online.ServiceConnectionError):
                # 3 s: room for the two quick tries (0.3 s each, 0.2 s apart) on a slow runner; the last one waits the caller's
                # whole timeout for its handshake, and the default 20 s made this the suite's slowest network test.
                online._call('GET', 'status', timeout=3)
            self.assertEqual(len(accepted), 3)
            accepted.clear()
            with self.assertRaises(online.ServiceConnectionError):
                online._call('POST', 'account', payload={}, timeout=1)
            self.assertEqual(len(accepted), 1)


class Proxies(unittest.TestCase):
    """The proxy is the one of the moment: a local proxy that says what it was asked, named by the variables urllib reads live."""

    def setUp(self):
        self.asked = asked = []

        class Proxy(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                asked.append((self.command, self.path))
                data = b'{"through": true}'
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_CONNECT(self):
                asked.append((self.command, self.path))
                self.send_error(502)
        self.proxy = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
        threading.Thread(target=self.proxy.serve_forever, daemon=True).start()
        self.addCleanup(self.proxy.server_close)
        self.addCleanup(self.proxy.shutdown)
        clean = patch.dict(os.environ, {name: '' for name in os.environ if name.lower().endswith('_proxy')})
        clean.start()
        self.addCleanup(clean.stop)
        for name in [name for name in os.environ if name.lower().endswith('_proxy')]:
            del os.environ[name]
        # What the PC's own settings say is left out: only the variables speak here.
        registry = patch('urllib.request.getproxies', lambda: __import__('urllib.request').request.getproxies_environment())
        registry.start()
        self.addCleanup(registry.stop)
        self.address = f'http://127.0.0.1:{self.proxy.server_address[1]}'

    def test_a_proxy_that_comes_and_goes_is_followed_by_the_service_the_updater_and_the_base(self):
        import tempfile
        import urllib.request
        from pathlib import Path
        from retrorecomp import base_download
        server = Server(self)
        service = os.environ['RETRO_RECOMP_SERVICE']
        self.assertEqual(online._call('GET', 'status')[1], {'ok': True})
        with urllib.request.urlopen(service + '/x', timeout=5) as answer:
            self.assertEqual(answer.read(), b'{"ok": true}')
        self.assertEqual((self.asked, len(server.requests)), ([], 2), 'no proxy: direct')
        with patch.dict(os.environ, {'http_proxy': self.address}):           # a proxy program starts, the window stays open
            self.assertEqual(online._call('GET', 'status')[1], {'through': True})
            with urllib.request.urlopen(service + '/x', timeout=5) as answer:
                self.assertEqual(answer.read(), b'{"through": true}')
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(OSError):
                base_download.fetch(service + '/file', Path(folder) / 'x', 17, 'no', agent='test', allowed=lambda url: False,
                                    refused=lambda status: OSError(status))
        self.assertEqual(self.asked, [('GET', service + '/api/v1/status'), ('GET', service + '/x'), ('GET', service + '/file')])
        self.assertEqual(len(server.requests), 2)
        self.assertEqual(online._call('GET', 'status')[1], {'ok': True}, 'and it is gone again')

    def test_https_goes_through_a_tunnel_and_a_bypassed_host_does_not(self):
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': 'https://service.invalid', 'https_proxy': self.address}):
            with self.assertRaises(online.ServiceConnectionError):
                online._call('GET', 'status')
            self.assertEqual(self.asked[0], ('CONNECT', 'service.invalid:443'))
            self.asked.clear()
            with patch.dict(os.environ, {'no_proxy': 'service.invalid'}), patch.object(service_link, 'dial', side_effect=ConnectionRefusedError()):
                with self.assertRaises(online.ServiceConnectionError):
                    online._call('GET', 'status')
            self.assertEqual(self.asked, [])


if __name__ == '__main__':
    unittest.main()
