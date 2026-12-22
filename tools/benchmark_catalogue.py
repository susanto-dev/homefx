"""Exercise selected-list browsing and local search with synthetic GETs only."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from widget_fixtures import WidgetDirectoryFixture, routes
from resources.lib.trakt_client import ApiError, Response
from resources.lib.trakt_video import TraktVideo


ADDON = 'plugin.video.homefx.development'
QUERY = 'STRASSE ?*'
ITEM_PAGES = {f'/users/me/lists/{key}/items?extended=full&page={page}&limit=100': (key, page)
              for key in (1, 2) for page in (1, 2)}
ACCOUNT = ('/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100')


def entry(index, dated):
    # Adjacent movies and shows intentionally share the same numeric identifier.
    kind = 'movie' if index % 2 == 0 else 'show'
    suffix = 'Straße ?*' if index <= 80 else 'Straße'
    ident = index // 2 + 1
    title = {'ids': {'trakt': ident}, 'title': f'{index:03} {suffix}'}
    if dated and ident < 80:
        day = datetime(2026, 1, 1).date() + timedelta(days=ident - 40)
        if kind == 'movie':
            title['released'] = day.isoformat()
        else:
            title['first_aired'] = f'{day}T12:00:00Z'
    return {'type': kind, kind: title}


class CatalogueWorkload(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.offline = False
        self.dated = False
        self.intercept = self.respond
        self.reopen().select_lists(['trakt-list:1', 'trakt-list:2'])
        self.video = TraktVideo(self.runtime, self, lambda: self, self, self, self.item, addon_id=ADDON)

    def runtime(self, *, cancelled):
        self.assertFalse(cancelled())
        return SimpleNamespace(library=self.reopen())

    def respond(self, path):
        if path == ACCOUNT[1]:
            return Response(200, body=[{'ids': {'trakt': i}, 'name': f'List {i}'} for i in (1, 2)])
        if path in ACCOUNT:
            return None  # Shared synthetic identity and empty liked lists.
        if path not in ITEM_PAGES:
            raise AssertionError('Unexpected service request')
        key, page = ITEM_PAGES[path]
        if self.offline and (key, page) == (2, 2):
            raise ApiError('transport')
        start = (key - 1) * 60
        indices = range(start, start + 101)[100 * (page - 1):100 * page]
        return Response(200, body=[entry(i, self.dated) for i in indices],
                        headers={'x-pagination-page': str(page), 'x-pagination-page-count': '2'})

    def counts(self, rows):
        # Check the complete path and parameters even when the UI caught an error.
        self.assertCountEqual(self.calls, [*ACCOUNT, *ITEM_PAGES])
        return {'gets': len(self.calls), 'item_reads': sum(p in ITEM_PAGES for p in self.calls),
                'rows': rows}

    def directory(self, target, expected, *, page=False):
        self.calls.clear()
        self.rows, self.ends, self.events = [], [], []
        result = self.video.dispatch('browse', query=urlsplit(target).query, handle=1, widget=not page)
        self.assertEqual(result.state, 'offline' if self.offline else 'ready')
        self.assertEqual(self.ends, [(not self.offline, False)])
        self.assertFalse(self.details)
        if not page:
            self.assertFalse(self.events)
        tiles = [item.tag.values for _, item, folder in self.rows if not folder]
        self.assertEqual(len(self.rows), len(tiles) + int(page))
        self.assertEqual([(tag['type'], int(tag['ids'][0]['trakt'])) for tag in tiles],
                         [('tvshow' if i % 2 else 'movie', i // 2 + 1) for i in expected])
        return self.counts(len(tiles))

    def input(self, heading):
        return QUERY

    def select(self, heading, choices, *, preselect):
        page = len(self.matches) // 20
        count = min(20, 81 - len(self.matches))
        self.assertGreater(count, 0)
        self.matches.extend(choices[:count])
        if page < 4:
            return choices.index('Next page')
        return -1

    def search(self):
        self.calls.clear()
        self.matches, self.rows, self.ends = [], [], []
        result = self.video.dispatch('search_catalogue')
        self.assertEqual(result.state, 'offline' if self.offline else 'ready')
        self.assertFalse(result.rows or self.rows or self.ends or self.details)
        expected = [f'{"Show" if i % 2 else "Movie"} — {i:03} Straße ?* — Selected lists: {2 if i >= 60 else 1}'
                    for i in range(81)]
        self.assertEqual(self.matches, [] if self.offline else expected)
        return self.counts(len(self.matches))

    def detail(self, target, label, stale):
        self.calls.clear()
        self.rows, self.ends, self.details = [], [], []
        result = self.video.dispatch('browse', query=urlsplit(target).query, handle=1)
        self.assertFalse(self.rows or self.ends)
        self.assertEqual(result.state, 'unavailable' if stale else 'ready')
        if stale:
            self.assertEqual(self.details, [('HomeFX', result.message)])
        else:
            [(heading, description)] = self.details
            self.assertEqual(heading, label)
            self.assertIn('Selected lists: 2', description)
            self.assertIn('Watch status: unknown', description)
        self.details.clear()
        return self.counts(int(not stale))

    def date_rows(self, feeds, report):
        self.dated = True
        # At 06:00 UTC movie 40 has arrived, show 40 premieres at noon.
        # IDs 80 and 81 have no dates. Each range lists source indices in display order.
        start = datetime(2026, 1, 1, 6, tzinfo=timezone.utc)
        for feed, indices in [('catalogue_released_movies', range(78, -1, -2)),
                              ('catalogue_released_shows', range(77, 0, -2)),
                              ('catalogue_upcoming_movies', range(80, 158, 2)),
                              ('catalogue_upcoming_shows', range(79, 159, 2))]:
            target = feeds[feed]
            with patch('resources.lib.trakt_views._now', return_value=start) as clock:
                report[feed] = self.directory(target, indices)
                detail, tile, _ = self.rows[0]
                route, scope = routes.parse(urlsplit(detail).query)
                self.assertEqual((route, scope['feed']), ('trakt_catalogue_details', feed))
                report[feed + '_reopen'] = self.directory(target, indices)
                self.assertEqual(self.rows[0][0], detail)
                self.offline = True
                report[feed + '_offline'] = self.directory(target, [])
                self.offline = False
                report[feed + '_retry'] = self.directory(target, indices)
                upcoming = feed.startswith('catalogue_upcoming_')
                if upcoming:
                    report[feed + '_detail'] = self.detail(detail, tile.label, stale=False)
                clock.return_value = datetime(2026, 1, 2, tzinfo=timezone.utc)
                if upcoming:
                    report[feed + '_stale'] = self.detail(detail, tile.label, stale=True)
                rolled = indices[1:] if upcoming else range(indices.start + 2, indices.stop, -2)
                report[feed + '_rollover'] = self.directory(target, rolled)

    def exercise(self):
        self.calls.clear()
        result = self.video.dispatch('browse', query='?route=trakt_catalogue_sources', handle=1, widget=True)
        self.assertEqual(result.state, 'ready')
        self.assertTrue(all(p == '/users/settings' for p in self.calls))
        feeds = {}
        for target, _, folder in self.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_catalogue')
            feeds[params['feed']] = target
        all_titles = feeds['catalogue_all']
        _, scope = routes.parse(urlsplit(all_titles).query)
        report = {}
        for phase in ('first', 'reopen'):
            report[phase] = self.directory(all_titles, range(161))
            report['search_' + phase] = self.search()
        report['shared'] = self.directory(feeds['catalogue_shared'], range(60, 101))
        for name, number, indices in [('first_page', 1, range(20)), ('last_page', 9, range(160, 161))]:
            target = routes.url('trakt_catalogue_page', addon_id=ADDON, page=number, **scope)
            report[name] = self.directory(target, indices, page=True)
        self.offline = True
        report['offline'] = self.directory(all_titles, [])
        report['search_offline'] = self.search()
        self.offline = False
        report['retry'] = self.directory(all_titles, range(161))
        report['search_retry'] = self.search()
        self.date_rows(feeds, report)
        return report


def measure():
    workload = CatalogueWorkload()
    try:
        workload.setUp()
        return workload.exercise()
    finally:
        workload.doCleanups()


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
