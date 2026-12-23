"""Compare eight saved dashboard reads with one interactive progress snapshot."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


def _fixture():
    # Two overlapping lists, one season per show. Some upcoming and paused
    # timestamps tie so the chronological views must retain the title order.
    def show(i):
        return {'ids': {'trakt': i}, 'title': f'Synthetic show {i:02}'}

    def entries(shows):
        return [{'type': 'show', 'show': show(i)} for i in shows]

    pauses = []
    data = {'/users/me/lists/1/items?extended=full&page=1&limit=100': entries(range(1, 8)),
            '/users/synthetic-owner/lists/2/items?extended=full&page=1&limit=100': entries(range(4, 11)),
            '/sync/playback?page=1&limit=100': pauses}
    for i in range(1, 11):
        base = f'/shows/{i}'
        data[base + '/seasons?extended=full'] = [{'number': 1, 'ids': {'trakt': 500 + i}, 'episode_count': 12}]
        episodes, history = [], []
        for n in range(1, 13):
            future = i == 10 or (n == 12 and i in (1, 2, 4, 7))
            stamp = f'2027-01-{20 - max(i, 2):02}T00:00:00Z' if future else '2025-01-01T00:00:00Z'
            episodes.append({'ids': {'trakt': i * 100 + n}, 'season': 1, 'number': n,
                             'title': f'Synthetic episode {n}', 'first_aired': stamp})
            if not future and i != 9 and (i, n) != (5, 11):
                history.append({'number': n, 'completed': i in (7, 8) or (i <= 5 and n == 1)})
        data[base + '/seasons/1?extended=full'] = episodes
        data[base + '/progress/watched?hidden=false&specials=false'] = {
            'seasons': [{'number': 1, 'episodes': history}] if history else []}
        if i in (1, 3, 5):
            pauses.append({'type': 'episode', 'show': show(i), 'episode': episodes[1], 'progress': 35,
                           'paused_at': f'2026-11-{min(i, 3):02}T12:00:00Z'})
    return data


def _compare(client):
    service = client.service
    data = _fixture()
    service.hook = lambda host, method, path: (200, data[path]) if path in data else None
    client.assertTrue(client.invoke('?action=connect')[0])
    client.assertTrue(client.invoke('?action=choose')[0])
    views = client.dashboard_views()
    paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100', *data]
    expected = [('api.trakt.tv', 'GET', path, None) for path in paths]
    service.requests.clear()
    service.sockets.clear()
    groups, answers = [], []
    for index, target in enumerate(views.values()):
        start = len(service.requests)
        ok, screen = client.invoke('?' + urlsplit(target).query)
        client.assertTrue(ok)
        client.assertCountEqual(service.requests[start:], expected)
        labels = tuple(item.label for _, item, _ in screen.rows)
        client.assertTrue(labels)
        groups.append(labels)
        answers.extend([index, len(labels) - 1, -1])
    separate = len(service.requests)
    reads = []
    ok, screen = client.invoke('?action=compare_shows', search_answers=answers + [-1],
                               on_search_select=lambda _: reads.append(len(service.requests) - separate))
    client.assertTrue(ok)
    client.assertFalse(screen.rows or screen.folders)
    client.assertCountEqual(service.requests[separate:], expected)
    client.assertEqual(len(service.sockets), len(service.requests))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    picks = [e for e in screen.events if e[0] == 'search_select']
    client.assertEqual(len(picks), 3 * len(groups) + 1)
    client.assertEqual(reads, [len(expected)] * len(picks))
    client.assertEqual(len(screen.details), len(groups))
    menu = tuple(f'{label} ({len(group)})' for label, group in zip(dev.routes.DASHBOARD_FEEDS.values(), groups, strict=True))
    for index, group in enumerate(groups):
        entry, titles, back = picks[3 * index:3 * index + 3]
        client.assertEqual(entry[2], menu)
        client.assertEqual(titles[2], group)
        client.assertEqual(back[2:], (group, len(group) - 1))
        client.assertEqual(picks[3 * index + 3][3], index)
        client.assertIn(group[-1], screen.details[index][1])
    return dict(widget_gets=separate, comparison_gets=reads[0],
                navigation_gets=len(service.requests) - separate - reads[0],
                counts=dict(zip(views, map(len, groups), strict=True)))


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        with patch('resources.lib.trakt_views._now', return_value=datetime(2026, 11, 14, 12, tzinfo=timezone.utc)):
            return _compare(client)
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
