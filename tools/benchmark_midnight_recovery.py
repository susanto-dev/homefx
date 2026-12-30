"""Time saved Continue and personal calendar links across a synthetic New Year wait.

Run python3 -m tools.benchmark_midnight_recovery. Each sample includes one
Development Video invocation, temporary profile access, fabricated HTTP and
Kodi doubles. Virtual time moves only between invocations.
"""
from datetime import datetime, timedelta, timezone
import json
from time import perf_counter_ns
from unittest.mock import patch
from urllib.parse import urlsplit

from tools import benchmark_widget_load as load


_START = datetime(2026, 12, 31, 23, 55, tzinfo=timezone.utc)
_PAUSES = '/sync/playback?page=1&limit=100'
_MOVIES = '/users/me/watched/movies'
_PROGRESS = '/shows/20/progress/watched?hidden=false&specials=false'
_EPISODE = '/shows/20/seasons/1/episodes/{}?extended=full'
_MOVIE = '/movies/212?extended=full'
_CALENDAR = '/calendars/my/shows/{}/7?extended=full'
_LIMIT = 'Service or account limit reached. Try again later.'
_STALE = 'This list or view is unavailable. Review your choices in HomeFX.'


def _responses(after):
    show = {'ids': {'trakt': 20}, 'title': 'Synthetic series'}

    def airing(number, stamp):
        episode = {'ids': {'trakt': 210 + number}, 'season': 1, 'number': number,
                   'title': f'Synthetic part {number}', 'first_aired': stamp}
        return {'first_aired': stamp, 'show': show, 'episode': episode}

    first = airing(1, '2026-12-24T00:00:00Z')
    midnight = airing(2, '2027-01-01T00:00:00Z')
    moved = airing(3, '2027-01-03T17:00:00Z' if after else '2027-01-02T12:00:00Z')
    calendar = [moved, midnight]
    movie = {'ids': {'trakt': 212}, 'title': 'Synthetic movie', 'released': '2020-01-01'}
    pauses = [dict(show=show, episode=first['episode'], type='episode',
                   progress=15, paused_at='2026-12-30T20:00:00Z'),
              dict(movie=movie, type='movie', progress=40, paused_at='2026-12-30T19:00:00Z')]
    if after:
        # The provider still returns the now-aired entry in today's calendar.
        # Only independent progress data can place it in Continue.
        calendar.insert(0, airing(4, '2027-01-07T23:59:00Z'))
        pauses.append(dict(show=show, episode=midnight['episode'], type='episode',
                           progress=10, paused_at='2027-01-01T00:04:00Z'))
    return {_PAUSES: pauses, _MOVIES: [{'movie': movie, 'plays': 1}] if after else [],
            _MOVIE: movie, _PROGRESS: {'seasons': []}, _EPISODE.format(1): first['episode'],
            _EPISODE.format(2): midnight['episode'],
            _CALENDAR.format('2027-01-01' if after else '2026-12-31'): calendar}


def _folder(client, name):
    ok, screen = client.invoke('?route=trakt_' + name + '_sources')
    client.assertTrue(ok)
    url, _, folder = screen.rows[0]
    client.assertTrue(folder)
    return url


