"""Compare a single unwatched-episode snapshot with three selected-show rows."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import ssl
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


def _fixture():
    def show(i):
        return {'ids': {'trakt': i}, 'title': f'Synthetic series {i:02}'}

    def entries(shows):
        return [{'type': 'show', 'show': show(i)} for i in shows]

    pauses = []
    data = {'/users/me/lists/1/items?extended=full&page=1&limit=100': entries(range(1, 8)),
            '/users/synthetic-owner/lists/2/items?extended=full&page=1&limit=100': entries(range(4, 11)),
            '/sync/playback?page=1&limit=100': pauses}
    for i in range(1, 11):
        base = f'/shows/{i}'
        data[base + '/seasons?extended=full'] = [
            {'number': s, 'ids': {'trakt': i * 10 + s}, 'episode_count': 50} for s in (1, 2)]
        seasons = []
        for s in (1, 2):
            history, episodes = [], []
            for n in range(1, 51):
                ordinal = (s - 1) * 50 + n
                aired = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(days=ordinal)
                stamp = aired.isoformat() if ordinal < 99 else None if ordinal == 99 else '2027-01-01T00:00:00Z'
                episodes.append({'ids': {'trakt': i * 1000 + ordinal}, 'season': s, 'number': n,
                                 'title': f'Synthetic episode {ordinal}', 'first_aired': stamp})
                if ordinal != 98:  # Unknown watch evidence must not imply unwatched.
                    history.append({'number': n, 'completed': ordinal == 1})
            data[base + f'/seasons/{s}?extended=full'] = episodes[::-1]
            seasons.append({'number': s, 'episodes': history})
            if s == 2:
                pauses.append({'type': 'episode', 'show': show(i), 'episode': episodes[2], 'progress': 25,
                               'paused_at': f'2026-11-{i:02}T12:00:00Z'})
                if i == 10:
                    pauses.append({'type': 'episode', 'show': show(i), 'episode': episodes[3], 'progress': 10})
        data[base + '/progress/watched?hidden=false&specials=false'] = {'seasons': seasons}
    return data


def _sample(client):
    service = client.service
    data = _fixture()
    service.hook = lambda host, method, path: (200, data[path]) if path in data else None
    client.assertTrue(client.invoke('?action=connect')[0])
    client.assertTrue(client.invoke('?action=choose')[0])
    views = client.selected_episode_views()
    paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100', *data]
    expected = [('api.trakt.tv', 'GET', path, None) for path in paths]
    service.requests.clear()
    service.sockets.clear()
    reference = []
    for feed in ('selected_unwatched', 'next', 'selected_continue'):
        start = len(service.requests)
        ok, listing = client.invoke('?' + urlsplit(views[feed][0]).query)
        client.assertTrue(ok)
        client.assertCountEqual(service.requests[start:], expected)
        reference.append(tuple(item.label for _, item, _ in listing.rows))
    client.assertEqual(list(map(len, reference)), [960, 10, 10])
    separate = len(service.requests)
    # Walk all 48 pages in order, then open Next and Continue.
    answers = [0, 20] + [21] * 46 + [-1]
    answers += [1, 9, -1, 2, 0, -1]  # Show 10 ranks last in Next and first in Continue.
    # Season 1 has 49 qualifying episodes. Season 2 starts partway through
    # page three. Inspect its first episode, then jump to the final page.
    answers += [12, 22, 1, 9, 22, 4, 15, -1, -1]
    reads = []
    ok, screen = client.invoke('?action=unwatched_by_show', search_answers=answers,
                               on_search_select=lambda _: reads.append(len(service.requests) - separate))
    client.assertCountEqual(service.requests[separate:], expected)
    client.assertTrue(ok)
    client.assertFalse(screen.rows or screen.folders)
    client.assertEqual(len(service.sockets), len(service.requests))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    client.assertEqual(reads, [len(expected)] * len(answers))
    picks = [e for e in screen.events if e[0] == 'search_select']
    menu = ('All (960)', 'Next (10)', 'Continue (10)') + tuple(f'Synthetic series {i:02} (96)' for i in range(1, 11))
    client.assertEqual(picks[0][2], menu)
    all_pages = [e[2] for e in picks if e[1].startswith('All — page ')]
    client.assertEqual(len(all_pages), 48)
    client.assertEqual(tuple(label for page in all_pages for label in page[:20]), reference[0])
    for name, labels in zip(('Next', 'Continue'), reference[1:], strict=True):
        client.assertEqual([e[2] for e in picks if e[1] == name + ' — page 1'], [labels, labels])
    _, first, seasons, landing, resumed, jump, last, back, returned = picks[-9:]
    client.assertEqual(first[2][21:], ('Go to page…', 'Go to season…'))
    client.assertEqual(seasons[1:], ('Go to season', ('Season 1 (49)', 'Season 2 (47)'), 0))
    client.assertEqual((landing[1], landing[3]), ('Synthetic series 10 — page 3', 9))
    client.assertEqual(landing[2][9], 'Synthetic series 10 — S2E1 — Synthetic episode 51')
    client.assertEqual(resumed, landing)
    client.assertEqual(resumed[2][22], 'Go to page…')
    client.assertEqual(jump[2][-1], 'Page 5 — 81–96')
    client.assertEqual(back[2:], (last[2], 15))
    client.assertEqual(returned[2:], (menu, 12))
    client.assertEqual(len(screen.details), 4)
    client.assertIn(landing[2][9], screen.details[2][1])
    return dict(widget_gets=separate, browser_gets=reads[0], navigation_gets=len(service.requests) - separate - reads[0],
                all_episodes=len(reference[0]), next_episodes=len(reference[1]), paused_episodes=len(reference[2]))


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        now = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)
        with patch('ssl.create_default_context', return_value=ssl.create_default_context()), \
                patch('resources.lib.trakt_views._now', return_value=now):
            return _sample(client)
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
