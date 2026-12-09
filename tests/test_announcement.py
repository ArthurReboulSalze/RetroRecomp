"""The developer's message to every player (announcement.py) and the log panel's welcome (gui_welcome.py).

The site is never reached: a fake service on this computer answers, and the welcome is driven in a withdrawn window
(nothing is ever shown on screen)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from retrorecomp import announcement, online
from retrorecomp.announcement import MESSAGE, NOTHING, OFFLINE
from retrorecomp.i18n import tr


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass    # a client that gave up (the timeout test) is not an error here


class FakeAnnouncement(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        server.requests.append({'path': self.path, 'headers': dict(self.headers)})
        mode = server.mode
        if mode == 'slow':
            time.sleep(1.0)
        if mode in ('204', '404', '500'):
            self.send_response(int(mode))
            self.end_headers()
            if mode != '204':
                self.wfile.write(b'{"error":"not_found"}')
            return
        body = server.body if mode != 'bad' else b'{"active": true, "message": '
        self.send_response(200)
        self.send_header('Content-Type', 'application/json' if mode != 'html' else 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def answer(active=True, message='Hello everyone'):
    return {'active': active, 'message': message, 'updated_utc': '2026-11-16T15:00:00Z'}


class Rules(unittest.TestCase):
    def test_one_english_text_when_active(self):
        self.assertEqual(announcement.pick(answer()), 'Hello everyone')
        for value in (answer(False), answer(message=''), answer(message='  \n '), answer(message=None),
                      answer(message=42), {'active': 'true', 'message': 'x'}, {'active': 1, 'message': 'x'},
                      {'active': True}, {'active': True, 'messages': {'en': 'x'}}, None, [], 'Hello'):
            self.assertEqual(announcement.pick(value), '', value)

    def test_plain_text_only_cut_at_the_limit(self):
        self.assertEqual(announcement.LIMIT, 400)
        self.assertEqual(announcement.clean('a' * 460), 'a' * 400)
        self.assertEqual(len(announcement.pick(answer(message='é' * 500))), 400)
        # Line breaks and tabs are spaces; controls, escapes, bidirectional overrides and zero-width marks are left out.
        self.assertEqual(announcement.clean('One\nTwo\r\n\tThree'), 'One Two Three')
        self.assertEqual(announcement.clean('Bell\x07\x1b[31mred\x1b[0m'), 'Bell[31mred[0m')
        self.assertEqual(announcement.clean('abc‮dcba​!'), 'abcdcba!')
        self.assertEqual(announcement.clean('\x00\x7f\x9b'), '')
        # Characters Tk 8.6 cannot draw everywhere (outside the Basic Multilingual Plane) are left out.
        self.assertEqual(announcement.clean('New \U0001F389 release'), 'New release')
        # Markup and links stay text: nothing is interpreted, the characters are shown as they are.
        self.assertEqual(announcement.clean('<b>1.7.9</b> https://example.test'), '<b>1.7.9</b> https://example.test')
        self.assertEqual(announcement.clean('Hi !'), 'Hi !')     # a no-break space is kept
        for value in (None, 12, b'bytes', ['x']):
            self.assertEqual(announcement.clean(value), '')


class FakeService(unittest.TestCase):
    def setUp(self):
        self.server = QuietServer(('127.0.0.1', 0), FakeAnnouncement)
        self.server.requests, self.server.mode = [], 'ok'
        self.server.body = json.dumps(answer()).encode('utf-8')
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f'http://127.0.0.1:{self.server.server_address[1]}'
        service = patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': url})
        service.start()
        self.addCleanup(service.stop)

    def test_a_plain_get_with_nothing_about_the_player(self):
        self.assertEqual(announcement.read(), (MESSAGE, 'Hello everyone'))
        request = self.server.requests[0]
        self.assertEqual(request['path'], '/api/v1/announcement')    # no query
        headers = {name.lower(): value for name, value in request['headers'].items()}
        self.assertNotIn('authorization', headers)
        self.assertNotIn('cookie', headers)
        self.assertTrue(headers['user-agent'].startswith('RetroRecomp/'))

    def test_the_site_answers_without_a_message_nothing(self):
        for body in (answer(False), answer(message=''), answer(message=' \t ')):
            self.server.body = json.dumps(body).encode('utf-8')
            self.assertEqual(announcement.read(), (NOTHING, ''), body)
        for mode in ('204', '404', '500'):
            self.server.mode = mode
            self.assertEqual(announcement.read(), (NOTHING, ''), mode)

    def test_a_bad_answer_nothing_and_no_error(self):
        for mode, body in (('bad', b''), ('html', b'<html>portal</html>'), ('ok', b'[1, 2]'),
                           ('ok', b'x' * (online.ANNOUNCEMENT_BYTES + 10))):
            self.server.mode, self.server.body = mode, body
            self.assertEqual(announcement.read(), (NOTHING, ''), mode)

    def test_a_timeout_is_offline_and_returns_soon(self):
        self.server.mode = 'slow'
        started = time.monotonic()
        self.assertEqual(announcement.read(timeout=0.3), (OFFLINE, ''))
        self.assertLess(time.monotonic() - started, 0.9)

    def test_an_answer_later_than_the_timeout_is_offline(self):
        def late(timeout):
            time.sleep(0.25)
            return answer()
        with patch.object(online, 'announcement', late):
            self.assertEqual(announcement.read(timeout=0.1), (OFFLINE, ''))
            self.assertEqual(announcement.read(timeout=2), (MESSAGE, 'Hello everyone'))

    def test_network_unreachable_is_offline_no_service_is_nothing(self):
        # A local port nobody listens on: the network cannot reach the site.
        closed = ThreadingHTTPServer(('127.0.0.1', 0), FakeAnnouncement)
        port = closed.server_address[1]
        closed.server_close()
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': f'http://127.0.0.1:{port}'}):
            self.assertEqual(announcement.read(timeout=2), (OFFLINE, ''))
        # A name that cannot be resolved counts the same (the request never leaves this computer).
        with patch.object(online, 'announcement', side_effect=online.ServiceConnectionError()):
            self.assertEqual(announcement.read(), (OFFLINE, ''))
        with patch.dict(os.environ, {'RETRO_RECOMP_SERVICE': ''}):
            self.assertEqual(announcement.read(), (NOTHING, ''))
        self.assertEqual(self.server.requests, [])


if __name__ == '__main__':
    unittest.main()
