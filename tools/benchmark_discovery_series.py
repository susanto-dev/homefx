"""Measure discovered-show history reads with 5,000 fabricated episodes."""
import json
from pathlib import Path
import ssl
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


SOURCE = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
          '/users/me/lists/1/items?extended=full&page=1&limit=100',
          '/search/show?query=Synthetic+show&fields=title&page=1&limit=100']
INDEX = '/shows/31/seasons?extended=full'
SEASONS = [f'/shows/31/seasons/{i}?extended=full' for i in range(1, 51)]
HISTORY = ['/shows/31/progress/watched?hidden=false&specials=false', '/sync/playback?page=1&limit=100']


def _responses():
    progress = []
    index = []
    responses = {INDEX: index, HISTORY[0]: {'seasons': progress}, HISTORY[1]: []}
    for season, path in enumerate(SEASONS, 1):
        index.append({'number': season, 'ids': {'trakt': 31000 + season}, 'episode_count': 100})
        progress.append({'number': season, 'episodes': [
            {'number': n, 'completed': n == 100} for n in range(1, 101)]})
        episodes = []
        for n in range(100, 0, -1):
            ident = (season - 1) * 100 + n
            episodes.append({'season': season, 'number': n, 'ids': {'trakt': 10000 + ident},
                             'title': f'Synthetic episode {ident}', 'first_aired': '2020-01-01T00:00:00Z'})
        responses[path] = episodes
    return responses


def _check_rows(client, screen, episodes):
    client.assertEqual(len(screen.rows), 100 if episodes else 50)
    for n, (url, item, folder) in enumerate(screen.rows, 1):
        values = item.tag.values
        client.assertEqual(folder, not episodes)
        client.assertEqual(values['show_title'], 'Alpha synthetic result')
        client.assertEqual(values['ids'][0]['tvshow.trakt'], '31')
        client.assertEqual(values['season'], 50 if episodes else n)
        client.assertNotRegex(url.lower(), 'synthetic|query=|trakt-list')
        if episodes:
            client.assertEqual(values['episode'], n)
            client.assertEqual(values['ids'][0]['trakt'], str(14900 + n))
            client.assertEqual(values['playcount'], int(n == 100))
        else:
            client.assertTrue(values['plot'].startswith('Total episodes: 100. Watched: 1. Aired unwatched: 99.'))


def _exercise(client):
    state, seasons, _ = client.discovery_series_fixture()
    service = client.service
    responses = _responses()
    report = {}

    def visit(phase, target, paths):
        def respond(host, method, path):
            if phase == 'offline' and path == SEASONS[-1]:
                return 503, {}
            if path in responses:
                return 200, responses[path]

        service.hook = respond
        service.requests.clear()
        service.sockets.clear()
        ok, screen = client.invoke('?' + urlsplit(target).query)
        client.assertEqual(ok, phase not in ('offline', 'stale'))
        expected = [('api.trakt.tv', 'GET', path, None) for path in SOURCE + paths]
        if service.requests != expected:
            client.fail('Unexpected discovery series request sequence: ' + phase)
        client.assertEqual(len(service.sockets), len(expected))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertFalse(screen.folders)
        if phase in ('detail', 'stale'):
            client.assertFalse(screen.rows or screen.ends)
            [(heading, text)] = screen.details
            if ok:
                client.assertEqual(heading, 'Alpha synthetic result — S50E100 — Synthetic episode 5000')
                client.assertIn('Watch status: watched', text)
                client.assertIn('Metadata only', text)
            else:
                client.assertIn('unavailable', text)
                client.assertNotIn('synthetic', str(screen.details).lower())
        else:
            client.assertEqual(screen.ends, [(ok, False)])
            client.assertFalse(screen.details)
            if ok:
                _check_rows(client, screen, phase == 'episodes')
            else:
                client.assertFalse(screen.rows)
        report[phase] = dict(gets=len(service.requests), rows=len(screen.rows), details=len(screen.details) if ok else 0,
                             season_reads=sum(r[2] in SEASONS for r in service.requests),
                             history_reads=sum(r[2] in HISTORY for r in service.requests))
        return screen

    full = [INDEX] + SEASONS
    first = visit('first', seasons, full + HISTORY)
    visit('offline', seasons, full)
    retry = visit('retry', seasons, full + HISTORY)
    client.assertEqual([r[0] for r in first.rows], [r[0] for r in retry.rows])
    last = [INDEX, SEASONS[-1]] + HISTORY
    episodes = visit('episodes', retry.rows[-1][0], last)
    detail = episodes.rows[-1][0]
    visit('detail', detail, last)
    state['result'] = 'empty'
    visit('stale', detail, [])
    return report


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        with patch('ssl.create_default_context', return_value=ssl.create_default_context()):
            return _exercise(client)
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
