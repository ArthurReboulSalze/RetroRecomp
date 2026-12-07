"""A fake retro-recomp.com for the online games list (M2), on 127.0.0.1 only: the five calls and the three static files of
.build/next-version/M2-contract.md (draft 5), in memory. No test of M2 ever touches the live site: `FakeSite.environment()`
points RETRO_RECOMP_SERVICE here, and `test_netplay_online_rooms` fails when the service is anything but this loopback.

It counts every request by kind (`counts`, `log`) for the request budget of contract §7, answers the static files'
`If-Modified-Since` with 304 like the hosting (and sends no ETag, like OVH), and can be told to answer badly
(`override`): a status, a body, a header.
"""
from __future__ import annotations

import base64
import email.utils
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

TOKENS = {'rr1_host': ('host', 'Arthur'), 'rr1_asker': ('asker', 'Lucas'), 'rr1_other': ('other', 'Zoé')}
SECRET = b'fake-site-secret'


def _id() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b'=').decode('ascii')


class FakeSite:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = Counter()
        self.log = []
        self.override = {}                  # kind -> (status, body bytes or dict, headers dict); kept until removed
        self.rooms = {}                     # room id -> dict
        self.asks = {}                      # ask id -> dict
        self.statics = {}                   # path -> (bytes, modified number)
        self.version = 0                    # bumps on each static rewrite (Last-Modified)
        self.switch = 'open'                # open, slow, slower, paused
        self.closed = False                 # RR_NETPLAY_OPEN off
        self.beat_seconds, self.look_inbox, self.look_watch, self.refresh = 60, 10, 5, 20
        self.date = None                    # the Date header's Unix time (None: the real time)
        self.source = None                  # the publish's source address as the site sees it (None: the real one, 127.0.0.1)
        self.delay = {}                     # kind -> seconds the answer waits (a slow line)
        self._write_list()
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                site.serve(self, 'GET')

            def do_POST(self):
                site.serve(self, 'POST')

            def do_DELETE(self):
                site.serve(self, 'DELETE')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, name='fake-site', daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f'http://127.0.0.1:{self.server.server_address[1]}'

    def environment(self):
        clean = {name: '' for name in os.environ if name.lower().endswith('_proxy')}
        return patch.dict(os.environ, {**clean, 'RETRO_RECOMP_SERVICE': self.url, 'no_proxy': '127.0.0.1'})

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    # ---- the files ----

    def _stamp(self, path, payload):
        self.version += 1
        self.statics[path] = (json.dumps(payload, separators=(',', ':')).encode('utf-8'), self.version)

    def _factor(self):
        return {'slow': 2, 'slower': 4}.get(self.switch, 1)

    def _write_list(self):
        if self.closed:
            self.statics.pop('/netplay/rooms-v1.json', None)
            return
        now = int(self._now())
        if self.switch == 'paused':
            payload = dict(format='rr-rooms', version=1, generated_utc=now, refresh=300, beat=self.beat_seconds,
                           paused=True, rooms=[])
        else:
            rooms = []
            for room in self.rooms.values():
                row = {k: room[k] for k in ('room', 'system', 'identity', 'game', 'host', 'converter', 'seats_total',
                                            'seats_free', 'mode', 'kind', 'late', 'state', 'ping_max_ms')}
                row['spectators'] = room.get('spectators')
                row['watching'] = room.get('watching')
                row['age'] = max(0, now - int(room['seen']))
                if room['kind'] == 'public':
                    row['address'] = f"{room['source']}:{room['port']}"
                rooms.append(row)
            payload = dict(format='rr-rooms', version=1, generated_utc=now, refresh=self.refresh * self._factor(),
                           beat=self.beat_seconds * self._factor(), paused=False, rooms=rooms)
        self._stamp('/netplay/rooms-v1.json', payload)

    def _write_inbox(self, room):
        self._stamp(f"/netplay/inbox/{room['inbox']}.json",
                    dict(format='rr-inbox', version=1, n=room['n'], paused=self.switch == 'paused'))

    def _write_watch(self, ask):
        self._stamp(f"/netplay/watch/{ask['watch']}.json", dict(format='rr-watch', version=1, state=ask['watch_state']))

    def _now(self):
        return self.date if self.date is not None else time.time()

    def pause(self):
        """The maintainer's switch at « paused »: rooms, inboxes and watch files gone, the list says paused."""
        with self.lock:
            self.switch = 'paused'
            for room in self.rooms.values():
                self.statics.pop(f"/netplay/inbox/{room['inbox']}.json", None)
            for ask in self.asks.values():
                self.statics.pop(f"/netplay/watch/{ask['watch']}.json", None)
            self.rooms.clear()
            self.asks.clear()
            self._write_list()

    def resume(self):
        with self.lock:
            self.switch = 'open'
            self._write_list()

    # ---- serving ----

    def serve(self, handler, method):
        path = handler.path.split('?', 1)[0]
        kind = self._kind(method, path)
        with self.lock:
            self.counts[kind] += 1
            self.log.append((kind, method, path))
            override = self.override.get(kind)
            delay = self.delay.get(kind)
        if delay:
            time.sleep(delay)
        if override is not None:
            status, body, headers = override
            return self._send(handler, status, body, headers)
        if path.startswith('/netplay/'):
            return self._static(handler, path)
        if not path.startswith('/api/v1/netplay/'):
            return self._send(handler, 404, b'')
        if self.closed:
            return self._send(handler, 404, {'error': 'not_found'})
        if self.switch == 'paused':
            return self._send(handler, 503, {'error': 'unavailable'})
        token = (handler.headers.get('Authorization') or '').removeprefix('Bearer ')
        if token not in TOKENS:
            return self._send(handler, 401, {'error': 'unauthorized'})
        length = int(handler.headers.get('Content-Length') or 0)
        if length > 4096:
            return self._send(handler, 413, {'error': 'too_large'})
        body = handler.rfile.read(length) if length else b''
        try:
            payload = json.loads(body) if body else None
        except ValueError:
            return self._send(handler, 400, {'error': 'invalid_json'})
        from retrorecomp.netplay.online_list import request_problem
        if kind in ('publish', 'beat', 'ask', 'answer'):
            problem = request_problem(kind, payload)
            if problem == 'v':
                return self._send(handler, 400, {'error': 'unsupported_version'})
            if problem is not None:
                return self._send(handler, 400, {'error': 'bad_field', 'detail': problem})
        with self.lock:
            status, answer = self._api(method, path[len('/api/v1/'):], payload, TOKENS[token], handler.client_address[0])
        return self._send(handler, status, answer, {'Retry-After': answer.get('detail')} if status == 429 else None)

    @staticmethod
    def _kind(method, path):
        if path == '/netplay/rooms-v1.json':
            return 'list'
        if path.startswith('/netplay/inbox/'):
            return 'inbox'
        if path.startswith('/netplay/watch/'):
            return 'watch'
        route = path[len('/api/v1/'):] if path.startswith('/api/v1/') else ''
        if route == 'netplay/rooms' and method == 'POST':
            return 'publish'
        if re.fullmatch(r'netplay/rooms/[^/]+/beat', route):
            return 'beat'
        if re.fullmatch(r'netplay/rooms/[^/]+', route) and method == 'DELETE':
            return 'withdraw'
        if re.fullmatch(r'netplay/rooms/[^/]+/asks', route):
            return 'ask'
        if re.fullmatch(r'netplay/asks/[^/]+/answer', route):
            return 'answer'
        if re.fullmatch(r'netplay/asks/[^/]+', route) and method == 'GET':
            return 'fetch'
        return 'other'

    def _static(self, handler, path):
        with self.lock:
            found = self.statics.get(path)
        if found is None:
            return self._send(handler, 404, b'{"error":"not_found"}')
        data, number = found
        modified = email.utils.formatdate(1_765_000_000 + number, usegmt=True)
        since = handler.headers.get('If-Modified-Since')
        if since == modified:
            with self.lock:
                self.counts[self._kind('GET', path) + '_304'] += 1
            return self._send(handler, 304, b'', {'Last-Modified': modified})
        headers = {'Last-Modified': modified, 'Content-Type': 'application/json'}
        if path == '/netplay/rooms-v1.json':
            headers['Vary'] = 'Accept-Encoding'
            if 'gzip' in (handler.headers.get('Accept-Encoding') or ''):    # the .gz copy, as Apache serves it (draft 6)
                import gzip
                data = gzip.compress(data, mtime=0)
                headers['Content-Encoding'] = 'gzip'
                with self.lock:
                    self.counts['list_gzip'] += 1
        return self._send(handler, 200, data, headers)

    def _send(self, handler, status, body, headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode('utf-8')
        handler.send_response(status)
        handler.send_header('Date', email.utils.formatdate(self._now(), usegmt=True))
        for name, value in (headers or {}).items():
            if value is not None:
                handler.send_header(name, str(value))
        if status != 304:
            handler.send_header('Content-Length', str(len(data)))
        handler.end_headers()
        if status != 304 and data:
            handler.wfile.write(data)

    # ---- the five calls (contract §3), checked loosely: the converter's own bounds are tested in online_list ----

    def _api(self, method, route, payload, who, source):
        account, name = who
        now = self._now()
        if route == 'netplay/rooms' and method == 'POST':
            for old in [r for r in self.rooms.values() if r['account'] == account]:
                self._drop_room(old)
            room = dict(payload, room=_id(), inbox=_id(), account=account, host=name, seen=now, n=0,
                        source=self.source or source)
            room.pop('v', None)
            room.setdefault('ping_max_ms', None)
            self.rooms[room['room']] = room
            self._write_inbox(room)
            self._write_list()
            return 200, dict(room=room['room'], inbox=room['inbox'], beat_seconds=self.beat_seconds * self._factor(),
                             look=self.look_inbox * self._factor(), expires_utc=int(now) + 150)
        match = re.fullmatch(r'netplay/rooms/([^/]+)(/beat|/asks)?', route)
        if match:
            room = self.rooms.get(match.group(1))
            if room is None:
                return 404, {'error': 'room_gone'}
            tail = match.group(2)
            if tail is None and method == 'DELETE':
                if room['account'] != account:
                    return 403, {'error': 'not_owner'}
                self._drop_room(room)
                self._write_list()
                return 200, {}
            if tail == '/beat':
                if room['account'] != account:
                    return 403, {'error': 'not_owner'}
                room.update({k: payload[k] for k in ('seats_free', 'state', 'watching') if k in payload}, seen=now)
                self._write_list()
                asks = [dict(ask=a['ask'], tag=a['tag'], name=a['name'], role=a['role'], pubkey=a['pubkey'],
                             age=int(now - a['made'])) for a in self.asks.values()
                        if a['room'] == room['room'] and a['state'] == 'waiting']
                return 200, dict(expires_utc=int(now) + 150, beat_seconds=self.beat_seconds * self._factor(),
                                 look=self.look_inbox * self._factor(), asks=asks)
            if tail == '/asks':
                if room['account'] == account:
                    return 403, {'error': 'own_room'}
                tag = hmac.new(SECRET, (room['account'] + '|' + account).encode(), hashlib.sha256).hexdigest()[:16]
                if tag in (room.get('blocked') or ()):
                    return 403, {'error': 'not_allowed'}
                if payload.get('role') == 'play' and room['seats_free'] < 1:
                    return 409, {'error': 'room_full'}
                ask = dict(ask=_id(), watch=_id(), room=room['room'], account=account, name=name, tag=tag,
                           role=payload.get('role'), pubkey=payload.get('pubkey'), made=now, state='waiting',
                           watch_state='waiting', sealed=None, reason=None)
                self.asks[ask['ask']] = ask
                room['n'] += 1
                self._write_inbox(room)
                self._write_watch(ask)
                return 200, dict(ask=ask['ask'], watch=ask['watch'], look=self.look_watch * self._factor(),
                                 expires_utc=int(now) + 60 * self._factor())
        match = re.fullmatch(r'netplay/asks/([^/]+)(/answer)?', route)
        if match:
            ask = self.asks.get(match.group(1))
            if ask is None:
                return 404, {'error': 'ask_gone'}
            if match.group(2):
                room = self.rooms.get(ask['room'])
                if room is None or room['account'] != account:
                    return 403, {'error': 'not_owner'}
                if ask['state'] != 'waiting':
                    return 409, {'error': 'already_answered'}
                ask['state'] = 'accepted' if payload.get('accept') else 'refused'
                ask['sealed'], ask['reason'] = payload.get('sealed'), payload.get('reason')
                ask['watch_state'] = 'answered'
                self._write_watch(ask)
                return 200, {}
            if ask['account'] != account:
                return 404, {'error': 'ask_gone'}
            if ask['state'] == 'accepted':
                sealed, ask['sealed'] = ask['sealed'], None
                if sealed is None:
                    return 404, {'error': 'ask_gone'}
                return 200, dict(state='accepted', sealed=sealed)
            if ask['state'] == 'refused':
                return 200, dict(state='refused', reason=ask['reason'])
            return 200, dict(state='waiting')
        return 404, {'error': 'not_found'}

    def _drop_room(self, room):
        self.rooms.pop(room['room'], None)
        self.statics.pop(f"/netplay/inbox/{room['inbox']}.json", None)
        for ask in [a for a in self.asks.values() if a['room'] == room['room']]:
            self.asks.pop(ask['ask'], None)
            self.statics.pop(f"/netplay/watch/{ask['watch']}.json", None)
