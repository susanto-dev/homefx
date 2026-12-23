"""Run one extracted Development Video invocation in an isolated interpreter."""
from contextlib import nullcontext
from datetime import datetime, timezone
from functools import partial
import json
import os
from pathlib import Path
import socket
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


def main():
    root = Path(sys.argv[1])
    profile = root.parent / 'profile' / root.name
    options = json.load(sys.stdin)
    overlap = options.get('overlap')
    target = urlsplit(options['target'])
    check = unittest.TestCase()
    check.assertEqual((target.scheme, target.netloc, target.path), ('plugin', root.name, '/'))
    sys.path.insert(0, str(root))
    from resources.lib import service_runtime

    # The shared doubles import add-on modules. Bind resources to the ZIP first.
    sys.path.append(str(Path(__file__).parent))
    import test_trakt_journey_integration as fixture
    from test_trakt_transport import wire

    if options['calendar']:
        from resources.lib import trakt_views

        class CalendarTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 31, 12, tzinfo=timezone.utc).astimezone(tz)

        trakt_views.datetime = CalendarTime

    def show(ident):
        return {'ids': {'trakt': ident}, 'title': f'Private show {ident}', 'year': 2026}

    class Plugin(fixture.Screen):
        def addDirectoryItem(self, handle, target, item, folder):
            self.rows.append((target, item, folder))
            return True

    class Lists(fixture.FramedService):
        def respond(self, host, method, path, body, headers):
            if path == options['limit_path']:
                return 429, {'error': 'synthetic-private-limit'}
            if options['pauses'] and host == 'api.trakt.tv':
                check.assertEqual((method, body), ('GET', None))
                check.assertEqual(headers['Authorization'], f'Bearer synthetic-access-{self.serial}')
                # The movie and episode deliberately have the same numeric Trakt ID.
                movie = {'ids': {'trakt': 21}, 'title': 'Private movie', 'released': '2020-01-01'}
                episode = {'ids': {'trakt': 21}, 'title': 'Synthetic episode', 'season': 1,
                           'number': 1, 'first_aired': '2020-01-01T00:00:00Z'}
                if path.startswith('/sync/playback?'):
                    pauses = [{'type': 'movie', 'movie': movie, 'progress': 50,
                               'paused_at': '2020-03-01T00:00:00Z'}]
                    if options['pauses'] == 'both':
                        pauses.append({'type': 'episode', 'episode': episode, 'show': show(20),
                                       'progress': 25, 'paused_at': '2020-04-01T00:00:00Z'})
                    return 200, pauses
                if path == '/users/me/watched/movies':
                    return 200, []
                if path == '/movies/21?extended=full':
                    return 200, movie
                if path == '/shows/20/seasons/1/episodes/1?extended=full':
                    return 200, episode
            if options['calendar'] and path == '/calendars/my/shows/2026-12-31/7?extended=full':
                check.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
                check.assertEqual(headers['Authorization'], f'Bearer synthetic-access-{self.serial}')
                return 200, [{'first_aired': f'2027-01-0{day}T08:00:00Z', 'show': show(ident),
                              'episode': {'ids': {'trakt': ident + 1}, 'season': 1, 'number': 1,
                                          'title': f'Private episode {self.account} {ident}'}}
                             for day, ident in enumerate((20, 30, 40), 1)]
            if options['dashboard'] and path.startswith('/shows/30/'):
                check.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
                check.assertEqual(headers['Authorization'], f'Bearer synthetic-access-{self.serial}')
                if path == '/shows/30/seasons?extended=full':
                    return 200, [{'number': 1, 'ids': {'trakt': 300}, 'episode_count': 2}]
                if path == '/shows/30/seasons/1?extended=full':
                    return 200, [{'season': 1, 'number': n, 'ids': {'trakt': 300 + n},
                                  'title': f'Private episode {self.account} {300 + n}',
                                  'first_aired': '2020-01-01T00:00:00Z'} for n in (1, 2)]
                if path == '/shows/30/progress/watched?hidden=false&specials=false':
                    if options['fail']:
                        return 503, {}
                    return 200, {'seasons': [{'number': 1, 'episodes': [
                        {'number': 1, 'completed': True}, {'number': 2, 'completed': False}]}]}
            status, response = super().respond(host, method, path, body, headers)
            if overlap:
                if path.startswith('/users/me/lists?'):
                    response[0]['name'] = 'Private pair'
                if path.startswith('/users/likes/lists?'):
                    response[0]['list']['name'] = 'Private pair'
            if not urlsplit(path).path.endswith('/items'):
                return status, response
            if overlap:
                check.assertIn(overlap, ('initial', 'changed'))

                def movie(ident):
                    return {'type': 'movie', 'movie': {'ids': {'trakt': ident},
                            'title': f'Private movie {ident}', 'year': 2020}}

                # Only the liked list changes. The shared ID stays the same but its type flips.
                series = {'type': 'show', 'show': show(20)}
                if path.startswith('/users/me/'):
                    return 200, [movie(20), series]
                if options['fail']:
                    return 503, {}
                return 200, [movie(20) if overlap == 'initial' else series, movie(30)]
            if options['calendar']:
                return 200, [{'type': 'show', 'show': show(20 if path.startswith('/users/me/') else 30)}]
            if options['dashboard']:
                ids = (20,) if path.startswith('/users/me/') else (20, 30)
                return 200, [{'type': 'show', 'show': show(ident)} for ident in ids]
            fields = parse_qs(urlsplit(path).query)
            page = int(fields['page'][0])
            check.assertEqual(fields['limit'], ['100'])
            if options['fail'] and page == 3:
                return 503, {'error': 'synthetic-private-provider-error'}
            start = (page - 1) * 100
            return 200, [{'type': 'movie', 'movie': {
                'title': f'Private fixture {self.account} {i}', 'year': 2020,
                'released': '2020-01-01', 'ids': {'trakt': 10000 + i}}}
                for i in range(start, min(start + 100, 237))]

    service = Lists(check)
    service.account = options['account']
    service.serial = options['serial']
    service.elapsed = options['elapsed']
    if service.serial:
        service.tokens[f'synthetic-access-{service.serial}'] = service.account
        service.refresh_tokens[f'synthetic-refresh-{service.serial}'] = service.account

    def framed(body, status):
        path = urlsplit(service.requests[-1][2])
        if status == 429:
            return wire(body, status, [('Retry-After', '150'), ('Content-Length', str(len(body)))])
        if not path.path.endswith('/items') or options['calendar'] or options['dashboard'] or overlap:
            return wire(body, status)
        return wire(body, status, [('Content-Type', 'application/json'),
            ('Content-Length', str(len(body))), ('X-Pagination-Page-Count', '3'),
            ('X-Pagination-Page', parse_qs(path.query)['page'][0])])

    fixture.wire = framed
    screen = Plugin(service)
    hold_refresh = options.get('hold_refresh')
    hold_get = options.get('hold_get')
    released = False
    if options.get('interrupt_refresh') or hold_refresh or hold_get:
        def before_response():
            nonlocal released
            # The memory socket has sent the request but has not returned a response byte.
            request = service.requests[-1]
            sock = service.sockets[-1]
            check.assertTrue(sock.wire.startswith(b'HTTP/1.1 200 '))
            head, body = b''.join(sock.sent).split(b'\r\n\r\n', 1)
            if hold_get:
                check.assertEqual(request, ('api.trakt.tv', 'GET', hold_get, None))
                check.assertEqual(head.split(b'\r\n', 1)[0], f'GET {hold_get} HTTP/1.1'.encode('ascii'))
                check.assertFalse(body)
            else:
                check.assertEqual(len(service.requests), 1)
                check.assertEqual(len(service.sockets), 1)
                check.assertEqual(request[:3], ('auth.trakt.tv', 'POST', '/oauth/token'))
                check.assertTrue(head.startswith(b'POST /oauth/token '))
                check.assertEqual(json.loads(body), request[3])
            check.assertFalse(screen.events or screen.rows or screen.ends or screen.details)
            if options.get('interrupt_refresh'):
                os._exit(23)

            # The add-on's monotonic clock is frozen. Bound the test handshake in real time.
            release = root.parent / 'request.release'
            check.assertFalse(release.exists())
            (root.parent / 'request.ready').touch(exist_ok=False)
            deadline = time.perf_counter() + 30
            while not release.exists():
                if time.perf_counter() >= deadline:
                    raise SystemExit('Timed out waiting for request release')
                time.sleep(0.01)
            released = True

        if hold_get:
            check.assertFalse(hold_refresh or options.get('interrupt_refresh'))

            def arm_get(host, method, path):
                if path == hold_get and not released:
                    service.cancel_on_read = before_response
            service.hook = arm_get
        else:
            service.cancel_on_read = before_response
    if options['choice'] is not None:
        screen.answer = options['choice']

    class Addon:
        def getAddonInfo(self, key):
            return {'id': root.name, 'path': str(root)}[key]

    def translate(path):
        check.assertEqual(path, 'special://profile/addon_data/' + root.name + '/')
        return str(profile)

    sys.modules.update(xbmc=SimpleNamespace(Monitor=lambda: screen),
                       xbmcaddon=SimpleNamespace(Addon=Addon),
                       xbmcgui=SimpleNamespace(Dialog=lambda: screen, DialogProgress=lambda: screen,
                                               ListItem=screen.item),
                       xbmcplugin=screen, xbmcvfs=SimpleNamespace(translatePath=translate))
    service_runtime.build_trakt = partial(service_runtime.build_trakt,
        connection_factory=service, clock=service.wall, monotonic=lambda: service.elapsed)
    # Local status reads the token store and the wait outside the service factory.
    wall = nullcontext()
    if target.query == 'action=status':
        wall = patch('time.time', service.wall)
        tokens = service_runtime.trakt_tokens
        tokens.TokenStore = partial(tokens.TokenStore, clock=service.wall)
    sys.argv = ['plugin://' + root.name + '/', '1', '?' + target.query]
    entry = root / 'default.py'
    with patch.object(socket, 'create_connection', side_effect=AssertionError) as network, \
            patch.object(socket, 'getaddrinfo', side_effect=AssertionError) as dns, \
            patch('time.monotonic', lambda: service.elapsed), wall:
        exec(compile(entry.read_bytes(), str(entry), 'exec'), {'__name__': '__main__'})
        network.assert_not_called()
        dns.assert_not_called()
    if hold_refresh or hold_get:
        check.assertTrue(released, 'Missed the response barrier')
    check.assertTrue(all(sock.closed for sock in service.sockets))
    for name, module in sys.modules.items():
        if name.startswith('resources.lib.'):
            check.assertTrue(Path(module.__file__).is_relative_to(root))
    rows = [dict(url=url, label=item.label, actions=dict(item.actions), folder=folder,
                 ident=item.tag.values.get('ids', [{}])[0].get('trakt'))
            for url, item, folder in screen.rows]
    json.dump(dict(rows=rows, ends=screen.ends, events=[event[0] for event in screen.events],
                   categories=[event[1] for event in screen.events if event[0] == 'category'],
                   details=screen.details, serial=service.serial, connections=len(service.sockets),
                   requests=[(method, path) for _, method, path, _ in service.requests]), sys.stdout)


if __name__ == '__main__':
    main()
