"""Offline Development Video list and catalogue timing at the five-list boundary."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import ssl
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev
from test_trakt_transport import wire


ACCOUNT = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
LISTS = [f'/users/me/lists/{i}/items' for i in range(1, 5)] + ['/users/synthetic-owner/lists/5/items']
PAGES = [f'{base}?extended=full&page={page}&limit=100' for base in LISTS for page in range(1, 21)]
COUNTS = ('distinct', 'movies', 'shows', 'shared', 'unique')


def _entry(index):
    # A movie and a show can have the same Trakt ID without being the same title.
    kind = 'movie' if index % 2 == 0 else 'show'
    item = {'ids': {'trakt': index // 2 + 1}, 'title': f'Synthetic title {index}'}
    # Use distinct category sizes so swapped date buckets cannot pass.
    slot = index // 2 % 10
    if kind == 'movie' and slot < 8:
        item['released'] = '2026-01-01' if slot < 5 else '2026-01-02'
    elif kind == 'show' and slot < 7:
        item['first_aired'] = '2026-01-01T01:00:00+01:00' if slot < 6 else '2026-01-01T00:00:01Z'
    return {'type': kind, kind: item}


class _Service(dev.PagedFramedService):
    def __init__(self, check):
        super().__init__(check)
        self.lists = {path: [_entry(i) for i in range(n * 2000, (n + 1) * 2000)]
                      for n, path in enumerate(LISTS)}
        self.throttle = False

    def collection(self, path):
        return self.lists.get(urlsplit(path).path)

    def respond(self, host, method, path, body, headers):
        status, data = super().respond(host, method, path, body, headers)
        if path == ACCOUNT[1]:
            data = [{'ids': {'trakt': i}, 'name': f'Synthetic list {i}'} for i in range(1, 5)]
        elif path == ACCOUNT[2]:
            data[0]['list']['ids']['trakt'] = 5
        return status, data

    def __call__(self, host, **kwargs):
        connection = super().__call__(host, **kwargs)
        request, memory = connection.request, self.sockets[-1]

        def send(method, path, **options):
            request(method, path, **options)
            if self.throttle and path == PAGES[-1]:
                memory.wire = wire(b'', status=429, headers=[('Content-Length', '0'), ('Retry-After', '60')])

        connection.request = send
        return connection


def _sample(client, phase):
    service = client.service
    service.requests.clear()
    service.sockets.clear()
    service.throttle = phase == 'throttled'
    ok, screen = client.invoke('?action=time_catalogue')
    expected = [] if phase == 'blocked' else ACCOUNT + PAGES
    if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
        client.fail('Unexpected catalogue request sequence: ' + phase)
    client.assertEqual(len(service.sockets), len(expected))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    client.assertEqual([e[0] for e in screen.events], ['confirm', 'open', 'update', 'close'])
    client.assertFalse(screen.rows or screen.folders)
    client.assertEqual(screen.ends, [(False, False)])
    client.assertEqual(ok, phase not in ('throttled', 'blocked'))
    [(heading, message)] = screen.details
    client.assertEqual(heading, 'HomeFX Development Video — Catalogue timing')
    sample = dict(gets=len(service.requests), item_reads=sum(r[2] in PAGES for r in service.requests))
    if ok:
        # Parse only the fixed report, never return the simulated clock or service content.
        match = re.fullmatch(
            r'Loaded\. Catalogue load: \d+\.\d{2} seconds\.\n'
            r'Distinct titles: (\d+)\. Movies: (\d+)\. Shows: (\d+)\.\n'
            r'Shared \(2\+ lists\): (\d+)\. Only in one list: (\d+)\.\n'
            r'Movies: (\d+) released, (\d+) upcoming, (\d+) date unknown\.\n'
            r'Shows: (\d+) premiered, (\d+) upcoming, (\d+) date unknown\.\n'
            r'Unsupported entries skipped: 0\.\n'
            r'Excludes Kodi navigation and skin drawing\. Run again manually for a repeat reading\.', message)
        client.assertIsNotNone(match, 'Unexpected catalogue report')
        values = tuple(map(int, match.groups()))
        sample.update(zip(COUNTS, values[:len(COUNTS)], strict=True))
        expected_dates = ((2500, 1500, 1000, 3000, 500, 1500) if phase == 'distinct'
                          else (2250, 1350, 900, 2700, 450, 1350))
        client.assertEqual(values[len(COUNTS):], expected_dates)
    else:
        client.assertEqual(message, 'Service or account limit reached. Try again later.')
        sample.update(dict.fromkeys(COUNTS))
    for path in client.profile.rglob('*'):
        if path.is_file():
            data = path.read_bytes()
            if any(marker in data for marker in (b'Synthetic title', b'Catalogue load:', b'Shared (2+ lists):',
                                                 b'date unknown.')):
                client.fail('Catalogue content or report persisted in the profile')
    return sample


@contextmanager
def _five_lists():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.service = _Service(client)

        def choose_all(screen):
            screen.answer = list(range(5))

        # In-memory sockets only. Reuse trust roots across the synthetic reads.
        midnight = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with patch('ssl.create_default_context', return_value=ssl.create_default_context()), \
                patch('resources.lib.trakt_views._now', return_value=midnight):
            client.assertTrue(client.invoke('?action=connect')[0])
            client.assertTrue(client.invoke('?action=choose', setup_screen=choose_all)[0])
            yield client
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


def measure():
    with _five_lists() as client:
        service = client.service
        report = {'distinct': _sample(client, 'distinct')}
        service.lists[LISTS[-1]][:1000] = service.lists[LISTS[0]][:1000]
        for phase in ('overlap', 'throttled', 'blocked'):
            report[phase] = _sample(client, phase)
        service.elapsed += 60
        report['retry'] = _sample(client, 'retry')
        return report


def measure_selected_list():
    """Choose only the liked list, with all five saved in the same profile."""
    with _five_lists() as client:
        service = client.service
        service.requests.clear()
        service.sockets.clear()
        ok, screen = client.invoke('?action=time_list', search_answers=[4])
        expected = ACCOUNT + PAGES[-20:]
        if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
            client.fail('Unexpected selected list request sequence')
        client.assertEqual(len(service.sockets), len(expected))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertTrue(ok)
        [(heading, message)] = screen.details
        client.assertEqual(heading, 'HomeFX Development Video — List timing')
        match = re.fullmatch(
            r'Loaded\. List load: \d+\.\d{2} seconds\.\n'
            r'Titles: (\d+)\. Movies: (\d+)\. Shows: (\d+)\.\n'
            r'Unsupported entries skipped: (\d+)\.\n'
            r'Includes list lookup\. Excludes list choice, Kodi navigation and skin drawing\. '
            r'Run again manually for a repeat reading\.', message)
        client.assertIsNotNone(match, 'Unexpected selected list report')
        values = tuple(map(int, match.groups()))
        client.assertEqual(values, (2000, 1000, 1000, 0))
        sample = dict(gets=len(service.requests), item_reads=sum(r[2] in PAGES for r in service.requests))
        sample.update(zip(('titles', 'movies', 'shows', 'skipped'), values, strict=True))
        return sample


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selected-list', action='store_true', help='time only the fifth saved list')
    print(json.dumps(measure_selected_list() if parser.parse_args().selected_list else measure(), indent=2))