def _journey(client):
    client.assertTrue(client.invoke('?action=connect')[0])
    calendar = _folder(client, 'calendar')
    continuing = _folder(client, 'continue')
    service = client.service
    origin = service.elapsed
    report = {}

    def visit(name, offset, url, paths, *, error=None, throttle=False):
        now = _START + timedelta(seconds=offset)
        service.elapsed = origin + offset
        service.requests.clear()
        service.sockets.clear()
        responses = _responses(now.date() != _START.date())
        service.hook = lambda host, method, path: (200, responses[path]) if path in responses else None
        service.throttle = (_MOVIE, '600') if throttle else None
        query = '?' + urlsplit(url).query
        with patch('resources.lib.trakt_views._now', return_value=now):
            start = perf_counter_ns()
            ok, screen = client.invoke(query)
            elapsed = perf_counter_ns() - start
        client.assertEqual(service.requests, [('api.trakt.tv', 'GET', path, None) for path in paths])
        client.assertEqual(len(service.sockets), len(paths))
        client.assertTrue(all(sock.closed for sock in service.sockets))
        client.assertEqual(ok, error is None)
        client.assertFalse(screen.folders)
        client.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        route, _ = load.dev.routes.parse(query)
        if route in load.dev.routes.DETAIL_ROUTES:
            client.assertFalse(screen.rows or screen.ends)
            [(heading, body)] = screen.details
            if error:
                client.assertEqual(body, error)
                client.assertNotIn('Synthetic', heading)
            else:
                client.assertIn('Metadata only.', body)
        else:
            client.assertFalse(screen.details)
            client.assertEqual(screen.ends, [(ok, False)])
            if error:
                client.assertEqual(screen.rows, [])
                client.assertIn(('category', error), screen.events)
        report[name] = dict(virtual_seconds=offset, invocation_ns=elapsed, success=ok,
                            gets=len(service.requests), tiles=len(screen.rows), details=int(ok and bool(screen.details)))
        return screen

    def links(screen, expected):
        client.assertEqual([(item.tag.values['type'], item.tag.values['ids'][0]['trakt'])
                            for _, item, _ in screen.rows], expected)
        client.assertTrue(all(not folder for _, _, folder in screen.rows))
        return [target for target, _, _ in screen.rows]

    initial = [load.SETTINGS, _PAUSES, _MOVIES, _PROGRESS, _EPISODE.format(1), _MOVIE]
    before = [load.SETTINGS, _CALENDAR.format('2026-12-31')]
    after = [load.SETTINGS, _CALENDAR.format('2027-01-01')]
    week = visit('calendar', 0, calendar, before)
    aired, moved = links(week, [('episode', '212'), ('episode', '213')])
    client.assertTrue(week.rows[1][1].label.startswith('2027-01-02 12:00 UTC'))
    pauses = visit('continue', 0, continuing, initial)
    retained, movie = links(pauses, [('episode', '211'), ('movie', '212')])
    visit('limited', 1, continuing, initial, error=_LIMIT, throttle=True)
    visit('blocked_calendar', 300, calendar, [], error=_LIMIT)
    visit('blocked_detail', 600, aired, [], error=_LIMIT)

    # Both saved rows still have two tiles. Check their new identities and order.
    week = visit('calendar_reopened', 601, calendar, after)
    changed, _ = links(week, [('episode', '213'), ('episode', '214')])
    client.assertEqual(changed, moved)
    client.assertTrue(week.rows[0][1].label.startswith('2027-01-03 17:00 UTC'))
    client.assertTrue(week.rows[1][1].label.startswith('2027-01-07 23:59 UTC'))
    visit('aired_detail', 602, aired, after, error=_STALE)
    info = visit('rescheduled_detail', 603, moved, after)
    client.assertIn('2027-01-03 17:00 UTC', info.details[0][0])
    client.assertIn('Watch status: unknown', info.details[0][1])
    pauses = visit('continue_reopened', 604, continuing, initial[:-1] + [_EPISODE.format(2)])
    new, previous = links(pauses, [('episode', '212'), ('episode', '211')])
    client.assertEqual(previous, retained)
    client.assertEqual(len({movie, aired, new}), 3)
    visit('watched_detail', 605, movie, initial[:3], error=_STALE)
    info = visit('pause_detail', 606, new, [load.SETTINGS, _PAUSES, _PROGRESS, _EPISODE.format(2)])
    client.assertIn('Synthetic part 2', info.details[0][0])
    client.assertIn('Unfinished progress: 10%.', info.details[0][1])
    return report


def measure():
    client = load.dev.DevelopmentVideoTests()
    try:
        client.setUp()
        client.service = load._Service(client)
        return _journey(client)
    finally:
        client.assertTrue(client.doCleanups(), 'Network guard or fixture cleanup failed')


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
