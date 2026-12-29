"""Offline Development Video list, catalogue and search workloads at their selection limits."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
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
        self.delay = 0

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
            self.elapsed += self.delay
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
            r'Loaded\. Catalogue load: 25\.75 seconds\.\n'
            r'Initial lookup: 0\.25 seconds\. Content load: 25\.50 seconds\.\n'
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
        stage = 'Initial lookup' if phase == 'blocked' else 'Content load'
        client.assertEqual(message, f'{stage} failed. Service or account limit reached. Try again later. '
                           'Open Local connection status (no network) to check the shared wait. '
                           'Do not retry while a wait is active.')
        sample.update(dict.fromkeys(COUNTS))
    for path in client.profile.rglob('*'):
        if path.is_file():
            data = path.read_bytes()
            if any(marker in data for marker in (b'Synthetic title', b'Catalogue load:', b'Shared (2+ lists):',
                                                 b'date unknown.')):
                client.fail('Catalogue content or report persisted in the profile')
    return sample


class _ListIndex(dev.FramedService):
    def respond(self, host, method, path, body, headers):
        status, data = super().respond(host, method, path, body, headers)
        if path == ACCOUNT[1]:
            data = [{'ids': {'trakt': i}, 'name': f'Synthetic collection {i:03}'} for i in range(1, 100)]
        elif path == ACCOUNT[2]:
            data[0]['list'].update(ids={'trakt': 100}, name='Synthetic collection 100')
        return status, data


@contextmanager
def _saved_lists(service=_Service, count=5):
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.service = service(client)

        def choose_all(screen):
            screen.answer = list(range(count))

        midnight = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with patch('resources.lib.trakt_views._now', return_value=midnight):
            client.assertTrue(client.invoke('?action=connect')[0])
            client.assertTrue(client.invoke('?action=choose', setup_screen=choose_all)[0])
            yield client
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


def measure():
    with _saved_lists() as client:
        service = client.service
        service.delay = 0.25
        report = {'distinct': _sample(client, 'distinct')}
        service.lists[LISTS[-1]][:1000] = service.lists[LISTS[0]][:1000]
        for phase in ('overlap', 'throttled', 'blocked'):
            report[phase] = _sample(client, phase)
        service.elapsed += 60
        report['retry'] = _sample(client, 'retry')
        return report


def measure_selected_list():
    """Choose only the liked list, with all five saved in the same profile."""
    with _saved_lists() as client:
        service = client.service
        service.requests.clear()
        service.sockets.clear()
        service.delay = 0.25

        def pause(screen):
            # Stay within the index cache lifetime. This delay must not appear in either stage.
            service.elapsed += 15

        ok, screen = client.invoke('?action=time_list', search_answers=[4], on_search_select=pause)
        expected = ACCOUNT + PAGES[-20:]
        if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
            client.fail('Unexpected selected list request sequence')
        client.assertEqual(len(service.sockets), len(expected))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertTrue(ok)
        [(heading, message)] = screen.details
        client.assertEqual(heading, 'HomeFX Development Video — List timing')
        match = re.fullmatch(
            r'Loaded\. List load: 5\.75 seconds\.\n'
            r'Initial lookup: 0\.75 seconds\. Content load: 5\.00 seconds\.\n'
            r'Titles: (\d+)\. Movies: (\d+)\. Shows: (\d+)\.\n'
            r'Movies: 500 released, 300 upcoming, 200 date unknown\.\n'
            r'Shows: 600 premiered, 100 upcoming, 300 date unknown\.\n'
            r'Unsupported entries skipped: (\d+)\.\n'
            r'Includes list lookup\. Excludes list choice, Kodi navigation and skin drawing\. '
            r'Run again manually for a repeat reading\.', message)
        client.assertIsNotNone(match, 'Unexpected selected list report')
        values = tuple(map(int, match.groups()))
        client.assertEqual(values, (2000, 1000, 1000, 0))
        sample = dict(gets=len(service.requests), item_reads=sum(r[2] in PAGES for r in service.requests))
        sample.update(zip(('titles', 'movies', 'shows', 'skipped'), values, strict=True))
        return sample


def _search(client, action, answers, pages):
    service = client.service
    service.requests.clear()
    service.sockets.clear()
    reads = []
    query = 'sYnThEtIc TiTlE'
    ok, screen = client.invoke(f'?action={action}', search_text=query, search_answers=answers,
                               on_search_select=lambda _: reads.append(len(service.requests)))
    client.assertTrue(ok)
    client.assertFalse(screen.rows or screen.ends or screen.details or screen.folders)
    expected = ACCOUNT + pages
    if service.requests != [('api.trakt.tv', 'GET', path, None) for path in expected]:
        client.fail('Unexpected local search request sequence')
    client.assertEqual(len(service.sockets), len(expected))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    dialogs = [event for event in screen.events if event[0] == 'search_select']
    client.assertEqual(len(dialogs), len(answers))
    # The single-list picker precedes item reads. All later dialogs reuse the loaded titles.
    picker = [len(ACCOUNT)] if action == 'search_list' else []
    client.assertEqual(reads, picker + [len(expected)] * (len(answers) - len(picker)))
    client.assertNotIn(query, repr(screen.events))
    for path in client.profile.rglob('*'):
        if path.is_file() and query.encode().lower() in path.read_bytes().lower():
            client.fail('Local query or title persisted in the profile')

    return dialogs, dict(gets=len(service.requests), item_reads=sum(r[2] in PAGES for r in service.requests),
                         navigation_gets=len(service.requests) - reads[len(picker)])


def measure_find_list():
    """Find the last of 100 saved lists and hand off its paged folder to Kodi."""
    with _saved_lists(_ListIndex, 100) as client:
        # Use the ordinary picker as an independent reference for the opaque link.
        ok, picker = client.invoke('?route=trakt_browse_sources')
        client.assertTrue(ok)
        client.assertEqual(len(set(url for url, _, _ in picker.rows)), 100)
        target, item, folder = picker.rows[-1]
        client.assertTrue(folder)
        client.assertEqual(item.label, 'Synthetic collection 100')
        route, params = dev.routes.parse(urlsplit(target).query)
        client.assertEqual((route, params['page']), ('trakt_list_page', 1))
        service = client.service
        service.requests.clear()
        service.sockets.clear()
        query = 'sYnThEtIc cOlLeCtIoN'
        miss = 'Private absent collection'

        def change(screen):
            screen.input = lambda heading: query

        ok, screen = client.invoke('?action=find_list', search_text=miss, search_answers=[0, 99, 0],
                                   on_search_select=change)
        client.assertTrue(ok)
        client.assertFalse(screen.rows or screen.ends or screen.details)
        client.assertEqual(screen.folders, [target])
        client.assertNotIn(query.lower(), target.lower())
        absent, results, actions = [event[2] for event in screen.events if event[0] == 'search_select']
        client.assertEqual(absent, ('Change search',))
        client.assertEqual(results[-1], 'Change search')
        matches = results[:-1]
        client.assertEqual(len(matches), 100)
        client.assertEqual(matches[-1], 'List 100 — ' + item.label)
        for text in (miss, query):
            client.assertNotIn(text, repr((screen.events, screen.folders)))
        client.assertEqual(actions[0], 'Browse titles (20 per page)')
        if service.requests != [('api.trakt.tv', 'GET', path, None) for path in ACCOUNT]:
            client.fail('Unexpected saved name search request sequence')
        client.assertEqual(len(service.sockets), len(ACCOUNT))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        for path in client.profile.rglob('*'):
            if path.is_file():
                data = path.read_bytes().lower()
                if any(text.lower().encode() in data for text in (miss, query)):
                    client.fail('Local query or list name persisted in the profile')
        return dict(gets=len(service.requests), matches=len(matches), folders=len(screen.folders))


def measure_list_search():
    """Pick the fifth list after typing, then jump to the last page."""
    with _saved_lists() as client:
        dialogs, sample = _search(client, 'search_list', [4, 21, 99, -1], PAGES[-20:])
        picker, first, jump, last = dialogs
        client.assertEqual(picker[1], 'Search one saved list')
        client.assertEqual(len(picker[2]), 5)
        client.assertEqual(first[1], 'Selected list results — All (2000) — page 1')
        client.assertEqual(first[2][21], 'Go to page…')
        client.assertEqual(jump[2][-1], 'Page 100 — 1981–2000')
        client.assertEqual(last[1], 'Selected list results — All (2000) — page 100')
        return dict(sample, matches=len(jump[2]) * 20, last_page=len(jump[2]))


def measure_date_search():
    """Filter one local search and jump to the last page of each date group."""
    with _saved_lists() as client:
        groups = (('Released — newest first', 5500, '2026-01-01 UTC', '2026-01-01 UTC'),
                  ('Upcoming — soonest first', 2000, '2026-01-01 UTC', '2026-01-02 UTC'),
                  ('Date unknown', 2500, 'Date unknown', 'Date unknown'),
                  ('Upcoming movies', 1500, '2026-01-02 UTC', '2026-01-02 UTC'),
                  ('Upcoming shows', 500, '2026-01-01 UTC', '2026-01-01 UTC'),
                  ('Released movies', 2500, '2026-01-01 UTC', '2026-01-01 UTC'),
                  ('Released shows', 3000, '2026-01-01 UTC', '2026-01-01 UTC'))
        # Each first/last page has 20 titles, one direction, jump and filter.
        # No overlap means the empty Shared group is omitted from the picker.
        answers = []
        for index, (_, count, _, _) in enumerate(groups, start=4):
            answers.extend([22, index, 21, count // 20 - 1])
        answers.append(-1)
        dialogs, sample = _search(client, 'search_catalogue', answers, PAGES)
        client.assertEqual(dialogs[0][1], 'Selected list results — All (10000) — page 1')
        counts = []
        for i, (label, count, first_date, last_date) in enumerate(groups):
            picker, first, jump, last = dialogs[1 + 4 * i:5 + 4 * i]
            group = picker[2][4 + i]
            client.assertEqual(group, f'{label} ({count})')
            client.assertEqual(first[2][21], 'Go to page…')
            client.assertEqual(jump[2][-1], f'Page {count // 20} — {count - 19}–{count}')
            client.assertEqual(last[1], f'Selected list results — {group} — page {count // 20}')
            client.assertTrue(all(title.endswith(first_date) for title in first[2][:20]))
            client.assertTrue(all(title.endswith(last_date) for title in last[2][:20]))
            counts.append(len(jump[2]) * 20)
        # The four media-specific views partition the first two groups.
        released, upcoming, unknown = counts[:3]
        client.assertEqual(sum(counts[3:5]), upcoming)
        client.assertEqual(sum(counts[5:]), released)
        return dict(sample, matches=released + upcoming + unknown,
                    released=released, upcoming=upcoming, date_unknown=unknown)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--selected-list', action='store_const', dest='run', const=measure_selected_list,
                      help='time only the fifth saved list')
    mode.add_argument('--list-search', action='store_const', dest='run', const=measure_list_search,
                      help='search only the fifth saved list and jump to page 100')
    mode.add_argument('--find-list', action='store_const', dest='run', const=measure_find_list,
                      help='match 100 saved list names and select the last folder')
    mode.add_argument('--date-search', action='store_const', dest='run', const=measure_date_search,
                      help='filter 10,000 local matches and jump through their date groups')
    parser.set_defaults(run=measure)
    print(json.dumps(parser.parse_args().run(), indent=2))
