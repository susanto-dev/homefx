"""Measure combined movie filters and interrupted pause pagination without live services."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from widget_fixtures import WidgetDirectoryFixture, WidgetDirectoryUI, Response, routes
from resources.lib import trakt_views
from resources.lib.trakt_client import ApiError


ADDON = 'plugin.video.homefx.development'
HISTORY = '/users/me/watched/movies'
LAST_PAUSE_PAGE = '/sync/playback?page=2&limit=100'
WATCHED = [*range(1, 21), *range(101, 111), *range(131, 141)]


def movie(ident):
    date = '2020-01-01' if ident <= 100 else '2030-01-01' if ident <= 130 else None
    return {'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'Movie {ident}', 'released': date}}


def pause(ident, reset=False):
    return {'type': 'movie', 'movie': {'ids': {'trakt': ident}}, 'progress': 0 if reset else 42,
            'paused_at': '2026-11-13T12:00:00Z' if reset else '2026-11-12T12:00:00Z'}


def pages(prefix, rows):
    return {f'{prefix}page={page}&limit=100': Response(200, body=rows[start:start + 100], headers={
                'x-pagination-page': str(page), 'x-pagination-page-count': '2'})
            for page, start in [(1, 0), (2, 100)]}


class _Movies(WidgetDirectoryFixture, unittest.TestCase):
    def targets(self):
        # Two 101-title lists overlap on IDs 60–101. Only page two of the pause
        # snapshot establishes the partial for 21 and the newer reset for 61.
        replies = {
            '/users/me/lists?page=1&limit=100': Response(200, body=[
                {'ids': {'trakt': i}, 'name': f'List {i}'} for i in (1, 2)]),
            HISTORY: Response(200, body=[{'movie': {'ids': {'trakt': i}}, 'plays': 1} for i in WATCHED]),
            **pages('/users/me/lists/1/items?extended=full&', [movie(i) for i in range(1, 102)]),
            **pages('/users/me/lists/2/items?extended=full&', [movie(i) for i in range(60, 161)]),
            **pages('/sync/playback?', [pause(i) for i in (*range(22, 62), *range(101, 161))]
                    + [pause(21), pause(61, reset=True)]),
        }

        def respond(path):
            if path in ('/users/settings', '/users/likes/lists?page=1&limit=100'):
                return None
            if path == LAST_PAUSE_PAGE and self.offline:
                raise ApiError('transport')
            return replies[path]

        self.offline = False
        self.intercept = respond
        self.library = self.reopen()
        self.library.select_lists(['trakt-list:1', 'trakt-list:2'])
        self.ui = WidgetDirectoryUI(self, self.item, lambda: self, self, dialog=self, addon_id=ADDON)
        self.assertEqual(self.render(routes.url('trakt_widget_menu', addon_id=ADDON), widget=True).state, 'ready')
        picker, = [url for url, _, folder in self.rows
                   if folder and routes.parse(urlsplit(url).query)[0] == 'trakt_combined_sources']
        self.assertEqual(self.render(picker, widget=True).state, 'ready')
        targets = {}
        for url, _, folder in self.rows:
            route, params = routes.parse(urlsplit(url).query)
            self.assertTrue(folder)
            self.assertEqual(route, 'trakt_combined_movies')
            targets[params['filter']] = url
        self.assertEqual(len(self.rows), len(targets))
        return targets

    def sample(self, target, expected):
        self.calls.clear()
        self.library = self.reopen()
        result = self.render(target, widget=True)
        self.assertEqual(result.state, 'offline' if self.offline else 'ready')
        self.assertEqual(self.ends, [(not self.offline, False)])
        self.assertFalse(self.events or self.details)
        self.assertFalse(any(folder for _, _, folder in self.rows))
        ids = [int(item.tag.values['ids'][0]['trakt']) for _, item, _ in self.rows]
        self.assertCountEqual(ids, expected)
        self.assertIn(LAST_PAUSE_PAGE, self.calls)
        return dict(rows=len(ids), gets=len(self.calls), history_reads=self.calls.count(HISTORY),
                    list_reads=sum('/items?' in path for path in self.calls),
                    pause_reads=sum(path.startswith('/sync/playback?') for path in self.calls))

    def exercise(self):
        targets = self.targets()
        released = list(range(21, 101))
        undated = list(range(141, 161))
        unwatched = released + list(range(111, 131)) + undated
        expected = {'all': list(range(1, 161)), 'unwatched': unwatched, 'released_unwatched': released,
                    'unfinished': released[:40], 'released_no_pause': released[40:],
                    'upcoming': list(range(101, 131)), 'watched': WATCHED,
                    'undated_unwatched': undated}
        self.assertEqual(set(targets), set(expected))
        report = {key: self.sample(targets[key], ids) for key, ids in expected.items()}
        saved = targets['released_no_pause']
        self.offline = True
        report['offline'] = self.sample(saved, [])
        self.offline = False
        report['retry'] = self.sample(saved, expected['released_no_pause'])
        return report


def measure():
    workload = _Movies()
    try:
        with patch.object(trakt_views, '_now', return_value=datetime(2026, 11, 14, tzinfo=timezone.utc)):
            workload.setUp()
            return workload.exercise()
    finally:
        workload.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
