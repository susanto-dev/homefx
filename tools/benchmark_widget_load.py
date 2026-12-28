"""Offline Development Video widget bursts with shared refresh claims and HTTP 429."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
from threading import Barrier, Event
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev
from test_trakt_transport import wire


SETTINGS = '/users/settings'
INDEXES = ['/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
PERSONAL = [f'/users/me/lists/1/items?extended=full&page={p}&limit=100' for p in (1, 2)]
LIKED = [f'/users/synthetic-owner/lists/2/items?extended=full&page={p}&limit=100' for p in (1, 2)]
HISTORY = ['/users/me/watched/movies', '/sync/playback?page=1&limit=100']
ROWS = ('personal', 'catalogue', 'movies')


class _Service(dev.PagedFramedService):
    """Each widget gets its own socket recorder and the same fabricated content."""
    def __init__(self, check, elapsed=0):
        super().__init__(check)
        self.elapsed = elapsed
        self.liked = self.list_rows[60:] + [
            {'type': 'movie', 'movie': {'ids': {'trakt': 1000 + i}, 'title': f'Paged synthetic {i}'}}
            for i in range(101, 161)]
        self.first_read = None
        self.throttle = None
        self.hold_refresh = None

    def collection(self, path):
        return self.liked if path in LIKED else super().collection(path)

    def __call__(self, host, **kwargs):
        connection = super().__call__(host, **kwargs)
        request, memory = connection.request, self.sockets[-1]

        def send(method, path, **options):
            request(method, path, **options)
            if path == '/oauth/token' and self.hold_refresh:
                self.hold_refresh()
            if path == SETTINGS and self.first_read:
                self.first_read()
            if self.throttle and path == self.throttle[0]:
                memory.wire = wire(b'', status=429, headers=[('Content-Length', '0'),
                                                            ('Retry-After', self.throttle[1])])
        connection.request = send
        return connection


class _Workload(unittest.TestCase):
    def prepare(self, root):
        self.root = root
        (root / 'resources').mkdir(parents=True)
        (root / 'resources/development.json').write_text(json.dumps(dev.CONFIG), encoding='utf-8')
        self.setup_service = _Service(self)
        for action in ('connect', 'choose'):
            self.assertTrue(self.open(self.setup_service, '?action=' + action)[0])
        self.pick_targets()

    def pick_targets(self):
        self.targets = {}
        for name, route, selector in [('personal', 'trakt_sources', {}),
                                      ('catalogue', 'trakt_catalogue_sources', {'feed': 'catalogue_all'}),
                                      ('movies', 'trakt_combined_sources', {'filter': 'all'})]:
            ok, screen = self.open(self.setup_service, '?route=' + route)
            self.assertTrue(ok)
            for url, _, folder in screen.rows:
                query = urlsplit(url).query
                _, params = dev.routes.parse(query)
                if folder and selector.items() <= params.items():
                    self.targets[name] = '?' + query
                    break
        self.assertEqual(tuple(self.targets), ROWS)

    def open(self, service, query):
        # Reuse the Development adapter's Kodi doubles without sharing screen
        # state, runtime instances, transports or mutable call logs across threads.
        invocation = dev.DevelopmentVideoTests()
        invocation.install, invocation.profile = self.root, self.root / 'profile'
        invocation.factories, invocation.paths, invocation.service = [], [], service
        return invocation.invoke(query)

    def refresh(self, name, offset, *, first_read=None, throttle=None, blocked=False, interrupted=False):
        service = _Service(self, self.setup_service.elapsed + offset)
        service.tokens = dict(self.setup_service.tokens)
        service.first_read, service.throttle = first_read, throttle
        ok, screen = self.open(service, self.targets[name])
        self.assertEqual(ok, not (blocked or interrupted or throttle))
        expected = [] if blocked else [SETTINGS] if interrupted else None
        return self.check_row(name, service, ok, screen, expected=expected)

    def check_row(self, name, service, ok, screen, *, expected=None,
                  failure='limit reached', rotating=False):
        self.assertFalse(screen.details or screen.folders)
        self.assertLessEqual({event[0] for event in screen.events}, {'category', 'content'})
        self.assertEqual(screen.ends, [(ok, False)])
        self.assertTrue(all(sock.closed for sock in service.sockets))
        self.assertEqual(len(service.sockets), len(service.requests))
        paths = []
        reads = service.requests
        if rotating:
            self.assertEqual(reads[0][:3], ('auth.trakt.tv', 'POST', '/oauth/token'))
            reads = reads[1:]
        for host, method, path, body in reads:
            self.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
            paths.append(path)
        if expected is None:
            expected = [SETTINGS, *INDEXES, *PERSONAL]
            if name != 'personal':
                expected += LIKED
            if name == 'movies':
                expected += HISTORY
        self.assertCountEqual(paths, expected)
        if ok:
            source = service.list_rows if name == 'personal' else service.list_rows + service.liked
            identities = {str(row[row['type']]['ids']['trakt']) for row in source
                          if name != 'movies' or row['type'] == 'movie'}
            self.assertCountEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in screen.rows],
                                  identities)
            for target, item, _ in screen.rows:
                self.assertNotRegex(str((target, item.actions)).lower(), 'synthetic|trakt-list|https:')
        else:
            self.assertEqual(screen.rows, [])
            self.assertIn(failure, str(screen.events))
        return dict(success=ok, tiles=len(screen.rows), gets=len(paths),
                    item_reads=sum(path in PERSONAL + LIKED for path in paths),
                    history_reads=sum(path in HISTORY for path in paths))

    def expired_burst(self, replace=False):
        # Stop after the refresh POST has been sent, before the reply can be installed.
        issued, release, resumed = Event(), Event(), Event()

        def hold():
            issued.set()
            if not release.wait(timeout=15):
                raise AssertionError('refresh reply was not released')
            resumed.set()

        setup = self.setup_service
        owner = _Service(self, setup.elapsed + 3600)
        owner.refresh_tokens = dict(setup.refresh_tokens)
        owner.serial = setup.serial
        owner.hold_refresh = hold
        rows = {}
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.open, owner, self.targets['catalogue'])
            try:
                self.assertTrue(issued.wait(timeout=15))
                for name in ('personal', 'movies'):
                    sibling = _Service(self, owner.elapsed)
                    ok, screen = self.open(sibling, self.targets[name])
                    self.assertFalse(ok)
                    rows[name] = self.check_row(name, sibling, ok, screen, expected=[],
                                                failure='already in progress')
                if replace:
                    # A new authorization must outlive the first account's delayed reply.
                    setup = self.setup_service = _Service(self, owner.elapsed)
                    setup.serial, setup.account = owner.serial, 'b'
                    self.assertTrue(self.open(setup, '?action=connect')[0])
            finally:
                release.set()
            ok, screen = pending.result(timeout=15)
        self.assertTrue(resumed.is_set())
        self.assertEqual(ok, not replace)
        rows['catalogue'] = self.check_row(
            'catalogue', owner, ok, screen, rotating=True, expected=[] if replace else None,
            failure='Account or list choices changed. Reopen the view before continuing.')
        if replace:
            for name, target in self.targets.items():
                stale = _Service(self, setup.elapsed)
                stale.tokens = dict(setup.tokens)
                ok, screen = self.open(stale, target)
                self.assertFalse(ok)
                expected = [SETTINGS, *INDEXES] if name == 'personal' else [SETTINGS]
                self.check_row(name, stale, ok, screen, expected=expected, failure='unavailable')
            self.assertTrue(self.open(setup, '?action=choose')[0])
            self.pick_targets()
        else:
            self.assertEqual(len(owner.tokens), 1)
            owner.hold_refresh = None
            self.setup_service = owner
        return {'refresh_posts': sum(path == '/oauth/token' for _, _, path, _ in owner.requests),
                'rows': rows, 'reopened': self.burst(0)}

    def burst(self, offset, retry_after=None, *, late_retry=None):
        # All three settings requests are already in flight before any response
        # is consumed. Hold the siblings while the catalogue hits its final page.
        barrier, release = Barrier(len(ROWS)), Event()

        def load(name):
            def in_flight():
                barrier.wait(timeout=15)
                if retry_after is not None and name != 'catalogue':
                    self.assertTrue(release.wait(timeout=15))
            try:
                throttle = None
                if retry_after is not None and name == 'catalogue':
                    throttle = (LIKED[-1], retry_after)
                elif late_retry is not None and name == 'movies':
                    throttle = (SETTINGS, late_retry)
                return self.refresh(name, offset, first_read=in_flight, throttle=throttle,
                                    interrupted=retry_after is not None and name != 'catalogue')
            finally:
                if name == 'catalogue':
                    release.set()

        with ThreadPoolExecutor(max_workers=len(ROWS)) as pool:
            results = dict(zip(ROWS, pool.map(load, ROWS), strict=True))
        self.assertTrue(all(row['success'] == (retry_after is None) for row in results.values()))
        return results


def measure():
    with tempfile.TemporaryDirectory() as directory, \
            patch('socket.create_connection', side_effect=AssertionError) as network, \
            patch('socket.getaddrinfo', side_effect=AssertionError) as dns:
        sample = _Workload()
        sample.prepare(Path(directory))
        results = {
            'serial': {name: sample.refresh(name, 0) for name in ROWS},
            'concurrent': sample.burst(0),
            'limited': sample.burst(0, retry_after='17', late_retry='3'),
            'during_cooldown': {name: sample.refresh(name, 16, blocked=True) for name in ROWS},
            'recovered': sample.burst(17),
            'expired': sample.expired_burst(),
        }
        network.assert_not_called()
        dns.assert_not_called()
        return results


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
