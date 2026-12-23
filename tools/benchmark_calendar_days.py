"""Exercise the Development Video day picker at the personal calendar row limit."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_development_video as dev


_NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
_PATH = '/calendars/my/shows/2026-12-25/7?extended=full'


def _entry(index, size):
    # Put the last airing one minute before the UTC window ends. On the
    # provider's clock that airing already falls in the next year.
    local = timezone(timedelta(hours=2))
    stamp = (datetime(2027, 1, 1, 2, tzinfo=local) - timedelta(minutes=size + 1 - index)).isoformat()
    show = (index - 1) % 100 + 1
    return {'first_aired': stamp,
            'show': {'ids': {'trakt': show}, 'title': f'Synthetic series {show}'},
            'episode': {'ids': {'trakt': 10000 + index}, 'title': f'Synthetic episode {index}',
                        'season': 1, 'number': (index - 1) // 100 + 1, 'first_aired': stamp}}


def _run(client, size):
    # Simulate a busy release day in reverse air-time order.
    rows = [_entry(i, size) for i in range(size, 0, -1)]
    service = client.service
    service.hook = lambda host, method, path: (200, rows) if path == _PATH else None
    service.requests.clear()
    service.sockets.clear()
    reads = []
    ok, screen = client.invoke('?action=calendar_days', search_answers=[0, 6, 999, -1, -1],
                               on_search_select=lambda _: reads.append(len(service.requests)))
    expected = [('api.trakt.tv', 'GET', path, None) for path in ('/users/settings', _PATH)]
    client.assertEqual(service.requests, expected)
    client.assertEqual(len(service.sockets), len(expected))
    client.assertTrue(all(sock.closed for sock in service.sockets))
    client.assertFalse(screen.rows or screen.folders)
    picks = [event for event in screen.events if event[0] == 'search_select']
    if size > 1000:
        client.assertFalse(ok)
        client.assertEqual(reads, [0])
        client.assertEqual(len(screen.details), 1)
        client.assertNotIn('Synthetic', repr(screen.details))
        return dict(gets=len(service.requests), days_shown=0)

    client.assertTrue(ok)
    client.assertEqual(reads, [0, 2, 2, 2, 2])
    _, days, episodes, returned, back = picks
    client.assertEqual(len(days[2]), 7)
    client.assertEqual(days[2][-1], '2026-12-31 UTC (1000)')
    client.assertEqual(len(episodes[2]), size)
    client.assertEqual(returned[2:], (episodes[2], 999))
    client.assertEqual(back[2:], (days[2], 6))
    [(_, detail)] = screen.details
    client.assertIn('2026-12-31 23:59 UTC', detail)
    client.assertIn('Synthetic episode 1000', detail)
    client.assertIn('Watched status: unknown', detail)
    return dict(gets=len(service.requests), days_shown=len(days[2]), episodes=len(episodes[2]),
                navigation_gets=len(service.requests) - reads[1])


def measure():
    client = dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.assertTrue(client.invoke('?action=connect')[0])
        with patch('resources.lib.trakt_views._now', return_value=_NOW):
            report = {'at_limit': _run(client, 1000), 'over_limit': _run(client, 1001)}
        for path in client.profile.rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                client.assertNotIn(b'Synthetic episode', data)
                client.assertNotIn(b'Synthetic series', data)
        return report
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
