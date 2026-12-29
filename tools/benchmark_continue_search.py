"""Exercise local Continue watching search with a full account pause snapshot."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


_PAUSES = '/sync/playback?page=1&limit=100'
_WATCHED = '/users/me/watched/movies'
_QUERY = 'sYnThEtIc pAuSe'


def _fixture(size):
    # Oldest first. Every movie shares a numeric ID with an episode. Five
    # episodes on the same show can use a single watched-progress response.
    pauses, movies, shows, details = [], {}, {}, {}
    for index in range(1, size + 1):
        ident = (index + 1) // 2
        ids = {'trakt': ident}
        title = f'Synthetic pause {index:02}'
        pause = {'progress': index, 'paused_at': f'2020-01-01T00:{index:02}:00Z'}
        if index % 2:
            path = f'/movies/{ident}?extended=full'
            movies[path] = {'ids': ids, 'title': title, 'released': '2019-01-01'}
            pauses.append(dict(pause, type='movie', movie={'ids': ids}))
        else:
            show, number = divmod(ident - 1, 5)
            prefix = f'/shows/{show + 101}'
            shows[prefix + '/progress/watched?hidden=false&specials=false'] = {'seasons': []}
            item = {'ids': ids, 'season': 1, 'number': number + 1}
            path = prefix + f'/seasons/1/episodes/{number + 1}?extended=full'
            details[path] = dict(item, title=title, first_aired='2019-01-01T00:00:00Z')
            pauses.append(dict(pause, type='episode', episode=item, show={'ids': {'trakt': show + 101}}))
    return pauses, movies, shows, details


def _sample(client, scope, size=50):
    pauses, movies, shows, episodes = _fixture(size)
    expected = {_PAUSES: pauses}
    if size <= 50:
        if scope != 2:
            expected.update({_WATCHED: [], **movies})
        if scope != 1:
            expected.update(shows)
            expected.update(episodes)
    service = client.service
    service.hook = lambda host, method, path: (200, expected[path]) if path in expected else None
    service.requests.clear()
    service.sockets.clear()
    reads = []
    count = 50 if scope == 0 else 25
    queries = iter(['Private miss', _QUERY, _QUERY + (' 02' if scope == 2 else ' 01')])

    def observe(dialog):
        reads.append(len(service.requests))
        dialog.input = lambda heading: next(queries)

    ok, screen = client.invoke('?action=find_continue', search_answers=[scope, 0, count - 1, count, -1],
                               on_search_select=observe)
    client.assertCountEqual(service.requests, [('api.trakt.tv', 'GET', path, None)
                                               for path in ['/users/settings', *expected]])
    client.assertEqual(len(service.sockets), len(service.requests))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    client.assertFalse(screen.rows or screen.folders or screen.ends)
    if size > 50:
        client.assertFalse(ok)
        client.assertEqual(reads, [0])
        client.assertEqual(len(screen.details), 1)
        client.assertNotIn('Synthetic pause', repr((screen.events, screen.details)))
        return dict(gets=len(service.requests), matches=0)

    client.assertTrue(ok)
    client.assertEqual(reads, [0] + [len(expected) + 1] * 4)
    _, miss, matches, back, narrowed = [e for e in screen.events if e[0] == 'search_select']
    client.assertEqual(miss[2], ('Change search',))
    client.assertEqual(matches[2][-1], 'Change search')
    client.assertEqual(len(matches[2]) - 1, count)
    client.assertEqual(narrowed[2:], (matches[2][-2:], 0))
    client.assertEqual(back[2:], (matches[2], count - 1))
    [(_, detail)] = screen.details
    client.assertIn('Synthetic pause 02' if scope == 2 else 'Synthetic pause 01', detail)
    client.assertNotIn(_QUERY, repr((screen.events, screen.details)))
    return dict(gets=len(service.requests), matches=len(matches[2]) - 1,
                navigation_gets=len(service.requests) - reads[1])


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.assertTrue(client.invoke('?action=connect')[0])
        report = {name: _sample(client, i) for i, name in enumerate(('mixed', 'movies', 'episodes'))}
        # Even the movies-only search must check the complete snapshot first.
        report['over_limit'] = _sample(client, 1, 51)
        for path in client.profile.rglob('*'):
            if path.is_file():
                client.assertNotIn(_QUERY.lower().encode(), path.read_bytes().lower())
        return report
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
